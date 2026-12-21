from __future__ import annotations

import csv
import json
import time
from dataclasses import replace
from pathlib import Path

import pytest
from support import make_device

from stm32daq.client import ClientStats, DaqClient, SampleBlock
from stm32daq.recorder import CsvSink
from stm32daq.session import Session, SessionError
from stm32daq.sim import Simulator
from stm32daq.trigger import (
    TriggerConfig,
    TriggerEngine,
    TriggerError,
    TriggerEvaluator,
)


class FakeClient:
    board = "127.0.0.1"
    control_port = 5000
    data_port = 5001

    def __init__(self, proto: int = 6) -> None:
        self.device = replace(make_device(), proto=proto)
        self.callbacks = []

    def subscribe(self, callback) -> None:
        if callback not in self.callbacks:
            self.callbacks.append(callback)

    def unsubscribe(self, callback) -> None:
        if callback in self.callbacks:
            self.callbacks.remove(callback)

    def snapshot(self) -> ClientStats:
        return ClientStats(
            packets=0,
            frames=0,
            invalid=0,
            lost=0,
            pps=0.0,
            rate_hz=10000,
            silent_s=0.0,
            link_up=True,
            board_tx=0,
            connected=True,
        )


def make_test_block(
    sequence: int,
    timestamp_ms: int,
    a0_values: list[int] | None = None,
    *,
    frames: int = 40,
    rate: int = 10000,
    dio_values: list[int] | None = None,
    channels: int = 17,
) -> SampleBlock:
    if a0_values is None:
        a0_values = [50] * frames
    assert len(a0_values) == frames
    rows = []
    for index, a0 in enumerate(a0_values):
        rows.append(tuple([int(a0)] + [100 + channel for channel in range(1, channels)]))
    return SampleBlock(
        sequence=sequence,
        timestamp_ms=timestamp_ms,
        sample_rate_hz=rate,
        channels=channels,
        frames=frames,
        values=tuple(rows),
        payload=b"",
        sync_tick=sequence * frames,
        role="standalone",
        dio=tuple(dio_values) if dio_values is not None else tuple([0] * frames),
    )


def make_engine(tmp_path: Path, *, proto: int = 6):
    client = FakeClient(proto)
    session = Session(client, capture_root=tmp_path, flush_interval=0.0)
    states: list[str] = []
    engine = TriggerEngine(client, session, on_status=lambda status: states.append(status.state))
    return client, session, engine, states


def read_csv_rows(folder: Path) -> list[list[str]]:
    with open(folder / "data.csv", encoding="utf-8", newline="") as handle:
        return list(csv.reader(handle))


def test_trigger_config_validation_and_defaults() -> None:
    config = TriggerConfig().validate(["A0", "A1"], has_dio=True)
    assert config.source == "analog"
    assert config.edge == "rising"
    assert config.pre_s == 0.5
    assert config.post_s == 0.1
    assert config.mode == "single"

    dio = TriggerConfig(
        source="dio", mask=0x000F, value=0x00FF, mode="single", count=7
    ).validate(["A0"], has_dio=True)
    assert dio.value == 0x000F
    assert dio.count == 1
    assert dio.source == "dio"

    repeat = TriggerConfig(source="analog", mode="repeat", count=3).validate(["A0"])
    assert repeat.count == 3

    for bad in (
        TriggerConfig(source="other"),
        TriggerConfig(edge="up"),
        TriggerConfig(mode="burst"),
        TriggerConfig(channel="A99"),
        TriggerConfig(threshold=-1),
        TriggerConfig(threshold=4096),
        TriggerConfig(hysteresis=-1),
        TriggerConfig(hysteresis=4096),
        TriggerConfig(pre_s=-0.1),
        TriggerConfig(pre_s=5.1),
        TriggerConfig(post_s=0),
        TriggerConfig(post_s=60.1),
        TriggerConfig(holdoff_s=-0.1),
        TriggerConfig(timeout_s=float("nan")),
        TriggerConfig(count=0),
        TriggerConfig(source="dio", mask=0),
        TriggerConfig(source="dio", mask=0x10000),
        TriggerConfig(source="dio", value=0x10000),
    ):
        with pytest.raises(TriggerError):
            bad.validate(["A0", "A1"], has_dio=True)

    with pytest.raises(TriggerError, match="protocol v6"):
        TriggerConfig(source="dio").validate(["A0"], has_dio=False)


def test_analog_evaluator_edge_modes_and_hysteresis() -> None:
    rising = TriggerEvaluator(
        TriggerConfig(source="analog", channel="A0", edge="rising", threshold=2048, hysteresis=16)
    )
    # Initial high sample has no prior below state and must not trigger.
    block = make_test_block(0, 1000, [2050] * 4, frames=4)
    assert rising.scan(block) is None
    # Within the hysteresis band is still not armed; below 2032 arms it.
    block = make_test_block(1, 1000, [2040, 2030, 2048, 2049], frames=4)
    assert rising.scan(block) == 2

    falling = TriggerEvaluator(
        TriggerConfig(source="analog", channel="A0", edge="falling", threshold=2048, hysteresis=16)
    )
    assert falling.scan(make_test_block(0, 1000, [2000] * 4, frames=4)) is None
    # A high sample arms the falling edge; a band value does not trigger,
    # then crossing at/below the threshold fires.
    block = make_test_block(1, 1000, [2100, 2050, 2047, 1000], frames=4)
    assert falling.scan(block) == 2

    either = TriggerEvaluator(
        TriggerConfig(source="analog", channel="A0", edge="either", threshold=2048, hysteresis=16)
    )
    block = make_test_block(0, 1000, [2100, 2040, 2000, 1000], frames=4)
    assert either.scan(block) == 1
    either.reset()
    block = make_test_block(1, 1000, [1000, 2035, 2048, 2100], frames=4)
    assert either.scan(block) == 2


def test_dio_evaluator_masked_pattern_and_missing_trailer() -> None:
    config = TriggerConfig(
        source="dio", mask=0x0008, value=0x0008, edge="rising"
    )
    rising = TriggerEvaluator(config)
    block = make_test_block(
        0, 1000, frames=5, dio_values=[0, 0, 8, 8, 0]
    )
    assert rising.scan(block) == 2

    falling = TriggerEvaluator(replace(config, edge="falling"))
    assert falling.scan(block) == 4

    either = TriggerEvaluator(replace(config, edge="either"))
    assert either.scan(block) == 2

    pattern = TriggerEvaluator(
        TriggerConfig(source="dio", mask=0x000F, value=0x0005, edge="rising")
    )
    pblock = make_test_block(
        0, 1000, frames=4, dio_values=[0x0004, 0x0005, 0x0007, 0x0005]
    )
    assert pattern.scan(pblock) == 1

    missing = make_test_block(0, 1000, frames=4)
    missing = replace(missing, dio=None)
    with pytest.raises(TriggerError, match="DIO"):
        rising.scan(missing)


def test_session_capture_format_validation(tmp_path: Path) -> None:
    client = FakeClient()
    session = Session(client, capture_root=tmp_path, capture_format="daq")
    assert session.capture_format == "daq"
    session = Session(client, capture_root=tmp_path)
    assert session.capture_format == "csv"
    assert session.set_capture_format("CSV") == "csv"
    assert session.set_capture_format("daq") == "daq"
    assert session.capture_format == "daq"
    with pytest.raises(SessionError, match="not supported"):
        session.set_capture_format("parquet")
    assert session.capture_format == "daq"
    with pytest.raises(SessionError, match="not supported"):
        Session(client, capture_root=tmp_path, capture_format="parquet")


def test_csv_sink_write_range_preserves_frame_indices_and_times(tmp_path: Path) -> None:
    sink = CsvSink(tmp_path, flush_interval=0.0)
    meta = {
        "board": {"address": "127.0.0.1", "channels": 2},
        "started_at": "2026-12-18T12:00:00+08:00",
        "csv": {"columns": ["time_s", "sequence", "frame", "tick", "A0", "DIO"]},
    }
    sink.open(meta)
    block = SampleBlock(
        sequence=7,
        timestamp_ms=1000,
        sample_rate_hz=10000,
        channels=1,
        frames=40,
        values=tuple((value,) for value in range(40)),
        payload=b"",
        sync_tick=280,
        dio=tuple(0x10 + index for index in range(40)),
    )
    sink.write_range(0.25, block, 17, 5)
    sink.close({"status": "complete"})
    rows = read_csv_rows(sink.folder)
    assert rows[0] == ["time_s", "sequence", "frame", "tick", "A0", "DIO"]
    assert len(rows) == 6
    assert rows[1] == ["0.2500", "7", "17", "258", "17", "0021"]
    assert rows[5][0] == "0.2504"
    assert rows[5][2] == "21"
    assert rows[5][4] == "21"
    assert rows[5][5] == "0025"


def test_engine_pre_post_window_trigger_inside_block(tmp_path: Path) -> None:
    client, session, engine, states = make_engine(tmp_path)
    assert client is not None and session is not None
    config = TriggerConfig(
        source="analog",
        channel="A0",
        edge="rising",
        threshold=100,
        hysteresis=5,
        pre_s=0.004,  # 40 frames
        post_s=0.008,  # 80 frames
    )
    status = engine.arm(config)
    assert status.state == "arming"

    # First block fills the 40-frame pre-trigger history; state becomes armed
    # only after it is available for the next evaluation block.
    engine.handle_block(make_test_block(0, 1000, [50] * 40))
    assert engine.state == "arming"

    # Block 1 triggers on frame 17; 17 frames remain after it in this block.
    trigger_values = [50] * 17 + [150] + [50] * 22
    engine.handle_block(make_test_block(1, 1004, trigger_values))
    assert engine.state == "saving"
    assert engine.status().folder is not None

    # Block 2 supplies 40 more post frames (57 total), block 3 supplies the last 23.
    engine.handle_block(make_test_block(2, 1008, [50] * 40))
    assert engine.state == "saving"
    engine.handle_block(make_test_block(3, 1012, [50] * 40))
    assert engine.state == "complete"
    assert "triggered" in states and "saving" in states and "complete" in states

    assert len(engine.folders) == 1
    folder = engine.folders[0]
    rows = read_csv_rows(folder)
    assert len(rows) == 1 + 40 + 80
    assert rows[1][1] == "0" and rows[1][2] == "17"  # earliest pre frame
    assert rows[1][0] == "0.0000"
    trigger_row = rows[1 + 40]
    assert trigger_row[1] == "1"
    assert trigger_row[2] == "17"
    assert trigger_row[0] == "0.0040"
    assert trigger_row[4] == "150"
    last_row = rows[-1]
    assert last_row[1] == "3"
    assert last_row[2] == "16"
    assert float(last_row[0]) == pytest.approx(0.0119, abs=1e-4)

    meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
    assert meta["status"] == "complete"
    trigger = meta["trigger"]
    assert trigger["source"] == "analog"
    assert trigger["channel"] == "A0"
    assert trigger["edge"] == "rising"
    assert trigger["threshold"] == 100
    assert trigger["hysteresis"] == 5
    assert trigger["pre_s"] == 0.004
    assert trigger["post_s"] == 0.008
    assert trigger["pre_frames"] == 40
    assert trigger["post_frames"] == 80
    assert trigger["time_s"] == pytest.approx(0.004, abs=1e-6)
    assert trigger["frame_index"] == 17
    assert trigger["sequence"] == 1
    assert trigger["state"] == "complete"
    assert meta["counts"]["blocks"] == 4
    assert meta["counts"]["frames"] == 120
    assert meta["counts"]["sync_gaps"] == 0
    events = (folder / "events.log").read_text(encoding="utf-8")
    assert "trigger analog A0 rising level=100 hysteresis=5 sequence=1 frame=17" in events
    assert "trigger capture complete" in events


def test_engine_selected_channels_subset_keeps_trigger_metadata(tmp_path: Path) -> None:
    _client, _session, engine, _states = make_engine(tmp_path)
    config = TriggerConfig(
        source="analog",
        channel="A2",
        edge="rising",
        threshold=100,
        hysteresis=5,
        pre_s=0.0,
        post_s=0.004,
    )
    rows0 = [tuple(50 for _ in range(17)) for _ in range(40)]
    rows1 = [
        tuple((150 if channel == 2 else 50) for channel in range(17))
        for _ in range(40)
    ]
    b0 = SampleBlock(0, 1000, 10000, 17, 40, tuple(rows0), b"", sync_tick=0, dio=(0,) * 40)
    b1 = SampleBlock(1, 1004, 10000, 17, 40, tuple(rows1), b"", sync_tick=40, dio=(0,) * 40)
    engine.arm(config, channels=["A0", "A2"])
    engine.handle_block(b0)
    engine.handle_block(b1)
    assert engine.state == "complete"
    folder = engine.folders[0]
    rows = read_csv_rows(folder)
    assert rows[0] == ["time_s", "sequence", "frame", "tick", "A0", "A2", "DIO"]
    meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
    assert meta["trigger"]["channel"] == "A2"
    assert [c["name"] for c in meta["channels"] if c["logged"]] == ["A0", "A2"]


def test_engine_cancel_and_timeout_create_no_folder(tmp_path: Path) -> None:
    _client, _session, engine, _states = make_engine(tmp_path)
    config = TriggerConfig(
        source="analog", edge="rising", threshold=100, pre_s=0.004, post_s=0.004
    )
    engine.arm(config)
    assert engine.state == "arming"
    engine.cancel()
    assert engine.state == "idle"
    assert engine.folders == ()
    assert list(tmp_path.iterdir()) == []

    config = replace(config, timeout_s=0.02)
    engine.arm(config)
    status = engine.poll(now=time.monotonic() + 1.0)
    assert status.state == "idle"
    assert status.error == "trigger timeout"
    assert not engine.busy
    assert list(tmp_path.iterdir()) == []


def test_engine_incomplete_on_abort_and_stall_timeout(tmp_path: Path) -> None:
    _client, _session, engine, _states = make_engine(tmp_path)
    config = TriggerConfig(
        source="analog",
        edge="rising",
        threshold=100,
        pre_s=0.004,
        post_s=0.04,
    )
    engine.arm(config)
    engine.handle_block(make_test_block(0, 1000, [50] * 40))
    engine.handle_block(
        make_test_block(1, 1004, [50] * 17 + [150] + [50] * 22)
    )
    assert engine.state == "saving"
    status = engine.abort("stream stopped")
    assert status.state == "incomplete"
    assert engine.folders
    folder = engine.folders[0]
    assert folder.exists()
    rows = read_csv_rows(folder)
    assert len(rows) > 1
    meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
    assert meta["status"] == "incomplete"
    assert meta["trigger"]["state"] == "failed"
    assert meta["trigger"]["error"] == "stream stopped"
    assert "trigger incomplete stream stopped" in (folder / "events.log").read_text(
        encoding="utf-8"
    )

    # Separate stall-timeout path.
    other = tmp_path / "stall"
    _c2, _s2, eng2, _states2 = make_engine(other)
    eng2.arm(config)
    eng2.handle_block(make_test_block(0, 1000, [50] * 40))
    eng2.handle_block(
        make_test_block(1, 1004, [50] * 17 + [150] + [50] * 22)
    )
    assert eng2.state == "saving"
    status = eng2.poll(now=time.monotonic() + 10.0)
    assert status.state == "incomplete"
    meta = json.loads((eng2.folders[0] / "meta.json").read_text(encoding="utf-8"))
    assert meta["status"] == "incomplete"
    assert "stalled" in meta["trigger"]["error"]


def test_engine_repeat_count_and_holdoff(tmp_path: Path) -> None:
    _client, _session, engine, _states = make_engine(tmp_path)
    config = TriggerConfig(
        source="analog",
        edge="rising",
        threshold=100,
        hysteresis=5,
        pre_s=0.0,
        post_s=0.004,
        mode="repeat",
        count=2,
        holdoff_s=0.0,
    )
    engine.arm(config)
    assert engine.state == "armed"
    engine.handle_block(make_test_block(0, 1000, [50] * 40))
    assert engine.state == "armed"
    engine.handle_block(make_test_block(1, 1004, [150] + [50] * 39))
    assert engine.state == "arming"  # waiting for holdoff/re-arm
    assert len(engine.folders) == 1
    engine.handle_block(make_test_block(2, 1008, [50] * 40))
    assert engine.state == "armed"
    engine.handle_block(make_test_block(3, 1012, [150] + [50] * 39))
    assert engine.state == "complete"
    assert len(engine.folders) == 2
    assert len(engine.summaries) == 2
    for folder in engine.folders:
        meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
        assert meta["status"] == "complete"
        assert meta["trigger"]["mode"] == "repeat"
        assert meta["trigger"]["count"] == 2


def test_engine_dio_refused_on_legacy_and_analog_works(tmp_path: Path) -> None:
    _client, _session, engine, _states = make_engine(tmp_path, proto=5)
    with pytest.raises(TriggerError, match="protocol v6"):
        engine.arm(TriggerConfig(source="dio", mask=1, value=1))
    assert engine.state == "idle"
    config = TriggerConfig(
        source="analog",
        channel="A0",
        edge="rising",
        threshold=100,
        pre_s=0.0,
        post_s=0.004,
    )
    engine.arm(config)
    engine.handle_block(make_test_block(0, 1000, [50] * 40))
    engine.handle_block(make_test_block(1, 1004, [150] + [50] * 39))
    assert engine.state == "complete"


def wait_until(predicate, seconds: float = 4.0) -> bool:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.02)
    return False


def test_simulator_drives_analog_and_dio_trigger_captures(tmp_path: Path) -> None:
    sim = Simulator(control_port=0).start()
    client = DaqClient("127.0.0.1", control_port=sim.control_port, data_port=5510)
    try:
        client.connect()
        session = Session(client, capture_root=tmp_path / "analog", flush_interval=0.0)
        engine = TriggerEngine(client, session)
        config = TriggerConfig(
            source="analog",
            channel="A0",
            edge="rising",
            threshold=3300,
            hysteresis=50,
            pre_s=0.01,
            post_s=0.01,
            timeout_s=3.0,
        )
        engine.arm(config)
        client.start()
        sim.inject_analog_pulse(0, 3600, frames=10, delay_frames=200)
        assert wait_until(lambda: engine.state in ("complete", "incomplete"))
        assert engine.state == "complete", engine.status()
        meta = json.loads(
            (engine.folders[0] / "meta.json").read_text(encoding="utf-8")
        )
        assert meta["status"] == "complete"
        assert meta["trigger"]["source"] == "analog"
        assert meta["trigger"]["channel"] == "A0"
        assert meta["counts"]["frames"] == 200
        client.stop()
    finally:
        client.close()
        sim.stop()

    # Separate DIO rising trigger through the same client/stream path.
    sim2 = Simulator(control_port=0).start()
    client2 = DaqClient("127.0.0.1", control_port=sim2.control_port, data_port=5511)
    try:
        client2.connect()
        session2 = Session(client2, capture_root=tmp_path / "dio", flush_interval=0.0)
        engine2 = TriggerEngine(client2, session2)
        config2 = TriggerConfig(
            source="dio",
            mask=0x0008,
            value=0x0008,
            edge="rising",
            pre_s=0.01,
            post_s=0.01,
            timeout_s=3.0,
        )
        engine2.arm(config2)
        client2.start()
        sim2.inject_dio_step(0x0008, 0x0008, delay_frames=200)
        assert wait_until(lambda: engine2.state in ("complete", "incomplete"))
        assert engine2.state == "complete", engine2.status()
        rows = read_csv_rows(engine2.folders[0])
        meta = json.loads(
            (engine2.folders[0] / "meta.json").read_text(encoding="utf-8")
        )
        assert meta["trigger"]["source"] == "dio"
        assert meta["trigger"]["mask"] == 0x0008
        assert meta["trigger"]["value"] == 0x0008
        assert meta["trigger"]["edge"] == "rising"
        assert any(row[-1] == "0008" for row in rows[1:])
        client2.stop()
    finally:
        client2.close()
        sim2.stop()

from __future__ import annotations

import csv
import json
import threading
import time
from pathlib import Path

from stm32daq import cli
from stm32daq.sim import Simulator


def base_args(sim: Simulator) -> list[str]:
    return [
        "--board",
        "127.0.0.1",
        "--port",
        str(sim.control_port),
        "--data-port",
        "5621",
    ]


def wait_streaming(sim: Simulator, timeout: float = 2.0) -> None:
    deadline = time.monotonic() + timeout
    while not sim.streaming and time.monotonic() < deadline:
        time.sleep(0.005)


def test_cli_trigger_analog_complete(tmp_path: Path, capsys) -> None:
    sim = Simulator(control_port=0).start()
    try:
        def inject() -> None:
            wait_streaming(sim)
            time.sleep(0.2)
            sim.inject_analog_pulse(0, 3600, frames=10, delay_frames=20)

        thread = threading.Thread(target=inject, daemon=True)
        thread.start()
        code = cli.main(
            [
                "capture",
                *base_args(sim),
                "--out",
                str(tmp_path),
                "--trigger-source",
                "analog",
                "--trigger-channel",
                "A0",
                "--trigger-edge",
                "rising",
                "--trigger-level",
                "3300",
                "--trigger-hysteresis",
                "50",
                "--pre",
                "0.01",
                "--post",
                "0.01",
                "--trigger-timeout",
                "3",
            ]
        )
        thread.join(timeout=3)
        captured = capsys.readouterr()
        assert code == 0, captured.err
        assert "status  : complete" in captured.out
        assert "trigger : state=complete" in captured.out
        folders = [path for path in tmp_path.iterdir() if path.is_dir()]
        assert len(folders) == 1
        meta = json.loads((folders[0] / "meta.json").read_text(encoding="utf-8"))
        assert meta["status"] == "complete"
        assert meta["trigger"]["source"] == "analog"
        assert meta["trigger"]["channel"] == "A0"
        assert meta["trigger"]["state"] == "complete"
        assert meta["counts"]["frames"] == 200
    finally:
        sim.stop()


def test_cli_trigger_dio_bit_complete(tmp_path: Path, capsys) -> None:
    sim = Simulator(control_port=0).start()
    try:
        def inject() -> None:
            wait_streaming(sim)
            time.sleep(0.05)
            sim.inject_dio_step(0x0008, 0x0008, delay_frames=10)

        thread = threading.Thread(target=inject, daemon=True)
        thread.start()
        code = cli.main(
            [
                "capture",
                *base_args(sim),
                "--out",
                str(tmp_path),
                "--trigger-source",
                "dio",
                "--trigger-bit",
                "3",
                "--trigger-edge",
                "rising",
                "--pre",
                "0",
                "--post",
                "0.004",
                "--trigger-timeout",
                "3",
            ]
        )
        thread.join(timeout=3)
        captured = capsys.readouterr()
        assert code == 0, captured.err
        folders = [path for path in tmp_path.iterdir() if path.is_dir()]
        assert len(folders) == 1
        meta = json.loads((folders[0] / "meta.json").read_text(encoding="utf-8"))
        assert meta["status"] == "complete"
        assert meta["trigger"]["source"] == "dio"
        assert meta["trigger"]["mask"] == 0x0008
        assert meta["trigger"]["value"] == 0x0008
        with open(folders[0] / "data.csv", encoding="utf-8", newline="") as handle:
            rows = list(csv.reader(handle))
        assert len(rows) == 1 + 40
        assert all(row[-1] == "0008" for row in rows[1:])
    finally:
        sim.stop()


def test_cli_trigger_incomplete_returns_nonzero(tmp_path: Path, capsys) -> None:
    sim = Simulator(control_port=0).start()
    try:
        def inject_and_drop() -> None:
            wait_streaming(sim)
            time.sleep(0.05)
            sim.inject_analog_pulse(0, 3600, frames=5, delay_frames=10)
            time.sleep(0.08)
            # Let the trigger block arrive, then silence the stream until the
            # post-trigger stall timeout finalizes the capture as incomplete.
            sim.drop_next_packets(2000)

        thread = threading.Thread(target=inject_and_drop, daemon=True)
        thread.start()
        code = cli.main(
            [
                "capture",
                *base_args(sim),
                "--out",
                str(tmp_path),
                "--trigger-source",
                "analog",
                "--trigger-channel",
                "A0",
                "--trigger-level",
                "3300",
                "--trigger-hysteresis",
                "50",
                "--pre",
                "0",
                "--post",
                "1.0",
                "--trigger-timeout",
                "3",
            ]
        )
        thread.join(timeout=3)
        captured = capsys.readouterr()
        assert code == 1
        assert "status  : incomplete" in captured.out
        assert "FAIL: triggered capture incomplete" in captured.err
        folders = [path for path in tmp_path.iterdir() if path.is_dir()]
        assert len(folders) == 1
        meta = json.loads((folders[0] / "meta.json").read_text(encoding="utf-8"))
        assert meta["status"] == "incomplete"
        assert meta["trigger"]["state"] == "failed"
        assert "stalled" in meta["trigger"]["error"]
        assert "trigger incomplete" in (folders[0] / "events.log").read_text(
            encoding="utf-8"
        )
    finally:
        sim.stop()


def test_cli_capture_daq_format_creates_binary_session(tmp_path: Path, capsys) -> None:
    from stm32daq.daqfile import iter_blocks, scan_daq

    sim = Simulator(control_port=0).start()
    try:
        code = cli.main(
            [
                "capture",
                *base_args(sim),
                "--out",
                str(tmp_path),
                "--format",
                "daq",
                "--seconds",
                "0.2",
            ]
        )
        out = capsys.readouterr()
        assert code == 0, out.err
        assert "session :" in out.out
        folders = [path for path in tmp_path.iterdir() if path.is_dir()]
        assert len(folders) == 1
        folder = folders[0]
        assert (folder / "data.daq").exists()
        assert (folder / "meta.json").exists()
        assert (folder / "events.log").exists()
        assert not (folder / "data.csv").exists()
        meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
        assert meta["format"] == "daq"
        assert meta["daq"]["file"] == "data.daq"
        assert meta["daq"]["channels"][0] == "A0"
        assert meta["status"] == "complete"
        index = scan_daq(folder / "data.daq")
        assert len(index.blocks) > 0
        blocks = list(iter_blocks(folder / "data.daq"))
        assert blocks and len(blocks[0].values[0]) == 17
        assert blocks[0].dio is not None
    finally:
        sim.stop()


def test_cli_trigger_daq_format_complete(tmp_path: Path, capsys) -> None:
    from stm32daq.daqfile import scan_daq

    sim = Simulator(control_port=0).start()
    try:
        def inject() -> None:
            wait_streaming(sim)
            time.sleep(0.05)
            sim.inject_dio_step(0x0008, 0x0008, delay_frames=10)

        thread = threading.Thread(target=inject, daemon=True)
        thread.start()
        code = cli.main(
            [
                "capture",
                *base_args(sim),
                "--out",
                str(tmp_path),
                "--format",
                "daq",
                "--trigger-source",
                "dio",
                "--trigger-bit",
                "3",
                "--trigger-edge",
                "rising",
                "--pre",
                "0",
                "--post",
                "0.004",
                "--trigger-timeout",
                "3",
            ]
        )
        thread.join(timeout=3)
        out = capsys.readouterr()
        assert code == 0, out.err
        folders = [path for path in tmp_path.iterdir() if path.is_dir()]
        assert len(folders) == 1
        folder = folders[0]
        meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
        assert meta["format"] == "daq"
        assert meta["trigger"]["state"] == "complete"
        assert meta["counts"]["frames"] == 40
        index = scan_daq(folder / "data.daq")
        assert sum(ref.frame_count for ref in index.blocks) == 40
    finally:
        sim.stop()


def test_cli_trigger_invalid_and_conflicting_options_fail(tmp_path: Path, capsys) -> None:
    sim = Simulator(control_port=0).start()
    try:
        code = cli.main(
            [
                "capture",
                *base_args(sim),
                "--out",
                str(tmp_path),
                "--trigger-source",
                "dio",
                "--trigger-mask",
                "0",
                "--trigger-timeout",
                "0.2",
            ]
        )
        out = capsys.readouterr()
        assert code == 1
        assert "ERR" in out.err
        assert list(tmp_path.iterdir()) == []

        code = cli.main(
            [
                "capture",
                *base_args(sim),
                "--out",
                str(tmp_path),
                "--seconds",
                "1",
                "--trigger-source",
                "analog",
            ]
        )
        out = capsys.readouterr()
        assert code == 1
        assert "--seconds" in out.err
    finally:
        sim.stop()

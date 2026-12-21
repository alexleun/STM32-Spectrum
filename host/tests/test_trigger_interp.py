from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from support import make_device

from stm32daq.client import ClientStats
from stm32daq.interp import Interpreter
from stm32daq.session import Session


class StubClient:
    board = "127.0.0.1"
    control_port = 5000
    data_port = 5001

    def __init__(self, proto: int = 4) -> None:
        self.device = replace(make_device(), proto=proto)
        self.started = False
        self.callbacks = []
        self.dio_calls: list[str] = []

    def hello(self):
        return self.device

    def start(self) -> str:
        self.started = True
        return "OK START 127.0.0.1:5001"

    def stop(self) -> str:
        self.started = False
        return "OK STOP"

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

    def subscribe(self, callback) -> None:
        if callback not in self.callbacks:
            self.callbacks.append(callback)

    def unsubscribe(self, callback) -> None:
        if callback in self.callbacks:
            self.callbacks.remove(callback)

    def dio(self, arguments: str = "") -> str:
        self.dio_calls.append(arguments)
        return "DIO dir=0000 out=0000 in=0000 pull=down"


def make_interpreter(tmp_path: Path, *, proto: int = 4):
    client = StubClient(proto)
    session = Session(client, capture_root=tmp_path, flush_interval=0.0)
    return Interpreter(client, session), client, session


def test_trigger_commands_configure_validate_and_arm(tmp_path: Path) -> None:
    interp, client, _session = make_interpreter(tmp_path)
    assert "trigger" in interp.execute("help")
    status = interp.execute("trigger status")
    assert "state=idle" in status and "source=analog" in status

    assert interp.execute("trigger source analog A2").startswith("OK trigger source analog A2")
    assert interp.execute("trigger edge falling") == "OK trigger edge falling"
    assert interp.execute("trigger level 1200") == "OK trigger level 1200"
    assert interp.execute("trigger hysteresis 20") == "OK trigger hysteresis 20"
    assert interp.execute("trigger pre 0.1") == "OK trigger pre 0.1"
    assert interp.execute("trigger post 0.05") == "OK trigger post 0.05"
    assert interp.execute("trigger mode repeat") == "OK trigger mode repeat"
    assert interp.execute("trigger count 3") == "OK trigger count 3"
    assert interp.execute("trigger holdoff 0.25") == "OK trigger holdoff 0.25"
    assert interp.execute("trigger timeout 5") == "OK trigger timeout 5"

    status = interp.execute("trigger status")
    assert "source=analog" in status
    assert "channel=A2" in status
    assert "mode=repeat" in status
    assert "count=3" in status
    config = interp.trigger_config
    assert config.channel == "A2"
    assert config.edge == "falling"
    assert config.threshold == 1200
    assert config.hysteresis == 20
    assert config.mode == "repeat" and config.count == 3

    # Invalid values leave the previous draft unchanged.
    before = interp.trigger_config
    for bad in (
        "trigger edge up",
        "trigger source analog A99",
        "trigger level 5000",
        "trigger hysteresis -1",
        "trigger pre 6",
        "trigger post 0",
        "trigger mask 0",
        "trigger mode burst",
        "trigger count 0",
        "trigger holdoff -1",
        "trigger timeout -1",
        "trigger source dio 3",  # legacy proto 4 has no DIO trailer
    ):
        reply = interp.execute(bad)
        assert reply.startswith("ERR"), bad
        assert interp.trigger_config == before

    # Arm auto-starts streaming and leaves the stream running on cancel.
    assert interp.execute("trigger pre 0").startswith("OK trigger pre 0")
    reply = interp.execute("trigger arm")
    assert reply == "OK trigger armed state=armed"
    assert client.started
    assert interp.trigger_engine.busy
    assert "trigger=armed" in interp.execute("status")
    assert interp.execute("trigger cancel") == "OK trigger cancelled state=idle"
    assert not interp.trigger_engine.busy
    assert client.started
    assert not any(tmp_path.iterdir())


def test_trigger_dio_commands_on_v6_and_conflicts(tmp_path: Path) -> None:
    interp, client, session = make_interpreter(tmp_path, proto=6)
    assert interp.execute("trigger source dio 3") == "OK trigger source dio 3"
    config = interp.trigger_config
    assert config.source == "dio"
    assert config.mask == 0x0008 and config.value == 0x0008
    assert interp.execute("trigger mask 000f") == "OK trigger mask 000f"
    assert interp.execute("trigger value 0005") == "OK trigger value 0005"
    config = interp.trigger_config
    assert config.mask == 0x000F and config.value == 0x0005

    # A normal recording blocks arming; arming blocks normal capture.
    assert interp.execute("capture start").startswith("OK capture")
    assert session.recording
    reply = interp.execute("trigger arm")
    assert reply.startswith("ERR stop the active recording")
    assert not interp.trigger_engine.busy
    assert interp.execute("capture stop").startswith("OK capture stopped")
    dirs_before = set(tmp_path.iterdir())

    assert interp.execute("trigger pre 0").startswith("OK trigger pre 0")
    assert interp.execute("trigger arm").startswith("OK trigger armed")
    reply = interp.execute("capture start")
    assert reply.startswith("ERR trigger capture is active")
    assert not session.recording
    # Stream stop cancels an armed trigger without creating a capture.
    assert interp.execute("stream stop") == "OK STOP"
    assert not interp.trigger_engine.busy
    assert set(tmp_path.iterdir()) == dirs_before


def test_trigger_adapter_methods_match_commands(tmp_path: Path) -> None:
    interp, _client, _session = make_interpreter(tmp_path)
    config = interp.trigger_config
    updated = interp.set_trigger_config(replace(config, pre_s=0.0, post_s=0.004))
    assert updated.pre_s == 0.0 and updated.post_s == 0.004
    assert interp.trigger_arm().state == "armed"
    assert interp.trigger_cancel().state == "idle"
    assert "state=idle" in interp.trigger_status_text()

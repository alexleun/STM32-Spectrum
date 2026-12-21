from __future__ import annotations

import json
import time
from pathlib import Path

from stm32daq.gui.config import AppConfig
from stm32daq.gui.main_window import MainWindow
from stm32daq.sim import Simulator
from stm32daq.trigger import TriggerConfig


def wait_until(app, predicate, seconds: float = 4.0) -> bool:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        app.processEvents()
        if predicate():
            return True
        time.sleep(0.01)
    app.processEvents()
    return bool(predicate())


def configure_analog(
    dialog,
    *,
    level: int = 3300,
    hysteresis: int = 50,
    pre: float = 0.0,
    post: float = 0.004,
    timeout: float = 3.0,
) -> None:
    dialog.source.setCurrentText("analog")
    dialog.channel.setCurrentText("A0")
    dialog.edge.setCurrentText("rising")
    dialog.level.setValue(level)
    dialog.hysteresis.setValue(hysteresis)
    dialog.pre.setValue(pre)
    dialog.post.setValue(post)
    dialog.mode.setCurrentText("single")
    dialog.count.setValue(1)
    dialog.holdoff.setValue(0.0)
    dialog.timeout.setValue(timeout)


def make_window(tmp_path: Path, data_port: int = 5521) -> MainWindow:
    window = MainWindow(
        AppConfig(board="127.0.0.1", capture_root=str(tmp_path)),
        control_port=0,
        data_port=data_port,
    )
    window.resize(1100, 760)
    return window


def test_trigger_dialog_fields_validation_arm_cancel_and_recording_conflict(
    qapp, tmp_path: Path
) -> None:
    window = make_window(tmp_path)
    try:
        assert window.start_demo()
        window._open_trigger()
        dialog = window._trigger_dialog
        assert dialog is not None
        assert dialog.source.currentText() == "analog"
        assert dialog.channel.findText("A0") >= 0
        assert dialog.analog_box.isHidden() is False
        assert dialog.dio_box.isHidden() is True

        dialog.source.setCurrentText("dio")
        qapp.processEvents()
        assert dialog.analog_box.isHidden() is True
        assert dialog.dio_box.isHidden() is False
        dialog.mask.setText("zzzz")
        assert dialog.arm() is False
        error_text = dialog.status_text()
        assert error_text.startswith("ERR")
        assert "mask" in error_text
        assert error_text in window.console.output.toPlainText()
        # The periodic status refresh must not erase the error message.
        assert wait_until(
            qapp,
            lambda: dialog.status_text() == error_text,
            seconds=0.5,
        )
        assert window.interpreter.trigger_engine.state == "idle"

        # A recording-conflict error also stays visible.
        configure_analog(dialog)
        assert window.start_recording("conflict") is True
        assert dialog.arm() is False
        conflict_text = dialog.status_text()
        assert "recording" in conflict_text
        assert wait_until(
            qapp, lambda: dialog.status_text() == conflict_text, seconds=0.5
        )
        window._stop_recording()
        assert window.session.recording is False

        assert dialog.arm() is True
        assert dialog.status_text().startswith("OK trigger armed")
        assert window.interpreter.trigger_engine.state == "armed"
        assert window.session.recording is False
        assert window.start_recording("blocked") is False
        assert "trigger capture is active" in window.console.output.toPlainText()
        assert dialog.cancel() is True
        assert dialog.status_text().startswith("OK trigger cancelled")
        assert window.interpreter.trigger_engine.state == "idle"
        assert window.interpreter.trigger_engine.folders == ()
        # Only the earlier normal recording folder exists; no trigger folder.
        assert len([path for path in tmp_path.iterdir() if path.is_dir()]) == 1
    finally:
        if window._trigger_dialog is not None:
            window._trigger_dialog.close()
        window.close()


def test_gui_trigger_complete_saves_metadata_and_marker(qapp, tmp_path: Path) -> None:
    window = make_window(tmp_path, 5522)
    try:
        assert window.start_demo()
        window._open_trigger()
        dialog = window._trigger_dialog
        assert dialog is not None
        configure_analog(dialog, pre=0.01, post=0.01, timeout=3.0)
        assert dialog.arm() is True
        engine = window.interpreter.trigger_engine
        assert wait_until(qapp, lambda: engine.state == "armed")
        window.simulator.inject_analog_pulse(0, 3600, frames=10, delay_frames=30)
        assert wait_until(qapp, lambda: engine.state in ("complete", "incomplete"))
        assert engine.state == "complete", engine.status()
        assert wait_until(
            qapp,
            lambda: window._labels["trig"].text() == "trig=complete"
            and window.trend.trigger_marker is not None
            and "trigger capture complete" in window.console.output.toPlainText(),
        )
        folder = engine.folders[0]
        meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
        assert meta["status"] == "complete"
        assert meta["trigger"]["state"] == "complete"
        assert meta["trigger"]["source"] == "analog"
        assert meta["counts"]["frames"] == 200
        assert window.trend.trigger_marker is not None
        assert dialog.status_text().startswith("state=complete")
    finally:
        if window._trigger_dialog is not None:
            window._trigger_dialog.close()
        window.close()


def test_gui_trigger_incomplete_warns_when_stream_stops(qapp, tmp_path: Path) -> None:
    window = make_window(tmp_path, 5523)
    try:
        assert window.start_demo()
        window._open_trigger()
        dialog = window._trigger_dialog
        assert dialog is not None
        configure_analog(dialog, pre=0.0, post=0.5, timeout=3.0)
        assert dialog.arm() is True
        engine = window.interpreter.trigger_engine
        assert wait_until(qapp, lambda: engine.state == "armed")
        window.simulator.inject_analog_pulse(0, 3600, frames=10, delay_frames=5)
        assert wait_until(qapp, lambda: engine.state in ("triggered", "saving"))
        window.stop_stream()
        assert wait_until(qapp, lambda: engine.state == "incomplete")
        assert wait_until(
            qapp,
            lambda: window._labels["trig"].text() == "trig=incomplete"
            and "ERR trigger incomplete" in window.console.output.toPlainText(),
        )
        folder = engine.folders[0]
        meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
        assert meta["status"] == "incomplete"
        assert meta["trigger"]["state"] == "failed"
        assert "stream stopped" in meta["trigger"]["error"]
        assert "state=incomplete" in dialog.status_text()
        assert "error=" in dialog.status_text()
        assert "#c0392b" in window._labels["trig"].styleSheet()
    finally:
        if window._trigger_dialog is not None:
            window._trigger_dialog.close()
        window.close()


def test_switching_or_disconnecting_active_board_cancels_trigger(
    qapp, tmp_path: Path
) -> None:
    sim_a = Simulator(host="0.0.0.0", control_port=0).start()
    sim_b = Simulator(host="0.0.0.0", control_port=0).start()
    window = make_window(tmp_path, 5531)
    try:
        assert window.connect_to("127.0.0.1", control_port=sim_a.control_port, data_port=5531)
        assert window.connect_to("127.0.0.2", control_port=sim_b.control_port, data_port=5532)
        config = TriggerConfig(
            source="analog",
            channel="A0",
            edge="rising",
            threshold=3300,
            hysteresis=50,
            pre_s=0.0,
            post_s=0.004,
        )
        window._select_board("127.0.0.1")
        interp_a = window.boards["127.0.0.1"].interpreter
        interp_a.set_trigger_config(config)
        interp_a.trigger_arm(channels=["A0"])
        assert interp_a.trigger_engine.state == "armed"
        window._select_board("127.0.0.2")
        assert interp_a.trigger_engine.state == "idle"

        interp_b = window.boards["127.0.0.2"].interpreter
        interp_b.set_trigger_config(config)
        interp_b.trigger_arm(channels=["A0"])
        assert interp_b.trigger_engine.state == "armed"
        assert window.disconnect_board("127.0.0.2")
        assert not interp_b.trigger_engine.busy
        assert list(tmp_path.iterdir()) == []
    finally:
        window.close()
        sim_a.stop()
        sim_b.stop()

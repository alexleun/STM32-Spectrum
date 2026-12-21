from __future__ import annotations

import json
import time
from pathlib import Path

from PySide6.QtGui import QStandardItemModel
from PySide6.QtWidgets import QToolBar

from stm32daq.gui import main_window as main_window_module
from stm32daq.gui.config import AppConfig, load as load_config
from stm32daq.gui.main_window import MainWindow
from stm32daq.paths import default_capture_root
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


def make_window(tmp_path: Path, data_port: int, **kwargs) -> MainWindow:
    config = AppConfig(
        board="127.0.0.1",
        capture_root=kwargs.pop("capture_root", str(tmp_path)),
        **kwargs,
    )
    window = MainWindow(config, control_port=0, data_port=data_port)
    window.resize(1200, 780)
    return window


def test_ribbon_icons_actions_and_output_controls(qapp, tmp_path: Path) -> None:
    window = make_window(tmp_path, 5560)
    try:
        ribbon = window.findChild(QToolBar, "capture-ribbon")
        assert ribbon is not None
        assert ribbon.toolButtonStyle().name == "ToolButtonTextUnderIcon"
        for action in (
            window.act_record,
            window.act_mark,
            window.act_trigger,
            window.act_trigger_setup,
            window.act_save_folder,
            window.act_start,
            window.act_stop,
            window.act_connect,
        ):
            assert not action.icon().isNull(), action.text()
        assert window.act_record.text() == "Record"
        assert window.act_trigger.text() == "Arm Trigger"
        assert window.folder_label.text() == str(tmp_path)
        assert window.format_combo.currentData() == "csv"
        assert window.format_combo.itemText(0) == "CSV (beta)"
        assert ".daq" in window.format_combo.itemText(1)
        model = window.format_combo.model()
        assert isinstance(model, QStandardItemModel)
        assert model.item(1) is not None and model.item(1).isEnabled()
        assert window.act_trigger_setup.text() == "Trigger Setup"
        assert window.act_record_options.text() == "Record options..."

        custom = tmp_path / "custom-capture"
        window.set_capture_folder(custom)
        assert window.folder_label.text() == str(custom)
        assert window.config.capture_root == str(custom)
        assert load_config().capture_root == str(custom)

        default = window.set_capture_folder(None)
        assert default == default_capture_root()
        assert window.folder_label.text() == str(default_capture_root())
        assert window.config.capture_root == ""
    finally:
        window.close()


def test_ribbon_record_action_toggles_directly_without_dialog(
    qapp, tmp_path: Path, monkeypatch
) -> None:
    def fail_dialog(*_args, **_kwargs):
        raise AssertionError("RecordDialog should not open from the ribbon Record action")

    monkeypatch.setattr(main_window_module, "RecordDialog", fail_dialog)
    window = make_window(tmp_path, 5561)
    try:
        assert window.start_demo()
        window.act_record.trigger()
        assert window.session.recording is True
        assert window.act_record.text() == "Stop REC"
        assert wait_until(qapp, lambda: window.session.folder is not None)
        folder = window.session.folder
        time.sleep(0.15)
        qapp.processEvents()
        window.act_record.trigger()
        assert window.session.recording is False
        assert window.act_record.text() == "Record"
        assert (folder / "meta.json").exists()
        assert (folder / "data.csv").exists()
    finally:
        window.close()


def test_ribbon_trigger_action_arms_runs_and_cancels_without_dialog(
    qapp, tmp_path: Path
) -> None:
    window = make_window(tmp_path, 5562)
    try:
        assert window.start_demo()
        config = TriggerConfig(
            source="dio",
            mask=0x0008,
            value=0x0008,
            edge="rising",
            pre_s=0.0,
            post_s=0.004,
            timeout_s=3.0,
        )
        window.interpreter.set_trigger_config(config)
        window._update_actions()
        assert window._trigger_dialog is None

        window.act_trigger.trigger()
        engine = window.interpreter.trigger_engine
        assert engine.state == "armed"
        assert window._trigger_dialog is None
        assert window.act_trigger.text() == "Cancel Trigger"
        assert window.config.trigger_config["source"] == "dio"
        assert window.config.trigger_config["mask"] == 0x0008
        assert "Cancel active trigger" in window.act_trigger.toolTip()

        window.simulator.inject_dio_step(0x0008, 0x0008, delay_frames=10)
        assert wait_until(qapp, lambda: engine.state in ("complete", "incomplete"))
        assert engine.state == "complete", engine.status()
        assert wait_until(qapp, lambda: window.act_trigger.text() == "Arm Trigger")
        assert "dio" in window.act_trigger.toolTip()
        folder = engine.folders[0]
        meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
        assert meta["status"] == "complete"
        assert meta["trigger"]["source"] == "dio"

        # A second click arms, and clicking while active cancels with no extra folder.
        window.act_trigger.trigger()
        assert engine.state == "armed"
        assert window.act_trigger.text() == "Cancel Trigger"
        window.act_trigger.trigger()
        assert engine.state == "idle"
        assert window.act_trigger.text() == "Arm Trigger"
        assert engine.folders == ()
        assert len([path for path in tmp_path.iterdir() if path.is_dir()]) == 1

        # Persisted trigger config survives save/reopen and reloads on connect.
        window.save_settings()
        saved = window.config.trigger_config
        assert saved["source"] == "dio" and saved["mask"] == 0x0008
    finally:
        window.close()

    restored = MainWindow(load_config(), control_port=0, data_port=5563)
    try:
        assert restored.config.trigger_config["source"] == "dio"
        assert restored.start_demo()
        cfg = restored.interpreter.trigger_config
        assert cfg.source == "dio"
        assert cfg.mask == 0x0008 and cfg.value == 0x0008
        assert "dio" in restored.act_trigger.toolTip()
    finally:
        restored.close()


def test_capture_folder_change_persists_and_keeps_active_recording_folder(
    qapp, tmp_path: Path
) -> None:
    first = tmp_path / "first"
    second = tmp_path / "second"
    window = make_window(tmp_path, 5564, capture_root=str(first))
    try:
        assert window.start_demo()
        assert window.folder_label.text() == str(first)
        assert window.session.capture_root == first
        window.act_record.trigger()
        assert window.session.recording
        old_folder = window.session.folder
        assert old_folder is not None and old_folder.parent == first
        time.sleep(0.1)
        qapp.processEvents()

        window.set_capture_folder(second)
        assert window.config.capture_root == str(second)
        assert window.folder_label.text() == str(second)
        assert window.session.capture_root == second
        assert window.session.folder == old_folder  # active session unchanged

        window.act_record.trigger()
        assert not window.session.recording
        assert (old_folder / "meta.json").exists()

        window.act_record.trigger()
        assert window.session.recording
        new_folder = window.session.folder
        assert new_folder is not None and new_folder.parent == second
        window.act_record.trigger()
        assert not window.session.recording
        meta = json.loads((new_folder / "meta.json").read_text(encoding="utf-8"))
        assert meta["status"] == "complete"
    finally:
        window.close()


def test_format_combo_switches_to_daq_and_persists(qapp, tmp_path: Path) -> None:
    window = make_window(tmp_path, 5565)
    try:
        assert window.start_demo()
        assert window.config.capture_format == "csv"
        window.format_combo.setCurrentIndex(window.format_combo.findData("daq"))
        assert window.config.capture_format == "daq"
        assert window.format_combo.currentData() == "daq"
        assert window.session.capture_format == "daq"
        assert load_config().capture_format == "daq"
        window._capture_format_changed(0)
        assert window.config.capture_format == "csv"
        assert window.session.capture_format == "csv"
    finally:
        window.close()


def test_ribbon_daq_format_records_binary_capture(qapp, tmp_path: Path) -> None:
    from stm32daq.daqfile import scan_daq

    window = make_window(tmp_path, 5566)
    try:
        assert window.start_demo()
        window.format_combo.setCurrentIndex(window.format_combo.findData("daq"))
        assert window.session.capture_format == "daq"
        window.act_record.trigger()
        assert window.session.recording
        assert wait_until(qapp, lambda: window.session.folder is not None)
        folder = window.session.folder
        time.sleep(0.2)
        qapp.processEvents()
        window.act_record.trigger()
        assert not window.session.recording
        assert (folder / "data.daq").exists()
        assert not (folder / "data.csv").exists()
        meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
        assert meta["format"] == "daq"
        assert meta["status"] == "complete"
        assert len(scan_daq(folder / "data.daq").blocks) > 0
    finally:
        window.close()

from __future__ import annotations

from dataclasses import replace
from datetime import datetime
from pathlib import Path

import pytest
from PySide6.QtCore import QPointF, Qt

from stm32daq.gui import viewer as viewer_module
from stm32daq.gui.viewer import CaptureError, ViewerWindow, open_capture
from stm32daq.recorder import CsvSink, DaqSink
from support import make_block


def _meta() -> dict:
    return {
        "board": {"address": "127.0.0.1", "channels": 3, "rate_hz": 10000, "frames": 40},
        "channels": [
            {
                "index": 0,
                "name": "A0",
                "display_name": "Pump inlet",
                "unit": "V",
                "scale_uv": 811,
                "format": {"scale": 0.01, "offset": -2.0, "unit": "bar", "decimals": 2},
                "format_source": "override",
                "logged": True,
            },
            {
                "index": 1,
                "name": "A1",
                "display_name": "Bearing",
                "unit": "V",
                "scale_uv": 811,
                "format": {"scale": 0.000811, "offset": 0.0, "unit": "V", "decimals": 3},
                "format_source": "default",
                "logged": False,
            },
            {
                "index": 2,
                "name": "A2",
                "display_name": "Valve",
                "unit": "V",
                "scale_uv": 811,
                "format": {"scale": 0.5, "offset": 1.0, "unit": "mA", "decimals": 1},
                "format_source": "override",
                "logged": True,
            },
        ],
        "run": {"name": "viewer-run", "operator": "bench", "note": "test"},
        "started_at": "2026-12-21T12:00:00+08:00",
        "status": "recording",
        "csv": {
            "columns": ["time_s", "sequence", "frame", "tick", "A0", "A2", "DIO"],
            "indices": [0, 2],
        },
        "counts": {},
    }


def _blocks(count: int = 50):
    for index in range(count):
        block = replace(
            make_block(sequence=index, timestamp_ms=1000 + index * 4, frames=40, channels=3),
            dio=tuple(0x10 + index for _ in range(40)),
            sync_tick=100 + index * 40 + 39,
        )
        yield index, block


def _make_daq_capture(root: Path) -> Path:
    sink = DaqSink(root, flush_interval=0.0)
    sink.open(_meta())
    for index, block in _blocks():
        if index == 0:
            sink.set_anchor(1000, datetime.fromisoformat(_meta()["started_at"]).timestamp())
        sink.write(index * 0.004, block)
    sink.event(0.05, "mark test event")
    folder = sink.folder
    assert folder is not None
    sink.close({"status": "complete", "counts": {"frames": 2000}})
    return folder


def _make_csv_capture(root: Path) -> Path:
    sink = CsvSink(root, flush_interval=0.0)
    sink.open(_meta())
    for index, block in _blocks(count=5):
        sink.write(index * 0.004, block)
    sink.event(0.01, "csv event")
    folder = sink.folder
    assert folder is not None
    sink.close({"status": "complete", "counts": {"frames": 200}})
    return folder


def test_viewer_opens_daq_capture_and_navigates(qapp, tmp_path: Path) -> None:
    folder = _make_daq_capture(tmp_path)
    window = ViewerWindow(folder)
    try:
        document = window.document
        assert document is not None and document.format == "daq"
        assert document.names == ("A0", "A2")
        assert document.display_names == ("Pump inlet", "Valve")
        assert document.formats[0].unit == "bar"
        assert document.formats[1].unit == "mA"
        assert document.frame_count == 2000
        assert window.channel_table.rowCount() == 2
        assert window.channel_table.item(0, 2).text() == "Pump inlet"
        assert window.channel_table.item(1, 2).text() == "Valve"
        assert window.channel_table.item(0, 3).text() == "bar"
        assert window.channel_table.item(1, 3).text() == "mA"
        assert window._curves[0].name() == "Pump inlet"
        assert "mixed units" in window.plot.getAxis("left").labelString()
        assert len(window._curves) == 2
        assert window.times.size > 0
        assert window.values.shape[1] == 2
        assert "Format: DAQ" in window.summary_label.text()
        assert "viewer-run" in window.summary_label.text()
        assert "Board: 127.0.0.1" in window.summary_label.text()
        assert window.event_list.count() == 1
        assert "mark test event" in window.event_list.item(0).text()
        assert window._bottom_axis.wall_anchor == datetime.fromisoformat(_meta()["started_at"]).timestamp()
        assert window.start_spin.isEnabled()
        assert window._curves[0].getOriginalDataset()[0] is not None
        assert len(window._curves[0].getOriginalDataset()[0]) > 0

        # Hide one channel: its curve is cleared.
        item = window.channel_table.item(0, 0)
        item.setCheckState(Qt.Unchecked)
        dataset = window._curves[0].getOriginalDataset()
        assert dataset is None or dataset[0] is None or len(dataset[0]) == 0
        item.setCheckState(Qt.Checked)
        assert window._curves[0].getOriginalDataset()[0] is not None

        # Navigate a short window, step forward, then fit the whole capture.
        window.window_spin.setValue(0.05)
        window.start_spin.setValue(0.0)
        window._load_from_controls()
        assert window.times.size > 0
        assert window.times[-1] <= 0.051
        window._step_window(1)
        assert window.start_spin.value() == pytest.approx(0.05, abs=1e-3)
        assert window.times[0] >= 0.049
        window._fit_all()
        assert window.times.size == 2000

        # Cursor readout shows local datetime and fills the per-channel values.
        view = window.plot.getViewBox()
        view_range = view.viewRange()
        mid_x = float(window.times[len(window.times) // 2])
        mid_y = 0.5 * (view_range[1][0] + view_range[1][1])
        point = view.mapViewToScene(QPointF(mid_x, mid_y))
        window._on_mouse_moved(point)
        assert "2026-12-21" in window.cursor_label.text()
        assert "(t=" in window.cursor_label.text()
        value_text = window.channel_table.item(0, 4).text()
        assert value_text.endswith(" bar") and value_text != "-"
        assert window.channel_table.item(1, 4).text().endswith(" mA")

        # Raw counts toggle switches both plot/table labels and cursor values.
        window.raw_check.setChecked(True)
        assert window._raw_mode is True
        assert window.channel_table.item(0, 3).text() == "counts"
        assert window.channel_table.item(1, 3).text() == "counts"
        window._on_mouse_moved(point)
        assert window.channel_table.item(0, 4).text().lstrip("-").isdigit()
        window.raw_check.setChecked(False)
        assert window.channel_table.item(0, 3).text() == "bar"

        # Event click loads a range around the event time.
        window.event_list.itemClicked.emit(window.event_list.item(0))
        assert window.times.size > 0
    finally:
        window.close()


def test_viewer_opens_csv_and_direct_daq_file_paths(qapp, tmp_path: Path) -> None:
    csv_folder = _make_csv_capture(tmp_path)
    daq_folder = _make_daq_capture(tmp_path / "daqroot")
    csv_window = ViewerWindow(csv_folder / "data.csv")
    try:
        assert csv_window.document is not None
        assert csv_window.document.format == "csv"
        assert csv_window.document.names == ("A0", "A2")
        assert csv_window.times.size == 200
        assert csv_window.event_list.count() == 1
    finally:
        csv_window.close()

    daq_window = ViewerWindow(daq_folder / "data.daq")
    try:
        assert daq_window.document is not None
        assert daq_window.document.format == "daq"
        assert daq_window.document.folder == daq_folder
        assert daq_window.times.size == 2000
        # Legend toggle and menu actions are available.
        assert not daq_window.act_legend.isChecked()
        daq_window.act_legend.trigger()
        assert daq_window._show_legend is True
        assert daq_window._legend.isVisible()
        assert daq_window.act_exit.shortcut().toString() == "Ctrl+Q"
    finally:
        daq_window.close()

    invalid = ViewerWindow()
    try:
        assert invalid.open_path(tmp_path / "missing") is False
        with pytest.raises(CaptureError):
            open_capture(tmp_path / "missing")
    finally:
        invalid.close()


def test_viewer_window_opens_from_main_window_file_action(qapp, tmp_path: Path) -> None:
    from stm32daq.gui.config import AppConfig
    from stm32daq.gui.main_window import MainWindow

    folder = _make_daq_capture(tmp_path)
    main = MainWindow(
        AppConfig(board="127.0.0.1", capture_root=str(tmp_path)),
        control_port=0,
        data_port=5680,
    )
    try:
        assert main.act_open_capture.shortcut().toString() == "Ctrl+Shift+O"
        main._open_capture_viewer(folder)
        assert len(main._viewer_windows) == 1
        viewer = main._viewer_windows[0]
        assert isinstance(viewer, ViewerWindow)
        assert viewer.document is not None and viewer.document.format == "daq"
        viewer.close()
        qapp.processEvents()
        assert main._viewer_windows == []
    finally:
        main.close()


def test_cli_view_smoke_opens_daq_capture(qapp, tmp_path: Path) -> None:
    from stm32daq import cli

    folder = _make_daq_capture(tmp_path)
    assert cli.main(["view", str(folder), "--smoke", "0.05"]) == 0


def test_gui_recording_saves_display_name_and_calculation_for_viewer(
    qapp, tmp_path: Path
) -> None:
    import time

    from stm32daq.gui.config import AppConfig
    from stm32daq.gui.main_window import MainWindow

    window = MainWindow(
        AppConfig(board="127.0.0.1", capture_root=str(tmp_path)),
        control_port=0,
        data_port=5681,
    )
    try:
        assert window.start_demo()
        window.config.channel_names["A0"] = "Pump inlet"
        window._apply_channel_name(0)
        window._sync_session_channel_display()
        window.config.channel_formats["A0"] = {
            "scale": 0.01,
            "offset": -2.0,
            "unit": "bar",
            "decimals": 2,
        }
        window._sync_session_channel_display()
        assert window.start_recording("saved-display", operator="alex", note="meta")
        deadline = time.monotonic() + 4.0
        while time.monotonic() < deadline:
            qapp.processEvents()
            if window.session.folder is not None and window._last_block is not None:
                break
            time.sleep(0.01)
        time.sleep(0.15)
        qapp.processEvents()
        folder = window.session.folder
        assert folder is not None
        summary = window._stop_recording()
        assert summary["status"] == "complete"
        meta = __import__("json").loads((folder / "meta.json").read_text(encoding="utf-8"))
        first = meta["channels"][0]
        assert first["name"] == "A0"
        assert first["display_name"] == "Pump inlet"
        assert first["format"] == {
            "scale": 0.01,
            "offset": -2.0,
            "unit": "bar",
            "decimals": 2,
        }
        assert first["format_source"] == "override"
        second = meta["channels"][1]
        assert second["name"] == "A1"
        assert second["display_name"] == "A1"
        assert second["format_source"] == "default"
        assert second["format"]["unit"] == "V"

        viewer = ViewerWindow(folder)
        try:
            assert viewer.document is not None
            assert viewer.document.names[0] == "A0"
            assert viewer.document.display_names[0] == "Pump inlet"
            assert viewer.document.formats[0].unit == "bar"
            assert viewer.channel_table.item(0, 2).text() == "Pump inlet"
            assert viewer.channel_table.item(0, 3).text() == "bar"
        finally:
            viewer.close()
    finally:
        window.close()


def test_viewer_legacy_metadata_falls_back_to_board_defaults(qapp, tmp_path: Path) -> None:
    meta = _meta()
    for channel in meta["channels"]:
        channel.pop("display_name", None)
        channel.pop("format", None)
        channel.pop("format_source", None)
    sink = CsvSink(tmp_path, flush_interval=0.0)
    sink.open(meta)
    for index, block in _blocks(count=2):
        sink.write(index * 0.004, block)
    folder = sink.folder
    assert folder is not None
    sink.close({"status": "complete", "counts": {"frames": 80}})
    viewer = ViewerWindow(folder)
    try:
        assert viewer.document is not None
        assert viewer.document.names == ("A0", "A2")
        assert viewer.document.display_names == ("A0", "A2")
        assert viewer.document.formats[0].unit == "V"
        assert viewer.channel_table.item(0, 2).text() == "A0"
        assert viewer.channel_table.item(0, 3).text() == "V"
        # Default descriptor conversion is applied unless Raw counts is chosen.
        assert "value" in viewer.plot.getAxis("left").labelString()
    finally:
        viewer.close()

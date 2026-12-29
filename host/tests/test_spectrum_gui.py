from __future__ import annotations

import math
import time
from dataclasses import replace

import numpy as np
import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QPushButton

from stm32spectrum import protocol as p
from stm32spectrum import spectrum_compensation as compensation_io
from stm32spectrum import spectrum_project as sp
from stm32spectrum import spectrum_waterfall as wf
from stm32spectrum.gui import spectrum_app
from stm32spectrum.gui.spectrum_hf_window import HF_PROFILES, SpectrumHFWindow
from stm32spectrum.gui.spectrum_window import SpectrumWindow, format_frequency_hz
from stm32spectrum.pidlock import LockError
from stm32spectrum.spectrum_client import SpectrumClientStats, SpectrumFrame
from stm32spectrum.spectrum_math import db_to_code


def make_frame(
    *,
    frame_seq: int = 1,
    rate: int = 100000,
    fft_size: int = 4096,
    window: str = "hann",
    avg: int = 4,
    ch0_peak_db: float = -6.0,
    ch1_peak_db: float = -12.0,
    phase_deg: float | None = None,
) -> SpectrumFrame:
    bins = fft_size // 2 + 1
    mag0 = [0] * bins
    mag1 = [0] * bins
    peak_bin = 205 if fft_size == 4096 else max(2, bins // 5)
    mag0[peak_bin] = db_to_code(ch0_peak_db)
    mag1[peak_bin] = db_to_code(ch1_peak_db)
    # Small harmonic so THD is nonzero.
    harm = peak_bin * 2
    if harm < bins:
        mag0[harm] = db_to_code(ch0_peak_db - 40.0)
        mag1[harm] = db_to_code(ch1_peak_db - 40.0)
    phase = (
        tuple([int(round(phase_deg * 100.0))] * bins)
        if phase_deg is not None
        else None
    )
    return SpectrumFrame(
        frame_seq=frame_seq,
        timestamp_ms=1000,
        sample_rate_hz=rate,
        fft_size=fft_size,
        bins=bins,
        window=window,
        avg=avg,
        sync_tick=1234,
        mag_ch0=tuple(mag0),
        mag_ch1=tuple(mag1),
        phase_centideg=phase,
        received_at=time.time(),
    )


class FakeSpectrumClient:
    def __init__(self, board: str = "127.0.0.1") -> None:
        self.board = board
        self.control_port = 5000
        self.data_port = 5001
        self.subscribers: list = []
        self.commands: list[str] = []
        self.config: dict = {}
        self.started = False
        self.closed = False
        self.fail_configure = False
        self.connect_error: Exception | None = None

    def subscribe(self, callback) -> None:
        self.subscribers.append(callback)

    def unsubscribe(self, callback) -> None:
        if callback in self.subscribers:
            self.subscribers.remove(callback)

    def connect(self):
        if self.connect_error is not None:
            raise self.connect_error
        self.commands.append("HELLO")
        return p.parse_hello(
            "HELLO stm32-spectrum fw=1.2.0 proto=8 ch=2 frames=256 rate=100000 "
            "dio=0 board=127.0.0.1 up=1s format=raw fft=4096 window=hann "
            "avg=4 fps=15 bins=2049 raw=1 spectrum=1\n"
            "CH 0 CH0 V 811\nCH 1 CH1 V 811\nCHEND"
        )

    def configure(self, **kwargs):
        self.commands.append("CONFIGURE")
        if self.fail_configure:
            raise RuntimeError("ERR FFT BUSY")
        self.config = dict(kwargs)
        return ["OK FORMAT spectrum"]

    def command(self, command: str):
        self.commands.append(command)
        if command.startswith("HELLO"):
            return self.connect()
        return "OK " + command.split()[0]

    def start(self) -> str:
        self.commands.append("START")
        self.started = True
        return "OK START 127.0.0.1:5001"

    def stop(self) -> str:
        self.commands.append("STOP")
        self.started = False
        return "OK STOP"

    def close(self) -> None:
        self.closed = True
        self.commands.append("CLOSE")

    def snapshot(self) -> SpectrumClientStats:
        return SpectrumClientStats(
            packets=18,
            frames=2,
            invalid=0,
            lost=0,
            dropped_frames=0,
            pps=45.0,
            fps=15.0,
            sample_rate_hz=100000,
            fft_size=4096,
            bins=2049,
            window="hann",
            avg=4,
            silent_s=0.01,
            connected=True,
        )


@pytest.fixture()
def fake_client() -> FakeSpectrumClient:
    return FakeSpectrumClient()


@pytest.fixture()
def window(qapp, fake_client: FakeSpectrumClient):
    win = SpectrumWindow(client=fake_client)
    win.resize(1100, 700)
    yield win
    win.close()
    qapp.processEvents()


def test_window_ingests_frame_and_updates_plot_peak_waterfall(
    window: SpectrumWindow, qapp
) -> None:
    frame = make_frame()
    window.ingest_frame(frame)
    qapp.processEvents()

    x, y0 = window.curve0.getData()
    _x, y1 = window.curve1.getData()
    assert len(x) == 2049
    assert abs(y0[205] - (-6.0)) < 0.01
    assert abs(y1[205] - (-12.0)) < 0.01
    assert x[1] - x[0] == pytest.approx(100000 / 4096)
    assert "CH0:" in window.peak_label.text()
    assert "5.005" in window.peak_label.text()
    assert "-6.00 dBFS" in window.peak_label.text()
    assert "-12.00 dBFS" in window.peak_label.text()
    assert "THD" in window.peak_label.text()
    window._update_cursor(5004.88)
    assert "5.005 kHz" in window.cursor_label.text()
    assert "CH0 -6.00 dBFS" in window.cursor_label.text()
    assert "CH1 -12.00 dBFS" in window.cursor_label.text()
    assert window._waterfall[-1, 205] == pytest.approx(-6.0)
    assert window.waterfall_img.image.shape == (1, 2049)

    # CH1 visibility hides only CH1.
    window.ch1_check.setChecked(False)
    qapp.processEvents()
    assert window.curve1.isVisible() is False
    assert window.curve0.isVisible() is True
    window.ch1_check.setChecked(True)
    qapp.processEvents()
    assert window.curve1.isVisible() is True


def test_display_options_scale_span_log_and_waterfall_channel(
    window: SpectrumWindow, qapp
) -> None:
    window.ingest_frame(make_frame())
    qapp.processEvents()

    # dBc normalizes each channel to its own peak.
    window.amp_combo.setCurrentText("dBc")
    qapp.processEvents()
    _x, y0 = window.curve0.getData()
    _x, y1 = window.curve1.getData()
    assert float(np.max(y0[1:])) == pytest.approx(0.0, abs=0.02)
    assert float(np.max(y1[1:])) == pytest.approx(0.0, abs=0.02)
    window.amp_combo.setCurrentText("dBFS")
    qapp.processEvents()

    # Frequency range selection changes visible x range (e.g. 10-50 kHz).
    window.freq_start_spin.setValue(10.0)
    window.freq_stop_spin.setValue(50.0)
    qapp.processEvents()
    x_range, _y_range = window.plot.viewRange()
    assert x_range[0] == pytest.approx(10000.0, rel=0.01)
    assert x_range[1] == pytest.approx(50000.0, rel=0.01)
    waterfall_range, _ = window.waterfall_plot.viewRange()
    assert waterfall_range[0] == pytest.approx(10000.0, rel=0.01)
    assert waterfall_range[1] == pytest.approx(50000.0, rel=0.01)

    # Log frequency drops DC bin and toggles PlotItem log mode.
    window.log_check.setChecked(True)
    qapp.processEvents()
    x, _y = window.curve0.getData()
    assert len(x) == 2048
    assert window.plot.getPlotItem().getAxis("bottom").logMode is True
    window.log_check.setChecked(False)
    qapp.processEvents()

    # Waterfall channel selection applies to the next frame.
    window.waterfall_combo.setCurrentIndex(1)
    window.ingest_frame(make_frame(frame_seq=2))
    qapp.processEvents()
    assert window._waterfall[-1, 205] == pytest.approx(-12.0)


def test_analyzer_controls_apply_restarts_and_error_is_visible(
    window: SpectrumWindow, fake_client: FakeSpectrumClient, qapp
) -> None:
    window.fft_combo.setCurrentIndex(window.fft_combo.findData(2048))
    window.window_combo.setCurrentIndex(window.window_combo.findData("flattop"))
    window.avg_spin.setValue(8)
    window.fps_spin.setValue(10)
    window.rate_combo.setCurrentIndex(window.rate_combo.findData(500000))

    window._streaming = True
    window.apply_config()
    qapp.processEvents()
    assert fake_client.config == {
        "rate": 500000,
        "fft_size": 2048,
        "window": "flattop",
        "avg": 8,
        "fps": 10,
    }
    assert fake_client.commands[:3] == ["STOP", "CONFIGURE", "START"]
    assert window._streaming is True
    assert "Config applied" in window.status_label.text()

    fake_client.fail_configure = True
    window.apply_config()
    qapp.processEvents()
    assert "Config error" in window.status_label.text()
    assert "ERR FFT BUSY" in window.status_label.text()
    assert window._streaming is False


def test_connect_board_configures_and_starts(
    window: SpectrumWindow, fake_client: FakeSpectrumClient, qapp
) -> None:
    window.connect_board()
    qapp.processEvents()
    assert fake_client.commands == ["HELLO", "CONFIGURE", "START"]
    assert fake_client.config["fft_size"] == 4096
    assert fake_client.config["window"] == "hann"
    assert window._streaming is True
    assert "Connected to 127.0.0.1" in window.status_label.text()

    fake_client.connect_error = RuntimeError("no reply from 127.0.0.1:5000")
    window.connect_board()
    qapp.processEvents()
    assert window._streaming is False
    assert "Connection error" in window.status_label.text()
    assert "no reply" in window.status_label.text()


def test_magnitude_traces_export_csv_and_screenshot(
    window: SpectrumWindow, qapp, tmp_path, monkeypatch
) -> None:
    window.ingest_frame(make_frame(ch0_peak_db=-6.0, ch1_peak_db=-12.0))
    window.diff_check.setChecked(True)
    window.ratio_check.setChecked(True)
    qapp.processEvents()
    _x, diff_y = window.diff_curve.getData()
    _x, ratio_y = window.ratio_curve.getData()
    assert diff_y[205] == pytest.approx(-6.0, abs=0.02)
    assert ratio_y[205] == pytest.approx(-6.0, abs=0.02)
    assert window.diff_curve.isVisible() is True
    assert window.ratio_curve.isVisible() is True

    text = window.build_export_csv(window._last_frame)
    assert "# sample_rate_hz=100000" in text
    assert "# fft_size=4096" in text
    assert "# window=hann" in text
    assert "# avg=4" in text
    assert "# frame_seq=1" in text
    rows = [line for line in text.splitlines() if not line.startswith("#")]
    assert rows[0] == (
        "frequency_hz,ch0_dbfs,ch1_dbfs,ch1_minus_ch0_db,"
        "ch1_over_ch0_db,phase_deg,max_hold_dbfs,min_hold_dbfs,avg_dbfs"
    )
    assert len(rows) == 2050
    fields = rows[206].split(",")
    assert float(fields[0]) == pytest.approx(205 * 100000 / 4096, abs=1e-3)
    assert float(fields[1]) == pytest.approx(-6.0, abs=0.02)
    assert float(fields[2]) == pytest.approx(-12.0, abs=0.02)
    assert float(fields[3]) == pytest.approx(-6.0, abs=0.04)
    assert float(fields[4]) == pytest.approx(-6.0, abs=0.04)
    assert fields[5] == ""
    assert float(fields[6]) == pytest.approx(-6.0, abs=0.02)
    assert float(fields[7]) == pytest.approx(-6.0, abs=0.02)
    assert float(fields[8]) == pytest.approx(-6.0, abs=0.02)

    csv_path = tmp_path / "frame.csv"
    window.export_csv(csv_path)
    assert csv_path.exists() and csv_path.stat().st_size > 0
    png_path = tmp_path / "spectrum.png"
    window.save_screenshot(png_path)
    assert png_path.exists() and png_path.stat().st_size > 0

    from stm32spectrum.gui import spectrum_window as sw

    bad_path = tmp_path / "missing_dir" / "frame.csv"
    monkeypatch.setattr(
        sw.QFileDialog, "getSaveFileName", lambda *args, **kwargs: (str(bad_path), "")
    )
    window._on_export_csv()
    assert "Export error" in window.status_label.text()


def test_legend_toggle(window: SpectrumWindow, qapp) -> None:
    parent_item = window.legend_item.parentItem()
    assert window.legend_check.isChecked() is False
    assert window.legend_item.isVisibleTo(parent_item) is False
    window.legend_check.setChecked(True)
    qapp.processEvents()
    assert window.legend_item.isVisibleTo(parent_item) is True
    window.legend_check.setChecked(False)
    qapp.processEvents()
    assert window.legend_item.isVisibleTo(parent_item) is False


def test_default_and_auto_controls(window: SpectrumWindow, qapp) -> None:
    window._select_combo_data(window.rate_combo, 500000)
    window._select_combo_data(window.fft_combo, 2048)
    window._select_combo_data(window.window_combo, "flattop")
    window.avg_spin.setValue(8)
    window.fps_spin.setValue(10)
    window.amp_combo.setCurrentText("dBc")
    window.log_check.setChecked(True)
    window.legend_check.setChecked(True)
    window.freq_start_spin.setValue(10.0)
    window.freq_stop_spin.setValue(40.0)
    window.diff_check.setChecked(True)
    window.max_check.setChecked(True)
    window.avg_check.setChecked(True)
    window.avg_frames_spin.setValue(4)
    window.ingest_frame(make_frame())
    window.add_marker_at_bin(205)

    window.default_btn.click()
    assert "Defaults restored" in window.status_label.text()
    qapp.processEvents()
    assert window.selected_config() == {
        "rate": 100000,
        "fft_size": 4096,
        "window": "hann",
        "avg": 4,
        "fps": 15,
    }
    assert window.amp_combo.currentText() == "dBFS"
    assert window.log_check.isChecked() is False
    assert window.legend_check.isChecked() is False
    assert window.cursor_check.isChecked() is True
    assert window.freq_start_spin.value() == pytest.approx(0.0)
    assert window.freq_stop_spin.value() == pytest.approx(50.0)
    assert window.diff_check.isChecked() is False
    assert window.max_check.isChecked() is False
    assert window.avg_check.isChecked() is False
    assert window.avg_frames_spin.value() == 16
    assert window._markers == []
    assert window._trace_accumulators[0].frames == 0

    window.ingest_frame(make_frame(ch0_peak_db=-6.0))
    window.freq_start_spin.setValue(10.0)
    window.freq_stop_spin.setValue(25.0)
    window.plot.setYRange(-120, 5, padding=0)
    window.auto_btn.click()
    assert "Auto scale" in window.status_label.text()
    qapp.processEvents()
    _x_range, y_range = window.plot.viewRange()
    assert y_range[0] >= -120.0
    assert y_range[1] <= 5.0
    assert y_range[0] <= -6.0 <= y_range[1]
    assert window.freq_start_spin.value() == pytest.approx(0.0)
    assert window.freq_stop_spin.value() == pytest.approx(50.0)


def test_cursor_crosshair_and_view_toggles(window: SpectrumWindow, qapp) -> None:
    window.ingest_frame(make_frame(ch0_peak_db=-6.0, ch1_peak_db=-12.0))
    window._update_cursor(205 * 100000 / 4096, view_x=205 * 100000 / 4096)
    qapp.processEvents()
    assert "5.005 kHz" in window.cursor_label.text()
    assert "CH0 -6.00 dBFS" in window.cursor_label.text()
    assert "CH1 -12.00 dBFS" in window.cursor_label.text()
    v_parent = window.cursor_vline.parentItem()
    h_parent = window.cursor_hline.parentItem()
    assert window.cursor_vline.isVisibleTo(v_parent) is True
    assert window.cursor_hline.isVisibleTo(h_parent) is True

    window.cursor_check.setChecked(False)
    qapp.processEvents()
    assert "Cursor: off" in window.cursor_label.text()
    assert window.cursor_vline.isVisibleTo(v_parent) is False
    assert window.cursor_hline.isVisibleTo(h_parent) is False
    window.cursor_check.setChecked(True)
    qapp.processEvents()

    # Hiding marker table/waterfall while keeping only the spectrum view must
    # not break Peak Marker or hide markers on the spectrum.
    window.show_waterfall_check.setChecked(False)
    window.show_markers_check.setChecked(False)
    qapp.processEvents()
    assert window.plot.isHidden() is False
    assert window.waterfall_plot.isHidden() is True
    assert window.marker_table.isHidden() is True
    window._clear_markers()
    window.peak_marker_btn.click()
    qapp.processEvents()
    assert len(window._markers) == 1
    line, label = window._marker_graphics[0]
    assert line.isVisibleTo(line.parentItem()) is True
    assert label.isVisibleTo(label.parentItem()) is True
    assert window.marker_table.isHidden() is True

    window.show_spectrum_check.setChecked(False)
    window.show_waterfall_check.setChecked(True)
    window.show_markers_check.setChecked(True)
    qapp.processEvents()
    assert window.plot.isHidden() is True
    assert window.waterfall_plot.isHidden() is False
    assert window.marker_table.isHidden() is False
    window.show_spectrum_check.setChecked(True)
    qapp.processEvents()
    assert window.plot.isHidden() is False
    assert line.isVisibleTo(line.parentItem()) is True


def test_menus_toolbar_frequency_range_and_about(
    window: SpectrumWindow, qapp, monkeypatch
) -> None:
    titles = [action.text().replace("&", "") for action in window.menuBar().actions()]
    assert titles[:4] == ["File", "Setup", "View", "Help"]
    toolbar_buttons = window.toolbar.findChildren(QPushButton)
    for button in (
        window.connect_btn,
        window.stop_btn,
        window.default_btn,
        window.auto_btn,
    ):
        assert button in toolbar_buttons
    assert not window.control_dock.isHidden()

    window.controls_action.setChecked(False)
    qapp.processEvents()
    assert window.control_dock.isHidden() is True
    window.controls_action.setChecked(True)
    qapp.processEvents()
    assert window.control_dock.isHidden() is False

    window.ingest_frame(make_frame())
    window.freq_start_spin.setValue(10.0)
    window.freq_stop_spin.setValue(50.0)
    qapp.processEvents()
    x_range, _ = window.plot.viewRange()
    assert x_range[0] == pytest.approx(10000.0, rel=0.01)
    assert x_range[1] == pytest.approx(50000.0, rel=0.01)
    window.full_span_btn.click()
    qapp.processEvents()
    x_range, _ = window.plot.viewRange()
    assert x_range[0] == pytest.approx(0.0, abs=1.0)
    assert x_range[1] == pytest.approx(50000.0, rel=0.01)

    # View menu actions stay synced with checkboxes.
    window.view_actions["spectrum"].setChecked(False)
    qapp.processEvents()
    assert window.show_spectrum_check.isChecked() is False
    assert window.plot.isHidden() is True
    window.view_actions["spectrum"].setChecked(True)
    qapp.processEvents()
    assert window.plot.isHidden() is False

    from stm32spectrum.gui import spectrum_window as sw

    messages: list[tuple[str, str]] = []
    monkeypatch.setattr(
        sw.QMessageBox,
        "about",
        lambda parent, title, text: messages.append((title, text)),
    )
    window.about_action.trigger()
    assert messages and "STM32-Spectrum" in messages[0][0]
    assert "STM32-Spectrum" in messages[0][1]


def test_marker_table_khz_label_anchor_and_peak_range(
    window: SpectrumWindow, qapp
) -> None:
    window.ingest_frame(make_frame())
    window.add_marker_at_bin(205)
    qapp.processEvents()
    assert window.marker_table.horizontalHeaderItem(2).text() == "Freq"
    assert window.marker_table.horizontalHeaderItem(4).text() == "dFreq"
    assert window.marker_table.item(0, 2).text() == "5.005 kHz"

    # A marker near the right edge anchors its label inside the plot.
    window.add_marker_at_bin(2048)
    qapp.processEvents()
    _line, label = window._marker_graphics[1]
    assert label.anchor[0] == 1.0
    _line_left, label_left = window._marker_graphics[0]
    assert label_left.anchor[0] == 0.0

    # Peak marker searches only within the selected frequency range.
    frame = make_frame(ch0_peak_db=-20.0)
    mags = list(frame.mag_ch0)
    mags[205] = db_to_code(-20.0)
    mags[1024] = db_to_code(-6.0)
    frame = replace(frame, mag_ch0=tuple(mags))
    window._clear_markers()
    window.ingest_frame(frame)
    window.freq_start_spin.setValue(15.0)
    window.freq_stop_spin.setValue(35.0)
    qapp.processEvents()
    window.peak_marker_btn.click()
    qapp.processEvents()
    assert len(window._markers) == 1
    assert window._markers[0]["bin"] == 1024


def test_marker_select_and_delete(window: SpectrumWindow, qapp) -> None:
    window.ingest_frame(make_frame())
    window._clear_markers()
    window.peak_marker_btn.click()
    window.peak_marker_btn.click()
    qapp.processEvents()
    assert len(window._markers) == 2
    assert window.delete_marker_btn.isEnabled() is False

    window.marker_table.selectRow(0)
    qapp.processEvents()
    assert window._selected_marker_index == 0
    assert window.delete_marker_btn.isEnabled() is True
    _line, _label = window._marker_graphics[0]
    assert _line.pen.width() == 2

    window.delete_marker_btn.click()
    qapp.processEvents()
    assert len(window._markers) == 1
    assert window._markers[0]["bin"] == 410
    assert window.marker_table.rowCount() == 1
    assert window.marker_table.item(0, 0).text() == "M1"
    assert window.delete_marker_btn.isEnabled() is False
    assert "Deleted marker M1" in window.status_label.text()


def test_frequency_spin_keyboard_typing_and_rate_limit(
    window: SpectrumWindow, qapp
) -> None:
    assert window.freq_start_spin.keyboardTracking() is False
    assert window.freq_stop_spin.keyboardTracking() is False
    assert window.freq_stop_spin.maximum() == pytest.approx(50.0)
    window._select_combo_data(window.rate_combo, 1000000)
    qapp.processEvents()
    assert window.freq_stop_spin.maximum() == pytest.approx(500.0)
    assert window.freq_stop_spin.value() == pytest.approx(500.0)

    window.freq_stop_spin.setFocus()
    window.freq_stop_spin.lineEdit().selectAll()
    QTest.keyClicks(window.freq_stop_spin, "200")
    QTest.keyClick(window.freq_stop_spin, Qt.Key_Return)
    qapp.processEvents()
    assert window.freq_stop_spin.value() == pytest.approx(200.0)
    x_range, _ = window.plot.viewRange()
    assert x_range[1] == pytest.approx(200000.0, rel=0.01)


def test_format_frequency_auto_units() -> None:
    assert format_frequency_hz(12.34) == "12.3 Hz"
    assert format_frequency_hz(5004.88) == "5.005 kHz"
    assert format_frequency_hz(1_234_567.0) == "1.235 MHz"
    assert format_frequency_hz(-5004.88) == "-5.005 kHz"
    assert format_frequency_hz(5004.88, signed=True) == "+5.005 kHz"


def test_hf_window_single_channel_ui_defaults_and_export(
    qapp, fake_client: FakeSpectrumClient, tmp_path
) -> None:
    win = SpectrumHFWindow(client=fake_client)
    try:
        assert "HF" in win.windowTitle()
        for absent in (
            "ch1_check", "diff_check", "ratio_check",
            "phase_plot", "phase_check", "waterfall_combo", "trace_channel_combo",
        ):
            assert not hasattr(win, absent), absent
        assert win.ch0_check.isChecked() is True
        assert win.current_profile()["id"] == "max54"
        assert win.freq_stop_spin.maximum() == pytest.approx(2700.0)
        assert win.freq_stop_spin.value() == pytest.approx(2700.0)
        assert win.marker_table.horizontalHeaderItem(2).text() == "Freq"

        win.ingest_frame(make_frame(ch0_peak_db=-6.0))
        qapp.processEvents()
        assert "CH0:" in win.peak_label.text()
        assert "CH1" not in win.peak_label.text()
        win._add_peak_marker()
        assert win.marker_table.item(0, 2).text() == "5.005 kHz"
        win._update_cursor(5004.88)
        assert "CH0 -6.00 dBFS" in win.cursor_label.text()

        # Auto frequency units: MHz marker with a 5.4 MSPS HF frame.
        win._clear_markers()
        win.ingest_frame(make_frame(rate=5400000))
        win.add_marker_at_bin(1024)
        qapp.processEvents()
        assert win.marker_table.item(0, 2).text() == "1.350 MHz"

        # Turning off CH0 live shows only Max/Min/Average traces.
        win.max_check.setChecked(True)
        win.ch0_check.setChecked(False)
        qapp.processEvents()
        assert win.curve0.isVisible() is False
        assert win.max_curve.isVisible() is True
        win.ch0_check.setChecked(True)
        qapp.processEvents()
        assert win.curve0.isVisible() is True

        csv_path = tmp_path / "hf.csv"
        win.export_csv(csv_path)
        text = csv_path.read_text(encoding="utf-8")
        assert "# hf_profile=max54" in text
        assert "# mode=triple_interl" in text
        assert "frequency_hz,ch0_dbfs,max_hold_dbfs,min_hold_dbfs,avg_dbfs" in text
    finally:
        win.close()
        qapp.processEvents()


def test_hf_marker_select_and_delete(qapp, fake_client) -> None:
    win = SpectrumHFWindow(client=fake_client)
    try:
        win.ingest_frame(make_frame())
        win.add_marker_at_bin(205)
        win.add_marker_at_bin(410)
        qapp.processEvents()
        assert len(win._markers) == 2
        win.marker_table.selectRow(1)
        qapp.processEvents()
        assert win._selected_marker_index == 1
        win.delete_marker_btn.click()
        qapp.processEvents()
        assert len(win._markers) == 1
        assert win._markers[0]["bin"] == 205
        assert win.marker_table.rowCount() == 1
        assert win.delete_marker_btn.isEnabled() is False
    finally:
        win.close()
        qapp.processEvents()


def test_hf_window_profiles_ranges_and_apply_commands(qapp, fake_client) -> None:
    win = SpectrumHFWindow(client=fake_client)
    try:
        expected_modes = ["triple_interl", "dual_interl", "dual_interl", "triple_interl"]
        expected_clocks = [216, 216, 144, 144]
        expected_rates = [5400000, 3600000, 4800000, 7200000]
        expected_nyq = [2700.0, 1800.0, 2400.0, 3600.0]
        for idx in range(len(HF_PROFILES)):
            win.profile_combo.setCurrentIndex(idx)
            qapp.processEvents()
            assert win.freq_stop_spin.maximum() == pytest.approx(expected_nyq[idx])
            assert win.freq_stop_spin.value() == pytest.approx(expected_nyq[idx])
            assert win._nyquist_khz() == pytest.approx(expected_nyq[idx])
        win.profile_combo.setCurrentIndex(3)
        win._select_combo_data(win.fft_combo, 2048)
        win._select_combo_data(win.window_combo, "flattop")
        win._select_combo_data(win.res_combo, 10)
        win.avg_spin.setValue(8)
        win.fps_spin.setValue(10)
        win.apply_config()
        commands = fake_client.commands
        assert commands[:9] == [
            "ADCMODE triple_interl",
            "CLOCK 144",
            "RES 10",
            "FORMAT SPECTRUM",
            "RATE 7200000",
            "FFT 2048",
            "WINDOW flattop",
            "AVG 8",
            "FPS 10",
        ]
        assert "HF applied" in win.status_label.text()
        assert "mode=triple_interl" in win.status_label.text()
        assert "rate=7200000" in win.status_label.text()
    finally:
        win.close()
        qapp.processEvents()


def test_waterfall_image_uses_row_major(window: SpectrumWindow, qapp) -> None:
    window.ingest_frame(make_frame())
    qapp.processEvents()
    assert window.waterfall_img.axisOrder == "row-major"
    assert window.waterfall_img.image.shape == (1, 2049)
    assert window.waterfall_plot.getAxis("bottom").labelText == "Frequency"
    assert window.waterfall_plot.getAxis("left").labelText == "History"


def test_peak_marker_cycles_to_next_highest_peak(window: SpectrumWindow, qapp) -> None:
    frame = make_frame()
    window.ingest_frame(frame)
    window.peak_marker_btn.click()
    qapp.processEvents()
    assert len(window._markers) == 1
    assert window._markers[0]["bin"] == 205
    assert float(window.marker_table.item(0, 3).text()) == pytest.approx(-6.0, abs=0.02)

    window.peak_marker_btn.click()
    qapp.processEvents()
    assert len(window._markers) == 2
    # Harmonic at bin 410 (-46 dBFS) is the next-highest local peak.
    assert window._markers[1]["bin"] == 410
    assert float(window.marker_table.item(1, 3).text()) == pytest.approx(-46.0, abs=0.1)
    assert float(window.marker_table.item(1, 5).text()) == pytest.approx(-40.0, abs=0.1)


def test_markers_peak_delta_and_clear(window: SpectrumWindow, qapp) -> None:
    window.ingest_frame(make_frame())
    window._add_peak_marker()
    qapp.processEvents()
    assert len(window._markers) == 1
    assert window.marker_table.rowCount() == 1
    assert window.marker_table.item(0, 0).text() == "M1"
    assert window.marker_table.item(0, 1).text() == "CH0"
    assert float(window.marker_table.item(0, 3).text()) == pytest.approx(-6.0, abs=0.02)
    assert window.marker_table.item(0, 4).text() == "--"
    assert "M1 CH0" in window._marker_graphics[0][1].toPlainText()

    window.trace_channel_combo.setCurrentIndex(1)
    window.add_marker_at_bin(205)
    qapp.processEvents()
    assert window.marker_table.rowCount() == 2
    assert window.marker_table.item(1, 1).text() == "CH1"
    assert float(window.marker_table.item(1, 3).text()) == pytest.approx(-12.0, abs=0.02)
    assert window.marker_table.item(1, 4).text() == "0.0 Hz"
    assert float(window.marker_table.item(1, 5).text()) == pytest.approx(-6.0, abs=0.04)
    assert any(
        line.startswith("# marker M2") and "delta_db=" in line
        for line in window.build_export_csv(window._last_frame).splitlines()
    )

    window.add_marker_at_freq(5004.88)
    assert len(window._markers) == 3
    window._clear_markers()
    qapp.processEvents()
    assert window._markers == []
    assert window.marker_table.rowCount() == 0
    assert window._marker_graphics == []


def test_max_min_hold_and_average_traces(window: SpectrumWindow, qapp) -> None:
    window.ingest_frame(make_frame(ch0_peak_db=-6.0))
    window.ingest_frame(make_frame(frame_seq=2, ch0_peak_db=-12.0))
    qapp.processEvents()
    acc = window._trace_accumulators[0]
    assert acc.frames == 2
    assert acc.max_hold[205] == pytest.approx(-6.0, abs=0.02)
    assert acc.min_hold[205] == pytest.approx(-12.0, abs=0.02)
    expected = 10.0 * math.log10((10 ** (-6.0 / 10) + 10 ** (-12.0 / 10)) / 2.0)
    assert acc.avg[205] == pytest.approx(expected, abs=0.02)

    window.max_check.setChecked(True)
    window.min_check.setChecked(True)
    window.avg_check.setChecked(True)
    qapp.processEvents()
    _x, max_y = window.max_curve.getData()
    _x, min_y = window.min_curve.getData()
    _x, avg_y = window.avg_curve.getData()
    assert max_y[205] == pytest.approx(-6.0, abs=0.02)
    assert min_y[205] == pytest.approx(-12.0, abs=0.02)
    assert avg_y[205] == pytest.approx(expected, abs=0.02)
    assert window.max_curve.isVisible()
    assert window.min_curve.isVisible()
    assert window.avg_curve.isVisible()

    window.avg_frames_spin.setValue(1)
    qapp.processEvents()
    assert window._trace_accumulators[0].avg_frames == 1
    assert window._trace_accumulators[1].avg_frames == 1
    window.clear_traces_btn.click()
    qapp.processEvents()
    assert window._trace_accumulators[0].frames == 0
    assert window.max_curve.isVisible() is False


def test_phase_plot_cursor_and_v8_hidden(
    window: SpectrumWindow, qapp, tmp_path
) -> None:
    window.ingest_frame(make_frame(phase_deg=90.0))
    qapp.processEvents()
    assert window._has_phase is True
    assert window.phase_plot.isHidden() is False
    _x, phase_y = window.phase_curve.getData()
    assert phase_y[205] == pytest.approx(90.0 + 0.0, abs=0.01)
    assert np.isnan(phase_y[0])
    assert "+90.00°" in window.peak_label.text()
    window._update_cursor(205 * 100000 / 4096)
    assert "+90.00°" in window.cursor_label.text()
    rows = [
        line
        for line in window.build_export_csv(window._last_frame).splitlines()
        if not line.startswith("#")
    ]
    assert rows[206].split(",")[5] == "90.00"

    window.phase_check.setChecked(False)
    qapp.processEvents()
    assert window.phase_plot.isHidden() is True
    window.phase_check.setChecked(True)
    qapp.processEvents()
    assert window.phase_plot.isHidden() is False

    window.ingest_frame(make_frame(frame_seq=2))
    qapp.processEvents()
    assert window._has_phase is False
    assert window.phase_plot.isHidden() is True
    assert "phase" not in window.peak_label.text()


def test_status_refresh_and_close_cleanup(
    window: SpectrumWindow, fake_client: FakeSpectrumClient, qapp
) -> None:
    window._refresh_status()
    text = window.status_label.text()
    assert "frames=2" in text
    assert "ppf=45.0" in text
    assert "fps=15.0" in text
    assert "connected" in text

    window.close()
    qapp.processEvents()
    assert fake_client.subscribers == []
    assert fake_client.commands[-1] == "STOP"


def test_quick_toolbar_buttons_sync_production(window: SpectrumWindow, qapp) -> None:
    assert window.peak_marker_toolbar_btn.text() == "Peak marker"
    assert window.ch0_display_btn.text() == "CH0"
    assert window.ch1_display_btn.text() == "CH1"
    assert window.ref_display_btn.isEnabled() is False
    window.ingest_frame(make_frame())
    qapp.processEvents()

    window.ch1_display_btn.click()
    qapp.processEvents()
    assert window.ch1_check.isChecked() is False
    assert window.curve1.isVisible() is False
    window.ch1_check.setChecked(True)
    qapp.processEvents()
    assert window.ch1_display_btn.isChecked() is True

    window.waterfall_view_btn.click()
    qapp.processEvents()
    assert window.show_waterfall_check.isChecked() is False
    assert window.waterfall_plot.isHidden() is True
    window.show_waterfall_check.setChecked(True)
    assert window.waterfall_view_btn.isChecked() is True
    window.phase_view_btn.click()
    assert window.phase_check.isChecked() is False
    window.phase_check.setChecked(True)
    window.markers_view_btn.click()
    assert window.show_markers_check.isChecked() is False
    window.show_markers_check.setChecked(True)
    window.spectrum_view_btn.click()
    assert window.show_spectrum_check.isChecked() is False
    window.show_spectrum_check.setChecked(True)

    window.max_hold_btn.click()
    qapp.processEvents()
    assert window.max_check.isChecked() is True
    window.min_check.setChecked(True)
    qapp.processEvents()
    assert window.min_hold_btn.isChecked() is True

    window.peak_marker_toolbar_btn.click()
    qapp.processEvents()
    assert len(window._markers) == 1
    assert window._markers[0]["channel"] == 0

    window.set_channel_names({"ch0": "DUT", "ch1": "Monitor", "ref0": "Golden"})
    assert window.ch0_display_btn.text() == "DUT"
    assert window.ch1_display_btn.text() == "Monitor"
    assert window.ref_display_btn.text() == "Golden"


def test_quick_toolbar_buttons_sync_hf(
    qapp, fake_client: FakeSpectrumClient, tmp_path
) -> None:
    win = SpectrumHFWindow(client=fake_client)
    try:
        assert win.peak_marker_toolbar_btn.text() == "Peak marker"
        assert win.ch0_display_btn.text() == "CH0"
        assert win.ref_display_btn.isEnabled() is False
        assert not hasattr(win, "ch1_display_btn")
        assert not hasattr(win, "phase_view_btn")
        win.ingest_frame(make_frame(rate=5400000, fft_size=1024))
        win.ch0_display_btn.click()
        qapp.processEvents()
        assert win.ch0_check.isChecked() is False
        assert win.curve0.isVisible() is False
        win.ch0_check.setChecked(True)
        assert win.ch0_display_btn.isChecked() is True

        win.waterfall_view_btn.click()
        assert win.show_waterfall_check.isChecked() is False
        win.show_waterfall_check.setChecked(True)
        win.markers_view_btn.click()
        assert win.show_markers_check.isChecked() is False
        win.show_markers_check.setChecked(True)
        win.spectrum_view_btn.click()
        assert win.show_spectrum_check.isChecked() is False
        win.show_spectrum_check.setChecked(True)

        win.max_hold_btn.click()
        assert win.max_check.isChecked() is True
        win.min_check.setChecked(True)
        assert win.min_hold_btn.isChecked() is True

        ref_path = tmp_path / "hf-toolbar-ref.spectrum-ref.json"
        win.save_reference_capture(ref_path)
        win.load_reference_capture(ref_path)
        qapp.processEvents()
        assert win.ref_display_btn.isEnabled() is True
        assert win.ref_display_btn.isChecked() is True
        win.ref_display_btn.click()
        qapp.processEvents()
        assert win.ref_check.isChecked() is False
        assert win.ref_curve0.isVisible() is False
        win.ref_check.setChecked(True)
        assert win.ref_display_btn.isChecked() is True

        win.marker_channel_combo.setCurrentIndex(
            win.marker_channel_combo.findData("ref0")
        )
        win.peak_marker_toolbar_btn.click()
        qapp.processEvents()
        assert win._markers
        assert win._markers[-1]["channel"] == "ref0"
        win.clear_reference()
        assert win.ref_display_btn.isEnabled() is False
    finally:
        win.close()
        qapp.processEvents()


def test_waterfall_history_timestamps_colors_legend_and_persistence(
    window: SpectrumWindow, qapp, tmp_path, monkeypatch
) -> None:
    from stm32spectrum.gui import spectrum_window as sw

    assert window.waterfall_history_spin.value() == 60
    assert window._waterfall_history.history_seconds == 60.0
    window.waterfall_history_spin.setValue(120)
    qapp.processEvents()
    assert window._waterfall_history.history_seconds == 120.0
    _x_range, y_range = window.waterfall_plot.viewRange()
    assert y_range[0] == pytest.approx(-120.0)
    assert y_range[1] == pytest.approx(0.0)

    base = 1_700_000_000.0
    frame1 = replace(
        make_frame(frame_seq=1, ch0_peak_db=-6.0, ch1_peak_db=-12.0),
        received_at=base,
    )
    frame2 = replace(
        make_frame(frame_seq=2, ch0_peak_db=-20.0, ch1_peak_db=-24.0),
        received_at=base + 5.0,
    )
    window.ingest_frame(frame1)
    qapp.processEvents()
    assert window._waterfall_history.count == 1
    assert window._waterfall_history.timestamps() == [base]
    assert window._waterfall.shape == (1, 2049)
    assert window.waterfall_img.image.shape == (1, 2049)
    assert float(window._waterfall[0, 205]) == pytest.approx(-6.0, abs=0.02)
    assert window.waterfall_time_axis.use_timestamps is True
    ticks = window.waterfall_time_axis.tickStrings([0.0, -10.0], 1.0, 10.0)
    assert ticks[0] == time.strftime("%H:%M:%S", time.localtime(base))
    assert ticks[1] == time.strftime("%H:%M:%S", time.localtime(base - 10.0))

    window.waterfall_timestamp_check.setChecked(False)
    qapp.processEvents()
    assert window.waterfall_time_axis.use_timestamps is False
    assert window.waterfall_time_axis.tickStrings([0.0, -10.0], 1.0, 10.0) == [
        "0",
        "-10",
    ]
    window.waterfall_timestamp_check.setChecked(True)
    qapp.processEvents()

    turbo_colors = window.waterfall_legend.colormap_colors()
    window._select_combo_data(window.waterfall_colormap_combo, "jet")
    qapp.processEvents()
    assert window.waterfall_legend.colormap_name == "jet"
    assert window.waterfall_legend.colormap_colors() != turbo_colors
    assert window.waterfall_legend.grab().isNull() is False
    window._select_combo_data(window.waterfall_colormap_combo, "grayscale")
    qapp.processEvents()
    assert window.waterfall_colormap_combo.currentText() == "Grayscale"
    assert window.waterfall_legend.colormap_name == "grayscale"
    assert all(
        r == g == b
        for r, g, b in window.waterfall_legend.colormap_colors()
    )
    window._select_combo_data(window.waterfall_colormap_combo, "jet")
    qapp.processEvents()
    window.waterfall_legend_check.setChecked(False)
    qapp.processEvents()
    assert window.waterfall_legend.isHidden() is True
    window.waterfall_legend_check.setChecked(True)
    qapp.processEvents()
    assert window.waterfall_legend.isHidden() is False
    window.show_waterfall_check.setChecked(False)
    qapp.processEvents()
    assert window.waterfall_panel.isHidden() is True
    assert window.waterfall_plot.isHidden() is True
    assert window.waterfall_legend.isHidden() is True
    window.show_waterfall_check.setChecked(True)
    qapp.processEvents()
    assert window.waterfall_panel.isHidden() is False
    assert window.waterfall_plot.isHidden() is False
    assert window.waterfall_legend.isHidden() is False

    window.ingest_frame(frame2)
    qapp.processEvents()
    assert window._waterfall_history.count == 2
    assert window._waterfall.shape == (2, 2049)
    assert window.waterfall_time_axis.latest_ts == pytest.approx(base + 5.0)
    window.waterfall_combo.setCurrentIndex(window.waterfall_combo.findData(1))
    qapp.processEvents()
    assert float(window._waterfall[-1, 205]) == pytest.approx(-24.0, abs=0.02)
    window.waterfall_combo.setCurrentIndex(window.waterfall_combo.findData(0))
    qapp.processEvents()

    path = tmp_path / "site.spectrum-waterfall.json.gz"
    capture = window.save_waterfall_capture(path)
    assert path.exists()
    assert capture.source_gui == sp.GUI_PRODUCTION
    assert capture.history.count == 2
    assert capture.history.channels == 2
    assert capture.history.timestamps() == [base, base + 5.0]

    # Trimming by history time removes rows older than the selected window.
    window.waterfall_history_spin.setValue(2)
    qapp.processEvents()
    assert window._waterfall_history.history_seconds == 2.0
    assert window._waterfall_history.count == 1
    assert window._waterfall_history.timestamps() == [base + 5.0]
    window.waterfall_history_spin.setValue(60)
    qapp.processEvents()

    window.clear_waterfall()
    assert window._waterfall_history.count == 0
    assert window._waterfall.shape[0] == 0
    monkeypatch.setattr(
        sw.QFileDialog,
        "getSaveFileName",
        lambda *args, **kwargs: (str(tmp_path / "empty.spectrum-waterfall.json.gz"), ""),
    )
    window._on_save_waterfall()
    assert "Waterfall error" in window.status_label.text()
    assert "no waterfall data" in window.status_label.text()

    window.load_waterfall_capture(path)
    qapp.processEvents()
    assert window._waterfall_history.count == 2
    assert window._waterfall_history.timestamps() == [base, base + 5.0]
    assert window._waterfall.shape == (2, 2049)
    assert float(window._waterfall[0, 205]) == pytest.approx(-6.0, abs=0.02)
    assert window._waterfall_sample_rate_hz == 100000
    assert window._waterfall_fft_size == 4096
    assert "Loaded waterfall" in window.status_label.text()
    assert "2 rows" in window.status_label.text()

    bad = tmp_path / "bad.spectrum-waterfall.json.gz"
    bad.write_bytes(b"not gzip")
    monkeypatch.setattr(
        sw.QFileDialog, "getOpenFileName", lambda *args, **kwargs: (str(bad), "")
    )
    window._on_load_waterfall()
    assert "Waterfall error" in window.status_label.text()
    assert window._waterfall_history.count == 2

    hf_history = wf.WaterfallHistory(channels=1, bins=2049, history_seconds=60.0)
    hf_history.append(base, make_frame().mag_ch0)
    hf_path = tmp_path / "hf.spectrum-waterfall.json.gz"
    wf.save_waterfall_file(
        hf_path,
        wf.make_waterfall_capture(
            hf_history,
            source_gui=sp.GUI_HF,
            sample_rate_hz=5400000,
            fft_size=4096,
        ),
    )
    with pytest.raises(sp.SpectrumFileError, match="expected"):
        window.load_waterfall_capture(hf_path)
    assert window._waterfall_history.count == 2

    # Waterfall settings are part of project save/load.
    window.waterfall_history_spin.setValue(30)
    window._select_combo_data(window.waterfall_colormap_combo, "plasma")
    window.waterfall_legend_check.setChecked(False)
    window.waterfall_timestamp_check.setChecked(False)
    project_path = tmp_path / "waterfall-settings.spectrum-project.json"
    window.save_project(project_path)
    window._apply_waterfall_settings(dict(sp.WATERFALL_DEFAULTS))
    assert window.waterfall_history_spin.value() == 60
    assert window.waterfall_colormap_combo.currentData() == "turbo"
    window.load_project(project_path)
    qapp.processEvents()
    assert window.waterfall_history_spin.value() == 30
    assert window._waterfall_history.history_seconds == 30.0
    assert window.waterfall_colormap_combo.currentData() == "plasma"
    assert window._waterfall_colormap_name == "plasma"
    assert window.waterfall_legend_check.isChecked() is False
    assert window.waterfall_legend.isHidden() is True
    assert window.waterfall_timestamp_check.isChecked() is False
    _x_range, y_range = window.waterfall_plot.viewRange()
    assert y_range[0] == pytest.approx(-30.0)


def test_hf_waterfall_single_channel_colors_and_save_load(
    qapp, fake_client: FakeSpectrumClient, tmp_path
) -> None:
    win = SpectrumHFWindow(client=fake_client)
    try:
        assert win._waterfall_history.channels == 1
        base = 1_700_100_000.0
        win.ingest_frame(
            replace(
                make_frame(rate=5400000, fft_size=1024, ch0_peak_db=-6.0),
                received_at=base,
            )
        )
        qapp.processEvents()
        assert win._waterfall_history.count == 1
        assert win._waterfall.shape == (1, 513)
        assert win.waterfall_img.image.shape == (1, 513)
        assert float(win._waterfall[0, 102]) == pytest.approx(-6.0, abs=0.02)
        assert win.waterfall_legend.colormap_name == "turbo"
        win._select_combo_data(win.waterfall_colormap_combo, "viridis")
        qapp.processEvents()
        assert win.waterfall_legend.colormap_name == "viridis"
        win.waterfall_history_spin.setValue(3600)
        qapp.processEvents()
        assert win._waterfall_history.history_seconds == 3600.0
        _x_range, y_range = win.waterfall_plot.viewRange()
        assert y_range[0] == pytest.approx(-3600.0)

        path = tmp_path / "hf.spectrum-waterfall.json.gz"
        capture = win.save_waterfall_capture(path)
        assert capture.source_gui == sp.GUI_HF
        assert capture.history.channels == 1
        assert capture.history.bins == 513
        win.clear_waterfall()
        assert win._waterfall_history.count == 0
        loaded = win.load_waterfall_capture(path)
        qapp.processEvents()
        assert loaded.source_gui == sp.GUI_HF
        assert win._waterfall_history.channels == 1
        assert win._waterfall_history.count == 1
        assert win._waterfall.shape == (1, 513)
        assert win.waterfall_history_spin.value() == 3600
        assert "Loaded waterfall" in win.status_label.text()

        prod_history = wf.WaterfallHistory(channels=1, bins=513, history_seconds=60.0)
        prod_history.append(base, make_frame(fft_size=1024).mag_ch0)
        prod_path = tmp_path / "prod.spectrum-waterfall.json.gz"
        wf.save_waterfall_file(
            prod_path,
            wf.make_waterfall_capture(
                prod_history,
                source_gui=sp.GUI_PRODUCTION,
                sample_rate_hz=100000,
                fft_size=1024,
            ),
        )
        with pytest.raises(sp.SpectrumFileError, match="expected"):
            win.load_waterfall_capture(prod_path)
        assert win._waterfall_history.count == 1
    finally:
        win.close()
        qapp.processEvents()


def test_waterfall_axis_shows_elapsed_span_until_history_is_full(
    window: SpectrumWindow, qapp
) -> None:
    window.waterfall_history_spin.setValue(3600)
    qapp.processEvents()
    _x_range, y_range = window.waterfall_plot.viewRange()
    assert y_range[0] == pytest.approx(-3600.0)
    assert y_range[1] == pytest.approx(0.0)

    base = 1_700_200_000.0
    window.ingest_frame(
        replace(make_frame(frame_seq=1, ch0_peak_db=-6.0), received_at=base)
    )
    qapp.processEvents()
    # A single row has no elapsed span yet: keep the full configured window.
    _x_range, y_range = window.waterfall_plot.viewRange()
    assert y_range[0] == pytest.approx(-3600.0)

    window.ingest_frame(
        replace(make_frame(frame_seq=2, ch0_peak_db=-8.0), received_at=base + 30.0)
    )
    qapp.processEvents()
    # While the window is filling, the axis covers only the logged 30 s.
    _x_range, y_range = window.waterfall_plot.viewRange()
    assert y_range[0] == pytest.approx(-30.0)
    assert y_range[1] == pytest.approx(0.0)
    ticks = window.waterfall_time_axis.tickStrings([0.0, -30.0], 1.0, 30.0)
    assert ticks[0] == time.strftime("%H:%M:%S", time.localtime(base + 30.0))
    assert ticks[1] == time.strftime("%H:%M:%S", time.localtime(base))

    # Extending the rows past the configured history restores the full window.
    window.ingest_frame(
        replace(
            make_frame(frame_seq=3, ch0_peak_db=-10.0),
            received_at=base + 3600.0,
        )
    )
    qapp.processEvents()
    _x_range, y_range = window.waterfall_plot.viewRange()
    assert y_range[0] == pytest.approx(-3600.0)
    assert y_range[1] == pytest.approx(0.0)


def test_hf_waterfall_axis_shows_elapsed_span_until_history_is_full(
    qapp, fake_client: FakeSpectrumClient
) -> None:
    win = SpectrumHFWindow(client=fake_client)
    try:
        win.waterfall_history_spin.setValue(3600)
        qapp.processEvents()
        base = 1_700_300_000.0
        win.ingest_frame(
            replace(
                make_frame(frame_seq=1, rate=5400000, fft_size=1024, ch0_peak_db=-6.0),
                received_at=base,
            )
        )
        win.ingest_frame(
            replace(
                make_frame(frame_seq=2, rate=5400000, fft_size=1024, ch0_peak_db=-8.0),
                received_at=base + 45.0,
            )
        )
        qapp.processEvents()
        _x_range, y_range = win.waterfall_plot.viewRange()
        assert y_range[0] == pytest.approx(-45.0)
        assert y_range[1] == pytest.approx(0.0)
    finally:
        win.close()
        qapp.processEvents()


def test_max_hold_and_compensation_production(
    window: SpectrumWindow, qapp, tmp_path, monkeypatch
) -> None:
    from stm32spectrum.gui import spectrum_window as sw

    empty_path = tmp_path / "empty.spectrum-response.json"
    monkeypatch.setattr(
        sw.QFileDialog, "getSaveFileName", lambda *args, **kwargs: (str(empty_path), "")
    )
    window._on_save_max_hold()
    assert "Compensation error" in window.status_label.text()
    assert "no max hold data" in window.status_label.text()

    frame = make_frame(ch0_peak_db=-6.0, ch1_peak_db=-12.0)
    window.ingest_frame(frame)
    qapp.processEvents()
    ch0_path = tmp_path / "ch0.spectrum-response.json"
    calibration = window.save_max_hold_calibration(ch0_path)
    assert calibration.source_gui == sp.GUI_PRODUCTION
    assert calibration.channel == "ch0"
    assert calibration.sample_rate_hz == 100000
    assert calibration.fft_size == 4096
    assert calibration.bins == 2049
    assert calibration.max_hold_dbfs[205] == pytest.approx(-6.0, abs=0.02)
    disk = compensation_io.load_response_file(ch0_path)
    assert disk.label == "ch0"
    assert disk.max_hold_dbfs[205] == pytest.approx(-6.0, abs=0.02)

    window._select_combo_data(window.trace_channel_combo, 1)
    qapp.processEvents()
    ch1_path = tmp_path / "ch1.spectrum-response.json"
    calibration_ch1 = window.save_max_hold_calibration(ch1_path)
    assert calibration_ch1.channel == "ch1"
    assert calibration_ch1.max_hold_dbfs[205] == pytest.approx(-12.0, abs=0.02)
    window._select_combo_data(window.trace_channel_combo, 0)
    qapp.processEvents()

    response = [-40.0] * 2049
    response[205] = -60.0
    dip = compensation_io.response_from_max_hold(
        response,
        source_gui=sp.GUI_PRODUCTION,
        channel="ch0",
        sample_rate_hz=100000,
        fft_size=4096,
        window="hann",
        avg=4,
        label="dip",
    )
    dip_path = tmp_path / "dip.spectrum-response.json"
    compensation_io.save_response_file(dip_path, dip)
    window.load_response_calibration(dip_path)
    qapp.processEvents()
    assert window.comp_enable_check.isChecked() is True
    assert "Active: dip" in window.comp_status_label.text()

    _x, y0 = window.curve0.getData()
    _x, y1 = window.curve1.getData()
    assert float(y0[205]) == pytest.approx(14.0, abs=0.05)
    assert float(y1[205]) == pytest.approx(8.0, abs=0.05)
    assert "+14.00 dBFS" in window.peak_label.text()
    window._update_cursor(205 * 100000 / 4096)
    assert "+14.00 dBFS" in window.cursor_label.text()
    assert "CH1 +8.00 dBFS" in window.cursor_label.text()

    window._clear_markers()
    window.add_marker_at_bin(205, 0)
    qapp.processEvents()
    assert float(window.marker_table.item(0, 3).text()) == pytest.approx(14.0, abs=0.05)
    assert "+14.00dB" in window._marker_graphics[0][1].toPlainText()

    window.max_check.setChecked(True)
    qapp.processEvents()
    _x, max_y = window.max_curve.getData()
    assert float(max_y[205]) == pytest.approx(14.0, abs=0.05)

    csv_text = window.build_export_csv(frame)
    assert "# compensation_enabled=true" in csv_text
    assert "# compensation_calibration=dip" in csv_text
    rows = [line for line in csv_text.splitlines() if not line.startswith("#")]
    fields = rows[206].split(",")
    assert float(fields[1]) == pytest.approx(14.0, abs=0.05)
    assert float(fields[2]) == pytest.approx(8.0, abs=0.05)
    assert float(fields[6]) == pytest.approx(14.0, abs=0.05)

    # Live calculation adjustment: strength.
    window.comp_strength_spin.setValue(50.0)
    qapp.processEvents()
    _x, y0 = window.curve0.getData()
    assert float(y0[205]) == pytest.approx(4.0, abs=0.05)
    window.comp_strength_spin.setValue(100.0)
    qapp.processEvents()

    # Boost clamp.
    window.comp_max_boost_spin.setValue(5.0)
    qapp.processEvents()
    _x, y0 = window.curve0.getData()
    assert float(y0[205]) == pytest.approx(-1.0, abs=0.05)
    window.comp_max_boost_spin.setValue(20.0)
    qapp.processEvents()

    # Offset shifts the reference level.
    window.comp_offset_spin.setValue(-5.0)
    qapp.processEvents()
    _x, y0 = window.curve0.getData()
    assert float(y0[205]) == pytest.approx(9.0, abs=0.05)
    window.comp_offset_spin.setValue(0.0)
    qapp.processEvents()

    # Smoothing spreads the dip across neighboring response bins.
    window.comp_smoothing_spin.setValue(3)
    qapp.processEvents()
    _x, y0 = window.curve0.getData()
    assert float(y0[205]) == pytest.approx(0.667, abs=0.05)
    window.comp_smoothing_spin.setValue(0)
    qapp.processEvents()

    # Fixed reference mode and context-enabled controls.
    window._select_combo_data(window.comp_ref_mode_combo, "fixed")
    window.comp_ref_db_spin.setValue(-50.0)
    qapp.processEvents()
    assert window.comp_ref_db_spin.isEnabled() is True
    assert window.comp_ref_freq_spin.isEnabled() is False
    frame2 = frame
    correction = window._correction_for_frame(frame2)
    assert correction is not None
    assert float(correction[100]) == pytest.approx(-10.0, abs=0.01)
    assert float(correction[205]) == pytest.approx(10.0, abs=0.01)

    # Frequency reference outside calibration range reports a visible error.
    window._select_combo_data(window.comp_ref_mode_combo, "frequency")
    window.comp_ref_freq_spin.setValue(0.001)
    qapp.processEvents()
    assert window.comp_status_label.text().startswith("Error:")
    assert "Compensation error" in window.status_label.text()
    _x, y0 = window.curve0.getData()
    assert float(y0[205]) == pytest.approx(-6.0, abs=0.05)

    # Clear restores raw values and disables compensation.
    window.clear_compensation()
    qapp.processEvents()
    assert window.comp_enable_check.isChecked() is False
    assert window.comp_status_label.text() == "No calibration loaded"
    _x, y0 = window.curve0.getData()
    assert float(y0[205]) == pytest.approx(-6.0, abs=0.05)
    _x, max_y = window.max_curve.getData()
    assert float(max_y[205]) == pytest.approx(-6.0, abs=0.05)
    assert float(window.marker_table.item(0, 3).text()) == pytest.approx(-6.0, abs=0.05)

    # Wrong-GUI/corrupt files leave the existing calibration and raw data intact.
    window.load_response_calibration(dip_path)
    qapp.processEvents()
    current_cal = window._compensation_calibration
    hf_cal = compensation_io.response_from_max_hold(
        [-40.0] * 513,
        source_gui=sp.GUI_HF,
        channel="ch0",
        sample_rate_hz=5400000,
        fft_size=1024,
        window="hann",
        avg=4,
    )
    hf_path = tmp_path / "hf.spectrum-response.json"
    compensation_io.save_response_file(hf_path, hf_cal)
    with pytest.raises(compensation_io.CompensationError, match="expected 'spectrum'"):
        window.load_response_calibration(hf_path)
    assert window._compensation_calibration is current_cal
    bad = tmp_path / "bad.spectrum-response.json"
    bad.write_text("{broken", encoding="utf-8")
    monkeypatch.setattr(
        sw.QFileDialog, "getOpenFileName", lambda *args, **kwargs: (str(bad), "")
    )
    window._on_load_compensation()
    assert "Compensation error" in window.status_label.text()
    assert window._compensation_calibration is current_cal

    # Project save/load persists settings and the embedded calibration.
    window._select_combo_data(window.comp_ref_mode_combo, "fixed")
    window.comp_ref_db_spin.setValue(-42.0)
    window.comp_strength_spin.setValue(75.0)
    window.comp_offset_spin.setValue(1.5)
    window.comp_smoothing_spin.setValue(3)
    window.comp_max_boost_spin.setValue(12.0)
    window.comp_max_cut_spin.setValue(8.0)
    qapp.processEvents()
    project_path = tmp_path / "comp-proj.spectrum-project.json"
    window.save_project(project_path)
    saved_data = sp.load_project_file(project_path)
    assert saved_data["compensation"]["calibration"]["label"] == "dip"
    assert saved_data["compensation"]["reference_mode"] == "fixed"
    window.clear_compensation()
    window.comp_ref_mode_combo.setCurrentIndex(
        window.comp_ref_mode_combo.findData("max")
    )
    window.comp_strength_spin.setValue(100.0)
    window.load_project(project_path)
    qapp.processEvents()
    assert window.comp_enable_check.isChecked() is True
    assert window.comp_ref_mode_combo.currentData() == "fixed"
    assert window.comp_ref_db_spin.value() == pytest.approx(-42.0)
    assert window.comp_strength_spin.value() == pytest.approx(75.0)
    assert window.comp_offset_spin.value() == pytest.approx(1.5)
    assert window.comp_smoothing_spin.value() == 3
    assert window.comp_max_boost_spin.value() == pytest.approx(12.0)
    assert window.comp_max_cut_spin.value() == pytest.approx(8.0)
    assert window._compensation_calibration is not None
    assert window._compensation_calibration.label == "dip"
    assert window._compensation_cache is not None


def test_max_hold_and_compensation_hf(
    qapp, fake_client: FakeSpectrumClient, tmp_path, monkeypatch
) -> None:
    from stm32spectrum.gui import spectrum_window as sw

    win = SpectrumHFWindow(client=fake_client)
    try:
        win.ingest_frame(make_frame(rate=5400000, fft_size=4096, ch0_peak_db=-10.0))
        qapp.processEvents()
        path = tmp_path / "hf-maxhold.spectrum-response.json"
        calibration = win.save_max_hold_calibration(path)
        assert calibration.source_gui == sp.GUI_HF
        assert calibration.channel == "ch0"
        assert calibration.sample_rate_hz == 5400000
        assert calibration.max_hold_dbfs[205] == pytest.approx(-10.0, abs=0.02)

        response = [-50.0] * 2049
        response[205] = -70.0
        hf_cal = compensation_io.response_from_max_hold(
            response,
            source_gui=sp.GUI_HF,
            channel="ch0",
            sample_rate_hz=5400000,
            fft_size=4096,
            window="hann",
            avg=4,
            label="hf-dip",
        )
        # Keep a raw waterfall row and raw frame snapshot for comparison.
        raw_waterfall_value = float(win._waterfall[-1, 205])
        dip_path = tmp_path / "hf-dip.spectrum-response.json"
        compensation_io.save_response_file(dip_path, hf_cal)
        win.load_response_calibration(dip_path)
        qapp.processEvents()
        assert win.comp_enable_check.isChecked() is True
        assert "Active: hf-dip" in win.comp_status_label.text()
        _x, y0 = win.curve0.getData()
        assert float(y0[205]) == pytest.approx(10.0, abs=0.05)
        assert "+10.00 dBFS" in win.peak_label.text()
        win._update_cursor(205 * 5400000 / 4096)
        assert "+10.00 dBFS" in win.cursor_label.text()
        win._clear_markers()
        win.add_marker_at_bin(205, 0)
        qapp.processEvents()
        assert float(win.marker_table.item(0, 3).text()) == pytest.approx(10.0, abs=0.05)
        win.max_check.setChecked(True)
        qapp.processEvents()
        _x, max_y = win.max_curve.getData()
        assert float(max_y[205]) == pytest.approx(10.0, abs=0.05)
        assert float(win._waterfall[-1, 205]) == pytest.approx(raw_waterfall_value)

        csv_text = win.build_export_csv(win._last_frame)
        assert "# compensation_enabled=true" in csv_text
        assert "# compensation_calibration=hf-dip" in csv_text
        rows = [line for line in csv_text.splitlines() if not line.startswith("#")]
        fields = rows[206].split(",")
        assert float(fields[1]) == pytest.approx(10.0, abs=0.05)
        assert float(fields[2]) == pytest.approx(10.0, abs=0.05)

        win.comp_strength_spin.setValue(50.0)
        qapp.processEvents()
        _x, y0 = win.curve0.getData()
        assert float(y0[205]) == pytest.approx(0.0, abs=0.05)
        win.comp_strength_spin.setValue(100.0)
        qapp.processEvents()

        # Out-of-range reference frequency disables correction visibly.
        win._select_combo_data(win.comp_ref_mode_combo, "frequency")
        win.comp_ref_freq_spin.setValue(0.001)
        qapp.processEvents()
        assert win.comp_status_label.text().startswith("Error:")
        _x, y0 = win.curve0.getData()
        assert float(y0[205]) == pytest.approx(-10.0, abs=0.05)

        win.load_response_calibration(dip_path)
        qapp.processEvents()
        current_cal = win._compensation_calibration
        prod_cal = compensation_io.response_from_max_hold(
            response,
            source_gui=sp.GUI_PRODUCTION,
            channel="ch0",
            sample_rate_hz=100000,
            fft_size=4096,
            window="hann",
            avg=4,
        )
        prod_path = tmp_path / "prod.spectrum-response.json"
        compensation_io.save_response_file(prod_path, prod_cal)
        with pytest.raises(compensation_io.CompensationError, match="expected 'spectrum_hf'"):
            win.load_response_calibration(prod_path)
        assert win._compensation_calibration is current_cal
        bad = tmp_path / "bad.spectrum-response.json"
        bad.write_text("{broken", encoding="utf-8")
        monkeypatch.setattr(
            sw.QFileDialog, "getOpenFileName", lambda *args, **kwargs: (str(bad), "")
        )
        win._on_load_compensation()
        assert "Compensation error" in win.status_label.text()
        assert win._compensation_calibration is current_cal

        win._select_combo_data(win.comp_ref_mode_combo, "max")
        win.comp_offset_spin.setValue(2.0)
        win.comp_max_boost_spin.setValue(15.0)
        qapp.processEvents()
        project_path = tmp_path / "hf-comp.spectrum-project.json"
        win.save_project(project_path)
        win.clear_compensation()
        win.load_project(project_path)
        qapp.processEvents()
        assert win.comp_enable_check.isChecked() is True
        assert win.comp_offset_spin.value() == pytest.approx(2.0)
        assert win.comp_max_boost_spin.value() == pytest.approx(15.0)
        assert win._compensation_calibration.label == "hf-dip"
        win.clear_compensation()
        qapp.processEvents()
        _x, y0 = win.curve0.getData()
        assert float(y0[205]) == pytest.approx(-10.0, abs=0.05)
    finally:
        win.close()
        qapp.processEvents()


def test_spectrum_app_lock_refusal_is_visible(qapp, monkeypatch) -> None:
    messages: list[str] = []
    monkeypatch.setattr(
        spectrum_app.PidLock,
        "acquire",
        lambda self: (_ for _ in ()).throw(LockError("capture pid 123 is running")),
    )
    monkeypatch.setattr(
        spectrum_app.QMessageBox,
        "critical",
        lambda *args: messages.append(str(args[-1])),
    )
    assert spectrum_app.run(board="127.0.0.1", smoke_seconds=0.01) == 1
    assert messages and "capture pid 123 is running" in messages[0]


def test_production_app_config_loads_at_startup_and_board_override(
    window: SpectrumWindow, qapp, tmp_path, monkeypatch
) -> None:
    window.board_edit.setText("192.168.1.77")
    window._select_combo_data(window.rate_combo, 500000)
    window._select_combo_data(window.fft_combo, 2048)
    window._select_combo_data(window.window_combo, "flattop")
    window.avg_spin.setValue(8)
    window.fps_spin.setValue(10)
    window.amp_combo.setCurrentText("dBc")
    window.log_check.setChecked(True)
    window.freq_start_spin.setValue(10.0)
    window.freq_stop_spin.setValue(200.0)
    project_path = tmp_path / "startup.spectrum-project.json"
    window.save_project(project_path)

    monkeypatch.setattr(spectrum_app.PidLock, "acquire", lambda self: None)
    monkeypatch.setattr(spectrum_app.PidLock, "release", lambda self: None)
    captured: dict = {}
    original_show = SpectrumWindow.show

    def capture_show(self) -> None:
        captured["window"] = self
        original_show(self)

    monkeypatch.setattr(SpectrumWindow, "show", capture_show)
    assert (
        spectrum_app.run(
            board=None,
            config_path=project_path,
            auto_connect=False,
            smoke_seconds=0.01,
        )
        == 0
    )
    loaded = captured["window"]
    try:
        assert loaded.board_edit.text() == "192.168.1.77"
        assert loaded.rate_combo.currentData() == 500000
        assert loaded.fft_combo.currentData() == 2048
        assert loaded.window_combo.currentData() == "flattop"
        assert loaded.avg_spin.value() == 8
        assert loaded.fps_spin.value() == 10
        assert loaded.amp_combo.currentText() == "dBc"
        assert loaded.log_check.isChecked() is True
        assert loaded.freq_start_spin.value() == pytest.approx(10.0)
        assert loaded.freq_stop_spin.value() == pytest.approx(200.0)
    finally:
        loaded.close()
        qapp.processEvents()

    # Explicit CLI --board overrides the board stored in the config file.
    assert (
        spectrum_app.run(
            board="127.0.0.1",
            config_path=project_path,
            auto_connect=False,
            smoke_seconds=0.01,
        )
        == 0
    )
    overridden = captured["window"]
    try:
        assert overridden.board_edit.text() == "127.0.0.1"
        assert overridden.fft_combo.currentData() == 2048
    finally:
        overridden.close()
        qapp.processEvents()


def test_app_config_errors_are_visible(
    qapp, tmp_path, monkeypatch, capsys
) -> None:
    from stm32spectrum.gui import spectrum_hf_app

    messages: list[str] = []
    monkeypatch.setattr(spectrum_app.PidLock, "acquire", lambda self: None)
    monkeypatch.setattr(spectrum_app.PidLock, "release", lambda self: None)
    monkeypatch.setattr(spectrum_hf_app.PidLock, "acquire", lambda self: None)
    monkeypatch.setattr(spectrum_hf_app.PidLock, "release", lambda self: None)
    monkeypatch.setattr(
        spectrum_app.QMessageBox,
        "critical",
        lambda *args: messages.append(str(args[-1])),
    )
    monkeypatch.setattr(
        spectrum_hf_app.QMessageBox,
        "critical",
        lambda *args: messages.append(str(args[-1])),
    )

    missing = tmp_path / "missing.spectrum-project.json"
    assert (
        spectrum_app.run(
            board="127.0.0.1",
            config_path=missing,
            auto_connect=False,
        )
        == 1
    )
    assert messages and "Could not load config file" in messages[0]
    assert "missing.spectrum-project.json" in messages[0]
    assert "Config error:" in capsys.readouterr().err

    bad = tmp_path / "bad.spectrum-project.json"
    bad.write_text("{broken", encoding="utf-8")
    messages.clear()
    assert (
        spectrum_hf_app.run(
            board="127.0.0.1",
            config_path=bad,
            auto_connect=False,
        )
        == 1
    )
    assert messages and "Could not load config file" in messages[0]
    assert "invalid project JSON" in messages[0]
    assert "Config error:" in capsys.readouterr().err


def test_hf_app_config_loads_at_startup(
    qapp, fake_client: FakeSpectrumClient, tmp_path, monkeypatch
) -> None:
    from stm32spectrum.gui import spectrum_hf_app

    source = SpectrumHFWindow(client=fake_client)
    try:
        source.board_edit.setText("192.168.1.61")
        source.profile_combo.setCurrentIndex(3)  # exp72 / 7.2 MSPS
        source._select_combo_data(source.fft_combo, 2048)
        source._select_combo_data(source.window_combo, "blackmanharris")
        source.avg_spin.setValue(2)
        source.fps_spin.setValue(20)
        source._select_combo_data(source.res_combo, 10)
        project_path = tmp_path / "hf-startup.spectrum-project.json"
        source.save_project(project_path)
    finally:
        source.close()
        qapp.processEvents()

    monkeypatch.setattr(spectrum_hf_app.PidLock, "acquire", lambda self: None)
    monkeypatch.setattr(spectrum_hf_app.PidLock, "release", lambda self: None)
    captured: dict = {}
    original_show = SpectrumHFWindow.show

    def capture_show(self) -> None:
        captured["window"] = self
        original_show(self)

    monkeypatch.setattr(SpectrumHFWindow, "show", capture_show)
    assert (
        spectrum_hf_app.run(
            board=None,
            config_path=project_path,
            auto_connect=False,
            smoke_seconds=0.01,
        )
        == 0
    )
    loaded = captured["window"]
    try:
        assert loaded.board_edit.text() == "192.168.1.61"
        assert loaded.profile_combo.currentIndex() == 3
        assert loaded.fft_combo.currentData() == 2048
        assert loaded.window_combo.currentData() == "blackmanharris"
        assert loaded.avg_spin.value() == 2
        assert loaded.fps_spin.value() == 20
        assert loaded.res_combo.currentData() == 10
    finally:
        loaded.close()
        qapp.processEvents()


def test_production_project_save_load_round_trip_and_board_apply(
    window: SpectrumWindow,
    fake_client: FakeSpectrumClient,
    qapp,
    tmp_path,
) -> None:
    window._select_combo_data(window.rate_combo, 500000)
    window._select_combo_data(window.fft_combo, 2048)
    window._select_combo_data(window.window_combo, "flattop")
    window.avg_spin.setValue(8)
    window.fps_spin.setValue(10)
    window.amp_combo.setCurrentText("dBc")
    window.log_check.setChecked(True)
    window.legend_check.setChecked(True)
    window.cursor_check.setChecked(False)
    window.ch0_check.setChecked(True)
    window.ch1_check.setChecked(False)
    window.diff_check.setChecked(True)
    window.ratio_check.setChecked(False)
    window.phase_check.setChecked(False)
    window.waterfall_combo.setCurrentIndex(window.waterfall_combo.findData(1))
    window.freq_start_spin.setValue(10.0)
    window.freq_stop_spin.setValue(200.0)
    window.trace_channel_combo.setCurrentIndex(window.trace_channel_combo.findData(1))
    window.max_check.setChecked(True)
    window.min_check.setChecked(False)
    window.avg_check.setChecked(True)
    window.avg_frames_spin.setValue(32)
    window.marker_click_check.setChecked(True)
    window.show_spectrum_check.setChecked(True)
    window.show_waterfall_check.setChecked(False)
    window.show_markers_check.setChecked(True)
    window.controls_action.setChecked(False)
    window.ingest_frame(make_frame(rate=500000, fft_size=2048))
    window.add_marker_at_bin(100, 0)
    window.add_marker_at_bin(200, 1)
    qapp.processEvents()

    project_path = tmp_path / "prod.spectrum-project.json"
    window.save_project(project_path)
    raw = sp.load_project_file(project_path)
    assert raw["gui"] == sp.GUI_PRODUCTION
    assert raw["markers"] == [
        {"bin": 100, "channel": 0},
        {"bin": 200, "channel": 1},
    ]

    window._on_default()
    qapp.processEvents()
    assert window._markers == []
    fake_client.commands.clear()
    window._streaming = True
    window.load_project(project_path)
    qapp.processEvents()

    assert window.collect_project_settings()["analyzer"] == {
        "rate": 500000,
        "fft_size": 2048,
        "window": "flattop",
        "avg": 8,
        "fps": 10,
    }
    assert window.amp_combo.currentText() == "dBc"
    assert window.log_check.isChecked() is True
    assert window.legend_check.isChecked() is True
    assert window.cursor_check.isChecked() is False
    assert window.ch1_check.isChecked() is False
    assert window.diff_check.isChecked() is True
    assert window.phase_check.isChecked() is False
    assert window.waterfall_combo.currentData() == 1
    assert window.freq_start_spin.value() == pytest.approx(10.0)
    assert window.freq_stop_spin.value() == pytest.approx(200.0)
    assert window.trace_channel_combo.currentData() == 1
    assert window.max_check.isChecked() is True
    assert window.avg_check.isChecked() is True
    assert window.avg_frames_spin.value() == 32
    assert window.show_waterfall_check.isChecked() is False
    assert window.controls_action.isChecked() is False
    assert window.control_dock.isHidden() is True
    assert window.ch1_display_btn.isChecked() is False
    assert window.waterfall_view_btn.isChecked() is False
    assert window.phase_view_btn.isChecked() is False
    assert window.max_hold_btn.isChecked() is True
    assert window._log_axis is True
    assert window._amp_db == "dBc"
    assert window.plot.getPlotItem().getAxis("bottom").logMode is True
    assert window._markers == [
        {"bin": 100, "channel": 0},
        {"bin": 200, "channel": 1},
    ]
    assert window.marker_table.rowCount() == 2
    assert window._trace_accumulators[0].frames == 0
    assert np.all(window._waterfall == -120.0)
    assert window._streaming is True
    assert fake_client.config["rate"] == 500000
    assert fake_client.config["fft_size"] == 2048
    assert fake_client.config["window"] == "flattop"
    assert fake_client.commands[:3] == ["STOP", "CONFIGURE", "START"]
    assert "Project loaded" in window.status_label.text()


def test_production_project_invalid_and_wrong_gui_errors_preserve_state(
    window: SpectrumWindow, qapp, tmp_path, monkeypatch
) -> None:
    from stm32spectrum.gui import spectrum_window as sw

    window.ingest_frame(make_frame())
    window.add_marker_at_bin(205, 0)
    window.ch1_check.setChecked(False)
    window._streaming = True
    before = window.collect_project_settings()

    bad = tmp_path / "bad.spectrum-project.json"
    bad.write_text("{broken", encoding="utf-8")
    monkeypatch.setattr(
        sw.QFileDialog, "getOpenFileName", lambda *args, **kwargs: (str(bad), "")
    )
    window._on_load_project()
    assert "Project error" in window.status_label.text()
    assert window.collect_project_settings() == before
    assert window._markers == [{"bin": 205, "channel": 0}]
    assert window._streaming is True

    hf_path = tmp_path / "hf.spectrum-project.json"
    hf_win = SpectrumHFWindow(client=FakeSpectrumClient())
    try:
        hf_win.save_project(hf_path)
    finally:
        hf_win.close()
        qapp.processEvents()
    monkeypatch.setattr(
        sw.QFileDialog, "getOpenFileName", lambda *args, **kwargs: (str(hf_path), "")
    )
    window._on_load_project()
    assert "Project error" in window.status_label.text()
    assert window.collect_project_settings() == before
    assert window._streaming is True


def test_production_reference_save_load_toggle_scaling_and_errors(
    window: SpectrumWindow, qapp, tmp_path, monkeypatch
) -> None:
    from stm32spectrum.gui import spectrum_window as sw

    assert window.ref_check.isEnabled() is False
    with pytest.raises(RuntimeError, match="no spectrum frame"):
        window.save_reference_capture(tmp_path / "none.spectrum-ref.json")
    monkeypatch.setattr(
        sw.QFileDialog,
        "getSaveFileName",
        lambda *args, **kwargs: (str(tmp_path / "none.spectrum-ref.json"), ""),
    )
    window._on_save_reference()
    assert "Reference error" in window.status_label.text()
    assert "no spectrum frame" in window.status_label.text()

    window.ingest_frame(make_frame(ch0_peak_db=-6.0, ch1_peak_db=-12.0, phase_deg=90.0))
    ref_path = tmp_path / "capture.spectrum-ref.json"
    stored = window.save_reference_capture(ref_path)
    assert ref_path.exists()
    assert stored.source_gui == sp.GUI_PRODUCTION
    assert stored.mag_ch1 is not None
    assert stored.phase_centideg is not None

    window.ingest_frame(make_frame(frame_seq=2, ch0_peak_db=-20.0, ch1_peak_db=-30.0))
    window.load_reference_capture(ref_path)
    qapp.processEvents()
    assert window.ref_check.isEnabled() is True
    assert window.ref_check.isChecked() is True
    assert window._reference is not None
    assert window.ref_curve0.isVisible() is True
    assert window.ref_curve1.isVisible() is True
    x0, y0 = window.ref_curve0.getData()
    _x1, y1 = window.ref_curve1.getData()
    assert len(x0) == 2049
    assert float(y0[205]) == pytest.approx(-6.0, abs=0.02)
    assert float(y1[205]) == pytest.approx(-12.0, abs=0.02)
    assert "Loaded reference" in window.status_label.text()
    assert "100000 Hz" in window.status_label.text()
    assert "FFT 4096" in window.status_label.text()

    window.ref_check.setChecked(False)
    qapp.processEvents()
    assert window.ref_curve0.isVisible() is False
    assert window.ref_curve1.isVisible() is False
    window.ref_check.setChecked(True)
    qapp.processEvents()
    assert window.ref_curve0.isVisible() is True

    window.amp_combo.setCurrentText("dBc")
    qapp.processEvents()
    _x, y0 = window.ref_curve0.getData()
    assert float(np.max(y0)) == pytest.approx(0.0, abs=0.02)
    window.log_check.setChecked(True)
    qapp.processEvents()
    x_log, y_log = window.ref_curve0.getData()
    assert len(x_log) == 2048
    assert len(y_log) == 2048
    window.log_check.setChecked(False)
    window.amp_combo.setCurrentText("dBFS")
    qapp.processEvents()

    # A different-rate/FFT reference renders using its own bin spacing.
    other_path = tmp_path / "other.spectrum-ref.json"
    other_capture = sp.reference_from_frame(
        make_frame(rate=200000, fft_size=1024), source_gui=sp.GUI_PRODUCTION
    )
    sp.save_reference_file(other_path, other_capture)
    previous_ref = window._reference
    window.load_reference_capture(other_path)
    qapp.processEvents()
    x, y = window.ref_curve0.getData()
    assert len(x) == 513
    assert x[1] - x[0] == pytest.approx(200000 / 1024)
    assert float(y[102]) == pytest.approx(-6.0, abs=0.02)
    assert "200000 Hz" in window.status_label.text()
    assert "FFT 1024" in window.status_label.text()

    # Malformed/wrong-GUI reference keeps the existing reference and stream.
    bad_ref = tmp_path / "bad.spectrum-ref.json"
    bad_ref.write_text("{broken", encoding="utf-8")
    monkeypatch.setattr(
        sw.QFileDialog, "getOpenFileName", lambda *args, **kwargs: (str(bad_ref), "")
    )
    window._streaming = True
    current_ref = window._reference
    window._on_load_reference()
    assert "Reference error" in window.status_label.text()
    assert window._reference is current_ref
    assert window._streaming is True

    hf_ref = tmp_path / "hf.spectrum-ref.json"
    hf_capture = sp.reference_from_frame(
        make_frame(), source_gui=sp.GUI_HF
    )
    sp.save_reference_file(hf_ref, hf_capture)
    with pytest.raises(sp.SpectrumFileError, match="expected"):
        window.load_reference_capture(hf_ref)
    assert window._reference is current_ref
    assert previous_ref is not None

    window.clear_reference()
    qapp.processEvents()
    assert window._reference is None
    assert window.ref_check.isChecked() is False
    assert window.ref_check.isEnabled() is False
    assert window.ref_curve0.isVisible() is False
    assert "Reference cleared" in window.status_label.text()


def test_hf_project_round_trip_board_apply_and_errors(
    qapp, fake_client: FakeSpectrumClient, tmp_path, monkeypatch
) -> None:
    from stm32spectrum.gui import spectrum_window as sw

    win = SpectrumHFWindow(client=fake_client)
    try:
        win.profile_combo.setCurrentIndex(3)
        win._select_combo_data(win.fft_combo, 2048)
        win._select_combo_data(win.window_combo, "flattop")
        win._select_combo_data(win.res_combo, 10)
        win.avg_spin.setValue(8)
        win.fps_spin.setValue(10)
        win.amp_combo.setCurrentText("dBFS")
        win.log_check.setChecked(False)
        win.legend_check.setChecked(True)
        win.cursor_check.setChecked(False)
        win.ch0_check.setChecked(False)
        win.freq_start_spin.setValue(100.0)
        win.freq_stop_spin.setValue(3000.0)
        win.max_check.setChecked(True)
        win.min_check.setChecked(True)
        win.avg_check.setChecked(True)
        win.avg_frames_spin.setValue(32)
        win.marker_click_check.setChecked(True)
        win.show_waterfall_check.setChecked(False)
        win.controls_action.setChecked(False)
        win.ingest_frame(make_frame(rate=7200000, fft_size=2048))
        win.add_marker_at_bin(205, 0)
        qapp.processEvents()

        path = tmp_path / "hf.spectrum-project.json"
        win.save_project(path)
        raw = sp.load_project_file(path)
        assert raw["gui"] == sp.GUI_HF
        assert raw["analyzer"]["profile"] == "exp72"
        assert raw["analyzer"]["res"] == 10
        assert raw["markers"] == [{"bin": 205, "channel": 0}]

        win._on_default()
        qapp.processEvents()
        assert win._markers == []
        fake_client.commands.clear()
        win._streaming = True
        win.load_project(path)
        qapp.processEvents()

        assert win.current_profile()["id"] == "exp72"
        assert win.res_combo.currentData() == 10
        assert win.fft_combo.currentData() == 2048
        assert win.window_combo.currentData() == "flattop"
        assert win.avg_spin.value() == 8
        assert win.fps_spin.value() == 10
        assert win.legend_check.isChecked() is True
        assert win.cursor_check.isChecked() is False
        assert win.ch0_check.isChecked() is False
        assert win.freq_start_spin.value() == pytest.approx(100.0)
        assert win.freq_stop_spin.value() == pytest.approx(3000.0)
        assert win.freq_stop_spin.maximum() == pytest.approx(3600.0)
        assert win.max_check.isChecked() is True
        assert win.min_check.isChecked() is True
        assert win.avg_check.isChecked() is True
        assert win.avg_frames_spin.value() == 32
        assert win.show_waterfall_check.isChecked() is False
        assert win.control_dock.isHidden() is True
        assert win.ch0_display_btn.isChecked() is False
        assert win.waterfall_view_btn.isChecked() is False
        assert win.max_hold_btn.isChecked() is True
        assert win._markers == [{"bin": 205, "channel": 0}]
        assert win.marker_table.rowCount() == 1
        assert win._trace_accumulators[0].frames == 0
        assert win._streaming is True
        commands = fake_client.commands
        assert commands[0] == "STOP"
        expected = [
            "ADCMODE triple_interl",
            "CLOCK 144",
            "RES 10",
            "FORMAT SPECTRUM",
            "RATE 7200000",
            "FFT 2048",
            "WINDOW flattop",
            "AVG 8",
            "FPS 10",
        ]
        assert commands[1:10] == expected
        assert commands[-1] == "START"
        assert "Project loaded" in win.status_label.text()

        # Wrong GUI and malformed project files leave HF state untouched.
        prod_path = tmp_path / "prod.spectrum-project.json"
        prod_win = SpectrumWindow(client=FakeSpectrumClient())
        try:
            prod_win.save_project(prod_path)
        finally:
            prod_win.close()
            qapp.processEvents()
        before = win.collect_project_settings()
        bad_path = tmp_path / "bad.spectrum-project.json"
        bad_path.write_text("{bad", encoding="utf-8")
        monkeypatch.setattr(
            sw.QFileDialog, "getOpenFileName", lambda *args, **kwargs: (str(bad_path), "")
        )
        win._on_load_project()
        assert "Project error" in win.status_label.text()
        assert win.collect_project_settings() == before
        assert win._streaming is True
        monkeypatch.setattr(
            sw.QFileDialog, "getOpenFileName", lambda *args, **kwargs: (str(prod_path), "")
        )
        win._on_load_project()
        assert "Project error" in win.status_label.text()
        assert win.collect_project_settings() == before
        assert win._streaming is True
    finally:
        win.close()
        qapp.processEvents()


def test_hf_reference_round_trip_ch0_live_and_errors(
    qapp, fake_client: FakeSpectrumClient, tmp_path, monkeypatch
) -> None:
    from stm32spectrum.gui import spectrum_window as sw

    win = SpectrumHFWindow(client=fake_client)
    try:
        win._status_override_until = 0.0
        win._refresh_status()
        assert "profile=hf" in win.status_label.text() or "profile=" in win.status_label.text()
        assert win.ref_check.isEnabled() is False
        with pytest.raises(RuntimeError, match="no spectrum frame"):
            win.save_reference_capture(tmp_path / "none.spectrum-ref.json")

        win.ingest_frame(
            make_frame(rate=5400000, fft_size=1024, ch0_peak_db=-6.0, phase_deg=30.0)
        )
        ref_path = tmp_path / "hf.spectrum-ref.json"
        stored = win.save_reference_capture(ref_path)
        assert stored.source_gui == sp.GUI_HF
        assert stored.mag_ch1 is None
        assert stored.fft_size == 1024

        win.ingest_frame(make_frame(frame_seq=2, rate=5400000, fft_size=1024, ch0_peak_db=-25.0))
        win.load_reference_capture(ref_path)
        qapp.processEvents()
        assert win.ref_check.isEnabled() is True
        assert win.ref_check.isChecked() is True
        assert win.ref_curve0.isVisible() is True
        assert not hasattr(win, "ref_curve1")
        x, y = win.ref_curve0.getData()
        assert len(x) == 513
        assert float(y[102]) == pytest.approx(-6.0, abs=0.02)
        assert "5400000 Hz" in win.status_label.text()

        # CH0 live toggle is independent from the reference overlay.
        win.ch0_check.setChecked(False)
        qapp.processEvents()
        assert win.curve0.isVisible() is False
        assert win.ref_curve0.isVisible() is True
        win.ref_check.setChecked(False)
        qapp.processEvents()
        assert win.ref_curve0.isVisible() is False
        win.ref_check.setChecked(True)
        qapp.processEvents()

        # Production capture and malformed reference cannot replace state.
        current_ref = win._reference
        prod_ref = tmp_path / "prod.spectrum-ref.json"
        sp.save_reference_file(
            prod_ref,
            sp.reference_from_frame(make_frame(), source_gui=sp.GUI_PRODUCTION),
        )
        with pytest.raises(sp.SpectrumFileError, match="expected"):
            win.load_reference_capture(prod_ref)
        assert win._reference is current_ref
        bad_ref = tmp_path / "bad.spectrum-ref.json"
        bad_ref.write_text("{broken", encoding="utf-8")
        monkeypatch.setattr(
            sw.QFileDialog, "getOpenFileName", lambda *args, **kwargs: (str(bad_ref), "")
        )
        win._streaming = True
        win._on_load_reference()
        assert "Reference error" in win.status_label.text()
        assert win._reference is current_ref
        assert win._streaming is True
        win.clear_reference()
        assert win._reference is None
        assert win.ref_check.isEnabled() is False
        assert win.ref_curve0.isVisible() is False
    finally:
        win.close()
        qapp.processEvents()


def test_channel_rename_and_ref_markers_production(
    window: SpectrumWindow, qapp, tmp_path
) -> None:
    window.ingest_frame(make_frame(ch0_peak_db=-6.0, ch1_peak_db=-12.0))
    window.add_marker_at_bin(205, 0)
    window._update_cursor(205 * 100000 / 4096)
    qapp.processEvents()

    window.set_channel_names(
        {
            "ch0": "DUT",
            "ch1": "Monitor",
            "ref0": "Golden CH0",
            "ref1": "Golden CH1",
        }
    )
    qapp.processEvents()
    assert window.ch0_check.text() == "DUT (A0)"
    assert window.ch1_check.text() == "Monitor (A1)"
    assert window.peak_label.text().startswith("Peak  DUT:")
    assert "Monitor:" in window.peak_label.text()
    assert "DUT -6.00 dBFS" in window.cursor_label.text()
    assert window.marker_table.item(0, 1).text() == "DUT"
    assert "M1 DUT" in window._marker_graphics[0][1].toPlainText()
    assert window.marker_channel_combo.itemText(
        window.marker_channel_combo.findData("ref0")
    ) == "Golden CH0"
    assert window.legend_item.getLabel(window.curve0).text == "DUT"
    assert "Channel names updated" in window.status_label.text()

    # References must be loaded before adding reference markers.
    window.marker_channel_combo.setCurrentIndex(
        window.marker_channel_combo.findData("ref0")
    )
    assert window.add_marker_at_bin(205, "ref0") is None
    assert "No reference capture loaded" in window.status_label.text()

    ref_path = tmp_path / "golden.spectrum-ref.json"
    window.save_reference_capture(ref_path)
    # Live frame is lower than the captured reference by 14 dB.
    window.ingest_frame(make_frame(frame_seq=2, ch0_peak_db=-20.0, ch1_peak_db=-25.0))
    window.load_reference_capture(ref_path)
    window._clear_markers()
    window.marker_channel_combo.setCurrentIndex(
        window.marker_channel_combo.findData("ch0")
    )
    window.add_marker_at_bin(205, 0)
    window.marker_channel_combo.setCurrentIndex(
        window.marker_channel_combo.findData("ref0")
    )
    window._add_peak_marker()
    qapp.processEvents()
    assert len(window._markers) == 2
    assert window._markers[1] == {"bin": 205, "channel": "ref0"}
    assert window.marker_table.item(0, 1).text() == "DUT"
    assert window.marker_table.item(1, 1).text() == "Golden CH0"
    assert window.marker_table.item(1, 2).text() == "5.005 kHz"
    assert window.marker_table.item(1, 4).text() == "0.0 Hz"
    assert window.marker_table.item(1, 5).text() == "+14.00"
    assert "Golden CH0" in window.status_label.text()

    # Reference marker uses the reference capture's own bin spacing.
    other = tmp_path / "other-ref.spectrum-ref.json"
    sp.save_reference_file(
        other,
        sp.reference_from_frame(
            make_frame(rate=200000, fft_size=1024), source_gui=sp.GUI_PRODUCTION
        ),
    )
    window.load_reference_capture(other)
    window._clear_markers()
    window.marker_channel_combo.setCurrentIndex(
        window.marker_channel_combo.findData("ref0")
    )
    assert window.add_marker_at_freq(102 * 200000 / 1024, "ref0") == 1
    qapp.processEvents()
    assert window._markers == [{"bin": 102, "channel": "ref0"}]
    assert window.marker_table.item(0, 2).text() == "19.922 kHz"

    # Renamed channels and marker selection survive project save/load.
    window.marker_channel_combo.setCurrentIndex(
        window.marker_channel_combo.findData("ref1")
    )
    project_path = tmp_path / "named.spectrum-project.json"
    window.save_project(project_path)
    window.set_channel_names(
        {"ch0": "CH0", "ch1": "CH1", "ref0": "Ref CH0", "ref1": "Ref CH1"}
    )
    window.marker_channel_combo.setCurrentIndex(
        window.marker_channel_combo.findData("ch0")
    )
    window.load_project(project_path)
    qapp.processEvents()
    assert window._channel_names == {
        "ch0": "DUT",
        "ch1": "Monitor",
        "ref0": "Golden CH0",
        "ref1": "Golden CH1",
    }
    assert window.ch0_check.text() == "DUT (A0)"
    assert window.marker_channel_combo.currentData() == "ref1"
    assert window.marker_table.item(0, 1).text() == "Golden CH0"


def test_channel_rename_and_ref_markers_hf(
    qapp, fake_client: FakeSpectrumClient, tmp_path
) -> None:
    win = SpectrumHFWindow(client=fake_client)
    try:
        win.ingest_frame(make_frame(rate=5400000, fft_size=1024, ch0_peak_db=-6.0))
        ref_path = tmp_path / "hf-ref.spectrum-ref.json"
        win.save_reference_capture(ref_path)
        win.ingest_frame(
            make_frame(frame_seq=2, rate=5400000, fft_size=1024, ch0_peak_db=-20.0)
        )
        win.load_reference_capture(ref_path)
        win.set_channel_names({"ch0": "Live", "ref0": "Saved"})
        qapp.processEvents()
        assert win.ch0_check.text() == "Live live"
        assert win.peak_label.text().startswith("Peak Live:")
        assert win.marker_channel_combo.itemText(
            win.marker_channel_combo.findData("ref0")
        ) == "Saved"
        assert [win.marker_channel_combo.itemData(i) for i in range(
            win.marker_channel_combo.count()
        )] == ["ch0", "ref0"]
        assert win.legend_item.getLabel(win.curve0).text == "Live"
        assert win.legend_item.getLabel(win.ref_curve0).text == "Saved"

        win.marker_channel_combo.setCurrentIndex(
            win.marker_channel_combo.findData("ch0")
        )
        win.add_marker_at_bin(102, 0)
        win.marker_channel_combo.setCurrentIndex(
            win.marker_channel_combo.findData("ref0")
        )
        win._add_peak_marker()
        qapp.processEvents()
        assert len(win._markers) == 2
        assert win._markers[1] == {"bin": 102, "channel": "ref0"}
        assert win.marker_table.item(0, 1).text() == "Live"
        assert win.marker_table.item(1, 1).text() == "Saved"
        assert win.marker_table.item(1, 4).text() == "0.0 Hz"
        assert win.marker_table.item(1, 5).text() == "+14.00"

        path = tmp_path / "hf-named.spectrum-project.json"
        win.save_project(path)
        win.set_channel_names({"ch0": "CH0", "ref0": "Ref CH0"})
        win.marker_channel_combo.setCurrentIndex(0)
        win.load_project(path)
        qapp.processEvents()
        assert win._channel_names == {"ch0": "Live", "ref0": "Saved"}
        assert win.ch0_check.text() == "Live live"
        assert win.marker_channel_combo.currentData() == "ref0"
        assert win.marker_table.item(1, 1).text() == "Saved"
    finally:
        win.close()
        qapp.processEvents()

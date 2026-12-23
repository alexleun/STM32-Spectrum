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
    assert window.waterfall_img.image.shape == (80, 2049)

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
    assert window.waterfall_img.image.shape == (80, 2049)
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

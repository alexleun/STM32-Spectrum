from __future__ import annotations

import time

import numpy as np
import pytest

from stm32daq import protocol as p
from stm32daq.gui import spectrum_app
from stm32daq.gui.spectrum_window import SpectrumWindow
from stm32daq.pidlock import LockError
from stm32daq.spectrum_client import SpectrumClientStats, SpectrumFrame
from stm32daq.spectrum_math import db_to_code


def make_frame(
    *,
    frame_seq: int = 1,
    rate: int = 100000,
    fft_size: int = 4096,
    window: str = "hann",
    avg: int = 4,
    ch0_peak_db: float = -6.0,
    ch1_peak_db: float = -12.0,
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

    # Span selection changes the visible x range.
    index = window.span_combo.findData(50000.0)
    window.span_combo.setCurrentIndex(index)
    qapp.processEvents()
    x_range, _y_range = window.plot.viewRange()
    assert x_range[1] == pytest.approx(50000.0, rel=0.01)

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


def test_cli_spectrum_command_parses() -> None:
    from stm32daq.cli import build_parser

    args = build_parser().parse_args(
        ["spectrum", "--board", "127.0.0.1", "--data-port", "5002", "--no-connect"]
    )
    assert args.command == "spectrum"
    assert args.board == "127.0.0.1"
    assert args.data_port == 5002
    assert args.no_connect is True

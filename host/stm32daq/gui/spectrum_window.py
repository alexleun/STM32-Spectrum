"""PySide6 desktop window for STM32-Spectrum protocol v8 analysis frames."""
from __future__ import annotations

import threading
from collections import deque

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QPushButton,
    QSpinBox,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from ..protocol import SPECTRUM_FFT_SIZES, SPECTRUM_RATES
from ..spectrum_client import SpectrumClient, SpectrumFrame
from ..spectrum_math import peak_thd

PLOT_BG = "#0f141a"
PLOT_FG = "#c9d1d9"
PLOT_GRID = "#8b98a5"
CH0_COLOR = "#4fc3f7"
CH1_COLOR = "#ff922b"
WINDOWS = ("hann", "blackmanharris", "flattop")
WINDOW_LABELS = {
    "hann": "Hann",
    "blackmanharris": "Blackman-Harris",
    "flattop": "Flat-top",
}
SPANS = (
    ("Full", None),
    ("0-10 kHz", 10000.0),
    ("0-20 kHz", 20000.0),
    ("0-50 kHz", 50000.0),
    ("0-100 kHz", 100000.0),
    ("0-250 kHz", 250000.0),
    ("0-500 kHz", 500000.0),
)


class SpectrumWindow(QMainWindow):
    def __init__(
        self,
        *,
        board: str = "192.168.1.60",
        control_port: int = 5000,
        data_port: int = 5001,
        client=None,
        auto_connect: bool = False,
    ) -> None:
        super().__init__()
        self.setWindowTitle("STM32-Spectrum")
        self.resize(1280, 820)
        self.client = client if client is not None else SpectrumClient(
            board, control_port=control_port, data_port=data_port
        )
        self._owns_client = client is None
        self._control_port = control_port
        self._data_port = data_port
        self._streaming = False
        self._closed = False
        self._lock = threading.Lock()
        self._pending: deque[SpectrumFrame] = deque(maxlen=8)
        self._last_frame: SpectrumFrame | None = None
        self._history_rows = 80
        self._waterfall = np.full((self._history_rows, 2049), -120.0, dtype=np.float32)
        self._waterfall_channel = 0
        self._log_axis = False
        self._amp_db = "dBFS"

        self._build_ui()
        self.client.subscribe(self._on_frame_thread)
        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._on_timer)
        self._timer.start()
        self._status_timer = QTimer(self)
        self._status_timer.setInterval(250)
        self._status_timer.timeout.connect(self._refresh_status)
        self._status_timer.start()
        if auto_connect:
            QTimer.singleShot(0, self.connect_board)

    # -- UI ----------------------------------------------------------------

    def _build_ui(self) -> None:
        central = QWidget()
        root = QVBoxLayout(central)
        root.setContentsMargins(8, 8, 8, 8)

        connection = QGroupBox("Connection & Analyzer")
        row = QHBoxLayout(connection)
        self.board_edit = QLineEdit(self.client.board)
        self.board_edit.setFixedWidth(130)
        self.board_edit.setToolTip("Board IPv4 address")
        self.connect_btn = QPushButton("Connect && Start")
        self.stop_btn = QPushButton("Stop")
        self.connect_btn.clicked.connect(self.connect_board)
        self.stop_btn.clicked.connect(self.stop_streaming)

        self.rate_combo = QComboBox()
        for rate in SPECTRUM_RATES:
            self.rate_combo.addItem(f"{rate // 1000} kSPS", rate)
        self.fft_combo = QComboBox()
        for size in SPECTRUM_FFT_SIZES:
            self.fft_combo.addItem(str(size), size)
        self.fft_combo.setCurrentIndex(2)
        self.window_combo = QComboBox()
        for name in WINDOWS:
            self.window_combo.addItem(WINDOW_LABELS[name], name)
        self.avg_spin = QSpinBox()
        self.avg_spin.setRange(1, 64)
        self.avg_spin.setValue(4)
        self.fps_spin = QSpinBox()
        self.fps_spin.setRange(1, 50)
        self.fps_spin.setValue(15)
        self.apply_btn = QPushButton("Apply")
        self.apply_btn.clicked.connect(self.apply_config)

        row.addWidget(QLabel("Board"))
        row.addWidget(self.board_edit)
        row.addWidget(self.connect_btn)
        row.addWidget(self.stop_btn)
        row.addSpacing(12)
        row.addWidget(QLabel("Rate"))
        row.addWidget(self.rate_combo)
        row.addWidget(QLabel("FFT"))
        row.addWidget(self.fft_combo)
        row.addWidget(QLabel("Window"))
        row.addWidget(self.window_combo)
        row.addWidget(QLabel("Avg"))
        row.addWidget(self.avg_spin)
        row.addWidget(QLabel("FPS"))
        row.addWidget(self.fps_spin)
        row.addWidget(self.apply_btn)
        row.addStretch(1)
        root.addWidget(connection)

        controls = QHBoxLayout()
        self.ch0_check = QCheckBox("CH0 (A0)")
        self.ch0_check.setChecked(True)
        self.ch1_check = QCheckBox("CH1 (A1)")
        self.ch1_check.setChecked(True)
        self.ch0_check.toggled.connect(self._update_curves)
        self.ch1_check.toggled.connect(self._update_curves)
        self.amp_combo = QComboBox()
        self.amp_combo.addItems(["dBFS", "dBc"])
        self.amp_combo.currentTextChanged.connect(self._on_amp_mode)
        self.log_check = QCheckBox("Log frequency")
        self.log_check.toggled.connect(self._on_log_axis)
        self.span_combo = QComboBox()
        for label, limit in SPANS:
            self.span_combo.addItem(label, limit)
        self.span_combo.currentIndexChanged.connect(self._apply_span)
        self.waterfall_combo = QComboBox()
        self.waterfall_combo.addItem("CH0", 0)
        self.waterfall_combo.addItem("CH1", 1)
        self.waterfall_combo.currentIndexChanged.connect(self._on_waterfall_channel)
        controls.addWidget(self.ch0_check)
        controls.addWidget(self.ch1_check)
        controls.addSpacing(12)
        controls.addWidget(QLabel("Scale"))
        controls.addWidget(self.amp_combo)
        controls.addWidget(self.log_check)
        controls.addWidget(QLabel("Span"))
        controls.addWidget(self.span_combo)
        controls.addSpacing(12)
        controls.addWidget(QLabel("Waterfall"))
        controls.addWidget(self.waterfall_combo)
        controls.addStretch(1)
        root.addLayout(controls)

        splitter = QSplitter(Qt.Vertical)
        self.plot = pg.PlotWidget(title="Spectrum")
        self.plot.setBackground(PLOT_BG)
        self.plot.showGrid(x=True, y=True, alpha=0.25)
        self.plot.setLabel("left", "Magnitude", units="dBFS")
        self.plot.setLabel("bottom", "Frequency", units="Hz")
        self.plot.addLegend(offset=(8, 8))
        self.curve0 = self.plot.plot([], [], pen=pg.mkPen(CH0_COLOR, width=2), name="CH0")
        self.curve1 = self.plot.plot([], [], pen=pg.mkPen(CH1_COLOR, width=2), name="CH1")
        self.plot.setYRange(-120, 5, padding=0)
        self.plot.scene().sigMouseMoved.connect(self._on_mouse_moved)
        splitter.addWidget(self.plot)

        self.waterfall_plot = pg.PlotWidget(title="Waterfall")
        self.waterfall_plot.setBackground(PLOT_BG)
        self.waterfall_plot.setLabel("left", "History", units="s")
        self.waterfall_plot.setLabel("bottom", "Frequency", units="Hz")
        self.waterfall_img = pg.ImageItem()
        self.waterfall_plot.addItem(self.waterfall_img)
        self.waterfall_plot.setYRange(-self._history_rows / 15.0, 0.0, padding=0)
        splitter.addWidget(self.waterfall_plot)
        splitter.setSizes([500, 240])
        root.addWidget(splitter, 1)

        self.peak_label = QLabel("Peak: --")
        self.peak_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.cursor_label = QLabel("Cursor: --")
        self.cursor_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.status_label = QLabel("Disconnected")
        self.status_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        root.addWidget(self.peak_label)
        root.addWidget(self.cursor_label)
        root.addWidget(self.status_label)
        self.setCentralWidget(central)

    # -- analyzer controls -------------------------------------------------

    def selected_config(self) -> dict:
        return {
            "rate": int(self.rate_combo.currentData()),
            "fft_size": int(self.fft_combo.currentData()),
            "window": str(self.window_combo.currentData()),
            "avg": int(self.avg_spin.value()),
            "fps": int(self.fps_spin.value()),
        }

    def apply_config(self) -> None:
        cfg = self.selected_config()
        was_streaming = self._streaming
        try:
            if was_streaming:
                self.client.stop()
                self._streaming = False
            self.client.configure(**cfg)
            if was_streaming:
                self.client.start()
                self._streaming = True
            self.status_label.setText(
                f"Config applied: rate={cfg['rate']} fft={cfg['fft_size']} "
                f"window={cfg['window']} avg={cfg['avg']} fps={cfg['fps']}"
            )
        except Exception as exc:
            self.status_label.setText(f"Config error: {exc}")

    def connect_board(self) -> None:
        board = self.board_edit.text().strip() or self.client.board
        try:
            if getattr(self.client, "board", board) != board:
                if self._owns_client:
                    try:
                        self.client.close()
                    except Exception:
                        pass
                    self.client = SpectrumClient(
                        board, control_port=self._control_port, data_port=self._data_port
                    )
                    self.client.subscribe(self._on_frame_thread)
                else:
                    self.client.board = board
            self.client.connect()
            self.apply_config()
            self.client.start()
            self._streaming = True
            self.status_label.setText(f"Connected to {board}:{self._control_port}, streaming")
        except Exception as exc:
            self._streaming = False
            self.status_label.setText(f"Connection error: {exc}")

    def stop_streaming(self) -> None:
        try:
            self.client.stop()
        except Exception as exc:
            self.status_label.setText(f"Stop error: {exc}")
        self._streaming = False
        self.status_label.setText("Stream stopped")

    # -- frame intake / display -------------------------------------------

    def _on_frame_thread(self, frame: SpectrumFrame) -> None:
        if self._closed:
            return
        with self._lock:
            self._pending.append(frame)

    def ingest_frame(self, frame: SpectrumFrame) -> None:
        """Apply one frame on the GUI thread (also used by tests)."""
        self._last_frame = frame
        self._update_curves()
        self._push_waterfall(frame)
        self._update_peak(frame)

    def _on_timer(self) -> None:
        latest = None
        with self._lock:
            while self._pending:
                latest = self._pending.popleft()
        if latest is not None:
            self.ingest_frame(latest)
        self._refresh_status()

    def _metrics(self, frame: SpectrumFrame) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        x = np.arange(frame.bins, dtype=np.float64) * (
            float(frame.sample_rate_hz) / float(frame.fft_size)
        )
        y0 = np.asarray(frame.mag_ch0, dtype=np.float32) / 256.0 - 120.0
        y1 = np.asarray(frame.mag_ch1, dtype=np.float32) / 256.0 - 120.0
        if self._amp_db == "dBc":
            peak0 = float(np.max(y0[1:])) if len(y0) > 1 else float(np.max(y0))
            peak1 = float(np.max(y1[1:])) if len(y1) > 1 else float(np.max(y1))
            y0 = y0 - peak0
            y1 = y1 - peak1
        if self._log_axis:
            x = x[1:]
            y0 = y0[1:]
            y1 = y1[1:]
        return x, y0, y1

    def _update_curves(self, *_args) -> None:
        frame = self._last_frame
        if frame is None:
            return
        x, y0, y1 = self._metrics(frame)
        self.curve0.setData(x, y0)
        self.curve1.setData(x, y1)
        self.curve0.setVisible(self.ch0_check.isChecked())
        self.curve1.setVisible(self.ch1_check.isChecked())

    def _push_waterfall(self, frame: SpectrumFrame) -> None:
        mags = frame.mag_ch0 if self._waterfall_channel == 0 else frame.mag_ch1
        row = np.asarray(mags, dtype=np.float32) / 256.0 - 120.0
        bins = min(len(row), self._waterfall.shape[1])
        if bins < self._waterfall.shape[1]:
            row = np.pad(row, (0, self._waterfall.shape[1] - bins), constant_values=-120.0)
        self._waterfall = np.roll(self._waterfall, -1, axis=0)
        self._waterfall[-1, :] = row
        max_freq = float(frame.sample_rate_hz) / 2.0
        self.waterfall_img.setImage(self._waterfall, autoLevels=False, levels=(-120.0, 0.0))
        self.waterfall_img.setRect(
            QRectF(0.0, -self._history_rows * 0.1, max_freq, self._history_rows * 0.1)
        )
        self.waterfall_plot.setXRange(0.0, max_freq, padding=0)

    def _update_peak(self, frame: SpectrumFrame) -> None:
        p0 = peak_thd(frame.mag_ch0, frame.sample_rate_hz, frame.fft_size)
        p1 = peak_thd(frame.mag_ch1, frame.sample_rate_hz, frame.fft_size)
        self.peak_label.setText(
            f"Peak  CH0: {p0.freq_hz / 1000.0:.3f} kHz  {p0.dbfs:+.2f} dBFS  "
            f"THD {p0.thd_percent:.2f}%   |   "
            f"CH1: {p1.freq_hz / 1000.0:.3f} kHz  {p1.dbfs:+.2f} dBFS  "
            f"THD {p1.thd_percent:.2f}%"
        )

    def _on_mouse_moved(self, position) -> None:
        if self._last_frame is None:
            return
        view = self.plot.getPlotItem().getViewBox()
        if not view.sceneBoundingRect().contains(position):
            return
        point = view.mapSceneToView(position)
        freq = 10.0 ** point.x() if self._log_axis else point.x()
        if freq >= 0.0:
            self._update_cursor(freq)

    def _update_cursor(self, freq_hz: float) -> None:
        frame = self._last_frame
        if frame is None:
            self.cursor_label.setText("Cursor: --")
            return
        bin_index = int(round(freq_hz * frame.fft_size / max(frame.sample_rate_hz, 1)))
        bin_index = max(0, min(frame.bins - 1, bin_index))
        db0 = frame.mag_ch0[bin_index] / 256.0 - 120.0
        db1 = frame.mag_ch1[bin_index] / 256.0 - 120.0
        freq = bin_index * frame.sample_rate_hz / frame.fft_size
        self.cursor_label.setText(
            f"Cursor: {freq / 1000.0:.3f} kHz  "
            f"CH0 {db0:+.2f} dBFS  CH1 {db1:+.2f} dBFS"
        )

    def _on_amp_mode(self, text: str) -> None:
        self._amp_db = text
        self.plot.setLabel(
            "left", "Magnitude", units="dBc" if text == "dBc" else "dBFS"
        )
        self._update_curves()

    def _on_log_axis(self, checked: bool) -> None:
        self._log_axis = checked
        self.plot.getPlotItem().setLogMode(x=checked, y=False)
        self._update_curves()

    def _apply_span(self, *_args) -> None:
        limit = self.span_combo.currentData()
        if limit is None:
            self.plot.enableAutoRange(axis="x")
        else:
            self.plot.setXRange(0.0, float(limit), padding=0)

    def _on_waterfall_channel(self, *_args) -> None:
        self._waterfall_channel = int(self.waterfall_combo.currentData())

    def _refresh_status(self) -> None:
        if self._closed:
            return
        try:
            stats = self.client.snapshot()
            text = (
                f"packets={stats.packets} frames={stats.frames} invalid={stats.invalid} "
                f"lost={stats.lost} dropped_frames={stats.dropped_frames} "
                f"rate={stats.sample_rate_hz} fft={stats.fft_size} bins={stats.bins} "
                f"window={stats.window} avg={stats.avg} "
                f"ppf={stats.pps:.1f} fps={stats.fps:.1f} "
                f"{'connected' if stats.connected else 'waiting'}"
            )
            self.status_label.setText(text)
        except Exception:
            pass

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802
        self._closed = True
        self._timer.stop()
        self._status_timer.stop()
        try:
            self.client.unsubscribe(self._on_frame_thread)
        except Exception:
            pass
        if self._owns_client:
            try:
                self.client.close()
            except Exception:
                pass
        else:
            try:
                self.client.stop()
            except Exception:
                pass
        super().closeEvent(event)

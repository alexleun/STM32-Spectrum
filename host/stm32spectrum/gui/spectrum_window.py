"""PySide6 desktop window for STM32-Spectrum spectrum frames (v8/v9)."""
from __future__ import annotations

import math
import threading
import time
from collections import deque
from pathlib import Path
from typing import Any

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import (
    QAction,
    QCloseEvent,
    QColor,
    QKeySequence,
    QLinearGradient,
    QPainter,
    QShortcut,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDockWidget,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QToolBar,
    QVBoxLayout,
    QWidget,
)

from .. import __version__
from .. import spectrum_compensation as compensation_io
from .. import spectrum_project as project_io
from .. import spectrum_waterfall as waterfall_io
from ..protocol import SPECTRUM_FFT_SIZES, SPECTRUM_RATES
from ..spectrum_client import SpectrumClient, SpectrumFrame
from ..spectrum_math import peak_thd, peak_thd_from_db
from ..spectrum_traces import (
    DB_FLOOR,
    MarkerReading,
    TraceAccumulator,
    find_next_peak,
    find_next_peak_db,
    marker_delta,
    marker_reading,
    marker_reading_db,
)

PLOT_BG = "#0f141a"
PLOT_FG = "#c9d1d9"
PLOT_GRID = "#8b98a5"
CH0_COLOR = "#4fc3f7"
CH1_COLOR = "#ff922b"
DIFF_COLOR = "#69db7c"
RATIO_COLOR = "#ffd43b"
PHASE_COLOR = "#b197fc"
MAX_COLOR = "#ff6b6b"
MIN_COLOR = "#4dabf7"
AVG_COLOR = "#ffd43b"
REF_CH0_COLOR = "#80deea"
REF_CH1_COLOR = "#ffcc80"
MARKER_COLORS = (
    "#ffd43b", "#ff6b6b", "#69db7c", "#b197fc",
    "#4fc3f7", "#ffa94d", "#f783ac", "#63e6be",
)
MAX_MARKERS = 8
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
PHASE_FLOOR_DB = -100.0


class WaterfallTimeAxis(pg.AxisItem):
    """Y axis for waterfall elapsed-time values with optional clock timestamps."""

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.latest_ts = 0.0
        self.use_timestamps = True

    def set_reference(self, latest_ts: float, use_timestamps: bool) -> None:
        self.latest_ts = float(latest_ts)
        self.use_timestamps = bool(use_timestamps)
        self.picture = None
        self.update()

    def tickStrings(self, values, scale, spacing):  # noqa: N802
        if self.use_timestamps and self.latest_ts > 0.0:
            fmt = "%H:%M:%S" if abs(spacing) < 60.0 else "%H:%M"
            result = []
            for value in values:
                try:
                    result.append(
                        time.strftime(fmt, time.localtime(self.latest_ts + value))
                    )
                except (ValueError, OverflowError, OSError):
                    result.append("")
            return result
        if abs(spacing) < 1.0 and spacing != 0:
            return [f"{value:.2f}" for value in values]
        return [f"{value:.0f}" for value in values]


class WaterfallColorLegend(QWidget):
    """Compact vertical dBFS colour scale legend for the waterfall."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._colormap_name = waterfall_io.DEFAULT_COLORMAP
        self._colors = waterfall_io.colormap_colors(self._colormap_name)
        self.setFixedWidth(80)
        self.setMinimumHeight(100)
        self.setToolTip("Waterfall colour scale (dBFS)")

    @property
    def colormap_name(self) -> str:
        return self._colormap_name

    def colormap_colors(self) -> list[tuple[int, int, int]]:
        return list(self._colors)

    def set_colormap(self, name: str) -> None:
        if name == self._colormap_name:
            return
        self._colormap_name = name
        self._colors = waterfall_io.colormap_colors(name)
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        width = self.width()
        height = self.height()
        top = 12.0
        bottom = max(top + 2.0, height - 8.0)
        left = 8.0
        bar_w = 16.0
        bar_h = bottom - top
        gradient = QLinearGradient(left, top, left, bottom)
        for index in (255, 192, 128, 64, 0):
            gradient.setColorAt(index / 255.0, QColor(*self._colors[index]))
        painter.fillRect(QRectF(left, top, bar_w, bar_h), gradient)
        painter.setPen(QColor(PLOT_FG))
        font = painter.font()
        font.setPointSize(8)
        painter.setFont(font)
        for db in (0, -20, -40, -60, -80, -100, -120):
            fraction = (0.0 - db) / 120.0
            y = top + fraction * bar_h
            painter.drawText(
                QRectF(left + bar_w + 4.0, y - 8.0, width - left - bar_w - 4.0, 16.0),
                int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft),
                f"{db}",
            )
        painter.drawText(
            QRectF(left, 0.0, width - left, top),
            int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
            "dBFS",
        )
        painter.setPen(QColor(PLOT_GRID))
        painter.drawRect(QRectF(left, top, bar_w, bar_h))
        painter.end()


def format_frequency_hz(freq_hz: float, *, signed: bool = False) -> str:
    """Format a frequency with an automatic Hz / kHz / MHz unit."""
    magnitude = abs(float(freq_hz))
    if magnitude >= 1_000_000.0:
        scale, unit, decimals = 1_000_000.0, "MHz", 3
    elif magnitude >= 1_000.0:
        scale, unit, decimals = 1_000.0, "kHz", 3
    else:
        scale, unit, decimals = 1.0, "Hz", 1
    value = float(freq_hz) / scale
    prefix = "+" if signed and value > 0 else ""
    return f"{prefix}{value:.{decimals}f} {unit}"


class SpectrumWindow(QMainWindow):
    PROJECT_GUI = project_io.GUI_PRODUCTION
    PROJECT_FILE_FILTER = "Spectrum project (*.spectrum-project.json);;JSON files (*.json)"
    REFERENCE_FILE_FILTER = "Reference capture (*.spectrum-ref.json);;JSON files (*.json)"
    DEFAULT_CHANNEL_NAMES = project_io.PRODUCTION_CHANNEL_NAMES
    MARKER_CHANNEL_KEYS = ("ch0", "ch1", "ref0", "ref1")
    WATERFALL_CHANNELS = 2
    WATERFALL_FILE_FILTER = (
        "Waterfall log (*.spectrum-waterfall.json.gz);;Gzip files (*.gz);;All files (*)"
    )
    RESPONSE_FILE_FILTER = (
        "Frequency response calibration (*.spectrum-response.json);;JSON files (*.json)"
    )
    CHANNEL_NAME_FIELDS = (
        ("ch0", "CH0 channel name"),
        ("ch1", "CH1 channel name"),
        ("ref0", "Reference CH0 name"),
        ("ref1", "Reference CH1 name"),
    )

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
        self._waterfall_history = waterfall_io.WaterfallHistory(
            channels=self.WATERFALL_CHANNELS,
            bins=2049,
            history_seconds=waterfall_io.DEFAULT_HISTORY_SECONDS,
            max_rows=waterfall_io.DEFAULT_MAX_ROWS,
        )
        self._waterfall_sample_rate_hz: int | None = None
        self._waterfall_fft_size: int | None = None
        self._waterfall_colormap_name = waterfall_io.DEFAULT_COLORMAP
        self._waterfall = np.empty((0, 2049), dtype=np.float32)
        self._waterfall_channel = 0
        self._log_axis = False
        self._amp_db = "dBFS"
        self._has_phase = False
        self._trace_channel = 0
        self._trace_accumulators = [
            TraceAccumulator(avg_frames=16),
            TraceAccumulator(avg_frames=16),
        ]
        self._markers: list[dict] = []
        self._marker_graphics: list[tuple[pg.InfiniteLine, pg.TextItem]] = []
        self._marker_readings: list[MarkerReading] = []
        self._selected_marker_index: int | None = None
        self._cursor_freq_hz: float | None = None
        self._reference: project_io.ReferenceCapture | None = None
        self._compensation_calibration: compensation_io.ResponseCalibration | None = None
        self._compensation_settings = compensation_io.CompensationSettings()
        self._compensation_revision = 0
        self._compensation_cache_key: tuple | None = None
        self._compensation_cache: np.ndarray | None = None
        self._compensation_error: str | None = None
        self._status_override_until = 0.0
        self._channel_names = dict(self.DEFAULT_CHANNEL_NAMES)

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
        self.connect_btn = QPushButton("Connect && Start")
        self.stop_btn = QPushButton("Stop")
        self.connect_btn.clicked.connect(self.connect_board)
        self.stop_btn.clicked.connect(self.stop_streaming)
        self.default_btn = QPushButton("Default")
        self.default_btn.setToolTip("Restore default analyzer and display settings")
        self.default_btn.clicked.connect(self._on_default)
        self.auto_btn = QPushButton("Auto")
        self.auto_btn.setToolTip("Auto-fit vertical scale to the selected trace and full span")
        self.auto_btn.clicked.connect(self._on_auto)

        self.board_edit = QLineEdit(self.client.board)
        self.board_edit.setToolTip("Board IPv4 address")
        self.rate_combo = QComboBox()
        for rate in SPECTRUM_RATES:
            self.rate_combo.addItem(f"{rate // 1000} kSPS", rate)
        self.rate_combo.setToolTip(
            "Per-channel sample rate; Nyquist/Full span = rate / 2 (1 MSPS = 2 MSPS aggregate for 2 channels)"
        )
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

        self.ch0_check = QCheckBox("CH0 (A0)")
        self.ch0_check.setChecked(True)
        self.ch1_check = QCheckBox("CH1 (A1)")
        self.ch1_check.setChecked(True)
        self.ch0_check.toggled.connect(self._update_curves)
        self.ch1_check.toggled.connect(self._update_curves)
        self.ref_check = QCheckBox("Reference")
        self.ref_check.setChecked(False)
        self.ref_check.setEnabled(False)
        self.ref_check.setToolTip("Show the loaded reference capture overlay")
        self.ref_check.toggled.connect(self._update_reference_curves)
        self.amp_combo = QComboBox()
        self.amp_combo.addItems(["dBFS", "dBc"])
        self.amp_combo.currentTextChanged.connect(self._on_amp_mode)
        self.log_check = QCheckBox("Log frequency")
        self.log_check.toggled.connect(self._on_log_axis)
        self.legend_check = QCheckBox("Legend")
        self.legend_check.setChecked(False)
        self.legend_check.toggled.connect(self._on_legend_toggled)
        self.cursor_check = QCheckBox("Cursor")
        self.cursor_check.setChecked(True)
        self.cursor_check.setToolTip("Show spectrum crosshair cursor and frequency/dB readout")
        self.cursor_check.toggled.connect(self._on_cursor_toggled)
        self.waterfall_combo = QComboBox()
        self.waterfall_combo.addItem("CH0", 0)
        self.waterfall_combo.addItem("CH1", 1)
        self.waterfall_combo.currentIndexChanged.connect(self._on_waterfall_channel)
        self.diff_check = QCheckBox("CH1-CH0")
        self.diff_check.setChecked(False)
        self.diff_check.setToolTip("Show CH1 minus CH0 magnitude in dB")
        self.diff_check.toggled.connect(self._update_curves)
        self.ratio_check = QCheckBox("CH1/CH0")
        self.ratio_check.setChecked(False)
        self.ratio_check.setToolTip("Show CH1/CH0 magnitude ratio in dB")
        self.ratio_check.toggled.connect(self._update_curves)
        self.phase_check = QCheckBox("Phase view")
        self.phase_check.setChecked(True)
        self.phase_check.toggled.connect(self._update_curves)

        self.freq_start_spin = QDoubleSpinBox()
        self.freq_start_spin.setRange(0.0, 500.0)
        self.freq_start_spin.setDecimals(2)
        self.freq_start_spin.setSingleStep(1.0)
        self.freq_start_spin.setSuffix(" kHz")
        self.freq_start_spin.setKeyboardTracking(False)
        self.freq_start_spin.setValue(0.0)
        self.freq_stop_spin = QDoubleSpinBox()
        self.freq_stop_spin.setRange(0.0, 500.0)
        self.freq_stop_spin.setDecimals(2)
        self.freq_stop_spin.setSingleStep(1.0)
        self.freq_stop_spin.setSuffix(" kHz")
        self.freq_stop_spin.setKeyboardTracking(False)
        self.freq_stop_spin.setValue(self._nyquist_khz())
        self.full_span_btn = QPushButton("Full span")
        self.full_span_btn.setToolTip("Set frequency range to 0 .. current Nyquist")
        self.full_span_btn.clicked.connect(self._set_full_span)

        self.trace_channel_combo = QComboBox()
        self.trace_channel_combo.addItem("CH0", 0)
        self.trace_channel_combo.addItem("CH1", 1)
        self.trace_channel_combo.currentIndexChanged.connect(self._on_trace_channel)
        self.max_check = QCheckBox("Max hold")
        self.max_check.setChecked(False)
        self.max_check.toggled.connect(self._update_curves)
        self.min_check = QCheckBox("Min hold")
        self.min_check.setChecked(False)
        self.min_check.toggled.connect(self._update_curves)
        self.avg_check = QCheckBox("Avg trace")
        self.avg_check.setChecked(False)
        self.avg_check.toggled.connect(self._update_curves)
        self.avg_frames_spin = QSpinBox()
        self.avg_frames_spin.setRange(1, 256)
        self.avg_frames_spin.setValue(16)
        self.avg_frames_spin.setToolTip("Average trace window (frames, linear power)")
        self.avg_frames_spin.valueChanged.connect(self._on_avg_frames_changed)
        self.clear_traces_btn = QPushButton("Clear traces")
        self.clear_traces_btn.clicked.connect(self._clear_traces)

        self.peak_marker_btn = QPushButton("Peak marker")
        self.peak_marker_btn.setToolTip(
            "Add next-highest peak marker on the selected marker channel (M1 highest, M2 second-highest, ...)"
        )
        self.peak_marker_btn.clicked.connect(self._add_peak_marker)
        self.marker_channel_combo = QComboBox()
        for key in self.MARKER_CHANNEL_KEYS:
            self.marker_channel_combo.addItem(self._channel_names.get(key, key), key)
        self.marker_channel_combo.setToolTip(
            "Channel used for Peak marker and click-to-add markers"
        )
        self.marker_click_check = QCheckBox("Click to add marker")
        self.marker_click_check.setChecked(False)
        self.clear_markers_btn = QPushButton("Clear markers")
        self.clear_markers_btn.clicked.connect(self._clear_markers)
        self.delete_marker_btn = QPushButton("Delete marker")
        self.delete_marker_btn.setEnabled(False)
        self.delete_marker_btn.setToolTip(
            "Delete the marker selected in the marker table (or press Delete)"
        )
        self.delete_marker_btn.clicked.connect(self._delete_selected_marker)

        self.show_spectrum_check = QCheckBox("Spectrum view")
        self.show_spectrum_check.setChecked(True)
        self.show_waterfall_check = QCheckBox("Waterfall view")
        self.show_waterfall_check.setChecked(True)
        self.show_markers_check = QCheckBox("Marker table")
        self.show_markers_check.setChecked(True)
        self.show_spectrum_check.toggled.connect(self._on_view_toggled)
        self.show_waterfall_check.toggled.connect(self._on_view_toggled)
        self.show_markers_check.toggled.connect(self._on_view_toggled)

        # Right-side dockable setup/display panel.
        self.control_dock = QDockWidget("Setup & Display", self)
        self.control_dock.setObjectName("controlDock")
        self.control_dock.setAllowedAreas(Qt.LeftDockWidgetArea | Qt.RightDockWidgetArea)
        self.control_dock.setMinimumWidth(330)

        dock_content = QWidget()
        dock_layout = QVBoxLayout(dock_content)
        dock_layout.setContentsMargins(6, 6, 6, 6)
        dock_layout.setSpacing(6)

        analyzer_group = QGroupBox("Analyzer")
        analyzer_grid = QGridLayout(analyzer_group)
        analyzer_grid.addWidget(QLabel("Board IP"), 0, 0)
        analyzer_grid.addWidget(self.board_edit, 0, 1, 1, 3)
        analyzer_grid.addWidget(QLabel("Rate"), 1, 0)
        analyzer_grid.addWidget(self.rate_combo, 1, 1)
        analyzer_grid.addWidget(QLabel("FFT"), 1, 2)
        analyzer_grid.addWidget(self.fft_combo, 1, 3)
        analyzer_grid.addWidget(QLabel("Window"), 2, 0)
        analyzer_grid.addWidget(self.window_combo, 2, 1, 1, 3)
        analyzer_grid.addWidget(QLabel("Avg"), 3, 0)
        analyzer_grid.addWidget(self.avg_spin, 3, 1)
        analyzer_grid.addWidget(QLabel("FPS"), 3, 2)
        analyzer_grid.addWidget(self.fps_spin, 3, 3)
        analyzer_grid.addWidget(self.apply_btn, 4, 0, 1, 4)
        dock_layout.addWidget(analyzer_group)

        display_group = QGroupBox("Display")
        display_grid = QGridLayout(display_group)
        display_grid.addWidget(self.ch0_check, 0, 0)
        display_grid.addWidget(self.ch1_check, 0, 1)
        display_grid.addWidget(self.ref_check, 0, 2, 1, 2)
        display_grid.addWidget(QLabel("Scale"), 1, 0)
        display_grid.addWidget(self.amp_combo, 1, 1)
        display_grid.addWidget(self.log_check, 1, 2, 1, 2)
        display_grid.addWidget(self.legend_check, 2, 0)
        display_grid.addWidget(self.cursor_check, 2, 1)
        display_grid.addWidget(self.diff_check, 2, 2)
        display_grid.addWidget(self.ratio_check, 2, 3)
        display_grid.addWidget(QLabel("Waterfall"), 3, 0)
        display_grid.addWidget(self.waterfall_combo, 3, 1)
        display_grid.addWidget(QLabel("Start"), 4, 0)
        display_grid.addWidget(self.freq_start_spin, 4, 1)
        display_grid.addWidget(QLabel("Stop"), 4, 2)
        display_grid.addWidget(self.freq_stop_spin, 4, 3)
        display_grid.addWidget(self.full_span_btn, 5, 0, 1, 4)
        dock_layout.addWidget(display_group)
        dock_layout.addWidget(self._build_waterfall_settings_group())
        dock_layout.addWidget(self._build_compensation_group())

        traces_group = QGroupBox("Traces")
        traces_grid = QGridLayout(traces_group)
        traces_grid.addWidget(QLabel("Channel"), 0, 0)
        traces_grid.addWidget(self.trace_channel_combo, 0, 1)
        traces_grid.addWidget(self.max_check, 1, 0)
        traces_grid.addWidget(self.min_check, 1, 1)
        traces_grid.addWidget(self.avg_check, 2, 0)
        traces_grid.addWidget(QLabel("Avg frames"), 2, 1)
        traces_grid.addWidget(self.avg_frames_spin, 2, 2)
        traces_grid.addWidget(self.clear_traces_btn, 3, 0, 1, 3)
        dock_layout.addWidget(traces_group)

        markers_group = QGroupBox("Markers")
        markers_grid = QGridLayout(markers_group)
        markers_grid.addWidget(QLabel("Marker channel"), 0, 0)
        markers_grid.addWidget(self.marker_channel_combo, 0, 1)
        markers_grid.addWidget(self.peak_marker_btn, 1, 0)
        markers_grid.addWidget(self.marker_click_check, 1, 1)
        markers_grid.addWidget(self.delete_marker_btn, 2, 0)
        markers_grid.addWidget(self.clear_markers_btn, 2, 1)
        dock_layout.addWidget(markers_group)

        views_group = QGroupBox("Views")
        views_grid = QGridLayout(views_group)
        views_grid.addWidget(self.show_spectrum_check, 0, 0)
        views_grid.addWidget(self.show_waterfall_check, 0, 1)
        views_grid.addWidget(self.show_markers_check, 1, 0)
        views_grid.addWidget(self.phase_check, 1, 1)
        dock_layout.addWidget(views_group)
        dock_layout.addStretch(1)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(dock_content)
        self.control_dock.setWidget(scroll)
        self.addDockWidget(Qt.RightDockWidgetArea, self.control_dock)

        # Central plotting area.
        central = QWidget()
        root = QVBoxLayout(central)
        root.setContentsMargins(6, 6, 6, 6)

        splitter = QSplitter(Qt.Vertical)
        self.plot = pg.PlotWidget(title="Spectrum")
        self.plot.setBackground(PLOT_BG)
        self.plot.showGrid(x=True, y=True, alpha=0.25)
        self.plot.setLabel("left", "Magnitude", units="dBFS")
        self.plot.setLabel("bottom", "Frequency", units="Hz")
        self.legend_item = self.plot.addLegend(offset=(8, 8))
        self.legend_item.setVisible(False)
        self.curve0 = self.plot.plot([], [], pen=pg.mkPen(CH0_COLOR, width=2), name="CH0")
        self.curve1 = self.plot.plot([], [], pen=pg.mkPen(CH1_COLOR, width=2), name="CH1")
        self.diff_curve = self.plot.plot(
            [], [], pen=pg.mkPen(DIFF_COLOR, width=1, style=Qt.DashLine), name="CH1-CH0"
        )
        self.ratio_curve = self.plot.plot(
            [], [], pen=pg.mkPen(RATIO_COLOR, width=1, style=Qt.DotLine), name="CH1/CH0"
        )
        self.diff_curve.setVisible(False)
        self.ratio_curve.setVisible(False)
        self.ref_curve0 = self.plot.plot(
            [], [],
            pen=pg.mkPen(REF_CH0_COLOR, width=1, style=Qt.DashLine),
            name="Ref CH0",
        )
        self.ref_curve1 = self.plot.plot(
            [], [],
            pen=pg.mkPen(REF_CH1_COLOR, width=1, style=Qt.DashLine),
            name="Ref CH1",
        )
        self.ref_curve0.setVisible(False)
        self.ref_curve1.setVisible(False)
        self.max_curve = self.plot.plot(
            [], [], pen=pg.mkPen(MAX_COLOR, width=1), name="Max hold"
        )
        self.min_curve = self.plot.plot(
            [], [], pen=pg.mkPen(MIN_COLOR, width=1), name="Min hold"
        )
        self.avg_curve = self.plot.plot(
            [], [], pen=pg.mkPen(AVG_COLOR, width=1), name="Avg trace"
        )
        self.max_curve.setVisible(False)
        self.min_curve.setVisible(False)
        self.avg_curve.setVisible(False)
        self.cursor_vline = pg.InfiniteLine(
            pos=0.0,
            angle=90,
            movable=False,
            pen=pg.mkPen(PLOT_FG, width=1, style=Qt.DotLine),
        )
        self.cursor_hline = pg.InfiniteLine(
            pos=0.0,
            angle=0,
            movable=False,
            pen=pg.mkPen(PLOT_FG, width=1, style=Qt.DotLine),
        )
        self.cursor_vline.setVisible(False)
        self.cursor_hline.setVisible(False)
        self.plot.addItem(self.cursor_vline)
        self.plot.addItem(self.cursor_hline)
        self.plot.setYRange(-120, 5, padding=0)
        self.plot.scene().sigMouseMoved.connect(self._on_mouse_moved)
        self.plot.scene().sigMouseClicked.connect(self._on_mouse_clicked)
        splitter.addWidget(self.plot)

        self.waterfall_panel = self._create_waterfall_view()
        splitter.addWidget(self.waterfall_panel)

        self.phase_plot = pg.PlotWidget(title="Phase CH1-CH0")
        self.phase_plot.setBackground(PLOT_BG)
        self.phase_plot.showGrid(x=True, y=True, alpha=0.25)
        self.phase_plot.setLabel("left", "Phase", units="deg")
        self.phase_plot.setLabel("bottom", "Frequency", units="Hz")
        self.phase_plot.setYRange(-180.0, 180.0, padding=0)
        self.phase_curve = self.phase_plot.plot([], [], pen=pg.mkPen(PHASE_COLOR, width=2))
        self.phase_plot.setVisible(False)
        splitter.addWidget(self.phase_plot)
        splitter.setSizes([480, 210, 150])
        root.addWidget(splitter, 1)

        self.marker_table = QTableWidget(0, 6)
        self.marker_table.setHorizontalHeaderLabels(
            ["Marker", "Ch", "Freq", "dBFS", "dFreq", "d dB"]
        )
        self.marker_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.marker_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.marker_table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.marker_table.setMaximumHeight(120)
        self.marker_table.itemSelectionChanged.connect(self._on_marker_selection_changed)
        self.delete_marker_shortcut = QShortcut(QKeySequence("Delete"), self.marker_table)
        self.delete_marker_shortcut.setContext(Qt.WidgetWithChildrenShortcut)
        self.delete_marker_shortcut.activated.connect(self._delete_selected_marker)
        for col, width in enumerate((70, 50, 110, 85, 110, 80)):
            self.marker_table.setColumnWidth(col, width)
        root.addWidget(self.marker_table)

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

        self.freq_start_spin.valueChanged.connect(self._apply_frequency_range)
        self.freq_stop_spin.valueChanged.connect(self._apply_frequency_range)
        self.freq_start_spin.editingFinished.connect(self._apply_frequency_range)
        self.freq_stop_spin.editingFinished.connect(self._apply_frequency_range)
        self.rate_combo.currentIndexChanged.connect(self._on_rate_for_range)
        self._sync_frequency_spin_limits(full_span=True)
        self._build_menus()
        self._on_view_toggled()
        self._apply_frequency_range()

    def _make_toolbar_toggle(
        self, text: str, checkbox: QCheckBox, tooltip: str = ""
    ) -> QPushButton:
        button = QPushButton(text)
        button.setCheckable(True)
        button.setChecked(checkbox.isChecked())
        button.setEnabled(checkbox.isEnabled())
        button.setToolTip(tooltip or checkbox.toolTip())
        button.toggled.connect(checkbox.setChecked)
        checkbox.toggled.connect(button.setChecked)
        return button

    def _sync_toolbar_buttons(self) -> None:
        for button_name, checkbox_name in (
            ("ch0_display_btn", "ch0_check"),
            ("ch1_display_btn", "ch1_check"),
            ("ref_display_btn", "ref_check"),
            ("spectrum_view_btn", "show_spectrum_check"),
            ("waterfall_view_btn", "show_waterfall_check"),
            ("markers_view_btn", "show_markers_check"),
            ("phase_view_btn", "phase_check"),
            ("max_hold_btn", "max_check"),
            ("min_hold_btn", "min_check"),
        ):
            button = getattr(self, button_name, None)
            checkbox = getattr(self, checkbox_name, None)
            if button is None or checkbox is None:
                continue
            button.blockSignals(True)
            button.setChecked(checkbox.isChecked())
            button.setEnabled(checkbox.isEnabled())
            button.blockSignals(False)

    def _add_quick_toolbar_buttons(self) -> None:
        self.toolbar.addSeparator()
        self.peak_marker_toolbar_btn = QPushButton("Peak marker")
        self.peak_marker_toolbar_btn.setToolTip(
            "Add next-highest peak marker on the selected marker channel"
        )
        self.peak_marker_toolbar_btn.clicked.connect(self._add_peak_marker)
        self.toolbar.addWidget(self.peak_marker_toolbar_btn)

        self.toolbar.addSeparator()
        self.ch0_display_btn = self._make_toolbar_toggle(
            self._channel_names["ch0"], self.ch0_check, "Enable/disable CH0 display"
        )
        self.ch1_display_btn = self._make_toolbar_toggle(
            self._channel_names["ch1"], self.ch1_check, "Enable/disable CH1 display"
        )
        self.ref_display_btn = self._make_toolbar_toggle(
            self._channel_names["ref0"],
            self.ref_check,
            "Enable/disable reference display",
        )
        self.toolbar.addWidget(self.ch0_display_btn)
        self.toolbar.addWidget(self.ch1_display_btn)
        self.toolbar.addWidget(self.ref_display_btn)

        self.toolbar.addSeparator()
        self.spectrum_view_btn = self._make_toolbar_toggle(
            "Spectrum", self.show_spectrum_check, "Enable/disable Spectrum view"
        )
        self.waterfall_view_btn = self._make_toolbar_toggle(
            "Waterfall", self.show_waterfall_check, "Enable/disable Waterfall view"
        )
        self.markers_view_btn = self._make_toolbar_toggle(
            "Markers", self.show_markers_check, "Enable/disable Marker table view"
        )
        self.phase_view_btn = self._make_toolbar_toggle(
            "Phase", self.phase_check, "Enable/disable Phase view"
        )
        self.toolbar.addWidget(self.spectrum_view_btn)
        self.toolbar.addWidget(self.waterfall_view_btn)
        self.toolbar.addWidget(self.markers_view_btn)
        self.toolbar.addWidget(self.phase_view_btn)

        self.toolbar.addSeparator()
        self.max_hold_btn = self._make_toolbar_toggle(
            "Max hold", self.max_check, "Enable/disable Max hold trace"
        )
        self.min_hold_btn = self._make_toolbar_toggle(
            "Min hold", self.min_check, "Enable/disable Min hold trace"
        )
        self.toolbar.addWidget(self.max_hold_btn)
        self.toolbar.addWidget(self.min_hold_btn)
        self._sync_toolbar_buttons()

    # -- waterfall history, colours and persistence -----------------------

    def _build_waterfall_settings_group(self) -> QGroupBox:
        group = QGroupBox("Waterfall")
        grid = QGridLayout(group)
        self.waterfall_history_spin = QSpinBox()
        self.waterfall_history_spin.setRange(
            int(waterfall_io.MIN_HISTORY_SECONDS),
            int(waterfall_io.MAX_HISTORY_SECONDS),
        )
        self.waterfall_history_spin.setValue(
            int(round(self._waterfall_history.history_seconds))
        )
        self.waterfall_history_spin.setSuffix(" s")
        self.waterfall_history_spin.setToolTip(
            "Waterfall history duration; long durations automatically decimate "
            "rows to keep updates bounded. The history axis starts at the "
            "actually logged span until the window is full"
        )
        self.waterfall_history_spin.valueChanged.connect(
            self._on_waterfall_history_changed
        )
        self.waterfall_timestamp_check = QCheckBox("Timestamps")
        self.waterfall_timestamp_check.setChecked(True)
        self.waterfall_timestamp_check.setToolTip(
            "Show wall-clock timestamps on the waterfall history axis"
        )
        self.waterfall_timestamp_check.toggled.connect(
            self._on_waterfall_timestamp_toggled
        )
        self.waterfall_legend_check = QCheckBox("Color legend")
        self.waterfall_legend_check.setChecked(True)
        self.waterfall_legend_check.setToolTip(
            "Show the waterfall colour scale legend"
        )
        self.waterfall_legend_check.toggled.connect(
            self._on_waterfall_legend_toggled
        )
        self.waterfall_colormap_combo = QComboBox()
        for name in waterfall_io.COLORMAP_NAMES:
            label = "Grayscale" if name == "grayscale" else name.title()
            self.waterfall_colormap_combo.addItem(label, name)
        self.waterfall_colormap_combo.setToolTip(
            "Waterfall palette: colour maps or Grayscale"
        )
        self.waterfall_colormap_combo.setCurrentIndex(
            max(0, self.waterfall_colormap_combo.findData(self._waterfall_colormap_name))
        )
        self.waterfall_colormap_combo.currentIndexChanged.connect(
            self._on_waterfall_colormap_changed
        )
        self.waterfall_save_btn = QPushButton("Save...")
        self.waterfall_save_btn.clicked.connect(lambda: self._on_save_waterfall())
        self.waterfall_load_btn = QPushButton("Load...")
        self.waterfall_load_btn.clicked.connect(lambda: self._on_load_waterfall())
        self.waterfall_clear_btn = QPushButton("Clear")
        self.waterfall_clear_btn.clicked.connect(lambda: self._on_clear_waterfall())

        grid.addWidget(QLabel("History"), 0, 0)
        grid.addWidget(self.waterfall_history_spin, 0, 1)
        grid.addWidget(self.waterfall_timestamp_check, 0, 2)
        grid.addWidget(QLabel("Colors"), 1, 0)
        grid.addWidget(self.waterfall_colormap_combo, 1, 1, 1, 2)
        grid.addWidget(self.waterfall_legend_check, 2, 0, 1, 3)
        grid.addWidget(self.waterfall_save_btn, 3, 0)
        grid.addWidget(self.waterfall_load_btn, 3, 1)
        grid.addWidget(self.waterfall_clear_btn, 3, 2)
        return group

    def _create_waterfall_view(self) -> QWidget:
        self.waterfall_time_axis = WaterfallTimeAxis(orientation="left")
        self.waterfall_time_axis.set_reference(time.time(), True)
        self.waterfall_plot = pg.PlotWidget(
            title="Waterfall (Frequency X / History Y)",
            axisItems={"left": self.waterfall_time_axis},
        )
        self.waterfall_plot.setBackground(PLOT_BG)
        self.waterfall_plot.setLabel("left", "History", units="s")
        self.waterfall_plot.setLabel("bottom", "Frequency", units="Hz")
        self.waterfall_img = pg.ImageItem(axisOrder="row-major")
        self._waterfall_colors = waterfall_io.colormap_colors(
            self._waterfall_colormap_name
        )
        self.waterfall_img.setLookupTable(
            np.asarray(self._waterfall_colors, dtype=np.uint8)
        )
        self.waterfall_plot.addItem(self.waterfall_img)
        self.waterfall_plot.setYRange(
            -self._waterfall_history.history_seconds, 0.0, padding=0
        )
        self.waterfall_legend = WaterfallColorLegend()
        self.waterfall_legend.set_colormap(self._waterfall_colormap_name)
        panel = QWidget()
        layout = QHBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        layout.addWidget(self.waterfall_plot, 1)
        layout.addWidget(self.waterfall_legend)
        return panel

    def _effective_waterfall_channel(self) -> int:
        return 0 if self.WATERFALL_CHANNELS == 1 else int(self._waterfall_channel)

    def _render_waterfall(self) -> None:
        channel = self._effective_waterfall_channel()
        rows = self._waterfall_history.rows_for_channel(channel)
        bins = self._waterfall_history.bins
        if rows:
            display = np.empty((len(rows), bins), dtype=np.float32)
            for index, row in enumerate(rows):
                display[index] = (
                    np.frombuffer(row, dtype=np.uint16).astype(np.float32) / 256.0
                    - 120.0
                )
        else:
            display = np.empty((0, bins), dtype=np.float32)
        self._waterfall = display
        if display.size:
            self.waterfall_img.setImage(
                display, autoLevels=False, levels=(-120.0, 0.0)
            )
        else:
            try:
                self.waterfall_img.clear()
            except Exception:
                self.waterfall_img.setImage(
                    np.zeros((1, bins), dtype=np.float32),
                    autoLevels=False,
                    levels=(-120.0, 0.0),
                )
        history_seconds = float(self._waterfall_history.history_seconds)
        if self._waterfall_sample_rate_hz:
            max_freq = float(self._waterfall_sample_rate_hz) / 2.0
        else:
            max_freq = float(self._nyquist_khz()) * 1000.0
        # Keep the history axis truthful while a long window is still filling:
        # show only the elapsed span that actually has rows instead of
        # stretching the first minutes across the full configured history.
        view_seconds = history_seconds
        timestamps = self._waterfall_history.timestamps()
        if len(timestamps) >= 2:
            elapsed = timestamps[-1] - timestamps[0]
            if 0.0 < elapsed < history_seconds:
                view_seconds = elapsed
        self.waterfall_img.setRect(QRectF(0.0, -view_seconds, max_freq, view_seconds))
        self.waterfall_plot.setYRange(-view_seconds, 0.0, padding=0)
        fmin, fmax = self._frequency_range_hz()
        self.waterfall_plot.setXRange(fmin, fmax, padding=0)
        latest = self._waterfall_history.latest_timestamp or time.time()
        use_timestamps = self.waterfall_timestamp_check.isChecked()
        self.waterfall_time_axis.set_reference(latest, use_timestamps)
        if use_timestamps:
            self.waterfall_plot.setLabel("left", "History", units="")
        else:
            self.waterfall_plot.setLabel("left", "History", units="s")
        self.waterfall_legend.set_colormap(self._waterfall_colormap_name)
        self.waterfall_legend.setVisible(
            self.show_waterfall_check.isChecked()
            and self.waterfall_legend_check.isChecked()
        )

    def _set_waterfall_colormap(self, name: str) -> None:
        colors = waterfall_io.colormap_colors(name)
        self._waterfall_colormap_name = name
        self._waterfall_colors = colors
        if hasattr(self, "waterfall_img"):
            self.waterfall_img.setLookupTable(np.asarray(colors, dtype=np.uint8))
        if hasattr(self, "waterfall_legend"):
            self.waterfall_legend.set_colormap(name)

    def _on_waterfall_history_changed(self, value: int) -> None:
        self._waterfall_history.set_history_seconds(float(value))
        self._render_waterfall()

    def _on_waterfall_timestamp_toggled(self, _checked: bool) -> None:
        self._render_waterfall()

    def _on_waterfall_colormap_changed(self, *_args) -> None:
        name = self.waterfall_colormap_combo.currentData() or waterfall_io.DEFAULT_COLORMAP
        self._set_waterfall_colormap(str(name))
        if hasattr(self, "waterfall_legend"):
            self.waterfall_legend.update()

    def _on_waterfall_legend_toggled(self, _checked: bool) -> None:
        self._render_waterfall()

    def _collect_waterfall_settings(self) -> dict:
        return {
            "history_seconds": float(self.waterfall_history_spin.value()),
            "timestamps": self.waterfall_timestamp_check.isChecked(),
            "colormap": str(
                self.waterfall_colormap_combo.currentData()
                or waterfall_io.DEFAULT_COLORMAP
            ),
            "color_legend": self.waterfall_legend_check.isChecked(),
        }

    def _apply_waterfall_settings(self, settings: dict) -> None:
        widgets = [
            self.waterfall_history_spin,
            self.waterfall_timestamp_check,
            self.waterfall_colormap_combo,
            self.waterfall_legend_check,
        ]
        blocked = [(widget, widget.blockSignals(True)) for widget in widgets]
        try:
            self.waterfall_history_spin.setValue(
                max(
                    int(waterfall_io.MIN_HISTORY_SECONDS),
                    min(
                        int(waterfall_io.MAX_HISTORY_SECONDS),
                        int(round(float(settings["history_seconds"]))),
                    ),
                )
            )
            self.waterfall_timestamp_check.setChecked(
                bool(settings["timestamps"])
            )
            self.waterfall_colormap_combo.setCurrentIndex(
                max(
                    0,
                    self.waterfall_colormap_combo.findData(settings["colormap"]),
                )
            )
            self.waterfall_legend_check.setChecked(bool(settings["color_legend"]))
        finally:
            for widget, previous in blocked:
                widget.blockSignals(previous)
        self._waterfall_history.set_history_seconds(
            float(settings["history_seconds"])
        )
        self._set_waterfall_colormap(str(settings["colormap"]))
        self._render_waterfall()

    def build_waterfall_capture(self) -> waterfall_io.WaterfallCapture:
        if self._waterfall_history.count == 0:
            raise RuntimeError("no waterfall data to save")
        rate = self._waterfall_sample_rate_hz
        if rate is None:
            if hasattr(self, "rate_combo"):
                rate = int(self.rate_combo.currentData() or 0)
            elif hasattr(self, "current_profile"):
                rate = int(self.current_profile()["rate"])
        fft_size = self._waterfall_fft_size
        if fft_size is None:
            if hasattr(self, "fft_combo"):
                fft_size = int(self.fft_combo.currentData() or 0)
            else:
                fft_size = (self._waterfall_history.bins - 1) * 2
        if not rate or not fft_size:
            raise RuntimeError("no waterfall metadata to save")
        return waterfall_io.make_waterfall_capture(
            self._waterfall_history,
            source_gui=self.PROJECT_GUI,
            sample_rate_hz=int(rate),
            fft_size=int(fft_size),
            app_version=__version__,
        )

    def save_waterfall_capture(self, path: str | Path) -> waterfall_io.WaterfallCapture:
        capture = self.build_waterfall_capture()
        return waterfall_io.save_waterfall_file(path, capture)

    def load_waterfall_capture(self, path: str | Path) -> waterfall_io.WaterfallCapture:
        capture = waterfall_io.load_waterfall_file(
            path, expected_source_gui=self.PROJECT_GUI
        )
        self._waterfall_history = capture.history
        self._waterfall_sample_rate_hz = int(capture.sample_rate_hz)
        self._waterfall_fft_size = int(capture.fft_size)
        self.waterfall_history_spin.blockSignals(True)
        self.waterfall_history_spin.setValue(
            max(
                int(waterfall_io.MIN_HISTORY_SECONDS),
                min(
                    int(waterfall_io.MAX_HISTORY_SECONDS),
                    int(round(capture.history.history_seconds)),
                ),
            )
        )
        self.waterfall_history_spin.blockSignals(False)
        self._render_waterfall()
        self._set_status_message(
            f"Loaded waterfall: {capture.label} ({capture.history.count} rows, "
            f"{capture.history.history_seconds:.0f} s, {capture.sample_rate_hz} Hz, "
            f"FFT {capture.fft_size})"
        )
        return capture

    def clear_waterfall(self) -> None:
        self._waterfall_history.clear()
        self._waterfall_sample_rate_hz = None
        self._waterfall_fft_size = None
        self._render_waterfall()
        self._set_status_message("Waterfall cleared")

    def _on_save_waterfall(self) -> None:
        default_name = (
            "spectrum.spectrum-waterfall.json.gz"
            if self.PROJECT_GUI == project_io.GUI_PRODUCTION
            else "hf.spectrum-waterfall.json.gz"
        )
        path, _ = QFileDialog.getSaveFileName(
            self, "Save waterfall", default_name, self.WATERFALL_FILE_FILTER
        )
        if not path:
            return
        try:
            self.save_waterfall_capture(path)
            self._set_status_message(f"Saved waterfall: {path}")
        except Exception as exc:
            self._set_status_message(f"Waterfall error: {exc}")

    def _on_load_waterfall(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Load waterfall", "", self.WATERFALL_FILE_FILTER
        )
        if not path:
            return
        try:
            self.load_waterfall_capture(path)
        except Exception as exc:
            self._set_status_message(f"Waterfall error: {exc}")

    def _on_clear_waterfall(self) -> None:
        self.clear_waterfall()

    # -- frequency-response compensation -----------------------------------

    def _build_compensation_group(self) -> QGroupBox:
        group = QGroupBox("Response compensation")
        grid = QGridLayout(group)
        self.comp_enable_check = QCheckBox("Enable compensation")
        self.comp_enable_check.setChecked(self._compensation_settings.enabled)
        self.comp_enable_check.setToolTip(
            "Apply response correction to live spectrum/readouts/traces/CSV"
        )
        self.comp_status_label = QLabel("No calibration loaded")
        self.comp_status_label.setWordWrap(True)
        self.comp_save_max_btn = QPushButton("Save Max Hold...")
        self.comp_save_max_btn.setToolTip(
            "Save the selected live channel's raw Max hold trace as a calibration file"
        )
        self.comp_load_btn = QPushButton("Load Calibration...")
        self.comp_clear_btn = QPushButton("Clear")
        self.comp_ref_mode_combo = QComboBox()
        for label, value in (
            ("Max response", "max"),
            ("Fixed level", "fixed"),
            ("At frequency", "frequency"),
        ):
            self.comp_ref_mode_combo.addItem(label, value)
        self.comp_ref_mode_combo.setCurrentIndex(
            max(
                0,
                self.comp_ref_mode_combo.findData(
                    self._compensation_settings.reference_mode
                ),
            )
        )
        self.comp_ref_db_spin = QDoubleSpinBox()
        self.comp_ref_db_spin.setRange(-120.0, 60.0)
        self.comp_ref_db_spin.setDecimals(2)
        self.comp_ref_db_spin.setSuffix(" dB")
        self.comp_ref_db_spin.setValue(self._compensation_settings.reference_db)
        self.comp_ref_freq_spin = QDoubleSpinBox()
        self.comp_ref_freq_spin.setRange(0.001, 1_000_000.0)
        self.comp_ref_freq_spin.setDecimals(3)
        self.comp_ref_freq_spin.setSuffix(" kHz")
        self.comp_ref_freq_spin.setValue(
            self._compensation_settings.reference_freq_hz / 1000.0
        )
        self.comp_strength_spin = QDoubleSpinBox()
        self.comp_strength_spin.setRange(0.0, 100.0)
        self.comp_strength_spin.setDecimals(1)
        self.comp_strength_spin.setSuffix(" %")
        self.comp_strength_spin.setValue(self._compensation_settings.strength_percent)
        self.comp_offset_spin = QDoubleSpinBox()
        self.comp_offset_spin.setRange(-60.0, 60.0)
        self.comp_offset_spin.setDecimals(2)
        self.comp_offset_spin.setSuffix(" dB")
        self.comp_offset_spin.setValue(self._compensation_settings.offset_db)
        self.comp_smoothing_spin = QSpinBox()
        self.comp_smoothing_spin.setRange(0, 201)
        self.comp_smoothing_spin.setSuffix(" bins")
        self.comp_smoothing_spin.setValue(self._compensation_settings.smoothing_bins)
        self.comp_max_boost_spin = QDoubleSpinBox()
        self.comp_max_boost_spin.setRange(0.0, 120.0)
        self.comp_max_boost_spin.setDecimals(1)
        self.comp_max_boost_spin.setSuffix(" dB")
        self.comp_max_boost_spin.setValue(self._compensation_settings.max_boost_db)
        self.comp_max_cut_spin = QDoubleSpinBox()
        self.comp_max_cut_spin.setRange(0.0, 120.0)
        self.comp_max_cut_spin.setDecimals(1)
        self.comp_max_cut_spin.setSuffix(" dB")
        self.comp_max_cut_spin.setValue(self._compensation_settings.max_cut_db)

        grid.addWidget(self.comp_enable_check, 0, 0, 1, 2)
        grid.addWidget(self.comp_status_label, 0, 2, 1, 2)
        grid.addWidget(self.comp_save_max_btn, 1, 0)
        grid.addWidget(self.comp_load_btn, 1, 1)
        grid.addWidget(self.comp_clear_btn, 1, 2)
        grid.addWidget(QLabel("Reference"), 2, 0)
        grid.addWidget(self.comp_ref_mode_combo, 2, 1, 1, 3)
        grid.addWidget(QLabel("Ref dB"), 3, 0)
        grid.addWidget(self.comp_ref_db_spin, 3, 1)
        grid.addWidget(QLabel("Ref freq"), 3, 2)
        grid.addWidget(self.comp_ref_freq_spin, 3, 3)
        grid.addWidget(QLabel("Strength"), 4, 0)
        grid.addWidget(self.comp_strength_spin, 4, 1)
        grid.addWidget(QLabel("Offset"), 4, 2)
        grid.addWidget(self.comp_offset_spin, 4, 3)
        grid.addWidget(QLabel("Smooth"), 5, 0)
        grid.addWidget(self.comp_smoothing_spin, 5, 1)
        grid.addWidget(QLabel("Boost"), 5, 2)
        grid.addWidget(self.comp_max_boost_spin, 5, 3)
        grid.addWidget(QLabel("Cut"), 6, 0)
        grid.addWidget(self.comp_max_cut_spin, 6, 1)

        self.comp_save_max_btn.clicked.connect(lambda: self._on_save_max_hold())
        self.comp_load_btn.clicked.connect(lambda: self._on_load_compensation())
        self.comp_clear_btn.clicked.connect(lambda: self._on_clear_compensation())
        self.comp_enable_check.toggled.connect(
            self._on_compensation_controls_changed
        )
        self.comp_ref_mode_combo.currentIndexChanged.connect(
            self._on_compensation_controls_changed
        )
        for widget in (
            self.comp_ref_db_spin,
            self.comp_ref_freq_spin,
            self.comp_strength_spin,
            self.comp_offset_spin,
            self.comp_max_boost_spin,
            self.comp_max_cut_spin,
        ):
            widget.valueChanged.connect(self._on_compensation_controls_changed)
        self.comp_smoothing_spin.valueChanged.connect(
            self._on_compensation_controls_changed
        )
        self._update_compensation_control_states()
        self._update_compensation_status()
        return group

    def _update_compensation_control_states(self) -> None:
        mode = self.comp_ref_mode_combo.currentData()
        self.comp_ref_db_spin.setEnabled(mode == "fixed")
        self.comp_ref_freq_spin.setEnabled(mode == "frequency")

    def _read_compensation_settings(self) -> compensation_io.CompensationSettings:
        return compensation_io.validate_settings(
            compensation_io.CompensationSettings(
                enabled=self.comp_enable_check.isChecked(),
                reference_mode=str(self.comp_ref_mode_combo.currentData() or "max"),
                reference_db=float(self.comp_ref_db_spin.value()),
                reference_freq_hz=float(self.comp_ref_freq_spin.value()) * 1000.0,
                strength_percent=float(self.comp_strength_spin.value()),
                offset_db=float(self.comp_offset_spin.value()),
                smoothing_bins=int(self.comp_smoothing_spin.value()),
                max_boost_db=float(self.comp_max_boost_spin.value()),
                max_cut_db=float(self.comp_max_cut_spin.value()),
            )
        )

    def _write_compensation_widgets(
        self, settings: compensation_io.CompensationSettings
    ) -> None:
        widgets = [
            self.comp_enable_check,
            self.comp_ref_mode_combo,
            self.comp_ref_db_spin,
            self.comp_ref_freq_spin,
            self.comp_strength_spin,
            self.comp_offset_spin,
            self.comp_smoothing_spin,
            self.comp_max_boost_spin,
            self.comp_max_cut_spin,
        ]
        blocked = [(widget, widget.blockSignals(True)) for widget in widgets]
        try:
            self.comp_enable_check.setChecked(settings.enabled)
            self.comp_ref_mode_combo.setCurrentIndex(
                max(0, self.comp_ref_mode_combo.findData(settings.reference_mode))
            )
            self.comp_ref_db_spin.setValue(settings.reference_db)
            self.comp_ref_freq_spin.setValue(settings.reference_freq_hz / 1000.0)
            self.comp_strength_spin.setValue(settings.strength_percent)
            self.comp_offset_spin.setValue(settings.offset_db)
            self.comp_smoothing_spin.setValue(settings.smoothing_bins)
            self.comp_max_boost_spin.setValue(settings.max_boost_db)
            self.comp_max_cut_spin.setValue(settings.max_cut_db)
        finally:
            for widget, previous in blocked:
                widget.blockSignals(previous)
        self._update_compensation_control_states()

    def _on_compensation_controls_changed(self, *_args) -> None:
        self._compensation_settings = self._read_compensation_settings()
        self._compensation_revision += 1
        self._compensation_cache_key = None
        self._compensation_cache = None
        self._compensation_error = None
        self._update_compensation_control_states()
        self._refresh_compensation_displays()

    def _update_compensation_status(self) -> None:
        if not hasattr(self, "comp_status_label"):
            return
        calibration = self._compensation_calibration
        if calibration is None:
            text = "No calibration loaded"
        elif self._compensation_error:
            text = f"Error: {self._compensation_error}"
        elif self._compensation_settings.enabled:
            text = f"Active: {calibration.label or 'response'} ({calibration.channel})"
        else:
            text = f"Loaded: {calibration.label or 'response'} ({calibration.channel}) - disabled"
        self.comp_status_label.setText(text)

    def _correction_for_frame(self, frame: SpectrumFrame) -> np.ndarray | None:
        if (
            not self._compensation_settings.enabled
            or self._compensation_calibration is None
        ):
            return None
        key = (
            self._compensation_revision,
            int(frame.sample_rate_hz),
            int(frame.fft_size),
            int(frame.bins),
        )
        if self._compensation_cache_key == key:
            return self._compensation_cache
        try:
            correction = compensation_io.compute_correction(
                self._compensation_calibration,
                self._compensation_settings,
                live_sample_rate_hz=int(frame.sample_rate_hz),
                live_fft_size=int(frame.fft_size),
                live_bins=int(frame.bins),
            )
            array = np.asarray(correction, dtype=np.float32)
            if array.shape != (frame.bins,):
                raise RuntimeError("correction length does not match frame bins")
            self._compensation_error = None
            self._compensation_cache = array
        except Exception as exc:
            self._compensation_error = str(exc)
            self._compensation_cache = None
            if hasattr(self, "status_label"):
                self._set_status_message(f"Compensation error: {exc}")
        self._compensation_cache_key = key
        self._update_compensation_status()
        return self._compensation_cache

    def _frame_db_arrays(
        self, frame: SpectrumFrame
    ) -> tuple[np.ndarray, np.ndarray]:
        db0 = np.asarray(frame.mag_ch0, dtype=np.float32) / 256.0 - 120.0
        db1 = np.asarray(frame.mag_ch1, dtype=np.float32) / 256.0 - 120.0
        correction = self._correction_for_frame(frame)
        if correction is not None and len(correction) == frame.bins:
            db0 = db0 + correction
            db1 = db1 + correction
        return db0, db1

    def _refresh_compensation_displays(self) -> None:
        self._compensation_cache_key = None
        self._compensation_cache = None
        self._update_compensation_status()
        self._update_curves()
        self._update_markers(self._last_frame)
        if self._last_frame is not None:
            self._update_peak(self._last_frame)
        if self._cursor_freq_hz is not None and hasattr(self, "_update_cursor"):
            self._update_cursor(self._cursor_freq_hz)

    def _compensation_metadata_lines(self) -> list[str]:
        calibration = self._compensation_calibration
        settings = self._compensation_settings
        active = bool(
            settings.enabled
            and calibration is not None
            and self._compensation_error is None
        )
        return [
            f"# compensation_enabled={str(active).lower()}",
            f"# compensation_reference_mode={settings.reference_mode}",
            f"# compensation_reference_db={settings.reference_db}",
            f"# compensation_reference_freq_hz={settings.reference_freq_hz}",
            f"# compensation_strength_percent={settings.strength_percent}",
            f"# compensation_offset_db={settings.offset_db}",
            f"# compensation_smoothing_bins={settings.smoothing_bins}",
            f"# compensation_max_boost_db={settings.max_boost_db}",
            f"# compensation_max_cut_db={settings.max_cut_db}",
            f"# compensation_calibration={calibration.label if calibration else 'none'}",
        ]

    def _collect_project_compensation(self) -> dict:
        settings = self._read_compensation_settings()
        return compensation_io.project_compensation_payload(
            settings,
            self._compensation_calibration,
            expected_gui=self.PROJECT_GUI,
        )

    def _apply_project_compensation(self, section: dict) -> None:
        normalized = compensation_io.validate_project_compensation(
            section, expected_gui=self.PROJECT_GUI
        )
        settings = compensation_io.settings_from_dict(normalized)
        calibration = compensation_io.calibration_from_payload(
            normalized.get("calibration")
        )
        self._compensation_settings = settings
        self._compensation_calibration = calibration
        self._compensation_revision += 1
        self._compensation_cache_key = None
        self._compensation_cache = None
        self._compensation_error = None
        self._write_compensation_widgets(settings)
        self._update_compensation_status()

    def build_response_calibration(self) -> compensation_io.ResponseCalibration:
        channel_index = self._selected_trace_channel()
        accumulator = self._trace_accumulators[channel_index]
        frame = self._last_frame
        if accumulator.frames == 0 or frame is None:
            raise RuntimeError("no max hold data to save")
        if len(accumulator.max_hold) != frame.bins:
            raise RuntimeError("max hold data does not match current frame")
        channel = "ch0" if channel_index == 0 else "ch1"
        return compensation_io.response_from_max_hold(
            accumulator.max_hold,
            source_gui=self.PROJECT_GUI,
            channel=channel,
            sample_rate_hz=frame.sample_rate_hz,
            fft_size=frame.fft_size,
            window=frame.window,
            avg=frame.avg,
            app_version=__version__,
        )

    def save_max_hold_calibration(
        self, path: str | Path
    ) -> compensation_io.ResponseCalibration:
        calibration = self.build_response_calibration()
        return compensation_io.save_response_file(path, calibration)

    def load_response_calibration(
        self, path: str | Path
    ) -> compensation_io.ResponseCalibration:
        calibration = compensation_io.load_response_file(
            path, expected_source_gui=self.PROJECT_GUI
        )
        self._compensation_calibration = calibration
        self.comp_enable_check.blockSignals(True)
        self.comp_enable_check.setChecked(True)
        self.comp_enable_check.blockSignals(False)
        self._compensation_settings = self._read_compensation_settings()
        self._compensation_revision += 1
        self._compensation_cache_key = None
        self._compensation_cache = None
        self._compensation_error = None
        self._refresh_compensation_displays()
        if self._compensation_error:
            self._set_status_message(f"Compensation error: {self._compensation_error}")
        else:
            self._set_status_message(
                f"Loaded compensation: {calibration.label} ({calibration.channel}, "
                f"{calibration.sample_rate_hz} Hz, FFT {calibration.fft_size})"
            )
        return calibration

    def clear_compensation(self) -> None:
        self._compensation_calibration = None
        self.comp_enable_check.blockSignals(True)
        self.comp_enable_check.setChecked(False)
        self.comp_enable_check.blockSignals(False)
        self._compensation_settings = self._read_compensation_settings()
        self._compensation_revision += 1
        self._compensation_cache_key = None
        self._compensation_cache = None
        self._compensation_error = None
        self._update_compensation_status()
        self._refresh_compensation_displays()
        self._set_status_message("Compensation cleared")

    def _on_save_max_hold(self) -> None:
        default_name = (
            "spectrum.spectrum-response.json"
            if self.PROJECT_GUI == project_io.GUI_PRODUCTION
            else "hf.spectrum-response.json"
        )
        path, _ = QFileDialog.getSaveFileName(
            self, "Save Max hold calibration", default_name, self.RESPONSE_FILE_FILTER
        )
        if not path:
            return
        try:
            self.save_max_hold_calibration(path)
            self._set_status_message(f"Saved max hold: {path}")
        except Exception as exc:
            self._set_status_message(f"Compensation error: {exc}")

    def _on_load_compensation(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Load frequency compensation", "", self.RESPONSE_FILE_FILTER
        )
        if not path:
            return
        try:
            self.load_response_calibration(path)
        except Exception as exc:
            self._set_status_message(f"Compensation error: {exc}")

    def _on_clear_compensation(self) -> None:
        self.clear_compensation()

    def _add_project_file_actions(self, file_menu) -> None:
        self.save_project_action = QAction("Save &Project...", self)
        self.save_project_action.triggered.connect(lambda: self._on_save_project())
        file_menu.addAction(self.save_project_action)
        self.load_project_action = QAction("Load Pro&ject...", self)
        self.load_project_action.triggered.connect(lambda: self._on_load_project())
        file_menu.addAction(self.load_project_action)
        file_menu.addSeparator()
        self.save_reference_action = QAction("Save R&eference Capture...", self)
        self.save_reference_action.triggered.connect(lambda: self._on_save_reference())
        file_menu.addAction(self.save_reference_action)
        self.load_reference_action = QAction("Load Re&ference Capture...", self)
        self.load_reference_action.triggered.connect(lambda: self._on_load_reference())
        file_menu.addAction(self.load_reference_action)
        self.clear_reference_action = QAction("&Clear Reference", self)
        self.clear_reference_action.triggered.connect(lambda: self._on_clear_reference())
        file_menu.addAction(self.clear_reference_action)
        file_menu.addSeparator()
        self.save_waterfall_action = QAction("Save &Waterfall...", self)
        self.save_waterfall_action.triggered.connect(lambda: self._on_save_waterfall())
        file_menu.addAction(self.save_waterfall_action)
        self.load_waterfall_action = QAction("Load Waterfall...", self)
        self.load_waterfall_action.triggered.connect(lambda: self._on_load_waterfall())
        file_menu.addAction(self.load_waterfall_action)
        self.clear_waterfall_action = QAction("Clear Waterfall", self)
        self.clear_waterfall_action.triggered.connect(lambda: self._on_clear_waterfall())
        file_menu.addAction(self.clear_waterfall_action)
        file_menu.addSeparator()
        self.save_max_hold_action = QAction("Save Max &Hold...", self)
        self.save_max_hold_action.triggered.connect(lambda: self._on_save_max_hold())
        file_menu.addAction(self.save_max_hold_action)
        self.load_compensation_action = QAction("Load &Frequency Compensation...", self)
        self.load_compensation_action.triggered.connect(
            lambda: self._on_load_compensation()
        )
        file_menu.addAction(self.load_compensation_action)
        self.clear_compensation_action = QAction("Clear &Compensation", self)
        self.clear_compensation_action.triggered.connect(
            lambda: self._on_clear_compensation()
        )
        file_menu.addAction(self.clear_compensation_action)
        file_menu.addSeparator()

    def _build_menus(self) -> None:
        menu_bar = self.menuBar()

        file_menu = menu_bar.addMenu("&File")
        self._add_project_file_actions(file_menu)
        self.export_action = QAction("&Export CSV...", self)
        self.export_action.triggered.connect(lambda: self._on_export_csv())
        file_menu.addAction(self.export_action)
        self.screenshot_action = QAction("Save S&creenshot...", self)
        self.screenshot_action.triggered.connect(lambda: self._on_save_png())
        file_menu.addAction(self.screenshot_action)
        file_menu.addSeparator()
        self.exit_action = QAction("E&xit", self)
        self.exit_action.triggered.connect(self.close)
        file_menu.addAction(self.exit_action)

        setup_menu = menu_bar.addMenu("&Setup")
        self.controls_action = QAction("Show Controls Panel", self)
        self.controls_action.setCheckable(True)
        self.controls_action.setChecked(True)
        self.controls_action.toggled.connect(self.control_dock.setVisible)
        self.control_dock.visibilityChanged.connect(self.controls_action.setChecked)
        setup_menu.addAction(self.controls_action)
        self.rename_channels_action = QAction("Rename Channels...", self)
        self.rename_channels_action.triggered.connect(lambda: self._on_rename_channels())
        setup_menu.addAction(self.rename_channels_action)
        setup_menu.addSeparator()
        self.default_action = QAction("Default Settings", self)
        self.default_action.triggered.connect(lambda: self._on_default())
        setup_menu.addAction(self.default_action)
        self.auto_action = QAction("Auto Set", self)
        self.auto_action.triggered.connect(lambda: self._on_auto())
        setup_menu.addAction(self.auto_action)
        self.clear_traces_action = QAction("Clear Traces", self)
        self.clear_traces_action.triggered.connect(lambda: self._clear_traces())
        setup_menu.addAction(self.clear_traces_action)
        self.clear_markers_action = QAction("Clear Markers", self)
        self.clear_markers_action.triggered.connect(lambda: self._clear_markers())
        setup_menu.addAction(self.clear_markers_action)

        view_menu = menu_bar.addMenu("&View")
        self.view_actions: dict[str, QAction] = {}

        def add_check_action(key: str, label: str, checkbox: QCheckBox) -> None:
            action = QAction(label, self)
            action.setCheckable(True)
            action.setChecked(checkbox.isChecked())
            action.toggled.connect(checkbox.setChecked)
            checkbox.toggled.connect(action.setChecked)
            view_menu.addAction(action)
            self.view_actions[key] = action

        add_check_action("spectrum", "Spectrum View", self.show_spectrum_check)
        add_check_action("waterfall", "Waterfall View", self.show_waterfall_check)
        add_check_action("phase", "Phase View", self.phase_check)
        add_check_action("marker_table", "Marker Table", self.show_markers_check)
        add_check_action("legend", "Legend", self.legend_check)
        add_check_action("cursor", "Cursor", self.cursor_check)

        help_menu = menu_bar.addMenu("&Help")
        self.about_action = QAction("&About STM32-Spectrum", self)
        self.about_action.triggered.connect(lambda: self._on_about())
        help_menu.addAction(self.about_action)

        self.toolbar = QToolBar("Main", self)
        self.toolbar.setObjectName("mainToolBar")
        self.addToolBar(self.toolbar)
        self.toolbar.addWidget(self.connect_btn)
        self.toolbar.addWidget(self.stop_btn)
        self.toolbar.addSeparator()
        self.toolbar.addWidget(self.default_btn)
        self.toolbar.addWidget(self.auto_btn)
        self._add_quick_toolbar_buttons()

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

    def _board_connected(self) -> bool:
        return bool(self._streaming or getattr(self.client, "device", None) is not None)

    # -- channel names and marker-channel helpers -------------------------

    def _marker_channel_key(self, channel) -> str:
        if channel in (0, "ch0"):
            return "ch0"
        if channel in (1, "ch1"):
            return "ch1"
        if channel == "ref0":
            return "ref0"
        if channel == "ref1":
            return "ref1"
        return str(channel)

    def _stored_marker_channel(self, key: str):
        if key == "ch0":
            return 0
        if key == "ch1":
            return 1
        return key

    def _marker_channel_name(self, channel) -> str:
        key = self._marker_channel_key(channel)
        return self._channel_names.get(key, key)

    def _selected_marker_channel(self) -> str:
        if hasattr(self, "marker_channel_combo"):
            data = self.marker_channel_combo.currentData()
            if data in self.MARKER_CHANNEL_KEYS:
                return str(data)
        return "ch0"

    def _marker_source(self, channel, frame: SpectrumFrame | None = None):
        key = self._marker_channel_key(channel)
        if key in ("ch0", "ch1"):
            if frame is None:
                return None
            mags = frame.mag_ch0 if key == "ch0" else frame.mag_ch1
            return mags, frame.sample_rate_hz, frame.fft_size, frame.bins
        if key in ("ref0", "ref1"):
            capture = self._reference
            if capture is None:
                return None
            mags = capture.mag_ch0 if key == "ref0" else capture.mag_ch1
            if mags is None:
                return None
            return mags, capture.sample_rate_hz, capture.fft_size, len(mags)
        return None

    def _no_marker_source_message(self, key: str) -> str:
        if key in ("ref0", "ref1"):
            return "No reference capture loaded for marker"
        return "No spectrum frame for marker"

    def _set_legend_name(self, curve, name: str) -> None:
        if curve is None or not hasattr(self, "legend_item"):
            return
        try:
            label = self.legend_item.getLabel(curve)
            if label is not None:
                label.setText(name)
                self.legend_item.updateSize()
        except Exception:
            pass

    def _channel_name_fields(self) -> tuple[tuple[str, str], ...]:
        return self.CHANNEL_NAME_FIELDS

    def _refresh_channel_display(self) -> None:
        names = self._channel_names
        self.ch0_check.setText(f"{names['ch0']} (A0)")
        self.ch1_check.setText(f"{names['ch1']} (A1)")
        if hasattr(self, "ch0_display_btn"):
            self.ch0_display_btn.setText(names["ch0"])
            self.ch1_display_btn.setText(names["ch1"])
            self.ref_display_btn.setText(names["ref0"])
        for key in self.MARKER_CHANNEL_KEYS:
            index = self.marker_channel_combo.findData(key)
            if index >= 0:
                self.marker_channel_combo.setItemText(index, names.get(key, key))
        self._set_legend_name(self.curve0, names["ch0"])
        self._set_legend_name(self.curve1, names["ch1"])
        self._set_legend_name(self.ref_curve0, names["ref0"])
        self._set_legend_name(self.ref_curve1, names["ref1"])
        self._sync_toolbar_buttons()
        if self._last_frame is not None:
            self._update_peak(self._last_frame)
        if self._cursor_freq_hz is not None:
            self._update_cursor(self._cursor_freq_hz)
        self._update_markers(self._last_frame)

    def set_channel_names(self, names: dict) -> None:
        updated = dict(self._channel_names)
        for key, _label in self._channel_name_fields():
            if key not in names:
                continue
            if not isinstance(names[key], str):
                raise ValueError(f"channel name for {key} must be a string")
            text = names[key].strip()
            if not text:
                raise ValueError(f"channel name for {key} must not be empty")
            updated[key] = text
        self._channel_names = updated
        self._refresh_channel_display()
        self._set_status_message("Channel names updated")

    def _on_rename_channels(self) -> None:
        dialog = QDialog(self)
        dialog.setWindowTitle("Channel Names")
        form = QFormLayout(dialog)
        edits: dict[str, QLineEdit] = {}
        for key, label in self._channel_name_fields():
            edit = QLineEdit(self._channel_names.get(key, key))
            edit.setMaxLength(32)
            form.addRow(label, edit)
            edits[key] = edit
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            self.set_channel_names({key: edit.text() for key, edit in edits.items()})
        except Exception as exc:
            self._set_status_message(f"Channel name error: {exc}")

    # -- project settings and reference capture ---------------------------

    def collect_project_settings(self) -> dict:
        return {
            "connection": {
                "board": self.board_edit.text().strip() or self.client.board,
            },
            "channel_names": dict(self._channel_names),
            "waterfall": self._collect_waterfall_settings(),
            "compensation": self._collect_project_compensation(),
            "analyzer": {
                "rate": int(self.rate_combo.currentData()),
                "fft_size": int(self.fft_combo.currentData()),
                "window": str(self.window_combo.currentData()),
                "avg": int(self.avg_spin.value()),
                "fps": int(self.fps_spin.value()),
            },
            "display": {
                "amp_scale": self.amp_combo.currentText(),
                "log_frequency": self.log_check.isChecked(),
                "legend": self.legend_check.isChecked(),
                "cursor": self.cursor_check.isChecked(),
                "ch0_visible": self.ch0_check.isChecked(),
                "ch1_visible": self.ch1_check.isChecked(),
                "diff": self.diff_check.isChecked(),
                "ratio": self.ratio_check.isChecked(),
                "phase": self.phase_check.isChecked(),
                "waterfall_channel": (
                    "CH1" if int(self.waterfall_combo.currentData() or 0) == 1 else "CH0"
                ),
                "freq_start_khz": float(self.freq_start_spin.value()),
                "freq_stop_khz": float(self.freq_stop_spin.value()),
            },
            "traces": {
                "channel": (
                    "CH1" if int(self.trace_channel_combo.currentData() or 0) == 1 else "CH0"
                ),
                "max_enabled": self.max_check.isChecked(),
                "min_enabled": self.min_check.isChecked(),
                "avg_enabled": self.avg_check.isChecked(),
                "avg_frames": int(self.avg_frames_spin.value()),
            },
            "markers": [
                {"bin": int(marker["bin"]), "channel": marker["channel"]}
                for marker in self._markers
            ],
            "views": {
                "spectrum": self.show_spectrum_check.isChecked(),
                "waterfall": self.show_waterfall_check.isChecked(),
                "marker_table": self.show_markers_check.isChecked(),
                "marker_click_add": self.marker_click_check.isChecked(),
                "controls_visible": self.controls_action.isChecked(),
                "marker_channel": self._selected_marker_channel(),
            },
        }

    def build_project_data(self) -> dict:
        return project_io.make_project(
            self.PROJECT_GUI,
            self.collect_project_settings(),
            app_version=__version__,
        )

    def save_project(self, path: str | Path) -> dict:
        return project_io.save_project_file(path, self.build_project_data())

    def _set_status_message(self, text: str, *, duration_s: float = 3.0) -> None:
        self.status_label.setText(text)
        self._status_override_until = time.monotonic() + duration_s

    def load_project(self, path: str | Path) -> dict:
        data = project_io.load_project_file(path, expected_gui=self.PROJECT_GUI)
        message = self.apply_project_settings(data)
        if self._compensation_error:
            message = (
                f"{message or 'Project loaded'}; "
                f"compensation error: {self._compensation_error}"
            )
        self._set_status_message(message or "Project loaded")
        return data

    def _restore_markers(self, markers: list[dict]) -> None:
        for line, label in self._marker_graphics:
            self.plot.removeItem(line)
            self.plot.removeItem(label)
        self._marker_graphics.clear()
        self._markers = [
            {"bin": int(marker["bin"]), "channel": marker["channel"]}
            for marker in markers[: project_io.MAX_MARKERS]
        ]
        self._selected_marker_index = None
        self.marker_table.blockSignals(True)
        self.marker_table.clearSelection()
        self.marker_table.setRowCount(0)
        self.marker_table.blockSignals(False)
        if hasattr(self, "delete_marker_btn"):
            self.delete_marker_btn.setEnabled(False)
        self._update_markers(self._last_frame)

    def _apply_project_to_board(self, analyzer: dict, board: str) -> str | None:
        if not self._board_connected():
            return None
        if str(getattr(self.client, "board", "")) != board:
            return f"Project loaded; board is {board} (use Connect/Start to switch)"
        was_streaming = self._streaming
        try:
            if was_streaming:
                self.client.stop()
                self._streaming = False
            self.client.configure(**analyzer)
            if was_streaming:
                self.client.start()
                self._streaming = True
            return None
        except Exception as exc:
            if was_streaming:
                try:
                    self.client.start()
                    self._streaming = True
                except Exception:
                    self._streaming = False
            return f"Project loaded; config error: {exc}"

    def apply_project_settings(self, data: dict) -> str:
        normalized = project_io.validate_project(data, expected_gui=self.PROJECT_GUI)
        connection = normalized["connection"]
        analyzer = normalized["analyzer"]
        display = normalized["display"]
        traces = normalized["traces"]
        views = normalized["views"]
        widgets = [
            self.board_edit,
            self.rate_combo,
            self.fft_combo,
            self.window_combo,
            self.avg_spin,
            self.fps_spin,
            self.amp_combo,
            self.log_check,
            self.legend_check,
            self.cursor_check,
            self.ch0_check,
            self.ch1_check,
            self.diff_check,
            self.ratio_check,
            self.phase_check,
            self.waterfall_combo,
            self.freq_start_spin,
            self.freq_stop_spin,
            self.trace_channel_combo,
            self.max_check,
            self.min_check,
            self.avg_check,
            self.avg_frames_spin,
            self.marker_channel_combo,
            self.marker_click_check,
            self.show_spectrum_check,
            self.show_waterfall_check,
            self.show_markers_check,
            self.controls_action,
        ]
        blocked = [(widget, widget.blockSignals(True)) for widget in widgets]
        try:
            self.board_edit.setText(connection["board"])
            self._select_combo_data(self.rate_combo, analyzer["rate"])
            self._select_combo_data(self.fft_combo, analyzer["fft_size"])
            self._select_combo_data(self.window_combo, analyzer["window"])
            self.avg_spin.setValue(analyzer["avg"])
            self.fps_spin.setValue(analyzer["fps"])
            self.amp_combo.setCurrentText(display["amp_scale"])
            self.log_check.setChecked(display["log_frequency"])
            self.legend_check.setChecked(display["legend"])
            self.cursor_check.setChecked(display["cursor"])
            self.ch0_check.setChecked(display["ch0_visible"])
            self.ch1_check.setChecked(display["ch1_visible"])
            self.diff_check.setChecked(display["diff"])
            self.ratio_check.setChecked(display["ratio"])
            self.phase_check.setChecked(display["phase"])
            self.waterfall_combo.setCurrentIndex(
                max(0, self.waterfall_combo.findData(1 if display["waterfall_channel"] == "CH1" else 0))
            )
            self._sync_frequency_spin_limits()
            self.freq_start_spin.setValue(display["freq_start_khz"])
            self.freq_stop_spin.setValue(display["freq_stop_khz"])
            self.trace_channel_combo.setCurrentIndex(
                max(0, self.trace_channel_combo.findData(1 if traces["channel"] == "CH1" else 0))
            )
            self.max_check.setChecked(traces["max_enabled"])
            self.min_check.setChecked(traces["min_enabled"])
            self.avg_check.setChecked(traces["avg_enabled"])
            self.avg_frames_spin.setValue(traces["avg_frames"])
            self.marker_channel_combo.setCurrentIndex(
                max(0, self.marker_channel_combo.findData(views["marker_channel"]))
            )
            self.marker_click_check.setChecked(views["marker_click_add"])
            self.show_spectrum_check.setChecked(views["spectrum"])
            self.show_waterfall_check.setChecked(views["waterfall"])
            self.show_markers_check.setChecked(views["marker_table"])
            self.controls_action.setChecked(views["controls_visible"])
        finally:
            for widget, previous in blocked:
                widget.blockSignals(previous)

        self._channel_names = dict(normalized["channel_names"])
        self._amp_db = display["amp_scale"]
        self.plot.setLabel(
            "left", "Magnitude", units="dBc" if self._amp_db == "dBc" else "dBFS"
        )
        self._log_axis = display["log_frequency"]
        self.plot.getPlotItem().setLogMode(x=self._log_axis, y=False)
        self.phase_plot.getPlotItem().setLogMode(x=self._log_axis, y=False)
        self._waterfall_channel = (
            1 if display["waterfall_channel"] == "CH1" else 0
        )
        self._trace_channel = 1 if traces["channel"] == "CH1" else 0
        for accumulator in self._trace_accumulators:
            accumulator.set_avg_frames(traces["avg_frames"])
            accumulator.reset()
        self._waterfall_history.clear()
        self._waterfall_sample_rate_hz = None
        self._waterfall_fft_size = None
        self._cursor_freq_hz = None
        self.cursor_vline.setVisible(False)
        self.cursor_hline.setVisible(False)
        self.cursor_label.setText("Cursor: --")
        self.legend_item.setVisible(display["legend"])
        self.control_dock.setVisible(views["controls_visible"])
        self._apply_project_compensation(normalized["compensation"])
        self._apply_waterfall_settings(normalized["waterfall"])
        self._restore_markers(normalized["markers"])
        self._on_view_toggled()
        self._apply_frequency_range()
        self._update_curves()
        self._refresh_channel_display()
        self._update_reference_curves()
        board_message = self._apply_project_to_board(analyzer, connection["board"])
        return board_message or "Project loaded"

    def _on_save_project(self) -> None:
        default_name = (
            "spectrum.spectrum-project.json"
            if self.PROJECT_GUI == project_io.GUI_PRODUCTION
            else "hf.spectrum-project.json"
        )
        path, _ = QFileDialog.getSaveFileName(
            self, "Save project", default_name, self.PROJECT_FILE_FILTER
        )
        if not path:
            return
        try:
            self.save_project(path)
            self._set_status_message(f"Saved project: {path}")
        except Exception as exc:
            self._set_status_message(f"Project error: {exc}")

    def _on_load_project(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Load project", "", self.PROJECT_FILE_FILTER
        )
        if not path:
            return
        try:
            self.load_project(path)
        except Exception as exc:
            self._set_status_message(f"Project error: {exc}")

    def build_reference_capture(self) -> project_io.ReferenceCapture:
        frame = self._last_frame
        if frame is None:
            raise RuntimeError("no spectrum frame to save")
        return project_io.reference_from_frame(
            frame,
            source_gui=self.PROJECT_GUI,
            app_version=__version__,
        )

    def save_reference_capture(self, path: str | Path) -> project_io.ReferenceCapture:
        capture = self.build_reference_capture()
        return project_io.save_reference_file(path, capture)

    def load_reference_capture(self, path: str | Path) -> project_io.ReferenceCapture:
        capture = project_io.load_reference_file(
            path, expected_source_gui=self.PROJECT_GUI
        )
        self._reference = capture
        self.ref_check.blockSignals(True)
        self.ref_check.setEnabled(True)
        self.ref_check.setChecked(True)
        self.ref_check.blockSignals(False)
        self._sync_toolbar_buttons()
        self._update_reference_curves()
        self._update_markers(self._last_frame)
        self._set_status_message(
            f"Loaded reference: {capture.label} ({capture.source_gui}, "
            f"{capture.sample_rate_hz} Hz, FFT {capture.fft_size}, "
            f"{capture.window}, avg {capture.avg})"
        )
        return capture

    def clear_reference(self) -> None:
        self._reference = None
        if hasattr(self, "ref_check"):
            self.ref_check.blockSignals(True)
            self.ref_check.setChecked(False)
            self.ref_check.setEnabled(False)
            self.ref_check.blockSignals(False)
        if hasattr(self, "marker_channel_combo"):
            current = self.marker_channel_combo.currentData()
            if current in ("ref0", "ref1"):
                self.marker_channel_combo.blockSignals(True)
                self.marker_channel_combo.setCurrentIndex(0)
                self.marker_channel_combo.blockSignals(False)
        self._sync_toolbar_buttons()
        self._update_reference_curves()
        self._update_markers(self._last_frame)
        self._set_status_message("Reference cleared")

    def _update_reference_curves(self, *_args) -> None:
        capture = self._reference
        visible = capture is not None and self.ref_check.isChecked()
        for channel, curve in (
            (0, getattr(self, "ref_curve0", None)),
            (1, getattr(self, "ref_curve1", None)),
        ):
            if curve is None:
                continue
            if not visible:
                curve.setData([], [])
                curve.setVisible(False)
                continue
            assert capture is not None
            mags = capture.mag_ch0 if channel == 0 else capture.mag_ch1
            if mags is None:
                curve.setData([], [])
                curve.setVisible(False)
                continue
            x = np.arange(len(mags), dtype=np.float64) * (
                float(capture.sample_rate_hz) / float(capture.fft_size)
            )
            y = np.asarray(mags, dtype=np.float32) / 256.0 - 120.0
            if self._amp_db == "dBc":
                peak = float(np.max(y[1:])) if len(y) > 1 else float(np.max(y))
                y = y - peak
            if self._log_axis and len(x) > 1:
                x = x[1:]
                y = y[1:]
            curve.setData(x, y)
            curve.setVisible(True)

    def _on_save_reference(self) -> None:
        default_name = (
            "spectrum.spectrum-ref.json"
            if self.PROJECT_GUI == project_io.GUI_PRODUCTION
            else "hf.spectrum-ref.json"
        )
        path, _ = QFileDialog.getSaveFileName(
            self, "Save reference capture", default_name, self.REFERENCE_FILE_FILTER
        )
        if not path:
            return
        try:
            self.save_reference_capture(path)
            self._set_status_message(f"Saved reference: {path}")
        except Exception as exc:
            self._set_status_message(f"Reference error: {exc}")

    def _on_load_reference(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Load reference capture", "", self.REFERENCE_FILE_FILTER
        )
        if not path:
            return
        try:
            self.load_reference_capture(path)
        except Exception as exc:
            self._set_status_message(f"Reference error: {exc}")

    def _on_clear_reference(self) -> None:
        self.clear_reference()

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
        self._trace_accumulators[0].push(frame.mag_ch0)
        self._trace_accumulators[1].push(frame.mag_ch1)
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
        y0, y1 = self._frame_db_arrays(frame)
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

    def _axis_data(self, frame: SpectrumFrame) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        x = np.arange(frame.bins, dtype=np.float64) * (
            float(frame.sample_rate_hz) / float(frame.fft_size)
        )
        raw0, raw1 = self._frame_db_arrays(frame)
        if self._log_axis:
            x = x[1:]
            raw0 = raw0[1:]
            raw1 = raw1[1:]
        return x, raw0, raw1

    def _update_curves(self, *_args) -> None:
        frame = self._last_frame
        if frame is None:
            self._update_reference_curves()
            return
        x, y0, y1 = self._metrics(frame)
        self.curve0.setData(x, y0)
        self.curve1.setData(x, y1)
        self.curve0.setVisible(self.ch0_check.isChecked())
        self.curve1.setVisible(self.ch1_check.isChecked())

        x_math, raw0, raw1 = self._axis_data(frame)
        diff = raw1 - raw0
        self.diff_curve.setData(x_math, diff)
        self.ratio_curve.setData(x_math, diff)
        self.diff_curve.setVisible(self.diff_check.isChecked())
        self.ratio_curve.setVisible(self.ratio_check.isChecked())

        self._update_trace_curves(x_math)

        has_phase = frame.phase_centideg is not None
        self._has_phase = has_phase
        self.phase_plot.setVisible(has_phase and self.phase_check.isChecked())
        if has_phase:
            assert frame.phase_centideg is not None
            phase = np.asarray(frame.phase_centideg, dtype=np.float32) / 100.0
            if self._log_axis:
                phase = phase[1:]
                mag0 = raw0
                mag1 = raw1
            else:
                mag0 = raw0
                mag1 = raw1
            phase = phase.copy()
            phase[(mag0 < PHASE_FLOOR_DB) | (mag1 < PHASE_FLOOR_DB)] = np.nan
            self.phase_curve.setData(x_math, phase)
            self.phase_curve.setVisible(self.phase_check.isChecked())
        else:
            self.phase_curve.setData([], [])

        self._update_markers(frame)
        if self.cursor_check.isChecked() and self._cursor_freq_hz is not None:
            self._update_cursor(self._cursor_freq_hz)
        self._update_reference_curves()

    def _update_trace_curves(self, x_math: np.ndarray) -> None:
        acc = self._trace_accumulators[self._trace_channel]
        has_data = acc.frames > 0
        correction = (
            self._correction_for_frame(self._last_frame)
            if self._last_frame is not None
            else None
        )
        for curve, values, enabled in (
            (self.max_curve, acc.max_hold, self.max_check.isChecked()),
            (self.min_curve, acc.min_hold, self.min_check.isChecked()),
            (self.avg_curve, acc.avg, self.avg_check.isChecked()),
        ):
            arr = np.asarray(values, dtype=np.float32)
            if correction is not None and len(correction) == len(arr):
                arr = arr + correction
            if self._log_axis and len(arr) > 1:
                arr = arr[1:]
            if len(arr) == len(x_math):
                curve.setData(x_math, arr)
            else:
                curve.setData([], [])
            curve.setVisible(bool(enabled and has_data))

    def _on_trace_channel(self, *_args) -> None:
        self._trace_channel = int(self.trace_channel_combo.currentData())
        self._update_curves()

    def _on_avg_frames_changed(self, value: int) -> None:
        for acc in self._trace_accumulators:
            acc.set_avg_frames(int(value))
        self._update_curves()

    def _clear_traces(self) -> None:
        for acc in self._trace_accumulators:
            acc.reset()
        self._update_curves()
        self.status_label.setText("Hold/average traces cleared")

    def _selected_trace_channel(self) -> int:
        return int(self.trace_channel_combo.currentData())

    def _add_marker_at_bin_for_key(
        self, bin_index: int, channel_key: str
    ) -> int | None:
        source = self._marker_source(channel_key, self._last_frame)
        if source is None:
            if channel_key in ("ref0", "ref1"):
                self._set_status_message(self._no_marker_source_message(channel_key))
            return None
        if len(self._markers) >= MAX_MARKERS:
            self.status_label.setText(f"Marker limit ({MAX_MARKERS})")
            return None
        _mags, _rate, _fft, bins = source
        clamped = max(0, min(bins - 1, int(bin_index)))
        self._markers.append(
            {
                "bin": clamped,
                "channel": self._stored_marker_channel(channel_key),
            }
        )
        self._update_markers(self._last_frame)
        return len(self._markers)

    def add_marker_at_bin(self, bin_index: int, channel=None) -> int | None:
        if channel is None:
            channel = self._selected_trace_channel()
        return self._add_marker_at_bin_for_key(
            bin_index, self._marker_channel_key(channel)
        )

    def add_marker_at_freq(self, freq_hz: float, channel=None) -> int | None:
        if channel is None:
            channel = self._selected_trace_channel()
        key = self._marker_channel_key(channel)
        source = self._marker_source(key, self._last_frame)
        if source is None:
            if key in ("ref0", "ref1"):
                self._set_status_message(self._no_marker_source_message(key))
            return None
        _mags, rate, fft_size, _bins = source
        bin_index = int(round(freq_hz * fft_size / max(rate, 1)))
        return self._add_marker_at_bin_for_key(bin_index, key)

    def _add_peak_marker(self) -> None:
        ch_key = self._selected_marker_channel()
        source = self._marker_source(ch_key, self._last_frame)
        if source is None:
            self._set_status_message(self._no_marker_source_message(ch_key))
            return
        mags, rate, fft_size, bins = source
        if ch_key in ("ch0", "ch1") and self._last_frame is not None:
            db0, db1 = self._frame_db_arrays(self._last_frame)
            db_values = db0 if ch_key == "ch0" else db1
        else:
            db_values = [float(v) / 256.0 + DB_FLOOR for v in mags]
        existing = [
            int(marker["bin"])
            for marker in self._markers
            if self._marker_channel_key(marker["channel"]) == ch_key
        ]
        fmin_hz, fmax_hz = self._frequency_range_hz()
        bin_hz = float(rate) / float(fft_size)
        start_bin = int(math.ceil(fmin_hz / bin_hz - 1e-9)) if bin_hz > 0 else 0
        end_bin = int(math.floor(fmax_hz / bin_hz + 1e-9)) if bin_hz > 0 else bins - 1
        start_bin = max(0, min(bins - 1, start_bin))
        end_bin = max(start_bin, min(bins - 1, end_bin))
        peak_bin = find_next_peak_db(
            db_values, existing, start_bin=start_bin, end_bin=end_bin
        )
        count = self._add_marker_at_bin_for_key(peak_bin, ch_key)
        if count is not None and self._marker_readings:
            reading = self._marker_readings[-1]
            self._set_status_message(
                f"Marker M{count} {self._marker_channel_name(ch_key)}: "
                f"{format_frequency_hz(reading.freq_hz)}  {reading.dbfs:+.2f} dBFS"
            )

    def _on_marker_selection_changed(self) -> None:
        rows = sorted({index.row() for index in self.marker_table.selectedItems()})
        selected = rows[0] if rows else None
        if selected is not None and not (0 <= selected < len(self._markers)):
            selected = None
        changed = selected != self._selected_marker_index
        self._selected_marker_index = selected
        if hasattr(self, "delete_marker_btn"):
            self.delete_marker_btn.setEnabled(selected is not None)
        if changed:
            self._update_markers(self._last_frame)

    def _delete_selected_marker(self) -> None:
        index = self._selected_marker_index
        if index is None:
            row = self.marker_table.currentRow()
            if row >= 0:
                index = row
        if index is None or not (0 <= index < len(self._markers)):
            return
        del self._markers[index]
        self._selected_marker_index = None
        if hasattr(self, "delete_marker_btn"):
            self.delete_marker_btn.setEnabled(False)
        self.marker_table.blockSignals(True)
        self.marker_table.clearSelection()
        self.marker_table.blockSignals(False)
        self._update_markers(self._last_frame)
        self.status_label.setText(f"Deleted marker M{index + 1}")

    def _clear_markers(self) -> None:
        for line, label in self._marker_graphics:
            self.plot.removeItem(line)
            self.plot.removeItem(label)
        self._marker_graphics.clear()
        self._markers.clear()
        self._marker_readings = []
        self._selected_marker_index = None
        self.marker_table.blockSignals(True)
        self.marker_table.clearSelection()
        self.marker_table.setRowCount(0)
        self.marker_table.blockSignals(False)
        if hasattr(self, "delete_marker_btn"):
            self.delete_marker_btn.setEnabled(False)
        self.status_label.setText("Markers cleared")

    def _marker_records(
        self, frame: SpectrumFrame | None
    ) -> list[tuple[int, Any, MarkerReading]]:
        records: list[tuple[int, Any, MarkerReading]] = []
        for marker in self._markers:
            ch = marker["channel"]
            bin_index = int(marker["bin"])
            source = self._marker_source(ch, frame)
            if source is None:
                reading = MarkerReading(bin_index, 0.0, DB_FLOOR)
            else:
                mags, sample_rate, fft_size, _bins = source
                key = self._marker_channel_key(ch)
                if key in ("ch0", "ch1") and frame is not None:
                    db0, db1 = self._frame_db_arrays(frame)
                    db_values = db0 if key == "ch0" else db1
                    reading = marker_reading_db(
                        db_values, sample_rate, fft_size, bin_index
                    )
                else:
                    reading = marker_reading(
                        mags, sample_rate, fft_size, bin_index
                    )
            records.append((bin_index, ch, reading))
        return records

    def _update_markers(self, frame: SpectrumFrame | None) -> None:
        records = self._marker_records(frame)
        self._marker_readings = [reading for _bin, _ch, reading in records]
        if len(self._marker_graphics) != len(records):
            for line, label in self._marker_graphics:
                self.plot.removeItem(line)
                self.plot.removeItem(label)
            self._marker_graphics.clear()
            for idx in range(len(records)):
                color = MARKER_COLORS[idx % len(MARKER_COLORS)]
                line = pg.InfiniteLine(
                    pos=0.0,
                    angle=90,
                    movable=False,
                    pen=pg.mkPen(color, width=1, style=Qt.DashLine),
                )
                label = pg.TextItem("", color=color, anchor=(0.0, 0.0))
                self.plot.addItem(line)
                self.plot.addItem(label)
                self._marker_graphics.append((line, label))

        ref_reading = records[0][2] if records else None
        self.marker_table.blockSignals(True)
        try:
            self.marker_table.setRowCount(len(records))
            for idx, (_bin, ch, reading) in enumerate(records):
                delta = None
                if idx > 0 and ref_reading is not None:
                    delta = marker_delta(ref_reading, reading)
                color = MARKER_COLORS[idx % len(MARKER_COLORS)]
                channel_name = self._marker_channel_name(ch)
                label_text = (
                    f"M{idx + 1} {channel_name} "
                    f"{format_frequency_hz(reading.freq_hz)} "
                    f"{reading.dbfs:+.2f}dB"
                )
                line, text_item = self._marker_graphics[idx]
                x_pos = (
                    math.log10(max(reading.freq_hz, 1.0))
                    if self._log_axis
                    else reading.freq_hz
                )
                y_pos = max(-115.0, min(0.0, reading.dbfs + 6.0))
                fmin_hz, fmax_hz = self._frequency_range_hz()
                if self._log_axis:
                    x_min = math.log10(max(fmin_hz, 1.0))
                    x_max = math.log10(max(fmax_hz, max(fmin_hz, 1.0) * 1.01))
                else:
                    x_min, x_max = fmin_hz, fmax_hz
                x_span = x_max - x_min
                x_fraction = ((x_pos - x_min) / x_span) if x_span > 0 else 0.0
                _, y_range = self.plot.viewRange()
                y_min, y_max = float(y_range[0]), float(y_range[1])
                y_span = y_max - y_min
                y_fraction = ((y_pos - y_min) / y_span) if y_span > 0 else 0.5
                anchor_x = 1.0 if x_fraction > 0.72 else 0.0
                anchor_y = 1.0 if y_fraction < 0.25 else 0.0
                line.setPos(x_pos)
                line.setPen(
                    pg.mkPen(
                        color,
                        width=2 if idx == self._selected_marker_index else 1,
                        style=Qt.DashLine,
                    )
                )
                text_item.setText(label_text)
                text_item.setColor(color)
                text_item.setAnchor((anchor_x, anchor_y))
                text_item.setPos(x_pos, y_pos)
                # Markers belong to the spectrum view; hiding the marker table
                # must not hide markers or break Peak/click-to-add.
                line.setVisible(True)
                text_item.setVisible(True)

                values = [
                    f"M{idx + 1}",
                    channel_name,
                    format_frequency_hz(reading.freq_hz),
                    f"{reading.dbfs:+.2f}",
                    "--" if delta is None else format_frequency_hz(delta.delta_freq_hz, signed=True),
                    "--" if delta is None else f"{delta.delta_db:+.2f}",
                ]
                for col, value in enumerate(values):
                    item = self.marker_table.item(idx, col)
                    if item is None:
                        item = QTableWidgetItem(value)
                        self.marker_table.setItem(idx, col, item)
                    else:
                        item.setText(value)

            if self._selected_marker_index is not None:
                if self._selected_marker_index >= len(records):
                    self._selected_marker_index = None
                    self.marker_table.clearSelection()
                else:
                    self.marker_table.selectRow(self._selected_marker_index)
            else:
                self.marker_table.clearSelection()
        finally:
            self.marker_table.blockSignals(False)
        if hasattr(self, "delete_marker_btn"):
            self.delete_marker_btn.setEnabled(self._selected_marker_index is not None)

    def _on_mouse_clicked(self, event) -> None:
        if not self.marker_click_check.isChecked():
            return
        channel_key = self._selected_marker_channel()
        if self._marker_source(channel_key, self._last_frame) is None:
            self._set_status_message(self._no_marker_source_message(channel_key))
            return
        view = self.plot.getPlotItem().getViewBox()
        if not view.sceneBoundingRect().contains(event.scenePos()):
            return
        point = view.mapSceneToView(event.scenePos())
        freq = 10.0 ** point.x() if self._log_axis else point.x()
        if freq >= 0.0:
            self.add_marker_at_freq(
                freq, self._stored_marker_channel(channel_key)
            )

    def _push_waterfall(self, frame: SpectrumFrame) -> None:
        timestamp = float(getattr(frame, "received_at", None) or time.time())
        self._waterfall_sample_rate_hz = int(frame.sample_rate_hz)
        self._waterfall_fft_size = int(frame.fft_size)
        if self.WATERFALL_CHANNELS == 2:
            self._waterfall_history.append(timestamp, frame.mag_ch0, frame.mag_ch1)
        else:
            self._waterfall_history.append(timestamp, frame.mag_ch0)
        self._render_waterfall()

    def _update_peak(self, frame: SpectrumFrame) -> None:
        db0, db1 = self._frame_db_arrays(frame)
        p0 = peak_thd_from_db(db0, frame.sample_rate_hz, frame.fft_size)
        p1 = peak_thd_from_db(db1, frame.sample_rate_hz, frame.fft_size)
        phase_text = ""
        if frame.phase_centideg is not None:
            phase_text = f"  phase {frame.phase_centideg[p0.peak_bin] / 100.0:+.2f}°"
        self.peak_label.setText(
            f"Peak  {self._channel_names['ch0']}: {format_frequency_hz(p0.freq_hz)}  "
            f"{p0.dbfs:+.2f} dBFS  THD {p0.thd_percent:.2f}%{phase_text}   |   "
            f"{self._channel_names['ch1']}: {format_frequency_hz(p1.freq_hz)}  "
            f"{p1.dbfs:+.2f} dBFS  THD {p1.thd_percent:.2f}%"
        )

    def _on_mouse_moved(self, position) -> None:
        if self._last_frame is None or not self.cursor_check.isChecked():
            return
        view = self.plot.getPlotItem().getViewBox()
        if not view.sceneBoundingRect().contains(position):
            return
        point = view.mapSceneToView(position)
        freq = 10.0 ** point.x() if self._log_axis else point.x()
        if freq >= 0.0:
            self._update_cursor(freq, view_x=point.x())

    def _on_cursor_toggled(self, checked: bool) -> None:
        if not checked:
            self.cursor_vline.setVisible(False)
            self.cursor_hline.setVisible(False)
            self.cursor_label.setText("Cursor: off")
            return
        if self._last_frame is not None and self._cursor_freq_hz is not None:
            self._update_cursor(self._cursor_freq_hz)
        else:
            self.cursor_label.setText("Cursor: --")

    def _update_cursor(self, freq_hz: float, view_x: float | None = None) -> None:
        self._cursor_freq_hz = freq_hz
        frame = self._last_frame
        if frame is None:
            self.cursor_label.setText("Cursor: --")
            return
        db0_full, db1_full = self._frame_db_arrays(frame)
        bin_index = int(round(freq_hz * frame.fft_size / max(frame.sample_rate_hz, 1)))
        bin_index = max(0, min(frame.bins - 1, bin_index))
        db0 = float(db0_full[bin_index])
        db1 = float(db1_full[bin_index])
        freq = bin_index * frame.sample_rate_hz / frame.fft_size
        phase_text = ""
        if frame.phase_centideg is not None:
            if db0 >= PHASE_FLOOR_DB and db1 >= PHASE_FLOOR_DB:
                phase_text = f"  phase {frame.phase_centideg[bin_index] / 100.0:+.2f}°"
            else:
                phase_text = "  phase --"
        self.cursor_label.setText(
            f"Cursor: {format_frequency_hz(freq)}  "
            f"{self._channel_names['ch0']} {db0:+.2f} dBFS  "
            f"{self._channel_names['ch1']} {db1:+.2f} dBFS{phase_text}"
        )
        if not self.cursor_check.isChecked():
            self.cursor_vline.setVisible(False)
            self.cursor_hline.setVisible(False)
            return
        ch = self._selected_trace_channel()
        arr = db0_full if ch == 0 else db1_full
        if self._amp_db == "dBc":
            peak = float(np.max(arr[1:])) if len(arr) > 1 else float(np.max(arr))
            display_db = float(arr[bin_index] - peak)
        else:
            display_db = db0 if ch == 0 else db1
        if view_x is None:
            view_x = math.log10(max(freq, 1.0)) if self._log_axis else freq
        self.cursor_vline.setPos(view_x)
        self.cursor_hline.setPos(display_db)
        self.cursor_vline.setVisible(True)
        self.cursor_hline.setVisible(True)

    # -- export / screenshot ----------------------------------------------

    def build_export_csv(self, frame: SpectrumFrame) -> str:
        """Build CSV text for the current frame (metadata comments + rows)."""
        lines = [
            f"# sample_rate_hz={frame.sample_rate_hz}",
            f"# fft_size={frame.fft_size}",
            f"# window={frame.window}",
            f"# avg={frame.avg}",
            f"# frame_seq={frame.frame_seq}",
            f"# trace_channel=CH{self._trace_channel}",
            *self._compensation_metadata_lines(),
        ]
        records = self._marker_records(frame)
        ref_reading = records[0][2] if records else None
        for idx, (_bin, ch, reading) in enumerate(records):
            delta = (
                marker_delta(ref_reading, reading)
                if idx > 0 and ref_reading is not None
                else None
            )
            line = (
                f"# marker M{idx + 1} ch=CH{ch} freq_hz={reading.freq_hz:.3f} "
                f"dbfs={reading.dbfs:.3f}"
            )
            if delta is not None:
                line += (
                    f" delta_freq_hz={delta.delta_freq_hz:.3f} "
                    f"delta_db={delta.delta_db:.3f}"
                )
            lines.append(line)
        lines.append(
            "frequency_hz,ch0_dbfs,ch1_dbfs,ch1_minus_ch0_db,"
            "ch1_over_ch0_db,phase_deg,max_hold_dbfs,min_hold_dbfs,avg_dbfs"
        )
        acc = self._trace_accumulators[self._trace_channel]
        has_traces = acc.frames > 0 and len(acc.max_hold) >= frame.bins
        correction = self._correction_for_frame(frame)
        db0_all, db1_all = self._frame_db_arrays(frame)
        bin_hz = float(frame.sample_rate_hz) / float(frame.fft_size)
        for k in range(frame.bins):
            db0 = float(db0_all[k])
            db1 = float(db1_all[k])
            diff = db1 - db0
            phase = ""
            if frame.phase_centideg is not None:
                phase = f"{frame.phase_centideg[k] / 100.0:.2f}"
            trace_fields = ""
            if has_traces:
                offset = float(correction[k]) if correction is not None and k < len(correction) else 0.0
                trace_fields = (
                    f",{acc.max_hold[k] + offset:.4f},"
                    f"{acc.min_hold[k] + offset:.4f},{acc.avg[k] + offset:.4f}"
                )
            lines.append(
                f"{k * bin_hz:.6f},{db0:.4f},{db1:.4f},{diff:.4f},{diff:.4f},"
                f"{phase}{trace_fields}"
            )
        return "\n".join(lines) + "\n"

    def export_csv(self, path: str | Path) -> None:
        frame = self._last_frame
        if frame is None:
            raise RuntimeError("no spectrum frame to export")
        Path(path).write_text(self.build_export_csv(frame), encoding="utf-8")

    def save_screenshot(self, path: str | Path) -> None:
        pixmap = self.grab()
        if pixmap.isNull() or not pixmap.save(str(path), "PNG"):
            raise RuntimeError("could not save screenshot")

    def _on_export_csv(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self, "Export spectrum CSV", "spectrum.csv", "CSV files (*.csv)"
        )
        if not path:
            return
        try:
            self.export_csv(path)
            self.status_label.setText(f"Exported CSV: {path}")
        except Exception as exc:
            self.status_label.setText(f"Export error: {exc}")

    def _on_save_png(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self, "Save screenshot", "spectrum.png", "PNG images (*.png)"
        )
        if not path:
            return
        try:
            self.save_screenshot(path)
            self.status_label.setText(f"Saved screenshot: {path}")
        except Exception as exc:
            self.status_label.setText(f"Screenshot error: {exc}")

    # -- interaction -------------------------------------------------------

    def _on_amp_mode(self, text: str) -> None:
        self._amp_db = text
        self.plot.setLabel(
            "left", "Magnitude", units="dBc" if text == "dBc" else "dBFS"
        )
        self._update_curves()

    def _on_log_axis(self, checked: bool) -> None:
        self._log_axis = checked
        self.plot.getPlotItem().setLogMode(x=checked, y=False)
        self.phase_plot.getPlotItem().setLogMode(x=checked, y=False)
        self._apply_frequency_range()
        self._update_curves()

    def _on_about(self) -> None:
        QMessageBox.about(
            self,
            "About STM32-Spectrum",
            f"STM32-Spectrum {__version__}\n\n"
            "Dual-channel simultaneous spectrum analyzer\n"
            "On-board FFT protocol v9 (v7 raw, v8/v9 spectrum)\n"
            f"Board: {self.client.board}:{self._control_port}\n"
            "Firmware: NUCLEO-F746ZG STM32-Spectrum",
        )

    def _on_legend_toggled(self, checked: bool) -> None:
        self.legend_item.setVisible(checked)

    def _on_view_toggled(self, *_args) -> None:
        self.plot.setVisible(self.show_spectrum_check.isChecked())
        show_waterfall = self.show_waterfall_check.isChecked()
        self.waterfall_plot.setVisible(show_waterfall)
        if hasattr(self, "waterfall_panel"):
            self.waterfall_panel.setVisible(show_waterfall)
        if hasattr(self, "waterfall_legend"):
            self.waterfall_legend.setVisible(
                show_waterfall and self.waterfall_legend_check.isChecked()
            )
        self.marker_table.setVisible(self.show_markers_check.isChecked())
        for line, label in self._marker_graphics:
            line.setVisible(True)
            label.setVisible(True)

    def _select_combo_data(self, combo: QComboBox, value) -> None:
        index = combo.findData(value)
        if index >= 0:
            combo.setCurrentIndex(index)

    def _on_default(self) -> None:
        self._select_combo_data(self.rate_combo, 100000)
        self._select_combo_data(self.fft_combo, 4096)
        self._select_combo_data(self.window_combo, "hann")
        self.avg_spin.setValue(4)
        self.fps_spin.setValue(15)
        self.amp_combo.setCurrentText("dBFS")
        self.log_check.setChecked(False)
        self.legend_check.setChecked(False)
        self.cursor_check.setChecked(True)
        self._set_full_span()
        self.waterfall_combo.setCurrentIndex(0)
        self.ch0_check.setChecked(True)
        self.ch1_check.setChecked(True)
        self.diff_check.setChecked(False)
        self.ratio_check.setChecked(False)
        self.phase_check.setChecked(True)
        self.trace_channel_combo.setCurrentIndex(0)
        self.max_check.setChecked(False)
        self.min_check.setChecked(False)
        self.avg_check.setChecked(False)
        self.avg_frames_spin.setValue(16)
        self.marker_channel_combo.setCurrentIndex(0)
        self.marker_click_check.setChecked(False)
        self.show_spectrum_check.setChecked(True)
        self.show_waterfall_check.setChecked(True)
        self.show_markers_check.setChecked(True)
        self._clear_traces()
        self._clear_markers()
        self._channel_names = dict(self.DEFAULT_CHANNEL_NAMES)
        self._apply_waterfall_settings(dict(project_io.WATERFALL_DEFAULTS))
        self._refresh_channel_display()
        self._cursor_freq_hz = None
        self.cursor_vline.setVisible(False)
        self.cursor_hline.setVisible(False)
        self.cursor_label.setText("Cursor: --")
        self.plot.setYRange(-120, 5, padding=0)
        self.phase_plot.setYRange(-180, 180, padding=0)
        error: Exception | None = None
        try:
            if self._streaming:
                self.apply_config()
            elif getattr(self.client, "device", None) is not None:
                self.client.configure(**self.selected_config())
        except Exception as exc:
            error = exc
        if error is not None:
            self.status_label.setText(f"Default config error: {error}")
        else:
            self.status_label.setText("Defaults restored")

    def _sync_frequency_spin_limits(self, *, full_span: bool = False) -> None:
        nyquist = self._nyquist_khz()
        start_val = float(self.freq_start_spin.value())
        stop_val = float(self.freq_stop_spin.value())
        if not full_span:
            full_span = abs(start_val) < 1e-9 and abs(stop_val - self.freq_stop_spin.maximum()) < 1e-6
        self.freq_start_spin.blockSignals(True)
        self.freq_stop_spin.blockSignals(True)
        self.freq_start_spin.setMaximum(nyquist)
        self.freq_stop_spin.setMaximum(nyquist)
        if full_span:
            self.freq_start_spin.setValue(0.0)
            self.freq_stop_spin.setValue(nyquist)
        else:
            self.freq_start_spin.setValue(min(start_val, nyquist))
            if stop_val <= 0.0 or stop_val > nyquist:
                stop_val = nyquist
            self.freq_stop_spin.setValue(stop_val)
        self.freq_start_spin.blockSignals(False)
        self.freq_stop_spin.blockSignals(False)

    def _on_rate_for_range(self, *_args) -> None:
        self._sync_frequency_spin_limits()
        self._apply_frequency_range()

    def _nyquist_khz(self) -> float:
        rate = self.rate_combo.currentData()
        return float(rate) / 2000.0 if rate else 50.0

    def _frequency_range_hz(self) -> tuple[float, float]:
        fmin = max(0.0, float(self.freq_start_spin.value()) * 1000.0)
        fmax = max(0.0, float(self.freq_stop_spin.value()) * 1000.0)
        if fmax <= fmin:
            return 0.0, self._nyquist_khz() * 1000.0
        return fmin, fmax

    def _apply_frequency_range(self, *_args) -> None:
        fmin, fmax = self._frequency_range_hz()
        if self._log_axis:
            x0 = math.log10(max(fmin, 1.0))
            x1 = math.log10(max(fmax, max(fmin, 1.0) * 1.01))
        else:
            x0, x1 = fmin, fmax
        self.plot.setXRange(x0, x1, padding=0)
        self.phase_plot.setXRange(x0, x1, padding=0)
        self.waterfall_plot.setXRange(fmin, fmax, padding=0)

    def _set_full_span(self) -> None:
        self._sync_frequency_spin_limits(full_span=True)
        self._apply_frequency_range()

    def _on_auto(self) -> None:
        frame = self._last_frame
        if frame is None:
            self.status_label.setText("No frame for Auto")
            return
        self._set_full_span()
        _x, y0, y1 = self._metrics(frame)
        values = y0 if self._selected_trace_channel() == 0 else y1
        if len(values) == 0:
            return
        low = float(np.min(values))
        high = float(np.max(values))
        y_low = max(-120.0, math.floor(low - 5.0))
        y_high = min(5.0, math.ceil(high + 5.0))
        if y_high - y_low < 20.0:
            y_high = min(5.0, y_low + 20.0)
            if y_high - y_low < 20.0:
                y_low = max(-120.0, y_high - 20.0)
        self.plot.setYRange(y_low, y_high, padding=0)
        if self.cursor_check.isChecked() and self._cursor_freq_hz is not None:
            self._update_cursor(self._cursor_freq_hz)
        self.status_label.setText(f"Auto scale: {y_low:.0f} .. {y_high:.0f} dB")

    def _apply_span(self, *_args) -> None:
        self._apply_frequency_range()

    def _on_waterfall_channel(self, *_args) -> None:
        self._waterfall_channel = int(self.waterfall_combo.currentData())
        self._render_waterfall()

    def _refresh_status(self) -> None:
        if self._closed or time.monotonic() < self._status_override_until:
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

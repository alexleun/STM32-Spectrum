"""PySide6 desktop window for STM32-Spectrum spectrum frames (v8/v9)."""
from __future__ import annotations

import math
import threading
from collections import deque
from pathlib import Path

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QAction, QCloseEvent, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDockWidget,
    QDoubleSpinBox,
    QFileDialog,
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
from ..protocol import SPECTRUM_FFT_SIZES, SPECTRUM_RATES
from ..spectrum_client import SpectrumClient, SpectrumFrame
from ..spectrum_math import peak_thd
from ..spectrum_traces import (
    DB_FLOOR,
    MarkerReading,
    TraceAccumulator,
    find_next_peak,
    marker_delta,
    marker_reading,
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
            "Add next-highest peak marker on selected trace (M1 highest, M2 second-highest, ...)"
        )
        self.peak_marker_btn.clicked.connect(self._add_peak_marker)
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
        markers_grid.addWidget(self.peak_marker_btn, 0, 0)
        markers_grid.addWidget(self.marker_click_check, 0, 1)
        markers_grid.addWidget(self.delete_marker_btn, 1, 0)
        markers_grid.addWidget(self.clear_markers_btn, 1, 1)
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

        self.waterfall_plot = pg.PlotWidget(title="Waterfall (Frequency X / History Y)")
        self.waterfall_plot.setBackground(PLOT_BG)
        self.waterfall_plot.setLabel("left", "History", units="s")
        self.waterfall_plot.setLabel("bottom", "Frequency", units="Hz")
        self.waterfall_img = pg.ImageItem(axisOrder="row-major")
        self.waterfall_plot.addItem(self.waterfall_img)
        self.waterfall_plot.setYRange(-self._history_rows / 15.0, 0.0, padding=0)
        splitter.addWidget(self.waterfall_plot)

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

    def _build_menus(self) -> None:
        menu_bar = self.menuBar()

        file_menu = menu_bar.addMenu("&File")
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

    def _axis_data(self, frame: SpectrumFrame) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        x = np.arange(frame.bins, dtype=np.float64) * (
            float(frame.sample_rate_hz) / float(frame.fft_size)
        )
        raw0 = np.asarray(frame.mag_ch0, dtype=np.float32) / 256.0 - 120.0
        raw1 = np.asarray(frame.mag_ch1, dtype=np.float32) / 256.0 - 120.0
        if self._log_axis:
            x = x[1:]
            raw0 = raw0[1:]
            raw1 = raw1[1:]
        return x, raw0, raw1

    def _update_curves(self, *_args) -> None:
        frame = self._last_frame
        if frame is None:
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

    def _update_trace_curves(self, x_math: np.ndarray) -> None:
        acc = self._trace_accumulators[self._trace_channel]
        has_data = acc.frames > 0
        for curve, values, enabled in (
            (self.max_curve, acc.max_hold, self.max_check.isChecked()),
            (self.min_curve, acc.min_hold, self.min_check.isChecked()),
            (self.avg_curve, acc.avg, self.avg_check.isChecked()),
        ):
            arr = np.asarray(values, dtype=np.float32)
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

    def add_marker_at_bin(self, bin_index: int, channel: int | None = None) -> int | None:
        frame = self._last_frame
        if frame is None:
            return None
        if len(self._markers) >= MAX_MARKERS:
            self.status_label.setText(f"Marker limit ({MAX_MARKERS})")
            return None
        ch = self._selected_trace_channel() if channel is None else int(channel)
        clamped = max(0, min(frame.bins - 1, int(bin_index)))
        self._markers.append({"bin": clamped, "channel": ch})
        self._update_markers(frame)
        return len(self._markers)

    def add_marker_at_freq(self, freq_hz: float, channel: int | None = None) -> int | None:
        frame = self._last_frame
        if frame is None:
            return None
        bin_index = int(round(freq_hz * frame.fft_size / max(frame.sample_rate_hz, 1)))
        return self.add_marker_at_bin(bin_index, channel)

    def _add_peak_marker(self) -> None:
        frame = self._last_frame
        if frame is None:
            self.status_label.setText("No spectrum frame for marker")
            return
        ch = self._selected_trace_channel()
        mags = frame.mag_ch0 if ch == 0 else frame.mag_ch1
        existing = [
            int(marker["bin"])
            for marker in self._markers
            if int(marker["channel"]) == ch
        ]
        fmin_hz, fmax_hz = self._frequency_range_hz()
        bin_hz = float(frame.sample_rate_hz) / float(frame.fft_size)
        start_bin = int(math.ceil(fmin_hz / bin_hz - 1e-9)) if bin_hz > 0 else 0
        end_bin = int(math.floor(fmax_hz / bin_hz + 1e-9)) if bin_hz > 0 else frame.bins - 1
        start_bin = max(0, min(frame.bins - 1, start_bin))
        end_bin = max(start_bin, min(frame.bins - 1, end_bin))
        peak_bin = find_next_peak(
            mags, existing, start_bin=start_bin, end_bin=end_bin
        )
        count = self.add_marker_at_bin(peak_bin, ch)
        if count is not None and self._marker_readings:
            reading = self._marker_readings[-1]
            self.status_label.setText(
                f"Marker M{count} CH{ch}: {format_frequency_hz(reading.freq_hz)}  "
                f"{reading.dbfs:+.2f} dBFS"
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
        if changed and self._last_frame is not None:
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
        if self._last_frame is not None:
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
        self, frame: SpectrumFrame
    ) -> list[tuple[int, int, MarkerReading]]:
        records: list[tuple[int, int, MarkerReading]] = []
        for marker in self._markers:
            ch = int(marker["channel"])
            mags = frame.mag_ch0 if ch == 0 else frame.mag_ch1
            reading = marker_reading(
                mags, frame.sample_rate_hz, frame.fft_size, int(marker["bin"])
            )
            records.append((int(marker["bin"]), ch, reading))
        return records

    def _update_markers(self, frame: SpectrumFrame) -> None:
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
                label_text = (
                    f"M{idx + 1} CH{ch} {format_frequency_hz(reading.freq_hz)} "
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
                    f"CH{ch}",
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
        if not self.marker_click_check.isChecked() or self._last_frame is None:
            return
        view = self.plot.getPlotItem().getViewBox()
        if not view.sceneBoundingRect().contains(event.scenePos()):
            return
        point = view.mapSceneToView(event.scenePos())
        freq = 10.0 ** point.x() if self._log_axis else point.x()
        if freq >= 0.0:
            self.add_marker_at_freq(freq)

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
        fmin, fmax = self._frequency_range_hz()
        self.waterfall_plot.setXRange(fmin, fmax, padding=0)

    def _update_peak(self, frame: SpectrumFrame) -> None:
        p0 = peak_thd(frame.mag_ch0, frame.sample_rate_hz, frame.fft_size)
        p1 = peak_thd(frame.mag_ch1, frame.sample_rate_hz, frame.fft_size)
        phase_text = ""
        if frame.phase_centideg is not None:
            phase_text = f"  phase {frame.phase_centideg[p0.peak_bin] / 100.0:+.2f}°"
        self.peak_label.setText(
            f"Peak  CH0: {format_frequency_hz(p0.freq_hz)}  {p0.dbfs:+.2f} dBFS  "
            f"THD {p0.thd_percent:.2f}%{phase_text}   |   "
            f"CH1: {format_frequency_hz(p1.freq_hz)}  {p1.dbfs:+.2f} dBFS  "
            f"THD {p1.thd_percent:.2f}%"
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
        bin_index = int(round(freq_hz * frame.fft_size / max(frame.sample_rate_hz, 1)))
        bin_index = max(0, min(frame.bins - 1, bin_index))
        db0 = frame.mag_ch0[bin_index] / 256.0 - 120.0
        db1 = frame.mag_ch1[bin_index] / 256.0 - 120.0
        freq = bin_index * frame.sample_rate_hz / frame.fft_size
        phase_text = ""
        if frame.phase_centideg is not None:
            if db0 >= PHASE_FLOOR_DB and db1 >= PHASE_FLOOR_DB:
                phase_text = f"  phase {frame.phase_centideg[bin_index] / 100.0:+.2f}°"
            else:
                phase_text = "  phase --"
        self.cursor_label.setText(
            f"Cursor: {format_frequency_hz(freq)}  "
            f"CH0 {db0:+.2f} dBFS  CH1 {db1:+.2f} dBFS{phase_text}"
        )
        if not self.cursor_check.isChecked():
            self.cursor_vline.setVisible(False)
            self.cursor_hline.setVisible(False)
            return
        ch = self._selected_trace_channel()
        mags = frame.mag_ch0 if ch == 0 else frame.mag_ch1
        if self._amp_db == "dBc":
            arr = np.asarray(mags, dtype=np.float32) / 256.0 - 120.0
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
        bin_hz = float(frame.sample_rate_hz) / float(frame.fft_size)
        for k in range(frame.bins):
            db0 = frame.mag_ch0[k] / 256.0 - 120.0
            db1 = frame.mag_ch1[k] / 256.0 - 120.0
            diff = db1 - db0
            phase = ""
            if frame.phase_centideg is not None:
                phase = f"{frame.phase_centideg[k] / 100.0:.2f}"
            trace_fields = ""
            if has_traces:
                trace_fields = (
                    f",{acc.max_hold[k]:.4f},{acc.min_hold[k]:.4f},{acc.avg[k]:.4f}"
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
        self.waterfall_plot.setVisible(self.show_waterfall_check.isChecked())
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
        self.marker_click_check.setChecked(False)
        self.show_spectrum_check.setChecked(True)
        self.show_waterfall_check.setChecked(True)
        self.show_markers_check.setChecked(True)
        self._clear_traces()
        self._clear_markers()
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

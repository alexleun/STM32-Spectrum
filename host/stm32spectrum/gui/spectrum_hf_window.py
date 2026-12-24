"""Single-channel High-Frequency (max SPS) PySide6 spectrum window.

Cloned/adapted from the production dual-channel SpectrumWindow and focused on
the single-channel ADC1+ADC2+ADC3 interleaved HF firmware mode. Existing
production GUI behavior is untouched.
"""
from __future__ import annotations

import math
import time

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QAction, QKeySequence, QShortcut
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
from .. import spectrum_project as project_io
from ..protocol import SPECTRUM_FFT_SIZES
from ..spectrum_math import peak_thd, peak_thd_from_db
from ..spectrum_traces import DB_FLOOR, marker_reading
from .spectrum_window import (
    CH0_COLOR,
    PLOT_BG,
    PLOT_FG,
    REF_CH0_COLOR,
    WINDOW_LABELS,
    WINDOWS,
    SpectrumWindow,
    format_frequency_hz,
)

HF_PROFILES = (
    {
        "id": "max54",
        "label": "5.4 MSPS max (triple, 27 MHz ADC)",
        "mode": "triple_interl",
        "clock": 216,
        "rate": 5400000,
        "nyquist_khz": 2700.0,
    },
    {
        "id": "dual36",
        "label": "3.6 MSPS (dual interl, 27 MHz ADC)",
        "mode": "dual_interl",
        "clock": 216,
        "rate": 3600000,
        "nyquist_khz": 1800.0,
    },
    {
        "id": "dual48",
        "label": "4.8 MSPS (dual interl, 36 MHz ADC)",
        "mode": "dual_interl",
        "clock": 144,
        "rate": 4800000,
        "nyquist_khz": 2400.0,
    },
    {
        "id": "exp72",
        "label": "7.2 MSPS EXP (triple, 36 MHz ADC)",
        "mode": "triple_interl",
        "clock": 144,
        "rate": 7200000,
        "nyquist_khz": 3600.0,
    },
)
HF_RESOLUTIONS = (12, 10, 8)


class SpectrumHFWindow(SpectrumWindow):
    """Single-channel high-frequency spectrum GUI."""

    PROJECT_GUI = project_io.GUI_HF
    DEFAULT_CHANNEL_NAMES = project_io.HF_CHANNEL_NAMES
    MARKER_CHANNEL_KEYS = ("ch0", "ref0")
    WATERFALL_CHANNELS = 1
    CHANNEL_NAME_FIELDS = (
        ("ch0", "CH0 channel name"),
        ("ref0", "Reference CH0 name"),
    )

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self.setWindowTitle("STM32-Spectrum HF (Single Channel)")

    def _build_ui(self) -> None:
        self.connect_btn = QPushButton("Connect && Start")
        self.stop_btn = QPushButton("Stop")
        self.connect_btn.clicked.connect(self.connect_board)
        self.stop_btn.clicked.connect(self.stop_streaming)
        self.default_btn = QPushButton("Default")
        self.default_btn.setToolTip("Restore HF defaults (5.4 MSPS, FFT 1024, full span)")
        self.default_btn.clicked.connect(self._on_default)
        self.auto_btn = QPushButton("Auto")
        self.auto_btn.setToolTip("Auto-fit CH0 vertical scale and restore full span")
        self.auto_btn.clicked.connect(self._on_auto)

        self.board_edit = QLineEdit(self.client.board)
        self.board_edit.setToolTip("Board IPv4 address")

        self.profile_combo = QComboBox()
        for idx, profile in enumerate(HF_PROFILES):
            self.profile_combo.addItem(profile["label"], idx)
        self.profile_combo.setToolTip(
            "Single-channel HF profile: mode + ADC clock + aggregate sample rate"
        )
        self.fft_combo = QComboBox()
        for size in SPECTRUM_FFT_SIZES:
            self.fft_combo.addItem(str(size), size)
        self.fft_combo.setCurrentIndex(0)
        self.window_combo = QComboBox()
        for name in WINDOWS:
            self.window_combo.addItem(WINDOW_LABELS[name], name)
        self.avg_spin = QSpinBox()
        self.avg_spin.setRange(1, 64)
        self.avg_spin.setValue(4)
        self.fps_spin = QSpinBox()
        self.fps_spin.setRange(1, 50)
        self.fps_spin.setValue(15)
        self.res_combo = QComboBox()
        for bits in HF_RESOLUTIONS:
            self.res_combo.addItem(f"{bits}-bit", bits)
        self.apply_btn = QPushButton("Apply")

        self.amp_combo = QComboBox()
        self.amp_combo.addItems(["dBFS", "dBc"])
        self.amp_combo.currentTextChanged.connect(self._on_amp_mode)
        self.ch0_check = QCheckBox("CH0 live")
        self.ch0_check.setChecked(True)
        self.ch0_check.setToolTip(
            "Show the live CH0 spectrum; turn off to view only Max/Min/Average traces"
        )
        self.ch0_check.toggled.connect(self._update_curves)
        self.ref_check = QCheckBox("Reference")
        self.ref_check.setChecked(False)
        self.ref_check.setEnabled(False)
        self.ref_check.setToolTip("Show the loaded CH0 reference capture overlay")
        self.ref_check.toggled.connect(self._update_reference_curves)
        self.log_check = QCheckBox("Log frequency")
        self.log_check.toggled.connect(self._on_log_axis)
        self.legend_check = QCheckBox("Legend")
        self.legend_check.setChecked(False)
        self.legend_check.toggled.connect(self._on_legend_toggled)
        self.cursor_check = QCheckBox("Cursor")
        self.cursor_check.setChecked(True)
        self.cursor_check.setToolTip("Show CH0 crosshair cursor and frequency/level readout")
        self.cursor_check.toggled.connect(self._on_cursor_toggled)

        self.freq_start_spin = QDoubleSpinBox()
        self.freq_start_spin.setRange(0.0, 2700.0)
        self.freq_start_spin.setDecimals(2)
        self.freq_start_spin.setSingleStep(1.0)
        self.freq_start_spin.setSuffix(" kHz")
        self.freq_start_spin.setKeyboardTracking(False)
        self.freq_start_spin.setValue(0.0)
        self.freq_stop_spin = QDoubleSpinBox()
        self.freq_stop_spin.setRange(0.0, 2700.0)
        self.freq_stop_spin.setDecimals(2)
        self.freq_stop_spin.setSingleStep(1.0)
        self.freq_stop_spin.setSuffix(" kHz")
        self.freq_stop_spin.setKeyboardTracking(False)
        self.freq_stop_spin.setValue(self._nyquist_khz())
        self.full_span_btn = QPushButton("Full span")
        self.full_span_btn.setToolTip("Set frequency range to 0 .. current HF Nyquist")
        self.full_span_btn.clicked.connect(self._set_full_span)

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
            "Add next-highest CH0 peak marker inside the selected frequency range"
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
        self.control_dock = QDockWidget("HF Setup & Display", self)
        self.control_dock.setObjectName("hfControlDock")
        self.control_dock.setAllowedAreas(Qt.LeftDockWidgetArea | Qt.RightDockWidgetArea)
        self.control_dock.setMinimumWidth(340)
        dock_content = QWidget()
        dock_layout = QVBoxLayout(dock_content)
        dock_layout.setContentsMargins(6, 6, 6, 6)
        dock_layout.setSpacing(6)

        analyzer_group = QGroupBox("HF Analyzer")
        analyzer_grid = QGridLayout(analyzer_group)
        analyzer_grid.addWidget(QLabel("Board IP"), 0, 0)
        analyzer_grid.addWidget(self.board_edit, 0, 1, 1, 3)
        analyzer_grid.addWidget(QLabel("Profile"), 1, 0)
        analyzer_grid.addWidget(self.profile_combo, 1, 1, 1, 3)
        analyzer_grid.addWidget(QLabel("FFT"), 2, 0)
        analyzer_grid.addWidget(self.fft_combo, 2, 1)
        analyzer_grid.addWidget(QLabel("Window"), 2, 2)
        analyzer_grid.addWidget(self.window_combo, 2, 3)
        analyzer_grid.addWidget(QLabel("Avg"), 3, 0)
        analyzer_grid.addWidget(self.avg_spin, 3, 1)
        analyzer_grid.addWidget(QLabel("FPS"), 3, 2)
        analyzer_grid.addWidget(self.fps_spin, 3, 3)
        analyzer_grid.addWidget(QLabel("ADC Res"), 4, 0)
        analyzer_grid.addWidget(self.res_combo, 4, 1)
        analyzer_grid.addWidget(self.apply_btn, 5, 0, 1, 4)
        dock_layout.addWidget(analyzer_group)

        display_group = QGroupBox("Display (CH0 only)")
        display_grid = QGridLayout(display_group)
        display_grid.addWidget(self.ch0_check, 0, 0, 1, 2)
        display_grid.addWidget(self.ref_check, 0, 2, 1, 2)
        display_grid.addWidget(QLabel("Scale"), 1, 0)
        display_grid.addWidget(self.amp_combo, 1, 1)
        display_grid.addWidget(self.log_check, 1, 2, 1, 2)
        display_grid.addWidget(self.legend_check, 2, 0)
        display_grid.addWidget(self.cursor_check, 2, 1)
        display_grid.addWidget(QLabel("Start"), 3, 0)
        display_grid.addWidget(self.freq_start_spin, 3, 1)
        display_grid.addWidget(QLabel("Stop"), 3, 2)
        display_grid.addWidget(self.freq_stop_spin, 3, 3)
        display_grid.addWidget(self.full_span_btn, 4, 0, 1, 4)
        dock_layout.addWidget(display_group)
        dock_layout.addWidget(self._build_waterfall_settings_group())
        dock_layout.addWidget(self._build_compensation_group())

        traces_group = QGroupBox("Traces")
        traces_grid = QGridLayout(traces_group)
        traces_grid.addWidget(self.max_check, 0, 0)
        traces_grid.addWidget(self.min_check, 0, 1)
        traces_grid.addWidget(self.avg_check, 1, 0)
        traces_grid.addWidget(QLabel("Avg frames"), 1, 1)
        traces_grid.addWidget(self.avg_frames_spin, 1, 2)
        traces_grid.addWidget(self.clear_traces_btn, 2, 0, 1, 3)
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
        dock_layout.addWidget(views_group)
        dock_layout.addStretch(1)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(dock_content)
        self.control_dock.setWidget(scroll)
        self.addDockWidget(Qt.RightDockWidgetArea, self.control_dock)

        # Central single-channel plotting area.
        central = QWidget()
        root = QVBoxLayout(central)
        root.setContentsMargins(6, 6, 6, 6)
        splitter = QSplitter(Qt.Vertical)
        self.plot = pg.PlotWidget(title="Spectrum HF (CH0)")
        self.plot.setBackground(PLOT_BG)
        self.plot.showGrid(x=True, y=True, alpha=0.25)
        self.plot.setLabel("left", "Magnitude", units="dBFS")
        self.plot.setLabel("bottom", "Frequency", units="Hz")
        self.legend_item = self.plot.addLegend(offset=(8, 8))
        self.legend_item.setVisible(False)
        self.curve0 = self.plot.plot([], [], pen=pg.mkPen(CH0_COLOR, width=2), name="CH0")
        self.ref_curve0 = self.plot.plot(
            [], [],
            pen=pg.mkPen(REF_CH0_COLOR, width=1, style=Qt.DashLine),
            name="Ref CH0",
        )
        self.ref_curve0.setVisible(False)
        self.max_curve = self.plot.plot([], [], pen=pg.mkPen("#ff6b6b", width=1), name="Max hold")
        self.min_curve = self.plot.plot([], [], pen=pg.mkPen("#4dabf7", width=1), name="Min hold")
        self.avg_curve = self.plot.plot([], [], pen=pg.mkPen("#ffd43b", width=1), name="Avg trace")
        self.max_curve.setVisible(False)
        self.min_curve.setVisible(False)
        self.avg_curve.setVisible(False)
        self.cursor_vline = pg.InfiniteLine(
            pos=0.0, angle=90, movable=False,
            pen=pg.mkPen(PLOT_FG, width=1, style=Qt.DotLine),
        )
        self.cursor_hline = pg.InfiniteLine(
            pos=0.0, angle=0, movable=False,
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
        splitter.setSizes([560, 240])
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

        self.apply_btn.clicked.connect(self.apply_config)
        self.profile_combo.currentIndexChanged.connect(self._on_profile_changed)
        self.freq_start_spin.valueChanged.connect(self._apply_frequency_range)
        self.freq_stop_spin.valueChanged.connect(self._apply_frequency_range)
        self.freq_start_spin.editingFinished.connect(self._apply_frequency_range)
        self.freq_stop_spin.editingFinished.connect(self._apply_frequency_range)
        self._sync_frequency_spin_limits(full_span=True)
        self._build_menus()
        self._on_view_toggled()
        self._apply_frequency_range()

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
        add_check_action("marker_table", "Marker Table", self.show_markers_check)
        add_check_action("legend", "Legend", self.legend_check)
        add_check_action("cursor", "Cursor", self.cursor_check)

        help_menu = menu_bar.addMenu("&Help")
        self.about_action = QAction("&About STM32-Spectrum HF", self)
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
            self._channel_names["ch0"], self.ch0_check, "Enable/disable live CH0 display"
        )
        self.ref_display_btn = self._make_toolbar_toggle(
            self._channel_names["ref0"],
            self.ref_check,
            "Enable/disable reference display",
        )
        self.toolbar.addWidget(self.ch0_display_btn)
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
        self.toolbar.addWidget(self.spectrum_view_btn)
        self.toolbar.addWidget(self.waterfall_view_btn)
        self.toolbar.addWidget(self.markers_view_btn)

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

    # -- HF profile/analyzer controls --------------------------------------

    def current_profile(self) -> dict:
        idx = int(self.profile_combo.currentData() or 0)
        return HF_PROFILES[max(0, min(len(HF_PROFILES) - 1, idx))]

    def selected_config(self) -> dict:
        profile = self.current_profile()
        return {
            "profile": profile["id"],
            "mode": profile["mode"],
            "clock": int(profile["clock"]),
            "rate": int(profile["rate"]),
            "res": int(self.res_combo.currentData()),
            "fft_size": int(self.fft_combo.currentData()),
            "window": str(self.window_combo.currentData()),
            "avg": int(self.avg_spin.value()),
            "fps": int(self.fps_spin.value()),
        }

    def collect_project_settings(self) -> dict:
        profile = self.current_profile()
        return {
            "connection": {
                "board": self.board_edit.text().strip() or self.client.board,
            },
            "channel_names": dict(self._channel_names),
            "waterfall": self._collect_waterfall_settings(),
            "compensation": self._collect_project_compensation(),
            "analyzer": {
                "profile": profile["id"],
                "mode": profile["mode"],
                "clock": int(profile["clock"]),
                "rate": int(profile["rate"]),
                "res": int(self.res_combo.currentData()),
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
                "ch0_live": self.ch0_check.isChecked(),
                "freq_start_khz": float(self.freq_start_spin.value()),
                "freq_stop_khz": float(self.freq_stop_spin.value()),
            },
            "traces": {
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

    def _apply_hf_project_to_board(self, analyzer: dict, board: str) -> str | None:
        if not self._board_connected():
            return None
        if str(getattr(self.client, "board", "")) != board:
            return f"Project loaded; board is {board} (use Connect/Start to switch)"
        was_streaming = self._streaming
        try:
            if was_streaming:
                self.client.stop()
                self._streaming = False
            self.client.command(f"ADCMODE {analyzer['mode']}")
            self.client.command(f"CLOCK {analyzer['clock']}")
            self.client.command(f"RES {analyzer['res']}")
            self.client.command("FORMAT SPECTRUM")
            self.client.command(f"RATE {analyzer['rate']}")
            self.client.command(f"FFT {analyzer['fft_size']}")
            self.client.command(f"WINDOW {analyzer['window']}")
            self.client.command(f"AVG {analyzer['avg']}")
            self.client.command(f"FPS {analyzer['fps']}")
            try:
                self.client.hello()
            except Exception:
                pass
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
            self.profile_combo,
            self.fft_combo,
            self.window_combo,
            self.avg_spin,
            self.fps_spin,
            self.res_combo,
            self.amp_combo,
            self.log_check,
            self.legend_check,
            self.cursor_check,
            self.ch0_check,
            self.freq_start_spin,
            self.freq_stop_spin,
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
            profile_index = next(
                (
                    index
                    for index, profile in enumerate(HF_PROFILES)
                    if profile["id"] == analyzer["profile"]
                ),
                0,
            )
            self.profile_combo.setCurrentIndex(profile_index)
            self._sync_frequency_spin_limits()
            self._select_combo_data(self.fft_combo, analyzer["fft_size"])
            self._select_combo_data(self.window_combo, analyzer["window"])
            self.avg_spin.setValue(analyzer["avg"])
            self.fps_spin.setValue(analyzer["fps"])
            self._select_combo_data(self.res_combo, analyzer["res"])
            self.amp_combo.setCurrentText(display["amp_scale"])
            self.log_check.setChecked(display["log_frequency"])
            self.legend_check.setChecked(display["legend"])
            self.cursor_check.setChecked(display["cursor"])
            self.ch0_check.setChecked(display["ch0_live"])
            self.freq_start_spin.setValue(display["freq_start_khz"])
            self.freq_stop_spin.setValue(display["freq_stop_khz"])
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
        board_message = self._apply_hf_project_to_board(analyzer, connection["board"])
        return board_message or "Project loaded"

    def apply_config(self) -> None:
        cfg = self.selected_config()
        was_streaming = self._streaming
        try:
            if was_streaming:
                self.client.stop()
                self._streaming = False
            self.client.command(f"ADCMODE {cfg['mode']}")
            self.client.command(f"CLOCK {cfg['clock']}")
            self.client.command(f"RES {cfg['res']}")
            self.client.command("FORMAT SPECTRUM")
            self.client.command(f"RATE {cfg['rate']}")
            self.client.command(f"FFT {cfg['fft_size']}")
            self.client.command(f"WINDOW {cfg['window']}")
            self.client.command(f"AVG {cfg['avg']}")
            self.client.command(f"FPS {cfg['fps']}")
            try:
                self.client.hello()
            except Exception:
                pass
            if was_streaming:
                self.client.start()
                self._streaming = True
            self.status_label.setText(
                f"HF applied: mode={cfg['mode']} clk={cfg['clock']} res={cfg['res']} "
                f"rate={cfg['rate']} fft={cfg['fft_size']} window={cfg['window']} "
                f"avg={cfg['avg']} fps={cfg['fps']}"
            )
        except Exception as exc:
            self.status_label.setText(
                f"HF config error: {exc} (requires HF/trial firmware)"
            )

    def _on_profile_changed(self, *_args) -> None:
        self._sync_frequency_spin_limits()
        self._apply_frequency_range()
        if self._streaming:
            self.apply_config()

    def _nyquist_khz(self) -> float:
        return float(self.current_profile()["nyquist_khz"])

    # -- frame display -----------------------------------------------------

    def _frequency_axis(self, frame) -> np.ndarray:
        x = np.arange(frame.bins, dtype=np.float64) * (
            float(frame.sample_rate_hz) / float(frame.fft_size)
        )
        if self._log_axis:
            x = x[1:]
        return x

    def _ch0_display(self, frame) -> np.ndarray:
        y0, _y1 = self._frame_db_arrays(frame)
        if self._amp_db == "dBc":
            peak0 = float(np.max(y0[1:])) if len(y0) > 1 else float(np.max(y0))
            y0 = y0 - peak0
        if self._log_axis:
            y0 = y0[1:]
        return y0

    def _metrics(self, frame):
        x = self._frequency_axis(frame)
        y0 = self._ch0_display(frame)
        return x, y0, y0

    def ingest_frame(self, frame) -> None:
        self._last_frame = frame
        self._trace_accumulators[0].push(frame.mag_ch0)
        self._update_curves()
        self._push_waterfall(frame)
        self._update_peak(frame)

    def _update_curves(self, *_args) -> None:
        frame = self._last_frame
        if frame is None:
            self._update_reference_curves()
            return
        x = self._frequency_axis(frame)
        y0 = self._ch0_display(frame)
        self.curve0.setData(x, y0)
        self.curve0.setVisible(self.ch0_check.isChecked())
        self._update_trace_curves(x)
        self._update_markers(frame)
        if self.cursor_check.isChecked() and self._cursor_freq_hz is not None:
            self._update_cursor(self._cursor_freq_hz)
        self._update_reference_curves()

    def _push_waterfall(self, frame) -> None:
        super()._push_waterfall(frame)

    def _update_peak(self, frame) -> None:
        db0, _db1 = self._frame_db_arrays(frame)
        p0 = peak_thd_from_db(db0, frame.sample_rate_hz, frame.fft_size)
        self.peak_label.setText(
            f"Peak {self._channel_names['ch0']}: {format_frequency_hz(p0.freq_hz)}  "
            f"{p0.dbfs:+.2f} dBFS  THD {p0.thd_percent:.2f}%"
        )

    def _refresh_channel_display(self) -> None:
        names = self._channel_names
        self.ch0_check.setText(f"{names['ch0']} live")
        if hasattr(self, "ch0_display_btn"):
            self.ch0_display_btn.setText(names["ch0"])
            self.ref_display_btn.setText(names["ref0"])
        for key in self.MARKER_CHANNEL_KEYS:
            index = self.marker_channel_combo.findData(key)
            if index >= 0:
                self.marker_channel_combo.setItemText(index, names.get(key, key))
        self._set_legend_name(self.curve0, names["ch0"])
        self._set_legend_name(self.ref_curve0, names["ref0"])
        self._sync_toolbar_buttons()
        if self._last_frame is not None:
            self._update_peak(self._last_frame)
        if self._cursor_freq_hz is not None:
            self._update_cursor(self._cursor_freq_hz)
        self._update_markers(self._last_frame)

    def _on_log_axis(self, checked: bool) -> None:
        self._log_axis = checked
        self.plot.getPlotItem().setLogMode(x=checked, y=False)
        self._apply_frequency_range()
        self._update_curves()

    def _apply_frequency_range(self, *_args) -> None:
        fmin, fmax = self._frequency_range_hz()
        if self._log_axis:
            x0 = math.log10(max(fmin, 1.0))
            x1 = math.log10(max(fmax, max(fmin, 1.0) * 1.01))
        else:
            x0, x1 = fmin, fmax
        self.plot.setXRange(x0, x1, padding=0)
        self.waterfall_plot.setXRange(fmin, fmax, padding=0)

    def _selected_trace_channel(self) -> int:
        return 0

    def _marker_records(self, frame):
        return super()._marker_records(frame)

    def _update_cursor(self, freq_hz: float, view_x: float | None = None) -> None:
        self._cursor_freq_hz = freq_hz
        frame = self._last_frame
        if frame is None:
            self.cursor_label.setText("Cursor: --")
            return
        db0_full, _db1 = self._frame_db_arrays(frame)
        bin_index = int(round(freq_hz * frame.fft_size / max(frame.sample_rate_hz, 1)))
        bin_index = max(0, min(frame.bins - 1, bin_index))
        raw_db = float(db0_full[bin_index])
        freq = bin_index * frame.sample_rate_hz / frame.fft_size
        self.cursor_label.setText(
            f"Cursor: {format_frequency_hz(freq)}  "
            f"{self._channel_names['ch0']} {raw_db:+.2f} dBFS"
        )
        if not self.cursor_check.isChecked():
            self.cursor_vline.setVisible(False)
            self.cursor_hline.setVisible(False)
            return
        if self._amp_db == "dBc":
            arr = db0_full
            peak = float(np.max(arr[1:])) if len(arr) > 1 else float(np.max(arr))
            display_db = float(arr[bin_index] - peak)
        else:
            display_db = raw_db
        if view_x is None:
            view_x = math.log10(max(freq, 1.0)) if self._log_axis else freq
        self.cursor_vline.setPos(view_x)
        self.cursor_hline.setPos(display_db)
        self.cursor_vline.setVisible(True)
        self.cursor_hline.setVisible(True)

    # -- defaults / auto / export -----------------------------------------

    def _on_default(self) -> None:
        self.profile_combo.setCurrentIndex(0)
        self._select_combo_data(self.fft_combo, 1024)
        self._select_combo_data(self.window_combo, "hann")
        self.avg_spin.setValue(4)
        self.fps_spin.setValue(15)
        self._select_combo_data(self.res_combo, 12)
        self._channel_names = dict(self.DEFAULT_CHANNEL_NAMES)
        self.amp_combo.setCurrentText("dBFS")
        self.log_check.setChecked(False)
        self.legend_check.setChecked(False)
        self.cursor_check.setChecked(True)
        self._sync_frequency_spin_limits(full_span=True)
        self._apply_frequency_range()
        self.ch0_check.setChecked(True)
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
        self._apply_waterfall_settings(dict(project_io.WATERFALL_DEFAULTS))
        self._refresh_channel_display()
        self._cursor_freq_hz = None
        self.cursor_vline.setVisible(False)
        self.cursor_hline.setVisible(False)
        self.cursor_label.setText("Cursor: --")
        self.plot.setYRange(-120, 5, padding=0)
        error = None
        try:
            if self._streaming:
                self.apply_config()
            elif getattr(self.client, "device", None) is not None:
                self.apply_config()
        except Exception as exc:
            error = exc
        if error is not None:
            self.status_label.setText(f"HF default error: {error}")
        else:
            self.status_label.setText("HF defaults restored (5.4 MSPS, FFT 1024)")

    def _on_auto(self) -> None:
        frame = self._last_frame
        if frame is None:
            self.status_label.setText("No frame for Auto")
            return
        self._sync_frequency_spin_limits(full_span=True)
        self._apply_frequency_range()
        _x, y0 = self._metrics(frame)[0], self._metrics(frame)[1]
        if len(y0) == 0:
            return
        low = float(np.min(y0))
        high = float(np.max(y0))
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

    def build_export_csv(self, frame) -> str:
        profile = self.current_profile()
        lines = [
            f"# hf_profile={profile['id']}",
            f"# mode={profile['mode']}",
            f"# clock_mhz={profile['clock']}",
            f"# adc_resolution_bits={int(self.res_combo.currentData())}",
            f"# sample_rate_hz={frame.sample_rate_hz}",
            f"# fft_size={frame.fft_size}",
            f"# window={frame.window}",
            f"# avg={frame.avg}",
            f"# frame_seq={frame.frame_seq}",
            *self._compensation_metadata_lines(),
        ]
        records = self._marker_records(frame)
        from ..spectrum_traces import marker_delta

        ref_reading = records[0][2] if records else None
        for idx, (_bin, _ch, reading) in enumerate(records):
            delta = (
                marker_delta(ref_reading, reading)
                if idx > 0 and ref_reading is not None
                else None
            )
            line = (
                f"# marker M{idx + 1} ch=CH0 freq_hz={reading.freq_hz:.3f} "
                f"dbfs={reading.dbfs:.3f}"
            )
            if delta is not None:
                line += (
                    f" delta_freq_hz={delta.delta_freq_hz:.3f} "
                    f"delta_db={delta.delta_db:.3f}"
                )
            lines.append(line)
        lines.append("frequency_hz,ch0_dbfs,max_hold_dbfs,min_hold_dbfs,avg_dbfs")
        acc = self._trace_accumulators[0]
        has_traces = acc.frames > 0 and len(acc.max_hold) >= frame.bins
        correction = self._correction_for_frame(frame)
        db0_all, _db1 = self._frame_db_arrays(frame)
        bin_hz = float(frame.sample_rate_hz) / float(frame.fft_size)
        for k in range(frame.bins):
            db0 = float(db0_all[k])
            if has_traces:
                offset = float(correction[k]) if correction is not None and k < len(correction) else 0.0
                trace_fields = (
                    f",{acc.max_hold[k] + offset:.4f},"
                    f"{acc.min_hold[k] + offset:.4f},{acc.avg[k] + offset:.4f}"
                )
            else:
                trace_fields = ",,,"
            lines.append(f"{k * bin_hz:.6f},{db0:.4f}{trace_fields}")
        return "\n".join(lines) + "\n"

    def _on_about(self) -> None:
        QMessageBox.about(
            self,
            "About STM32-Spectrum HF",
            f"STM32-Spectrum HF (single channel) host {__version__}\n\n"
            "Single-channel high-frequency GUI for the HF firmware variant\n"
            "Profiles: 5.4 MSPS max (2.7 MHz span), 3.6/4.8 fallbacks, 7.2 experimental\n"
            f"Board: {self.client.board}:{self._control_port}\n"
            "Firmware: NUCLEO-F746ZG STM32_Spectrum HF",
        )

    def _refresh_status(self) -> None:
        if self._closed or time.monotonic() < self._status_override_until:
            return
        try:
            stats = self.client.snapshot()
            profile = self.current_profile()
            text = (
                f"packets={stats.packets} frames={stats.frames} invalid={stats.invalid} "
                f"lost={stats.lost} dropped_frames={stats.dropped_frames} "
                f"rate={stats.sample_rate_hz} fft={stats.fft_size} bins={stats.bins} "
                f"window={stats.window} avg={stats.avg} fps={stats.fps:.1f} "
                f"profile={profile['id']} "
                f"{'connected' if stats.connected else 'waiting'}"
            )
            self.status_label.setText(text)
        except Exception:
            pass


__all__ = ["HF_PROFILES", "SpectrumHFWindow"]

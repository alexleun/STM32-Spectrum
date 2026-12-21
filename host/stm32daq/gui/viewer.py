"""Capture viewer: open a logged session folder or data file and analyze it.

Opens both CSV and .daq session folders (or a direct data.daq/data.csv path)
using the adjacent meta.json and events.log. The .daq path uses a record index
so large logs can be viewed one time window at a time instead of loading the
whole file into memory. The window shows up to 10 s by default with navigation
controls, channel checkboxes, event markers and a wall-clock datetime axis.
"""
from __future__ import annotations

import argparse
import bisect
import csv
import json
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QAction, QColor, QKeySequence
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QDoubleSpinBox,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from .. import __version__, units
from ..units import ChannelFormat
from ..daqfile import (
    DAQ_FILENAME,
    BlockRef,
    DaqFileError,
    DaqIndex,
    iter_block_payloads,
    scan_daq,
)
from .trend import (
    COLORS,
    PLOT_BG,
    PLOT_FG,
    PLOT_GRID,
    WallClockAxis,
    format_wall_timestamp,
    peak_downsample,
)


class CaptureError(RuntimeError):
    """Raised when a capture folder/file cannot be opened or parsed."""


def _parse_started(meta: dict) -> float | None:
    value = meta.get("started_at")
    if not value:
        return None
    try:
        text = str(value)
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        return datetime.fromisoformat(text).timestamp()
    except ValueError:
        return None


def _read_events(folder: Path) -> list[tuple[float, str]]:
    path = folder / "events.log"
    events: list[tuple[float, str]] = []
    if not path.exists():
        return events
    try:
        with open(path, encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                parts = line.split(" ", 1)
                try:
                    when = float(parts[0])
                except ValueError:
                    continue
                text = parts[1] if len(parts) > 1 else ""
                events.append((when, text))
    except OSError:
        return []
    return events


@dataclass
class CaptureDocument:
    folder: Path
    data_path: Path
    meta: dict
    format: str
    names: tuple[str, ...]
    channels_meta: dict[str, dict]
    events: list[tuple[float, str]]
    start_epoch: float | None
    rate_hz: int
    duration_s: float
    frame_count: int
    display_names: tuple[str, ...] = ()
    formats: tuple[ChannelFormat, ...] = ()
    _daq_index: DaqIndex | None = None
    _csv_times: np.ndarray | None = None
    _csv_values: np.ndarray | None = None
    _csv_dio: np.ndarray | None = None

    @property
    def board(self) -> str:
        return str(self.meta.get("board", {}).get("address", "?"))

    def load_range(
        self, start_s: float, end_s: float
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray | None]:
        """Return (times_s, values[frame, channel], dio[frame] | None)."""
        start = float(start_s)
        end = float(end_s)
        if end < start:
            start, end = end, start
        if self.format == "daq":
            assert self._daq_index is not None
            return self._load_daq_range(self._daq_index, start, end)
        assert self._csv_times is not None and self._csv_values is not None
        mask = (self._csv_times >= start) & (self._csv_times <= end)
        times = self._csv_times[mask]
        values = self._csv_values[mask]
        dio = self._csv_dio[mask] if self._csv_dio is not None else None
        return times, values, dio

    def _load_daq_range(
        self, index: DaqIndex, start_s: float, end_s: float
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray | None]:
        refs = index.blocks
        if not refs:
            return (
                np.empty(0, dtype=np.float64),
                np.empty((0, len(self.names)), dtype=np.uint16),
                None,
            )
        starts = [ref.time_s for ref in refs]
        first = max(0, bisect.bisect_left(starts, start_s) - 1)
        selected: list[BlockRef] = []
        for ref in refs[first:]:
            if ref.time_s > end_s:
                break
            if ref.end_time_s < start_s:
                continue
            selected.append(ref)
        time_chunks: list[np.ndarray] = []
        value_chunks: list[np.ndarray] = []
        dio_chunks: list[np.ndarray] = []
        have_dio = any(ref.has_dio for ref in selected)
        expected_channels = len(self.names)
        for ref, payload in iter_block_payloads(self.data_path, selected):
            if ref.logged_channels != expected_channels:
                raise CaptureError(
                    f".daq channel count {ref.logged_channels} does not match "
                    f"metadata ({expected_channels})"
                )
            words = ref.logged_channels + (1 if ref.has_dio else 0)
            byte_count = ref.frame_count * words * 2
            if len(payload) < byte_count:
                raise CaptureError("short .daq block payload")
            array = np.frombuffer(payload, dtype="<u2", count=ref.frame_count * words)
            array = array.reshape(ref.frame_count, words)
            times = ref.time_s + np.arange(ref.frame_count, dtype=np.float64) / float(
                ref.sample_rate_hz
            )
            mask = (times >= start_s) & (times <= end_s)
            if not np.any(mask):
                continue
            time_chunks.append(times[mask])
            value_chunks.append(array[mask, : ref.logged_channels])
            if have_dio:
                if ref.has_dio:
                    dio_chunks.append(array[mask, ref.logged_channels])
                else:
                    dio_chunks.append(
                        np.zeros(int(np.count_nonzero(mask)), dtype=np.uint16)
                    )
        if not time_chunks:
            return (
                np.empty(0, dtype=np.float64),
                np.empty((0, len(self.names)), dtype=np.uint16),
                None,
            )
        return (
            np.concatenate(time_chunks),
            np.concatenate(value_chunks),
            np.concatenate(dio_chunks) if have_dio else None,
        )


def _channel_meta(meta: dict) -> tuple[tuple[str, ...], dict[str, dict]]:
    channels = list(meta.get("channels", []))
    by_name: dict[str, dict] = {}
    names: list[str] = []
    for channel in channels:
        name = str(channel.get("name", ""))
        if not name:
            continue
        by_name[name] = channel
        if channel.get("logged", True):
            names.append(name)
    if not names:
        names = list(by_name)
    return tuple(names), by_name


def _format_for_channel(channel: dict) -> ChannelFormat:
    data = channel.get("format")
    if isinstance(data, dict):
        parsed = units.format_from_dict(data)
        if parsed is not None:
            return parsed
    nested = channel.get("display")
    if isinstance(nested, dict):
        parsed = units.format_from_dict(nested)
        if parsed is not None:
            return parsed
    try:
        scale_uv = int(channel.get("scale_uv", 0) or 0)
    except (TypeError, ValueError):
        scale_uv = 0
    return units.default_format(scale_uv, str(channel.get("unit", "") or ""))


def _finish_document(document: CaptureDocument) -> CaptureDocument:
    names: list[str] = []
    formats: list[ChannelFormat] = []
    for name in document.names:
        channel = document.channels_meta.get(name, {})
        names.append(str(channel.get("display_name") or channel.get("name") or name))
        formats.append(_format_for_channel(channel))
    document.display_names = tuple(names)
    document.formats = tuple(formats)
    return document


def _load_csv_document(
    data_path: Path,
    meta: dict,
    names: tuple[str, ...],
) -> CaptureDocument:
    times: list[float] = []
    values: list[list[int]] = []
    dio_values: list[int | None] = []
    with open(data_path, encoding="utf-8", newline="") as handle:
        reader = csv.reader(handle)
        try:
            header = next(reader)
        except StopIteration as exc:
            raise CaptureError("CSV capture is empty") from exc
        if not header or "time_s" not in header:
            raise CaptureError("CSV capture has no time_s column")
        col = {name: index for index, name in enumerate(header)}
        for name in names:
            if name not in col:
                raise CaptureError(f"CSV capture has no column for channel {name!r}")
        channel_cols = [col[name] for name in names]
        dio_col = col.get("DIO")
        for row in reader:
            if not row or len(row) <= max(channel_cols or [0], default=0):
                continue
            try:
                when = float(row[0])
                frame_values = [int(row[index]) for index in channel_cols]
            except (ValueError, IndexError):
                continue
            times.append(when)
            values.append(frame_values)
            if dio_col is not None and dio_col < len(row) and row[dio_col]:
                try:
                    dio_values.append(int(row[dio_col], 16))
                except ValueError:
                    dio_values.append(None)
            else:
                dio_values.append(None)
    times_array = np.asarray(times, dtype=np.float64)
    values_array = np.asarray(values, dtype=np.uint16).reshape(len(values), len(names))
    dio_array = None
    if dio_col is not None and any(value is not None for value in dio_values):
        dio_array = np.asarray([value or 0 for value in dio_values], dtype=np.uint16)
    rate_hz = int(meta.get("board", {}).get("rate_hz") or 10000)
    duration = float(times_array[-1]) if times_array.size else 0.0
    return _finish_document(
        CaptureDocument(
            folder=data_path.parent,
            data_path=data_path,
            meta=meta,
            format="csv",
            names=names,
            channels_meta=_channel_meta(meta)[1],
            events=_read_events(data_path.parent),
            start_epoch=_parse_started(meta),
            rate_hz=rate_hz,
            duration_s=duration,
            frame_count=int(times_array.size),
            _csv_times=times_array,
            _csv_values=values_array,
            _csv_dio=dio_array,
        )
    )


def open_capture(path: str | Path) -> CaptureDocument:
    """Resolve and load metadata/index for a capture folder or data file."""
    raw = Path(path).expanduser()
    if raw.is_dir():
        folder = raw
        data_path = None
        for name in (DAQ_FILENAME, "data.csv"):
            candidate = folder / name
            if candidate.exists():
                data_path = candidate
                break
        if data_path is None:
            raise CaptureError(f"no data.daq or data.csv in {folder}")
    elif raw.is_file():
        data_path = raw
        folder = raw.parent
    else:
        raise CaptureError(f"capture path not found: {raw}")

    meta_path = folder / "meta.json"
    if not meta_path.exists():
        raise CaptureError(f"meta.json not found next to {data_path}")
    try:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise CaptureError(f"cannot read meta.json: {exc}") from exc

    suffix = data_path.suffix.lower()
    if suffix == ".daq":
        try:
            index = scan_daq(data_path)
        except (DaqFileError, OSError) as exc:
            raise CaptureError(str(exc)) from exc
        names, by_name = _channel_meta(meta)
        daq_meta = meta.get("daq", {}) if isinstance(meta.get("daq"), dict) else {}
        daq_names = tuple(str(name) for name in daq_meta.get("channels", []))
        block_channels = index.blocks[0].logged_channels if index.blocks else len(daq_names)
        if daq_names and len(daq_names) == block_channels:
            names = daq_names
        if not names and index.blocks:
            raise CaptureError("metadata does not list the logged .daq channels")
        rate_hz = int(
            meta.get("board", {}).get("rate_hz")
            or (index.blocks[0].sample_rate_hz if index.blocks else 0)
            or 0
        )
        events = _read_events(folder)
        if not events:
            events = list(index.events)
        return _finish_document(
            CaptureDocument(
                folder=folder,
                data_path=data_path,
                meta=meta,
                format="daq",
                names=names,
                channels_meta=by_name,
                events=events,
                start_epoch=_parse_started(meta),
                rate_hz=rate_hz,
                duration_s=index.duration_s,
                frame_count=sum(ref.frame_count for ref in index.blocks),
                _daq_index=index,
            )
        )
    if suffix == ".csv":
        names, by_name = _channel_meta(meta)
        document = _load_csv_document(data_path, meta, names)
        document.channels_meta = by_name
        return document
    raise CaptureError(f"unsupported capture file: {data_path}")


def _format_duration(seconds: float) -> str:
    seconds = max(0.0, float(seconds))
    if seconds >= 60.0:
        minutes, remainder = divmod(seconds, 60.0)
        return f"{int(minutes)}m {remainder:05.2f}s"
    return f"{seconds:.3f}s"


class ViewerWindow(QMainWindow):
    def __init__(self, path: str | Path | None = None, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("STM32-DAQ Viewer")
        self.resize(1280, 800)
        self.document: CaptureDocument | None = None
        self.times = np.empty(0, dtype=np.float64)
        self.values = np.empty((0, 0), dtype=np.uint16)
        self._curves: list[pg.PlotDataItem] = []
        self._event_lines: list[pg.InfiniteLine] = []
        self._building = False
        self._legend = None
        self._show_legend = False
        self._raw_mode = False
        self._build_ui()
        if path is not None:
            self.open_path(path)

    # -- construction ------------------------------------------------------

    def _build_ui(self) -> None:
        file_menu = self.menuBar().addMenu("&File")
        self.act_open_folder = QAction("Open capture folder...", self)
        self.act_open_folder.triggered.connect(self._choose_folder)
        file_menu.addAction(self.act_open_folder)
        self.act_open_file = QAction("Open capture file...", self)
        self.act_open_file.setShortcut(QKeySequence("Ctrl+O"))
        self.act_open_file.triggered.connect(self._choose_file)
        file_menu.addAction(self.act_open_file)
        file_menu.addSeparator()
        self.act_exit = QAction("E&xit", self)
        self.act_exit.setShortcut(QKeySequence("Ctrl+Q"))
        self.act_exit.triggered.connect(self.close)
        file_menu.addAction(self.act_exit)

        view_menu = self.menuBar().addMenu("&View")
        self.act_legend = QAction("Show legend", self)
        self.act_legend.setCheckable(True)
        self.act_legend.setChecked(self._show_legend)
        self.act_legend.toggled.connect(self._set_legend_visible)
        view_menu.addAction(self.act_legend)

        help_menu = self.menuBar().addMenu("&Help")
        self.act_about = QAction("&About STM32-DAQ Viewer", self)
        self.act_about.triggered.connect(self._show_about)
        help_menu.addAction(self.act_about)

        self.channel_table = QTableWidget(0, 5, self)
        self.channel_table.setHorizontalHeaderLabels(
            ["View", "", "Channel", "Unit", "Cursor"]
        )
        self.channel_table.verticalHeader().setVisible(False)
        self.channel_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.channel_table.setSelectionMode(QTableWidget.NoSelection)
        self.channel_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Fixed)
        self.channel_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Fixed)
        self.channel_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.channel_table.horizontalHeader().setSectionResizeMode(
            3, QHeaderView.ResizeToContents
        )
        self.channel_table.horizontalHeader().setSectionResizeMode(4, QHeaderView.Fixed)
        self.channel_table.setColumnWidth(0, 44)
        self.channel_table.setColumnWidth(1, 12)
        self.channel_table.setColumnWidth(4, 80)
        self.channel_table.itemChanged.connect(self._on_channel_changed)

        self.summary_label = QLabel(
            "No capture loaded. Use File > Open capture folder... or pass a path to daq view."
        )
        self.summary_label.setWordWrap(True)
        self.summary_label.setStyleSheet("color: #333; padding: 4px;")

        events_label = QLabel("Events")
        events_label.setStyleSheet("font-weight: bold; padding: 4px 4px 0 4px;")
        self.event_list = QListWidget()
        self.event_list.itemClicked.connect(self._event_clicked)

        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(4, 4, 4, 4)
        left_layout.setSpacing(4)
        left_layout.addWidget(self.summary_label)
        left_layout.addWidget(self.channel_table, 2)
        left_layout.addWidget(events_label)
        left_layout.addWidget(self.event_list, 1)
        left.setMinimumWidth(310)
        left.setMaximumWidth(420)

        self.plot = pg.PlotWidget(
            axisItems={"bottom": WallClockAxis(orientation="bottom")}
        )
        self._bottom_axis = self.plot.getAxis("bottom")
        self.plot.getViewBox().enableAutoRange(axis="x", enable=False)
        self.plot.getViewBox().enableAutoRange(axis="y", enable=True)
        self._apply_plot_theme()
        self._reset_plot()
        self.plot.scene().sigMouseMoved.connect(self._on_mouse_moved)

        self.start_spin = QDoubleSpinBox()
        self.start_spin.setRange(0.0, 1e9)
        self.start_spin.setDecimals(3)
        self.start_spin.setSingleStep(0.1)
        self.start_spin.setSuffix(" s")
        self.window_spin = QDoubleSpinBox()
        self.window_spin.setRange(0.001, 1e9)
        self.window_spin.setDecimals(3)
        self.window_spin.setSingleStep(0.1)
        self.window_spin.setSuffix(" s")
        self.window_spin.setValue(10.0)
        self.load_button = QPushButton("Load")
        self.load_button.clicked.connect(self._load_from_controls)
        self.prev_button = QPushButton("Prev")
        self.prev_button.clicked.connect(lambda: self._step_window(-1))
        self.next_button = QPushButton("Next")
        self.next_button.clicked.connect(lambda: self._step_window(1))
        self.fit_button = QPushButton("Fit")
        self.fit_button.clicked.connect(self._fit_all)
        self.legend_check = QCheckBox("Legend")
        self.legend_check.setChecked(False)
        self.legend_check.toggled.connect(self._set_legend_visible)
        self.raw_check = QCheckBox("Raw counts")
        self.raw_check.setChecked(False)
        self.raw_check.setToolTip(
            "Plot and show raw ADC counts instead of the saved channel calculation"
        )
        self.raw_check.toggled.connect(self._set_raw_mode)

        controls = QHBoxLayout()
        controls.setContentsMargins(4, 2, 4, 2)
        controls.addWidget(QLabel("Start"))
        controls.addWidget(self.start_spin)
        controls.addWidget(QLabel("Window"))
        controls.addWidget(self.window_spin)
        controls.addWidget(self.load_button)
        controls.addWidget(self.prev_button)
        controls.addWidget(self.next_button)
        controls.addWidget(self.fit_button)
        controls.addStretch(1)
        controls.addWidget(self.raw_check)
        controls.addWidget(self.legend_check)

        self.cursor_label = QLabel("cursor: -")
        self.cursor_label.setStyleSheet("padding: 2px 4px;")

        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(4, 4, 4, 4)
        right_layout.setSpacing(2)
        right_layout.addWidget(self.plot, 1)
        right_layout.addLayout(controls)
        right_layout.addWidget(self.cursor_label)

        splitter = QSplitter(Qt.Horizontal)
        splitter.addWidget(left)
        splitter.addWidget(right)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([330, 950])
        self.setCentralWidget(splitter)
        self._set_controls_enabled(False)
        self.statusBar().showMessage("Open a capture folder or data.daq/data.csv file")

    def _visible_units(self) -> set[str]:
        result: set[str] = set()
        if self.document is None:
            return result
        rows = min(self.channel_table.rowCount(), len(self.document.formats))
        for row in range(rows):
            item = self.channel_table.item(row, 0)
            if item is not None and item.checkState() == Qt.Checked:
                result.add(self.document.formats[row].unit or "raw")
        return result

    def _update_y_label(self) -> None:
        if self._raw_mode or self.document is None:
            self.plot.setLabel("left", "counts", color=PLOT_FG)
            return
        units_set = self._visible_units()
        if len(units_set) == 1:
            unit = next(iter(units_set))
            label = f"value ({unit})" if unit else "value"
        elif units_set:
            label = "value (mixed units)"
        else:
            label = "value"
        self.plot.setLabel("left", label, color=PLOT_FG)

    def _apply_plot_theme(self) -> None:
        self.plot.setBackground(PLOT_BG)
        self.plot.showGrid(x=True, y=True, alpha=0.18)
        self._update_y_label()
        self._update_time_label()
        for axis_name in ("left", "bottom"):
            axis = self.plot.getAxis(axis_name)
            axis.setPen(pg.mkPen(PLOT_GRID))
            axis.setTextPen(pg.mkPen(PLOT_FG))

    def _update_time_label(self) -> None:
        if self._bottom_axis.wall_anchor is None:
            self.plot.setLabel("bottom", "time", units="s", color=PLOT_FG)
        else:
            self.plot.setLabel("bottom", "Local time", units=None, color=PLOT_FG)

    def _reset_plot(self) -> None:
        self.plot.clear()
        self._curves = []
        self._event_lines = []
        self._apply_plot_theme()
        self._add_legend()
        self._crosshair = pg.InfiniteLine(
            angle=90, movable=False, pen=pg.mkPen("#9aa4ad", width=1)
        )
        self.plot.addItem(self._crosshair, ignoreBounds=True)

    def _add_legend(self) -> None:
        legend = self.plot.addLegend(
            offset=(8, 8), horSpacing=4, verSpacing=0, labelTextSize="8pt"
        )
        if hasattr(legend, "clear"):
            try:
                legend.clear()
            except Exception:
                pass
        if hasattr(legend, "setLabelTextColor"):
            legend.setLabelTextColor(PLOT_FG)
        legend.setBrush(pg.mkBrush(15, 20, 26, 210))
        legend.setPen(pg.mkPen(PLOT_GRID))
        legend.setVisible(self._show_legend)
        self._legend = legend

    def _set_legend_visible(self, visible: bool) -> None:
        self._show_legend = bool(visible)
        if self._legend is not None:
            self._legend.setVisible(self._show_legend)
        if self.act_legend.isChecked() != self._show_legend:
            self.act_legend.blockSignals(True)
            self.act_legend.setChecked(self._show_legend)
            self.act_legend.blockSignals(False)
        if self.legend_check.isChecked() != self._show_legend:
            self.legend_check.blockSignals(True)
            self.legend_check.setChecked(self._show_legend)
            self.legend_check.blockSignals(False)

    def _set_controls_enabled(self, enabled: bool) -> None:
        for widget in (
            self.start_spin,
            self.window_spin,
            self.load_button,
            self.prev_button,
            self.next_button,
            self.fit_button,
        ):
            widget.setEnabled(enabled)

    # -- opening captures --------------------------------------------------

    def _choose_folder(self) -> None:
        chosen = QFileDialog.getExistingDirectory(
            self, "Open capture folder", str(Path.home())
        )
        if chosen:
            self.open_path(chosen)

    def _choose_file(self) -> None:
        chosen, _ = QFileDialog.getOpenFileName(
            self,
            "Open capture file",
            str(Path.home()),
            "STM32-DAQ captures (*.daq *.csv);;All files (*)",
        )
        if chosen:
            self.open_path(chosen)

    def open_path(self, path: str | Path) -> bool:
        try:
            document = open_capture(path)
        except (CaptureError, OSError, ValueError) as exc:
            self.statusBar().showMessage(f"ERR open: {exc}")
            if self.isVisible():
                QMessageBox.critical(self, "STM32-DAQ Viewer", str(exc))
            return False
        self.document = document
        self.setWindowTitle(f"STM32-DAQ Viewer - {document.folder}")
        self._bottom_axis.set_wall_anchor(document.start_epoch)
        self._update_time_label()
        self._reset_plot()
        self._populate_channels(document)
        self._populate_events(document)
        self._update_summary(document)
        self._set_controls_enabled(True)
        max_s = max(0.0, document.duration_s)
        self.start_spin.setRange(0.0, max_s)
        self.window_spin.setRange(0.001, max(0.001, max_s))
        self.start_spin.setValue(0.0)
        window = max(0.001, min(10.0, max_s)) if max_s > 0 else 0.001
        self.window_spin.setValue(window)
        self._load_range(0.0, window)
        self.statusBar().showMessage(
            f"Loaded {document.format.upper()} capture: {document.folder} "
            f"({document.frame_count} frames, {_format_duration(document.duration_s)})"
        )
        return True

    def _unit_text(self, row: int) -> str:
        if self._raw_mode or self.document is None:
            return "counts"
        if 0 <= row < len(self.document.formats):
            return self.document.formats[row].unit or "raw"
        return ""

    def _value_text(self, row: int, raw: int) -> str:
        if self._raw_mode or self.document is None:
            return str(int(raw))
        if 0 <= row < len(self.document.formats):
            return self.document.formats[row].text(int(raw))
        return str(int(raw))

    def _populate_channels(self, document: CaptureDocument) -> None:
        self.channel_table.setRowCount(0)
        self._building = True
        try:
            self.channel_table.setRowCount(len(document.names))
            for row, name in enumerate(document.names):
                display_name = (
                    document.display_names[row]
                    if row < len(document.display_names)
                    else name
                )
                check = QTableWidgetItem()
                check.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled)
                check.setCheckState(Qt.Checked)
                check.setData(Qt.UserRole, row)
                self.channel_table.setItem(row, 0, check)

                swatch = QTableWidgetItem("")
                swatch.setBackground(QColor(COLORS[row % len(COLORS)]))
                self.channel_table.setItem(row, 1, swatch)

                label = QTableWidgetItem(display_name)
                if display_name != name:
                    label.setToolTip(f"Canonical channel: {name}")
                self.channel_table.setItem(row, 2, label)
                unit = QTableWidgetItem(self._unit_text(row))
                self.channel_table.setItem(row, 3, unit)
                value = QTableWidgetItem("-")
                value.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                self.channel_table.setItem(row, 4, value)

                curve = self.plot.plot(
                    [],
                    [],
                    name=display_name,
                    pen=pg.mkPen(COLORS[row % len(COLORS)], width=1.5),
                )
                curve.setDownsampling(auto=True, method="peak")
                curve.setClipToView(True)
                self._curves.append(curve)
        finally:
            self._building = False

    def _populate_events(self, document: CaptureDocument) -> None:
        self.event_list.clear()
        for time_s, text in document.events:
            if document.start_epoch is not None:
                stamp = format_wall_timestamp(document.start_epoch + time_s)
            else:
                stamp = f"t={time_s:.3f}s"
            item = QListWidgetItem(f"{stamp}  {text}")
            item.setData(Qt.UserRole, time_s)
            self.event_list.addItem(item)

    def _update_summary(self, document: CaptureDocument) -> None:
        size = document.data_path.stat().st_size if document.data_path.exists() else 0
        run = (
            document.meta.get("run", {})
            if isinstance(document.meta.get("run"), dict)
            else {}
        )
        meta = document.meta
        lines = [
            f"File: {document.data_path}",
            f"Format: {document.format.upper()}  ({size / 1024 / 1024:.2f} MB)",
            f"Board: {document.board}",
            f"Status: {meta.get('status', '?')}  Rate: {document.rate_hz} Hz",
            f"Duration: {_format_duration(document.duration_s)}  Frames: {document.frame_count}",
            f"Channels: {len(document.names)}  Events: {len(document.events)}",
        ]
        if run.get("name") or run.get("operator") or run.get("note"):
            lines.insert(
                3,
                f"Run: {run.get('name', '')} / {run.get('operator', '')} / {run.get('note', '')}",
            )
        if meta.get("trigger"):
            trigger = meta["trigger"]
            if isinstance(trigger, dict):
                lines.append(
                    f"Trigger: {trigger.get('source', '?')} {trigger.get('edge', '?')} "
                    f"time={trigger.get('time_s', '?')}s state={trigger.get('state', '?')}"
                )
        self.summary_label.setText("\n".join(lines))

    # -- channel / event interaction --------------------------------------

    def _on_channel_changed(self, item: QTableWidgetItem) -> None:
        if self._building or item.column() != 0:
            return
        row = item.row()
        if not 0 <= row < len(self._curves):
            return
        visible = item.checkState() == Qt.Checked
        curve = self._curves[row]
        if not visible:
            curve.setData([], [])
        elif self.times.size:
            self._draw_channel(row)
        if self._legend is not None:
            label = self._legend.getLabel(curve)
            if label is not None:
                label.setVisible(visible)
        self._update_y_label()

    def _draw_channel(self, row: int) -> None:
        if self.times.size == 0 or row >= self.values.shape[1]:
            return
        target = max(600, min(1400, int(self.plot.width()) or 800))
        raw = self.values[:, row].astype(np.float64)
        if self._raw_mode or self.document is None:
            converted = raw
        elif row < len(self.document.formats):
            fmt = self.document.formats[row]
            converted = raw * fmt.scale + fmt.offset
        else:
            converted = raw
        x, y = peak_downsample(
            self.times,
            converted.astype(np.float32)[None, :],
            target,
        )
        self._curves[row].setData(x[0], y[0])

    def _set_raw_mode(self, raw_mode: bool) -> None:
        self._raw_mode = bool(raw_mode)
        if self.document is None:
            self._update_y_label()
            return
        rows = self.channel_table.rowCount()
        for row in range(rows):
            unit_item = self.channel_table.item(row, 3)
            if unit_item is not None:
                unit_item.setText(self._unit_text(row))
            value_item = self.channel_table.item(row, 4)
            if value_item is not None:
                value_item.setText("-")
        self._update_y_label()
        for row, curve in enumerate(self._curves):
            visible_item = self.channel_table.item(row, 0)
            visible = (
                visible_item is not None
                and visible_item.checkState() == Qt.Checked
            )
            if visible and self.times.size:
                self._draw_channel(row)
            elif not visible:
                curve.setData([], [])

    def _event_clicked(self, item: QListWidgetItem) -> None:
        if self.document is None:
            return
        when = item.data(Qt.UserRole)
        try:
            when = float(when)
        except (TypeError, ValueError):
            return
        window = self.window_spin.value()
        start = max(
            0.0,
            min(max(0.0, self.document.duration_s - window), when - window / 2.0),
        )
        self.start_spin.setValue(start)
        self._load_range(start, start + window)

    # -- range navigation --------------------------------------------------

    def _load_from_controls(self) -> None:
        if self.document is None:
            return
        start = self.start_spin.value()
        window = self.window_spin.value()
        self._load_range(start, start + window)

    def _step_window(self, direction: int) -> None:
        if self.document is None:
            return
        window = self.window_spin.value()
        maximum = max(0.0, self.document.duration_s - window)
        start = max(0.0, min(maximum, self.start_spin.value() + direction * window))
        self.start_spin.setValue(start)
        self._load_range(start, start + window)

    def _fit_all(self) -> None:
        if self.document is None:
            return
        duration = max(0.001, self.document.duration_s)
        self.start_spin.setValue(0.0)
        self.window_spin.setValue(duration)
        self._load_range(0.0, duration)

    def _load_range(self, start_s: float, end_s: float) -> None:
        if self.document is None:
            return
        try:
            times, values, _dio = self.document.load_range(start_s, end_s)
        except (CaptureError, OSError, DaqFileError) as exc:
            self.statusBar().showMessage(f"ERR load range: {exc}")
            return
        self.times = times
        self.values = values
        for line in self._event_lines:
            self.plot.removeItem(line)
        self._event_lines = []
        self._crosshair.setVisible(False)
        self.cursor_label.setText("cursor: -")
        self._building = True
        try:
            for row in range(self.channel_table.rowCount()):
                item = self.channel_table.item(row, 4)
                if item is not None:
                    item.setText("-")
        finally:
            self._building = False
        if times.size:
            for time_s, _text in self.document.events:
                if start_s <= time_s <= end_s:
                    line = pg.InfiniteLine(
                        pos=time_s,
                        angle=90,
                        movable=False,
                        pen=pg.mkPen("#ff922b", width=1, style=Qt.DashLine),
                    )
                    self.plot.addItem(line, ignoreBounds=True)
                    self._event_lines.append(line)
        for row, curve in enumerate(self._curves):
            visible_item = self.channel_table.item(row, 0)
            visible = (
                visible_item is not None
                and visible_item.checkState() == Qt.Checked
            )
            if times.size and visible:
                self._draw_channel(row)
            else:
                curve.setData([], [])
        self._update_y_label()
        if end_s > start_s:
            self.plot.setXRange(start_s, end_s, padding=0)
        elif times.size:
            self.plot.setXRange(float(times[0]), float(times[-1]) + 1e-6, padding=0)

    # -- cursor ------------------------------------------------------------

    def _on_mouse_moved(self, position) -> None:
        if self.document is None or self.times.size == 0:
            return
        view = self.plot.getViewBox()
        if not view.sceneBoundingRect().contains(position):
            return
        point = view.mapSceneToView(position)
        index = int(np.searchsorted(self.times, point.x()))
        index = max(0, min(index, len(self.times) - 1))
        sample_time = float(self.times[index])
        self._crosshair.setPos(sample_time)
        self._crosshair.setVisible(True)
        if self.document.start_epoch is not None:
            stamp = format_wall_timestamp(self.document.start_epoch + sample_time)
        else:
            stamp = f"{sample_time:.3f} s"
        self.cursor_label.setText(f"cursor: {stamp}  (t={sample_time:.3f}s)")
        for row in range(min(self.channel_table.rowCount(), self.values.shape[1])):
            item = self.channel_table.item(row, 4)
            if item is not None:
                item.setText(self._value_text(row, int(self.values[index, row])))

    def _show_about(self) -> None:
        QMessageBox.about(
            self,
            "About STM32-DAQ Viewer",
            f"STM32-DAQ Viewer {__version__}\n\n"
            "Offline waveform viewer for CSV and .daq capture sessions.\n"
            "Protocol v6 - Host GUI: PySide6 + pyqtgraph\n"
            "License: MIT",
        )


def run(path: str | Path | None = None, *, smoke_seconds: float = 0.0) -> int:
    application = QApplication.instance() or QApplication([sys.argv[0]])
    application.setApplicationName("STM32-DAQ Viewer")
    window = ViewerWindow(path)
    window.show()
    if smoke_seconds > 0:
        QTimer.singleShot(int(smoke_seconds * 1000), window.close)
    try:
        return int(application.exec())
    finally:
        if window.isVisible():
            window.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="STM32-DAQ capture viewer")
    parser.add_argument(
        "path", nargs="?", default=None, help="capture folder or data.daq/data.csv"
    )
    parser.add_argument("--smoke", type=float, default=0.0, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    return run(args.path, smoke_seconds=args.smoke)


if __name__ == "__main__":
    raise SystemExit(main())

"""Waterfall history, persistence and colour-map helpers (stdlib only).

The waterfall keeps a bounded, time-stamped history of magnitude-code rows.
When a long history duration would exceed the row cap, older rows are
adaptively decimated while timestamps are preserved, keeping memory and GUI
updates bounded for long site-logging sessions.
"""
from __future__ import annotations

import base64
import gzip
import json
import math
import sys
import zlib
from array import array
from collections import deque
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .spectrum_project import GUI_KINDS, SpectrumFileError

WATERFALL_SCHEMA = "stm32-spectrum-waterfall"
WATERFALL_VERSION = 1
DEFAULT_HISTORY_SECONDS = 60.0
MIN_HISTORY_SECONDS = 1.0
MAX_HISTORY_SECONDS = 86400.0
DEFAULT_MAX_ROWS = 512
DEFAULT_COLORMAP = "turbo"
COLORMAP_NAMES = ("turbo", "viridis", "plasma", "inferno", "jet", "grayscale")

_COLORMAP_STOPS: dict[str, tuple[tuple[float, tuple[int, int, int]], ...]] = {
    "turbo": (
        (0.00, (48, 18, 59)),
        (0.14, (62, 110, 239)),
        (0.28, (35, 199, 217)),
        (0.42, (68, 239, 131)),
        (0.57, (165, 235, 45)),
        (0.71, (245, 189, 33)),
        (0.85, (246, 105, 30)),
        (1.00, (180, 20, 20)),
    ),
    "viridis": (
        (0.00, (68, 1, 84)),
        (0.25, (59, 82, 139)),
        (0.50, (33, 145, 140)),
        (0.75, (94, 201, 98)),
        (1.00, (253, 231, 37)),
    ),
    "plasma": (
        (0.00, (13, 8, 135)),
        (0.25, (126, 3, 168)),
        (0.50, (204, 71, 120)),
        (0.75, (248, 149, 64)),
        (1.00, (240, 249, 33)),
    ),
    "inferno": (
        (0.00, (0, 0, 4)),
        (0.25, (87, 16, 110)),
        (0.50, (188, 55, 84)),
        (0.75, (249, 142, 9)),
        (1.00, (252, 255, 164)),
    ),
    "jet": (
        (0.00, (0, 0, 131)),
        (0.25, (0, 170, 255)),
        (0.50, (0, 255, 128)),
        (0.75, (255, 255, 0)),
        (1.00, (128, 0, 0)),
    ),
    "grayscale": (
        (0.00, (0, 0, 0)),
        (1.00, (255, 255, 255)),
    ),
}


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _fail(message: str) -> None:
    raise SpectrumFileError(message)


def colormap_colors(name: str) -> list[tuple[int, int, int]]:
    """Return a 256-entry RGB lookup table for a named waterfall colormap."""
    if name not in _COLORMAP_STOPS:
        _fail(f"unknown colormap: {name!r}")
    stops = _COLORMAP_STOPS[name]
    colors: list[tuple[int, int, int]] = []
    for index in range(256):
        position = index / 255.0
        for (p0, c0), (p1, c1) in zip(stops, stops[1:]):
            if p0 <= position <= p1:
                fraction = 0.0 if p1 == p0 else (position - p0) / (p1 - p0)
                rgb = tuple(
                    int(round(a + (b - a) * fraction)) for a, b in zip(c0, c1)
                )
                colors.append((rgb[0], rgb[1], rgb[2]))
                break
        else:
            colors.append(stops[-1][1])
    return colors


def _validate_number(
    value: Any,
    name: str,
    *,
    minimum: float | None = None,
    maximum: float | None = None,
) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        _fail(f"{name} must be a number")
    number = float(value)
    if not math.isfinite(number):
        _fail(f"{name} must be finite")
    if minimum is not None and number < minimum:
        _fail(f"{name} must be >= {minimum}")
    if maximum is not None and number > maximum:
        _fail(f"{name} must be <= {maximum}")
    return number


class WaterfallHistory:
    """Bounded time-stamped waterfall rows stored as uint16 dBFS codes."""

    def __init__(
        self,
        *,
        channels: int = 2,
        bins: int = 2049,
        history_seconds: float = DEFAULT_HISTORY_SECONDS,
        max_rows: int = DEFAULT_MAX_ROWS,
    ) -> None:
        if channels not in (1, 2):
            raise ValueError("waterfall channels must be 1 or 2")
        if bins < 1:
            raise ValueError("waterfall bins must be >= 1")
        if max_rows < 2:
            raise ValueError("waterfall max_rows must be >= 2")
        if not (MIN_HISTORY_SECONDS <= float(history_seconds) <= MAX_HISTORY_SECONDS):
            raise ValueError("waterfall history_seconds out of range")
        self._channels = int(channels)
        self._bins = int(bins)
        self._history_seconds = float(history_seconds)
        self._max_rows = int(max_rows)
        self._timestamps: deque[float] = deque()
        self._rows: list[deque[array]] = [deque() for _ in range(self._channels)]

    @property
    def channels(self) -> int:
        return self._channels

    @property
    def bins(self) -> int:
        return self._bins

    @property
    def history_seconds(self) -> float:
        return self._history_seconds

    @property
    def max_rows(self) -> int:
        return self._max_rows

    @property
    def count(self) -> int:
        return len(self._timestamps)

    @property
    def latest_timestamp(self) -> float | None:
        return self._timestamps[-1] if self._timestamps else None

    @property
    def oldest_timestamp(self) -> float | None:
        return self._timestamps[0] if self._timestamps else None

    def timestamps(self) -> list[float]:
        return list(self._timestamps)

    def rows_for_channel(self, channel: int) -> list[array]:
        if not (0 <= channel < self._channels):
            return []
        return list(self._rows[channel])

    def clear(self) -> None:
        self._timestamps.clear()
        for rows in self._rows:
            rows.clear()

    def set_bins(self, bins: int) -> None:
        bins = int(bins)
        if bins < 1:
            raise ValueError("waterfall bins must be >= 1")
        if bins != self._bins:
            self._bins = bins
            self.clear()

    def set_history_seconds(self, seconds: float) -> None:
        seconds = _validate_number(
            seconds,
            "waterfall history_seconds",
            minimum=MIN_HISTORY_SECONDS,
            maximum=MAX_HISTORY_SECONDS,
        )
        self._history_seconds = seconds
        self._trim()

    def _trim(self) -> None:
        if not self._timestamps:
            return
        cutoff = self._timestamps[-1] - self._history_seconds
        while len(self._timestamps) > 1 and self._timestamps[0] < cutoff:
            self._timestamps.popleft()
            for rows in self._rows:
                rows.popleft()

    def _decimate(self) -> None:
        count = len(self._timestamps)
        if count <= 1:
            return
        keep = list(range(0, count, 2))
        if keep[-1] != count - 1:
            keep[-1] = count - 1
        old_timestamps = list(self._timestamps)
        old_rows = [list(rows) for rows in self._rows]
        self._timestamps = deque(old_timestamps[index] for index in keep)
        self._rows = [
            deque(rows[index] for index in keep)
            for rows in old_rows
        ]

    @staticmethod
    def _encode_row(codes: Any) -> array:
        values = [int(v) for v in codes]
        if any(v < 0 or v > 65535 for v in values):
            raise ValueError("waterfall magnitude codes must be 0..65535")
        return array("H", values)

    def append(
        self,
        timestamp_s: float,
        mag_ch0: Any,
        mag_ch1: Any | None = None,
    ) -> None:
        timestamp = _validate_number(timestamp_s, "timestamp")
        if len(mag_ch0) != self._bins:
            self.set_bins(len(mag_ch0))
        if self._channels == 2:
            if mag_ch1 is None:
                raise ValueError("mag_ch1 is required for a 2-channel waterfall")
            if len(mag_ch1) != self._bins:
                raise ValueError("waterfall channel bin counts differ")
        row0 = self._encode_row(mag_ch0)
        row1 = self._encode_row(mag_ch1) if self._channels == 2 else None
        if self._timestamps and timestamp < self._timestamps[-1]:
            timestamp = self._timestamps[-1]
        self._timestamps.append(timestamp)
        self._rows[0].append(row0)
        if row1 is not None:
            self._rows[1].append(row1)
        self._trim()
        while len(self._timestamps) > self._max_rows:
            self._decimate()
        self._trim()

    def copy(self) -> "WaterfallHistory":
        clone = WaterfallHistory(
            channels=self._channels,
            bins=self._bins,
            history_seconds=self._history_seconds,
            max_rows=self._max_rows,
        )
        clone._timestamps = deque(self._timestamps)
        clone._rows = [
            deque(array("H", row) for row in rows) for rows in self._rows
        ]
        return clone


@dataclass(frozen=True)
class WaterfallCapture:
    history: WaterfallHistory
    source_gui: str
    sample_rate_hz: int
    fft_size: int
    saved_at: str = ""
    app_version: str = ""
    label: str = ""


def _encode_row(row: array) -> str:
    data = array("H", row)
    if sys.byteorder != "little":
        data.byteswap()
    return base64.b64encode(data.tobytes()).decode("ascii")


def _decode_row(text: str, bins: int, name: str) -> array:
    if not isinstance(text, str):
        _fail(f"{name} must be a base64 string")
    try:
        raw = base64.b64decode(text.encode("ascii"), validate=True)
    except Exception as exc:
        raise SpectrumFileError(f"{name} is not valid base64") from exc
    if len(raw) != bins * 2:
        _fail(f"{name} must contain exactly {bins} uint16 values")
    row = array("H")
    row.frombytes(raw)
    if sys.byteorder != "little":
        row.byteswap()
    return row


def _validate_common(data: Any) -> tuple[dict, WaterfallHistory]:
    if not isinstance(data, dict):
        _fail("waterfall file must be an object")
    if data.get("schema") != WATERFALL_SCHEMA:
        _fail("unsupported waterfall schema")
    if data.get("version") != WATERFALL_VERSION:
        _fail(f"unsupported waterfall version: {data.get('version')!r}")
    source_gui = data.get("source_gui")
    if source_gui not in GUI_KINDS:
        _fail("source_gui must be spectrum or spectrum_hf")
    label = data.get("label", "")
    if not isinstance(label, str):
        _fail("label must be a string")
    saved_at = data.get("saved_at", "")
    if not isinstance(saved_at, str):
        _fail("saved_at must be a string")
    app_version = data.get("app_version", "")
    if not isinstance(app_version, str):
        _fail("app_version must be a string")
    channels = data.get("channels")
    if isinstance(channels, bool) or channels not in (1, 2):
        _fail("channels must be 1 or 2")
    bins = data.get("bins")
    if isinstance(bins, bool) or not isinstance(bins, int) or bins < 1:
        _fail("bins must be a positive integer")
    fft_size = data.get("fft_size")
    if isinstance(fft_size, bool) or not isinstance(fft_size, int) or fft_size < 2:
        _fail("fft_size must be an integer >= 2")
    if bins != fft_size // 2 + 1:
        _fail("bins must equal fft_size // 2 + 1")
    sample_rate_hz = data.get("sample_rate_hz")
    if isinstance(sample_rate_hz, bool) or not isinstance(sample_rate_hz, int) or sample_rate_hz < 1:
        _fail("sample_rate_hz must be a positive integer")
    history_seconds = _validate_number(
        data.get("history_seconds"),
        "history_seconds",
        minimum=MIN_HISTORY_SECONDS,
        maximum=MAX_HISTORY_SECONDS,
    )
    max_rows = data.get("max_rows", DEFAULT_MAX_ROWS)
    if isinstance(max_rows, bool) or not isinstance(max_rows, int) or not (2 <= max_rows <= 10000):
        _fail("max_rows must be between 2 and 10000")
    timestamps_raw = data.get("timestamps")
    if not isinstance(timestamps_raw, list):
        _fail("timestamps must be a list")
    timestamps = []
    for index, value in enumerate(timestamps_raw):
        timestamps.append(_validate_number(value, f"timestamps[{index}]"))
    for previous, current in zip(timestamps, timestamps[1:]):
        if current < previous:
            _fail("timestamps must be non-decreasing")
    if len(timestamps) > max_rows:
        _fail("timestamps exceed max_rows")
    rows_lists: list[list[array]] = []
    for channel in range(channels):
        key = f"rows_ch{channel}"
        raw_rows = data.get(key)
        if not isinstance(raw_rows, list):
            _fail(f"{key} must be a list")
        if len(raw_rows) != len(timestamps):
            _fail(f"{key} length must match timestamps")
        rows_lists.append(
            [
                _decode_row(text, bins, f"{key}[{index}]")
                for index, text in enumerate(raw_rows)
            ]
        )
    history = WaterfallHistory(
        channels=channels,
        bins=bins,
        history_seconds=history_seconds,
        max_rows=max_rows,
    )
    history._timestamps = deque(timestamps)
    history._rows = [deque(rows) for rows in rows_lists]
    meta = {
        "source_gui": source_gui,
        "sample_rate_hz": sample_rate_hz,
        "fft_size": fft_size,
        "saved_at": saved_at,
        "app_version": app_version,
        "label": label,
    }
    return meta, history


def capture_to_dict(capture: WaterfallCapture) -> dict[str, Any]:
    history = capture.history
    if capture.source_gui not in GUI_KINDS:
        _fail("source_gui must be spectrum or spectrum_hf")
    if capture.sample_rate_hz < 1:
        _fail("sample_rate_hz must be positive")
    if capture.fft_size < 2:
        _fail("fft_size must be >= 2")
    if history.bins != capture.fft_size // 2 + 1:
        _fail("waterfall bins must equal fft_size // 2 + 1")
    if history.count > history.max_rows:
        _fail("waterfall rows exceed max_rows")
    timestamps = history.timestamps()
    payload: dict[str, Any] = {
        "schema": WATERFALL_SCHEMA,
        "version": WATERFALL_VERSION,
        "saved_at": capture.saved_at or _now_iso(),
        "app_version": capture.app_version,
        "source_gui": capture.source_gui,
        "label": capture.label,
        "history_seconds": history.history_seconds,
        "max_rows": history.max_rows,
        "channels": history.channels,
        "bins": history.bins,
        "sample_rate_hz": capture.sample_rate_hz,
        "fft_size": capture.fft_size,
        "timestamps": timestamps,
    }
    for channel in range(history.channels):
        rows = history.rows_for_channel(channel)
        payload[f"rows_ch{channel}"] = [_encode_row(row) for row in rows]
    return payload


def make_waterfall_capture(
    history: WaterfallHistory,
    *,
    source_gui: str,
    sample_rate_hz: int,
    fft_size: int,
    app_version: str = "",
    label: str = "",
    saved_at: str | None = None,
) -> WaterfallCapture:
    capture = WaterfallCapture(
        history=history.copy(),
        source_gui=source_gui,
        sample_rate_hz=int(sample_rate_hz),
        fft_size=int(fft_size),
        saved_at=saved_at if saved_at is not None else _now_iso(),
        app_version=app_version,
        label=label,
    )
    capture_to_dict(capture)
    return capture


def save_waterfall_file(path: str | Path, capture: WaterfallCapture) -> WaterfallCapture:
    payload = capture_to_dict(capture)
    try:
        with gzip.open(path, "wt", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, separators=(",", ":"))
    except OSError as exc:
        raise SpectrumFileError(f"cannot write waterfall file: {exc}") from exc
    return capture


def load_waterfall_file(
    path: str | Path, *, expected_source_gui: str | None = None
) -> WaterfallCapture:
    try:
        with gzip.open(path, "rt", encoding="utf-8") as handle:
            raw = json.load(handle)
    except SpectrumFileError:
        raise
    except (OSError, EOFError, zlib.error, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise SpectrumFileError(f"invalid waterfall file: {exc}") from exc
    meta, history = _validate_common(raw)
    if expected_source_gui is not None and meta["source_gui"] != expected_source_gui:
        _fail(
            f"waterfall file is for GUI {meta['source_gui']!r}, expected {expected_source_gui!r}"
        )
    capture = WaterfallCapture(
        history=history,
        source_gui=meta["source_gui"],
        sample_rate_hz=meta["sample_rate_hz"],
        fft_size=meta["fft_size"],
        saved_at=meta["saved_at"],
        app_version=meta["app_version"],
        label=meta["label"],
    )
    if not capture.label:
        name = Path(path).name
        lower = name.lower()
        for suffix in (".json.gz", ".gz", ".json"):
            if lower.endswith(suffix):
                name = name[: -len(suffix)]
                break
        capture = replace(capture, label=name)
    return capture

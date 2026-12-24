"""Versioned project settings and reference-capture files for the host GUIs.

This module is standard-library only so it can be unit-tested without Qt and
reused by the production dual-channel GUI and the single-channel HF GUI.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import spectrum_compensation as compensation_io

PROJECT_SCHEMA = "stm32-spectrum-project"
REFERENCE_SCHEMA = "stm32-spectrum-reference"
SCHEMA_VERSION = 1

GUI_PRODUCTION = "spectrum"
GUI_HF = "spectrum_hf"
GUI_KINDS = (GUI_PRODUCTION, GUI_HF)

PRODUCTION_RATES = (100000, 200000, 500000, 1000000)
FFT_SIZES = (1024, 2048, 4096)
WINDOWS = ("hann", "blackmanharris", "flattop")
AMP_SCALES = ("dBFS", "dBc")
MAX_MARKERS = 8
MAX_AVG_FRAMES = 256

HF_PROFILES = {
    "max54": ("triple_interl", 216, 5400000, 2700.0),
    "dual36": ("dual_interl", 216, 3600000, 1800.0),
    "dual48": ("dual_interl", 144, 4800000, 2400.0),
    "exp72": ("triple_interl", 144, 7200000, 3600.0),
}
HF_RESOLUTIONS = (12, 10, 8)
PRODUCTION_CHANNEL_NAMES = {
    "ch0": "CH0",
    "ch1": "CH1",
    "ref0": "Ref CH0",
    "ref1": "Ref CH1",
}
HF_CHANNEL_NAMES = {"ch0": "CH0", "ref0": "Ref CH0"}
CHANNEL_NAME_KEYS = {
    GUI_PRODUCTION: ("ch0", "ch1", "ref0", "ref1"),
    GUI_HF: ("ch0", "ref0"),
}
MARKER_CHANNEL_KEYS = {
    GUI_PRODUCTION: ("ch0", "ch1", "ref0", "ref1"),
    GUI_HF: ("ch0", "ref0"),
}
WATERFALL_COLORMAPS = ("turbo", "viridis", "plasma", "inferno", "jet", "grayscale")
WATERFALL_DEFAULTS = {
    "history_seconds": 60.0,
    "timestamps": True,
    "colormap": "turbo",
    "color_legend": True,
}


class SpectrumFileError(ValueError):
    """Raised when a project or reference-capture file is invalid."""


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _fail(message: str) -> None:
    raise SpectrumFileError(message)


def _require_dict(value: Any, name: str) -> dict:
    if not isinstance(value, dict):
        _fail(f"{name} must be an object")
    return value


def _require_list(value: Any, name: str) -> list:
    if not isinstance(value, list):
        _fail(f"{name} must be a list")
    return value


def _require_int(value: Any, name: str, *, minimum: int | None = None, maximum: int | None = None) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        _fail(f"{name} must be an integer")
    if minimum is not None and value < minimum:
        _fail(f"{name} must be >= {minimum}")
    if maximum is not None and value > maximum:
        _fail(f"{name} must be <= {maximum}")
    return int(value)


def _require_number(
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


def _require_bool(value: Any, name: str) -> bool:
    if not isinstance(value, bool):
        _fail(f"{name} must be a boolean")
    return value


def _require_str(value: Any, name: str, *, choices: tuple[str, ...] | None = None, allow_empty: bool = False) -> str:
    if not isinstance(value, str):
        _fail(f"{name} must be a string")
    text = value.strip()
    if not allow_empty and not text:
        _fail(f"{name} must not be empty")
    if choices is not None and text not in choices:
        _fail(f"{name} must be one of: {', '.join(choices)}")
    return text


def _optional_str(value: Any, name: str) -> str:
    if value is None:
        return ""
    if not isinstance(value, str):
        _fail(f"{name} must be a string")
    return value


def _require_choice(value: Any, name: str, choices: tuple[Any, ...]) -> Any:
    if isinstance(value, bool) or value not in choices:
        _fail(f"{name} must be one of: {', '.join(str(c) for c in choices)}")
    return value


def _validate_markers(value: Any, *, fft_size: int, gui: str) -> list[dict[str, Any]]:
    markers = _require_list(value, "markers")
    if len(markers) > MAX_MARKERS:
        _fail(f"markers supports at most {MAX_MARKERS} entries")
    max_live_bin = fft_size // 2
    result: list[dict[str, Any]] = []
    for index, raw in enumerate(markers):
        item = _require_dict(raw, f"markers[{index}]")
        channel = item.get("channel")
        if isinstance(channel, bool) or channel not in (0, 1, "ref0", "ref1"):
            _fail(f"markers[{index}].channel must be 0, 1, ref0 or ref1")
        if gui == GUI_HF and channel not in (0, "ref0"):
            _fail(f"markers[{index}].channel must be 0 or ref0 for the HF GUI")
        maximum = max_live_bin if isinstance(channel, int) else 1_000_000
        bin_index = _require_int(item.get("bin"), f"markers[{index}].bin", minimum=0, maximum=maximum)
        result.append({"bin": bin_index, "channel": channel})
    return result


def _validate_waterfall_settings(value: Any) -> dict[str, Any]:
    if value is None:
        return dict(WATERFALL_DEFAULTS)
    raw = _require_dict(value, "waterfall")
    history_seconds = _require_number(
        raw.get("history_seconds", WATERFALL_DEFAULTS["history_seconds"]),
        "waterfall.history_seconds",
        minimum=1.0,
        maximum=86400.0,
    )
    timestamps = _require_bool(
        raw.get("timestamps", WATERFALL_DEFAULTS["timestamps"]),
        "waterfall.timestamps",
    )
    colormap = _require_str(
        raw.get("colormap", WATERFALL_DEFAULTS["colormap"]),
        "waterfall.colormap",
        choices=WATERFALL_COLORMAPS,
    )
    color_legend = _require_bool(
        raw.get("color_legend", WATERFALL_DEFAULTS["color_legend"]),
        "waterfall.color_legend",
    )
    return {
        "history_seconds": history_seconds,
        "timestamps": timestamps,
        "colormap": colormap,
        "color_legend": color_legend,
    }


def _validate_channel_names(value: Any, gui: str) -> dict[str, str]:
    defaults = PRODUCTION_CHANNEL_NAMES if gui == GUI_PRODUCTION else HF_CHANNEL_NAMES
    if value is None:
        return dict(defaults)
    raw = _require_dict(value, "channel_names")
    result: dict[str, str] = {}
    for key in CHANNEL_NAME_KEYS[gui]:
        if key in raw:
            result[key] = _require_str(raw.get(key), f"channel_names.{key}")
        else:
            result[key] = defaults[key]
    return result


def _validate_frequency_range(
    display: dict,
    nyquist_khz: float,
) -> tuple[float, float]:
    start = _require_number(display.get("freq_start_khz"), "display.freq_start_khz", minimum=0.0)
    stop = _require_number(display.get("freq_stop_khz"), "display.freq_stop_khz", minimum=0.0)
    if stop <= start:
        _fail("display.freq_stop_khz must be greater than display.freq_start_khz")
    if stop > nyquist_khz + 1e-6:
        _fail("display.freq_stop_khz exceeds the configured Nyquist frequency")
    return start, stop


def validate_project(project: Any, *, expected_gui: str | None = None) -> dict[str, Any]:
    """Validate and normalize a project dictionary.

    Raises SpectrumFileError on malformed data. Unknown extra keys are ignored
    for forward compatibility; known keys are returned in canonical form.
    """
    data = _require_dict(project, "project")
    if data.get("schema") != PROJECT_SCHEMA:
        _fail("unsupported project schema")
    if data.get("version") != SCHEMA_VERSION:
        _fail(f"unsupported project version: {data.get('version')!r}")
    gui = _require_str(data.get("gui"), "gui", choices=GUI_KINDS)
    if expected_gui is not None and gui != expected_gui:
        _fail(f"project is for GUI {gui!r}, expected {expected_gui!r}")

    connection = _require_dict(data.get("connection"), "connection")
    board = _require_str(connection.get("board"), "connection.board")

    analyzer_in = _require_dict(data.get("analyzer"), "analyzer")
    fft_size = _require_int(analyzer_in.get("fft_size"), "analyzer.fft_size")
    if fft_size not in FFT_SIZES:
        _fail("analyzer.fft_size must be one of: 1024, 2048, 4096")
    window = _require_str(analyzer_in.get("window"), "analyzer.window", choices=WINDOWS)
    avg = _require_int(analyzer_in.get("avg"), "analyzer.avg", minimum=1, maximum=64)
    fps = _require_int(analyzer_in.get("fps"), "analyzer.fps", minimum=1, maximum=50)

    display_in = _require_dict(data.get("display"), "display")
    amp_scale = _require_str(display_in.get("amp_scale"), "display.amp_scale", choices=AMP_SCALES)
    log_frequency = _require_bool(display_in.get("log_frequency"), "display.log_frequency")
    legend = _require_bool(display_in.get("legend"), "display.legend")
    cursor = _require_bool(display_in.get("cursor"), "display.cursor")

    traces_in = _require_dict(data.get("traces"), "traces")
    max_enabled = _require_bool(traces_in.get("max_enabled"), "traces.max_enabled")
    min_enabled = _require_bool(traces_in.get("min_enabled"), "traces.min_enabled")
    avg_enabled = _require_bool(traces_in.get("avg_enabled"), "traces.avg_enabled")
    avg_frames = _require_int(traces_in.get("avg_frames"), "traces.avg_frames", minimum=1, maximum=MAX_AVG_FRAMES)

    views_in = _require_dict(data.get("views"), "views")
    marker_channel = _require_str(
        views_in.get("marker_channel", "ch0"), "views.marker_channel"
    )
    if marker_channel not in MARKER_CHANNEL_KEYS[gui]:
        _fail(
            "views.marker_channel must be one of: "
            + ", ".join(MARKER_CHANNEL_KEYS[gui])
        )
    try:
        compensation = compensation_io.validate_project_compensation(
            data.get("compensation"), expected_gui=gui
        )
    except compensation_io.CompensationError as exc:
        _fail(str(exc))
    views = {
        "spectrum": _require_bool(views_in.get("spectrum"), "views.spectrum"),
        "waterfall": _require_bool(views_in.get("waterfall"), "views.waterfall"),
        "marker_table": _require_bool(views_in.get("marker_table"), "views.marker_table"),
        "marker_click_add": _require_bool(views_in.get("marker_click_add"), "views.marker_click_add"),
        "controls_visible": _require_bool(views_in.get("controls_visible"), "views.controls_visible"),
        "marker_channel": marker_channel,
    }

    result: dict[str, Any] = {
        "schema": PROJECT_SCHEMA,
        "version": SCHEMA_VERSION,
        "gui": gui,
        "saved_at": _optional_str(data.get("saved_at"), "saved_at"),
        "app_version": _optional_str(data.get("app_version"), "app_version"),
        "connection": {"board": board},
        "channel_names": _validate_channel_names(data.get("channel_names"), gui),
        "waterfall": _validate_waterfall_settings(data.get("waterfall")),
        "compensation": compensation,
        "views": views,
        "markers": _validate_markers(data.get("markers"), fft_size=fft_size, gui=gui),
    }

    if gui == GUI_PRODUCTION:
        rate = _require_int(analyzer_in.get("rate"), "analyzer.rate")
        if rate not in PRODUCTION_RATES:
            _fail("analyzer.rate must be one of: 100000, 200000, 500000, 1000000")
        analyzer = {
            "rate": rate,
            "fft_size": fft_size,
            "window": window,
            "avg": avg,
            "fps": fps,
        }
        nyquist_khz = rate / 2000.0
        ch0_visible = _require_bool(display_in.get("ch0_visible"), "display.ch0_visible")
        ch1_visible = _require_bool(display_in.get("ch1_visible"), "display.ch1_visible")
        diff = _require_bool(display_in.get("diff"), "display.diff")
        ratio = _require_bool(display_in.get("ratio"), "display.ratio")
        phase = _require_bool(display_in.get("phase"), "display.phase")
        waterfall_channel = _require_str(
            display_in.get("waterfall_channel"), "display.waterfall_channel", choices=("CH0", "CH1")
        )
        freq_start, freq_stop = _validate_frequency_range(display_in, nyquist_khz)
        display = {
            "amp_scale": amp_scale,
            "log_frequency": log_frequency,
            "legend": legend,
            "cursor": cursor,
            "ch0_visible": ch0_visible,
            "ch1_visible": ch1_visible,
            "diff": diff,
            "ratio": ratio,
            "phase": phase,
            "waterfall_channel": waterfall_channel,
            "freq_start_khz": freq_start,
            "freq_stop_khz": freq_stop,
        }
        channel = _require_str(traces_in.get("channel"), "traces.channel", choices=("CH0", "CH1"))
        traces = {
            "channel": channel,
            "max_enabled": max_enabled,
            "min_enabled": min_enabled,
            "avg_enabled": avg_enabled,
            "avg_frames": avg_frames,
        }
        result["analyzer"] = analyzer
        result["display"] = display
        result["traces"] = traces
        return result

    # HF GUI
    profile = _require_str(analyzer_in.get("profile"), "analyzer.profile", choices=tuple(HF_PROFILES))
    mode_expected, clock_expected, rate_expected, nyquist_khz = HF_PROFILES[profile]
    mode = _require_str(analyzer_in.get("mode"), "analyzer.mode", choices=("triple_interl", "dual_interl"))
    clock = _require_int(analyzer_in.get("clock"), "analyzer.clock")
    rate = _require_int(analyzer_in.get("rate"), "analyzer.rate")
    if (mode, clock, rate) != (mode_expected, clock_expected, rate_expected):
        _fail(f"analyzer profile {profile!r} must match mode/clock/rate values")
    res = _require_int(analyzer_in.get("res"), "analyzer.res")
    if res not in HF_RESOLUTIONS:
        _fail("analyzer.res must be one of: 12, 10, 8")
    ch0_live = _require_bool(display_in.get("ch0_live"), "display.ch0_live")
    freq_start, freq_stop = _validate_frequency_range(display_in, nyquist_khz)
    analyzer = {
        "profile": profile,
        "mode": mode,
        "clock": clock,
        "rate": rate,
        "res": res,
        "fft_size": fft_size,
        "window": window,
        "avg": avg,
        "fps": fps,
    }
    display = {
        "amp_scale": amp_scale,
        "log_frequency": log_frequency,
        "legend": legend,
        "cursor": cursor,
        "ch0_live": ch0_live,
        "freq_start_khz": freq_start,
        "freq_stop_khz": freq_stop,
    }
    traces = {
        "max_enabled": max_enabled,
        "min_enabled": min_enabled,
        "avg_enabled": avg_enabled,
        "avg_frames": avg_frames,
    }
    result["analyzer"] = analyzer
    result["display"] = display
    result["traces"] = traces
    return result


def make_project(
    gui: str,
    settings: dict[str, Any],
    *,
    app_version: str = "",
    saved_at: str | None = None,
) -> dict[str, Any]:
    data: dict[str, Any] = {
        "schema": PROJECT_SCHEMA,
        "version": SCHEMA_VERSION,
        "gui": gui,
        "saved_at": saved_at if saved_at is not None else _now_iso(),
        "app_version": app_version,
    }
    data.update(settings)
    return validate_project(data, expected_gui=gui)


def serialize_project(project: Any) -> str:
    normalized = validate_project(project)
    return json.dumps(normalized, indent=2, ensure_ascii=False) + "\n"


def save_project_file(path: str | Path, project: Any) -> dict[str, Any]:
    normalized = validate_project(project)
    try:
        Path(path).write_text(serialize_project(normalized), encoding="utf-8")
    except OSError as exc:
        raise SpectrumFileError(f"cannot write project file: {exc}") from exc
    return normalized


def load_project_file(path: str | Path, *, expected_gui: str | None = None) -> dict[str, Any]:
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError as exc:
        raise SpectrumFileError(f"cannot read project file: {exc}") from exc
    try:
        raw = json.loads(text)
    except json.JSONDecodeError as exc:
        raise SpectrumFileError(f"invalid project JSON: {exc}") from exc
    return validate_project(raw, expected_gui=expected_gui)


@dataclass(frozen=True)
class ReferenceCapture:
    sample_rate_hz: int
    fft_size: int
    window: str
    avg: int
    frame_seq: int
    mag_ch0: tuple[int, ...]
    mag_ch1: tuple[int, ...] | None = None
    phase_centideg: tuple[int, ...] | None = None
    source_gui: str = GUI_PRODUCTION
    label: str = ""
    saved_at: str = ""
    app_version: str = ""

    @property
    def bins(self) -> int:
        return len(self.mag_ch0)

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "schema": REFERENCE_SCHEMA,
            "version": SCHEMA_VERSION,
            "saved_at": self.saved_at or _now_iso(),
            "app_version": self.app_version,
            "source_gui": self.source_gui,
            "label": self.label,
            "sample_rate_hz": self.sample_rate_hz,
            "fft_size": self.fft_size,
            "bins": self.bins,
            "window": self.window,
            "avg": self.avg,
            "frame_seq": self.frame_seq,
            "mag_ch0": list(self.mag_ch0),
            "mag_ch1": list(self.mag_ch1) if self.mag_ch1 is not None else None,
            "phase_centideg": list(self.phase_centideg) if self.phase_centideg is not None else None,
        }
        return validate_reference_dict(payload)


def reference_from_frame(
    frame: Any,
    *,
    source_gui: str = GUI_PRODUCTION,
    app_version: str = "",
    saved_at: str | None = None,
    label: str = "",
) -> ReferenceCapture:
    if source_gui not in GUI_KINDS:
        _fail(f"unsupported reference source_gui: {source_gui!r}")
    mag_ch0 = tuple(int(v) for v in frame.mag_ch0)
    mag_ch1 = tuple(int(v) for v in frame.mag_ch1) if source_gui == GUI_PRODUCTION else None
    phase = None
    if frame.phase_centideg is not None:
        phase = tuple(int(v) for v in frame.phase_centideg)
    capture = ReferenceCapture(
        sample_rate_hz=int(frame.sample_rate_hz),
        fft_size=int(frame.fft_size),
        window=str(frame.window),
        avg=int(frame.avg),
        frame_seq=int(frame.frame_seq),
        mag_ch0=mag_ch0,
        mag_ch1=mag_ch1,
        phase_centideg=phase,
        source_gui=source_gui,
        label=label,
        saved_at=saved_at if saved_at is not None else _now_iso(),
        app_version=app_version,
    )
    capture.to_dict()  # validate immediately
    return capture


def _validate_code_array(value: Any, name: str, bins: int, *, minimum: int, maximum: int) -> tuple[int, ...]:
    raw = _require_list(value, name)
    if len(raw) != bins:
        _fail(f"{name} must contain exactly {bins} values")
    result: list[int] = []
    for index, item in enumerate(raw):
        result.append(_require_int(item, f"{name}[{index}]", minimum=minimum, maximum=maximum))
    return tuple(result)


def validate_reference_dict(data: Any, *, expected_source_gui: str | None = None) -> dict[str, Any]:
    obj = _require_dict(data, "reference capture")
    if obj.get("schema") != REFERENCE_SCHEMA:
        _fail("unsupported reference capture schema")
    if obj.get("version") != SCHEMA_VERSION:
        _fail(f"unsupported reference capture version: {obj.get('version')!r}")
    source_gui = _require_str(obj.get("source_gui"), "source_gui", choices=GUI_KINDS)
    if expected_source_gui is not None and source_gui != expected_source_gui:
        _fail(f"reference capture is for GUI {source_gui!r}, expected {expected_source_gui!r}")
    sample_rate_hz = _require_int(obj.get("sample_rate_hz"), "sample_rate_hz", minimum=1)
    fft_size = _require_int(obj.get("fft_size"), "fft_size", minimum=2)
    bins = _require_int(obj.get("bins"), "bins", minimum=1)
    if bins != fft_size // 2 + 1:
        _fail("bins must equal fft_size // 2 + 1")
    window = _require_str(obj.get("window"), "window", choices=WINDOWS)
    avg = _require_int(obj.get("avg"), "avg", minimum=1, maximum=64)
    frame_seq = _require_int(obj.get("frame_seq"), "frame_seq", minimum=0)
    mag_ch0 = _validate_code_array(obj.get("mag_ch0"), "mag_ch0", bins, minimum=0, maximum=65535)
    raw_ch1 = obj.get("mag_ch1")
    if source_gui == GUI_PRODUCTION:
        if raw_ch1 is None:
            _fail("mag_ch1 is required for production captures")
        mag_ch1: tuple[int, ...] | None = _validate_code_array(
            raw_ch1, "mag_ch1", bins, minimum=0, maximum=65535
        )
    else:
        mag_ch1 = None
    raw_phase = obj.get("phase_centideg")
    phase: tuple[int, ...] | None
    if raw_phase is None:
        phase = None
    else:
        phase = _validate_code_array(raw_phase, "phase_centideg", bins, minimum=-18000, maximum=18000)
    return {
        "schema": REFERENCE_SCHEMA,
        "version": SCHEMA_VERSION,
        "saved_at": _optional_str(obj.get("saved_at"), "saved_at"),
        "app_version": _optional_str(obj.get("app_version"), "app_version"),
        "source_gui": source_gui,
        "label": _optional_str(obj.get("label"), "label"),
        "sample_rate_hz": sample_rate_hz,
        "fft_size": fft_size,
        "bins": bins,
        "window": window,
        "avg": avg,
        "frame_seq": frame_seq,
        "mag_ch0": list(mag_ch0),
        "mag_ch1": list(mag_ch1) if mag_ch1 is not None else None,
        "phase_centideg": list(phase) if phase is not None else None,
    }


def _capture_from_dict(data: dict[str, Any]) -> ReferenceCapture:
    return ReferenceCapture(
        sample_rate_hz=int(data["sample_rate_hz"]),
        fft_size=int(data["fft_size"]),
        window=str(data["window"]),
        avg=int(data["avg"]),
        frame_seq=int(data["frame_seq"]),
        mag_ch0=tuple(int(v) for v in data["mag_ch0"]),
        mag_ch1=tuple(int(v) for v in data["mag_ch1"]) if data["mag_ch1"] is not None else None,
        phase_centideg=(
            tuple(int(v) for v in data["phase_centideg"])
            if data["phase_centideg"] is not None
            else None
        ),
        source_gui=str(data["source_gui"]),
        label=str(data.get("label", "")),
        saved_at=str(data.get("saved_at", "")),
        app_version=str(data.get("app_version", "")),
    )


def serialize_reference(capture: ReferenceCapture) -> str:
    return json.dumps(capture.to_dict(), ensure_ascii=False, separators=(",", ":")) + "\n"


def save_reference_file(path: str | Path, capture: ReferenceCapture) -> ReferenceCapture:
    try:
        Path(path).write_text(serialize_reference(capture), encoding="utf-8")
    except OSError as exc:
        raise SpectrumFileError(f"cannot write reference file: {exc}") from exc
    return capture


def load_reference_file(path: str | Path, *, expected_source_gui: str | None = None) -> ReferenceCapture:
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError as exc:
        raise SpectrumFileError(f"cannot read reference file: {exc}") from exc
    try:
        raw = json.loads(text)
    except json.JSONDecodeError as exc:
        raise SpectrumFileError(f"invalid reference JSON: {exc}") from exc
    normalized = validate_reference_dict(raw, expected_source_gui=expected_source_gui)
    capture = _capture_from_dict(normalized)
    if not capture.label:
        capture = replace(capture, label=Path(path).stem)
    return capture

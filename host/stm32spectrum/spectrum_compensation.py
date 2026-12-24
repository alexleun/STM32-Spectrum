"""Frequency-response calibration and adjustable compensation (stdlib only).

A response calibration is captured from a raw Max hold trace. Compensation
settings stay separate from the calibration so the calculation can be tuned
(reference mode, strength, offset, smoothing and gain/cut limits) without
rewriting captured data.
"""
from __future__ import annotations

import bisect
import json
import math
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

RESPONSE_SCHEMA = "stm32-spectrum-response"
RESPONSE_VERSION = 1
GUI_PRODUCTION = "spectrum"
GUI_HF = "spectrum_hf"
GUI_KINDS = (GUI_PRODUCTION, GUI_HF)
FFT_SIZES = (1024, 2048, 4096)
WINDOWS = ("hann", "blackmanharris", "flattop")
REFERENCE_MODES = ("max", "fixed", "frequency")
CHANNEL_CHOICES = ("ch0", "ch1")


class CompensationError(ValueError):
    """Raised for invalid response calibration files or compensation settings."""


def _fail(message: str) -> None:
    raise CompensationError(message)


def _number(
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


def _integer(
    value: Any,
    name: str,
    *,
    minimum: int | None = None,
    maximum: int | None = None,
) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        _fail(f"{name} must be an integer")
    if minimum is not None and value < minimum:
        _fail(f"{name} must be >= {minimum}")
    if maximum is not None and value > maximum:
        _fail(f"{name} must be <= {maximum}")
    return int(value)


def _boolean(value: Any, name: str) -> bool:
    if not isinstance(value, bool):
        _fail(f"{name} must be a boolean")
    return value


def _string(
    value: Any,
    name: str,
    *,
    choices: tuple[str, ...] | None = None,
    allow_empty: bool = False,
) -> str:
    if not isinstance(value, str):
        _fail(f"{name} must be a string")
    text = value.strip()
    if not allow_empty and not text:
        _fail(f"{name} must not be empty")
    if choices is not None and text not in choices:
        _fail(f"{name} must be one of: {', '.join(choices)}")
    return text


def _optional_string(value: Any, name: str) -> str:
    if value is None:
        return ""
    if not isinstance(value, str):
        _fail(f"{name} must be a string")
    return value


@dataclass(frozen=True)
class ResponseCalibration:
    source_gui: str
    channel: str
    sample_rate_hz: int
    fft_size: int
    bins: int
    window: str
    avg: int
    max_hold_dbfs: tuple[float, ...]
    saved_at: str = ""
    app_version: str = ""
    label: str = ""

    def to_dict(self) -> dict[str, Any]:
        return validate_response_dict(
            {
                "schema": RESPONSE_SCHEMA,
                "version": RESPONSE_VERSION,
                "source_gui": self.source_gui,
                "channel": self.channel,
                "sample_rate_hz": self.sample_rate_hz,
                "fft_size": self.fft_size,
                "bins": self.bins,
                "window": self.window,
                "avg": self.avg,
                "max_hold_dbfs": list(self.max_hold_dbfs),
                "saved_at": self.saved_at,
                "app_version": self.app_version,
                "label": self.label,
            }
        )


@dataclass(frozen=True)
class CompensationSettings:
    enabled: bool = False
    reference_mode: str = "max"
    reference_db: float = 0.0
    reference_freq_hz: float = 1_000_000.0
    strength_percent: float = 100.0
    offset_db: float = 0.0
    smoothing_bins: int = 0
    max_boost_db: float = 20.0
    max_cut_db: float = 20.0

    def to_dict(self) -> dict[str, Any]:
        return settings_to_dict(self)


def validate_response_dict(
    data: Any, *, expected_source_gui: str | None = None
) -> dict[str, Any]:
    if not isinstance(data, dict):
        _fail("response file must be an object")
    if data.get("schema") != RESPONSE_SCHEMA:
        _fail("unsupported response calibration schema")
    if data.get("version") != RESPONSE_VERSION:
        _fail(f"unsupported response calibration version: {data.get('version')!r}")
    source_gui = _string(data.get("source_gui"), "source_gui", choices=GUI_KINDS)
    if expected_source_gui is not None and source_gui != expected_source_gui:
        _fail(
            f"response calibration is for GUI {source_gui!r}, expected {expected_source_gui!r}"
        )
    channel = _string(data.get("channel"), "channel", choices=CHANNEL_CHOICES)
    if source_gui == GUI_HF and channel != "ch0":
        _fail("HF response calibration channel must be ch0")
    sample_rate_hz = _integer(data.get("sample_rate_hz"), "sample_rate_hz", minimum=1)
    fft_size = _integer(data.get("fft_size"), "fft_size")
    if fft_size not in FFT_SIZES:
        _fail("fft_size must be one of: 1024, 2048, 4096")
    bins = _integer(data.get("bins"), "bins", minimum=1)
    if bins != fft_size // 2 + 1:
        _fail("bins must equal fft_size // 2 + 1")
    window = _string(data.get("window"), "window", choices=WINDOWS)
    avg = _integer(data.get("avg"), "avg", minimum=1, maximum=64)
    raw_values = data.get("max_hold_dbfs")
    if not isinstance(raw_values, list):
        _fail("max_hold_dbfs must be a list")
    if len(raw_values) != bins:
        _fail(f"max_hold_dbfs must contain exactly {bins} values")
    values: list[float] = []
    for index, item in enumerate(raw_values):
        value = _number(item, f"max_hold_dbfs[{index}]")
        if value < -120.000001 or value > 0.000001:
            _fail(f"max_hold_dbfs[{index}] must be within -120..0 dBFS")
        values.append(value)
    return {
        "schema": RESPONSE_SCHEMA,
        "version": RESPONSE_VERSION,
        "source_gui": source_gui,
        "channel": channel,
        "sample_rate_hz": sample_rate_hz,
        "fft_size": fft_size,
        "bins": bins,
        "window": window,
        "avg": avg,
        "max_hold_dbfs": values,
        "saved_at": _optional_string(data.get("saved_at"), "saved_at"),
        "app_version": _optional_string(data.get("app_version"), "app_version"),
        "label": _optional_string(data.get("label"), "label"),
    }


def response_from_max_hold(
    max_hold_dbfs: Any,
    *,
    source_gui: str,
    channel: str,
    sample_rate_hz: int,
    fft_size: int,
    window: str,
    avg: int,
    app_version: str = "",
    saved_at: str = "",
    label: str = "",
) -> ResponseCalibration:
    values = tuple(max(-120.0, min(0.0, float(v))) for v in max_hold_dbfs)
    calibration = ResponseCalibration(
        source_gui=source_gui,
        channel=channel,
        sample_rate_hz=int(sample_rate_hz),
        fft_size=int(fft_size),
        bins=len(values),
        window=window,
        avg=int(avg),
        max_hold_dbfs=values,
        saved_at=saved_at,
        app_version=app_version,
        label=label,
    )
    calibration.to_dict()
    return calibration


def _calibration_from_dict(data: dict[str, Any]) -> ResponseCalibration:
    return ResponseCalibration(
        source_gui=str(data["source_gui"]),
        channel=str(data["channel"]),
        sample_rate_hz=int(data["sample_rate_hz"]),
        fft_size=int(data["fft_size"]),
        bins=int(data["bins"]),
        window=str(data["window"]),
        avg=int(data["avg"]),
        max_hold_dbfs=tuple(float(v) for v in data["max_hold_dbfs"]),
        saved_at=str(data.get("saved_at", "")),
        app_version=str(data.get("app_version", "")),
        label=str(data.get("label", "")),
    )


def save_response_file(
    path: str | Path, calibration: ResponseCalibration
) -> ResponseCalibration:
    payload = calibration.to_dict()
    try:
        Path(path).write_text(
            json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
    except OSError as exc:
        raise CompensationError(f"cannot write response file: {exc}") from exc
    return calibration


def load_response_file(
    path: str | Path, *, expected_source_gui: str | None = None
) -> ResponseCalibration:
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError as exc:
        raise CompensationError(f"cannot read response file: {exc}") from exc
    try:
        raw = json.loads(text)
    except json.JSONDecodeError as exc:
        raise CompensationError(f"invalid response JSON: {exc}") from exc
    normalized = validate_response_dict(raw, expected_source_gui=expected_source_gui)
    calibration = _calibration_from_dict(normalized)
    if not calibration.label:
        name = Path(path).name
        lower = name.lower()
        for suffix in (".spectrum-response.json", ".json"):
            if lower.endswith(suffix):
                name = name[: -len(suffix)]
                break
        calibration = replace(calibration, label=name)
    return calibration


def settings_to_dict(settings: CompensationSettings) -> dict[str, Any]:
    normalized = validate_settings(settings)
    return {
        "enabled": normalized.enabled,
        "reference_mode": normalized.reference_mode,
        "reference_db": normalized.reference_db,
        "reference_freq_hz": normalized.reference_freq_hz,
        "strength_percent": normalized.strength_percent,
        "offset_db": normalized.offset_db,
        "smoothing_bins": normalized.smoothing_bins,
        "max_boost_db": normalized.max_boost_db,
        "max_cut_db": normalized.max_cut_db,
    }


def settings_from_dict(data: Any) -> CompensationSettings:
    if data is None:
        return CompensationSettings()
    if not isinstance(data, dict):
        _fail("compensation settings must be an object")
    defaults = CompensationSettings()
    return validate_settings(
        CompensationSettings(
            enabled=_boolean(data.get("enabled", defaults.enabled), "compensation.enabled"),
            reference_mode=_string(
                data.get("reference_mode", defaults.reference_mode),
                "compensation.reference_mode",
                choices=REFERENCE_MODES,
            ),
            reference_db=_number(
                data.get("reference_db", defaults.reference_db),
                "compensation.reference_db",
                minimum=-120.0,
                maximum=60.0,
            ),
            reference_freq_hz=_number(
                data.get("reference_freq_hz", defaults.reference_freq_hz),
                "compensation.reference_freq_hz",
                minimum=0.001,
            ),
            strength_percent=_number(
                data.get("strength_percent", defaults.strength_percent),
                "compensation.strength_percent",
                minimum=0.0,
                maximum=100.0,
            ),
            offset_db=_number(
                data.get("offset_db", defaults.offset_db),
                "compensation.offset_db",
                minimum=-60.0,
                maximum=60.0,
            ),
            smoothing_bins=_integer(
                data.get("smoothing_bins", defaults.smoothing_bins),
                "compensation.smoothing_bins",
                minimum=0,
                maximum=201,
            ),
            max_boost_db=_number(
                data.get("max_boost_db", defaults.max_boost_db),
                "compensation.max_boost_db",
                minimum=0.0,
                maximum=120.0,
            ),
            max_cut_db=_number(
                data.get("max_cut_db", defaults.max_cut_db),
                "compensation.max_cut_db",
                minimum=0.0,
                maximum=120.0,
            ),
        )
    )


def validate_settings(settings: CompensationSettings | dict[str, Any]) -> CompensationSettings:
    if isinstance(settings, dict):
        return settings_from_dict(settings)
    if not isinstance(settings, CompensationSettings):
        _fail("compensation settings must be CompensationSettings or an object")
    return CompensationSettings(
        enabled=_boolean(settings.enabled, "compensation.enabled"),
        reference_mode=_string(
            settings.reference_mode,
            "compensation.reference_mode",
            choices=REFERENCE_MODES,
        ),
        reference_db=_number(
            settings.reference_db,
            "compensation.reference_db",
            minimum=-120.0,
            maximum=60.0,
        ),
        reference_freq_hz=_number(
            settings.reference_freq_hz,
            "compensation.reference_freq_hz",
            minimum=0.001,
        ),
        strength_percent=_number(
            settings.strength_percent,
            "compensation.strength_percent",
            minimum=0.0,
            maximum=100.0,
        ),
        offset_db=_number(
            settings.offset_db,
            "compensation.offset_db",
            minimum=-60.0,
            maximum=60.0,
        ),
        smoothing_bins=_integer(
            settings.smoothing_bins,
            "compensation.smoothing_bins",
            minimum=0,
            maximum=201,
        ),
        max_boost_db=_number(
            settings.max_boost_db,
            "compensation.max_boost_db",
            minimum=0.0,
            maximum=120.0,
        ),
        max_cut_db=_number(
            settings.max_cut_db,
            "compensation.max_cut_db",
            minimum=0.0,
            maximum=120.0,
        ),
    )


def project_compensation_payload(
    settings: CompensationSettings,
    calibration: ResponseCalibration | None,
    *,
    expected_gui: str | None = None,
) -> dict[str, Any]:
    payload = settings_to_dict(settings)
    payload["calibration"] = calibration.to_dict() if calibration is not None else None
    return validate_project_compensation(payload, expected_gui=expected_gui)


def validate_project_compensation(
    value: Any, *, expected_gui: str | None = None
) -> dict[str, Any]:
    if value is None:
        return {
            **settings_to_dict(CompensationSettings()),
            "calibration": None,
        }
    if not isinstance(value, dict):
        _fail("compensation section must be an object")
    settings = settings_from_dict(value)
    raw_cal = value.get("calibration")
    calibration: dict[str, Any] | None
    if raw_cal is None:
        calibration = None
    else:
        calibration = validate_response_dict(
            raw_cal, expected_source_gui=expected_gui
        )
    return {**settings_to_dict(settings), "calibration": calibration}


def calibration_from_payload(data: dict[str, Any] | None) -> ResponseCalibration | None:
    if data is None:
        return None
    return _calibration_from_dict(validate_response_dict(data))


def calibration_frequencies(calibration: ResponseCalibration) -> list[float]:
    return [
        index * float(calibration.sample_rate_hz) / float(calibration.fft_size)
        for index in range(calibration.bins)
    ]


def _smooth(values: list[float], window_bins: int) -> list[float]:
    if window_bins <= 1:
        return list(values)
    count = len(values)
    left = (window_bins - 1) // 2
    right = window_bins // 2
    smoothed: list[float] = []
    for index in range(count):
        start = max(0, index - left)
        stop = min(count, index + right + 1)
        segment = values[start:stop]
        smoothed.append(sum(segment) / len(segment))
    return smoothed


def _interp_sorted(xs: list[float], ys: list[float], x: float) -> float:
    if x < xs[0] or x > xs[-1]:
        raise CompensationError("reference frequency is outside the calibrated range")
    if x == xs[0]:
        return ys[0]
    if x == xs[-1]:
        return ys[-1]
    upper = bisect.bisect_left(xs, x)
    if upper < len(xs) and xs[upper] == x:
        return ys[upper]
    lower = upper - 1
    x0, x1 = xs[lower], xs[upper]
    y0, y1 = ys[lower], ys[upper]
    fraction = 0.0 if x1 == x0 else (x - x0) / (x1 - x0)
    return y0 + (y1 - y0) * fraction


def compute_correction(
    calibration: ResponseCalibration,
    settings: CompensationSettings,
    *,
    live_sample_rate_hz: int,
    live_fft_size: int,
    live_bins: int,
) -> list[float]:
    """Compute per-live-bin compensation dB values.

    DC bin is 0 dB, reference/strength/offset/clamps are applied to the
    smoothed calibration response, and out-of-calibration-range live bins get
    0 dB correction.
    """
    settings = validate_settings(settings)
    if live_sample_rate_hz <= 0 or live_fft_size <= 0 or live_bins <= 0:
        _fail("live frame metadata must be positive")
    cal_values = list(calibration.max_hold_dbfs)
    if len(cal_values) != calibration.bins or calibration.bins < 2:
        _fail("calibration has invalid bin data")
    cal_freqs = calibration_frequencies(calibration)
    smoothed = _smooth(cal_values, settings.smoothing_bins)

    positive_indices = list(range(1, calibration.bins))
    if not positive_indices:
        return [0.0] * live_bins
    if settings.reference_mode == "max":
        reference = max(smoothed[index] for index in positive_indices)
    elif settings.reference_mode == "fixed":
        reference = settings.reference_db
    else:
        if settings.reference_freq_hz < cal_freqs[1] or settings.reference_freq_hz > cal_freqs[-1]:
            raise CompensationError(
                "reference frequency is outside the calibrated range"
            )
        reference = _interp_sorted(
            cal_freqs[1:], smoothed[1:], settings.reference_freq_hz
        )

    strength = settings.strength_percent / 100.0
    cal_correction = [0.0]
    for index in positive_indices:
        raw = strength * (reference + settings.offset_db - smoothed[index])
        raw = max(-settings.max_cut_db, min(settings.max_boost_db, raw))
        cal_correction.append(raw)

    cal_min = cal_freqs[1]
    cal_max = cal_freqs[-1]
    correction: list[float] = []
    for index in range(live_bins):
        if index == 0:
            correction.append(0.0)
            continue
        frequency = index * float(live_sample_rate_hz) / float(live_fft_size)
        if frequency < cal_min - 1e-9 or frequency > cal_max + 1e-9:
            correction.append(0.0)
            continue
        if frequency <= cal_min:
            correction.append(cal_correction[1])
            continue
        if frequency >= cal_max:
            correction.append(cal_correction[-1])
            continue
        upper = bisect.bisect_left(cal_freqs, frequency)
        if upper < len(cal_freqs) and abs(cal_freqs[upper] - frequency) <= 1e-9:
            correction.append(cal_correction[upper])
            continue
        lower = max(1, upper - 1)
        x0, x1 = cal_freqs[lower], cal_freqs[min(upper, len(cal_freqs) - 1)]
        y0 = cal_correction[lower]
        y1 = cal_correction[min(upper, len(cal_correction) - 1)]
        fraction = 0.0 if x1 == x0 else (frequency - x0) / (x1 - x0)
        correction.append(y0 + (y1 - y0) * fraction)
    return correction


def apply_correction_db(raw_db: Any, correction: Any) -> list[float]:
    if len(raw_db) != len(correction):
        _fail("raw and correction arrays must have the same length")
    return [float(raw) + float(corr) for raw, corr in zip(raw_db, correction)]

"""Pure-Python spectrum helpers shared by GUI and tests (no Qt dependency)."""
from __future__ import annotations

import math
from dataclasses import dataclass

DB_FLOOR = -120.0
DB_SCALE = 256.0


@dataclass(frozen=True)
class PeakResult:
    freq_hz: float
    dbfs: float
    thd_percent: float
    peak_bin: int


def code_to_db(code: int) -> float:
    """Decode spectrum uint16 magnitude (v8/v9) to dBFS."""
    return max(DB_FLOOR, float(code) / DB_SCALE + DB_FLOOR)


def db_to_code(db: float) -> int:
    scaled = (float(db) - DB_FLOOR) * DB_SCALE
    if scaled <= 0.0:
        return 0
    if scaled >= 65535.0:
        return 65535
    return int(scaled + 0.5)


def decode_bins(codes: tuple[int, ...] | list[int]) -> list[float]:
    return [code_to_db(int(v)) for v in codes]


def peak_thd(
    magnitudes: tuple[int, ...] | list[int],
    sample_rate_hz: int,
    fft_size: int,
    *,
    harmonics: int = 5,
) -> PeakResult:
    """Estimate peak frequency/dBFS and THD(%) from encoded v8 magnitudes.

    Parabolic interpolation on the dB bins refines the frequency and peak
    level. THD sums harmonic amplitudes 2..N over the fundamental.
    """
    return peak_thd_from_db(
        decode_bins(magnitudes),
        sample_rate_hz,
        fft_size,
        harmonics=harmonics,
    )


def peak_thd_from_db(
    db: tuple[float, ...] | list[float],
    sample_rate_hz: int,
    fft_size: int,
    *,
    harmonics: int = 5,
) -> PeakResult:
    """Estimate peak frequency/dBFS and THD(%) from dBFS bin levels."""
    bins = len(db)
    if bins < 3 or sample_rate_hz <= 0 or fft_size <= 0:
        return PeakResult(0.0, DB_FLOOR, 0.0, 0)

    # Ignore DC (bin 0 at the end of the list).
    peak = 1
    for k in range(2, bins):
        if db[k] > db[peak]:
            peak = k

    y0 = float(db[peak - 1])
    y1 = float(db[peak])
    y2 = float(db[peak + 1]) if peak + 1 < bins else y1
    denom = y0 - 2.0 * y1 + y2
    delta = 0.5 * (y0 - y2) / denom if denom != 0.0 else 0.0
    if abs(delta) > 0.5:
        delta = 0.0
    freq = (peak + delta) * float(sample_rate_hz) / float(fft_size)
    peak_db = y1 - 0.25 * (y0 - y2) * delta

    # Linear relative amplitudes; arbitrary common scale cancels in THD.
    def amp(k: int) -> float:
        if k < 0 or k >= bins:
            return 0.0
        return 10.0 ** ((float(db[k]) - peak_db) / 20.0)

    fundamental = 10.0 ** ((peak_db - peak_db) / 20.0)  # 1.0 at fundamental
    harm_power = 0.0
    for h in range(2, harmonics + 1):
        target = peak * h
        if target >= bins - 1:
            break
        # Take the largest bin within +/-1 of the harmonic (window leakage).
        best = 0.0
        for k in range(max(1, target - 1), min(bins, target + 2)):
            if k == peak:
                continue
            best = max(best, amp(k))
        harm_power += best * best
    thd = 100.0 * math.sqrt(harm_power) / max(fundamental, 1e-12)
    return PeakResult(freq_hz=freq, dbfs=peak_db, thd_percent=thd, peak_bin=peak)

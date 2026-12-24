"""Pure-Python spectrum marker and trace math (no Qt dependency).

Markers use parabolic interpolation on the calibrated dBFS trace. Hold and
average traces operate on per-bin dBFS / linear power decoded from protocol v8
or v9 magnitude codes.
"""
from __future__ import annotations

import math
from array import array
from collections import deque
from dataclasses import dataclass

DB_FLOOR = -120.0
DB_SCALE = 256.0
MAX_AVG_FRAMES = 256


@dataclass(frozen=True)
class MarkerReading:
    bin_index: int
    freq_hz: float
    dbfs: float
    delta_bin: float = 0.0


@dataclass(frozen=True)
class MarkerDelta:
    delta_freq_hz: float
    delta_db: float


def code_to_db(code: int) -> float:
    return max(DB_FLOOR, float(code) / DB_SCALE + DB_FLOOR)


def decode_bins(magnitudes: tuple[int, ...] | list[int] | array) -> list[float]:
    return [code_to_db(int(v)) for v in magnitudes]


def find_peak_bin(
    magnitudes: tuple[int, ...] | list[int] | array,
    *,
    ignore_dc: bool = True,
) -> int:
    """Return the bin index with the largest calibrated magnitude."""
    bins = len(magnitudes)
    if bins == 0:
        return 0
    start = 1 if ignore_dc and bins > 1 else 0
    peak = start
    peak_db = code_to_db(int(magnitudes[peak]))
    for k in range(start + 1, bins):
        db = code_to_db(int(magnitudes[k]))
        if db > peak_db:
            peak = k
            peak_db = db
    return peak


def find_next_peak(
    magnitudes: tuple[int, ...] | list[int] | array,
    exclude_bins: tuple[int, ...] | list[int] = (),
    *,
    ignore_dc: bool = True,
    min_separation: int = 3,
    start_bin: int = 0,
    end_bin: int | None = None,
) -> int:
    """Return the highest local peak not near an excluded bin.

    The first call finds the global peak; subsequent calls with existing marker
    bins find the next-highest distinct local peak (e.g. M2 = second-highest).
    Optional start_bin/end_bin restrict the search to a selected frequency
    range (inclusive bin indices).
    """
    bins = len(magnitudes)
    if bins == 0:
        return 0
    start = max(0, int(start_bin))
    end = (bins - 1) if end_bin is None else min(bins - 1, int(end_bin))
    if ignore_dc and (bins > 1) and (start == 0):
        start = 1
    if start > end:
        start = max(0, min(bins - 1, int(start_bin)))
        end = max(start, min(bins - 1, end))
    excluded = [int(b) for b in exclude_bins]

    def blocked(k: int) -> bool:
        return any(abs(k - e) <= min_separation for e in excluded)

    candidates: list[int] = []
    for k in range(start, end + 1):
        value = int(magnitudes[k])
        left = int(magnitudes[k - 1]) if k > 0 else -1
        right = int(magnitudes[k + 1]) if k + 1 < bins else -1
        if value > left and value >= right and not blocked(k):
            candidates.append(k)
    if candidates:
        return min(candidates, key=lambda k: (-int(magnitudes[k]), k))

    # Flat/noisy spectra with no strict local maximum: fall back to the highest
    # unblocked bin within the selected range.
    for k in sorted(range(start, end + 1), key=lambda i: (-int(magnitudes[i]), i)):
        if not blocked(k):
            return k
    return min(range(start, end + 1), key=lambda k: (-int(magnitudes[k]), k))


def find_next_peak_db(
    db_values: tuple[float, ...] | list[float],
    exclude_bins: tuple[int, ...] | list[int] = (),
    *,
    ignore_dc: bool = True,
    min_separation: int = 3,
    start_bin: int = 0,
    end_bin: int | None = None,
) -> int:
    """Find the next-highest distinct local peak over dB bin levels."""
    bins = len(db_values)
    if bins == 0:
        return 0
    start = max(0, int(start_bin))
    end = (bins - 1) if end_bin is None else min(bins - 1, int(end_bin))
    if ignore_dc and (bins > 1) and (start == 0):
        start = 1
    if start > end:
        start = max(0, min(bins - 1, int(start_bin)))
        end = max(start, min(bins - 1, end))
    excluded = [int(b) for b in exclude_bins]

    def blocked(k: int) -> bool:
        return any(abs(k - e) <= min_separation for e in excluded)

    candidates: list[int] = []
    for k in range(start, end + 1):
        value = float(db_values[k])
        left = float(db_values[k - 1]) if k > 0 else -1e9
        right = float(db_values[k + 1]) if k + 1 < bins else -1e9
        if value > left and value >= right and not blocked(k):
            candidates.append(k)
    if candidates:
        return min(candidates, key=lambda k: (-float(db_values[k]), k))
    for k in sorted(range(start, end + 1), key=lambda i: (-float(db_values[i]), i)):
        if not blocked(k):
            return k
    return min(range(start, end + 1), key=lambda k: (-float(db_values[k]), k))


def marker_reading(
    magnitudes: tuple[int, ...] | list[int] | array,
    sample_rate_hz: int,
    fft_size: int,
    bin_index: int,
) -> MarkerReading:
    """Calibrated marker reading with parabolic frequency/dB interpolation."""
    db_values = [code_to_db(int(v)) for v in magnitudes]
    return marker_reading_db(db_values, sample_rate_hz, fft_size, bin_index)


def marker_reading_db(
    db_values: tuple[float, ...] | list[float],
    sample_rate_hz: int,
    fft_size: int,
    bin_index: int,
) -> MarkerReading:
    bins = len(db_values)
    if bins == 0 or sample_rate_hz <= 0 or fft_size <= 0:
        return MarkerReading(0, 0.0, DB_FLOOR, 0.0)
    index = max(0, min(bins - 1, int(bin_index)))
    y1 = max(DB_FLOOR, float(db_values[index]))
    y0 = max(DB_FLOOR, float(db_values[index - 1])) if index > 0 else y1
    y2 = max(DB_FLOOR, float(db_values[index + 1])) if index + 1 < bins else y1
    denom = y0 - 2.0 * y1 + y2
    delta = 0.5 * (y0 - y2) / denom if denom != 0.0 else 0.0
    if abs(delta) > 0.5:
        delta = 0.0
    freq = (index + delta) * float(sample_rate_hz) / float(fft_size)
    dbfs = max(DB_FLOOR, y1 - 0.25 * (y0 - y2) * delta)
    return MarkerReading(index, freq, dbfs, delta)


def marker_delta(reference: MarkerReading, target: MarkerReading) -> MarkerDelta:
    """Delta between two calibrated-trace markers (dB differences cancel offset)."""
    return MarkerDelta(
        delta_freq_hz=target.freq_hz - reference.freq_hz,
        delta_db=target.dbfs - reference.dbfs,
    )


class TraceAccumulator:
    """Per-bin max hold, min hold and linear-power average over frames."""

    def __init__(self, avg_frames: int = 16, bins: int = 2049) -> None:
        self._avg_frames = max(1, min(MAX_AVG_FRAMES, int(avg_frames)))
        self._bins = max(1, int(bins))
        self._history: deque[array] = deque()
        self._sum = array("d", [0.0]) * self._bins
        self.max_hold = array("d", [DB_FLOOR]) * self._bins
        self.min_hold = array("d", [120.0]) * self._bins
        self.avg = array("d", [DB_FLOOR]) * self._bins
        self.frames = 0

    @property
    def bins(self) -> int:
        return self._bins

    @property
    def avg_frames(self) -> int:
        return self._avg_frames

    @property
    def window_count(self) -> int:
        return len(self._history)

    def reset(self) -> None:
        self._history.clear()
        self._sum = array("d", [0.0]) * self._bins
        self.max_hold = array("d", [DB_FLOOR]) * self._bins
        self.min_hold = array("d", [120.0]) * self._bins
        self.avg = array("d", [DB_FLOOR]) * self._bins
        self.frames = 0

    def set_avg_frames(self, frames: int) -> None:
        frames = max(1, min(MAX_AVG_FRAMES, int(frames)))
        if frames == self._avg_frames:
            return
        self._avg_frames = frames
        while len(self._history) > frames:
            old = self._history.popleft()
            for k in range(self._bins):
                self._sum[k] -= old[k]
        self._recompute_average()

    def _reset_for_bins(self, bins: int) -> None:
        self._bins = max(1, int(bins))
        self.reset()

    def _recompute_average(self) -> None:
        count = len(self._history)
        if count == 0:
            self.avg = array("d", [DB_FLOOR]) * self._bins
            return
        values = array("d", [0.0]) * self._bins
        inv = 1.0 / float(count)
        for k in range(self._bins):
            power = self._sum[k] * inv
            db = 10.0 * math.log10(power) if power > 0.0 else DB_FLOOR
            values[k] = max(DB_FLOOR, db)
        self.avg = values

    def push(self, magnitudes: tuple[int, ...] | list[int] | array) -> None:
        bins = len(magnitudes)
        if bins == 0:
            return
        if bins != self._bins:
            self._reset_for_bins(bins)
        powers = array("d", [0.0]) * bins
        for k, code in enumerate(magnitudes):
            db = code_to_db(int(code))
            if db > self.max_hold[k]:
                self.max_hold[k] = db
            if db < self.min_hold[k]:
                self.min_hold[k] = db
            power = 10.0 ** (db / 10.0)
            powers[k] = power
            self._sum[k] += power
        self._history.append(powers)
        while len(self._history) > self._avg_frames:
            old = self._history.popleft()
            for k in range(bins):
                self._sum[k] -= old[k]
        self._recompute_average()
        self.frames += 1

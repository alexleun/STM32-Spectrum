from __future__ import annotations

import math

import pytest

from stm32spectrum.spectrum_traces import (
    DB_FLOOR,
    TraceAccumulator,
    find_next_peak,
    find_peak_bin,
    marker_delta,
    marker_reading,
)


def db_code(db: float) -> int:
    return int(round((db + 120.0) * 256.0))


def test_marker_interpolation_and_delta() -> None:
    bins = [db_code(-120.0)] * 513
    bins[10] = db_code(-10.0)
    bins[11] = db_code(-6.0)
    bins[12] = db_code(-10.0)
    reading = marker_reading(bins, sample_rate_hz=100000, fft_size=1024, bin_index=11)
    assert reading.bin_index == 11
    assert reading.freq_hz == pytest.approx(11 * 100000 / 1024, abs=1e-6)
    assert reading.dbfs == pytest.approx(-6.0, abs=0.01)

    ref = marker_reading(bins, 100000, 1024, 10)
    delta = marker_delta(ref, reading)
    assert delta.delta_db == pytest.approx(reading.dbfs - ref.dbfs, abs=1e-9)
    assert delta.delta_freq_hz == pytest.approx(reading.freq_hz - ref.freq_hz, abs=1e-9)

    # Parabolic refinement for an off-bin peak: symmetric neighbours above/below.
    off = [db_code(-120.0)] * 513
    off[20] = db_code(-9.0)
    off[21] = db_code(-6.0)
    off[22] = db_code(-7.0)
    result = marker_reading(off, 100000, 1024, 21)
    assert 21.0 < 21 + result.delta_bin
    assert result.freq_hz > 21 * 100000 / 1024


def test_find_peak_bin_ignores_dc() -> None:
    bins = [db_code(-1.0)] + [db_code(-100.0)] * 512
    bins[200] = db_code(-6.0)
    assert find_peak_bin(bins) == 200
    assert find_peak_bin(bins, ignore_dc=False) == 0


def test_find_next_peak_returns_second_and_third_highest() -> None:
    bins = [db_code(-120.0)] * 513
    bins[100] = db_code(-6.0)
    bins[102] = db_code(-15.0)   # close sidelobe should be skipped after M1
    bins[110] = db_code(-20.0)   # second-highest distinct peak
    bins[200] = db_code(-30.0)   # third-highest distinct peak
    assert find_next_peak(bins) == 100
    assert find_next_peak(bins, [100]) == 110
    assert find_next_peak(bins, [100, 110]) == 200
    assert find_next_peak(bins, [100, 110, 200]) == 1


def test_find_next_peak_flat_fallback() -> None:
    flat = [db_code(-80.0)] * 16
    assert find_next_peak(flat) == 1
    assert find_next_peak(flat, [1], min_separation=0) == 2


def test_hold_traces_and_linear_power_average() -> None:
    acc = TraceAccumulator(avg_frames=2, bins=4)
    acc.push([db_code(-6.0), db_code(-12.0), db_code(-120.0), db_code(0.0)])
    acc.push([db_code(-12.0), db_code(-6.0), db_code(-120.0), db_code(-6.0)])
    assert acc.frames == 2
    assert acc.max_hold[0] == pytest.approx(-6.0)
    assert acc.min_hold[0] == pytest.approx(-12.0)
    expected0 = 10.0 * math.log10((10 ** (-6 / 10) + 10 ** (-12 / 10)) / 2.0)
    assert acc.avg[0] == pytest.approx(max(DB_FLOOR, expected0), abs=0.01)
    assert acc.avg[1] == pytest.approx(max(DB_FLOOR, expected0), abs=0.01)
    assert acc.avg[2] == pytest.approx(-120.0)

    # Rolling window drops the oldest frame once N frames are exceeded.
    acc.push([db_code(0.0), db_code(0.0), db_code(0.0), db_code(0.0)])
    assert acc.window_count == 2
    assert acc.max_hold[0] == pytest.approx(0.0)
    assert acc.min_hold[0] == pytest.approx(-12.0)
    expected_window = 10.0 * math.log10((10 ** (-12 / 10) + 1.0) / 2.0)
    assert acc.avg[0] == pytest.approx(expected_window, abs=0.01)

    acc.set_avg_frames(1)
    assert acc.window_count == 1
    assert acc.avg[0] == pytest.approx(0.0)
    acc.reset()
    assert acc.frames == 0
    assert acc.window_count == 0
    assert acc.max_hold[0] == pytest.approx(DB_FLOOR)

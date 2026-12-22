"""Tests for the protocol v7 spectrum bench tool helpers."""
from __future__ import annotations

import importlib.util
import math
from array import array
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
TOOL = ROOT / "tools" / "spectrum_check.py"


def load_tool():
    spec = importlib.util.spec_from_file_location("spectrum_check", TOOL)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def tone(frames: int, freq_hz: float, rate_hz: int = 100000,
         phase_samples: float = 0.0, amp: float = 1600.0,
         offset: float = 2048.0) -> array:
    out = array("H")
    for n in range(frames):
        phase = 2.0 * math.pi * freq_hz * (n + phase_samples) / rate_hz
        out.append(int(round(offset + amp * math.sin(phase))))
    return out


def test_estimate_lag_zero_for_identical_tone() -> None:
    tool = load_tool()
    x = tone(8192, 5000.0)
    y = array("H", x)
    lag, corr = tool.estimate_lag_samples(x, y)
    assert lag is not None
    assert abs(lag) < 0.05
    assert corr > 0.99


def test_estimate_lag_detects_one_sample_later_channel() -> None:
    tool = load_tool()
    # CH1 sampled one sample later than CH0: y[n] = x[n + 1].
    x = tone(8192, 5000.0)
    y = tone(8192, 5000.0, phase_samples=1.0)
    lag, corr = tool.estimate_lag_samples(x, y)
    assert lag is not None
    assert abs(lag + 1.0) < 0.1
    assert corr > 0.99
    skew_us = -lag * (1e6 / 100000)
    assert abs(skew_us - 10.0) < 1.0


def test_estimate_lag_requires_enough_samples() -> None:
    tool = load_tool()
    x = tone(100, 5000.0)
    lag, corr = tool.estimate_lag_samples(x, x)
    assert lag is None
    assert corr == 0.0


def test_v7_tool_constants_match_protocol() -> None:
    tool = load_tool()
    from stm32spectrum import protocol as p

    assert tool.SPEC_VERSION == p.SPECTRUM_PROTOCOL_VERSION
    assert tool.SPEC_CHANNELS == p.SPECTRUM_CHANNELS
    assert tool.SPEC_FRAMES == p.SPECTRUM_FRAMES
    assert tool.SPEC_RATE == p.SPECTRUM_RATE_HZ
    assert tool.SPEC_RATES == p.SPECTRUM_RATES
    assert tool.SPEC_PAYLOAD == p.SPECTRUM_FRAMES * p.SPECTRUM_CHANNELS * 2
    assert tool.SPEC_DATAGRAM == 1056

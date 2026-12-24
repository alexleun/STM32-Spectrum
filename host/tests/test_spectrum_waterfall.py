from __future__ import annotations

import gzip
import json

import pytest

from stm32spectrum import spectrum_project as sp
from stm32spectrum import spectrum_waterfall as wf


def make_codes(bins: int, peak_bin: int, code: int = 2048) -> list[int]:
    values = [0] * bins
    if 0 <= peak_bin < bins:
        values[peak_bin] = code
    return values


def test_colormaps_are_colourful_and_validated() -> None:
    for name in wf.COLORMAP_NAMES:
        colors = wf.colormap_colors(name)
        assert len(colors) == 256
        assert all(len(rgb) == 3 and all(0 <= v <= 255 for v in rgb) for rgb in colors)
    turbo = wf.colormap_colors("turbo")
    assert len(set(turbo)) > 100
    assert turbo[0] != turbo[-1]
    grayscale = wf.colormap_colors("grayscale")
    assert all(r == g == b for r, g, b in grayscale)
    assert grayscale[0] == (0, 0, 0)
    assert grayscale[-1] == (255, 255, 255)
    with pytest.raises(sp.SpectrumFileError, match="unknown colormap"):
        wf.colormap_colors("nope")


def test_history_append_trim_decimate_and_copy() -> None:
    history = wf.WaterfallHistory(
        channels=2, bins=8, history_seconds=100.0, max_rows=5
    )
    for index in range(10):
        history.append(
            float(index),
            make_codes(8, index % 8, 1000 + index),
            make_codes(8, (index + 1) % 8, 2000 + index),
        )
    assert history.count <= 5
    assert history.latest_timestamp == 9.0
    timestamps = history.timestamps()
    assert timestamps == sorted(timestamps)
    assert history.rows_for_channel(0)[-1][1] == 1009
    assert history.rows_for_channel(1)[-1][2] == 2009
    assert history.rows_for_channel(2) == []

    clone = history.copy()
    clone.clear()
    assert clone.count == 0
    assert history.count > 0

    history.set_history_seconds(1.0)
    assert history.history_seconds == 1.0
    # Only rows within one second of the newest row remain.
    assert all(ts >= 9.0 - 1.0 for ts in history.timestamps())
    assert history.latest_timestamp == 9.0

    history.set_bins(4)
    assert history.count == 0
    assert history.bins == 4
    with pytest.raises(ValueError, match="history_seconds must be >="):
        history.set_history_seconds(0.0)


def test_history_hf_single_channel_and_code_validation() -> None:
    history = wf.WaterfallHistory(channels=1, bins=4, history_seconds=10.0)
    history.append(1.0, [1, 2, 3, 4])
    assert history.count == 1
    assert history.rows_for_channel(0)[0].tolist() == [1, 2, 3, 4]
    with pytest.raises(ValueError, match="mag_ch1 is required"):
        wf.WaterfallHistory(channels=2, bins=4).append(1.0, [1, 2, 3, 4])
    with pytest.raises(ValueError, match="0..65535"):
        history.append(2.0, [1, 2, 3, 70000])
    with pytest.raises(ValueError, match="channels must be"):
        wf.WaterfallHistory(channels=3)


def test_waterfall_capture_round_trip_production_and_hf(tmp_path) -> None:
    history = wf.WaterfallHistory(channels=2, bins=16, history_seconds=3600.0, max_rows=64)
    for index in range(3):
        history.append(
            1_700_000_000.0 + index * 2.5,
            make_codes(16, index + 1, 4096 + index),
            make_codes(16, index + 2, 8192 + index),
        )
    capture = wf.make_waterfall_capture(
        history,
        source_gui=sp.GUI_PRODUCTION,
        sample_rate_hz=500000,
        fft_size=30,
        app_version="0.4.0",
        label="site-walk",
        saved_at="2026-12-24T00:00:00Z",
    )
    path = tmp_path / "site.spectrum-waterfall.json.gz"
    wf.save_waterfall_file(path, capture)
    assert path.exists()
    with gzip.open(path, "rt", encoding="utf-8") as handle:
        raw = json.load(handle)
    assert raw["schema"] == wf.WATERFALL_SCHEMA
    assert raw["channels"] == 2
    assert len(raw["rows_ch0"]) == 3

    loaded = wf.load_waterfall_file(path, expected_source_gui=sp.GUI_PRODUCTION)
    assert loaded.source_gui == sp.GUI_PRODUCTION
    assert loaded.sample_rate_hz == 500000
    assert loaded.fft_size == 30
    assert loaded.label == "site-walk"
    assert loaded.history.history_seconds == 3600.0
    assert loaded.history.timestamps() == history.timestamps()
    assert loaded.history.rows_for_channel(0)[1].tolist() == history.rows_for_channel(0)[1].tolist()
    assert loaded.history.rows_for_channel(1)[2].tolist() == history.rows_for_channel(1)[2].tolist()

    hf_history = wf.WaterfallHistory(channels=1, bins=16, history_seconds=120.0)
    hf_history.append(1_700_000_000.0, make_codes(16, 3, 9000))
    hf_capture = wf.make_waterfall_capture(
        hf_history,
        source_gui=sp.GUI_HF,
        sample_rate_hz=5400000,
        fft_size=30,
    )
    hf_path = tmp_path / "hf.spectrum-waterfall.json.gz"
    wf.save_waterfall_file(hf_path, hf_capture)
    hf_loaded = wf.load_waterfall_file(hf_path, expected_source_gui=sp.GUI_HF)
    assert hf_loaded.source_gui == sp.GUI_HF
    assert hf_loaded.history.channels == 1
    assert hf_loaded.label == "hf.spectrum-waterfall"
    with pytest.raises(sp.SpectrumFileError, match="expected"):
        wf.load_waterfall_file(hf_path, expected_source_gui=sp.GUI_PRODUCTION)
    with pytest.raises(sp.SpectrumFileError, match="expected"):
        wf.load_waterfall_file(path, expected_source_gui=sp.GUI_HF)


def test_waterfall_file_validation_errors(tmp_path) -> None:
    history = wf.WaterfallHistory(channels=1, bins=8, history_seconds=10.0)
    history.append(100.0, make_codes(8, 1))
    capture = wf.make_waterfall_capture(
        history, source_gui=sp.GUI_PRODUCTION, sample_rate_hz=100000, fft_size=14
    )
    valid = wf.capture_to_dict(capture)

    bad = tmp_path / "bad.json.gz"
    bad.write_bytes(b"not gzip data")
    with pytest.raises(sp.SpectrumFileError, match="invalid waterfall file"):
        wf.load_waterfall_file(bad)

    with pytest.raises(sp.SpectrumFileError, match="cannot write"):
        wf.save_waterfall_file(tmp_path / "missing" / "file.gz", capture)

    cases = [
        ({**valid, "schema": "other"}, "schema"),
        ({**valid, "version": 2}, "version"),
        ({**valid, "source_gui": "bad"}, "source_gui"),
        ({**valid, "channels": 2}, "rows_ch1"),
        ({**valid, "bins": 4}, "bins must equal"),
        ({**valid, "fft_size": 0}, "fft_size"),
        ({**valid, "sample_rate_hz": 0}, "sample_rate_hz"),
        ({**valid, "history_seconds": 0}, "history_seconds"),
        ({**valid, "max_rows": 1}, "max_rows"),
        ({**valid, "timestamps": [100.0, 101.0]}, "length must match"),
        ({**valid, "timestamps": [101.0, 100.0]}, "non-decreasing"),
        ({**valid, "rows_ch0": ["!!notbase64!!"]}, "base64"),
        ({**valid, "rows_ch0": ["AA=="]}, "exactly 8"),
    ]
    for payload, expected in cases:
        with pytest.raises(sp.SpectrumFileError, match=expected):
            wf._validate_common(payload)

    # Non-monotonic timestamps with matching row count also fail.
    payload = dict(valid)
    payload["timestamps"] = [101.0, 100.0]
    payload["rows_ch0"] = [valid["rows_ch0"][0], valid["rows_ch0"][0]]
    with pytest.raises(sp.SpectrumFileError, match="non-decreasing"):
        wf._validate_common(payload)

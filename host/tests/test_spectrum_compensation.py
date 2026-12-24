from __future__ import annotations

import json

import pytest

from stm32spectrum import spectrum_compensation as comp


def small_calibration(
    source_gui: str = comp.GUI_PRODUCTION,
    channel: str = "ch0",
) -> comp.ResponseCalibration:
    return comp.ResponseCalibration(
        source_gui=source_gui,
        channel=channel,
        sample_rate_hz=8000,
        fft_size=8,
        bins=5,
        window="hann",
        avg=1,
        max_hold_dbfs=(-120.0, -40.0, -35.0, -30.0, -45.0),
        label="small",
    )


def test_response_file_round_trip_and_validation(tmp_path) -> None:
    calibration = comp.ResponseCalibration(
        source_gui=comp.GUI_PRODUCTION,
        channel="ch1",
        sample_rate_hz=100000,
        fft_size=1024,
        bins=513,
        window="flattop",
        avg=8,
        max_hold_dbfs=tuple([-40.0] * 513),
        app_version="0.5.0",
        label="site response",
    )
    path = tmp_path / "site.spectrum-response.json"
    comp.save_response_file(path, calibration)
    raw = json.loads(path.read_text(encoding="utf-8"))
    assert raw["schema"] == comp.RESPONSE_SCHEMA
    assert len(raw["max_hold_dbfs"]) == 513
    loaded = comp.load_response_file(path, expected_source_gui=comp.GUI_PRODUCTION)
    assert loaded.channel == "ch1"
    assert loaded.window == "flattop"
    assert loaded.avg == 8
    assert loaded.bins == 513
    assert loaded.label == "site response"

    hf = comp.response_from_max_hold(
        [-50.0] * 513,
        source_gui=comp.GUI_HF,
        channel="ch0",
        sample_rate_hz=5400000,
        fft_size=1024,
        window="hann",
        avg=4,
    )
    hf_path = tmp_path / "hf.spectrum-response.json"
    comp.save_response_file(hf_path, hf)
    hf_loaded = comp.load_response_file(hf_path, expected_source_gui=comp.GUI_HF)
    assert hf_loaded.label == "hf"
    with pytest.raises(comp.CompensationError, match="expected 'spectrum'"):
        comp.load_response_file(hf_path, expected_source_gui=comp.GUI_PRODUCTION)
    with pytest.raises(comp.CompensationError, match="HF response calibration channel"):
        comp.response_from_max_hold(
            [-50.0] * 513,
            source_gui=comp.GUI_HF,
            channel="ch1",
            sample_rate_hz=5400000,
            fft_size=1024,
            window="hann",
            avg=4,
        )


def test_response_validation_errors(tmp_path) -> None:
    history_values = [-40.0] * 513
    valid_cal = comp.ResponseCalibration(
        source_gui=comp.GUI_PRODUCTION,
        channel="ch0",
        sample_rate_hz=100000,
        fft_size=1024,
        bins=513,
        window="hann",
        avg=4,
        max_hold_dbfs=tuple(history_values),
    )
    valid = valid_cal.to_dict()
    cases = [
        ({**valid, "schema": "other"}, "schema"),
        ({**valid, "version": 2}, "version"),
        ({**valid, "source_gui": "bad"}, "source_gui"),
        ({**valid, "channel": "ch2"}, "channel"),
        ({**valid, "fft_size": 512}, "fft_size"),
        ({**valid, "bins": 10}, "bins must equal"),
        ({**valid, "window": "bad"}, "window"),
        ({**valid, "avg": 0}, "avg"),
        ({**valid, "max_hold_dbfs": valid["max_hold_dbfs"][:-1]}, "exactly 513"),
        ({**valid, "max_hold_dbfs": [1.0] * 513}, "within -120..0"),
        ({**valid, "max_hold_dbfs": [float("nan")] * 513}, "finite"),
    ]
    for payload, expected in cases:
        with pytest.raises(comp.CompensationError, match=expected):
            comp.validate_response_dict(payload)

    bad = tmp_path / "bad.spectrum-response.json"
    bad.write_text("{broken", encoding="utf-8")
    with pytest.raises(comp.CompensationError, match="invalid response JSON"):
        comp.load_response_file(bad)
    with pytest.raises(comp.CompensationError, match="cannot read"):
        comp.load_response_file(tmp_path / "missing.spectrum-response.json")
    with pytest.raises(comp.CompensationError, match="cannot write"):
        comp.save_response_file(tmp_path / "missing" / "out.json", valid_cal)


def test_compensation_settings_and_project_section() -> None:
    defaults = comp.CompensationSettings()
    assert defaults.enabled is False
    assert defaults.reference_mode == "max"
    assert defaults.strength_percent == 100.0
    assert defaults.max_boost_db == 20.0
    assert defaults.max_cut_db == 20.0
    assert comp.validate_settings(defaults) == defaults
    assert comp.settings_from_dict(None) == defaults

    settings = comp.CompensationSettings(
        enabled=True,
        reference_mode="fixed",
        reference_db=-35.0,
        reference_freq_hz=1_250_000.0,
        strength_percent=75.0,
        offset_db=2.5,
        smoothing_bins=5,
        max_boost_db=12.0,
        max_cut_db=8.0,
    )
    assert comp.settings_from_dict(settings.to_dict()) == settings

    calibration = comp.response_from_max_hold(
        [-40.0] * 513,
        source_gui=comp.GUI_PRODUCTION,
        channel="ch0",
        sample_rate_hz=100000,
        fft_size=1024,
        window="hann",
        avg=4,
        label="small",
    )
    payload = comp.project_compensation_payload(
        settings, calibration, expected_gui=comp.GUI_PRODUCTION
    )
    assert payload["enabled"] is True
    assert payload["calibration"]["label"] == "small"
    normalized = comp.validate_project_compensation(
        payload, expected_gui=comp.GUI_PRODUCTION
    )
    assert normalized == payload
    restored = comp.calibration_from_payload(normalized["calibration"])
    assert restored is not None and restored.max_hold_dbfs == calibration.max_hold_dbfs

    with pytest.raises(comp.CompensationError, match="compensation.reference_mode"):
        comp.settings_from_dict({"reference_mode": "bad"})
    for mutation, expected in (
        ({"strength_percent": 101}, "strength_percent"),
        ({"offset_db": 61}, "offset_db"),
        ({"smoothing_bins": -1}, "smoothing_bins"),
        ({"max_boost_db": -1}, "max_boost_db"),
        ({"reference_freq_hz": 0}, "reference_freq_hz"),
        ({"enabled": "yes"}, "enabled"),
    ):
        with pytest.raises(comp.CompensationError, match=expected):
            comp.settings_from_dict(mutation)

    with pytest.raises(comp.CompensationError, match="expected 'spectrum_hf'"):
        comp.validate_project_compensation(
            payload, expected_gui=comp.GUI_HF
        )


def test_compute_correction_max_fixed_and_dc() -> None:
    calibration = small_calibration()
    live = dict(live_sample_rate_hz=8000, live_fft_size=8, live_bins=5)

    correction = comp.compute_correction(
        calibration, comp.CompensationSettings(), **live
    )
    assert correction == pytest.approx([0.0, 10.0, 5.0, 0.0, 15.0])

    # Strength and offset scale/translate before clamping.
    correction = comp.compute_correction(
        calibration,
        comp.CompensationSettings(
            strength_percent=50.0, offset_db=-5.0, max_boost_db=3.0, max_cut_db=4.0
        ),
        **live,
    )
    assert correction == pytest.approx([0.0, 2.5, 0.0, -2.5, 3.0])
    correction = comp.compute_correction(
        calibration,
        comp.CompensationSettings(
            offset_db=-10.0, max_boost_db=3.0, max_cut_db=4.0
        ),
        **live,
    )
    assert correction == pytest.approx([0.0, 0.0, -4.0, -4.0, 3.0])

    # Fixed reference.
    correction = comp.compute_correction(
        calibration,
        comp.CompensationSettings(reference_mode="fixed", reference_db=-25.0),
        **live,
    )
    assert correction == pytest.approx([0.0, 15.0, 10.0, 5.0, 20.0])

    # Reference at frequency: response at 2000 Hz = -35.
    correction = comp.compute_correction(
        calibration,
        comp.CompensationSettings(
            reference_mode="frequency", reference_freq_hz=2000.0
        ),
        **live,
    )
    assert correction == pytest.approx([0.0, 5.0, 0.0, -5.0, 10.0])


def test_compute_correction_smoothing_interpolation_and_errors() -> None:
    calibration = small_calibration()
    # Smoothing changes response; DC correction remains zero and clamps apply.
    smoothed = comp.compute_correction(
        calibration,
        comp.CompensationSettings(smoothing_bins=3, max_boost_db=20.0),
        live_sample_rate_hz=8000,
        live_fft_size=8,
        live_bins=5,
    )
    assert smoothed[0] == 0.0
    assert smoothed[1] == pytest.approx(20.0)
    assert smoothed[2] == pytest.approx(0.0)
    assert smoothed[3] == pytest.approx(5.0 / 3.0)
    assert smoothed[4] == pytest.approx(2.5)

    # Live grid at 500 Hz spacing: below cal_min -> 0, linear interp between cal bins.
    interp = comp.compute_correction(
        calibration,
        comp.CompensationSettings(),
        live_sample_rate_hz=4000,
        live_fft_size=8,
        live_bins=5,
    )
    assert interp == pytest.approx([0.0, 0.0, 10.0, 7.5, 5.0])

    # Live bins above calibration Nyquist get zero correction.
    outside = comp.compute_correction(
        calibration,
        comp.CompensationSettings(),
        live_sample_rate_hz=16000,
        live_fft_size=8,
        live_bins=5,
    )
    assert outside == pytest.approx([0.0, 5.0, 15.0, 0.0, 0.0])

    with pytest.raises(comp.CompensationError, match="outside the calibrated range"):
        comp.compute_correction(
            calibration,
            comp.CompensationSettings(
                reference_mode="frequency", reference_freq_hz=10.0
            ),
            live_sample_rate_hz=8000,
            live_fft_size=8,
            live_bins=5,
        )
    with pytest.raises(comp.CompensationError, match="positive"):
        comp.compute_correction(
            calibration,
            comp.CompensationSettings(),
            live_sample_rate_hz=0,
            live_fft_size=8,
            live_bins=5,
        )
    assert comp.apply_correction_db([-10.0, -20.0], [2.0, -3.0]) == [-8.0, -23.0]
    with pytest.raises(comp.CompensationError, match="same length"):
        comp.apply_correction_db([-10.0], [2.0, 3.0])

from __future__ import annotations

import json
import time
from dataclasses import replace

import pytest

from stm32spectrum import spectrum_project as sp
from stm32spectrum.spectrum_client import SpectrumFrame


def make_frame(**overrides) -> SpectrumFrame:
    values = dict(
        frame_seq=7,
        timestamp_ms=12345,
        sample_rate_hz=100000,
        fft_size=1024,
        bins=513,
        window="hann",
        avg=4,
        sync_tick=99,
        mag_ch0=tuple([2048] * 513),
        mag_ch1=tuple([1024] * 513),
        phase_centideg=tuple([9000] * 513),
        received_at=time.time(),
    )
    values.update(overrides)
    return SpectrumFrame(**values)


def production_project() -> dict:
    return {
        "schema": sp.PROJECT_SCHEMA,
        "version": 1,
        "gui": sp.GUI_PRODUCTION,
        "saved_at": "2026-12-24T00:00:00Z",
        "app_version": "0.4.0",
        "connection": {"board": "192.168.1.60"},
        "analyzer": {
            "rate": 500000,
            "fft_size": 2048,
            "window": "flattop",
            "avg": 8,
            "fps": 10,
        },
        "display": {
            "amp_scale": "dBc",
            "log_frequency": True,
            "legend": True,
            "cursor": False,
            "ch0_visible": True,
            "ch1_visible": False,
            "diff": True,
            "ratio": False,
            "phase": False,
            "waterfall_channel": "CH1",
            "freq_start_khz": 10.0,
            "freq_stop_khz": 200.0,
        },
        "traces": {
            "channel": "CH1",
            "max_enabled": True,
            "min_enabled": False,
            "avg_enabled": True,
            "avg_frames": 32,
        },
        "markers": [{"bin": 205, "channel": 0}, {"bin": 410, "channel": 1}],
        "views": {
            "spectrum": True,
            "waterfall": False,
            "marker_table": True,
            "marker_click_add": True,
            "controls_visible": False,
        },
    }


def hf_project() -> dict:
    return {
        "schema": sp.PROJECT_SCHEMA,
        "version": 1,
        "gui": sp.GUI_HF,
        "saved_at": "2026-12-24T00:00:00Z",
        "app_version": "0.4.0",
        "connection": {"board": "192.168.1.61"},
        "analyzer": {
            "profile": "exp72",
            "mode": "triple_interl",
            "clock": 144,
            "rate": 7200000,
            "res": 10,
            "fft_size": 1024,
            "window": "blackmanharris",
            "avg": 2,
            "fps": 20,
        },
        "display": {
            "amp_scale": "dBFS",
            "log_frequency": False,
            "legend": False,
            "cursor": True,
            "ch0_live": False,
            "freq_start_khz": 100.0,
            "freq_stop_khz": 3000.0,
        },
        "traces": {
            "max_enabled": True,
            "min_enabled": True,
            "avg_enabled": False,
            "avg_frames": 8,
        },
        "markers": [{"bin": 400, "channel": 0}],
        "views": {
            "spectrum": True,
            "waterfall": True,
            "marker_table": False,
            "marker_click_add": False,
            "controls_visible": True,
        },
    }


def test_production_project_round_trip(tmp_path) -> None:
    normalized = sp.validate_project(production_project(), expected_gui=sp.GUI_PRODUCTION)
    path = tmp_path / "demo.spectrum-project.json"
    saved = sp.save_project_file(path, normalized)
    assert saved["analyzer"]["rate"] == 500000
    text = path.read_text(encoding="utf-8")
    assert '"schema": "stm32-spectrum-project"' in text
    loaded = sp.load_project_file(path, expected_gui=sp.GUI_PRODUCTION)
    assert loaded == normalized


def test_hf_project_round_trip_and_unknown_keys_ignored(tmp_path) -> None:
    raw = hf_project()
    raw["future_section"] = {"ignored": True}
    raw["display"]["future_option"] = 123
    normalized = sp.validate_project(raw, expected_gui=sp.GUI_HF)
    assert "future_section" not in normalized
    assert "future_option" not in normalized["display"]
    path = tmp_path / "hf.spectrum-project.json"
    sp.save_project_file(path, normalized)
    assert sp.load_project_file(path, expected_gui=sp.GUI_HF) == normalized


@pytest.mark.parametrize(
    "mutate, expected",
    [
        (lambda d: d.__setitem__("schema", "bad"), "schema"),
        (lambda d: d.__setitem__("version", 2), "version"),
        (lambda d: d.__setitem__("gui", "other"), "gui"),
        (lambda d: d.__setitem__("gui", sp.GUI_HF), "expected 'spectrum'"),
        (lambda d: d["analyzer"].__setitem__("rate", 12345), "analyzer.rate"),
        (lambda d: d["analyzer"].__setitem__("fft_size", 512), "analyzer.fft_size"),
        (lambda d: d["analyzer"].__setitem__("window", "bad"), "analyzer.window"),
        (lambda d: d["analyzer"].__setitem__("avg", 0), "analyzer.avg"),
        (lambda d: d["display"].__setitem__("freq_stop_khz", 999.0), "freq_stop_khz"),
        (lambda d: d["display"].__setitem__("freq_start_khz", -1.0), "freq_start_khz"),
        (lambda d: d["display"].__setitem__("freq_start_khz", 50.0)
         or d["display"].__setitem__("freq_stop_khz", 50.0), "greater"),
        (lambda d: d["markers"].append({"bin": 1, "channel": 0}) or
         d["markers"].extend([{"bin": 2, "channel": 0}] * 8), "at most"),
        (lambda d: d["markers"].__setitem__(0, {"bin": 2048, "channel": 0}), r"markers\[0\]\.bin"),
        (lambda d: d["markers"].__setitem__(0, {"bin": 2, "channel": 5}), r"markers\[0\]\.channel"),
    ],
)
def test_project_validation_rejects_bad_fields(mutate, expected) -> None:
    raw = production_project()
    mutate(raw)
    with pytest.raises(sp.SpectrumFileError, match=expected):
        sp.validate_project(raw, expected_gui=sp.GUI_PRODUCTION)


def test_project_validation_rejects_hf_mismatches() -> None:
    raw = hf_project()
    raw["analyzer"]["profile"] = "dual36"
    with pytest.raises(sp.SpectrumFileError, match="profile"):
        sp.validate_project(raw, expected_gui=sp.GUI_HF)

    raw = hf_project()
    raw["markers"][0]["channel"] = 1
    with pytest.raises(sp.SpectrumFileError, match="channel must be 0"):
        sp.validate_project(raw, expected_gui=sp.GUI_HF)

    raw = hf_project()
    raw["analyzer"]["res"] = 16
    with pytest.raises(sp.SpectrumFileError, match="analyzer.res"):
        sp.validate_project(raw, expected_gui=sp.GUI_HF)


def test_project_file_errors(tmp_path) -> None:
    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    with pytest.raises(sp.SpectrumFileError, match="invalid project JSON"):
        sp.load_project_file(bad)

    with pytest.raises(sp.SpectrumFileError, match="cannot read"):
        sp.load_project_file(tmp_path / "missing.json")

    missing = production_project()
    del missing["connection"]
    with pytest.raises(sp.SpectrumFileError, match="connection"):
        sp.validate_project(missing)

    path = tmp_path / "wrong.spectrum-project.json"
    sp.save_project_file(path, hf_project())
    with pytest.raises(sp.SpectrumFileError, match="expected"):
        sp.load_project_file(path, expected_gui=sp.GUI_PRODUCTION)


def test_reference_from_frame_round_trip_production(tmp_path) -> None:
    frame = make_frame()
    capture = sp.reference_from_frame(
        frame,
        source_gui=sp.GUI_PRODUCTION,
        app_version="0.4.0",
        saved_at="2026-12-24T00:00:00Z",
    )
    assert capture.bins == 513
    assert capture.mag_ch0 == frame.mag_ch0
    assert capture.mag_ch1 == frame.mag_ch1
    assert capture.phase_centideg == frame.phase_centideg
    path = tmp_path / "ref.spectrum-ref.json"
    sp.save_reference_file(path, capture)
    loaded = sp.load_reference_file(path, expected_source_gui=sp.GUI_PRODUCTION)
    assert loaded.label == "ref.spectrum-ref"
    assert loaded.mag_ch0 == capture.mag_ch0
    assert loaded.mag_ch1 == capture.mag_ch1
    assert loaded.phase_centideg == capture.phase_centideg
    assert loaded.sample_rate_hz == 100000
    assert loaded.fft_size == 1024


def test_reference_from_frame_hf_is_ch0_only(tmp_path) -> None:
    frame = make_frame()
    capture = sp.reference_from_frame(
        frame,
        source_gui=sp.GUI_HF,
        app_version="0.4.0",
        label="hf-test",
    )
    assert capture.mag_ch1 is None
    path = tmp_path / "hf-ref.spectrum-ref.json"
    sp.save_reference_file(path, capture)
    loaded = sp.load_reference_file(path, expected_source_gui=sp.GUI_HF)
    assert loaded.source_gui == sp.GUI_HF
    assert loaded.label == "hf-test"
    assert loaded.mag_ch1 is None
    assert loaded.mag_ch0 == frame.mag_ch0


def test_reference_validation_and_errors(tmp_path) -> None:
    frame = make_frame()
    capture = sp.reference_from_frame(frame, source_gui=sp.GUI_PRODUCTION)
    data = capture.to_dict()
    assert data["mag_ch0"][0] == 2048

    with pytest.raises(sp.SpectrumFileError, match="schema"):
        sp.validate_reference_dict({**data, "schema": "other"})
    with pytest.raises(sp.SpectrumFileError, match="version"):
        sp.validate_reference_dict({**data, "version": 9})
    with pytest.raises(sp.SpectrumFileError, match="source_gui"):
        sp.validate_reference_dict({**data, "source_gui": "bad"})
    with pytest.raises(sp.SpectrumFileError, match="bins must equal"):
        sp.validate_reference_dict({**data, "bins": 10})
    with pytest.raises(sp.SpectrumFileError, match="mag_ch0 must contain"):
        sp.validate_reference_dict({**data, "mag_ch0": data["mag_ch0"][:-1]})
    with pytest.raises(sp.SpectrumFileError, match="mag_ch0\\[1\\]"):
        bad = list(data["mag_ch0"])
        bad[1] = 70000
        sp.validate_reference_dict({**data, "mag_ch0": bad})
    with pytest.raises(sp.SpectrumFileError, match="required for production"):
        sp.validate_reference_dict({**data, "mag_ch1": None})
    with pytest.raises(sp.SpectrumFileError, match="phase_centideg"):
        bad_phase = list(data["phase_centideg"])
        bad_phase[0] = 18001
        sp.validate_reference_dict({**data, "phase_centideg": bad_phase})
    with pytest.raises(sp.SpectrumFileError, match="expected"):
        sp.validate_reference_dict(data, expected_source_gui=sp.GUI_HF)

    hf = sp.reference_from_frame(frame, source_gui=sp.GUI_HF).to_dict()
    with pytest.raises(sp.SpectrumFileError, match="required for production"):
        sp.validate_reference_dict({**hf, "source_gui": sp.GUI_PRODUCTION})
    hf_bad = {**hf, "fft_size": 0}
    with pytest.raises(sp.SpectrumFileError, match="fft_size"):
        sp.validate_reference_dict(hf_bad)

    bad_path = tmp_path / "bad-ref.json"
    bad_path.write_text("{broken", encoding="utf-8")
    with pytest.raises(sp.SpectrumFileError, match="invalid reference JSON"):
        sp.load_reference_file(bad_path)
    with pytest.raises(sp.SpectrumFileError, match="cannot read"):
        sp.load_reference_file(tmp_path / "missing-ref.json")
    text = tmp_path / "wrong-gui.json"
    sp.save_reference_file(text, capture)
    with pytest.raises(sp.SpectrumFileError, match="expected"):
        sp.load_reference_file(text, expected_source_gui=sp.GUI_HF)


def test_reference_optional_phase_and_label_default(tmp_path) -> None:
    frame = replace(make_frame(), phase_centideg=None)
    capture = sp.reference_from_frame(frame, source_gui=sp.GUI_PRODUCTION, label="")
    path = tmp_path / "capture.spectrum-ref.json"
    sp.save_reference_file(path, capture)
    loaded = sp.load_reference_file(path)
    assert loaded.phase_centideg is None
    assert loaded.label == "capture.spectrum-ref"


def test_project_channel_names_and_marker_channel_round_trip(tmp_path) -> None:
    raw = production_project()
    raw["channel_names"] = {
        "ch0": "DUT",
        "ch1": "Monitor",
        "ref0": "Golden CH0",
        "ref1": "Golden CH1",
    }
    raw["views"]["marker_channel"] = "ref0"
    raw["markers"].append({"bin": 1500, "channel": "ref0"})
    normalized = sp.validate_project(raw, expected_gui=sp.GUI_PRODUCTION)
    assert normalized["channel_names"]["ch0"] == "DUT"
    assert normalized["views"]["marker_channel"] == "ref0"
    assert normalized["markers"][-1] == {"bin": 1500, "channel": "ref0"}
    path = tmp_path / "named.spectrum-project.json"
    sp.save_project_file(path, normalized)
    assert sp.load_project_file(path) == normalized

    missing_names = production_project()
    defaults = sp.validate_project(missing_names)
    assert defaults["channel_names"] == sp.PRODUCTION_CHANNEL_NAMES
    assert defaults["views"]["marker_channel"] == "ch0"

    hf = hf_project()
    hf["channel_names"] = {"ch0": "Live CH0", "ref0": "Saved CH0"}
    hf["views"]["marker_channel"] = "ref0"
    hf["markers"].append({"bin": 300, "channel": "ref0"})
    hf_norm = sp.validate_project(hf, expected_gui=sp.GUI_HF)
    assert hf_norm["channel_names"] == {"ch0": "Live CH0", "ref0": "Saved CH0"}
    assert hf_norm["views"]["marker_channel"] == "ref0"


def test_project_channel_names_and_marker_channel_validation() -> None:
    raw = production_project()
    raw["channel_names"] = {"ch0": ""}
    with pytest.raises(sp.SpectrumFileError, match="channel_names.ch0"):
        sp.validate_project(raw)

    raw = production_project()
    raw["channel_names"] = {"ch0": "  DUT  "}
    normalized = sp.validate_project(raw)
    assert normalized["channel_names"]["ch0"] == "DUT"
    assert normalized["channel_names"]["ref1"] == "Ref CH1"

    raw = production_project()
    raw["views"]["marker_channel"] = "ref1"
    assert sp.validate_project(raw)["views"]["marker_channel"] == "ref1"

    raw = production_project()
    raw["views"]["marker_channel"] = "ref9"
    with pytest.raises(sp.SpectrumFileError, match="views.marker_channel"):
        sp.validate_project(raw)

    hf = hf_project()
    hf["views"]["marker_channel"] = "ch1"
    with pytest.raises(sp.SpectrumFileError, match="views.marker_channel"):
        sp.validate_project(hf, expected_gui=sp.GUI_HF)

    hf = hf_project()
    hf["channel_names"] = {"ch0": "HF Live", "ch1": "ignored", "ref0": "HF Ref"}
    normalized_hf = sp.validate_project(hf, expected_gui=sp.GUI_HF)
    assert normalized_hf["channel_names"] == {"ch0": "HF Live", "ref0": "HF Ref"}


def test_project_waterfall_settings_round_trip_and_validation(tmp_path) -> None:
    raw = production_project()
    raw["waterfall"] = {
        "history_seconds": 3600.0,
        "timestamps": False,
        "colormap": "plasma",
        "color_legend": False,
    }
    normalized = sp.validate_project(raw)
    assert normalized["waterfall"] == raw["waterfall"]
    path = tmp_path / "wf-settings.spectrum-project.json"
    sp.save_project_file(path, normalized)
    assert sp.load_project_file(path)["waterfall"] == raw["waterfall"]

    defaults = sp.validate_project(production_project())
    assert defaults["waterfall"] == sp.WATERFALL_DEFAULTS

    for mutation, expected in (
        ({"history_seconds": 0}, "waterfall.history_seconds"),
        ({"history_seconds": 90000}, "waterfall.history_seconds"),
        ({"timestamps": "yes"}, "waterfall.timestamps"),
        ({"colormap": "rainbow"}, "waterfall.colormap"),
        ({"color_legend": 1}, "waterfall.color_legend"),
    ):
        bad = production_project()
        bad["waterfall"] = {**sp.WATERFALL_DEFAULTS, **mutation}
        with pytest.raises(sp.SpectrumFileError, match=expected):
            sp.validate_project(bad)


def test_project_make_helpers_add_metadata() -> None:
    settings = {
        key: production_project()[key]
        for key in ("connection", "analyzer", "display", "traces", "markers", "views")
    }
    project = sp.make_project(
        sp.GUI_PRODUCTION,
        settings,
        app_version="0.4.0",
        saved_at="2026-12-24T00:00:00Z",
    )
    assert project["schema"] == sp.PROJECT_SCHEMA
    assert project["version"] == 1
    assert project["saved_at"] == "2026-12-24T00:00:00Z"
    assert project["app_version"] == "0.4.0"
    raw = json.loads(sp.serialize_project(project))
    assert raw["gui"] == sp.GUI_PRODUCTION

"""Packaged CoreMS TOMLs are LC-MS overrides vs CoreMS 4.2.0 defaults."""

from __future__ import annotations

import math
from pathlib import Path
from types import SimpleNamespace

import pytest

from corems.encapsulation.factory.parameters import LCMSParameters
from corems.encapsulation.factory.processingSetting import LiquidChromatographSetting
from corems.encapsulation.input.parameter_from_json import (
    _set_dict_data_lcms,
    load_and_set_toml_parameters_lcms,
)

try:
    import tomllib
except ImportError:  # pragma: no cover
    import tomli as tomllib

_PRESETS = Path(__file__).resolve().parents[1] / "src" / "presets"

# Keys MetabWatch actually uses that differ from CoreMS 4.2.0 defaults.
# Targeted files omit the untargeted intensity floors and the time window.
_SHARED_LC_KEYS = {
    "smooth_window",
    "consecutive_scan_min",
    "min_peak_datapoints",
    "ph_smooth_it",
    "mass_feature_cluster_rt_tolerance",
    "remove_mass_features_by_peak_metrics",
    "mass_feature_attribute_filter_dict",
    "verbose_processing",
}
_UNTARGETED_LC_KEYS = {
    "ph_inten_min_rel",
    "ph_persis_min_rel",
    "peak_picking_time_range",
}
_SEARCHES = ("targeted", "untargeted")

_PEAK_METRIC_FILTERS = {
    "noise_score_max": {"value": 0.8, "operator": ">="},
    "noise_score_min": {"value": 0.5, "operator": ">="},
    "gaussian_similarity": {"value": 0.7, "operator": ">="},
}
_HILIC_PNNL_KEYS = _SHARED_LC_KEYS | {"remove_redundant_mass_features"}
_HILIC_OLYMPIC_KEYS = set(_SHARED_LC_KEYS)
_RP_KEYS = _SHARED_LC_KEYS | {
    "mass_feature_cluster_mz_tolerance_rel",
    "remove_redundant_mass_features",
}

_EXPECTED_KEYS = {
    "hilic_metab_pnnl": _HILIC_PNNL_KEYS,
    "hilic_metab_olympic_eclipse01": _HILIC_OLYMPIC_KEYS,
    "rp_metab_pnnl": _RP_KEYS,
    "rp_metab_olympic_eclipse01": _RP_KEYS,
}


def _expected_keys(method: str, search: str) -> set[str]:
    keys = set(_EXPECTED_KEYS[method])
    if search == "untargeted":
        keys |= _UNTARGETED_LC_KEYS
    return keys


def _toml_path(method: str, search: str) -> Path:
    return _PRESETS / method / f"corems_{search}.toml"


def _load_toml(method: str, search: str) -> dict:
    return tomllib.loads(_toml_path(method, search).read_text(encoding="utf-8"))


def _apply(method: str, search: str) -> SimpleNamespace:
    obj = SimpleNamespace(parameters=LCMSParameters(use_defaults=True))
    load_and_set_toml_parameters_lcms(obj, _toml_path(method, search))
    return obj


@pytest.mark.parametrize("search", _SEARCHES)
@pytest.mark.parametrize("method", sorted(_EXPECTED_KEYS))
def test_preset_toml_is_lc_overrides_only(method: str, search: str) -> None:
    data = _load_toml(method, search)
    assert set(data) == {"LiquidChromatograph"}
    assert set(data["LiquidChromatograph"]) == _expected_keys(method, search)


@pytest.mark.parametrize("search", _SEARCHES)
@pytest.mark.parametrize("method", sorted(_EXPECTED_KEYS))
def test_preset_toml_loads_on_corems_defaults(method: str, search: str) -> None:
    lc = _apply(method, search).parameters.lc_ms
    default = LiquidChromatographSetting()

    assert lc.smooth_window == 9
    assert lc.consecutive_scan_min == 5
    assert lc.min_peak_datapoints == 2.0
    assert lc.ph_smooth_it == 0
    if search == "untargeted":
        assert lc.ph_inten_min_rel == 0.003
        assert lc.ph_persis_min_rel == 0.003
        start, end = lc.peak_picking_time_range
        assert start == 1.2
        assert math.isinf(end) and end > 0
    else:
        assert lc.ph_inten_min_rel == default.ph_inten_min_rel
        assert lc.ph_persis_min_rel == default.ph_persis_min_rel
        assert lc.ph_inten_min_abs == default.ph_inten_min_abs
        assert lc.peak_picking_time_range is None
    expected_rt_cluster = 0.15 if method.startswith("hilic_") else 0.1
    assert lc.mass_feature_cluster_rt_tolerance == expected_rt_cluster
    assert lc.remove_mass_features_by_peak_metrics is True
    assert lc.mass_feature_attribute_filter_dict == _PEAK_METRIC_FILTERS
    assert lc.verbose_processing is False
    # Unset LC keys keep CoreMS defaults used by this pipeline.
    assert lc.peak_picking_method == default.peak_picking_method
    assert lc.eic_tolerance_ppm == default.eic_tolerance_ppm
    assert lc.smooth_method == default.smooth_method


@pytest.mark.parametrize("search", _SEARCHES)
def test_hilic_pnnl_enables_redundant_feature_removal(search: str) -> None:
    lc = _apply("hilic_metab_pnnl", search).parameters.lc_ms
    assert lc.remove_redundant_mass_features is True
    assert lc.mass_feature_cluster_mz_tolerance_rel == 5e-6


@pytest.mark.parametrize("search", _SEARCHES)
def test_hilic_olympic_keeps_corems_redundant_feature_default(search: str) -> None:
    lc = _apply("hilic_metab_olympic_eclipse01", search).parameters.lc_ms
    assert lc.remove_redundant_mass_features is False
    assert lc.mass_feature_cluster_mz_tolerance_rel == 5e-6


@pytest.mark.parametrize("search", _SEARCHES)
@pytest.mark.parametrize(
    "method",
    ["rp_metab_pnnl", "rp_metab_olympic_eclipse01"],
)
def test_rp_tightens_cluster_mz(method: str, search: str) -> None:
    lc = _apply(method, search).parameters.lc_ms
    assert lc.mass_feature_cluster_mz_tolerance_rel == 3e-6
    assert lc.remove_redundant_mass_features is True


@pytest.mark.parametrize("search", _SEARCHES)
@pytest.mark.parametrize("method", sorted(_EXPECTED_KEYS))
def test_preset_toml_does_not_replace_ms1_defaults(method: str, search: str) -> None:
    applied = _apply(method, search).parameters.mass_spectrum["ms1"]
    fresh = LCMSParameters(use_defaults=True).mass_spectrum["ms1"]
    assert applied.mass_spectrum.noise_min_mz == fresh.mass_spectrum.noise_min_mz
    assert applied.mass_spectrum.min_picking_mz == fresh.mass_spectrum.min_picking_mz
    assert applied.molecular_search.url_database == fresh.molecular_search.url_database
    assert "ms2_cid" not in _apply(method, search).parameters.mass_spectrum


def test_loader_applies_lc_settings_without_mass_spectrum_table() -> None:
    obj = SimpleNamespace(parameters=LCMSParameters(use_defaults=True))
    fresh_ms1 = LCMSParameters(use_defaults=True).mass_spectrum["ms1"]
    _set_dict_data_lcms({"LiquidChromatograph": {"smooth_window": 9}}, obj)
    assert obj.parameters.lc_ms.smooth_window == 9
    assert (
        obj.parameters.mass_spectrum["ms1"].mass_spectrum.noise_min_mz
        == fresh_ms1.mass_spectrum.noise_min_mz
    )

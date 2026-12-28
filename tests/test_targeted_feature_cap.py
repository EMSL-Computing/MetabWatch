"""Targeted runs keep the loudest peaks in each compound window."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pandas as pd

import metabwatch.processor  # package init must finish before targeted_search
from metabwatch.targeted_search_for_standards import (
    _FEATURES_KEPT_PER_TARGET,
    _keep_top_features_per_target,
    process_raw_to_observed_features_df,
)


class _Feature:
    def __init__(self, mz: float, retention_time: float, intensity: float) -> None:
        self.mz = mz
        self.retention_time = retention_time
        self.intensity = intensity


def _targets(*rows: tuple[float, float]) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "mz": [row[0] for row in rows],
            "retention_time": [row[1] for row in rows],
        }
    )


def _lcms(features: dict[int, _Feature]):
    return SimpleNamespace(mass_features=dict(features))


def test_cap_is_five() -> None:
    assert _FEATURES_KEPT_PER_TARGET == 5


def test_keeps_the_loudest_features_in_the_window() -> None:
    features = {
        index: _Feature(100.0, 1.0, float(index))
        for index in range(1, _FEATURES_KEPT_PER_TARGET + 3)
    }
    lcms = _lcms(features)

    _keep_top_features_per_target(lcms, _targets((100.0, 1.0)), 10.0, 0.5)

    assert set(lcms.mass_features) == set(
        range(3, _FEATURES_KEPT_PER_TARGET + 3)
    )


def test_drops_a_louder_feature_outside_the_window() -> None:
    features = {
        1: _Feature(100.0, 1.0, 10.0),
        2: _Feature(200.0, 1.0, 1_000_000.0),
    }
    lcms = _lcms(features)

    _keep_top_features_per_target(lcms, _targets((100.0, 1.0)), 10.0, 0.5)

    assert set(lcms.mass_features) == {1}


def test_keeps_a_feature_that_is_loud_in_a_second_window() -> None:
    features = {
        index: _Feature(100.0, 1.0, float(100 - index)) for index in range(5)
    }
    features[10] = _Feature(250.0, 4.0, 1.0)
    lcms = _lcms(features)

    _keep_top_features_per_target(
        lcms,
        _targets((100.0, 1.0), (250.0, 4.0)),
        10.0,
        0.5,
    )

    assert 10 in lcms.mass_features
    assert len(lcms.mass_features) == 6


def test_equal_intensity_keeps_the_earlier_feature(capsys) -> None:
    features = {
        1: _Feature(100.0, 1.0, 5.0),
        2: _Feature(100.0, 1.0, 5.0),
        3: _Feature(100.0, 1.0, 5.0),
    }
    lcms = _lcms(features)

    _keep_top_features_per_target(
        lcms, _targets((100.0, 1.0)), 10.0, 0.5, k=2
    )

    assert list(lcms.mass_features) == [1, 2]
    assert "kept 2 of 3 mass features" in capsys.readouterr().out


def test_empty_feature_set_stays_empty(capsys) -> None:
    lcms = _lcms({})

    _keep_top_features_per_target(lcms, _targets((100.0, 1.0)), 10.0, 0.5)

    assert lcms.mass_features == {}
    assert "kept 0 of 0 mass features" in capsys.readouterr().out


def test_process_integrates_and_reads_ms1_for_the_capped_set(
    tmp_path: Path, monkeypatch
) -> None:
    raw = tmp_path / "QC.raw"
    raw.write_bytes(b"x")
    standards = tmp_path / "standards.csv"
    standards.write_text(
        "compound_name,ion_type,mz,retention_time,polarity\n"
        "Glucose,[M+H]+,100.0,1.0,positive\n",
        encoding="utf-8",
    )
    params = tmp_path / "corems.toml"
    params.write_text("\n", encoding="utf-8")

    in_window = {
        index: _Feature(100.0, 1.0, float(20 - index))
        for index in range(1, _FEATURES_KEPT_PER_TARGET + 3)
    }
    outside = _Feature(400.0, 1.0, 1_000_000.0)
    discovered = {**in_window, 99: outside}
    seen: dict[str, set[int]] = {}

    class _Lcms:
        def __init__(self) -> None:
            self.polarity = "positive"
            self.mass_features: dict = {}
            self.eics: dict = {}
            self.scan_df = pd.DataFrame(
                {
                    "ms_level": [1],
                    "ms_format": ["profile"],
                    "scan": [1],
                    "scan_time": [1.0],
                    "tic": [1.0],
                }
            )
            self.parameters = SimpleNamespace(
                lc_ms=SimpleNamespace(peak_picking_method="persistent homology")
            )

        def find_mass_features(self, **kwargs) -> None:
            self.mass_features = dict(discovered)

        def integrate_mass_features(self, **kwargs) -> None:
            seen["integrate"] = set(self.mass_features)

        def add_associated_ms1(self, **kwargs) -> None:
            seen["ms1"] = set(self.mass_features)

        def mass_features_to_df(self, drop_na_cols: bool = True) -> pd.DataFrame:
            rows = []
            ids = []
            for mf_id, feature in self.mass_features.items():
                ids.append(mf_id)
                rows.append(
                    {
                        "mz": feature.mz,
                        "scan_time": feature.retention_time,
                        "intensity": feature.intensity,
                        "area": 1.0e6,
                    }
                )
            frame = pd.DataFrame(rows)
            if frame.empty:
                return frame
            frame.index = ids
            return frame

    class _Parser:
        def __init__(self, raw_file: Path) -> None:
            self.raw_file = raw_file
            self.lcms = _Lcms()

        def get_creation_time(self) -> str:
            return "2024-01-01T00:00:00Z"

        def get_lcms_obj(self, spectra: str = "ms1") -> _Lcms:
            return self.lcms

        def close_file(self) -> None:
            return None

    monkeypatch.setattr(
        "metabwatch.targeted_search_for_standards.ImportMassSpectraThermoMSFileReader",
        _Parser,
    )
    monkeypatch.setattr(
        "metabwatch.targeted_search_for_standards.load_and_set_toml_parameters_lcms",
        lambda lcms_obj, params_path: None,
    )

    result = process_raw_to_observed_features_df(
        raw_file=raw,
        standards_csv=standards,
        params_path=params,
        output_dir=tmp_path / "out",
        mz_tolerance_ppm=10.0,
        rt_tolerance=0.5,
        min_area=1000.0,
        plot_eics=False,
        plot_tic=False,
    )

    expected = set(range(1, _FEATURES_KEPT_PER_TARGET + 1))
    assert seen["integrate"] == expected
    assert seen["ms1"] == expected
    assert list(result["compound_name"]) == ["Glucose"]
    assert float(result["intensity"].iloc[0]) == float(20 - 1)

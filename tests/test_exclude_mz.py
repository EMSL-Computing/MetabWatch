"""Exclusion-list CSV parsing and ppm matching."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from metabwatch.exclude_mz import drop_excluded_mz, load_exclude_mz, mz_within_ppm


def test_load_skips_blank_rows(tmp_path: Path) -> None:
    path = tmp_path / "exclude.csv"
    path.write_text("mz,note\n146.0453,plasticizer\n\n176.0112,\n", encoding="utf-8")
    assert load_exclude_mz(path) == [146.0453, 176.0112]


def test_load_header_only_is_empty(tmp_path: Path) -> None:
    path = tmp_path / "exclude.csv"
    path.write_text("mz\n", encoding="utf-8")
    assert load_exclude_mz(path) == []


def test_load_rejects_missing_column(tmp_path: Path) -> None:
    path = tmp_path / "exclude.csv"
    path.write_text("mass\n146.0\n", encoding="utf-8")
    with pytest.raises(ValueError, match="mz column"):
        load_exclude_mz(path)


def test_load_rejects_non_numeric(tmp_path: Path) -> None:
    path = tmp_path / "exclude.csv"
    path.write_text("mz\nabc\n", encoding="utf-8")
    with pytest.raises(ValueError, match="non-numeric"):
        load_exclude_mz(path)


def test_ppm_window_uses_listed_mass() -> None:
    listed = 100.0
    inside = listed + (4.0 / 1e6) * listed
    outside = listed + (6.0 / 1e6) * listed
    assert mz_within_ppm(listed, listed, 5.0)
    assert mz_within_ppm(inside, listed, 5.0)
    assert not mz_within_ppm(outside, listed, 5.0)


def test_drop_removes_only_matches() -> None:
    frame = pd.DataFrame({"mz": [100.0, 200.0], "area": [2.0, 1.0]})
    kept = drop_excluded_mz(frame, [100.0], 5.0)
    assert kept["mz"].tolist() == [200.0]
    assert frame["mz"].tolist() == [100.0, 200.0]

"""Optional m/z exclusion list for untargeted search-space builds.

The CSV has one ``mz`` column. A feature is dropped when it is within the
run's m/z tolerance (ppm) of any listed value. The listed m/z is the
reference mass for that ppm calculation.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd


def load_exclude_mz(path: Path) -> list[float]:
    """Return m/z values from an exclusion CSV.

    Parameters
    ----------
    path
        CSV with an ``mz`` column. Blank rows are skipped. Extra columns
        are ignored.

    Returns
    -------
    list[float]
        Listed m/z values. An header-only file returns an empty list.

    Raises
    ------
    FileNotFoundError
        ``path`` is not a file.
    ValueError
        The ``mz`` column is missing, a value is not numeric, or a value
        is not greater than 0.
    """
    if not path.is_file():
        raise FileNotFoundError(f"Exclusion list not found: {path}")
    frame = pd.read_csv(path)
    if "mz" not in frame.columns:
        raise ValueError(f"Exclusion list {path.name} must have an mz column")
    raw = frame["mz"]
    blank = raw.isna() | raw.astype(str).str.strip().eq("")
    numbers = pd.to_numeric(raw.mask(blank), errors="coerce")
    invalid = ~blank & numbers.isna()
    if bool(invalid.any()):
        raise ValueError(f"Exclusion list {path.name} has a non-numeric mz")
    values = [float(value) for value in numbers.dropna().tolist()]
    if any(value <= 0 for value in values):
        raise ValueError(
            f"Exclusion list {path.name} m/z values must be greater than 0"
        )
    return values


def mz_within_ppm(observed: float, listed: float, ppm: float) -> bool:
    """Return whether ``observed`` is within ``ppm`` of ``listed``.

    ``listed`` is the reference mass. A non-positive listed mass never matches.
    """
    if listed <= 0:
        return False
    return abs(float(observed) - float(listed)) / float(listed) * 1e6 <= float(ppm)


def drop_excluded_mz(
    features: pd.DataFrame,
    listed: list[float],
    ppm: float,
) -> pd.DataFrame:
    """Drop rows whose ``mz`` is within ``ppm`` of any listed mass.

    The input frame is not modified. An empty list returns the same rows.
    """
    if features.empty or not listed:
        return features
    keep = [
        not any(mz_within_ppm(float(mz), ref, ppm) for ref in listed)
        for mz in features["mz"].tolist()
    ]
    return features.loc[keep].reset_index(drop=True)

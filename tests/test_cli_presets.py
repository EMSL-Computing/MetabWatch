"""CLI tests for preset flags vs advanced --config."""

from __future__ import annotations

from pathlib import Path

import pytest

from metabwatch.pipeline import parse_args, resolve_config_from_args, main


def test_parse_preset_args() -> None:
    ns = parse_args(
        [
            "--method",
            "hilic_metab_pnnl",
            "--search",
            "targeted",
            "--input",
            "raw",
            "--output",
            "out",
        ]
    )
    assert ns.method == "hilic_metab_pnnl"
    assert ns.search == "targeted"
    assert ns.input == Path("raw")
    assert ns.output == Path("out")
    assert ns.config is None


def test_parse_olympic_eclipse01_method() -> None:
    ns = parse_args(
        [
            "--method",
            "hilic_metab_olympic_eclipse01",
            "--search",
            "targeted",
            "--input",
            "raw",
            "--output",
            "out",
        ]
    )
    assert ns.method == "hilic_metab_olympic_eclipse01"


def test_parse_short_input_output_aliases() -> None:
    ns = parse_args(
        [
            "--method",
            "rp_metab_pnnl",
            "--search",
            "untargeted",
            "-i",
            "in_dir",
            "-o",
            "out_dir",
        ]
    )
    assert ns.input == Path("in_dir")
    assert ns.output == Path("out_dir")


def test_parse_config_still_works() -> None:
    ns = parse_args(["--config", "foo.json"])
    assert ns.config == Path("foo.json")
    assert ns.method is None


def test_resolve_preset_builds_config(tmp_path: Path) -> None:
    ns = parse_args(
        [
            "--method",
            "hilic_metab_pnnl",
            "--search",
            "targeted",
            "--input",
            str(tmp_path / "raw"),
            "--output",
            str(tmp_path / "out"),
        ]
    )
    cfg = resolve_config_from_args(ns)
    assert cfg.search_space.mode == "targeted"
    assert cfg.processor.params_path.is_file()
    assert cfg.watcher.sample_name_regex == r"QC_Metab_(.+)"
    assert cfg.polarity is None
    assert cfg.watcher.project_id == ""


def test_resolve_preset_project_id(tmp_path: Path) -> None:
    ns = parse_args(
        [
            "--method",
            "hilic_metab_pnnl",
            "--search",
            "untargeted",
            "--input",
            str(tmp_path / "raw"),
            "--output",
            str(tmp_path / "out"),
            "--run-filter",
            "25-02",
        ]
    )
    cfg = resolve_config_from_args(ns)
    assert cfg.watcher.project_id == "25-02"
    assert "(?i)Pool" in (cfg.watcher.sample_name_regex or "")


def test_resolve_preset_exclude_mz(tmp_path: Path) -> None:
    exclude = tmp_path / "exclude.csv"
    exclude.write_text("mz\n146.0453\n", encoding="utf-8")
    ns = parse_args(
        [
            "--method",
            "hilic_metab_pnnl",
            "--search",
            "untargeted",
            "--input",
            str(tmp_path / "raw"),
            "--output",
            str(tmp_path / "out"),
            "--exclude-mz",
            str(exclude),
        ]
    )
    cfg = resolve_config_from_args(ns)
    assert cfg.search_space.exclude_mz == exclude.resolve()


def test_resolve_rejects_exclude_mz_on_targeted(tmp_path: Path) -> None:
    ns = parse_args(
        [
            "--method",
            "hilic_metab_pnnl",
            "--search",
            "targeted",
            "--input",
            str(tmp_path / "raw"),
            "--output",
            str(tmp_path / "out"),
            "--exclude-mz",
            str(tmp_path / "exclude.csv"),
        ]
    )
    with pytest.raises(ValueError, match="untargeted"):
        resolve_config_from_args(ns)


def test_resolve_rejects_exclude_mz_with_config(tmp_path: Path) -> None:
    ns = parse_args(
        [
            "--config",
            str(tmp_path / "c.json"),
            "--exclude-mz",
            str(tmp_path / "exclude.csv"),
        ]
    )
    with pytest.raises(ValueError, match="exclude_mz"):
        resolve_config_from_args(ns)


def test_resolve_rejects_project_id_with_config(tmp_path: Path) -> None:
    ns = parse_args(
        [
            "--config",
            str(tmp_path / "c.json"),
            "--run-filter",
            "25-02",
        ]
    )
    with pytest.raises(ValueError, match="run-filter"):
        resolve_config_from_args(ns)


def test_resolve_preset_polarity(tmp_path: Path) -> None:
    ns = parse_args(
        [
            "--method",
            "hilic_metab_pnnl",
            "--search",
            "targeted",
            "--input",
            str(tmp_path / "raw"),
            "--output",
            str(tmp_path / "out"),
            "--polarity",
            "negative",
        ]
    )
    cfg = resolve_config_from_args(ns)
    assert cfg.polarity == "negative"


def test_resolve_rejects_polarity_with_config(tmp_path: Path) -> None:
    ns = parse_args(
        [
            "--config",
            str(tmp_path / "c.json"),
            "--polarity",
            "positive",
        ]
    )
    with pytest.raises(ValueError, match="polarity"):
        resolve_config_from_args(ns)


def test_resolve_rejects_mixed_args(tmp_path: Path) -> None:
    ns = parse_args(
        [
            "--config",
            str(tmp_path / "c.json"),
            "--method",
            "hilic_metab_pnnl",
            "--search",
            "targeted",
            "--input",
            str(tmp_path),
            "--output",
            str(tmp_path),
        ]
    )
    with pytest.raises(ValueError, match="not both"):
        resolve_config_from_args(ns)


def test_resolve_rejects_incomplete_preset() -> None:
    ns = parse_args(["--method", "hilic_metab_pnnl", "--search", "targeted"])
    with pytest.raises(ValueError, match="Missing"):
        resolve_config_from_args(ns)


def test_resolve_rejects_neither() -> None:
    ns = parse_args([])
    with pytest.raises(ValueError, match="Provide"):
        resolve_config_from_args(ns)


def test_main_rejects_mixed_args(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code = main(
        [
            "--config",
            str(tmp_path / "c.json"),
            "--method",
            "hilic_metab_pnnl",
            "--search",
            "targeted",
            "--input",
            str(tmp_path),
            "--output",
            str(tmp_path),
        ]
    )
    assert code == 2
    err = capsys.readouterr().err
    assert "not both" in err

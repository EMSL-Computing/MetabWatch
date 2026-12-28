# Changelog

All notable changes to MetabWatch are documented here.

Format inspired by [Keep a Changelog](https://keepachangelog.com/).
Versions follow [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.6.0] - 2026-12-28

### Changed

- MetabWatch uses CoreMS 4.2.0. Each packaged method has `corems_targeted.toml` and `corems_untargeted.toml`. Targeted presets set the persistent-homology floors to 0, which is how targeted search behaved before CoreMS applied those floors. The absolute floor stays at 0. Untargeted presets keep the 0.003 floors. HILIC still clusters within 0.15 min and RP within 0.10 min.
- Untargeted presets keep mass-feature apexes from 1.2 min through the end of the run. Targeted presets leave that window unset. An existing custom CoreMS file stays as it is. Create custom config copies the RP file for the search mode you choose.

### Added

- Untargeted runs can skip masses in a CSV (`mz` column). Matching peaks are dropped when the search list is built, before Top N, using the run's m/z tolerance. Set `exclude_mz` in the JSON, `--exclude-mz` on a preset run, or **Exclude m/z** in the window. Leave it unset to keep every mass. Delete `untargeted_search_space.csv` after you change the list so the search space is built again.

### Fixed

- Targeted runs keep the five loudest peaks in each compound window before integration and MS1 association. Noise peaks in a wide retention-time window are no longer integrated or read as spectra. `min_area` still decides which of those peaks is reported.

## [0.5.1] - 2026-11-10

### Changed

- MetabWatch uses CoreMS 4.1.0. Source installs need Python 3.11 or newer. Packaged method settings are unchanged: HILIC still clusters within 0.15 min and RP within 0.10 min. CoreMS 4.1's own default retention-time window is 0.3 min, and that default applies only when a custom CoreMS file omits `mass_feature_cluster_rt_tolerance`.

### Fixed

- Each Thermo `.raw` file is released when that sample finishes, including when the sample fails. The file can be opened or deleted while MetabWatch is still running.

## [0.5.0] - 2026-10-02

### Added

- GUI Log panel lines start with the time (`HH:MM:SS`); each run's `---` line and the first line after midnight also show the date. Turn off with `--no-log-timestamps` (`metabwatch-gui`, `Start-MetabWatch.ps1`).
- GUI **Save log** writes the Log panel to a text file. The button stays available while a run is going. If an output folder is already chosen, the save dialog starts there.
- Standalone Windows exe (`MetabWatch-X.Y.Z.exe`, PyInstaller, single file). Lab PCs no longer need Python or a venv. A version tag builds it and attaches the exe and `.sha256` to a draft GitHub Release ([RELEASING.md](RELEASING.md)). The build runs a `--self-test` that checks bundled modules, the Thermo .NET reader and package data. The exe writes output and errors to `%LOCALAPPDATA%\MetabWatch\logs\`.
- Source installs on a PC with no internet can use a wheelhouse plus the Python installer. Build the wheelhouse with `pip wheel` so `hopcroftkarp` is included. See [INSTALL.md](INSTALL.md#offline-pcs-no-internet).

### Changed

- Watch and process logs are shorter. Each sample is the file name, then one line such as `15 of 15 matched`. A polarity mismatch is one `Skipped` line. Paths are plain text in the GUI (terminal runs still get clickable links). After a batch the log says it is waiting, then stays quiet for an hour unless a new file arrives. Empty progress bars are not written.
- The GUI field **Project ID** is now **Run filter** (main window and Create custom config). Hover notes, the watch log, the README, command-line help, and the custom-config README use that name. The JSON key is `run-filter` and the flag is `--run-filter`. Older `project_id` keys and `--project-id` are not read.

### Fixed

- Watch mode no longer reprocesses an unchanged `.raw` file after it fails the polarity lock. The file is tried again only if it changes on disk or the run uses `--force-reprocess`.
- Watch mode skips a `.raw` file whose name is an already recorded file plus a leading `x_` when they are in the same folder and the same size. A different size is processed. `--force-reprocess` still runs a lone `x_` file, and runs the name without `x_` when both are present.

## [0.4.0] - 2026-09-23

### Added

- Repository `LICENSE`: Battelle Memorial Institute 2026 BSD-style terms and DOE / PNNL disclaimer.

### Changed

- Packaged untargeted presets no longer drop peaks for tailing factor (`hilic_metab_pnnl`, `hilic_metab_olympic_eclipse01`, `rp_metab_pnnl`, and `rp_metab_olympic_eclipse01`). Noise-score and Gaussian-similarity keep-rules stay.
- HILIC presets cluster same-mass features within 0.15 min instead of 0.10 min, so one broad hump is not kept as two peaks. RP stays at 0.10 min. CoreMS peak picking applies this window on targeted and untargeted runs (HILIC m/z window stays the CoreMS default, 5 ppm). The preset `cluster_mass_features` flag only controls a second clustering pass and remains off. On `hilic_metab_pnnl` untargeted runs, the same RT number is the denominator for redundant-feature scan frequency. `hilic_metab_olympic_eclipse01` leaves `remove_redundant_mass_features` off.
- Packaged HILIC targeted QC lists no longer monitor Astilbin `[M-H]-` or 3-Hydroxybutyric acid `[M-H]-` (`hilic_metab_pnnl` and `hilic_metab_olympic_eclipse01`). Astilbin `[M+H]+` stays on HILIC. RP lists are unchanged.
- Untargeted search-space Top N is taken after dropping features CoreMS marks as 13C isotopologues (`find_c13_mass_features`).
- Untargeted dashboard wording: mass/RT **shift** (not accuracy/error) and **seed** m/z and RT (not target), because there is no theoretical mass. Targeted labels are unchanged.
- When run polarity is already locked, opposite-polarity `.raw` files are skipped after a CoreMS first-scan filter peek, without loading MS1 spectra.
- Auto polarity no longer hard-stops the rest of a mixed folder after the first opposite-polarity file. That file is skipped; later files that match the lock still run.

## [0.3.0] - 2026-09-09

### Added

- GUI **Create custom config** helper: collect input/output folders, targeted vs untargeted, optional polarity (Auto / Positive / Negative) and Project ID, and RP thresholds, then write a new folder (`metabwatch_config`, or `_2` if that name is taken) with a simplified `metabwatch_config.json` (polarity and `project_id` written only when not Auto / empty), a copy of the RP CoreMS TOML, a `README.txt` (JSON keys and sample-name filter in plain language), and (targeted) a blank `monitored_compounds.csv`. Existing folders are not overwritten. Fill the compound list before a targeted Start. Packaged presets are not modified.
- Delayed hover notes on main-window and Create custom config labels so each field can be read without opening the docs.
- Optional project / batch filename filter (`project_id`, CLI `--project-id`, GUI Project ID). Empty means no extra filter; the preset regex still applies.
- Landing-page summary of compounds below 20% and 30% CV (count and percent) for Intensity and Area, under the reproducibility overview.
- Optional run polarity (GUI Auto / Positive / Negative, CLI `--polarity`, JSON `polarity`). When set, the output folder locks before the first sample; omit to auto-detect from the first successful file.
- Olympic LC / Eclipse 01 method presets (`hilic_metab_olympic_eclipse01`, `rp_metab_olympic_eclipse01`) with HILIC RT window 0.6 min and RP 0.2 min.

### Changed

- GUI **Method preset** is a dropdown of packaged presets (not radio buttons).
- Untargeted preset sample filter is `Pool` (case-insensitive) instead of `Pooled`, so lab pool filenames match.
- Packaged HILIC/RP QC lists use Aug 2026 Olympic LC / Eclipse 01 retention times; compounds or ion types without numeric values in that list are omitted (Sulfanilamide dropped from HILIC). HILIC Umbelliferone 1.0 min, Chlorogenic acid 5.2 min, Astilbin 4.0 min. General `*_metab_pnnl` keys keep the wider RT windows (0.8 / 0.4 min).
- Compound pages put the EIC overlay above across-sample metrics, with Previous and Next compound links stacked opposite Back to compound index (both wrap).
- When polarity is set up front (GUI Positive/Negative, CLI `--polarity`, JSON `polarity`), a mixed input folder no longer hard-stops the rest of the batch after the first opposite-polarity file. Matching files still run. Auto polarity still hard-stops a mixed batch.
- Packaged CoreMS TOMLs list only LC-MS overrides vs CoreMS 4.0.1 defaults that MetabWatch uses (peak picking, EIC integration, clustering). Formula-search, MS2, and FT-ICR dump keys are omitted.
- Packaged HILIC and RP CoreMS presets set `ph_inten_min_rel` and `ph_persis_min_rel` to `0.003` (CoreMS default `0.001`). Persistence is raised with intensity because CoreMS requires `ph_persis_min_rel >= ph_inten_min_rel`. These floors apply to untargeted peak picking only.
- Packaged CoreMS TOMLs enable `remove_mass_features_by_peak_metrics`. Untargeted bootstrap applies keep-rules after post-cluster integration: `noise_score_max >= 0.8`, `noise_score_min >= 0.5`, `gaussian_similarity >= 0.7`, `tailing_factor <= 1.5`. Gaussian similarity is read from CoreMS 4.0.1's private `_gaussian_similarity` (the public name is missing and would drop every feature). Targeted never calls this path.
- Targeted and untargeted peak picking follow MetaMS: if all MS1 scans are centroided, switch to `centroided_persistent_homology` (and relative-abundance MS1 noise); if all are profile, use `persistent homology`. Mixed MS1 formats raise.
- Packaged HILIC targeted QC lists no longer monitor Hesperetin (pos/neg), Syringaldehide (pos/neg), or L-Glutamine (neg). L-Glutamine remains on HILIC pos. RP lists are unchanged.
- Per-sample files leave the results root: match CSVs go to `matches/`, TIC plots and MS1 traces to `traces/`. The root keeps the dashboard, wide exports, and `compounds/`. Existing root-level `*_targeted_matches.csv` / `*_tic.png` / `*_ms1_traces.csv` / `*_eics.pdf` are moved on the next process or dashboard rebuild.
- Docs: landing README is GUI-first. CLI flags and JSON live in `docs/cli.md`. Lab Windows setup is `docs/INSTALL.md`. `docs/MAINTAINER.md` is the short development page (CoreMS for Thermo/pythonnet; macOS is developers only). Removed `docs/pipeline-reference.md` and `docs/single-file-search.md`.

### Fixed

- GUI hover notes use explicit black text so they stay visible on macOS dark mode.
- Create custom config popup grows when switching to Untargeted so Top N does not cover Save/Cancel.
- Compound EIC overlay: apex markers follow the match CSV (`observed_rt` / detected), including when only the `target_*` chromatogram was exported; dotted lines are reserved for true non-detects.
- Targeted MS1 export writes `mf_*` EIC columns with the same nearest-EIC fallback as target traces when the mass-feature EIC is missing.
- Compound-page header now reports how many samples have a picked peak (`detected_count`), not how many EIC traces are overlaid. Dotted non-detect traces no longer inflate the count.

## [0.2.2] - 2026-08-04

### Added

- Offline dashboard charts: vendored Plotly.js is copied into the results folder (no CDN).
- Waiting-page `dashboard.html` at run start so the dashboard can be opened while the first sample is still processing.

### Changed

- Maintainer and release docs cover offline Plotly packaging, lab reinstall, and blank-plot troubleshooting.

### Fixed

- PNNL Standard RP Metabolomics Method CoreMS preset: use `persistent homology` peak picking and raised PH intensity/persistence floors so defaults are compatible with the pinned CoreMS release (closes #14).

## [0.2.1] - 2026-07-22

No functional changes; this is a patch release to update the changelog and docs for the 0.2.0 release.


## [0.2.0] - 2026-07-22

### Added

- Desktop GUI (`metabwatch-gui`) with preset shortcuts for PNNL Standard HILIC / RP methods × targeted or untargeted search, custom JSON mode, watch/once controls, and live log.
- Windows PowerShell launcher (`Start-MetabWatch.ps1`) and maintainer guidance for lab install and versioned desktop shortcuts.
- Single-polarity enforcement per output folder (manifest-backed); opposite-polarity samples are rejected.
- Filesystem watcher options via `watchdog`, with hybrid discovery and stability wait for Thermo `.raw` writes.
- Area CV and area histogram on the dashboard landing page.
- Unit tests and Makefile workflow smoke targets (targeted / untargeted).
- Simplified flat JSON pipeline config (legacy nested schema still supported).
- Maintainer changelog (`docs/CHANGELOG.md`), release process (`docs/RELEASING.md`), and `make changelog-draft`.

### Changed

- More specific display names for packaged RP and HILIC method presets.
- README and docs aligned with one polarity per run and current CLI/GUI entry points.
- Paths and project naming standardized on MetabWatch / `metabwatch`.
- Makefile and `.gitignore` updated for a repo-local `.venv`.

## [0.1.0]

Prior package version on `main` before the 0.2.0 release. No formal changelog was maintained for that line.

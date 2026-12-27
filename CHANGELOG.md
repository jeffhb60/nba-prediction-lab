# Changelog

## Unreleased

### Classification baselines

- Added historical home-win, sequential Elo, logistic regression and logistic
  regression with pregame Elo. Compare matched out-of-fold probabilities,
  calibration, and performance by available team history.
- Persisted preprocessing and ratings for reuse. Kept historical holdout
  scoring and final refitting separate from model development.

### Season refresh

- Added an isolated 2025–26 holdout with independent replay and checksum validation.
- Added timestamped 2026–27 Hub snapshots for retrospective scoring and
  schedule discovery. No historical games count as prospective predictions.
- Separated final holdout scoring and optional deployment refitting from
  development experiments.

### Added

- Phase 3.1 offline validation and experiment notebook with audited input checks.
- Walk-forward probability and regression metrics, development-only training
  windows, local model registry, reusable pipelines and master results JSON.
- Synthetic experiment tests in CI, independent of Docker and private data.

## 0.2.0 — 2026-12-26

**Validated Historical Modeling Dataset**

### Added

- Added resumable, read-only downloads of regular-season games and team features
  from NBA Data Hub. Local Parquet snapshots include source manifests and SHA-256
  checksums.
- Added six notebooks covering data quality, predictive analysis, historical
  drift, feature engineering, dataset validation and independent feature replay.
- Built the `matchup-v1` dataset with 131 predictors per game. Features include
  home and away statistics, team differences, 5-, 10- and 20-game rolling
  averages, opponent-adjusted margins, rest, player continuity and scoring
  relative to the league average on earlier dates.
- Exported predictors and labels separately with a manifest recording feature
  order, source revisions, file checksums and validation splits.
- Added four expanding-window validation folds from 2021–22 through 2024–25.
  Each fold validates on 1,230 games using only earlier seasons for training.
- Restricted development data to 2006–07 through 2024–25. Reserved 2025–26
  for final testing and kept the 2026–27 availability probe separate.
- Added an offline audit that reconstructs features from game results, team
  box scores and player logs. The report includes a feature dictionary,
  missing-value counts and discrepancies by season.
- Added tests that change later scores and player minutes to check whether
  earlier features remain unchanged.

### Fixed

- Corrected the timing audit to validate available game counts separately
  from rolling statistics that require a complete window.
- Updated the replay to detect players listed in multiple games on the same
  date. It now preserves missing values for affected player continuity
  features, resolving the 2007–08 discrepancies.
- Isolated the non-interactive configuration test from local SSL setup.

### Validation

- Checked 22,808 regular-season games across 19 development seasons.
- The independent replay returned `REPLAY_MATCH` with zero Hub feature
  mismatches, zero predictor mismatches and zero unexpected missing values
  under the documented rounding tolerances.
- Verified that predictor and label indices align and that the locked
  2025–26 season is absent from the development dataset.

### Known limitations

- The replay verifies historical calculations. It cannot establish when
  source values or later corrections became available.
- The Hub marked 119 games as neutral and left 22,689 venue flags unknown.
  No game was explicitly marked non-neutral. Exclude `neutral_site` from
  baseline models until venue classifications are verified.
- Early-season rolling statistics remain missing until enough history is
  available. Fit imputation separately within each training fold.
- The 2026–27 availability probe does not establish full schedule coverage
  or the availability of future fixtures.

## 0.1.0 — 2026-12-26

### Added

- Python 3.12 project with uv lockfile, unit tests and GitHub Actions CI.
- Authenticated read-only Hub preflight with HTTPS verification, local settings,
  environment overrides and interactive key fallback.
- Credential exclusions, configuration template and local-first architecture decision.

### Fixed

- Updated CI checkout for SHA-256 repositories.

### Validation

- Eleven local tests passed. The Docker preflight retrieved two games and two
  team feature rows for 2024–25. Full historical coverage remains to be assessed.

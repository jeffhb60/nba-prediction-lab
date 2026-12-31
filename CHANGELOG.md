# Changelog

## 0.6.0 — Controlled model lifecycle and administrator review

### Phase 7 — Model lifecycle

- Added read-only model inventory, checksum verification and readiness review.
- Added explicitly authorized, chronological manual retraining with reproducible
  plans, resource limits and immutable staged candidate registration.
- Added paired retrospective and prospective evaluation, conservative eligibility
  gates, manual local activation and rollback, and hash-chained audit events.
- Added administrator-only dashboard inventory, comparison diagnostics and
  activation history. Browser review remains read-only.
- Protected the verified research environment by disabling root uv project
  management; retained the historical dependency resolution.
- Kept activation-event timestamping independent of modeling dependencies.
- Integrated the released v0.5.0 automation and scheduler correction.

### Validation and boundaries

- Phase 7 pull request passed Python quality, Windows and Linux full offline
  experiment suites, and GUI offline CI.
- The v0.5.0 unattended execution was verified December 31, 2026: all 11 stages
  completed, 496 games replayed, eight forecasts created and the GUI healthy.
- No automatic training, activation, public deployment or immutable prediction
  rewrites. Real activation requires eligible paired evidence and explicit
  host-side authorization; schedule-only evidence cannot substitute for actual
  tipoff verification.
- The lockfile changes only the project version. Existing package pins and
  original frozen model artifacts are not changed.

## 0.5.0 — Daily automation, monitoring and recovery

### Phase 6 — Operational automation

- Added an explicit daily workflow for Hub startup, refresh, health checks,
  prospective local-candidate forecasting, outcome reconciliation and ledger
  verification.
- Automated cached season replay, private GUI projection exports, Docker
  publication and dashboard health checks.
- Added Windows Task Scheduler registration with configurable daily timing,
  overlap protection and missed-start handling.
- Set the Hub child PowerShell execution policy to process-scoped RemoteSigned
  for unattended runs without changing persistent Windows execution policy.
- Added persistent run history, stage-level status, stale and missed run
  detection, and manual publication recovery from a verified current-day cycle.
- Added publication integrity checks and retained prior verified dashboard data
  when publication fails.
- Extended schedule snapshot freshness to 24 hours while retaining the strict
  15-minute pregame lead requirement and safeguards against future-dated data.

### Validation and boundaries

- Offline operational, monitoring and GUI live-projection tests cover the
  workflow, recovery, timing and publication safeguards.
- First unattended scheduled execution accepted December 31, 2026.
- No automatic retraining, promotion, provider retries or rewriting of immutable
  predictions. Retrospective and prospective evidence remain separate.
- Existing model artifacts and dependency pins are unchanged. The root lockfile
  update changes only the project version; do not sync over a verified model
  environment.

## 0.4.0 — Operational forecasting and prediction dashboard

### Phase 4 — Forecasting and evaluation

- Added advanced feature studies, model comparisons and uncertainty evaluation.
- Connected NBA Data Hub to immutable pregame forecasts and final-score reconciliation.
- Added matchup previews up to 14 weeks ahead using the latest observed statistics.
- Added cached 2026–27 season replay with the frozen primary model and features
  computed from earlier game dates only. Replay leaves prospective predictions intact.

### Phase 5 — Dashboard

- Added an authenticated Docker dashboard with searchable games, matchup
  comparisons and team and date filters.
- Added selected-range accuracy, correct and incorrect picks, and mean absolute
  error in the predicted home-team margin.
- Added daily scoring, cumulative and rolling accuracy, and model diagnostics.
  Replay and prospective results stay separate. Prospective reports distinguish
  verified tipoffs from scheduled times.

## 0.3.0

**Phase 3 — Audited model research and reproducible local application**

### Research and evaluation

- Added chronological classification and point-regression baselines, training
  windows, cold-start priors, forest and boosted families, nested grid/TPE tuning,
  complementary ensembles, calibration, robustness, frozen selection and team
  score simulation.
- Evaluated the independent 1,230-game 2025–26 holdout with the pinned champions
  and challengers. Win and total passed all original limits. Margin MAE was
  11.2888 against 11.25; official status remains INVESTIGATE, with conditional
  margin monitoring and no changed thresholds or selection.
- Refitted seven frozen components through 2025–26 and verified the local
  production candidate at five synthetic routing boundaries. No activation.
- Replayed 457 completed 2026–27 games through December 25. Retrospective
  monitoring remains INVESTIGATE; zero prospective predictions and no
  deployment approval.

### Architecture and reproducibility

- Phase 3.9A: modular src package, 40 grouped notebooks (00–39), authoritative
  registry, unified runner, cached execution, dependency checks and explicit
  authorization. Legacy import aliases preserve trusted saved model loading.
- Phase 3.9B: pytest/unittest domain profiles, live opt-in, checksummed archives,
  archive-first cleanup, recovery and isolated development equivalence checks.
  Historical physical paths, exact selection pins and model metadata remain
  unchanged. The user-reported local rebuild compared 116 runs successfully,
  without retesting the holdout.
- Phase 3.9C: consolidated architecture, data, models, research, evaluation,
  operations and development documentation; every notebook and test cataloged.
  Updated packaging metadata, test dependencies, offline CI and Docker test
  context. Final local acceptance and merge remain release gates.

### Boundaries

- Preserve exact model environment and private historical artifacts; do not
  sync over a verified environment. The lightweight lockfile is not a full
  model lock. No live API, prospective ledger, cloud deployment, automated
  retraining or model promotion. Phase 4 remains future work.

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

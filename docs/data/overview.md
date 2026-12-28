# Historical data and feature contract

- Development spans 2006–07 to 2024–25: 22,808 regular-season games.
- The original export has 131 predictors, 130 eligible after excluding
  neutral_site, and separate labels (home_win, margin, total).
- Expanding validation seasons: 2021–22, 2022–23, 2023–24, 2024–25,
  1,230 games each. All fitting and preprocessing use earlier seasons only.
- The prior-date rolling feature recipe includes team levels, differences,
  5/10/20-game statistics, strength, rest, scoring context and player continuity.
  Same-date results cannot leak into earlier predictions. Do not silently turn
  early missing values into zero; fit imputation within each fold.
- The 2025–26 holdout is an independently verified 1,230-game sealed partition.
  The 2026–27 replay is separately captured and does not count as prospective.

| Original physical path (private) | Role |
| --- | --- |
| data/hub-v1/<season> | Hub game and feature snapshots with manifests |
| data/integrity-v1/<season> | Independent box-score and player-log inputs |
| data/development-v1 | Aligned predictors, labels, source/feature manifest |
| data/integrity-report.json | Independent replay, timing/missingness audit |
| data/holdout-v1/2025-26 | Protected sealed evaluation inputs |
| data/live-v1 | Earlier timestamped availability/season snapshots |
| data/current-season-v1/2026-27 | Immutable operational retrospective snapshots |

Use [historical acquisition](historical-quality.md) and
[feature integrity](feature-integrity.md) for the original methodology.
The historical commands are not required for migration: preserve frozen files.
A cache mismatch stops execution. Save the original evidence before any
separately authorized capture; never broaden tolerance or discard anomalies to
obtain a passing report. The replay establishes calculation parity, not
historical provider publication timestamps or complete fixture coverage.

See [runner reference](../operations/runner.md) and
[holdout protocol](../evaluation/holdout.md) for authorization.

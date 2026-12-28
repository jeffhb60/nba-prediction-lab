# Phase 4A — Advanced features and model enhancement

Implementation scope: local development experiments only. Acceptance requires
running the private-data workflow locally; source and synthetic test success
alone is not a modeling result. No changes to the Phase 3 selection pin, data
snapshots, research registry, production candidate, holdout or live evidence.

## Read-only data capability audit

Upstream: the separate [NBA Data Hub v1 contract](https://github.com/jeffhb60/nba-data-hub/blob/main/docs/model-contract.md)
and its [typed registry](https://github.com/jeffhb60/nba-data-hub/blob/main/src/nba_data_hub/registry.py).
The original nba-data-platform is not a runtime dependency. Phase 3 already
cached and hash-certified the needed 19 regular-season partitions (2006–07 to
2024–25) from the Hub: games, team-features, team-box-scores and
regular-player-games. No new scrape, API credentials or data acquisition is
needed for 4A. Actual private file availability and coverage are verified on
the user's machine; no live database inspection is claimed here.

| Candidate source | Phase 4A decision |
| --- | --- |
| Existing 130 eligible matchup-v1 predictors | Preserve; use original model-specific profiles and cold-start features |
| Prior-date team shooting/volume, possessions, wins | Reconstruct from certified team box scores; crosscheck Hub eFG%, TS%, TOV%, win% |
| Team possessions, rebounding and foul-line volume | Prior-game estimated possessions, ORB/DRB shares, FTA/FGA |
| Consistency and momentum | Prior 3-game scoring/margin, 5/10/20-game standard deviations, 5-minus-20 means |
| Historical player contribution/depth | Prior 5/10-game team aggregates of positive-minute log counts, minutes HHI, top-three scoring share and count with 10+ minutes. Never join on actual target membership. |
| Team matchup | Prior offense eFG minus opponent allowed eFG; ORB% minus opponent allowed ORB% (5/10 games) |
| Full-season advanced exports/bios, actual target player-features | Excluded; not historically point-in-time safe |
| Sparse historical rosters, daily availability, injury reports, lineup and shot/play-by-play | Deferred; not reliably available |

All rates except player shares/HHI use percent units (FTA/FGA ×100); possessions
and pace are estimated, not official tracking metrics. HHI is the sum of squared player minute
shares; top-three points share is the sum of the three highest observed player
point totals divided by all positive-minute players' points. Null/ambiguous
composition is unknown, not a roster absence. Only full windows have values.

Time-normalized pace predictors are intentionally excluded from
Phase 4A. Historical replay produced entirely missing values for
all 11 proposed pace predictors. Reliable game-duration coverage
has not yet been established. Estimated possessions remain
available as a measure of game tempo. Pace may be reconsidered
in a future release following source coverage validation.

The allowlist contains 145 new predictors: 111 team, 24 player, 10 matchup.
The allowlist contains 134 new predictors: 102 team, 24 player,
and 8 matchup. Combined with the 130 Phase 3 predictors, the
expanded feature inventory contains 264 predictors.

The quote-before-observe function processes each whole calendar date, resets
at the season boundary, and rejects ambiguous same-date team games. Player
logs on ambiguous dates invalidate that past team's composition where required.
Cutoff-prefix replay and independent Hub rate comparisons are mandatory for
each season. Source hashes must match the original Phase 3 audit; the export
includes per-season missingness and a source fingerprint. A historical source
revision is still not evidence of what was published at a specific instant.

## Experiment protocol

Use the pinned Notebook 28 selected components and their original OOF forecasts
as controls. For every selected component: preserve the original outer fold's
recipe, training window and recency weights (not the final-tuned configuration
on earlier dates). Append new columns to the original compact/full profile.
Use fresh train-only pipelines and fixed random seeds. No new hyperparameter
search and no Phase 3 registry writes. Five prespecified experiments per
component:

- full: team + player + matchup
- without-team, without-player, without-matchup: paired leave-one-group-out
  ablations
- full-recent: full feature set with a fixed three-season training window;
  diagnostic sensitivity, not re-tuned

The four outer folds are 2021–22 to 2024–25. Models are refitted through the
development cutoff only and each candidate stores its model, predictions and
checksums separately. Notebook 42 combines the same role recipes as Phase 3
and compares with the original champion OOF on identical game IDs; the
control champion must reproduce the original predictions. Report separate
raw champion/challenger recipes, an adaptive convex blend (weights from a fixed
grid fitted on earlier OOF seasons), and Platt-calibrated blend for win.
The first OOF fold is a prespecified 50/50 seed; later folds use earlier folds
for calibration and empirical 80%/95% absolute-error intervals. Intervals do
not guarantee future coverage. The final dev-only recipes and calibration
parameters are stored but not activated. Some Phase 3 finalists evaluate fewer
folds: the matched comparison explicitly uses their overlapping game IDs.

Compare log loss/Brier/accuracy/AUC/ECE and margin/total MAE/RMSE/bias,
interval coverage/width, early vs established games, per-season gains and
paired calendar-week bootstrap bounds. A descriptive review recommendation
requires a positive lower paired gain bound and a majority of seasons improved.
The development seasons have already been examined and multiple comparisons
are not adjusted; even a promising challenger is not an independent
confirmation, much less deployment approval. Negative results are acceptable.
Previously examined 2025–26 and 2026–27 results are not reopened.

## Local acceptance (PowerShell, existing verified environment)

From the checkout root. Do not run uv sync over the original environment.

```powershell
uv run --no-sync python runner.py notebooks run --group phase4a --dry-run
uv run --no-sync python runner.py tests run --group features
uv run --no-sync python runner.py tests run --group research
uv run --no-sync python runner.py notebooks run --group phase4a --allow-training --resume
uv run --no-sync python runner.py models verify --phase4a
uv run --no-sync python runner.py models verify
uv run --no-sync python runner.py tests run --all
uv run --no-sync python docs/development/check_docs.py
```

The study is intentionally resumable at completed component/variant boundaries.
Do not rerun all Phase 3 notebooks to refresh receipt caches. A stale context
or checksum requires investigation; never overwrite or delete evidence just
to make a run pass. Preserve an old Phase 4A study separately before rebuilding
a changed context. The existing isolated rebuild and reproduce commands still
certify the original Phase 3 research inventory, not Phase 4A.

| Notebook | Output |
| --- | --- |
| 40 | data/phase4a-v1/manifest.json and predictors.parquet |
| 41 | artifacts/phase4a-v1/experiments.json and component subdirectories |
| 42 | artifacts/phase4a-v1/review/review.json, predictions.parquet, calibrators.joblib |

Review the three JSON reports locally; they contain no claim of fresh holdout
or live accuracy. The original Phase 3 bundle remains available. If a new
candidate merits consideration, decide manually before any refit through
2025–26 and prospective inference in Phase 4B. A full real-data acceptance run,
comparison review and user approval precede the Phase 4A commit. No Phase 4B
implementation or release has occurred.

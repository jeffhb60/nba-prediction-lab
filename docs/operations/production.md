# Phase 3.7 · Offline refit and readiness

Run from the repository root in the same environment and checkout used for notebooks 28 and 32–34. Keep the original local artifacts, model indexes, replay, reviewed reports and sealed season export. Use only trusted local joblib files. The registry detects accidental changes and assumes trusted local storage.

```powershell
uv run --no-sync python runner.py notebooks run 35-36 --allow-training --confirm-holdout 2025-26
```

Notebook 35 verifies the original selection and reviewed reports, then advances each frozen training window through 2025–26. Seven components share six champion and challenger forecasts. The recipes keep their original routing, recency weighting and development interval widths. The available pool contains 24,038 games. Individual windows can be smaller. No tuning or 2026–27 game ingestion occurs here.

Notebook 36 reloads the saved bundle and checks synthetic two-game slates with 0, 9, 10, 19 and 20 prior games. It records warm inference latency and verifies routing, probability bounds, interval ordering and implied scores. Use `uv run --no-sync python runner.py models verify --production-only` to repeat only this check.

## Local outputs

- `artifacts/production/registry.json` tracks staged and verified offline versions. Use a single writer. Repeating the same run reuses its verified bundle.
- Each version directory contains `model.joblib`, `manifest.json` and `monitoring.json`. The monitoring reference describes the predecessor models on the original holdout. The refit includes those games and needs fresh evaluation.
- `results/local/35_production_refit.json` and `results/local/36_production_readiness.json` summarize the latest execution. Match their version IDs before reviewing. Rendered notebooks are in `workspace/executed_notebooks/`.
- Original experiment results, holdout reports and the research registry remain unchanged.

## Decision and next boundary

The official holdout remains INVESTIGATE. Ridge margin MAE was 11.289 against 11.25. Retain it conditionally for local review, including monitoring favorite bias and large margins. Neither derived team score is independently validated. No version is activated.

Use `production_refit.load(root, version)` to retrieve the package and manifest. The package begins at the end of 2025–26. `forecast(package, x, games)` expects the ordered manifest predictors and aligned season, game_date, home_team_id and away_team_id fields for one future slate. The caller must supply time-safe features and an up-to-date history. The function does not ingest results. Before midseason use, replay completed dates in order, record the cutoff, and separate retrospective predictions from forecasts saved before tipoff.

The recorded version is season-2025-26-a6abd6de87b5fafb; Notebook 36 reports
verified_offline with reload, repeatability, gates, probabilities, score
arithmetic and interval order checked. Five boundary probes were used.
Recorded warm two-game latencies were 69.4 ms median and 112.6 ms p95; these
are historical local measurements, not service guarantees. See
[Notebook 35](../../notebooks/production/35_production_refit.ipynb) and
[Notebook 36](../../notebooks/production/36_production_readiness.ipynb).

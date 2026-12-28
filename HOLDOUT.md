# Phase 3.6 · Independent 2025–26 evaluation

Use the same environment, local caches, registry and original artifact directories
as Delivery C. Keep your local files private. No Hub refresh is required.

## Before opening

Run from the repository root with a single writer.

```powershell
uv run --no-sync python -m unittest discover -s tests -v
if ($LASTEXITCODE -ne 0) { throw "Tests failed" }
uv run --no-sync python runner.py holdout preflight
if ($LASTEXITCODE -ne 0) { throw "Preflight failed" }
```

The default entry point verifies the development export, the canonical JSON hash
of the reviewed Notebook 28 manifest, six finalists and their seven component
models. It does not inspect the holdout. A different selection, changed artifact
or different modeling environment stops execution. Restore the original files
if needed. Only use trusted local artifacts. Keep the existing sealed snapshot.

## Confirmed replay

Running this command opens the holdout and produces independent results.

```powershell
uv run --no-sync python runner.py notebooks run 32-33 --confirm-holdout 2025-26
```

The runner saves executed copies under workspace/executed_notebooks. Run the CLI first.
Opening a saved notebook to read its outputs does not require running its cells.
If interrupted, rerun the same command. A published replay is reused and verified.
Select 33 with the confirmation flag for report-only recovery. Preserve
any conflicting results for investigation. An interruption after accessing
the snapshot does not make it unseen again.

The protocol is recorded before opening the snapshot. The runner verifies all
six snapshot file hashes against the local Phase 3.1 manifest, checks the
schedule, scores and feature boundaries, and uses the previously audited
pregame export. It does not independently rederive every raw box-score feature.
All games on a date are predicted before updating Elo and scoring history.
The matchups use designated home and away teams. No model fitting, recalibration,
registry promotion, refresh or 2026–27 access occurs.

## Outputs

Under results/holdout/2025-26 the runner saves protocol.json, replay/32_replay.json,
replay/predictions.parquet and 33_evaluation.json. The parquet includes game IDs
in the index, team identities, dates, component estimates, forecasts, fixed
intervals and actual outcomes. The champion total uses tuned RF before both
teams have ten games and tuned Ridge afterward. Derive team scores as half the
total plus or minus half the margin. The three challenger outputs together
are a diagnostic alternative.

| Champion metric | Inclusive acceptance range |
| --- | --- |
| Accuracy | at least 63% |
| Log loss | at most 0.635 |
| Brier score | at most 0.222 |
| ROC AUC | at least 0.690 |
| Ten-bin expected calibration error | at most 4 percentage points |
| Margin MAE | at most 11.25 points |
| Total MAE | at most 15.50 points |
| Both 80% interval coverages | 76% to 84% |
| Both 95% interval coverages | 92% to 98% |

Any failed champion check yields INVESTIGATE. These are engineering tolerances.
Read them alongside the weekly bootstrap intervals, team and monthly slices,
and 2024–25 distribution changes. Positive paired gain favors the challenger.
Compare only within the same target. Team summaries count each game for both
teams. Bias means prediction minus outcome. A drift signal alone cannot establish
a change in the relationship between inputs and outcomes.

The reports stay separate from development scores. Decide on production refit
after reviewing the frozen evaluation. Further changes informed by this season
will need prospective validation on later games.

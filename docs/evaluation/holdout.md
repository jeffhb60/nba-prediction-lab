# Phase 3.6 · Independent 2025–26 evaluation

Use the same environment, local caches, registry and original artifact directories
as Delivery C. Keep your local files private. No Hub refresh is required.

## Before opening

Run from the repository root with a single writer.

```powershell
uv run --no-sync python runner.py tests run --all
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

## Original findings (retained from Notebooks 32–34)

The reviewed replay used 1,230 games across 164 calendar dates, October 21,
2025 through April 12, 2026. The recorded overall status is INVESTIGATE:
no threshold was revised or waived.

| Target | Recorded champion outcome |
| --- | --- |
| Home win | 68.62% accuracy, 0.59784 log loss, 0.7381 AUC, 0.0255 ECE; all thresholds passed |
| Total | 15.0534 MAE, 79.8% / 93.5% coverage (80% / 95% intervals); all thresholds passed |
| Margin | 11.2888 MAE against 11.25, miss by 0.0388; interval coverage 77.2% / 94.1% passed |

The margin investigation retained all games. The 20+ point blowout frequency
rose from 686/3,690 (18.6%) in development to 281/1,230 (22.8%) in holdout.
Within-band MAE was 22.31 vs 22.43 on blowouts and 8.02 vs 7.99 on other
games (holdout vs development). Mix contributed +0.9545 to the +0.6108
overall MAE shift. This accounting supports a distribution-mix explanation,
not proof that model performance cannot degrade. Ridge margin remains
conditionally accepted for offline review with favorite bias, rolling MAE
and 20+ point outcomes monitored. No champion replacement or live approval.

Sources: [32](../../notebooks/holdout/32_holdout_replay.ipynb),
[33](../../notebooks/holdout/33_holdout_evaluation.ipynb),
[34](../../notebooks/holdout/34_margin_review.ipynb). Preserve original private
reports; the notebook summaries are not re-evaluation evidence.

# Phase 3.1 · Offline experiments

Historical Phase 3.1 methodology, retained for provenance. For the existing v0.3.0 checkout, use the [installation guide](../development/installation.md) and do not recreate the frozen development export.
Use the project virtual environment as the PyCharm Jupyter kernel.

```powershell
uv run --no-sync python runner.py tests run --all
uv run --no-sync python runner.py data verify-development
```

Notebook 06 checks the original sealed partition and requires explicit holdout authorization; do not run it for ordinary development validation. The expected development set has
22,808 games and 130 eligible columns after excluding neutral_site.
The verification command reads data/development-v1 and data/integrity-report.json.
If the report is missing, use `runner.py data audit` with the cached inputs.
Investigate mismatched files before rebuilding. Docker is unnecessary for a
complete cache. A later uv sync can remove optional dependencies; preserve the original environment.

## Model notebook workflow

1. Create a separate notebook for each baseline. State the target and rationale,
   inspect eligible columns, select pregame features and display the estimator.
   Put all learned transformations inside a cloneable scikit-learn pipeline.
   Set explicit random seeds. Never impute, select by correlation or scale on
   the entire dataset. Use importable classes for custom transformers.
2. Call the functions below with the notebook's pipeline and feature names.
   Inspect validation predictions, metrics and early-season performance before
   registering. Do not use the final refit to report validation performance.

```python
import experiments as lab

model, validation, summary = lab.fit_experiment(
    pipeline, "home_win", features, window=None
)
display(summary["folds"], summary["pooled"])
run_id = lab.register("model-name", model, validation, summary)
# Later, in the same trusted environment, with new pregame rows
probabilities = lab.infer(run_id, new_rows[summary["features"]])
```

3. Use a separate tuning notebook. Pass parent=run_id to register the tuned
   version. Tune inside each training fold using chronological inner splits.
   Repeated comparisons on the four outer seasons inform development only.
   Keep 2025–26 locked until a single evaluation protocol is frozen.
4. Compare 3, 5, 7, 10 and all available prior seasons (window=None).
   Every fold fits once before the validation season. Earlier results within
   that season can inform later pregame features. The saved refit uses the
   selected window ending in 2024–25. This interface expects batch estimators.
   A stateful online rating system needs a separate sequential evaluator.

## Evaluation contract

- home_win uses probability of class 1. Rank by pooled log loss, then inspect
  Brier score, ROC AUC and accuracy at 0.5. AUC is null for a single class.
- margin is home points minus away points. total is combined points. Rank
  each separately by pooled MAE. Inspect RMSE and signed prediction bias.
- The four validation seasons span 2021–22 through 2024–25 (4,920 games).
  Compare metrics by season as well as pooled out-of-fold predictions.
  Do not compare across different targets or dataset fingerprints.

## Local storage

- results/local/model_results.json is the master comparison file.
- artifacts/registry.json maps run IDs to artifact locations and schemas.
- artifacts/runs/<id>/ contains model.joblib (including preprocessing),
  validation.parquet (game-indexed out-of-fold predictions) and run.json
  (metadata, training seasons, versions, fingerprints and metrics).
- One writer at a time. Completed run directories are the source of truth.
  Rebuild local indexes after an interrupted write with
  `uv run --no-sync python -c "import experiments as e; e.rebuild()"`.
  Registration creates a unique ID every time. Only register intentional runs.
- Keep all three locations private. No registry or master is created until
  first registration. Never load untrusted joblib files. Checksums detect
  changes but cannot authenticate a malicious replacement. Inference requires
  matching recorded versions and feature order. Clear notebook outputs
  before committing. This phase does not publish or promote models.

## Phase 3.1B · Season refresh

Keep the existing Phase 3.1 work in place. From the repository root with the
updated Hub running and the local reader configured, run

```powershell
uv run --no-sync python runner.py data season-refresh --fetch --confirm-holdout 2025-26
uv run --no-sync python runner.py data season-refresh --confirm-holdout 2025-26
uv run --no-sync python runner.py data verify-development
```

Notebook 06 replaced the historical readiness notebook; it is protected and must not be run during development. The first command
requires the Hub. The others work offline. No development manifest is changed.

- The first fetch requests four 2025–26 exports and independently replays
  features. The snapshot is published under data/holdout-v1 only after the
  structural, timing, feature and boundary checks pass. Future runs verify
  checksums and reuse it. Preserve this folder throughout selection. It is
  logically isolated, not encrypted. Do not inspect its labels during research.
- Each fetch creates a fresh private data/live-v1/2026-27 snapshot. Use
  --fetch --live-only to capture again independently. Finished games require
  paired native team logs with MATCHUP in the source payload. Check the date,
  pairing and feature coverage before using these rows. Exports are separate
  requests, so repeat after Hub updates if the partitions disagree.
- Schedule discovery checks registered season-scoped exports named schedule,
  regular-schedule, game-schedule or scheduled-games. Unknown candidate names
  are reported. A returned schedule is unverified until timestamps, status,
  postponements and identity mapping are checked. The refresh never infers
  fixtures from past results or calls external providers. Counts of future
  timestamps are diagnostic only. No live prediction ledger is created here.
- A missing live export does not invalidate a previously completed holdout
  replay. If the CLI fails, the notebook can still show an older snapshot.
  Check the capture time. Keep data, results, artifacts and outputs private.

### Historical Phase 3.1 API (superseded for official evaluation)

The earlier single-run exploratory API used
`final_evaluation.evaluate_selected(run_id, confirm=True)` from a dedicated
evaluation notebook. It writes separate scores and metrics to
results/holdout/2025-26/<target> and refuses a second evaluation there.
Do not use this legacy API for the official frozen Phase 3.6 evaluation. The supported protocol is [holdout](../evaluation/holdout.md), and production refit follows [the readiness guide](../operations/production.md). This is a local workflow guard, not access control. The legacy `final_evaluation.refit_selected(run_id)` function cloned the selected
pipeline and advanced its training window through 2025–26. It used a fixed
estimator configuration, not an active hyperparameter search. The resulting
candidate in artifacts/final/<run_id> is separate from the evaluated model
and is not automatically deployed. No live outcomes enter these steps.

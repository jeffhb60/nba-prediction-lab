# Delivery A · Nested tuning

Use the Python 3.12 environment, completed models and original development
export from Notebook 20. No Docker refresh is needed. Keep the baseline
artifacts, results and game cache. Do not run another writer during tuning.

```powershell
uv pip install -r requirements-tuning.txt
if ($LASTEXITCODE -ne 0) { throw "Install failed." }
uv run --no-sync python -m unittest discover -s tests -v
if ($LASTEXITCODE -ne 0) { throw "Tests failed." }
uv run --no-sync python runner.py notebooks run 21-22 --allow-training
```

Run from the repository root. The runner uses fresh IPython processes and
saves executed copies in `workspace/executed_notebooks/`. You can instead restart
the PyCharm kernel and run 21 and 22 individually in order. The source
notebooks should stay free of outputs in Git. Avoid uv sync while the extra
modeling dependencies are installed.

## What is being selected

| Target | Linear grid | General TPE | Early-game candidate |
|---|---|---|---|
| Home win | Logistic regression | LightGBM | LightGBM selected by early log loss from the same trials |
| Margin | Ridge | XGBoost | LightGBM tuned on early MAE |
| Total | Ridge | CatBoost | Random Forest tuned on early MAE |

A game is early if either team has fewer than ten previous games in the
season. All candidates train on all eligible games and output forecasts for
every validation game. The specialist objective changes which rows are scored
for selection. Routing, calibration and stacking are deferred. The three
specialists and six overall candidates remain separate. Logistic regression
remains eligible as a standalone model and an input for later stacking.

The full input set is the prior variant from Notebook 13. The compact set
keeps strength, Elo, availability flags, rest, recent efficiency and selected
rolling margins for wins and margins. Totals use team levels, smoothed scoring
and league scoring features. Selection is by fixed column names. The fitted
pipeline applies the selection, so inference still expects the registered
full pregame schema with fixture fields. No outcome, final score, season ID
or game ID is supplied as a predictor.

Each inner fit learns its own preprocessing. Relative weights halve every
specified number of seasons and are normalized to mean one within training.
Weighting applies to the final estimator only. Zero means equal weights.
Rolling windows restrict estimator fitting. Elo and team history continue to
use prior-date information. The final refit after a future gated evaluation
will use the saved selector, weighting policy and window.

## Time boundaries

| Evaluation | Inner validation seasons |
|---|---|
| 2021–22 | 2018–19 through 2020–21 |
| 2022–23 | 2019–20 through 2021–22 |
| 2023–24 | 2020–21 through 2022–23 |
| 2024–25 | 2021–22 through 2023–24 |
| Development refit | 2022–23 through 2024–25 |

Each inner model trains only before its validation season. The criterion is
pooled per-game log loss or absolute error. Outer forecasts use the winning
configuration from that fold, which may differ from the saved development
refit. The outer scores estimate the tuning procedure. Earlier development
analysis informed the shortlist. Keep 2025–26 sealed and 2026–27 separate.

## Budget and recovery

Each cutoff uses three 48-configuration grids, four 40-trial Optuna TPE
boosting studies and a 16-trial TPE Random Forest specialist with 64 trees
and 70% bootstrap samples. The five cutoffs total 1,600 configurations
across the studies, 4,800 inner fits and 45 outer or refit fits. CPU runtime
may be substantial. Progress is logged per study and every ten trials.

Rerun the command after an interruption. Once 21 has completed, resume with
`uv run --no-sync python runner.py notebooks run 22 --allow-training`. The single-writer JSON
journals in `results/local/tuning/` store completed trials, sampled parameters,
Optuna distributions and scores. Each TPE step rebuilds an in-memory study
from completed trials with a step-specific seed. A partial trial restarts.
Outer fits and refits run again to check reproducibility. Matching runs reuse
their IDs. Keep the same package versions and configuration. If changing the
search definition, bump VERSION in tuning_studies.py to isolate the journals.

Wait for "Tuning review ready" and share only `results/local/22_tuning_review.json`.
The file includes aggregate results by season and history, comparisons to the
parent and linear benchmark, chosen configurations and local run IDs. Positive
gain means lower loss. Compare early gains only on the early slice. The file
does not contain individual forecasts, local credentials or model binaries.
An interrupted run may leave an older report. Do not commit generated files.

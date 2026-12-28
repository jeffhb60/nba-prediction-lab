# Model catalog and research methodology

The authoritative registry is local artifacts/registry.json; model run
metadata, fitted pipelines and out-of-fold predictions are retained in
artifacts/runs. This catalog describes model families and recipes, not a second
registry. Actual feature order, versions, lineage and hyperparameters come
from the original run metadata.

| Notebook | Model family / purpose | Target |
| --- | --- | --- |
| 07 | Historical home advantage | Home win |
| 08 | Sequential Elo | Home win |
| 09 | Logistic regression with/without pregame Elo | Home win |
| 10 | Ridge margin regression | Margin |
| 11 | Prior-date Ridge total regression | Total |
| 12–13 | Training-window comparison, cold-start team priors | All |
| 14–16 | Random Forest, Extra Trees, histogram gradient boosting | All |
| 17–19 | XGBoost, LightGBM, CatBoost | All |
| 20 | Matched comparison, timing and permutation diagnostics | All |
| 21–22 | Nested linear grid and TPE tree tuning; early-game specialists | All |
| 23–25 | Complementarity, static stacking, conditional gating | All |
| 26–28 | Calibration, empirical intervals, robustness and frozen selection | All |
| 29–31 | Direct team score estimates, paired-error distribution simulation and supplement | Scores, win, margin, total |
| 35–36 | Seven-component frozen recipe refit and offline probes | All |

Home win is probability of class 1; log loss is the primary loss, with Brier,
ROC AUC, accuracy and calibration as diagnostics. Margin is home minus away
points; total is combined points. Rank regression by MAE, inspect RMSE and bias.
Only compare matched games and targets. Preprocessing learns within the
chronological training partition, with fixed seeds and prior-date history.
Nested selection is development-only; outer OOF scores estimate the tuning
procedure, not independent evidence. Calibration and stacking use earlier OOF
rows, not labels or predictions from the final refitted models. Champion
choices are governed by the [reviewed selection rule](../research/selection.md).

## Frozen champion / challenger

The reviewed selection in Notebook 28 remains the source of truth. Home-win
uses tuned Logistic Regression as champion and a history-based fade as challenger;
margin uses Ridge as champion and LightGBM/Ridge fade as challenger; total routes
tuned RF for early games to tuned Ridge at ten games of minimum team history.
The total challenger routes tuned RF to original Ridge. The exact controls, challenger recipes, component IDs and interval radii are
pinned by the original manifest. No current-season comparisons alter them.

See the detailed original [experiment methodology](../research/experiment-methodology.md),
[boosting](boosting.md), [nested tuning](../research/tuning.md),
[ensembles](../research/ensembles.md), [selection](../research/selection.md),
[team score simulation](score-simulation.md), and [official evaluation](../evaluation/holdout.md).

# Delivery C · Development selection

Use the existing Delivery B Python 3.12 environment and the same reports, development cache,
registry and local artifacts. Matplotlib is supplied with CatBoost. No Docker refresh is needed.
Keep one writer active at a time.

```powershell
uv run --no-sync python -m unittest discover -s tests -v
if ($LASTEXITCODE -ne 0) { throw "Tests failed" }
uv run --no-sync python runner.py notebooks run 26-28 --allow-training
```

Resume with selection 27-28 or 28 and --allow-training. Saved notebooks are in workspace/executed_notebooks.
Do not commit executed notebooks, reports, caches or artifacts.

## Reading the reports

- 26_calibration.json covers tuned Logistic Regression, a 20-game fade from historical
  gradient boosting to tuned Logistic Regression, and their disagreement blend. The latter
  uses equal weights above the previous seasons' 75th percentile of absolute probability
  differences. The first season initializes that gate. The next season supplies calibration
  examples. Each calibration fit uses only prior out-of-fold forecasts. All four methods
  share the two subsequent evaluation seasons. Reliability uses ten equal probability bins.
- 27_robustness.json uses all three validation seasons for margin and total. Margin compares
  Ridge to LightGBM switching and fading. Total compares both Ridge controls, original RF
  switching and fading to tuned Ridge, and tuned RF switching to each Ridge. Switches use
  the minimum prior games across teams, with the general model starting at ten. 80% and
  95% empirical intervals use prior absolute errors. Measured coverage can drift.
- 28_selection.json repeats the computations and records decisions, checksums, recipes,
  component IDs and matched scores. Reruns reject changed inputs or a conflicting manifest.
  Preserve the original decision before starting a separately versioned experiment.

## Decision rule

Compare against tuned Logistic Regression, original margin Ridge and tuned total Ridge.
Gain means control loss minus candidate loss. Home win uses log loss and points use MAE.
The bootstrap samples whole Monday through Sunday weeks within each season 2,000 times.
Use the lowest loss among candidates with a positive lower 95% gain bound and improvements
in a strict majority of seasons. Otherwise retain the control. The next lowest loss is
the challenger. These are provisional decisions. The intervals are exploratory, unadjusted
for multiple comparisons or prior model screening. They do not account for all season drift.

## Reuse and boundaries

The registry stores 21 second-level recipes, including single-model controls. Their
validation rows are matched within target. For inference, obtain the indicated component
predictions from their trusted artifacts using the same pregame cutoff. Pass only the
ordered inputs listed in the report to experiments.infer. History is the minimum number
of games already played this season by the two teams. Final calibrators use 2022–23
through 2024–25. Frozen interval radii are available in the report and fitted objects.

This stage verifies development artifacts only. Keep 2025–26 sealed pending review.
A subsequent chronological replay adapter must supply pregame component predictions and
update team state by completed date. The registry entries do not accept raw fixtures.

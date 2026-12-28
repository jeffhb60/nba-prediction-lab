# Delivery B · Matched ensembles

Run in the same local environment used for 20–22, with those reports,
the registered runs, development export and original cache still present.
No network, Hub refresh or holdout access is needed. Use one writer at a time.

```powershell
uv run --no-sync python -m unittest discover -s tests -v
if ($LASTEXITCODE -ne 0) { throw "Tests failed" }
uv run --no-sync python runner.py notebooks run 23-25 --allow-training
```

Select 24-25 or 25 with --allow-training to resume. Run 24 before 25. The runner saves
completed notebooks under workspace/executed_notebooks. Keep source notebooks
clear of outputs. The runner does not open a holdout or initiate deployment.

## Reading the results

- 23_complementarity.json describes four seasons of matched out-of-fold
  predictions, including prediction and residual correlations and situational
  errors. The feature-only 23_oof_features.parquet includes derived columns.
- 24_static.json compares six methods per target. Weighted averaging splits
  half the weight equally and gives the remaining half to the control.
  Simplex weights minimize prior log loss or MAE. The same-target stack uses
  probabilities or points. Cross and XGBoost add all targets, disagreement,
  consensus, pregame history, back-to-back status and Elo probability.
- 25_ensemble_review.json consolidates 15 controls and 33 ensemble experiments.
  The first model in each pool is the reference for gain. The second is
  the specialist. Hard gating switches at ten games of minimum team history.
  Fade tapers the specialist to zero by twenty. Disagreement blends equally
  above the training 75th percentile. Context halves the fade weight when
  neither team is on a back-to-back. Learned fits a penalized logistic gate.
- All reports live under results/local. The master file contains original
  four-season results and three-season ensemble results. Use the matched
  review to rank candidates, comparing within each target only.

## Boundaries and reuse

2021–22 supplies initial meta-training. Each next season uses only earlier
OOF rows for fitting. The scorecard covers 2022–23 through 2024–25.
Candidate selection was informed by these seasons. Treat gains as exploratory.
Freeze the recipe before any 2025–26 evaluation. Check season gains, calibration
and slice size before favoring a more complex model.

Each ensemble artifact is a fitted second-level model. Its run.json records
lineage.components, mapping each prediction input to a saved base run.
For inference, use experiments.infer with the registered input columns in
order (component predictions and history, b2b, elo_probability). Supply
pregame predictions for the same game IDs and cutoff. Never pass actual
results or recreate historical OOF values using the final component refits.
The final meta-estimator uses all four OOF seasons. A raw-fixture adapter,
holdout replay and production refit are separate post-selection work.

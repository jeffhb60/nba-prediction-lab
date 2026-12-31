# Complete notebook catalog

The Python [registry](../../src/nba_prediction_lab/execution/registry.py) is authoritative.
All 43 source notebooks (00–42) are listed. Dependencies are earlier evidence, not automatic executions.
All runs also require nbformat and IPython; every rendered notebook and receipt is saved under workspace.
Train = --allow-training; Holdout = --confirm-holdout 2025-26; neither is granted by a dry run.

Paths below are checkout-relative. Outputs listed are the registry's required persisted outputs, not every notebook display.

## Exploration

### 00 — [Data Quality Eda](../../notebooks/exploration/00_data_quality_eda.ipynb)

Before building features or fitting models, we want to verify that the local game and feature snapshots for all 19 development seasons (`2006–07` through `2024–25`) are intact and internally consistent.

- Evidence notebooks: None
- Prerequisites: `data/hub-v1`
- Optional inputs: —
- Required outputs: —
- Libraries: `pandas`, `numpy`, `pyarrow`
- Permissions: None

### 01 — [Predictive Eda](../../notebooks/exploration/01_predictive_eda.ipynb)

With raw snapshot quality verified, this notebook looks at the assembled matchup table (`matchup-v1`) to understand the three prediction targets—`home_win`, `margin`, and `total`—and see which raw features actually carry signal.

- Evidence notebooks: None
- Prerequisites: `data/hub-v1`
- Optional inputs: —
- Required outputs: —
- Libraries: `pandas`, `numpy`, `pyarrow`
- Permissions: None

### 02 — [Historical Drift Analysis](../../notebooks/exploration/02_historical_drift_analysis.ipynb)

NBA basketball in `2024–25` does not look like NBA basketball in `2006–07`. Pace, three-point volume, scoring totals, and home-court advantage have all shifted materially over the last two decades. If a model trains on 15+ years of data without accounting for that drift, old-era averages will bias modern forecasts.

- Evidence notebooks: None
- Prerequisites: `data/hub-v1`
- Optional inputs: —
- Required outputs: —
- Libraries: `pandas`, `numpy`, `pyarrow`
- Permissions: None

## Features

### 03 — [Feature Engineering](../../notebooks/features/03_feature_engineering.ipynb)

Because rolling team stats reset at the start of every NBA season, early-season games have structured missingness. Before we design preprocessing pipelines or cold-start priors, we need a clear inventory of the 131 candidate features in `matchup-v1` and an exact picture of when each block of features becomes populated.

- Evidence notebooks: None
- Prerequisites: `data/hub-v1`
- Optional inputs: —
- Required outputs: —
- Libraries: `pandas`, `numpy`, `pyarrow`
- Permissions: None

### 04 — [Dataset Validation](../../notebooks/features/04_dataset_validation.ipynb)

Before running any baselines, we lock the versioned development dataset (`development-v1`) and verify the chronological walk-forward folds that every model family will share.

- Evidence notebooks: 03
- Prerequisites: `data/hub-v1`
- Optional inputs: —
- Required outputs: —
- Libraries: `pandas`, `numpy`, `pyarrow`
- Permissions: None

### 05 — [Feature Integrity](../../notebooks/features/05_feature_integrity.ipynb)

Before trusting any model results, we need proof that the pre-built features match their intended pre-game formulas and never pull information from the game itself or later dates.

- Evidence notebooks: 04
- Prerequisites: `data/development-v1`, `data/integrity-report.json`
- Optional inputs: —
- Required outputs: —
- Libraries: `pandas`, `numpy`, `pyarrow`
- Permissions: None

### 06 — [Experiment Setup](../../notebooks/features/06_experiment_setup.ipynb)

Before running any Phase 3 baseline models, we want a single pre-flight check covering the development dataset, the walk-forward training windows, our scoring conventions, and the status of the sealed holdout and live season snapshots.

- Evidence notebooks: 05
- Prerequisites: `data/development-v1`, `data/integrity-report.json`, `data/holdout-v1/2025-26`
- Optional inputs: `data/live-v1`, `results/local/model_results.json`
- Required outputs: —
- Libraries: `pandas`, `numpy`, `pyarrow`, `sklearn`, `joblib`
- Permissions: Holdout

## Baselines

### 07 — [Home Advantage Baseline](../../notebooks/baselines/07_home_advantage_baseline.ipynb)

Before introducing team ratings or box-score features, we need a floor to beat for `home_win`. This notebook tests how much signal comes purely from knowing which team is designated as home: for each validation season, we predict the expanding historical home-win rate from all earlier seasons and compare it against a flat 50% coin flip.

- Evidence notebooks: 05
- Prerequisites: `data/development-v1`, `data/integrity-report.json`
- Optional inputs: —
- Required outputs: `artifacts/runs`, `artifacts/registry.json`, `results/local/model_results.json`
- Libraries: `pandas`, `numpy`, `pyarrow`, `sklearn`, `joblib`
- Permissions: Train

### 08 — [Elo Baseline](../../notebooks/baselines/08_elo_baseline.ipynb)

The home-only prior from Notebook 07 gives us a floor (`0.689538` log loss), but it treats a 60-win contender the same as a 20-win lottery team. Here we test a sequential Elo rating system with fixed textbook parameters—no tuning, no margin-of-victory multipliers—and score it on the exact same `4,920` validation games.

- Evidence notebooks: 07
- Prerequisites: `data/development-v1`, `data/integrity-report.json`, `data/hub-v1`, `artifacts/runs`, `artifacts/registry.json`, `results/local/model_results.json`
- Optional inputs: —
- Required outputs: `artifacts/runs`, `artifacts/registry.json`, `results/local/model_results.json`
- Libraries: `pandas`, `numpy`, `pyarrow`, `sklearn`, `joblib`
- Permissions: Train

### 09 — [Logistic Regression](../../notebooks/baselines/09_logistic_regression.ipynb)

Now that we have both a home-only floor (`0.689538`) and a strong Elo benchmark (`0.630124`), this notebook runs a two-stage experiment on the exact same `4,920` validation games:

- Evidence notebooks: 07, 08
- Prerequisites: `data/development-v1`, `data/integrity-report.json`, `data/hub-v1`, `artifacts/runs`, `artifacts/registry.json`, `results/local/model_results.json`
- Optional inputs: —
- Required outputs: `artifacts/runs`, `artifacts/registry.json`, `results/local/model_results.json`
- Libraries: `pandas`, `numpy`, `pyarrow`, `sklearn`, `joblib`
- Permissions: Train

### 10 — [Ridge Margin Regression](../../notebooks/baselines/10_ridge_margin_regression.ipynb)

With our `home_win` baselines in place, we turn to the first continuous target: final home scoring margin (`home_score - away_score`, where `+6` means home by six).

- Evidence notebooks: 05
- Prerequisites: `data/development-v1`, `data/integrity-report.json`
- Optional inputs: —
- Required outputs: `artifacts/runs`, `artifacts/registry.json`, `results/local/model_results.json`
- Libraries: `pandas`, `numpy`, `pyarrow`, `sklearn`, `joblib`
- Permissions: Train

### 11 — [Ridge Total Points](../../notebooks/baselines/11_ridge_total_points.ipynb)

The third and final target is the game total (`home_score + away_score`, including overtime). Unlike win probability or point margin, totals have drifted upward by roughly 30 points since `2006–07`, which means an expanding historical mean or median is a weak yardstick.

- Evidence notebooks: 05
- Prerequisites: `data/development-v1`, `data/integrity-report.json`
- Optional inputs: —
- Required outputs: `artifacts/runs`, `artifacts/registry.json`, `results/local/model_results.json`
- Libraries: `pandas`, `numpy`, `pyarrow`, `sklearn`, `joblib`
- Permissions: Train

### 12 — [Training Window Analysis](../../notebooks/baselines/12_training_window_analysis.ipynb)

Notebook 11 showed that training on all historical seasons since `2006–07` causes a `-15.2` point underprediction bias on early-season totals, while Notebooks 07–09 showed a persistent `+2.7 pp` home-win overprediction bias from pre-2019 home-court advantage.

- Evidence notebooks: 09, 10, 11
- Prerequisites: `data/development-v1`, `data/integrity-report.json`, `data/hub-v1`, `artifacts/runs`, `artifacts/registry.json`, `results/local/model_results.json`
- Optional inputs: —
- Required outputs: `artifacts/runs`, `artifacts/registry.json`, `results/local/model_results.json`
- Libraries: `pandas`, `numpy`, `pyarrow`, `sklearn`, `joblib`
- Permissions: Train

### 13 — [Cold Start Features](../../notebooks/baselines/13_cold_start_features.ipynb)

Even after switching `total` to a 5-season training window in Notebook 12, early-season games (`0–9` games played) still suffer because rolling box-score windows reset to `NaN` every October. Meanwhile, `margin` has not yet been given pregame Elo at all.

- Evidence notebooks: 12
- Prerequisites: `data/development-v1`, `data/integrity-report.json`, `data/hub-v1`, `artifacts/runs`, `artifacts/registry.json`, `results/local/model_results.json`
- Optional inputs: —
- Required outputs: `artifacts/runs`, `artifacts/registry.json`, `results/local/model_results.json`
- Libraries: `pandas`, `numpy`, `pyarrow`, `sklearn`, `joblib`
- Permissions: Train

## Advanced Models

### 14 — [Random Forest](../../notebooks/advanced_models/14_random_forest.ipynb)

This notebook tests whether nonlinear bagged decision trees can beat the leading linear + prior controls from Notebook 13 (`home_win`, `margin`, and `total`) on the exact same `4,920` validation games (`2021–22` through `2024–25`).

- Evidence notebooks: 13
- Prerequisites: `data/development-v1`, `data/integrity-report.json`, `data/hub-v1`, `artifacts/runs`, `artifacts/registry.json`, `results/local/model_results.json`
- Optional inputs: —
- Required outputs: `artifacts/runs`, `artifacts/registry.json`, `results/local/model_results.json`
- Libraries: `pandas`, `numpy`, `pyarrow`, `sklearn`, `joblib`
- Permissions: Train

### 15 — [Extra Trees](../../notebooks/advanced_models/15_extra_trees.ipynb)

Extra Trees keeps the same tree budget and regularization as Notebook 14 (`100` trees, `max_depth=10`, `min_samples_leaf=20`, `max_features='sqrt'`, `random_state=42`) but replaces greedy split search with randomized thresholds and trains each tree on all rows (`bootstrap=False`).

- Evidence notebooks: 14
- Prerequisites: `data/development-v1`, `data/integrity-report.json`, `data/hub-v1`, `artifacts/runs`, `artifacts/registry.json`, `results/local/model_results.json`
- Optional inputs: —
- Required outputs: `artifacts/runs`, `artifacts/registry.json`, `results/local/model_results.json`
- Libraries: `pandas`, `numpy`, `pyarrow`, `sklearn`, `joblib`
- Permissions: Train

### 16 — [Hist Gradient Boosting](../../notebooks/advanced_models/16_hist_gradient_boosting.ipynb)

Bagged trees (Notebooks 14–15) trailed the linear + prior controls across all three targets. Here we test scikit-learn's `HistGradientBoostingClassifier` and `HistGradientBoostingRegressor` with fixed, regularized settings (`max_iter=100`, `learning_rate=0.05`, `max_leaf_nodes=15`, `min_samples_leaf=30`, `l2_regularization=1.0`, `early_stopping=False`, `random_state=42`).

- Evidence notebooks: 15
- Prerequisites: `data/development-v1`, `data/integrity-report.json`, `data/hub-v1`, `artifacts/runs`, `artifacts/registry.json`, `results/local/model_results.json`
- Optional inputs: —
- Required outputs: `artifacts/runs`, `artifacts/registry.json`, `results/local/model_results.json`
- Libraries: `pandas`, `numpy`, `pyarrow`, `sklearn`, `joblib`
- Permissions: Train

### 17 — [Xgboost](../../notebooks/advanced_models/17_xgboost.ipynb)

This notebook benchmarks CPU histogram `XGBoost` (`tree_method='hist'`, `max_depth=4`, `min_child_weight=5`, `n_estimators=100`, `learning_rate=0.05`, `reg_lambda=1.0`, `n_jobs=1`, `random_state=42`).

- Evidence notebooks: 16
- Prerequisites: `data/development-v1`, `data/integrity-report.json`, `data/hub-v1`, `artifacts/runs`, `artifacts/registry.json`, `results/local/model_results.json`
- Optional inputs: —
- Required outputs: `artifacts/runs`, `artifacts/registry.json`, `results/local/model_results.json`, `results/local/boost_diagnostics`
- Libraries: `pandas`, `numpy`, `pyarrow`, `sklearn`, `joblib`, `xgboost`
- Permissions: Train

### 18 — [Lightgbm](../../notebooks/advanced_models/18_lightgbm.ipynb)

This notebook benchmarks leaf-wise `LightGBM` (`num_leaves=15`, `min_child_samples=30`, `n_estimators=100`, `learning_rate=0.05`, `reg_lambda=1.0`, `deterministic=True`, `n_jobs=1`, `random_state=42`).

- Evidence notebooks: 16
- Prerequisites: `data/development-v1`, `data/integrity-report.json`, `data/hub-v1`, `artifacts/runs`, `artifacts/registry.json`, `results/local/model_results.json`
- Optional inputs: —
- Required outputs: `artifacts/runs`, `artifacts/registry.json`, `results/local/model_results.json`, `results/local/boost_diagnostics`
- Libraries: `pandas`, `numpy`, `pyarrow`, `sklearn`, `joblib`, `lightgbm`
- Permissions: Train

### 19 — [Catboost](../../notebooks/advanced_models/19_catboost.ipynb)

This notebook benchmarks symmetric-tree `CatBoost` (`depth=4`, `l2_leaf_reg=3.0`, `iterations=100`, `learning_rate=0.05`, `thread_count=1`, `random_seed=42`).

- Evidence notebooks: 16
- Prerequisites: `data/development-v1`, `data/integrity-report.json`, `data/hub-v1`, `artifacts/runs`, `artifacts/registry.json`, `results/local/model_results.json`
- Optional inputs: —
- Required outputs: `artifacts/runs`, `artifacts/registry.json`, `results/local/model_results.json`, `results/local/boost_diagnostics`
- Libraries: `pandas`, `numpy`, `pyarrow`, `sklearn`, `joblib`, `catboost`
- Permissions: Train

### 20 — [Model Comparison](../../notebooks/advanced_models/20_model_comparison.ipynb)

This notebook brings together all 21 untuned baseline configurations (7 model families × 3 targets) from Notebooks 13–19 on the exact same `4,920` validation games (`2021–22` through `2024–25`).

- Evidence notebooks: 14, 15, 16, 17, 18, 19
- Prerequisites: `data/development-v1`, `data/integrity-report.json`, `data/hub-v1`, `artifacts/runs`, `artifacts/registry.json`, `results/local/model_results.json`, `results/local/boost_diagnostics`
- Optional inputs: —
- Required outputs: `results/local/20_model_comparison.json`
- Libraries: `pandas`, `numpy`, `pyarrow`, `sklearn`, `joblib`, `xgboost`, `lightgbm`, `catboost`
- Permissions: None

## Tuning

### 21 — [Linear Tuning](../../notebooks/tuning/21_linear_tuning.ipynb)

This notebook tunes the leading Notebook 13 linear baselines—`LogisticRegression` for `home_win` and `Ridge` for `margin` and `total`—across `48` fixed configurations per target.

- Evidence notebooks: 20
- Prerequisites: `data/development-v1`, `data/integrity-report.json`, `data/hub-v1`, `artifacts/runs`, `artifacts/registry.json`, `results/local/model_results.json`, `results/local/20_model_comparison.json`
- Optional inputs: —
- Required outputs: `artifacts/runs`, `artifacts/registry.json`, `results/local/model_results.json`, `results/local/tuning`, `results/local/tuning/linear.json`
- Libraries: `pandas`, `numpy`, `pyarrow`, `sklearn`, `joblib`, `xgboost`, `lightgbm`, `catboost`, `optuna`
- Permissions: Train

### 22 — [Tree Tuning](../../notebooks/tuning/22_tree_tuning.ipynb)

This notebook runs nested chronological Optuna TPE searches for the top tree families from Notebook 20: - **Overall challengers:** `LightGBM` (`home_win`), `XGBoost` (`margin`), `CatBoost` (`total`). - **Early-season specialists (<10 prior games):** `LightGBM` (`home_win`, selected from the same trials), `LightGBM` (`margin`), and `Random Forest` (`total`).

- Evidence notebooks: 21
- Prerequisites: `data/development-v1`, `data/integrity-report.json`, `data/hub-v1`, `artifacts/runs`, `artifacts/registry.json`, `results/local/model_results.json`, `results/local/20_model_comparison.json`, `results/local/tuning`, `results/local/tuning/linear.json`
- Optional inputs: —
- Required outputs: `artifacts/runs`, `artifacts/registry.json`, `results/local/model_results.json`, `results/local/tuning`, `results/local/tuning/trees.json`, `results/local/22_tuning_review.json`
- Libraries: `pandas`, `numpy`, `pyarrow`, `sklearn`, `joblib`, `xgboost`, `lightgbm`, `catboost`, `optuna`
- Permissions: Train

## Selection

### 23 — [Model Complementarity](../../notebooks/selection/23_model_complementarity.ipynb)

Before building ensembles, we examine where the top candidate models from Notebooks 13–22 actually disagree across all `4,920` development games (`2021–22` through `2024–25`).

- Evidence notebooks: 20, 22
- Prerequisites: `data/development-v1`, `data/integrity-report.json`, `data/hub-v1`, `artifacts/runs`, `artifacts/registry.json`, `results/local/model_results.json`, `results/local/20_model_comparison.json`, `results/local/22_tuning_review.json`
- Optional inputs: —
- Required outputs: `results/local/23_complementarity.json`, `results/local/23_oof_features.parquet`
- Libraries: `pandas`, `numpy`, `pyarrow`, `sklearn`, `joblib`, `xgboost`, `lightgbm`, `catboost`
- Permissions: None

### 24 — [Ensemble Stacking](../../notebooks/selection/24_ensemble_stacking.ipynb)

This notebook evaluates six static combination methods across `3,690` chronological meta-validation games (`2022–23` through `2024–25`, using `2021–22` as the initial meta-training fold): - **Simple & weighted blends:** `mean`, `weighted` (extra weight on the linear control), and `simplex` (optimized nonnegative weights). - **Stacking meta-learners:** `stack` (regularized same-target Logistic/Ridge), `cross` (cross-target stacking), and `xgb` (shallow XGBoost meta-learner).

- Evidence notebooks: 20, 22
- Prerequisites: `data/development-v1`, `data/integrity-report.json`, `data/hub-v1`, `artifacts/runs`, `artifacts/registry.json`, `results/local/model_results.json`, `results/local/20_model_comparison.json`, `results/local/22_tuning_review.json`
- Optional inputs: —
- Required outputs: `artifacts/runs`, `artifacts/registry.json`, `results/local/model_results.json`, `results/local/24_static.json`
- Libraries: `pandas`, `numpy`, `pyarrow`, `sklearn`, `joblib`, `xgboost`, `lightgbm`, `catboost`
- Permissions: Train

### 25 — [Conditional Ensembles](../../notebooks/selection/25_conditional_ensembles.ipynb)

Because Notebook 23 showed that tree models outperform linear models on early-season games (`<10` prior games) while linear models lead on established games, this notebook tests five conditional gating strategies pairing each target's top two models: - `hard`: switch at 10 prior games. - `fade`: linear ramp from tree to linear between 10 and 20 games. - `disagreement`: weight by within-game model spread. - `context`: combine rest and team experience. - `learned`: regularized logistic mixing weight.

- Evidence notebooks: 24
- Prerequisites: `data/development-v1`, `data/integrity-report.json`, `data/hub-v1`, `artifacts/runs`, `artifacts/registry.json`, `results/local/model_results.json`, `results/local/20_model_comparison.json`, `results/local/22_tuning_review.json`, `results/local/24_static.json`
- Optional inputs: —
- Required outputs: `artifacts/runs`, `artifacts/registry.json`, `results/local/model_results.json`, `results/local/25_ensemble_review.json`
- Libraries: `pandas`, `numpy`, `pyarrow`, `sklearn`, `joblib`, `xgboost`, `lightgbm`, `catboost`
- Permissions: Train

### 26 — [Probability Calibration](../../notebooks/selection/26_probability_calibration.ipynb)

This notebook tests whether post-hoc calibration (`platt`, `temperature`, `isotonic`) improves the top three `home_win` finalists (`logistic`, `fade`, `disagreement`) compared to their `raw` probabilities.

- Evidence notebooks: 25
- Prerequisites: `data/development-v1`, `data/integrity-report.json`, `data/hub-v1`, `artifacts/runs`, `artifacts/registry.json`, `results/local/model_results.json`, `results/local/20_model_comparison.json`, `results/local/22_tuning_review.json`, `results/local/25_ensemble_review.json`
- Optional inputs: —
- Required outputs: `artifacts/runs`, `artifacts/registry.json`, `results/local/model_results.json`, `results/local/26_calibration.json`
- Libraries: `pandas`, `numpy`, `pyarrow`, `sklearn`, `joblib`, `xgboost`, `lightgbm`, `catboost`, `matplotlib`
- Permissions: Train

### 27 — [Finalist Robustness](../../notebooks/selection/27_finalist_robustness.ipynb)

This notebook runs 7-day block-bootstrapped paired gain tests (`2,000` replicates, 95% confidence) and empirical prediction-interval coverage checks (`80%` and `95%` levels) for `margin` (`3` recipes) and `total` (`6` recipes) across `2022–23` through `2024–25`.

- Evidence notebooks: 25
- Prerequisites: `data/development-v1`, `data/integrity-report.json`, `data/hub-v1`, `artifacts/runs`, `artifacts/registry.json`, `results/local/model_results.json`, `results/local/20_model_comparison.json`, `results/local/22_tuning_review.json`, `results/local/25_ensemble_review.json`
- Optional inputs: —
- Required outputs: `artifacts/runs`, `artifacts/registry.json`, `results/local/model_results.json`, `results/local/27_robustness.json`
- Libraries: `pandas`, `numpy`, `pyarrow`, `sklearn`, `joblib`, `xgboost`, `lightgbm`, `catboost`
- Permissions: Train

### 28 — [Model Selection](../../notebooks/selection/28_model_selection.ipynb)

This notebook applies the `selection-v1` promotion rule across all three targets, verifies all 36 underlying artifacts, and freezes the development champion and challenger manifest to `results/local/28_selection.json`.

- Evidence notebooks: 26, 27
- Prerequisites: `data/development-v1`, `data/integrity-report.json`, `data/hub-v1`, `artifacts/runs`, `artifacts/registry.json`, `results/local/model_results.json`, `results/local/20_model_comparison.json`, `results/local/22_tuning_review.json`, `results/local/25_ensemble_review.json`, `results/local/26_calibration.json`, `results/local/27_robustness.json`
- Optional inputs: —
- Required outputs: `results/local/28_selection.json`, `artifacts/runs`, `artifacts/registry.json`, `results/local/model_results.json`
- Libraries: `pandas`, `numpy`, `pyarrow`, `sklearn`, `joblib`, `xgboost`, `lightgbm`, `catboost`
- Permissions: Train

### 29 — [Team Score Regression](../../notebooks/selection/29_team_score_regression.ipynb)

Instead of modeling `margin` and `total` directly, this notebook tests six model families (`ridge`, `multi-ridge`, `forest`, `XGBoost`, `LightGBM`, `CatBoost`) that predict `home_score` and `away_score` directly and then reconstruct `margin` and `total`.

- Evidence notebooks: 28
- Prerequisites: `data/development-v1`, `data/integrity-report.json`, `data/hub-v1`, `artifacts/runs`, `artifacts/registry.json`, `results/local/model_results.json`, `results/local/28_selection.json`, `results/local/26_calibration.json`, `results/local/27_robustness.json`
- Optional inputs: —
- Required outputs: `artifacts/runs`, `artifacts/registry.json`, `results/local/model_results.json`, `results/local/29_scores.json`
- Libraries: `pandas`, `numpy`, `pyarrow`, `sklearn`, `joblib`, `xgboost`, `lightgbm`, `catboost`
- Permissions: Train

### 30 — [Score Distribution Simulation](../../notebooks/selection/30_score_distribution_simulation.ipynb)

This notebook simulates full score distributions (`10,000` draws per game) centered on the equal-weight average of the six direct-score models from Notebook 29.

- Evidence notebooks: 29
- Prerequisites: `data/development-v1`, `data/integrity-report.json`, `data/hub-v1`, `artifacts/runs`, `artifacts/registry.json`, `results/local/model_results.json`, `results/local/28_selection.json`, `results/local/26_calibration.json`, `results/local/27_robustness.json`, `results/local/29_scores.json`
- Optional inputs: —
- Required outputs: `artifacts/runs`, `artifacts/registry.json`, `results/local/model_results.json`, `results/local/30_simulation.json`
- Libraries: `pandas`, `numpy`, `pyarrow`, `sklearn`, `joblib`, `xgboost`, `lightgbm`, `catboost`
- Permissions: Train

### 31 — [Score Model Comparison](../../notebooks/selection/31_score_model_comparison.ipynb)

This notebook benchmarks the Notebook 29 direct-score models, Notebook 30 simulations, and a `combined` average (empirical simulation + frozen champions) against the frozen Notebook 28 champions on identical validation games (`3,690` games for points targets, `2,460` for `home_win`).

- Evidence notebooks: 29, 30
- Prerequisites: `data/development-v1`, `data/integrity-report.json`, `data/hub-v1`, `artifacts/runs`, `artifacts/registry.json`, `results/local/model_results.json`, `results/local/28_selection.json`, `results/local/26_calibration.json`, `results/local/27_robustness.json`, `results/local/29_scores.json`, `results/local/30_simulation.json`
- Optional inputs: —
- Required outputs: `artifacts/runs`, `artifacts/registry.json`, `results/local/model_results.json`, `results/local/31_supplement.json`
- Libraries: `pandas`, `numpy`, `pyarrow`, `sklearn`, `joblib`, `xgboost`, `lightgbm`, `catboost`
- Permissions: Train

## Holdout

### 32 — [Holdout Replay](../../notebooks/holdout/32_holdout_replay.ipynb)

This notebook executes the preflight audit and calendar-day replay of the sealed `2025–26` NBA regular season (`1,230` games across `164` dates) using the frozen Notebook 28 champions and challengers.

- Evidence notebooks: 28
- Prerequisites: `data/development-v1`, `data/integrity-report.json`, `data/hub-v1`, `artifacts/runs`, `artifacts/registry.json`, `results/local/model_results.json`, `results/local/28_selection.json`, `data/holdout-v1/2025-26`
- Optional inputs: —
- Required outputs: `results/holdout/2025-26/protocol.json`, `results/holdout/2025-26/replay/32_replay.json`, `results/holdout/2025-26/replay/predictions.parquet`
- Libraries: `pandas`, `numpy`, `pyarrow`, `sklearn`, `joblib`, `xgboost`, `lightgbm`, `catboost`
- Permissions: Holdout

### 33 — [Holdout Evaluation](../../notebooks/holdout/33_holdout_evaluation.ipynb)

This notebook evaluates the frozen champions and challengers on the sealed `2025–26` replay (`1,230` games) against the pre-registered acceptance thresholds, computes paired weekly-bootstrap champion vs. challenger CIs, and checks feature and prediction drift against `2024–25`.

- Evidence notebooks: 32
- Prerequisites: `data/development-v1`, `data/integrity-report.json`, `data/hub-v1`, `artifacts/runs`, `artifacts/registry.json`, `results/local/model_results.json`, `results/local/28_selection.json`, `data/holdout-v1/2025-26`, `results/holdout/2025-26/protocol.json`, `results/holdout/2025-26/replay/32_replay.json`, `results/holdout/2025-26/replay/predictions.parquet`
- Optional inputs: —
- Required outputs: `results/holdout/2025-26/33_evaluation.json`
- Libraries: `pandas`, `numpy`, `pyarrow`, `sklearn`, `joblib`, `xgboost`, `lightgbm`, `catboost`
- Permissions: Holdout

### 34 — [Margin Review](../../notebooks/holdout/34_margin_review.ipynb)

This notebook diagnoses why `champion_margin` MAE rose from `10.6781` in development to `11.2888` on the `2025–26` holdout (`+0.6108` pts, exceeding the `11.25` threshold by `0.0388` pts / `47.8` total excess points).

- Evidence notebooks: 33
- Prerequisites: `data/development-v1`, `data/integrity-report.json`, `data/hub-v1`, `artifacts/runs`, `artifacts/registry.json`, `results/local/model_results.json`, `results/local/28_selection.json`, `data/holdout-v1/2025-26`, `results/holdout/2025-26/protocol.json`, `results/holdout/2025-26/replay/32_replay.json`, `results/holdout/2025-26/replay/predictions.parquet`, `results/holdout/2025-26/33_evaluation.json`
- Optional inputs: —
- Required outputs: `results/holdout/2025-26/34_margin_review.json`
- Libraries: `pandas`, `numpy`, `pyarrow`, `sklearn`, `joblib`, `xgboost`, `lightgbm`, `catboost`
- Permissions: Holdout

## Production

### 35 — [Production Refit](../../notebooks/production/35_production_refit.ipynb)

This notebook verifies the frozen selection, holdout replay, and margin review before advancing each component's training window by one season to incorporate `2025–26` (`22,808 + 1,230 = 24,038` games through `2026-04-12`).

- Evidence notebooks: 34
- Prerequisites: `data/development-v1`, `data/integrity-report.json`, `data/hub-v1`, `artifacts/runs`, `artifacts/registry.json`, `results/local/model_results.json`, `results/local/28_selection.json`, `data/holdout-v1/2025-26`, `results/holdout/2025-26/protocol.json`, `results/holdout/2025-26/replay/32_replay.json`, `results/holdout/2025-26/replay/predictions.parquet`, `results/holdout/2025-26/33_evaluation.json`, `results/holdout/2025-26/34_margin_review.json`
- Optional inputs: —
- Required outputs: `artifacts/production`, `results/local/35_production_refit.json`
- Libraries: `pandas`, `numpy`, `pyarrow`, `sklearn`, `joblib`, `xgboost`, `lightgbm`, `catboost`
- Permissions: Train, Holdout

### 36 — [Production Readiness](../../notebooks/production/36_production_readiness.ipynb)

This final notebook loads the local production candidate bundle (`season-2025-26-a6abd6de87b5fafb`), verifies artifact checksums, runs synthetic two-game probes at every routing boundary (`history = 0, 9, 10, 19, 20`), measures warm inference latency, and reviews the monitoring reference.

- Evidence notebooks: 35
- Prerequisites: `artifacts/production`, `results/local/35_production_refit.json`
- Optional inputs: —
- Required outputs: `results/local/36_production_readiness.json`
- Libraries: `pandas`, `numpy`, `pyarrow`, `sklearn`, `joblib`, `xgboost`, `lightgbm`, `catboost`
- Permissions: None

## Monitoring

### 37 — [Current Season Replay](../../notebooks/monitoring/37_current_season_replay.ipynb)

This notebook loads the verified production candidate bundle (`season-2025-26-a6abd6de87b5fafb`), reconstructs completed `2026–27` games and box scores from operational team/player logs, audits pregame features, and quotes each complete calendar date before updating history.

- Evidence notebooks: 36
- Prerequisites: `artifacts/production`, `results/local/35_production_refit.json`, `results/local/36_production_readiness.json`, `data/current-season-v1/2026-27`
- Optional inputs: —
- Required outputs: `results/local/37_current_season_replay.json`, `results/current-season/2026-27`
- Libraries: `pandas`, `numpy`, `pyarrow`, `sklearn`, `joblib`, `xgboost`, `lightgbm`, `catboost`
- Permissions: None

### 38 — [Current Season Evaluation](../../notebooks/monitoring/38_current_season_evaluation.ipynb)

This notebook evaluates the frozen champion and challenger models across the `457` completed `2026–27` games (`2026-10-20` through `2026-12-25`) and compares them against a matched `457`-game elapsed-season prefix from the `2025–26` holdout.

- Evidence notebooks: 37
- Prerequisites: `artifacts/production`, `results/local/35_production_refit.json`, `results/local/36_production_readiness.json`, `data/current-season-v1/2026-27`, `data/holdout-v1/2025-26`, `results/holdout/2025-26/protocol.json`, `results/holdout/2025-26/replay/32_replay.json`, `results/holdout/2025-26/replay/predictions.parquet`, `results/holdout/2025-26/33_evaluation.json`, `results/holdout/2025-26/34_margin_review.json`, `results/local/37_current_season_replay.json`, `results/current-season/2026-27`
- Optional inputs: —
- Required outputs: `results/local/38_current_season_evaluation.json`
- Libraries: `pandas`, `numpy`, `pyarrow`, `sklearn`, `joblib`, `xgboost`, `lightgbm`, `catboost`
- Permissions: Holdout

### 39 — [Current Season Drift](../../notebooks/monitoring/39_current_season_drift.ipynb)

This notebook applies the unchanged holdout acceptance limits and deterioration screens to the `457` completed `2026–27` games, compares feature and prediction distributions against the matched `2025–26` elapsed-season prefix, and tracks rolling 28-day error trends.

- Evidence notebooks: 38
- Prerequisites: `artifacts/production`, `results/local/35_production_refit.json`, `results/local/36_production_readiness.json`, `data/current-season-v1/2026-27`, `data/holdout-v1/2025-26`, `results/holdout/2025-26/protocol.json`, `results/holdout/2025-26/replay/32_replay.json`, `results/holdout/2025-26/replay/predictions.parquet`, `results/holdout/2025-26/33_evaluation.json`, `results/holdout/2025-26/34_margin_review.json`, `results/local/37_current_season_replay.json`, `results/local/38_current_season_evaluation.json`, `results/current-season/2026-27`
- Optional inputs: —
- Required outputs: `results/local/39_current_season_drift.json`
- Libraries: `pandas`, `numpy`, `pyarrow`, `sklearn`, `joblib`, `xgboost`, `lightgbm`, `catboost`
- Permissions: Holdout

## Phase 4A — Advanced modeling

### 40 — [Advanced Feature Audit](../../notebooks/phase4a/40_advanced_feature_audit.ipynb)

Independent prior-date feature construction and Hub rate/prefix-audit checks on frozen development inputs.

- Evidence notebooks: 05
- Prerequisites: `data/development-v1`, `data/integrity-report.json`, `data/hub-v1`, `data/integrity-v1`
- Optional inputs: —
- Required outputs: `data/phase4a-v1`
- Libraries: `pandas`, `numpy`, `pyarrow`, `sklearn`, `joblib`
- Permissions: None

### 41 — [Advanced Feature Study](../../notebooks/phase4a/41_advanced_feature_study.ipynb)

Matched ablations and training-window sensitivity using original fold-specific configurations. Stores separate development candidates.

- Evidence notebooks: 28, 40
- Prerequisites: `data/development-v1`, `data/integrity-report.json`, `data/hub-v1`, `artifacts/runs`, `artifacts/registry.json`, `results/local/model_results.json`, `data/integrity-v1`, `data/phase4a-v1`, `results/local/28_selection.json`
- Optional inputs: —
- Required outputs: `artifacts/phase4a-v1/components`, `artifacts/phase4a-v1/experiments.json`
- Libraries: `pandas`, `numpy`, `pyarrow`, `sklearn`, `joblib`, `xgboost`, `lightgbm`, `catboost`
- Permissions: Train

### 42 — [Advanced Model Review](../../notebooks/phase4a/42_advanced_model_review.ipynb)

Chronological blending, calibration, intervals and descriptive paired comparisons. No deployment approval.

- Evidence notebooks: 41
- Prerequisites: `data/development-v1`, `data/integrity-report.json`, `data/hub-v1`, `artifacts/runs`, `artifacts/registry.json`, `results/local/model_results.json`, `data/integrity-v1`, `data/phase4a-v1`, `artifacts/phase4a-v1/components`, `artifacts/phase4a-v1/experiments.json`, `results/local/28_selection.json`
- Optional inputs: —
- Required outputs: `artifacts/phase4a-v1/review`
- Libraries: `pandas`, `numpy`, `pyarrow`, `sklearn`, `joblib`, `xgboost`, `lightgbm`, `catboost`
- Permissions: Train

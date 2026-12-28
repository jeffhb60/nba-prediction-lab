# Delivery D · Team scores and simulation

Use the same Python 3.12 environment and local files used for Delivery C.
Keep the development export, games cache, artifacts, registry, master results and
reports 26–28. No Docker access or holdout data is required. Run one writer at a time.

```powershell
uv run --no-sync python -m unittest discover -s tests -v
if ($LASTEXITCODE -ne 0) { throw "Tests failed" }
uv run --no-sync python runner.py notebooks run 29-31 --allow-training
```

Resume with notebook selection 30-31 or 31 and --allow-training. Matching completed model runs are reused.
Executed copies go to workspace/executed_notebooks. Keep local data, artifacts, results
and executed notebooks outside Git. The original selection stays unchanged.

## Reading the reports

- 29_scores.json covers four out-of-fold seasons from 2021–22 through 2024–25.
  Each model trains on the prior five seasons. Final refits use the last five
  development seasons. Cold-start priors can use older history. Models use
  rolling offense and defense, interactions, venue scoring, schedule congestion,
  volatility and opponent-relative points allowed. The latter subtracts the
  opponent's pregame scoring average over up to ten prior games, with zero
  adjustment residual on debut. Possessions approximate the ratio of rolling
  means. They are not observed possessions. No hyperparameter search is run.
- 30_simulation.json uses the equal average of six score pairs. Each validation
  season draws from paired errors of earlier out-of-fold predictions only.
  2021–22 initializes the error distribution. Conditional cells split at ten
  games and the prior median projected total. Cells below 50 games fall back to
  the full pool. Each method uses 10,000 draws per game keyed to the game ID.
  The 80% and 95% central intervals are evaluated for coverage, width and
  interval score. Lower interval scores are better. The low-count probability
  correction adds half a win and half a loss. A one-point random tiebreak is
  a rounding convention, not a model of overtime.
- 31_supplement.json is the authoritative matched comparison. Team points,
  margin and totals use 3,690 games from 2022–23 to 2024–25. Win probability
  uses 2,460 games from 2023–24 and 2024–25. Frozen team scores use half the
  sum or difference of total and margin. Direct win estimates use the normal
  CDF with earlier out-of-fold margin errors. The combined forecast averages
  frozen and empirical predictions separately for points and probability.
  It does not supply a single joint distribution. Only the simulations do.
- A positive gain means lower MAE or log loss. Weekly paired bootstrap intervals
  and season wins follow the Delivery C rule. Flags are exploratory given
  repeated comparisons. No flag replaces a champion or opens the holdout.

## Saved models

The master index and registry add ten team_scores runs. Pooled metrics use
rows with available win probabilities, so compare methods in the supplement.
Validation parquet files retain the warmup scores and missing probabilities
where appropriate. Each run.json stores the feature order and dependencies.

Use experiments.infer with the registered columns and unique game IDs. Direct
estimators return a home_score and away_score frame. Their saved errors support
prior_probability. Simulation artifacts take those two averaged columns and
history (the lower pregame count). The combined artifact takes frozen and
empirical margin, total and win estimates. These are model inputs, not raw
fixtures. Compute them as of tipoff before any future replay. Only load trusted
local artifacts. Deployment and holdout replay require separate integration.

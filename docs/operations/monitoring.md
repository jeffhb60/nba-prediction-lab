# Phase 3.8 · Current-season replay and review

Use the same local environment and verified Phase 3.7 candidate. Start the Docker
Hub and refresh its current season before running this delivery.

```powershell
uv run --no-sync python runner.py notebooks run 37-39 --refresh-current --confirm-holdout 2025-26
```

The runner captures three read-only exports from the local Hub and executes
notebooks 37–39. Source snapshots, per-run outputs, and executed notebooks are
ignored by Git. Repeat on an existing snapshot by omitting `--refresh-current` (optionally use `--cached` to reuse verified execution receipts), or resume
Notebook 38-39 or 39 by selecting the numbers and confirming 2025-26 access.

## Data and time boundaries

- Require the operational regular-team-games, team-features and regular-player-games
  exports. Reconstruct canonical game and box views from paired team logs
  using native columns and payload_json (including OREB). Reject missing or
  invalid required statistics. No historical-only endpoint or database connection is required.
- Use past NBA calendar days only (America/New_York, strictly before the
  snapshot start date). Reconcile native and canonical identifiers, paired scores
  and player/feature game coverage. Reconstruct pregame features independently
  from raw team statistics and player logs and verify prior-date rolling windows.
  Both game and box views derive from one native team source, so this is not
  independent final-score verification. Fail on disagreements.
- Reuse the reviewed MATCHUP home/away resolver, including the neutral-site exception. Neutral-site flags are audited but
  excluded from the frozen predictors as before.
- Forecast all games on a date before updating any history. Advance a copy of
  the saved rating and history state; never modify or fit the candidate.
- Historical source publication times and full schedule completeness cannot be
  guaranteed from completed-game exports alone. All forecasts here are
  retrospective, even if their inputs were reconstructed chronologically.

## Reports

| Notebook | Report in results/local |
|---|---|
| 37 Current Season Replay | 37_current_season_replay.json |
| 38 Current Season Evaluation | 38_current_season_evaluation.json |
| 39 Current Season Drift | 39_current_season_drift.json |

Each report has a matching run ID. Immutable replay inputs and outputs live
under data/current-season-v1/ and results/current-season/2026-27/<run-id>/.
The replay saves the predictions, audited predictors, and advanced history
as separate artifacts. The original production registry and research results
remain unchanged. The runner saves rendered notebooks in workspace/executed_notebooks/.

## Decision policy

- Keep the original thresholds and margin exception from Phase 3.6. Compare
  current metrics to original holdout predecessor metrics over approximately
  matched elapsed season days, and to the full holdout. This comparison
  includes changes in both model and season.
- Report accuracy, log loss, Brier, AUC, calibration, regression MAE/RMSE/bias,
  coverage, projected scores, and paired weekly-block confidence intervals
  when the sample is sufficient. Compare early (0–9), transition (10–19),
  and established (20+) games. Report monthly and team metrics.
- Review thresholds are 200 games and eight observed calendar weeks, absolute
  standardized predictor mean shift of 0.5, missing-rate change of 10
  percentage points, log loss deterioration of 0.03 or MAE deterioration of
  one point; these are practical screening rules. Report 28-day error trends,
  favorite margin bias and 20+ point outcome frequency.
- INVESTIGATE, INSUFFICIENT_SAMPLE, REVIEW_FEATURE_DRIFT and
  READY_FOR_PROSPECTIVE_REVIEW all require human review. None activates or
  retrains models. Verify full schedule, tipoff times and a refreshed history
  before enabling a real prediction ledger. Only predictions recorded before
  tipoff count as prospective. Preserve the original 2025–26 holdout and
  keep future deployment and training separate.

## Original Phase 3.8 findings (not a fresh replay)

The recorded replay covered 457 completed games from 2026-10-20 through
2026-12-25 (914 native score pairs); audit summaries reported zero mismatches
and zero prospective predictions. The reference is the matched 457-game
elapsed-season prefix from 2025–26.

| Champion | 2026–27 | Matched 2025–26 |
| --- | --- | --- |
| Home win log loss | 0.6353 | 0.6233 |
| Margin MAE | 11.3978 | 10.7133 |
| Total MAE | 14.7639 | 15.5065 |

Total interval coverage was 80.7% / 95.2%; the champion beat the challenger
(gain -0.1149, CI [-0.251, -0.004]). Margin fade had positive challenger gain
+0.0503, CI [+0.009, +0.092]; no recipe was changed. Win accuracy was 65.2%.

Notebook 39 recorded INVESTIGATE and deployment_approved = False. Four
screening violations: win log loss 0.6353, ECE 0.0663, margin MAE 11.3978,
margin 80% coverage 75.1%. None breached the matched-prefix deterioration
limits. Eight predictors were flagged; league points shifted -4.04 and
champion total -5.59, while total MAE improved by approximately 0.74.
Do not treat these diagnostics as a prospective performance claim.

Sources: [37](../../notebooks/monitoring/37_current_season_replay.ipynb),
[38](../../notebooks/monitoring/38_current_season_evaluation.ipynb),
[39](../../notebooks/monitoring/39_current_season_drift.ipynb).

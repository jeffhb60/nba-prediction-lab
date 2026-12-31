# Phase 5H — Daily prediction results and GUI refinement

Prediction history now summarizes each game date rather than only listing
individual forecast records. The recorded forecast view separates model versions
and timing cohorts. Historical evaluation reads compact, checksum-verified
season archives without loading models or exposing the full predictor matrix.
Select an archived season and champion or challenger, and expand a date for
individual predictions and actual scores. Development backtests, independent
holdout, and retrospective replay remain clearly separated from recorded
prospective forecasts. An earlier training-only season has no scored predictions.

## Definitions

- Correct / incorrect: classify a home win at probability >= 0.5; denominator
  contains only games with a valid estimate and final outcome. Display counts
  and percentages separately. A pending or excluded forecast is never wrong.
- Home margin of victory (MOV): home score minus away score, including negative
  margins for away wins.
- Average predicted and actual MOV use exactly the same paired games.
- MOV MAE: average absolute difference between predicted and observed home MOV.
- MOV bias: average signed predicted minus actual home MOV. Positive means
  the model overestimates the home margin.
- Classification and regression sample counts may differ; zero sample metrics
  are unavailable rather than zero. Period summary uses game-weighted metrics
  for a single model/evidence group, never pooled timing cohorts.

The interface uses neutral dark/light surfaces, restrained color, a compact
matchup scoreboard, and native HTML/CSS efficiency graphics with shared scales
and a centered zero for signed net ratings. The charts no longer require the
Plotly bundle on the matchup page. Other analytics retain their existing plots.
Actual finals and missing forecasts are displayed independently.

## Acceptance

Run the GUI backend, frontend and browser test suites. Open Prediction history,
select Historical evaluation, and check 2024–25 or 2025–26 for scored daily
results. Expand a date and compare classification and absolute MOV error against
individual game scores. Return to Recorded forecasts and verify that unscored
or excluded games are not counted as incorrect. Review light/dark themes and
mobile layout, then rebuild the existing GUI Docker image. Existing projections
and account volumes need no re-export or migration for this change.

## Predictions-page daily summary

Predictions also displays a compact whole-slate results strip sourced from the
existing recorded history API. A specific date shows only that date's metrics;
a multi-date forecast filter shows the most recent scored date (or the latest
recorded date when no outcomes are scored). Champion is the default model when
available, with a model selector for additional versions. Actual-tipoff and
schedule-only cohorts are shown separately. A future or unscored day displays
an unavailable state rather than a zero accuracy. Team/status filters apply to
the forecast table, not the whole-slate summary. No research replay or advance
preview is scored by this strip.

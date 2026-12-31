# Phase 5J — season performance (GUI branch)

This branch consumes the private Phase 5J replay receipt generated on the Phase 4
branch. It does not run or load a model in the GUI process. Use the research
Python interpreter and `python gui/export_research.py --season-replay-only`
to generate the verified current-season projection without rebuilding the
historical development and independent holdout projections. The earlier
Notebook 37 replay remains supported by the general exporter and is labeled
as not independently certified for coverage. A Phase 5J export refuses a
missing or invalid Phase 5J receipt rather than silently using it.

Model Performance defaults to the current-season retrospective primary-model
view in live mode. It shows eligible/replayed counts, as-of cutoff, model identity,
winner accuracy/right/wrong, home margin MAE and bias, total points MAE,
cumulative and 7-/28-calendar-day game-weighted accuracy, and daily results
with individual game details. Team and date filters apply to the displayed
metrics and series. Rolling windows use only selected games in the window;
no extrapolation or manufactured data. Select recorded picks or 2025–26
independent test evidence separately. Recorded timing cohorts are never pooled.

Predictions summarizes the matching fixture IDs after all active date, team and
status filters. It never silently replaces a selected range with a different day.
Recorded forecasts and retrospective primary-model replay appear separately.
Model Diagnostics retains the technical metrics, calibration and drift data;
classification, margin and total metrics are grouped, and expandable research
run cards display aligned metrics and per-fold tables.

Offline verification: GUI backend unit tests (research export tests require
the root research interpreter), frontend unit tests, production build and
Playwright tests. The Docker GUI continues to read verified, private projections
through the existing publisher; no private data goes into the image or Git.

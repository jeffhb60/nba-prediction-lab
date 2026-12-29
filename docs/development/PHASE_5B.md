# Phase 5B — Offline analytics and registry rehearsal

## Scope

This phase extends the Phase 5A GUI independently of the paused Phase 4
operational engine. It does not modify the root modeling environment, existing
model artifacts, research evidence, operational ledger, Hub or Platform.
The Phase 5A startup and authentication requirements still apply.

## Synthetic archive

Normal demo mode generates eight fictional fixtures per day for 56 completed
Eastern calendar dates, plus the original current and following date fixtures.
All 30 team identities are available. Each game has paired illustrative model
versions, `demo-model-0.1` and `demo-model-0.2`. Overlapping dates use the exact
existing Phase 5A fixture results and original forecasts. Additional synthetic
scores and forecasts are deterministic for a date/seed and do not use actual NBA
data. The archive has 448 completed fictional games (896 game-model records),
plus current/future fixtures. There is no model training or inference.

The history page includes current-date pending/postponed records, previous
7/28/56 calendar days, model, team and timing filters, pagination, forecast
timestamps, score and prediction comparisons. Tomorrow's games remain on the
Phase 5A predictions page rather than in history.

## Metrics

Only final, non-tied games with complete scores and forecasts created strictly
before the scheduled start minus 15 minutes are eligible. For known actual
tipoffs, the forecast must also precede the actual start. Actual-time verified
**demo** evidence and schedule-only demo evidence are strictly separate;
pending, cancelled, postponed or invalid records are not scored. No actual
start is inferred. The generated versions have paired records on each fixture.

Performance windows end on yesterday's Eastern calendar date:

- Winner accuracy (home is the tie-break for predicted 50%).
- Brier score, natural-log loss (probabilities clipped only for log loss).
- ROC-AUC (ties receive half credit; undefined for single-class samples).
- Ten-bin expected calibration error; reliability plot with bin counts.
- Margin (home minus away) / total (home plus away) MAE, RMSE, signed bias
  (forecast minus outcome), inclusive simulated 80% interval coverage.
- Rolling seven-day Brier and cohort counts. Early rolling windows may have
  partial coverage at the edge of the archive.
- Recent 7 days against preceding 21: Brier, margin MAE and mean predicted
  probability differences. These are descriptive performance/output drift
  indicators, not feature-distribution tests or deployment thresholds.

Empty metrics remain null, not zero. No demo metric is evidence of real-model
accuracy, calibration, drift or deployability.

## Registry rehearsal

Authenticated viewers can read the two illustrative model entries. The role
labels are preview roles, not production selection decisions. Admin accounts
can review and confirm promotion, rollback or a retraining-plan rehearsal.
Server-side authorization, origin checks, a revision precondition and a
bounded, in-memory event history apply. The event records use actual UTC
action timestamps but do not create prospective predictions. Promotion and
rollback modify only preview roles; retraining is a plan record, not a job.
Restarting resets all rehearsal state. Existing forecast rows, model artifacts
and the operational ledger are never modified.

## Provider boundary

The GUI-only DataProvider adds `analytics_history()` and `analytics_models()`.
Three authenticated read routes expose `analytics-v1` contracts:
`/api/v1/history?days=28`, `/api/v1/performance?days=28&timing=actual_verified`,
and `/api/v1/registry`. Only the local admin can POST the demo action to
`/api/v1/registry/actions`. Unavailable, stale, missing-model and empty
scenarios withhold analytics and rehearsal. Explicit live mode yields an
unavailable response, not demo fallback. Real adapters and durable operations
remain for Phase 5C/Phase 4 acceptance.

## Local validation

From the repository root, with the Phase 5A GUI environment and Node installed:

```powershell
uv run --project gui --locked python -m unittest discover -s gui/tests -v
Push-Location .\gui\frontend
npm.cmd test
npm.cmd run build
npm.cmd run test:e2e
Pop-Location
.\gui\start.ps1 -Viewer
```

The E2E tests use fixed disposable test-only credentials and local fixture
servers. Sign in with your own temporary admin/viewer passwords when using
the actual launcher. No new dependencies; keep your existing GUI test-client
dependency correction (`httpx2`). No provider data or private model access
is required. See [GUI quick start](../../gui/README.md).

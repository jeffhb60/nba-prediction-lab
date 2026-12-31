# Phase 7B — Controlled manual retraining

## Scope and authorization

The verified Phase 3.7 local candidate stays configured. This is a manual,
offline candidate-building workflow, not a deployment or scheduled job. Do not
run it concurrently with a manual environment update or checkout change.
The v0.5.0 unattended Windows Task Scheduler acceptance gate remains pending
until a real unattended execution has been observed and verified.

From the repository root, using the existing locked research interpreter:

```powershell
.\.venv\Scripts\python.exe lifecycle.py inventory
.\.venv\Scripts\python.exe lifecycle.py train --plan
```

The plan reads the latest successful archived operations snapshot, validates its
source checksums and schedule, matches the selected model's manifest/bytes and
records its original source receipts, feature schema, current-season split,
source-code hashes, lockfile, package versions and CPU/time policy. No model
is deserialized or fitted by the plan; it does not contact Hub or publish.
The archive may be older than today; its cutoff is explicitly recorded. Refresh
and verify normal operations first if a newer source snapshot is desired.

To authorize real training **only after reviewing the plan**:

```powershell
# Substitute the exact 64-character plan_id printed above.
.\.venv\Scripts\python.exe lifecycle.py train --execute --confirm-plan "PLAN_ID"
```

Do not run that command merely to validate this patch. Default worker time
budget is 60 minutes; set `--timeout-minutes 1..120` on both commands to change
it (the value is part of the plan identity). A changed plan must be reviewed
again. Identical successful plans verify and reuse their existing candidate
without fitting again. Only one training writer is allowed; the worker is
separate, single-threaded for numerical libraries and supported estimator
parallelism, and terminated on timeout. This does not enforce an OS-level
RAM quota. Run locally with sufficient free RAM/disk; avoid parallel heavy
jobs. No new dependencies or hyperparameter search.

## Dataset and chronology

- Existing Phase 3 preflight/refit preparation validates development data,
  original completed 2025–26 snapshot and reviewed training recipes. The
  already-used 2025–26 refit inputs remain training history, not fresh test data.
- Current-season data is read only from a successful archived Phase 4 snapshot.
  Independent schedule/log coverage, box scores, prior-date features and
  player-log checks are reused from Phase 5J. Only completed games strictly
  before the archived cutoff are eligible.
- Reserve the final 28 calendar days (ending at the latest eligible game).
  Train only on preceding whole dates. Require 100 games and 14 distinct game
  dates in **each** current-season partition. No random split, mixing a slate,
  label-derived features, or training after the validation boundary.
- Clone and fit the existing frozen component pipelines using the original
  feature recipes, lookback season counts and half-life weighting (the partial
  current season counts as the newest season). Preserve the existing raw,
  deterministic champion/challenger combination rules. No new selection,
  tuning, calibration or fit on validation outcomes.
- Validation forecasts both the retrained candidate and frozen parent on the
  same games. Both begin with the same history at the training cutoff. Quote
  every game in a date before ingesting its results for the next date. Report
  accuracy, Brier score, log loss, AUC, margin/total MAE, RMSE and bias.
  The candidate's fitted weights and saved history stop at the training
  boundary; they are not refit or advanced through validation. The interval
  radii remain inherited development estimates, not newly certified intervals.

This is retrospective chronological validation, not prospective publication
evidence, and cannot establish deployment approval. Reusing the same validation
period for repeated candidate comparisons can bias model selection; a fresh
independent evaluation is a Phase 7C concern.

## Immutable registration and recovery

The isolated private store is `artifacts/production/retraining-v1/` (already
covered by the repository's artifact ignore rule). Each `retrain-<plan_id>`
directory is the immutable registration: model, manifest, monitoring metrics,
paired validation predictions and a checksum receipt. The manifest includes the
full plan and component lineage. A successful worker round-trips the serialized
model and checks validation predictions against its in-memory output before the
supervisor checks all checksums and rechecks the plan, then publishes by
same-filesystem directory rename. Existing candidates are never overwritten.
This is reproducible provenance and prediction equivalence within the recorded
environment, not a promise of identical serialized bytes across machines.

The existing production registry, refit/readiness reports, model files,
operational ledger, forecast receipts, research evidence and daily/GUI
automation are not modified. The local inventory exposes a separate
`retraining_candidates` array; it does not deserialize those models. There is
no promotion, rollback or automatic retraining in Phase 7B.

Failures or timeouts never publish a partial candidate. A normal failure
removes staging data and releases the lock. An abruptly killed supervisor may
leave a `training.lock` with its PID and a private `.training-*` directory:
check Task Manager/processes for the supervisor **and** any worker, preserve
the staging directory for diagnosis if necessary, and only remove the lock
after establishing both are stopped. Do not delete or repair a checksum-failed
candidate in place. The receipt is a local integrity check, not a signature.

## Offline acceptance

```powershell
.\.venv\Scripts\python.exe runner.py tests run --group production
.\.venv\Scripts\python.exe runner.py tests run --group operational
.\.venv\Scripts\python.exe runner.py tests run --group monitoring
.\.venv\Scripts\python.exe docs/development/check_docs.py
git diff --check
```

Tests use temporary private stores, synthetic fixtures and a tiny sklearn
clone-fit, not real NBA training. Verify the local original candidate separately
with `runner.py models verify --production-only`. No scheduler registration
or unattended acceptance completion is required or implied by these tests.

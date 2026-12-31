# Phase 7C — Paired comparison and manual local activation

Phase 7C does not approve public deployment, retrain automatically, or modify
the original Phase 3 candidate, registry, holdout, reports, or existing quotes.
The v0.5.0 unattended Windows scheduled execution acceptance gate remains
pending; this change does not register tasks, run the scheduler or release.

## Workflow

Use the original verified research interpreter from the checkout:

```powershell
.\.venv\Scripts\python.exe runner.py models verify --production-only
.\.venv\Scripts\python.exe lifecycle.py inventory
.\.venv\Scripts\python.exe lifecycle.py history
.\.venv\Scripts\python.exe lifecycle.py train --plan
```

A new Phase 7B plan ID is expected after this code change. Only after reviewing
the new plan may the operator authorize a real training run with its exact
plan ID. Staged versions created against older inference source bytes must be
rebuilt through a new authorized plan; do not rewrite old receipts.

```powershell
# Examples only, not required for offline patch acceptance.
$version = 'retrain-REPLACE_WITH_ACTUAL_VERSION'
.\.venv\Scripts\python.exe lifecycle.py compare $version
# Run manually while the parent remains active, before today's games.
# Contacts the configured existing Hub, no training and no deployment.
.\.venv\Scripts\python.exe lifecycle.py shadow $version --execute
```

Shadow inference reuses the audited operational feature construction, source
archives, timing, model checksum and fixture safeguards. It has its own private
SQLite ledger under `data/operational-v1/lifecycle-v1/shadow/<version>/`.
Run on the same day as a normal parent cycle, before tipoff; do not run
concurrently with the daily job. The main operational ledger reconciles finals.
Shadow records never appear as active dashboard forecasts and are not
backfilled. Actual-start evidence may be unavailable for many games, so
eligibility can remain blocked indefinitely. Do not substitute scheduled time.

Comparison recomputes paired retrospective metrics from the immutable Phase 7B
validation file. Prospective results use matching game IDs, unchanged fixture
and actual tipoff evidence, same prior-date predictors, verified parent outcomes,
archived snapshot checksums and dates after the candidate validation period.
Report schedule-only matches separately for descriptive purposes. The reports
include accuracy, log loss, Brier, reliability bins/ECE, MAE, RMSE, bias and
80/95 percent interval coverage/width, separately per role and source cohort.
No pooling. Each prospective cohort includes a fingerprint of the selected
quote and outcome IDs. No metrics are computed from forecasts lacking paired
completed outcomes.

## Gates

Default minimums: 100 paired retrospective games and 200 paired **actual-time
verified** prospective games. For champion outputs in both cohorts, allow no
more than 0.03 log-loss increase, 0.02 Brier increase, and 1 point MAE increase
for margin and total compared with the frozen parent. Require at least one
strict improvement on those prospective measures. These are conservative
engineering guardrails, not a statistical certification or automatic decision.
Other metrics and challenger results are descriptive. Operators may tighten
thresholds via a private JSON policy; they cannot reduce minimum samples or
increase regression ceilings:

```json
{"min_actual_verified": 300, "max_mae_increase": 0.5}
```

Use the same `--policy path.json` for comparison, promotion plan and execution.
Actual-start evidence is mandatory even when schedule-only performance is good.
Review calibration, interval coverage, sample drift and model limits manually.
No automatic promotion exists.

## Promotion and rollback

This phase supports a directly derived candidate replacing the original frozen
parent for **local private forecasting only**. Further promotions require the
original parent to be active again; chained retraining and promotion against a
different active model are intentionally not implemented. Historical season
replay continues using the original frozen model because a model trained on
current-season outcomes cannot backtest dates before its training cutoff.

```powershell
# Only when eligible and manually approved:
.\.venv\Scripts\python.exe lifecycle.py promote $version --plan
.\.venv\Scripts\python.exe lifecycle.py promote $version --execute --confirm-plan "EXACT_PLAN_ID"

# Restore original local model (no training), even if promoted model is damaged:
.\.venv\Scripts\python.exe lifecycle.py rollback --plan
.\.venv\Scripts\python.exe lifecycle.py rollback --execute --confirm-plan "EXACT_PLAN_ID"
```

Execution recomputes the plan and eligibility, checks target artifact integrity,
runtime and critical code lineage, then atomically adds one immutable
hash-chained event. The latest event is the selector; no second mutable pointer
or rewrite of receipts. A failed plan or publication leaves selection unchanged.
The audit chain is local integrity evidence, not a signature or tamper-proof
external log. Retain private backups; deleting the tail of the journal cannot
be detected by the chain alone. Never remove or edit history to change selection.

Manual activation takes the daily scheduler's job lock and a shared lifecycle
lock. Normal operational cycles and shadow runs serialize through the latter.
An abruptly killed process may leave an activation.lock containing its PID:
verify the owner is no longer running before manual lock removal. A damaged
active artifact makes cycles fail closed; rollback validates the original
without needing to load the damaged model. No automatic fallback.

A promoted model carries its trained-through state. On each operational
cycle the independently audited history must reproduce the saved prefix
exactly; only subsequent completed dates advance the state. A changed prior
result blocks inference rather than silently double-counting or rewriting
history. After activation or rollback run a fresh ordinary operational cycle
before publishing the GUI; recovery of an older cycle is refused by the live
exporter when its model version differs. Dashboard/model history from previously
issued predictions remains immutable. Research replay retains the original model.

## Research environment

Root uv project management is disabled (`[tool.uv] managed=false`) so a plain
uv sync cannot reinstall or remove the frozen research dependencies. The prior
uv.lock is a historical lightweight receipt, not a modeling lock. Fresh
environments use `uv venv --python 3.12` and the explicit pinned requirements,
not uv sync; CI likewise creates a venv and uses uv pip. Verify the original
candidate against its manifest after any intentional environment change.
The GUI project / its own uv lock are unchanged. The new clone path leaves
LogisticRegression.n_jobs unset (deprecated/ignored in sklearn 1.8) while
keeping other estimator and native thread controls at one. No historical
production inference source file or receipt is changed.

## Acceptance

Run the production, operational and monitoring groups, documentation checks and
original production model verification. All new tests use synthetic data. No
real training, shadow cycle, activation, scheduler operation or provider call
is required to validate this patch. A real candidate with sufficient actually
verified paired evidence is a later local acceptance step.

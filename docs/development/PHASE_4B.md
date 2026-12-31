# Phase 4B — operational forecasting

**Implementation status:** local, offline-tested infrastructure. The Hub now
publishes a season schedule; live acceptance on the running Hub is pending.
No model is activated, promoted, retrained, or approved for public deployment.

## Upstream review and release boundary

The original Phase 4A branch was reviewed at
[98a4119](https://github.com/jeffhb60/nba-prediction-lab/commit/98a41199002a436c59aac819e7d05d7320e69f4f7fa937e77c8fa5fc58324f5a).
Hub v1.1+ implements `regular-schedule` alongside the existing completed
regular-team-games, regular-player-games and team-features datasets. The
operator's Hub v1.2.1 refresh reported 1,230 schedule rows and 481 missing actual
start times for 2026–27, with completed history through 2026-12-28. These are
reported local observations, not live checks performed by this patch.
Canonical historical games remain frozen. The Lab uses only the authenticated
HTTPS Hub reader with existing certificate configuration; it does not acquire
provider data, administer the Hub or query the database directly.

Phase 4A's descriptive studies retained the Phase 3 reference. Keep all
existing artifacts, notebooks 00–42, verified model receipts, 2025–26 frozen
holdout and 2026–27 retrospective replay untouched. The private candidate's
margin remains conditional; the local opt-in does not change its decision.

### Schedule contract (Hub v1.1+)

Require a regular-season season-scoped `regular-schedule` registry dataset
with the exact projected field names/types in
[contract.py](../../src/nba_prediction_lab/operational/contract.py).
It must have a stable one-row-per-canonical-game ID, preserve leading zeros
and return a coherent export through the existing reader endpoint:

`/v1/datasets/regular-schedule/export?format=parquet&season=2026-27`

| Fields | Contract |
| --- | --- |
| contract_version, season, game_type | operational-schedule-v1, 2026-27, regular_season |
| game_id, home_team_id, away_team_id | Canonical NBA IDs, stable across postponements; designated home/away |
| game_date, scheduled_start_utc | Official Eastern calendar date, actual scheduled start in explicit UTC; no inferred time |
| actual_start_utc | Independently observed actual tipoff when available; nullable for in_progress/final, null for unstarted games |
| status | scheduled, in_progress, final, postponed, cancelled |
| neutral_site | Explicit verified boolean |
| home_score, away_score | Positive integer unequal completed scores; null until final |
| snapshot_at_utc | Common source observation time for this complete schedule snapshot, not export/request time |
| scope_complete | Boolean certification that the independently acquired season inventory is complete for known fixtures, including earlier dates and schedule changes; unknown future fixture IDs are not fabricated |

The upstream must retain postponements/cancellations as records; reschedules
preserve game ID. An unsupported state or invalid actual timestamp blocks ingestion. Null actual
starts do not block otherwise valid history or forecasts. Started/final status
before scheduled time without actual evidence is contradictory and blocks. Document source provenance, exact schedule clocks,
coverage including NBA Cup schedule revisions, final status, neutral site
identity, time zones and synchronization latency. A fresh flag alone is not
proof of correctness: acceptance must independently inspect upstream fixtures
and timestamps. If the Hub increments its registry version, adapt the existing
client deliberately rather than relaxing validation. The first-season contract
is intentionally limited to regular season 2026–27, matching the frozen Phase 3
candidate. A later offseason version must explicitly add new season support.

## Runtime and data safety

The separate checkout CLI `operations.py` is for recurring operations; the
research runner is unchanged except for the new test group. The operational
modules are separated by contract, source I/O, feature assembly, ledger,
reports and orchestration.

1. Verify registry and exact schedule contract before loading the candidate.
   Pull fresh native history using the existing authenticated API. Capture
   exact Parquet bytes as content-addressed private objects.
2. Use strictly earlier Eastern NBA calendar dates. Isolate those rows
   before comparing coverage, reject missing/duplicate/conflicting prior
   IDs and audit the history with Phase 3's independent replay. Require
   a complete independent prior-date schedule of finals (or explicit
   postponed/cancelled rows) and exact team/date/score/venue reconciliation.
   No target-day or later actual outcomes, actual participation or retrospective
   prediction records enter model features. Rebuild Elo/cold state only from
   earlier-date outcomes using a copy of the original frozen state.
3. Forecast only today's scheduled, non-neutral fixtures, strictly more than 15
   minutes until scheduled tipoff. The scheduled start is a conservative proxy,
   not an observation of actual start. Never infer an actual time or forecast tomorrow
   with incomplete intervening history. Source snapshot age at write is at
   most 24 hours. Refresh the schedule after inference, ensure prior
   inventory is unchanged and skip changed targets. Recheck current date,
   timestamp, approved local candidate hashes and tipoff inside the transaction.
   Opening-day empty history and unknown/special venue cases fail closed;
   no synthetic fallback. Model outputs use the original champion/challenger
   recipes and frozen 80/95% radii; intervals are not coverage guarantees.
4. Only an explicit `--allow-local-candidate` can create quotes. Store
   model and manifest hashes, ordered feature schema plus digest, actual UTC
   creation time, exclusive prior-date boundary in UTC, snapshot identity,
   exact fixture, scheduled cutoff and timing policy, and full input vector (missing is JSON null), role estimates
   and intervals. The exclusive boundary is midnight Eastern, not a claim
   that data was published then. The source receipt separately records
   capture start/finish and observed schedule time.
5. First valid quote wins per game/model version/scheduled start. Repeated
   cycles are idempotent. A rescheduled tipoff permits a new quote only
   when it is still truly eligible. Old quotes remain forever. Update,
   delete and replace are blocked by database triggers on the application's
   connections. Result status/score observations are independent append-only
   revisions, with monotonically increasing source timestamps per game.
   A correction never changes predictions. No metrics until the latest final
   is independently matched to native prior-date logs. A final must match original scheduled time/date/participants/venue and
   quote creation must precede scheduled start minus 15 minutes. If actual
   tipoff is known, creation must also precede it. Otherwise the result is
   schedule-only evidence, not confirmed pregame. If a postponed fixture reschedules without
   another valid quote, the old one is not scored.
6. Each cycle automatically computes and persists a report in the ledger.
   Separate actual-verified (`models`) and schedule-only (`schedule_only_models`)
   metric groups, never pooled. `scored` is the total across those mutually
   exclusive groups; `scored_actual_verified` and `scored_schedule_only` expose
   their sizes. Later actual evidence can reclassify or exclude a quote from
   the current report, without changing its prediction or saved prior reports.
   The 15-minute criterion also applies to existing quotes when reporting
   under the new policy. Per model version: lifetime, per season, rolling 7/28 calendar days;
   both roles, log loss/Brier/accuracy/ROC-AUC/reliability bins/ECE,
   margin/total MAE/RMSE/bias, interval coverage/width; sample size and
   pending, cancelled, postponed, missing, unverified, excluded counts.
   Empty metrics are empty, not zeros. Never combine retrospective estimates
   with these counts. Evaluation is descriptive and small samples are flagged.
   Report a blocked cycle explicitly; prior reconciled performance remains
   visible but is not represented as refreshed.

The private workspace is `data/operational-v1/` (gitignored). It contains
`ledger.sqlite3` and immutable `objects/<sha256>.parquet`. The ledger contains
snapshot receipts, predictions, outcome revisions and cycle performance reports.
The generic research artifact cleanup intentionally does not enumerate this
directory. Stop any process before backing up the entire directory, and
verify the copy before moving it. Do not delete/rebuild it to fix a test.
SQLite append-only triggers and checksums prevent accidental application-level
edits, not an administrator rewriting a database and all hashes. Use private
filesystem permissions, backups, a synchronized machine clock and a single
scheduled process. No public service, GUI, automatic training, model drift
policy or promotion is introduced here.

## Local PowerShell validation

From the verified branch root, using the existing modeling environment.
Do not run a generic `uv sync` over the preserved model environment; use
`--no-sync` or the repository virtualenv interpreter. NumPy 2.3.5 is pinned
in `requirements-modeling.txt`; verify all recorded package versions and
model receipts before operational acceptance.

```powershell
git status --short
uv run --no-sync python runner.py tests run --group operational
uv run --no-sync python runner.py tests run --group monitoring
uv run --no-sync python docs/development/check_docs.py
uv run --no-sync python runner.py models verify
uv run --no-sync python runner.py models verify --phase4a
uv run --no-sync python operations.py --help
uv run --no-sync python operations.py check
```

With an absent, stale or incompatible Hub schedule, check **must** report
BLOCKED and return 1. A successful check reports missing actual-time coverage,
snapshot time and the 15-minute lead. The schedule must be at most 24
hours old at the write and cannot be future-dated. Keep the daily Hub refresh/sync
and the post-inference schedule recheck. The 15-minute pregame cutoff is unchanged.
A daily freshness window does not turn an earlier-date feature state into today's data.
Do not increase provider request frequency merely to satisfy this requirement.
The audit below independently checks completed history without a schedule or
new prospective records.
It does not claim schedule completeness.

```powershell
uv run --no-sync python operations.py audit-history
uv run --no-sync python operations.py cycle
uv run --no-sync python operations.py status
uv run --no-sync python operations.py evaluate
uv run --no-sync python operations.py verify
```

A reconciliation-only cycle never creates prospective predictions. The local history audit can fail safely if the native
exports are incomplete or out of sync. Never overwrite Phase 3/4A evidence.

## After upstream acceptance only

Once the running Hub schedule is fresh and verified, test both the reconciliation-only and opt-in
candidate cycles. Compare a genuine future slate to the upstream schedule,
confirm the stored creation times and cutoff, rerun before tipoff to show
no duplicate quotes, then wait for completed games and refresh/synchronize the Hub again before
running reconciliation. Schedule-only scores remain separate from actual-time
verified scores.

```powershell
uv run --no-sync python operations.py check
uv run --no-sync python operations.py upcoming
uv run --no-sync python operations.py cycle
uv run --no-sync python operations.py cycle --allow-local-candidate
uv run --no-sync python operations.py cycle --allow-local-candidate
uv run --no-sync python operations.py reconcile
uv run --no-sync python operations.py evaluate
uv run --no-sync python operations.py verify
```

The unattended loop defaults to hourly cycles; it continues after blocked
attempts and reports their reason. It never starts a training job. Run one
process only and stop it with Ctrl+C.

```powershell
uv run --no-sync python operations.py serve --interval-minutes 60 --allow-local-candidate
```

Alternatively use Windows Task Scheduler to run the one-shot cycle hourly
under your local reader account. Do not embed credentials on the command line.
Example (register only after live acceptance; do not run concurrently with serve):

```powershell
$root = (Get-Location).Path
$uv = (Get-Command uv).Source
$action = New-ScheduledTaskAction -Execute $uv `
    -Argument 'run --no-sync python operations.py cycle --allow-local-candidate' `
    -WorkingDirectory $root
$trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) `
    -RepetitionInterval (New-TimeSpan -Hours 1) -RepetitionDuration (New-TimeSpan -Days 365)
$settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew `
    -ExecutionTimeLimit (New-TimeSpan -Minutes 50)
Register-ScheduledTask -TaskName 'NBA-Lab-Operational' -Action $action -Trigger $trigger -Settings $settings
```

This schedules forecasting, reconciliation and evaluation only; the Hub
must have its own independently refreshed schedule and game data. Hourly
Lab execution without a matching fresh published snapshot fails closed.
Inspect last-cycle status and scheduled-task result; a blocked cycle has
non-zero exit status. This patch does not install a task or approve deployment.
Real-data acceptance and a separate decision are required before Phase 4B
can be declared fully complete. Model management, drift dashboard and manual
retraining remain Phase 5.

### Phase 5F companion: advance previews

A successful local candidate cycle now also writes frozen-as-if-today estimates
for future scheduled non-neutral fixtures in the next 14 calendar days to the verified snapshot receipt.
Only observed earlier-date history and the current rating/model state are used;
no future game outcomes are simulated. The actual fixture date is retained for
display, but feature calculation uses today's Eastern date. These estimates are
not ledger predictions and are never included in reconciliation or scoring.
They use the existing model's intervals as reference intervals, not calibrated
multi-day uncertainty. Re-run a fresh cycle each day to regenerate them.

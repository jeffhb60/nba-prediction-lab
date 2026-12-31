# Phase 5E — live local candidate integration

## Design

The existing Phase 4 acquisition/forecast/reconciliation workflow remains the
only producer of forecasts. Phase 5E adds a local read-only export bridge,
not a second inference engine or database. The GUI process has no Hub API
key, research-model deserialization, direct source acquisition, or ledger
write access. The current GUI and Phase 4 branches can remain independent:
the exporter consumes the version 1 operational storage contract on disk.

- Source: `data/operational-v1/ledger.sqlite3` and checksum-addressed Parquet
  source objects. Reads use SQLite URI mode=ro and a single read transaction;
  verify prediction, outcome and snapshot digests and linked archive hashes.
- Export: `gui/export_live.py` executed with the existing research interpreter.
  The export refuses a missing, blocked, stale (>15 min), or future-dated
  latest cycle. The schedule is checked against the recorded schedule digest.
- Output: `$HOME/.nba-prediction-lab/gui-live/snapshot.json`, outside Git.
  Atomic replace, private POSIX directory/file, current-account Windows
  directory permissions. The envelope checksum detects corruption, not
  malicious changes by the same trusted user. Keep the file private.
- GUI: isolated provider reads and validates the JSON envelope. Stale
  schedules remain visible with forecasts and analytics withheld; missing or
  invalid projections show unavailable, never demo data. The page polls the
  projection every 30 seconds; no provider calls, automatic retries or model
  issuance. Failed exports leave the previous file unchanged, which expires
  at the original schedule timestamp.
- Current champion estimates drive the fixture table; historical champion
  and challenger estimates are separate model series including the candidate
  version. No pooling across model version or timing evidence.
- Matchup analysis: current cycle's prior-date season record, shared estimated
  possession ratings, estimated possessions/game, last five results, and
  players' last five appearances with that team (up to eight by mean minutes).
  Not an injury report, current roster or projected lineup. Historical and
  future-date team form is not fabricated. Team names use the canonical
  NBA numeric ID mapping; unknown IDs fail closed.
- Final scores on the fixture table are schedule observations. Metrics
  require a matching latest audited final revision, compatible fixture and
  quote before scheduled cutoff (and actual start when known). Only the
  newest eligible quote per game/model is projected; missing, superseded,
  or changed-participant/tipoff records remain in the source ledger, not
  in the projected scored comparison. The score windows are completed
  calendar days; the schedule-only cohort is not proof of pregame timing.
- Registry: observed candidate inventory only, no deployment status asserted
  beyond local candidate. Promotion, rollback, or training remain disabled.
- No new GUI dependencies or changes to research lockfile/environment.

## Local verification

1. On Phase 4 branch, run a fresh Hub refresh/publish when needed, then
   `operations.py cycle --allow-local-candidate` and `operations.py verify`
   using the original research interpreter. Do not alter the ledger.
2. On Phase 5 branch, export using the same research interpreter without
   syncing dependencies, then launch with `gui/start.ps1 -Provider live`.
   The private data directory is ignored and survives switching branches.
3. Verify the schedule, matching model version and exact forecasts, date
   filter, matchup forms, history, both performance cohorts, and no registry
   actions. A zero scored sample is expected until qualifying finals exist.
4. Reconcile after games end, export again, refresh GUI, compare counts
   with Phase 4 evaluation (GUI separates both model roles and completed-day
   windows; Phase 4 counts games, not model-role records).
5. Test missing/stale projection and explicit synthetic mode. No automatic
   promotion or model training.

The offline suite exercises a disposable operational-shaped ledger, not
real NBA data. Optional `NBA_TEST_REAL_PARQUET=1` runs the same fixture
with PyArrow in a compatible research/test interpreter. Actual live data
acceptance requires the user's existing Hub and local ledger. The existing
Docker configuration is still synthetic by default; live container mounting
and unattended cross-process export orchestration are deferred.

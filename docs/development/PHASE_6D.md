# Phase 6D — Daily monitoring and local recovery

No new services, dependencies or model training. The normal daily acquisition
and immutable forecasting path is unchanged. The existing Hub sync-only task
may remain enabled.

## Monitor and history

From the Prediction Lab root in PowerShell:

```powershell
.\.venv\Scripts\python.exe daily.py --status
.\.venv\Scripts\python.exe daily.py --history 5
```

For a custom scheduled time, add `--at HH:MM` to the status command. This is
a schedule check using the local system clock, not a Windows Task Scheduler
query. Check the actual task state and exit code separately with
`Get-ScheduledTaskInfo -TaskName "NBA Prediction Lab Daily"`.
The default expected time is 09:00 local time with a 60-minute grace period.
A missed task is reported after the grace period. Before the first marked
scheduled run, the monitor cannot certify scheduling. A manual run can
publish current data without satisfying the scheduled execution check.
Status and history are read-only and return zero on successful inspection,
including if the inspected state is unhealthy.

Reports live in `$HOME\.nba-prediction-lab\daily`:
- latest.json shows the latest acquired run, including its current stage.
- runs/ retains individual timestamped runs and stage start/finish records.
- last_publication.json records the last confirmed successful import, even
  if GUI startup then fails.

The journal includes stage names, status, timestamps, exception type,
subprocess exit code where available, and recovery hints. It does not store
raw command output, credentials, environment variables or provider response
bodies. CLI stderr remains visible during interactive execution. Logs are
retained locally without automatic deletion. A run that cannot obtain the
lock or write its initial report can fail before recording history; Task
Scheduler's exit code is important for this case. A RUNNING journal with no
active lock is interrupted. Publication status independently checks the
last acquired publication receipt against yesterday's Eastern date and
a 26-hour age limit. An old or missing receipt cannot certify the GUI
contents. The monitor does not probe the Hub or Docker.

Update the existing scheduled action when idle to mark scheduled runs:

```powershell
.\register-daily.ps1 -AllowLocalCandidate -Replace -WhatIf
.\register-daily.ps1 -AllowLocalCandidate -Replace
```

Include -At if you chose a time other than 09:00. Existing Phase 6C runs are
not retroactively labeled as scheduled. The first actual scheduled
execution remains an acceptance check.

Each Hub child PowerShell invocation explicitly selects `RemoteSigned` for
that process, matching the Hub managed task. This avoids dependence on an
interactive PowerShell session's policy without changing CurrentUser or
LocalMachine policy. Group Policy still takes precedence. If policy blocks
the trusted local Hub script, stop and inspect the applicable policy rather
than bypassing it. Confirm real scheduled execution separately from a manual
run.

## Publication recovery

After correcting the failure, a manual recovery can read the verified
current-day local ledger, replay cached slates, export and publish again
without contacting NBA Data Hub or issuing new prospective predictions:

```powershell
.\.venv\Scripts\python.exe daily.py --recover --publish current --start-gui
.\.venv\Scripts\python.exe daily.py --recover --publish current --start-gui --execute --allow-local-candidate
```

Use full instead of current only when the full research export needs repair.
Recovery will refuse an absent, blocked or previous-day latest cycle.
Existing exporter freshness checks still apply (the live schedule snapshot
must be no more than 24 hours old and cannot be future-dated). The 15-minute
pregame cutoff stays unchanged. A later recovery may require a fresh
normal daily run after checking provider and Hub health. Never clear a
provider denial or loop retries. For a GUI-only failure after successful
publication, starting the existing GUI container manually also preserves
the prior projection; it does not establish freshness. No automatic
provider retry or retraining is added.

Both recovery and normal runs use the same daily lock. Do not run manual
operations cycles or manual exports concurrently with the daily workflow.

## Publisher protection

The Compose publisher uses the versioned Python script as a read-only bind
mount, using the existing local GUI image and its installed code. No rebuild
is needed for this change. The GUI remains loopback-only; publisher network
access remains disabled. The publisher validates every staged document and
backs up existing destination files before replacing any files. A failure
during replacement restores the old documents and removes newly added files.
If the process is killed during the replacement sequence, the transaction
directory remains and the next publisher invocation restores backups before
importing again. Do not delete the transaction directory. Inspect the publisher
failure if rollback itself fails.

Individual files are still atomically replaced, but publication across
multiple documents is not a single atomic operation: readers may briefly
observe a mixed batch during a commit or rollback, or until recovery after
an abrupt termination. A power loss or damaged volume is outside this
rollback guarantee. Last publication receipts record successful imports;
they are not a backup of the full ledger or database.

## Offline checks

Run the operational and monitoring test groups and the documentation checker.
The operational tests simulate interrupted runs, schedule misses, stale
publication, local-only recovery and publisher rollback. The Windows
scheduler and real Docker bind mount require local acceptance.

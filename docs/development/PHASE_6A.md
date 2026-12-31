# Daily local forecasting

Use a stable checkout of nba-prediction-lab alongside nba-data-hub with both
environments already installed. Keep Docker Desktop running and ensure uv is
on the user PATH. The current Windows account needs the existing Hub writer
configuration, trusted CA and verified local candidate. No passwords go into
the task. The forecast calendar uses Eastern time.

Run `.\.venv\Scripts\python.exe daily.py` for a plan. Append
`--execute --allow-local-candidate` to run once. The job starts the gateway,
refreshes the Hub once, requires published regular-season coverage through
yesterday, checks the schedule, runs inference and reconciliation, and verifies
the local ledger. A lagging watermark (including an idle game date) stops the
job. Check Hub health and coverage before rerunning. No automatic retries.
Verification failure after a cycle does not undo recorded forecasts.

After a successful manual run, use
`.\register-daily.ps1 -AllowLocalCandidate` once. This runs at 9 AM local
time while signed in, with missed starts enabled. Do not duplicate an existing
Hub refresh task. The wrapper lock only covers daily.py invocations.
Scheduled runs use the files currently checked out in this directory.
Inspect `$HOME\.nba-prediction-lab\daily\latest.json` and Task Scheduler's
last result (zero means success). Check the timestamp since a startup or lock
failure can leave the previous report intact. To pause, run
`Disable-ScheduledTask -TaskName 'NBA Prediction Lab Daily'`.

GUI publishing and retrospective replay are optional steps. No training,
promotion or LLM calls occur.

## Phase 6B — Optional dashboard publishing

From the repository root, preview with
`.\.venv\Scripts\python.exe daily.py --publish current`.
Add `--execute --allow-local-candidate` to run the complete workflow.
Omit --publish for Phase 6A behavior.

Use --publish full to initialize the Docker volume or refresh older seasons
and research diagnostics. It needs the local research artifacts. Use
--publish current daily to reuse cached replay dates and update only the
current season and live snapshot. Both modes require the current local GUI
image and Docker Compose. The publisher targets nba-lab-live. Without
--start-gui, it does not start or rebuild the GUI. It imports from a fresh temporary directory,
leaving manual gui-live exports untouched. Avoid manually publishing those
older exports over a newer daily run.

A failed export stops before Docker. Docker replaces files individually, so a
failed import can leave a partial update. Inspect latest.json and rerun after
correcting the cause. A complete import receipt confirms the file count only.
Verify the dashboard in the running application separately.


## Phase 6C — GUI startup and scheduling

Preview the complete daily job with
`.\.venv\Scripts\python.exe daily.py --publish current --start-gui`.
Add `--execute --allow-local-candidate` for a live run. After a confirmed
publisher import, Compose starts the existing live GUI service and waits up
to 120 seconds for health. It does not pull, build or recreate the GUI. If
the dashboard fails to start, the job returns failure and records the completed
import. It does not roll back valid forecasts or exported data.

Docker Desktop must be running. Enable its normal sign-in startup option
if desired. The job does not start the Docker engine, install software,
change credentials, or wake the laptop. The existing image and initialized
live project are assumed. Open http://127.0.0.1:8502 after the health check.

Use `.egister-daily.ps1 -AllowLocalCandidate -WhatIf` to preview the scheduled
action. Remove -WhatIf to register it. The task uses current publishing and
GUI startup at 09:00 local time by default. To choose another time, supply
-At '10:00'. To update an existing task with this exact name, supply -Replace
when it is idle. It runs with limited privileges as the signed-in user and
ignores simultaneous starts. Keep the existing Hub sync-only task; avoid
scheduling two Hub refreshes at the same time.

Verify the action and next run in Task Scheduler. A manual Start-ScheduledTask
run also tests the scheduled account, PATH, working directory and credentials.
Check the report and LastTaskResult after the task returns to Ready. Disable
the task before changing the checkout or interpreter, then re-enable when ready.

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

GUI publishing and retrospective replay remain separate. No training,
promotion or LLM calls occur.

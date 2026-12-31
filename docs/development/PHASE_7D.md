# Phase 7D — Administrator model lifecycle review

The isolated Docker dashboard now presents the Phase 7B/7C lifecycle inventory,
paired diagnostics, eligibility and activation history. The browser and its
read-only service still cannot fit, load or activate models, issue forecasts,
run shell commands or edit the ledger. Existing demo registry rehearsals are
unchanged; the live registry action endpoint continues to reject mutations.
No deployment is approved.

## Review screens

Sign in as an administrator. **Model registry** shows the recorded active
version, staged candidate identities, training and validation dates, sample
counts, eligibility blockers, host preview/export commands and the latest
100 activation events. **Model diagnostics → Candidate comparison** shows the
same paired evidence with champion/challenger and cohort filters. Accuracy,
log loss, Brier, calibration, margin/total error and interval metrics have
original, candidate and difference columns. Retrospective, actual-time
verified and schedule-only samples are never pooled. Missing evidence is
explicit; a sample of zero is not a zero error score.

The API is administrator-only and live-mode-only. Viewer access, even via a
direct URL, is refused. The GUI has no route that can execute a real lifecycle
action. A published comparison is not a promotion authorization, even if
eligible and less than 24 hours old. It can be superseded at any time.
Reviews older than 24 hours are explicitly labeled; future-dated, missing,
invalid or tampered reviews are unavailable.

## Export and publish

Run on the existing trusted host in the root research environment. No new
dependencies or root uv sync. Export without a candidate to review inventory
and history without loading models. Explicitly select a staged candidate to
run the existing paired comparison (trusted host may load verified artifacts,
but never fits or issues predictions). Up to eight comparisons per export.

Use a **unique, lifecycle-only staging folder** instead of the normal
snapshot export folder. This prevents inadvertently republishing stale live
forecasts. The transactional publisher validates the review schema and
checksum. Normal daily publication keeps the prior lifecycle review and
does not recompute it automatically. Reload the review after a new export.

```powershell
Set-Location "$HOME\PycharmProjects\nba-prediction-lab"
$stage = Join-Path "$HOME\.nba-prediction-lab" ("lifecycle-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $stage | Out-Null
.\.venv\Scripts\python.exe gui\export_lifecycle.py --destination (Join-Path $stage "lifecycle.json")
if ($LASTEXITCODE) { throw "Review export failed" }
# Optionally, re-export with --candidate <actual retrain-version> (not a placeholder).
$env:GUI_PROJECTION_DIR = $stage
Push-Location gui
try {
    $compose = @("-p","nba-lab-live","-f","compose.yaml","-f","compose.live.yaml")
    docker compose @compose build gui
    if ($LASTEXITCODE) { throw "GUI build failed" }
    docker compose @compose run --rm --no-deps publisher
    if ($LASTEXITCODE) { throw "Review publication failed" }
    docker compose @compose up -d --no-deps --wait gui
    if ($LASTEXITCODE) { throw "GUI failed health check" }
} finally { Pop-Location }
Start-Process "http://127.0.0.1:8502"
```

On subsequent review refreshes, the build and recreate steps are unnecessary.
Use a new private staging directory, export and run the publisher. Do not
change the scheduled job or run alongside a scheduled refresh. A busy
lifecycle/publisher lock blocks concurrent operation. Keep volumes intact;
never run compose down -v to update the GUI.

Phase 7C's CLI remains the only execution interface. If a candidate is
eligible, run promote --plan and inspect the *current* plan before approving
its exact ID. Similarly use rollback --plan. The GUI intentionally displays
only preview commands, never an execution command or a plan ID. After an
activation, run the normal operational cycle before live publication and
export a new lifecycle review. No training or activation is necessary for
Phase 7D acceptance.

## Offline validation

Run the existing production and operational groups, documentation catalog,
GUI unittest suite, frontend unit tests, production build, and browser suite.
The lifecycle suite covers role controls, live-only data, comparison export
selection and failure, tampering, stale/future reviews, gate and event
consistency, and preservation during the transactional daily import. The
browser cases exercise candidate cohorts, role selection, administrator and
viewer screens with disposable test data only.

The v0.5.0 unattended scheduled execution acceptance gate passed December 31, 2026.
No dependency lock changes, automatic retraining, automatic promotion, new
Hub requests, release or production deployment are part of this phase.

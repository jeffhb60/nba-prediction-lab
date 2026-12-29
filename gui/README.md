# NBA Prediction Lab GUI — Phase 5A/5B

Local-only, database-free development interface. This is not a production
forecasting service or evidence of model performance. All demo game IDs and
model versions use a demo namespace. No existing Lab artifacts, Hub endpoint,
NBA endpoint, database, model inference, retraining or activation is accessed.
Phase 4 remains on hold pending real-data acceptance.

## Windows / PowerShell quick start

Prerequisites: Python 3.12 via uv, Node.js 24 LTS and npm. From the repository
root (the same directory as the research runner), the convenience launcher
can install the separate environment, build the frontend and prompt for
temporary credentials in one step:

```powershell
.\gui\start.ps1 -Setup -Viewer
# Subsequent launches:
.\gui\start.ps1 -Viewer
```

Or perform the equivalent commands manually:

```powershell
uv --version
node --version
npm --version
uv sync --project gui --locked --python 3.12

Push-Location .\gui\frontend
npm ci
npm run build
Pop-Location

$env:NBA_LAB_DATA_PROVIDER = "synthetic"
uv run --project gui --locked python -m nba_lab_gui --viewer
```

The last command starts a single loopback service at
http://127.0.0.1:8502. It prompts twice for each temporary account password
(12–256 characters). Sign in as `admin` or, with `--viewer`, `viewer`.
The accounts are not Hub accounts. Do not reuse any actual project password.
Ctrl+C stops the service. Accounts and sessions are lost on restart. No
.env or .secrets file is needed. Root modeling dependencies and environment
are unchanged; uv installs only into gui/.venv.

The UI is served by the backend from frontend/dist after building. No Vite
development proxy, separate frontend server, CORS configuration, PostgreSQL,
SQLite or Docker is needed. Never expose this service outside loopback: the
development cookie is intentionally HTTP-only on loopback, not Secure over
HTTPS. Public/remote hosting, persistent account provisioning, TLS, audit and
deployment hardening are later work.

## Offline tests

From repository root:

```powershell
uv run --project gui --locked python -m unittest discover -s gui/tests -v
Push-Location .\gui\frontend
npm test
npm run build
# One-time browser binary installation, if not already present:
npx playwright install chromium
npm run test:e2e
Pop-Location
```

Dependency and browser installation requires package-network access; the
application and regression tests run without dataset/provider access.
Playwright starts two disposable loopback servers on ports 18502/18503 with
test-only accounts. Stop any process occupying those ports first. Optional
`PLAYWRIGHT_CHROMIUM_EXECUTABLE` points to an existing compatible Chromium
binary; otherwise Playwright uses its installed browser. Test screenshots
appear in ignored frontend/test-results. The browser server is test-only,
not a production login path.

## Scenarios

Stop the running service before changing scenario. Using the same seed and
date yields the same fixtures (Eastern calendar dates, UTC timestamps).
Default: today's Eastern date, seed 42.

```powershell
uv run --project gui --locked python -m nba_lab_gui --date 2026-12-29 --seed 42
uv run --project gui --locked python -m nba_lab_gui --scenario stale
uv run --project gui --locked python -m nba_lab_gui --scenario missing-model
uv run --project gui --locked python -m nba_lab_gui --scenario unavailable
uv run --project gui --locked python -m nba_lab_gui --scenario empty
```

Each invocation prompts for temporary credentials. Normal mode includes all
30 team identities and eight fictional fixtures per day for the previous,
current and following date. Final scores and missing actual tipoff times
are simulated; postponed games have no forecast. Stale and missing-model
scenarios withhold forecasts; unavailable and empty states contain no games.
Fictional rotation player averages, team ratings/records and simulated margin/total intervals are illustrative
numbers, not measured performance, confidence guarantees or actionable
predictions. The app deliberately does not claim accuracy or calibration
from demo data.

## Architecture

```text
gui/frontend/                     React + TypeScript + Tailwind + Plotly
gui/backend/nba_lab_gui/
    contracts.py                  GUI-v1 read-only Pydantic models / provider protocol
    providers.py                  deterministic demo and unavailable live provider
    auth.py                       scrypt credentials and ephemeral sessions
    app.py                        same-origin authenticated FastAPI routes
    __main__.py                   localhost launcher and credential prompts
gui/tests/                        offline backend tests and E2E fixture server
gui/frontend/e2e/                 browser acceptance
```

The frontend consumes only same-origin /api/v1/snapshot and
/api/v1/matchups/{game_id}, plus session endpoints. Authentication is
server-side, with short-lived random opaque session cookies, bounded login
attempts, same-origin mutation checks, Host restrictions, no-store responses
and role-gated admin status. This is a local, single-process development
boundary, not a production security certification.

A future live provider implements the same typed DataProvider protocol
and adapts Hub/ledger results into GUI-v1, with independently verified
freshness and timing. No live adapter exists in 5A. Explicit live mode
returns a labeled unavailable state with no demo data:

```powershell
$env:NBA_LAB_DATA_PROVIDER = "live"
uv run --project gui --locked python -m nba_lab_gui
# After stopping, restore default:
Remove-Item Env:NBA_LAB_DATA_PROVIDER
```

Phase 5B implements prediction history, longitudinal analytics, descriptive drift
monitoring and registry rehearsal. See [Phase 5B](../docs/development/PHASE_5B.md).
Phase 5C handles deployment and live integration
readiness. No automatic scheduling, provider access, activation or
retraining is enabled. Keep Phase 5 changes separate from Phase 4;
only the GUI subtree and Phase 5 documentation are introduced here.

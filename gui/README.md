# NBA Prediction Lab GUI — Phase 5C

Local, offline development application. All demo forecasts, history and
registry operations are synthetic rehearsals, not model performance.
No NBA/Hub endpoint, NBA database, model inference, training or promotion
is accessed. The GUI has its own private SQLite account/settings/audit
store, separate from the modeling environment.

## Windows quick start (repository root)

Requires Python 3.12 via uv, Node 24 and npm.

```powershell
.\gui\start.ps1 -Setup -Viewer
# Subsequent launches (no credential setup repeated):
.\gui\start.ps1
```

Browse http://127.0.0.1:8502. First launch prompts for a local `admin`
password and optionally `viewer` (12–256 characters), never Hub credentials.
Ctrl+C stops the service. The accounts survive restart; authenticated
sessions and simulated registry changes do not. Keep the private GUI state
outside Git and deployments. `-Ephemeral` explicitly selects the old
temporary-password mode. `-NoPrompt` requires existing persistent accounts.
Root research dependencies and artifacts remain untouched.

To change the synthetic scenario for one launch:

```powershell
.\gui\start.ps1 -Scenario stale
.\gui\start.ps1 -Provider live
```

Live mode is intentionally unavailable and never falls back to demo data.
Stop the server between launches. A persistent setting can be changed via
the CLI. See [Phase 5C](../docs/development/PHASE_5C.md) for accounts, settings,
backups, Docker, TLS and the offline acceptance procedure.

## Testing

```powershell
uv run --project gui --locked python -m unittest discover -s gui/tests -v
Push-Location .\gui\frontend
npm.cmd ci
npm.cmd test
npm.cmd run build
npx.cmd playwright install chromium
npm.cmd run test:e2e
Pop-Location
```

Package/browser installation requires network access; tests do not access
any real NBA data or artifacts. Browser fixtures start disposable local
servers on ports 18502 and 18503, with temporary SQLite state and test-only
accounts. Optional PLAYWRIGHT_CHROMIUM_EXECUTABLE selects a compatible
installed Chromium. Screenshots are ignored.

## Architecture

- React / TypeScript / Tailwind / Plotly presentation.
- Same-origin FastAPI API, typed provider protocol and deterministic demo
  fixtures (see [Phase 5B](../docs/development/PHASE_5B.md)).
- Single provider composition point, ready for a reviewed Phase 5E adapter.
- Local scrypt credentials, role-based access, process-only opaque sessions,
  private SQLite preferences and bounded audit log.
- No-store responses, exact localhost Host / Origin checking, optional
  directly terminated HTTPS with Secure cookies, explicit loopback ports.
- Isolated Docker build, private named volume, non-root gateway.

Phase 4 remains paused. Phase 5D will address presentation/colors, then
Phase 5E will connect real data after Phase 4 acceptance. Phase 6 follows.
Do not treat this development deployment as a public production service.

## Phase 5D presentation

The compact navy workspace includes a sortable forecast table and a
light/dark theme toggle (on sign-in and in the application header). The
selected theme persists locally in the browser. No account or dependency
migration is required. See [Phase 5D](../docs/development/PHASE_5D.md)
for design decisions and validation.

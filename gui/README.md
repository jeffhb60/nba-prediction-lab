# NBA Prediction Lab GUI — Phase 5E

Local development application with independent synthetic and read-only live modes. All demo forecasts, history and
registry operations are synthetic rehearsals, not model performance.
The GUI never calls the NBA/Hub endpoint or accesses model inference, training or promotion. Live mode displays the verified local operational projection. The GUI has its own private SQLite account/settings/audit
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

Live mode requires a valid operational projection and never falls back to demo data.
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
servers on ports 18502, 18503 and 18504, with temporary SQLite state and test-only
accounts. Optional PLAYWRIGHT_CHROMIUM_EXECUTABLE selects a compatible
installed Chromium. Screenshots are ignored.

## Architecture

- React / TypeScript / Tailwind / Plotly presentation.
- Same-origin FastAPI API, typed provider protocol and deterministic demo
  fixtures (see [Phase 5B](../docs/development/PHASE_5B.md)).
- Single provider composition point for synthetic and Phase 5E live adapters.
- Local scrypt credentials, role-based access, process-only opaque sessions,
  private SQLite preferences and bounded audit log.
- No-store responses, exact localhost Host / Origin checking, optional
  directly terminated HTTPS with Secure cookies, explicit loopback ports.
- Isolated Docker build, private named volume, non-root gateway.

Phase 4 real-outcome validation remains separate. Phase 5E connects the local candidate projection; Phase 6 follows after live acceptance.
Do not treat this development deployment as a public production service.

## Phase 5D presentation

The compact navy workspace includes a sortable forecast table and a
light/dark theme toggle (on sign-in and in the application header). The
selected theme persists locally in the browser. No account or dependency
migration is required. See [Phase 5D](../docs/development/PHASE_5D.md)
for design decisions and validation.

## Phase 5E – live, read-only candidate data

Phase 4 publishes the source schedule, prospective forecasts, and audited
outcome revisions in its private operational ledger. Phase 5E reads a
checksum-verified, atomically replaced JSON projection of that ledger.
The GUI does not hold Hub credentials or import the research environment.

After a successful current Phase 4 cycle, from the repository root:

```powershell
.\gui\start.ps1 -Setup -Provider live -ExportLive
# After dependencies are installed:
.\gui\start.ps1 -Provider live -ExportLive
# Update the projection from an existing fresh cycle while GUI is running:
.\.venv\Scripts\python.exe .\gui\export_live.py
```

The export requires the existing research interpreter with PyArrow; do not
update or synchronize its dependencies for GUI use. If Phase 4 is still on a
separate branch, run its cycle there, then switch back; the ignored private
ledger survives branch changes. See [Phase 5E](../docs/development/PHASE_5E.md).
Synthetic mode remains explicit: `-Provider synthetic`. The GUI refreshes
its local projection every 30 seconds; this does not refresh the Hub or
issue new forecasts.

### Phase 5F

See [historical research, advance previews and Docker live projections](../docs/development/PHASE_5F.md).

See [Phase 5G](../docs/development/PHASE_5G.md) for daily freshness, 14-day
advance estimates, and full historical feature and backtest evidence. This
supersedes the Phase 5F display freshness policy, not its issuance checks.

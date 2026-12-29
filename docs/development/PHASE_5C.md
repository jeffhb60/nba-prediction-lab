# Phase 5C — Local GUI deployment readiness

## Scope and checkpoint

Extends 5A/5B without changing the color palette, prediction logic, research
dependencies, trained models or operational contracts. No real data or
provider access. Phase 4 remains on hold until the original environment
and data are available. Commit this checkpoint without opening the Phase 5
PR. Phase 4 completion, then 5D visual redesign and 5E real-data integration
are separate tasks; only then proceed to Phase 6.

## Local GUI state

The default directory is `$HOME/.nba-prediction-lab/gui`, configurable with
NBA_LAB_STATE_DIR or --state-dir. It contains state.sqlite3 with salted scrypt
password hashes, account roles/enabled flags, settings and the most recent
2,000 audit events. No NBA data or research artifacts are stored there.
Do not commit this file or its backups. The directory must be private:
POSIX permissions 0700/file 0600; on Windows verify actual host ACLs and
inheritance (Python chmod does not enforce Windows ACLs). Keep it outside
the repository, with access only for the service user and trusted local
administrator. Never publish the state volume or duplicate a running
instance against one state store.

CLI commands from repository root (password prompts do not echo):

```powershell
uv run --project gui --locked python -m nba_lab_gui accounts init --viewer
uv run --project gui --locked python -m nba_lab_gui accounts list
uv run --project gui --locked python -m nba_lab_gui accounts add analyst --role viewer
uv run --project gui --locked python -m nba_lab_gui accounts reset analyst
uv run --project gui --locked python -m nba_lab_gui accounts disable analyst
uv run --project gui --locked python -m nba_lab_gui accounts enable analyst
uv run --project gui --locked python -m nba_lab_gui accounts role analyst admin
uv run --project gui --locked python -m nba_lab_gui state show
uv run --project gui --locked python -m nba_lab_gui state configure --provider synthetic --scenario normal
```

The last enabled administrator cannot be disabled/demoted. Account
changes invalidate existing sessions when next used; restarting the
service invalidates all sessions. Audit and account status are visible to
admins only; there is no browser-based mutation of real accounts. Registry
rehearsals remain process-only and are never actual promotion/retraining.
The audit records rehearsal intent, login/logout, failed login, settings,
account changes and server starts; it is a bounded local diagnostic log,
not tamper-proof or a replacement for production observability.
The trusted console administrator controls the store, not a Hub account.
Settings overrides passed to the launcher last for that invocation; the
state configure command saves settings for future launches.

## Backup

Create a private backup directory outside Git, then choose a new filename:

```powershell
$privateBackup = Join-Path $HOME ".nba-lab-gui-backups"
New-Item -ItemType Directory -Force $privateBackup | Out-Null
$backup = Join-Path $privateBackup ("state-" + (Get-Date -Format "yyyyMMdd-HHmmss") + ".sqlite3")
uv run --project gui --locked python -m nba_lab_gui state backup $backup
```

SQLite's backup API creates a consistent archive, verifies quick_check and
refuses overwrites. Protect backups as credentials. Manual restore requires
stopping the service, preserving the current state, validating the chosen
archive and copying it to the private state directory with correct ACLs.
No automatic destructive restore is supplied.

## Docker (optional; no database service)

From repository root, using Docker Desktop/Linux containers:

```powershell
docker compose -f gui/compose.yaml config --quiet
docker compose -f gui/compose.yaml build
docker compose -f gui/compose.yaml run --rm gui accounts init --viewer
docker compose -f gui/compose.yaml up -d --wait
docker compose -f gui/compose.yaml ps
docker compose -f gui/compose.yaml stop
```

This is a separate application from the Hub gateway. Port 8502 binds to
127.0.0.1 only. The image runs as UID/GID 10001, read-only root, with dropped
capabilities; its private named volume stores only GUI state. Do not run
down -v against a volume you wish to preserve. Docker accounts are distinct
from the native store; provision them once. Container starts without
interactive credentials, and fails closed if no admin exists.

For direct HTTPS use an independently provisioned localhost SAN certificate,
matching key, and trusted CA, named cert.pem, key.pem and ca.pem in an
existing private directory outside the repository. Restrict access to the
administrator and container UID 10001, and verify readability before cutover.
Only the CA certificate (not the private key) may be installed as trusted
after its identity is verified. Never disable verification.

```powershell
$env:GUI_TLS_DIR = "$HOME\.nba-lab-gui-tls"
docker compose -f gui/compose.yaml -f gui/compose.tls.yaml config --quiet
docker compose -f gui/compose.yaml -f gui/compose.tls.yaml up -d --wait
```

Browse https://localhost:8502 using the trusted CA. For native HTTPS use
`start.ps1 -TlsCert <absolute-cert-path> -TlsKey <absolute-key-path>`.
HTTPS mode issues Secure cookies and refuses HTTP/mismatched Origin, while
the healthcheck verifies the CA and hostname. No remote hosting, tunnel,
TLS issuance or installation is automated; do not publish externally.
Image tags should be pinned to reviewed digests for eventual deployment.
Docker smoke tests in CI use only fresh disposable credentials/volume.

## Acceptance

Run the offline commands in [GUI README](../../gui/README.md).
The independent GUI CI workflow builds and tests on Windows and Linux and
runs an isolated Docker smoke check. Local verification of the actual
Docker build, Windows ACLs and trusted TLS setup is still required on the
deployment host. Healthz is anonymous process liveness only; protected
endpoints and authenticated UI verify service behavior separately.

## Integration boundary

Provider selection in provider_factory.py is explicit. Synthetic fixtures
must remain labeled, and live mode stays unavailable without a real
adapter. 5E must validate source generation, freshness, actual versus
scheduled tipoff semantics, prediction ledger provenance and the existing
Phase 4 model evidence before displaying real forecasts. No training,
promotion, polling or automatic source fallback in 5C.

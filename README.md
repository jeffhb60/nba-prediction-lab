# NBA Prediction Lab

Local-first NBA regular-season forecasting research. Phase 3 develops win
probabilities, scoring margins and game totals from time-safe historical
features, with reproducible model evaluation, a frozen holdout and an offline
production candidate. **No live deployment is approved.**

## Quick start

Windows 11, PowerShell, PyCharm, Python 3.12 and uv are the reviewed workflow.
For a **new** checkout/environment:

```powershell
uv venv --python 3.12
uv pip install -r requirements-full.txt "pandas-stubs~=2.2.3"
uv run --no-sync python runner.py notebooks list
uv run --no-sync python runner.py tests run --all
```

For an existing verified modeling environment, **do not run uv sync**. The root
project is now unmanaged to prevent automatic dependency replacement. Use the
existing interpreter directly or `uv run --no-sync`. See [installation](docs/development/installation.md).

```powershell
uv run --no-sync python runner.py
uv run --no-sync python runner.py notebooks run 1-5,12,35-39 --dry-run
uv run --no-sync python runner.py artifacts verify
```

The last command requires existing private local research and production
artifacts. Training, protected holdout access, live Hub requests and cleanup
are never implicitly authorized. Do not rerun holdout for release acceptance.

## Research boundaries

| Partition | Purpose |
| --- | --- |
| 2006–07 to 2024–25 | Development, 22,808 games; walk-forward validation |
| 2025–26 | Frozen independent holdout, 1,230 games |
| 2026–27 | Retrospective monitoring; prospective operation gated on Hub schedule certification |

The holdout passed home-win and total checks, but margin remains conditional
and the overall status is INVESTIGATE. The current-season review also remains
INVESTIGATE. See the [evaluation](docs/evaluation/holdout.md) and
[monitoring](docs/operations/monitoring.md) reports. Private data, models,
generated reports and credentials never belong in Git or container images.

## Documentation

- [Architecture and data flow](docs/architecture/overview.md)
- [Installation and quick start](docs/development/installation.md)
- [Runner reference](docs/operations/runner.md)
- [43-notebook catalog (00–42)](docs/research/notebooks.md)
- [Data and independent feature audit](docs/data/overview.md)
- [Model catalog and methodology](docs/models/catalog.md)
- [Testing: every test and fixture](docs/development/TEST.md)
- [Artifacts and reproducibility](docs/operations/artifacts.md)
- [Frozen holdout protocol](docs/evaluation/holdout.md)
- [Production readiness](docs/operations/production.md)
- [Retrospective monitoring](docs/operations/monitoring.md)
- [Troubleshooting](docs/operations/troubleshooting.md)
- [Phase 4A implementation and local acceptance](docs/development/PHASE_4A.md)
- [Roadmap](docs/ROADMAP.md)
- [Release certification](docs/development/PHASE_3_9C.md)

See [CHANGELOG](CHANGELOG.md) and [LICENSE](LICENSE).

## Operational forecasting (Phase 4B)

See [Phase 4B](docs/development/PHASE_4B.md) for the separate local CLI,
private immutable prediction ledger, automated reconciliation and performance
reporting. Hub v1.1+ provides schedules. Forecasts use a 15-minute scheduled-tipoff
cutoff and report schedule-only results separately from actual-verified results.
Live acceptance remains pending. No model is promoted or retrained.

```powershell
uv run --no-sync python operations.py --help
uv run --no-sync python runner.py tests run --group operational
```

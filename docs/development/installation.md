# Installation and quick start

## Reviewed environment

Windows 11, PowerShell, PyCharm, Python 3.12, uv. Docker runs the separate
private Data Hub, and is needed only for explicit acquisition or the optional
live integration check. Linux CI runs synthetic tests, not production refit.

**Existing verified environment:** keep the original interpreter and package
versions. The lightweight uv.lock is retained as a historical receipt, not the frozen ML environment.
The root project is now unmanaged: uv sync and uv lock are refused, and uv run cannot
automatically replace the research dependencies. Use the existing interpreter directly.
Do not reinstall model dependencies merely because the lab package version changes.
Verify with the original artifacts. The separate GUI project is unchanged.

**New environment only:**

```powershell
uv venv --python 3.12
uv pip install -r requirements-full.txt "pandas-stubs~=2.2.3"
uv pip check
uv run --no-sync python runner.py tests run --all
uv run --no-sync python runner.py notebooks list
```

Use the project `.venv` as the PyCharm Python interpreter and notebook kernel.
For direct imports use `$env:PYTHONPATH = "$PWD\src"` or an optional editable
install with `uv pip install --no-deps -e .` in the existing environment.
The installed modules still need a checkout (runner.py and pyproject.toml)
for runtime path resolution. No wheel alone is a deployable application.

| Dependency file | Scope |
| --- | --- |
| uv.lock / pyproject.toml | Lightweight project and typing dependencies |
| requirements-research.txt | Pandas 2.2.3, Parquet, IPython kernel |
| requirements-modeling.txt | Research plus numpy 2.3.5, scikit-learn 1.8.0, joblib 1.5.3 |
| requirements-boosting.txt | XGBoost 3.1.3 (Linux CPU package on Linux), LightGBM 4.6.0, CatBoost 1.2.10, notebook tools |
| requirements-tuning.txt | Boosting and Optuna 4.5.0 |
| requirements-testing.txt | Pytest >=8.3,<9 |
| requirements-full.txt | Combined modeling, tuning and testing for new environments |

Some transitive dependencies remain ranged. Exact artifact verification
requires the recorded environment, not just these requirements; capture
`uv pip freeze` privately before making any changes.

## Local Hub

Copy the provided [.secrets.example](../../.secrets.example) to .secrets only
if you do not already have your private configuration. Set the API key and
local CA file. The accepted URL is https://localhost:8443. Environment overrides
take precedence; `--ca` takes precedence for the certificate. Interactive
check-hub can prompt for a key; unattended operations require configuration.
Never put secrets in notebook outputs, Git, shell transcripts or images.

```powershell
uv run --no-sync python runner.py data check-hub
```

The above is explicit live access to a small development sample, not a data
coverage or model certification. A cached offline checkout does not need it.

## Optional Docker synthetic-test image

The root [Dockerfile](../../Dockerfile) builds a clean Python 3.12 test image
with public dependencies and source files only. The allowlisted
[.dockerignore](../../.dockerignore) keeps private roots out of the context.
No Hub connection, services, ports, model mounts or secrets are configured.
Build requires network access for the base image and public packages.

```powershell
docker build -t nba-prediction-lab:offline-tests .
docker run --rm --network none nba-prediction-lab:offline-tests
```

Do not use this image for loading private verified models, live forecasting,
or full historical rebuilds. No production container is released here.

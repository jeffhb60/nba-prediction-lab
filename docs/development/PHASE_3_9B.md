# Phase 3.9B — Tests, artifact management and reproducibility

## Installation and test selection

Preserve the existing Python 3.12 and Phase 3 modeling environment. Do not run
a sync that removes the existing optional model libraries.

```powershell
uv pip install -r requirements-testing.txt
uv run --no-sync python runner.py tests run --profile quick
uv run --no-sync python runner.py tests run --profile standard
uv run --no-sync python runner.py tests run --all
uv run --no-sync python runner.py tests run --group features
uv run --no-sync python runner.py tests run --test test_artifacts.py::ArtifactTests::test_unsafe_paths
uv run --no-sync python runner.py tests run --all --backend unittest
```

The default backend is pytest; unittest discovery remains supported. Quick
selects configuration, Hub contract mocks, dataset/features, runner, artifact,
and reproducibility checks. Standard excludes the optional booster and nested
tuning modules. Full (or --all) includes all offline tests, including those
modules, but does not connect to the Hub or train on the full dataset.
Explicit group/file selectors override profile filtering. Use --dry-run to
inspect selection. Modeling, boosting, and tuning tests require their existing
requirements files; missing libraries produce skips, not certification.

Groups: data, features, models, research, evaluation, production, monitoring,
execution, artifacts, reproducibility, live. Shared experiment fixtures are in
tests/fixtures.py. Synthetic temporary datasets and fitted toy estimators
replace real historical data in tests. Live authentication is separately
opt-in: `uv run --no-sync python runner.py tests run --group live --live`.
It reads only the existing small 2024–25 contract sample using the local Hub
credential/configuration; no snapshots are written. No live tests run in CI.

## Artifact and reproducibility policy

The [artifact and reproducibility guide](../operations/artifacts.md) is the canonical reference. See [TEST.md](TEST.md) for the complete test catalog.

Local acceptance reported 116 verified research runs and five original production probes, and the isolated development comparison reported PASS for 116 runs, with no issues (run 20261228T015837Z-cf41b5ed764e). These are user-reported private-run results, not a fresh remote verification. No independent holdout retest or promotion was performed.

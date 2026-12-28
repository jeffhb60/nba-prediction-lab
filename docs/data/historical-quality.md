# Phase 2.1 · Historical quality review

Use the project root, Python 3.12 and the existing private .secrets file.
These are historical acquisition instructions, not release acceptance. For a
new environment follow [installation](../development/installation.md). Preserve
verified existing environments and frozen snapshots. Use the project .venv as
the PyCharm kernel.

```powershell
uv run --no-sync python runner.py tests run --all
uv run --no-sync python runner.py data snapshot
uv run --no-sync python runner.py data snapshot --all
```

The first download checks 2024–25. The second reuses it and requests the
remaining 18 seasons sequentially. Each command checks the registry and
probes one 2026–27 source row without saving it. An empty probe is not evidence
of missing historical data. A 429 means wait a minute before retrying.
Rerun to resume. If a frozen cache check fails, stop and preserve that season
folder and manifest. Compare revisions only in a separately authorized copy.

Open notebooks/exploration/00_data_quality_eda.ipynb and run all cells offline. Review
coverage, anomalies and feature missingness before Phase 2.2. Counts alone
cannot prove the schedule is complete. Compare anomalous seasons with Hub
coverage and account for shortened seasons. No features are certified as
pregame here. Never commit notebook outputs, private data or credentials.
Exclude data/ from any future Docker build context.

Snapshot layout is data/hub-v1/<season> with two Parquet files and a manifest.
Checksums detect accidental changes. Each season is independently cached.
The optional research requirements are separate from uv.lock.

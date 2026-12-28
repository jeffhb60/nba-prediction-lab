# Phase 2.1 · Historical quality review

Use the project root, Python 3.12 and the existing private .secrets file.
Run these in PowerShell. The optional packages are installed into the project
environment separately to keep CI lightweight. Repeat uv pip install after
a plain uv sync removes extras. Use the project .venv as the PyCharm kernel.

```powershell
uv sync --locked --python 3.12
uv pip install -r requirements-research.txt
uv run --no-sync python -m unittest discover -s tests -v
uv run --no-sync python runner.py data snapshot
uv run --no-sync python runner.py data snapshot --all
```

The first download checks 2024–25. The second reuses it and requests the
remaining 18 seasons sequentially. Each command checks the registry and
probes one 2026–27 source row without saving it. An empty probe is not evidence
of missing historical data. A 429 means wait a minute before retrying.
Rerun to resume. If a cache check fails, move that season directory outside
the repository before rerunning. Keep the old manifest to compare revisions.

Open notebooks/00_data_quality_eda.ipynb and run all cells offline. Review
coverage, anomalies and feature missingness before Phase 2.2. Counts alone
cannot prove the schedule is complete. Compare anomalous seasons with Hub
coverage and account for shortened seasons. No features are certified as
pregame here. Never commit notebook outputs, private data or credentials.
Exclude data/ from any future Docker build context.

Snapshot layout is data/hub-v1/<season> with two Parquet files and a manifest.
Checksums detect accidental changes. Each season is independently cached.
The optional research requirements are separate from uv.lock.

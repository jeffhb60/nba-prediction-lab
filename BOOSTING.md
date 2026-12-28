# Phase 3.4 · Boosting and comparison

Use the local Python 3.12 environment and development export from Notebook 16.
Keep the previous runs, game cache, and registry in place. Docker and the Hub
are unnecessary. Install the extra libraries into that same environment.

```powershell
uv pip install -r requirements-boosting.txt
if ($LASTEXITCODE -ne 0) { throw "Dependency installation failed." }
uv run --no-sync python -m unittest discover -s tests -v
if ($LASTEXITCODE -ne 0) { throw "Tests failed." }
uv run --no-sync python runner.py notebooks run 17-20 --allow-training
```

Run from the repository root. The runner executes the four trusted notebooks
in separate IPython processes, stops on the first error, and saves completed
copies under `workspace/executed_notebooks/`. It replaces those generated copies
on a successful rerun. The source notebooks stay clean. Alternatively, use
Run All in PyCharm in each notebook using the same virtual environment.
Restart an existing kernel after installing dependencies.

For a new environment install `requirements-modeling.txt` first and reproduce
the earlier development runs. A plain uv sync may remove optional packages.
For an interrupted run, fix the reported issue and resume at the failed
notebook, for example with `uv run --no-sync python runner.py notebooks run 19-20 --allow-training`.
Use `runner.py notebooks run 20` to regenerate the comparison from complete runs without
training. Check for completed status in the execution summary before using the
report. A failed rerun can leave older outputs in place.

## Review

Send only `results/local/20_model_comparison.json` for review. It contains
aggregate metrics, development fingerprint, run IDs, model comparisons and
diagnostics. The diagnostics include timing and grouped permutation importance
for the three new families. Timing excludes the diagnostic fold replay.
The report omits per-game predictions, fixture data, credentials and binaries.
Keep generated results and artifacts local.

Compare win log loss and point MAE separately. Each target compares seven
families using the same prior feature variant and validation games. The linear
reference for wins is Logistic + Elo + priors. The other two use Ridge with
priors. History bands use the lower team game count. Early-game slices and
residual correlations are exploratory. No model is promoted, calibrated or
tuned here. The 2025–26 holdout and 2026–27 live season are excluded.

# Phase 3.9A — Architecture migration and acceptance

Base: `feature/phase-3-modeling`, commit `9bb6aaf2da5546c6b1de055c52806c588f8624e3fc87abb3aeba1df82a73e57c`.
Historical migration record. This was a code and notebook migration, not a new experiment or a new release.

## Layout
- `src/nba_prediction_lab/{data,features,models,research,evaluation,production,monitoring,shared,execution}`
- `notebooks/{exploration,features,baselines,advanced_models,tuning,selection,holdout,production,monitoring}`:
  40 notebooks (00–39), original numbers and research cells/outputs.
- `runner.py`: single CLI and interactive notebook planner. The catalog is
  `src/nba_prediction_lab/execution/registry.py`.
- `src/*.py`: thin import aliases for old Python names, including saved pickle
  and Joblib class names. Imports resolve to one canonical module object.
  Some historical source modules deliberately retain their legacy import spelling
  to preserve byte-level provenance.
- Existing private source, model and report paths stay where they are. Only new
  executed notebook copies and completion receipts use ignored `workspace/`.
  Old executed copies are not moved or removed. Phase 3.9B handles artifact policy.

## Acceptance (PowerShell, same existing Python/uv environment)

Do **not** run uv sync against the historical modeling environment: its current
lockfile covers the lightweight baseline only and may change pinned versions.
The runner bootstraps src directly. For other commands set PYTHONPATH; optional
editable installation is `uv pip install --no-deps -e .` if wanted.
No requirements or model version pins have changed in this phase.

```powershell
$env:PYTHONPATH = "$PWD\src"
uv run --no-sync python runner.py tests run --all --backend unittest
uv run --no-sync python runner.py notebooks list
uv run --no-sync python runner.py notebooks run 1-5,12,35-39 --dry-run
uv run --no-sync python runner.py notebooks run --all --dry-run
uv run --no-sync python runner.py models verify
uv run --no-sync python runner.py holdout preflight
```

Stop on any nonzero exit. `models verify` checks the research registry's
checksums and environment, loads trusted local Joblib models, and compares
the five original production boundary probes at rtol=0, atol=1e-10 without
reading the holdout, changing model files, refitting, or modifying reports.
Use `--production-only` for just the production bundle. This does not prove
full historical prediction equivalence or replace the original holdout.
Holdout preflight checks development evidence only. Do not rerun holdout or
refit just to accept the migration.

## Unified execution
```powershell
uv run --no-sync python runner.py
uv run --no-sync python runner.py notebooks run 00-05 --dry-run
uv run --no-sync python runner.py notebooks run 37 --cached
uv run --no-sync python runner.py notebooks run 38-39 --confirm-holdout 2025-26 --cached
```

Selections run in numeric order. Dependencies are listed but not launched
implicitly; missing prerequisites stop execution. Training/simulation requires
`--allow-training`. Notebook 06 verifies the frozen holdout seal, 32–35 access
holdout evidence, and 38–39 compare to the original holdout; all require
`--confirm-holdout 2025-26`. 37 uses the existing verified raw snapshot by
default. Add `--refresh-current` only to explicitly capture a new local Hub
snapshot. No training or Hub access occurs during listing/dry-run.

`--cached` and `--resume` skip only successful runs with matching notebook,
code, Python/environment, inputs, outputs and rendered-copy fingerprints;
otherwise a requested notebook executes under the same permissions. Shared
registries may conservatively invalidate a cache when other runs change them.
Missing or changed output means no reuse. Each notebook has a fresh IPython
process. An interrupted batch resumes at notebook boundaries (model-specific
checkpoints remain intact). A lock prevents concurrent runner batches; if
manually removing a stale workspace lock, first verify its process is gone.
For private or lengthy workloads, use --dry-run and the explicit flags locally.

## Historical integrity
Legacy source names in manifests still resolve to migrated paths. Byte-exact
SHA-256 pairs (LF and CRLF) in `shared/lineage.py` recognize only the specific
audited old and migrated code. Old artifact receipts, checksums, selection
pins, original 2025–26 limits and conditional margin acceptance are not
rewritten. Unknown source changes fail verification. Existing matching
production candidates and current-season replays are reused; repeated
readiness and matching report verification preserve existing evidence.
A different environment or unmatched lineage must be investigated, not
silently fixed by retraining. Direct Joblib loading is safe only for trusted
local artifacts. No live deployment is approved.

## Command mapping
| Former command | Unified command (after python runner.py) |
|---|---|
| check_hub.py | data check-hub |
| research_data.py --all | data snapshot --all |
| research_dataset.py | data export |
| research_integrity.py --fetch | data audit --fetch |
| experiments.py | data verify-development |
| season_refresh.py --fetch | data season-refresh --fetch --confirm-holdout 2025-26 |
| run_boosting.py | notebooks run 17-20 --allow-training |
| run_tuning.py | notebooks run 21-22 --allow-training |
| run_ensembles.py | notebooks run 23-25 --allow-training |
| run_selection.py | notebooks run 26-28 --allow-training |
| run_scores.py | notebooks run 29-31 --allow-training |
| run_holdout.py | holdout preflight |
| run_holdout.py --confirm-holdout 2025-26 | notebooks run 32-33 --confirm-holdout 2025-26 |
| margin_review.py | notebooks run 34 --confirm-holdout 2025-26 |
| run_production.py | notebooks run 35-36 --allow-training --confirm-holdout 2025-26 |
| run_current_season.py --cached | notebooks run 37-39 --confirm-holdout 2025-26 --cached |

See [Phase 3.9B](PHASE_3_9B.md) and the [final certification guide](PHASE_3_9C.md) for the subsequent modernization steps.

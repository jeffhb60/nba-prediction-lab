# Unified runner reference

From the checkout root, prefix commands below with
`uv run --no-sync python runner.py`. Run with no arguments for the interactive
menu or `--help` for the actual argparse command list. The runner never
implicitly grants training or holdout access.

| Command after runner.py | Behavior |
| --- | --- |
| notebooks list [--group GROUP] | List registered source notebooks |
| notebooks run 37 | Select one number |
| notebooks run 35,37,39 | Select explicit numbers; permissions still required |
| notebooks run 1-5,12,35-39 --dry-run | Preview inclusive ranges; numeric order |
| notebooks run --group holdout --dry-run | Preview a group |
| notebooks run --all --dry-run | Preview all 43, not an execution |
| tests run --profile quick | Fast offline subset |
| tests run --profile standard | Default offline subset |
| tests run --all | Full offline suite |
| tests run --group features | Domain-specific tests |
| tests run --test test_artifacts.py::ArtifactTests::test_unsafe_paths | Single test |
| tests run --all --backend unittest | Compatibility suite |
| tests run --group live --live | Explicit read-only live check |
| artifacts list [--group GROUP] | Logical catalog |
| artifacts verify | Read-only model, development and pinned selection verification |
| artifacts verify --archive-id ID | Verify archive only |
| artifacts archive --group tuning --dry-run | Preview verified archive copy |
| artifacts archive --group tuning --apply | Explicitly copy to archive |
| artifacts clean --all --dry-run | Preview disposable files |
| artifacts clean --group tuning --level temporary --confirm CLEAN | Explicit archive-first removal of disposable receipts |
| artifacts restore ID --dry-run | Preview recovery |
| artifacts restore ID --confirm RESTORE | Restore only missing approved files |
| models verify [--production-only] | Trusted Phase 3 local model compatibility |
| models verify --phase4a | Verify separate Phase 4A evidence and reload components |
| notebooks run --group phase4a --allow-training --resume | Local feature audit, matched experiments and model review (40–42) |
| holdout preflight | Development-only verification of original pin, no holdout open |
| rebuild --all --cached | Preview development-only isolated rebuild |
| rebuild --all --cached --execute --allow-training | Explicit local isolated rebuild |
| reproduce --all [--run-id ID] | Compare completed isolated rebuild |
| data check-hub [--ca PATH] | Local read-only HTTPS preflight |
| data snapshot [--all] | Explicit development acquisition using cached snapshots |
| data export [--output PATH] | Build export from cache, not a release acceptance step |
| data audit [--fetch] | Offline independent replay; explicit fetch for missing raw inputs |
| data verify-development | Verify development manifest and audit |
| data season-refresh --fetch --confirm-holdout 2025-26 | Explicit historical protected and live capture; not routine maintenance |
| data season-refresh --fetch --live-only | Explicit current-season availability capture |

Numbers, groups and --all are mutually exclusive. See
[notebook catalog](../research/notebooks.md) for exact paths, permissions,
prerequisites and expected outputs; dependencies are not auto-run. Library
requirements and required evidence are validated. A dry run lists the plan
without reading private inputs, training or starting subprocesses.

## Notebook flags

- --allow-training: explicitly authorize fitting or simulation.
- --confirm-holdout 2025-26: explicitly authorize protected evidence, including
  Notebook 06 and retrospective reference comparisons (38–39).
- --refresh-current: explicitly capture new current-season inputs for 37.
- --cached / --resume: reuse completed matching receipts only; failed or
  stale receipts do not suppress work. These flags are not a promise to
  avoid training. Use dry run first.

Each notebook executes in its own IPython process; outputs are private rendered
copies under workspace/executed_notebooks, with receipt and lock state in
workspace/notebook-runs. Source, Python/environment, config, prerequisite and
output fingerprints determine cache validity. Version/config changes in
3.9C may invalidate old notebook receipts even though original models and
checksums are unchanged; do not rerun protected or expensive notebooks to
refresh a cache. Original models can be verified without notebook execution.

A failed run stops the batch, reports completed/cached/failed/not-started
status, and leaves the original evidence intact. Run --resume with the same
explicit permissions once the failure is resolved. See
[troubleshooting](troubleshooting.md) and [artifacts](artifacts.md).

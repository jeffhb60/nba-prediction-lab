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

## Artifact catalog and safe archival

Phase 3.8's original physical locations remain authoritative: the preserved
model registry, development manifests, pinned selection and production bundles
contain exact paths, checksums, or run IDs. Do not manually move these files.
The runner provides a logical classification and organized, checksummed copies
in archives; it does not introduce a second model registry. New reproducibility
reports are physically stored under results/reproducibility. The existing
workspace/notebook-runs and workspace/executed paths remain execution state.

| Original location | Logical category |
| --- | --- |
| data/hub-v1, data/integrity-v1 | data/raw |
| data/development-v1 | data/derived (frozen reference) |
| data/holdout-v1, data/live-v1, data/current-season-v1 | data/frozen (protected) |
| artifacts/runs/<id> | artifacts/baseline, experiments, tuning, ensemble |
| artifacts/registry.json | Authoritative research model registry |
| artifacts/production | Verified production bundles (protected) |
| results/local | results/development, or protected production/monitoring reports |
| results/holdout, results/current-season | Protected evaluation and monitoring |
| workspace | Executions, receipts, archives, isolated rebuilds |

```powershell
uv run --no-sync python runner.py artifacts list
uv run --no-sync python runner.py artifacts verify
uv run --no-sync python runner.py artifacts archive --group tuning --dry-run
uv run --no-sync python runner.py artifacts clean --all --dry-run
uv run --no-sync python runner.py artifacts clean --group tuning --level temporary --dry-run
```

Verify uses the existing research/production model verification, dataset contract
and pinned development selection preflight, without opening holdout data.
Load only your own trusted local model files. Archive and clean default to
preview. Frozen data, credentials, original results, production models, old
executed notebooks of unknown scope, and protected notebook outputs/receipts
(including notebook 06 and 32–39) are never cleanup candidates. The
temporary level removes only disposable runner receipts; generated also removes
disposable rendered development notebooks. No level deletes registered models,
tuning studies, or the original research evidence. Unknown files are excluded.

When explicitly authorized:

```powershell
uv run --no-sync python runner.py artifacts archive --group tuning --apply
uv run --no-sync python runner.py artifacts clean --group tuning --confirm CLEAN
uv run --no-sync python runner.py artifacts verify --archive-id YOUR_ARCHIVE_ID
uv run --no-sync python runner.py artifacts restore YOUR_ARCHIVE_ID --dry-run
uv run --no-sync python runner.py artifacts restore YOUR_ARCHIVE_ID --confirm RESTORE
```

Archive is a copy operation. Cleanup first archives the selected files, verifies
the manifest and payload checksums, rechecks original checksums, then removes
only the disposable files. Archives use timestamped unique IDs and store the
original path, logical payload path, bytes, and SHA256. Restore recreates missing
files only; existing identical bytes are kept, differences cause an error.
It never rewrites the original registry or model receipts. Verify the full
registry again after a historical archive recovery. An interrupted archive may
leave an incomplete directory; it cannot authorize deletion or restoration
without successful verification. Operations share the notebook runner lock;
do not run separate legacy write commands or edit artifact files concurrently.
Archives contain local/private research data; do not commit or share them.

## Isolated reproducibility

```powershell
# Preview only; no files created and no training.
uv run --no-sync python runner.py rebuild --all --cached
# Explicit local execution; may require hours and substantial disk space.
uv run --no-sync python runner.py rebuild --all --cached --execute --allow-training
# Compare the most recent completed run, or specify --run-id.
uv run --no-sync python runner.py reproduce --all
```

The rebuild creates workspace/rebuilds/<id>/checkout and reference. It verifies
and captures the original development dataset, registry, run metadata and OOF
predictions, checks model binaries, and copies verified frozen development raw
snapshots and the current source. It regenerates the export and independent
audit and runs notebooks 00–05 and 07–31 in that isolated checkout, with the
existing interpreter. No credentials, private holdout, production bundles,
current-season data or original model binaries are copied to the checkout.
--cached uses the frozen raw inputs and validated receipt mechanism; a new
checkout necessarily starts with no completed notebook receipts. No Hub fetch
is performed. Notebook 06 verifies the original sealed partition and is
excluded, as are 32–39, which depend on the reviewed original selection.
Fresh run IDs must not replace that selection. Verify the historical lane
separately with artifacts verify. This is a development reproducibility check,
not a second holdout test, production promotion, or retrospective rerun.

The comparison checks index, ordered schema and dtypes, labels exactly,
numeric feature values at atol 1e-10 (rtol 0), OOF predictions and metrics at
atol/rtol 1e-8, and semantic model selection decisions and finalist scores.
Parent run identity is compared by semantic key, not UUID. Missing or ambiguous
run matches, checksum mismatches, changed labels or decision changes fail.
Tolerances are not the original holdout acceptance thresholds; the latter
remain unchanged. It saves a PASS/FAIL report under results/reproducibility
without overwriting a different existing report. Unexpected I/O or integrity
failures stop rather than certifying a result. Failed/interrupted checkouts
are retained for inspection; starting again creates a new isolated checkout.
Synthetic tests validate orchestration, comparison and safeguards, not the
full historical training runtime or real prediction equivalence.

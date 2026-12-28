# Phase 3.9C — Release candidate certification

This is the final modernization subphase after commits
13ae6f6 (architecture) and c7e8958 (testing/artifacts/reproducibility).
No original source model, notebook, run registry, frozen dataset, acceptance
threshold, or protected report is changed. Version metadata targets v0.3.0;
release issuance remains pending local acceptance and the Phase 3 PR.

## Evidence carried forward

- The 3.9A local verification reported 116 research models, five original
  production probes and 13 original selection artifacts.
- The 3.9B local artifact verification again reported 116 research models
  and the five original production probes (season-2025-26-a6abd6de87b5fafb).
- The user-reported isolated reproducibility receipt
  20261228T015837Z-cf41b5ed764e was PASS: one feature export, one label export,
  116 runs, one selection, zero issues (original development only).
- Original 2025–26 overall status INVESTIGATE; margin conditional.
  Original 2026–27 retrospective status INVESTIGATE and deployment not approved.
  See [holdout](../evaluation/holdout.md) and [monitoring](../operations/monitoring.md).

These are prior local evidence, not new remote certification. Preserve the
existing isolated checkout and reference files. Do not rerun expensive training
or access holdout to validate documentation/configuration.

## Local acceptance — original verified Python environment

```powershell
git status --short
uv lock --check --offline
uv run --no-sync python docs/development/check_docs.py
uv run --no-sync python runner.py tests run --all
uv run --no-sync python runner.py notebooks list
uv run --no-sync python runner.py notebooks run --all --dry-run
uv run --no-sync python runner.py artifacts verify
uv run --no-sync python runner.py artifacts clean --all --dry-run
uv run --no-sync python runner.py rebuild --all --cached
uv run --no-sync python runner.py reproduce --all --run-id 20261228T015837Z-cf41b5ed764e
git diff --check
```

Stop at any failure. Expect 168 offline tests, 40 notebook paths, exactly the
original research/production verification and none of the original protected
evidence modified. The final reproduce command compares the existing completed
3.9B isolated checkout and captured reference; it does not certify a new
historical training run under updated metadata. Rebuild only if local evidence
is missing and the owner explicitly authorizes the expensive operation.

In CI, the full offline suite runs with all required public dependencies on
Windows and Linux; missing optional dependencies or a skipped offline test
fail that lane. The lightweight unittest compatibility lane and catalog
validation are separate. The optional Docker image is an offline synthetic-test
image, not production. No Hub access or secret provisioning in CI.

## Final PR and release checklist

1. Confirm the 3.9C local checks and inspect changed and staged file paths.
2. Commit only this subphase; no generated artifacts, private data or credentials.
3. Push the existing Phase 3 feature branch and open **one** Phase 3 PR into main.
   Include the original holdout limitations, local reproducibility result, three
   modernization commits, test counts, and no deployment authorization.
4. Review actual CI results and merge only after human approval.
5. Tag v0.3.0 on the merged main commit, then publish the changelog and release
   notes. Do not tag the work-in-progress branch. No live forecast or Phase 4 work.

Proposed PR title: Phase 3 — NBA model research, evaluation and reproducible application architecture.

The release notes should distinguish observed original holdout performance
from development rebuild equivalence and retrospective performance, and
explicitly state that no prospective predictions or deployment are approved.

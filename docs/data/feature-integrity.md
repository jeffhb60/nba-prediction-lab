# Phase 2.4 · Historical feature integrity

Use the existing Phase 2.3 environment, corrected rolling-count audit, development-v1
export and private Hub reader. From the project root run

```powershell
uv run --no-sync python runner.py tests run --all
uv run --no-sync python runner.py data audit --fetch
```

The first run downloads only missing regular-season team box scores and regular
player logs into data/integrity-v1, two requests per development season. Restart
the same command to resume. For a fully offline rerun omit --fetch. No holdout
or live partitions are requested. Keep private caches and notebook outputs
out of Git and Docker images. No original export is overwritten.

After a completed run open notebooks/features/05_feature_integrity.ipynb. The latest
completed report replaces data/integrity-report.json. A failed download or
structural exception leaves any earlier report in place. Check the CLI first.

- REPLAY_MATCH means values and null masks agree within rounding tolerance.
  It does not certify historical availability or venue assignments.
- REVIEW exits with code 1. Compare the Hub fields and derived predictors by
  season. One upstream error can affect many derived columns. Resolve differences
  with Hub evidence before training. Never widen tolerance to dismiss a finding.
- Structural failures include duplicate or incomplete keys, changes to source
  manifests or exported files, and missing player groups. Investigate unresolved
  identity mappings and the December 2007 player ambiguity before imputing.
- The independent replay assumes missing rest and back-to-back on season openers,
  inclusive lower bounds for calendar windows, and positive minutes for player
  membership. A differing convention can cause a mismatch without leakage.
  Ratings use ratios of summed components. The audit allows 1.1e-6 for source
  rounding and 2.1e-6 for derived differences.
- Venue counts describe observed values only. Exclude neutral_site from the
  baseline until the source distinguishes unknown from confirmed home venues.
  Retain early-season rows. Fit any imputation within each training fold.

The score perturbation checks the lab builder through each season midpoint
with upstream rows frozen. Tests also change player minutes and scores in the
replay. Neither runs the Hub generator. See the Hub docs/model-contract.md
for retrospective data limitations and the report for the versioned dictionary.

# Phase 7A — Read-only model lifecycle review

Phase 7A inventories the existing local registry, checks candidate artifact
bytes and readiness receipt consistency, and summarizes the configured local
candidate's prospective results. There is no new registry format, model
training, deployment approval, promotion, rollback, provider contact, or GUI
write. The current operational candidate selection is unchanged.

## Commands

Run from the checkout using the verified research environment:

```powershell
.\.venv\Scripts\python.exe lifecycle.py inventory
.\.venv\Scripts\python.exe lifecycle.py review
```

- Inventory reads the existing production registry, candidate manifest,
  monitoring reference and model SHA-256 checksums. It does not deserialize
  model files. The configured candidate is identified by matching the existing
  refit and readiness reports, not by newest version or highest accuracy.
  Other registered versions remain inventory entries only.
- Review reads the immutable SQLite ledger using a read-only connection and
  reuses the existing checksum/index validations and prospective qualification
  rules. It checks the selected version's model, manifest, feature and recipe
  provenance. Lifetime, season, seven-day and 28-day scores remain separate
  for actual-tipoff-verified and schedule-only observations.
- A review with fewer than 200 actual-tipoff-verified scored games recommends
  collecting more verified evidence. The 200-game descriptive review minimum
  follows the existing reporting convention. It is not a promotion threshold.
  At or above it, the recommendation is manual review. Schedule-only and
  retrospective observations cannot satisfy this minimum.
- Missing or inconsistent local artifacts refuse the review rather than
  generating substitute results. No artifacts are created by these commands.

Checksums detect inconsistency in trusted local storage; they are not signatures
or proof of model safety. Inventory does not certify the active runtime or
synthetic probe outputs. Review does not re-read every archived provider export
or establish current data freshness. For those checks, use the dedicated commands:

```powershell
.\.venv\Scripts\python.exe runner.py models verify --production-only
.\.venv\Scripts\python.exe operations.py verify
.\.venv\Scripts\python.exe daily.py --status
```

The original conditional margin decision remains in effect. Neither an inventory
match nor a descriptive score is authorization to activate a candidate.

## Remaining Phase 7 work

1. 7A: read-only candidate inventory and prospective review.
2. 7B: versioned manual retraining plans, cutoff and data lineage validation,
   with explicit execution approval; preserve original review and holdout evidence.
3. 7C: paired candidate evaluation and documented manual promotion/rollback
   controls, with atomic activation and immutable audit records.
4. 7D: authenticated GUI lifecycle management, offline acceptance and
   deployment guardrails. No scheduled retraining or automatic promotion.

References: [Production readiness](../operations/production.md),
[Operational forecasting](PHASE_4B.md), [Daily monitoring](PHASE_6D.md).

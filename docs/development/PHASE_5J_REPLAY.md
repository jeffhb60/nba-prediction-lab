# Phase 5J — season replay (Phase 4 branch)

`operations.py replay-season` reads the latest successful local Phase 4 cycle
from the operational ledger in SQLite read-only mode. It verifies the snapshot
and archived Parquet object hashes, the original schedule contract as of capture,
the frozen verified candidate, and the independently audited earlier-date game,
team and player features. It refuses incomplete/mismatched prior-day coverage.
No Hub calls, training, holdout reads for evaluation, prospective writes, registry
updates or promotion are performed by this command.

Eligible games are the 2026–27 regular-season finals strictly before the
archived snapshot's Eastern calendar cutoff. A final on the cutoff date is
included after the next successful daily cycle; postponed/cancelled games are
not scored. The season archive is descriptive retrospective evidence, not
proof that each historical input was available before actual tipoff.

For each date, the full slate is predicted using the frozen registered candidate,
the verified prior-date features and the pre-day scoring/Elo state. Only then
are the day's actual outcomes incorporated into state. Model weights never change.
The candidate includes both primary (champion) and challenger recipes; the
user-facing scorecard selects only the primary recipe.

The private cache `data/phase5j-replay-cache/` holds checksum-protected date-slate
predictions keyed by model lineage, code, fixture identities, ordered predictors
and pre-day state, not the target day's labels. Unchanged dates reuse their
predictions; revisions that change subsequent inputs/state invalidate affected
entries. Corrupt cache entries stop the run rather than silently substitute data.
The existing Notebook 37 receipt and append-only operational ledger are not
rewritten. New immutable replay receipts use
`results/current-season/2026-27/<run_id>/`; a separate local pointer is
`results/local/phase5j_season_replay.json`. All are private and git-ignored.

Run after the normal data/operational refresh. Running twice with the same
snapshot must return the same run ID, coverage and final date, with zero inferred
days on the second pass. Offline tests cover cached chronology, corrections,
tampering and ledger immutability. See [test catalog](TEST.md).

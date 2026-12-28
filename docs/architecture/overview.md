# Architecture and data flow

The application is a local research checkout, not a running service. The NBA
Data Hub is a separate authenticated HTTPS service running locally in Docker.
The lab does not query its database directly or publish a network endpoint.

```mermaid
flowchart TD
    H[Local NBA Data Hub] -->|Explicit read-only acquisition| R[Frozen development raw sources]
    R --> F[Time-safe matchup features and separate labels]
    R --> A[Independent feature replay and audit]
    F --> D[Verified development export]
    A --> D
    D --> M[Walk-forward training, tuning, ensembles]
    M --> S[Reviewed pinned selection]
    S --> E[Authorized sealed 2025–26 replay]
    E --> V[Independent evaluation and margin investigation]
    V --> P[Offline refit through 2025–26 and readiness]
    P --> C[2026–27 retrospective replay and monitoring]
    D --> I[Isolated development rebuild and comparison]
    M --> I
```

No arrow feeds holdout or current-season outcomes back into development tuning.
The holdout is logically sealed, not encrypted; CLI authorization is a workflow
guard, not an adversarial security boundary.

| Package under `src/nba_prediction_lab/` | Responsibility |
| --- | --- |
| data | Authenticated connection, snapshot, export, season refresh |
| features | Matchup feature construction and independent timing/replay audit |
| models | Baselines, tree families, diagnostics |
| research | Experiment registry, training windows, priors, tuning, stacking, selection, score simulation |
| evaluation | Frozen selection verification, chronological holdout replay, evaluation and margin investigation |
| production | Frozen configuration refit, local offline model bundle, readiness |
| monitoring | Current-season operational capture and chronological retrospective scoring |
| shared | Checkout path resolution and exact historical source lineage |
| execution | Notebook registry, authorization, execution cache, runner, test profiles |
| artifacts | Catalog, checksummed archive, safe cleanup and recovery |
| reproducibility | Isolated frozen-input development rebuild and equivalence tests |

The root `runner.py` inserts `src/` into the module path and dispatches
the CLI; each selected notebook executes in a fresh IPython process.
Thin legacy module aliases in `src/` preserve old Joblib/pickle paths and
module identity. Do not delete these wrappers or rewrite checksummed research
source files just to simplify imports. The original selection pin and
historical checksums remain authoritative. See the [migration record](../development/PHASE_3_9A.md).

The notebook registry declares dependencies and paths but does not launch
prerequisites implicitly. The local workspace is disposable only where the
artifact policy explicitly allows it. One writer at a time.

See [data](../data/overview.md), [model catalog](../models/catalog.md),
[artifact policy](../operations/artifacts.md) and the
[local-first ADR](adr/0001-local-first-training-and-portable-inference.md).

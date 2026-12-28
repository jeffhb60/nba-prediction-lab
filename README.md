# nba-prediction-lab
An end-to-end NBA machine learning platform for predictive research, feature engineering, model experimentation, automated game forecasting, model registration, performance monitoring, and drift detection.


## Phase 1 · Read-only preflight

Start the local Docker Hub and use a PowerShell terminal in this checkout.
Use Python 3.12 with uv. No third-party runtime dependencies are required.

```powershell
uv run --locked python -m unittest discover -s tests -v
uv run --locked python runner.py data check-hub
```

Enter the Hub API key at the hidden prompt. If Python does not trust the local
issuer, append `--ca "C:\path\to\hub-ca.pem"` using the actual public CA file.
Keep credentials outside Git. The client contacts only https://localhost:8443.
HTTP 401 means check the API key. For 429 wait at least a minute before retrying.
For 503 check Hub reader availability. A PASS confirms registry and sample shape
only. No coverage, freshness or historical availability claims follow from it.

## Phase 3.9A · Unified runner

See [the migration and acceptance guide](docs/development/PHASE_3_9A.md).
Use `uv run --no-sync python runner.py notebooks list` for the catalog;
use `--dry-run` before any batch. Preserve your existing modeling environment.

## Phase 3.9B · Tests and reproducibility

See [the testing, artifact management and reproducibility guide](docs/development/PHASE_3_9B.md).
Use `uv run --no-sync python runner.py tests run --all` after installing
`requirements-testing.txt`; preview artifact cleanup and rebuilds before executing them.

## Experiment sequence

1. Verify the local connection and historical contracts.
2. In Jupyter, audit season coverage, home advantage, neutral sites, missingness
   and one-to-two game/team joins using canonical IDs. Verify rolling stats
   exclude the current game. Compare 3, 5 and 8 season windows on identical
   walk-forward validation seasons ending in 2024-25 where coverage permits.
3. Compare home-rate, Elo and logistic baselines for home win probability.
   Show features, fitting and evaluation in each base notebook. Rank by log loss,
   report Brier score, calibration and accuracy. Save fitted pipelines, feature
   order, cutoff and versions in a registry linked by run ID to results/master.json.
4. Verify an upcoming schedule source before polling. Freeze timestamped pregame
   forecasts by model version and game, then reconcile final scores idempotently.
5. Add login, model selection, upcoming games and rolling drift reports.
6. Try boosted trees and separate tuning notebooks. Lock choices before a single
   2025-26 test. Track 2026-27 prospective results separately from replay.
7. Review promotion, retraining and rollback against the baseline.
8. Validate deployment, backups and recovery.

# Phase 5G — Daily forecast horizon and historical evidence

## Forecast behavior

- Phase 4B generates advance estimates for tomorrow through day 14 inclusive
  (Eastern calendar date), using the already-audited prior-date state and the
  current day as the hypothetical game date. Rest, travel and injuries are not
  projected. The real fixture date remains intact. Day-of issuance and its
  15-minute pregame cutoff are unchanged.
- The GUI defaults to today's slate and the next 14 days together in Predictions.
  It shows date-stamped saved estimates even after the 15-minute snapshot age,
  but marks earlier-day snapshots as pending daily refresh. Advance estimates
  are never displayed beyond their original 14-day horizon or after their
  published scheduled start. The last schedule is not a live game clock.
- Reconciliation, issuance and publication still require trustworthy fresh
  operational inputs. Historical records and evidence from the last successful
  reconciliation remain readable; an unresolved outcome is never fabricated.
  Advance previews never enter prospective scoring.

## Historical data

- Display all available supported prior-date team statistics, and the original
  base predictor matrix (before model-specific feature selection and imputation)
  from verified research exports, including derived comparisons and venue
  context. The neutral-site column is excluded from base training. Phase 4A
  experimental feature variants are not part of the base matrix.
- Missingness is shown by game and feature across the selected season.
  Rolling-window warmup is expected; adjusted margins additionally require
  earlier opponent history. Unknown venue is not imputed for display.
- Use the previously selected run identities in the reviewed holdout report to
  expose chronological out-of-fold predictions from the original validation
  parquets. The base validation window is 2021–22 to 2024–25, but selected
  ensembles and calibrators use early folds for warmup; their recorded scoring
  windows are shorter (2022–23 onward for margin/total, 2023–24 onward for win
  probability). Only complete, declared run folds are displayed. No fitted
  model is loaded or reselected.
- Independent holdout estimates (2025–26) and available frozen 2026–27
  retrospective replay are labeled separately. Older training-only games have
  no verified out-of-sample forecast; current-season replay ends at the stored
  receipt date. No backfill of the prospective ledger is performed.
- History supports a full-year window for recorded prospective forecasts,
  independently of the daily schedule freshness. Comparisons only use previously
  reconciled results and keep timing cohorts separate.

## Operating the update

Apply the Phase 4B horizon companion first, run operational tests and
`operations.py cycle --allow-local-candidate` against a fresh Hub, then verify
and commit that branch. On the Phase 5 GUI branch apply the Phase 5G patch and
run the GUI tests. Use the existing research interpreter to regenerate both
projections (no dependency sync or model training):

```powershell
.\.venv\Scripts\python.exe .\gui\export_research.py
.\.venv\Scripts\python.exe .\gui\export_live.py
```

Rebuild the Docker GUI once for code changes, run the existing publisher
service, and start the GUI. Existing accounts and state volumes are preserved.

```powershell
$env:GUI_PROJECTION_DIR = Join-Path $HOME ".nba-prediction-lab\gui-live"
Push-Location gui
$compose = @("-p","nba-lab-live","-f","compose.yaml","-f","compose.live.yaml")
docker compose @compose build gui
docker compose @compose run --rm --no-deps publisher
docker compose @compose up -d gui
Pop-Location
```

The research export skips unavailable evidence rather than generating fake
forecasts. If the existing Phase 3.8 replay is absent or old, its archived
coverage is absent or dated; refreshing the prospective pipeline does not
rerun it. Subsequent daily updates only need a fresh operational cycle, live
export and publisher; research is republished when its artifacts change.

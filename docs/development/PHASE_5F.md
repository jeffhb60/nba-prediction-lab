# Phase 5F — Historical evidence and advance forecasts

The GUI remains a read-only projection consumer. It does not fit or deserialize models, call the Hub, or modify the ledger. Use the separate Phase 4B advance-preview companion patch to generate estimates.

## Timing and evidence

- Advance previews use the current observed prior-date history, frozen rating state and today's date, for each future scheduled non-neutral matchup. No simulated games are inserted; rest, records and rolling form are today's values, not a forecast of future readiness. Estimates are revised by each successful local candidate cycle.
- Previews are snapshot metadata, never issued ledger predictions. They are not scored, counted as official forecasts, or passed off as verified pregame quotes. Reference intervals are not horizon-calibrated. Same-day stale previews are clearly flagged and no longer visible on the next Eastern calendar day. Same-day issued forecasts retain the existing cutoff and freshness rules.
- Historical matchup summaries use strictly earlier dates; player averages represent appearances, not projected lineups. Archive seasons use the original cached exports and historical franchise IDs are displayed with current franchise names.
- Historical evaluation, Phase 4A development studies, the independent 2025–26 holdout and prospective timing cohorts remain separate. No historical results are used to fit or issue new predictions. Only the reviewed holdout replay supplies per-game retrospective estimates in the historical explorer.
- The production registry shows candidate bundle manifests, actual model recipes and associated research runs, not an approval to deploy. Checksums establish local evidence consistency, not provider authorization or external authenticity.

## Publish the local evidence

From the repository root, using the existing **research** interpreter (no uv sync of the research environment):

```powershell
.\.venv\Scripts\python.exe .\gui\export_research.py
.\.venv\Scripts\python.exe .\gui\export_live.py
```

The second command needs a fresh successful Phase 4 cycle. Publish again after each daily cycle. Research only needs republishing when the evidence changes. The export skips absent season caches and absent research artifacts; missing evidence is never replaced by dummy data. The default path is `$HOME\.nba-prediction-lab\gui-live`. Keep it private and outside version control. If evidence was deliberately removed, use a fresh export directory/volume so old files cannot be mistaken for new evidence.

## Docker live mode (local loopback)

Stop the native GUI if it is using port 8502. From the repository root:

```powershell
$env:GUI_PROJECTION_DIR = Join-Path $HOME ".nba-prediction-lab\gui-live"
Push-Location gui
docker compose -p nba-lab-live -f compose.yaml -f compose.live.yaml build gui
docker compose -p nba-lab-live -f compose.yaml -f compose.live.yaml run --rm --no-deps publisher
docker compose -p nba-lab-live -f compose.yaml -f compose.live.yaml run --rm gui accounts init --viewer
docker compose -p nba-lab-live -f compose.yaml -f compose.live.yaml up -d gui
docker compose -p nba-lab-live -f compose.yaml -f compose.live.yaml ps
Pop-Location
```

The accounts command is first-run only. Open http://127.0.0.1:8502 on the local machine. The GUI container sees a read-only named projection volume, and the separate nonroot, network-disabled publisher copies only checksummed display files. No Hub API key, database password, complete dataset, or model file is mounted into the GUI. Run the publisher again after exporting updated files; no rebuild is necessary for data updates. Do not expose this plain HTTP loopback configuration publicly. Existing TLS overlay and access controls remain applicable for deployment. This is not a cloud deployment.

## Test

Run GUI unittest discovery, frontend unit tests, TypeScript/Vite build and Playwright. Tests use temporary synthetic evidence; no database or live NBA requests. Live acceptance requires checking locally exported historical files, research metrics, future games, and the Docker import/startup. Verify that future previews do not increase the ledger prediction count.

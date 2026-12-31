"""Test-only loopback server. Never use these disposable credentials outside E2E."""
from datetime import date
from pathlib import Path
import sys
import uvicorn
from nba_lab_gui.app import create_app
from tempfile import TemporaryDirectory
from nba_lab_gui.state import StateStore
from nba_lab_gui.providers import SyntheticProvider, UnavailableLiveProvider

if __name__ == "__main__":
    scenario = sys.argv[1] if len(sys.argv)>1 else "normal"
    port = 18504 if scenario=="live-ready" else 18502 if scenario=="normal" else 18503
    day = date(2026,12,29)
    fixture=None
    if scenario=="live-ready":
        from test_live_projection import LiveTests
        fixture=LiveTests()
        fixture.setUp()
        provider=fixture.project()
        from test_research_projection import evidence
        evidence(fixture.dest)
        from test_live_projection import export
        import json
        doc=json.loads((fixture.dest.parent/"season-2024-25.json").read_text())["payload"]
        doc["season"]="2025-26"
        game=doc["games"][0]
        game["date"]="2025-10-29"
        game["holdout"]=game.pop("backtest")
        export.publish(fixture.dest.parent/"season-2025-26.json",doc)
        # Two replay dates, one matching the recorded game; deliberately distinct
        # evidence and accuracy so accidental pooling is visible.
        side=lambda t:dict(team=export.TEAMS[t],wins=0,losses=0,form={},players=[])
        final=fixture.schedule[fixture.gid]
        other=list(export.TEAMS)[2]
        doc=dict(contract="historical-v1",season="2026-27",replay_version="fixture-primary",
                 replay_through="2026-12-28",replay_cutoff="2026-12-29",
                 replay_protocol="phase5j-prior-date-v1",replay_coverage=dict(eligible=2,replayed=2,same_or_later_date_finals=0),
                 games=[dict(id=fixture.gid,date=final["game_date"],home=side(final["home_team_id"]),away=side(final["away_team_id"]),
                             home_score=112,away_score=105,replay=dict(champion_home_win=.2,champion_margin=-3,champion_total=220)),
                        dict(id="nba:game:0022600099",date="2026-12-20",home=side(other),away=side(final["away_team_id"]),
                             home_score=110,away_score=100,replay=dict(champion_home_win=.7,champion_margin=5,champion_total=211))])
        export.publish(fixture.dest.parent/"season-2026-27.json",doc)
        from datetime import datetime, timezone
        from test_lifecycle_review import document
        export.publish(fixture.dest.parent/"lifecycle.json",document(datetime.now(timezone.utc)))
    else:
        provider=UnavailableLiveProvider(day) if scenario=="live" else SyntheticProvider(day,scenario=scenario)
    with TemporaryDirectory() as directory:
        state = StateStore(Path(directory), create=True)
        state.add("admin", "admin", "disposable-admin-test")
        state.add("viewer", "viewer", "disposable-browser-test")
        app = create_app(provider, [], state=state, port=port,
                         dist=Path(__file__).resolve().parents[1]/"frontend"/"dist")
        try:
            uvicorn.run(app, host="127.0.0.1", port=port, proxy_headers=False, log_level="warning")
        finally:
            if fixture:
                fixture.doCleanups()

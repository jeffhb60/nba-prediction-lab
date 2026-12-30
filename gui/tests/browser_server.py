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

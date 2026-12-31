"""Offline archives and preview separation; no Hub, model fitting or network."""
from datetime import timedelta
import json
from pathlib import Path
import unittest
from fastapi.testclient import TestClient
from nba_lab_gui.app import create_app
from nba_lab_gui.auth import Account
from nba_lab_gui.live import LiveProvider
from nba_lab_gui.research import ResearchArchive
import test_live_projection as fixture


def evidence(dest):
    fixture.export.publish(dest.parent/"research.json",dict(contract="research-v1",candidates=[],rows=[
        dict(id="test",name="Fixture logistic",scope="development",target="home_win",stage="base",n=10,
             parent=None,created=None,features=[],training_seasons=[],metrics={"brier":.2},folds={},
             versions={},model_sha256=None,estimator="")]))
    side=lambda t:dict(team=fixture.export.TEAMS[t],wins=0,losses=0,form={"history_games":0},players=[])
    fixture.export.publish(dest.parent/"season-2024-25.json",dict(contract="historical-v1",season="2024-25",
        games=[dict(id="nba:game:test",date="2024-10-29",home=side(fixture.H),away=side(fixture.A),home_score=100,away_score=90,
            backtest={"champion_home_win":.7,"champion_margin":5,"champion_total":200},
            predictors={"home_history_games":0,"home_last5_points":None})],
        coverage={"home_history_games":{"missing":0,"total":1},"home_last5_points":{"missing":1,"total":1}}))


class ResearchTests(unittest.TestCase):
    def setUp(self):
        self.f=fixture.LiveTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.live=self.f.project()

    def test_private_history_and_research_independent_of_live_clock(self):
        evidence(self.f.dest)
        stale=LiveProvider(self.f.dest,lambda:fixture.NOW+timedelta(hours=1))
        app=create_app(stale,[Account.create("viewer","viewer","disposable-browser-test")])
        with TestClient(app,base_url="http://localhost:8502") as c:
            self.assertEqual(c.get("/api/v1/research").status_code,401)
            self.assertEqual(c.get("/api/v1/historical").status_code,401)
            self.assertEqual(c.get("/api/v1/historical/daily").status_code,401)
            c.post("/api/v1/auth/login",json=dict(username="viewer",password="disposable-browser-test"),headers={"Origin":"http://localhost:8502"})
            self.assertEqual(c.get("/api/v1/research").json()["rows"][0]["metrics"]["brier"],.2)
            self.assertEqual(c.get("/api/v1/historical").json()["total"],1)
            self.assertEqual(c.get("/api/v1/historical?team=ZZZ").json()["total"],0)
            self.assertFalse(c.get("/api/v1/historical?season=../../secret").json()["available"])
            self.assertEqual(c.get("/api/v1/historical?limit=101").status_code,422)
            daily=c.get("/api/v1/historical/daily").json()
            self.assertEqual(daily["scope"],"backtest")
            self.assertEqual(daily["records"][0]["probability"],.7)
            self.assertEqual(daily["records"][0]["margin"],5)
            self.assertEqual(daily["records"][0]["predicted_total"],200)
            self.assertNotIn("predictors",daily["records"][0])
            self.assertIsNone(c.get("/api/v1/historical/daily?role=challenger").json()["records"][0]["margin"])
            self.assertEqual(c.get("/api/v1/historical/daily?team=ZZZ").json()["records"],[])
            self.assertFalse(c.get("/api/v1/historical/daily?season=../../secret").json()["available"])
            self.assertEqual(c.get("/api/v1/historical/daily?role=other").status_code,422)
        p=self.f.dest.parent/"research.json"
        p.write_text(p.read_text().replace("0.2","0.9"))
        self.assertIsNone(ResearchArchive(p.parent).evaluation())

    def test_future_preview_not_in_prospective_history(self):
        blob=json.loads(self.f.dest.read_text())["payload"]
        orig=next(g for g in blob["games"] if g["id"]==self.f.upcoming)
        future=dict(orig,id="nba:game:preview",date="2026-12-31",
                    scheduled_start_utc="2026-12-31T23:00:00Z",forecast=None,advance_preview=orig["forecast"])
        blob["games"].append(future)
        fixture.export.publish(self.f.dest,blob)
        self.assertIsNotNone(self.live.matchup(future["id"]).game.advance_preview)
        self.assertIsNone(self.live.matchup(future["id"]).game.forecast)
        self.assertEqual(len(self.live.analytics_history()),4)
        stale=LiveProvider(self.f.dest,lambda:fixture.NOW+timedelta(hours=1))
        self.assertIsNotNone(stale.matchup(future["id"]).game.advance_preview)
        next_day=LiveProvider(self.f.dest,lambda:fixture.NOW+timedelta(days=1))
        self.assertIsNotNone(next_day.matchup(future["id"]).game.advance_preview)
        blob["games"].append(dict(future,id="nba:game:outside",date="2027-04-07",
                                  scheduled_start_utc="2027-04-07T23:00:00Z"))
        fixture.export.publish(self.f.dest,blob)
        self.assertIsNone(self.live.matchup("nba:game:outside").game.advance_preview)
        after_tipoff=LiveProvider(self.f.dest,lambda:fixture.NOW+timedelta(days=3))
        self.assertIsNone(after_tipoff.matchup(future["id"]).game.advance_preview)

class SeasonSearchTests(unittest.TestCase):
    def test_holdout_search_before_pagination(self):
        from unittest.mock import patch
        archive=ResearchArchive(Path("."))
        def game(i):
            return dict(id=str(i),date=f"2025-11-{i:02d}",home={"team":{"name":"Hawks","abbreviation":"ATL"}},
                away={"team":{"name":"Celtics","abbreviation":"BOS"}},home_score=100+i,away_score=99,
                holdout={"champion_home_win":.6,"champion_margin":4})
        value=dict(contract="historical-v1",season="2025-26",games=[game(i) for i in range(1,29)])
        with patch.object(ResearchArchive,"read",return_value=value):
            result=archive.games("2025-26","BOS",0,1,"hawks bos","2025-11-04","2025-11-27",125,225)
            self.assertEqual(result["total"],2)
            self.assertEqual(result["games"][0]["id"],"27")
            self.assertEqual(len(archive.daily_predictions("2025-26","","champion")["records"]),28)

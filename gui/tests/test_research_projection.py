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
        games=[dict(id="nba:game:test",date="2024-10-29",home=side(fixture.H),away=side(fixture.A),home_score=100,away_score=90)]))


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
            c.post("/api/v1/auth/login",json=dict(username="viewer",password="disposable-browser-test"),headers={"Origin":"http://localhost:8502"})
            self.assertEqual(c.get("/api/v1/research").json()["rows"][0]["metrics"]["brier"],.2)
            self.assertEqual(c.get("/api/v1/historical").json()["total"],1)
            self.assertEqual(c.get("/api/v1/historical?team=ZZZ").json()["total"],0)
            self.assertFalse(c.get("/api/v1/historical?season=../../secret").json()["available"])
            self.assertEqual(c.get("/api/v1/historical?limit=101").status_code,422)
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
        self.assertIsNone(next_day.matchup(future["id"]).game.advance_preview)

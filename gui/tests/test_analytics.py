"""Offline regressions for Phase 5B; no database or real models."""
from datetime import date, timedelta
import math
import unittest

from fastapi.testclient import TestClient

from nba_lab_gui.analytics import calibration, history, performance, score, timing
from nba_lab_gui.app import create_app
from nba_lab_gui.auth import Account
from nba_lab_gui.providers import SyntheticProvider, UnavailableLiveProvider

DAY = date(2026, 12, 29)
ORIGIN = "http://127.0.0.1:8502"
PASSWORD = "offline-test-only-secret"


class AnalyticsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.provider = SyntheticProvider(DAY)
        cls.records = cls.provider.analytics_history()

    def test_history_repeatable_paired_and_matches_phase5a(self):
        self.assertEqual(self.records, SyntheticProvider(DAY).analytics_history())
        self.assertNotEqual(self.records, SyntheticProvider(DAY, seed=7).analytics_history())
        self.assertEqual(len(self.records), (56+2)*8*2)
        pairs = {}
        for r in self.records:
            pairs.setdefault(r.game_id, []).append(r)
            if r.forecast is not None:
                self.assertEqual(r.forecast.model_version,r.model_version)
                self.assertLess(r.forecast.created_at_utc,r.scheduled_start_utc)
        for a,b in pairs.values():
            self.assertNotEqual(a.model_version,b.model_version)
            self.assertEqual((a.home,a.away,a.home_score,a.away_score,a.status,a.actual_start_utc),
                             (b.home,b.away,b.home_score,b.away_score,b.status,b.actual_start_utc))
        for g in self.provider.snapshot().games:
            original = pairs[g.id][0]
            self.assertEqual(original.forecast,g.forecast)
            self.assertEqual(original.home_score,g.home_score)

    def test_metric_arithmetic_and_empty(self):
        r = next(r for r in self.records if timing(r)=="actual_verified")
        f = r.forecast.model_copy(update={"home_win_probability":.8,"home_margin":5.,"total":220.,
            "margin_interval_80":(-2.,12.),"total_interval_80":(210.,230.)})
        one = r.model_copy(update={"forecast":f,"home_score":113,"away_score":107})
        two = r.model_copy(update={"forecast":f.model_copy(update={"home_win_probability":.3}),
                                   "home_score":100,"away_score":110})
        m = score((one,two))
        self.assertEqual(m.n,2)
        self.assertEqual(m.accuracy,1)
        self.assertAlmostEqual(m.brier,(.2**2+.3**2)/2)
        self.assertAlmostEqual(m.log_loss,-(math.log(.8)+math.log(.7))/2)
        self.assertEqual(m.roc_auc,1.)
        self.assertAlmostEqual(m.ece,.25)
        self.assertIsNone(score((one,)).roc_auc)
        self.assertAlmostEqual(m.margin_mae,8.)
        self.assertAlmostEqual(m.margin_rmse,math.sqrt(113))
        self.assertAlmostEqual(m.margin_bias,7.)
        self.assertEqual(m.total_mae,5.)
        self.assertEqual(m.total_coverage_80,1.)
        self.assertEqual(m.margin_coverage_80,.5)
        self.assertEqual(score(()).n,0)
        self.assertIsNone(score(()).accuracy)
        bins=calibration((one,two))
        self.assertEqual(sum(b.n for b in bins),2)
        self.assertEqual(bins[8].observed_rate,1)
        self.assertEqual(bins[3].observed_rate,0)
        self.assertIsNone(bins[0].mean_probability)

    def test_timing_strict_and_nonpooled(self):
        r = next(r for r in self.records if timing(r)=="actual_verified")
        schedule = r.model_copy(update={"actual_start_utc":None})
        self.assertEqual(timing(schedule),"schedule_only")
        with self.assertRaises(ValueError):
            score((r,schedule))
        late = r.model_copy(update={"forecast":r.forecast.model_copy(update={
            "created_at_utc":r.scheduled_start_utc-timedelta(minutes=15)})})
        self.assertEqual(timing(late),"excluded")
        early_actual = r.model_copy(update={"actual_start_utc":r.forecast.created_at_utc})
        self.assertEqual(timing(early_actual),"excluded")
        self.assertEqual(timing(r.model_copy(update={"status":"postponed"})),"excluded")
        self.assertEqual(timing(r.model_copy(update={"status":"scheduled"})),"pending")

    def test_performance_windows_and_drift(self):
        a = performance(self.provider,28,"actual_verified")
        b = performance(self.provider,28,"schedule_only")
        for model,other in zip(a.models,b.models):
            self.assertEqual(model.metrics.n,112)
            self.assertEqual(other.metrics.n,112)
            self.assertEqual(sum(bin.n for bin in model.calibration),model.metrics.n)
            self.assertEqual(len(model.rolling),28)
            self.assertEqual(model.rolling[-1].metrics.n,28)
            self.assertEqual(model.drift.recent.n,28)
            self.assertEqual(model.drift.baseline.n,84)
            self.assertAlmostEqual(model.drift.brier_delta,model.drift.recent.brier-model.drift.baseline.brier)
        self.assertEqual(len(history(self.provider,7).entries),(7+1)*8*2)

    def test_all_unavailable_scenarios_do_not_fabricate_history(self):
        for provider in [UnavailableLiveProvider(DAY),*(SyntheticProvider(DAY,scenario=s)
                for s in ("stale","unavailable","missing-model","empty"))]:
            with self.subTest(scenario=provider.snapshot().scenario):
                self.assertFalse(history(provider,7).available)
                self.assertFalse(history(provider,7).entries)
                self.assertFalse(performance(provider,7,"actual_verified").models)


class AnalyticsApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.accounts=[Account.create("admin","admin",PASSWORD),Account.create("viewer","viewer",PASSWORD)]
        cls.provider=SyntheticProvider(DAY)

    def setUp(self):
        self.client=TestClient(create_app(self.provider,self.accounts),base_url=ORIGIN)

    def tearDown(self):
        self.client.close()

    def login(self, name):
        self.assertEqual(self.client.post("/api/v1/auth/login",json={"username":name,"password":PASSWORD},
                                        headers={"Origin":ORIGIN}).status_code,200)

    def action(self, action, target, revision, origin=ORIGIN):
        return self.client.post("/api/v1/registry/actions",json={"action":action,"target":target,"expected_revision":revision},
                                headers={"Origin":origin})

    def test_auth_query_validation_and_viewer_forbidden(self):
        for path in ("/history","/performance","/registry"):
            self.assertEqual(self.client.get("/api/v1"+path).status_code,401)
        self.login("viewer")
        self.assertEqual(self.client.get("/api/v1/history?days=6").status_code,422)
        self.assertEqual(self.client.get("/api/v1/performance?timing=all").status_code,422)
        for path in ("/history?days=7","/performance?days=7","/registry"):
            result=self.client.get("/api/v1"+path)
            self.assertEqual(result.status_code,200)
            self.assertEqual(result.json()["contract_version"],"analytics-v1")
        self.assertEqual(self.action("promote","demo-model-0.2",0).status_code,403)

    def test_rehearsal_revision_rollback_and_immutable_predictions(self):
        self.login("admin")
        before=self.client.get("/api/v1/history?days=7").json()
        self.assertEqual(self.action("promote","demo-model-0.2",0,"https://foreign.example").status_code,403)
        self.assertEqual(self.action("promote","real-model",0).status_code,409)
        promoted=self.action("promote","demo-model-0.2",0).json()
        self.assertEqual(promoted["preview_champion"],"demo-model-0.2")
        self.assertEqual(promoted["rollback_target"],"demo-model-0.1")
        self.assertEqual(self.action("rollback","demo-model-0.1",0).status_code,409)
        planned=self.action("retrain_plan","demo-model-0.2",1).json()
        self.assertEqual(planned["preview_champion"],"demo-model-0.2")
        self.assertEqual(planned["events"][0]["action"],"retrain_plan")
        rolled=self.action("rollback","demo-model-0.1",2).json()
        self.assertEqual(rolled["preview_champion"],"demo-model-0.1")
        self.assertIsNone(rolled["rollback_target"])
        self.assertEqual(rolled["revision"],3)
        self.assertEqual(self.client.get("/api/v1/history?days=7").json(),before)
        self.assertFalse(self.client.get("/api/v1/admin/status").json()["training_enabled"])
        with TestClient(create_app(self.provider,self.accounts),base_url=ORIGIN) as fresh:
            fresh.post("/api/v1/auth/login",json={"username":"admin","password":PASSWORD},headers={"Origin":ORIGIN})
            self.assertEqual(fresh.get("/api/v1/registry").json()["revision"],0)

    def test_live_registry_action_refused(self):
        with TestClient(create_app(UnavailableLiveProvider(DAY),self.accounts),base_url=ORIGIN) as client:
            client.post("/api/v1/auth/login",json={"username":"admin","password":PASSWORD},headers={"Origin":ORIGIN})
            for path in ("/history","/performance","/registry"):
                self.assertFalse(client.get("/api/v1"+path).json()["available"])
            r=client.post("/api/v1/registry/actions",json={"action":"promote","target":"demo-model-0.2","expected_revision":0},headers={"Origin":ORIGIN})
            self.assertEqual(r.status_code,409)


if __name__=="__main__":
    unittest.main()

from datetime import date, timedelta
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from nba_lab_gui.app import create_app
from nba_lab_gui.auth import Account
from nba_lab_gui.providers import SyntheticProvider, UnavailableLiveProvider

DAY = date(2026, 12, 29)
ORIGIN = "http://127.0.0.1:8502"
PASSWORD = "offline-test-only-secret"


class ProviderTests(unittest.TestCase):
    def test_deterministic_snapshot_and_schedule(self):
        a = SyntheticProvider(DAY).snapshot()
        self.assertEqual(a, SyntheticProvider(DAY).snapshot())
        self.assertNotEqual(a, SyntheticProvider(DAY, seed=17).snapshot())
        self.assertEqual(len(a.teams), 30)
        self.assertEqual(len(a.games), 24)
        self.assertEqual(len({g.id for g in a.games}), 24)
        for day in {g.date for g in a.games}:
            slate = [g for g in a.games if g.date == day]
            self.assertEqual(len({t.id for g in slate for t in (g.home,g.away)}),16)
        for g in a.games:
            self.assertNotEqual(g.home.id,g.away.id)
            self.assertIsNotNone(g.scheduled_start_utc.utcoffset())
            if g.forecast:
                self.assertLess(g.forecast.created_at_utc,g.scheduled_start_utc)
                self.assertLessEqual(g.forecast.created_at_utc,a.snapshot_at_utc)
            if g.status == "final":
                self.assertNotEqual(g.home_score,g.away_score)
            else:
                self.assertIsNone(g.home_score)
                self.assertIsNone(g.away_score)
        self.assertTrue(any(g.status=="final" and g.actual_start_utc is None for g in a.games))
        self.assertTrue(any(g.status=="postponed" and g.forecast is None for g in a.games))

    def test_failure_scenarios_and_no_fallback(self):
        for scenario in ("stale","missing-model","empty","unavailable"):
            with self.subTest(scenario=scenario):
                p = SyntheticProvider(DAY,scenario=scenario)
                s = p.snapshot()
                self.assertEqual(s.source,"synthetic")
                self.assertFalse(any(g.forecast for g in s.games))
                if scenario in ("empty","unavailable"):
                    self.assertFalse(s.games)
                if scenario=="stale":
                    self.assertEqual(s.status,"stale")
                    self.assertLess(s.snapshot_at_utc,SyntheticProvider(DAY).snapshot().snapshot_at_utc-timedelta(days=1))
        live = UnavailableLiveProvider(DAY)
        self.assertEqual(live.snapshot().source,"live")
        self.assertEqual(live.snapshot().status,"unavailable")
        self.assertFalse(live.snapshot().games)
        self.assertIsNone(live.matchup("demo:game:test"))

    def test_matchup_matches_snapshot_and_form_arithmetic(self):
        p = SyntheticProvider(DAY)
        game = p.snapshot().games[9]
        m = p.matchup(game.id)
        self.assertEqual(m.game,game)
        self.assertEqual(m.source,"synthetic")
        for form in (m.home_form,m.away_form):
            self.assertAlmostEqual(form.offensive_rating-form.defensive_rating,form.net_rating)
            self.assertEqual(len(form.last5),5)
        self.assertEqual(len(m.home_players),5)
        self.assertTrue(all(p.id.startswith("demo:player:") for p in m.away_players))
        self.assertIsNone(p.matchup("absent"))


class ApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.accounts = [Account.create("admin","admin",PASSWORD),Account.create("viewer","viewer",PASSWORD)]

    def setUp(self):
        self.provider = SyntheticProvider(DAY)
        self.client = TestClient(create_app(self.provider,self.accounts),base_url=ORIGIN)

    def tearDown(self):
        self.client.close()

    def login(self, name="viewer"):
        return self.client.post("/api/v1/auth/login",json={"username":name,"password":PASSWORD},headers={"Origin":ORIGIN})

    def test_protected_endpoints_and_role(self):
        for path in ("/snapshot","/auth/session","/matchups/anything","/admin/status"):
            self.assertEqual(self.client.get("/api/v1"+path).status_code,401)
        r = self.login()
        self.assertEqual(r.status_code,200)
        cookie = r.headers["set-cookie"]
        self.assertIn("HttpOnly",cookie)
        self.assertIn("SameSite=strict",cookie)
        self.assertEqual(self.client.get("/api/v1/admin/status").status_code,403)
        self.assertEqual(self.login("admin").status_code,200)
        self.assertFalse(self.client.get("/api/v1/admin/status").json()["database_used"])

    def test_snapshot_matchup_and_security_headers(self):
        self.login()
        r = self.client.get("/api/v1/snapshot")
        self.assertEqual(r.status_code,200)
        self.assertEqual(r.headers["cache-control"],"no-store")
        self.assertIn("frame-ancestors 'none'",r.headers["content-security-policy"])
        self.assertEqual(r.json()["contract_version"],"gui-v1")
        self.assertEqual(r.json()["source"],"synthetic")
        game = r.json()["games"][0]
        self.assertEqual(self.client.get("/api/v1/matchups/"+game["id"]).json()["game"],game)
        self.assertEqual(self.client.get("/api/v1/matchups/absent").status_code,404)

    def test_request_origin_host_and_logout(self):
        self.assertEqual(self.client.get("/api/v1/snapshot",headers={"Host":"other.example"}).status_code,400)
        self.assertEqual(self.client.post("/api/v1/auth/login",json={"username":"admin","password":PASSWORD}).status_code,403)
        self.assertEqual(self.client.post("/api/v1/auth/login",json={"username":"admin","password":PASSWORD},headers={"Origin":"https://evil.example"}).status_code,403)
        self.login()
        self.assertEqual(self.client.post("/api/v1/auth/logout",json={},headers={"Origin":"http://localhost:8502"}).status_code,403)
        cookie = self.client.cookies.get("nba_lab_demo_session")
        self.assertEqual(self.client.post("/api/v1/auth/logout",json={},headers={"Origin":ORIGIN}).status_code,204)
        self.assertEqual(self.client.get("/api/v1/snapshot",headers={"Cookie":f"nba_lab_demo_session={cookie}"}).status_code,401)

    def test_bad_credentials_throttled_and_oversize_rejected(self):
        for _ in range(5):
            self.assertEqual(self.client.post("/api/v1/auth/login",json={"username":"not-an-account","password":"wrong"},headers={"Origin":ORIGIN}).status_code,401)
        self.assertEqual(self.login().status_code,429)
        self.assertEqual(self.client.post("/api/v1/auth/login",content=b"x"*5000,headers={"Origin":ORIGIN}).status_code,413)

    def test_expiry_rejects_old_session(self):
        with TestClient(create_app(self.provider,self.accounts,ttl=1),base_url=ORIGIN) as client:
            with patch("nba_lab_gui.auth.time.monotonic",return_value=1):
                self.assertEqual(client.post("/api/v1/auth/login",json={"username":"viewer","password":PASSWORD},headers={"Origin":ORIGIN}).status_code,200)
            with patch("nba_lab_gui.auth.time.monotonic",return_value=3):
                self.assertEqual(client.get("/api/v1/snapshot").status_code,401)

    def test_live_api_has_no_demo_data(self):
        with TestClient(create_app(UnavailableLiveProvider(DAY),self.accounts),base_url=ORIGIN) as client:
            client.post("/api/v1/auth/login",json={"username":"viewer","password":PASSWORD},headers={"Origin":ORIGIN})
            response=client.get("/api/v1/snapshot").json()
            self.assertEqual(response["source"],"live")
            self.assertEqual(response["status"],"unavailable")
            self.assertEqual(response["games"],[])


if __name__ == "__main__":
    unittest.main()

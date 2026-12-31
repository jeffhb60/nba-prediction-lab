"""Phase 5C: entirely offline private state, account lifecycle and TLS contract."""
from contextlib import closing
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import os
import unittest

from fastapi.testclient import TestClient

from nba_lab_gui.app import create_app
from nba_lab_gui.provider_factory import build_provider
from nba_lab_gui.state import Settings, StateStore

DAY = date(2026, 12, 29)
PASSWORD = "disposable-test-password"
HTTPS = "https://localhost:8502"


class StateTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.store = StateStore(self.root / "state", create=True)
        self.store.add("admin", "admin", PASSWORD)
        self.store.add("viewer", "viewer", PASSWORD)

    def client(self, *, secure=True):
        origin = HTTPS if secure else "http://localhost:8502"
        return TestClient(create_app(build_provider(Settings(), DAY), [],
                                     state=self.store, secure=secure), base_url=origin)

    def login(self, client, name="admin", password=PASSWORD):
        return client.post("/api/v1/auth/login", json={"username": name, "password": password},
                           headers={"Origin": str(client.base_url).rstrip("/")})

    def test_restart_settings_backup_and_no_overwrite(self):
        self.store.configure(Settings(seed=17, date=DAY, provider="live"))
        reopened = StateStore(self.store.directory)
        self.assertEqual(reopened.settings().seed, 17)
        self.assertEqual(reopened.settings().date, DAY)
        self.assertTrue(reopened.get("admin").matches(PASSWORD))
        destination = self.root / "backup" / "copy.sqlite3"
        self.store.backup(destination)
        with self.assertRaises(FileExistsError):
            self.store.backup(destination)
        import sqlite3
        with closing(sqlite3.connect(destination)) as conn:
            self.assertEqual(conn.execute("PRAGMA quick_check").fetchone()[0], "ok")
            self.assertEqual(conn.execute("SELECT count(*) FROM accounts").fetchone()[0], 2)
        self.assertNotIn(PASSWORD.encode(), self.store.path.read_bytes())

    def test_last_admin_and_invalid_account(self):
        for kwargs in ({"enabled": False}, {"role": "viewer"}):
            with self.assertRaises(ValueError):
                self.store.change("admin", **kwargs)
        with self.assertRaises(ValueError):
            self.store.add("admin", "viewer", PASSWORD)
        with self.assertRaises(ValueError):
            self.store.add("bad name", "viewer", PASSWORD)
        with self.assertRaises(ValueError):
            self.store.add("test", "unknown", PASSWORD)
        self.store.add("other", "admin", PASSWORD)
        self.store.change("admin", enabled=False)
        self.assertIsNone(self.store.get("admin"))

    def test_revocation_password_role_disable_and_restart(self):
        with self.client() as client:
            self.assertEqual(self.login(client, "viewer").status_code, 200)
            self.store.change("viewer", role="admin")
            self.assertEqual(client.get("/api/v1/snapshot").status_code, 401)
            self.assertEqual(self.login(client, "viewer").status_code, 200)
            self.store.change("viewer", password="different-test-password")
            self.assertEqual(client.get("/api/v1/snapshot").status_code, 401)
            self.assertEqual(self.login(client, "viewer", "different-test-password").status_code, 200)
            self.store.change("viewer", enabled=False)
            self.store.change("viewer", enabled=True)
            self.assertEqual(client.get("/api/v1/snapshot").status_code, 401)
            self.assertEqual(self.login(client).status_code, 200)
            token = client.cookies.get("nba_lab_demo_session")
        with self.client() as restarted:
            self.assertEqual(restarted.get("/api/v1/snapshot",
                headers={"Cookie": f"nba_lab_demo_session={token}"}).status_code, 401)
            self.assertEqual(self.login(restarted).status_code, 200)

    def test_tls_origin_roles_audit_and_anonymous_health(self):
        with self.client() as client:
            self.assertEqual(client.get("/healthz").json(), {"status": "ok"})
            self.assertEqual(client.get("/api/v1/admin/accounts").status_code, 401)
            self.assertEqual(self.login(client, "viewer").status_code, 200)
            for route in ("accounts", "audit", "status"):
                self.assertEqual(client.get("/api/v1/admin/" + route).status_code, 403)
            response = self.login(client)
            self.assertEqual(response.status_code, 200)
            self.assertIn("Secure", response.headers["set-cookie"])
            self.assertEqual(response.json()["account_storage"], "sqlite")
            self.assertTrue(response.json()["secure_transport"])
            accounts = client.get("/api/v1/admin/accounts").json()
            self.assertEqual(set(accounts[0]), {"username", "role", "enabled"})
            self.assertEqual(client.post("/api/v1/auth/logout", json={},
                headers={"Origin": "http://localhost:8502"}).status_code, 403)
            self.assertEqual(client.get("http://localhost:8502/healthz").status_code, 400)
            self.assertEqual(client.post("/api/v1/auth/logout", json={},
                headers={"Origin": HTTPS}).status_code, 204)
        events = StateStore(self.store.directory).events()
        self.assertTrue(any(e["action"] == "auth.logout" for e in events))
        self.assertNotIn(PASSWORD, json.dumps(events))

    def test_live_remains_unavailable(self):
        from unittest.mock import patch
        with patch.dict(os.environ, {"NBA_LAB_LIVE_PROJECTION": str(self.root / "missing.json")}):
            provider = build_provider(Settings(provider="live"), DAY)
        self.assertEqual(provider.snapshot().source, "live")
        self.assertEqual(provider.snapshot().status, "unavailable")
        self.assertFalse(provider.snapshot().games)

    @unittest.skipIf(os.name == "nt", "POSIX permission checks")
    def test_refuses_open_permissions(self):
        self.store.path.chmod(0o644)
        with self.assertRaises(ValueError):
            StateStore(self.store.directory)


if __name__ == "__main__":
    unittest.main()

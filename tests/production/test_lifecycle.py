"""Synthetic, local-only lifecycle validation."""
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import sqlite3
import unittest
from unittest.mock import patch

from nba_prediction_lab.production import lifecycle as lc
from tests import fixtures


VERSION = "season-2025-26-0123456789abcdef"


class InventoryTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.folder = self.root / lc.STORE / VERSION
        self.folder.mkdir(parents=True)
        (self.folder / "model.joblib").write_bytes(b"not a pickle")
        self.manifest = dict(version=VERSION, scope="offline_candidate", features=["missing"],
                             sources={"cutoff": "2026-04-12"}, recipes={},
                             model_sha256=lc.checksum(self.folder / "model.joblib"),
                             decision=dict(official_status="INVESTIGATE", margin="conditional",
                                           deployment_approved=False, automatic_promotion=False))
        self.write(self.folder / "manifest.json", self.manifest)
        self.write(self.folder / "monitoring.json", {"scope": "predecessor only"})
        self.entry = dict(status="verified_offline",
                          manifest_sha256=lc.checksum(self.folder / "manifest.json"),
                          monitoring_sha256=lc.checksum(self.folder / "monitoring.json"))
        self.write(self.root / lc.STORE / "registry.json", dict(schema=1, candidates={VERSION: self.entry}))
        self.write(self.root / lc.REPORT, self.manifest)
        self.ready = dict(self.entry, version=VERSION, decision=self.manifest["decision"],
                          cutoff="2026-04-12", synthetic_probes=[{}] * 5)
        self.write(self.root / lc.READY, self.ready)

    def write(self, path, data):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data), encoding="utf-8")

    def bytes(self):
        return {p.relative_to(self.root): p.read_bytes() for p in self.root.rglob("*") if p.is_file()}

    def test_inventory_readonly_without_deserializing_model(self):
        before = self.bytes()
        result = lc.inventory(self.root)
        self.assertEqual(result["configured_local_candidate"], VERSION)
        self.assertFalse(result["model_loaded"])
        self.assertFalse(result["deployment_approved"])
        self.assertEqual(self.bytes(), before)

    def test_tamper_each_artifact_refused(self):
        for file in ("model.joblib", "manifest.json", "monitoring.json"):
            with self.subTest(file=file):
                path = self.folder / file
                old = path.read_bytes()
                path.write_bytes(old + b"x")
                with self.assertRaisesRegex(lc.ReviewBlocked, "checksum mismatch"):
                    lc.inventory(self.root)
                path.write_bytes(old)

    def test_inconsistent_readiness_and_invalid_identity_refused(self):
        self.write(self.root / lc.READY, dict(self.ready, version="other"))
        with self.assertRaisesRegex(lc.ReviewBlocked, "readiness"):
            lc.inventory(self.root)
        self.write(self.root / lc.STORE / "registry.json", dict(schema=1, candidates={"../x": self.entry}))
        with self.assertRaisesRegex(lc.ReviewBlocked, "identity"):
            lc.inventory(self.root)

    def test_staged_only_does_not_select_candidate(self):
        (self.root / lc.REPORT).unlink()
        (self.root / lc.READY).unlink()
        self.write(self.root / lc.STORE / "registry.json",
                   dict(schema=1, candidates={VERSION: dict(self.entry, status="staged")}))
        self.assertIsNone(lc.inventory(self.root)["configured_local_candidate"])

    def test_ledger_missing_and_readonly_connection(self):
        path = self.root / lc.LEDGER
        with self.assertRaises(lc.ReviewBlocked):
            lc.file_path(self.root, lc.LEDGER)
        self.assertFalse(path.exists())
        path.parent.mkdir(parents=True)
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("PRAGMA user_version=1")
            db.execute("CREATE TABLE example (id INTEGER)")
        before = path.read_bytes()
        with lc.read_connection(path) as db:
            with self.assertRaises(sqlite3.OperationalError):
                db.execute("INSERT INTO example VALUES (1)")
        self.assertEqual(path.read_bytes(), before)

    @unittest.skipUnless(fixtures.READY, "Install requirements-modeling.txt")
    def test_review_separates_timing_and_refuses_conflicting_provenance(self):
        from datetime import timedelta
        from nba_prediction_lab.operational import contract as c
        from nba_prediction_lab.operational.ledger import Ledger, digest
        from tests.operational.test_operational_forecasting import CLOCK, row, normalize, estimates

        ledger = Ledger(self.root / lc.LEDGER)
        model = dict(version=VERSION, model_sha256=self.manifest["model_sha256"],
                     manifest_sha256=self.entry["manifest_sha256"],
                     schema_sha256=digest(self.manifest["features"]),
                     feature_columns=self.manifest["features"], recipe={})
        # Two legitimate prospective records; do not insert a retrospective prediction.
        for i, (gid, home, away) in enumerate((("nba:game:0022699991", "nba:team:1", "nba:team:2"),
                                               ("nba:game:0022699992", "nba:team:3", "nba:team:4"))):
            fixtures_ = normalize([row(gid, home=home, away=away)])
            receipt = dict(season=c.LIVE, cutoff=c.day(CLOCK), schedule_observed_at=c.stamp(CLOCK),
                           capture_finished=c.stamp(CLOCK), schedule_digest=digest(fixtures_),
                           eligible_fixtures=fixtures_, model=model)
            sid = ledger.snapshot(receipt)
            ledger.issue(list(fixtures_.values()), {gid: estimates()}, {gid: {"missing": None}},
                         model, sid, c.day(CLOCK), lambda: CLOCK)
        at = CLOCK + timedelta(days=1)
        finals = normalize([row("nba:game:0022699991", home="nba:team:1", away="nba:team:2",
                                state="final", observed=at),
                            dict(row("nba:game:0022699992", home="nba:team:3", away="nba:team:4",
                                     state="final", observed=at), actual_start_utc=None)], at)
        sid = ledger.snapshot(dict(schedule_observed_at=c.stamp(at), schedule_digest=digest(finals)))
        ledger.reconcile(finals, set(finals), sid, lambda: at)
        before = self.bytes()
        report = lc.review(self.root)
        self.assertEqual(report["actual_verified"]["lifetime"]["games"], 1)
        self.assertEqual(report["schedule_only"]["lifetime"]["games"], 1)
        self.assertEqual(report["recommendation"], "COLLECT_MORE_VERIFIED_EVIDENCE")
        self.assertFalse(report["retraining_authorized"])
        self.assertEqual(self.bytes(), before)
        with patch.object(Ledger, "entries", return_value=([dict(model=dict(model, model_sha256="wrong"))], [])):
            with self.assertRaisesRegex(lc.ReviewBlocked, "provenance"):
                lc.review(self.root)

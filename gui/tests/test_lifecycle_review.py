"""Private lifecycle projection tests; disposable evidence only."""
from datetime import datetime, timedelta, timezone
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import sys
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from nba_lab_gui.app import create_app
from nba_lab_gui.auth import Account
from nba_lab_gui.lifecycle_review import report, validate
from nba_lab_gui.import_projection import import_batch
from nba_lab_gui.providers import SyntheticProvider
import test_live_projection as fixture

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import export_lifecycle as exporter

OLD = "season-2025-26-" + "a"*16
NEW = "retrain-" + "b"*64
NOW = datetime(2026,12,30,12,tzinfo=timezone.utc)


def scores(prob=.2):
    return {role:dict(home_win=dict(accuracy=.7, log_loss=.55, brier=prob, roc_auc=.72, ece=.08),
                     **{t:dict(mae=10, rmse=12, bias=-1, coverage80=.8, width80=25,
                               coverage95=.95, width95=40) for t in ("margin","total")})
            for role in ("champion","challenger")}


def pair(n):
    return dict(games=n,parent=scores() if n else {},candidate=scores(.19) if n else {})


def comparison():
    return dict(parent={"version":OLD},candidate={"version":NEW},deployment_approved=False,
                policy=dict(exporter.act.POLICY),eligible=False,blockers=["actual_verified: insufficient paired games"],
                retrospective=pair(120),prospective_actual_verified=pair(0),prospective_schedule_only=pair(40))


def document(now=NOW):
    return dict(contract="lifecycle-review-v1", captured_at_utc=now.isoformat(), original=OLD,active=OLD,
                deployment_approved=False,event_count=0,events=[],
                candidates=[dict(version=NEW,integrity="CHECKSUMS_MATCH",train_through="2026-11-01",
                    validation_first="2026-11-02",validation_last="2026-11-29",validation_games=120,
                    review_status="compared",comparison={k:v for k,v in comparison().items()
                    if k not in {"parent","candidate","deployment_approved"}})])


class LifecycleReviewTests(unittest.TestCase):
    def setUp(self):
        temp=TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.dest=self.root/"private"/"lifecycle.json"

    def test_fresh_stale_future_and_tampered(self):
        exporter.publish(self.dest,document())
        self.assertTrue(report(self.dest,NOW)["available"])
        self.assertFalse(report(self.dest,NOW)["stale"])
        self.assertTrue(report(self.dest,NOW+timedelta(hours=25))["stale"])
        self.assertFalse(report(self.dest,NOW-timedelta(seconds=1))["available"])
        self.dest.write_text(self.dest.read_text().replace("insufficient","sufficient"))
        self.assertFalse(report(self.dest,NOW)["available"])

    def test_validation_rejects_false_eligibility_and_incomplete_evidence(self):
        body=document()
        body["candidates"][0]["comparison"]["eligible"]=True
        body["candidates"][0]["comparison"]["blockers"]=[]
        self.assertIsNone(validate(body))
        body["candidates"][0]["comparison"]["prospective_actual_verified"]=pair(200)
        self.assertIsNotNone(validate(body))
        body["candidates"][0]["comparison"]["prospective_actual_verified"]["candidate"]["champion"]["margin"]["mae"]=99
        self.assertIsNone(validate(body))
        body=document()
        body["candidates"][0]["comparison"]["retrospective"]["parent"]["champion"]["margin"].pop("bias")
        self.assertIsNone(validate(body))
        body=document()
        body["candidates"][0]["arbitrary_command"]="cmd"
        self.assertIsNone(validate(body))

    def test_event_order_and_identity(self):
        body=document()
        body.update(active=NEW,event_count=1,events=[dict(sequence=1,action="promote",**{"from":OLD},
                                                         to=NEW,created_at_utc=NOW.isoformat())])
        self.assertIsNotNone(validate(body))
        body["events"][0]["sequence"]=2
        self.assertIsNone(validate(body))

    def test_admin_only_and_demo_isolation(self):
        f=fixture.LiveTests()
        f.setUp()
        self.addCleanup(f.doCleanups)
        live=f.project()
        exporter.publish(f.dest.parent/"lifecycle.json",document(datetime.now(timezone.utc)))
        accounts=[Account.create("viewer","viewer","disposable-browser-test"),
                  Account.create("admin","admin","disposable-admin-test")]
        def login(c,u,p):
            return c.post("/api/v1/auth/login",json=dict(username=u,password=p),
                          headers={"Origin":"http://localhost:8502"})
        for provider in (live,SyntheticProvider(fixture.NOW.date())):
            app=create_app(provider,accounts)
            with TestClient(app,base_url="http://localhost:8502") as c:
                path="/api/v1/admin/lifecycle"
                self.assertEqual(c.get(path).status_code,401)
                self.assertEqual(login(c,"viewer","disposable-browser-test").status_code,200)
                self.assertEqual(c.get(path).status_code,403)
                self.assertEqual(login(c,"admin","disposable-admin-test").status_code,200)
                self.assertEqual(c.get(path).json()["available"],provider is live)
                self.assertEqual(c.post(path,json={},headers={"Origin":"http://localhost:8502"}).status_code,405)
                action=dict(action="promote",target=NEW,expected_revision=0)
                if provider is live:
                    self.assertEqual(c.post("/api/v1/registry/actions",json=action,
                                           headers={"Origin":"http://localhost:8502"}).status_code,409)

    def test_publisher_preserves_review_across_daily_import_and_rejects_invalid(self):
        source=self.root/"source"
        destination=self.root/"target"
        destination.mkdir(mode=0o700)
        exporter.publish(source/"lifecycle.json",document())
        self.assertEqual(import_batch(source,destination),1)
        previous=(destination/"lifecycle.json").read_bytes()
        (source/"lifecycle.json").unlink()
        exporter.publish(source/"snapshot.json",dict(version="new"))
        self.assertEqual(import_batch(source,destination),1)
        self.assertEqual((destination/"lifecycle.json").read_bytes(),previous)
        exporter.publish(source/"lifecycle.json",dict(contract="other"))
        with self.assertRaises(ValueError):
            import_batch(source,destination)
        self.assertEqual((destination/"lifecycle.json").read_bytes(),previous)

    def test_export_no_model_comparison_without_selection_and_failed_comparison(self):
        c=document()["candidates"][0]
        inv=dict(configured_local_candidate=OLD,active_local_candidate=OLD,retraining_candidates=[
            dict(version=NEW,integrity="CHECKSUMS_MATCH",validation={k:c[k] for k in
                ("train_through","validation_first","validation_last","validation_games")})])
        with patch.object(exporter.lc,"inventory",return_value=inv), patch.object(exporter.act,"history",return_value=[]), \
             patch.object(exporter.act,"compare",return_value=comparison()) as compare:
            initial=exporter.review(self.root,now=NOW)
            compare.assert_not_called()
            self.assertEqual(initial["candidates"][0]["review_status"],"not_selected")
            reviewed=exporter.review(self.root,[NEW],NOW)
            self.assertIsNotNone(validate(reviewed))
            self.assertEqual(reviewed["candidates"][0]["comparison"]["prospective_schedule_only"]["games"],40)
            compare.side_effect=ValueError("private path")
            blocked=exporter.review(self.root,[NEW],NOW)
            self.assertEqual(blocked["candidates"][0]["review_status"],"blocked")
            self.assertIsNone(blocked["candidates"][0]["comparison"])
            self.assertNotIn("private path",str(blocked))
            with self.assertRaises(ValueError):
                exporter.review(self.root,["../wrong"],NOW)
        self.assertFalse((self.root/exporter.lc.LEDGER).exists())
        self.assertFalse((self.root/exporter.act.PRIVATE/"events").exists())

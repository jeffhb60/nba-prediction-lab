import hashlib
import json
import os
from datetime import date, datetime, timezone
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import daily
import daily_monitor as dm

# The publisher module and checksum reader need only the standard library.
sys.path.insert(0, str(daily.ROOT / "gui" / "backend"))
from nba_lab_gui import import_projection as publisher


class MonitorTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.now = datetime(2027, 1, 1, 15, 30, tzinfo=timezone.utc)

    def sample(self, **changes):
        row = dict(status="COMPLETE", scheduled=True, started_utc="2027-01-01T14:00:00+00:00",
                   finished_utc="2027-01-01T14:05:00+00:00", completed=["publisher", "gui"])
        row.update(changes)
        dm.write_json(self.root / "runs" / "01.json", row)
        dm.write_json(self.root / "latest.json", row)
        dm.write_json(self.root / "last_publication.json",
                      dict(expected_through="2026-12-31", published_utc=row["finished_utc"]))
        return dm.monitor(self.root, at="14:00", now=self.now)

    def test_history_retains_success_on_failure(self):
        first = dm.Journal(self.root)
        first.data["status"] = "COMPLETE"
        first.finish()
        second = dm.Journal(self.root)
        second.begin("refresh")
        second.data.update(status="BLOCKED", failed_step="refresh")
        second.finish()
        self.assertEqual([r["status"] for r in dm.records(self.root)], ["BLOCKED", "COMPLETE"])
        self.assertEqual(dm.monitor(self.root, now=self.now)["status"], "FAILED")

    def test_healthy_scheduled_and_current_publication(self):
        self.assertEqual(self.sample()["status"], "HEALTHY")

    def test_manual_execution_does_not_certify_schedule(self):
        self.assertEqual(self.sample(scheduled=False)["status"], "MISSED")

    def test_missed_schedule_and_stale_publication(self):
        result = self.sample(started_utc="2026-12-31T14:00:00+00:00",
                             finished_utc="2026-12-31T14:05:00+00:00")
        self.assertEqual(result["status"], "MISSED")
        # Prior-day watermark is also checked independently of schedule health.
        dm.write_json(self.root / "last_publication.json",
                      dict(expected_through="2026-12-30", published_utc="2026-12-31T14:05:00+00:00"))
        self.assertEqual(dm.monitor(self.root, at="14:00", now=self.now)["publication_status"], "STALE")

    def test_interrupted_vs_running(self):
        dm.Journal(self.root)
        self.assertEqual(dm.monitor(self.root, now=self.now)["status"], "INTERRUPTED")
        self.assertEqual(dm.monitor(self.root, now=self.now, locked=True)["status"], "RUNNING")

    def test_first_run_and_grace(self):
        self.assertEqual(dm.monitor(self.root, at="15:00", now=self.now)["status"], "AWAITING_FIRST_RUN")
        self.assertEqual(dm.monitor(self.root, at="14:00", now=self.now)["status"], "MISSED")

    def test_read_only_missing_history(self):
        missing = self.root / "missing"
        with patch.object(daily, "STATE", missing), patch.object(daily, "run") as run:
            self.assertEqual(daily.main(["--status"]), 0)
            self.assertEqual(daily.main(["--history", "2"]), 0)
            run.assert_not_called()
        self.assertFalse(missing.exists())


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.calls = []
        self.cycle = dict(status="LOCAL_CANDIDATE_CYCLE", performance_source_fresh=True,
                          deployment_approved=False, cutoff="2027-01-01", season="2026-27",
                          prior_games=1, snapshot_id="abc", performance=dict(counts={}))
    def execute(self, fail=None):
        def call(cmd, cwd, env):
            self.calls.append(cmd)
            self.assertNotEqual(cmd[0], "powershell.exe")
            self.assertNotIn("cycle", cmd)
            if cmd[-1] == "status":
                return dict(last_cycle=self.cycle)
            if cmd[-1] == "verify":
                return dict(status="VERIFIED_LOCAL_LEDGER")
            if cmd[-1] == "replay-season":
                return dict(status="REPLAYED_SEASON", season="2026-27", run_id="r",
                            cutoff="2027-01-01", prospective_predictions=0,
                            deployment_approved=False, eligible=1, replayed=1, cache_hit_days=1)
            if cmd[-1] == "--season-replay-only":
                dest = Path(cmd[cmd.index("--destination")+1])
                (dest / "season-2026-27.json").write_text(json.dumps(dict(payload=dict(
                    replay_run_id="r", replay_cutoff="2027-01-01"))))
                return dict(status="PUBLISHED_SEASON_REPLAY", run_id="r")
            if cmd[-1].endswith("snapshot.json"):
                if fail == "stale":
                    raise ValueError("Private details must not persist")
                Path(cmd[-1]).touch()
                return dict(status="PUBLISHED_GUI_PROJECTION")
            if cmd[-1] == "publisher":
                return dict(imported=2)
            return dict(status="HEALTHY")
        return daily.run(self.root, self.root, self.root / "missing-ca.json", call,
                         date(2027, 1, 1), publish="current", start_gui=True, recovery=True)

    def test_recovery_no_provider_or_forecast_mutation(self):
        result = self.execute()
        self.assertEqual(result["status"], "COMPLETE")
        self.assertEqual(result["forecasts_created"], 0)
        self.assertEqual(result["completed"][:2], ["local status", "verify"])
        self.assertEqual(dm.read_json(self.root / "last_publication.json")["imported"], 2)

    def test_recovery_requires_current_verified_cycle(self):
        self.cycle["cutoff"] = "2026-12-31"
        self.assertEqual(self.execute()["failed_step"], "recovery")
        self.assertEqual(len(self.calls), 1)

    def test_stale_export_never_publishes(self):
        dm.write_json(self.root / "last_publication.json", {"snapshot_id": "old"})
        result = self.execute(fail="stale")
        self.assertEqual(result["failed_step"], "live")
        self.assertNotIn("Private details", str(result))
        self.assertEqual(dm.read_json(self.root / "last_publication.json")["snapshot_id"], "old")


class PublisherTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.source = Path(temp.name) / "source"
        self.dest = Path(temp.name) / "destination"
        self.source.mkdir()
        self.dest.mkdir()
        for name in ("snapshot.json", "research.json"):
            self.document(self.dest / name, "old")
            self.document(self.source / name, "new")

    def document(self, path, version):
        body = dict(version=version)
        digest = hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        path.write_text(json.dumps(dict(payload=body, sha256=digest)))
        path.chmod(0o600)

    def value(self, name):
        return json.loads((self.dest / name).read_text())["payload"]["version"]

    def test_invalid_batch_keeps_previous_files(self):
        (self.source / "research.json").write_text("invalid")
        with self.assertRaises(ValueError):
            publisher.import_batch(self.source, self.dest)
        self.assertEqual(self.value("snapshot.json"), "old")
        self.assertEqual(self.value("research.json"), "old")

    def test_replace_failure_rolls_back_and_new_files_removed(self):
        self.document(self.source / "season-2026-27.json", "new")
        def fail(src, dst):
            if dst.name == "season-2026-27.json":
                raise OSError("simulated disk failure")
            os.replace(src, dst)
        with self.assertRaises(OSError):
            publisher.import_batch(self.source, self.dest, replace=fail)
        self.assertEqual(self.value("snapshot.json"), "old")
        self.assertEqual(self.value("research.json"), "old")
        self.assertFalse((self.dest / "season-2026-27.json").exists())

    def test_interrupted_batch_recovers_before_next_import(self):
        def interrupt(src, dst):
            if dst.name == "research.json":
                raise KeyboardInterrupt
            os.replace(src, dst)
        with self.assertRaises(KeyboardInterrupt):
            publisher.import_batch(self.source, self.dest, replace=interrupt)
        self.assertTrue((self.dest / publisher.TRANSACTION).exists())
        (self.source / "research.json").write_text("invalid")
        with self.assertRaises(ValueError):
            publisher.import_batch(self.source, self.dest)
        self.assertEqual(self.value("snapshot.json"), "old")
        self.assertEqual(self.value("research.json"), "old")
        self.assertFalse((self.dest / publisher.TRANSACTION).exists())

    def test_current_import_preserves_other_seasons(self):
        (self.source / "research.json").unlink()
        self.assertEqual(publisher.import_batch(self.source, self.dest), 1)
        self.assertEqual(self.value("snapshot.json"), "new")
        self.assertEqual(self.value("research.json"), "old")

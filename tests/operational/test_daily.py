import json
import unittest
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import daily


class DailyTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root / "hub.ps1").touch()
        (self.root / "ca.pem").touch()
        self.config = self.root / "config.json"
        self.config.write_text(json.dumps({"https_ca": str(self.root / "ca.pem")}))
        self.calls = []
        self.responses = [
            dict(gateway="running", database="running"),
            dict(status="COMPLETE", action="refresh", season_start=2026,
                 game_type="regular_season", steps=["update", "schedule", "sync"]),
            dict(status="VERIFIED", published=dict(progress=[dict(
                season="2026-27", game_type="regular_season", through_date="2026-12-31")])),
            dict(status="SCHEDULE_CONTRACT_PRESENT", season="2026-27"),
            dict(status="LOCAL_CANDIDATE_CYCLE", season="2026-27", cutoff="2027-01-01",
                 performance_source_fresh=True, deployment_approved=False,
                 forecasts_created=0, performance=dict(counts={"pending": 9}), snapshot_id="abc"),
            dict(status="VERIFIED_LOCAL_LEDGER"),
        ]

    def execute(self):
        def fake(cmd, cwd, env):
            self.assertEqual(env["NBA_HUB_CA_FILE"], str(self.root / "ca.pem"))
            self.assertNotIn("VIRTUAL_ENV", env)
            self.calls.append(cmd)
            return self.responses[len(self.calls)-1]
        return daily.run(self.root, self.root, self.config, fake, date(2027, 1, 1))

    def test_complete_year_boundary(self):
        result = self.execute()
        self.assertEqual(result["status"], "COMPLETE")
        self.assertEqual(self.calls[4][-2:], ["cycle", "--allow-local-candidate"])
        self.assertEqual(self.calls[5][-1], "verify")
        self.assertEqual(json.loads((self.root / "latest.json").read_text()), result)

    def test_stale_history_stops_before_cycle(self):
        self.responses[2]["published"]["progress"][0]["through_date"] = "2026-12-30"
        self.assertEqual(self.execute()["failed_step"], "published history")
        self.assertEqual(len(self.calls), 3)

    def test_denial_stops_without_retry(self):
        self.responses[1] = {"status": "BLOCKED"}
        self.assertEqual(self.execute()["failed_step"], "refresh")
        self.assertEqual(len(self.calls), 2)

    def test_blocked_cycle_is_failure(self):
        self.responses[4]["status"] = "BLOCKED"
        self.assertEqual(self.execute()["failed_step"], "cycle")
        self.assertEqual(len(self.calls), 5)

    def test_overlap_refused(self):
        with daily.exclusive(self.root), self.assertRaises(OSError):
            self.execute()
        self.assertFalse(self.calls)

    def test_plan_and_opt_in(self):
        with patch.object(daily, "run") as run:
            self.assertEqual(daily.main([]), 0)
            with self.assertRaises(SystemExit):
                daily.main(["--execute"])
            run.assert_not_called()

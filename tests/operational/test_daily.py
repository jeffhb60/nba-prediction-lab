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

    def publish(self, mode="current", fault=None, start_gui=False):
        self.responses[4]["prior_games"] = 490
        self.responses.append(dict(status="REPLAYED_SEASON", season="2026-27",
                                   cutoff="2027-01-01", prospective_predictions=0,
                                   deployment_approved=False, eligible=490, run_id="r",
                                   replayed=489 if fault == "coverage" else 490, cache_hit_days=66))

        def fake(cmd, cwd, env):
            self.calls.append(cmd)
            if len(self.calls) <= 7:
                return self.responses[len(self.calls)-1]
            if cmd[0] == "docker":
                if cmd[-1] == "gui":
                    self.assertEqual(cmd[1:6], ["compose", "-p", "nba-lab-live", "-f", "compose.yaml"])
                    for flag in ("--no-build", "--no-recreate", "--wait", "--pull", "never"):
                        self.assertIn(flag, cmd)
                    self.assertTrue(Path(env["GUI_PROJECTION_DIR"]).exists())
                    if fault == "gui":
                        raise ValueError("health timeout")
                    return {"status": "HEALTHY"}
                self.assertEqual(cmd[-1], "publisher")
                self.assertEqual(cwd, daily.ROOT / "gui")
                files = list(Path(env["GUI_PROJECTION_DIR"]).glob("*.json"))
                return {"imported": 1 if fault == "receipt" else len(files)}
            dest = Path(cmd[cmd.index("--destination")+1])
            if dest.name == "snapshot.json":
                if fault == "live":
                    raise ValueError("private details")
                dest.touch()
                return {"status": "PUBLISHED_GUI_PROJECTION"}
            self.staging = dest
            payload = dict(replay_run_id="wrong" if fault == "identity" else "r",
                           replay_cutoff="2027-01-01")
            (dest / "season-2026-27.json").write_text(json.dumps({"payload": payload}))
            if "--season-replay-only" in cmd:
                return dict(status="PUBLISHED_SEASON_REPLAY", run_id="r")
            (dest / "research.json").touch()
            (dest / "season-2025-26.json").touch()
            return dict(status="PUBLISHED_RESEARCH", seasons=["2025-26", "2026-27"])

        return daily.run(self.root, self.root, self.config, fake, date(2027, 1, 1), publish=mode, start_gui=start_gui)

    def test_current_publishes_two_documents(self):
        result = self.publish()
        self.assertEqual(result["imported"], 2)
        self.assertEqual(result["replayed"], 490)
        self.assertFalse(self.staging.exists())

    def test_full_includes_history(self):
        self.assertEqual(self.publish("full")["imported"], 4)

    def test_incomplete_replay_blocks_export(self):
        self.assertEqual(self.publish(fault="coverage")["failed_step"], "replay coverage")
        self.assertEqual(len(self.calls), 7)

    def test_wrong_replay_blocks_live(self):
        self.assertEqual(self.publish(fault="identity")["failed_step"], "replay identity")
        self.assertEqual(len(self.calls), 8)

    def test_failed_live_skips_docker(self):
        result = self.publish(fault="live")
        self.assertEqual(result["failed_step"], "live")
        self.assertNotIn("private details", str(result))
        self.assertFalse(self.staging.exists())
        self.assertEqual(len(self.calls), 9)

    def test_partial_import_is_failure(self):
        self.assertEqual(self.publish(fault="receipt")["failed_step"], "publisher")

    def test_docker_receipt_parser(self):
        with patch.object(daily.subprocess, "run") as child:
            child.return_value.stdout = b"Imported private projections: 2\r\n"
            self.assertEqual(daily.invoke(["docker"], self.root, {}), {"imported": 2})
            child.return_value.stdout = b"unexpected output"
            with self.assertRaises(ValueError):
                daily.invoke(["docker"], self.root, {})

    def test_gui_starts_after_publisher(self):
        result = self.publish(start_gui=True)
        self.assertEqual(result["status"], "COMPLETE")
        self.assertEqual(result["completed"][-2:], ["publisher", "gui"])
        self.assertEqual(result["gui"]["status"], "HEALTHY")
        self.assertFalse(self.staging.exists())

    def test_gui_failure_preserves_completed_import(self):
        result = self.publish(fault="gui", start_gui=True)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertEqual(result["failed_step"], "gui")
        self.assertEqual(result["imported"], 2)
        self.assertNotIn("gui", result["completed"])

    def test_import_failure_skips_gui(self):
        result = self.publish(fault="receipt", start_gui=True)
        self.assertEqual(result["failed_step"], "publisher")
        self.assertEqual(self.calls[-1][-1], "publisher")

    def test_gui_requires_publish(self):
        with patch.object(daily, "run") as run:
            with self.assertRaises(SystemExit):
                daily.main(["--start-gui"])
            run.assert_not_called()
        with self.assertRaises(ValueError):
            daily.run(self.root, self.root, self.config, start_gui=True)

    def test_compose_wait_receipt(self):
        with patch.object(daily.subprocess, "run") as child:
            child.return_value.stdout = b""
            self.assertEqual(daily.invoke(["docker", "compose", "up", "--wait", "gui"],
                                          self.root, {}), {"status": "HEALTHY"})
            self.assertTrue(child.call_args.kwargs["check"])
            child.side_effect = daily.subprocess.CalledProcessError(1, "docker")
            with self.assertRaises(daily.subprocess.CalledProcessError):
                daily.invoke(["docker", "compose", "up", "--wait", "gui"], self.root, {})

    def test_hub_child_uses_process_scoped_remote_signed(self):
        self.assertEqual(self.execute()["status"], "COMPLETE")
        prefix = ["powershell.exe", "-NoProfile", "-NonInteractive",
                  "-ExecutionPolicy", "RemoteSigned", "-File", str(self.root / "hub.ps1")]
        self.assertEqual(self.calls[:3], [
            prefix + ["start"], prefix + ["refresh", "--execute"], prefix + ["health"],
        ])
        self.assertFalse(any("-ExecutionPolicy" in cmd for cmd in self.calls[3:]))

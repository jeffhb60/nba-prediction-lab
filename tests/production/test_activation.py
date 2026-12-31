"""Synthetic Phase 7C activation and evidence safety."""
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from nba_prediction_lab.production import activation as act, lifecycle as lc, retraining as rt
from tests import fixtures

OLD = "season-2025-26-" + "a"*16
NEW = "retrain-" + "b"*64


class ActivationTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.baseline = ({}, {"version": OLD}, {})
        self.old = {"version": OLD}
        self.new = {"version": NEW}
        self.comparison = dict(eligible=True, blockers=[], candidate=self.new)

    def run_promotion(self):
        with patch.object(act, "original", return_value=self.baseline), patch.object(
                act, "compare", return_value=self.comparison):
            plan = act.proposal("promote", NEW, self.root)
            return act.apply("promote", plan["plan_id"], NEW, self.root)

    def test_plan_readonly_and_explicit_authorization(self):
        with patch.object(act, "original", return_value=self.baseline), patch.object(
                act, "compare", return_value=self.comparison):
            plan = act.proposal("promote", NEW, self.root)
            self.assertFalse((self.root / act.PRIVATE).exists())
            with self.assertRaises(lc.ReviewBlocked):
                act.apply("promote", "f"*64, NEW, self.root)
            self.assertEqual(act.history(self.root), [])
            self.comparison["eligible"] = False
            self.comparison["blockers"] = ["insufficient actual evidence"]
            with self.assertRaises(lc.ReviewBlocked):
                act.apply("promote", plan["plan_id"], NEW, self.root)
        self.assertIsNone(act.selected(self.root))

    def test_atomic_activation_and_rollback_preserve_history(self):
        self.run_promotion()
        self.assertEqual(act.selected(self.root), NEW)
        event_file = next((self.root / act.PRIVATE / "events").glob("*.json"))
        before = event_file.read_bytes()
        # Damaged active model does not prevent rollback to original.
        with patch.object(act, "original", return_value=self.baseline), patch.object(
                act, "lineage", return_value=self.old), patch.object(act, "load_staged", side_effect=ValueError):
            plan = act.proposal("rollback", root=self.root)
            act.apply("rollback", plan["plan_id"], root=self.root)
        self.assertEqual(act.selected(self.root), OLD)
        self.assertEqual(event_file.read_bytes(), before)
        self.assertEqual([r["action"] for r in act.history(self.root)], ["promote","rollback"])

    def test_failed_publication_and_busy_lock_leave_active_unchanged(self):
        with patch.object(act, "original", return_value=self.baseline), patch.object(
                act, "compare", return_value=self.comparison):
            plan = act.proposal("promote", NEW, self.root)
            with act.exclusive(self.root):
                with self.assertRaises(lc.ReviewBlocked):
                    act.apply("promote", plan["plan_id"], NEW, self.root)
            with patch.object(act.os, "replace", side_effect=OSError("synthetic")):
                with self.assertRaises(OSError):
                    act.apply("promote", plan["plan_id"], NEW, self.root)
        self.assertIsNone(act.selected(self.root))

    def test_history_tamper_never_falls_back(self):
        self.run_promotion()
        path = next((self.root / act.PRIVATE / "events").glob("*.json"))
        event = lc.read(path.parent, Path(path.name))
        event["to"] = OLD
        rt.write(path, event)
        with self.assertRaises(lc.ReviewBlocked):
            act.selected(self.root)

    def test_operational_selection_verifies_pinned_target(self):
        with patch.object(act, "original", return_value=self.baseline):
            self.assertEqual(act.operational_candidate(self.root), self.baseline)
        self.run_promotion()
        staged = ({}, {"version": NEW}, {})
        with patch.object(act, "original", return_value=self.baseline), patch.object(
                act, "load_staged", return_value=staged), patch.object(act, "lineage", return_value=self.new):
            self.assertEqual(act.operational_candidate(self.root), staged)
        with patch.object(act, "original", return_value=self.baseline), patch.object(
                act, "load_staged", return_value=staged), patch.object(act, "lineage", return_value=self.old):
            with self.assertRaises(lc.ReviewBlocked):
                act.operational_candidate(self.root)

    def test_thresholds_cannot_remove_prospective_requirement(self):
        with self.assertRaises(lc.ReviewBlocked):
            act.policy({"min_actual_verified": 0})
        with self.assertRaises(lc.ReviewBlocked):
            act.policy({"max_mae_increase": float("nan")})
        self.assertEqual(act.policy({"min_actual_verified": 300})["min_actual_verified"], 300)
        missing = dict(games=0, parent={}, candidate={})
        self.assertIn("actual_verified: insufficient paired games",
                      act.gates(missing, missing, act.policy()))

    def test_shadow_path_is_separate_and_rejects_traversal(self):
        self.assertNotEqual(act.shadow_path(self.root, NEW), self.root / lc.LEDGER)
        with self.assertRaises(lc.ReviewBlocked):
            act.shadow_path(self.root, "../escape")


@unittest.skipUnless(fixtures.READY, "Install modeling requirements")
class PairedTests(unittest.TestCase):
    def test_paired_metrics_calibration_intervals_and_regression_gate(self):
        import pandas as pd
        from tests.operational.test_operational_forecasting import estimates
        y = pd.DataFrame([dict(home_win=1, margin=10, total=210)], index=["a"])
        values = estimates()
        parent = y.join(pd.DataFrame([values], index=y.index))
        candidate = parent.copy()
        candidate["champion_home_win"] = .99
        result = act.pair_metrics(parent, candidate)
        self.assertEqual(result["games"], 1)
        self.assertIn("ece", result["candidate"]["champion"]["home_win"])
        self.assertIn("coverage95", result["candidate"]["champion"]["margin"])
        with self.assertRaises(lc.ReviewBlocked):
            act.pair_metrics(parent, candidate.rename(index={"a":"b"}))
        # Same metrics with sufficient synthetic counts; worsened probability blocks.
        result["games"] = 200
        result["candidate"]["champion"]["home_win"]["log_loss"] = 10
        self.assertTrue(act.gates(result, result, act.policy()))

    def test_prospective_actual_required_and_matches_predictors(self):
        from tests.operational.test_operational_forecasting import estimates
        fixture = dict(game_id="nba:game:0022600001", season="2026-27", game_type="regular_season",
                       home_team_id="h", away_team_id="a", game_date="2026-12-05",
                       scheduled_start_utc="2026-12-06T00:00:00Z", neutral_site=False)
        def quote(version):
            return dict(id=version, fixture=fixture, model={"version":version},
                        prediction_type="prospective", created_at_utc="2026-12-05T18:00:00Z",
                        feature_cutoff_date="2026-12-05", predictors={"x":1}, predictions=estimates())
        p,q = quote(OLD),quote(NEW)
        event = dict(id="event", game_id=fixture["game_id"], status="final", final_verified=True,
                     observed_at="2026-12-06T12:00:00Z",
                     fixture=dict(fixture, actual_start_utc=None, home_score=110, away_score=100))
        self.assertEqual(act.prospective([p],[q],[event],"2026-12-01")["games"],0)
        event["fixture"]["actual_start_utc"] = "2026-12-06T00:01:00Z"
        self.assertEqual(act.prospective([p],[q],[event],"2026-12-01")["games"],1)
        self.assertEqual(act.prospective([p],[dict(q,predictors={"x":2})],[event],"2026-12-01")["games"],0)
        self.assertEqual(act.prospective([p],[q],[event],"2026-12-05")["games"],0)

    def test_candidate_history_prefix_is_not_replayed_twice(self):
        from copy import deepcopy
        from tests.operational.test_operational_forecasting import FeatureCycleTests
        from nba_prediction_lab.operational import features
        f = FeatureCycleTests()
        f.setUp()
        before = deepcopy(f.state)
        original, _, _, _ = features.prepare(f.raw, "2026-12-05", f.package, f.schedule)
        # Saved prefix ends at the same last completed prior date.
        staged = dict(original, original_state=before)
        result, _, _, _ = features.prepare(f.raw, "2026-12-05", staged, f.schedule)
        self.assertEqual(result["state"], original["state"])
        bad = deepcopy(staged)
        bad["state"].ratings.through = "2026-12-02"
        with self.assertRaises(ValueError):
            # c.Blocked derives ValueError.
            features.prepare(f.raw, "2026-12-05", bad, f.schedule)

    def test_shadow_cycle_does_not_touch_main_prediction_ledger(self):
        import pandas as pd
        from unittest.mock import Mock
        from tests.operational.test_operational_forecasting import FeatureCycleTests, CLOCK, estimates
        from nba_prediction_lab.operational import service
        from nba_prediction_lab.operational.ledger import Ledger

        f = FeatureCycleTests()
        f.setUp()
        source = Mock()
        source.history.return_value = f.raw, {"history":"a"}
        source.schedule.return_value = f.schedule, "b"
        bundle = (f.package, dict(version=NEW, model_sha256="m", recipes={},
                  context={"split":{"validation_last":"2026-12-04"}}), {"manifest_sha256":"s"})
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            with patch.object(act, "original", return_value=(f.package, {"version":OLD}, {})), patch.object(
                    act, "load_staged", return_value=bundle), patch.object(
                    service.current.prod, "forecast", side_effect=lambda package,x,game:
                    pd.DataFrame([estimates() for _ in x.index], index=x.index)):
                result = act.shadow(NEW, root, source=source, clock=lambda:CLOCK)
            self.assertEqual(result["status"], "SHADOW_CYCLE")
            self.assertEqual(result["forecasts_created"], 2)
            self.assertFalse((root / lc.LEDGER).exists())
            self.assertEqual(Ledger(act.shadow_path(root, NEW)).status()["predictions"], 2)

    def test_dashboard_refuses_pre_activation_snapshot_even_after_rollback(self):
        from gui import export_live
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            ledger = root / "data/operational-v1"
            (root / act.PRIVATE / "events").mkdir(parents=True)
            receipt = dict(model={"version":OLD}, capture_finished="2026-12-05T13:00:00Z")
            event = dict(to=OLD, created_at_utc="2026-12-05T14:00:00Z")
            with patch.object(export_live,"ROOT",root), patch.object(export_live,"read_ledger",
                    return_value=(receipt,[],{})), patch.object(act,"history",return_value=[event]):
                with self.assertRaisesRegex(ValueError, "Activation changed"):
                    export_live.projection(ledger)
                # A fresh receipt must still use the outcome mapping, not the activation journal.
                fixture = dict(game_date="2026-12-05", status="scheduled")
                fresh = dict(receipt, capture_finished="2026-12-05T15:00:00Z",
                             schedule_observed_at="2026-12-05T15:00:00Z", files={"regular-schedule":"x"},
                             cutoff="2026-12-05", season="2026-27")
                quote = dict(fixture={"game_id":"g"}, created_at_utc="2026-12-05T15:00:00Z",
                             model={"version":OLD})
                with patch.object(export_live,"read_ledger",return_value=(fresh,[quote],{})), \
                        patch.object(export_live,"normalized_schedule",return_value={"g":fixture}), \
                        patch.object(export_live,"valid_quote",return_value=True), \
                        patch.object(export_live,"forecast",side_effect=lambda p,r:{"model_version":OLD+" / "+r}), \
                        patch.object(export_live,"game",side_effect=lambda f,e:{"id":"g"}), \
                        patch.object(export_live,"forms_from_logs",return_value=({},{})):
                    result = export_live.projection(ledger, datetime(2026,12,5,16,tzinfo=timezone.utc),
                                                    read_rows=lambda p:[])
                self.assertEqual(len(result["history"]), 2)

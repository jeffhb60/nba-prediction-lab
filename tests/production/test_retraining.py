"""Offline Phase 7B safety and chronological training tests."""
from datetime import date, timedelta
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from nba_prediction_lab.production import lifecycle as lc, retraining as rt
from tests import fixtures


def dates():
    return [(date(2026, 10, 20) + timedelta(days=i)).isoformat()
            for i in range(66) for _ in range(6)]


class AuthorizationTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.context = {"split": rt.split_dates(dates()), "input": "frozen"}
        self.confirm = rt.digest(self.context)
        self.proposal = dict(plan_id=self.confirm, context=self.context)
        self.store = self.root / rt.STORE

    def bundle(self, stage):
        stage.mkdir(parents=True)
        for name in rt.FILES - {"manifest.json"}:
            (stage / name).write_bytes(name.encode())
        rt.write(stage / "manifest.json", dict(version="retrain-" + self.confirm,
                 context=self.context, scope="offline_retraining_candidate",
                 model_sha256=lc.checksum(stage / "model.joblib"), deployment_approved=False))
        rt.write(stage / "receipt.json", dict(version="retrain-" + self.confirm,
                 context=self.context, status="staged", deployment_approved=False,
                 automatic_promotion=False,
                 files={n: lc.checksum(stage / n) for n in rt.FILES}))

    def test_preview_and_explicit_confirmation(self):
        with patch.object(rt, "inputs", return_value=(self.context, {}, {})):
            result = rt.plan(self.root)
        self.assertEqual(result["plan_id"], self.confirm)
        self.assertFalse(result["retraining_authorized"])
        self.assertFalse(self.store.exists())
        with patch.object(rt, "plan", return_value=self.proposal), patch.object(subprocess, "run") as run:
            for invalid in (None, "", "f" * 64):
                with self.assertRaises(lc.ReviewBlocked):
                    rt.execute(invalid, self.root)
            run.assert_not_called()
        self.assertFalse(self.store.exists())

    def test_cli_rejects_missing_and_conflicting_authorization(self):
        with patch.object(rt, "execute") as execute:
            for args in (["train"], ["train", "--execute"], ["train", "--plan", "--execute"],
                         ["train", "--plan", "--confirm-plan", self.confirm]):
                with self.assertRaises(SystemExit):
                    lc.main(args)
            execute.assert_not_called()

    def test_atomic_registration_and_repeat_no_fit(self):
        protected = self.root / "predictions.sqlite"
        protected.write_bytes(b"immutable")
        def run(command, **kwargs):
            self.assertEqual(kwargs["timeout"], 3600)
            self.assertEqual(kwargs["env"]["OMP_NUM_THREADS"], "1")
            self.bundle(Path(command[-2]))
            return SimpleNamespace(returncode=0)
        with patch.object(rt, "plan", return_value=self.proposal), patch.object(subprocess, "run", side_effect=run) as proc:
            first = rt.execute(self.confirm, self.root)
            second = rt.execute(self.confirm, self.root)
            self.assertEqual(proc.call_count, 1)
        self.assertEqual(first["status"], "STAGED_CANDIDATE")
        self.assertEqual(second["status"], "EXISTING_CANDIDATE")
        self.assertEqual(rt.inventory(self.root)[0]["version"], first["version"])
        self.assertEqual(protected.read_bytes(), b"immutable")
        (self.store / first["version"] / "model.joblib").write_bytes(b"tampered")
        with self.assertRaises(lc.ReviewBlocked):
            rt.inventory(self.root)

    def test_worker_failure_timeout_and_input_change_isolate_publication(self):
        def partial(command, **kwargs):
            self.bundle(Path(command[-2]))
            return SimpleNamespace(returncode=1)
        for side_effect in (partial, subprocess.TimeoutExpired("worker", 1)):
            with patch.object(rt, "plan", return_value=self.proposal), patch.object(subprocess, "run", side_effect=side_effect):
                with self.assertRaises(lc.ReviewBlocked):
                    rt.execute(self.confirm, self.root)
            self.assertEqual(list(self.store.iterdir()), [])
        def good(command, **kwargs):
            self.bundle(Path(command[-2]))
            return SimpleNamespace(returncode=0)
        with patch.object(rt, "plan", side_effect=[self.proposal, dict(plan_id="changed")]), patch.object(subprocess, "run", side_effect=good):
            with self.assertRaises(lc.ReviewBlocked):
                rt.execute(self.confirm, self.root)
        self.assertEqual(list(self.store.iterdir()), [])

    def test_single_writer_and_no_overwrite(self):
        with rt.training_lock(self.store):
            with patch.object(rt, "plan", return_value=self.proposal), patch.object(subprocess, "run") as run:
                with self.assertRaises(lc.ReviewBlocked):
                    rt.execute(self.confirm, self.root)
                run.assert_not_called()
        target = self.store / ("retrain-" + self.confirm)
        target.mkdir()
        with patch.object(rt, "plan", return_value=self.proposal):
            with self.assertRaises(lc.ReviewBlocked):
                rt.execute(self.confirm, self.root)
        self.assertTrue(target.exists())

    def test_split_whole_dates_and_minimum_sample(self):
        split = rt.split_dates(dates())
        self.assertLess(split["train_through"], split["validation_first"])
        self.assertEqual(split["validation_games"], 28 * 6)
        self.assertEqual(split["train_games"] + split["validation_games"], len(dates()))
        with self.assertRaises(lc.ReviewBlocked):
            rt.split_dates(dates()[:100])


@unittest.skipUnless(fixtures.READY, "Install modeling requirements")
class ChronologyTests(unittest.TestCase):
    def test_partition_refuses_alignment_and_future_date(self):
        import pandas as pd
        y = pd.DataFrame({"game_date": pd.to_datetime(dates()), "season": "2026-27"})
        games = y.copy()
        x = pd.DataFrame({"feature": 1.}, index=y.index)
        split = rt.split_dates(dates())
        train, valid = rt.chronological_partition(x, y, games, split, "2026-27", "2027-01-01")
        self.assertFalse(set(train) & set(valid))
        for bad_games, cutoff in ((games.iloc[::-1], "2027-01-01"), (games, "2026-11-01")):
            with self.assertRaises(lc.ReviewBlocked):
                rt.chronological_partition(x, y, bad_games, split, "2026-27", cutoff)

    def test_actual_small_clone_fit_uses_training_rows_only(self):
        import pandas as pd
        from sklearn.linear_model import LogisticRegression
        from sklearn.pipeline import make_pipeline
        import production_refit as prod
        def frames(season, start, idx):
            y = pd.DataFrame({"season": season, "game_date": pd.date_range(start, periods=4),
                              "home_win": [0, 1, 0, 1]}, index=range(idx, idx+4))
            x = pd.DataFrame({"v": [-2., 1., -1., 2.]}, index=y.index)
            return x, y, x.copy()
        a, b, c = frames("2024-25", "2025-01-01", 0)
        d, e, f = frames("2025-26", "2026-01-01", 4)
        x, y, extra = frames("2026-27", "2026-10-20", 8)
        parent_est = make_pipeline(LogisticRegression(random_state=42))
        original = prod.cold.Forecast(parent_est, None, "home_win", "prior")
        parent = dict(models={"base": original}, rows={}, features=["v"])
        manifest = dict(components={"base": dict(target="home_win", columns=["v"], window=None,
                                                half_life=0)}, recipes={})
        base = dict(bundle=dict(x=a, y=b, extra=c), x=d, y=e, extra=f)
        with patch.object(prod.cold, "design", side_effect=lambda x, *_: x):
            model, metadata = rt.fit_components(parent, manifest, base, x, y, extra, None,
                                                "test", prod)
        self.assertEqual(metadata["base"]["games"], 12)
        self.assertFalse(hasattr(parent_est[-1], "coef_"))
        self.assertTrue(hasattr(model["models"]["base"].pipeline[-1], "coef_"))

    def test_validation_quotes_before_outcomes_and_preserves_state(self):
        import pandas as pd
        y = pd.DataFrame({"game_date": pd.to_datetime(["2026-12-01", "2026-12-01", "2026-12-02"]),
                          "secret_label": [3, 4, 5]})
        games = y[["game_date"]]
        x = pd.DataFrame({"feature": [1, 2, 3]})
        state = SimpleNamespace(ratings=SimpleNamespace(through="2026-11-30"))
        events = []
        def forecast(package, data, slate):
            self.assertNotIn("secret_label", data)
            events.append(("quote", len(slate)))
            return pd.DataFrame({"prediction": 1.}, index=slate.index)
        def replay(slate, actual, state):
            events.append(("observe", len(actual)))
            state.ratings.through = str(slate.game_date.iloc[0].date())
        prod = SimpleNamespace(forecast=forecast, cold=SimpleNamespace(replay=replay))
        out = rt.validation_predictions(prod, {"state": state}, x, y, games)
        self.assertEqual(events, [("quote", 2), ("observe", 2), ("quote", 1), ("observe", 1)])
        self.assertEqual(state.ratings.through, "2026-11-30")
        self.assertTrue(out.index.equals(y.index))

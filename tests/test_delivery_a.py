import importlib.util
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import test_experiments as fixtures

READY = fixtures.READY and importlib.util.find_spec("optuna") is not None
if READY:
    import numpy as np
    import pandas as pd
    import experiments as lab
    import tuning_core as core
    import tuning_studies as study
    import cold_start as cold
    import ridge_baseline as ridge


@unittest.skipUnless(READY, "Install requirements-tuning.txt")
class TuningTests(unittest.TestCase):
    def setUp(self):
        f = fixtures.ExperimentTests()
        self.addCleanup(f.doCleanups)
        f.setUp()
        self.root = f.root
        self.x, self.y, self.fp = lab.development(f.root)
        self.x["home_history_games"] = self.x["away_history_games"] = [0, 20]*19
        self.x["diff_last10_margin"] = np.arange(len(self.y))
        self.early = pd.Series(True, index=self.y.index)

    def test_nested_boundaries(self):
        for outer in study.OUTER:
            train, valid = core.split(self.y, outer, None)
            inner = core.inner_seasons(outer)
            self.assertEqual(len(inner), 3)
            self.assertTrue(max(inner) < outer)
            for s in inner:
                t, v = core.split(self.y.loc[train], s, 7)
                self.assertEqual(len(t), 14)
                self.assertTrue(self.y.loc[t, "season"].max() < s)
                self.assertFalse(len(valid.intersection(t.union(v))))
        self.assertRaises(ValueError, core.split, self.y.assign(season=lab.LOCKED), None, None)
        self.assertRaises(ValueError, core.split, self.y, lab.LOCKED, None)

    def test_outer_labels_excluded(self):
        args = ("Linear", "margin", core.grid("margin")[0], study.OUTER[0])
        original = core.evaluate(self.x[["diff_last10_margin"]], self.y, self.early, *args)
        changed = self.y.copy()
        changed.loc[changed.season >= study.OUTER[0], "margin"] = 5000
        self.assertEqual(original, core.evaluate(self.x[["diff_last10_margin"]], changed, self.early, *args))

    def test_weights_and_grid(self):
        s = pd.Series(["2019-20", "2022-23"])
        w = core.weights(s, 3)
        self.assertAlmostEqual(w[1]/w[0], 2)
        self.assertAlmostEqual(w.mean(), 1)
        np.testing.assert_array_equal(core.weights(s, 0), [1., 1.])
        for t in lab.TARGETS:
            self.assertEqual(len(core.grid(t)), 48)
            self.assertEqual(core.grid(t)[0]["window"], cold.PLAN[t][0])
        self.assertEqual(core.features(["elo_gap", "early5", "noise"], "margin", "compact"),
                         ["elo_gap", "early5"])

    def test_interrupted_tpe(self):
        ctx = {"task": list(core.TREES[0])}
        count = 0

        def evaluate(cfg):
            nonlocal count
            count += 1
            if count == 4:
                raise RuntimeError("interrupted")
            return dict(overall=cfg["learning_rate"], early=1-cfg["learning_rate"])

        with patch.object(core, "TRIALS", 12):
            self.assertRaises(RuntimeError, study.search, self.root, ctx, None, evaluate)
            resumed, _ = study.search(self.root, ctx, None, evaluate)
            self.assertEqual(count, 13)
            self.assertEqual(len(resumed), 12)
            with TemporaryDirectory() as folder:
                fresh, _ = study.search(Path(folder), ctx, None, evaluate)
            self.assertEqual(resumed, fresh)
            self.assertEqual(study.search(self.root, ctx, None, None)[0], fresh)

    def test_nested_persistence_and_refit(self):
        state = cold.History()
        extra = cold.replay(self.y.assign(home_team_id="A", away_team_id="B"), self.y, state)
        data = self.x, self.y, self.fp, extra, state
        parent_model, ref, meta = cold.fit(data, "margin", "prior", ridge.pipeline())
        parent = lab.register("ridge-parent", parent_model, ref, meta, root=self.root)
        cfg = dict(profile="compact", strength=10., half_life=3, window=7)
        args = self.root, data, ("Linear", "margin", "overall"), {"Linear": (parent, ref)}
        with patch.object(core, "grid", return_value=[cfg]):
            row, = study.run_task(*args)
            repeat, = study.run_task(*args)
        self.assertEqual(row, repeat)
        self.assertEqual(len(lab.read(self.root / lab.MASTER)["runs"]), 2)
        path = self.root / "artifacts/runs" / row["run_id"]
        saved = lab.read(path / "run.json")
        self.assertEqual(saved["parent"], parent)
        self.assertEqual(saved["window"], 7)
        self.assertEqual(saved["stage"], "tuned")
        self.assertEqual(saved["training_seasons"], list(lab.SEASONS[-7:]))
        self.assertEqual(row["scores"]["overall"]["games"], 8)
        from sklearn.base import clone
        from joblib import load
        pipeline = load(path / "model.joblib").pipeline
        changed = self.y.season.copy()
        changed.iloc[-2:] = lab.LOCKED
        matrix = cold.design(self.x, extra, "margin", "prior")
        fitted = core.fit_weighted(clone(pipeline), matrix, self.y.margin, changed, 3)
        self.assertTrue(np.isfinite(fitted.predict(matrix)).all())


@unittest.skipUnless(READY, "Install requirements-tuning.txt")
class ScheduleTests(unittest.TestCase):
    def test_budget_and_specialist(self):
        self.assertEqual(sum(study.budget_for(f) for f, _, _ in core.TREES), 176)
        task = core.TREES[-1]
        self.assertEqual(task, ("Random Forest", "total", "early"))
        p = study.next_trial([], *task)["params"]
        self.assertEqual(p["max_samples"], .7)
        self.assertEqual(p["n_estimators"], 64)

    def test_optuna_fixed_settings_survive_replay(self):
        with TemporaryDirectory() as directory:
            ctx = dict(task=list(core.TREES[-1]))
            def evaluate(cfg):
                return dict(overall=cfg["max_depth"]*1., early=cfg["min_samples_leaf"]*1.)
            trials, _ = study.search(Path(directory), ctx, study.OUTER[0], evaluate)
            self.assertEqual(len(trials), 16)
            self.assertTrue(all(t["params"]["max_samples"] == .7 for t in trials))
            self.assertTrue(all("max_samples" not in t["distributions"] for t in trials))

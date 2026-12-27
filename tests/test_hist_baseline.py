import unittest
import test_experiments as fixtures

if fixtures.READY:
    import numpy as np
    import pandas as pd
    from threadpoolctl import threadpool_limits
    import experiments as lab
    import cold_start as cold
    import forest_baseline as rf
    import extra_trees_baseline as et
    import hist_baseline as hgb
    import ridge_baseline as ridge


@unittest.skipUnless(fixtures.READY, "Install requirements-modeling.txt")
class HistogramTests(unittest.TestCase):
    def setUp(self):
        f = fixtures.ExperimentTests()
        self.addCleanup(f.doCleanups)
        f.setUp()
        self.root = f.root
        x, y, fp = lab.development(f.root)
        x["home_history_games"] = 0
        state = cold.History()
        extra = cold.replay(y.assign(home_team_id="A", away_team_id="B"), y, state)
        self.data = x, y, fp, extra, state

    def test_fixed_fit_and_replay(self):
        x, y, fp, extra, state = self.data
        for target in lab.TARGETS:
            pipe = hgb.pipeline(target).set_params(boost__max_iter=3)
            self.assertFalse(pipe.named_steps["boost"].early_stopping)
            with threadpool_limits(limits=1):
                model, oof, summary = cold.fit(self.data, target, "prior", pipe)
            self.assertEqual(summary["window"], 5 if target == "total" else None)
            self.assertEqual(model.pipeline.named_steps["boost"].n_iter_, 3)
            self.assertRaises(ValueError, cold.fit, (x, y.assign(season=lab.LOCKED), fp, extra, state),
                              target, "prior", pipe)
        bad = oof.assign(prediction=oof.prediction + 1)
        self.assertRaises(AssertionError, hgb.importance, self.data, target, pipe, bad)
        ranking = hgb.importance(self.data, target, pipe, oof, repeats=1)
        self.assertEqual(ranking["columns"].sum(), len(summary["model_columns"]))

    def test_early_games_and_alignment(self):
        x = pd.DataFrame(dict(home_history_games=[10, 6, 12], away_history_games=[8, 10, 10]))
        ref = pd.DataFrame(dict(actual=[200, 210, 210], prediction=[201, 210, 210], season=["A"]*3))
        refs = {"Linear": ("a", ref)}
        pred = ref.assign(prediction=[200, 210, 210])
        _, seasons, _, early = hgb.compare(x, "total", refs, pred)
        self.assertEqual(list(early.games), [2, 2])
        self.assertAlmostEqual(seasons.iloc[0]["gain vs linear"], 1/3)
        self.assertRaises(AssertionError, hgb.frames, refs, pred.iloc[::-1])

    def test_registration_and_reuse(self):
        root, data = self.root, self.data
        task = "total"
        lab.register("cold-total-prior-v1", *cold.fit(data, task, "prior", ridge.pipeline()), root=root)
        a = rf.reference(root, data, task)
        rf.run(root, data, task, rf.pipeline(task).set_params(forest__n_estimators=2), a)
        self.assertRaises(ValueError, hgb.controls, root, data, task)
        _, b = et.controls(root, data, task)
        rf.run(root, data, task, et.pipeline(task).set_params(forest__n_estimators=2), a, forest_control=b)
        refs = hgb.controls(root, data, task)
        args = root, data, task, hgb.pipeline(task).set_params(boost__max_iter=3), refs
        model, _, info = hgb.run(*args)
        key = info["run_id"]
        self.assertEqual(hgb.run(*args)[2]["run_id"], key)
        self.assertEqual(len(lab.read(root / lab.MASTER)["runs"]), 4)
        frame = data[0][cold.base(task)].tail(1).assign(
            season=lab.LOCKED, game_date="2025-11-01", home_team_id="A", away_team_id="B")
        with threadpool_limits(limits=1):
            np.testing.assert_allclose(lab.infer(key, frame, root), model.predict(frame))

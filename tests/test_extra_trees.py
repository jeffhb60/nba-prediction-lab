import unittest
import test_experiments as fixtures

if fixtures.READY:
    import pandas as pd
    import cold_start as cold
    import experiments as lab
    import extra_trees_baseline as et
    import forest_baseline as rf
    import ridge_baseline as ridge


@unittest.skipUnless(fixtures.READY, "Install requirements-modeling.txt")
class ExtraTreesTests(unittest.TestCase):
    def test_matched_configuration(self):
        for target in lab.TARGETS:
            tree = et.pipeline(target).named_steps["forest"]
            base = rf.pipeline(target).named_steps["forest"]
            self.assertFalse(tree.bootstrap)
            for field in ("n_estimators", "max_features", "max_depth", "min_samples_leaf", "random_state"):
                self.assertEqual(getattr(tree, field), getattr(base, field))
        self.assertRaises(ValueError, et.pipeline, "unknown")

    def test_early_cutoff_and_alignment(self):
        x = pd.DataFrame(dict(home_history_games=[9, 12, 10], away_history_games=[10, 4, 10]))
        ref = pd.DataFrame(dict(actual=[100, 100, 100], prediction=[105, 105, 105],
                                season=["A", "B", "B"]))
        refs = (("a", ref), ("b", ref))
        pred = ref.assign(prediction=[101, 108, 150])
        table = et.early_totals(x, refs, pred)
        self.assertEqual(table.games.sum(), 2)
        self.assertEqual(list(table["Extra Trees gain"]), [4, -3])
        self.assertRaises(AssertionError, et.frames, refs, pred.iloc[::-1])

    def test_separate_artifacts(self):
        f = fixtures.ExperimentTests()
        self.addCleanup(f.doCleanups)
        f.setUp()
        x, y, fp = lab.development(f.root)
        state = cold.History()
        extra = cold.replay(y.assign(home_team_id="A", away_team_id="B"), y, state)
        data = x, y, fp, extra, state
        linear = cold.fit(data, "total", "prior", ridge.pipeline())
        lab.register("cold-total-prior-v1", *linear, root=f.root)
        self.assertRaises(ValueError, et.controls, f.root, data, "total")
        ref = rf.reference(f.root, data, "total")
        forest = rf.pipeline("total").set_params(forest__n_estimators=3)
        rf.run(f.root, data, "total", forest, ref)
        a, b = et.controls(f.root, data, "total")
        estimator = et.pipeline("total").set_params(forest__n_estimators=3)
        args = f.root, data, "total", estimator, a
        self.assertRaises(ValueError, rf.run, *args)
        key = rf.run(*args, forest_control=b)[2]["run_id"]
        self.assertEqual(key, rf.run(*args, forest_control=b)[2]["run_id"])
        self.assertEqual(len(lab.read(f.root / lab.MASTER)["runs"]), 3)
        row = lab.read(f.root / "artifacts/runs" / key / "run.json")
        self.assertEqual((row["reference_id"], row["forest_id"]), (a[0], b[0]))
        self.assertEqual(row["family"], "extra-trees")

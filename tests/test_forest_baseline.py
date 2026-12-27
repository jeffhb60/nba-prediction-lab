import unittest
import test_experiments as fixtures

if fixtures.READY:
    import numpy as np
    import pandas as pd
    import experiments as lab
    import cold_start as cold
    import forest_baseline as rf
    import ridge_baseline as ridge


@unittest.skipUnless(fixtures.READY, "Install requirements-modeling.txt")
class ForestTests(unittest.TestCase):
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

    def test_calibration_endpoints(self):
        frame = pd.DataFrame(dict(actual=[0, 1, 0, 1], prediction=[0., .25, .25, 1.]))
        table, ece = rf.reliability(frame)
        self.assertEqual(table.games.sum(), 4)
        self.assertAlmostEqual(ece, 12.5)

    def test_paired_scores_and_holdout(self):
        x, y, fp, extra, state = self.data
        for t in lab.TARGETS:
            pipe = rf.pipeline(t).set_params(forest__n_estimators=3, forest__min_samples_leaf=1)
            model, oof, info = cold.fit(self.data, t, "prior", pipe)
            self.assertEqual(info["window"], 5 if t == "total" else None)
            _, season, _ = rf.comparison(x, t, oof, oof)
            self.assertTrue(season.gain.eq(0).all())
            self.assertRaises(AssertionError, rf.comparison, x, t, oof, oof.iloc[::-1])
            bad = (x, y.assign(season=lab.LOCKED), fp, extra, state)
            self.assertRaises(ValueError, cold.fit, bad, t, "prior", pipe)
            self.assertEqual(len(rf.importance(model)), len(model.pipeline[:-1].get_feature_names_out()))

    def test_reference_and_reuse(self):
        self.assertRaises(ValueError, rf.reference, self.root, self.data, "total")
        linear = cold.fit(self.data, "total", "prior", ridge.pipeline())
        parent = lab.register("cold-total-prior-v1", *linear, root=self.root)
        ref = rf.reference(self.root, self.data, "total")
        self.assertEqual(ref[0], parent)
        pipe = rf.pipeline("total").set_params(forest__n_estimators=3)
        args = self.root, self.data, "total", pipe, ref
        model, _, info = rf.run(*args)
        key = info["run_id"]
        self.assertEqual(rf.run(*args)[2]["run_id"], key)
        self.assertEqual(len(lab.read(self.root / lab.MASTER)["runs"]), 2)
        sample = self.data[0][cold.base("total")].tail(1).assign(
            season=lab.LOCKED, game_date="2025-11-01", home_team_id="A", away_team_id="B")
        np.testing.assert_allclose(lab.infer(key, sample, self.root), model.predict(sample))
        (self.root / "artifacts/runs" / parent / "validation.parquet").write_bytes(b"changed")
        self.assertRaises(ValueError, rf.reference, self.root, self.data, "total")

import unittest
from unittest.mock import patch

import test_experiments as fixtures

if fixtures.READY:
    import numpy as np
    import pandas as pd
    from sklearn.dummy import DummyClassifier
    import experiments as lab
    import home_benchmark as bench


@unittest.skipUnless(fixtures.READY, "Install requirements-modeling.txt")
class HomeTests(unittest.TestCase):
    def setUp(self):
        fixture = fixtures.ExperimentTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.root = fixture.root
        self.x, self.y, self.fp = lab.development(self.root)
        self.y.loc[self.y.season.isin(lab.SEASONS[:6]), "home_win"] = 1
        self.y.loc[self.y.season == "2021-22", "home_win"] = 0
        with patch.object(lab, "development", return_value=(self.x, self.y, self.fp)):
            self.run_data = lab.fit_experiment(DummyClassifier(strategy="prior"), "home_win",
                                               ["home_history_games"], root=self.root)

    def test_prior_recomputed_each_season(self):
        model, oof, summary = self.run_data
        folds, pooled = bench.evaluate(self.y, oof, summary)
        self.assertAlmostEqual(folds.forecast.iloc[0], 21/30)
        self.assertAlmostEqual(folds.forecast.iloc[1], 21/32)
        self.assertEqual(pooled.brier.iloc[0], .25)
        self.assertAlmostEqual(model.class_prior_[1], self.y.home_win.mean())

    def test_leaked_prior_rejected(self):
        _, oof, summary = self.run_data
        oof["prediction"] = self.y.home_win.mean()
        self.assertRaises(AssertionError, bench.evaluate, self.y, oof, summary)

    def test_register_twice_reload_and_tamper(self):
        key = bench.save_once(*self.run_data, self.root)
        self.assertEqual(key, bench.save_once(*self.run_data, self.root))
        frame = pd.DataFrame({"home_history_games": [0, 2, 81]})
        np.testing.assert_allclose(lab.infer(key, frame, self.root), self.y.home_win.mean())
        self.assertEqual(len(lab.read(self.root / lab.MASTER)["runs"]), 1)
        (self.root / "artifacts/runs" / key / "validation.parquet").write_bytes(b"changed")
        self.assertRaises(ValueError, bench.save_once, *self.run_data, self.root)

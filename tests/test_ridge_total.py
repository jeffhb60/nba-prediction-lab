import unittest

import test_experiments as fixtures

if fixtures.READY:
    import experiments as lab
    import ridge_baseline as ridge
    import pandas as pd
    import numpy as np


@unittest.skipUnless(fixtures.READY, "Install requirements-modeling.txt")
class TotalTests(unittest.TestCase):
    def setUp(self):
        f = fixtures.ExperimentTests()
        self.addCleanup(f.doCleanups)
        f.setUp()
        self.root = f.root
        self.x, self.y, _ = lab.development(f.root)
        self.model, self.oof, self.summary = lab.fit_experiment(
            ridge.pipeline(), "total", list(ridge.TOTAL_FEATURES), root=f.root)

    def test_prior_dates_only(self):
        _, train, valid = next(iter(lab.splits(self.y)))
        self.y.loc[train[-2:], "total"] = 208
        self.y.loc[valid, "total"] = self.oof.loc[valid, "actual"] = [215, 229]
        def forecasts():
            return ridge.total_references(self.y, self.oof).loc[valid, "league_to_date"].tolist()
        self.assertEqual(forecasts(), [208, 208])
        self.y.loc[valid[1], "game_date"] += pd.Timedelta(days=1)
        self.assertEqual(forecasts(), [208, 215])

    def test_total_registration(self):
        refs = ridge.total_references(self.y, self.oof)
        scores = ridge.compare(self.oof, refs, "total")
        self.assertNotIn("winner_accuracy", scores)
        key = ridge.save_once(self.model, self.oof, self.summary, self.root)
        record = lab.read(self.root / lab.REGISTRY)["models"][key]
        self.assertEqual(record["target"], "total")
        self.assertEqual(record["name"], "ridge-total-levels-v1")
        np.testing.assert_allclose(lab.infer(key, self.x[record["features"]], self.root), 201)

import unittest

import test_experiments as fixtures

if fixtures.READY:
    import numpy as np
    import experiments as lab
    import logistic_baseline as logistic
    import ridge_baseline as ridge


@unittest.skipUnless(fixtures.READY, "Install requirements-modeling.txt")
class RidgeTests(unittest.TestCase):
    def setUp(self):
        fixture = fixtures.ExperimentTests()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        self.root = fixture.root
        self.x, self.y, _ = lab.development(self.root)
        self.model, self.oof, self.summary = lab.fit_experiment(
            ridge.pipeline(), "margin", list(logistic.FEATURES), root=self.root)

    def test_reference_cutoff(self):
        season, train, valid = next(iter(lab.splits(self.y)))
        self.y.loc[train, "margin"] = 3
        self.y.loc[train[0], "margin"] = 33
        refs = ridge.references(self.y, self.oof, "margin")
        self.assertTrue(refs.loc[valid, "median"].eq(3).all())
        self.assertTrue(refs.loc[valid, "mean"].eq(3 + 30 / len(train)).all())
        with self.assertRaises(AssertionError):
            ridge.references(self.y, self.oof.iloc[::-1], "margin")

    def test_margin_scores(self):
        preds = ridge.references(self.y, self.oof, "margin")
        scores = ridge.compare(self.oof, preds, "margin")
        self.assertEqual(scores.loc["median", "mae"], 1)
        self.assertEqual(scores.loc["mean", "winner_accuracy"], .5)
        self.assertEqual(scores.loc["ridge", "rmse"], self.summary["pooled"]["rmse"])

    def test_reuse_and_integrity(self):
        args = self.model, self.oof, self.summary, self.root
        key = ridge.save_once(*args)
        self.assertEqual(key, ridge.save_once(*args))
        frame = self.x[self.summary["features"]]
        np.testing.assert_allclose(lab.infer(key, frame, self.root), self.model.predict(frame))
        (self.root / "artifacts/runs" / key / "validation.parquet").write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "artifact changed"):
            ridge.save_once(*args)

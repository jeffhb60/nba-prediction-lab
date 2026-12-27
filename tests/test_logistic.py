import unittest
from unittest.mock import patch
import test_experiments as fixtures

if fixtures.READY:
    import numpy as np
    import pandas as pd
    from sklearn.dummy import DummyClassifier
    import experiments as lab
    import home_benchmark as prior
    import elo_baseline as elo
    import logistic_baseline as logit


@unittest.skipUnless(fixtures.READY, "Install requirements-modeling.txt")
class LogisticTests(unittest.TestCase):
    def setUp(self):
        fixture = fixtures.ExperimentTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.root = fixture.root
        self.x, self.y, self.fp = lab.development(self.root)
        self.x["diff_rest_days"] = np.arange(len(self.x), dtype=float) % 3
        self.x.loc[self.x.index[::4], "diff_rest_days"] = np.nan

    def train(self):
        with patch.object(lab, "development", return_value=(self.x, self.y, self.fp)):
            return lab.fit_experiment(logit.pipeline(), "home_win", logit.FEATURES, root=self.root)

    def test_features_and_roundtrip(self):
        self.assertEqual(len(set(logit.FEATURES)), 35)
        self.assertTrue(all(k.startswith("diff_") and k in self.x for k in logit.FEATURES))
        model, oof, summary = self.train()
        key = prior.save_once(model, oof, summary, self.root, name=logit.NAME)
        sample = self.x[list(logit.FEATURES)].iloc[:5]
        np.testing.assert_allclose(lab.infer(key, sample, self.root), model.predict_proba(sample)[:,1])
        self.assertTrue(np.isfinite(oof.prediction).all())

    def test_fold_preprocessing(self):
        _, oof, _ = self.train()
        season, train, valid = next(lab.splits(self.y))
        x = self.x[list(logit.FEATURES)]
        model = logit.pipeline().fit(x.loc[train], self.y.loc[train, "home_win"])
        np.testing.assert_allclose(model.predict_proba(x.loc[valid])[:,1], oof.loc[valid].prediction)
        self.x.loc[self.y.season > season, "diff_rest_days"] = 100000.
        np.testing.assert_allclose(self.train()[1].loc[valid].prediction, oof.loc[valid].prediction)

    def test_matched_runs(self):
        run = lab.fit_experiment(DummyClassifier(strategy="prior"), "home_win",
                                 ["home_history_games"], root=self.root)
        prior.save_once(*run, self.root)
        _, oof, summary = self.train()
        self.assertRaises(ValueError, logit.matched, self.root, self.y, oof, summary)
        model, scores, meta, _ = elo.train(self.y.assign(home_team_id="A", away_team_id="B"), self.fp)
        key = prior.save_once(model, scores, meta, self.root, name=elo.NAME)
        p, ids = logit.matched(self.root, self.y, oof, summary)
        self.assertEqual(ids[1], key)
        self.assertEqual(logit.compare(oof, p).shape[0], 3)
        self.assertRaises(ValueError, logit.compare, oof, p.iloc[::-1])
        (self.root / "artifacts/runs" / key / "validation.parquet").write_bytes(b"altered")
        self.assertRaises(ValueError, logit.matched, self.root, self.y, oof, summary)

    def test_history_bands(self):
        x = pd.DataFrame(dict(home_history_games=[0, 5, 16, 25], away_history_games=[7, 8, 10, 20]))
        self.assertEqual(list(logit.history_band(x, x.index)), ["0–4", "5–9", "10–19", "20+"])

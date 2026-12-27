import importlib.util
import unittest

import test_experiments as fixtures

if fixtures.READY:
    import numpy as np
    import pandas as pd
    from sklearn.base import clone
    import boost_suite as suite
    import cold_start as cold
    import experiments as lab

READY = fixtures.READY and all(importlib.util.find_spec(p) for p in ("xgboost", "lightgbm", "catboost"))


@unittest.skipUnless(fixtures.READY, "Install requirements-modeling.txt")
class ComparisonTests(unittest.TestCase):
    def test_matched_only(self):
        x = pd.DataFrame(dict(home_history_games=[0, 6, 10, 30], away_history_games=[1, 6, 10, 30]))
        ref = pd.DataFrame(dict(actual=[205, 215, 220, 215], prediction=[206, 219, 233, 217],
                                season=["A", "A", "B", "B"]))
        pred = ref.assign(prediction=[205, 215, 220, 215])
        data = x, ref, "", None, None
        entries = {"Linear": ("a", ref), "Candidate": ("b", pred)}
        tables = suite.score(data, "total", entries)
        first = tables["leaderboard"].iloc[0]
        self.assertEqual(first.model, "Candidate")
        self.assertEqual(first.gain_vs_linear, 5)
        self.assertEqual(first.wins_vs_linear, 2)
        self.assertEqual(first.worst_gain, 2.5)
        self.assertEqual(tables["early"].games.sum(), 4)
        entries["Candidate"] = ("b", pred.iloc[::-1])
        self.assertRaises(AssertionError, suite.score, data, "total", entries)

    def test_invalid_inputs(self):
        self.assertRaises(ValueError, suite.pipeline, "XGBoost", "away_score")
        self.assertRaises(ValueError, suite.pipeline, "unknown", "margin")

    def test_blocked_holdout(self):
        from types import SimpleNamespace
        state = SimpleNamespace(ratings=SimpleNamespace(season=lab.SEASONS[-1]))
        data = None, pd.DataFrame({"season": [lab.LOCKED]}), "", None, state
        self.assertRaises(ValueError, cold.fit, data, "margin", "prior", suite.pipeline("CatBoost", "margin"))


@unittest.skipUnless(READY, "Install requirements-boosting.txt")
class BoosterTests(unittest.TestCase):
    def test_all_backends(self):
        rng = np.random.default_rng(52)
        X = pd.DataFrame(rng.normal(size=(120, 4)), columns=list("abcd"))
        X.loc[:12, "a"] = np.nan
        for family in suite.LIBRARIES:
            for target in lab.TARGETS:
                with self.subTest(family=family, target=target):
                    y = (X.b > 0).astype(int) if target == "home_win" else X.c + 10
                    estimator = clone(suite.pipeline(family, target)).fit(X, y)
                    p = lab.predict(estimator, target, X)
                    self.assertTrue(np.isfinite(p).all())
                    self.assertEqual(p.shape, (len(X),))
                    if target == "home_win":
                        self.assertTrue(((p >= 0) & (p <= 1)).all())
                    self.assertRaises(ValueError, lab.predict, estimator, target, X.iloc[:, ::-1])

    def test_saved_run_reuse(self):
        f = fixtures.ExperimentTests()
        self.addCleanup(f.doCleanups)
        f.setUp()
        x, y, fp = lab.development(f.root)
        x["diff_rest_days"] = np.arange(len(y))
        state = cold.History()
        extra = cold.replay(y.assign(home_team_id="A", away_team_id="B"), y, state)
        model, oof, summary = cold.fit((x, y, fp, extra, state), "margin", "prior",
                                       suite.pipeline("XGBoost", "margin"))
        summary.update(family="XGBoost", references={})
        key = suite.save(f.root, model, oof, summary)
        self.assertEqual(key, suite.save(f.root, model, oof, summary))
        self.assertEqual(len(lab.read(f.root / lab.MASTER)["runs"]), 1)
        (f.root / "artifacts/runs" / key / "model.joblib").write_bytes(b"changed")
        self.assertRaises(ValueError, suite.save, f.root, model, oof, summary)


@unittest.skipUnless(fixtures.READY, "Install requirements-modeling.txt")
class DiagnosticTests(unittest.TestCase):
    def test_aggregates_bound_to_run(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            board = pd.DataFrame(dict(model=["XGBoost"], run_id=["abc"]))
            results = {"margin": {"leaderboard": board}}
            self.assertRaises(ValueError, suite.collect_diagnostics, root, results)
            ranking = pd.DataFrame(dict(loss_increase=[.1]), index=pd.Index(["elo"], name="group"))
            suite.diagnostics(root, "abc", {"batch_rows": 256}, ranking)
            row = suite.collect_diagnostics(root, results)["margin"]["XGBoost"]
            self.assertEqual(row["importance"][0]["group"], "elo")
            self.assertEqual(row["timing"]["batch_rows"], 256)

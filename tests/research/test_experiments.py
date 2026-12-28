import importlib.util
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

READY = all(importlib.util.find_spec(p) for p in ("sklearn", "pandas", "pyarrow", "joblib"))
if READY:
    import numpy as np
    import pandas as pd
    from sklearn.dummy import DummyClassifier, DummyRegressor
    from sklearn.impute import SimpleImputer
    from sklearn.pipeline import make_pipeline
    import experiments as lab


from tests.fixtures import ExperimentFixture


@unittest.skipUnless(READY, "Install requirements-modeling.txt")
class ExperimentTests(ExperimentFixture):
    def test_classification_and_roundtrip(self):
        fitted, oof, summary = self.fit()
        self.assertEqual(len(oof), 8)
        self.assertEqual(summary["pooled"]["brier"], .25)
        self.assertEqual(summary["training_seasons"], list(lab.SEASONS[-3:]))
        key = lab.register("fixture", fitted, oof, summary, root=self.root)
        sample = self.x.iloc[:3, :2]
        self.audit.unlink()
        np.testing.assert_allclose(lab.infer(key, sample, self.root), .5)
        with self.assertRaises(ValueError):
            lab.infer(key, sample.iloc[:, ::-1], self.root)
        (self.root / "artifacts/runs" / key / "model.joblib").write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "checksum"):
            lab.infer(key, sample, self.root)

    def test_regression_registry_rebuild(self):
        run = lab.fit_experiment(DummyRegressor(), "margin", ["home_rest_days"], root=self.root)
        self.assertEqual(run[2]["pooled"]["mae"], 1)
        key = lab.register("baseline", *run, root=self.root)
        second = lab.register("tuned", *run, root=self.root, parent=key)
        (self.root / lab.MASTER).unlink()
        rows = lab.rebuild(self.root)
        self.assertEqual(len(rows), 2)
        self.assertEqual(next(r for r in rows if r["run_id"] == second)["parent"], key)
        self.assertEqual(len(lab.read(self.root / lab.REGISTRY)["models"]), 2)

    def test_windows(self):
        x, y, _ = lab.development(self.root)
        self.assertEqual(x.shape, (38, 130))
        self.assertNotIn("neutral_site", x)
        for w in lab.WINDOWS:
            for _, t, v in lab.splits(y, w):
                self.assertLess(y.loc[t].game_date.max(), y.loc[v].game_date.min())
                if w:
                    self.assertEqual(len(t), 2*w)
        with self.assertRaises(ValueError):
            list(lab.splits(y, 0))

    def test_holdout_and_blocked_features(self):
        self.y.iloc[-1, 0] = "2025-26"
        with self.assertRaises(ValueError):
            list(lab.splits(self.y))
        for col in ["neutral_site", "home_win", "game_date"]:
            with self.assertRaises(ValueError):
                lab.fit_experiment(DummyClassifier(), "home_win", [col], root=self.root)

    def test_stale_snapshot(self):
        report = lab.read(self.audit)
        lab.write(self.audit, dict(report, status="REVIEW"))
        with self.assertRaises(ValueError):
            self.fit()
        lab.write(self.audit, report)
        (self.folder / "labels.parquet").write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "Changed labels"):
            self.fit()

    def test_metrics(self):
        self.assertEqual(lab.metrics("total", [100, 105], [102, 103])["rmse"], 2)
        self.assertIsNone(lab.metrics("home_win", [1], [.4])["roc_auc"])
        for p in [1.1, np.nan, np.inf]:
            with self.assertRaises(ValueError):
                lab.metrics("home_win", [1], [p])

    def test_validation_outcome_is_not_fit_input(self):
        self.y.loc[self.y.season == "2024-25", "home_win"] = 1
        from unittest.mock import patch
        with patch.object(lab, "development", return_value=(self.x, self.y, "test")):
            fitted, oof, _ = self.fit()
        np.testing.assert_allclose(oof.prediction, .5)
        self.assertGreater(fitted.predict_proba(self.x.iloc[:1, :2])[0, 1], .5)

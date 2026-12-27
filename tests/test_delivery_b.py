import unittest
from tempfile import TemporaryDirectory
from pathlib import Path

import test_experiments as fixtures

if fixtures.READY:
    import numpy as np
    import pandas as pd
    import ensemble_lab as e


@unittest.skipUnless(fixtures.READY, "Install requirements-modeling.txt")
class DeliveryB(unittest.TestCase):
    def setUp(self):
        rng = np.random.default_rng(42)
        self.y = pd.DataFrame(dict(season=np.repeat(e.SEASONS, 32),
                                  game_date=pd.date_range("2021-01-01", periods=128),
                                  home_win=np.tile([0, 1], 64), margin=rng.normal(size=128),
                                  total=rng.normal(218, 10, 128)))
        self.x = pd.DataFrame({c: rng.random(128) for t in e.POOL for c in e.cols(t)})
        self.x["history"] = np.tile([0, 9, 10, 20], 32)
        self.x["b2b"] = 0
        self.x["elo_probability"] = .56

    def test_only_earlier_labels(self):
        for method in ("cross", "simplex", "learned"):
            before = e.walk(self.x, self.y, e.WIN, method)
            changed = self.y.copy()
            changed.loc[32:, "home_win"] = 1 - changed.loc[32:, "home_win"]
            after = e.walk(self.x, changed, e.WIN, method)
            self.assertEqual(len(before), 96)
            np.testing.assert_allclose(before.iloc[:32], after.iloc[:32])

    def test_boundaries(self):
        for m, expected in [("hard", [1, 1, 0, 0]), ("fade", [1, .55, .5, 0])]:
            np.testing.assert_allclose(e.Ensemble("margin", m).share(self.x.iloc[:4]), expected)

    def test_holdout_and_overlap(self):
        for col, value in [("season", "2025-26"), ("game_date", pd.Timestamp("2024-01-01"))]:
            bad = self.y.copy()
            bad.loc[0, col] = value
            with self.assertRaises(ValueError):
                list(e.splits(bad))

    def test_reject_changed_labels_and_ids(self):
        frame = self.y.rename(columns={"margin": "actual"}).assign(prediction=0.)
        with self.assertRaises(ValueError):
            e.aligned(frame.iloc[:-1], self.y, "margin")
        with self.assertRaises(ValueError):
            e.aligned(frame.assign(actual=1.), self.y, "margin")

    def test_gate_registry_and_reuse(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            col = e.cols(e.WIN)[0]
            context = dict(dataset="test", components={col: "test-parent"})
            e.lab.write(root / e.lab.REGISTRY, dict(models={"test-parent": dict(target=e.WIN)}))
            e.lab.write(root / e.lab.MASTER, dict(runs=[]))
            p = e.walk(self.x, self.y, e.WIN, "hard")
            scores = e.summarize(self.x, self.y, e.WIN, p)
            args = root, self.x, self.y, context, e.WIN, "hard", p, scores
            key = e.persist(*args)
            self.assertEqual(e.persist(*args), key)
            self.assertEqual(e.lab.read(root / e.lab.MASTER)["runs"][0]["stage"], "ensemble")
            np.testing.assert_allclose(e.lab.infer(key, self.x.loc[p.index], root), p)

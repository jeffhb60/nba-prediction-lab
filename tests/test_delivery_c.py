import unittest

import test_experiments as fixtures

if fixtures.READY:
    import numpy as np
    import pandas as pd
    import selection_lab as s


@unittest.skipUnless(fixtures.READY, "Install requirements-modeling.txt")
class SelectionTests(unittest.TestCase):
    def setUp(self):
        rng = np.random.default_rng(85)
        self.y = pd.DataFrame(dict(season=np.repeat(s.e.SEASONS, 80),
                                   game_date=pd.date_range("2021-01-01", periods=320),
                                   home_win=np.tile([1, 0], 160), total=rng.normal(225, 10, 320)))
        self.X = pd.DataFrame({col: rng.random(320) for t in s.RECIPES for col in s.e.cols(t)})
        self.X["history"] = np.tile([0, 9, 10, 20], 80)

    def test_future_labels(self):
        altered = self.y.copy()
        altered.loc[160:, "home_win"] = 1-altered.loc[160:, "home_win"]
        for method in s.CAL:
            p, q = [s.evaluate(self.X, frame, s.WIN, "disagreement", method)[2]
                    for frame in (self.y, altered)]
            self.assertEqual(len(p), 160)
            self.assertTrue(p.between(0, 1).all())
            np.testing.assert_array_equal(p.iloc[:80], q.iloc[:80])

    def test_holdout(self):
        self.y.loc[319, "season"] = "2025-26"
        with self.assertRaises(ValueError):
            s.evaluate(self.X, self.y, "total", "ridge", "raw")

    def test_switch_and_widths(self):
        _, _, p, _, intervals = s.evaluate(self.X, self.y, "total", "tuned-rf-ridge", "raw")
        np.testing.assert_allclose(p.iloc[:4], [self.X.loc[i, s.e.cols("total")[j]]
                                               for i, j in zip(range(80, 84), [3, 3, 2, 2])])
        self.y.loc[80:, "total"] += 500
        changed = s.evaluate(self.X, self.y, "total", "tuned-rf-ridge", "raw")[-1]
        for level in ("80", "95"):
            self.assertEqual(intervals["2022-23"][level]["radius"], changed["2022-23"][level]["radius"])
            self.assertNotEqual(intervals["2022-23"][level]["coverage"], changed["2022-23"][level]["coverage"])
        self.assertGreaterEqual(intervals["2022-23"]["95"]["radius"],
                                intervals["2022-23"]["80"]["radius"])

    def test_reliability_edges(self):
        d = s.reliability([0, 1], [0., 1.])
        self.assertEqual(d["ece"], 0)
        self.assertEqual(len(d["bins"]), 2)

    def test_paired_bounds(self):
        np.testing.assert_allclose(s.bound(self.y, pd.Series(np.ones(len(self.y)))), [1, 1])

    def test_selection_guard(self):
        control = dict(target="margin", model="ridge", scores={"mae": 11},
                       ci=[0, 0], seasons={"a": 0, "b": 0}, components=1)
        other = dict(control, model="fade", scores={"mae": 10}, ci=[-.1, 2],
                     seasons={"a": .2, "b": 1})
        rows = [control, other]
        self.assertEqual(s.decide(rows, "margin")["champion"], "ridge")
        other["ci"][0] = .1
        self.assertEqual(s.decide(rows, "margin")["champion"], "fade")
        other["seasons"]["a"] = -.1
        self.assertEqual(s.decide(rows, "margin")["champion"], "ridge")

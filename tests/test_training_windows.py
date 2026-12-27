import unittest
import test_experiments as fixtures

if fixtures.READY:
    import experiments as lab
    import logistic_elo as hybrid
    import elo_baseline as elo
    import training_windows as windows


@unittest.skipUnless(fixtures.READY, "Install requirements-modeling.txt")
class WindowTests(unittest.TestCase):
    def setUp(self):
        f = fixtures.ExperimentTests()
        self.addCleanup(f.doCleanups)
        f.setUp()
        self.root = f.root
        x, y, fp = lab.development(f.root)
        x["home_history_games"] = 0
        state = elo.Elo()
        trace = elo.replay(y.assign(home_team_id="A", away_team_id="B"), state)
        self.data = (x, y, fp, trace, state)

    def test_fit_and_advance(self):
        y = self.data[1]
        hy = y.tail(2).assign(season=lab.LOCKED).rename(index=lambda s: "h"+s)
        for target in lab.TARGETS:
            _, oof, info = windows.fit(self.data, target, 3)
            self.assertEqual(len(oof), 8)
            self.assertEqual(info["training_seasons"], list(lab.SEASONS[-3:]))
            self.assertTrue(all(f["train"] == 6 for f in info["folds"].values()))
        self.assertEqual(list(hybrid.refit_index(y, hy, 3)), list(y.tail(4).index)+list(hy.index))
        self.assertEqual(len(hybrid.refit_index(y, hy, None)), 40)
        self.assertRaises(ValueError, hybrid.refit_index, y, hy, 2)

    def test_matched_reuse(self):
        first, seasons, bands = windows.compare(self.data, "total", self.root)
        second, _, _ = windows.compare(self.data, "total", self.root)
        self.assertEqual(list(first.run_id), list(second.run_id))
        self.assertEqual(len(seasons), 20)
        self.assertEqual(bands.games.sum(), 40)
        rows = lab.read(self.root / lab.MASTER)["runs"]
        self.assertEqual(len(rows), 5)
        self.assertTrue(all(r["parent"] == first.loc["all", "run_id"] for r in rows if r["window"]))
        key = first.loc["3", "run_id"]
        (self.root / "artifacts/runs" / key / "model.joblib").write_bytes(b"bad")
        self.assertRaisesRegex(ValueError, "artifact changed", windows.compare,
                               self.data, "total", self.root)

    def test_reject_holdout(self):
        x, y, fp, trace, state = self.data
        bad = (x, y.assign(season=lab.LOCKED), fp, trace, state)
        for target in lab.TARGETS:
            self.assertRaises(ValueError, windows.fit, bad, target, 5)

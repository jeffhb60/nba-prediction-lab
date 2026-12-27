import unittest
import test_experiments as fixtures

if fixtures.READY:
    import pandas as pd
    import numpy as np
    import experiments as lab
    import logistic_elo as hybrid
    import logistic_baseline as logit
    import elo_baseline as elo
    import home_benchmark as prior


@unittest.skipUnless(fixtures.READY, "Install requirements-modeling.txt")
class HybridTests(unittest.TestCase):
    def setUp(self):
        fixture = fixtures.ExperimentTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.root = fixture.root
        self.x, self.y, self.fp = lab.development(self.root)
        self.games = self.y.assign(home_team_id="A", away_team_id="B")
        self.state = elo.Elo()
        self.trace = elo.replay(self.games, self.state)

    def test_one_added_predictor(self):
        matrix = hybrid.design(self.x, self.trace)
        self.assertEqual(list(matrix), list(logit.FEATURES)+[hybrid.GAP])
        self.assertEqual(len(matrix.columns), 36)
        self.assertRaises(ValueError, hybrid.design, self.x, self.trace.iloc[::-1])

    def test_evening_results_do_not_change_same_day_inputs(self):
        games = self.games.copy()
        games.iloc[0, games.columns.get_loc("home_win")] = 1
        new = hybrid.design(self.x, elo.replay(games, elo.Elo()))
        old = hybrid.design(self.x, self.trace)
        pd.testing.assert_frame_equal(old.iloc[:2], new.iloc[:2])
        self.assertNotEqual(old[hybrid.GAP].iloc[2], new[hybrid.GAP].iloc[2])

    def test_holdout_blocked(self):
        with self.assertRaises(ValueError):
            hybrid.train(logit.pipeline(), self.x, self.y.assign(season="2025-26"),
                         self.fp, self.trace, self.state)

    def test_reload_and_rollover(self):
        model, oof, summary = hybrid.train(logit.pipeline(), self.x, self.y, self.fp,
                                           self.trace, self.state)
        key = prior.save_once(model, oof, summary, self.root, name=hybrid.NAME)
        sample = self.x[hybrid.BASE].iloc[:1].assign(home_team_id="A", away_team_id="B",
                  season="2025-26", game_date="2025-10-30")[hybrid.INPUTS]
        gap = .75*(self.state.ratings["A"] - self.state.ratings["B"])
        expected = model.pipeline.predict_proba(sample[hybrid.BASE].assign(pregame_elo_gap=gap))[:,1]
        np.testing.assert_allclose(lab.infer(key, sample, self.root), expected)
        self.assertRaises(ValueError, model.predict_proba, sample.assign(game_date="2024-01-01"))
        self.assertRaises(ValueError, model.predict_proba, sample.assign(home_team_id="unknown"))

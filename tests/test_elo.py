import unittest

import test_experiments as fixtures

if fixtures.READY:
    import numpy as np
    import pandas as pd
    from sklearn.dummy import DummyClassifier
    import experiments as lab
    import elo_baseline as elo
    import home_benchmark as prior


@unittest.skipUnless(fixtures.READY, "Install requirements-modeling.txt")
class EloTests(unittest.TestCase):
    def setUp(self):
        fixture = fixtures.ExperimentTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.root = fixture.root
        self.x, self.y, self.fp = lab.development(self.root)
        self.frame = self.y.assign(home_team_id="A", away_team_id="B")

    def test_same_date_and_later_changes(self):
        a = self.frame.iloc[:4].copy()
        b = a.copy()
        b.iloc[0, b.columns.get_loc("home_win")] = 1
        first = elo.replay(a, elo.Elo())
        second = elo.replay(b, elo.Elo())
        expected = 1/(1+10**(-65/400))
        np.testing.assert_allclose(first.prediction.iloc[:2], expected)
        np.testing.assert_allclose(second.prediction.iloc[:2], expected)
        self.assertGreater(second.prediction.iloc[2], first.prediction.iloc[2])
        pd.testing.assert_frame_equal(first, elo.replay(a.iloc[::-1], elo.Elo()).loc[a.index])

    def test_regression_and_zero_sum(self):
        state = elo.Elo()
        trace = elo.replay(self.frame.iloc[:1], state)
        self.assertAlmostEqual(sum(state.ratings.values()), 3000)
        self.assertAlmostEqual(state.ratings["A"], 1500-20*trace.prediction.iloc[0])
        state.start("2007-08")
        self.assertAlmostEqual(state.ratings["A"], 1500-15*trace.prediction.iloc[0])
        self.assertRaises(ValueError, state.start, "2009-10")

    def test_scope_and_replay_cutoff(self):
        self.assertRaises(ValueError, elo.train, self.frame.assign(season="2025-26"), self.fp)
        state = elo.Elo()
        elo.replay(self.frame, state)
        self.assertRaises(ValueError, elo.replay, self.frame, state)
        self.assertRaises(ValueError, state.predict_proba, self.frame[elo.FIELDS].tail(1))
        self.assertRaises(ValueError, state.quote, "A", "A")

    def test_compare_and_load(self):
        run = lab.fit_experiment(DummyClassifier(strategy="prior"), "home_win",
                                 ["home_history_games"], root=self.root)
        ref = prior.save_once(*run, self.root)
        state, oof, summary, trace = elo.train(self.frame, self.fp)
        self.assertEqual(len(oof), 8)
        self.assertEqual(elo.reference(self.root, self.frame, oof, self.fp)["run_id"], ref)
        self.assertRaises(AssertionError, elo.reference, self.root, self.frame, oof.iloc[::-1], self.fp)
        key = prior.save_once(state, oof, summary, self.root, name=elo.NAME)
        self.assertEqual(key, prior.save_once(state, oof, summary, self.root, name=elo.NAME))
        future = self.frame[elo.FIELDS].tail(1).assign(season="2025-26", game_date="2025-11-01")
        original = state.ratings.copy()
        np.testing.assert_allclose(lab.infer(key, future, self.root), state.predict_proba(future)[:,1])
        self.assertEqual(original, state.ratings)
        self.assertRaises(ValueError, state.predict_proba, future.assign(home_team_id="unknown"))

    def test_source_alignment(self):
        g = self.frame.assign(game_id=self.frame.index, season_id="nba:season:"+self.y.season,
                              game_type="regular_season", home_score=100+self.y.margin, away_score=100)
        self.assertEqual(len(elo.fixtures(g, self.y)), len(g))
        self.assertRaises(ValueError, elo.fixtures, g.assign(home_score=87), self.y)

import unittest
import test_experiments as fixtures

if fixtures.READY:
    import numpy as np
    import pandas as pd
    import score_lab as s
    import score_sim as sim
    import score_review as review


@unittest.skipUnless(fixtures.READY, "Install requirements-modeling.txt")
class ScoreTests(unittest.TestCase):
    def setUp(self):
        rng = np.random.default_rng(109)
        self.y = pd.DataFrame(dict(game_date=pd.date_range("2021-01-01", periods=320),
                                   season=np.repeat(s.e.SEASONS, 80),
                                   home_win=np.tile([0, 1], 160),
                                   total=2*rng.integers(90, 130, 320),
                                   margin=np.tile([-10, 12], 160)))
        self.X = pd.DataFrame(dict(home_score=rng.uniform(100, 120, 320),
                                   away_score=rng.uniform(95, 115, 320),
                                   history=np.tile(np.arange(80), 4)))

    def test_reconstruction(self):
        actual = s.derived(s.scores(self.y))
        np.testing.assert_array_equal(actual.margin, self.y.margin)
        np.testing.assert_array_equal(actual.total, self.y.total)
        self.y.loc[0, "total"] += 1
        with self.assertRaises(ValueError):
            s.scores(self.y)

    def test_same_day_history(self):
        y = self.y.iloc[:6].copy()
        y.loc[1, "game_date"] = y.loc[0, "game_date"]
        g = y[["season", "game_date"]].assign(home_team_id="a", away_team_id="b")
        earlier = s.histories(g, y)
        y.loc[0, "total"] += 60
        later = s.histories(g, y)
        pd.testing.assert_frame_equal(earlier.iloc[:2], later.iloc[:2])
        self.assertNotEqual(earlier.home_venue.iloc[2], later.home_venue.iloc[2])

    def test_past_errors_only(self):
        changed = self.y.copy()
        changed.loc[80:, "total"] += 60
        for method in s.METHODS:
            p = sim.walk(method, self.X, self.y, 100)[1]
            q = sim.walk(method, self.X, changed, 100)[1]
            pd.testing.assert_frame_equal(p.iloc[:80], q.iloc[:80])
            self.assertFalse(p.iloc[-80:].equals(q.iloc[-80:]))

    def test_draws(self):
        model = sim.Simulation("conditional", 300).fit(self.X, s.scores(self.y))
        p = model.predict(self.X.head())
        pd.testing.assert_frame_equal(p, model.predict(self.X.head().iloc[::-1]).iloc[::-1])
        np.testing.assert_allclose(p.home_score-p.away_score, p.margin)
        np.testing.assert_allclose(p.home_score+p.away_score, p.total)
        np.testing.assert_allclose(p.home_win+p.away_win, 1.)
        self.assertTrue((p.close+p.blowout <= 1).all())
        self.assertEqual(len(sim.intervals(self.y.head(), p)), 8)

    def test_no_ties(self):
        points = sim.integer_scores(np.full((500, 2), 110.), np.random.default_rng(2))
        self.assertTrue(np.all(np.abs(points[:, 0]-points[:, 1]) == 1))
        self.assertTrue((points[:, 0] > points[:, 1]).any())
        self.assertTrue((points[:, 0] < points[:, 1]).any())

    def test_holdout(self):
        self.y.loc[319, "season"] = "2025-26"
        with self.assertRaises(ValueError):
            sim.walk("normal", self.X, self.y, 10)

    def test_matched_rows(self):
        base = s.derived(self.X)
        base[s.WIN] = .55
        base.loc[:159, s.WIN] = np.nan
        rows = review.compare(self.y, base, base, "control")
        self.assertEqual([r["games"] for r in rows], [320, 320, 320, 320, 160])
        self.assertTrue(all(r["gain"] == 0 and not r["candidate"] for r in rows))

    def test_joint_and_separate(self):
        X = self.X.rename(columns={"home_score": "home_venue", "away_score": "away_venue"})
        for family in ("ridge", "multi-ridge"):
            model = s.Direct(family).fit(X, s.scores(self.y))
            self.assertEqual(model.predict(X).shape, (320, 2))

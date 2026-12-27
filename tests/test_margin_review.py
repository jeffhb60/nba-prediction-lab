import unittest
import test_experiments as fixtures

if fixtures.READY:
    import pandas as pd
    import numpy as np
    import margin_review as m


@unittest.skipUnless(fixtures.READY, "Install requirements-modeling.txt")
class MarginReviewTests(unittest.TestCase):
    def setUp(self):
        self.f = pd.DataFrame(dict(game_date=pd.date_range("2025-10-21", periods=4),
            home_team_id=["A","B","A","B"], away_team_id=["B","A","B","A"],
            home_win=[1,0,1,0], margin=[5,-20,30,-1], history=[0,9,10,40],
            champion_margin=[3,-15,5,-5], champion_home_win=[.51,.2,.75,.6],
            challenger_home_win=[.49,.1,.7,.4], overtime=["unknown"]*4))
        self.d = pd.DataFrame(dict(actual=[5,-12,21,-10],prediction=[3,-13,4,-7],history=[2,9,12,40]))

    def test_reconciliation(self):
        result=m.analyze(self.f, self.d)
        for groups in result["breakdown"].values():
            self.assertAlmostEqual(sum(r["contribution"] for r in groups),result["change"])
        for groups in result["slices"].values():
            self.assertAlmostEqual(sum(r["excess_points"] for r in groups),result["excess_points"])
        self.assertEqual(result["largest"][0]["actual"],30)
        self.assertAlmostEqual(result["teams"][0]["bias"], -result["teams"][1]["bias"])

    def test_signed_favorites(self):
        f=m.diagnostics(pd.DataFrame(dict(prediction=[8,-8],actual=[13,-13],history=[0,1])))
        self.assertEqual(f.favorite_error.mean(),-5)
        self.assertEqual(f.error.mean(),0)

    def test_disagreement(self):
        rows=m.winner_review(self.f)
        self.assertEqual(rows[2]["games"],2)
        self.assertEqual(rows[2]["challenger_correct"],1)
        self.assertEqual(sum(r["games"] for r in rows[3:]),4)

    def test_overtime(self):
        players=pd.DataFrame([(0,"A",i,"53:00") for i in range(5)]+
                             [(0,"B",i,53.) for i in range(5)],
                             columns=["canonical_game_id","canonical_team_id","PLAYER_ID","MIN"])
        self.assertEqual(m.overtime(players,self.f)[0],"likely_OT")
        players.at[0,"MIN"]=None
        self.assertEqual(m.overtime(players,self.f)[0],"unknown")

    def test_missing_band(self):
        d=m.diagnostics(self.d)
        t=m.diagnostics(self.d.assign(prediction=35))
        groups=m.decompose(d,t,"predicted_band")
        self.assertIsNone(next(r["within"] for r in groups if r["group"]=="30+"))

    def test_bad_probability(self):
        with self.assertRaises(ValueError):
            m.winner_review(self.f.assign(champion_home_win=1.1))

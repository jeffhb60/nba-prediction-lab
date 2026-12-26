import importlib.util
import unittest
from research_features import build_season

@unittest.skipUnless(importlib.util.find_spec('pandas'), 'Optional research environment')
class FeatureTests(unittest.TestCase):
    def test_prior_date_and_labels(self):
        import pandas as pd
        s = '2024-25'
        games = pd.DataFrame([dict(game_id=str(i), season_id='nba:season:'+s,
            game_type='regular_season', home_team_id='A', away_team_id='B',
            home_score=100+i, away_score=90, neutral_site=None, game_date=d)
            for i,d in enumerate(['2024-10-01','2024-10-01','2024-10-02'])])
        features = pd.DataFrame([dict(canonical_game_id=str(i), canonical_team_id=t,
            season=s, definition_version='historical-features-v1', game_type='regular_season',
            history_games=i, rest_days=1, last10_margin=3 if t=='A' else 1,
            home_score=999) for i in range(3) for t in 'AB'])
        x,y = build_season(games, features,s)
        self.assertTrue(x.prior_league_points.iloc[:2].isna().all())
        self.assertEqual(x.prior_league_points.iloc[2],95.25)
        self.assertEqual(x.diff_last10_margin.tolist(),[2,2,2])
        self.assertTrue(x.neutral_site.isna().all())
        self.assertNotIn('home_home_score',x)
        games.loc[2,'home_score']=200
        x2,y2=build_season(games,features,s)
        pd.testing.assert_frame_equal(x,x2)
        self.assertNotEqual(y.margin.iloc[2],y2.margin.iloc[2])

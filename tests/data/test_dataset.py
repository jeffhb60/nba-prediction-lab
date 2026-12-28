import importlib.util
import unittest
from research_dataset import folds, audit_timing

@unittest.skipUnless(importlib.util.find_spec('pandas'), 'Optional research environment')
class DatasetTests(unittest.TestCase):
    def test_folds(self):
        import pandas as pd
        seasons = ['2020-21','2021-22','2022-23','2023-24','2024-25']
        y = pd.DataFrame({'season': seasons, 'game_date': pd.to_datetime([s[:4]+'-12-01' for s in seasons])})
        self.assertEqual([len(t) for _,t,v in folds(y)], [1,2,3,4])
        y.loc[4,'season'] = '2025-26'
        with self.assertRaises(ValueError): list(folds(y))

    def test_timing(self):
        import pandas as pd
        g = pd.DataFrame({'game_id':['a','b','c'], 'game_date':['2024-10-01','2024-10-01','2024-10-02']})
        f = pd.DataFrame({'canonical_game_id':['a','b','c'], 'canonical_team_id':['A']*3,
                          'game_date':g.game_date, 'history_games':[0,0,2], 'last5_margin':[None]*3})
        audit_timing(g,f)
        f.loc[2,'last5_margin'] = 1
        with self.assertRaises(ValueError): audit_timing(g,f)
        f.loc[2,'last5_margin'] = None
        f.loc[1,'history_games'] = 1
        with self.assertRaises(ValueError): audit_timing(g,f)

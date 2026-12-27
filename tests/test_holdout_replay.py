from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import test_experiments as fixtures

if fixtures.READY:
    import pandas as pd
    import holdout_replay as h
    import holdout_report as report


@unittest.skipUnless(fixtures.READY, "Install requirements-modeling.txt")
class ReplayTests(unittest.TestCase):
    def setUp(self):
        self.games = pd.DataFrame(dict(season=[h.SEASON]*3,
            game_date=pd.to_datetime(["2025-10-21", "2025-10-21", "2025-10-24"]),
            home_team_id=["a","c","a"], away_team_id=["b","d","c"]))
        self.x = pd.DataFrame(dict(home_history_games=[0,0,1], away_history_games=[0,0,1]))
        self.y = pd.DataFrame(dict(total=[220,210,221], margin=[10,-6,9]))
        self.state = h.cold.History()

    def test_explicit_confirmation_before_read(self):
        with patch.object(h, "snapshot") as spy:
            with self.assertRaises(PermissionError):
                h.replay(Path("."), {})
            spy.assert_not_called()

    def test_pin(self):
        with self.assertRaises(ValueError):
            h.selected({"replacement": True})

    def test_entire_day_precedes_updates(self):
        def quote(X, extra):
            self.assertNotIn("margin", X)
            return extra
        original = h.chronology(self.state,self.games,self.x,self.y,quote)
        self.y.at[0,"margin"] = -10
        after = h.chronology(self.state,self.games,self.x,self.y,quote)
        pd.testing.assert_frame_equal(original.iloc[:2], after.iloc[:2])
        self.assertNotEqual(original.elo_gap.iloc[2],after.elo_gap.iloc[2])
        self.assertFalse(self.state.current)

    def test_bad_history(self):
        self.x.at[0,"away_history_games"] = 1
        with self.assertRaises(ValueError):
            h.chronology(self.state,self.games,self.x,self.y,lambda x,z:z)

    def test_reject_live(self):
        self.games["season"] = "2026-27"
        with self.assertRaises(ValueError):
            h.chronology(self.state,self.games,self.x,self.y,lambda x,z:z)

    def test_reuse_and_tamper(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root/h.OUT/"replay"
            folder.mkdir(parents=True)
            path = folder/"predictions.parquet"
            self.x.to_parquet(path)
            policy = {"version":"test"}
            h.lab.write(folder.parent/"protocol.json",policy)
            h.lab.write(folder/"32_replay.json",dict(policy=policy,predictions_sha256=h.lab.digest(path)))
            with patch.object(h,"snapshot") as spy:
                frame,_ = h.replay(root,dict(policy=policy),confirm=True)
                pd.testing.assert_frame_equal(frame,self.x)
                spy.assert_not_called()
            path.write_bytes(b"changed")
            with self.assertRaises(ValueError):
                h.saved(root,policy)

    def test_thresholds(self):
        values = dict(mae=11.25,coverage80=.76,coverage95=.98)
        self.assertTrue(all(report.gates("margin",values).values()))
        self.assertFalse(report.gates("margin",dict(values,mae=11.251))["mae"])
        self.assertFalse(report.gates("home_win",{})["ece"])

    def test_constant_feature(self):
        drift = report.shift(pd.Series([2.,2.]),pd.Series([3.,None]))
        self.assertIsNone(drift["standardized_shift"])
        self.assertEqual(drift["missing_shift"],.5)

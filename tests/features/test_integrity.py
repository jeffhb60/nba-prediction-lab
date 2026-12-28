import importlib.util
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock

from research_data import Hub, CheckError
from research_integrity import compare, dictionary, matchup, raw_inputs, replay

S = "2024-25"


class ScopeTests(unittest.TestCase):
    def test_locked(self):
        for season in ("2025-26", "2026-27"):
            with self.assertRaises(CheckError):
                Hub.integrity_export(None, "team-box-scores", season)

    def test_dictionary(self):
        self.assertEqual(len(dictionary()), 131)


@unittest.skipUnless(importlib.util.find_spec("pandas"), "Optional research dependencies")
class ReplayTests(unittest.TestCase):
    def setUp(self):
        import pandas as pd
        games, boxes, players = [], [], []
        for i, day in enumerate(pd.date_range("2024-10-01", periods=32)):
            game = str(i)
            games.append(dict(game_id=game, game_date=day, home_team_id="A", away_team_id="B",
                              home_score=100+i, away_score=90, neutral_site=None,
                              season_id="nba:season:"+S, game_type="regular_season"))
            for team, score in [("A", 100+i), ("B", 90)]:
                boxes.append(dict(game_id=game, team_id=team, points=score, assists=20,
                                  turnovers=10, steals=3, blocks=1, field_goals_attempted=90,
                                  free_throws_attempted=0, offensive_rebounds=0))
                for p in range(6):
                    players.append(dict(canonical_game_id=game, canonical_team_id=team,
                                        PLAYER_ID=team+str(p), MIN="20:00", season=S))
        self.g, self.b, self.p = map(pd.DataFrame, (games, boxes, players))

    def test_replay(self):
        import pandas as pd
        f, league = replay(self.g, self.b, self.p, S)
        self.assertTrue(pd.isna(f.loc[("4", "A"), "last5_points"]))
        self.assertEqual(f.loc[("5", "A"), "last5_points"], 102)
        self.assertEqual(f.loc[("10", "A"), "opponent_last10_margin"], -14.5)
        self.assertEqual(f.loc[("15", "A"), "last5_adjusted_margin"], 5.5)
        self.assertEqual(f.loc[("20", "A"), "last20_net_rating"], 19.5)
        self.assertAlmostEqual(f.loc[("2", "A"), "previous_top5_minutes_share"], 5/6)
        self.assertEqual(f.loc[("2", "A"), "previous_two_games_player_overlap"], 6)
        self.assertEqual(league["2"], 95.25)
        self.assertEqual(set(matchup(self.g, f, league)), set(dictionary()))
        bad = f.copy()
        bad.loc[("5", "A"), "last5_points"] = 103
        self.assertEqual(compare(bad, f), {"last5_points": 1})

    def test_perturbation(self):
        import pandas as pd
        before, league = replay(self.g, self.b, self.p, S)
        self.g.loc[21, "home_score"] += 50
        self.b.loc[42, "points"] += 50
        self.p.loc[21*12, "MIN"] = "0"
        after, changed = replay(self.g, self.b, self.p, S)
        mask = before.index.get_level_values(0).astype(int) <= 21
        pd.testing.assert_frame_equal(before[mask], after[mask])
        pd.testing.assert_series_equal(league.iloc[:22], changed.iloc[:22])
        self.assertNotEqual(league["22"], changed["22"])
        self.assertEqual(after.loc[("22", "A"), "previous_two_games_player_overlap"], 5)

    def test_duplicate_player(self):
        import pandas as pd
        with self.assertRaisesRegex(ValueError, "duplicate"):
            replay(self.g, self.b, pd.concat([self.p, self.p.iloc[:1]]), S)

    @unittest.skipUnless(importlib.util.find_spec("pyarrow"), "Optional parquet support")
    def test_cache(self):
        with TemporaryDirectory() as d:
            hub = Mock()
            hub.integrity_export.side_effect = [self.b.to_parquet(), self.p.to_parquet()]
            raw_inputs(S, hub, Path(d))
            raw_inputs(S, None, Path(d))
            (Path(d) / S / "team-box-scores.parquet").write_bytes(b"bad")
            with self.assertRaisesRegex(ValueError, "checksum"):
                raw_inputs(S, None, Path(d))

    @unittest.skipUnless(importlib.util.find_spec("research_dataset"), "Requires Phase 2.3")
    def test_export_comparison(self):
        from research_integrity import audit_season
        f, league = replay(self.g, self.b, self.p, S)
        x = matchup(self.g, f, league)
        f = f.rename_axis(["canonical_game_id", "canonical_team_id"]).reset_index()
        f["game_date"] = f.canonical_game_id.map(self.g.set_index("game_id").game_date)
        f["game_type"] = "regular_season"
        f["definition_version"] = "historical-features-v1"
        f["season"] = S
        from research_features import build_season
        x = x[build_season(self.g, f, S)[0].columns]
        report = audit_season(self.g, f, self.b, self.p, S, x)
        self.assertFalse(report["predictor_mismatches"])
        self.assertFalse(report["hub_mismatches"])
        self.assertEqual(report["venue"]["unknown"], 32)

    def test_same_date_player_ambiguity(self):
        import pandas as pd
        from research_integrity import ambiguous_groups
        other = self.g.copy()
        other["game_id"] = "z" + other.game_id
        other["home_team_id"], other["away_team_id"] = "C", "D"
        boxes, logs = self.b.copy(), self.p.copy()
        boxes["game_id"] = "z" + boxes.game_id
        logs["canonical_game_id"] = "z" + logs.canonical_game_id
        boxes["team_id"] = boxes.team_id.map({"A": "C", "B": "D"})
        logs["canonical_team_id"] = logs.canonical_team_id.map({"A": "C", "B": "D"})
        logs["PLAYER_ID"] = "z" + logs.PLAYER_ID
        logs.loc[24, "PLAYER_ID"] = "A0"
        g, b, p = [pd.concat([a, extra], ignore_index=True) for a, extra in
                   [(self.g, other), (self.b, boxes), (self.p, logs)]]
        self.assertEqual(ambiguous_groups(g, p), {("2", "A"), ("z2", "C")})
        f, _ = replay(g, b, p, S)
        for prefix, team in [("", "A"), ("z", "C")]:
            share = f.xs(team, level=1).previous_top5_minutes_share
            overlap = f.xs(team, level=1).previous_two_games_player_overlap
            self.assertEqual(list(share[share.isna()].index), [prefix+"0", prefix+"3"])
            self.assertEqual(list(overlap[overlap.isna()].index),
                             [prefix+i for i in ("0", "1", "3", "4")])
            self.assertEqual(f.loc[(prefix+"5", team), "last5_points"], 102)
        self.assertEqual(f.loc[("3", "B"), "previous_two_games_player_overlap"], 6)

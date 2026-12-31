"""Synthetic prior-date, player-identity and rate checks for Phase 4A."""
from importlib.util import find_spec
import unittest

READY = all(find_spec(n) for n in ("numpy","pandas","sklearn","joblib","pyarrow"))
if READY:
    import numpy as np
    import pandas as pd
    from nba_prediction_lab.features import advanced_features as af


def fixture(n=22):
    season = "2024-25"
    games, boxes, players = [], [], []
    for i in range(n):
        game = f"g{i:03d}"
        day = pd.Timestamp("2024-10-01") + pd.Timedelta(days=i)
        games.append(dict(game_id=game, season_id="nba:season:"+season, game_type="regular_season",
                          game_date=str(day.date()), home_team_id="A", away_team_id="B",
                          home_score=110+i, away_score=90+i))
        for team, score in (("A",110+i), ("B",90+i)):
            boxes.append(dict(game_id=game, team_id=team, points=score, field_goals_made=40,
                              field_goals_attempted=80, three_pointers_made=10, free_throws_attempted=20,
                              offensive_rebounds=10, defensive_rebounds=30, turnovers=15, player_seconds=14400))
            for j in range(6):
                players.append(dict(season=season, canonical_game_id=game, canonical_team_id=team,
                                    PLAYER_ID=team+str(j), MIN=40 if j < 5 else 0, PTS=score/5 if j < 5 else 0))
    return tuple(pd.DataFrame(x) for x in (games,boxes,players))


@unittest.skipUnless(READY, "Install research/modeling dependencies")
class AdvancedFeaturesTests(unittest.TestCase):
    def test_full_windows_rates_and_player_summary(self):
        g,b,p = fixture()
        x = af.build(g,b,p,"2024-25")
        self.assertEqual(list(x), list(af.COLUMNS))
        self.assertTrue(x.iloc[0].isna().all())
        self.assertTrue(np.isnan(x.loc["g004","adv_home_last5_efg"]))
        self.assertAlmostEqual(x.loc["g005","adv_home_last5_efg"],56.25)
        self.assertAlmostEqual(x.loc["g005","adv_home_last5_possessions"],93.8)
        self.assertEqual(len(x.columns), 134)
        self.assertFalse(any("pace" in col for col in x.columns))
        self.assertEqual(x.loc["g005","adv_home_last5_rotation_size"],5)
        self.assertAlmostEqual(x.loc["g005","adv_home_last5_minutes_hhi"],.2)
        self.assertAlmostEqual(x.loc["g005","adv_home_last5_top3_points_share"],.6)
        self.assertEqual(x.loc["g020","adv_home_momentum_points_5_20"],7.5)
        self.assertEqual(x.loc["g005","adv_match5_home_efg_gap"],0)

    def test_target_and_future_outcomes_participation_cannot_leak(self):
        g,b,p = fixture()
        original = af.build(g,b,p,"2024-25")
        mask = g.game_id >= "g010"
        ids = set(g.loc[mask,"game_id"])
        g.loc[mask,"home_score"] += 20
        b.loc[b.game_id.isin(ids) & b.team_id.eq("A"),"points"] += 20
        p.loc[p.canonical_game_id.isin(ids) & p.PLAYER_ID.eq("A5"),["MIN","PTS"]] = [30,15]
        changed = af.build(g,b,p,"2024-25")
        pd.testing.assert_frame_equal(original.loc[:"g010"], changed.loc[:"g010"], check_exact=True)
        self.assertNotEqual(original.loc["g011","adv_home_last5_rotation_size"], changed.loc["g011","adv_home_last5_rotation_size"])

    def test_missing_and_ambiguous_membership_remain_missing(self):
        g,b,p = fixture()
        p.loc[p.canonical_game_id.eq("g001") & p.PLAYER_ID.eq("A0"),"MIN"] = None
        x = af.build(g,b,p,"2024-25")
        self.assertTrue(np.isnan(x.loc["g005","adv_home_last5_rotation_size"]))
        self.assertEqual(x.loc["g007","adv_home_last5_rotation_size"],5)
        self.assertEqual(x.loc["g005","adv_home_last5_efg"],56.25)
        self.assertTrue(np.isnan(af.safe_ratio(3,0)))

    def test_strict_keys_and_season_boundary(self):
        g,b,p = fixture()
        with self.assertRaises(ValueError):
            af.build(g,b,p,"2025-26")
        with self.assertRaises(ValueError):
            af.build(g,pd.concat([b,b.iloc[:1]]),p,"2024-25")
        with self.assertRaises(ValueError):
            af.build(g,b,pd.concat([p,p.iloc[:1]]),"2024-25")
        state = af.History()
        state.observe("2024-10-01", {})
        with self.assertRaises(ValueError):
            state.quote("2024-10-01","A","B")

    def test_hub_crosscheck_rejects_changed_rate(self):
        g,b,p = fixture()
        x = af.build(g,b,p,"2024-25")
        rows = []
        for game in g.game_id:
            for side, team in (("home","A"),("away","B")):
                row = dict(canonical_game_id=game,canonical_team_id=team)
                for w in af.WINDOWS:
                    for key,name in af.HUB_MAP.items():
                        row[f"last{w}_{name}"] = x.at[game,f"adv_{side}_last{w}_{key}"]
                rows.append(row)
        f = pd.DataFrame(rows)
        af.crosscheck(g,f,x)
        f.loc[f.canonical_game_id.eq("g005"),"last5_effective_field_goal_pct"] += 1
        with self.assertRaises(ValueError):
            af.crosscheck(g,f,x)

    def test_manifest_tamper_rejected(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from unittest.mock import patch
        from nba_prediction_lab.research import experiments as lab
        g,b,p = fixture()
        x = af.build(g,b,p,"2024-25")
        context = {"development":"fixture"}
        meta = dict(version=af.VERSION, context=context, groups={k:list(v) for k,v in af.GROUPS.items()},
                    columns=list(x),rows=len(x),scope="retrospective_development_only",audit="REPLAY_MATCH",
                    coverage=af.coverage(x))
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            with patch.object(af,"prepare",return_value=(x,meta)), patch.object(af,"source_context",return_value=context):
                af.export(root)
                pd.testing.assert_frame_equal(x, af.load(root)[0])
                path = root/af.STORE/"predictors.parquet"
                path.write_bytes(path.read_bytes()+b"tampered")
                with self.assertRaises(ValueError):
                    af.load(root)

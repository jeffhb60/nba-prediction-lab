import importlib.util
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock

from research_data import Hub, CheckError, endpoint

READY = all(importlib.util.find_spec(p) for p in ("sklearn", "pandas", "pyarrow", "joblib"))
if READY:
    import pandas as pd
    import experiments as lab
    import season_refresh as sr
    import final_evaluation as final
    import test_experiments


class ScopeTests(unittest.TestCase):
    def test_independent_scope(self):
        hub = Mock(schemas={"games": [], "regular-team-games": []})
        self.assertRaises(CheckError, endpoint, "games", "2025-26")
        self.assertRaises(CheckError, Hub.refresh_export, hub, "games", "2026-27")
        self.assertRaises(CheckError, Hub.refresh_export, hub, "regular-team-games", "2025-26")
        Hub.refresh_export(hub, "regular-team-games", "2026-27")
        self.assertNotIn("game_type", hub._download.call_args.args[0])


@unittest.skipUnless(READY, "Install requirements-modeling.txt")
class RefreshTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.rows = pd.DataFrame(dict(season=[sr.LIVE]*2, GAME_ID=["00260001"]*2,
            TEAM_ID=["123", "456"], GAME_DATE=["2026-11-01"]*2, PTS=["100","95"],
            payload_json=['{"MATCHUP":"A vs. B"}','{"MATCHUP":"B @ A"}']))

    def test_snapshots(self):
        hub = Mock(schemas={"regular-team-games": [(k,"text") for k in self.rows]})
        hub.refresh_export.return_value = self.rows.to_parquet()
        a, b = sr.capture(hub, self.root), sr.capture(hub, self.root)
        self.assertNotEqual(a["snapshot"], b["snapshot"])
        self.assertEqual(a["completed"], 1)
        self.assertEqual(a["schedule"], "unavailable")
        self.assertEqual(a["prospective_predictions"], 0)
        result = sr.completed_games(self.rows).iloc[0]
        self.assertEqual(result.game_id, "00260001")
        self.assertEqual(result.evaluation, "retrospective")
        self.assertEqual(result.home_score, 100)
        self.assertTrue(sr.completed_games(self.rows.iloc[:0]).empty)

    def test_invalid_live_rows(self):
        for bad in (self.rows.iloc[:1], self.rows.assign(season=sr.LOCKED),
                    self.rows.assign(PTS="95"), self.rows.assign(TEAM_ID="123")):
            self.assertRaises(ValueError, sr.completed_games, bad)

    def test_holdout_and_refit(self):
        fixture = test_experiments.ExperimentTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        root = fixture.root
        key = lab.register("fixture", *fixture.fit(), root=root)
        x, y, fp = lab.development(root)
        folder = root / sr.PRIVATE
        folder.mkdir(parents=True)
        for t in sr.HISTORY:
            (folder / (t+".parquet")).write_bytes(b"fixture")
        hx = x.iloc[:2].copy()
        hx.index = ["h1", "h2"]
        hy = y.iloc[:2].copy()
        hy.index = hx.index
        hy["season"], hy["game_date"] = sr.LOCKED, pd.Timestamp("2025-11-01")
        hx.to_parquet(folder / "predictors.parquet")
        hy.to_parquet(folder / "labels.parquet")
        lab.write(folder / "manifest.json", dict(season=sr.LOCKED, development=fp,
                  status="REPLAY_MATCH", files=sr.checksums(folder)))
        self.assertRaises(ValueError, final.evaluate_selected, key, root=root)
        self.assertRaises(FileNotFoundError, final.refit_selected, key, root=root)
        result = final.evaluate_selected(key, confirm=True, root=root)
        self.assertEqual(result["games"], 2)
        self.assertRaises(FileExistsError, final.evaluate_selected, key, confirm=True, root=root)
        path = final.refit_selected(key, root=root)
        self.assertEqual(lab.read(path / "manifest.json")["training_seasons"],
                         ["2023-24", "2024-25", "2025-26"])
        self.assertEqual(len(lab.read(root / lab.MASTER)["runs"]), 1)
        (folder / "labels.parquet").write_bytes(b"changed")
        self.assertRaises(ValueError, sr.verify, folder, fp)

    def test_freeze_complete_season(self):
        from unittest.mock import patch
        from research_integrity import replay
        games, boxes, players = [], [], []
        for i, date in enumerate(pd.date_range("2025-10-20", periods=82, freq="2D")):
            for j in range(15):
                game, home, away = f"g{i}-{j}", f"h{j}", f"a{j}"
                games.append(dict(game_id=game, home_team_id=home, away_team_id=away,
                                  home_score=110, away_score=101, neutral_site=None,
                                  game_type="regular_season", game_date=date,
                                  season_id="nba:season:"+sr.LOCKED))
                for team, points in [(home,110), (away,101)]:
                    boxes.append(dict(game_id=game, team_id=team, points=points,
                        turnovers=10, assists=18, steals=4, blocks=3, field_goals_attempted=90,
                        free_throws_attempted=10, offensive_rebounds=7))
                    players.append(dict(canonical_team_id=team, canonical_game_id=game,
                                        PLAYER_ID=team, MIN="30", season=sr.LOCKED))
        g, b, p = map(pd.DataFrame, [games, boxes, players])
        f, _ = replay(g, b, p, sr.LOCKED, holdout=True)
        f = f.rename_axis(["canonical_game_id", "canonical_team_id"]).reset_index()
        f["game_date"] = f.canonical_game_id.map(g.set_index("game_id").game_date)
        f["season"], f["game_type"] = sr.LOCKED, "regular_season"
        f["definition_version"] = "historical-features-v1"
        self.assertRaises(CheckError, sr.build_season, g, f, sr.LOCKED)
        x, _ = sr.build_season(g, f, sr.LOCKED, holdout=True)
        frames = dict(zip(sr.HISTORY, [g, f, b, p]))
        hub = Mock(schemas={t: [(k,"") for k in v] for t,v in frames.items()})
        hub.refresh_export.side_effect = lambda t, season: frames[t].to_parquet()
        dev = (x.drop(columns="neutral_site").iloc[:0],
               pd.DataFrame({"game_date":[pd.Timestamp("2025-04-01")]}), "fixture")
        with patch.object(lab, "development", return_value=dev):
            report = sr.freeze(hub, self.root)
            self.assertEqual(report["games"], 1230)
            self.assertEqual(report["features"], 130)
            self.assertEqual(sr.freeze(hub, self.root), report)
        self.assertEqual(hub.refresh_export.call_count, 4)

    def mexico(self):
        return self.rows.assign(GAME_ID="0022600189", GAME_DATE="2026-11-07",
                                TEAM_ID=["1610612743", "1610612754"],
                                MATCHUP=["DEN vs. IND", "IND vs. DEN"])

    def test_mexico_designation(self):
        for rows in (self.mexico(), self.mexico().iloc[::-1]):
            game = sr.completed_games(rows).iloc[0]
            self.assertEqual(game.home_team, "1610612754")
            self.assertEqual(game.away_team, "1610612743")
            self.assertEqual(game.home_score, 95)
            self.assertEqual(game.away_score, 100)
            self.assertTrue(game.neutral_site)
        self.assertTrue(pd.isna(sr.completed_games(self.rows).iloc[0].neutral_site))

    def test_neutral_identity_guards(self):
        for bad in (self.mexico().assign(GAME_DATE="2026-11-08"),
                    self.mexico().assign(TEAM_ID=["123", "456"]),
                    self.mexico().assign(MATCHUP=["DEN vs. IND", "IND @ DEN"])):
            self.assertRaises(ValueError, sr.completed_games, bad)
        correct = self.mexico().assign(MATCHUP=["DEN @ IND", "IND vs. DEN"])
        self.assertTrue(sr.completed_games(correct).iloc[0].neutral_site)

    def test_unreviewed_ambiguity(self):
        with self.assertRaisesRegex(ValueError, "Ambiguous home designation"):
            sr.completed_games(self.mexico().assign(GAME_ID="0022600190"))

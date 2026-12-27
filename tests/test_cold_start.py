import unittest
import test_experiments as fixtures

if fixtures.READY:
    import numpy as np
    import pandas as pd
    import cold_start as cold
    import experiments as lab
    import ridge_baseline as ridge
    import training_windows as windows


@unittest.skipUnless(fixtures.READY, "Install requirements-modeling.txt")
class ColdTests(unittest.TestCase):
    def setUp(self):
        f = fixtures.ExperimentTests()
        self.addCleanup(f.doCleanups)
        f.setUp()
        self.root = f.root
        x, y, fp = lab.development(f.root)
        x["home_history_games"] = 0
        self.g = y.assign(home_team_id="A", away_team_id="B")
        state = cold.History()
        self.data = x, y, fp, cold.replay(self.g, y, state), state

    def test_same_day_scores_hidden(self):
        _, y, _, extra, _ = self.data
        changed = y.copy()
        changed.loc[y.index[0], ["total", "margin", "home_win"]] = [241, 21, 1]
        new = cold.replay(self.g, changed, cold.History())
        pd.testing.assert_frame_equal(new.iloc[:2], extra.iloc[:2])
        self.assertNotEqual(new.league_level.iloc[2], extra.league_level.iloc[2])
        self.assertNotEqual(new.elo_gap.iloc[2], extra.elo_gap.iloc[2])

    def test_season_prior(self):
        state = cold.History()
        state.start("2020-21")
        state.update("A", "B", 220, 20, .5)
        state.start("2021-22")
        row, _ = state.quote("A", "B")
        self.assertEqual(row["league_level"], 110)
        self.assertEqual(row["strength_gap"], 20)
        self.assertEqual(row["early5"], 1)
        self.assertEqual(state.estimate("C"), (0, 0, 110, 0))

    def test_compare_reuse_and_reload(self):
        x, y, fp, _, state = self.data
        windows.compare((x, y, fp, None, None), "total", self.root)
        args = self.root, self.data, "total", ridge.pipeline()
        first, _, _ = cold.compare(*args)
        second, _, _ = cold.compare(*args)
        self.assertEqual(list(first.run_id), list(second.run_id))
        frame = x[cold.base("total")].iloc[:1].assign(season=lab.LOCKED,
                game_date="2025-10-20", home_team_id="A", away_team_id="B")
        key = first.loc["prior", "run_id"]
        np.testing.assert_allclose(lab.infer(key, frame, self.root), 201)
        self.assertRaises(ValueError, lab.infer, key, frame.assign(game_date=state.ratings.through), self.root)
        self.assertEqual(len(lab.read(self.root / lab.MASTER)["runs"]), 7)

    def test_holdout_blocked(self):
        x, y, fp, extra, state = self.data
        bad = (x, y.assign(season=lab.LOCKED), fp, extra, state)
        self.assertRaises(ValueError, cold.fit, bad, "margin", "prior", ridge.pipeline())

    def test_synthetic_selected_refit(self):
        from unittest.mock import patch
        import final_evaluation as final
        import season_refresh as sr
        import joblib

        x, y, fp, _, _ = self.data
        model, oof, summary = cold.fit(self.data, "total", "prior", ridge.pipeline())
        key = lab.register("fixture", model, oof, summary, root=self.root)
        folder = self.root / sr.PRIVATE
        folder.mkdir(parents=True)
        for table in sr.HISTORY:
            (folder / (table+".parquet")).write_bytes(b"fixture")
        hx, hy = x.iloc[:2].copy(), y.iloc[:2].copy()
        hx.index = hy.index = ["h1", "h2"]
        hy["season"], hy["game_date"] = lab.LOCKED, pd.Timestamp("2025-11-01")
        games = pd.DataFrame(dict(game_id=hy.index, season_id="nba:season:"+lab.LOCKED,
                                  game_type="regular_season", game_date=hy.game_date,
                                  home_team_id="A", away_team_id="B",
                                  home_score=[100, 101], away_score=[101, 100]))
        games.to_parquet(folder / "games.parquet")
        hx.to_parquet(folder / "predictors.parquet")
        hy.to_parquet(folder / "labels.parquet")
        lab.write(folder / "manifest.json", dict(season=lab.LOCKED, development=fp,
                  status="REPLAY_MATCH", files=sr.checksums(folder)))
        self.assertRaises(ValueError, final.evaluate_selected, key, root=self.root)
        result = final.evaluate_selected(key, confirm=True, root=self.root)
        self.assertEqual(result["games"], 2)
        with patch.object(cold, "prepare", return_value=self.data):
            path = final.refit_selected(key, root=self.root)
        saved = joblib.load(path / "model.joblib")
        self.assertEqual(saved.state.ratings.season, lab.LOCKED)
        self.assertEqual(saved.pipeline.named_steps["scale"].n_samples_seen_, 10)

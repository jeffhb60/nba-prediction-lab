import importlib.util
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from research_data import Hub, CheckError
import test_experiments as fixtures


class LiveScopeTests(unittest.TestCase):
    def test_explicit_live_scope(self):
        hub = Mock(schemas={"games": [], "team-box-scores": [], "team-features": [], "regular-team-games": []})
        self.assertRaises(CheckError, Hub.live_replay_export, hub, "games", "2025-26")
        self.assertRaises(CheckError, Hub.live_replay_export, hub, "player-features", "2026-27")
        self.assertRaises(CheckError, Hub.live_replay_export, hub, "games", "2026-27")
        self.assertRaises(CheckError, Hub.live_replay_export, hub, "team-box-scores", "2026-27")
        Hub.live_replay_export(hub, "team-features", "2026-27")
        self.assertIn("game_type=regular_season", hub._download.call_args.args[0])
        Hub.live_replay_export(hub, "regular-team-games", "2026-27")
        self.assertNotIn("game_type=", hub._download.call_args.args[0])


if fixtures.READY:
    import pandas as pd
    import numpy as np
    import current_season as c
    from research_integrity import replay, dictionary


@unittest.skipUnless(fixtures.READY, "Install requirements-modeling.txt")
class CurrentSeasonTests(unittest.TestCase):
    def setUp(self):
        games, boxes, players, native = [], [], [], []
        teams = ["nba:team:"+str(i) for i in range(1,5)]
        for i,date in enumerate(pd.date_range("2026-10-20",periods=24,freq="2D")):
            for j,(home,away) in enumerate(zip(teams[::2],teams[1::2])):
                gid = f"{22600000+i*2+j:010d}"
                key = "nba:game:"+gid
                hs, aws = (110,100) if i%2 == 0 else (100,110)
                games.append(dict(game_id=key,game_date=date,home_team_id=home,away_team_id=away,
                                  home_score=hs,away_score=aws,neutral_site=None,
                                  season_id="nba:season:"+c.LIVE,game_type="regular_season"))
                for team, pts in [(home,hs),(away,aws)]:
                    boxes.append(dict(game_id=key,team_id=team,points=pts,turnovers=10,assists=18,
                        steals=4,blocks=3,field_goals_attempted=90,free_throws_attempted=10,offensive_rebounds=7))
                    players.append(dict(canonical_team_id=team, canonical_game_id=key,
                                        GAME_ID=gid, PLAYER_ID=team, MIN="30",
                                        season=c.LIVE, GAME_DATE=date))
                    native.append(dict(GAME_ID=gid,TEAM_ID=team.split(":")[-1],GAME_DATE=date,PTS=str(pts),
                        season=c.LIVE,canonical_game_id=key,canonical_team_id=team,
                        FGA="90",FTA="10",TOV="10",AST="18",STL="4",BLK="3",
                        payload_json='{"OREB":7,"MATCHUP":"'+("A vs. B" if team == home else "B @ A")+'"}'))
        g, b, p, n = map(
            pd.DataFrame, [games, boxes, players, native]
        )

        f, _ = replay(g, b, p, c.LIVE, live=True)

        f = f.rename_axis(
            ["canonical_game_id", "canonical_team_id"]
        ).reset_index()

        f["game_id"] = f["canonical_game_id"].str.split(":").str[-1]

        f["game_date"] = f.canonical_game_id.map(
            g.set_index("game_id").game_date
        )

        f["season"] = c.LIVE
        f["game_type"] = "regular_season"
        f["definition_version"] = "historical-features-v1"

        self.raw = dict(zip(c.TABLES, [n, f, p]))
        self.schema = [k for k in dictionary() if k != "neutral_site"]
        self.before = "2026-12-05"  # Final fixture date excluded.
        self.state = c.prod.cold.History()
        self.state.ratings.start(c.h.SEASON)
        self.state.ratings.through = "2026-04-12"
        self.state.current = {t:(82,9020.,8200.) for t in teams}
        self.state.ratings.ratings = dict.fromkeys(teams,1500.)
        self.state.count,self.state.points = 328,36080.

    def inputs(self):
        return c.prepare_frames(self.raw,self.before,self.schema)

    def test_audited_prefix(self):
        x,y,g,audit = self.inputs()
        self.assertEqual((len(x),len(y),len(g)),(46,46,46))
        self.assertEqual(list(x),self.schema)
        self.assertEqual(audit["native_score_pairs"],92)
        self.assertEqual(audit["hub_mismatches"],{})
        self.assertLess(y.game_date.max(),pd.Timestamp(self.before))

    def test_missing_canonical_game_ids(self):
        expected_x, expected_y, expected_g, _ = self.inputs()

        for frame in self.raw.values():
            frame["canonical_game_id"] = None

        x, y, g, audit = self.inputs()

        pd.testing.assert_frame_equal(x, expected_x)
        pd.testing.assert_frame_equal(y, expected_y)
        pd.testing.assert_frame_equal(g, expected_g)

        self.assertEqual(audit["hub_mismatches"], {})

        # Confirm the original snapshot was not modified.
        for frame in self.raw.values():
            self.assertTrue(
                frame["canonical_game_id"].isna().all()
            )

    def test_conflicting_canonical_game_id(self):
        for table in c.TABLES:
            with self.subTest(table=table):
                frame = self.raw[table]
                original = frame.loc[0, "canonical_game_id"]

                try:
                    frame.loc[0, "canonical_game_id"] = (
                        "nba:game:0099999999"
                    )

                    with self.assertRaisesRegex(
                        ValueError, "Conflicting canonical IDs"
                    ):
                        self.inputs()
                finally:
                    frame.loc[0, "canonical_game_id"] = original

    def test_invalid_native_game_id(self):
        self.raw["regular-team-games"].loc[0, "GAME_ID"] = "123"

        with self.assertRaisesRegex(
            ValueError, "Invalid native game IDs"
        ):
            self.inputs()

    def test_operational_game_coverage_mismatch(self):
        frame = self.raw["regular-player-games"]
        game_id = frame["GAME_ID"].iloc[0]

        self.raw["regular-player-games"] = frame.loc[
            frame["GAME_ID"].ne(game_id)
        ].copy()

        with self.assertRaisesRegex(
            ValueError, "Operational game coverage mismatch"
        ):
            self.inputs()

    def test_source_mismatch(self):
        self.raw["regular-team-games"].loc[0,"canonical_team_id"] = "nba:team:999"
        with self.assertRaises(ValueError):
            self.inputs()

    def test_raw_score_change_detected(self):
        self.raw["regular-team-games"].loc[0,"PTS"] = "99"
        with self.assertRaisesRegex(ValueError,"Independent current-season replay mismatch"):
            self.inputs()

    def test_missing_payload_rebound_fails(self):
        self.raw["regular-team-games"].loc[0,"payload_json"] = '{"MATCHUP":"A vs. B"}'
        with self.assertRaisesRegex(ValueError,"Missing or invalid OREB"):
            self.inputs()

    def test_neutral_site_resolver(self):
        frame = self.raw["regular-team-games"].iloc[:2].copy()
        frame["GAME_ID"] = "0022600189"
        frame["canonical_game_id"] = "nba:game:0022600189"
        frame["GAME_DATE"] = pd.Timestamp("2026-11-07")
        frame["TEAM_ID"] = ["1610612754","1610612743"]
        frame["canonical_team_id"] = "nba:team:"+frame.TEAM_ID
        frame["payload_json"] = '{"OREB":7,"MATCHUP":"IND vs. DEN"}'
        g,_ = c.operational_games(c.operational_rows(frame,pd.Timestamp(self.before)))
        self.assertEqual(g.home_team_id.iloc[0],"nba:team:1610612754")
        self.assertTrue(g.neutral_site.iloc[0])

    def test_capture_operational_only(self):
        hub = Mock(schemas={k:[(col,"fixture") for col in v] for k,v in self.raw.items()})
        hub.live_replay_export.side_effect = lambda table,season:self.raw[table].to_parquet()
        with TemporaryDirectory() as tmp, patch.object(c,"candidate"):
            root = Path(tmp)
            meta = c.capture(root,hub)
            cached, frames = c.raw_snapshot(root)
            self.assertEqual(meta,cached)
            self.assertEqual(set(frames),set(c.TABLES))
            self.assertEqual([call.args[0] for call in hub.live_replay_export.call_args_list],list(c.TABLES))

    def test_leaky_feature(self):
        f = self.raw["team-features"]
        f.loc[f.history_games.eq(5),"last5_points"] = 999
        with self.assertRaises(ValueError):
            self.inputs()

    def test_chronology_and_no_state_mutation(self):
        x,y,g,_ = self.inputs()
        model = dict(state=self.state,features=self.schema)
        seen = []
        def forecast(bundle, features, slate):
            state = bundle["state"]
            day = str(slate.game_date.iloc[0].date())
            self.assertLess(state.ratings.through,day)
            seen.append((day,state.ratings.through))
            state_before = state.ratings.through
            self.assertTrue(features.index.equals(slate.index))
            self.assertEqual(state_before,state.ratings.through)
            return pd.DataFrame({"quote":np.repeat(.5,len(slate))},index=slate.index)
        with patch.object(c.prod,"forecast",side_effect=forecast):
            f,s = c.chronology(model,x,y,g)
        self.assertEqual(len(seen),23)
        self.assertEqual(s.ratings.through,seen[-1][0])
        self.assertEqual(self.state.ratings.through,"2026-04-12")
        self.assertEqual(set(f.prediction_type),{"retrospective"})
        self.assertEqual({v[0] for v in s.current.values()},{23})

    def test_receipt_tamper(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            context = {"version":"test"}
            key = c.h.digest_json(context)[:24]
            folder = root/c.OUT/key
            folder.mkdir(parents=True)
            files = {}
            for name in ("predictions.parquet","predictors.parquet","history.json"):
                path = folder/name
                path.write_bytes(b"test")
                files[name] = c.lab.digest(path)
            receipt = dict(run_id=key,context=context,files=files)
            c.lab.write(folder/"receipt.json",receipt)
            self.assertEqual(c.verify_receipt(root,receipt),folder)
            (folder/"history.json").write_bytes(b"bad")
            with self.assertRaises(ValueError):
                c.verify_receipt(root,receipt)

    def test_end_to_end_reports(self):
        from sklearn.dummy import DummyClassifier, DummyRegressor
        from shutil import copyfile

        models, rows = {}, {}
        for t, names in (("home_win",["Tuned Linear","HistGradientBoosting"]),
                         ("margin",["Linear","LightGBM"]),
                         ("total",["Tuned Linear","Tuned Random Forest","Linear"])):
            for i,name in enumerate(names):
                estimator = (DummyClassifier(strategy="prior").fit([[0],[1]],[0,1]) if t == "home_win"
                             else DummyRegressor(strategy="constant",constant=220+i if t == "total" else 4+i).fit([[0],[1]],[1,2]))
                models[t+"__"+name] = c.prod.cold.Forecast(estimator,self.state,t,"prior")
        recipes = {"home_win":("logistic","fade",["Tuned Linear","HistGradientBoosting"]),
                   "margin":("ridge","fade",["Linear","LightGBM"]),
                   "total":("tuned-rf-tuned-ridge","tuned-rf-ridge",["Tuned Linear","Tuned Random Forest"])}
        for t,(champ,chall,names) in recipes.items():
            for role,recipe in zip(c.h.ROLES,(champ,chall)):
                key = role+"_"+t
                inputs = [t+"__"+n for n in names]
                if t == "total" and role == "challenger":
                    inputs[0] = "total__Linear"
                if recipe in ("logistic","ridge"):
                    inputs = inputs[:1]
                else:
                    inputs.append("history")
                rows[key] = dict(target=t,inputs=inputs,final_radii={"80":10.,"95":20.})
                models[key] = c.h.sel.Forecast(recipe)
        package = dict(version="fixture",features=self.schema,state=self.state,models=models,rows=rows)
        manifest = dict(version="fixture",model_sha256="fixture",decision={"deployment_approved":False})
        entry = dict(manifest_sha256="fixture")
        x,y,g,_ = self.inputs()
        pred,state = c.chronology(package,x,y,g)
        old = pred.copy()
        old["season"] = c.h.SEASON
        old["game_date"] = old.game_date-pd.DateOffset(years=1)
        meta = dict(before_date=self.before, schedule_candidates=[])
        with TemporaryDirectory() as tmp, patch.object(c,"candidate",return_value=(package,manifest,entry)), \
                patch.object(c,"raw_snapshot",return_value=(meta,self.raw)), \
                patch.object(c,"predecessor",return_value=(old,x)):
            root = Path(tmp)
            for path in ("current_season.py","research_data.py","research_features.py",
                         "research_integrity.py","holdout_report.py","season_refresh.py"):
                from nba_prediction_lab.shared.lineage import source_path
                copyfile(source_path(c.ROOT, path),root/path)
            receipt = c.replay(root)
            self.assertEqual(c.replay(root),receipt)
            evaluation = c.evaluate(root)
            self.assertEqual(evaluation["games"],46)
            self.assertEqual(evaluation["reference"]["games"],46)
            self.assertEqual(evaluation["slices"]["early_0_9"]["games"],20)
            self.assertEqual(evaluation["slices"]["transition_10_19"]["games"],20)
            self.assertEqual(evaluation["slices"]["established_20_plus"]["games"],6)
            report = c.drift(root)
            self.assertEqual(report["status"],"INSUFFICIENT_SAMPLE")
            self.assertEqual(report["flags"],[])
            self.assertFalse(report["deployment_approved"])
            self.assertEqual(report["prospective_predictions"],0)
            if importlib.util.find_spec("nbformat"):
                import os
                from nba_prediction_lab.execution.engine import execute, rendered_path
                from nba_prediction_lab.execution.registry import REGISTRY
                (root/"runner.py").touch()
                entries = [REGISTRY[n] for n in (37,38,39)]
                for entry in entries:
                    target = root/entry.path
                    target.parent.mkdir(parents=True, exist_ok=True)
                    copyfile(c.ROOT/entry.path,target)
                cwd = Path.cwd()
                try:
                    os.chdir(root)
                    for entry in entries:
                        execute(entry, root)
                        self.assertTrue((root/rendered_path(entry)).is_file())
                finally:
                    os.chdir(cwd)

"""Exercise actual cached parquet reader when research dependencies are available."""
import importlib.util
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

HAS_PARQUET=all(importlib.util.find_spec(m) is not None for m in ("pandas","pyarrow"))

@unittest.skipUnless(HAS_PARQUET,"Research interpreter with pandas and pyarrow required")
class ResearchExportTests(unittest.TestCase):
    def test_paired_history_and_no_target_date_leakage(self):
        import pandas as pd
        gui=Path(__file__).resolve().parents[1]
        sys.path.insert(0,str(gui))
        try:
            import export_research as e
        finally:
            sys.path.remove(str(gui))
        with TemporaryDirectory() as temp:
            root=Path(temp)
            season="2024-25"
            folder=root/"data/hub-v1"/season
            folder.mkdir(parents=True)
            h,a=list(e.TEAMS)[:2]
            rows=[]; features=[]
            for i in range(2):
                day=f"2024-10-{20+i}"
                gid=f"nba:game:002240000{i}"
                rows.append(dict(game_id=gid,game_date=day,season_id="nba:season:"+season,
                                 game_type="regular_season",home_team_id=h,away_team_id=a,home_score=110+i,away_score=100))
                for t in (h,a):
                    features.append(dict(canonical_game_id=gid,canonical_team_id=t,game_date=day,
                        season=season,game_type="regular_season",definition_version="historical-features-v1",history_games=i))
            meta={}
            for name,data in (("games",rows),("team-features",features)):
                path=folder/(name+".parquet")
                pd.DataFrame(data).to_parquet(path)
                meta[name]={"sha256":e.file_hash(path)}
            (folder/"manifest.json").write_text(json.dumps(meta))
            players=root/"data/integrity-v1"/season
            players.mkdir(parents=True)
            path=players/"regular-player-games.parquet"
            pd.DataFrame([dict(GAME_ID=f"002240000{i}",TEAM_ID=int(h.split(":")[-1]),
                PLAYER_ID=42,PLAYER_NAME="Test Player",MIN=30,PTS=10+90*i,REB=5,AST=6)
                for i in range(2)]).to_parquet(path)
            (players/"manifest.json").write_text(json.dumps({"regular-player-games":e.file_hash(path)}))
            ix=pd.Index([r["game_id"] for r in rows])
            x=pd.DataFrame({"home_history_games":[0,1],"home_last5_points":[None,None],
                            "neutral_site":[None,None]},index=ix)
            y=pd.DataFrame({"season":[season,season],"home_win":[1,1],"margin":[10,11],"total":[210,211]},index=ix)
            # Earlier base validation season is legitimately absent from the selected run.
            early="nba:game:0022100001"
            x.loc[early]=[0,None,None]
            y.loc[early]=["2021-22",1,10,210]
            dev=root/"data/development-v1"
            dev.mkdir()
            for name,frame in (("predictors",x),("labels",y)):
                frame.to_parquet(dev/(name+".parquet"))
            (dev/"manifest.json").write_text(json.dumps(dict(columns=list(x),rows=3,
                sources={season:e.file_hash(folder/"manifest.json")},
                folds={"2021-22":{"validation":1},season:{"validation":2}},
                predictors_sha256=e.file_hash(dev/"predictors.parquet"),labels_sha256=e.file_hash(dev/"labels.parquet"))))
            (root/"data/integrity-report.json").write_text(json.dumps(dict(status="REPLAY_MATCH",mismatches=[],
                dataset_manifest_sha256=e.file_hash(dev/"manifest.json"))))
            key="b"*32
            run=root/"artifacts/runs"/key
            run.mkdir(parents=True)
            oof=pd.DataFrame({"season":[season,season],"actual":[1,1],"prediction":[.6,.4]},index=ix)
            oof.to_parquet(run/"validation.parquet")
            def save_run(frame, folds=None):
                frame.to_parquet(run/"validation.parquet")
                (run/"run.json").write_text(json.dumps(dict(run_id=key,target="home_win",
                    dataset=e.file_hash(dev/"manifest.json"),
                    folds=folds if folds is not None else {season:{"validation":2}},
                    predictions_sha256=e.file_hash(run/"validation.parquet"))))
            save_run(oof)
            selected={"overall":{k:dict(run_id=key if k=="champion_home_win" else "c"*32,
                target=k.split("_",1)[1],model="Fixture") for k in e.FORECAST_KEYS}}
            with patch.object(e,"certified_holdout",return_value=selected):
                evidence=e.development_evidence(root)
            value=e.season_data(root,season,evidence)
            self.assertEqual(value["games"][0]["backtest"],{"champion_home_win":.6})
            self.assertEqual(value["games"][1]["backtest"],{"champion_home_win":.4})
            self.assertIsNone(value["games"][0]["predictors"]["home_last5_points"])
            self.assertEqual(value["coverage"]["home_last5_points"],{"missing":2,"total":2})
            with patch.object(e,"certified_holdout",return_value=selected):
                save_run(oof.iloc[:1])
                with self.assertRaisesRegex(ValueError,"validation coverage"):
                    e.development_evidence(root)
                save_run(oof, {"2021-22":{"validation":1},season:{"validation":2}})
                with self.assertRaisesRegex(ValueError,"fold coverage"):
                    e.development_evidence(root)
            oof.iloc[0,oof.columns.get_loc("actual")]=0
            save_run(oof)
            with patch.object(e,"certified_holdout",return_value=selected), self.assertRaisesRegex(ValueError,"label or game"):
                e.development_evidence(root)
            self.assertEqual(value["games"][0]["home"]["players"],[])
            self.assertEqual(value["games"][1]["home"]["players"][0]["points"],10)
            self.assertEqual(value["games"][1]["home"]["wins"],1)
            path.write_bytes(b"tampered")
            with self.assertRaisesRegex(ValueError,"checksum"):
                e.season_data(root,season)

    def test_research_registry_reads_metrics_without_deserialization(self):
        gui=Path(__file__).resolve().parents[1]
        sys.path.insert(0,str(gui))
        try:
            import export_research as e
        finally:
            sys.path.remove(str(gui))
        with TemporaryDirectory() as temp:
            root=Path(temp)
            key="a"*32
            folder=root/"artifacts/runs"/key
            folder.mkdir(parents=True)
            for file in ("model.joblib","validation.parquet"):
                (folder/file).write_bytes(b"not a serialized model")
            r=dict(run_id=key,name="Test",target="home_win",features=["x"],stage="base",
                   pooled={"brier":.2},folds={"2024-25":{"validation":5,"metrics":{"brier":.2}}},
                   model_sha256=e.file_hash(folder/"model.joblib"),predictions_sha256=e.file_hash(folder/"validation.parquet"))
            (folder/"run.json").write_text(json.dumps(r))
            rows=e.research(root)["rows"]
            self.assertEqual(rows[0]["metrics"]["brier"],.2)
            self.assertEqual(rows[0]["n"],5)

    def test_current_replay_is_readonly_and_dated(self):
        import pandas as pd
        from hashlib import sha256
        gui=Path(__file__).resolve().parents[1]
        sys.path.insert(0,str(gui))
        try:
            import export_research as e
        finally:
            sys.path.remove(str(gui))
        with TemporaryDirectory() as temp:
            root=Path(temp)
            h,a=list(e.TEAMS)[:2]
            context={"version":"candidate"}
            key=sha256(json.dumps(context,sort_keys=True,allow_nan=False).encode()).hexdigest()[:24]
            folder=root/"results/current-season/2026-27"/key
            folder.mkdir(parents=True)
            ix=["nba:game:0022600001"]
            f=pd.DataFrame([dict(season="2026-27",prediction_type="retrospective",home_team_id=h,
                away_team_id=a,game_date="2026-10-20",home_score=110,away_score=100,home_win=1,
                margin=10,total=210,**{k:.6 if k.endswith("home_win") else 5 if k.endswith("margin") else 215 for k in e.FORECAST_KEYS})],index=ix)
            f.to_parquet(folder/"predictions.parquet")
            pd.DataFrame({"home_history_games":[0]},index=ix).to_parquet(folder/"predictors.parquet")
            (folder/"history.json").write_text("{}")
            receipt=dict(context=context,run_id=key,prospective_predictions=0,deployment_approved=False,games=1,
                last_date="2026-10-20",files={p.name:e.file_hash(p) for p in folder.iterdir()})
            (folder/"receipt.json").write_text(json.dumps(receipt))
            report=root/"results/local/37_current_season_replay.json"
            report.parent.mkdir()
            report.write_text(json.dumps(receipt))
            result=e.current_replay(root)
            self.assertEqual(result["games"][0]["replay"]["champion_home_win"],.6)
            self.assertEqual(result["replay_through"],"2026-10-20")
            (folder/"predictions.parquet").write_bytes(b"tampered")
            with self.assertRaisesRegex(ValueError,"checksum"):
                e.current_replay(root)

    def test_phase5j_preferred_receipt_checks_frozen_candidate_and_coverage(self):
        import pandas as pd
        from hashlib import sha256
        gui=Path(__file__).resolve().parents[1]
        sys.path.insert(0,str(gui))
        try:
            import export_research as e
        finally:
            sys.path.remove(str(gui))
        with TemporaryDirectory() as temp:
            root=Path(temp)
            version="season-2025-26-"+"a"*16
            store=root/"artifacts/production"
            model=store/version
            model.mkdir(parents=True)
            (model/"model.joblib").write_bytes(b"never deserialized")
            m=dict(version=version,model_sha256=e.file_hash(model/"model.joblib"),
                   decision=dict(deployment_approved=False),features=["home_history_games"])
            (model/"manifest.json").write_text(json.dumps(m))
            manifest=e.file_hash(model/"manifest.json")
            (store/"registry.json").write_text(json.dumps(dict(candidates={version:dict(status="verified_offline",manifest_sha256=manifest)})))
            context=dict(protocol="phase5j-prior-date-v1",version=version,manifest_sha256=manifest,
                         model_sha256=m["model_sha256"],source=dict(before_date="2026-12-29",snapshot_id="b"*64))
            key=sha256(json.dumps(context,sort_keys=True,allow_nan=False).encode()).hexdigest()[:24]
            folder=root/"results/current-season/2026-27"/key
            folder.mkdir(parents=True)
            h,a=list(e.TEAMS)[:2]
            ix=["nba:game:0022600001"]
            pd.DataFrame([dict(season="2026-27",prediction_type="retrospective",home_team_id=h,away_team_id=a,
                game_date=pd.Timestamp("2026-10-20"),home_score=110,away_score=100,home_win=1,margin=10,total=210,
                **{k:.6 if k.endswith("home_win") else 5 if k.endswith("margin") else 215 for k in e.FORECAST_KEYS})],
                index=ix).to_parquet(folder/"predictions.parquet")
            pd.DataFrame({"home_history_games":[0]},index=ix).to_parquet(folder/"predictors.parquet")
            (folder/"history.json").write_text("{}")
            receipt=dict(context=context,run_id=key,prospective_predictions=0,deployment_approved=False,games=1,
                first_date="2026-10-20",last_date="2026-10-20",coverage=dict(eligible=1,replayed=1,same_or_later_date_finals=0),
                files={p.name:e.file_hash(p) for p in folder.iterdir()})
            report=root/"results/local/phase5j_season_replay.json"
            report.parent.mkdir()
            (report.parent/"37_current_season_replay.json").write_text("not read")
            def write():
                (folder/"receipt.json").write_text(json.dumps(receipt))
                report.write_text(json.dumps(receipt))
            write()
            found=e.current_replay(root,require_phase5j=True)
            self.assertEqual(found["replay_coverage"]["eligible"],1)
            self.assertEqual(found["replay_cutoff"],"2026-12-29")
            self.assertEqual(found["replay_version"],version)
            receipt["coverage"]["eligible"]=2
            write()
            with self.assertRaisesRegex(ValueError,"coverage"):
                e.current_replay(root,require_phase5j=True)
            receipt["coverage"]["eligible"]=1
            write()
            (model/"model.joblib").write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError,"checksum"):
                e.current_replay(root,require_phase5j=True)

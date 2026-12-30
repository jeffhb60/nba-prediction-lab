"""Exercise actual cached parquet reader when research dependencies are available."""
import importlib.util
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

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
            value=e.season_data(root,season)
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

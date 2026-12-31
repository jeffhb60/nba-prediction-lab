"""Offline Phase 5E integration using a disposable Phase 4-shaped ledger."""
from contextlib import closing
from datetime import datetime, timedelta, timezone
import importlib.util
import json
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from fastapi.testclient import TestClient
from nba_lab_gui.analytics import history, performance
from nba_lab_gui.app import create_app
from nba_lab_gui.auth import Account
from nba_lab_gui.live import LiveProvider

spec=importlib.util.spec_from_file_location("export_live",Path(__file__).resolve().parents[1]/"export_live.py")
export=importlib.util.module_from_spec(spec)
spec.loader.exec_module(export)
NOW=datetime(2026,12,29,22,30,tzinfo=timezone.utc)
AT=export.stamp(NOW-timedelta(minutes=1))
DAY="2026-12-29"
VERSION="season-test-candidate"
H,A=list(export.TEAMS)[:2]


class LiveTests(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.db=self.root/"ledger.sqlite3"
        self.dest=self.root/"projection"/"snapshot.json"
        self.objects=self.root/"objects"
        self.objects.mkdir()
        self.schedule={}
        for i,day,status in ((1,"2026-12-28","final"),(2,DAY,"scheduled"),(3,DAY,"postponed")):
            gid=f"nba:game:002260000{i}"
            self.schedule[gid]=dict(contract_version="operational-schedule-v1",season="2026-27",game_type="regular_season",
                scope_complete=True,game_id=gid,home_team_id=H,away_team_id=A,game_date=day,
                scheduled_start_utc=export.stamp(datetime.fromisoformat(day+"T23:00:00+00:00")) if i!=3 else None,
                actual_start_utc=None,status=status,neutral_site=False,home_score=112 if i==1 else None,
                away_score=105 if i==1 else None,snapshot_at_utc=AT)
        self.gid,self.upcoming,self.postponed=self.schedule
        self.raw={}
        def archive(rows):
            if os.environ.get("NBA_TEST_REAL_PARQUET")=="1":
                import pyarrow as pa
                import pyarrow.parquet as pq
                sink=pa.BufferOutputStream()
                pq.write_table(pa.Table.from_pylist(rows),sink)
                data=sink.getvalue().to_pybytes()
            else:
                data=json.dumps(rows).encode()
            from hashlib import sha256
            key=sha256(data).hexdigest()
            path=self.objects/(key+".parquet")
            path.write_bytes(data)
            self.raw[path]=rows
            return key
        logs=[dict(GAME_ID="0022600001",TEAM_ID=int(t.split(":")[-1]),PTS=pts,FGA=90,FTA=20,payload_json=json.dumps({"OREB":10}),TOV=12) for t,pts in ((H,112),(A,105))]
        players=[dict(GAME_ID="0022600001",TEAM_ID=int(H.split(":")[-1]),PLAYER_ID=123,PLAYER_NAME="Fixture Player",MIN="31:30",PTS=25,REB=6,AST=5)]
        files={"regular-schedule":archive(list(self.schedule.values())),"regular-team-games":archive(logs),"regular-player-games":archive(players)}
        model={"version":VERSION}
        receipt=dict(season="2026-27",cutoff=DAY,model=model,files=files,
            capture_finished=AT,schedule_observed_at=AT,schedule_digest=export.digest(self.schedule),eligible_fixtures={})
        predictions=[]
        # A prior valid issued quote and another for today's game. Use distinct issuance receipts.
        for gid in (self.gid,self.upcoming):
            f=dict(self.schedule[gid],status="scheduled",home_score=None,away_score=None)
            qtime=export.stamp(export.utc(f["scheduled_start_utc"])-timedelta(hours=1))
            f["snapshot_at_utc"]=qtime
            receipt_old=dict(receipt,cutoff=f["game_date"],eligible_fixtures={gid:f},schedule_observed_at=qtime)
            sid=export.digest(receipt_old)
            vals={}
            for role in ("champion","challenger"):
                vals.update({role+"_"+k:v for k,v in dict(home_win=.8,margin=6,total=218,margin_lo80=-8,margin_hi80=20,total_lo80=198,total_hi80=238).items()})
            p=dict(prediction_type="prospective",scope="local_candidate_only",timing_policy="scheduled-15m-v1",
                fixture=f,feature_cutoff_date=f["game_date"],created_at_utc=qtime,model=model,source_snapshot_id=sid,predictions=vals)
            predictions.append((sid,receipt_old,p))
        self.sid=export.digest(receipt)
        with closing(sqlite3.connect(self.db)) as db, db:
            db.executescript("""PRAGMA user_version=1;
            CREATE TABLE snapshots(id TEXT PRIMARY KEY,payload TEXT);
            CREATE TABLE predictions(id TEXT PRIMARY KEY,game_id TEXT,model_version TEXT,scheduled_start TEXT,created_at TEXT,snapshot_id TEXT,payload TEXT);
            CREATE TABLE outcomes(id TEXT PRIMARY KEY,game_id TEXT,observed_at TEXT,snapshot_id TEXT,payload TEXT);
            CREATE TABLE cycles(id INTEGER PRIMARY KEY,payload TEXT);""")
            db.execute("INSERT INTO snapshots VALUES (?,?)",(self.sid,json.dumps(receipt)))
            for sid,s,p in predictions:
                db.execute("INSERT INTO snapshots VALUES (?,?)",(sid,json.dumps(s)))
                f=p["fixture"]
                db.execute("INSERT INTO predictions VALUES (?,?,?,?,?,?,?)",(export.digest(p),f["game_id"],VERSION,f["scheduled_start_utc"],p["created_at_utc"],sid,json.dumps(p)))
            self.event=dict(game_id=self.gid,observed_at=AT,fixture=self.schedule[self.gid],status="final",final_verified=True)
            db.execute("INSERT INTO outcomes VALUES (?,?,?,?,?)",(export.digest(self.event),self.gid,AT,self.sid,json.dumps(self.event)))
            db.execute("INSERT INTO cycles VALUES (1,?)",(json.dumps(dict(status="LOCAL_CANDIDATE_CYCLE",performance_source_fresh=True,deployment_approved=False,snapshot_id=self.sid)),))

    def project(self):
        before=self.db.read_bytes()
        result=export.projection(self.root,NOW,export.parquet if os.environ.get("NBA_TEST_REAL_PARQUET")=="1" else lambda path:self.raw[path])
        self.assertEqual(before,self.db.read_bytes())
        export.publish(self.dest,result)
        return LiveProvider(self.dest,lambda:NOW)

    def test_readonly_forecasts_and_timing(self):
        live=self.project()
        snap=live.snapshot()
        self.assertEqual(snap.status,"ready")
        self.assertEqual(len(snap.games),3)
        current=live.matchup(self.upcoming)
        self.assertEqual(current.game.forecast.home_win_probability,.8)
        self.assertEqual(current.home_form.wins,1)
        self.assertEqual(current.home_players[0].minutes,31.5)
        self.assertIsNone(live.matchup(self.gid).home_form)
        self.assertIsNone(live.matchup(self.postponed).game.scheduled_start_utc)
        h=history(live,28)
        self.assertEqual(len(h.entries),4)
        self.assertEqual(sum(x.timing=="schedule_only" for x in h.entries),2)
        report=performance(live,28,"schedule_only")
        self.assertEqual([m.metrics.n for m in report.models],[1,1])
        self.assertTrue(all(m.metrics.n==0 for m in performance(live,28,"actual_verified").models))

    def test_unverified_final_excluded(self):
        e=dict(self.event,final_verified=False)
        with closing(sqlite3.connect(self.db)) as db, db:
            db.execute("UPDATE outcomes SET id=?,payload=?",(export.digest(e),json.dumps(e)))
        live=self.project()
        self.assertTrue(all(m.metrics.n==0 for m in performance(live,28,"schedule_only").models))
        self.assertEqual(sum(x.timing=="excluded" for x in history(live,28).entries),2)

    def test_stale_missing_corrupt_and_blocked(self):
        self.assertEqual(LiveProvider(self.dest,lambda:NOW).snapshot().status,"unavailable")
        self.project()
        intraday=LiveProvider(self.dest,lambda:NOW+timedelta(minutes=16))
        self.assertEqual(intraday.snapshot().status,"ready")
        stale=LiveProvider(self.dest,lambda:NOW+timedelta(days=1))
        self.assertEqual(stale.snapshot().status,"stale")
        self.assertTrue(any(g.forecast is not None for g in stale.snapshot().games))
        self.assertEqual(len(stale.analytics_history()),4)
        self.assertTrue(history(stale,28).available)
        self.dest.write_text("{}")
        self.assertEqual(LiveProvider(self.dest,lambda:NOW).snapshot().status,"unavailable")
        with closing(sqlite3.connect(self.db)) as db, db:
            db.execute("INSERT INTO cycles VALUES (2,?)",(json.dumps(dict(status="BLOCKED")),))
        with self.assertRaises(ValueError):
            self.project()

    def test_export_schedule_freshness_boundary(self):
        before=self.db.read_bytes()
        observed=export.utc(AT)
        reader=export.parquet if os.environ.get("NBA_TEST_REAL_PARQUET")=="1" else lambda path:self.raw[path]
        for age in (timedelta(hours=1),timedelta(hours=24)):
            result=export.projection(self.root,observed+age,reader)
            self.assertEqual(result["snapshot_at_utc"],AT)
            self.assertEqual(result["form_date"],DAY)
        for age in (timedelta(hours=24,seconds=1),-timedelta(seconds=1)):
            with self.assertRaisesRegex(ValueError,"Schedule stale or future-dated"):
                export.projection(self.root,observed+age,reader)
        self.assertEqual(self.db.read_bytes(),before)

    def test_tampered_archive_refused(self):
        next(iter(self.raw)).write_bytes(b"tampered")
        with self.assertRaises(ValueError):
            self.project()

    def test_authenticated_live_inventory_is_readonly(self):
        live=self.project()
        app=create_app(live,[Account.create("admin","admin","test-password-long")])
        with TestClient(app,base_url="http://localhost:8502") as client:
            self.assertEqual(client.get("/api/v1/snapshot").status_code,401)
            response=client.post("/api/v1/auth/login",json=dict(username="admin",password="test-password-long"),headers={"Origin":"http://localhost:8502"})
            self.assertEqual(response.status_code,200)
            data=client.get("/api/v1/registry").json()
            self.assertTrue(data["available"])
            self.assertIsNone(data["preview_champion"])
            response=client.post("/api/v1/registry/actions",json=dict(action="promote",target="test",expected_revision=0),headers={"Origin":"http://localhost:8502"})
            self.assertEqual(response.status_code,409)

    def test_quote_cutoff_and_reschedule_strict(self):
        f=self.schedule[self.gid]
        with closing(sqlite3.connect(self.db)) as db:
            row=db.execute("SELECT payload FROM predictions WHERE game_id=?",(self.gid,)).fetchone()
        p=json.loads(row[0])
        self.assertTrue(export.valid_quote(p,f))
        self.assertFalse(export.valid_quote(dict(p,created_at_utc=export.stamp(export.utc(f["scheduled_start_utc"])-timedelta(minutes=15))),f))
        self.assertFalse(export.valid_quote(p,dict(f,scheduled_start_utc=export.stamp(export.utc(f["scheduled_start_utc"])+timedelta(minutes=30)))))
        self.assertFalse(export.valid_quote(p,dict(f,actual_start_utc=p["created_at_utc"])))

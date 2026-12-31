"""Publish a read-only GUI projection of Phase 4's local operational ledger.

Run with the existing research interpreter (PyArrow); never sync dependencies,
load a model, call the provider, create a ledger, or issue forecasts.
"""
from argparse import ArgumentParser
from contextlib import closing
from datetime import date, datetime, timedelta, timezone
from hashlib import sha256
import json
from io import BytesIO
import math
import os
from pathlib import Path
import sqlite3
import tempfile
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")
ROOT = Path(__file__).resolve().parents[1]
DEFAULT = Path.home()/".nba-prediction-lab"/"gui-live"/"snapshot.json"
ABBR = "ATL BOS CLE NOP CHI DAL DEN GSW HOU LAC LAL MIA MIL MIN BKN NYK ORL IND PHI PHX POR SAC SAS OKC TOR UTA MEM WAS DET CHA".split()
NAMES = "Atlanta Hawks|Boston Celtics|Cleveland Cavaliers|New Orleans Pelicans|Chicago Bulls|Dallas Mavericks|Denver Nuggets|Golden State Warriors|Houston Rockets|LA Clippers|Los Angeles Lakers|Miami Heat|Milwaukee Bucks|Minnesota Timberwolves|Brooklyn Nets|New York Knicks|Orlando Magic|Indiana Pacers|Philadelphia 76ers|Phoenix Suns|Portland Trail Blazers|Sacramento Kings|San Antonio Spurs|Oklahoma City Thunder|Toronto Raptors|Utah Jazz|Memphis Grizzlies|Washington Wizards|Detroit Pistons|Charlotte Hornets".split("|")
TEAMS = {}
for i, (abbr, full) in enumerate(zip(ABBR, NAMES)):
    city, name = full.rsplit(" ", 1)
    if abbr == "POR":
        city, name = "Portland", "Trail Blazers"
    key = f"nba:team:{1610612737+i}"
    TEAMS[key] = dict(id=key, city=city, name=name, abbreviation=abbr, color="#64748b")
IDENTITY = ("game_id", "season", "game_type", "home_team_id", "away_team_id",
            "game_date", "scheduled_start_utc", "neutral_site")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def utc(value):
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    require(dt.utcoffset() == timedelta(0), "Non-UTC timestamp")
    return dt


def stamp(value):
    return value.isoformat(timespec="microseconds")


def checked_objects(root, receipt, checked):
    for key in receipt["files"].values():
        require(isinstance(key, str) and len(key)==64 and all(x in "0123456789abcdef" for x in key), "Invalid archive identity")
        if key not in checked:
            path = root/"objects"/(key+".parquet")
            with path.open("rb") as f:
                require(sha256(f.read()).hexdigest()==key, "Operational archive checksum mismatch")
            checked.add(key)


def same(a, b):
    return all(a[k] == b[k] for k in IDENTITY)


def parquet(path):
    import pyarrow.parquet as pq
    data=path.read_bytes()
    require(sha256(data).hexdigest()==path.stem,"Archive changed during read")
    return pq.read_table(BytesIO(data)).to_pylist()


def normalized_schedule(rows, receipt):
    result = {}
    observed = receipt["schedule_observed_at"]
    for raw in rows:
        r = dict(raw)
        for k in ("scheduled_start_utc", "actual_start_utc", "snapshot_at_utc"):
            if r[k] is not None:
                r[k] = stamp(utc(r[k]))
        require(r["contract_version"]=="operational-schedule-v1" and r["scope_complete"] is True
                and r["season"]==receipt["season"] and r["game_type"]=="regular_season"
                and r["snapshot_at_utc"]==observed, "Schedule scope mismatch")
        require(r["game_id"] not in result and r["home_team_id"] in TEAMS and r["away_team_id"] in TEAMS
                and r["home_team_id"]!=r["away_team_id"], "Schedule identity mismatch")
        for k in ("home_score", "away_score"):
            if r[k] is not None:
                require(float(r[k]).is_integer() and r[k]>0, "Invalid score")
                r[k] = int(r[k])
        require(r["status"] in ("scheduled","final","in_progress","cancelled","postponed"), "Unknown status")
        if r["status"]=="final":
            require(r["home_score"] is not None and r["away_score"] is not None and r["home_score"]!=r["away_score"], "Invalid final")
        else:
            require(r["home_score"] is None and r["away_score"] is None, "Unexpected score")
        result[r["game_id"]] = r
    require(result and digest(result)==receipt["schedule_digest"], "Schedule receipt mismatch")
    return result


def forecast(p, role):
    v = p["predictions"]
    def val(k):
        n=float(v[role+"_"+k])
        require(math.isfinite(n), "Invalid forecast")
        return n
    probability, margin, total = val("home_win"), val("margin"), val("total")
    mi, ti = [val("margin_lo80"),val("margin_hi80")], [val("total_lo80"),val("total_hi80")]
    require(0<=probability<=1 and total>0 and mi[0]<=margin<=mi[1] and ti[0]<=total<=ti[1], "Invalid estimate")
    return dict(home_win_probability=probability,home_margin=margin,total=total,
                margin_interval_80=mi,total_interval_80=ti,
                model_version=p["model"]["version"]+" / "+role,created_at_utc=p["created_at_utc"])


def game(f, estimate=None):
    return dict(id=f["game_id"],date=f["game_date"],scheduled_start_utc=f["scheduled_start_utc"],
                actual_start_utc=f["actual_start_utc"],status=f["status"],
                home=TEAMS[f["home_team_id"]],away=TEAMS[f["away_team_id"]],
                home_score=f["home_score"],away_score=f["away_score"],forecast=estimate)


def valid_quote(p, f):
    old = p["fixture"]
    return (p["prediction_type"]=="prospective" and p["scope"]=="local_candidate_only"
            and p["timing_policy"]=="scheduled-15m-v1" and same(old,f)
            and f["scheduled_start_utc"] is not None and p["feature_cutoff_date"]==f["game_date"]
            and utc(p["created_at_utc"]) < utc(f["scheduled_start_utc"])-timedelta(minutes=15)
            and (f["actual_start_utc"] is None or utc(p["created_at_utc"])<utc(f["actual_start_utc"])))


def read_ledger(root):
    path=(root/"ledger.sqlite3").resolve()
    require(path.is_file(), "Operational ledger missing; run a Phase 4 cycle first")
    with closing(sqlite3.connect(path.as_uri()+"?mode=ro", uri=True, timeout=5)) as db:
        db.row_factory=sqlite3.Row
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        require(db.execute("PRAGMA user_version").fetchone()[0]==1,"Unknown operational ledger schema")
        row=db.execute("SELECT payload FROM cycles ORDER BY id DESC LIMIT 1").fetchone()
        require(row is not None,"No operational cycles")
        cycle=json.loads(row[0])
        require(cycle["status"] in ("LOCAL_CANDIDATE_CYCLE","RECONCILE_ONLY") and cycle["performance_source_fresh"] is True
                and cycle["deployment_approved"] is False,"Latest operational cycle not verified/ready")
        receipts={}
        checked=set()
        def receipt(key):
            if key not in receipts:
                r=db.execute("SELECT payload FROM snapshots WHERE id=?",(key,)).fetchone()
                require(r is not None,"Missing operational snapshot")
                v=json.loads(r[0])
                require(digest(v)==key,"Operational snapshot checksum mismatch")
                checked_objects(root,v,checked)
                receipts[key]=v
            return receipts[key]
        latest=receipt(cycle["snapshot_id"])
        predictions, events=[], {}
        for row in db.execute("SELECT * FROM predictions"):
            p=json.loads(row["payload"])
            require(digest(p)==row["id"],"Prediction checksum mismatch")
            f=p["fixture"]
            require((row["game_id"],row["model_version"],row["scheduled_start"],row["created_at"],row["snapshot_id"])==
                    (f["game_id"],p["model"]["version"],f["scheduled_start_utc"],p["created_at_utc"],p["source_snapshot_id"]),"Prediction provenance mismatch")
            s=receipt(row["snapshot_id"])
            require(s["model"]==p["model"] and s["eligible_fixtures"].get(f["game_id"])==f
                    and s["cutoff"]==p["feature_cutoff_date"],"Prediction source mismatch")
            predictions.append(p)
        for row in db.execute("SELECT * FROM outcomes ORDER BY observed_at"):
            e=json.loads(row["payload"])
            require(digest(e)==row["id"] and (row["game_id"],row["observed_at"])==(e["game_id"],e["observed_at"]),"Outcome provenance mismatch")
            s=receipt(row["snapshot_id"])
            require(s["schedule_observed_at"]==e["observed_at"],"Outcome source time mismatch")
            require(utc(e["observed_at"])<=utc(latest["schedule_observed_at"]),"Outcome newer than published cycle")
            events[e["game_id"]]=e
        return latest,predictions,events


def native(row, key):
    value=row.get(key)
    if value is not None:
        return value
    payload=row.get("payload_json")
    if payload:
        data=json.loads(payload)
        require(isinstance(data,dict),"Invalid native payload")
        return data.get(key)
    return None


def forms_from_logs(root, receipt, rows, read_rows):
    """Prior-date box-score summaries; never claim player availability."""
    cutoff=receipt["cutoff"]
    prior={k:f for k,f in rows.items() if f["game_date"]<cutoff and f["status"]=="final"}
    team_logs=read_rows(root/"objects"/(receipt["files"]["regular-team-games"]+".parquet"))
    player_logs=read_rows(root/"objects"/(receipt["files"]["regular-player-games"]+".parquet"))
    boxes={}
    for r in team_logs:
        gid="nba:game:"+str(r["GAME_ID"])
        if gid not in prior:
            continue
        team="nba:team:"+str(r["TEAM_ID"])
        f=prior[gid]
        key=(gid,team)
        require(key not in boxes and team in (f["home_team_id"],f["away_team_id"]),"Team log pairing mismatch")
        pts=float(native(r,"PTS"))
        require(pts==(f["home_score"] if team==f["home_team_id"] else f["away_score"]),"Team score mismatch")
        fga,fta,oreb,tov=(float(native(r,k)) for k in ("FGA","FTA","OREB","TOV"))
        require(all(math.isfinite(v) and v>=0 and v.is_integer() for v in (fga,fta,oreb,tov)),"Invalid box count")
        poss=fga+.44*fta-oreb+tov
        require(math.isfinite(poss) and poss>0,"Missing possession estimate")
        boxes[key]=(pts,poss)
    require(len(boxes)==2*len(prior),"Prior team box coverage mismatch")
    history={}
    for gid,f in sorted(prior.items(),key=lambda item:item[1]["game_date"]):
        h,a=f["home_team_id"],f["away_team_id"]
        hp,hpos=boxes[gid,h]
        ap,apos=boxes[gid,a]
        poss=(hpos+apos)/2
        for t,points,against in ((h,hp,ap),(a,ap,hp)):
            history.setdefault(t,[]).append((points,against,poss))
    forms={}
    for t,values in history.items():
        games=len(values)
        poss=sum(v[2] for v in values)
        off=100*sum(v[0] for v in values)/poss
        defense=100*sum(v[1] for v in values)/poss
        wins=sum(v[0]>v[1] for v in values)
        forms[t]=dict(wins=wins,losses=games-wins,offensive_rating=off,defensive_rating=defense,
                      net_rating=off-defense,pace=poss/games,
                      last5=["W" if v[0]>v[1] else "L" for v in values[-5:]])
    groups={}
    seen=set()
    for r in player_logs:
        gid="nba:game:"+str(r["GAME_ID"])
        if gid not in prior:
            continue
        t="nba:team:"+str(r["TEAM_ID"])
        ident=str(r["PLAYER_ID"])
        require((gid,t) in boxes and (gid,t,ident) not in seen,"Player log identity mismatch")
        seen.add((gid,t,ident))
        try:
            minutes=native(r,"MIN")
            if isinstance(minutes,str) and ":" in minutes:
                m,sec=minutes.split(":")
                minutes=float(m)+float(sec)/60
            vals=[float(minutes),*(float(native(r,k)) for k in ("PTS","REB","AST"))]
        except (TypeError,ValueError):
            continue
        if not all(math.isfinite(v) and v>=0 for v in vals) or vals[0]==0 or not r.get("PLAYER_NAME"):
            continue
        groups.setdefault((t,ident),[]).append((prior[gid]["game_date"],str(r["PLAYER_NAME"]),vals))
    players={}
    for (t,ident),records in groups.items():
        records.sort(key=lambda r:r[0])
        # Last five appearances for this team, not a roster or injury report.
        recent=records[-5:]
        fields=[sum(r[2][i] for r in recent)/len(recent) for i in range(4)]
        players.setdefault(t,[]).append(dict(id="nba:player:"+ident,name=recent[-1][1],
            **dict(zip(("minutes","points","rebounds","assists"),fields))))
    players={k:sorted(v,key=lambda p:(-p["minutes"],p["id"]))[:8] for k,v in players.items()}
    return forms,players


def projection(root, clock=None, read_rows=parquet):
    now=clock or datetime.now(timezone.utc)
    receipt,predictions,events=read_ledger(root)
    if (root / "lifecycle-v1" / "events").exists():
        # Only the default checkout ledger can be bound to its activation journal.
        require(root.resolve() == (ROOT / "data/operational-v1").resolve(),
                "Cannot verify activation for external ledger")
        import sys
        sys.path.insert(0, str(ROOT / "src"))
        from nba_prediction_lab.production.activation import history
        activation_events = history(ROOT)
        if activation_events:
            event = activation_events[-1]
            require(receipt["model"]["version"] == event["to"]
                    and utc(receipt["capture_finished"]) >= utc(event["created_at_utc"]),
                    "Activation changed; run a fresh operational cycle before publishing")
    observed=utc(receipt["schedule_observed_at"])
    require(timedelta(0)<=now-observed<=timedelta(hours=24),"Schedule stale or future-dated; run a fresh Phase 4 cycle")
    require(utc(receipt["capture_finished"])<=now,"Future capture")
    rows=normalized_schedule(read_rows(root/"objects"/(receipt["files"]["regular-schedule"]+".parquet")), receipt)
    selected={}
    for p in predictions:
        gid=p["fixture"]["game_id"]
        f=rows.get(gid)
        if f is None or utc(p["created_at_utc"])>now or not valid_quote(p,f):
            continue
        key=(gid,p["model"]["version"])
        if key not in selected or p["created_at_utc"]>selected[key]["created_at_utc"]:
            selected[key]=p
    models={}
    history=[]
    quotes={}
    current=receipt["model"]["version"]
    for (gid,version),p in selected.items():
        f=rows[gid]
        event=events.get(gid)
        # A final requires the *latest* audited reconciliation, not a mere schedule score.
        verified=bool(event and event["status"]=="final" and event["final_verified"] is True
                      and event["observed_at"]==receipt["schedule_observed_at"] and event["fixture"]==f)
        for role in ("champion","challenger"):
            estimate=forecast(p,role)
            model=estimate["model_version"]
            models[model]=dict(version=model,family=role,description="Prospective local candidate; no deployment approval")
            record=game(f,estimate)
            record["game_id"]=record.pop("id")
            record["model_version"]=model
            record["final_verified"]=verified
            history.append(record)
            if role=="champion" and version==current:
                quotes[gid]=estimate
    # A registered candidate with no issued records is not a fabricated forecast.
    for role in ("champion","challenger"):
        version=current+" / "+role
        models.setdefault(version,dict(version=version,family=role,description="Local candidate; no deployment approval"))
    games=[game(f,quotes.get(gid) if f["status"] not in ("cancelled","postponed") else None) for gid,f in rows.items()]
    forms,players=forms_from_logs(root,receipt,rows,read_rows)
    # Same audited source, strict earlier-date cutoff for each completed date.
    cached_logs = {}
    def cached_read(path):
        if path not in cached_logs:
            cached_logs[path] = read_rows(path)
        return cached_logs[path]
    past_forms = {}
    for day in sorted({f["game_date"] for f in rows.values()
                       if f["status"]=="final" and f["game_date"]<receipt["cutoff"]}):
        f, p = forms_from_logs(root,dict(receipt,cutoff=day),rows,cached_read)
        past_forms[day] = dict(forms=f,players=p)
    previews = {}
    if receipt.get("preview_policy") == "frozen-as-if-today-v1":
        for gid,p in receipt["advance_previews"].items():
            fixture=rows.get(gid)
            require(fixture==p["fixture"] and fixture["status"]=="scheduled"
                    and fixture["game_date"]>receipt["cutoff"],"Invalid advance preview identity")
            estimate=forecast(dict(predictions=p["predictions"],model=receipt["model"],
                                   created_at_utc=receipt["capture_finished"]),"champion")
            previews[gid]=estimate
    for g in games:
        if g["id"] in previews:
            g["advance_preview"]=previews[g["id"]]
    return dict(form_date=receipt["cutoff"],forms=forms,players=players,past_forms=past_forms,contract_version="gui-live-v1",source="live", snapshot_at_utc=receipt["schedule_observed_at"],
                exported_at_utc=stamp(now), season=receipt["season"],
                games=games, teams=list(TEAMS.values()), history=history, models=list(models.values()))


def publish(destination, content):
    destination=destination.expanduser().absolute()
    destination.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    require(not destination.parent.is_symlink() and not destination.is_symlink(), "Unsafe projection path")
    if os.name!="nt":
        require(destination.parent.stat().st_mode & 0o077==0,"Projection directory must be private (0700)")
    fd,temp=tempfile.mkstemp(dir=destination.parent,prefix=".gui-live-")
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as f:
            json.dump({"payload":content,"sha256":digest(content)},f,allow_nan=False,separators=(",",":"))
            f.flush()
            os.fsync(f.fileno())
        os.replace(temp,destination)
    finally:
        Path(temp).unlink(missing_ok=True)


def main():
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("--ledger-dir",type=Path,default=ROOT/"data"/"operational-v1")
    parser.add_argument("--destination",type=Path,default=Path(os.environ.get("NBA_LAB_LIVE_PROJECTION",str(DEFAULT))))
    args=parser.parse_args()
    try:
        value=projection(args.ledger_dir)
        publish(args.destination,value)
        print(json.dumps(dict(status="PUBLISHED_GUI_PROJECTION",games=len(value["games"]),history=len(value["history"]),
                              snapshot_at_utc=value["snapshot_at_utc"])))
    except Exception as exc:
        parser.exit(1,"Live export refused: "+(str(exc) if isinstance(exc,ValueError) else type(exc).__name__)+"\n")


if __name__=="__main__":
    main()

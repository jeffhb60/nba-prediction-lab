"""Publish display-only historical and research evidence from trusted local exports.

No API access, model loading, training, or changes to research/holdout artifacts.
"""
from argparse import ArgumentParser
from datetime import datetime, timezone
from hashlib import sha256, file_digest
import json
import math
from pathlib import Path
import re
from collections import defaultdict

from export_live import ROOT, DEFAULT, TEAMS, digest, publish, require

SEASONS = tuple(f"{y}-{(y+1)%100:02}" for y in range(2006, 2026))
METRICS = ("accuracy", "brier", "log_loss", "roc_auc", "mae", "rmse", "bias",
           "coverage", "coverage_80", "coverage80", "coverage95", "width80", "width95", "ece")
FEATURES = ("history_games", "rest_days", "back_to_back", "games_previous_7_days",
            *(f"last{n}_{m}" for n in (5,10,20) for m in
              ("points","margin","offensive_rating","defensive_rating","net_rating","pace","rebounds","assists")))
HOLDOUT_PIN = "9c2ff11771db6783ade68463608b90a29cf3de59b92d1daddd6d76fe433dce39"


def file_hash(path):
    with path.open("rb") as f:
        return file_digest(f,"sha256").hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def checked(path, expected):
    require(file_hash(path)==expected, "Artifact checksum mismatch")
    return path


def numeric(value):
    try:
        n=float(value)
        return n if math.isfinite(n) else None
    except (TypeError, ValueError):
        return None


def metrics(row):
    return {k:numeric(row[k]) for k in METRICS if k in row}


def series(run, name, scope, key):
    folds={k:dict(n=v.get("validation"), metrics=metrics(v["metrics"]))
           for k,v in run.get("folds",{}).items() if re.fullmatch(r"20\d\d-\d\d",k) and "metrics" in v}
    return dict(id=key, name=name, scope=scope, target=run["target"],
                stage=run.get("stage",run.get("variant","")), created=run.get("created"),
                parent=run.get("parent"), features=run.get("features",run.get("columns",[])),
                training_seasons=run.get("training_seasons",[]), metrics=metrics(run["pooled"]),
                folds=folds, n=sum(v["n"] or 0 for v in folds.values()),
                versions=run.get("versions",{}), model_sha256=run.get("model_sha256"),
                estimator=run.get("estimator","")[:4000])


def research(root):
    rows=[]; candidates=[]
    for f in sorted((root/"artifacts/runs").glob("*/run.json")):
        if not re.fullmatch("[0-9a-f]{32}",f.parent.name):
            continue
        r=read(f)
        require(r["run_id"]==f.parent.name,"Research run identity mismatch")
        checked(f.parent/"validation.parquet",r["predictions_sha256"])
        checked(f.parent/"model.joblib",r["model_sha256"])
        rows.append(series(r,r["name"],"development",r["run_id"]))
    study=root/"artifacts/phase4a-v1"
    if (study/"experiments.json").is_file():
        report=read(study/"experiments.json")
        require(report["scope"]=="retrospective_development_only" and report["deployment_approved"] is False,"Study scope mismatch")
        for key, row in sorted(report["components"].items()):
            require(re.fullmatch(r"[A-Za-z0-9_-]+",key),"Invalid study component")
            f=study/"components"/key/"run.json"
            r=read(checked(f,row["metadata_sha256"]))
            checked(f.parent/"validation.parquet",r["predictions_sha256"])
            checked(f.parent/"model.joblib",r["model_sha256"])
            rows.append(series(r,r["name"]+" / "+r["variant"],"advanced_development",key))
    holdout=root/"results/holdout/2025-26/33_evaluation.json"
    if holdout.is_file():
        report=read(holdout)
        require(sha256(json.dumps(report,sort_keys=True,allow_nan=False).encode()).hexdigest()==HOLDOUT_PIN,"Reviewed holdout report checksum mismatch")
        checked(holdout.parent/"replay/predictions.parquet",report["predictions_sha256"])
        for key,r in report["overall"].items():
            rows.append(dict(id=key,name=r["model"],scope="holdout",target=r["target"],stage=r["role"],created=None,
                parent=r["run_id"],features=[],training_seasons=[],metrics=metrics(r["holdout"]),folds={},n=report["games"],
                versions={},model_sha256=None,estimator=""))
    store=root/"artifacts/production"
    if (store/"registry.json").is_file():
        for version,entry in read(store/"registry.json")["candidates"].items():
            require(re.fullmatch(r"season-2025-26-[0-9a-f]{16}",version),"Invalid candidate identity")
            folder=store/version
            r=read(checked(folder/"manifest.json",entry["manifest_sha256"]))
            checked(folder/"model.joblib",r["model_sha256"])
            require(r["version"]==version and r["decision"]["deployment_approved"] is False,"Candidate scope mismatch")
            candidates.append(dict(version=version,status=entry["status"],created=r["created"],cutoff=r["sources"]["cutoff"],
                features=len(r["features"]),model_sha256=r["model_sha256"],decision=r["decision"]["official_status"],
                recipes=[dict(role=k,model=v["model"],target=v["target"],run_id=v["run_id"]) for k,v in r["recipes"].items()]))
    return dict(contract="research-v1",rows=rows,candidates=candidates)


def season_data(root,season):
    import pandas as pd
    folder=root/("data/holdout-v1/2025-26" if season=="2025-26" else "data/hub-v1/"+season)
    if not (folder/"manifest.json").is_file():
        return None
    meta=read(folder/"manifest.json")
    if season=="2025-26":
        require(meta["season"]==season and meta["status"]=="REPLAY_MATCH","Holdout manifest scope mismatch")
    else:
        dev=root/"data/development-v1/manifest.json"
        if dev.is_file():
            require(read(dev)["sources"][season]==file_hash(folder/"manifest.json"),"Development manifest source mismatch")
    def load(name):
        path=folder/(name+".parquet")
        expected=meta["files"][path.name] if season=="2025-26" else meta[name]["sha256"]
        return pd.read_parquet(checked(path,expected))
    games,features=load("games"),load("team-features")
    require(games.game_id.is_unique and games.season_id.eq("nba:season:"+season).all()
            and games.game_type.eq("regular_season").all(),"Historical game scope mismatch")
    require(features.season.eq(season).all() and features.game_type.eq("regular_season").all()
            and features.definition_version.eq("historical-features-v1").all(),"Historical feature scope mismatch")
    index=features.set_index(["canonical_game_id","canonical_team_id"],verify_integrity=True)
    expected={(r.game_id,t) for r in games.itertuples() for t in (r.home_team_id,r.away_team_id)}
    require(set(index.index)==expected,"Historical pair coverage mismatch")
    # Historical player averages use only earlier appearances with this team.
    player_file = folder/"regular-player-games.parquet" if season=="2025-26" else root/"data/integrity-v1"/season/"regular-player-games.parquet"
    player_groups=defaultdict(list)
    player_history=defaultdict(lambda: defaultdict(list))
    if player_file.is_file():
        from export_live import native
        player_meta=meta["files"][player_file.name] if season=="2025-26" else read(player_file.parent/"manifest.json")["regular-player-games"]
        players=pd.read_parquet(checked(player_file,player_meta))
        seen=set()
        for r in players.to_dict("records"):
            gid="nba:game:"+str(r["GAME_ID"])
            team="nba:team:"+str(r["TEAM_ID"])
            ident=str(r["PLAYER_ID"])
            require((gid,team) in expected and (gid,team,ident) not in seen,"Historical player identity mismatch")
            seen.add((gid,team,ident))
            minute=native(r,"MIN")
            if isinstance(minute,str) and ":" in minute:
                try:
                    m,sec=minute.split(":")
                    minute=float(m)+float(sec)/60
                except ValueError:
                    continue
            vals=[numeric(minute),*(numeric(native(r,k)) for k in ("PTS","REB","AST"))]
            if all(v is not None and v>=0 for v in vals) and vals[0]>0 and isinstance(r.get("PLAYER_NAME"),str):
                player_groups[gid,team].append((ident,r["PLAYER_NAME"],vals))
    def player_form(t):
        result=[]
        for ident,history in player_history[t].items():
            recent=history[-5:]
            means=[sum(v[1][i] for v in recent)/len(recent) for i in range(4)]
            result.append(dict(id=ident,name=recent[-1][0],**dict(zip(("minutes","points","rebounds","assists"),means))))
        return sorted(result,key=lambda r:(-r["minutes"],r["id"]))[:8]
    dates=pd.to_datetime(games.game_date,errors="raise")
    require(dates.notna().all(),"Historical game date missing")
    out=[]; records={}
    for day, slate in games.groupby(pd.to_datetime(games.game_date).dt.strftime("%Y-%m-%d"),sort=True):
        pending=[]; pending_players=[]
        for r in slate.itertuples():
            h,a=r.home_team_id,r.away_team_id
            require(h in TEAMS and a in TEAMS and h!=a and numeric(r.home_score)>0 and numeric(r.away_score)>0 and r.home_score!=r.away_score,"Invalid historical final")
            def side(t):
                values=index.loc[(r.game_id,t)]
                require(str(values.game_date)[:10]==day,"Historical feature date mismatch")
                prev=records.get(t,[])
                require(numeric(values.history_games)==len(prev),"Historical prior-game count mismatch")
                return dict(team=TEAMS[t],wins=sum(prev),losses=len(prev)-sum(prev),
                            form={k:numeric(values[k]) for k in FEATURES if k in values},players=player_form(t))
            out.append(dict(id=r.game_id,date=day,home=side(h),away=side(a),home_score=int(r.home_score),away_score=int(r.away_score)))
            pending.extend(((h,int(r.home_score>r.away_score)),(a,int(r.away_score>r.home_score))))
            for t in (h,a):
                pending_players.extend((t,*v) for v in player_groups[r.game_id,t])
        for t,w in pending:
            records.setdefault(t,[]).append(w)
        for t,ident,name,vals in pending_players:
            player_history[t][ident].append((name,vals))
    if season=="2025-26":
        path=root/"results/holdout/2025-26/33_evaluation.json"
        if path.is_file():
            review=read(path)
            require(sha256(json.dumps(review,sort_keys=True,allow_nan=False).encode()).hexdigest()==HOLDOUT_PIN,"Holdout report changed")
            f=pd.read_parquet(checked(path.parent/"replay/predictions.parquet",review["predictions_sha256"]))
            require(f.index.is_unique and set(f.index)=={g["id"] for g in out},"Holdout game coverage mismatch")
            for g in out:
                row=f.loc[g["id"]]
                require(numeric(row["margin"])==g["home_score"]-g["away_score"]
                        and numeric(row["total"])==g["home_score"]+g["away_score"]
                        and numeric(row["home_win"])==int(g["home_score"]>g["away_score"]),"Holdout result mismatch")
                g["holdout"]={k:numeric(row[k]) for k in ("champion_home_win","champion_margin","champion_total","challenger_home_win","challenger_margin","challenger_total")}
    return dict(contract="historical-v1",season=season,games=out)


def main():
    p=ArgumentParser(description=__doc__)
    p.add_argument("--root",type=Path,default=ROOT)
    p.add_argument("--destination",type=Path,default=DEFAULT.parent)
    args=p.parse_args()
    report=research(args.root)
    publish(args.destination/"research.json",report)
    found=[]
    for season in SEASONS:
        value=season_data(args.root,season)
        if value is not None:
            publish(args.destination/f"season-{season}.json",value)
            found.append(season)
    print(json.dumps(dict(status="PUBLISHED_RESEARCH",research=len(report["rows"]),candidates=len(report["candidates"]),seasons=found)))


if __name__=="__main__":
    main()

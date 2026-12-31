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
# Display the full prior-date source feature catalog (not an assertion that each is trained).
FEATURES = ("history_games", "rest_days", "back_to_back", "days_since_previous_game",
            "games_previous_7_days", "games_previous_14_days", "opponent_last10_margin",
            "previous_two_games_player_overlap", "previous_top5_minutes_share",
            *(f"last{n}_{m}" for n in (5,10,20) for m in
              ("games","points","margin","adjusted_margin","offensive_rating","defensive_rating",
               "net_rating","pace","rebounds","assists","blocks","turnovers","steals",
               "fg_pct","fg3_pct","ft_pct","fg3a","fga")))
FORECAST_KEYS=tuple(f"{role}_{target}" for role in ("champion","challenger") for target in ("home_win","margin","total"))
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


def certified_holdout(root):
    path=root/"results/holdout/2025-26/33_evaluation.json"
    if not path.is_file():
        return None
    report=read(path)
    require(sha256(json.dumps(report,sort_keys=True,allow_nan=False).encode()).hexdigest()==HOLDOUT_PIN,
            "Reviewed holdout report checksum mismatch")
    return report


def development_evidence(root):
    """Verified base development matrix and original selected chronological OOF predictions."""
    import pandas as pd
    folder=root/"data/development-v1"
    if not (folder/"manifest.json").is_file():
        return None
    meta=read(folder/"manifest.json")
    audit=read(root/"data/integrity-report.json")
    require(audit["status"]=="REPLAY_MATCH" and not audit["mismatches"]
            and audit["dataset_manifest_sha256"]==file_hash(folder/"manifest.json"),
            "Development integrity receipt mismatch")
    x,y=(pd.read_parquet(checked(folder/(name+".parquet"),meta[name+"_sha256"])) for name in ("predictors","labels"))
    require(x.index.is_unique and x.index.equals(y.index) and list(x)==meta["columns"] and len(x)==meta["rows"],
            "Development predictor identity mismatch")
    estimates={}; models={}
    report=certified_holdout(root)
    if report:
        for key in FORECAST_KEYS:
            selected=report["overall"][key]
            run_id=selected["run_id"]
            require(re.fullmatch("[0-9a-f]{32}",run_id),"Invalid selected run identity")
            run=root/"artifacts/runs"/run_id
            if not (run/"run.json").is_file():
                continue
            r=read(run/"run.json")
            target=selected["target"]
            require(r["run_id"]==run_id and r["target"]==target and key.endswith("_"+target)
                    and r["dataset"]==audit["dataset_manifest_sha256"],
                    "Selected backtest run identity mismatch")
            f=pd.read_parquet(checked(run/"validation.parquet",r["predictions_sha256"]))
            require(f.index.is_unique and set(f.index)<=set(y.index) and f.season.eq(y.loc[f.index,"season"]).all()
                    and f.actual.eq(y.loc[f.index,target]).all(),"Backtest label or game mismatch")
            # Selected ensembles/calibrators consume earlier base validation folds
            # for warmup. Their own declared folds, not all base folds, are scored.
            declared=r["folds"]
            require(bool(declared) and set(declared)<=set(meta["folds"])
                    and set(f.season)==set(declared),"Backtest fold coverage mismatch")
            for season, fold in declared.items():
                expected=y.index[y.season==season]
                require(len(expected)>0
                        and fold["validation"]==meta["folds"][season]["validation"]==len(expected)
                        and set(f.loc[f.season==season].index)==set(expected),
                        "Backtest validation coverage mismatch")
            require(f.prediction.map(lambda v:numeric(v) is not None and (target!="home_win" or 0<=v<=1)).all(),
                    "Invalid backtest prediction")
            estimates[key]=f.prediction
            models[key]={"name":selected["model"],"run_id":run_id}
    return x,y,estimates,models


def feature_coverage(x):
    return {str(k):dict(missing=int(v),total=len(x)) for k,v in x.isna().sum().items()}


def add_predictors(g, x):
    row=x.loc[g["id"]]
    g["predictors"]={str(k):numeric(v) for k,v in row.items()}


def season_data(root,season,evidence=None):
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
    coverage={}
    backtest_models={}
    if season!="2025-26" and evidence is not None:
        x,y,estimates,backtest_models=evidence
        ix=y.index[y.season==season]
        require(set(ix)=={g["id"] for g in out},"Development archive season mismatch")
        coverage=feature_coverage(x.loc[ix])
        for g in out:
            gid=g["id"]
            require(y.at[gid,"home_win"]==int(g["home_score"]>g["away_score"])
                    and y.at[gid,"margin"]==g["home_score"]-g["away_score"]
                    and y.at[gid,"total"]==g["home_score"]+g["away_score"],"Development archive labels mismatch")
            add_predictors(g,x)
            values={k:numeric(v.loc[gid]) for k,v in estimates.items() if gid in v.index}
            if values:
                g["backtest"]=values
    if season=="2025-26":
        if "predictors.parquet" in meta["files"]:
            x=load("predictors")
            require(x.index.is_unique and set(x.index)=={g["id"] for g in out},"Holdout predictor coverage mismatch")
            coverage=feature_coverage(x)
            for g in out:
                add_predictors(g,x)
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
    return dict(contract="historical-v1",season=season,games=out,coverage=coverage,backtest_models=backtest_models)


def current_replay(root, *, require_phase5j=False):
    """Display existing Phase 3.8 evidence only, never issue or backfill the ledger."""
    import pandas as pd
    path=root/"results/local/phase5j_season_replay.json"
    phase5j=path.is_file()
    if not phase5j:
        require(not require_phase5j, "Run operations.py replay-season on the Phase 4 branch first")
        path=root/"results/local/37_current_season_replay.json"
    if not path.is_file():
        return None
    r=read(path)
    key=r["run_id"]
    require(re.fullmatch("[0-9a-f]{24}",key) and
            sha256(json.dumps(r["context"],sort_keys=True,allow_nan=False).encode()).hexdigest()[:24]==key
            and r["prospective_predictions"]==0 and r["deployment_approved"] is False,"Invalid replay scope")
    folder=root/"results/current-season/2026-27"/key
    require(read(folder/"receipt.json")==r,"Replay receipt mismatch")
    require(set(r["files"])=={"predictions.parquet","predictors.parquet","history.json"},"Invalid replay files")
    for name,checksum in r["files"].items():
        checked(folder/name,checksum)
    f=pd.read_parquet(folder/"predictions.parquet")
    x=pd.read_parquet(folder/"predictors.parquet")
    require(f.index.is_unique and f.index.equals(x.index) and len(f)==r["games"]
            and f.season.eq("2026-27").all() and f.prediction_type.eq("retrospective").all(),"Replay identity mismatch")
    if phase5j:
        context=r["context"]
        require(context["protocol"]=="phase5j-prior-date-v1","Unknown season replay protocol")
        version=context["version"]
        require(re.fullmatch(r"season-2025-26-[0-9a-f]{16}",version),"Invalid replay candidate")
        store=root/"artifacts/production"
        entry=read(store/"registry.json")["candidates"][version]
        require(entry["status"]=="verified_offline" and entry["manifest_sha256"]==context["manifest_sha256"],
                "Replay candidate registration differs")
        manifest=read(checked(store/version/"manifest.json",context["manifest_sha256"]))
        require(manifest["version"]==version and manifest["model_sha256"]==context["model_sha256"]
                and manifest["decision"]["deployment_approved"] is False
                and list(x)==manifest["features"],"Replay model lineage differs")
        checked(store/version/"model.joblib",context["model_sha256"])
        source=context["source"]
        coverage=r["coverage"]
        require(coverage["eligible"]==coverage["replayed"]==len(f)>0
                and f.game_date.min().strftime("%Y-%m-%d")==r["first_date"]
                and f.game_date.max().strftime("%Y-%m-%d")==r["last_date"]
                and r["last_date"]<source["before_date"]
                and re.fullmatch(r"[0-9a-f]{64}",source["snapshot_id"]),
                "Replay coverage or cutoff mismatch")
    games=[]
    for gid,row in f.iterrows():
        h,a=row.home_team_id,row.away_team_id
        hs,aws=numeric(row.home_score),numeric(row.away_score)
        require(h in TEAMS and a in TEAMS and h!=a and hs is not None and aws is not None
                and hs>0 and aws>0 and hs!=aws and row.margin==hs-aws and row.total==hs+aws
                and row.home_win==int(hs>aws),"Invalid replay result")
        def side(team,prefix):
            vals={k:numeric(x.at[gid,prefix+k]) for k in FEATURES if prefix+k in x}
            return dict(team=TEAMS[team],wins=None,losses=None,form=vals,players=[])
        estimates={k:numeric(row[k]) for k in FORECAST_KEYS}
        require(all(v is not None and (not k.endswith("home_win") or 0<=v<=1) for k,v in estimates.items()),
                "Invalid replay prediction")
        g=dict(id=gid,date=str(row.game_date)[:10],home=side(h,"home_"),away=side(a,"away_"),
               home_score=int(hs),away_score=int(aws),replay=estimates)
        add_predictors(g,x)
        games.append(g)
    return dict(contract="historical-v1",season="2026-27",games=games,coverage=feature_coverage(x),
                replay_version=r["context"]["version"],replay_through=r["last_date"],
                replay_protocol=r["context"].get("protocol","legacy"),
                replay_coverage=r.get("coverage") if phase5j else None,
                replay_cutoff=r["context"]["source"]["before_date"] if phase5j else None,
                replay_run_id=key)


def main():
    p=ArgumentParser(description=__doc__)
    p.add_argument("--root",type=Path,default=ROOT)
    p.add_argument("--destination",type=Path,default=DEFAULT.parent)
    p.add_argument("--season-replay-only",action="store_true",
                   help="Publish only the verified Phase 5J current-season archive")
    args=p.parse_args()
    if args.season_replay_only:
        value=current_replay(args.root,require_phase5j=True)
        publish(args.destination/"season-2026-27.json",value)
        print(json.dumps(dict(status="PUBLISHED_SEASON_REPLAY",games=len(value["games"]),
                              replay_through=value["replay_through"],run_id=value["replay_run_id"])))
        return
    report=research(args.root)
    publish(args.destination/"research.json",report)
    found=[]
    evidence=development_evidence(args.root)
    for season in SEASONS:
        value=season_data(args.root,season,evidence)
        if value is not None:
            publish(args.destination/f"season-{season}.json",value)
            found.append(season)
    current=current_replay(args.root)
    if current is not None:
        publish(args.destination/"season-2026-27.json",current)
        found.append("2026-27")
    print(json.dumps(dict(status="PUBLISHED_RESEARCH",research=len(report["rows"]),candidates=len(report["candidates"]),seasons=found)))


if __name__=="__main__":
    main()

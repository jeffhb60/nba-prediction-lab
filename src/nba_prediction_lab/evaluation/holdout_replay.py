"""Offline Phase 3.6. No training, season refresh or model selection."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import joblib
import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits

import cold_start as cold
import elo_baseline as elo
import experiments as lab
import season_refresh as sr
import selection_lab as sel

# Canonical digest of the reviewed 28_selection.json. Independent of CRLF.
PIN = "63dc8b3828f966d6263fefe26e0e5089fc21ea699ae7764ba502bf01334dfcff"
SEASON = "2025-26"
OUT = Path("results/holdout") / SEASON
ROLES = ("champion", "challenger")
TARGETS = ("home_win", "margin", "total")
LIMITS = {"home_win": {"accuracy": [.63, 1], "log_loss": [0, .635],
                      "brier": [0, .222], "roc_auc": [.69, 1], "ece": [0, .04]},
          "margin": {"mae": [0, 11.25], "coverage80": [.76, .84], "coverage95": [.92, .98]},
          "total": {"mae": [0, 15.5], "coverage80": [.76, .84], "coverage95": [.92, .98]}}


def digest_json(obj):
    return sha256(json.dumps(obj, sort_keys=True, allow_nan=False).encode()).hexdigest()


def selected(doc):
    if (digest_json(doc) != PIN or doc["holdout_opened"] or not doc["context"]["development_only"]
            or doc["status"] != "development_selection_only"):
        raise ValueError("Expected the reviewed, unchanged Notebook 28 selection")
    rows = {r["run_id"]: r for r in doc["results"]}
    picks = {}
    for t in TARGETS:
        for role in ROLES:
            d = doc["decisions"][t]
            row = rows[d[role+"_id"]]
            if row["target"] != t or row["model"] != d[role]:
                raise ValueError("Finalist mapping changed")
            picks[role+"_"+t] = row
    return picks


def preflight(root):
    doc = lab.read(root/sel.e.OUT/sel.FILES[28])
    picks = selected(doc)
    x, y, fp, extra, state = cold.prepare(root)
    if fp != doc["context"]["dataset"] or lab.versions() != doc["context"]["environment"]:
        raise ValueError("Use the original development export and Delivery C environment")
    refs = {c: doc["context"]["components"][c] for r in picks.values()
            for c in r["inputs"] if c != "history"}
    ids = {**refs, **{k:r["run_id"] for k,r in picks.items()}}
    registry = lab.read(root/lab.REGISTRY)["models"]
    master = {r["run_id"]: r for r in lab.read(root/lab.MASTER)["runs"]}
    folders = {}
    for name, key in ids.items():
        folder = root/"artifacts/runs"/key
        pin = doc["artifacts"][key]
        target = picks[name]["target"] if name in picks else name.split("__")[0]
        for filename, tag in (("run.json", "metadata"), ("model.joblib", "model"),
                              ("validation.parquet", "validation")):
            if lab.digest(folder/filename) != pin[tag]:
                raise ValueError("Changed artifact "+name+" "+filename)
        row = lab.read(folder/"run.json")
        entry = registry[key]
        if (row["run_id"] != key or row["dataset"] != fp or row["target"] != target
                or entry["features"] != row["features"] or entry["target"] != target
                or entry["model_sha256"] != pin["model"] or entry["versions"] != lab.versions()
                or master[key]["pooled"] != row["pooled"] or row["training_seasons"][-1] != lab.SEASONS[-1]
                or (name in picks and row["features"] != picks[name]["inputs"])):
            raise ValueError("Registry or results mismatch for "+name)
        folders[name] = folder
    # Only local models matching the reviewed checksums are deserialized.
    models = {k: joblib.load(f/"model.joblib") for k,f in folders.items()}
    for name in refs:
        component = models[name]
        if (not isinstance(component, cold.Forecast) or component.variant != "prior"
                or component.target != name.split("__")[0] or component.state != state):
            raise ValueError("Unexpected saved feature state "+name)
    policy = dict(version="phase-3.6-v1", selection=PIN, season=SEASON, dataset=fp,
                  runs=ids, limits=LIMITS, primary="champion", comparison_only="challenger",
                  interval_method="fixed development absolute error radii",
                  drift_reference="2024-25", protocol="full slate before updating any results")
    return dict(policy=policy, rows=picks, models=models, folders=folders, x=x, y=y,
                state=state, extra=extra)


def snapshot(root, bundle):
    folder = root/sr.PRIVATE
    seal = sr.verify(folder, bundle["policy"]["dataset"])
    hx, hy, raw = [pd.read_parquet(folder/(f+".parquet")) for f in ("predictors","labels","games")]
    if (len(hy) != 1230 or seal["games"] != 1230 or not hx.index.equals(hy.index)
            or list(hx) != list(bundle["x"]) or hy.index.intersection(bundle["y"].index).size
            or set(hy.season) != {SEASON} or hy.game_date.isna().any()
            or not hy.game_date.is_monotonic_increasing or hy.game_date.min() <= bundle["y"].game_date.max()
            or hy.game_date.min() < pd.Timestamp("2025-10-01") or hy.game_date.max() >= pd.Timestamp("2026-05-01")
            or not np.isfinite(hy[list(TARGETS)]).all().all() or hy.margin.eq(0).any()
            or not hy.total.gt(hy.margin.abs()).all()):
        raise ValueError("Invalid holdout partition")
    g = elo.fixtures(raw, hy)[elo.FIELDS]
    counts = pd.concat([g.home_team_id, g.away_team_id]).value_counts()
    totals = raw.set_index("game_id").loc[hy.index]
    if (len(counts) != 30 or not counts.eq(82).all() or g.isna().any().any()
            or g.home_team_id.eq(g.away_team_id).any()
            or not (totals.home_score+totals.away_score).eq(hy.total).fillna(False).all()):
        raise ValueError("Unexpected schedule or scores")
    return hx, hy, g, seal


def chronology(state, games, x, y, forecast):
    """The prediction callback receives pregame information only."""
    state = deepcopy(state)
    if not games.index.equals(y.index) or not games.index.equals(x.index) or not x.index.is_unique:
        raise ValueError("Unmatched game IDs")
    parts = []
    for day, slate in games[elo.FIELDS].groupby("game_date", sort=True):
        date = str(day.date())
        if date <= state.ratings.through or set(slate.season) != {SEASON}:
            raise ValueError("Invalid replay date")
        state.start(SEASON)
        idx = slate.index
        pending, quotes = [], []
        for key, h, a in slate[["home_team_id", "away_team_id"]].itertuples(name=None):
            for team, side in ((h, "home"), (a, "away")):
                if state.current.get(team, (0,))[0] != x.at[key, side+"_history_games"]:
                    raise ValueError("Pregame history mismatch at "+str(key))
            quote, p = state.quote(h, a)
            quotes.append(quote)
            pending.append((key, h, a, p))
        batch = forecast(x.loc[idx], pd.DataFrame(quotes, index=idx))
        if not batch.index.equals(idx) or not np.isfinite(batch.to_numpy(float)).all():
            raise ValueError("Invalid forecast batch")
        parts.append(batch.copy())
        for key, h, a, p in pending:
            state.update(h, a, float(y.at[key, "total"]), float(y.at[key, "margin"]), p)
        state.ratings.through = date
    return pd.concat(parts, verify_integrity=True).loc[y.index]


def predict(bundle, x, extra):
    features = pd.DataFrame(index=x.index)
    features["history"] = x[["home_history_games","away_history_games"]].min(axis=1)
    for name, obj in bundle["models"].items():
        if name not in bundle["rows"]:
            matrix = cold.design(x, extra, obj.target, obj.variant)
            features[name] = lab.predict(obj.pipeline, obj.target, matrix)
    out = features.copy()
    for name, row in bundle["rows"].items():
        model = bundle["models"][name]
        out[name] = lab.predict(model, row["target"], features[row["inputs"]])
        if row["target"] == "home_win":
            if not out[name].between(0, 1).all():
                raise ValueError("Invalid win probability")
        else:
            for level, radius in row["final_radii"].items():
                out[name+"_lo"+level] = out[name]-radius
                out[name+"_hi"+level] = out[name]+radius
    for role in ROLES:
        m, t = out[role+"_margin"], out[role+"_total"]
        out[role+"_home_score"] = (t+m)/2
        out[role+"_away_score"] = (t-m)/2
    return out.join(extra)


def saved(root, policy):
    folder = root/OUT/"replay"
    receipt = lab.read(folder/"32_replay.json")
    path = folder/"predictions.parquet"
    if (receipt["policy"] != policy or lab.read(root/OUT/"protocol.json") != policy
            or lab.digest(path) != receipt["predictions_sha256"]):
        raise ValueError("Replay or protocol changed")
    return pd.read_parquet(path), receipt


def replay(root, bundle, *, confirm=False):
    if confirm is not True:
        raise PermissionError("Use run_holdout.py --confirm-holdout 2025-26")
    dest = root/OUT
    policy = bundle["policy"]
    if any((dest/t).exists() for t in TARGETS):
        raise ValueError("Prior evaluation found. Investigate before claiming an independent test.")
    if (dest/"replay").exists():
        return saved(root, policy)
    dest.mkdir(parents=True, exist_ok=True)
    rules = dest/"protocol.json"
    if rules.exists() and lab.read(rules) != policy:
        raise ValueError("Conflicting protocol")
    if not rules.exists():
        lab.write(rules, policy)
    hx, hy, games, seal = snapshot(root, bundle)
    with threadpool_limits(limits=1):
        pred = chronology(bundle["state"], games, hx, hy, lambda x,z: predict(bundle, x, z))
    result = games.join(pred).join(hy[list(TARGETS)])
    result["home_score"] = (result.total+result.margin)/2
    result["away_score"] = (result.total-result.margin)/2
    if sr.verify(root/sr.PRIVATE, policy["dataset"]) != seal:
        raise ValueError("Snapshot changed during replay")
    with TemporaryDirectory(dir=dest) as tmp:
        stage = Path(tmp)/"replay"
        stage.mkdir()
        path = stage/"predictions.parquet"
        result.to_parquet(path)
        receipt = dict(policy=policy, holdout=seal, created=sr.now(), games=len(result),
                       dates=result.game_date.nunique(), predictions_sha256=lab.digest(path))
        lab.write(stage/"32_replay.json", receipt)
        stage.rename(dest/"replay")
    return saved(root, policy)

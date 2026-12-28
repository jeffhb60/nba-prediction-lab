"""Development-only team-score experiments. Use trusted local artifacts only."""
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
import re

import numpy as np
import pandas as pd
from scipy.special import ndtr
from sklearn.dummy import DummyRegressor
from sklearn.ensemble import RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits

import boost_suite as boost
import cold_start as cold
import elo_baseline as elo
import ensemble_lab as e
import experiments as lab
import selection_lab as sel

OUT = e.OUT
FILES = {29: "29_scores.json", 30: "30_simulation.json", 31: "31_supplement.json"}
FAMILIES = ("ridge", "forest", "XGBoost", "LightGBM", "CatBoost", "multi-ridge")
METHODS = ("normal", "empirical", "conditional")
PAIR = ["home_score", "away_score"]
POINTS = PAIR + ["margin", "total"]
WIN = "home_win"
DRAWS = 10000
VERSION = "score-v1"


def scores(y):
    h, a = (y.total+y.margin)/2, (y.total-y.margin)/2
    if (not np.isfinite([h, a]).all() or (h <= 0).any() or (a <= 0).any()
            or (h % 1).any() or (a % 1).any() or h.eq(a).any()
            or not h.gt(a).eq(y.home_win).all()):
        raise ValueError("Invalid final scores")
    return pd.DataFrame(dict(home_score=h, away_score=a))


def histories(g, y):
    """Form-aware features. All games on the same date are quoted before updating."""
    if not g.index.equals(y.index) or not g.index.is_unique or not g.season.equals(y.season):
        raise ValueError("Fixture mismatch")
    result = {}
    state = defaultdict(list)
    labels = scores(y)
    for _, block in g.groupby(pd.to_datetime(g.game_date).dt.normalize(), sort=True):
        pending = []
        for key, season, home, away in block[["season", "home_team_id", "away_team_id"]].itertuples(name=None):
            row = {}
            for side, team, opp, venue in (("home", home, away, 1), ("away", away, home, 0)):
                old = state[season, team]
                against = state[season, opp]
                recent = old[-10:]
                venue_pts = [v[0] for v in old if v[2] == venue][-10:]
                row[side+"_venue"] = np.mean(venue_pts) if venue_pts else np.nan
                row[side+"_volatility"] = np.std([v[0] for v in recent]) if len(recent) >= 5 else np.nan
                row[side+"_adjusted_allowed"] = np.mean([v[3] for v in recent]) if recent else np.nan
                baseline = np.mean([v[0] for v in against[-10:]]) if against else None
                pending.append((season, team, key, venue, baseline))
            result[key] = row
        for season, team, key, venue, baseline in pending:
            h, a = labels.loc[key]
            pts, allowed = (h, a) if venue else (a, h)
            state[season, team].append((pts, allowed, venue, allowed-baseline if baseline else 0.))
    return pd.DataFrame.from_dict(result, orient="index").loc[y.index]


def design(x, extra, recent):
    out = extra.join(recent)
    for side, opp in (("home", "away"), ("away", "home")):
        for feature in ("history_games", "rest_days", "back_to_back", "games_previous_7_days",
                        "previous_two_games_player_overlap", "previous_top5_minutes_share"):
            col = side+"_"+feature
            out[col] = x[col]
        out[side+"_fatigue"] = x[side+"_back_to_back"] * x[side+"_games_previous_7_days"]
        out[side+"_rest_edge"] = x[side+"_rest_days"] * x[opp+"_back_to_back"]
        for w in (5, 10, 20):
            prefix = f"{side}_last{w}_"
            for field in ("points", "margin", "offensive_rating", "defensive_rating",
                          "points_era_relative", "turnovers"):
                out[prefix+field] = x[prefix+field]
            off = x[prefix+"offensive_rating"]
            defense = x[f"{opp}_last{w}_defensive_rating"]
            out[prefix+"efficiency_gap"] = off-defense
            # Ratio of rolling means approximates possessions when no pace feed exists.
            out[prefix+"poss"] = (100*x[prefix+"points"]/off.where(off > 0)).clip(65, 145)
    out["expected_possessions"] = (out.home_last10_poss+out.away_last10_poss)/2
    for side, opp in (("home", "away"), ("away", "home")):
        out[side+"_pace_score"] = out.expected_possessions * (
            out[side+"_last10_offensive_rating"]+out[opp+"_last10_defensive_rating"])/200
    return out.astype(float).replace([np.inf, -np.inf], np.nan)


def load(root):
    path = root/OUT/"28_selection.json"
    doc = lab.read(path)
    x, y, fp, extra, _ = cold.prepare(root)
    if (doc["status"] != "development_selection_only" or doc["holdout_opened"]
            or doc["context"]["dataset"] != fp or not doc["context"]["development_only"]
            or set(y.season) != set(lab.SEASONS)):
        raise ValueError("Expected matching frozen development selection")
    for n in (26, 27):
        f = sel.FILES[n]
        if lab.digest(root/OUT/f) != doc["reports"][f]:
            raise ValueError("Changed selection inputs")
    context = dict(dataset=fp, selection=lab.digest(path), code=lab.digest(Path(__file__)),
                   versions=lab.versions(), libraries={k:v[1] for k,v in boost.LIBRARIES.items()},
                   development_only=True)
    return x, y, extra, context, doc


def matrix(root, data):
    x, y, extra, context, _ = data
    g, fp = elo.development_games(root)
    if fp != context["dataset"]:
        raise ValueError("Stale games")
    return design(x, extra, histories(g, y))


def estimator(family):
    if family in ("ridge", "multi-ridge"):
        reg = Ridge(alpha=100)
    elif family == "forest":
        reg = RandomForestRegressor(n_estimators=80, max_depth=10, min_samples_leaf=18,
                                    max_features=.6, n_jobs=2, random_state=29)
    elif family in boost.LIBRARIES:
        reg = boost.PointsModel(family, boost.settings(family))
    else:
        raise ValueError(family)
    pipe = make_pipeline(SimpleImputer(strategy="median", keep_empty_features=True),
                         StandardScaler(), reg)
    return pipe.set_output(transform="pandas")


@dataclass
class Direct:
    family: str

    def fit(self, X, truth):
        if self.family == "multi-ridge":
            self.joint = estimator(self.family).fit(X, truth)
        else:
            self.models = []
            for j, other in enumerate(("away", "home")):
                # Compact Ridge omits the other team's venue and volatility.
                cols = [c for c in X if self.family != "ridge" or
                        c not in (other+"_venue", other+"_volatility")]
                reg = DummyRegressor() if truth.iloc[:, j].nunique() == 1 else estimator(self.family)
                self.models.append((cols, reg.fit(X[cols], truth.iloc[:, j])))
        return self

    def predict(self, X):
        if self.family == "multi-ridge":
            pred = self.joint.predict(X)
        else:
            pred = np.column_stack([m.predict(X[c]) for c, m in self.models])
        return pd.DataFrame(pred, index=X.index, columns=PAIR)


def summarize(y, pred):
    actual = y.join(scores(y))
    result = {k: lab.metrics("margin", actual[k], pred[k]) for k in POINTS}
    if WIN in pred and pred[WIN].notna().all():
        result[WIN] = lab.metrics(WIN, y.home_win, pred[WIN])
        result[WIN]["ece"] = sel.reliability(y.home_win, pred[WIN])["ece"]
    return result


def derived(p):
    return p.assign(margin=p.home_score-p.away_score, total=p.home_score+p.away_score)


def prior_probability(pair, errors):
    delta = errors.home_score-errors.away_score
    return ndtr((pair.home_score-pair.away_score+delta.mean())/max(delta.std(ddof=0), .01))


def direct(family, X, y):
    truth = scores(y)
    frames = []
    with threadpool_limits(limits=1):
        for season, train, valid in lab.splits(y, window=5):
            model = Direct(family).fit(X.loc[train], truth.loc[train])
            pred = derived(model.predict(X.loc[valid]))
            pred[WIN] = np.nan
            if frames:
                old = pd.concat(frames)[PAIR]
                pred[WIN] = prior_probability(pred, truth.loc[old.index]-old)
            frames.append(pred)
        idx = y.index[y.season.isin(lab.SEASONS[-5:])]
        final = Direct(family).fit(X.loc[idx], truth.loc[idx])
        final.errors = truth.loc[pd.concat(frames).index]-pd.concat(frames)[PAIR]
    return final, pd.concat(frames, verify_integrity=True)


def artifact(root, key):
    if not re.fullmatch("[a-f0-9]{32}", key):
        raise ValueError("Invalid run ID")
    folder = root/"artifacts/runs"/key
    row = lab.read(folder/"run.json")
    if (row["run_id"] != key or row["versions"] != lab.versions()
            or row["predictions_sha256"] != lab.digest(folder/"validation.parquet")
            or row["model_sha256"] != lab.digest(folder/"model.joblib")
            or lab.read(root/lab.REGISTRY)["models"][key]["model_sha256"] != row["model_sha256"]):
        raise ValueError("Artifact changed")
    return row, pd.read_parquet(folder/"validation.parquet")


def register(root, name, data, inputs, build, parents=None):
    _, y, _, context, _ = data
    slug = "scores-"+name.lower()+"-v1"
    lineage = dict(context=context, parents=parents or {})
    for entry in lab.read(root/lab.MASTER)["runs"]:
        if entry["name"] != slug:
            continue
        key = entry["run_id"]
        row, p = artifact(root, key)
        if row["lineage"] == lineage:
            if row["pooled"] != entry["pooled"] or row["features"] != list(inputs):
                raise ValueError("Stale experiment")
            return key, p
    model, p = build()
    target = y.loc[p.index]
    folds = {s: dict(validation=len(g), metrics=summarize(target.loc[g.index], g))
             for s, g in p.groupby(target.season)}
    matched = p.dropna(subset=[WIN])
    pooled = summarize(y.loc[matched.index], matched)
    summary = dict(target="team_scores", dataset=context["dataset"], features=list(inputs),
                   feature_version=VERSION, training_seasons=list(e.SEASONS if parents else lab.SEASONS[-5:]),
                   window=None if parents else 5, lineage=lineage, pooled=pooled, folds=folds)
    key = lab.register(slug, model, p, summary, root=root, ensemble=bool(parents))
    sample = inputs.iloc[:2]
    np.testing.assert_allclose(lab.infer(key, sample, root), model.predict(sample))
    return key, p


def save(root, n, data, **details):
    if lab.digest(root/OUT/"28_selection.json") != data[3]["selection"]:
        raise ValueError("Selection changed")
    lab.write(root/OUT/FILES[n], dict(context=data[3], **details))


def train(root, data, X):
    runs, report = {}, {}
    for family in FAMILIES:
        print("Scoring", family, flush=True)
        key, pred = register(root, family, data, X, lambda: direct(family, X, data[1]))
        runs[family] = key
        report[family] = summarize(data[1].loc[pred.index], pred)
    save(root, 29, data, runs=runs, results=report)
    return report

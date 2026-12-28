"""Development-only comparison of chronological second-level forecasts."""
from dataclasses import dataclass
import json
import re

import numpy as np
import pandas as pd
from scipy.optimize import minimize
from scipy.special import expit
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from nba_prediction_lab.research import cold_start as cold
from nba_prediction_lab.research import experiments as lab
from nba_prediction_lab.research import training_windows as windows

OUT = lab.MASTER.parent
SEASONS = ("2021-22", "2022-23", "2023-24", "2024-25")
VERSION = "delivery-b-v1"
WIN = "home_win"
# First two are the general control and its early-season challenger.
POOL = {
    WIN: ["Tuned Linear", "HistGradientBoosting", "Linear", "LightGBM",
          "Tuned LightGBM", "CatBoost", "XGBoost"],
    "margin": ["Linear", "LightGBM", "XGBoost"],
    "total": ["Tuned Linear", "Random Forest", "Linear", "Tuned Random Forest", "CatBoost"],
}
STATIC = ("mean", "weighted", "simplex", "stack", "cross", "xgb")
GATES = ("hard", "fade", "disagreement", "context", "learned")
CONTEXT = ["history", "b2b", "elo_probability"]


def cols(target):
    return [target + "__" + name for name in POOL[target]]


def sources(root, fingerprint):
    base = lab.read(root / OUT / "20_model_comparison.json")
    tuned = lab.read(root / OUT / "22_tuning_review.json")
    if (base["dataset"] != fingerprint or tuned["dataset"] != fingerprint
            or not base["validation_only"] or not tuned["development_only"]
            or tuned["validation"] != list(SEASONS)):
        raise ValueError("Rerun 20–22 on the matching development dataset")
    ids = {}
    for t in POOL:
        for name, col in zip(POOL[t], cols(t)):
            if name.startswith("Tuned "):
                role = "early" if name == "Tuned Random Forest" else "overall"
                matches = [r for r in tuned["candidates"] if r["target"] == t
                           and r["family"] == name[6:] and r["role"] == role]
            else:
                matches = [r for r in base["results"][t]["leaderboard"] if r["model"] == name]
            if len(matches) != 1 or not re.fullmatch("[a-f0-9]{32}", matches[0]["run_id"]):
                raise ValueError("Missing or ambiguous source " + col)
            ids[col] = matches[0]["run_id"]
    if len(set(ids.values())) != len(ids):
        raise ValueError("Duplicate source runs")
    return ids


def aligned(frame, y, target):
    if not frame.index.is_unique or not frame.index.sort_values().equals(y.index.sort_values()):
        raise ValueError("OOF game IDs differ")
    frame = frame.loc[y.index]
    if not frame.season.eq(y.season).all() or not np.array_equal(frame.actual, y[target]):
        raise ValueError("OOF labels or seasons differ")
    lab.metrics(target, y[target], frame.prediction)
    return frame.prediction.astype(float)


def prepare(root):
    x, y, fp, extra, state = cold.prepare(root)
    index = y.index[y.season.isin(SEASONS)]
    y = y.loc[index]
    if set(y.season) != set(SEASONS):
        raise ValueError("Incomplete development folds")
    ids = sources(root, fp)
    master = {r["run_id"]: r for r in lab.read(root / lab.MASTER)["runs"]}
    registry = lab.read(root / lab.REGISTRY)["models"]
    X = pd.DataFrame(index=index)
    for col, key in ids.items():
        target, name = col.split("__")
        folder = root / "artifacts/runs" / key
        row = lab.read(folder / "run.json")
        stage = "tuned" if name.startswith("Tuned ") or name == "Linear" else "base"
        if (row["dataset"] != fp or row["target"] != target or row["stage"] != stage
                or row["versions"] != lab.versions() or set(row["folds"]) != set(SEASONS)
                or registry[key]["model_sha256"] != row["model_sha256"]
                or master[key]["pooled"] != row["pooled"]):
            raise ValueError("Stale source " + col)
        frame = pd.read_parquet(folder / "validation.parquet")
        windows.verify(root, key, frame)
        if lab.metrics(target, frame.actual, frame.prediction) != row["pooled"]:
            raise ValueError("Changed metrics for " + col)
        X[col] = aligned(frame, y, target)
    X["history"] = x.loc[index, ["home_history_games", "away_history_games"]].min(axis=1, skipna=False)
    X["b2b"] = x.loc[index, ["home_back_to_back", "away_back_to_back"]].eq(1).any(axis=1).astype(int)
    cfg = state.ratings.config
    X["elo_probability"] = expit(np.log(10) * (extra.loc[index, "elo_gap"] + cfg.home) / cfg.scale)
    if not np.isfinite(X.to_numpy()).all() or X.history.lt(0).any():
        raise ValueError("Incomplete pregame inputs")
    return X, y, dict(dataset=fp, protocol=VERSION, components=ids, development_only=True)


def features(X):
    out = X.copy()
    for t in POOL:
        values = X[cols(t)]
        out[t + "_consensus"] = values.mean(axis=1)
        out[t + "_spread"] = values.std(axis=1, ddof=0)
    return out


def segments(X):
    yield "early", X.history < 10
    yield "established", X.history >= 10
    yield "0-4", X.history < 5
    yield "5-9", X.history.between(5, 9)
    yield "10-19", X.history.between(10, 19)
    yield "20+", X.history >= 20
    yield "back_to_back", X.b2b == 1
    yield "rested", X.b2b == 0
    yield "strong_favorite", (X.elo_probability - .5).abs() >= .2
    yield "balanced", (X.elo_probability - .5).abs() < .2


def diagnose(X, y):
    report = {}
    for t in POOL:
        p = X[cols(t)]
        residual = p.sub(y[t], axis=0)
        rows = []
        for group, mask in segments(X):
            if mask.any():
                for col in p:
                    rows.append(dict(group=group, model=col, games=int(mask.sum()),
                                     **lab.metrics(t, y.loc[mask, t], p.loc[mask, col])))
        report[t] = dict(predictions=p.corr().round(5).to_dict(),
                         residuals=residual.corr().round(5).to_dict(), slices=rows,
                         disagreement=float(p.std(axis=1, ddof=0).mean()),
                         cross_target=features(X).assign(outcome=y[t]).corr()["outcome"].drop("outcome").to_dict())
    return json.loads(pd.Series(report).to_json(double_precision=12))


def loss(t, y, p):
    if t != WIN:
        return np.abs(y - p)
    q = np.clip(p, 1e-12, 1 - 1e-12)
    return -y * np.log(q) - (1 - y) * np.log1p(-q)


def gate_inputs(X, t):
    a, b = cols(t)[:2]
    return pd.DataFrame(dict(early=(X.history < 10).astype(float),
                             maturity=X.history.clip(upper=20), b2b=X.b2b,
                             disagreement=(X[a] - X[b]).abs(),
                             favorite=(X.elo_probability - .5).abs()))


@dataclass
class Ensemble:
    target: str
    method: str
    classes_ = (0, 1)

    def matrix(self, X):
        return X[cols(self.target)] if self.method == "stack" else features(X)

    def fit(self, X, y):
        t, m = self.target, self.method
        P = X[cols(t)].to_numpy()
        z = np.asarray(y, float)
        if m in ("mean", "weighted", "simplex"):
            w = np.ones(P.shape[1]) / P.shape[1]
            if m == "weighted":
                w *= .5
                w[0] += .5
            if m == "simplex":
                res = minimize(lambda v: loss(t, z, P @ v).mean(), w, method="SLSQP",
                               bounds=[(0, 1)] * len(w), options={"maxiter": 500},
                               constraints={"type": "eq", "fun": lambda v: v.sum() - 1})
                if not res.success:
                    raise ValueError(res.message)
                w = np.maximum(res.x, 0)
            self.weights = w / w.sum()
        elif m in ("stack", "cross", "xgb"):
            if m == "xgb":
                from boost_suite import backend
                lib = backend("XGBoost")
                cls = lib.XGBClassifier if t == WIN else lib.XGBRegressor
                self.model = cls(n_estimators=80, max_depth=2, learning_rate=.05,
                                 min_child_weight=15, reg_lambda=5, n_jobs=1,
                                 random_state=42, tree_method="hist", base_score=.5 if t == WIN else z.mean())
            else:
                reg = LogisticRegression(C=.05, max_iter=1500) if t == WIN else Ridge(alpha=100)
                self.model = make_pipeline(StandardScaler(), reg)
            self.model.fit(self.matrix(X), z)
        elif m == "disagreement":
            self.threshold = float(np.quantile(abs(P[:, 0] - P[:, 1]), .75))
        elif m == "learned":
            # Directly optimize the mixed forecast with a penalty on gate coefficients.
            G = gate_inputs(X, t)
            self.scaler = StandardScaler().fit(G)
            A = np.column_stack([np.ones(len(G)), self.scaler.transform(G)])
            def objective(beta):
                p = P[:, 0] + expit(A @ beta) * (P[:, 1] - P[:, 0])
                return loss(t, z, p).mean() / max(loss(t, z, P[:, 0]).mean(), 1e-8) + .002 * (beta @ beta)
            fit = minimize(objective, np.zeros(A.shape[1]), method="Powell")
            if not fit.success:
                raise ValueError(fit.message)
            self.beta = fit.x
        elif m not in ("hard", "fade", "context"):
            raise ValueError("Unknown ensemble")
        return self

    def share(self, X):
        g = gate_inputs(X, self.target)
        if self.method == "hard":
            return g.early
        if self.method == "fade":
            return 1 - g.maturity / 20
        if self.method == "disagreement":
            return .5 * (g.disagreement > self.threshold)
        if self.method == "context":
            return (1 - g.maturity / 20) * (.5 + .5 * g.b2b)
        return expit(self.beta[0] + self.scaler.transform(g) @ self.beta[1:])

    def predict(self, X):
        p = X[cols(self.target)].to_numpy()
        if self.method in GATES:
            w = np.asarray(self.share(X))
            result = (1-w) * p[:, 0] + w * p[:, 1]
        elif hasattr(self, "weights"):
            result = p @ self.weights
        else:
            result = lab.predict(self.model, self.target, self.matrix(X))
        return np.clip(result, 0, 1) if self.target == WIN else result

    def predict_proba(self, X):
        p = self.predict(X)
        return np.column_stack([1-p, p])


def splits(y):
    if set(y.season) != set(SEASONS) or not y.index.is_unique or y.game_date.isna().any():
        raise ValueError("Expected four development seasons only")
    for season in SEASONS[1:]:
        train, valid = y.index[y.season < season], y.index[y.season == season]
        if y.loc[train, "game_date"].max() >= y.loc[valid, "game_date"].min():
            raise ValueError("Overlapping second-level seasons")
        yield season, train, valid


def walk(X, y, t, method):
    if not X.index.equals(y.index) or list(X) != sum(map(cols, POOL), []) + CONTEXT:
        raise ValueError("Invalid meta inputs")
    predictions = []
    for s, train, valid in splits(y):
        fitted = Ensemble(t, method).fit(X.loc[train], y.loc[train, t])
        predictions.append(pd.Series(fitted.predict(X.loc[valid]), index=valid))
    return pd.concat(predictions, verify_integrity=True)


def summarize(X, y, t, p):
    metric = windows.PRIMARY[t]
    expected = y.index[y.season != SEASONS[0]]
    if not p.index.sort_values().equals(expected.sort_values()):
        raise ValueError("Incomplete matched comparison")
    a = y.loc[p.index, t]
    control = X.loc[p.index, cols(t)[0]]
    def block(idx):
        scores = lab.metrics(t, a.loc[idx], p.loc[idx])
        gain = lab.metrics(t, a.loc[idx], control.loc[idx])[metric] - scores[metric]
        return dict(games=len(idx), gain=gain, **scores)
    seasons = {s: block(valid) for s, _, valid in splits(y)}
    slices = {name: block(mask.index[mask]) for name, mask in segments(X.loc[p.index]) if mask.any()}
    return dict(overall=block(p.index), seasons=seasons, slices=slices,
                wins=sum(v["gain"] > 0 for v in seasons.values()))


def persist(root, X, y, context, t, method, p, scores):
    name = f"ensemble-{t}-{method}-v1"
    frame = pd.DataFrame(dict(season=y.loc[p.index, "season"], actual=y.loc[p.index, t], prediction=p))
    lineage = dict(**context, environment=lab.versions(), method=method, target=t,
                   xgboost="3.1.3" if method == "xgb" else None)
    parent = context["components"][cols(t)[0]]
    for entry in lab.read(root / lab.MASTER)["runs"]:
        if entry["name"] != name:
            continue
        key = entry["run_id"]
        row = lab.read(root / "artifacts/runs" / key / "run.json")
        if row.get("lineage") == lineage:
            windows.verify(root, key, frame)
            return key
    folds = {s: dict(train=len(train), validation=len(valid),
                     metrics=lab.metrics(t, y.loc[valid, t], p.loc[valid]))
             for s, train, valid in splits(y)}
    model = Ensemble(t, method).fit(X, y[t])
    summary = dict(target=t, window=None, dataset=context["dataset"], lineage=lineage,
                   feature_version=VERSION, features=list(X), training_seasons=list(SEASONS),
                   pooled=lab.metrics(t, frame.actual, p), folds=folds, comparison=scores)
    key = lab.register(name, model, frame, summary, parent=parent, root=root, ensemble=True)
    windows.verify(root, key, frame)
    sample = X.iloc[:12]
    np.testing.assert_allclose(lab.infer(key, sample, root), model.predict(sample))
    return key


def evaluate(root, data, methods):
    X, y, context = data
    results = []
    for t in POOL:
        for method in methods:
            p = walk(X, y, t, method)
            scores = summarize(X, y, t, p)
            key = persist(root, X, y, context, t, method, p, scores)
            results.append(dict(target=t, model=method, run_id=key, **scores))
            print(t, method, round(scores["overall"][windows.PRIMARY[t]], 6))
    return results


def controls(data):
    X, y, context = data
    return [dict(target=t, model=c.split("__")[1], run_id=context["components"][c],
                 **summarize(X, y, t, X.loc[y.season != SEASONS[0], c]))
            for t in POOL for c in cols(t)]


def table(rows, t):
    return pd.DataFrame([dict(model=r["model"], wins=r["wins"], **r["overall"],
                              **{s: r["slices"][s][windows.PRIMARY[t]] for s in ("early", "established")})
                         for r in rows if r["target"] == t]).sort_values(windows.PRIMARY[t])


def save(root, data, number, rows):
    context = data[2]
    if number == 25:
        previous = lab.read(root / OUT / "24_static.json")
        if previous["context"] != context:
            raise ValueError("Rerun 24 on matching component runs")
        static = previous["results"]
        if [(r["target"], r["model"]) for r in static] != [(t, m) for t in POOL for m in STATIC]:
            raise ValueError("Incomplete static experiments")
        for r in static:
            folder = root / "artifacts/runs" / r["run_id"]
            row = lab.read(folder / "run.json")
            frame = pd.read_parquet(folder / "validation.parquet")
            windows.verify(root, r["run_id"], frame)
            if (row["lineage"]["components"] != context["components"]
                    or row["target"] != r["target"] or row["lineage"]["method"] != r["model"]
                    or summarize(*data[:2], r["target"], frame.prediction) != row["comparison"]
                    or any(r[k] != v for k, v in row["comparison"].items())):
                raise ValueError("Static comparison changed")
        rows = controls(data) + static + rows
    name = "24_static.json" if number == 24 else "25_ensemble_review.json"
    lab.write(root / OUT / name, dict(context=context, warmup=SEASONS[0],
              validation=list(SEASONS[1:]), results=rows))
    return rows

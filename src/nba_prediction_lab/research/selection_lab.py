"""Chronological calibration and development-only selection, Delivery C."""
from dataclasses import dataclass
from pathlib import Path
import re

import numpy as np
import pandas as pd
from scipy.optimize import minimize_scalar
from scipy.special import logit, expit
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression

import ensemble_lab as e
import experiments as lab

WIN = e.WIN
BASE = {WIN: "logistic", "margin": "ridge", "total": "tuned-ridge"}
# Components are indexed in Delivery B's frozen pools.
RECIPES = {WIN: {"logistic": (0,), "fade": (0, 1), "disagreement": (0, 1)},
           "margin": {"ridge": (0,), "fade": (0, 1), "hard": (0, 1)},
           "total": {"tuned-ridge": (0,), "ridge": (2,), "hard": (0, 1),
                     "fade": (0, 1), "tuned-rf-tuned-ridge": (0, 3),
                     "tuned-rf-ridge": (2, 3)}}
CAL = ("raw", "platt", "temperature", "isotonic")
RULE = {"version": "selection-v1", "controls": BASE, "blocks_days": 7,
        "replicates": 2000, "seed": 2601, "confidence": .95,
        "promotion": "positive lower paired gain bound and majority of seasons improved",
        "ranking": "lowest primary loss, then fewer inputs, then slug",
        "metrics": e.windows.PRIMARY, "win_validation": list(e.SEASONS[2:]),
        "points_validation": list(e.SEASONS[1:])}
FILES = {26: "26_calibration.json", 27: "27_robustness.json", 28: "28_selection.json"}


def transform_fit(method, p, y):
    z = logit(np.clip(np.asarray(p), 1e-7, 1-1e-7))
    if method == "raw":
        return None
    if method == "platt":
        return LogisticRegression(C=1., max_iter=1000).fit(z[:, None], y)
    if method == "isotonic":
        return IsotonicRegression(out_of_bounds="clip").fit(p, y)
    if method != "temperature":
        raise ValueError(method)
    result = minimize_scalar(lambda t: np.mean(np.logaddexp(0, z/t)-y*z/t),
                             method="bounded", bounds=(.2, 5.))
    if not result.success:
        raise ValueError("Temperature fit failed")
    return float(result.x)


@dataclass
class Forecast:
    recipe: str
    method: str = "raw"
    classes_ = (0, 1)

    def base(self, X):
        a = X.iloc[:, 0].to_numpy(float)
        if X.shape[1] == 1:
            return a
        b = X.iloc[:, 1].to_numpy(float)
        if self.recipe == "disagreement":
            weight = .5 * (abs(a-b) > self.threshold)
        else:
            n = X.history.to_numpy()
            weight = 1-n.clip(0, 20)/20 if self.recipe == "fade" else (n < 10).astype(float)
        return a*(1-weight)+b*weight

    def fit(self, X, p, y):
        if self.recipe == "disagreement":
            self.threshold = float(np.quantile(abs(X.iloc[:, 0]-X.iloc[:, 1]), .75))
        self.scale = transform_fit(self.method, np.asarray(p), np.asarray(y, float))
        return self

    def predict(self, X):
        if not np.isfinite(X.to_numpy(float)).all():
            raise ValueError("Nonfinite pregame values")
        p = self.base(X)
        if self.method == "raw":
            return p
        z = logit(np.clip(p, 1e-7, 1-1e-7))
        if self.method == "temperature":
            return expit(z/self.scale)
        if self.method == "platt":
            return self.scale.predict_proba(z[:, None])[:, 1]
        return self.scale.predict(p).clip(1e-5, 1-1e-5)

    def predict_proba(self, X):
        p = self.predict(X)
        return np.column_stack([1-p, p])


def reliability(y, p):
    y, p = np.asarray(y), np.asarray(p)
    rows = []
    for i in range(10):
        mask = np.minimum((10*p).astype(int), 9) == i
        if mask.any():
            rows.append(dict(low=i/10, n=int(mask.sum()), probability=float(p[mask].mean()),
                             observed=float(y[mask].mean()),
                             accuracy=float(((p[mask] >= .5) == y[mask]).mean())))
    return dict(bins=rows, ece=sum(b["n"]*abs(b["observed"]-b["probability"]) for b in rows)/len(y))


def bound(y, delta):
    """Stratify by season and resample whole calendar weeks with replacement."""
    rng = np.random.default_rng(RULE["seed"])
    samples = np.zeros(RULE["replicates"])
    counts = samples.copy()
    for _, g in y.groupby("season"):
        block = pd.to_datetime(g.game_date).dt.to_period("W")
        table = delta.loc[g.index].groupby(block).agg(["sum", "size"]).to_numpy()
        draws = rng.integers(len(table), size=(len(samples), len(table)))
        totals = table[draws].sum(axis=1)
        samples += totals[:, 0]
        counts += totals[:, 1]
    return np.quantile(samples/counts, [.025, .975]).tolist()


def radius(errors):
    return {str(level): float(np.sort(np.abs(errors))[min(len(errors), int(np.ceil(
            (len(errors)+1)*level/100)))-1]) for level in (80, 95)}


def evaluate(X, y, t, name, method):
    inputs = [e.cols(t)[i] for i in RECIPES[t][name]]
    if len(inputs) == 2 and name != "disagreement":
        inputs.append("history")
    A = X[inputs]
    raw = pd.Series(index=y.index, dtype=float)
    parts, intervals, folds = [], {}, {}
    for season, train, valid in e.splits(y):
        gate = Forecast(name).fit(A.loc[train], [], [])
        raw.loc[valid] = gate.base(A.loc[valid])
        if t == WIN and season == e.SEASONS[1]:
            continue
        past = train[raw.loc[train].notna()]
        truth = y.loc[valid, t]
        if t == WIN:
            model = Forecast(name, method).fit(A.loc[train], raw.loc[past], y.loc[past, t])
            p = model.predict(A.loc[valid])
        else:
            p = raw.loc[valid].to_numpy()
            widths = radius(y.loc[train, t]-gate.base(A.loc[train]))
            intervals[season] = {k: dict(radius=v, coverage=float((abs(truth-p) <= v).mean()))
                                 for k, v in widths.items()}
        parts.append(pd.Series(p, index=valid))
        folds[season] = dict(train=len(past) if t == WIN else len(train), validation=len(valid),
                             metrics=lab.metrics(t, truth, p))
    pred = pd.concat(parts, verify_integrity=True)
    past = raw.dropna()
    final = Forecast(name, method).fit(A, past, y.loc[past.index, t])
    if t != WIN:
        final.radii = radius(y[t]-final.base(A))
    return final, A, pred, folds, intervals


def register(root, info, t, slug, model, A, frame, folds):
    ids = {c: info["components"][c] for c in A if c != "history"}
    lineage = dict(protocol=info["protocol"], components=ids, environment=lab.versions())
    name = f"select-{t}-{slug}-v1"
    pooled = lab.metrics(t, frame.actual, frame.prediction)
    for entry in lab.read(root/lab.MASTER)["runs"]:
        if entry["name"] == name:
            key = entry["run_id"]
            record = lab.read(root/"artifacts/runs"/key/"run.json")
            if record.get("lineage") == lineage:
                if entry["pooled"] != pooled or record["folds"] != folds:
                    raise ValueError("Selection scores changed")
                break
    else:
        summary = dict(target=t, dataset=info["dataset"], window=None, lineage=lineage,
                       features=list(A), feature_version=RULE["version"], folds=folds,
                       training_seasons=list(e.SEASONS), pooled=pooled)
        key = lab.register(name, model, frame, summary, parent=next(iter(ids.values())),
                           ensemble=True, root=root)
    e.windows.verify(root, key, frame)
    np.testing.assert_allclose(lab.infer(key, A, root), model.predict(A), atol=1e-12)
    return key


def inputs(root):
    X, y, context = e.prepare(root)
    path = root/e.OUT/"25_ensemble_review.json"
    prior = lab.read(path)
    if prior["context"] != context or prior["validation"] != list(e.SEASONS[1:]):
        raise ValueError("Run Delivery B with matching inputs")
    info = dict(context, protocol=lab.digest(Path(__file__)), review=lab.digest(path),
                environment=lab.versions())
    return X, y, info, prior["results"]


def analyze(root, data, targets):
    X, y, info, prior = data
    rows = []
    for t in targets:
        for recipe in RECIPES[t]:
            for method in CAL if t == WIN else ("raw",):
                slug = recipe if method == "raw" else recipe+"-"+method
                model, A, p, folds, intervals = evaluate(X, y, t, recipe, method)
                games = y.loc[p.index]
                actual = games[t]
                scores = lab.metrics(t, actual, p)
                if method == "raw" and recipe in ("fade", "hard", "disagreement"):
                    source, = [r for r in prior if r["target"] == t and r["model"] == recipe]
                    for s, f in folds.items():
                        for k, v in f["metrics"].items():
                            np.testing.assert_allclose(v, source["seasons"][s][k], atol=1e-10)
                frame = pd.DataFrame(dict(season=games.season, actual=actual, prediction=p))
                key = register(root, info, t, slug, model, A, frame, folds)
                loss = e.loss(t, actual, p)
                if slug == BASE[t]:
                    reference = loss
                delta = reference-loss
                early = X.loc[p.index, "history"] < 10
                row = dict(target=t, model=slug, run_id=key, games=len(p), scores=scores,
                           gain=float(delta.mean()), ci=bound(games, delta),
                           seasons=delta.groupby(games.season).mean().to_dict(),
                           fold_scores=folds, early_games=int(early.sum()),
                           early=lab.metrics(t, actual[early], p[early]),
                           established=lab.metrics(t, actual[~early], p[~early]),
                           components=len(A.columns.drop("history", errors="ignore")),
                           inputs=list(A), calibration=method)
                if t == WIN:
                    row.update(reliability(actual, p))
                else:
                    row.update(intervals=intervals, final_radii=model.radii)
                rows.append(row)
    return rows


def rank(rows):
    def order(r):
        return r["scores"][e.windows.PRIMARY[r["target"]]], r["components"], r["model"]
    return sorted(rows, key=order)


def decide(rows, t):
    pool = rank([r for r in rows if r["target"] == t])
    control, = [r for r in pool if r["model"] == BASE[t]]
    passed = [r for r in pool if r["ci"][0] > 0 and
              sum(g > 0 for g in r["seasons"].values()) > len(r["seasons"])/2]
    chosen = passed[0] if passed else control
    return dict(champion=chosen["model"], challenger=next(r["model"] for r in pool if r != chosen),
                best_score=pool[0]["model"], control=control["model"], promoted=bool(passed))


def table(rows, t):
    key = e.windows.PRIMARY[t]
    return pd.DataFrame([dict(model=r["model"], **r["scores"], gain=r["gain"],
                             low=r["ci"][0], high=r["ci"][1], early=r["early"][key],
                             established=r["established"][key], ece=r.get("ece"),
                             **r["seasons"]) for r in rank([r for r in rows if r["target"] == t])
                         ]).dropna(axis=1, how="all")


def save(root, n, info, rows):
    path = root/e.OUT/FILES[n]
    obj = dict(context=info, rules=RULE, results=rows)
    lab.write(path, obj)
    return path


def freeze(root, data):
    X, y, info, _ = data
    rows, sources = [], {}
    for n in (26, 27):
        path = root/e.OUT/FILES[n]
        doc = lab.read(path)
        if doc["context"] != info or doc["rules"] != RULE:
            raise ValueError("Stale finalist reports")
        sources[path.name] = lab.digest(path)
        rows.extend(doc["results"])
    expected = {(t, name if m == "raw" else name+"-"+m) for t in RECIPES
                for name in RECIPES[t] for m in (CAL if t == WIN else ("raw",))}
    if len(rows) != len(expected) or {(r["target"], r["model"]) for r in rows} != expected:
        raise ValueError("Incomplete finalists")
    # Independently reproduce the reports from source predictions before freezing.
    if analyze(root, data, list(RECIPES)) != rows:
        raise ValueError("Finalist report mismatch")
    hashes = {}
    registry = lab.read(root/lab.REGISTRY)["models"]
    for key in list(info["components"].values()) + [r["run_id"] for r in rows]:
        if not re.fullmatch("[0-9a-f]{32}", key):
            raise ValueError("Invalid run ID")
        folder = root/"artifacts/runs"/key
        row = lab.read(folder/"run.json")
        if (row["dataset"] != info["dataset"] or row["run_id"] != key
                or row["model_sha256"] != registry[key]["model_sha256"]
                or row["versions"] != lab.versions() or row["features"] != registry[key]["features"]
                or lab.digest(folder/"model.joblib") != row["model_sha256"]
                or lab.digest(folder/"validation.parquet") != row["predictions_sha256"]):
            raise ValueError("Artifact or registry mismatch")
        hashes[key] = dict(model=row["model_sha256"], validation=row["predictions_sha256"],
                           metadata=lab.digest(folder/"run.json"))
    decisions = {t: decide(rows, t) for t in RECIPES}
    for t, decision in decisions.items():
        for role in ("champion", "challenger"):
            decision[role+"_id"] = next(r["run_id"] for r in rows if r["target"] == t
                                         and r["model"] == decision[role])
    manifest = dict(context=info, rules=RULE, reports=sources, artifacts=hashes, decisions=decisions,
                    results=rows, status="development_selection_only", holdout_opened=False)
    path = root/e.OUT/FILES[28]
    if path.exists() and lab.read(path) != manifest:
        raise ValueError("Existing selection differs. Preserve it and review before a new selection.")
    if not path.exists():
        lab.write(path, manifest)
    return manifest

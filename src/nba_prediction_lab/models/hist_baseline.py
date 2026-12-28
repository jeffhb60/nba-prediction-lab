"""Notebook 16. Fixed histogram boosting with chronological validation."""
from time import perf_counter

import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor
from sklearn.pipeline import Pipeline
from threadpoolctl import threadpool_limits

from nba_prediction_lab.research import cold_start as cold
from nba_prediction_lab.research import experiments as lab
from nba_prediction_lab.models import extra_trees_baseline as et
from nba_prediction_lab.models import forest_baseline as rf
from nba_prediction_lab.models import logistic_baseline as logistic
from nba_prediction_lab.research import training_windows as windows

NAME = "HistGradientBoosting"


def pipeline(target):
    if target not in cold.PLAN:
        raise ValueError("Unsupported target")
    estimator = HistGradientBoostingClassifier if target == "home_win" else HistGradientBoostingRegressor
    return Pipeline([("boost", estimator(
        max_iter=100, learning_rate=.05, max_leaf_nodes=15, min_samples_leaf=30,
        l2_regularization=1., early_stopping=False, random_state=42))])


def controls(root, data, target):
    linear, forest = et.controls(root, data, target)
    extra = rf.reference(root, data, target, extra_trees=True)
    row = lab.read(root / "artifacts/runs" / extra[0] / "run.json")
    if (row["reference_id"], row["forest_id"]) != (linear[0], forest[0]):
        raise ValueError("Notebook 15 used different controls")
    return {"Linear": linear, "Random Forest": forest, "Extra Trees": extra}


def frames(refs, oof):
    result = {name: pair[1] for name, pair in refs.items()}
    for frame in result.values():
        pd.testing.assert_frame_equal(frame[["season", "actual"]], oof[["season", "actual"]])
    return {**result, NAME: oof}


def run(root, data, target, estimator, refs):
    with threadpool_limits(limits=1):
        start = perf_counter()
        model, oof, summary = cold.fit(data, target, "prior", estimator)
        elapsed = perf_counter() - start
        frames(refs, oof)
        summary.update(family="hist-gradient", reference_id=refs["Linear"][0],
                       forest_id=refs["Random Forest"][0], extra_id=refs["Extra Trees"][0])
        key = rf.persist(root, model, oof, summary)
        x, _, _, extra, _ = data
        sample = cold.design(x.tail(256), extra.tail(256), target, "prior")
        lab.predict(model.pipeline, target, sample)
        times = []
        for _ in range(5):
            start = perf_counter()
            lab.predict(model.pipeline, target, sample)
            times.append(1000*(perf_counter()-start))
    return model, oof, dict(run_id=key, fit_and_validate_s=elapsed, batch_rows=len(sample),
                            warm_batch_ms=float(np.median(times)))


def compare(x, target, refs, oof):
    metric = windows.PRIMARY[target]
    history = logistic.history_band(x, oof.index)
    pooled, seasons, bands, early = [], [], [], []
    for name, frame in frames(refs, oof).items():
        pooled.append(dict(model=name, games=len(frame), **lab.metrics(target, frame.actual, frame.prediction)))
        for season, block in frame.groupby("season"):
            score = lab.metrics(target, block.actual, block.prediction)[metric]
            seasons.append(dict(model=name, season=season, score=score))
        for band, block in frame.groupby(history, observed=True):
            bands.append(dict(model=name, history=band, games=len(block),
                              **lab.metrics(target, block.actual, block.prediction)))
        if target == "total":
            subset = frame.loc[history.isin(["0–4", "5–9"])]
            for season, block in subset.groupby("season"):
                early.append(dict(model=name, season=season, games=len(block),
                                  mae=(block.prediction-block.actual).abs().mean()))
    table = pd.DataFrame(seasons).pivot(index="season", columns="model", values="score")
    table["gain vs linear"] = table.Linear - table[NAME]
    return pd.DataFrame(pooled).set_index("model"), table, pd.DataFrame(bands), pd.DataFrame(early)


def importance(data, target, estimator, oof, repeats=3):
    """Replay the last fold. Shuffle related columns together within its validation season."""
    x, y, _, extra, _ = data
    matrix = cold.design(x, extra, target, "prior")
    season, train, valid = list(lab.splits(y, cold.PLAN[target][0]))[-1]
    if set(y.season) != set(lab.SEASONS) or not y.loc[train, "season"].lt(season).all():
        raise ValueError("Development boundary violation")
    X = matrix.loc[valid]
    actual = y.loc[valid, target]
    metric = windows.PRIMARY[target]
    groups = {}
    for col in X:
        if col.startswith("early"):
            group = "history flags"
        elif "last" in col and col not in extra:
            group = col.split("last", 1)[1].split("_", 1)[-1]
        else:
            group = col.removeprefix("home_").removeprefix("away_").removeprefix("diff_")
        groups.setdefault(group, []).append(col)
    rng = np.random.default_rng(42)
    rows = []
    with threadpool_limits(limits=1):
        fitted = clone(estimator).fit(matrix.loc[train], y.loc[train, target])
        pred = lab.predict(fitted, target, X)
        np.testing.assert_allclose(pred, oof.loc[valid, "prediction"], atol=1e-10, rtol=0)
        base = lab.metrics(target, actual, pred)[metric]
        for group, cols in groups.items():
            changes = []
            for _ in range(repeats):
                shuffled = X.copy()
                order = rng.permutation(len(X))
                for col in cols:
                    shuffled[col] = X[col].array.take(order)
                p = lab.predict(fitted, target, shuffled)
                changes.append(lab.metrics(target, actual, p)[metric] - base)
            rows.append(dict(group=group, columns=len(cols), loss_increase=np.mean(changes),
                             shuffle_sd=np.std(changes)))
    return pd.DataFrame(rows).set_index("group").sort_values("loss_increase", ascending=False)

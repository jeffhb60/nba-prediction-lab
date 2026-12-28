"""Shared tree ensemble evaluation on matched development games."""
from time import perf_counter

import numpy as np
import pandas as pd
from sklearn.ensemble import (ExtraTreesClassifier, ExtraTreesRegressor,
                              RandomForestClassifier, RandomForestRegressor)
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline

from nba_prediction_lab.research import cold_start as cold
from nba_prediction_lab.research import experiments as lab
from nba_prediction_lab.models import logistic_baseline as logistic
from nba_prediction_lab.research import training_windows as windows


def pipeline(target):
    if target not in cold.PLAN:
        raise ValueError("Unsupported target")
    tree = RandomForestClassifier if target == "home_win" else RandomForestRegressor
    return Pipeline([
        ("impute", SimpleImputer(strategy="median", add_indicator=True, keep_empty_features=True)),
        ("forest", tree(n_estimators=100, max_depth=10, min_samples_leaf=20,
                        max_features="sqrt", random_state=42, n_jobs=1)),
    ])


def reference(root, data, target, *, forest=False, extra_trees=False):
    x, y, fingerprint, extra, _ = data
    prefix = "et" if extra_trees else "rf" if forest else "cold"
    name = f"{prefix}-{target.replace('_', '-')}-prior-v1"
    window = cold.PLAN[target][0]
    if not (root / lab.MASTER).is_file():
        raise ValueError("Missing master results. Run Notebook 13 first.")
    candidates = [r for r in lab.read(root / lab.MASTER)["runs"]
                  if r["name"] == name and r["target"] == target
                  and r["dataset"] == fingerprint and r["window"] == window]
    if not candidates:
        raise ValueError(f"Run Notebook {15 if extra_trees else 14 if forest else 13} first for {name}")
    key = max(candidates, key=lambda r: r["created"])["run_id"]
    folder = root / "artifacts/runs" / key
    row = lab.read(folder / "run.json")
    expected = dict(target=target, name=name, dataset=fingerprint, versions=lab.versions(),
                    window=window, protocol=cold.PROTOCOL, variant="prior",
                    model_columns=list(cold.design(x, extra, target, "prior")))
    if extra_trees:
        expected.update(family="extra-trees", stage="base")
    elif forest:
        expected.update(family="random-forest", stage="base")
    if any(row[k] != v for k, v in expected.items()):
        raise ValueError("Reference configuration mismatch")
    path = folder / "validation.parquet"
    if lab.digest(path) != row["predictions_sha256"]:
        raise ValueError("Reference predictions changed")
    ref = pd.read_parquet(path)
    windows.verify(root, key, ref)
    labels = pd.concat([y.loc[v, ["season", target]] for _, _, v in lab.splits(y, window)])
    pd.testing.assert_frame_equal(labels.rename(columns={target: "actual"}), ref[["season", "actual"]])
    if lab.metrics(target, ref.actual, ref.prediction) != row["pooled"]:
        raise ValueError("Reference scores changed")
    return key, ref


def persist(root, model, oof, summary):
    """A new model family is a base run. Record the comparison ID separately."""
    prefix = {"random-forest": "rf", "extra-trees": "et", "hist-gradient": "hgb"}[summary["family"]]
    name = f"{prefix}-{model.target.replace('_', '-')}-prior-v1"
    for path in (root / "artifacts/runs").glob("*/run.json"):
        row = lab.read(path)
        if (row["name"] == name and row["versions"] == lab.versions()
                and row["dataset"] == summary["dataset"]
                and row.get("reference_id") == summary["reference_id"]
                and row.get("forest_id") == summary.get("forest_id")
                and row.get("extra_id") == summary.get("extra_id")):
            if row["estimator"] != repr(model) or any(row[k] != v for k, v in summary.items()):
                raise ValueError("Forest changed. Version the experiment separately.")
            key = row["run_id"]
            break
    else:
        key = lab.register(name, model, oof, summary, root=root)
    windows.verify(root, key, oof)
    lab.rebuild(root)
    return key


def run(root, data, target, estimator, control, *, forest_control=None):
    baseline, ref = control
    classes = ((RandomForestClassifier, RandomForestRegressor) if forest_control is None
               else (ExtraTreesClassifier, ExtraTreesRegressor))
    expected = classes[0] if target == "home_win" else classes[1]
    if not isinstance(estimator.named_steps["forest"], expected):
        raise ValueError("Wrong estimator for comparison")
    start = perf_counter()
    model, oof, summary = cold.fit(data, target, "prior", estimator)
    seconds = perf_counter() - start
    pd.testing.assert_frame_equal(ref[["season", "actual"]], oof[["season", "actual"]])
    summary.update(reference_id=baseline, family="random-forest")
    if forest_control is not None:
        forest_id, forest_ref = forest_control
        pd.testing.assert_frame_equal(forest_ref[["season", "actual"]], oof[["season", "actual"]])
        summary.update(family="extra-trees", forest_id=forest_id)
    key = persist(root, model, oof, summary)
    # Benchmark a warm model on precomputed development inputs, never for scoring.
    x, _, _, extra, _ = data
    sample = cold.design(x.tail(256), extra.tail(256), target, "prior")
    lab.predict(model.pipeline, target, sample)
    timings = []
    for _ in range(5):
        start = perf_counter()
        lab.predict(model.pipeline, target, sample)
        timings.append((perf_counter()-start)*1000)
    info = dict(run_id=key, fit_and_validate_s=seconds, batch_rows=len(sample),
                warm_batch_ms=float(np.median(timings)))
    return model, oof, info


def comparison(x, target, ref, oof):
    pd.testing.assert_frame_equal(ref[["season", "actual"]], oof[["season", "actual"]])
    metric = windows.PRIMARY[target]
    pooled, seasons, bands = [], [], []
    for name, frame in (("Linear", ref), ("Forest", oof)):
        def score(g):
            return lab.metrics(target, g.actual, g.prediction)
        pooled.append(dict(model=name, games=len(frame), **score(frame)))
        for season, g in frame.groupby("season"):
            seasons.append(dict(model=name, season=season, loss=score(g)[metric]))
        for band, g in frame.groupby(logistic.history_band(x, frame.index), observed=True):
            bands.append(dict(model=name, history=band, games=len(g), **score(g)))
    table = pd.DataFrame(seasons).pivot(index="season", columns="model", values="loss")
    table["gain"] = table.Linear - table.Forest
    return pd.DataFrame(pooled).set_index("model"), table, pd.DataFrame(bands)


def reliability(frame):
    lab.metrics("home_win", frame.actual, frame.prediction)
    bins = pd.cut(frame.prediction, np.linspace(0, 1, 11), include_lowest=True)
    tab = frame.groupby(bins, observed=True).agg(
        games=("actual", "size"), forecast=("prediction", "mean"), observed=("actual", "mean"))
    tab["gap_pp"] = 100*(tab.forecast-tab.observed)
    return tab, np.average(tab.gap_pp.abs(), weights=tab.games)


def importance(model):
    pipe = model.pipeline
    return pd.Series(pipe.named_steps["forest"].feature_importances_,
                     index=pipe[:-1].get_feature_names_out()).sort_values(ascending=False)

"""Offline, season-based experiments. Only load trusted, locally produced artifacts."""
from datetime import datetime, timezone
import json
from pathlib import Path
import platform
import re
from tempfile import TemporaryDirectory
from uuid import uuid4

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.base import clone
from sklearn.metrics import log_loss, roc_auc_score

from hub_config import ROOT
from research_data import SEASONS
from research_dataset import LOCKED, folds
from research_features import VERSION
from research_integrity import dictionary, digest

TARGETS = ("home_win", "margin", "total")
WINDOWS = (None, 3, 5, 7, 10)
MASTER = Path("results/local/model_results.json")
REGISTRY = Path("artifacts/registry.json")


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path, obj):
    text = json.dumps(obj, indent=2, allow_nan=False)
    path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=path.parent) as tmp:
        stage = Path(tmp) / "new.json"
        stage.write_text(text + "\n", encoding="utf-8")
        stage.replace(path)


def development(root=ROOT):
    """Verify that the replay report belongs to this exact development export."""
    folder = root / "data/development-v1"
    manifest = folder / "manifest.json"
    meta = read(manifest)
    report = read(root / "data/integrity-report.json")
    fingerprint = digest(manifest)
    if (meta["feature_version"] != VERSION or report["feature_version"] != VERSION
            or meta["locked_season"] != LOCKED or set(meta["sources"]) != set(SEASONS)
            or report["status"] != "REPLAY_MATCH" or report["mismatches"]
            or report["dataset_manifest_sha256"] != fingerprint
            or set(report["seasons"]) != set(SEASONS)):
        raise ValueError("Development scope or integrity report mismatch")
    frames = []
    for name in ("predictors", "labels"):
        path = folder / (name + ".parquet")
        if digest(path) != meta[name + "_sha256"]:
            raise ValueError(f"Changed {name} export")
        frames.append(pd.read_parquet(path))
    x, y = frames
    if (list(x) != meta["columns"] or set(x) != set(dictionary()) or not x.columns.is_unique
            or not x.index.equals(y.index) or not x.index.is_unique or x.index.hasnans
            or len(x) != meta["rows"] or set(y.season) != set(SEASONS)
            or y.game_date.isna().any() or not y.home_win.isin([0, 1]).all()
            or not np.isfinite(y[list(TARGETS)].to_numpy(dtype=float)).all()):
        raise ValueError("Invalid development schema, alignment or labels")
    for season, info in report["seasons"].items():
        if (info["rows"] != int((y.season == season).sum()) or info["hub_mismatches"]
                or info["predictor_mismatches"] or info["unexpected_missing"]):
            raise ValueError(f"Inconsistent replay for {season}")
    splits = {s: dict(train=len(t), validation=len(v)) for s, t, v in folds(y)}
    if meta["folds"] != splits:
        raise ValueError("Fold manifest mismatch")
    return x.drop(columns="neutral_site"), y, fingerprint


def splits(y, window=None):
    if window not in WINDOWS:
        raise ValueError("Unsupported training window")
    for season, train, valid in folds(y):
        if window:
            start = SEASONS[SEASONS.index(season) - window]
            train = train[y.loc[train, "season"].ge(start).to_numpy()]
        yield season, train, valid


def metrics(target, actual, prediction):
    y, p = (np.asarray(a, dtype=float) for a in (actual, prediction))
    if (target not in TARGETS or y.ndim != 1 or not len(y) or y.shape != p.shape
            or not np.isfinite(y).all() or not np.isfinite(p).all()):
        raise ValueError("Invalid target or predictions")
    if target == "home_win":
        if not np.isin(y, [0, 1]).all() or ((p < 0) | (p > 1)).any():
            raise ValueError("Invalid binary labels or probabilities")
        return dict(log_loss=float(log_loss(y, p, labels=[0, 1])),
                    brier=float(np.mean((p-y)**2)), accuracy=float(np.mean((p >= .5) == y)),
                    roc_auc=float(roc_auc_score(y, p)) if np.unique(y).size == 2 else None)
    return dict(mae=float(np.mean(abs(p-y))), rmse=float(np.sqrt(np.mean((p-y)**2))),
                bias=float(np.mean(p-y)))


def predict(model, target, frame):
    if target == "home_win":
        return model.predict_proba(frame)[:, list(model.classes_).index(1)]
    return model.predict(frame)


def fit_experiment(estimator, target, features, *, window=None, root=ROOT):
    """Clone a fresh pipeline per fold, then refit a separate development artifact."""
    x, y, fingerprint = development(root)
    columns = list(features)
    if (target not in TARGETS or not columns or len(set(columns)) != len(columns)
            or not set(columns).issubset(x)):
        raise ValueError("Invalid target or feature selection")
    return _fit_verified(estimator, target, x[columns], y, fingerprint, window)


def _fit_verified(estimator, target, x, y, fingerprint, window):
    """Fit on a verified development matrix, including derived pregame inputs."""
    if not x.index.equals(y.index) or not x.columns.is_unique:
        raise ValueError("Misaligned experiment inputs")
    columns = list(x)
    scores, predictions = {}, []
    for season, train, valid in splits(y, window):
        model = clone(estimator).fit(x.loc[train], y.loc[train, target])
        p = predict(model, target, x.loc[valid])
        actual = y.loc[valid, target]
        scores[season] = dict(train=len(train), validation=len(valid),
                              metrics=metrics(target, actual, p))
        predictions.append(pd.DataFrame(dict(season=season, actual=actual, prediction=p)))
    oof = pd.concat(predictions, verify_integrity=True)
    final = y.season.isin(SEASONS[-window:] if window else SEASONS)
    fitted = clone(estimator).fit(x.loc[final], y.loc[final, target])
    summary = dict(target=target, window=window, dataset=fingerprint, feature_version=VERSION,
                   features=columns, folds=scores, training_seasons=list(dict.fromkeys(y.season[final])),
                   pooled=metrics(target, oof.actual, oof.prediction))
    return fitted, oof, summary


def versions():
    return dict(python=platform.python_version(), sklearn=sklearn.__version__,
                pandas=pd.__version__, numpy=np.__version__, joblib=joblib.__version__)


def rebuild(root=ROOT):
    """Rebuild both local JSON indexes from completed run directories. Single writer."""
    rows, models = [], {}
    for path in sorted((root / "artifacts/runs").glob("*/run.json")):
        row = read(path)
        key = row["run_id"]
        if key != path.parent.name or key in models:
            raise ValueError("Inconsistent run ID")
        rows.append({k: row[k] for k in ("run_id", "name", "stage", "parent", "created",
                                         "target", "window", "dataset", "folds", "pooled")})
        models[key] = {k: row[k] for k in ("name", "target", "features", "feature_version",
                                          "training_seasons", "model_sha256", "versions")}
        models[key]["path"] = (path.parent / "model.joblib").relative_to(root).as_posix()
    write(root / REGISTRY, dict(schema=1, models=models))
    write(root / MASTER, dict(schema=1, runs=rows))
    return rows


def register(name, fitted, oof, summary, *, parent=None, root=ROOT, ensemble=False):
    """Persist a baseline, tuning result or ensemble with its lineage."""
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,79}", name):
        raise ValueError("Use a short lowercase model slug")
    if parent is not None:
        source = read(root / REGISTRY)["models"][parent]
        if source["target"] != summary["target"]:
            raise ValueError("Parent target mismatch")
    key = uuid4().hex
    folder = root / "artifacts/runs"
    folder.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=folder.parent) as tmp:
        stage = Path(tmp) / "run"
        stage.mkdir()
        model = stage / "model.joblib"
        joblib.dump(fitted, model, compress=3)
        predictions = stage / "validation.parquet"
        oof.to_parquet(predictions)
        row = dict(summary, run_id=key, name=name, parent=parent,
                   stage="ensemble" if ensemble else ("tuned" if parent else "base"),
                   created=datetime.now(timezone.utc).isoformat(),
                   versions=versions(), model_sha256=digest(model), predictions_sha256=digest(predictions),
                   estimator=repr(fitted))
        write(stage / "run.json", row)
        stage.rename(folder / key)
    rebuild(root)
    return key


def infer(run_id, frame, root=ROOT):
    """Predict from a trusted local registry without opening labels or retraining."""
    if not re.fullmatch(r"[0-9a-f]{32}", run_id):
        raise ValueError("Invalid run ID")
    info = read(root / REGISTRY)["models"][run_id]
    path = root / "artifacts/runs" / run_id / "model.joblib"
    if info["versions"] != versions() or digest(path) != info["model_sha256"]:
        raise ValueError("Artifact checksum or environment mismatch")
    if list(frame) != info["features"]:
        raise ValueError("Supply the registered feature names in order")
    return predict(joblib.load(path), info["target"], frame)


if __name__ == "__main__":
    x, y, fingerprint = development()
    print(f"Verified {len(x):,} games, {len(x.columns)} eligible predictors")
    for season, train, valid in splits(y):
        print(season, len(train), len(valid))
    print("Dataset", fingerprint)

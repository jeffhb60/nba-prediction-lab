"""Explicit post-selection operations. Never called by refresh or model selection."""
from pathlib import Path
from tempfile import TemporaryDirectory

import joblib
import pandas as pd
from sklearn.base import clone

from nba_prediction_lab.research import experiments as lab
from nba_prediction_lab.data.hub_config import ROOT
from nba_prediction_lab.data.research_dataset import LOCKED
from nba_prediction_lab.data.season_refresh import PRIVATE, verify, now


def inputs(run_id, root):
    x, y, fingerprint = lab.development(root)
    folder = root / PRIVATE
    report = verify(folder, fingerprint)
    entry = lab.read(root / lab.REGISTRY)["models"][run_id]
    source = root / "artifacts/runs" / run_id
    run = lab.read(source / "run.json")
    if (run["dataset"] != fingerprint or run["run_id"] != run_id
            or run["training_seasons"][-1] != lab.SEASONS[-1]
            or entry["features"] != run["features"] or entry["target"] != run["target"]
            or entry["model_sha256"] != run["model_sha256"]
            or entry["versions"] != lab.versions()
            or lab.digest(source / "model.joblib") != entry["model_sha256"]):
        raise ValueError("Selected run does not match development or registry")
    hx = pd.read_parquet(folder / "predictors.parquet")
    hy = pd.read_parquet(folder / "labels.parquet")
    if (not hx.index.equals(hy.index) or not hx.index.is_unique or not len(hy)
            or set(hy.season) != {LOCKED} or list(hx) != list(x)
            or hx.index.intersection(x.index).size or hy.game_date.min() <= y.game_date.max()):
        raise ValueError("Holdout boundary violation")
    return x, y, hx, hy, run, report


def evaluate_selected(run_id, *, confirm=False, root=ROOT):
    """One selected run per target. Persist scores before allowing final refit."""
    if confirm is not True:
        raise ValueError("Freeze model selection before evaluating")
    _, _, hx, hy, run, report = inputs(run_id, root)
    target = run["target"]
    dest = root / "results/holdout" / LOCKED / target
    if dest.exists():
        raise FileExistsError("Target has already been evaluated")
    if run.get("protocol") == "elo-daily-v1":
        from elo_baseline import advance_holdout
        _, predictions = advance_holdout(root, run, hy, root / PRIVATE)
    elif run.get("protocol") == "cold-start-v1":
        from cold_start import after_selection
        predictions = after_selection(root, run, hx, hy)
    elif run.get("protocol") == "logistic-elo-v1":
        from logistic_elo import after_selection
        predictions = after_selection(root, run, hx, hy)
    else:
        predictions = lab.infer(run_id, hx[run["features"]], root)
    result = dict(run_id=run_id, target=target, evaluated=now(), season=LOCKED,
                  holdout=report["files"], model_sha256=run["model_sha256"], games=len(hy),
                  metrics=lab.metrics(target, hy[target], predictions))
    dest.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=dest.parent) as tmp:
        stage = Path(tmp) / "evaluation"
        stage.mkdir()
        pd.DataFrame(dict(actual=hy[target], prediction=predictions)).to_parquet(stage / "scores.parquet")
        lab.write(stage / "summary.json", result)
        stage.rename(dest)
    return result


def refit_selected(run_id, *, root=ROOT):
    """Create a separate candidate with the same seasonal window advanced one year."""
    x, y, hx, hy, run, report = inputs(run_id, root)
    target = run["target"]
    result = lab.read(root / "results/holdout" / LOCKED / target / "summary.json")
    if (result["run_id"] != run_id or result["holdout"] != report["files"]
            or result["model_sha256"] != run["model_sha256"]):
        raise ValueError("Missing matching historical evaluation")
    dest = root / "artifacts/final" / run_id
    if dest.exists():
        raise FileExistsError(dest)
    seasons = (*lab.SEASONS, LOCKED)
    if run["window"]:
        seasons = seasons[-run["window"]:]
    if run.get("protocol") == "elo-daily-v1":
        from elo_baseline import advance_holdout
        estimator, _ = advance_holdout(root, run, hy, root / PRIVATE)
    elif run.get("protocol") == "cold-start-v1":
        from cold_start import after_selection
        estimator = after_selection(root, run, hx, hy, refit=True)
    elif run.get("protocol") == "logistic-elo-v1":
        from logistic_elo import after_selection
        estimator = after_selection(root, run, hx, hy, refit=True)
    else:
        labels = pd.concat([y, hy]).sort_values("game_date", kind="stable")
        labels = labels[labels.season.isin(seasons)]
        features = pd.concat([x, hx]).loc[labels.index, run["features"]]
        estimator = clone(joblib.load(root / "artifacts/runs" / run_id / "model.joblib"))
        estimator.fit(features, labels[target])
    dest.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=dest.parent) as tmp:
        stage = Path(tmp) / "candidate"
        stage.mkdir()
        path = stage / "model.joblib"
        joblib.dump(estimator, path, compress=3)
        lab.write(stage / "manifest.json", dict(parent=run_id, target=target, training_seasons=seasons,
                  features=run["features"], development=run["dataset"], holdout=report["files"],
                  versions=lab.versions(), created=now(), model_sha256=lab.digest(path)))
        stage.rename(dest)
    return dest

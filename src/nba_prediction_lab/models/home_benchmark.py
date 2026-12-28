"""Diagnostics and repeatable registration for the home-win prior."""
import numpy as np
import pandas as pd

from nba_prediction_lab.research import experiments as lab

NAME = "home-win-prior-v1"
TARGET = "home_win"


def evaluate(y, predictions, summary):
    """Verify each held-out probability against a direct count of prior wins."""
    rows = []
    expected = []
    for season, train, valid in lab.splits(y):
        prior = float(y.loc[train, TARGET].mean())
        fold = predictions.loc[valid]
        expected.extend(valid)
        if not fold.season.eq(season).all() or not fold.actual.equals(y.loc[valid, TARGET]):
            raise ValueError("Validation labels or seasons differ")
        np.testing.assert_allclose(fold.prediction, prior, atol=1e-12, rtol=0)
        score = lab.metrics(TARGET, fold.actual, fold.prediction)
        if score != summary["folds"][season]["metrics"]:
            raise ValueError("Inconsistent fold metrics")
        observed = float(fold.actual.mean())
        rows.append(dict(season=season, train=len(train), games=len(valid),
                         forecast=prior, observed=observed, gap_pp=100*(observed-prior), **score))
    if list(predictions.index) != expected or not predictions.index.is_unique:
        raise ValueError("Incomplete or duplicate validation predictions")
    actual = predictions.actual
    pooled = lab.metrics(TARGET, actual, predictions.prediction)
    if pooled != summary["pooled"]:
        raise ValueError("Inconsistent pooled metrics")
    coin = lab.metrics(TARGET, actual, np.full(len(actual), .5))
    return pd.DataFrame(rows).set_index("season"), pd.DataFrame(
        [coin, pooled], index=["Fixed 50%", "Historical home rate"])


def save_once(model, predictions, summary, root, *, name=NAME):
    """Recheck persisted scores and model on rerun. Never overwrite an earlier run."""
    if summary["target"] != TARGET or summary["window"] is not None:
        raise ValueError("Expected expanding home-win benchmark")
    runs = root / "artifacts/runs"
    for path in sorted(runs.glob("*/run.json")):
        row = lab.read(path)
        if (row["name"] == name and row["dataset"] == summary["dataset"]
                and row["versions"] == lab.versions() and row["estimator"] == repr(model)
                and row["stage"] == "base" and row["features"] == summary["features"]
                and row["window"] is None):
            if any(row[k] != v for k, v in summary.items()):
                raise ValueError("Existing benchmark disagrees with this evaluation")
            key = row["run_id"]
            lab.rebuild(root)
            break
    else:
        key = lab.register(name, model, predictions, summary, root=root)
    folder = runs / key
    record = lab.read(folder / "run.json")
    scores = folder / "validation.parquet"
    if lab.digest(scores) != record["predictions_sha256"]:
        raise ValueError("Saved predictions changed")
    pd.testing.assert_frame_equal(pd.read_parquet(scores), predictions, check_exact=True)
    saved = [r for r in lab.read(root / lab.MASTER)["runs"] if r["run_id"] == key]
    if len(saved) != 1 or saved[0]["pooled"] != summary["pooled"]:
        raise ValueError("Master results mismatch")
    return key

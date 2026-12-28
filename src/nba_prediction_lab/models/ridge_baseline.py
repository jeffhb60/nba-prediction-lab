"""Expanding-window point forecasts and training-only reference values."""
import pandas as pd
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from nba_prediction_lab.research import experiments as lab


def pipeline():
    return Pipeline([
        ("impute", SimpleImputer(strategy="median", add_indicator=True, keep_empty_features=True)),
        ("scale", StandardScaler()),
        ("ridge", Ridge(alpha=1.0, solver="svd")),
    ])


def references(y, oof, target):
    if target not in ("margin", "total"):
        raise ValueError("Expected a point target")
    frames = []
    for season, train, valid in lab.splits(y):
        history = y.loc[train, target]
        frames.append(pd.DataFrame(dict(season=season, actual=y.loc[valid, target],
                                        median=history.median(), mean=history.mean())))
    ref = pd.concat(frames, verify_integrity=True)
    pd.testing.assert_frame_equal(ref[["season", "actual"]], oof[["season", "actual"]])
    return ref[["median", "mean"]].assign(ridge=oof.prediction)


def compare(oof, predictions, target):
    pd.testing.assert_index_equal(oof.index, predictions.index)
    rows = []
    for name, pred in predictions.items():
        score = lab.metrics(target, oof.actual, pred)
        if target == "margin":
            score["winner_accuracy"] = float(((pred >= 0) == (oof.actual > 0)).mean())
        rows.append(dict(model=name, games=len(pred), **score))
    return pd.DataFrame(rows).set_index("model")


def save_once(model, oof, summary, root):
    target = summary["target"]
    if target not in ("margin", "total") or summary["window"] is not None:
        raise ValueError("Expected expanding regression")
    name = "ridge-total-levels-v1" if target == "total" else "ridge-margin-differences-v1"
    runs = root / "artifacts/runs"
    for path in sorted(runs.glob("*/run.json")):
        row = lab.read(path)
        if (row["name"] == name and row["dataset"] == summary["dataset"]
                and row["versions"] == lab.versions() and row["estimator"] == repr(model)
                and row["stage"] == "base" and row["features"] == summary["features"]
                and row["window"] is None):
            if any(row[k] != v for k, v in summary.items()):
                raise ValueError("Existing Ridge scores changed")
            key = row["run_id"]
            break
    else:
        key = lab.register(name, model, oof, summary, root=root)
    folder = runs / key
    record = lab.read(folder / "run.json")
    scores = folder / "validation.parquet"
    if (lab.digest(scores) != record["predictions_sha256"] or
            lab.digest(folder / "model.joblib") != record["model_sha256"]):
        raise ValueError("Saved Ridge artifact changed")
    pd.testing.assert_frame_equal(pd.read_parquet(scores), oof, check_exact=True)
    lab.rebuild(root)
    saved = [r for r in lab.read(root / lab.MASTER)["runs"] if r["run_id"] == key]
    if len(saved) != 1 or saved[0]["pooled"] != summary["pooled"]:
        raise ValueError("Master results mismatch")
    return key


TOTAL_FEATURES = ("prior_league_points",) + tuple(
    f"{side}_{stat}" for side in ("home", "away")
    for stat in ("rest_days", "back_to_back", "games_previous_7_days",
                 "games_previous_14_days", "previous_top5_minutes_share")
) + tuple(
    f"{side}_last{window}_{stat}" for side in ("home", "away")
    for window in (5, 10, 20)
    for stat in ("points", "margin", "offensive_rating", "defensive_rating",
                 "assists", "turnovers")
)


def total_references(y, oof):
    """Reconstruct the prior-date league total independently of the feature export."""
    refs = references(y, oof, "total")
    for season, train, valid in lab.splits(y):
        history = y.loc[train]
        last = history.loc[history.season == history.season.max(), "total"].mean()
        fold = y.loc[valid]
        dates = pd.to_datetime(fold.game_date).dt.normalize()
        daily = fold.total.groupby(dates).agg(["sum", "count"]).sort_index()
        prior = daily.cumsum().shift(1)
        refs.loc[valid, "last_season"] = last
        refs.loc[valid, "league_to_date"] = dates.map(prior["sum"] / prior["count"]).fillna(last)
    return refs

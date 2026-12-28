"""Fixed pregame differences, fold-local preprocessing and matched comparisons."""
import numpy as np
import pandas as pd
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from nba_prediction_lab.research import experiments as lab
from nba_prediction_lab.models import elo_baseline as elo
from nba_prediction_lab.models import home_benchmark as prior

NAME = "logistic-differences-v1"
CONTEXT = ("history_games", "rest_days", "back_to_back", "games_previous_7_days",
           "games_previous_14_days", "opponent_last10_margin",
           "previous_two_games_player_overlap", "previous_top5_minutes_share")
ROLLING = ("points", "margin", "adjusted_margin", "assists", "blocks", "turnovers",
           "steals", "offensive_rating", "defensive_rating")
FEATURES = tuple("diff_" + c for c in CONTEXT) + tuple(
    f"diff_last{w}_{stat}" for w in (5, 10, 20) for stat in ROLLING)


def pipeline():
    return Pipeline([
        ("impute", SimpleImputer(strategy="median", add_indicator=True, keep_empty_features=True)),
        ("scale", StandardScaler()),
        ("classifier", LogisticRegression(C=1.0, solver="lbfgs", max_iter=2000, tol=1e-6)),
    ])


def matched(root, y, oof, summary):
    """Return probabilities only after verifying the reference runs and game keys."""
    baseline = elo.reference(root, y, oof, summary["dataset"])
    rows = lab.read(root / lab.MASTER)["runs"]
    candidates = [r for r in rows if r["name"] == elo.NAME and r["target"] == "home_win"
                  and r["stage"] == "base" and r["dataset"] == summary["dataset"]
                  and r["window"] is None]
    if not candidates:
        raise ValueError("Run Notebook 08 on the same development export first")
    rating = max(candidates, key=lambda r: r["created"])
    predictions = {}
    for name, row in (("Home prior", baseline), ("Elo", rating)):
        folder = root / "artifacts/runs" / row["run_id"]
        path = folder / "validation.parquet"
        record = lab.read(folder / "run.json")
        if lab.digest(path) != record["predictions_sha256"]:
            raise ValueError(f"Changed {name} predictions")
        saved = pd.read_parquet(path)
        pd.testing.assert_frame_equal(saved[["season", "actual"]], oof[["season", "actual"]])
        score = lab.metrics("home_win", saved.actual, saved.prediction)
        for key, value in score.items():
            np.testing.assert_allclose(value, row["pooled"][key], rtol=0, atol=1e-10)
        predictions[name] = saved.prediction
    predictions["Logistic"] = oof.prediction
    return pd.DataFrame(predictions), (baseline["run_id"], rating["run_id"])


def compare(oof, forecasts, group=None):
    """Compute each metric directly from the paired out-of-fold rows."""
    if not forecasts.index.equals(oof.index) or not oof.index.is_unique:
        raise ValueError("Mismatched validation index")
    groups = [("Pooled", oof)] if group is None else oof.groupby(group, observed=True)
    result = []
    for label, frame in groups:
        for model in forecasts:
            pred = forecasts.loc[frame.index, model]
            result.append(dict(group=label, model=model, games=len(frame),
                               bias_pp=100 * (pred.mean()-frame.actual.mean()),
                               **lab.metrics("home_win", frame.actual, pred)))
    return pd.DataFrame(result).set_index(["group", "model"])


def history_band(x, index):
    counts = x.loc[index, ["home_history_games", "away_history_games"]]
    if counts.isna().any().any() or counts.lt(0).any().any():
        raise ValueError("Invalid pregame history")
    return pd.cut(counts.min(axis=1), [-1, 4, 9, 19, np.inf],
                  labels=["0–4", "5–9", "10–19", "20+"])

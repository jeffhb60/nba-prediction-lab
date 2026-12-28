"""Development-only training window comparisons for Notebook 12."""
import pandas as pd

from nba_prediction_lab.research import experiments as lab
from nba_prediction_lab.models import home_benchmark as prior
from nba_prediction_lab.models import logistic_baseline as logistic
from nba_prediction_lab.models import logistic_elo as hybrid
from nba_prediction_lab.models import ridge_baseline as ridge

PRIMARY = {"home_win": "log_loss", "margin": "mae", "total": "mae"}


def fit(data, target, window):
    x, y, fingerprint, trace, state = data
    if target not in PRIMARY or set(y.season) != set(lab.SEASONS):
        raise ValueError("Expected development seasons and an approved target")
    if target == "home_win":
        return hybrid.train(logistic.pipeline(), x, y, fingerprint, trace, state, window=window)
    cols = logistic.FEATURES if target == "margin" else ridge.TOTAL_FEATURES
    return lab._fit_verified(ridge.pipeline(), target, x[list(cols)], y, fingerprint, window)


def persist(root, model, oof, summary, parent):
    """Reuse the expanding controls and store each fixed-window child once."""
    target, window = summary["target"], summary["window"]
    if window is None:
        if target == "home_win":
            return prior.save_once(model, oof, summary, root, name=hybrid.NAME)
        return ridge.save_once(model, oof, summary, root)
    runs = root / "artifacts/runs"
    base = lab.read(runs / parent / "run.json")
    if (base["target"] != target or base["window"] is not None
            or base["dataset"] != summary["dataset"] or base["features"] != summary["features"]):
        raise ValueError("Window parent mismatch")
    name = f'{base["name"]}-w{window}'
    for path in sorted(runs.glob("*/run.json")):
        row = lab.read(path)
        if row["name"] == name and row["parent"] == parent and row["versions"] == lab.versions():
            if row["estimator"] != repr(model) or any(row[k] != v for k, v in summary.items()):
                raise ValueError("Window run changed")
            return row["run_id"]
    return lab.register(name, model, oof, summary, parent=parent, root=root)


def verify(root, key, oof):
    folder = root / "artifacts/runs" / key
    row = lab.read(folder / "run.json")
    scores = folder / "validation.parquet"
    if (row["run_id"] != key or lab.digest(scores) != row["predictions_sha256"]
            or lab.digest(folder / "model.joblib") != row["model_sha256"]):
        raise ValueError("Window artifact changed")
    pd.testing.assert_frame_equal(pd.read_parquet(scores), oof, check_exact=True)


def compare(data, target, root):
    x, y, _, _, _ = data
    metric = PRIMARY[target]
    rows, seasons, bands = [], [], []
    parent = None
    for window in lab.WINDOWS:
        model, oof, summary = fit(data, target, window)
        label = str(window or "all")
        if window is None:
            control = oof
            baseline = summary
        pd.testing.assert_frame_equal(control[["season", "actual"]], oof[["season", "actual"]])
        key = persist(root, model, oof, summary, parent)
        verify(root, key, oof)
        if window is None:
            parent = key
        gains = []
        for season, score in summary["folds"].items():
            gain = baseline["folds"][season]["metrics"][metric] - score["metrics"][metric]
            gains.append(gain)
            seasons.append(dict(window=label, season=season, train=score["train"],
                                gain=gain, **score["metrics"]))
        rows.append(dict(window=label, games=len(oof), **summary["pooled"],
                         gain=baseline["pooled"][metric] - summary["pooled"][metric],
                         wins=sum(g > 0 for g in gains), worst_gain=min(gains), run_id=key))
        for band, group in oof.groupby(logistic.history_band(x, oof.index), observed=True):
            bands.append(dict(window=label, history=band, games=len(group),
                              **lab.metrics(target, group.actual, group.prediction)))
    lab.rebuild(root)
    master = {r["run_id"]: r for r in lab.read(root / lab.MASTER)["runs"]}
    registry = lab.read(root / lab.REGISTRY)["models"]
    for row in rows:
        key = row["run_id"]
        if registry[key]["target"] != target or master[key]["pooled"][metric] != row[metric]:
            raise ValueError("Window indexes disagree")
    return pd.DataFrame(rows).set_index("window"), pd.DataFrame(seasons), pd.DataFrame(bands)

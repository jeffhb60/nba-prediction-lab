"""Notebook 15. Extra Trees with paired linear and Random Forest controls."""
import pandas as pd
from sklearn.ensemble import ExtraTreesClassifier, ExtraTreesRegressor

from nba_prediction_lab.research import experiments as lab
from nba_prediction_lab.models import forest_baseline as rf
from nba_prediction_lab.models import logistic_baseline as logistic
from nba_prediction_lab.research import training_windows as windows


def pipeline(target):
    pipe = rf.pipeline(target)
    tree = ExtraTreesClassifier if target == "home_win" else ExtraTreesRegressor
    params = pipe.named_steps["forest"].get_params()
    fixed = {k: params[k] for k in ("n_estimators", "max_depth", "min_samples_leaf",
                                   "max_features", "random_state", "n_jobs")}
    return pipe.set_params(forest=tree(bootstrap=False, **fixed))


def controls(root, data, target):
    linear = rf.reference(root, data, target)
    forest = rf.reference(root, data, target, forest=True)
    row = lab.read(root / "artifacts/runs" / forest[0] / "run.json")
    if row["reference_id"] != linear[0]:
        raise ValueError("Notebook 14 used a different linear reference")
    return linear, forest


def frames(refs, predictions):
    result = {"Linear": refs[0][1], "Random Forest": refs[1][1], "Extra Trees": predictions}
    for frame in result.values():
        pd.testing.assert_frame_equal(frame[["season", "actual"]], predictions[["season", "actual"]])
    return result


def compare(x, target, refs, predictions):
    rows, seasons, bands = [], [], []
    metric = windows.PRIMARY[target]
    history = logistic.history_band(x, predictions.index)
    for name, frame in frames(refs, predictions).items():
        rows.append(dict(model=name, games=len(frame), **lab.metrics(target, frame.actual, frame.prediction)))
        for season, block in frame.groupby("season"):
            loss = lab.metrics(target, block.actual, block.prediction)[metric]
            seasons.append(dict(model=name, season=season, loss=loss))
        for band, block in frame.groupby(history, observed=True):
            bands.append(dict(model=name, history=band, games=len(block),
                              **lab.metrics(target, block.actual, block.prediction)))
    table = pd.DataFrame(seasons).pivot(index="season", columns="model", values="loss")
    for name in ("Linear", "Random Forest"):
        table["gain vs " + name] = table[name] - table["Extra Trees"]
    return pd.DataFrame(rows).set_index("model"), table, pd.DataFrame(bands)


def early_totals(x, refs, predictions):
    """Pool games with fewer than ten prior games for either team, by season."""
    early = logistic.history_band(x, predictions.index).isin(["0–4", "5–9"])
    results = {}
    for name, frame in frames(refs, predictions).items():
        block = frame.loc[early]
        results[name] = (block.prediction-block.actual).abs().groupby(block.season).mean()
    table = pd.DataFrame(results)
    table.insert(0, "games", predictions.loc[early].groupby("season").size())
    for name in ("Random Forest", "Extra Trees"):
        table[name + " gain"] = table.Linear - table[name]
    return table

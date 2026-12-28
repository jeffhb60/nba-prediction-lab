"""Season-based tuning primitives. The inference path has no Optuna dependency."""
from itertools import product

import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, TransformerMixin
from sklearn.pipeline import Pipeline

import boost_suite as suite
import cold_start as cold
import experiments as lab
import forest_baseline as rf
import logistic_baseline as logistic
import ridge_baseline as ridge

LINEAR = [("Linear", t, "overall") for t in lab.TARGETS]
TREES = [("LightGBM", "home_win", "overall"), ("XGBoost", "margin", "overall"),
         ("CatBoost", "total", "overall"), ("LightGBM", "margin", "early"),
         ("Random Forest", "total", "early")]
PROFILES = ["full", "compact"]
TRIALS = 40
RF_TRIALS = 16


def options(target):
    return [5, 3, 7] if target == "total" else [None, 7, 10]


def grid(target):
    values = [1., .01, .1, 10.] if target == "home_win" else [1., 10., 100., 1000.]
    return [dict(window=w, profile=p, half_life=h, strength=v)
            for w, p, h, v in product(options(target), PROFILES, [0, 3], values)]


def suggest(trial, family, target):
    cfg = dict(window=trial.suggest_categorical("window", options(target)),
               profile=trial.suggest_categorical("profile", PROFILES),
               half_life=trial.suggest_categorical("half_life", [0, 2, 5]))
    if family == "Random Forest":
        cfg.update(n_estimators=64, max_samples=.7,
                   max_depth=trial.suggest_categorical("max_depth", [5, 8, 10]),
                   min_samples_leaf=trial.suggest_int("min_samples_leaf", 10, 80),
                   max_features=trial.suggest_categorical("max_features", ["sqrt", .2, .3]))
        return cfg
    cfg["learning_rate"] = trial.suggest_float("learning_rate", .02, .15, log=True)
    rounds = "iterations" if family == "CatBoost" else "n_estimators"
    cfg[rounds] = trial.suggest_int(rounds, 50, 200, step=25)
    reg = "l2_leaf_reg" if family == "CatBoost" else "reg_lambda"
    cfg[reg] = trial.suggest_float(reg, .1, 30., log=True)
    if family == "CatBoost":
        cfg.update(depth=trial.suggest_int("depth", 3, 6),
                   random_strength=trial.suggest_float("random_strength", .05, 5., log=True))
    else:
        cfg["colsample_bytree"] = trial.suggest_float("colsample_bytree", .6, 1.)
        cfg["subsample"] = trial.suggest_float("subsample", .7, 1.)
        if family == "LightGBM":
            cfg.update(num_leaves=trial.suggest_int("num_leaves", 5, 31), subsample_freq=1,
                       min_child_samples=trial.suggest_int("min_child_samples", 20, 120))
        elif family == "XGBoost":
            cfg.update(max_depth=trial.suggest_int("max_depth", 2, 5),
                       min_child_weight=trial.suggest_int("min_child_weight", 3, 40))
        else:
            raise ValueError("Unknown family")
    return cfg


def features(columns, target, profile):
    if profile == "full":
        return list(columns)
    if profile != "compact":
        raise ValueError("Unknown feature profile")
    # Prespecified groups only. No importance scores fitted on validation outcomes.
    keep = ("elo_gap", "strength_gap", "early5", "early10", "early20",
            "league_level", "scoring_sum", "prior_league_points")
    suffix = ("_rest_days", "_back_to_back", "_last10_margin", "_last20_margin",
              "_last10_offensive_rating", "_last10_defensive_rating")
    if target == "total":
        suffix += ("_last5_points", "_last10_points", "_last20_points")
    return [c for c in columns if c in keep or c.endswith(suffix)]


class Select(TransformerMixin, BaseEstimator):
    def __init__(self, columns):
        self.columns = columns

    def fit(self, X, y=None):
        self.n_features_in_ = len(X.columns)
        return self

    def transform(self, X):
        return X.loc[:, self.columns]


def estimator(family, target, cfg, columns):
    selected = features(columns, target, cfg["profile"])
    params = {k: v for k, v in cfg.items() if k not in ("profile", "window", "half_life")}
    if family == "Linear":
        if target == "home_win":
            model = logistic.pipeline().set_params(classifier__C=params["strength"])
        else:
            model = ridge.pipeline().set_params(ridge__alpha=params["strength"])
    elif family == "Random Forest":
        model = rf.pipeline(target)
        model.named_steps["forest"].set_params(**params)
    else:
        model = suite.pipeline(family, target)
        model.named_steps["boost"].params.update(params)
    return Pipeline([("select", Select(selected)), *model.steps])


def weights(seasons, half_life):
    year = seasons.str[:4].astype(int).to_numpy()
    values = np.exp2((year-year.max()) / half_life) if half_life else np.ones(len(year))
    return values / values.mean()


def fit_weighted(model, X, y, seasons, half_life):
    if not X.index.equals(y.index) or not X.index.equals(seasons.index):
        raise ValueError("Training rows misaligned")
    params = {}
    if half_life:
        params[model.steps[-1][0]+"__sample_weight"] = weights(seasons, half_life)
    return model.fit(X, y, **params)


def split(y, season, window):
    if not y.index.is_unique or not y.season.isin(lab.SEASONS).all():
        raise ValueError("Development seasons only")
    if window not in lab.WINDOWS or (season is not None and season not in lab.SEASONS):
        raise ValueError("Invalid cutoff")
    eligible = lab.SEASONS if season is None else lab.SEASONS[:lab.SEASONS.index(season)]
    if window and len(eligible) < window:
        raise ValueError("Insufficient training history")
    train = y.index[y.season.isin(eligible[-window:] if window else eligible)]
    valid = y.index[y.season.eq(season)]
    if (not len(train) or (season is not None and
            (not len(valid) or y.loc[train, "game_date"].max() >= y.loc[valid, "game_date"].min()))):
        raise ValueError("Invalid chronological split")
    return train, valid


def inner_seasons(cutoff):
    past = lab.SEASONS if cutoff is None else lab.SEASONS[:lab.SEASONS.index(cutoff)]
    return list(past[-3:])


def fit_fold(matrix, y, family, target, cfg, cutoff):
    train, valid = split(y, cutoff, cfg["window"])
    fitted = fit_weighted(estimator(family, target, cfg, matrix.columns),
                          matrix.loc[train], y.loc[train, target], y.loc[train, "season"],
                          cfg["half_life"])
    return fitted, train, valid


def losses(target, actual, pred):
    if not np.isfinite(pred).all():
        raise ValueError("Invalid predictions")
    if target == "home_win":
        if np.any((pred < 0) | (pred > 1)):
            raise ValueError("Invalid probabilities")
        eps = np.finfo(float).eps
        p = np.clip(pred, eps, 1-eps)
        return -np.where(actual == 1, np.log(p), np.log1p(-p))
    return np.abs(actual-pred)


def evaluate(matrix, y, early, family, target, cfg, cutoff):
    # No access to the outer season's outcomes during search.
    errors, flags = [], []
    for season in inner_seasons(cutoff):
        fitted, _, valid = fit_fold(matrix, y, family, target, cfg, season)
        pred = lab.predict(fitted, target, matrix.loc[valid])
        errors.append(losses(target, y.loc[valid, target].to_numpy(), pred))
        flags.append(early.loc[valid].to_numpy(dtype=bool))
    values, mask = np.concatenate(errors), np.concatenate(flags)
    if not mask.any():
        raise ValueError("No early games")
    return dict(overall=float(values.mean()), early=float(values[mask].mean()))

"""Notebook 09b. One additional predictor, the pregame home minus away Elo."""
from dataclasses import dataclass

import joblib
import numpy as np
import pandas as pd
from sklearn.base import clone

import elo_baseline as elo
import experiments as lab
import logistic_baseline as logit

NAME = "logistic-elo-v1"
BASE = list(logit.FEATURES)
INPUTS = BASE + elo.FIELDS
GAP = "pregame_elo_gap"


def design(x, trace):
    if not x.index.equals(trace.index) or not x.index.is_unique:
        raise ValueError("Rating trace misaligned")
    gap = trace.home_elo - trace.away_elo
    if not np.isfinite(gap).all():
        raise ValueError("Invalid pregame rating")
    return x[BASE].assign(**{GAP: gap})


@dataclass
class Hybrid:
    pipeline: object
    state: elo.Elo
    classes_ = (0, 1)

    def predict_proba(self, frame):
        """A single future slate. Work on a copy so inference never ages ratings."""
        if list(frame) != INPUTS:
            raise ValueError("Expected 35 matchup differences and four fixture fields")
        fixtures = frame[elo.FIELDS]
        self.state.predict_proba(fixtures)  # Check cutoff, season and canonical IDs.
        copy = elo.Elo(self.state.config, self.state.ratings.copy(), self.state.season, self.state.through)
        copy.start(fixtures.season.iloc[0])
        gap = fixtures.home_team_id.map(copy.ratings) - fixtures.away_team_id.map(copy.ratings)
        return self.pipeline.predict_proba(frame[BASE].assign(**{GAP: gap}))


def prepare(root):
    x, y, fingerprint = lab.development(root)
    games, source = elo.development_games(root)
    if source != fingerprint or not games.home_win.equals(y.home_win):
        raise ValueError("Elo inputs changed")
    state = elo.Elo(elo.Settings())
    trace = elo.replay(games, state)
    return x, y, fingerprint, trace, state


def train(estimator, x, y, fingerprint, trace, state, *, window=None):
    if set(y.season) != set(lab.SEASONS) or state.season != lab.SEASONS[-1]:
        raise ValueError("Development seasons only")
    matrix = design(x, trace)
    model, oof, summary = lab._fit_verified(estimator, "home_win", matrix, y, fingerprint, window)
    summary.update(protocol=NAME, features=INPUTS, model_columns=list(matrix),
                   through=state.through, elo_settings=vars(state.config).copy())
    oof[GAP] = matrix.loc[oof.index, GAP]
    return Hybrid(model, state), oof, summary


def matched(root, y, trace, oof, summary):
    forecasts, ids = logit.matched(root, y, oof, summary)
    forecasts = forecasts.rename(columns={"Logistic": "Logistic + Elo"})
    np.testing.assert_allclose(forecasts.Elo, trace.loc[oof.index, "prediction"], rtol=0, atol=1e-12)
    candidates = [r for r in lab.read(root / lab.MASTER)["runs"]
                  if r["dataset"] == summary["dataset"] and r["name"] == logit.NAME
                  and r["stage"] == "base" and r["target"] == "home_win" and r["window"] is None]
    if not candidates:
        raise ValueError("Run Notebook 09 on this export first")
    row = max(candidates, key=lambda r: r["created"])
    folder = root / "artifacts/runs" / row["run_id"]
    record = lab.read(folder / "run.json")
    path = folder / "validation.parquet"
    if record["features"] != BASE or lab.digest(path) != record["predictions_sha256"]:
        raise ValueError("Logistic reference schema or predictions changed")
    scores = pd.read_parquet(path)
    pd.testing.assert_frame_equal(scores[["season", "actual"]], oof[["season", "actual"]])
    forecasts["Logistic"] = scores.prediction
    return forecasts, (*ids, row["run_id"])


def after_selection(root, run, hx, hy, *, refit=False):
    """Called only by final_evaluation after receipt and integrity checks."""
    from season_refresh import PRIVATE
    saved = joblib.load(root / "artifacts/runs" / run["run_id"] / "model.joblib")
    games = elo.fixtures(pd.read_parquet(root / PRIVATE / "games.parquet"), hy)
    holdout = design(hx, elo.replay(games, saved.state))
    if not refit:
        return saved.pipeline.predict_proba(holdout)[:, 1]
    x, y, fingerprint, trace, _ = prepare(root)
    if fingerprint != run["dataset"]:
        raise ValueError("Development source changed")
    features = pd.concat([design(x, trace), holdout], verify_integrity=True)
    labels = pd.concat([y.home_win, hy.home_win], verify_integrity=True)
    keep = refit_index(y, hy, run["window"])
    return Hybrid(clone(saved.pipeline).fit(features.loc[keep], labels.loc[keep]), saved.state)


def refit_index(y, hy, window):
    """Advance the fitted sample by one season while retaining pregame Elo history."""
    if window not in lab.WINDOWS or set(hy.season) != {lab.LOCKED}:
        raise ValueError("Invalid refit boundary")
    seasons = (*lab.SEASONS, lab.LOCKED)
    labels = pd.concat([y.season, hy.season], verify_integrity=True)
    return labels.index[labels.isin(seasons[-window:] if window else seasons)]

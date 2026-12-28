"""Reproducible draws from paired errors on preceding out-of-fold seasons."""
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

import numpy as np
import pandas as pd

import score_lab as s

PAIR = s.PAIR
POINTS = s.POINTS


def read_runs(root, data, n):
    report = s.lab.read(root/s.OUT/s.FILES[n])
    if report["context"] != data[3] or (n == 30 and report["simulation"] != s.lab.digest(Path(__file__))):
        raise ValueError(f"Stale report, rerun {n}")
    ids = report["runs"]
    if set(ids) != set(s.FAMILIES if n == 29 else s.METHODS):
        raise ValueError("Missing score runs")
    y = data[1]
    expected = y.index[y.season.isin(s.e.SEASONS[0 if n == 29 else 1:])]
    frames = {}
    for name, key in ids.items():
        row, p = s.artifact(root, key)
        if (row["name"] != "scores-"+name.lower()+"-v1" or row["lineage"]["context"] != data[3]
                or not p.index.is_unique or set(p.index) != set(expected)
                or not np.isfinite(p[POINTS]).all().all()):
            raise ValueError("Invalid score run "+name)
        frames[name] = p.loc[expected]
    return ids, frames


def centers(data, frames):
    pred = sum(p[PAIR] for p in frames.values())/len(frames)
    pred["history"] = data[0].loc[pred.index, ["home_history_games", "away_history_games"]].min(
        axis=1, skipna=False)
    if not np.isfinite(pred).all().all() or pred.history.lt(0).any():
        raise ValueError("Missing simulation inputs")
    return pred


def integer_scores(values, rng):
    points = np.maximum(np.rint(values), 1).astype(int)
    ties = np.flatnonzero(points[:, 0] == points[:, 1])
    # Final-score residuals already include overtime. Break rounding ties symmetrically.
    points[ties, rng.integers(2, size=len(ties))] += 1
    return points


@dataclass
class Simulation:
    method: str
    draws: int = s.DRAWS

    def fit(self, X, truth):
        if (self.method not in s.METHODS or not X.index.equals(truth.index)
                or len(X) < 2 or not X.index.is_unique):
            raise ValueError("Invalid paired errors")
        errors = (truth[PAIR]-X[PAIR]).to_numpy(float)
        if not np.isfinite(errors).all():
            raise ValueError("Nonfinite residuals")
        self.errors = errors
        self.mean = errors.mean(axis=0)
        self.cov = np.cov(errors.T)
        self.cut = float(X[PAIR].sum(axis=1).median())
        band = X[PAIR].sum(axis=1).ge(self.cut)
        self.pools = {}
        for early in (True, False):
            for high in (True, False):
                mask = (X.history.lt(10) == early) & (band == high)
                if mask.sum() >= 50:
                    self.pools[early, high] = errors[mask.to_numpy()]
        return self

    def sample(self, key, h, a, history):
        token = f"30/{self.method}/{key}".encode()
        rng = np.random.default_rng(int.from_bytes(sha256(token).digest()[:8], "little"))
        if self.method == "normal":
            err = rng.multivariate_normal(self.mean, self.cov, size=self.draws)
        else:
            pool = self.errors
            if self.method == "conditional":
                pool = self.pools.get((history < 10, h+a >= self.cut), pool)
            err = pool[rng.integers(len(pool), size=self.draws)]
        return integer_scores(err+[h, a], rng)

    def predict(self, X):
        if (list(X) != PAIR+["history"] or not X.index.is_unique or X.index.hasnans
                or not np.isfinite(X).all().all() or X.history.lt(0).any()):
            raise ValueError("Supply unique game IDs and finite pregame estimates")
        rows = []
        for key, home, away, history in X.itertuples(name=None):
            pair = self.sample(key, home, away, history)
            margin = pair[:, 0]-pair[:, 1]
            values = np.column_stack([pair, margin, pair.sum(axis=1)])
            row = dict(zip(POINTS, values.mean(axis=0)))
            row.update(home_win=(np.sum(margin > 0)+.5)/(self.draws+1),
                       close=np.mean(abs(margin) <= 5), blowout=np.mean(abs(margin) >= 15),
                       home_by_10=np.mean(margin >= 10), margin_sd=np.std(margin))
            row["away_win"] = 1-row["home_win"]
            bounds = np.quantile(values, [.1, .9, .025, .975], axis=0, method="inverted_cdf")
            for label, vector in zip(("lo80", "hi80", "lo95", "hi95"), bounds):
                row.update({target+"_"+label: val for target, val in zip(POINTS, vector)})
            rows.append(row)
        return pd.DataFrame(rows, index=X.index)


def walk(method, X, y, draws=s.DRAWS):
    if not X.index.equals(y.index):
        raise ValueError("Unmatched game IDs")
    actual = s.scores(y)
    pieces = []
    for _, train, valid in s.e.splits(y):
        fitted = Simulation(method, draws).fit(X.loc[train], actual.loc[train])
        pieces.append(fitted.predict(X.loc[valid]))
    return Simulation(method, draws).fit(X, actual), pd.concat(pieces, verify_integrity=True)


def intervals(y, p):
    truth = y.join(s.scores(y))
    rows = []
    for t in POINTS:
        for level in (80, 95):
            lo, hi = p[f"{t}_lo{level}"], p[f"{t}_hi{level}"]
            gap = (lo-truth[t]).clip(lower=0)+(truth[t]-hi).clip(lower=0)
            score = hi-lo + 2*gap/(1-level/100)
            rows.append(dict(target=t, level=level, coverage=float(gap.eq(0).mean()),
                             width=float((hi-lo).mean()), interval_score=float(score.mean())))
    return rows


def simulate(root, data):
    parents, frames = read_runs(root, data, 29)
    X = centers(data, frames)
    y = data[1].loc[X.index]
    code = s.lab.digest(Path(__file__))
    results, runs = {}, {}
    for method in s.METHODS:
        print("Simulation", method, flush=True)
        key, p = s.register(root, method, data, X, lambda: walk(method, X, y),
                            dict(runs=parents, simulation=code))
        runs[method] = key
        actual = y.loc[p.index]
        results[method] = dict(metrics=s.summarize(actual, p), intervals=intervals(actual, p))
    s.save(root, 30, data, results=results, runs=runs, parents=parents, simulation=code, draws=s.DRAWS)
    return results

"""Chronological team scoring priors and portable slate inference for Notebook 13."""
from copy import deepcopy
from dataclasses import dataclass, field

import joblib
import numpy as np
import pandas as pd
from sklearn.base import clone

import elo_baseline as elo
import experiments as lab
import logistic_baseline as logistic
import logistic_elo as hybrid
import ridge_baseline as ridge
import training_windows as windows

PROTOCOL = "cold-start-v1"
# target: (training window, registered control, fixed candidate sequence)
PLAN = {
    "home_win": (None, hybrid.NAME, ("prior", "matchup")),
    "margin": (None, "ridge-margin-differences-v1", ("elo", "prior", "matchup")),
    "total": (5, "ridge-total-levels-v1-w5", ("prior", "matchup")),
}


@dataclass
class History:
    ratings: elo.Elo = field(default_factory=elo.Elo)
    previous: dict = field(default_factory=dict, repr=False)
    current: dict = field(default_factory=dict, repr=False)
    league: float = 100.0
    points: float = 0.0
    count: int = 0

    def start(self, season):
        if self.ratings.season and season != self.ratings.season:
            self.league = self.points / self.count
            self.previous, self.current = self.current, {}
            self.points, self.count = 0.0, 0
        self.ratings.start(season)

    def estimate(self, team):
        n, scored, allowed = self.previous.get(team, (1, self.league, self.league))
        attack = .5 * (scored / n - self.league)
        defense = .5 * (allowed / n - self.league)
        level = (self.points + 200 * self.league) / (self.count + 200)
        games, scored, allowed = self.current.get(team, (0, 0, 0))
        return ((scored + 10 * (level + attack)) / (games + 10) - level,
                (allowed + 10 * (level + defense)) / (games + 10) - level,
                level, games)

    def quote(self, home, away):
        h, a, p = self.ratings.quote(home, away)
        ho, hd, level, hn = self.estimate(home)
        ao, ad, _, an = self.estimate(away)
        n = min(hn, an)
        return dict(elo_gap=h-a, league_level=level, strength_gap=ho-hd-ao+ad,
                    scoring_sum=ho+hd+ao+ad, offense_gap=ho-ao, allowed_gap=hd-ad,
                    match_sum=ho*ad+ao*hd, match_gap=ho*ad-ao*hd,
                    early5=int(n < 5), early10=int(n < 10), early20=int(n < 20)), p

    def update(self, home, away, total, margin, p):
        delta = self.ratings.config.k * (float(margin > 0) - p)
        for team, sign in ((home, 1), (away, -1)):
            ratings = self.ratings.ratings
            ratings[team] = ratings.get(team, self.ratings.config.initial) + sign*delta
            n, scored, allowed = self.current.get(team, (0, 0, 0))
            self.current[team] = (n+1, scored+(total+sign*margin)/2, allowed+(total-sign*margin)/2)
        self.points += total
        self.count += 2


def replay(games, y, state):
    """Quote a whole calendar day before incorporating any of its outcomes."""
    if (not games.index.equals(y.index) or not y.index.is_unique or games.empty
            or games[elo.FIELDS].isna().any().any()
            or not games.season.equals(y.season) or not games.game_date.equals(y.game_date)
            or not y.margin.gt(0).eq(y.home_win).all() or y.margin.eq(0).any()
            or not np.isfinite(y[["total", "margin"]].to_numpy(dtype=float)).all()
            or not y.total.gt(y.margin.abs()).all()):
        raise ValueError("Invalid replay inputs")
    frame = games[elo.FIELDS].join(y[["total", "margin"]])
    rows = {}
    for day, group in frame.groupby(pd.to_datetime(frame.game_date).dt.normalize(), sort=True):
        date = str(day.date())
        if date <= state.ratings.through or group.season.nunique() != 1:
            raise ValueError("Invalid replay boundary")
        state.start(group.season.iloc[0])
        pending = []
        for key, _, _, h, a, total, margin in group.itertuples(name=None):
            rows[key], p = state.quote(h, a)
            pending.append((h, a, float(total), float(margin), p))
        for args in pending:
            state.update(*args)
        state.ratings.through = date
    return pd.DataFrame.from_dict(rows, orient="index").loc[y.index].set_axis(y.index)


def prepare(root):
    x, y, fingerprint = lab.development(root)
    games, source = elo.development_games(root)
    if source != fingerprint or set(y.season) != set(lab.SEASONS):
        raise ValueError("Development source mismatch")
    state = History()
    extra = replay(games, y, state)
    trace = elo.replay(games, elo.Elo())
    np.testing.assert_allclose(extra.elo_gap, trace.home_elo-trace.away_elo, atol=1e-9, rtol=0)
    return x, y, fingerprint, extra, state


def base(target):
    return list(ridge.TOTAL_FEATURES if target == "total" else logistic.FEATURES)


def design(x, extra, target, variant):
    if variant not in PLAN[target][2] or not x.index.equals(extra.index):
        raise ValueError("Unknown variant or mismatched features")
    cols = [] if target == "total" else ["elo_gap"]
    if variant != "elo":
        cols += ["early5", "early10", "early20"]
        cols += ["league_level", "scoring_sum"] if target == "total" else ["strength_gap"]
    if variant == "matchup":
        cols += ["match_sum"] if target == "total" else ["match_gap", "offense_gap"]
    return x[base(target)].join(extra[cols], validate="one_to_one")


@dataclass
class Forecast:
    pipeline: object
    state: History
    target: str
    variant: str
    classes_ = (0, 1)

    def matrix(self, frame):
        if list(frame) != base(self.target)+elo.FIELDS or not frame.index.is_unique:
            raise ValueError("Expected registered pregame features and unique fixtures")
        self.state.ratings.predict_proba(frame[elo.FIELDS])
        state = deepcopy(self.state)
        state.start(frame.season.iloc[0])
        extra = pd.DataFrame([state.quote(h, a)[0] for h, a in
                              zip(frame.home_team_id, frame.away_team_id)], index=frame.index)
        return design(frame, extra, self.target, self.variant)

    def predict(self, frame):
        return self.pipeline.predict(self.matrix(frame))

    def predict_proba(self, frame):
        return self.pipeline.predict_proba(self.matrix(frame))


def after_selection(root, run, hx, hy, *, refit=False):
    """Only called by the existing gated evaluation and refit paths."""
    from season_refresh import PRIVATE
    saved = joblib.load(root / "artifacts/runs" / run["run_id"] / "model.joblib")
    games = elo.fixtures(pd.read_parquet(root / PRIVATE / "games.parquet"), hy)
    target, variant = saved.target, saved.variant
    mat = design(hx, replay(games, hy, saved.state), target, variant)
    if not refit:
        return lab.predict(saved.pipeline, target, mat)
    x, y, fingerprint, extra, _ = prepare(root)
    if fingerprint != run["dataset"]:
        raise ValueError("Development source changed")
    keep = hybrid.refit_index(y, hy, run["window"])
    train = pd.concat([design(x, extra, target, variant), mat]).loc[keep]
    labels = pd.concat([y[target], hy[target]]).loc[keep]
    if run.get("tuning_recipe"):
        from tuning_core import fit_weighted
        seasons = pd.concat([y.season, hy.season]).loc[keep]
        fitted = fit_weighted(clone(saved.pipeline), train, labels, seasons,
                              run["tuning_recipe"]["half_life"])
    else:
        fitted = clone(saved.pipeline).fit(train, labels)
    return Forecast(fitted, saved.state, target, variant)


def control(root, target, y, fingerprint):
    window, name, _ = PLAN[target]
    candidates = [r for r in lab.read(root / lab.MASTER)["runs"]
                  if r["target"] == target and r["name"] == name and r["window"] == window
                  and r["dataset"] == fingerprint]
    if not candidates:
        raise ValueError(f"Run Notebook 12 on this development export first: {name}")
    key = max(candidates, key=lambda r: r["created"])["run_id"]
    folder = root / "artifacts/runs" / key
    row = lab.read(folder / "run.json")
    if row["versions"] != lab.versions() or row["dataset"] != fingerprint or row["name"] != name:
        raise ValueError("Control environment or dataset changed")
    oof = pd.read_parquet(folder / "validation.parquet")
    windows.verify(root, key, oof)
    expected = pd.concat([y.loc[v, ["season", target]] for _, _, v in lab.splits(y, window)])
    pd.testing.assert_frame_equal(expected.rename(columns={target: "actual"}), oof[["season", "actual"]])
    if lab.metrics(target, oof.actual, oof.prediction) != row["pooled"]:
        raise ValueError("Control scores changed")
    return key, oof


def fit(data, target, variant, estimator):
    x, y, fingerprint, extra, state = data
    window = PLAN[target][0]
    if set(y.season) != set(lab.SEASONS) or state.ratings.season != lab.SEASONS[-1]:
        raise ValueError("Development only")
    matrix = design(x, extra, target, variant)
    fitted, oof, summary = lab._fit_verified(estimator, target, matrix, y, fingerprint, window)
    summary.update(protocol=PROTOCOL, variant=variant, model_columns=list(matrix),
                   features=base(target)+elo.FIELDS, through=state.ratings.through)
    return Forecast(fitted, state, target, variant), oof, summary


def persist(root, parent, model, oof, summary):
    name = f"cold-{model.target.replace('_', '-')}-{model.variant}-v1"
    for path in (root / "artifacts/runs").glob("*/run.json"):
        row = lab.read(path)
        if row["parent"] == parent and row["name"] == name and row["versions"] == lab.versions():
            if row["estimator"] != repr(model) or any(row[k] != v for k, v in summary.items()):
                raise ValueError("Cold-start run changed")
            key = row["run_id"]
            break
    else:
        key = lab.register(name, model, oof, summary, parent=parent, root=root)
    windows.verify(root, key, oof)
    return key


def compare(root, data, target, estimator):
    x, y, fingerprint, _, _ = data
    parent, ref = control(root, target, y, fingerprint)
    metric = windows.PRIMARY[target]
    pooled, seasonal, bands = [], [], []
    def score(frame):
        return lab.metrics(target, frame.actual, frame.prediction)
    for variant in ("control", *PLAN[target][2]):
        if variant == "control":
            key, oof = parent, ref
        else:
            model, oof, summary = fit(data, target, variant, estimator)
            pd.testing.assert_frame_equal(ref[["season", "actual"]], oof[["season", "actual"]])
            key = persist(root, parent, model, oof, summary)
        gains = []
        for season, group in oof.groupby("season"):
            gain = score(ref.loc[group.index])[metric] - score(group)[metric]
            gains.append(gain)
            seasonal.append(dict(variant=variant, season=season, gain=gain))
        for band, group in oof.groupby(logistic.history_band(x, oof.index), observed=True):
            bands.append(dict(variant=variant, history=band, games=len(group), **score(group)))
        pooled.append(dict(variant=variant, games=len(oof), **score(oof), run_id=key,
                           gain=score(ref)[metric]-score(oof)[metric], wins=sum(g > 0 for g in gains)))
    lab.rebuild(root)
    return pd.DataFrame(pooled).set_index("variant"), pd.DataFrame(seasonal), pd.DataFrame(bands)

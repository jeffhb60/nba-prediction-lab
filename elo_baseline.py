"""Sequential regular-season Elo. Scores enter the state only after a full date."""
from dataclasses import asdict, dataclass, field

import numpy as np
import pandas as pd

import experiments as lab
import home_benchmark as prior

NAME = "elo-v1"
FIELDS = ["season", "game_date", "home_team_id", "away_team_id"]


@dataclass(frozen=True)
class Settings:
    initial: float = 1500
    k: float = 20
    home: float = 65
    scale: float = 400
    regression: float = .25


@dataclass
class Elo:
    config: Settings = Settings()
    ratings: dict = field(default_factory=dict, repr=False)
    season: str = ""
    through: str = ""
    classes_ = (0, 1)

    def start(self, season):
        if self.season and season != self.season:
            year = int(self.season[:4]) + 1
            if season != f"{year}-{(year+1)%100:02}":
                raise ValueError("Expected the next consecutive season")
            c = self.config
            self.ratings = {t: c.initial + (r-c.initial)*(1-c.regression)
                            for t, r in self.ratings.items()}
        self.season = season

    def quote(self, home, away):
        if home == away or not all(isinstance(t, str) and t.strip() for t in (home, away)):
            raise ValueError("Invalid team pair")
        c = self.config
        h, a = (self.ratings.get(t, c.initial) for t in (home, away))
        p = 1 / (1 + 10 ** ((a-h-c.home)/c.scale))
        return h, a, p

    def predict_proba(self, frame):
        """Quote one future slate from a copy. No games or results are inferred."""
        if frame.empty or list(frame) != FIELDS or frame.isna().any().any():
            raise ValueError("Expected complete fixture fields")
        days = pd.to_datetime(frame.game_date).dt.normalize()
        if days.nunique() != 1 or frame.season.nunique() != 1 or str(days.iloc[0].date()) <= self.through:
            raise ValueError("Supply one date after the saved ratings cutoff")
        state = Elo(self.config, self.ratings.copy(), self.season, self.through)
        state.start(frame.season.iloc[0])
        if not set(frame.home_team_id).union(frame.away_team_id).issubset(self.ratings):
            raise ValueError("Unknown team ID. Verify canonical mappings.")
        p = np.array([state.quote(h, a)[2] for h, a in zip(frame.home_team_id, frame.away_team_id)])
        return np.column_stack((1-p, p))


def fixtures(games, labels):
    """Confirm identities, outcomes and calendar before joining canonical team keys."""
    g = games.set_index("game_id", verify_integrity=True)
    if not labels.index.is_unique or set(g.index) != set(labels.index):
        raise ValueError("Unmatched game IDs")
    g = g.loc[labels.index]
    if (not pd.to_datetime(g.game_date).dt.normalize().equals(labels.game_date)
            or not g.season_id.eq("nba:season:" + labels.season).fillna(False).all()
            or not g.game_type.eq("regular_season").fillna(False).all()
            or not (g.home_score - g.away_score).eq(labels.margin).fillna(False).all()
            or not labels.margin.gt(0).eq(labels.home_win).all()):
        raise ValueError("Source does not match audited labels")
    return labels[["season", "game_date", "home_win"]].join(g[FIELDS[2:]])


def development_games(root):
    _, y, fingerprint = lab.development(root)
    data = root / "data"
    manifest = data / "development-v1/manifest.json"
    meta = lab.read(manifest)
    if lab.digest(manifest) != fingerprint:
        raise ValueError("Development export changed")
    games = []
    for season in lab.SEASONS:
        folder = data / "hub-v1" / season
        source = folder / "manifest.json"
        path = folder / "games.parquet"
        if (lab.digest(source) != meta["sources"][season]
                or lab.digest(path) != lab.read(source)["games"]["sha256"]):
            raise ValueError(f"Changed game cache for {season}")
        games.append(fixtures(pd.read_parquet(path), y.loc[y.season == season]))
    return pd.concat(games, verify_integrity=True).loc[y.index], fingerprint


def replay(frame, state):
    if (frame.empty or not frame.index.is_unique or frame[FIELDS].isna().any().any()
            or not frame.home_win.isin([0, 1]).all()):
        raise ValueError("Invalid chronological input")
    history = []
    dates = pd.to_datetime(frame.game_date).dt.normalize()
    if dates.isna().any():
        raise ValueError("Missing game dates")
    for day, rows in frame.groupby(dates, sort=True):
        date = str(day.date())
        if date <= state.through or rows.season.nunique() != 1:
            raise ValueError("Invalid date boundary")
        state.start(rows.season.iloc[0])
        changes = {}
        for key, h, a, won in rows[["home_team_id", "away_team_id", "home_win"]].itertuples(name=None):
            rh, ra, p = state.quote(h, a)
            delta = state.config.k * (won - p)
            changes[h] = changes.get(h, 0.) + delta
            changes[a] = changes.get(a, 0.) - delta
            history.append((key, rh, ra, p))
        for team, delta in changes.items():
            state.ratings[team] = state.ratings.get(team, state.config.initial) + delta
        state.through = date
    trace = pd.DataFrame(history, columns=["id", "home_elo", "away_elo", "prediction"]).set_index("id")
    return frame.join(trace).rename(columns={"home_win": "actual"})


def train(frame, fingerprint, config=Settings()):
    if set(frame.season) != set(lab.SEASONS):
        raise ValueError("Expected development seasons only")
    state = Elo(config)
    trace = replay(frame, state)
    folds, parts = {}, []
    for season, train_ids, valid in lab.splits(frame):
        part = trace.loc[valid, ["season", "actual", "prediction", "home_elo", "away_elo"]]
        folds[season] = dict(train=len(train_ids), validation=len(valid),
                             metrics=lab.metrics("home_win", part.actual, part.prediction))
        parts.append(part)
    oof = pd.concat(parts, verify_integrity=True)
    summary = dict(target="home_win", dataset=fingerprint, feature_version=lab.VERSION,
                   features=FIELDS, folds=folds, training_seasons=list(lab.SEASONS), window=None,
                   protocol="elo-daily-v1", settings=asdict(config), through=state.through,
                   pooled=lab.metrics("home_win", oof.actual, oof.prediction))
    return state, oof, summary, trace


def reference(root, frame, oof, fingerprint):
    rows = lab.read(root / lab.MASTER)["runs"]
    matches = [r for r in rows if r["name"] == prior.NAME and r["dataset"] == fingerprint
               and r["target"] == "home_win" and r["stage"] == "base" and r["window"] is None]
    if not matches:
        raise ValueError("Run Notebook 07 on this development export first")
    row = max(matches, key=lambda r: r["created"])
    folder = root / "artifacts/runs" / row["run_id"]
    path = folder / "validation.parquet"
    if lab.digest(path) != lab.read(folder / "run.json")["predictions_sha256"]:
        raise ValueError("Baseline checksum mismatch")
    base = pd.read_parquet(path)
    prior.evaluate(frame, base, row)
    pd.testing.assert_frame_equal(base[["season", "actual"]], oof[["season", "actual"]])
    return row


def advance_holdout(root, run, labels, folder):
    """Used only by the explicit post-selection workflow."""
    import joblib
    state = joblib.load(root / "artifacts/runs" / run["run_id"] / "model.joblib")
    trace = replay(fixtures(pd.read_parquet(folder / "games.parquet"), labels), state)
    return state, trace.prediction.to_numpy()

"""Phase 4A: independent, prior-calendar-date features from frozen Hub inputs.

Quote a slate before observing any result or actual player participation.
These are retrospective source revisions, not historical publication records.
"""
from collections import defaultdict
from dataclasses import dataclass, field
from math import isfinite
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import pandas as pd

from nba_prediction_lab.data import research_data as hub
from nba_prediction_lab.features import research_integrity as integrity
from nba_prediction_lab.research import experiments as lab
from nba_prediction_lab.shared.paths import ROOT

VERSION = "matchup-advanced-v1"
STORE = Path("data/phase4a-v1")
WINDOWS = (5, 10, 20)
BASE_STATS = ("field_goals_made", "field_goals_attempted", "three_pointers_made",
              "free_throws_attempted", "offensive_rebounds", "defensive_rebounds",
              "turnovers", "points", "player_seconds")
RATES = (
    "efg", "ts", "tov_pct", "orb_pct", "drb_pct",
    "fta_rate", "possessions", "win_pct"
)
PLAYER = ("rotation_size", "minutes_hhi", "top3_points_share", "minutes_10plus")
HUB_MAP = {"efg": "effective_field_goal_pct", "ts": "true_shooting_pct",
           "tov_pct": "turnover_pct", "win_pct": "win_pct"}
# Explicit ordered allowlists; no numeric-dtype discovery, IDs or target columns.
TEAM_FIELDS = tuple(f"last{w}_{s}" for w in WINDOWS for s in RATES) + (
    "last3_margin", "last3_points", "last5_margin_sd", "last10_margin_sd",
    "last20_margin_sd", "last5_points_sd", "last10_points_sd", "last20_points_sd",
    "momentum_margin_5_20", "momentum_points_5_20")
PLAYER_FIELDS = tuple(f"last{w}_{s}" for w in (5, 10) for s in PLAYER)
MATCHUP_FIELDS = tuple(f"last{w}_{s}" for w in (5, 10) for s in ("allowed_efg", "opp_orb_pct"))

def sides(fields):
    return tuple(f"adv_{side}_{name}" for name in fields for side in ("home", "away", "diff"))

GROUPS = {
    "team": sides(TEAM_FIELDS),
    "player": sides(PLAYER_FIELDS),
    "matchup": tuple(
        f"adv_match{w}_{name}"
        for w in (5, 10)
        for name in (
            "home_efg_gap", "away_efg_gap",
            "home_orb_gap", "away_orb_gap"
        )
    ),
}
COLUMNS = tuple(c for group in GROUPS.values() for c in group)


def number(value):
    if pd.isna(value) or str(value).strip() == "":
        return np.nan
    value = float(value)
    if not isfinite(value) or value < 0:
        raise ValueError("Invalid nonnegative historical count")
    return value


def minutes(value):
    if isinstance(value, str) and ":" in value:
        m, s = value.split(":")
        sec = number(s)
        if not 0 <= sec < 60:
            raise ValueError("Invalid minutes")
        return number(m) + sec / 60
    return number(value)


def rotation(players, games, season, keys):
    """Only observed past team-game distributions, never infer active rosters."""
    if players.empty or not players.season.eq(season).fillna(False).all():
        raise ValueError("Invalid player partition")
    cols = ["canonical_game_id", "canonical_team_id", "PLAYER_ID", "MIN", "PTS"]
    groups = defaultdict(dict)
    for game, team, player, mins, pts in players[cols].itertuples(index=False, name=None):
        key = game, team
        if key not in keys or pd.isna(player) or not str(player).strip() or player in groups[key]:
            raise ValueError("Unmatched/duplicate player log")
        m = minutes(mins)
        groups[key][player] = (m, number(pts) if m > 0 else np.nan)
    if set(groups) != keys:
        raise ValueError("Incomplete player group coverage")
    ambiguous = integrity.ambiguous_groups(games, players)
    out = {}
    for key, values in groups.items():
        result = dict.fromkeys(PLAYER, np.nan)
        if key not in ambiguous and all(isfinite(m) for m, _ in values.values()):
            positive = [(m, p) for m, p in values.values() if m > 0]
            if positive:
                m, p = (np.array(a, dtype=float) for a in zip(*positive))
                result.update(rotation_size=float(len(m)), minutes_hhi=float(np.square(m/m.sum()).sum()),
                              minutes_10plus=float((m >= 10).sum()))
                if np.isfinite(p).all() and p.sum() > 0:
                    result["top3_points_share"] = float(np.sort(p)[-3:].sum() / p.sum())
        out[key] = result
    return out


def safe_ratio(n, d, scale=100.):
    return scale*n/d if isfinite(n) and isfinite(d) and d > 0 else np.nan


def game_observation(own, opp, players):
    """A completed-game observation. Nulls propagate rather than become zero."""
    a, b = ({k: number(row[k]) for k in BASE_STATS} for row in (own, opp))
    def poss(row):
        return row["field_goals_attempted"] + .44*row["free_throws_attempted"] - row["offensive_rebounds"] + row["turnovers"]
    p, q = poss(a), poss(b)
    shared = (p+q)/2 if p > 0 and q > 0 else np.nan
    return dict(a, **players, margin=a["points"]-b["points"],
                win=float(a["points"] > b["points"]), possessions=shared,
                # Equal, positive total player seconds; divide by 5 for game clock.
                elapsed_minutes=a["player_seconds"]/300 if a["player_seconds"] == b["player_seconds"] and a["player_seconds"] > 0 else np.nan,
                opp_fgm=b["field_goals_made"], opp_fg3m=b["three_pointers_made"],
                opp_fga=b["field_goals_attempted"], opp_orb=b["offensive_rebounds"],
                opp_drb=b["defensive_rebounds"])


def window_stats(rows, n):
    fields = RATES + ("allowed_efg", "opp_orb_pct", "margin", "points", "margin_sd", "points_sd") + PLAYER
    if len(rows) < n:
        return dict.fromkeys(fields, np.nan)
    recent = rows[-n:]
    def total(k):
        return sum(r[k] for r in recent)
    fgm, fga, fg3, fta, tov = (total(k) for k in ("field_goals_made", "field_goals_attempted",
                                "three_pointers_made", "free_throws_attempted", "turnovers"))
    orb, drb, o_orb, o_drb = (total(k) for k in ("offensive_rebounds", "defensive_rebounds", "opp_orb", "opp_drb"))
    pts, pos = total("points"), total("possessions")
    return dict(efg=safe_ratio(fgm+.5*fg3, fga), ts=safe_ratio(pts, 2*(fga+.44*fta)),
                tov_pct=safe_ratio(tov, fga+.44*fta+tov), orb_pct=safe_ratio(orb, orb+o_drb),
                drb_pct=safe_ratio(drb, drb+o_orb), fta_rate=safe_ratio(fta, fga),
                possessions=pos/n,
                win_pct=100*total("win")/n,
                allowed_efg=safe_ratio(total("opp_fgm")+.5*total("opp_fg3m"), total("opp_fga")),
                opp_orb_pct=safe_ratio(o_orb, o_orb+drb), margin=total("margin")/n, points=pts/n,
                margin_sd=float(np.std([r["margin"] for r in recent], ddof=0)),
                points_sd=float(np.std([r["points"] for r in recent], ddof=0)),
                **{k: total(k)/n for k in PLAYER})


def profile(history):
    values = {f"last{n}_{k}": v for n in (3, *WINDOWS)
              for k, v in window_stats(history, n).items()}
    for k in ("margin", "points"):
        values[f"momentum_{k}_5_20"] = values[f"last5_{k}"]-values[f"last20_{k}"]
    return values


@dataclass
class History:
    """One season/scope. Only quote from observations on earlier calendar dates."""
    teams: dict = field(default_factory=lambda: defaultdict(list))
    through: pd.Timestamp | None = None

    def quote(self, day, home, away):
        day = pd.Timestamp(day).normalize()
        if pd.isna(day) or home == away or (self.through is not None and day <= self.through):
            raise ValueError("Invalid pregame date or teams")
        h, a = (profile(self.teams.get(t, [])) for t in (home, away))
        out = {}
        for group in (TEAM_FIELDS, PLAYER_FIELDS):
            for k in group:
                out.update({f"adv_home_{k}": h[k], f"adv_away_{k}": a[k],
                            f"adv_diff_{k}": h[k]-a[k]})
        for w in (5, 10):
            p = f"last{w}_"
            vals = (
                h[p + "efg"] - a[p + "allowed_efg"],
                a[p + "efg"] - h[p + "allowed_efg"],
                h[p + "orb_pct"] - a[p + "opp_orb_pct"],
                a[p + "orb_pct"] - h[p + "opp_orb_pct"]
            )
            out.update(zip(
                (f"adv_match{w}_{n}" for n in (
                    "home_efg_gap", "away_efg_gap",
                    "home_orb_gap", "away_orb_gap"
                )),
                vals
            ))
        return out

    def observe(self, day, pending):
        day = pd.Timestamp(day).normalize()
        if pd.isna(day) or (self.through is not None and day <= self.through):
            raise ValueError("Observation must be a new date")
        for team, row in pending.items():
            self.teams[team].append(row)
        self.through = day


def build(games, boxes, players, season):
    """Reconstruct from frozen canonical games and raw completed box/log rows."""
    # print(f"\nPace diagnostics: {season}")
    # print(boxes["player_seconds"].describe())
    # print("Missing:", boxes["player_seconds"].isna().sum())
    # print("Total:", len(boxes))
    # print(boxes[["game_id", "team_id", "player_seconds"]].head(10))
    if season not in hub.SEASONS:
        raise ValueError("Development seasons only")
    if games.empty or games.game_id.duplicated().any() or not games.season_id.eq("nba:season:"+season).fillna(False).all() or not games.game_type.eq("regular_season").fillna(False).all():
        raise ValueError("Invalid game scope")
    g = games.assign(day=pd.to_datetime(games.game_date, errors="raise").dt.normalize())
    if g.day.isna().any():
        raise ValueError("Missing date")
    keys = {(r.game_id, t) for r in g.itertuples() for t in (r.home_team_id, r.away_team_id)}
    if len(keys) != 2*len(g) or any(not isinstance(t, str) or not t for _, t in keys):
        raise ValueError("Invalid team identities")
    b = boxes.set_index(["game_id", "team_id"], verify_integrity=True)
    if set(b.index) != keys:
        raise ValueError("Invalid team box-score coverage")
    player = rotation(players, g, season, keys)
    b = b[list(BASE_STATS)].to_dict("index")
    state, quotes = History(), {}
    for day, slate in g.groupby("day", sort=True):
        pending = {}
        for r in slate.itertuples():
            h, a = r.home_team_id, r.away_team_id
            if h in pending or a in pending:
                raise ValueError("Ambiguous same-date team games")
            quotes[r.game_id] = state.quote(day, h, a)
            hb, ab = b[r.game_id, h], b[r.game_id, a]
            if (hb["points"], ab["points"]) != (r.home_score, r.away_score) or not isfinite(float(r.home_score)) or not isfinite(float(r.away_score)) or r.home_score == r.away_score:
                raise ValueError("Inconsistent completed scores")
            pending[h] = game_observation(hb, ab, player[r.game_id, h])
            pending[a] = game_observation(ab, hb, player[r.game_id, a])
        state.observe(day, pending)
    return pd.DataFrame.from_dict(quotes, orient="index").reindex(columns=COLUMNS).rename_axis("game_id")


def crosscheck(games, features, x):
    """Independently match known Hub rate definitions (six decimal precision)."""
    f = features.set_index(["canonical_game_id", "canonical_team_id"], verify_integrity=True)
    g = games.set_index("game_id").loc[x.index]
    for side in ("home", "away"):
        idx = pd.MultiIndex.from_arrays([g.index, g[side+"_team_id"]])
        for w in WINDOWS:
            for key, name in HUB_MAP.items():
                col = f"last{w}_{name}"
                expected = x[f"adv_{side}_last{w}_{key}"].to_numpy(float)
                actual = f.loc[idx, col].to_numpy(dtype=float, na_value=np.nan)
                if not np.isclose(actual, expected, atol=0.0000011, rtol=0., equal_nan=True).all():
                    raise ValueError(f"Independent Hub rate mismatch: {side} {col}")


def coverage(x):
    return {c: dict(non_null=int(x[c].count()), missing=int(x[c].isna().sum())) for c in x}


def source_context(root):
    """Verify every frozen source hash against the original Phase 3 audit."""
    from nba_prediction_lab.reproducibility.rebuild import frozen_inputs
    _, _, fp = lab.development(root)
    return dict(development=fp, inputs={p: integrity.digest(root/p) for p in frozen_inputs(root)},
                code=integrity.digest(Path(__file__)), versions=lab.versions())


def prepare(root=ROOT):
    # All inputs are existing immutable regular-season development exports.
    root = Path(root)
    base, y, fp = lab.development(root)
    context = source_context(root)
    frames, season_coverage = [], {}
    for season in hub.SEASONS:
        g, f = hub.read_season(root/"data/hub-v1"/season, season)
        boxes, players, _ = integrity.raw_inputs(season, root=root/"data/integrity-v1")
        x = build(g, boxes, players, season)
        crosscheck(g, f, x)
        # Independent prefix replay excludes every later observation; compare both
        # cutoff-date and preceding predictions, including actual player logs.
        dates = pd.to_datetime(g.game_date).dt.normalize()
        cutoff = sorted(dates.unique())[len(dates.unique())//2]
        earlier = g.loc[dates <= cutoff]
        ids = set(earlier.game_id)
        prefix = build(earlier, boxes[boxes.game_id.isin(ids)],
                       players[players.canonical_game_id.isin(ids)], season)
        pd.testing.assert_frame_equal(x.loc[prefix.index], prefix, check_exact=True)
        season_coverage[season] = dict(rows=len(x), prefix_through=str(pd.Timestamp(cutoff).date()),
                                       features=coverage(x))
        frames.append(x)
        print(season, len(x), "games: Hub rate and prefix checks passed", flush=True)
    x = pd.concat(frames, verify_integrity=True)
    if set(x.index) != set(y.index) or set(x.columns) & (set(base.columns)|set(y.columns)) or fp != context["development"]:
        raise ValueError("Advanced dataset alignment or schema mismatch")
    x = x.loc[y.index].set_axis(y.index)
    infinite = x.columns[
        np.isinf(x.to_numpy(float)).any(axis=0)
    ].tolist()

    all_missing = x.columns[
        x.isna().all()
    ].tolist()

    if infinite or all_missing:
        raise ValueError(
            f"Advanced predictor validation failed:\n"
            f"Infinite predictors: {infinite}\n"
            f"Entirely missing predictors: {all_missing}"
        )
    if source_context(root) != context:
        raise ValueError("Frozen inputs changed during build")
    return x, dict(version=VERSION, context=context, groups={k:list(v) for k,v in GROUPS.items()},
                   columns=list(x), rows=len(x), scope="retrospective_development_only",
                   seasons=season_coverage, coverage=coverage(x), audit="REPLAY_MATCH",
                   limitations=["Source revisions are retrospective, not observed publication times.",
                                "Player features are past team-game summaries, not current rosters."])


def load(root=ROOT, *, context=None):
    folder = root/STORE
    meta = lab.read(folder/"manifest.json")
    if (meta["version"] != VERSION or meta["scope"] != "retrospective_development_only"
            or meta["audit"] != "REPLAY_MATCH" or meta["context"] != (context or source_context(root))
            or meta["columns"] != list(COLUMNS) or meta["groups"] != {k:list(v) for k,v in GROUPS.items()}
            or integrity.digest(folder/"predictors.parquet") != meta["sha256"]):
        raise ValueError("Phase 4A feature artifact does not match verified inputs")
    x = pd.read_parquet(folder/"predictors.parquet")
    if (list(x) != list(COLUMNS) or not x.index.is_unique or len(x) != meta["rows"]
            or np.isinf(x.to_numpy(float)).any() or coverage(x) != meta["coverage"]):
        raise ValueError("Invalid advanced predictor export")
    return x, meta


def export(root=ROOT):
    folder = root/STORE
    if folder.exists():
        return load(root)[1]
    x, meta = prepare(root)
    folder.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=folder.parent) as tmp:
        stage = Path(tmp)/"dataset"
        stage.mkdir()
        x.to_parquet(stage/"predictors.parquet")
        meta["sha256"] = integrity.digest(stage/"predictors.parquet")
        lab.write(stage/"manifest.json", meta)
        stage.rename(folder)
    return load(root, context=meta["context"])[1]

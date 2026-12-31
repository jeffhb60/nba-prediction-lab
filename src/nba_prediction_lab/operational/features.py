"""Build prospective matchup-v1 predictors from audited earlier-date outcomes.

No placeholder scores, future player membership, target feature rows or
retrospective predictions enter the forecast. The original Phase 3 modules
are deliberately unchanged (they are included in model lineage checks).
"""
from collections import defaultdict
from copy import deepcopy

import numpy as np
import pandas as pd

from nba_prediction_lab.monitoring import current_season as current
from nba_prediction_lab.features import research_integrity as ri
from . import contract as c


def past_games(schedule, cutoff):
    """Independent schedule inventory must agree with all earlier game logs."""
    past = {}
    for key, row in schedule.items():
        if row["game_date"] >= cutoff:
            continue
        if row["status"] == "final":
            past[key] = row
        elif row["status"] not in {"cancelled", "postponed"}:
            raise c.Blocked("Prior-date game not resolved: " + key)
    return past


def prior_only(raw, cutoff):
    """Isolate prior dates before auditing coverage across mutable exports."""
    boundary = pd.Timestamp(cutoff)
    raw = {k:v.copy() for k,v in raw.items()}
    n = raw["regular-team-games"]
    # Native date is required for team logs; never silently assign unknown dates.
    nd = current.dates(n.GAME_DATE)
    by_game = pd.DataFrame({"game":n.GAME_ID, "date":nd}).drop_duplicates()
    if by_game.game.duplicated().any():
        raise c.Blocked("Native team game dates disagree")
    mapping = by_game.set_index("game").date
    raw["regular-team-games"] = n.loc[nd < boundary].copy()
    f = raw["team-features"]
    raw["team-features"] = f.loc[current.dates(f.game_date) < boundary].copy()
    p = raw["regular-player-games"]
    known = p.GAME_ID.map(mapping)
    explicit = (pd.to_datetime(p.GAME_DATE, errors="raise").dt.normalize()
                if "GAME_DATE" in p else pd.Series(pd.NaT,index=p.index))
    if explicit.dt.tz is not None or (known.notna() & explicit.notna() & known.ne(explicit)).any():
        raise c.Blocked("Player log date disagrees with team calendar")
    dates = known.fillna(explicit)
    if dates.isna().any():
        raise c.Blocked("Player log date is unknown")
    raw["regular-player-games"] = p.loc[dates < boundary].copy()
    return raw


def audited(raw, cutoff, columns, schedule=None):
    raw = prior_only(raw, cutoff)
    x, y, games, audit = current.prepare_frames(raw, cutoff, columns)
    # current.prepare_frames normalizes native IDs on copies. Repeat only the
    # normalization necessary for a strictly prior-date source reconstruction.
    n = raw["regular-team-games"].copy()
    n["canonical_game_id"] = "nba:game:" + n.GAME_ID
    n = current.operational_rows(n, pd.Timestamp(cutoff))
    g, boxes = current.operational_games(n)
    g["game_date"] = current.dates(g.game_date)
    p = raw["regular-player-games"].copy()
    p["canonical_game_id"] = "nba:game:" + p.GAME_ID
    p = p.loc[p.canonical_game_id.isin(g.game_id)].copy()
    if set(g.game_id) != set(y.index):
        raise c.Blocked("Audited history changed")
    if schedule is not None:
        expected = past_games(schedule, cutoff)
        if set(expected) != set(g.game_id):
            raise c.Blocked("Prior-date schedule/log coverage mismatch")
        for r in g.to_dict("records"):
            s = expected[r["game_id"]]
            if (str(r["game_date"].date()) != s["game_date"]
                    or any(r[k] != s[k] for k in ("home_team_id", "away_team_id", "home_score", "away_score"))
                    or (s["neutral_site"] != (not pd.isna(r["neutral_site"]) and bool(r["neutral_site"])))):
                raise c.Blocked("Prior-date schedule/log identity, score or venue mismatch: " + r["game_id"])
    return x, y, games, audit, g, boxes, p


def histories(games, boxes, players):
    """Reconstruct the same previous-game records used by the independent audit."""
    keys = {(r.game_id, team) for r in games.itertuples()
            for team in (r.home_team_id, r.away_team_id)}
    logs = ri.composition(players, c.LIVE, keys)
    for key in ri.ambiguous_groups(games, players):
        logs[key] = None
    b = boxes.set_index(["game_id", "team_id"], verify_integrity=True)
    if set(b.index) != keys:
        raise c.Blocked("Invalid audited box coverage")
    box = b.astype(object).where(b.notna(), None).to_dict("index")
    history = defaultdict(list)
    total = count = 0
    for day, slate in games.groupby("game_date", sort=True):
        pending = {}
        for r in slate.itertuples():
            home, away = r.home_team_id, r.away_team_id
            h, a = box[r.game_id, home], box[r.game_id, away]
            poss = sum(v["field_goals_attempted"] + .44*v["free_throws_attempted"]
                       - v["offensive_rebounds"] + v["turnovers"] for v in (h, a)) / 2
            for team, opp in ((home, away), (away, home)):
                if team in pending:
                    raise c.Blocked("Ambiguous historical team date")
                key = r.game_id, team
                margin = box[key]["points"] - box[r.game_id, opp]["points"]
                strength = ri.mean(history[opp], "margin", 10)
                pending[team] = dict(box[key], date=day, players=logs[key],
                    against=box[r.game_id, opp]["points"], margin=margin, poss=poss,
                    adjusted_margin=None if strength is None else margin + strength)
        for team, row in pending.items():
            history[team].append(row)
            total += row["points"]
            count += 1
    return history, total/count if count else np.nan


def design(slate, history, league, columns):
    """Use the existing independently audited predictor definition, not labels."""
    if not slate:
        raise c.Blocked("Empty prospective slate")
    fixtures = pd.DataFrame(slate).set_index("game_id", verify_integrity=True)
    fixtures["game_date"] = pd.to_datetime(fixtures.game_date, errors="raise")
    if fixtures.game_date.nunique() != 1:
        raise c.Blocked("One calendar date per slate")
    expected = {}
    for gid, r in fixtures.iterrows():
        for side, opp in (("home", "away"), ("away", "home")):
            team, opponent = r[side+"_team_id"], r[opp+"_team_id"]
            h, o = history.get(team, []), history.get(opponent, [])
            if any(v["date"] >= r.game_date for v in h+o):
                raise c.Blocked("Same-day or future history")
            expected[gid, team] = ri.profile(h, o, r.game_date)
    profiles = pd.DataFrame.from_dict(expected, orient="index").astype(float).round(6)
    x = ri.matchup(fixtures.reset_index(), profiles, pd.Series(league, index=fixtures.index, dtype=float))
    if set(x) != set(columns) | {"neutral_site"} or len(columns) != len(set(columns)):
        raise c.Blocked("Candidate predictor schema differs from audited Phase 3 recipe")
    x = x.loc[:, columns]
    if np.isinf(x.to_numpy(float)).any():
        raise c.Blocked("Nonfinite feature")
    games = fixtures.loc[:, current.prod.cold.elo.FIELDS]
    return x, games


def prepare(raw, cutoff, package, schedule):
    x, y, prior, audit, g, boxes, players = audited(raw, cutoff, package["features"], schedule)
    history, league = histories(g, boxes, players)
    state = deepcopy(package["state"])
    if "original_state" in package:
        # Reconstruct the included prefix from the independently audited history.
        # Refuse corrected training-era outcomes rather than double-counting.
        included = prior.index[prior.game_date.dt.strftime("%Y-%m-%d") <= state.ratings.through]
        rebuilt = deepcopy(package["original_state"])
        if not len(included):
            raise c.Blocked("Missing candidate training history")
        current.prod.cold.replay(prior.loc[included], y.loc[included], rebuilt)
        if rebuilt != state:
            raise c.Blocked("Candidate training history differs from audited prefix")
        remaining = prior.index[~prior.index.isin(included)]
        if len(remaining):
            current.prod.cold.replay(prior.loc[remaining], y.loc[remaining], state)
    else:
        current.prod.cold.replay(prior, y, state)
    return dict(package, state=state), history, league, audit

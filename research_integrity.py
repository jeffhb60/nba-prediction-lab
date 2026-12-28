"""Independent historical replay for matchup-v1. Network only with --fetch."""
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path
import json
from tempfile import TemporaryDirectory

from research_data import CACHE, SEASONS, Hub, read_season

RAW = CACHE.parent / "integrity-v1"
OUTPUT = CACHE.parent / "integrity-report.json"
TABLES = ("team-box-scores", "regular-player-games")
WINDOWS = (5, 10, 20)
COUNTS = ("points", "margin", "assists", "blocks", "turnovers", "steals", "adjusted_margin")
BASE = {
    "history_games": "Earlier games this season",
    "rest_days": "Calendar gap less one day",
    "days_since_previous_game": "Calendar gap since previous game",
    "back_to_back": "One-day gap",
    "games_previous_7_days": "Games in preceding seven calendar days",
    "games_previous_14_days": "Games in preceding fourteen calendar days",
    "opponent_last10_margin": "Today's opponent mean margin over ten earlier games",
    "previous_two_games_player_overlap": "Positive-minute players common to last two games",
    "previous_top5_minutes_share": "Five largest minutes divided by previous team minutes",
}


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def raw_inputs(season, hub=None, root=RAW):
    import pandas as pd
    if season not in SEASONS:
        raise ValueError("Outside development seasons")
    folder = root / season
    if not folder.exists():
        if hub is None:
            raise FileNotFoundError(f"{season}: first run research_integrity.py --fetch")
        root.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=root) as tmp:
            stage = Path(tmp) / season
            stage.mkdir()
            hashes = {}
            for table in TABLES:
                path = stage / (table + ".parquet")
                path.write_bytes(hub.integrity_export(table, season))
                hashes[table] = digest(path)
            (stage / "manifest.json").write_text(json.dumps(hashes))
            stage.rename(folder)
    hashes = json.loads((folder / "manifest.json").read_text())
    frames = []
    for table in TABLES:
        path = folder / (table + ".parquet")
        if digest(path) != hashes[table]:
            raise ValueError(f"{season} {table} checksum mismatch")
        frames.append(pd.read_parquet(path))
    return *frames, hashes


def composition(players, season, keys):
    import pandas as pd
    if players.empty or not players.season.eq(season).fillna(False).all():
        raise ValueError("Invalid player partition")
    result = defaultdict(dict)
    for game, team, player, minutes in players[
        ["canonical_game_id", "canonical_team_id", "PLAYER_ID", "MIN"]
    ].itertuples(index=False, name=None):
        key = game, team
        if key not in keys or pd.isna(player) or player in result[key]:
            raise ValueError(f"Unmatched or duplicate player log {key}")
        if pd.isna(minutes) or str(minutes).strip() == "":
            value = None
        elif ":" in str(minutes):
            m, s = str(minutes).split(":")
            value = int(m) + float(s) / 60
        else:
            value = float(minutes)
        result[key][player] = value
    if set(result) != keys:
        raise ValueError("Missing player groups")
    return {k: None if None in v.values() else {p: m for p, m in v.items() if m > 0}
            for k, v in result.items()}


def mean(rows, stat, n):
    values = [r[stat] for r in rows[-n:]]
    return sum(values) / n if len(values) == n and None not in values else None


def profile(history, opponent, date):
    prev = history[-1]["players"] if history else None
    older = history[-2]["players"] if len(history) >= 2 else None
    gap = (date - history[-1]["date"]).days if history else None
    out = dict(history_games=len(history), days_since_previous_game=gap,
               rest_days=gap - 1 if gap else None, back_to_back=int(gap == 1) if gap else None,
               opponent_last10_margin=mean(opponent, "margin", 10),
               previous_two_games_player_overlap=len(prev.keys() & older.keys())
               if prev and older else None,
               previous_top5_minutes_share=sum(sorted(prev.values())[-5:])/sum(prev.values())
               if prev else None)
    for days in (7, 14):
        out[f"games_previous_{days}_days"] = sum(
            (date - r["date"]).days <= days for r in history)
    for w in WINDOWS:
        prefix = f"last{w}_"
        out[prefix + "games"] = min(w, len(history))
        for stat in COUNTS:
            out[prefix + stat] = mean(history, stat, w)
        poss = mean(history, "poss", w)
        for stat, field in (("offensive", "points"), ("defensive", "against"), ("net", "margin")):
            out[prefix + stat + "_rating"] = 100 * mean(history, field, w) / poss if poss else None
    return out


def ambiguous_groups(games, players):
    """Find player logs in distinct games on the same date, independent of Hub values."""
    import pandas as pd
    dates = pd.to_datetime(games.set_index("game_id").game_date).dt.normalize()
    rows = players[["canonical_game_id", "canonical_team_id", "PLAYER_ID"]].copy()
    rows["day"] = rows.canonical_game_id.map(dates)
    if rows.day.isna().any():
        raise ValueError("Player log without a game date")
    multiple = rows.groupby(["day", "PLAYER_ID"]).canonical_game_id.transform("nunique") > 1
    return set(zip(rows.loc[multiple, "canonical_game_id"], rows.loc[multiple, "canonical_team_id"]))


def replay(games, boxes, players, season, *, holdout=False, live=False):
    import pandas as pd
    if (holdout and live) or season not in (("2026-27",) if live else ("2025-26",) if holdout else SEASONS):
        raise ValueError("Outside development seasons")
    g = games.assign(day=pd.to_datetime(games.game_date).dt.normalize())
    keys = {(r.game_id, team) for r in g.itertuples() for team in (r.home_team_id, r.away_team_id)}
    b = boxes.set_index(["game_id", "team_id"], verify_integrity=True)
    if set(b.index) != keys or len(keys) != 2 * len(g) or g.day.isna().any():
        raise ValueError("Invalid game or box-score coverage")
    logs = composition(players, season, keys)
    # Ambiguous player membership makes the entire prior composition unavailable.
    # Propagate only through the one- and two-game dependencies in profile().
    for key in ambiguous_groups(games, players):
        logs[key] = None
    box = b.astype(object).where(b.notna(), None).to_dict("index")
    hist, expected, league = defaultdict(list), {}, {}
    total = count = 0
    for day, group in g.groupby("day", sort=True):
        pending = {}
        for r in group.itertuples():
            game = r.game_id
            league[game] = total / count if count else None
            home, away = r.home_team_id, r.away_team_id
            h, a = box[game, home], box[game, away]
            if (h["points"], a["points"]) != (r.home_score, r.away_score):
                raise ValueError(f"Score mismatch {game}")
            components = [[row[k] for k in ("field_goals_attempted", "free_throws_attempted",
                           "offensive_rebounds", "turnovers")] for row in (h, a)]
            poss = None if any(None in v for v in components) else sum(
                fg + .44*ft - reb + tov for fg, ft, reb, tov in components) / 2
            for team, opp in ((home, away), (away, home)):
                if team in pending:
                    raise ValueError(f"Ambiguous team date {day} {team}")
                key = game, team
                profile_row = profile(hist[team], hist[opp], day)
                expected[key] = profile_row
                strength = profile_row["opponent_last10_margin"]
                against = box[game, opp]["points"]
                margin = box[key]["points"] - against
                pending[team] = dict(box[key], date=day, players=logs[key], against=against,
                                     margin=margin, poss=poss,
                                     adjusted_margin=None if strength is None else margin + strength)
        for team, row in pending.items():
            hist[team].append(row)
            total += row["points"]
            count += 1
    return pd.DataFrame.from_dict(expected, orient="index"), pd.Series(league, dtype=float)


def compare(actual, expected, tolerance=0.0000011):
    import numpy as np
    if not actual.index.is_unique or set(actual.index) != set(expected.index):
        raise ValueError("Replay key mismatch")
    observed = actual.loc[expected.index, expected.columns]
    bad = ~np.isclose(observed.to_numpy(dtype=float, na_value=np.nan),
                      expected.to_numpy(dtype=float, na_value=np.nan),
                      rtol=0, atol=tolerance, equal_nan=True)
    return {name: int(n) for name, n in zip(expected.columns, bad.sum(axis=0)) if n}


def dictionary():
    definitions = dict(BASE)
    for w in WINDOWS:
        for stat in COUNTS + ("offensive_rating", "defensive_rating", "net_rating"):
            definitions[f"last{w}_{stat}"] = f"Prior {w} games, " + (
                stat + " per 100 shared possessions" if stat.endswith("rating") else
                "mean margin plus historical opponent strength per game" if stat == "adjusted_margin"
                else "mean " + stat)
    result = {s+"_"+k: label+" "+v for k, v in definitions.items()
              for s, label in (("home", "Home"), ("away", "Away"), ("diff", "Home minus away"))}
    for w in WINDOWS:
        for side in ("home", "away"):
            result[f"cross{w}_{side}"] = f"{side} offense minus opponent defense, prior {w}"
            result[f"{side}_last{w}_points_era_relative"] = (
                f"{side} mean points over {w} minus prior league points")
    result.update(prior_league_points="Season mean team score through preceding dates",
                  neutral_site="Hub venue flag, null is unknown. Exclude pending venue verification.")
    return result


def matchup(games, replayed, league):
    import pandas as pd
    g = games.set_index("game_id")
    values = {}
    for side in ("home", "away"):
        idx = pd.MultiIndex.from_arrays([g.index, g[side+"_team_id"]])
        frame = replayed.loc[idx].copy()
        frame.index = g.index
        for name in frame:
            if name not in {f"last{w}_games" for w in WINDOWS}:
                values[side+"_"+name] = frame[name]
    for name in list(values):
        if name.startswith("home_"):
            field = name[5:]
            values["diff_"+field] = values[name] - values["away_"+field]
    for w in WINDOWS:
        for side, opp in (("home", "away"), ("away", "home")):
            base = f"{side}_last{w}_"
            values[f"cross{w}_{side}"] = (values[base+"offensive_rating"]
                                         - values[f"{opp}_last{w}_defensive_rating"])
            values[base+"points_era_relative"] = values[base+"points"] - league
    values["prior_league_points"] = league
    values["neutral_site"] = g.neutral_site.astype("Float64")
    return pd.DataFrame(values)


def audit_season(g, f, boxes, players, season, x, *, holdout=False, live=False):
    import pandas as pd
    from research_dataset import audit_timing
    from research_features import build_season
    audit_timing(g, f)
    built, labels = build_season(g, f, season, holdout=holdout, live=live)
    pd.testing.assert_frame_equal(x.loc[built.index], built, check_dtype=False, check_exact=True)
    expected, league = replay(g, boxes, players, season, holdout=holdout, live=live)
    actual = f.set_index(["canonical_game_id", "canonical_team_id"])
    issues = compare(actual, expected)
    predicted = matchup(g, expected, league)
    differences = compare(built, predicted, 0.0000021)
    # Change scores on the cutoff date and later, leaving the Hub snapshot fixed.
    cutoff = sorted(labels.game_date.unique())[labels.game_date.nunique() // 2]
    changed = g.copy()
    mask = pd.to_datetime(g.game_date).dt.normalize() >= cutoff
    changed.loc[mask, ["home_score", "away_score"]] += 1
    alternate, _ = build_season(changed, f, season, holdout=holdout, live=live)
    through = labels.index[labels.game_date <= cutoff]
    pd.testing.assert_frame_equal(built.loc[through], alternate.loc[through], check_exact=True)
    venue = built.neutral_site
    ambiguous = ambiguous_groups(g, players)
    return dict(rows=len(g), hub_mismatches=issues,
                ambiguous_team_games=sorted(ambiguous), predictor_mismatches=differences,
                missing={k: int(v) for k, v in built.isna().sum().items()},
                unexpected_missing={k: int(v) for k, v in
                                    (built.isna() & predicted.notna()).sum().items() if v},
                venue=dict(unknown=int(venue.isna().sum()), neutral=int(venue.eq(1).sum()),
                           non_neutral=int(venue.eq(0).sum())),
                perturbation_through=str(pd.Timestamp(cutoff).date()))


def run(fetch=False, cache=CACHE, raw=RAW, output=OUTPUT):
    import pandas as pd
    from research_features import VERSION
    folder = cache.parent / "development-v1"
    manifest = json.loads((folder / "manifest.json").read_text())
    if (set(manifest["sources"]) != set(SEASONS) or manifest["feature_version"] != VERSION
            or manifest["locked_season"] != "2025-26"):
        raise ValueError("Unexpected development scope or version")
    for name in ("predictors", "labels"):
        if digest(folder / (name+".parquet")) != manifest[name+"_sha256"]:
            raise ValueError(f"Changed {name} export")
    x = pd.read_parquet(folder / "predictors.parquet")
    if (not x.index.is_unique or len(x) != manifest["rows"] or list(x) != manifest["columns"]
            or set(x) != set(dictionary())):
        raise ValueError("Unexpected predictor schema or coverage")
    hub = Hub() if fetch else None
    results, seen = {}, set()
    for season in SEASONS:
        if digest(cache / season / "manifest.json") != manifest["sources"][season]:
            raise ValueError(f"{season} source revision changed")
        g, f = read_season(cache / season, season)
        if seen.intersection(g.game_id):
            raise ValueError("Duplicate game across seasons")
        seen.update(g.game_id)
        boxes, players, hashes = raw_inputs(season, hub, raw)
        result = audit_season(g, f, boxes, players, season, x)
        results[season] = dict(result, raw_hashes=hashes)
        print(season, result["hub_mismatches"], result["predictor_mismatches"], flush=True)
    if seen != set(x.index):
        raise ValueError("Export coverage mismatch")
    issues = Counter()
    for result in results.values():
        issues.update(result["hub_mismatches"])
        issues.update(result["predictor_mismatches"])
    report = dict(version="integrity-v1", feature_version=VERSION,
                  dataset_manifest_sha256=digest(folder / "manifest.json"),
                  status="REVIEW" if issues else "REPLAY_MATCH",
                  mismatches=dict(issues), seasons=results, definitions=dictionary(),
                  limitations=["Venue nulls remain unknown. Exclude neutral_site pending review.",
                               "Retrospective replay cannot establish historical publication times.",
                               "Keep missing values. Fit preprocessing inside each training fold."])
    temp = output.with_suffix(".tmp")
    temp.write_text(json.dumps(report, indent=2), encoding="utf-8")
    temp.replace(output)
    return report


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", action="store_true", help="Cache missing audit inputs via Hub")
    report = run(parser.parse_args().fetch)
    print(report["status"], OUTPUT)
    if report["mismatches"]:
        raise SystemExit(1)

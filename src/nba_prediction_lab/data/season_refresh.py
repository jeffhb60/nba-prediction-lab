"""Phase 3.1B. Cache audited holdout separately and capture live coverage."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

import pandas as pd

from nba_prediction_lab.research import experiments as lab
from nba_prediction_lab.data.hub_config import ROOT, CheckError
from nba_prediction_lab.data.research_data import Hub
from nba_prediction_lab.data.research_dataset import LOCKED
from nba_prediction_lab.features.research_features import build_season
from nba_prediction_lab.features.research_integrity import audit_season, digest

LIVE = "2026-27"

# Official designation is separate from physical home-court advantage.
# https://www.nba.com/game/den-vs-ind-0022600189
# https://www.nba.com/pacers/news/pacers-thrilled-to-be-part-of-international-showcase-in-mexico-city
# Native game ID -> calendar date, designated home team ID, away team ID
NEUTRAL_GAMES = {
    "0022600189": ("2026-11-07", "1610612754", "1610612743"),  # IND vs DEN, Mexico City
}

HISTORY = ("games", "team-features", "team-box-scores", "regular-player-games")
SCHEDULES = ("schedule", "regular-schedule", "game-schedule", "scheduled-games")
PRIVATE = Path("data/holdout-v1") / LOCKED


def now():
    return datetime.now(timezone.utc).isoformat()


def download(hub, table, season, folder):
    path = folder / (table + ".parquet")
    path.write_bytes(hub.refresh_export(table, season))
    df = pd.read_parquet(path)
    if list(df) != [field[0] for field in hub.schemas[table]]:
        raise ValueError(f"Registry schema mismatch for {table}")
    return df


def checksums(folder):
    return {p.name: digest(p) for p in folder.glob("*.parquet")}


def verify(folder, fingerprint):
    report = lab.read(folder / "manifest.json")
    required = {t+".parquet" for t in HISTORY + ("predictors", "labels")}
    if (report["season"] != LOCKED or report["development"] != fingerprint
            or report["status"] != "REPLAY_MATCH" or set(report["files"]) != required
            or checksums(folder) != report["files"]):
        raise ValueError("Holdout snapshot changed or tied to a different development export")
    return report


def freeze(hub, root=ROOT):
    xdev, ydev, fingerprint = lab.development(root)
    dest = root / PRIVATE
    if dest.exists():
        return verify(dest, fingerprint)
    dest.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=dest.parent) as tmp:
        stage = Path(tmp) / "snapshot"
        stage.mkdir()
        g, f, boxes, players = [download(hub, t, LOCKED, stage) for t in HISTORY]
        counts = pd.concat([g.home_team_id, g.away_team_id]).value_counts()
        if len(g) != 1230 or len(counts) != 30 or not counts.eq(82).all():
            raise ValueError("Expected 1,230 regular-season games and 82 per team")
        x, y = build_season(g, f, LOCKED, holdout=True)
        if (x.index.intersection(xdev.index).size or y.game_date.min() <= ydev.game_date.max()
                or y.game_date.min() < pd.Timestamp("2025-10-01")
                or y.game_date.max() >= pd.Timestamp("2026-05-01")
                or list(x.drop(columns="neutral_site")) != list(xdev)):
            raise ValueError("Holdout boundary or feature mismatch")
        audit = audit_season(g, f, boxes, players, LOCKED, x, holdout=True)
        for field in ("hub_mismatches", "predictor_mismatches", "unexpected_missing"):
            if audit[field]:
                raise ValueError(f"Holdout {field}: {audit[field]}")
        order = y.sort_values("game_date", kind="stable").index
        x.loc[order, xdev.columns].to_parquet(stage / "predictors.parquet")
        y.loc[order].to_parquet(stage / "labels.parquet")
        report = dict(season=LOCKED, status="REPLAY_MATCH", development=fingerprint,
                      created=now(), games=len(g), teams=len(counts), features=len(xdev.columns),
                      files=checksums(stage))
        lab.write(stage / "manifest.json", report)
        stage.rename(dest)
    return verify(dest, fingerprint)


def completed_games(rows):
    """Only paired regular-season scores qualify for retrospective evaluation."""
    records = []
    for row in rows.to_dict("records"):
        payload = json.loads(row.get("payload_json") or "{}")
        def value(name):
            v = row.get(name)
            return payload.get(name) if pd.isna(v) else v
        if row["season"] != LIVE:
            raise ValueError("Wrong live season")
        game = value("GAME_ID")
        if not isinstance(game, str) or not game:
            raise ValueError("Missing native game ID")
        records.append((game, value("TEAM_ID"), value("GAME_DATE"), value("PTS"), value("MATCHUP")))
    df = pd.DataFrame(records, columns=["game_id", "team", "date", "score", "matchup"])
    result = []
    for game, pair in df.groupby("game_id"):
        if len(pair) != 2 or pair.team.nunique() != 2 or pair.date.nunique() != 1 or pair.date.isna().any():
            raise ValueError(f"Unpaired live game {game}")
        scores = pd.to_numeric(pair.score, errors="raise")
        if scores.isna().any() or (scores <= 0).any() or scores.nunique() != 2 or (scores % 1).any():
            raise ValueError(f"Invalid final scores {game}")
        matchup = pair.matchup.astype("string").str.strip()
        home = matchup.str.contains(r"(?i)\s+vs\.?\s+", na=False)
        away = matchup.str.contains("@", regex=False, na=False)
        if game in NEUTRAL_GAMES:
            date, home_id, away_id = NEUTRAL_GAMES[game]
            ids = pair.team.astype(str).str.strip()
            if (str(pd.Timestamp(pair.date.iloc[0]).date()) != date
                    or set(ids) != {home_id, away_id}):
                raise ValueError(f"Neutral-site identity mismatch {game}: "
                                 f"{pair.date.iloc[0]} {ids.tolist()}")
            if (home.sum() == away.sum() == 1 and not (home & away).any()
                    and not home.equals(ids.eq(home_id).astype(home.dtype))):
                raise ValueError(f"Conflicting home designation {game}")
            home, away = ids.eq(home_id), ids.eq(away_id)
        elif home.sum() != 1 or away.sum() != 1 or (home & away).any():
            raise ValueError(f"Ambiguous home designation {game}: "
                             f"{pair[['date', 'team', 'matchup']].to_dict('records')}")
        result.append((game, pair.date.iloc[0], pair.team[home].iloc[0], pair.team[away].iloc[0],
                       int(scores[home].iloc[0]), int(scores[away].iloc[0]), "retrospective"))
    games = pd.DataFrame(result, columns=["game_id", "game_date", "home_team", "away_team",
                                          "home_score", "away_score", "evaluation"])
    games["neutral_site"] = games.game_id.map(dict.fromkeys(NEUTRAL_GAMES, True)).astype("boolean")
    return games


def capture(hub, root=ROOT):
    folder = root / "data/live-v1" / LIVE
    folder.mkdir(parents=True, exist_ok=True)
    key = uuid4().hex
    with TemporaryDirectory(dir=folder) as tmp:
        stage = Path(tmp) / "capture"
        stage.mkdir()
        try:
            rows = download(hub, "regular-team-games", LIVE, stage)
        except CheckError as exc:
            raise CheckError(f"{exc}. Holdout is independent. Check the Hub live partition.") from exc
        games = completed_games(rows)
        games.to_parquet(stage / "retrospective.parquet", index=False)
        report = dict(season=LIVE, snapshot=key, completed=len(games), schedule="unavailable",
                      registry_candidates=[k for k in hub.schemas if "sched" in k or "fixture" in k],
                      reviewed_neutral_games=games.loc[games.neutral_site.fillna(False), "game_id"].tolist(),
                      prospective_predictions=0)
        if len(games):
            dates = pd.to_datetime(games.game_date)
            if dates.isna().any() or dates.min() < pd.Timestamp("2026-10-01") or dates.max() >= pd.Timestamp("2027-05-01"):
                raise ValueError("Dates outside live regular season")
            report["latest_game"] = str(dates.max().date())
        for table in ("team-features", "regular-player-games"):
            if table in hub.schemas:
                try:
                    frame = download(hub, table, LIVE, stage)
                except CheckError as exc:
                    report[table] = str(exc)
                    continue
                if not frame.empty and not frame.season.eq(LIVE).fillna(False).all():
                    raise ValueError("Mixed live seasons")
                report[table] = len(frame)
                if table == "team-features" and len(frame):
                    if not frame.game_type.eq("regular_season").fillna(False).all():
                        raise ValueError("Unexpected game type")
                    expected = set(zip(rows.GAME_ID, rows.TEAM_ID.astype(str)))
                    observed = set(zip(frame.game_id, frame.team_id.astype(str)))
                    report["team_feature_coverage"] = dict(
                        missing=len(expected - observed), extra=len(observed - expected),
                        duplicates=len(frame) - len(observed))
        for table in SCHEDULES:
            if table in hub.schemas:
                try:
                    schedule = download(hub, table, LIVE, stage)
                except CheckError as exc:
                    report["schedule"] = str(exc)
                    continue
                if "season" in schedule and not schedule.season.eq(LIVE).fillna(False).all():
                    raise ValueError("Mixed schedule seasons")
                report["schedule"] = dict(source=table, rows=len(schedule), verified=False)
                for field in ("scheduled_start", "start_time_utc", "game_time_utc", "gameTimeUTC"):
                    if field in schedule:
                        starts = pd.to_datetime(schedule[field], errors="coerce", utc=True)
                        report["schedule"]["future_timestamps"] = int((starts > pd.Timestamp.now(tz="UTC")).sum())
                        report["schedule"]["unknown_timestamps"] = int(starts.isna().sum())
                        break
                break
        report.update(captured=now(), files=checksums(stage))
        lab.write(stage / "manifest.json", report)
        stage.rename(folder / key)
    lab.write(folder / "latest.json", report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", action="store_true", help="Use the authenticated local Hub")
    parser.add_argument("--live-only", action="store_true")
    args = parser.parse_args()
    hub = Hub() if args.fetch else None
    if not args.live_only:
        report = freeze(hub) if hub else verify(ROOT / PRIVATE, lab.development()[2])
        print("Sealed holdout", report["season"], report["status"], report["games"], "games")
    folder = ROOT / "data/live-v1" / LIVE
    live = capture(hub) if hub else lab.read(folder / "latest.json")
    if live["files"] != checksums(folder / live["snapshot"]):
        raise ValueError("Live snapshot mismatch")
    print(json.dumps({k: v for k,v in live.items() if k != "files"}, indent=2))


if __name__ == "__main__":
    main()

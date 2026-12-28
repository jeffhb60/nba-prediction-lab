"""Download frozen regular seasons. Keep operational availability separate."""
import argparse
from contextlib import closing
from datetime import datetime, timezone
from hashlib import sha256
from http.client import HTTPSConnection, HTTPException
import json
from pathlib import Path
import ssl
from tempfile import TemporaryDirectory

from check_hub import fetch
from hub_config import ROOT, CheckError, load_settings

SEASONS = tuple(f"{y}-{(y+1)%100:02}" for y in range(2006, 2025))
TABLES = ("games", "team-features")
CACHE = ROOT / "data" / "hub-v1"
LIMIT = 64 * 1024 * 1024


def endpoint(table, season):
    if season not in SEASONS or table not in TABLES:
        raise CheckError("Outside development scope")
    return f"/v1/datasets/{table}/export?format=parquet&season={season}&game_type=regular_season"


class Hub:
    def __init__(self):
        settings = load_settings()
        if not settings.key or not settings.key.isascii() or not settings.key.isprintable():
            raise CheckError("Configure NBA_HUB_API_KEY")
        self._key = settings.key
        self.context = ssl.create_default_context(cafile=settings.ca)
        registry = fetch("/v1/datasets", self._key, self.context)
        if registry["registry_version"] != 1:
            raise CheckError("Expected Hub registry v1")
        self.schemas = {d["name"]: d["fields"] for d in registry["datasets"]}

    def export(self, table, season):
        return self._download(endpoint(table, season), table, season)

    def integrity_export(self, table, season):
        if season not in SEASONS or table not in ("team-box-scores", "regular-player-games"):
            raise CheckError("Outside integrity scope")
        path = f"/v1/datasets/{table}/export?format=parquet&season={season}"
        if table == "team-box-scores":
            path += "&game_type=regular_season"
        return self._download(path, table, season)

    def refresh_export(self, table, season):
        allowed = {
            "2025-26": ("games", "team-features", "team-box-scores", "regular-player-games"),
            "2026-27": ("regular-team-games", "team-features", "regular-player-games",
                        "schedule", "regular-schedule", "game-schedule", "scheduled-games"),
        }
        if table not in allowed.get(season, ()) or table not in self.schemas:
            raise CheckError("Unsupported refresh scope")
        path = f"/v1/datasets/{table}/export?format=parquet&season={season}"
        if table in ("games", "team-features", "team-box-scores"):
            path += "&game_type=regular_season"
        return self._download(path, table, season)

    def live_replay_export(self, table, season):
        """Explicit read-only scope for the current-season evaluation."""
        if (season != "2026-27" or table not in ("team-features",
                "regular-player-games", "regular-team-games") or table not in self.schemas):
            raise CheckError("Unsupported current-season replay scope")
        path = f"/v1/datasets/{table}/export?format=parquet&season={season}"
        if table == "team-features":
            path += "&game_type=regular_season"
        return self._download(path, table, season)

    def _download(self, path, table, season):
        with closing(HTTPSConnection("localhost", 8443, context=self.context, timeout=90)) as conn:
            conn.request("GET", path, headers={"X-API-Key": self._key})
            response = conn.getresponse()
            if response.status != 200:
                raise CheckError(f"{table} {season} HTTP {response.status}")
            body = response.read(LIMIT + 1)
            if len(body) > LIMIT or not body.startswith(b"PAR1") or not body.endswith(b"PAR1"):
                raise CheckError(f"Invalid or oversized export for {table} {season}")
            return body

    def availability(self):
        path = "/v1/datasets/regular-team-games/rows?season=2026-27&limit=1&offset=0"
        rows = fetch(path, self._key, self.context)
        if not isinstance(rows, list) or any(r["season"] != "2026-27" for r in rows):
            raise CheckError("Unexpected operational response")
        return bool(rows)


def audit(games, features, season, *, holdout=False, live=False):
    allowed = ("2026-27",) if live else ("2025-26",) if holdout else SEASONS
    if (holdout and live) or season not in allowed or games.empty or features.empty:
        raise CheckError(f"{season} missing or outside scope")
    for frame, col, value in [(games, "season_id", f"nba:season:{season}"),
                              (features, "season", season),
                              (features, "definition_version", "historical-features-v1")]:
        if not frame[col].fillna("").eq(value).all():
            raise CheckError(f"{season} unexpected {col}")
    for frame in (games, features):
        if not frame.game_type.fillna("").eq("regular_season").all():
            raise CheckError("Unexpected game type")
    pairs = list(zip(features.canonical_game_id, features.canonical_team_id))
    expected = [(g.game_id, team) for g in games.itertuples()
                for team in (g.home_team_id, g.away_team_id)]
    if any(not isinstance(x, str) or not x for pair in expected + pairs for x in pair):
        raise CheckError(f"{season} missing canonical IDs")
    scores = games[["home_score", "away_score"]]
    return dict(games=len(games), feature_rows=len(features),
                teams=features.canonical_team_id.nunique(),
                duplicate_games=int(games.game_id.duplicated().sum()),
                same_team=int((games.home_team_id == games.away_team_id).sum()),
                duplicate_pairs=len(pairs)-len(set(pairs)),
                missing_pairs=len(set(expected)-set(pairs)),
                extra_pairs=len(set(pairs)-set(expected)),
                invalid_scores=int((scores.isna().any(axis=1) | (scores <= 0).any(axis=1)
                                    | (games.home_score == games.away_score)).sum()))


def read_season(folder, season):
    import pandas as pd
    frames = []
    meta = json.loads((folder / "manifest.json").read_text())
    for table in TABLES:
        path = folder / (table + ".parquet")
        info = meta[table]
        if (info["source"] != endpoint(table, season)
                or sha256(path.read_bytes()).hexdigest() != info["sha256"]):
            raise CheckError(f"{season} cache mismatch")
        frame = pd.read_parquet(path, engine="pyarrow")
        if list(frame.columns) != [f[0] for f in info["fields"]] or len(frame) != info["rows"]:
            raise CheckError(f"{season} schema or count mismatch")
        frames.append(frame)
    return frames


def snapshot(hub, season, cache=CACHE):
    import pyarrow.parquet as pq
    endpoint("games", season)
    folder = cache / season
    if not folder.exists():
        cache.mkdir(exist_ok=True, parents=True)
        with TemporaryDirectory(dir=cache) as tmp:
            stage = Path(tmp) / season
            stage.mkdir()
            meta = dict(registry_version=1, created=datetime.now(timezone.utc).isoformat())
            for table in TABLES:
                body = hub.export(table, season)
                path = stage / (table + ".parquet")
                path.write_bytes(body)
                meta[table] = dict(source=endpoint(table, season), fields=hub.schemas[table],
                                   sha256=sha256(body).hexdigest(), rows=pq.read_metadata(path).num_rows)
            (stage / "manifest.json").write_text(json.dumps(meta, indent=2))
            audit(*read_season(stage, season), season)
            stage.rename(folder)
    return audit(*read_season(folder, season), season)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--all", action="store_true", help="Download all 19 development seasons")
    args = parser.parse_args()
    hub = Hub()
    issues = []
    for season in SEASONS if args.all else SEASONS[-1:]:
        result = snapshot(hub, season)
        print(season, result, flush=True)
        if result["teams"] != 30 or any(result[k] for k in list(result)[3:]):
            issues.append(season)
    print("2026-27 regular-team-games sample present:", hub.availability())
    if issues:
        raise CheckError(f"Review flagged seasons in notebook: {issues}")


if __name__ == "__main__":
    try:
        main()
    except CheckError as exc:
        raise SystemExit(str(exc)) from None
    except (OSError, HTTPException, ValueError, KeyError) as exc:
        raise SystemExit(f"{type(exc).__name__}: check Hub, certificate and cached schema") from None

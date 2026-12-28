"""Read-only local Hub preflight. No data or credentials are saved."""

import argparse
from contextlib import closing
from getpass import getpass
from http.client import HTTPSConnection, HTTPException
import json
import ssl
import sys

from nba_prediction_lab.data.hub_config import CheckError, load_settings

SCOPE = "season=2024-25&game_type=regular_season&limit=2&offset=0"
FIELDS = {
    "games": {"home_team_id", "away_team_id", "home_score", "away_score"},
    "team-features": {"canonical_game_id", "team_id", "last5_games", "last10_games"},
}


def fetch(path, key, context):
    with closing(HTTPSConnection("localhost", 8443, timeout=10, context=context)) as conn:
        conn.request("GET", path, headers={"X-API-Key": key})
        response = conn.getresponse()
        if response.status != 200:
            raise CheckError(f"{path.split('?')[0]} returned HTTP {response.status}")
        body = response.read(2_000_001)
        if len(body) > 2_000_000:
            raise CheckError("Unexpectedly large response")
        return json.loads(body)


def check(get):
    registry = get("/v1/datasets")
    if not isinstance(registry, dict) or registry.get("registry_version") != 1:
        raise CheckError("Expected Hub registry v1")
    entries = registry.get("datasets")
    if not isinstance(entries, list):
        raise CheckError("Invalid registry entries")
    names = [entry.get("name") for entry in entries if isinstance(entry, dict)]
    for name, fields in FIELDS.items():
        if name not in names:
            raise CheckError(f"Missing dataset {name}")
        rows = get(f"/v1/datasets/{name}/rows?{SCOPE}")
        if not isinstance(rows, list) or len(rows) != 2:
            raise CheckError(f"Expected two sample rows for {name}")
        for row in rows:
            if not isinstance(row, dict) or not fields.issubset(row):
                raise CheckError(f"Unexpected columns in {name}")
            if not isinstance(row.get("game_id"), str) or not row["game_id"]:
                raise CheckError(f"Invalid game ID in {name}")
            if row.get("game_type") != "regular_season":
                raise CheckError(f"Unexpected game type in {name}")
            if name == "team-features" and row.get("season") != "2024-25":
                raise CheckError("Unexpected feature season")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ca", help="Hub CA certificate in PEM format")
    args = parser.parse_args()
    try:
        settings = load_settings(args.ca)
        context = ssl.create_default_context(cafile=settings.ca)
        key = settings.key
        if not key:
            if not sys.stdin.isatty():
                raise CheckError("Set NBA_HUB_API_KEY or use an interactive terminal")
            key = getpass("Hub API key: ").strip()
        if not key or not key.isascii() or not key.isprintable():
            raise CheckError("Invalid key format")
        check(lambda path: fetch(path, key, context))
    except CheckError as exc:
        parser.exit(1, f"Check failed: {exc}\n")
    except (OSError, HTTPException, ValueError, EOFError) as exc:
        parser.exit(1, f"Check failed ({type(exc).__name__}). Check Docker, CA and API.\n")
    print("PASS | Hub v1 | 2024-25 regular season | games 2 | team-features 2")


if __name__ == "__main__":
    main()

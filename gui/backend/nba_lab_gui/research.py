"""Bounded, private display projections independent of the live schedule clock."""
from hashlib import sha256
import json
import os
from pathlib import Path
import re

MAX_BYTES=64*1024*1024
SEASONS=tuple(f"{y}-{(y+1)%100:02}" for y in range(2006,2027))


def read_document(path, *, private=True):
    try:
        if path.is_symlink() or not path.is_file() or (private and os.name!="nt" and path.stat().st_mode & 0o077):
            return None
        with path.open("rb") as f:
            body=f.read(MAX_BYTES+1)
        if len(body)>MAX_BYTES:
            return None
        envelope=json.loads(body)
        data=envelope["payload"]
        encoded=json.dumps(data,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
        if not isinstance(data,dict) or set(envelope)!={"payload","sha256"} or sha256(encoded).hexdigest()!=envelope["sha256"]:
            return None
        return data
    except (OSError,ValueError,TypeError,KeyError):
        return None


class ResearchArchive:
    def __init__(self, directory):
        self.directory=Path(directory)
        self.cache={}

    def read(self, name):
        path=self.directory/name
        try:
            if path.is_symlink() or (os.name!="nt" and path.stat().st_mode & 0o077):
                return None
            stat=path.stat()
            stamp=(stat.st_ino,stat.st_mtime_ns,stat.st_size)
            if name in self.cache and self.cache[name][0]==stamp:
                return self.cache[name][1]
            data=read_document(path)
            # Only cache the last selected season and the research summary.
            if name!="research.json":
                self.cache={k:v for k,v in self.cache.items() if k=="research.json"}
            self.cache[name]=(stamp,data)
            return data
        except OSError:
            return None

    def evaluation(self):
        value=self.read("research.json")
        if value and value.get("contract")=="research-v1":
            return value
        return None

    def seasons(self):
        return [s for s in reversed(SEASONS) if (self.directory/f"season-{s}.json").is_file()]

    def games(self, season, team, offset, limit, q="", start="", end="", minimum=0, total=0):
        if season not in SEASONS:
            return None
        value=self.read(f"season-{season}.json")
        if not value or value.get("contract")!="historical-v1" or value.get("season")!=season:
            return None
        def include(g):
            sides = [g[k]["team"] for k in ("home","away")]
            if team and not any(team == t["abbreviation"] for t in sides):
                return False
            if (start and g["date"] < start) or (end and g["date"] > end):
                return False
            if max(g["home_score"], g["away_score"]) < minimum or g["home_score"] + g["away_score"] < total:
                return False
            names = " ".join([g["id"], g["date"]] + [t.get(k,"") for t in sides for k in ("city","name","abbreviation")]).casefold()
            return all(token in names for token in q.casefold().split())
        matches = sorted((g for g in value["games"] if include(g)),
                         key=lambda g: (g["date"], g["id"]), reverse=True)
        return dict(season=season,total=len(matches),games=matches[offset:offset+limit],
                    coverage=value.get("coverage",{}),backtest_models=value.get("backtest_models",{}),
                    replay_version=value.get("replay_version"),replay_through=value.get("replay_through"))

    def daily_predictions(self, season, team, role):
        """Return only compact, paired evaluation records, not the predictor matrix."""
        if season not in SEASONS or role not in ("champion", "challenger"):
            return None
        value = self.read(f"season-{season}.json")
        if not value or value.get("contract") != "historical-v1" or value.get("season") != season:
            return None
        scope = "holdout" if season == "2025-26" else "replay" if season == "2026-27" else "backtest"
        records = []
        for g in value["games"]:
            home, away = (g[k]["team"]["abbreviation"] for k in ("home", "away"))
            if team and team not in (home, away):
                continue
            estimates = g.get(scope) or {}
            records.append(dict(id=g["id"], date=g["date"], home=home, away=away,
                home_score=g["home_score"], away_score=g["away_score"],
                probability=estimates.get(role+"_home_win"), margin=estimates.get(role+"_margin"),
                predicted_total=estimates.get(role+"_total")))
        return dict(season=season, scope=scope, records=records,
                    **{k:value.get(k) for k in ("replay_through","replay_version","replay_protocol",
                                                "replay_coverage","replay_cutoff","replay_run_id")})

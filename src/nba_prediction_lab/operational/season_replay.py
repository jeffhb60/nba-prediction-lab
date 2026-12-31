"""Offline, audited season replay; cached date slates, never prospective quotes."""
from copy import deepcopy
from contextlib import closing
from dataclasses import asdict
from io import BytesIO
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory
import json
import os
import re
import sqlite3

import pandas as pd
from threadpoolctl import threadpool_limits

from nba_prediction_lab.shared.paths import ROOT
from . import contract as c, features, service
from .ledger import OUTPUTS, digest, encode, estimates
from .source import digest as bytes_digest

PROTOCOL = "phase5j-prior-date-v1"
REPORT = Path("results/local/phase5j_season_replay.json")
CACHE = Path("data/phase5j-replay-cache")


def require(test, message):
    if not test:
        raise c.Blocked(message)


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def atomic_json(path, payload, *, replace=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as f:
        temp = Path(f.name)
        f.write(encode(payload).encode())
        f.flush()
        os.fsync(f.fileno())
    try:
        if replace:
            os.replace(temp, path)
        else:
            try:
                os.link(temp, path)
            except FileExistsError:
                pass
            require(read(path) == payload, "Replay cache conflict")
    finally:
        temp.unlink(missing_ok=True)


def archived_inputs(root):
    """Read a consistent, successful cycle receipt without opening a writable ledger."""
    path = root/service.PRIVATE/"ledger.sqlite3"
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro", uri=True)) as db:
        db.execute("BEGIN")
        require(db.execute("PRAGMA user_version").fetchone()[0] == 1,
                "Unsupported operational ledger")
        latest = None
        for (body,) in db.execute("SELECT payload FROM cycles ORDER BY id DESC"):
            cycle = json.loads(body)
            if cycle.get("status") in {"LOCAL_CANDIDATE_CYCLE", "RECONCILE_ONLY"}:
                latest = cycle
                break
        require(latest is not None, "Run a successful Phase 4 cycle before replay")
        sid = latest["snapshot_id"]
        row = db.execute("SELECT payload FROM snapshots WHERE id=?", (sid,)).fetchone()
        require(row is not None, "Missing archived snapshot")
        receipt = json.loads(row[0])
    require(digest(receipt) == sid and receipt["season"] == c.LIVE
            and latest["cutoff"] == receipt["cutoff"]
            and latest["prior_games"] == receipt["prior_games"],
            "Invalid archived snapshot receipt")
    require(set(receipt["files"]) == set(service.current.TABLES) | {c.DATASET},
            "Incomplete archived source inventory")
    raw = {}
    for name, key in receipt["files"].items():
        require(isinstance(key, str) and re.fullmatch(r"[0-9a-f]{64}", key),
                "Malformed archived checksum")
        body = (root/service.PRIVATE/"objects"/(key+".parquet")).read_bytes()
        require(bytes_digest(body) == key, "Archived source checksum mismatch")
        raw[name] = pd.read_parquet(BytesIO(body))
    captured = c.utc(receipt["capture_finished"])
    require(c.day(captured) == receipt["cutoff"], "Archived cutoff mismatch")
    # Freshness is relative to the historical capture, not today's clock.
    schedule = c.schedule(raw.pop(c.DATASET), captured)
    require(digest(schedule) == receipt["schedule_digest"]
            and next(iter(schedule.values()))["snapshot_at_utc"] == receipt["schedule_observed_at"],
            "Archived schedule checksum mismatch")
    return sid, receipt, raw, schedule


def records(frame):
    return frame.astype(object).where(frame.notna(), None).to_dict("split")


def cached_chronology(package, x, y, games, lineage, cache):
    """Full-slate cache keys contain only the pregame inputs and prior state."""
    require(not x.empty and x.index.is_unique and x.index.equals(y.index)
            and x.index.equals(games.index) and games.game_date.equals(y.game_date)
            and set(games.season) == {c.LIVE} and list(x) == package["features"],
            "Invalid audited replay inputs")
    state = deepcopy(package["state"])
    parts, hits, misses = [], 0, 0
    with threadpool_limits(limits=1):
        for day, slate in games.groupby("game_date", sort=True):
            slate = slate.sort_index()
            idx = slate.index
            require(str(day.date()) > state.ratings.through
                    and not pd.concat([slate.home_team_id, slate.away_team_id]).duplicated().any(),
                    "Invalid historical slate boundary")
            fixture = slate.assign(game_date=slate.game_date.dt.strftime("%Y-%m-%d"))
            key = digest(dict(protocol=PROTOCOL, model=lineage, fixtures=records(fixture),
                              predictors=records(x.loc[idx]), state=asdict(state)))
            path = cache/(key+".json")
            if path.is_file():
                envelope = read(path)
                payload = envelope["payload"]
                require(envelope["sha256"] == digest(payload) and payload["key"] == key,
                        "Replay cache checksum mismatch")
                values = payload["predictions"]
                hits += 1
            else:
                out = service.current.prod.forecast(dict(package, state=state), x.loc[idx], slate)
                require(out.index.equals(idx), "Replay prediction identity mismatch")
                values = {k: estimates(v) for k,v in out.loc[:,list(OUTPUTS)].to_dict("index").items()}
                payload = dict(key=key, predictions=values)
                atomic_json(path, dict(payload=payload, sha256=digest(payload)))
                misses += 1
            require(set(values) == set(idx), "Replay cached slate coverage mismatch")
            parts.append(pd.DataFrame.from_dict({k:estimates(values[k]) for k in idx},
                                               orient="index").loc[idx])
            # Advance only after every prediction for this day is available.
            service.current.prod.cold.replay(slate, y.loc[idx], state)
    result = games.join(pd.concat(parts, verify_integrity=True)).join(y[list(service.current.h.TARGETS)])
    result["home_score"] = (result.total+result.margin)/2
    result["away_score"] = (result.total-result.margin)/2
    result["prediction_type"] = "retrospective"
    return result, state, hits, misses


def code_lineage(root):
    # Include the audited feature/state recipe and inference implementation.
    paths = ("operational/season_replay.py", "operational/features.py",
             "monitoring/current_season.py", "features/research_integrity.py",
             "features/research_features.py", "production/production_refit.py",
             "research/cold_start.py", "models/elo_baseline.py",
             "evaluation/holdout_replay.py")
    base = root/"src/nba_prediction_lab"
    return {p:bytes_digest((base/p).read_text(encoding="utf-8").encode()) for p in paths}


def replay(root=ROOT):
    sid, snapshot, raw, schedule = archived_inputs(root)
    package, manifest, entry = service.current.candidate(root)
    model = service.model_info(package, manifest, entry)
    # Keep full-season replay on the original frozen model. A retrained model
    # contains current-season labels and cannot be replayed before its cutoff.
    if snapshot["model"] != model:
        from nba_prediction_lab.production import activation
        active = activation.operational_candidate(root)
        require(snapshot["model"] == service.model_info(*active),
                "Archived snapshot uses a different candidate")
    cutoff = snapshot["cutoff"]
    x, y, games, audit, *_ = features.audited(raw, cutoff, package["features"], schedule)
    require(len(x) == snapshot["prior_games"] == len(features.past_games(schedule, cutoff)),
            "Audited season coverage mismatch")
    lineage = dict(model=model, code=code_lineage(root))
    context = dict(protocol=PROTOCOL, version=model["version"],
                   manifest_sha256=model["manifest_sha256"], model_sha256=model["model_sha256"],
                   code=lineage["code"], source=dict(snapshot_id=sid, before_date=cutoff,
                   files=snapshot["files"], schedule_observed_at=snapshot["schedule_observed_at"]))
    key = service.current.h.digest_json(context)[:24]
    folder = root/service.current.OUT/key
    result, state, hits, misses = cached_chronology(package, x, y, games, lineage, root/CACHE)
    require(service.current.candidate(root)[1:] == (manifest, entry),
            "Candidate changed during season replay")
    if not folder.exists():
        folder.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=folder.parent) as tmp:
            stage = Path(tmp)/"replay"
            stage.mkdir()
            result.to_parquet(stage/"predictions.parquet")
            x.to_parquet(stage/"predictors.parquet")
            atomic_json(stage/"history.json", asdict(state), replace=True)
            files = {p.name:service.current.lab.digest(p) for p in stage.iterdir()}
            coverage = dict(eligible=len(x), replayed=len(result),
                            same_or_later_date_finals=sum(r["status"]=="final" and r["game_date"]>=cutoff
                                                         for r in schedule.values()))
            receipt = dict(run_id=key, context=context, games=len(result),
                           first_date=str(y.game_date.min().date()), last_date=state.ratings.through,
                           created=c.stamp(c.now()), audit=audit, files=files, coverage=coverage,
                           prospective_predictions=0, deployment_approved=False,
                           note="Retrospective; prior-date features, not historical publication-time evidence.")
            atomic_json(stage/"receipt.json", receipt, replace=True)
            try:
                stage.rename(folder)
            except OSError:
                if not folder.exists():
                    raise
    receipt = read(folder/"receipt.json")
    require(receipt["context"] == context and receipt["games"] == len(result),
            "Replay receipt context mismatch")
    service.current.verify_receipt(root, receipt)
    atomic_json(root/REPORT, receipt, replace=True)
    return dict(status="REPLAYED_SEASON", season=c.LIVE, run_id=key,
                **receipt["coverage"], first_date=receipt["first_date"],
                last_date=receipt["last_date"], cutoff=cutoff, cache_hit_days=hits,
                inferred_days=misses, model_version=model["version"],
                prospective_predictions=0, deployment_approved=False)

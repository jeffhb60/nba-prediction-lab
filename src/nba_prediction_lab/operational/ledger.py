"""Local append-only prediction and outcome ledger (SQLite transactions)."""
from contextlib import contextmanager
import hashlib
import json
import math
import sqlite3
from datetime import datetime, timezone

from . import contract as c

ROLES = ("champion", "challenger")
TARGETS = ("home_win", "margin", "total")
OUTPUTS = tuple(k for role in ROLES for target in TARGETS for k in (
    (role+"_"+target,) if target == "home_win" else
    (role+"_"+target, *(role+"_"+target+"_"+end+level
        for level in ("80","95") for end in ("lo","hi")))))


def encode(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(obj):
    return hashlib.sha256(encode(obj).encode("utf-8")).hexdigest()


def estimates(values):
    if set(values) != set(OUTPUTS):
        raise c.Blocked("Candidate forecast outputs differ")
    v = {k: float(values[k]) for k in OUTPUTS}
    if not all(math.isfinite(n) for n in v.values()):
        raise c.Blocked("Nonfinite forecast")
    for role in ROLES:
        if not 0 <= v[role+"_home_win"] <= 1 or v[role+"_total"] <= 0:
            raise c.Blocked("Invalid probability or total")
        for target in ("margin", "total"):
            k = role+"_"+target
            if not v[k+"_lo95"] <= v[k+"_lo80"] <= v[k] <= v[k+"_hi80"] <= v[k+"_hi95"]:
                raise c.Blocked("Invalid nested prediction intervals")
    return v


DDL = """
CREATE TABLE IF NOT EXISTS snapshots (
  id TEXT PRIMARY KEY, payload TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS predictions (
  id TEXT PRIMARY KEY, game_id TEXT NOT NULL, model_version TEXT NOT NULL,
  scheduled_start TEXT NOT NULL, created_at TEXT NOT NULL,
  snapshot_id TEXT NOT NULL REFERENCES snapshots(id), payload TEXT NOT NULL,
  UNIQUE(game_id, model_version, scheduled_start)
);
CREATE TABLE IF NOT EXISTS outcomes (
  id TEXT PRIMARY KEY, game_id TEXT NOT NULL, observed_at TEXT NOT NULL,
  snapshot_id TEXT NOT NULL REFERENCES snapshots(id), payload TEXT NOT NULL,
  UNIQUE(game_id, observed_at)
);
CREATE TABLE IF NOT EXISTS cycles (
  id INTEGER PRIMARY KEY, created_at TEXT NOT NULL, payload TEXT NOT NULL
);
"""


class Ledger:
    def __init__(self, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        with self.connection() as db:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version not in (0, 1):
                raise c.Blocked("Unsupported operational ledger version")
            db.executescript(DDL)
            for table in ("snapshots", "predictions", "outcomes", "cycles"):
                for event in ("UPDATE", "DELETE"):
                    db.execute(f"""CREATE TRIGGER IF NOT EXISTS preserve_{table}_{event}
                        BEFORE {event} ON {table}
                        BEGIN SELECT RAISE(ABORT, 'append-only operational ledger'); END""")
            db.execute("PRAGMA user_version=1")

    @contextmanager
    def connection(self):
        db = sqlite3.connect(self.path, timeout=30)
        try:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("PRAGMA recursive_triggers=ON")
            with db:
                yield db
        finally:
            db.close()

    def snapshot(self, payload):
        key = digest(payload)
        with self.connection() as db:
            db.execute("INSERT OR IGNORE INTO snapshots VALUES (?,?)", (key, encode(payload)))
            if db.execute("SELECT payload FROM snapshots WHERE id=?", (key,)).fetchone()[0] != encode(payload):
                raise c.Blocked("Snapshot checksum conflict")
        return key

    def issue(self, slate, predictions, predictors, model, snapshot_id, cutoff, clock=c.now):
        """First valid quote for game/version/scheduled start wins; atomic slate."""
        if (not slate or set(predictions) != {r["game_id"] for r in slate}
                or set(predictors) != set(predictions)):
            raise c.Blocked("Forecast identity mismatch")
        required = {"version", "model_sha256", "manifest_sha256", "schema_sha256", "feature_columns", "recipe"}
        if set(model) != required:
            raise c.Blocked("Missing model provenance")
        if not all(isinstance(model[k], str) and model[k] for k in required-{"recipe", "feature_columns"}):
            raise c.Blocked("Invalid model provenance")
        if digest(model["feature_columns"]) != model["schema_sha256"]:
            raise c.Blocked("Feature schema checksum mismatch")
        created = []
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            receipt = db.execute("SELECT payload FROM snapshots WHERE id=?", (snapshot_id,)).fetchone()
            if not receipt or digest(json.loads(receipt[0])) != snapshot_id:
                raise c.Blocked("Missing or changed source snapshot")
            source = json.loads(receipt[0])
            if (source["cutoff"] != cutoff or source["season"] != c.LIVE
                    or source["model"] != model):
                raise c.Blocked("Source cutoff mismatch")
            for r in slate:
                # Check wall clock *inside* write transaction, after inference.
                at = clock()
                key = r["game_id"]
                if (r not in c.upcoming({key:r}, at) or cutoff != c.day(at)
                        or r["snapshot_at_utc"] != source["schedule_observed_at"]
                        or c.utc(source["capture_finished"]) > at
                        or source["eligible_fixtures"].get(key) != r):
                    raise c.Blocked("Fixture no longer safely pregame")
                latest = db.execute("SELECT payload FROM outcomes WHERE game_id=? ORDER BY observed_at DESC LIMIT 1", (key,)).fetchone()
                if latest:
                    event = json.loads(latest[0])
                    if (event["observed_at"] > r["snapshot_at_utc"]
                            or (event["observed_at"] == r["snapshot_at_utc"] and event["fixture"] != r)):
                        raise c.Blocked("Newer or conflicting fixture observation exists")
                unique = (key, model["version"], r["scheduled_start_utc"])
                old = db.execute("SELECT payload FROM predictions WHERE game_id=? AND model_version=? AND scheduled_start=?", unique).fetchone()
                if old:
                    saved = json.loads(old[0])
                    if saved["model"] != model or any(saved["fixture"][k] != r[k] for k in ("home_team_id", "away_team_id", "game_date")):
                        raise c.Blocked("Existing quote has conflicting provenance or participants")
                    continue
                vals = estimates(predictions[key])
                # JSON null represents genuine rolling-window missingness.
                features = predictors[key]
                if (set(features) != set(model["feature_columns"])
                        or any(v is not None and not math.isfinite(float(v)) for v in features.values())):
                    raise c.Blocked("Invalid persisted predictor")
                payload = dict(prediction_type="prospective", scope="local_candidate_only",
                    fixture=r, feature_cutoff_date=cutoff,
                    scheduled_cutoff_utc=c.stamp(c.utc(r["scheduled_start_utc"])-c.MIN_LEAD),
                    timing_policy="scheduled-15m-v1",
                    feature_cutoff_utc=c.stamp(datetime.fromisoformat(cutoff).replace(tzinfo=c.EASTERN).astimezone(timezone.utc)),
                    source_snapshot_id=snapshot_id,
                    model=model, predictions=vals, predictors=features,
                    created_at_utc=c.stamp(at))
                pid = digest(payload)
                db.execute("INSERT INTO predictions VALUES (?,?,?,?,?,?,?)",
                           (pid, *unique, payload["created_at_utc"], snapshot_id, encode(payload)))
                created.append(pid)
            # Even large batches must remain safely ahead of tipoff at commit.
            at = clock()
            if any(r not in c.upcoming({r["game_id"]:r}, at) for r in slate) or c.day(at) != cutoff:
                raise c.Blocked("Slate expired during write; rolled back")
        return created

    def reconcile(self, schedule, verified, snapshot_id, clock=c.now):
        """Append authoritative status observations; only audited finals score."""
        observed = next(iter(schedule.values()))["snapshot_at_utc"]
        c.fresh(c.utc(observed), clock())
        inserted = 0
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT payload FROM snapshots WHERE id=?", (snapshot_id,)).fetchone()
            if not row or digest(json.loads(row[0])) != snapshot_id or (json.loads(row[0])["schedule_observed_at"] != observed
                            or json.loads(row[0])["schedule_digest"] != digest(schedule)):
                raise c.Blocked("Reconciliation source mismatch")
            keys = [r[0] for r in db.execute("SELECT DISTINCT game_id FROM predictions")]
            for key in keys:
                fixture = schedule.get(key)
                payload = dict(game_id=key, observed_at=observed, fixture=fixture,
                    status=fixture["status"] if fixture else "missing",
                    final_verified=bool(fixture and fixture["status"] == "final" and key in verified))
                last = db.execute("SELECT payload FROM outcomes WHERE game_id=? ORDER BY observed_at DESC LIMIT 1", (key,)).fetchone()
                if last:
                    before = json.loads(last[0])
                    if before["observed_at"] > observed:
                        raise c.Blocked("Older schedule observation; refusing regression")
                    if before["observed_at"] == observed:
                        if before != payload:
                            raise c.Blocked("Conflicting schedule observation")
                        continue
                    # Append newer observations to retain the freshness watermark.
                oid = digest(payload)
                db.execute("INSERT INTO outcomes VALUES (?,?,?,?,?)",
                           (oid, key, observed, snapshot_id, encode(payload)))
                inserted += 1
        return inserted

    def entries(self):
        with self.connection() as db:
            result = []
            for table in ("predictions", "outcomes"):
                rows = []
                for row in db.execute(f"SELECT * FROM {table} ORDER BY rowid"):
                    payload = json.loads(row["payload"])
                    if digest(payload) != row["id"]:
                        raise c.Blocked("Ledger payload checksum mismatch")
                    if table == "predictions":
                        f = payload["fixture"]
                        if (row["game_id"], row["model_version"], row["scheduled_start"], row["created_at"], row["snapshot_id"]) != (
                                f["game_id"], payload["model"]["version"], f["scheduled_start_utc"],
                                payload["created_at_utc"], payload["source_snapshot_id"]):
                            raise c.Blocked("Prediction index provenance mismatch")
                    elif (row["game_id"], row["observed_at"]) != (payload["game_id"], payload["observed_at"]):
                        raise c.Blocked("Outcome index provenance mismatch")
                    source = db.execute("SELECT payload FROM snapshots WHERE id=?", (row["snapshot_id"],)).fetchone()
                    if source is None or digest(json.loads(source[0])) != row["snapshot_id"]:
                        raise c.Blocked("Ledger source checksum mismatch")
                    rows.append(dict(payload, id=row["id"], snapshot_id=row["snapshot_id"]))
                result.append(rows)
            return tuple(result)

    def cycle(self, report):
        with self.connection() as db:
            db.execute("INSERT INTO cycles(created_at,payload) VALUES (?,?)", (c.stamp(c.now()), encode(report)))

    def status(self):
        predictions, outcomes = self.entries()
        with self.connection() as db:
            last = db.execute("SELECT payload FROM cycles ORDER BY id DESC LIMIT 1").fetchone()
        return dict(predictions=len(predictions), outcome_observations=len(outcomes),
                    last_cycle=json.loads(last[0]) if last else None)

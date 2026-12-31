"""Operational orchestration. No training, research writes or model promotion."""
from pathlib import Path
from nba_prediction_lab.production import activation
from datetime import date, timedelta

from threadpoolctl import threadpool_limits

from nba_prediction_lab.monitoring import current_season as current
from nba_prediction_lab.shared.paths import ROOT
from . import contract as c, features, reporting
from .ledger import Ledger, OUTPUTS, digest, estimates
from .source import Source

PRIVATE = Path("data/operational-v1")


def open_ledger(root=ROOT):
    return Ledger(root/PRIVATE/"ledger.sqlite3")


def model_info(package, manifest, entry):
    return dict(version=manifest["version"], model_sha256=manifest["model_sha256"],
                manifest_sha256=entry["manifest_sha256"], schema_sha256=digest(package["features"]), feature_columns=package["features"],
                recipe=manifest["recipes"])


def audit_history(root=ROOT, source=None, clock=c.now):
    package, manifest, _ = activation.operational_candidate(root)
    source = source or Source(root/PRIVATE/"objects")
    cutoff = c.day(clock())
    raw, hashes = source.history()
    _, y, _, audit, _, _, _ = features.audited(raw, cutoff, package["features"])
    if c.day(clock()) != cutoff:
        raise c.Blocked("Calendar cutoff changed during audit")
    return dict(status="AUDITED_RETROSPECTIVE_HISTORY", season=c.LIVE,
                version=manifest["version"], cutoff=cutoff, games=len(y),
                source_hashes=hashes, audit=audit,
                independent_schedule_verified=False, prospective_predictions=0)


def stable_prior(first, second, cutoff):
    def relevant(rows):
        return {key:{k:v for k,v in r.items() if k != "snapshot_at_utc"}
                for key,r in rows.items() if r["game_date"] < cutoff}
    if relevant(first) != relevant(second):
        raise c.Blocked("Past schedule changed during inference; repeat fresh cycle")


def advance_previews(rows, cutoff, loaded, history, league, columns, clock):
    """Frozen-state what-if-today estimates; never issued to the ledger."""
    groups = {}
    horizon = (date.fromisoformat(cutoff) + timedelta(weeks=14)).isoformat()
    for r in rows.values():
        if (r["status"] == "scheduled" and cutoff < r["game_date"] <= horizon
                and not r["neutral_site"] and r["scheduled_start_utc"]
                and c.utc(r["scheduled_start_utc"]) > clock()):
            groups.setdefault(r["game_date"], []).append(r)
    result = {}
    for slate in groups.values():
        teams = [r[side+"_team_id"] for r in slate for side in ("home", "away")]
        if len(teams) != len(set(teams)):
            continue
        # Same audited state and same as-of calendar date for all hypothetical slates.
        x, games = features.design([dict(r, game_date=cutoff) for r in slate], history, league, columns)
        with threadpool_limits(limits=1):
            out = current.prod.forecast(loaded, x, games)
        for r in slate:
            result[r["game_id"]] = dict(fixture=r, predictions=estimates(out.loc[r["game_id"], list(OUTPUTS)].to_dict()))
    return result


def perform(root, ledger, source, *, allow_local_candidate=False, clock=c.now, select=activation.operational_candidate, previews_enabled=True):
    """One cycle: fetch, audit, compute, recheck, persist, reconcile."""
    source.check()
    started = clock()
    cutoff = c.day(started)
    package, manifest, entry = select(root)
    lineage = model_info(package, manifest, entry)
    raw, hashes = source.history()
    first, _ = source.schedule(clock)
    loaded, history, league, audit = features.prepare(raw, cutoff, package, first)
    initial = c.upcoming(first, clock()) if allow_local_candidate else []
    values, predictors = {}, {}
    if initial:
        x, games = features.design(initial, history, league, package["features"])
        with threadpool_limits(limits=1):
            out = current.prod.forecast(loaded, x, games)
        values = out.loc[:, list(OUTPUTS)].to_dict("index")
        predictors = x.astype(object).where(x.notna(), None).to_dict("index")
        # Recheck live schedule immediately after inference. Never substitute a
        # changed fixture in a previously computed model row.
    previews = advance_previews(first, cutoff, loaded, history, league, package["features"], clock) if allow_local_candidate and previews_enabled else {}
    final, schedule_hash = source.schedule(clock)
    if c.day(clock()) != cutoff:
        raise c.Blocked("Calendar cutoff changed during cycle")
    stable_prior(first, final, cutoff)
    verified = set(features.past_games(final, cutoff))
    ready = {r["game_id"]:r for r in c.upcoming(final, clock())}
    slate = []
    for r in initial:
        new = ready.get(r["game_id"])
        if new and all(r[k] == new[k] for k in r if k != "snapshot_at_utc"):
            slate.append(new)
    # Revalidate the candidate registration before committing forecasts.
    _, re_manifest, re_entry = select(root)
    if re_manifest != manifest or re_entry != entry:
        raise c.Blocked("Candidate registration changed during cycle")
    previews = {key: dict(value, fixture=final[key]) for key, value in previews.items()
                if key in final and all(value["fixture"][k] == final[key][k]
                                        for k in final[key] if k != "snapshot_at_utc")}
    snapshot = dict(advance_previews=previews, preview_policy="frozen-as-if-today-v1", season=c.LIVE, cutoff=cutoff, capture_started=c.stamp(started),
        capture_finished=c.stamp(clock()), files=dict(hashes, **{c.DATASET:schedule_hash}),
        schedule_observed_at=next(iter(final.values()))["snapshot_at_utc"],
        schedule_digest=digest(final), eligible_fixtures=ready, prior_games=len(verified),
        model=lineage, audit=audit)
    sid = ledger.snapshot(snapshot)
    revisions = ledger.reconcile(final, verified, sid, clock)
    ids = []
    if slate:
        keys = {r["game_id"] for r in slate}
        ids = ledger.issue(slate, {k:values[k] for k in keys}, {k:predictors[k] for k in keys},
                           lineage, sid, cutoff, clock)
    return dict(status="LOCAL_CANDIDATE_CYCLE" if allow_local_candidate else "RECONCILE_ONLY",
                snapshot_id=sid, season=c.LIVE, cutoff=cutoff, prior_games=len(verified),
                eligible=len(ready), forecasts_created=len(ids), advance_previews=len(previews), revisions=revisions,
                missed_or_changed=len(initial)-len(slate), deployment_approved=False)


def cycle(root=ROOT, *, allow_local_candidate=False, source=None, clock=c.now):
    ledger = open_ledger(root)
    try:
        source = source or Source(root/PRIVATE/"objects")
        with activation.exclusive(root):
            result = perform(root, ledger, source, allow_local_candidate=allow_local_candidate, clock=clock)
            result["performance_source_fresh"] = True
            result["performance"] = reporting.report(ledger, clock)
            ledger.cycle(result)
            return result
    except Exception as exc:
        # Block, do not silently proceed with stale data. Avoid printing secrets
        # or raw HTTP payloads; the known validation error is operator-readable.
        result = dict(status="BLOCKED", reason=str(exc) if isinstance(exc, (c.Blocked, activation.lc.ReviewBlocked))
                      else type(exc).__name__ + ": check Hub, candidate and audited history",
                      deployment_approved=False)
    result["performance_source_fresh"] = result["status"] != "BLOCKED"
    result["performance"] = reporting.report(ledger, clock)
    ledger.cycle(result)
    return result


def verify(root=ROOT):
    ledger = open_ledger(root)
    predictions, outcomes = ledger.entries()
    from .source import digest as bytes_digest
    with ledger.connection() as db:
        from json import loads
        snapshots = list(db.execute("SELECT id,payload FROM snapshots"))
        checked = set()
        for row in snapshots:
            payload = loads(row["payload"])
            if digest(payload) != row["id"]:
                raise c.Blocked("Changed snapshot receipt")
            for key in payload["files"].values():
                if not isinstance(key, str) or len(key) != 64 or any(x not in "0123456789abcdef" for x in key):
                    raise c.Blocked("Malformed source checksum")
                if key not in checked:
                    path = root/PRIVATE/"objects"/(key+".parquet")
                    if bytes_digest(path.read_bytes()) != key:
                        raise c.Blocked("Changed operational source export")
                    checked.add(key)
    return dict(status="VERIFIED_LOCAL_LEDGER", predictions=len(predictions), outcomes=len(outcomes),
                snapshots=len(snapshots), objects=len(checked))

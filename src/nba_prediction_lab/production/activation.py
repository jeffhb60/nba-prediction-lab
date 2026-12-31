"""Manual local activation and paired evidence. The frozen registry is never changed."""
from contextlib import contextmanager, nullcontext
from datetime import datetime, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile
import math
import os
import re

from . import lifecycle as lc, retraining as rt
from nba_prediction_lab.shared.paths import ROOT

PRIVATE = Path("data/operational-v1/lifecycle-v1")
POLICY = dict(min_retrospective=100, min_actual_verified=200,
              max_log_loss_increase=0.03, max_brier_increase=0.02,
              max_mae_increase=1.0)
KEY = re.compile(r"retrain-[0-9a-f]{64}")


def policy(overrides=None):
    result = dict(POLICY, **(overrides or {}))
    lc.require(set(result) == set(POLICY), "Unknown eligibility threshold")
    for k in ("min_retrospective", "min_actual_verified"):
        lc.require(type(result[k]) is int and result[k] >= POLICY[k], "Sample floor cannot be weakened")
    for k in ("max_log_loss_increase", "max_brier_increase", "max_mae_increase"):
        lc.require(type(result[k]) in (int, float) and math.isfinite(result[k])
                   and 0 <= result[k] <= POLICY[k], "Regression ceiling cannot be weakened")
    return result


def location(root):
    path = root / PRIVATE
    lc.require(path.resolve().is_relative_to(root.resolve()) and not path.is_symlink(),
               "Invalid activation storage")
    return path


@contextmanager
def exclusive(root):
    """Serialize local cycle publication, shadow issuance and activation."""
    path = location(root)
    path.mkdir(parents=True, exist_ok=True)
    lock = path / "activation.lock"
    try:
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        raise lc.ReviewBlocked("Lifecycle operation busy; inspect lock owner before recovery") from None
    try:
        with os.fdopen(fd, "w") as handle:
            handle.write(str(os.getpid()))
        yield
    finally:
        lock.unlink()


def history(root=ROOT):
    """The last hash-chained event is the active selector; no second mutable pointer."""
    folder = location(root) / "events"
    if not folder.exists():
        return []
    lc.require(not folder.is_symlink(), "Linked activation history")
    events = []
    for path in sorted(folder.iterdir()):
        lc.require(not path.is_symlink() and re.fullmatch(r"\d{8}-[0-9a-f]{64}\.json", path.name),
                   "Unexpected activation event")
        event = lc.read(folder, Path(path.name))
        key = rt.digest(event)
        sequence = len(events) + 1
        prior = events[-1] if events else None
        lc.require(path.name == f"{sequence:08d}-{key}.json" and event["sequence"] == sequence
                   and event["previous_event"] == (rt.digest(prior) if prior else None)
                   and event["action"] in ("promote", "rollback")
                   and event["from"] == (prior["to"] if prior else event["original"])
                   and event["original"] == (prior["original"] if prior else event["from"])
                   and event["from"] != event["to"]
                   and event["deployment_approved"] is False
                   and event["authorization"] == rt.digest(event["plan"])
                   and event["plan"]["action"] == event["action"]
                   and event["plan"]["from"] == event["from"]
                   and event["plan"]["to"] == event["to"]
                   and event["plan"]["original"] == event["original"]
                   and event["plan"]["previous_event"] == event["previous_event"]
                   and event["plan"]["target_model"]["version"] == event["to"]
                   and ((event["action"] == "promote" and KEY.fullmatch(event["to"])
                         and event["from"] == event["original"]
                         and event["plan"]["comparison"]["eligible"] is True)
                        or (event["action"] == "rollback" and event["to"] == event["original"]
                            and KEY.fullmatch(event["from"]))), "Invalid activation audit chain")
        events.append(event)
    return events


def selected(root=ROOT):
    events = history(root)
    return events[-1]["to"] if events else None


def original(root):
    from nba_prediction_lab.monitoring import current_season
    return current_season.candidate(root)


def staged(root, version):
    lc.require(isinstance(version, str) and KEY.fullmatch(version), "Invalid staged version")
    folder = root / rt.STORE / version
    lc.require(folder.resolve().is_relative_to(root.resolve()), "Invalid staged storage")
    receipt = rt.candidate_receipt(folder, version[8:])
    manifest = lc.read(folder, Path("manifest.json"))
    entry = dict(manifest_sha256=receipt["files"]["manifest.json"],
                 monitoring_sha256=receipt["files"]["monitoring.json"], status="staged")
    return folder, receipt, manifest, entry


def lineage(package, manifest, entry):
    from nba_prediction_lab.operational.service import model_info
    return model_info(package, manifest, entry)


def load_staged(root, version, baseline=None):
    """Verify local bytes and inference compatibility before trusted deserialization."""
    import joblib
    from nba_prediction_lab.operational import season_replay
    folder, receipt, manifest, entry = staged(root, version)
    context = receipt["context"]
    parent, old_manifest, old_entry = baseline if baseline is not None else original(root)
    lc.require(context["protocol"] == rt.PROTOCOL and context["season"] == season_replay.c.LIVE
               and context["parent"] == lineage(parent, old_manifest, old_entry)
               and context["original_sources"] == old_manifest["sources"]
               and context["environment"] == rt.environment()
               and manifest["features"] == parent["features"]
               and manifest["recipes"] == parent["rows"]
               and set(manifest["components"]) == set(old_manifest["components"]),
               "Candidate parent, runtime or feature contract differs")
    # Pin inference-critical source and shims, not unrelated future GUI or CLI files.
    code = rt.code_hashes(root)
    for path in season_replay.code_lineage(root):
        name = "src/nba_prediction_lab/" + path
        lc.require(context["code"].get(name) == code[name],
                   "Candidate inference source differs")
    model = joblib.load(folder / "model.joblib")
    lc.require(model["version"] == version and model["features"] == manifest["features"]
               and model["rows"] == manifest["recipes"]
               and set(model["models"]) == set(parent["models"])
               and model["state"].ratings.through == context["split"]["train_through"]
               and model["state"].ratings.season == context["season"],
               "Candidate package identity or history cutoff differs")
    return dict(model, original_state=parent["state"]), manifest, entry


def operational_candidate(root):
    base = original(root)
    events = history(root)
    if not events:
        return base
    event = events[-1]
    lc.require(event["original"] == base[1]["version"], "Original registry changed after activation")
    result = base if event["to"] == event["original"] else load_staged(root, event["to"], base)
    lc.require(lineage(*result) == event["plan"]["target_model"], "Activated artifact identity changed")
    return result


def scores(frame):
    from nba_prediction_lab.evaluation import holdout_report as hr
    from nba_prediction_lab.operational.ledger import ROLES, TARGETS, OUTPUTS, estimates
    if frame.empty:
        return {}
    lc.require(frame.index.is_unique and not frame.index.hasnans
               and frame.home_win.isin([0, 1]).all() and frame.margin.ne(0).all()
               and frame.margin.gt(0).astype(int).eq(frame.home_win).all()
               and frame.total.gt(frame.margin.abs()).all(), "Invalid paired outcomes")
    for row in frame.loc[:, list(OUTPUTS)].to_dict("records"):
        estimates(row)
    return {role: {t: hr.measure(frame, role, t) for t in TARGETS} for role in ROLES}


def pair_metrics(parent, candidate):
    lc.require(parent.index.equals(candidate.index)
               and parent[["home_win","margin","total"]].equals(candidate[["home_win","margin","total"]]),
               "Evaluation outcomes or game IDs differ")
    return dict(games=len(parent), parent=scores(parent), candidate=scores(candidate))


def retrospective(folder, receipt):
    import pandas as pd
    from nba_prediction_lab.operational.ledger import OUTPUTS
    frame = pd.read_parquet(folder / "validation.parquet")
    split = receipt["context"]["split"]
    dates = pd.to_datetime(frame.game_date, errors="raise")
    lc.require(len(frame) == split["validation_games"] and frame.index.is_unique
               and set(frame.season) == {receipt["context"]["season"]}
               and str(dates.min().date()) == split["validation_first"]
               and str(dates.max().date()) == split["validation_last"]
               and str(dates.min().date()) > split["train_through"], "Invalid validation coverage")
    def side(prefix):
        cols = [prefix + "_" + name for name in OUTPUTS]
        return frame[["home_win","margin","total"]].join(
            frame[cols].rename(columns=dict(zip(cols, OUTPUTS))))
    return pair_metrics(side("parent"), side("candidate"))


def shadow_path(root, version):
    lc.require(isinstance(version, str) and KEY.fullmatch(version), "Invalid shadow version")
    path = location(root) / "shadow" / version / "ledger.sqlite3"
    lc.require(path.resolve().is_relative_to(location(root).resolve()), "Invalid shadow ledger")
    return path


def ledger_evidence(root, path, expected=None):
    """Read immutable records and independently check their archived source bytes."""
    import json
    import pandas as pd
    from nba_prediction_lab.operational.ledger import Ledger, digest
    from nba_prediction_lab.operational import contract as c, features
    from nba_prediction_lab.operational import service
    if not path.is_file():
        return [], []
    class ReadOnly(Ledger):
        def __init__(self, path):
            self.path = path

        def connection(self):
            return lc.read_connection(self.path)

    predictions, outcomes = ReadOnly(path).entries()
    if expected is not None:
        predictions = [p for p in predictions if p["model"]["version"] == expected["version"]]
        lc.require(all(p["model"] == expected for p in predictions), "Quote provenance differs")
    ids = {p["fixture"]["game_id"] for p in predictions}
    outcomes = [e for e in outcomes if e["game_id"] in ids]
    checked, schedules = set(), {}
    with lc.read_connection(path) as db:
        for row in predictions + outcomes:
            body = db.execute("SELECT payload FROM snapshots WHERE id=?", (row["snapshot_id"],)).fetchone()
            lc.require(body is not None, "Missing evidence snapshot")
            snapshot = json.loads(body[0])
            lc.require(digest(snapshot) == row["snapshot_id"], "Evidence snapshot changed")
            if "predictions" in row:
                f = row["fixture"]
                lc.require(snapshot["model"] == row["model"]
                           and snapshot["eligible_fixtures"].get(f["game_id"]) == f
                           and snapshot["cutoff"] == row["feature_cutoff_date"], "Quote source mismatch")
            else:
                lc.require(snapshot["schedule_observed_at"] == row["observed_at"], "Outcome source mismatch")
            for key in snapshot["files"].values():
                if key not in checked:
                    lc.require(isinstance(key, str) and lc.HEX.fullmatch(key), "Invalid source hash")
                    lc.checked(root, service.PRIVATE / "objects" / (key + ".parquet"), key)
                    checked.add(key)
            sid = row["snapshot_id"]
            if sid not in schedules:
                key = snapshot["files"][c.DATASET]
                raw = pd.read_parquet(root / service.PRIVATE / "objects" / (key + ".parquet"))
                normalized = c.schedule(raw, c.utc(snapshot["capture_finished"]))
                lc.require(digest(normalized) == snapshot["schedule_digest"]
                           and len(features.past_games(normalized, snapshot["cutoff"])) == snapshot["prior_games"],
                           "Evidence schedule coverage differs")
                schedules[sid] = normalized
            if "predictions" not in row:
                fixture = schedules[sid].get(row["game_id"])
                lc.require(fixture == row["fixture"]
                           and (not row["final_verified"] or
                                (fixture is not None and fixture["status"] == "final"
                                 and fixture["game_date"] < snapshot["cutoff"])),
                           "Outcome differs from archived schedule")
    return predictions, outcomes


def prospective(parent, shadow, outcomes, after, timing="actual_verified"):
    """Only matched, actually pregame, post-validation quotes with the same predictors."""
    from nba_prediction_lab.operational import reporting
    import pandas as pd
    # qualified chooses the latest eligible observation and excludes changed fixtures.
    a, _ = reporting.qualified(parent, outcomes)
    b, _ = reporting.qualified(shadow, outcomes)
    if a.empty or b.empty:
        return dict(games=0, parent={}, candidate={}, evidence_id=rt.digest([]))
    a = a.loc[(a.timing_evidence == timing) & (a.game_date > pd.Timestamp(after))].set_index("game_id")
    b = b.loc[(b.timing_evidence == timing) & (b.game_date > pd.Timestamp(after))].set_index("game_id")
    latest = {}
    for event in outcomes:
        if event["game_id"] not in latest or event["observed_at"] > latest[event["game_id"]]["observed_at"]:
            latest[event["game_id"]] = event
    paired = []
    for gid in sorted(set(a.index) & set(b.index)):
        final = latest[gid]["fixture"]
        def quote(rows):
            return max((p for p in rows if p["fixture"]["game_id"] == gid
                        and p["fixture"]["scheduled_start_utc"] == final["scheduled_start_utc"]),
                       key=lambda p: p["created_at_utc"])
        p, q = quote(parent), quote(shadow)
        if p["predictors"] == q["predictors"] and p["feature_cutoff_date"] == q["feature_cutoff_date"]:
            paired.append((gid, p["id"], q["id"], latest[gid]["id"]))
    keys = [p[0] for p in paired]
    return dict(**pair_metrics(a.loc[keys], b.loc[keys]), evidence_id=rt.digest(paired))


def gates(retro, forward, limits):
    failures = []
    for label, result, minimum in (("retrospective", retro, limits["min_retrospective"]),
                                   ("actual_verified", forward, limits["min_actual_verified"])):
        if result["games"] < minimum:
            failures.append(label + ": insufficient paired games")
            continue
        a, b = result["parent"]["champion"], result["candidate"]["champion"]
        deltas = [(b["home_win"]["log_loss"]-a["home_win"]["log_loss"], limits["max_log_loss_increase"]),
                  (b["home_win"]["brier"]-a["home_win"]["brier"], limits["max_brier_increase"]),
                  *((b[t]["mae"]-a[t]["mae"], limits["max_mae_increase"]) for t in ("margin","total"))]
        if any(not math.isfinite(d) or d > ceiling for d, ceiling in deltas):
            failures.append(label + ": regression exceeds policy")
        if label == "actual_verified" and not any(d < 0 for d, _ in deltas):
            failures.append(label + ": no improvement")
    return failures


def compare(version, root=ROOT, thresholds=None):
    limits = policy(thresholds)
    folder, receipt, manifest, entry = staged(root, version)
    parent = original(root)
    target = load_staged(root, version, parent)
    old, new = lineage(*parent), lineage(*target)
    retro = retrospective(folder, receipt)
    predictions, outcomes = ledger_evidence(root, root / lc.LEDGER, old)
    shadow, _ = ledger_evidence(root, shadow_path(root, version), new)
    forward = prospective(predictions, shadow, outcomes, receipt["context"]["split"]["validation_last"])
    proxy = prospective(predictions, shadow, outcomes, receipt["context"]["split"]["validation_last"], "schedule_only")
    failures = gates(retro, forward, limits)
    current = selected(root) or old["version"]
    if current != old["version"]:
        failures.append("Current active model is not the frozen training parent")
    return dict(status="CANDIDATE_COMPARISON", parent=old, candidate=new,
                receipt_sha256=lc.checksum(folder / "receipt.json"), policy=limits,
                retrospective=retro, prospective_actual_verified=forward, prospective_schedule_only=proxy,
                eligible=not failures, blockers=failures, deployment_approved=False)


def shadow(version, root=ROOT, source=None, clock=None):
    """Explicit isolated prospective inference, never published to the operational ledger."""
    from nba_prediction_lab.operational import service, contract as c
    from nba_prediction_lab.operational.ledger import Ledger
    from nba_prediction_lab.operational.source import Source
    clock = clock or c.now
    with exclusive(root):
        base = original(root)
        lc.require(selected(root) in (None, base[1]["version"]), "Shadow requires frozen parent active")
        target = load_staged(root, version, base)
        lc.require(c.day(clock()) > target[1]["context"]["split"]["validation_last"],
                   "Shadow must follow validation period")
        ledger = Ledger(shadow_path(root, version))
        result = service.perform(root, ledger, source or Source(root / service.PRIVATE / "objects"),
                                 allow_local_candidate=True, clock=clock,
                                 select=lambda _: load_staged(root, version, base), previews_enabled=False)
        result["status"] = "SHADOW_CYCLE"
        ledger.cycle(result)
        return result


def proposal(action, version=None, root=ROOT, thresholds=None):
    events = history(root)
    # Rollback must work even when the active retrained artifact is damaged.
    base = original(root)
    old = base[1]["version"]
    current = events[-1]["to"] if events else old
    if events:
        lc.require(events[-1]["original"] == old, "Original registry changed")
    if action == "promote":
        summary = compare(version, root, thresholds)
        lc.require(summary["eligible"], "Promotion blocked: " + "; ".join(summary["blockers"]))
        target = summary["candidate"]
        lc.require(target["version"] != current, "Already active")
    elif action == "rollback":
        lc.require(events and current != old, "No promoted candidate to roll back")
        target = lineage(*base)
        summary = None
    else:
        raise lc.ReviewBlocked("Unknown activation action")
    plan = dict(action=action, original=old, **{"from":current, "to":target["version"]},
                previous_event=rt.digest(events[-1]) if events else None,
                target_model=target, comparison=summary, deployment_approved=False)
    return dict(status="ACTIVATION_PLAN", plan_id=rt.digest(plan), plan=plan)


def apply(action, confirm, version=None, root=ROOT, thresholds=None):
    lc.require(isinstance(confirm, str) and lc.HEX.fullmatch(confirm), "Exact plan ID required")
    # Daily already holds this lock over acquisition, inference and publishing.
    # Acquire in the same order; do not switch while a scheduled job is running.
    if root.resolve() == ROOT.resolve():
        import daily
        daily_guard = daily.exclusive(daily.STATE)
    else:
        daily_guard = nullcontext()
    with daily_guard, exclusive(root):
        item = proposal(action, version, root, thresholds)
        lc.require(item["plan_id"] == confirm, "Activation plan changed; review again")
        plan = item["plan"]
        events = history(root)
        event = dict(sequence=len(events)+1, previous_event=plan["previous_event"],
                     action=action, original=plan["original"],
                     **{"from":plan["from"], "to":plan["to"]},
                     plan=plan, authorization=confirm,
                     created_at_utc=datetime.now(timezone.utc).isoformat(timespec="microseconds"),
                     deployment_approved=False)
        folder = location(root) / "events"
        folder.mkdir(exist_ok=True)
        path = folder / f"{event['sequence']:08d}-{rt.digest(event)}.json"
        lc.require(not path.exists(), "Activation event already exists")
        # Stage outside the journal directory, then publish one complete event.
        with NamedTemporaryFile(dir=folder.parent, delete=False) as stream:
            temp = Path(stream.name)
            import json
            stream.write(json.dumps(event, sort_keys=True, allow_nan=False).encode())
            stream.flush()
            os.fsync(stream.fileno())
        try:
            os.replace(temp, path)
        finally:
            temp.unlink(missing_ok=True)
    return dict(status="LOCAL_MODEL_ACTIVATED", active=plan["to"], event_id=rt.digest(event),
                deployment_approved=False)

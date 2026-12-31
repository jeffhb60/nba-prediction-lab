"""Export a bounded, read-only lifecycle review for the isolated GUI.

Run on the trusted research host. No fitting, provider contact, activation or
forecast issuance. Candidate comparison is explicitly selected by the operator.
"""
from argparse import ArgumentParser
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import sys

from export_live import ROOT, DEFAULT, publish
sys.path.insert(0, str(ROOT / "src"))
from nba_prediction_lab.production import activation as act, lifecycle as lc

COHORTS = ("retrospective", "prospective_actual_verified", "prospective_schedule_only")
METRICS = {
    "home_win": ("accuracy", "log_loss", "brier", "roc_auc", "ece"),
    "margin": ("mae", "rmse", "bias", "coverage80", "width80", "coverage95", "width95"),
    "total": ("mae", "rmse", "bias", "coverage80", "width80", "coverage95", "width95"),
}
MAX_CANDIDATES = 100
MAX_EVENTS = 100
MAX_COMPARISONS = 8


def cohort(value):
    count = value["games"]
    lc.require(type(count) is int and count >= 0, "Invalid comparison sample")
    result = {"games": count}
    for side in ("parent", "candidate"):
        result[side] = {}
        if count:
            for role in ("champion", "challenger"):
                result[side][role] = {}
                for target, fields in METRICS.items():
                    source = value[side][role][target]
                    metrics = {}
                    for key in fields:
                        x = source.get(key)
                        lc.require(x is None or (type(x) in (int, float) and math.isfinite(x)),
                                   "Invalid comparison metric")
                        metrics[key] = x
                    result[side][role][target] = metrics
    return result


def review(root=ROOT, versions=(), now=None):
    versions = tuple(dict.fromkeys(versions))
    lc.require(len(versions) <= MAX_COMPARISONS and all(act.KEY.fullmatch(v) for v in versions),
               "Select at most eight registered retraining versions")
    # Do not publish a mixed activation revision. A short-lived existing lock
    # serializes this trusted host operation with cycles and activation.
    with act.exclusive(root):
        inventory = lc.inventory(root)
        events = act.history(root)
        original = inventory["configured_local_candidate"]
        active = inventory["active_local_candidate"]
        staged = inventory["retraining_candidates"]
        versions_available = {c["version"] for c in staged}
        lc.require(original and active in versions_available | {original}, "Unknown active model")
        lc.require(len(staged) <= MAX_CANDIDATES and set(versions) <= versions_available,
                   "Invalid candidate selection or inventory limit exceeded")
        candidates = []
        for c in staged:
            split = c["validation"]
            record = dict(version=c["version"], integrity=c["integrity"],
                          train_through=split["train_through"], validation_first=split["validation_first"],
                          validation_last=split["validation_last"], validation_games=split["validation_games"],
                          comparison=None, review_status="not_selected")
            if c["version"] in versions:
                try:
                    result = act.compare(c["version"], root)
                    lc.require(result["parent"]["version"] == original and
                               result["candidate"]["version"] == c["version"] and
                               result["deployment_approved"] is False, "Comparison identity mismatch")
                    record["comparison"] = dict(eligible=result["eligible"], blockers=result["blockers"],
                                                policy=result["policy"],
                                                **{key:cohort(result[key]) for key in COHORTS})
                    record["review_status"] = "compared"
                except Exception:
                    # Do not leak filesystem paths, artifact internals or credentials.
                    # A failed comparison is not an eligible candidate.
                    record["review_status"] = "blocked"
            candidates.append(record)
        return dict(contract="lifecycle-review-v1", captured_at_utc=(now or datetime.now(timezone.utc)).isoformat(),
                    original=original, active=active, deployment_approved=False,
                    candidates=candidates, event_count=len(events),
                    events=[{key:e[key] for key in ("sequence", "action", "from", "to", "created_at_utc")}
                            for e in reversed(events[-MAX_EVENTS:])])


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--candidate", action="append", default=[], help="Registered staged version (repeat up to 8)")
    parser.add_argument("--destination", type=Path, default=DEFAULT.with_name("lifecycle.json"))
    args = parser.parse_args()
    try:
        result = review(versions=args.candidate)
        publish(args.destination, result)
        print(json.dumps(dict(status="PUBLISHED_LIFECYCLE_REVIEW", candidates=len(result["candidates"]),
                              compared=sum(c["review_status"]=="compared" for c in result["candidates"]),
                              events=result["event_count"])))
    except Exception as exc:
        parser.exit(1, "Lifecycle export refused: " + type(exc).__name__ + "\n")


if __name__ == "__main__":
    main()

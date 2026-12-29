"""Prospective-only performance from the latest verified result revisions."""
from datetime import timedelta

import pandas as pd

from nba_prediction_lab.evaluation import holdout_report as hr
from . import contract as c
from .ledger import ROLES, TARGETS, estimates


def qualified(predictions, events):
    latest = {}
    for event in events:
        key = event["game_id"]
        if key not in latest or event["observed_at"] > latest[key]["observed_at"]:
            latest[key] = event
    counts = dict(pending=0, missing=0, unverified_final=0, cancelled=0, postponed=0, excluded=0, superseded=0, scored=0,
                  scored_actual_verified=0, scored_schedule_only=0)
    selected = {}
    for p in predictions:
        if p["prediction_type"] != "prospective":
            counts["excluded"] += 1
            continue
        old = p["fixture"]
        event = latest.get(old["game_id"])
        if event is None or event["status"] in {"scheduled", "in_progress"}:
            counts["pending"] += 1
            continue
        if event["status"] == "missing":
            counts["missing"] += 1
            continue
        if event["status"] in {"cancelled", "postponed"}:
            counts[event["status"]] += 1
            continue
        if event["status"] != "final" or not event["final_verified"]:
            counts["unverified_final"] += 1
            continue
        final = event["fixture"]
        same = all(old[k] == final[k] for k in ("game_id", "season", "game_type",
                   "home_team_id", "away_team_id", "game_date", "scheduled_start_utc", "neutral_site"))
        issued = c.utc(p["created_at_utc"])
        actual = final["actual_start_utc"]
        # Scheduled time is a proxy, not evidence that a game had not begun.
        # Reassess all quotes under the conservative 15-minute policy, without
        # modifying legacy predictions or previously stored cycle reports.
        deadline = c.utc(final["scheduled_start_utc"]) - c.MIN_LEAD if same else None
        if (not same or issued >= deadline
                or (actual is not None and issued >= c.utc(actual))
                or p["feature_cutoff_date"] != old["game_date"]):
            counts["excluded"] += 1
            continue
        key = (old["game_id"], p["model"]["version"])
        if key in selected:
            counts["superseded"] += 1
            if selected[key][0]["created_at_utc"] >= p["created_at_utc"]:
                continue
        selected[key] = (p, final)
    rows = []
    for p, final in selected.values():
        hs, aws = final["home_score"], final["away_score"]
        rows.append(dict(game_id=final["game_id"], season=final["season"],
            version=p["model"]["version"], game_date=pd.Timestamp(final["game_date"]),
            timing_evidence="actual_verified" if final["actual_start_utc"] is not None else "schedule_only",
            home_win=int(hs > aws), margin=hs-aws, total=hs+aws,
            **estimates(p["predictions"])))
    counts["scored"] = len(rows)
    for r in rows:
        counts["scored_"+r["timing_evidence"]] += 1
    return pd.DataFrame(rows), counts


def measures(frame):
    return dict(games=len(frame), scores={role+"_"+target: hr.measure(frame, role, target)
        for role in ROLES for target in TARGETS} if len(frame) else {},
        sample_status="descriptive" if len(frame) >= 200 else "insufficient_sample")


def report(ledger, clock=c.now):
    predictions, events = ledger.entries()
    frame, counts = qualified(predictions, events)
    versions = sorted({p["model"]["version"] for p in predictions})
    today = pd.Timestamp(c.day(clock()))
    def grouped(evidence):
        result = {}
        for version in versions:
            f = frame.loc[(frame.version == version) & (frame.timing_evidence == evidence)] if len(frame) else frame
            result[version] = dict(lifetime=measures(f),
                seasons={str(season): measures(g) for season, g in f.groupby("season")} if len(f) else {},
                rolling={str(n)+"d": measures(f.loc[f.game_date.between(today-timedelta(days=n-1), today)] if len(f) else f)
                         for n in (7, 28)})
        return result
    return dict(scope="prospective local candidate; descriptive only",
                evaluated_at_utc=c.stamp(clock()), counts=counts,
                models=grouped("actual_verified"), schedule_only_models=grouped("schedule_only"),
                timing_policy="scheduled-15m-v1",
                note="models: actual tipoff verified; schedule_only_models: actual tipoff unknown, not confirmed pregame")

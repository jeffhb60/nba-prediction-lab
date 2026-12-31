"""Fail-closed boundary for an explicitly versioned, complete Hub schedule.

Hub v1.1+ exposes scheduled starts; actual starts may be unavailable.
Never infer an actual tipoff from scheduled time or a game log.
"""
from datetime import date, datetime, timedelta, timezone
import re
from zoneinfo import ZoneInfo


from nba_prediction_lab.data.season_refresh import LIVE

DATASET = "regular-schedule"
CONTRACT = "operational-schedule-v1"
# Proposed upstream registry: types use the Hub's existing vocabulary.
FIELDS = {
    "contract_version": "text", "season": "text", "game_type": "text",
    "game_id": "text", "home_team_id": "text", "away_team_id": "text",
    "game_date": "text", "scheduled_start_utc": "text",
    "actual_start_utc": "text", "status": "text", "neutral_site": "bool",
    "home_score": "int", "away_score": "int",
    "snapshot_at_utc": "text", "scope_complete": "bool",
}
STATUSES = {"scheduled", "in_progress", "final", "postponed", "cancelled"}
MAX_AGE = timedelta(minutes=15)
MIN_LEAD = timedelta(minutes=15)
EASTERN = ZoneInfo("America/New_York")


class Blocked(ValueError):
    """No prospective writes are permitted when an input cannot be certified."""


def now():
    return datetime.now(timezone.utc)


def utc(value):
    if not isinstance(value, str):
        raise Blocked("Missing explicit UTC timestamp")
    # Reject naive timestamps, date strings and non-UTC offsets.
    if not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,6})?(?:Z|\+00:00)", value):
        raise Blocked("Expected explicit ISO-8601 UTC timestamp")
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def stamp(value):
    if value.tzinfo is None or value.utcoffset() != timedelta(0):
        raise Blocked("Expected UTC clock")
    return value.isoformat(timespec="microseconds")


def day(clock):
    return clock.astimezone(EASTERN).date().isoformat()


def registry_check(hub):
    if DATASET not in hub.schemas:
        raise Blocked("Hub has no regular-schedule dataset; canonical games are frozen and operational game logs are retrospective")
    try:
        registered = dict(hub.schemas[DATASET])
    except (TypeError, ValueError) as exc:
        raise Blocked("Unrecognized schedule registry") from exc
    if registered != FIELDS:
        raise Blocked("Operational schedule registry does not match operational-schedule-v1")


def fresh(observed, clock):
    elapsed = clock - observed
    if not timedelta(0) <= elapsed <= MAX_AGE:
        raise Blocked("Schedule snapshot is stale or future-dated")


def number(v):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not float(v).is_integer() or v <= 0:
        raise Blocked("Invalid final score")
    return int(v)


def schedule(frame, clock):
    """Normalize only contract-approved fields. Nulls must be genuine nulls."""
    if set(frame.columns) != set(FIELDS) or not frame.columns.is_unique or frame.empty:
        raise Blocked("Missing or invalid full-season schedule")
    rows = frame.astype(object).where(frame.notna(), None).to_dict("records")
    ids, observed = set(), set()
    for r in rows:
        if (r["contract_version"] != CONTRACT or r["season"] != LIVE
                or r["game_type"] != "regular_season" or r["scope_complete"] is not True):
            raise Blocked("Schedule scope/version/completeness not certified")
        gid = r["game_id"]
        if not isinstance(gid, str) or not re.fullmatch(r"nba:game:00226\d{5}", gid) or gid in ids:
            raise Blocked("Invalid or duplicate canonical game ID")
        ids.add(gid)
        teams = [r[s+"_team_id"] for s in ("home", "away")]
        if (any(not isinstance(t, str) or not re.fullmatch(r"nba:team:\d+", t) for t in teams)
                or teams[0] == teams[1] or type(r["neutral_site"]) is not bool):
            raise Blocked("Invalid schedule team or venue identity")
        d = r["game_date"]
        if not isinstance(d, str) or not re.fullmatch(r"\d{4}-\d\d-\d\d", d):
            raise Blocked("Missing calendar date")
        if not date(2026, 10, 1) <= date.fromisoformat(d) < date(2027, 5, 1):
            raise Blocked("Game date outside supported regular season")
        s = r["status"]
        if s not in STATUSES:
            raise Blocked("Unknown game status")
        at = utc(r["snapshot_at_utc"])
        fresh(at, clock)
        observed.add(at)
        start = utc(r["scheduled_start_utc"]) if r["scheduled_start_utc"] is not None else None
        actual = utc(r["actual_start_utc"]) if r["actual_start_utc"] is not None else None
        if start is None and s not in {"postponed", "cancelled"}:
            raise Blocked("Scheduled tipoff is missing")
        if start is not None and day(start) != d:
            raise Blocked("Schedule date/tipoff mismatch")
        if s in {"in_progress", "final"}:
            if actual is not None and (actual > at or day(actual) != d):
                raise Blocked("Invalid observed actual tipoff")
            if actual is None and start > at:
                raise Blocked("Started status before scheduled tipoff without actual evidence")
        elif actual is not None:
            raise Blocked("Unstarted game has actual tipoff")
        if s == "final":
            hs, aws = (number(r[k]) for k in ("home_score", "away_score"))
            if hs == aws:
                raise Blocked("Tied final")
            r["home_score"], r["away_score"] = hs, aws
        elif r["home_score"] is not None or r["away_score"] is not None:
            raise Blocked("Unexpected score on non-final fixture")
        for name, value in (("scheduled_start_utc", start), ("actual_start_utc", actual),
                            ("snapshot_at_utc", at)):
            r[name] = stamp(value) if value is not None else None
    if len(observed) != 1:
        raise Blocked("Schedule export mixes source snapshots")
    return {r["game_id"]: r for r in rows}


def upcoming(rows, clock):
    """Today only: tomorrow's rest/strength could depend on today's outcomes."""
    eligible = []
    for r in rows.values():
        if (r["status"] == "scheduled" and r["game_date"] == day(clock)
                and not r["neutral_site"]
                and utc(r["scheduled_start_utc"]) > clock + MIN_LEAD):
            fresh(utc(r["snapshot_at_utc"]), clock)
            eligible.append(r)
    teams = [r[s+"_team_id"] for r in eligible for s in ("home", "away")]
    if len(teams) != len(set(teams)):
        raise Blocked("Ambiguous team slate")
    return sorted(eligible, key=lambda r: r["game_id"])

"""Private local daily-run journal and read-only schedule checks."""
from datetime import datetime, time, timedelta, timezone
import json
from uuid import uuid4
from zoneinfo import ZoneInfo


def stamp():
    return datetime.now(timezone.utc).isoformat()


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    temp = path.with_name(f".{path.name}.{uuid4().hex}.tmp")
    try:
        with temp.open("x", encoding="utf-8") as f:
            json.dump(data, f, indent=2, allow_nan=False)
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def read_json(path):
    try:
        value = json.loads(path.read_text(encoding="utf-8-sig"))
        return value if isinstance(value, dict) else None
    except (OSError, ValueError):
        return None


def records(state):
    for path in sorted((state / "runs").glob("*.json"), reverse=True):
        value = read_json(path)
        if value is not None:
            yield value


class Journal:
    def __init__(self, state, *, scheduled=False, recovery=False, publish=None, start_gui=False):
        self.state = state
        now = stamp()
        self.data = dict(run_id=now.replace(":", "").replace("+", "_") + "-" + uuid4().hex,
                         started_utc=now, updated_utc=now, status="RUNNING",
                         scheduled=scheduled, recovery=recovery, publish=publish,
                         start_gui=start_gui, completed=[], steps=[])
        self.path = state / "runs" / (self.data["run_id"] + ".json")
        self.save()

    def save(self):
        self.data["updated_utc"] = stamp()
        write_json(self.path, self.data)
        write_json(self.state / "latest.json", self.data)

    def begin(self, phase):
        self.data["active_step"] = phase
        self.data["steps"].append(dict(name=phase, started_utc=stamp(), status="RUNNING"))
        self.save()

    def done(self, phase):
        self.data["completed"].append(phase)
        self.data["steps"][-1].update(status="COMPLETE", finished_utc=stamp())
        self.save()

    def finish(self):
        self.data.pop("active_step", None)
        self.data["finished_utc"] = stamp()
        self.save()

    def publication(self):
        write_json(self.state / "last_publication.json", {
            k: self.data[k] for k in ("run_id", "snapshot_id", "expected_through", "imported")
        } | {"published_utc": stamp()})


def parse_time(value):
    result = time.fromisoformat(value)
    if result.tzinfo or result.second or result.microsecond or len(value) != 5:
        raise ValueError("Expected HH:MM")
    return result


def monitor(state, at="09:00", now=None, locked=False):
    # Use the Windows scheduler's local clock. Data cutoff is Eastern in daily.py.
    now = now or datetime.now().astimezone()
    today_due = datetime.combine(now.date(), parse_time(at), tzinfo=now.tzinfo)
    due = today_due
    if now < due:
        # Local wall time comparison for the previous scheduled date.
        due -= timedelta(days=1)
    grace = timedelta(hours=1)
    latest = read_json(state / "latest.json")
    scheduled = next((r for r in records(state) if r.get("scheduled") is True), None)
    result = dict(status="UNKNOWN", scheduled_due=due.isoformat(), grace_minutes=60,
                  latest=latest, last_scheduled=scheduled,
                  last_publication=read_json(state / "last_publication.json"))
    def timestamp(row, key):
        try:
            value = datetime.fromisoformat(row[key])
            return value if value.tzinfo else None
        except (KeyError, ValueError, TypeError):
            return None
    publication = result["last_publication"]
    published_at = timestamp(publication, "published_utc") if publication else None
    expected = (now.astimezone(ZoneInfo("America/New_York")).date() - timedelta(days=1)).isoformat()
    result["publication_status"] = (
        "UNKNOWN" if published_at is None else
        "CLOCK_ERROR" if published_at > now else
        "STALE" if now - published_at > timedelta(hours=26)
        or publication.get("expected_through") != expected else "CURRENT"
    )
    if locked:
        result["status"] = "RUNNING"
        return result
    start = timestamp(scheduled, "started_utc") if scheduled else None
    finish = timestamp(scheduled, "finished_utc") if scheduled else None
    if latest and latest.get("status") == "RUNNING":
        result["status"] = "INTERRUPTED"
    elif latest and latest.get("status") == "BLOCKED":
        result["status"] = "FAILED"
    elif (start is not None and start > now) or (finish is not None and finish > now):
        result["status"] = "CLOCK_ERROR"
    elif start is None:
        result["status"] = "MISSED" if now >= today_due + grace else "AWAITING_FIRST_RUN"
    elif start < due:
        result["status"] = "MISSED" if now >= due + grace else "DUE"
    elif scheduled.get("status") != "COMPLETE" or finish is None:
        result["status"] = "FAILED"
    elif not {"publisher", "gui"}.issubset(scheduled.get("completed", [])):
        result["status"] = "INCOMPLETE"
    elif result["publication_status"] != "CURRENT":
        result["status"] = "STALE"
    else:
        result["status"] = "HEALTHY"
    return result


RECOVERY = {
    "configuration": "Check the existing Hub configuration, CA file and checkout paths.",
    "start": "Start Docker Desktop and check Hub status; do not recreate the database.",
    "refresh": "Inspect Hub health and provider protection. Do not retry a denial or clear provider safeguards.",
    "published history": "Check Hub published coverage. Wait for complete prior-day results.",
    "check": "Check the Hub schedule, certificate and current season.",
    "cycle": "Inspect operational status and audited history before an explicit new cycle.",
    "verify": "Inspect ledger integrity; do not overwrite prediction or evidence files.",
    "recovery": "Check the last verified current-day ledger before attempting local publication recovery.",
    "replay": "Use --recover to retry local replay/export if the verified cycle is still fresh.",
    "replay coverage": "Check audited replay coverage before publication.",
    "research": "Check local research artifacts or replay cache; --recover does not contact the provider.",
    "live": "Use --recover while the archived cycle is fresh. Stale schedules require a fresh normal cycle.",
    "publisher": "Check Docker publisher diagnostics and local volume; --recover retries local publication.",
    "gui": "Check Docker GUI health. --recover may republish a fresh verified cycle without fetching.",
}

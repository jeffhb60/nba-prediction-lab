"""One-shot and unattended local forecast/reconciliation commands."""
import argparse
import json
from time import sleep

from nba_prediction_lab.shared.paths import ROOT
from . import contract as c, reporting, service
from .source import Source


def emit(value):
    print(json.dumps(value, indent=2, allow_nan=False), flush=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("check", "audit-history", "status", "upcoming", "evaluate", "verify", "reconcile", "replay-season"):
        commands.add_parser(name)
    for name in ("cycle", "serve"):
        p = commands.add_parser(name)
        p.add_argument("--allow-local-candidate", action="store_true",
                       help="Explicitly authorize private prospective records, not deployment or promotion")
        if name == "serve":
            p.add_argument("--interval-minutes", type=int, default=60)
    args = parser.parse_args(argv)
    try:
        if args.command == "check":
            source = Source(ROOT/service.PRIVATE/"objects")
            source.check()
            rows, _ = source.schedule()
            emit(dict(status="SCHEDULE_CONTRACT_PRESENT", season=c.LIVE, fixtures=len(rows),
                      actual_start_missing=sum(r["status"] in {"final", "in_progress"} and r["actual_start_utc"] is None for r in rows.values()),
                      minimum_lead_minutes=int(c.MIN_LEAD.total_seconds()/60),
                      snapshot_at_utc=next(iter(rows.values()))["snapshot_at_utc"],
                      note="Scheduled tipoff is the cutoff proxy; full history and candidate still require cycle verification"))
        elif args.command == "audit-history":
            emit(service.audit_history())
        elif args.command == "replay-season":
            from .season_replay import replay
            emit(replay())
        elif args.command == "status":
            emit(service.open_ledger().status())
        elif args.command == "evaluate":
            emit(reporting.report(service.open_ledger()))
        elif args.command == "verify":
            emit(service.verify())
        elif args.command == "upcoming":
            source = Source(ROOT/service.PRIVATE/"objects")
            rows, _ = source.schedule()
            emit(dict(status="schedule_only", eligible_today=c.upcoming(rows, c.now())))
        elif args.command in ("cycle", "reconcile"):
            result = service.cycle(allow_local_candidate=getattr(args, "allow_local_candidate", False))
            emit(result)
            return int(result["status"] == "BLOCKED")
        elif args.command == "serve":
            if args.interval_minutes < 1:
                parser.error("interval-minutes must be positive")
            while True:
                emit(service.cycle(allow_local_candidate=args.allow_local_candidate))
                sleep(args.interval_minutes * 60)
    except KeyboardInterrupt:
        return 130
    except Exception as exc:
        emit(dict(status="BLOCKED", reason=str(exc) if isinstance(exc, c.Blocked)
                  else type(exc).__name__ + (": check archived cycle, replay cache and frozen candidate"
                      if args.command == "replay-season" else ": check Hub, candidate and local ledger")))
        return 1
    return 0

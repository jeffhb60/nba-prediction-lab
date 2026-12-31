"""Daily local forecast and dashboard job. Without --execute, print the plan only."""
import argparse
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zoneinfo import ZoneInfo
from daily_monitor import Journal, RECOVERY, monitor, parse_time, records

ROOT = Path(__file__).resolve().parent
STATE = Path.home() / ".nba-prediction-lab" / "daily"
CONFIG = Path.home() / ".nba-hub-management" / "config.json"


@contextmanager
def exclusive(folder):
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / "daily.lock").open("a+b") as lock:
        if os.name == "nt":
            import msvcrt
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def invoke(cmd, cwd, env):
    result = subprocess.run(cmd, cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE, check=True)
    if cmd[0] == "docker":
        if cmd[1:2] == ["compose"] and cmd[-1] == "gui" and "--wait" in cmd:
            # Compose exits successfully only after the configured healthcheck passes.
            return {"status": "HEALTHY"}
        prefix = "Imported private projections: "
        line = result.stdout.decode().strip()
        if not line.startswith(prefix):
            raise ValueError("Missing Docker publisher receipt")
        return {"imported": int(line[len(prefix):])}
    return json.loads(result.stdout)


def run(hub, state=STATE, config=CONFIG, call=invoke, today=None, publish=None, start_gui=False, recovery=False, scheduled=False):
    if recovery and (not publish or scheduled):
        raise ValueError("Recovery requires publishing and is manual only")
    if start_gui and not publish:
        raise ValueError("GUI startup requires publishing")
    phase = "configuration"
    with exclusive(state):
        journal = Journal(state, scheduled=scheduled, recovery=recovery, publish=publish,
                          start_gui=start_gui)
        report = journal.data
        try:
            env = dict(os.environ)
            if not recovery:
                ca = Path(json.loads(config.read_text(encoding="utf-8-sig"))["https_ca"])
                if not ca.is_absolute() or not ca.is_file() or not (hub / "hub.ps1").is_file():
                    raise ValueError("Missing CA or Hub")
                env["NBA_HUB_CA_FILE"] = str(ca)
            for key in ("VIRTUAL_ENV", "PYTHONPATH", "UV_PROJECT_ENVIRONMENT"):
                env.pop(key, None)
            # Match Hub's managed task policy without changing user or machine policy.
            ps = ["powershell.exe", "-NoProfile", "-NonInteractive",
                  "-ExecutionPolicy", "RemoteSigned", "-File", str(hub / "hub.ps1")]
            lab = [sys.executable, str(ROOT / "operations.py")]
            date = today or datetime.now(ZoneInfo("America/New_York")).date()
            yesterday = (date - timedelta(days=1)).isoformat()

            def step(name, command, cwd, expected):
                nonlocal phase
                phase = name
                journal.begin(name)
                data = call(command, cwd, env)
                if any(data.get(k) != v for k, v in expected.items()):
                    raise ValueError(name)
                journal.done(name)
                return data

            if recovery:
                phase = "recovery"
                report["expected_through"] = yesterday
                status = step("local status", lab + ["status"], ROOT, {})
                cycle = status.get("last_cycle") or {}
                phase = "recovery"
                if (cycle.get("status") != "LOCAL_CANDIDATE_CYCLE"
                        or cycle.get("performance_source_fresh") is not True
                        or cycle.get("deployment_approved") is not False
                        or cycle.get("cutoff") != date.isoformat()
                        or cycle.get("season") != "2026-27"):
                    raise ValueError("A verified current-day local cycle is required")
            else:
                step("start", ps + ["start"], hub, {"gateway": "running", "database": "running"})
                step("refresh", ps + ["refresh", "--execute"], hub,
                     {"status": "COMPLETE", "action": "refresh", "season_start": 2026,
                      "game_type": "regular_season", "steps": ["update", "schedule", "sync"]})
                health = step("health", ps + ["health"], hub, {"status": "VERIFIED"})
                phase = "published history"
                dates = [r["through_date"] for r in health["published"]["progress"]
                         if r["season"] == "2026-27" and r["game_type"] == "regular_season"]
                report.update(expected_through=yesterday, published_dates=dates)
                if dates != [yesterday]:
                    raise ValueError(phase)
                step("check", lab + ["check"], ROOT,
                     {"status": "SCHEDULE_CONTRACT_PRESENT", "season": "2026-27"})
                cycle = step("cycle", lab + ["cycle", "--allow-local-candidate"], ROOT,
                             {"status": "LOCAL_CANDIDATE_CYCLE", "performance_source_fresh": True,
                              "deployment_approved": False, "cutoff": date.isoformat(), "season": "2026-27"})
            step("verify", lab + ["verify"], ROOT, {"status": "VERIFIED_LOCAL_LEDGER"})
            report.update(forecasts_created=0 if recovery else cycle["forecasts_created"], counts=cycle["performance"]["counts"],
                          snapshot_id=cycle["snapshot_id"])
            if publish:
                replay = step("replay", lab + ["replay-season"], ROOT,
                              {"status": "REPLAYED_SEASON", "season": cycle["season"],
                               "cutoff": cycle["cutoff"], "prospective_predictions": 0,
                               "deployment_approved": False})
                phase = "replay coverage"
                if replay["eligible"] != replay["replayed"] or replay["eligible"] != cycle["prior_games"]:
                    raise ValueError(phase)
                report["replayed"] = replay["replayed"]
                report["cache_hit_days"] = replay["cache_hit_days"]
                gui = ROOT / "gui"
                phase = "staging"
                with TemporaryDirectory(dir=state, prefix="export-") as folder:
                    dest = Path(folder).resolve()
                    research = [sys.executable, str(gui / "export_research.py"), "--destination", str(dest)]
                    files = {"snapshot.json", "season-2026-27.json"}
                    if publish == "full":
                        summary = step("research", research, ROOT, {"status": "PUBLISHED_RESEARCH"})
                        files.add("research.json")
                        files.update(f"season-{season}.json" for season in summary["seasons"])
                    else:
                        step("research", research + ["--season-replay-only"], ROOT,
                             {"status": "PUBLISHED_SEASON_REPLAY", "run_id": replay["run_id"]})
                    phase = "replay identity"
                    archive = json.loads((dest / "season-2026-27.json").read_bytes())["payload"]
                    if (archive["replay_run_id"] != replay["run_id"] or
                            archive["replay_cutoff"] != cycle["cutoff"]):
                        raise ValueError(phase)
                    step("live", [sys.executable, str(gui / "export_live.py"),
                                  "--destination", str(dest / "snapshot.json")], ROOT,
                         {"status": "PUBLISHED_GUI_PROJECTION"})
                    phase = "export inventory"
                    if {f.name for f in dest.iterdir() if f.is_file() and not f.is_symlink()} != files:
                        raise ValueError(phase)
                    env["GUI_PROJECTION_DIR"] = str(dest)
                    compose = ["docker", "compose", "-p", "nba-lab-live",
                               "-f", "compose.yaml", "-f", "compose.live.yaml"]
                    step("publisher", compose + ["run", "--rm", "--no-deps", "publisher"], gui,
                         {"imported": len(files)})
                    report["imported"] = len(files)
                    journal.publication()
                    if start_gui:
                        step("gui", compose + ["up", "--detach", "--no-build", "--no-recreate",
                                              "--pull", "never", "--wait", "--wait-timeout", "120",
                                              "gui"], gui, {"status": "HEALTHY"})
                        report["gui"] = {"status": "HEALTHY", "url": "http://127.0.0.1:8502"}
            report["status"] = "COMPLETE"
        except Exception as error:
            report.update(status="BLOCKED", failed_step=phase, error=type(error).__name__,
                          recovery_hint=RECOVERY.get(phase, "Inspect the failed stage before rerunning."))
            if isinstance(error, subprocess.CalledProcessError):
                report["child_exit_code"] = error.returncode
            if report["steps"] and report["steps"][-1]["status"] == "RUNNING":
                report["steps"][-1].update(status="BLOCKED", error=type(error).__name__)
        journal.finish()
        return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hub", type=Path, default=ROOT.parent / "nba-data-hub")
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--allow-local-candidate", action="store_true")
    parser.add_argument("--publish", choices=["current", "full"],
                        help="Refresh live and replay projections, optionally including research history")
    parser.add_argument("--start-gui", action="store_true",
                        help="Start the existing live GUI after publishing and wait for health")
    parser.add_argument("--recover", action="store_true",
                        help="Re-export the verified current-day local cycle; no Hub requests")
    parser.add_argument("--scheduled", action="store_true", help="Mark Task Scheduler invocation")
    parser.add_argument("--status", action="store_true", help="Read-only local run and schedule health")
    parser.add_argument("--history", type=int, metavar="N", help="Show the latest N local reports")
    parser.add_argument("--at", default="09:00", help="Expected scheduled local time, HH:MM")
    args = parser.parse_args(argv)
    if args.status or args.history is not None:
        if (args.execute or args.recover or args.scheduled or args.publish or args.start_gui
                or (args.status and args.history is not None)):
            parser.error("Status and history are read-only modes")
        if args.history is not None:
            if not 1 <= args.history <= 100:
                parser.error("--history must be between 1 and 100")
            from itertools import islice
            print(json.dumps(list(islice(records(STATE), args.history)), indent=2))
            return 0
        try:
            parse_time(args.at)
        except ValueError:
            parser.error("--at requires HH:MM")
        locked = False
        # Probe only an existing lock file; a never-run status must not create state.
        if (STATE / "daily.lock").exists():
            try:
                with exclusive(STATE):
                    pass
            except OSError:
                locked = True
        print(json.dumps(monitor(STATE, at=args.at, locked=locked), indent=2))
        return 0
    if args.recover and (not args.publish or args.scheduled):
        parser.error("--recover requires --publish and is manual only")
    if args.scheduled and not args.execute:
        parser.error("--scheduled requires --execute")
    if args.start_gui and not args.publish:
        parser.error("--start-gui requires --publish")
    if not args.execute:
        print(("PLAN: local status -> verify (no Hub requests)" if args.recover else
               "PLAN: Hub start -> refresh -> health -> check -> local cycle -> verify")
              + (f" -> replay -> export ({args.publish}) -> Docker publisher" if args.publish else "")
              + (" -> GUI startup and health" if args.start_gui else ""))
        return 0
    if not args.allow_local_candidate:
        parser.error("--execute requires --allow-local-candidate")
    try:
        report = run(args.hub.resolve(), publish=args.publish, start_gui=args.start_gui, recovery=args.recover, scheduled=args.scheduled)
    except OSError as error:
        report = {"status": "BLOCKED", "failed_step": "lock or report storage",
                  "error": type(error).__name__}
    print(json.dumps(report, indent=2))
    return int(report["status"] != "COMPLETE")


if __name__ == "__main__":
    sys.exit(main())

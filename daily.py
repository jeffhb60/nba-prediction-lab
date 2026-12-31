"""Phase 6A daily local forecast job. Without --execute, print the plan only."""
import argparse
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
from zoneinfo import ZoneInfo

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
    return json.loads(result.stdout)


def run(hub, state=STATE, config=CONFIG, call=invoke, today=None):
    phase = "configuration"
    with exclusive(state):
        report = {"status": "BLOCKED", "completed": []}
        try:
            ca = Path(json.loads(config.read_text(encoding="utf-8-sig"))["https_ca"])
            if not ca.is_absolute() or not ca.is_file() or not (hub / "hub.ps1").is_file():
                raise ValueError("Missing CA or Hub")
            env = dict(os.environ, NBA_HUB_CA_FILE=str(ca))
            for key in ("VIRTUAL_ENV", "PYTHONPATH", "UV_PROJECT_ENVIRONMENT"):
                env.pop(key, None)
            ps = ["powershell.exe", "-NoProfile", "-NonInteractive", "-File", str(hub / "hub.ps1")]
            lab = [sys.executable, str(ROOT / "operations.py")]
            date = today or datetime.now(ZoneInfo("America/New_York")).date()
            yesterday = (date - timedelta(days=1)).isoformat()

            def step(name, command, cwd, expected):
                nonlocal phase
                phase = name
                data = call(command, cwd, env)
                if any(data.get(k) != v for k, v in expected.items()):
                    raise ValueError(name)
                report["completed"].append(name)
                return data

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
            report.update(forecasts_created=cycle["forecasts_created"], counts=cycle["performance"]["counts"],
                          snapshot_id=cycle["snapshot_id"])
            report["status"] = "COMPLETE"
        except Exception as error:
            report.update(failed_step=phase, error=type(error).__name__)
        report["finished_utc"] = datetime.now(timezone.utc).isoformat()
        tmp = state / "latest.tmp"
        tmp.write_text(json.dumps(report, indent=2), encoding="utf-8")
        tmp.replace(state / "latest.json")
        return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hub", type=Path, default=ROOT.parent / "nba-data-hub")
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--allow-local-candidate", action="store_true")
    args = parser.parse_args(argv)
    if not args.execute:
        print("PLAN: Hub start -> refresh -> health -> check -> local cycle -> verify")
        return 0
    if not args.allow_local_candidate:
        parser.error("--execute requires --allow-local-candidate")
    try:
        report = run(args.hub.resolve())
    except OSError as error:
        report = {"status": "BLOCKED", "failed_step": "lock or report storage",
                  "error": type(error).__name__}
    print(json.dumps(report, indent=2))
    return int(report["status"] != "COMPLETE")


if __name__ == "__main__":
    sys.exit(main())

"""Interactive and command-line interface; no implicit data or model operations."""
import argparse
import os
import runpy
from subprocess import CalledProcessError
import sys

from nba_prediction_lab.execution import engine
from nba_prediction_lab.execution.registry import GROUPS, REGISTRY, select, validate_registry
from nba_prediction_lab.shared.paths import ROOT

DATA = {
    "check-hub": "data.check_hub",
    "snapshot": "data.research_data",
    "export": "data.research_dataset",
    "audit": "features.research_integrity",
    "season-refresh": "data.season_refresh",
    "verify-development": "research.experiments",
}


def data_command(args):
    parser = argparse.ArgumentParser(prog="runner.py data", description="Explicit legacy data commands")
    parser.add_argument("command", choices=DATA)
    if not args or args[0] in ("-h", "--help"):
        parser.print_help()
        return 0
    command = parser.parse_args(args[:1]).command
    rest = args[1:]
    if command == "season-refresh" and "--live-only" not in rest and not any(a in ("-h", "--help") for a in rest):
        gate = argparse.ArgumentParser(add_help=False)
        gate.add_argument("--confirm-holdout", choices=[engine.SEASON], required=True)
        _, rest = gate.parse_known_args(rest)
    old = sys.argv
    try:
        sys.argv = [command, *rest]
        runpy.run_module("nba_prediction_lab."+DATA[command], run_name="__main__")
    finally:
        sys.argv = old
    return 0


def permissions(parser):
    parser.add_argument("--allow-training", action="store_true", help="Explicitly allow fitting/simulation")
    parser.add_argument("--confirm-holdout", choices=[engine.SEASON], help="Authorize access to protected 2025-26 evidence")


def interactive():
    if not sys.stdin.isatty():
        print("Use runner.py --help for non-interactive usage.")
        return 2
    while True:
        print("\nNBA Prediction Lab\n1. List notebooks\n2. Plan notebook run\n3. Run notebooks\n"
              "4. Holdout preflight (development only)\n0. Exit")
        try:
            option = input("Selection: ").strip()
            if option == "0":
                return 0
            if option == "1":
                main(["notebooks", "list"])
            elif option == "4":
                main(["holdout", "preflight"])
            elif option in {"2", "3"}:
                choice = input("Numbers/ranges, group name, or all: ").strip()
                args = ["notebooks", "run"]
                args += ["--all"] if choice == "all" else ["--group", choice] if choice in GROUPS else [choice]
                if option == "2":
                    main(args + ["--dry-run"])
                else:
                    main(args + ["--dry-run"])
                    if input("Execute this plan? Type RUN: ") != "RUN":
                        continue
                    if input("Authorize training/simulation? Type TRAIN to allow: ") == "TRAIN":
                        args.append("--allow-training")
                    if input("Authorize protected evidence? Type 2025-26 to allow: ") == engine.SEASON:
                        args.extend(["--confirm-holdout", engine.SEASON])
                    if input("Reuse valid execution cache? [y/N] ").lower() == "y":
                        args.append("--cached")
                    main(args)
        except (EOFError, KeyboardInterrupt):
            return 0


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv:
        return interactive()
    if argv[0] == "data":
        return data_command(argv[1:])
    parser = argparse.ArgumentParser(description=__doc__, epilog="Data operations: runner.py data --help")
    commands = parser.add_subparsers(dest="command", required=True)
    notebooks = commands.add_parser("notebooks")
    actions = notebooks.add_subparsers(dest="action", required=True)
    listing = actions.add_parser("list")
    listing.add_argument("--group", choices=GROUPS)
    execute = actions.add_parser("run")
    execute.add_argument("numbers", nargs="?")
    execute.add_argument("--group", choices=GROUPS)
    execute.add_argument("--all", action="store_true")
    execute.add_argument("--dry-run", action="store_true")
    execute.add_argument("--cached", action="store_true", help="Reuse only validated completed execution receipts")
    execute.add_argument("--resume", action="store_true", help="Skip valid completed receipts; retry failed notebooks")
    execute.add_argument("--refresh-current", action="store_true", help="Explicitly capture a new Hub snapshot for 37")
    permissions(execute)
    holdout = commands.add_parser("holdout")
    holdout.add_argument("action", choices=["preflight"])
    models = commands.add_parser("models")
    models.add_argument("action", choices=["verify"])
    models.add_argument("--production-only", action="store_true")
    worker = commands.add_parser("_execute", help=argparse.SUPPRESS)
    worker.add_argument("number", type=int, choices=REGISTRY)
    permissions(worker)
    args = parser.parse_args(argv)
    try:
        validate_registry()
        if args.command == "models":
            from nba_prediction_lab.execution.verification import verify_models
            verify_models(ROOT, production_only=args.production_only)
            return 0
        if args.command == "holdout":
            from nba_prediction_lab.evaluation.holdout_replay import preflight, LIMITS
            bundle = preflight(ROOT)
            print("Verified selection and", len(bundle["models"]), "artifacts. Holdout remains closed.")
            print("Champion thresholds", LIMITS)
            return 0
        if args.command == "_execute":
            n = REGISTRY[args.number]
            engine.authorize((n,), allow_training=args.allow_training, confirm_holdout=args.confirm_holdout)
            engine.require_libraries((n,))
            engine.paths_for(ROOT, n.prerequisites)
            os.environ.pop("NBA_REPLAY_CONFIRM", None)
            if n.holdout:
                os.environ["NBA_REPLAY_CONFIRM"] = args.confirm_holdout
            os.chdir(ROOT)
            engine.execute(n)
            return 0
        if args.action == "list":
            for n in select(group=args.group, all_notebooks=args.group is None):
                print(f"{n.number:02}  {n.group:16}  {n.path}")
            return 0
        entries = select(args.numbers, args.group, args.all)
        if args.dry_run:
            engine.plan(entries)
            return 0
        engine.run(entries, allow_training=args.allow_training, confirm_holdout=args.confirm_holdout,
                   cached=args.cached, resume=args.resume, refresh_current=args.refresh_current)
        return 0
    except (ValueError, OSError, RuntimeError, CalledProcessError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

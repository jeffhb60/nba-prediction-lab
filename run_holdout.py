"""Default to development-only checks. Never read holdout data without the season flag."""
import argparse
import os
from pathlib import Path
import subprocess
import sys

import holdout_replay as h

ROOT = Path(__file__).resolve().parent
FILES = {32: "32_holdout_replay.ipynb", 33: "33_holdout_evaluation.ipynb"}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--confirm-holdout", choices=[h.SEASON])
    parser.add_argument("--start", type=int, choices=FILES, default=32)
    parser.add_argument("--execute", choices=FILES, type=int, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if not args.confirm_holdout:
        bundle = h.preflight(ROOT)
        print("Verified selection and", len(bundle["models"]), "artifacts. Holdout remains closed.")
        print("Champion thresholds", h.LIMITS)
        return
    if args.execute:
        from run_boosting import execute
        os.environ["NBA_REPLAY_CONFIRM"] = h.SEASON
        execute(args.execute, files=FILES)
        return
    for number in range(args.start, 34):
        print("Running", FILES[number], flush=True)
        subprocess.run([sys.executable, str(Path(__file__).resolve()), "--confirm-holdout",
                        h.SEASON, "--execute", str(number)], cwd=ROOT, check=True)
    print("Review ready", ROOT/h.OUT/"33_evaluation.json")


if __name__ == "__main__":
    main()

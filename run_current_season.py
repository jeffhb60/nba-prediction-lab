"""Refresh the Hub and execute notebooks 37–39 in separate local processes."""
import argparse
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
FILES = {37:"37_current_season_replay.ipynb", 38:"38_current_season_evaluation.ipynb",
         39:"39_current_season_drift.ipynb"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", type=int, choices=FILES, default=37)
    parser.add_argument("--cached", action="store_true", help="Use the last verified raw snapshot")
    parser.add_argument("--execute", type=int, choices=FILES, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.execute:
        from run_boosting import execute
        execute(args.execute, files=FILES)
        return
    if args.start == 37 and not args.cached:
        import current_season as current
        meta = current.capture(ROOT)
        print("Captured", meta["snapshot"], "past-day cutoff", meta["before_date"], flush=True)
    for i in range(args.start,40):
        print("Running",FILES[i],flush=True)
        subprocess.run([sys.executable,str(Path(__file__).resolve()),"--execute",str(i)],
                       cwd=ROOT,check=True)
    print("Review ready in results/local/39_current_season_drift.json")


if __name__ == "__main__":
    main()

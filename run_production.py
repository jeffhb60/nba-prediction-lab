"""Execute clean source notebooks in separate processes and save rendered copies."""
import argparse
from pathlib import Path
import subprocess
import sys

FILES = {35: "35_production_refit.ipynb", 36: "36_production_readiness.ipynb"}
ROOT = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--start", type=int, choices=FILES, default=35)
    parser.add_argument("--execute", type=int, choices=FILES, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.execute:
        from run_boosting import execute
        execute(args.execute, files=FILES)
        return
    for number in range(args.start, 37):
        print("Running", FILES[number], flush=True)
        subprocess.run([sys.executable, str(Path(__file__).resolve()), "--execute", str(number)],
                       cwd=ROOT, check=True)
    print("Review ready in results/local/36_production_readiness.json")


if __name__ == "__main__":
    main()

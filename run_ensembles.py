"""Execute clean source notebooks in separate processes and save rendered copies."""
import argparse
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
FILES = {23: "23_model_complementarity.ipynb", 24: "24_ensemble_stacking.ipynb",
         25: "25_conditional_ensembles.ipynb"}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--start", type=int, choices=FILES, default=23)
    parser.add_argument("--execute", type=int, choices=FILES, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.execute:
        from run_boosting import execute
        execute(args.execute, files=FILES)
        return
    from boost_suite import backend
    backend("XGBoost")
    for number in range(args.start, 26):
        print("Running", FILES[number], flush=True)
        subprocess.run([sys.executable, str(Path(__file__).resolve()), "--execute", str(number)],
                       cwd=ROOT, check=True)
    print("Review ready in results/local/25_ensemble_review.json")


if __name__ == "__main__":
    main()

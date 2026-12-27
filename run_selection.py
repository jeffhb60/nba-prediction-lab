"""Execute clean source notebooks in separate processes and save rendered copies."""
import argparse
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
FILES = {26: "26_probability_calibration.ipynb", 27: "27_finalist_robustness.ipynb",
         28: "28_model_selection.ipynb"}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--start", type=int, choices=FILES, default=26)
    parser.add_argument("--execute", type=int, choices=FILES, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.execute:
        from run_boosting import execute
        execute(args.execute, files=FILES)
        return
    for number in range(args.start, 29):
        print("Running", FILES[number], flush=True)
        subprocess.run([sys.executable, str(Path(__file__).resolve()), "--execute", str(number)],
                       cwd=ROOT, check=True)
    print("Review ready in results/local/28_selection.json")


if __name__ == "__main__":
    main()

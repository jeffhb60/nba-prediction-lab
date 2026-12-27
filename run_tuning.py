"""Execute the two local tuning notebooks in separate IPython processes."""
from pathlib import Path
import argparse
import subprocess
import sys

FILES = {21: "21_linear_tuning.ipynb", 22: "22_tree_tuning.ipynb"}
ROOT = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--start", choices=FILES, type=int, default=21)
    parser.add_argument("--execute", choices=FILES, type=int, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.execute:
        from run_boosting import execute
        execute(args.execute, files=FILES)
        return
    from tuning_studies import DIR, REPORT
    from boost_suite import LIBRARIES, backend
    for family in LIBRARIES:
        backend(family)
    if args.start == 22 and not (ROOT / DIR / "linear.json").is_file():
        raise ValueError("Complete Notebook 21 first")
    for number in range(args.start, 23):
        print("Running", FILES[number], flush=True)
        subprocess.run([sys.executable, str(Path(__file__).resolve()), "--execute", str(number)],
                       cwd=ROOT, check=True)
    print("Tuning review ready", ROOT / REPORT)


if __name__ == "__main__":
    main()

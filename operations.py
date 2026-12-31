"""Local operational CLI. Research notebooks remain under runner.py."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from nba_prediction_lab.operational.cli import main

if __name__ == "__main__":
    raise SystemExit(main())

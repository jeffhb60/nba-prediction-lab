"""Local model lifecycle review and explicitly authorized candidate training."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from nba_prediction_lab.production.lifecycle import main

if __name__ == "__main__":
    raise SystemExit(main())

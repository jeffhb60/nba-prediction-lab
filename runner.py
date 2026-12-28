"""Single checkout entry point. No installation or data access needed for catalog."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from nba_prediction_lab.execution.cli import main

if __name__ == "__main__":
    raise SystemExit(main())

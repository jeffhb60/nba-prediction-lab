"""Resolve checkout-relative paths independently of the process working directory."""
from pathlib import Path


def find_root(start=None):
    start = Path.cwd() if start is None else Path(start)
    start = start.resolve()
    if start.is_file():
        start = start.parent
    for path in (start, *start.parents):
        if (path / "runner.py").is_file() and (path / "pyproject.toml").is_file():
            return path
    raise FileNotFoundError("NBA Prediction Lab checkout not found")


try:
    ROOT = find_root(Path(__file__))
except FileNotFoundError:
    ROOT = find_root()

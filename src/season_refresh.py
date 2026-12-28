"""Compatibility import for legacy season_refresh references; implementation lives in data."""
from importlib import import_module
import sys

sys.modules[__name__] = import_module("nba_prediction_lab.data.season_refresh")

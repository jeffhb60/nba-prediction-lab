"""Compatibility import for legacy ensemble_lab references; implementation lives in research."""
from importlib import import_module
import sys

sys.modules[__name__] = import_module("nba_prediction_lab.research.ensemble_lab")

"""Compatibility import for legacy current_season references; implementation lives in monitoring."""
from importlib import import_module
import sys

sys.modules[__name__] = import_module("nba_prediction_lab.monitoring.current_season")

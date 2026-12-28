"""Compatibility import for legacy check_hub references; implementation lives in data."""
from importlib import import_module
import sys

sys.modules[__name__] = import_module("nba_prediction_lab.data.check_hub")

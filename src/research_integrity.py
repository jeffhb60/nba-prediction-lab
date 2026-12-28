"""Compatibility import for legacy research_integrity references; implementation lives in features."""
from importlib import import_module
import sys

sys.modules[__name__] = import_module("nba_prediction_lab.features.research_integrity")

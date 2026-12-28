"""Compatibility import for legacy tuning_studies references; implementation lives in research."""
from importlib import import_module
import sys

sys.modules[__name__] = import_module("nba_prediction_lab.research.tuning_studies")

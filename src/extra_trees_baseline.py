"""Compatibility import for legacy extra_trees_baseline references; implementation lives in models."""
from importlib import import_module
import sys

sys.modules[__name__] = import_module("nba_prediction_lab.models.extra_trees_baseline")

"""Compatibility import for legacy ridge_baseline references; implementation lives in models."""
from importlib import import_module
import sys

sys.modules[__name__] = import_module("nba_prediction_lab.models.ridge_baseline")

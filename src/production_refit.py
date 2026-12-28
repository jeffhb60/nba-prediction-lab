"""Compatibility import for legacy production_refit references; implementation lives in production."""
from importlib import import_module
import sys

sys.modules[__name__] = import_module("nba_prediction_lab.production.production_refit")

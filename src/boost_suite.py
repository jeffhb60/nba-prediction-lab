"""Compatibility import for legacy boost_suite references; implementation lives in models."""
from importlib import import_module
import sys

sys.modules[__name__] = import_module("nba_prediction_lab.models.boost_suite")

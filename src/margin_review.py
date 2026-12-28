"""Compatibility import for legacy margin_review references; implementation lives in evaluation."""
from importlib import import_module
import sys

sys.modules[__name__] = import_module("nba_prediction_lab.evaluation.margin_review")

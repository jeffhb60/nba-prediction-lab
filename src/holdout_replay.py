"""Compatibility import for legacy holdout_replay references; implementation lives in evaluation."""
from importlib import import_module
import sys

sys.modules[__name__] = import_module("nba_prediction_lab.evaluation.holdout_replay")

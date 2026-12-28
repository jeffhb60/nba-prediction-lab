"""Compatibility import for legacy final_evaluation references; implementation lives in evaluation."""
from importlib import import_module
import sys

sys.modules[__name__] = import_module("nba_prediction_lab.evaluation.final_evaluation")

"""Test selection is offline by default and profiles remain independently selectable."""
import unittest
from nba_prediction_lab.execution.testing import selected
from nba_prediction_lab.shared.paths import ROOT


class ProfileTests(unittest.TestCase):
    def test_profiles_are_ordered_and_exclude_live(self):
        quick=set(selected(ROOT, profile="quick"))
        standard=set(selected(ROOT, profile="standard"))
        full=set(selected(ROOT, all_tests=True))
        self.assertTrue(quick < standard < full)
        self.assertTrue(all(p.parent.name != "live" for p in full))
        self.assertEqual(full, set(selected(ROOT, profile="full")))

    def test_group_and_file_selection(self):
        self.assertTrue(all(p.parent.name == "features" for p in selected(ROOT, group="features")))
        self.assertEqual(len(selected(ROOT, test="test_artifacts.py::ArtifactTests::test_unsafe_paths")), 1)

    def test_live_requires_opt_in(self):
        with self.assertRaises(ValueError):
            selected(ROOT, group="live")
        with self.assertRaises(ValueError):
            selected(ROOT, all_tests=True, live=True)
        self.assertTrue(all(p.parent.name == "live" for p in selected(ROOT, live=True)))

    def test_conflicting_selection(self):
        with self.assertRaises(ValueError):
            selected(ROOT, group="features", all_tests=True)

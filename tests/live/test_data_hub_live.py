"""Opt-in authenticated, read-only Data Hub preflight; no training or data capture."""
import os
import ssl
import unittest

from nba_prediction_lab.data.check_hub import check, fetch, load_settings


@unittest.skipUnless(os.environ.get("NBA_LAB_TEST_LIVE") == "1", "Explicit --live required")
class LiveHubTests(unittest.TestCase):
    def test_authenticated_development_sample(self):
        settings = load_settings()
        self.assertTrue(settings.key, "Set local Hub credentials before --live")
        context = ssl.create_default_context(cafile=settings.ca)
        check(lambda path: fetch(path, settings.key, context))

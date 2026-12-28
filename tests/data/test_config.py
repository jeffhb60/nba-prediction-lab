import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import check_hub
from hub_config import CheckError, load_settings


@patch.dict("os.environ", {}, clear=True)
class SettingsTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.file = self.root / ".secrets"

    def test_no_file(self):
        self.assertEqual(load_settings(root=self.root).key, "")

    def test_file(self):
        (self.root / "local ca.pem").touch()
        self.file.write_text('# Hub\nNBA_HUB_API_KEY="fake=key"\n'
                             'NBA_HUB_CA_FILE=local ca.pem\nNBA_HUB_PASSWORD=unused',
                             encoding="utf-8-sig")
        settings = load_settings(root=self.root)
        self.assertEqual(settings.key, "fake=key")
        self.assertEqual(settings.ca, str(self.root / "local ca.pem"))
        self.assertNotIn("fake", repr(settings))

    def test_priority(self):
        self.file.write_text("NBA_HUB_API_KEY=file\nNBA_HUB_CA_FILE=missing")
        (self.root / "cli.pem").touch()
        with patch.dict("os.environ", NBA_HUB_API_KEY="env", NBA_HUB_CA_FILE="wrong"):
            settings = load_settings("cli.pem", root=self.root)
            self.assertEqual(settings.key, "env")
            self.assertEqual(settings.ca, str(self.root / "cli.pem"))

    def test_fail_closed(self):
        for line in ["NBA_HUB_URL=https://example.org", "NBA_HUB_CA_FILE=missing",
                     "NBA_HUB_API_KEY=fake\nNBA_HUB_API_KEY=fake", "fake"]:
            self.file.write_text(line)
            with self.assertRaises(CheckError) as error:
                load_settings(root=self.root)
            self.assertNotIn("fake", str(error.exception))

    def test_no_prompt(self):
        self.file.write_text("NBA_HUB_API_KEY=fake")
        with (
            patch("sys.argv", ["check_hub.py"]),
            patch(
                "check_hub.load_settings",
                return_value=load_settings(root=self.root),
            ),
            patch("check_hub.ssl.create_default_context") as tls,
            patch("check_hub.getpass") as prompt,
            patch("check_hub.check") as check,
            patch("builtins.print"),
        ):
            check_hub.main()

            tls.assert_called_once_with(cafile=None)
            prompt.assert_not_called()
            check.assert_called_once()

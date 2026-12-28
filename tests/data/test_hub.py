import unittest
from unittest.mock import patch

from check_hub import CheckError, check, fetch


class HubTests(unittest.TestCase):
    def setUp(self):
        self.paths = []
        self.registry = {"registry_version": 1, "datasets": [
            {"name": "games"}, {"name": "team-features"}
        ]}
        self.game = dict(game_id="0022400001", game_type="regular_season",
                         home_team_id="a", away_team_id="b", home_score=101, away_score=98)
        self.feature = dict(game_id="0022400001", game_type="regular_season",
                            season="2024-25", team_id=1, canonical_game_id="g",
                            last5_games=4, last10_games=4)

    def get(self, path):
        self.paths.append(path)
        if path == "/v1/datasets":
            return self.registry
        return [self.game if "/games/" in path else self.feature] * 2

    def test_scope(self):
        check(self.get)
        self.assertEqual(self.paths, ["/v1/datasets"] + [
            f"/v1/datasets/{name}/rows?season=2024-25&game_type=regular_season&limit=2&offset=0"
            for name in ("games", "team-features")
        ])

    def test_registry(self):
        self.registry["datasets"] = []
        self.assertRaises(CheckError, check, self.get)

    def test_missing_column(self):
        del self.feature["last5_games"]
        self.assertRaises(CheckError, check, self.get)

    def test_numeric_id(self):
        self.game["game_id"] = 22400001
        self.assertRaises(CheckError, check, self.get)

    def test_wrong_season(self):
        self.feature["season"] = "2025-26"
        self.assertRaises(CheckError, check, self.get)

    @patch("check_hub.HTTPSConnection")
    def test_redirect_rejected(self, connection):
        connection.return_value.getresponse.return_value.status = 302
        self.assertRaises(CheckError, fetch, "/v1/datasets", "fake", None)
        connection.return_value.request.assert_called_once_with(
            "GET", "/v1/datasets", headers={"X-API-Key": "fake"}
        )

import importlib.util
import io
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from research_data import CheckError, SEASONS, audit, endpoint, snapshot

S = SEASONS[-1]


class ScopeTests(unittest.TestCase):
    def test_boundaries(self):
        self.assertEqual((SEASONS[0], S, len(SEASONS)), ("2006-07", "2024-25", 19))
        for season in ("2025-26", "2026-27", "2024-25&season=2025-26"):
            self.assertRaises(CheckError, endpoint, "games", season)
        self.assertRaises(CheckError, endpoint, "player-features", S)


@unittest.skipUnless(importlib.util.find_spec("pandas") and importlib.util.find_spec("pyarrow"),
                     "Optional research environment")
class ResearchTests(unittest.TestCase):
    def setUp(self):
        import pandas as pd
        self.games = pd.DataFrame([dict(game_id="001", season_id="nba:season:"+S,
            game_type="regular_season", home_team_id="A", away_team_id="B",
            home_score=100, away_score=90)])
        self.features = pd.DataFrame([dict(canonical_game_id="001", canonical_team_id=t,
            season=S, definition_version="historical-features-v1",
            game_type="regular_season") for t in "AB"])
        self.frames = {"games": self.games, "team-features": self.features}
        self.schemas = {k: [[c, "test"] for c in v] for k, v in self.frames.items()}

    def export(self, table, season):
        buf = io.BytesIO()
        self.frames[table].to_parquet(buf, index=False)
        return buf.getvalue()

    def test_pairing(self):
        self.features.loc[1, "canonical_team_id"] = "A"
        report = audit(self.games, self.features, S)
        self.assertEqual((report["missing_pairs"], report["duplicate_pairs"]), (1, 1))

    def test_wrong_partition(self):
        self.features["season"] = "2025-26"
        self.assertRaises(CheckError, audit, self.games, self.features, S)

    def test_cache(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            first = snapshot(self, S, root)
            self.assertEqual(first["missing_pairs"], 0)
            self.assertEqual(first, snapshot(None, S, root))
            (root / S / "games.parquet").write_bytes(b"broken")
            self.assertRaises(CheckError, snapshot, None, S, root)

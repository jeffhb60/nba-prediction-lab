"""Phase 5J replay checks using synthetic audited history, no training or network."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tests import fixtures
if fixtures.READY:
    import pandas as pd
    from nba_prediction_lab.operational import season_replay as sr, features, service
    from nba_prediction_lab.operational.ledger import digest
    from nba_prediction_lab.operational.source import archive
    from tests.operational import test_operational_forecasting as fixture


@unittest.skipUnless(fixtures.READY, "Install requirements-modeling.txt and pyarrow")
class SeasonReplayTests(unittest.TestCase):
    def setUp(self):
        base = fixture.FeatureCycleTests()
        base.setUp()
        self.raw, self.schedule, self.package = base.raw, base.schedule, base.package
        self.x, self.y, self.games, *_ = features.audited(
            self.raw, "2026-12-05", self.package["features"], self.schedule)
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.cache = self.root/"cache"
        self.calls = []

    def predict(self, package, x, slate):
        self.calls.append((str(slate.game_date.iloc[0].date()), package["state"].ratings.through))
        return pd.DataFrame([fixture.estimates() for _ in x.index], index=x.index)

    def run_cache(self, y=None, lineage=None):
        with patch.object(service.current.prod, "forecast", side_effect=self.predict):
            return sr.cached_chronology(self.package, self.x, self.y if y is None else y,
                                        self.games, lineage or {"version":"fixture"}, self.cache)

    def test_full_coverage_and_cache_reuses_all_slates(self):
        original = deepcopy(self.package["state"])
        result, _, hits, misses = self.run_cache()
        self.assertEqual(set(result.index), set(self.x.index))
        self.assertTrue(result.prediction_type.eq("retrospective").all())
        self.assertEqual(hits, 0)
        self.assertEqual(misses, self.games.game_date.nunique())
        self.assertTrue(all(prior < day for day,prior in self.calls))
        self.assertEqual(self.package["state"], original)
        self.calls.clear()
        again, _, hits, misses = self.run_cache()
        self.assertEqual((hits, misses, self.calls), (self.games.game_date.nunique(), 0, []))
        pd.testing.assert_frame_equal(result, again)
        self.assertEqual(self.run_cache(lineage={"version":"different"})[3], self.games.game_date.nunique())

    def test_same_day_label_correction_cannot_change_slate_cache(self):
        first, *_ = self.run_cache()
        self.calls.clear()
        y = self.y.copy()
        idx = y.index[0]
        y.loc[idx, "margin"] *= -1
        y.loc[idx, "home_win"] = int(y.loc[idx,"margin"] > 0)
        changed, _, hits, misses = self.run_cache(y)
        day = self.games.loc[idx,"game_date"]
        self.assertGreaterEqual(hits, 1)
        self.assertGreater(misses, 0)
        self.assertTrue(all(d > str(day.date()) for d,_ in self.calls))
        pd.testing.assert_frame_equal(first.loc[first.game_date==day,list(sr.OUTPUTS)],
                                      changed.loc[changed.game_date==day,list(sr.OUTPUTS)])

    def test_corrupt_cache_is_refused(self):
        self.run_cache()
        next(self.cache.glob("*.json")).write_text('{"payload":{},"sha256":"bad"}')
        with self.assertRaisesRegex(sr.c.Blocked, "checksum mismatch"):
            self.run_cache()

    def test_archived_snapshot_replay_does_not_write_ledger(self):
        manifest = dict(version="synthetic", model_sha256="m", recipes={})
        entry = dict(manifest_sha256="s")
        model = service.model_info(self.package, manifest, entry)
        ledger = service.open_ledger(self.root)
        objects = self.root/service.PRIVATE/"objects"
        files = {k:archive(objects,v.to_parquet(index=False)) for k,v in self.raw.items()}
        files[sr.c.DATASET] = archive(objects,pd.DataFrame(self.schedule.values()).to_parquet(index=False))
        sid = ledger.snapshot(dict(season=sr.c.LIVE, cutoff="2026-12-05", files=files,
            model=model, prior_games=len(self.x), capture_finished=sr.c.stamp(fixture.CLOCK),
            schedule_observed_at=sr.c.stamp(fixture.CLOCK), schedule_digest=digest(self.schedule)))
        ledger.cycle(dict(status="RECONCILE_ONLY", cutoff="2026-12-05",
                          prior_games=len(self.x), snapshot_id=sid))
        ledger.cycle(dict(status="BLOCKED", reason="test"))
        before = ledger.path.read_bytes()
        with patch.object(service.current,"candidate",return_value=(self.package,manifest,entry)), \
             patch.object(service.current.prod,"forecast",side_effect=self.predict), \
             patch.object(sr,"code_lineage",return_value={"fixture":"1"}):
            result = sr.replay(self.root)
            again = sr.replay(self.root)
        self.assertEqual(result["replayed"],len(self.x))
        self.assertEqual(again["inferred_days"],0)
        self.assertEqual(result["run_id"],again["run_id"])
        self.assertEqual(before,ledger.path.read_bytes())
        self.assertEqual(ledger.entries(),([],[]))
        (objects/(files[sr.c.DATASET]+".parquet")).write_bytes(b"tampered")
        with self.assertRaisesRegex(sr.c.Blocked,"checksum mismatch"):
            sr.archived_inputs(self.root)

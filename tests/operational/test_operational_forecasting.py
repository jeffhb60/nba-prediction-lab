"""Lightweight synthetic Phase 4B tests; no Hub network or model fitting."""
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import sqlite3
import unittest
from unittest.mock import Mock, patch

from tests import fixtures

if fixtures.READY:
    import pandas as pd
    from nba_prediction_lab.operational import contract as c, features, reporting, service
    from nba_prediction_lab.operational.ledger import Ledger, digest
    from nba_prediction_lab.operational.source import Source, archive
    from tests.monitoring import test_current_season as fixture_module


CLOCK = datetime(2026, 12, 5, 15, tzinfo=timezone.utc)


def row(gid="nba:game:0022699999", date="2026-12-05", home="nba:team:1", away="nba:team:2",
        state="scheduled", observed=CLOCK, start=None, hs=110, aws=100):
    start = start or date+"T21:00:00Z"
    return dict(contract_version=c.CONTRACT, season=c.LIVE, game_type="regular_season",
                game_id=gid, home_team_id=home, away_team_id=away, game_date=date,
                scheduled_start_utc=start, actual_start_utc=start if state == "final" else None,
                status=state, neutral_site=False, home_score=hs if state == "final" else None,
                away_score=aws if state == "final" else None, snapshot_at_utc=c.stamp(observed),
                scope_complete=True)


def normalize(rows, at=CLOCK):
    return c.schedule(pd.DataFrame(rows), at)


def estimates():
    d = {}
    for role in ("champion", "challenger"):
        d[role+"_home_win"] = .7
        for target, value in (("margin", 8), ("total", 220)):
            k = role+"_"+target
            d[k] = value
            for level, radius in (("80", 10), ("95", 20)):
                d[k+"_lo"+level], d[k+"_hi"+level] = value-radius, value+radius
    return d


@unittest.skipUnless(fixtures.READY, "Install requirements-modeling.txt and pyarrow")
class ContractTests(unittest.TestCase):
    def test_hub_availability_blocks_without_schedule(self):
        hub = Mock(schemas={"games": [], "regular-team-games": []})
        with self.assertRaisesRegex(c.Blocked, "no regular-schedule"):
            c.registry_check(hub)
        hub.schemas[c.DATASET] = list(c.FIELDS.items())
        c.registry_check(hub)
        hub.schemas[c.DATASET].pop()
        with self.assertRaises(c.Blocked):
            c.registry_check(hub)

    def test_schedule_requires_complete_fresh_utc_unique_and_valid_optional_actual_start(self):
        valid = row()
        for k, value in (("scope_complete", False), ("scheduled_start_utc", "2026-12-05"),
                         ("snapshot_at_utc", c.stamp(CLOCK-timedelta(hours=24, seconds=1))),
                         ("snapshot_at_utc", c.stamp(CLOCK+timedelta(seconds=1))),
                         ("game_type", "playoffs"), ("neutral_site", None), ("status", "unknown"),
                         ("home_score", 20), ("actual_start_utc", valid["scheduled_start_utc"])):
            with self.subTest(field=k), self.assertRaises(c.Blocked):
                normalize([dict(valid, **{k:value})])
        for age in (timedelta(hours=1), timedelta(hours=24)):
            self.assertIn(valid["game_id"], normalize([dict(valid, snapshot_at_utc=c.stamp(CLOCK-age))]))
        with self.assertRaises(c.Blocked):
            normalize([valid, valid])
        old = row(date="2026-12-04", state="final")
        self.assertIsNone(normalize([dict(old, actual_start_utc=None)])[old["game_id"]]["actual_start_utc"])
        with self.assertRaises(c.Blocked):
            normalize([dict(old, actual_start_utc="2026-12-05T16:00:00Z")])
        with self.assertRaises(c.Blocked):
            normalize([row(state="final", observed=CLOCK, start="2026-12-05T21:00:00Z") | {"actual_start_utc": None}])
        with self.assertRaises(c.Blocked):
            normalize([dict(old, away_score=110)])

    def test_upcoming_today_only_safe_lead_and_no_neutral_or_postponed(self):
        rows = [row(), row("nba:game:0022699998", date="2026-12-06"),
                dict(row("nba:game:0022699997"), neutral_site=True),
                row("nba:game:0022699996", state="postponed"),
                row("nba:game:0022699995", start="2026-12-05T15:15:00Z")]
        found = c.upcoming(normalize(rows), CLOCK)
        self.assertEqual([r["game_id"] for r in found], [rows[0]["game_id"]])
        with self.assertRaises(c.Blocked):
            c.upcoming(normalize([row(), row("nba:game:0022699998")]), CLOCK)


@unittest.skipUnless(fixtures.READY, "Install requirements-modeling.txt and pyarrow")
class LedgerTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.ledger = Ledger(Path(temp.name)/"ledger.sqlite3")
        self.model = dict(version="synthetic", model_sha256="a", manifest_sha256="b", schema_sha256=digest(["missing"]), feature_columns=["missing"], recipe={})
        self.key = row()["game_id"]
        self.slate = list(normalize([row()]).values())

    def snapshot(self, rows):
        return self.ledger.snapshot(dict(season=c.LIVE, cutoff="2026-12-05",
            schedule_observed_at=next(iter(rows.values()))["snapshot_at_utc"],
            capture_finished=next(iter(rows.values()))["snapshot_at_utc"],
            schedule_digest=digest(rows), eligible_fixtures=rows, model=self.model))

    def issue(self, slate=None, clock=lambda: CLOCK):
        slate = slate or self.slate
        return self.ledger.issue(slate, {r["game_id"]:estimates() for r in slate},
            {r["game_id"]:{"missing":None} for r in slate}, self.model,
            self.snapshot({r["game_id"]:r for r in slate}), "2026-12-05", clock)

    def observe(self, fixture, verified=True, at=CLOCK+timedelta(days=1)):
        rows = normalize([dict(fixture, snapshot_at_utc=c.stamp(at))], at)
        return self.ledger.reconcile(rows, {self.key} if verified else set(),
                                    self.snapshot(rows), lambda:at)

    def test_prediction_is_immutable_and_repeated_quote_is_idempotent(self):
        self.assertEqual(len(self.issue()), 1)
        self.assertEqual(self.issue(), [])
        self.assertEqual(len(self.ledger.entries()[0]), 1)
        saved = self.ledger.entries()[0][0]
        self.assertEqual(saved["timing_policy"], "scheduled-15m-v1")
        self.assertEqual(saved["scheduled_cutoff_utc"], "2026-12-05T20:45:00.000000+00:00")
        for sql in ("UPDATE predictions SET created_at='bad'", "DELETE FROM predictions",
                    "INSERT OR REPLACE INTO predictions SELECT * FROM predictions"):
            with self.assertRaises(sqlite3.IntegrityError), self.ledger.connection() as db:
                db.execute(sql)

    def test_write_rechecks_actual_clock_and_rolls_back_expired_slate(self):
        at = CLOCK + timedelta(minutes=1)
        slate = list(normalize([row(start="2026-12-05T15:16:00Z")]).values())
        with self.assertRaises(c.Blocked):
            self.issue(slate, lambda:at)
        self.assertEqual(self.ledger.entries()[0], [])
        ticks = iter([CLOCK, at])
        with self.assertRaises(c.Blocked):
            self.issue(slate, lambda:next(ticks))
        self.assertEqual(self.ledger.entries()[0], [])

    def test_reconciliation_revisions_metrics_and_no_duplicates(self):
        self.issue()
        first = row(state="final")
        self.observe(first, verified=False)
        self.assertEqual(reporting.report(self.ledger)["counts"]["scored"], 0)
        at = CLOCK + timedelta(days=1, minutes=1)
        self.observe(first, at=at)
        self.assertEqual(self.observe(first, at=at), 0)
        report = reporting.report(self.ledger, lambda:at)
        self.assertEqual(report["counts"]["scored"], 1)
        self.assertAlmostEqual(report["models"]["synthetic"]["lifetime"]["scores"]["champion_margin"]["mae"], 2)
        self.observe(dict(first, home_score=130), at=at+timedelta(minutes=1))
        patched = reporting.report(self.ledger, lambda:at)
        self.assertEqual(patched["models"]["synthetic"]["lifetime"]["scores"]["champion_margin"]["mae"], 22)
        self.assertEqual(len(self.ledger.entries()[1]), 3)
        self.assertEqual(len(self.ledger.entries()[0]), 1)
        with self.assertRaises(c.Blocked):
            self.observe(first, at=at)

    def test_postponement_reschedule_and_actual_early_start_excluded(self):
        self.issue()
        self.observe(row(state="postponed"))
        self.assertEqual(reporting.report(self.ledger)["counts"]["postponed"], 1)
        at = CLOCK + timedelta(days=1, minutes=1)
        self.observe(row(state="final", start="2026-12-05T22:00:00Z"), at=at)
        self.assertEqual(reporting.report(self.ledger)["counts"]["excluded"], 1)
        self.observe(dict(row(state="final"), actual_start_utc="2026-12-05T14:59:00Z"), at=at+timedelta(minutes=1))
        self.assertEqual(reporting.report(self.ledger)["counts"]["excluded"], 1)

    def test_schedule_only_scores_separately_and_later_actual_evidence_reclassifies(self):
        self.issue()
        first = dict(row(state="final"), actual_start_utc=None)
        self.observe(first, verified=False)
        self.assertEqual(reporting.report(self.ledger)["counts"]["scored"], 0)
        at = CLOCK + timedelta(days=1, minutes=1)
        self.observe(first, at=at)
        report = reporting.report(self.ledger, lambda:at)
        self.assertEqual(report["counts"]["scored_schedule_only"], 1)
        self.assertEqual(report["counts"]["scored_actual_verified"], 0)
        self.assertEqual(report["models"]["synthetic"]["lifetime"]["games"], 0)
        self.assertEqual(report["schedule_only_models"]["synthetic"]["lifetime"]["scores"]["champion_margin"]["mae"], 2)
        self.assertIsNone(self.ledger.entries()[1][-1]["fixture"]["actual_start_utc"])
        saved = self.ledger.entries()[0]
        self.observe(row(state="final"), at=at+timedelta(minutes=1))
        report = reporting.report(self.ledger, lambda:at)
        self.assertEqual(report["counts"]["scored_actual_verified"], 1)
        self.assertEqual(report["counts"]["scored_schedule_only"], 0)
        self.assertEqual(report["counts"]["scored"], 1)
        self.assertEqual(self.ledger.entries()[0], saved)
        self.observe(dict(first, actual_start_utc="2026-12-05T14:59:00Z"), at=at+timedelta(minutes=2))
        report = reporting.report(self.ledger, lambda:at)
        self.assertEqual(report["counts"]["excluded"], 1)
        self.assertEqual(report["counts"]["scored"], 0)

    def test_late_quote_excluded_even_if_actual_start_is_missing_or_delayed(self):
        self.issue()
        self.observe(dict(row(state="final"), actual_start_utc=None))
        p, e = self.ledger.entries()
        p[0]["created_at_utc"] = "2026-12-05T20:46:00Z"
        for actual in (None, "2026-12-05T21:30:00Z"):
            e[-1]["fixture"]["actual_start_utc"] = actual
            frame, counts = reporting.qualified(p, e)
            self.assertTrue(frame.empty)
            self.assertEqual(counts["excluded"], 1)

    def test_no_retrospective_rows_enter_performance(self):
        self.issue()
        self.observe(row(state="final"))
        p, e = self.ledger.entries()
        p[0]["prediction_type"] = "retrospective"
        frame, counts = reporting.qualified(p,e)
        self.assertTrue(frame.empty)
        self.assertEqual(counts["excluded"], 1)


@unittest.skipUnless(fixtures.READY, "Install requirements-modeling.txt and pyarrow")
class FeatureCycleTests(unittest.TestCase):
    def setUp(self):
        fixture = fixture_module.CurrentSeasonTests()
        fixture.setUp()
        self.raw, self.schema, self.state = fixture.raw, fixture.schema, fixture.state
        self.package = dict(features=self.schema, state=self.state)
        x,y,g,_ = fixture.inputs()
        rows = []
        for key, r in g.iterrows():
            rows.append(row(key, str(r.game_date.date()), r.home_team_id, r.away_team_id,
                     "final", hs=int((y.loc[key,"total"]+y.loc[key,"margin"])/2),
                     aws=int((y.loc[key,"total"]-y.loc[key,"margin"])/2)))
        _, yall, gall, _ = fixture_module.c.prepare_frames(self.raw, "2026-12-06", self.schema)
        for key, r in gall.loc[gall.game_date == pd.Timestamp("2026-12-05")].iterrows():
            rows.append(row(key, "2026-12-05", r.home_team_id, r.away_team_id))
        # The acquired Hub schedule has no observed actual tipoffs by default.
        self.schedule = normalize([dict(r, actual_start_utc=None) for r in rows])
        self.slate = c.upcoming(self.schedule,CLOCK)
        self.expected = fixture_module.c.prepare_frames(self.raw, "2026-12-06", self.schema)[0]

    def test_future_design_matches_independently_audited_held_back_day(self):
        package, history, league, _ = features.prepare(self.raw, "2026-12-05", self.package, self.schedule)
        x,g = features.design(self.slate, history, league, self.schema)
        pd.testing.assert_frame_equal(x, self.expected.loc[x.index], check_dtype=False, atol=.0000021, rtol=0)
        self.assertEqual(package["state"].ratings.through, "2026-12-03")
        self.assertEqual(self.state.ratings.through, "2026-04-12")
        self.assertEqual(list(x), self.schema)
        self.assertEqual(set(g.index), set(x.index))

    def test_current_day_changes_cannot_enter_predictors(self):
        _, history, league, _ = features.prepare(self.raw, "2026-12-05", self.package, self.schedule)
        old,_ = features.design(self.slate,history,league,self.schema)
        raw = {k:v.copy() for k,v in self.raw.items()}
        for table in ("regular-team-games", "regular-player-games"):
            raw[table].loc[raw[table].GAME_DATE == pd.Timestamp("2026-12-05"),
                          "PTS" if table == "regular-team-games" else "MIN"] = "999"
        _, h2, l2, _ = features.prepare(raw, "2026-12-05", self.package, self.schedule)
        new,_ = features.design(self.slate,h2,l2,self.schema)
        pd.testing.assert_frame_equal(old,new)

    def test_missing_schedule_history_and_mismatched_score_block(self):
        key = next(key for key,r in self.schedule.items() if r["status"]=="final")
        changed = deepcopy(self.schedule)
        del changed[key]
        with self.assertRaisesRegex(c.Blocked, "coverage mismatch"):
            features.prepare(self.raw,"2026-12-05",self.package,changed)
        changed = deepcopy(self.schedule)
        changed[key]["home_score"] += 1
        with self.assertRaisesRegex(c.Blocked, "score or venue mismatch"):
            features.prepare(self.raw,"2026-12-05",self.package,changed)

    def test_mocked_operational_cycle_writes_once_and_no_model_mutation(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = Mock()
            source.history.return_value = self.raw, {"history":"a"}
            first = self.slate[0]
            future = dict(first, game_id="nba:game:0022699998", game_date="2026-12-08",
                          scheduled_start_utc="2026-12-08T21:00:00Z")
            schedule = dict(self.schedule, **{future["game_id"]:future})
            source.schedule.return_value = schedule, "b"
            manifest = dict(version="synthetic",model_sha256="m",recipes={})
            entry = dict(manifest_sha256="s")
            def predict(package,x,game):
                return pd.DataFrame([estimates() for _ in x.index],index=x.index)
            with patch.object(service.current,"candidate",return_value=(self.package,manifest,entry)), patch.object(
                    service.current.prod,"forecast",side_effect=predict):
                a = service.cycle(root, source=source, clock=lambda:CLOCK, allow_local_candidate=True)
                b = service.cycle(root, source=source, clock=lambda:CLOCK, allow_local_candidate=True)
            self.assertEqual(a["status"],"LOCAL_CANDIDATE_CYCLE",a)
            self.assertEqual(a["forecasts_created"],2)
            self.assertEqual(a["advance_previews"],1)
            self.assertEqual(b["forecasts_created"],0)
            self.assertEqual(service.open_ledger(root).status()["predictions"],2)
            self.assertEqual(self.state.ratings.through,"2026-04-12")

    def test_advance_previews_use_same_observed_state_without_ledger_predictions(self):
        package, history, league, _ = features.prepare(self.raw, "2026-12-05", self.package, self.schedule)
        first = self.slate[0]
        later = dict(first, game_id="nba:game:0022699998", game_date="2026-12-08",
                     scheduled_start_utc="2026-12-08T21:00:00Z")
        again = dict(later, game_id="nba:game:0022699999", game_date="2027-03-13",
                     scheduled_start_utc="2027-03-13T21:00:00Z")
        outside = dict(again, game_id="nba:game:0022699997", game_date="2027-03-14",
                       scheduled_start_utc="2027-03-14T21:00:00Z")
        inputs = []
        def predict(pkg, x, games):
            inputs.append(x.reset_index(drop=True))
            return pd.DataFrame([estimates() for _ in x.index], index=x.index)
        expected, _ = features.design([first], history, league, self.schema)
        with patch.object(service.current.prod, "forecast", side_effect=predict):
            result = service.advance_previews({r["game_id"]:r for r in (first,later,again,outside)},
                                              "2026-12-05", package, history, league, self.schema, lambda:CLOCK)
        self.assertEqual(set(result), {later["game_id"],again["game_id"]})
        self.assertEqual(result[later["game_id"]]["fixture"]["game_date"],"2026-12-08")
        for x in inputs:
            pd.testing.assert_frame_equal(x, expected.reset_index(drop=True))
        self.assertEqual(package["state"].ratings.through,"2026-12-03")

    def test_missing_schedule_blocks_before_candidate_and_records_status(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = Mock()
            source.check.side_effect = c.Blocked("schedule unavailable")
            with patch.object(service.current,"candidate") as candidate:
                result = service.cycle(root, source=source, clock=lambda:CLOCK, allow_local_candidate=True)
                candidate.assert_not_called()
            self.assertEqual(result["status"],"BLOCKED")
            self.assertEqual(service.open_ledger(root).status()["predictions"],0)
            self.assertEqual(service.open_ledger(root).status()["last_cycle"]["reason"],"schedule unavailable")

    def test_inconsistent_today_exports_do_not_change_prior_history(self):
        raw = {k:v.copy() for k,v in self.raw.items()}
        raw["regular-player-games"] = raw["regular-player-games"].loc[
            raw["regular-player-games"].GAME_DATE < pd.Timestamp("2026-12-05")]
        _, h, l, _ = features.prepare(raw, "2026-12-05", self.package, self.schedule)
        x,_ = features.design(self.slate,h,l,self.schema)
        pd.testing.assert_frame_equal(x, self.expected.loc[x.index], check_dtype=False, atol=.0000021, rtol=0)

    def test_changed_tipoff_during_inference_does_not_get_old_quote(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = Mock()
            source.history.return_value = self.raw, {"history":"a"}
            final = deepcopy(self.schedule)
            changed = self.slate[0]["game_id"]
            final[changed]["scheduled_start_utc"] = c.stamp(CLOCK+timedelta(hours=7))
            source.schedule.side_effect = [(self.schedule,"a"),(final,"b")]
            manifest = dict(version="synthetic",model_sha256="m",recipes={})
            with patch.object(service.current,"candidate",return_value=(self.package,manifest,{"manifest_sha256":"s"})), patch.object(
                    service.current.prod,"forecast",side_effect=lambda package,x,game: pd.DataFrame(
                        [estimates() for _ in x.index],index=x.index)):
                result = service.cycle(root, source=source, clock=lambda:CLOCK, allow_local_candidate=True)
            self.assertEqual(result["forecasts_created"],1)
            self.assertEqual(result["missed_or_changed"],1)

    def test_private_source_archive_detects_mutation(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            key = archive(folder,b"synthetic bytes")
            self.assertEqual(archive(folder,b"synthetic bytes"),key)
            self.assertEqual(len(list(folder.iterdir())),1)
            (folder/(key+".parquet")).write_bytes(b"changed")
            with self.assertRaises(c.Blocked):
                archive(folder,b"synthetic bytes")

    def test_schedule_reader_uses_explicit_hub_export_and_checks_schema(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            frame = pd.DataFrame([row()])
            hub = Mock(schemas={c.DATASET:list(c.FIELDS.items()),
                       **{k:[] for k in fixture_module.c.TABLES}})
            hub.refresh_export.return_value = frame.to_parquet(index=False)
            source = Source(root,hub)
            rows, key = source.schedule(lambda:CLOCK)
            hub.refresh_export.assert_called_once_with(c.DATASET,c.LIVE)
            self.assertEqual(set(rows),{row()["game_id"]})
            self.assertTrue((root/(key+".parquet")).is_file())
            hub.refresh_export.return_value = frame.drop(columns=["actual_start_utc"]).to_parquet(index=False)
            with self.assertRaisesRegex(c.Blocked,"schema changed"):
                source.schedule(lambda:CLOCK)

    def test_verify_receipt_and_source_object_tamper(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            ledger = service.open_ledger(root)
            objects = root/service.PRIVATE/"objects"
            key = archive(objects,b"local synthetic")
            ledger.snapshot({"files":{"synthetic":key}})
            self.assertEqual(service.verify(root)["objects"],1)
            (objects/(key+".parquet")).write_bytes(b"changed")
            with self.assertRaises(c.Blocked):
                service.verify(root)

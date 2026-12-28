"""Offline architecture regression tests; no Hub, model training or real holdout."""
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from nba_prediction_lab.execution import engine
from nba_prediction_lab.execution.registry import REGISTRY, select, validate_registry
from nba_prediction_lab.shared import lineage
from nba_prediction_lab.shared.paths import ROOT, find_root


class RunnerTests(unittest.TestCase):
    def test_catalog_and_selectors(self):
        validate_registry()
        self.assertEqual(len(REGISTRY), 40)
        self.assertEqual([n.number for n in select("1-5,12,35-39")],
                         [1, 2, 3, 4, 5, 12, 35, 36, 37, 38, 39])
        self.assertEqual([n.number for n in select("35,37,39,35")], [35, 37, 39])
        self.assertEqual([n.number for n in select(group="holdout")], [32, 33, 34])
        self.assertEqual(len(select(all_notebooks=True)), 40)
        for invalid in ("", "3-1", "40", "1,,2", "../1", "1-2-3"):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                select(invalid)
        with self.assertRaises(ValueError):
            select("1", group="holdout")
        self.assertEqual(find_root(ROOT/REGISTRY[37].path), ROOT)

    def test_safety_before_data_or_subprocess(self):
        with patch.object(engine, "require_libraries") as libs, \
                patch.object(engine, "paths_for") as paths, \
                patch.object(engine.subprocess, "run") as process, self.assertRaises(PermissionError):
            engine.run(select(all_notebooks=True))
        libs.assert_not_called()
        paths.assert_not_called()
        process.assert_not_called()
        for number in (6, 32, 33, 34, 35, 38, 39):
            with self.subTest(number=number), self.assertRaises(PermissionError):
                engine.authorize(select(str(number)), allow_training=True)
        with self.assertRaises(PermissionError):
            engine.authorize(select("35"), confirm_holdout="2025-26")
        engine.authorize(select("35"), allow_training=True, confirm_holdout="2025-26")

    def test_dry_run_from_unrelated_cwd(self):
        with TemporaryDirectory() as tmp:
            result = subprocess.run([sys.executable, str(ROOT/"runner.py"), "notebooks",
                                     "run", "--all", "--dry-run"], cwd=tmp,
                                    capture_output=True, text=True, check=True)
            self.assertIn("39 monitoring", result.stdout)
            self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_content_cache_and_tamper(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            entry = REGISTRY[0]
            for path, text in ((entry.path, "source"), ("data/hub-v1/sample", "input"),
                               (engine.rendered_path(entry), "rendered")):
                target = root/path
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(text)
            self.assertFalse(engine.valid_cache(root, entry))
            engine.write_receipt(root, entry, {"status":"completed",
                                               "fingerprint":engine.fingerprint(root, entry)})
            self.assertTrue(engine.valid_cache(root, entry))
            (root/"data/hub-v1/sample").write_text("different")
            self.assertFalse(engine.valid_cache(root, entry))
            engine.write_receipt(root, entry, {"status":"running"})
            self.assertFalse(engine.valid_cache(root, entry))

    def test_dependency_validation_before_child(self):
        with TemporaryDirectory() as tmp, patch.object(engine, "require_libraries"), \
                patch.object(engine.subprocess, "run") as process:
            with self.assertRaises(FileNotFoundError):
                engine.run(select("0"), root=Path(tmp))
            process.assert_not_called()
            self.assertFalse((Path(tmp)/engine.STATE/"execution.lock").exists())

    def test_resume_skips_completed_and_retries_failed(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            entry = REGISTRY[0]
            for rel in (entry.path, "data/hub-v1/sample"):
                path = root/rel
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("fixture")
            def complete(*args, **kwargs):
                out = root/engine.rendered_path(entry)
                out.parent.mkdir(parents=True, exist_ok=True)
                out.write_text("rendered")
            with patch.object(engine, "require_libraries"), patch.object(engine.subprocess, "run", side_effect=complete) as child:
                engine.run((entry,), root=root)
                self.assertEqual(engine.run((entry,), root=root, resume=True)[0][1], "cached")
                self.assertEqual(child.call_count, 1)
                (root/"data/hub-v1/sample").write_text("new")
                engine.run((entry,), root=root, resume=True)
                self.assertEqual(child.call_count, 2)


class LineageTests(unittest.TestCase):
    def test_exact_migration_pairs_and_tamper(self):
        name = "production_refit.py"
        pair = lineage.MIGRATIONS[name]
        self.assertNotEqual(pair["before"], pair["after"])
        for expected in pair["before"]:
            self.assertTrue(lineage.code_matches(ROOT, {name:expected}))
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root/"src/nba_prediction_lab/production"/name
            target.parent.mkdir(parents=True)
            target.write_bytes(lineage.source_path(ROOT,name).read_bytes()+b"\n# changed\n")
            self.assertFalse(lineage.code_matches(root, {name:pair["before"][0]}))
        self.assertFalse(lineage.code_matches(ROOT, {name: "0"*64}))

    def test_matches_all_non_code_fields(self):
        key = "current_season.py"
        before = lineage.MIGRATIONS[key]["before"][0]
        old = {"source": {"snapshot": "a"}, "code": {key:before}}
        new = {"source": {"snapshot": "a"}, "code": {key:lineage.source_digest(ROOT,key)}}
        self.assertTrue(lineage.same_context(ROOT,old,new))
        self.assertFalse(lineage.same_context(ROOT,old,dict(new,source={"snapshot":"b"})))


@unittest.skipUnless(all(importlib.util.find_spec(n) for n in ("pandas","numpy","sklearn","joblib")),
                     "Install requirements-modeling.txt")
class SerializationTests(unittest.TestCase):
    def test_legacy_joblib_and_module_identity(self):
        import joblib
        import pandas as pd
        import numpy as np
        import selection_lab as old
        from nba_prediction_lab.research import selection_lab as canonical

        self.assertIs(old, canonical)
        frame = pd.DataFrame({"a":[0.2,0.7], "b":[0.7,0.1], "history":[0,10]})
        model = canonical.Forecast("fade")
        expected = model.predict(frame)
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/"legacy.joblib"
            # Force the original serialized module name rather than a new package pickle.
            with patch.object(canonical.Forecast, "__module__", "selection_lab"):
                joblib.dump(model,path)
            before = engine.file_hash(path)
            restored = joblib.load(path)
            self.assertIs(type(restored),canonical.Forecast)
            np.testing.assert_allclose(restored.predict(frame),expected,rtol=0,atol=0)
            self.assertEqual(engine.file_hash(path),before)

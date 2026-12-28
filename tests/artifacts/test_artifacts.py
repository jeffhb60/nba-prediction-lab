"""Synthetic artifact safety, checksums and archive recovery."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from nba_prediction_lab.artifacts import management as m
from nba_prediction_lab.artifacts.catalog import safe, inventory
from nba_prediction_lab.execution.registry import REGISTRY
from nba_prediction_lab.execution.engine import receipt_path, rendered_path


class ArtifactTests(unittest.TestCase):
    def setUp(self):
        t=TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root=Path(t.name)
        # Exercise an alternate root spelling on POSIX too. Windows CI can
        # supply the equivalent short (8.3) spelling via TemporaryDirectory.
        if os.name != "nt":
            alias_dir=TemporaryDirectory()
            self.addCleanup(alias_dir.cleanup)
            alias=Path(alias_dir.name)/"checkout-alias"
            alias.symlink_to(self.root,target_is_directory=True)
            self.root=alias
        self.receipt=receipt_path(REGISTRY[21]).as_posix()
        self.rendered=rendered_path(REGISTRY[21]).as_posix()
        self.other=rendered_path(REGISTRY[7]).as_posix()
        self.protected=("data/holdout-v1/2025-26/labels.parquet",
                        "data/development-v1/predictors.parquet",
                        "artifacts/production/verified/model.joblib",
                        "results/holdout/2025-26/33_evaluation.json",
                        "results/local/tuning/linear.json", "results/local/28_selection.json",
                        ".secrets", "workspace/notebook-runs/unknown.json",
                        rendered_path(REGISTRY[32]).as_posix(), receipt_path(REGISTRY[6]).as_posix())
        for p in (self.receipt,self.rendered,self.other,*self.protected):
            target=self.root/p
            target.parent.mkdir(parents=True,exist_ok=True)
            target.write_text(p,encoding="utf-8")

    def test_catalog_and_preview(self):
        unknown=self.root/"artifacts/runs/unregistered"
        unknown.mkdir(parents=True)
        paths={i.path for i in inventory(self.root)}
        self.assertIn(self.receipt,paths)
        self.assertNotIn("artifacts/runs/unregistered",paths)
        self.assertNotIn(".secrets",paths)
        self.assertIsNone(m.clean(self.root,group="tuning"))
        self.assertTrue((self.root/self.receipt).exists())
        self.assertFalse((self.root/m.ARCHIVES).exists())

    def test_clean_archive_restore_and_protected(self):
        name=m.clean(self.root,group="tuning",confirm="CLEAN")
        self.assertFalse((self.root/self.receipt).exists())
        self.assertFalse((self.root/self.rendered).exists())
        self.assertTrue((self.root/self.other).exists())
        for path in self.protected:
            self.assertEqual((self.root/path).read_text(encoding="utf-8"),path)
        _,rows=m.verify_archive(self.root,name)
        self.assertEqual({r["path"] for r in rows},{self.receipt,self.rendered})
        m.restore(self.root,name=name)
        self.assertFalse((self.root/self.receipt).exists())
        m.restore(self.root,name=name,confirm="RESTORE")
        self.assertEqual((self.root/self.rendered).read_text(),self.rendered)

    def test_temporary_level_and_all(self):
        m.clean(self.root,level="temporary",confirm="CLEAN")
        self.assertFalse((self.root/self.receipt).exists())
        self.assertTrue((self.root/self.rendered).exists())
        m.clean(self.root,confirm="CLEAN")
        self.assertFalse((self.root/self.other).exists())
        self.assertTrue(all((self.root/p).exists() for p in self.protected))

    def test_archive_copy_and_tamper(self):
        name=m.archive(self.root,group="tuning",apply=True)
        folder,rows=m.verify_archive(self.root,name)
        self.assertTrue((self.root/"results/local/tuning/linear.json").exists())
        self.assertTrue(any(r["payload"]=="payload/results/development/tuning/linear.json" for r in rows))
        self.assertTrue(all(not r["path"].startswith("data/holdout") for r in rows))
        (folder/rows[0]["payload"]).write_text("corrupt")
        with self.assertRaises(ValueError):
            m.verify_archive(self.root,name)

    def test_restore_conflict_and_lock(self):
        name=m.clean(self.root,group="tuning",confirm="CLEAN")
        (self.root/self.rendered).write_text("new version")
        with self.assertRaises(ValueError):
            m.restore(self.root,name=name,confirm="RESTORE")
        self.assertEqual((self.root/self.rendered).read_text(),"new version")
        with m.writer(self.root):
            with self.assertRaises(FileExistsError):
                m.clean(self.root,confirm="CLEAN")

    def test_unsafe_paths(self):
        for bad in ("../outside","/root","C:/outside","workspace/../outside","workspace\\outside"):
            with self.subTest(bad=bad),self.assertRaises(ValueError):
                safe(self.root,bad)
        if os.name != "nt":
            linked=self.root/"workspace/linked-secret.json"
            linked.symlink_to(self.root/".secrets")
            with self.assertRaises(ValueError):
                safe(self.root,"workspace/linked-secret.json")

"""Tiny synthetic rebuilds, stable run identities, comparisons and protection gates."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import unittest

from tests import fixtures
from nba_prediction_lab.reproducibility import rebuild as r
from nba_prediction_lab.reproducibility.compare import compare, read, run_inventory
from nba_prediction_lab.execution.engine import file_hash


@unittest.skipUnless(fixtures.READY,"Install requirements-modeling.txt")
class ReproducibilityTests(unittest.TestCase):
    def setUp(self):
        from nba_prediction_lab.research import experiments as lab
        self.lab=lab
        self.a=fixtures.ExperimentFixture()
        self.b=fixtures.ExperimentFixture()
        for f in (self.a,self.b):
            f.setUp()
            self.addCleanup(f.doCleanups)
            manifest=f.folder/"manifest.json"
            meta=lab.read(manifest)
            meta["timing_audit"]="synthetic"
            lab.write(manifest,meta)
            audit=lab.read(f.audit)
            audit["dataset_manifest_sha256"]=lab.digest(manifest)
            lab.write(f.audit,audit)
            key=lab.register("fixture",*f.fit(),root=f.root)
            lab.write(f.root/"results/local/28_selection.json",
                dict(rules={"version":"synthetic"}, status="development_selection_only",
                     holdout_opened=False, decisions={"home_win":{"champion":"fixture","champion_id":key}},
                     results=[dict(target="home_win",model="fixture",run_id=key,scores={"brier":.25})]))

    def test_fresh_ids_equivalent(self):
        a,b=run_inventory(self.a.root),run_inventory(self.b.root)
        self.assertNotEqual(next(iter(a.values()))[0][0],next(iter(b.values()))[0][0])
        report=compare(self.a.root,self.b.root)
        self.assertEqual(report["status"],"PASS")
        self.assertEqual(report["counts"],{"features":1,"labels":1,"runs":1,"selection":1})

    def test_prediction_and_selection_difference(self):
        import pandas as pd
        rows=run_inventory(self.b.root)
        _,row,path=next(iter(rows.values()))[0]
        frame=pd.read_parquet(self.b.root/path)
        frame.iloc[0,frame.columns.get_loc("prediction")]=.8
        frame.to_parquet(self.b.root/path)
        # Simulate a valid new prediction artifact, not merely a corrupted file.
        row["predictions_sha256"]=file_hash(self.b.root/path)
        self.lab.write((self.b.root/path).with_name("run.json"),row)
        selected=self.lab.read(self.b.root/"results/local/28_selection.json")
        selected["decisions"]["home_win"]["champion"]="different"
        self.lab.write(self.b.root/"results/local/28_selection.json",selected)
        report=compare(self.a.root,self.b.root)
        self.assertEqual(report["status"],"FAIL")
        self.assertEqual(report["counts"]["runs"],0)
        self.assertEqual(report["counts"]["selection"],0)

    def test_exact_label_difference(self):
        import pandas as pd
        p=self.b.root/"data/development-v1/labels.parquet"
        frame=pd.read_parquet(p)
        frame.iloc[0,frame.columns.get_loc("margin")]+=1
        frame.to_parquet(p)
        self.assertEqual(compare(self.a.root,self.b.root)["counts"]["labels"],0)

    def test_preview_and_training_gate(self):
        self.assertIsNone(r.rebuild(self.a.root))
        with self.assertRaises(PermissionError):
            r.rebuild(self.a.root,execute=True)
        self.assertFalse((self.a.root/r.REBUILDS).exists())

    def test_isolated_workflow_and_report(self):
        import shutil
        source=self.a.root
        if os.name != "nt":
            alias_dir=TemporaryDirectory()
            self.addCleanup(alias_dir.cleanup)
            alias=Path(alias_dir.name)/"checkout-alias"
            alias.symlink_to(source,target_is_directory=True)
            source=alias
        for name in r.SOURCE_FILES:
            (source/name).write_text("fixture")
        (source/"src").mkdir()
        (source/"src/fixture.py").write_text("# synthetic source")
        (source/".secrets").write_text("not copied")
        raw="data/hub-v1/synthetic/manifest.json"
        (source/raw).parent.mkdir(parents=True)
        (source/raw).write_text("frozen")
        def simulate(checkout,*args):
            self.assertTrue(checkout.is_relative_to(source.resolve()/r.REBUILDS))
            self.assertEqual((checkout/"src/fixture.py").read_text(),"# synthetic source")
            self.assertFalse((checkout/".secrets").exists())
            self.assertFalse((checkout/"data/holdout-v1").exists())
            if args[:2]==("notebooks","run"):
                for path in ("data/development-v1","artifacts","results"):
                    target=checkout/path
                    target.parent.mkdir(parents=True,exist_ok=True)
                    shutil.copytree(self.b.root/path,target)
        with patch.object(r,"frozen_inputs",return_value=[raw]), \
                patch("nba_prediction_lab.evaluation.holdout_replay.selected"), \
                patch.object(r,"invoke",side_effect=simulate) as worker:
            name=r.rebuild(source,execute=True,allow_training=True,cached=True)
            self.assertEqual(worker.call_count,3)
        result=r.reproduce(source,run_id=name)
        self.assertEqual(result["status"],"PASS")
        self.assertTrue((source/f"results/reproducibility/{name}.json").exists())
        captured=source/r.REBUILDS/name/"reference"/"data/development-v1/labels.parquet"
        captured.write_bytes(b"tampered")
        with self.assertRaises(ValueError):
            r.reproduce(source,run_id=name)

"""Shared synthetic development export and training fixture."""
import importlib.util
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

READY = all(importlib.util.find_spec(p) for p in ("sklearn", "pandas", "pyarrow", "joblib"))
if READY:
    import numpy as np
    import pandas as pd
    from sklearn.dummy import DummyClassifier, DummyRegressor
    from sklearn.impute import SimpleImputer
    from sklearn.pipeline import make_pipeline
    import experiments as lab


class ExperimentFixture(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.folder = self.root / "data/development-v1"
        self.folder.mkdir(parents=True)
        idx = pd.Index([str(i) for i in range(38)], name="game_id")
        self.x = pd.DataFrame(0., index=idx, columns=list(lab.dictionary()))
        self.x.iloc[0, 0] = np.nan
        self.y = pd.DataFrame(dict(season=np.repeat(lab.SEASONS, 2),
                                   home_win=[0, 1]*19, margin=[-1, 1]*19, total=201), index=idx)
        self.y["game_date"] = pd.to_datetime(self.y.season.str[:4] + "-12-01")
        meta = dict(rows=38, feature_version=lab.VERSION, sources=dict.fromkeys(lab.SEASONS),
                    columns=list(self.x), locked_season="2025-26",
                    folds={s: dict(train=len(t), validation=2) for s,t,v in lab.folds(self.y)})
        for name, frame in (("predictors", self.x), ("labels", self.y)):
            path = self.folder / (name+".parquet")
            frame.to_parquet(path)
            meta[name+"_sha256"] = lab.digest(path)
        lab.write(self.folder / "manifest.json", meta)
        self.audit = self.folder.parent / "integrity-report.json"
        lab.write(self.audit, dict(feature_version=lab.VERSION, status="REPLAY_MATCH",
                  mismatches={}, dataset_manifest_sha256=lab.digest(self.folder / "manifest.json"),
                  seasons={s: dict(rows=2, hub_mismatches={}, predictor_mismatches={},
                                   unexpected_missing={}) for s in lab.SEASONS}))

    def fit(self):
        return lab.fit_experiment(make_pipeline(SimpleImputer(), DummyClassifier()),
                                  "home_win", list(self.x)[:2], root=self.root, window=3)

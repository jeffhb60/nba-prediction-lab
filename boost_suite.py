"""CPU boosters and matched development-only comparisons for Notebooks 17–20."""
from importlib import import_module
from time import perf_counter

import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, ClassifierMixin, RegressorMixin
from sklearn.pipeline import Pipeline
from sklearn.utils.validation import check_is_fitted
from threadpoolctl import threadpool_limits

import cold_start as cold
import experiments as lab
import forest_baseline as rf
import hist_baseline as hist
import logistic_baseline as logistic
import training_windows as windows

LIBRARIES = {"XGBoost": ("xgboost", "3.1.3"), "LightGBM": ("lightgbm", "4.6.0"),
             "CatBoost": ("catboost", "1.2.10")}
PREFIX = {hist.NAME: "hgb", "XGBoost": "xgb", "LightGBM": "lgbm", "CatBoost": "cat"}
REPORT = lab.MASTER.parent / "20_model_comparison.json"


def backend(family):
    name, version = LIBRARIES[family]
    package = import_module(name)
    if package.__version__ != version:
        raise ValueError(f"Install {name}=={version} from requirements-boosting.txt")
    return package


def settings(family):
    if family == "XGBoost":
        return dict(n_estimators=100, learning_rate=.05, max_depth=4, min_child_weight=5,
                    tree_method="hist", reg_lambda=1., random_state=42, n_jobs=1)
    if family == "LightGBM":
        return dict(n_estimators=100, learning_rate=.05, num_leaves=15, min_child_samples=30,
                    reg_lambda=1., deterministic=True, force_col_wise=True, verbosity=-1,
                    random_state=42, n_jobs=1)
    if family == "CatBoost":
        return dict(iterations=100, learning_rate=.05, depth=4, l2_leaf_reg=3.,
                    random_seed=42, thread_count=1, allow_writing_files=False, verbose=False)
    raise ValueError("Unknown family")


class _Boost(BaseEstimator):
    """Expose consistent sklearn cloning and guard third-party versions at prediction."""
    def __init__(self, family, params):
        self.family = family
        self.params = params

    def fit(self, X, y, sample_weight=None):
        module = backend(self.family)
        self.version_ = module.__version__
        self.feature_names_in_ = np.asarray(X.columns, dtype=object)
        self.n_features_in_ = len(self.feature_names_in_)
        name = {"XGBoost": "XGB", "LightGBM": "LGBM", "CatBoost": "CatBoost"}[self.family]
        classifier = isinstance(self, ClassifierMixin)
        cls = getattr(module, name + ("Classifier" if classifier else "Regressor"))
        self.model_ = cls(**self.params)
        self.model_.fit(X.astype("float64"), np.asarray(y, dtype=int if classifier else float),
                        sample_weight=sample_weight)
        if classifier:
            self.classes_ = np.asarray(self.model_.classes_)
            if self.classes_.tolist() != [0, 1]:
                raise ValueError("Expected binary classes 0 and 1")
        return self

    def checked(self, X):
        check_is_fitted(self, "model_")
        if (backend(self.family).__version__ != self.version_
                or list(X) != list(self.feature_names_in_)):
            raise ValueError("Booster environment or feature order mismatch")
        return X.astype("float64")

    def predict(self, X):
        return np.asarray(self.model_.predict(self.checked(X)), dtype=float).reshape(-1)


class WinModel(ClassifierMixin, _Boost):
    def predict_proba(self, X):
        return np.asarray(self.model_.predict_proba(self.checked(X)), dtype=float)


class PointsModel(RegressorMixin, _Boost):
    pass


def pipeline(family, target):
    if target not in cold.PLAN:
        raise ValueError("Unknown target")
    cls = WinModel if target == "home_win" else PointsModel
    return Pipeline([("boost", cls(family, settings(family)))])


def slug(family, target):
    return f"{PREFIX[family]}-{target.replace('_', '-')}-prior-v1"


def reference(root, data, target, family, controls):
    """Load only a matching base run and verify the full paired prediction series."""
    x, y, fp, extra, _ = data
    name = slug(family, target)
    required = dict(name=name, target=target, stage="base", dataset=fp,
                    window=cold.PLAN[target][0], variant="prior", protocol=cold.PROTOCOL,
                    versions=lab.versions(), model_columns=list(cold.design(x, extra, target, "prior")))
    if family == hist.NAME:
        required.update(family="hist-gradient", reference_id=controls["Linear"][0],
                        forest_id=controls["Random Forest"][0], extra_id=controls["Extra Trees"][0])
    else:
        required.update(family=family, library_version=LIBRARIES[family][1], params=settings(family),
                        references={k: v[0] for k, v in controls.items()})
    candidates = [r for r in lab.read(root / lab.MASTER)["runs"]
                  if r["name"] == name and r["dataset"] == fp and r["stage"] == "base"]
    for entry in sorted(candidates, key=lambda r: r["created"], reverse=True):
        key = entry["run_id"]
        folder = root / "artifacts/runs" / key
        row = lab.read(folder / "run.json")
        if any(row.get(k) != v for k, v in required.items()):
            continue
        path = folder / "validation.parquet"
        if lab.digest(path) != row["predictions_sha256"]:
            raise ValueError(f"Changed predictions for {name}")
        frame = pd.read_parquet(path)
        windows.verify(root, key, frame)
        hist.frames(controls, frame)
        scores = lab.metrics(target, frame.actual, frame.prediction)
        if scores != row["pooled"] or scores != entry["pooled"]:
            raise ValueError(f"Changed scores for {name}")
        return key, frame
    raise ValueError(f"No matching {name}. Run its notebook on the same export first.")


def baselines(root, data, target):
    refs = hist.controls(root, data, target)
    refs[hist.NAME] = reference(root, data, target, hist.NAME, refs)
    return refs


def save(root, model, oof, summary):
    name = slug(summary["family"], summary["target"])
    for path in (root / "artifacts/runs").glob("*/run.json"):
        row = lab.read(path)
        if (row["name"] == name and row["dataset"] == summary["dataset"]
                and row["versions"] == lab.versions() and row.get("references") == summary["references"]):
            if any(row.get(k) != v for k, v in summary.items()):
                raise ValueError("Baseline changed. Use a new version for a different configuration.")
            key = row["run_id"]
            break
    else:
        key = lab.register(name, model, oof, summary, root=root)
    windows.verify(root, key, oof)
    lab.rebuild(root)
    return key


def run(root, data, target, family, estimator, refs):
    booster = estimator.named_steps["boost"]
    if booster.family != family or booster.params != settings(family):
        raise ValueError("Fixed baselines only")
    x, _, _, extra, state = data
    with threadpool_limits(limits=1):
        start = perf_counter()
        model, oof, summary = cold.fit(data, target, "prior", estimator)
        elapsed = perf_counter()-start
        hist.frames(refs, oof)
        summary.update(family=family, library_version=LIBRARIES[family][1], params=settings(family),
                       references={k: v[0] for k, v in refs.items()})
        key = save(root, model, oof, summary)
        sample = cold.design(x.tail(256), extra.tail(256), target, "prior")
        lab.predict(model.pipeline, target, sample)
        times = []
        for _ in range(5):
            start = perf_counter()
            lab.predict(model.pipeline, target, sample)
            times.append(1000*(perf_counter()-start))
        teams = sorted(state.ratings.ratings)
        probe = x[cold.base(target)].tail(1).assign(season=state.ratings.season,
            game_date=pd.Timestamp(state.ratings.through)+pd.Timedelta(days=1),
            home_team_id=teams[0], away_team_id=teams[1])
        np.testing.assert_allclose(lab.infer(key, probe, root), lab.predict(model, target, probe),
                                   rtol=0, atol=1e-10)
    return key, oof, dict(fit_and_validate_s=elapsed, batch_rows=len(sample),
                          warm_batch_ms=float(np.median(times)))


def score(data, target, entries):
    x, y, _, _, _ = data
    metric = windows.PRIMARY[target]
    ref = entries["Linear"][1]
    history = logistic.history_band(x, ref.index)
    pooled, folds, bands, early, calibration, residuals = [], [], [], [], [], {}
    for name, (key, frame) in entries.items():
        pd.testing.assert_frame_equal(ref[["season", "actual"]], frame[["season", "actual"]])
        row = dict(model=name, run_id=key, games=len(frame),
                   **lab.metrics(target, frame.actual, frame.prediction))
        residuals[name] = frame.prediction-frame.actual
        if target == "home_win":
            table, ece = rf.reliability(frame)
            row["ece_pp"] = float(ece)
            calibration.extend(table.rename_axis("range").reset_index().assign(
                model=name, interval=table.index.astype(str)).drop(columns="range").to_dict("records"))
        else:
            row["p90_abs_error"] = residuals[name].abs().quantile(.9)
        pooled.append(row)
        for season, block in frame.groupby("season"):
            folds.append(dict(model=name, season=season,
                              loss=lab.metrics(target, block.actual, block.prediction)[metric]))
            small = block.loc[history.loc[block.index].isin(["0–4", "5–9"])]
            if len(small):
                early.append(dict(model=name, season=season, games=len(small),
                                  loss=lab.metrics(target, small.actual, small.prediction)[metric]))
        for band, block in frame.groupby(history, observed=True):
            bands.append(dict(model=name, history=band, games=len(block),
                              **lab.metrics(target, block.actual, block.prediction)))
    by_year = pd.DataFrame(folds).pivot(index="season", columns="model", values="loss")
    board = pd.DataFrame(pooled).set_index("model").sort_values(metric, kind="stable")
    board["gain_vs_linear"] = board.loc["Linear", metric]-board[metric]
    board["wins_vs_linear"] = by_year.lt(by_year.Linear, axis=0).sum()
    board["worst_gain"] = by_year.rsub(by_year.Linear, axis=0).min()
    return dict(leaderboard=board.reset_index(), seasons=by_year.reset_index(),
                history=pd.DataFrame(bands), early=pd.DataFrame(early),
                calibration=pd.DataFrame(calibration),
                residual_correlation=pd.DataFrame(residuals).corr().rename_axis("model").reset_index())


def all_results(root, data):
    result = {}
    for target in lab.TARGETS:
        controls = baselines(root, data, target)
        entries = dict(controls)
        for family in LIBRARIES:
            entries[family] = reference(root, data, target, family, controls)
        result[target] = score(data, target, entries)
    return result


def diagnostics(root, key, timing, ranking):
    """Keep aggregate diagnostics separate from immutable model artifacts."""
    import json
    path = root / REPORT.parent / "boost_diagnostics" / (key + ".json")
    lab.write(path, dict(run_id=key, timing=timing, importance_season=lab.SEASONS[-1],
                         importance=json.loads(ranking.reset_index().to_json(
                             orient="records", double_precision=12))))


def collect_diagnostics(root, results):
    details = {}
    for target, tables in results.items():
        details[target] = {}
        for row in tables["leaderboard"].itertuples():
            if row.model in LIBRARIES:
                path = root / REPORT.parent / "boost_diagnostics" / (row.run_id + ".json")
                if not path.is_file():
                    raise ValueError(f"Finish the {row.model} notebook before comparing.")
                diagnostic = lab.read(path)
                if diagnostic["run_id"] != row.run_id:
                    raise ValueError("Mismatched diagnostic run")
                details[target][row.model] = diagnostic
    return details

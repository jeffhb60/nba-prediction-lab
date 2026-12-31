"""Authoritative notebook catalog. Dependencies are evidence requirements, not auto-run requests."""
from dataclasses import dataclass
from pathlib import Path

from nba_prediction_lab.shared.paths import ROOT

DEV = ("data/development-v1", "data/integrity-report.json")
HUB = ("data/hub-v1",)
RUNS = ("artifacts/runs", "artifacts/registry.json", "results/local/model_results.json")
HOLD = ("data/holdout-v1/2025-26",)
REPLAY = ("results/holdout/2025-26/protocol.json",
          "results/holdout/2025-26/replay/32_replay.json",
          "results/holdout/2025-26/replay/predictions.parquet")
EVAL = ("results/holdout/2025-26/33_evaluation.json",)
MARGIN = ("results/holdout/2025-26/34_margin_review.json",)
PROD = ("artifacts/production", "results/local/35_production_refit.json")
READY = ("results/local/36_production_readiness.json",)
CURRENT = ("data/current-season-v1/2026-27",)
BASE = ("pandas", "numpy", "pyarrow")
ML = BASE + ("sklearn", "joblib")
BOOST = ML + ("xgboost", "lightgbm", "catboost")
TUNE = BOOST + ("optuna",)


def report(name):
    return ("results/local/" + name,)


@dataclass(frozen=True)
class Notebook:
    number: int
    path: str
    group: str
    dependencies: tuple[int, ...]
    prerequisites: tuple[str, ...]
    outputs: tuple[str, ...]
    libraries: tuple[str, ...]
    training: bool = False
    holdout: bool = False
    optional_inputs: tuple[str, ...] = ()

    @property
    def name(self):
        return Path(self.path).stem


# Explicit paths: no accidental or unregistered notebook can run.
def entry(n, name, group, dependencies=(), prerequisites=(), outputs=(),
          libraries=ML, training=False, holdout=False, optional_inputs=()):
    return Notebook(n, f"notebooks/{group}/{n:02}_{name}.ipynb", group,
                    dependencies, prerequisites, outputs, libraries, training, holdout, optional_inputs)


N = entry
D = DEV + HUB
R = D + RUNS
B = report("20_model_comparison.json")
DIAGNOSTICS = report("boost_diagnostics")
STUDIES = report("tuning")
T = report("22_tuning_review.json")
S = report("28_selection.json")
C = report("26_calibration.json")
V = report("27_robustness.json")
E = report("25_ensemble_review.json")
MON = PROD + READY + CURRENT
REGISTRY = {n.number: n for n in (
    N(0, "data_quality_eda", "exploration", prerequisites=HUB, libraries=BASE),
    N(1, "predictive_eda", "exploration", prerequisites=HUB, libraries=BASE),
    N(2, "historical_drift_analysis", "exploration", prerequisites=HUB, libraries=BASE),
    N(3, "feature_engineering", "features", prerequisites=HUB, libraries=BASE),
    N(4, "dataset_validation", "features", (3,), HUB, libraries=BASE),
    N(5, "feature_integrity", "features", (4,), DEV, libraries=BASE),
    N(6, "experiment_setup", "features", (5,), DEV+HOLD, holdout=True, optional_inputs=("data/live-v1", "results/local/model_results.json")),
    N(7, "home_advantage_baseline", "baselines", (5,), DEV, RUNS, training=True),
    N(8, "elo_baseline", "baselines", (7,), R, RUNS, training=True),
    N(9, "logistic_regression", "baselines", (7,8), R, RUNS, training=True),
    N(10, "ridge_margin_regression", "baselines", (5,), DEV, RUNS, training=True),
    N(11, "ridge_total_points", "baselines", (5,), DEV, RUNS, training=True),
    N(12, "training_window_analysis", "baselines", (9,10,11), R, RUNS, training=True),
    N(13, "cold_start_features", "baselines", (12,), R, RUNS, training=True),
    N(14, "random_forest", "advanced_models", (13,), R, RUNS, training=True),
    N(15, "extra_trees", "advanced_models", (14,), R, RUNS, training=True),
    N(16, "hist_gradient_boosting", "advanced_models", (15,), R, RUNS, training=True),
    N(17, "xgboost", "advanced_models", (16,), R, RUNS+DIAGNOSTICS, ML+("xgboost",), True),
    N(18, "lightgbm", "advanced_models", (16,), R, RUNS+DIAGNOSTICS, ML+("lightgbm",), True),
    N(19, "catboost", "advanced_models", (16,), R, RUNS+DIAGNOSTICS, ML+("catboost",), True),
    N(20, "model_comparison", "advanced_models", (14,15,16,17,18,19), R+DIAGNOSTICS, B, BOOST),
    N(21, "linear_tuning", "tuning", (20,), R+B, RUNS+STUDIES+report("tuning/linear.json"), TUNE, True),
    N(22, "tree_tuning", "tuning", (21,), R+B+STUDIES+report("tuning/linear.json"),
      RUNS+STUDIES+report("tuning/trees.json")+T, TUNE, True),
    N(23, "model_complementarity", "selection", (20,22), R+B+T,
      report("23_complementarity.json")+report("23_oof_features.parquet"), BOOST),
    N(24, "ensemble_stacking", "selection", (20,22), R+B+T,
      RUNS+report("24_static.json"), BOOST, True),
    N(25, "conditional_ensembles", "selection", (24,), R+B+T+report("24_static.json"),
      RUNS+E, BOOST, True),
    N(26, "probability_calibration", "selection", (25,), R+B+T+E,
      RUNS+C, BOOST+("matplotlib",), True),
    N(27, "finalist_robustness", "selection", (25,), R+B+T+E, RUNS+V, BOOST, True),
    N(28, "model_selection", "selection", (26,27), R+B+T+E+C+V, S+RUNS, BOOST, True),
    N(29, "team_score_regression", "selection", (28,), R+S+C+V,
      RUNS+report("29_scores.json"), BOOST, True),
    N(30, "score_distribution_simulation", "selection", (29,), R+S+C+V+report("29_scores.json"),
      RUNS+report("30_simulation.json"), BOOST, True),
    N(31, "score_model_comparison", "selection", (29,30), R+S+C+V+
      report("29_scores.json")+report("30_simulation.json"), RUNS+report("31_supplement.json"), BOOST, True),
    N(32, "holdout_replay", "holdout", (28,), R+S+HOLD, REPLAY, BOOST, holdout=True),
    N(33, "holdout_evaluation", "holdout", (32,), R+S+HOLD+REPLAY, EVAL, BOOST, holdout=True),
    N(34, "margin_review", "holdout", (33,), R+S+HOLD+REPLAY+EVAL, MARGIN, BOOST, holdout=True),
    N(35, "production_refit", "production", (34,), R+S+HOLD+REPLAY+EVAL+MARGIN,
      PROD, BOOST, True, True),
    N(36, "production_readiness", "production", (35,), PROD, READY, BOOST),
    N(37, "current_season_replay", "monitoring", (36,), MON,
      report("37_current_season_replay.json")+("results/current-season/2026-27",), BOOST),
    N(38, "current_season_evaluation", "monitoring", (37,), MON+HOLD+REPLAY+EVAL+MARGIN+
      report("37_current_season_replay.json")+("results/current-season/2026-27",),
      report("38_current_season_evaluation.json"), BOOST, holdout=True),
    N(39, "current_season_drift", "monitoring", (38,), MON+HOLD+REPLAY+EVAL+MARGIN+
      report("37_current_season_replay.json")+report("38_current_season_evaluation.json")+
      ("results/current-season/2026-27",), report("39_current_season_drift.json"), BOOST, holdout=True),
    N(40, "advanced_feature_audit", "phase4a", (5,), D+("data/integrity-v1",),
      ("data/phase4a-v1",), ML),
    N(41, "advanced_feature_study", "phase4a", (28,40),
      R+("data/integrity-v1","data/phase4a-v1")+S,
      ("artifacts/phase4a-v1/components","artifacts/phase4a-v1/experiments.json"), BOOST, True),
    N(42, "advanced_model_review", "phase4a", (41,),
      R+("data/integrity-v1","data/phase4a-v1","artifacts/phase4a-v1/components","artifacts/phase4a-v1/experiments.json")+S,
      ("artifacts/phase4a-v1/review",), BOOST, True),
)}
GROUPS = tuple(dict.fromkeys(n.group for n in REGISTRY.values()))


def select(numbers=None, group=None, all_notebooks=False):
    if sum((numbers is not None, group is not None, all_notebooks)) != 1:
        raise ValueError("Select exactly one of notebook numbers, --group or --all")
    if all_notebooks:
        return tuple(REGISTRY.values())
    if group:
        if group not in GROUPS:
            raise ValueError(f"Unknown group: {group}")
        return tuple(n for n in REGISTRY.values() if n.group == group)
    ids = set()
    for token in numbers.split(","):
        parts = token.strip().split("-")
        if len(parts) not in (1, 2) or any(not p.isascii() or not p.isdecimal() for p in parts):
            raise ValueError(f"Invalid notebook selection: {token}")
        a, b = int(parts[0]), int(parts[-1])
        if a > b or a not in REGISTRY or b not in REGISTRY:
            raise ValueError(f"Invalid notebook range: {token}")
        ids.update(range(a, b+1))
    return tuple(REGISTRY[i] for i in sorted(ids))


def validate_registry(root=ROOT):
    catalog = {n.path for n in REGISTRY.values()}
    actual = {p.relative_to(root).as_posix() for p in (root/"notebooks").rglob("*.ipynb")
              if ".ipynb_checkpoints" not in p.parts}
    if catalog != actual or set(REGISTRY) != set(range(43)):
        raise ValueError(f"Catalog mismatch: missing={catalog-actual}; unregistered={actual-catalog}")
    for n in REGISTRY.values():
        if any(d not in REGISTRY or d >= n.number for d in n.dependencies):
            raise ValueError(f"Invalid dependency of {n.number}")

"""Explicit, offline retraining of the frozen recipes; never activates a model."""
from contextlib import contextmanager
from copy import deepcopy
from datetime import date, timedelta
from hashlib import sha256
from importlib.metadata import version as installed
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
from tempfile import TemporaryDirectory

from . import lifecycle as lc
from nba_prediction_lab.shared.paths import ROOT

STORE = lc.STORE / "retraining-v1"
PROTOCOL = "phase7b-prior-date-v1"
FILES = {"manifest.json", "model.joblib", "monitoring.json", "validation.parquet"}
MIN_GAMES = 100
VALIDATION_DAYS = 28


def digest(obj):
    return sha256(json.dumps(obj, sort_keys=True, separators=(",", ":"),
                             allow_nan=False).encode()).hexdigest()


def write(path, obj):
    path.write_text(json.dumps(obj, sort_keys=True, indent=2, allow_nan=False), encoding="utf-8")


def split_dates(dates):
    dates = [date.fromisoformat(d) for d in dates]
    lc.require(bool(dates), "No completed games")
    start = max(dates) - timedelta(days=VALIDATION_DAYS - 1)
    train = [d for d in dates if d < start]
    valid = [d for d in dates if d >= start]
    lc.require(len(train) >= MIN_GAMES and len(valid) >= MIN_GAMES
               and len(set(train)) >= 14 and len(set(valid)) >= 14,
               "Need at least 100 games and 14 distinct dates in each current-season partition")
    return dict(train_games=len(train), validation_games=len(valid),
                train_through=max(train).isoformat(), validation_start=start.isoformat(),
                validation_first=min(valid).isoformat(), validation_last=max(valid).isoformat())


def code_hashes(root):
    paths = sorted((root / "src").rglob("*.py"))
    paths += [root / "lifecycle.py", root / "uv.lock", root / "pyproject.toml"]
    return {p.relative_to(root).as_posix(): sha256(p.read_text(encoding="utf-8").encode()).hexdigest()
            for p in paths}


def environment():
    return dict(python=platform.python_version(), platform=platform.system(),
                machine=platform.machine(), packages={name: installed(name) for name in
                ("numpy", "pandas", "scipy", "scikit-learn", "joblib", "lightgbm", "pyarrow", "threadpoolctl")})


def inputs(root, timeout):
    from nba_prediction_lab.operational import season_replay as replay

    lc.require(1 <= timeout <= 120, "Timeout must be between 1 and 120 minutes")
    inv, manifests = lc.load_inventory(root)
    selected = inv["configured_local_candidate"]
    lc.require(selected is not None, "No verified parent candidate")
    entry = next(c for c in inv["candidates"] if c["version"] == selected)
    sid, receipt, raw, schedule = replay.archived_inputs(root)
    manifest = manifests[selected]
    expected = dict(version=selected, model_sha256=entry["model_sha256"],
                    manifest_sha256=entry["manifest_sha256"],
                    schema_sha256=replay.digest(manifest["features"]),
                    feature_columns=manifest["features"], recipe=manifest["recipes"])
    lc.require(receipt["model"] == expected, "Archived snapshot uses another model")
    finals = replay.features.past_games(schedule, receipt["cutoff"])
    lc.require(len(finals) == receipt["prior_games"], "Incomplete archived schedule")
    split = split_dates([r["game_date"] for r in finals.values()])
    context = dict(protocol=PROTOCOL, parent=expected, original_sources=manifest["sources"],
                   snapshot_id=sid, files=receipt["files"], cutoff=receipt["cutoff"],
                   split=split, season=receipt["season"], code=code_hashes(root),
                   environment=environment(), threads=1, timeout_minutes=timeout,
                   fit_policy="fixed component recipes; trailing season windows; no tuning; no post-validation refit")
    return context, raw, schedule


def plan(root=ROOT, timeout=60):
    context, _, _ = inputs(root, timeout)
    return dict(status="TRAINING_PLAN", plan_id=digest(context), context=context,
                retraining_authorized=False, deployment_approved=False)


def candidate_receipt(folder, expected=None):
    lc.require(folder.is_dir() and not folder.is_symlink(), "Invalid candidate folder")
    receipt = lc.read(folder, Path("receipt.json"))
    context = receipt["context"]
    key = digest(context)
    lc.require(receipt["version"] == "retrain-" + key and
               (expected is None or key == expected) and
               receipt["status"] == "staged" and receipt["deployment_approved"] is False
               and receipt["automatic_promotion"] is False and set(receipt["files"]) == FILES,
               "Invalid retraining receipt")
    lc.require({p.name for p in folder.iterdir()} == FILES | {"receipt.json"},
               "Unexpected retraining files")
    for filename, checksum in receipt["files"].items():
        lc.require(not (folder / filename).is_symlink(), "Linked candidate file")
        lc.checked(folder, Path(filename), checksum)
    manifest = lc.read(folder, Path("manifest.json"))
    lc.require(manifest["version"] == receipt["version"] and manifest["context"] == context
               and manifest["scope"] == "offline_retraining_candidate"
               and manifest["model_sha256"] == receipt["files"]["model.joblib"]
               and manifest["deployment_approved"] is False, "Candidate manifest mismatch")
    return receipt


def inventory(root=ROOT):
    store = root / STORE
    lc.require(store.resolve().is_relative_to(root.resolve()) and not store.is_symlink(),
               "Invalid retraining storage")
    if not store.exists():
        return []
    result = []
    for folder in sorted(store.glob("retrain-*")):
        key = folder.name.removeprefix("retrain-")
        lc.require(lc.HEX.fullmatch(key), "Invalid retraining version")
        receipt = candidate_receipt(folder, key)
        result.append(dict(version=receipt["version"], status="staged",
                           validation=receipt["context"]["split"], integrity="CHECKSUMS_MATCH",
                           deployment_approved=False))
    return result


@contextmanager
def training_lock(store):
    store.mkdir(parents=True, exist_ok=True)
    path = store / "training.lock"
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        raise lc.ReviewBlocked("Training lock exists; inspect owner before manual recovery") from None
    try:
        with os.fdopen(fd, "w") as stream:
            stream.write(str(os.getpid()))
        yield
    finally:
        path.unlink()


def execute(confirm, root=ROOT, timeout=60):
    lc.require(isinstance(confirm, str) and lc.HEX.fullmatch(confirm), "Exact --confirm-plan ID required")
    proposal = plan(root, timeout)
    lc.require(proposal["plan_id"] == confirm, "Plan changed; review a new plan")
    store = root / STORE
    lc.require(store.resolve().is_relative_to(root.resolve()) and not store.is_symlink(),
               "Invalid retraining storage")
    target = store / ("retrain-" + confirm)
    with training_lock(store):
        if target.exists():
            candidate_receipt(target, confirm)
            return dict(status="EXISTING_CANDIDATE", version=target.name, deployment_approved=False)
        with TemporaryDirectory(prefix=".training-", dir=store) as tmp:
            stage = Path(tmp) / "candidate"
            env = os.environ.copy()
            env.update({k: "1" for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS",
                        "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS", "BLIS_NUM_THREADS",
                        "VECLIB_MAXIMUM_THREADS", "LOKY_MAX_CPU_COUNT")})
            env["PYTHONHASHSEED"] = "0"
            env["PYTHONPATH"] = os.pathsep.join((str(root / "src"), str(root)))
            # The worker can only stage files. The supervising CLI publishes after
            # successful completion, checksum validation and reconfirming the plan.
            try:
                result = subprocess.run([sys.executable, "-m",
                    "nba_prediction_lab.production.retraining", confirm, str(stage), str(timeout)],
                    cwd=root, env=env, timeout=timeout * 60, check=False,
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except subprocess.TimeoutExpired:
                raise lc.ReviewBlocked("Training timed out; no candidate registered") from None
            if result.returncode != 0:
                error_path = Path(tmp) / "worker-error.json"
                name = "WorkerError"
                if error_path.is_file():
                    name = lc.read(Path(tmp), Path("worker-error.json")).get("error", name)
                    if not isinstance(name, str) or not name.isidentifier():
                        name = "WorkerError"
                raise lc.ReviewBlocked("Training worker failed (" + name + "); no candidate registered")
            candidate_receipt(stage, confirm)
            lc.require(plan(root, timeout)["plan_id"] == confirm, "Inputs changed during training")
            lc.require(not target.exists(), "Candidate appeared during training")
            stage.rename(target)
    return dict(status="STAGED_CANDIDATE", version=target.name, deployment_approved=False)


def chronological_partition(x, y, games, split, season, cutoff):
    import pandas as pd
    lc.require(x.index.equals(y.index) and x.index.equals(games.index)
               and x.index.is_unique and not x.index.hasnans
               and games.game_date.equals(y.game_date) and set(y.season) == {season}
               and y.game_date.max() < pd.Timestamp(cutoff), "Mismatched chronological inputs")
    actual = split_dates(y.game_date.dt.strftime("%Y-%m-%d"))
    lc.require(actual == split, "Audited dates differ from authorized split")
    train = y.index[y.game_date < pd.Timestamp(split["validation_start"])]
    valid = y.index[y.game_date >= pd.Timestamp(split["validation_start"])]
    lc.require(y.loc[train, "game_date"].max() < y.loc[valid, "game_date"].min(),
               "Training overlaps validation")
    return train, valid


def fit_components(parent, manifest, base, x, y, extra, state, version, prod):
    """Clone fixed pipelines; no hyperparameter search or learned meta-model fit."""
    import pandas as pd
    from sklearn.base import clone
    from sklearn.linear_model import LogisticRegression

    b = base["bundle"]
    labels = pd.concat([b["y"], base["y"], y], verify_integrity=True)
    lc.require(labels.game_date.max() == y.game_date.max()
               and base["y"].game_date.max() < y.game_date.min(), "Invalid refit dates")
    seasons = sorted(labels.season.unique())
    models, metadata = {}, {}
    lc.require(set(parent["models"]) == set(manifest["components"]) | set(parent["rows"])
               and parent["rows"] == manifest["recipes"], "Frozen component map mismatch")
    for name, original in parent["models"].items():
        if name in parent["rows"]:
            lc.require(original.method == "raw" and original.recipe in {
                "logistic", "ridge", "fade", "tuned-rf-tuned-ridge", "tuned-rf-ridge"},
                "Unsupported learned ensemble")
            models[name] = deepcopy(original)
            continue
        detail = manifest["components"][name]
        window = detail["window"]
        lc.require(window in prod.lab.WINDOWS and detail["target"] == original.target,
                   "Invalid frozen recipe")
        keep = labels.index[labels.season.isin(seasons[-window:] if window else seasons)]
        t, variant = original.target, original.variant
        matrix = pd.concat([prod.cold.design(b["x"], b["extra"], t, variant),
                            prod.cold.design(base["x"], base["extra"], t, variant),
                            prod.cold.design(x, extra, t, variant)], verify_integrity=True).loc[keep]
        lc.require(list(matrix) == detail["columns"], "Frozen component schema mismatch")
        estimator = clone(original.pipeline)
        params = estimator.get_params(deep=True)
        # Frozen estimators are seeded; explicitly bound estimator-level parallelism.
        bounded = {}
        for k in params:
            prefix, _, parameter = k.rpartition("__")
            if parameter not in {"n_jobs", "nthread", "thread_count"}:
                continue
            owner = params[prefix] if prefix else estimator
            # sklearn >=1.8 LogisticRegression ignores n_jobs and deprecates it.
            bounded[k] = None if parameter == "n_jobs" and isinstance(owner, LogisticRegression) else 1
        estimator.set_params(**bounded)
        pipeline = prod.fit_weighted(estimator, matrix, labels.loc[keep, t],
                                     labels.loc[keep, "season"], detail["half_life"])
        models[name] = prod.cold.Forecast(pipeline, deepcopy(state), t, variant)
        metadata[name] = dict(detail, seasons=sorted(labels.loc[keep, "season"].unique()),
                              games=len(keep), train_through=str(y.game_date.max().date()))
    return dict(models=models, rows=deepcopy(parent["rows"]), state=deepcopy(state),
                features=list(parent["features"]), version=version), metadata


def validation_predictions(prod, model, x, y, games):
    import numpy as np
    import pandas as pd
    state = deepcopy(model["state"])
    pieces = []
    for day, slate in games.groupby("game_date", sort=True):
        idx = slate.index
        lc.require(str(day.date()) > state.ratings.through, "Invalid validation cutoff")
        out = prod.forecast(dict(model, state=state), x.loc[idx], slate)
        lc.require(out.index.equals(idx) and np.isfinite(out.to_numpy(float)).all(),
                   "Invalid validation predictions")
        pieces.append(out)
        prod.cold.replay(slate, y.loc[idx], state)
    return pd.concat(pieces, verify_integrity=True).loc[y.index]


def score(prod, y, predicted):
    return {role: {t: prod.lab.metrics(t, y[t], predicted[role + "_" + t])
                   for t in prod.h.TARGETS} for role in ("champion", "challenger")}


def worker(root, confirm, stage, timeout):
    import joblib
    import numpy as np
    from threadpoolctl import threadpool_limits
    from nba_prediction_lab.operational import season_replay as replay

    context, raw, schedule = inputs(root, timeout)
    lc.require(digest(context) == confirm, "Worker plan mismatch")
    current = replay.service.current
    prod = current.prod
    with threadpool_limits(limits=1):
        parent, manifest, entry = current.candidate(root)
        lc.require(replay.service.model_info(parent, manifest, entry) == context["parent"],
                   "Frozen parent changed")
        # Existing Phase 3 preflight verifies the development export, reviewed
        # 2025-26 export and predecessor artifacts. It does not fit or write.
        base = prod.prepare(root)
        lc.require(base["version"] == parent["version"] and base["sources"] == manifest["sources"]
                   and base["state"] == parent["state"], "Original refit lineage mismatch")
        x, y, games, audit, *_ = replay.features.audited(raw, context["cutoff"],
                                                        parent["features"], schedule)
        train, valid = chronological_partition(x, y, games, context["split"],
                                               context["season"], context["cutoff"])
        state = deepcopy(parent["state"])
        extra = prod.cold.replay(games.loc[train], y.loc[train], state)
        version = "retrain-" + confirm
        model, components = fit_components(parent, manifest, base, x.loc[train], y.loc[train],
                                           extra, state, version, prod)
        baseline = dict(parent, state=deepcopy(state))
        actual = y.loc[valid]
        candidate = validation_predictions(prod, model, x.loc[valid], actual, games.loc[valid])
        reference = validation_predictions(prod, baseline, x.loc[valid], actual, games.loc[valid])
        report = dict(scope="retrospective_chronological_validation", games=len(valid),
                      candidate=score(prod, actual, candidate), parent=score(prod, actual, reference),
                      audit=audit, deployment_approved=False, interval_coverage_certified=False)
        stage.mkdir()
        joblib.dump(model, stage / "model.joblib", compress=3)
        restored = joblib.load(stage / "model.joblib")
        lc.require(restored["version"] == version and restored["features"] == model["features"]
                   and restored["state"] == state, "Serialized candidate mismatch")
        repeated = validation_predictions(prod, restored, x.loc[valid], actual, games.loc[valid])
        np.testing.assert_allclose(repeated, candidate, atol=1e-10, rtol=0)
        actual.join(candidate.add_prefix("candidate_")).join(
            reference.add_prefix("parent_")).to_parquet(stage / "validation.parquet")
        write(stage / "monitoring.json", report)
        write(stage / "manifest.json", dict(version=version, context=context, components=components,
              features=model["features"], recipes=model["rows"], scope="offline_retraining_candidate",
              model_sha256=lc.checksum(stage / "model.joblib"), deployment_approved=False,
              automatic_promotion=False))
        write(stage / "receipt.json", dict(version=version, context=context, status="staged",
              files={name: lc.checksum(stage / name) for name in FILES},
              deployment_approved=False, automatic_promotion=False))


if __name__ == "__main__":
    # Internal subprocess entry: never registers or activates anything.
    stage = Path(sys.argv[2])
    store = ROOT / STORE
    # Refuse arbitrary paths and apparently unsupervised invocations.
    lc.require(stage.name == "candidate" and stage.parent.name.startswith(".training-")
               and stage.parent.parent.resolve() == store.resolve()
               and stage.parent.is_dir() and not stage.exists()
               and (store / "training.lock").read_text().strip() == str(os.getppid()),
               "Expected supervised private staging directory")
    try:
        worker(ROOT, sys.argv[1], stage, int(sys.argv[3]))
    except Exception as exc:
        write(stage.parent / "worker-error.json", {"error": type(exc).__name__})
        raise SystemExit(1)

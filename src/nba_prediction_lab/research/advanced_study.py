"""Phase 4A matched feature ablations. Read-only Phase 3; no holdout or network."""
from pathlib import Path
from tempfile import TemporaryDirectory

import joblib
import numpy as np
import pandas as pd
from sklearn.base import clone
from threadpoolctl import threadpool_limits

from nba_prediction_lab.features import advanced_features as af
from nba_prediction_lab.evaluation import holdout_replay as frozen
from nba_prediction_lab.research import cold_start as cold, experiments as lab, tuning_core as core
from nba_prediction_lab.shared.paths import ROOT

VERSION = "phase4a-study-v1"
STORE = Path("artifacts/phase4a-v1")
COMPONENTS = STORE/"components"
REPORT = STORE/"experiments.json"
VARIANTS = {
    "full": ("team", "player", "matchup"),
    "without-team": ("player", "matchup"),
    "without-player": ("team", "matchup"),
    "without-matchup": ("team", "player"),
    "full-recent": ("team", "player", "matchup"),
}
FOLDS = tuple(lab.SEASONS[-4:])


def extras(variant):
    return [c for group in VARIANTS[variant] for c in af.GROUPS[group]]


def aligned(frame, y, target):
    ix = y.index[y.season.isin(FOLDS)]
    if not frame.index.is_unique or set(frame.index) != set(ix) or list(frame) != ["season", "actual", "prediction"]:
        raise ValueError("Incomplete or duplicate OOF keys")
    out = frame.loc[ix]
    pd.testing.assert_series_equal(out.season, y.loc[ix, "season"], check_names=False)
    np.testing.assert_array_equal(out.actual, y.loc[ix, target])
    lab.metrics(target, out.actual, out.prediction)
    return out


def slug(name, variant):
    return name.lower().replace("__", "-").replace(" ", "-").replace("_", "-")+"--"+variant


def code_hashes(root):
    from hashlib import sha256
    # Bind implementations including the original fold/training utilities. Source
    # notebook execution fingerprints are separate; LF/CRLF are equivalent here.
    dirs = ("features", "research", "models", "evaluation", "data")
    base = root/"src/nba_prediction_lab"
    return {p.relative_to(root).as_posix(): sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
            for d in dirs for p in sorted((base/d).glob("*.py"))}


def prepare(root=ROOT):
    root = Path(root)
    b = frozen.preflight(root)  # Only frozen development evidence, never opens protected season.
    x, y = b["x"], b["y"]
    advanced, meta = af.load(root)
    if not advanced.index.equals(y.index) or set(y.season) != set(lab.SEASONS):
        raise ValueError("Feature and development labels differ")
    component_names = sorted(set(b["models"])-set(b["rows"]))
    refs = {}
    for name in component_names:
        folder = b["folders"][name]
        row = lab.read(folder/"run.json")
        model = b["models"][name]
        if row["target"] != model.target or set(row["folds"]) != set(FOLDS):
            raise ValueError("Unexpected Phase 3 component")
        oof = aligned(pd.read_parquet(folder/"validation.parquet"), y, model.target)
        if lab.metrics(model.target, oof.actual, oof.prediction) != row["pooled"]:
            raise ValueError("Phase 3 component metrics differ")
        refs[name] = dict(row=row, model=model, oof=oof, folder=folder)
    context = dict(protocol=VERSION, dataset=b["policy"]["dataset"], selection=frozen.PIN,
                   advanced_manifest=lab.digest(root/af.STORE/"manifest.json"),
                   advanced_sha256=meta["sha256"], code=code_hashes(root),
                   versions=lab.versions(), variants={k:list(v) for k,v in VARIANTS.items()},
                   folds=list(FOLDS), reference={k: {"run_id":v["row"]["run_id"],
                        "run_sha256":lab.digest(v["folder"]/"run.json")} for k,v in refs.items()})
    return dict(bundle=b, refs=refs, advanced=advanced, context=context, x=x, y=y)


def design(data, ref, variant):
    obj = ref["model"]
    x = cold.design(data["x"], data["bundle"]["extra"], obj.target, obj.variant)
    return x.join(data["advanced"][extras(variant)], validate="one_to_one")


def fold_pipeline(ref, matrix, variant, season):
    """Preserve the original fold's parameters, window, profile and recency weights.

    Tuned controls used nested chronological search; never apply their final
    refit settings to an earlier fold. Append advanced fields after the original
    profile selection so compact profiles don't silently drop the treatment.
    """
    row, obj = ref["row"], ref["model"]
    if row.get("tuning_recipe"):
        choice = row["selections"][season or "refit"]
        cfg = choice["config"]
        if season is not None and (not choice["inner"] or any(s >= season for s in choice["inner"])):
            raise ValueError("Tuning choices crossed validation cutoff")
        base_columns = [c for c in matrix if c not in extras(variant)]
        model = core.estimator(row["family"], obj.target, cfg, base_columns)
        selected = list(model.named_steps["select"].columns) + extras(variant)
        model.named_steps["select"].columns = selected
        return model, cfg["window"], cfg["half_life"], selected, cfg
    return clone(obj.pipeline), row["window"], 0, list(matrix), None


def fit(data, name, variant):
    ref = data["refs"][name]
    target = ref["row"]["target"]
    matrix, y = design(data, ref, variant), data["y"]
    frames, records = [], {}
    fitted = None
    for cutoff in (*FOLDS, None):
        model, window, half, columns, cfg = fold_pipeline(ref, matrix, variant, cutoff)
        if variant == "full-recent":
            window = 3  # Fixed sensitivity arm; no new tuning search.
        train, valid = core.split(y, cutoff, window)
        source = ref["row"]["folds"].get(cutoff)
        if cutoff is not None and (len(valid) != source["validation"] or
                                   (variant != "full-recent" and len(train) != source["train"])):
            raise ValueError("Training/validation sizes differ from reference fold")
        model = core.fit_weighted(model, matrix.loc[train], y.loc[train,target], y.loc[train,"season"], half)
        entry = dict(window=window, half_life=half, config=cfg, selected=columns,
                     train=len(train), through=str(y.loc[train,"game_date"].max().date()))
        if cutoff is None:
            fitted = model
        else:
            p = lab.predict(model, target, matrix.loc[valid])
            actual = y.loc[valid,target]
            entry.update(validation=len(valid), metrics=lab.metrics(target, actual, p))
            frames.append(pd.DataFrame(dict(season=y.loc[valid,"season"], actual=actual, prediction=p)))
        records[cutoff or "refit"] = entry
    oof = aligned(pd.concat(frames, verify_integrity=True), y, target)
    pd.testing.assert_frame_equal(oof[["season","actual"]], ref["oof"][["season","actual"]])
    return fitted, oof, dict(context=data["context"], name=name, variant=variant, target=target,
                             parent=ref["row"]["run_id"], columns=list(matrix), folds=records,
                             pooled=lab.metrics(target, oof.actual, oof.prediction),
                             scope="development_candidate_only")


def read_component(root, data, name, variant):
    path = root/COMPONENTS/slug(name, variant)
    meta = lab.read(path/"run.json")
    if (meta["context"] != data["context"] or meta["name"] != name or meta["variant"] != variant
            or meta["target"] != data["refs"][name]["row"]["target"]
            or meta["parent"] != data["refs"][name]["row"]["run_id"]
            or meta["scope"] != "development_candidate_only"
            or lab.digest(path/"model.joblib") != meta["model_sha256"]
            or lab.digest(path/"validation.parquet") != meta["predictions_sha256"]):
        raise ValueError("Phase 4A component evidence changed")
    frame = aligned(pd.read_parquet(path/"validation.parquet"), data["y"], meta["target"])
    if lab.metrics(meta["target"], frame.actual, frame.prediction) != meta["pooled"]:
        raise ValueError("Phase 4A scores changed")
    return frame, meta


def run(root=ROOT):
    data = prepare(root)
    root = Path(root)
    rows = {}
    for name in data["refs"]:
        for variant in VARIANTS:
            key = slug(name, variant)
            path = root/COMPONENTS/key
            if not path.exists():
                print("Phase 4A", name, variant, flush=True)
                with threadpool_limits(limits=1):
                    model, frame, meta = fit(data, name, variant)
                    sample = design(data, data["refs"][name], variant).tail(32)
                    path.parent.mkdir(parents=True, exist_ok=True)
                    with TemporaryDirectory(dir=path.parent) as temp:
                        stage = Path(temp)/"component"
                        stage.mkdir()
                        joblib.dump(model, stage/"model.joblib", compress=3)
                        restored = joblib.load(stage/"model.joblib")
                        np.testing.assert_allclose(lab.predict(model, meta["target"], sample),
                                                   lab.predict(restored, meta["target"], sample), rtol=0, atol=1e-10)
                        frame.to_parquet(stage/"validation.parquet")
                        meta.update(model_sha256=lab.digest(stage/"model.joblib"),
                                    predictions_sha256=lab.digest(stage/"validation.parquet"))
                        lab.write(stage/"run.json", meta)
                        stage.rename(path)
            _, meta = read_component(root, data, name, variant)
            rows[key] = dict(metadata_sha256=lab.digest(path/"run.json"), target=meta["target"],
                             parent=meta["parent"], variant=variant, pooled=meta["pooled"])
    report = dict(context=data["context"], components=rows, status="COMPLETE",
                  scope="retrospective_development_only", deployment_approved=False)
    dest = root/REPORT
    if dest.exists():
        if lab.read(dest) != report:
            raise ValueError("Existing Phase 4A study differs; preserve for review")
    else:
        lab.write(dest, report)
    return report


def load_predictions(root, data):
    report = lab.read(root/REPORT)
    expected = {slug(name, variant) for name in data["refs"] for variant in VARIANTS}
    if report["context"] != data["context"] or report["status"] != "COMPLETE" or set(report["components"]) != expected:
        raise ValueError("Incomplete Phase 4A experiment report")
    frames = {"control": {k:v["oof"].prediction for k,v in data["refs"].items()}}
    for variant in VARIANTS:
        frames[variant] = {}
        for name in data["refs"]:
            key = slug(name, variant)
            frame, _ = read_component(root, data, name, variant)
            if lab.digest(root/COMPONENTS/key/"run.json") != report["components"][key]["metadata_sha256"]:
                raise ValueError("Study metadata changed")
            frames[variant][name] = frame.prediction
    return frames, report

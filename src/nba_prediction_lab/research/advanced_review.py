"""Chronological combinations, calibration, error intervals and guarded recommendations."""
from pathlib import Path
from tempfile import TemporaryDirectory

import joblib
import numpy as np
import pandas as pd

from nba_prediction_lab.research import advanced_study as study, experiments as lab
from nba_prediction_lab.research import selection_lab as sel, ensemble_lab as ens
from nba_prediction_lab.shared.paths import ROOT

REPORT = study.STORE/"review"
PRIMARY = {"home_win": "log_loss", "margin": "mae", "total": "mae"}
WEIGHTS = (0., .25, .5, .75, 1.)
METHODS = ("champion-recipe", "challenger-recipe", "adaptive-blend")


def blend_weight(target, actual, a, b):
    """Weight on challenger; fixed grid, deterministic tie goes to champion."""
    return min(WEIGHTS, key=lambda w: (ens.loss(target, actual, a*(1-w)+b*w).mean(), w))


def recipes(bundle, frame, history, target):
    quotes = []
    for role in ("champion", "challenger"):
        key = role+"_"+target
        row, model = bundle["rows"][key], bundle["models"][key]
        if model.method != "raw" or model.recipe not in (
                "logistic", "ridge", "fade", "tuned-rf-tuned-ridge", "tuned-rf-ridge"):
            raise ValueError("Unsupported Phase 3 recipe")
        X = frame.assign(history=history)[row["inputs"]]
        quotes.append(pd.Series(model.base(X), index=X.index))
    return quotes


def chronological(target, y, a, b):
    """Evaluate second-stage choices only with observations in earlier folds.

    Seed the first fold with a prespecified 50/50 blend. OOF rows from it are
    available for calibration and interval estimation only in subsequent folds.
    """
    if not (a.index.equals(y.index) and b.index.equals(y.index)) or not y.index.is_unique:
        raise ValueError("Unaligned blend inputs")
    if set(y.season) != set(study.FOLDS):
        raise ValueError("Expected four development validation folds")
    raw = pd.DataFrame({"champion-recipe": a, "challenger-recipe": b}, index=y.index)
    raw["adaptive-blend"] = np.nan
    evals, fold_rules = [], {}
    for season in study.FOLDS:
        train, valid = y.index[y.season < season], y.index[y.season == season]
        if len(train) and y.loc[train,"game_date"].max() >= y.loc[valid,"game_date"].min():
            raise ValueError("Nonchronological second-stage split")
        w = blend_weight(target, y.loc[train,target], a.loc[train], b.loc[train]) if len(train) else .5
        raw.loc[valid,"adaptive-blend"] = (1-w)*a.loc[valid]+w*b.loc[valid]
        if not len(train):
            continue
        fold_rules[season] = dict(train=len(train), challenger_weight=w,
                                  trained_through=str(y.loc[train,"game_date"].max().date()))
        for method in METHODS:
            p = raw.loc[valid,method]
            frame = pd.DataFrame(dict(season=season, actual=y.loc[valid,target], prediction=p))
            if target != "home_win":
                radii = sel.radius(y.loc[train,target]-raw.loc[train,method])
                for level, radius in radii.items():
                    frame["lo"+level], frame["hi"+level] = p-radius, p+radius
                fold_rules[season][method+"_radii"] = radii
            evals.append(frame.assign(method=method))
        if target == "home_win":
            # Calibration sees earlier chronological blend outputs, not fitted or
            # recalibrated predictions on the same validation season.
            model = sel.transform_fit("platt", raw.loc[train,"adaptive-blend"], y.loc[train,target])
            from scipy.special import logit
            p = model.predict_proba(logit(raw.loc[valid,"adaptive-blend"].clip(1e-7,1-1e-7)).to_numpy()[:,None])[:,1]
            evals.append(pd.DataFrame(dict(season=season, actual=y.loc[valid,target], prediction=p,
                                           method="adaptive-blend-platt"), index=valid))
            fold_rules[season]["platt"] = dict(coefficient=float(model.coef_[0,0]), intercept=float(model.intercept_[0]))
    w = blend_weight(target, y[target], a, b)
    final = dict(challenger_weight=w, trained_through=str(y.game_date.max().date()))
    calibrator = None
    if target == "home_win":
        calibrator = sel.transform_fit("platt", raw["adaptive-blend"], y[target])
        final["platt"] = dict(coefficient=float(calibrator.coef_[0,0]), intercept=float(calibrator.intercept_[0]))
    else:
        final["radii"] = {method:sel.radius(y[target]-raw[method]) for method in METHODS}
    return pd.concat(evals), fold_rules, final, calibrator


def score(target, frame, ref, labels, early):
    """Paired comparison on the exact frozen finalist game IDs."""
    if not frame.index.is_unique or not set(ref.index) <= set(frame.index):
        raise ValueError("Candidate comparison coverage differs")
    frame = frame.loc[ref.index]
    labels = labels.loc[ref.index]
    early = early.loc[ref.index]
    pd.testing.assert_series_equal(frame.actual, ref.actual, check_names=False)
    pd.testing.assert_series_equal(frame.season, ref.season, check_names=False)
    loss = ens.loss(target, frame.actual, ref.prediction)-ens.loss(target, frame.actual, frame.prediction)
    scores = lab.metrics(target, frame.actual, frame.prediction)
    result = dict(games=len(frame), metrics=scores, reference=lab.metrics(target, ref.actual, ref.prediction),
                  gain=float(loss.mean()), ci=sel.bound(labels, loss),
                  seasons={s:float(v) for s,v in loss.groupby(labels.season).mean().items()},
                  slices={name:lab.metrics(target, frame.loc[mask,"actual"], frame.loc[mask,"prediction"])
                          for name,mask in (("early",early),("established",~early)) if mask.any()})
    if target == "home_win":
        result["reliability"] = sel.reliability(frame.actual, frame.prediction)
    else:
        result["intervals"] = {level:dict(coverage=float(frame.actual.between(frame["lo"+level], frame["hi"+level]).mean()),
                                          mean_width=float((frame["hi"+level]-frame["lo"+level]).mean()))
                               for level in ("80","95")}
    return result


def evaluate(data, frames):
    b = data["bundle"]
    y = data["y"]
    y = y.loc[y.season.isin(study.FOLDS)]
    history = data["x"].loc[y.index,["home_history_games","away_history_games"]].min(axis=1)
    results, rules, final, calibrators, predictions = [], {}, {}, {}, {}
    for target in PRIMARY:
        refpath = b["folders"]["champion_"+target]/"validation.parquet"
        ref = pd.read_parquet(refpath)
        if (not ref.index.is_unique or not set(ref.index) <= set(y.index) or not ref.season.eq(y.loc[ref.index,"season"]).all()
                or not np.array_equal(ref.actual, y.loc[ref.index,target])):
            raise ValueError("Frozen Phase 3 finalist OOF mismatch")
        for variant, components in frames.items():
            frame = pd.DataFrame(components, index=y.index)
            a, z = recipes(b, frame, history, target)
            p, r, f, cal = chronological(target, y, a, z)
            key = target+"--"+variant
            rules[key], final[key] = r, f
            if cal is not None:
                calibrators[key] = cal
            for method, values in p.groupby("method", sort=False):
                if variant == "control" and method == "champion-recipe":
                    np.testing.assert_allclose(values.loc[ref.index,"prediction"], ref.prediction, rtol=0, atol=1e-10)
                stats = score(target, values, ref, y, history < 10)
                results.append(dict(target=target, variant=variant, method=method, **stats))
            predictions[key] = p
    return results, rules, final, calibrators, predictions


def recommendations(results):
    """Conservative descriptive triage, never promotion or deployment approval."""
    choices = {}
    for t in PRIMARY:
        candidates = [r for r in results if r["target"] == t and
                      (r["variant"] != "control" or r["method"] != "champion-recipe")]
        qualified = [r for r in candidates if r["gain"] > 0 and r["ci"][0] > 0
                     and sum(v > 0 for v in r["seasons"].values()) > len(r["seasons"])/2]
        best = max(qualified, key=lambda r:r["gain"], default=None)
        choices[t] = dict(status="REVIEW_CHALLENGER" if best else "RETAIN_PHASE3_REFERENCE",
                          candidate={k:best[k] for k in ("variant","method","gain","ci","seasons")} if best else None,
                          reason="Descriptive paired development gains; reused seasons and multiple comparisons, not fresh holdout evidence.")
    return choices


def run(root=ROOT):
    root = Path(root)
    data = study.prepare(root)
    frames, experiments = study.load_predictions(root, data)
    results, folds, final, calibrators, predictions = evaluate(data, frames)
    report = dict(status="DEVELOPMENT_REVIEW_ONLY", scope="retrospective_development_only",
                  context=data["context"], experiment_sha256=lab.digest(root/study.REPORT),
                  results=results, fold_rules=folds, final_recipes=final,
                  recommendations=recommendations(results), deployment_approved=False,
                  automatic_promotion=False, holdout_opened=False,
                  limitations=["Reused 2021–25 development seasons; comparison is descriptive, not an untouched holdout.",
                               "Intervals are empirical earlier-OOF absolute-error radii, not guaranteed future coverage.",
                               "Final components are development refits only; no activation or 2025–26/current-season use."])
    dest = root/REPORT
    if dest.exists():
        saved = lab.read(dest/"review.json")
        files = saved.pop("files")
        if saved != report or set(files) != {"calibrators.joblib","predictions.parquet"} or any(lab.digest(dest/k) != v for k,v in files.items()):
            raise ValueError("Existing review evidence differs; preserve it")
        return dict(report, files=files)
    with TemporaryDirectory(dir=dest.parent) as tmp:
        stage = Path(tmp)/"review"
        stage.mkdir()
        joblib.dump(calibrators, stage/"calibrators.joblib", compress=3)
        final_predictions = pd.concat(predictions, names=["experiment","game_id"])
        final_predictions.to_parquet(stage/"predictions.parquet")
        report["files"] = {k:lab.digest(stage/k) for k in ("calibrators.joblib","predictions.parquet")}
        lab.write(stage/"review.json", report)
        stage.rename(dest)
    return report


def verify(root=ROOT):
    """Read-only verification of Phase 4A evidence and trusted local model reloads."""
    root = Path(root)
    data = study.prepare(root)
    frames, experiments = study.load_predictions(root, data)
    dest = root/REPORT
    report = lab.read(dest/"review.json")
    if (report["context"] != data["context"] or report["experiment_sha256"] != lab.digest(root/study.REPORT)
            or report["status"] != "DEVELOPMENT_REVIEW_ONLY" or report["deployment_approved"] is not False
            or report["automatic_promotion"] is not False or report["holdout_opened"] is not False
            or set(report["files"]) != {"calibrators.joblib","predictions.parquet"}
            or any(lab.digest(dest/k) != v for k,v in report["files"].items())):
        raise ValueError("Phase 4A review integrity mismatch")
    # Recompute the displayed metrics from saved predictions, without fitting.
    saved = pd.read_parquet(dest/"predictions.parquet")
    labels = data["y"].loc[data["y"].season.isin(study.FOLDS)]
    early = data["x"].loc[labels.index,["home_history_games","away_history_games"]].min(axis=1) < 10
    expected = {target+"--"+variant for target in PRIMARY for variant in frames}
    if set(saved.index.get_level_values(0)) != expected:
        raise ValueError("Phase 4A review prediction coverage differs")
    scores = []
    for target in PRIMARY:
        ref = pd.read_parquet(data["bundle"]["folders"]["champion_"+target]/"validation.parquet")
        for variant in frames:
            block = saved.xs(target+"--"+variant, level=0)
            expected_methods = set(METHODS) | ({"adaptive-blend-platt"} if target == "home_win" else set())
            if set(block.method) != expected_methods:
                raise ValueError("Phase 4A review method coverage differs")
            for method, values in block.groupby("method", sort=False):
                scores.append(dict(target=target, variant=variant, method=method,
                                   **score(target,values,ref,labels,early)))
    if scores != report["results"] or recommendations(scores) != report["recommendations"]:
        raise ValueError("Phase 4A review metrics or recommendations changed")
    from threadpoolctl import threadpool_limits
    with threadpool_limits(limits=1):
        for name in data["refs"]:
            for variant in study.VARIANTS:
                path = root/study.COMPONENTS/study.slug(name,variant)
                model = joblib.load(path/"model.joblib")
                sample = study.design(data,data["refs"][name],variant).tail(16)
                if not np.isfinite(lab.predict(model,data["refs"][name]["row"]["target"],sample)).all():
                    raise ValueError("Nonfinite Phase 4A inference probe")
        joblib.load(dest/"calibrators.joblib")
    print("Verified", len(experiments["components"]), "Phase 4A development studies and review. No training or holdout access.")
    return report

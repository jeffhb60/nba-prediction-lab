"""Single-writer resumable grid and Optuna TPE studies with chronological outer folds."""
import hashlib
import json
import sys

import numpy as np
import optuna
import pandas as pd
from optuna.distributions import distribution_to_json, json_to_distribution
from threadpoolctl import threadpool_limits

from nba_prediction_lab.models import boost_suite as suite
from nba_prediction_lab.research import cold_start as cold
from nba_prediction_lab.research import experiments as lab
from nba_prediction_lab.models import logistic_baseline as logistic
from nba_prediction_lab.research import training_windows as windows
from nba_prediction_lab.research import tuning_core as core

VERSION = "delivery-a-v1"
DIR = lab.MASTER.parent / "tuning"
REPORT = lab.MASTER.parent / "22_tuning_review.json"
OUTER = list(lab.SEASONS[-4:])
optuna.logging.set_verbosity(optuna.logging.WARNING)


def study_key(context):
    return hashlib.sha256(json.dumps(context, sort_keys=True).encode()).hexdigest()[:20]


def next_trial(history, family, target, objective):
    # Reconstruct Optuna from completed trials. Per-step seeds make resume deterministic.
    sampler = optuna.samplers.TPESampler(seed=4200+len(history), n_startup_trials=10)
    study = optuna.create_study(direction="minimize", sampler=sampler)
    for row in history:
        dist = {k: json_to_distribution(v) for k, v in row["distributions"].items()}
        study.add_trial(optuna.trial.create_trial(params={k: row["params"][k] for k in dist}, distributions=dist,
                                                  value=row["scores"][objective]))
    trial = study.ask()
    params = core.suggest(trial, family, target)
    return dict(params=params, distributions={k: distribution_to_json(v)
                                              for k, v in trial.distributions.items()})


def budget_for(family):
    return core.RF_TRIALS if family == "Random Forest" else core.TRIALS


def search(root, context, cutoff, evaluate):
    family, target, objective = context["task"]
    linear = family == "Linear"
    grid = core.grid(target) if linear else []
    budget = len(grid) if linear else budget_for(family)
    spec = dict(context=context, cutoff=cutoff, inner=core.inner_seasons(cutoff), budget=budget)
    path = root / DIR / ("study-"+study_key(spec)+".json")
    study = lab.read(path) if path.exists() else dict(spec=spec, trials=[])
    if study["spec"] != spec or len(study["trials"]) > budget:
        raise ValueError("Study metadata changed")
    history = study["trials"]
    while len(history) < budget:
        record = (dict(params=grid[len(history)]) if linear
                  else next_trial(history, family, target, objective))
        record["scores"] = evaluate(record["params"])
        if not all(np.isfinite(v) for v in record["scores"].values()):
            raise ValueError("Invalid inner score")
        history.append(record)
        lab.write(path, study)
        if len(history) % 10 == 0:
            print(*context["task"], cutoff or "refit", len(history), "/", budget,
                  file=sys.__stdout__ or sys.stdout, flush=True)
    return history, path.name


def sources(root, data, tasks):
    refs = {}
    for target in dict.fromkeys(task[1] for task in tasks):
        base = suite.baselines(root, data, target)
        refs[target] = dict(base)
        for family, t, _ in tasks:
            if t == target and family in suite.LIBRARIES:
                suite.backend(family)
                refs[t][family] = suite.reference(root, data, t, family, base)
    return refs


def context_for(data, task, refs):
    family, target, _ = task
    return dict(protocol=VERSION, task=list(task), dataset=data[2], versions=lab.versions(),
                optuna=optuna.__version__, backend=suite.LIBRARIES.get(family, ("", ""))[1],
                budget=len(core.grid(target)) if family == "Linear" else budget_for(family),
                parent=refs[family][0], linear=refs["Linear"][0])


def persist(root, context, role, forecast, oof, summary):
    family, target, _ = context["task"]
    slug = f"tune-{family.lower().replace(' ', '-')}-{target.replace('_','-')}-{role}-v1"
    parent = context["parent"]
    for path in (root / "artifacts/runs").glob("*/run.json"):
        row = lab.read(path)
        if row["name"] == slug and row.get("search_context") == context:
            if row["parent"] != parent or any(row.get(k) != v for k, v in summary.items()):
                raise ValueError("Existing tuned evaluation differs. Inspect the study before replacing it.")
            key = row["run_id"]
            break
    else:
        key = lab.register(slug, forecast, oof, summary, parent=parent, root=root)
    windows.verify(root, key, oof)
    lab.rebuild(root)
    return key


def breakdown(frame, target, early):
    def score(g):
        return dict(games=len(g), **lab.metrics(target, g.actual, g.prediction))
    return dict(overall=score(frame), early=score(frame.loc[early.loc[frame.index]]),
                established=score(frame.loc[~early.loc[frame.index]]),
                seasons={s: score(g) for s, g in frame.groupby("season")},
                early_seasons={s: score(g) for s, g in frame.loc[early.loc[frame.index]].groupby("season")})


def run_task(root, data, task, refs):
    family, target, objective = task
    if task not in core.LINEAR + core.TREES:
        raise ValueError("Unknown study")
    x, y, fp, extra, state = data
    if set(y.season) != set(lab.SEASONS) or state.ratings.season != lab.SEASONS[-1]:
        raise ValueError("Development data only")
    matrix = cold.design(x, extra, target, "prior")
    early = logistic.history_band(x, x.index).isin(["0–4", "5–9"])
    context = context_for(data, task, refs)
    # Reuse the same LightGBM win trials for a second selection by early log loss.
    roles = ["overall", "early"] if task == core.TREES[0] else [objective]
    outputs = {role: [] for role in roles}
    choices = {role: {} for role in roles}
    final = {}
    for cutoff in OUTER+[None]:
        inner, _ = core.split(y, cutoff, None)
        history, path = search(root, context, cutoff, lambda cfg: core.evaluate(
            matrix.loc[inner], y.loc[inner], early.loc[inner], family, target, cfg, cutoff))
        for role in roles:
            best = min(history, key=lambda row: row["scores"][role])
            cfg = best["params"]
            model, train, valid = core.fit_fold(matrix, y, family, target, cfg, cutoff)
            choices[role][cutoff or "refit"] = dict(config=cfg, study=path, inner=core.inner_seasons(cutoff),
                inner_scores=best["scores"], train=len(train), trials=len(history))
            if cutoff is None:
                final[role] = model, train
            else:
                pred = lab.predict(model, target, matrix.loc[valid])
                outputs[role].append(pd.DataFrame(dict(season=cutoff, actual=y.loc[valid, target],
                                                       prediction=pred)))
    result = []
    for role in roles:
        fitted, train = final[role]
        oof = pd.concat(outputs[role], verify_integrity=True)
        for baseline in ("Linear", family):
            pd.testing.assert_frame_equal(refs[baseline][1][["season", "actual"]], oof[["season", "actual"]])
        cfg = choices[role]["refit"]["config"]
        folds = {s: dict(train=choices[role][s]["train"], validation=len(g),
                         metrics=lab.metrics(target, g.actual, g.prediction))
                 for s, g in oof.groupby("season")}
        summary = dict(target=target, window=cfg["window"], dataset=fp, feature_version=lab.VERSION,
                       features=cold.base(target)+cold.elo.FIELDS, variant="prior", protocol=cold.PROTOCOL,
                       family=family, role=role, model_columns=fitted.named_steps["select"].columns,
                       training_seasons=sorted(y.loc[train, "season"].unique().tolist()),
                       through=state.ratings.through, search_context=context, selections=choices[role],
                       tuning_recipe=cfg, folds=folds, pooled=lab.metrics(target, oof.actual, oof.prediction))
        forecast = cold.Forecast(fitted, state, target, "prior")
        key = persist(root, context, role, forecast, oof, summary)
        teams = sorted(state.ratings.ratings)
        probe = x[cold.base(target)].tail(1).assign(season=state.ratings.season,
            game_date=pd.Timestamp(state.ratings.through)+pd.Timedelta(days=1),
            home_team_id=teams[0], away_team_id=teams[1])
        np.testing.assert_allclose(lab.infer(key, probe, root), lab.predict(forecast, target, probe),
                                   rtol=0, atol=1e-10)
        result.append(dict(target=target, family=family, role=role, run_id=key, context=context,
                           choices=choices[role], selected_columns=summary["model_columns"],
                           scores=breakdown(oof, target, early),
                           baseline=breakdown(refs[family][1], target, early),
                           linear=breakdown(refs["Linear"][1], target, early)))
    return result


def run(root, data, section):
    tasks = {"linear": core.LINEAR, "trees": core.TREES}[section]
    refs = sources(root, data, tasks)
    results = []
    with threadpool_limits(limits=1):
        for task in tasks:
            print("Study", *task, file=sys.__stdout__ or sys.stdout, flush=True)
            results.extend(run_task(root, data, task, refs[task[1]]))
    lab.write(root / DIR / (section+".json"), results)
    return results


def table(results):
    rows = []
    for r in results:
        target = r["target"]
        metric = windows.PRIMARY[target]
        scope = r["role"]
        scores = r["scores"]
        splits = "early_seasons" if scope == "early" else "seasons"
        gain = lambda competitor: r[competitor][scope][metric] - scores[scope][metric]
        rows.append(dict(target=target, family=r["family"], role=scope, metric=metric,
                         overall=scores["overall"][metric], early=scores["early"][metric],
                         established=scores["established"][metric],
                         gain_vs_parent=gain("baseline"), gain_vs_linear=gain("linear"),
                         wins_vs_linear=sum(g[metric] < r["linear"][splits][s][metric]
                                            for s, g in scores[splits].items())))
    return pd.DataFrame(rows)


def report(root, data):
    results = []
    master = {r["run_id"]: r for r in lab.read(root / lab.MASTER)["runs"]}
    for section, tasks in (("linear", core.LINEAR), ("trees", core.TREES)):
        rows = lab.read(root / DIR / (section+".json"))
        refs = sources(root, data, tasks)
        expected = [(context_for(data, t, refs[t[1]]), role) for t in tasks
                    for role in (["overall", "early"] if t == core.TREES[0] else [t[2]])]
        if [(r["context"], r["role"]) for r in rows] != expected:
            raise ValueError("Rerun the matching "+section+" notebook")
        for r in rows:
            key = r["run_id"]
            entry = master[key]
            if entry["parent"] != r["context"]["parent"] or entry["stage"] != "tuned":
                raise ValueError("Tuning lineage mismatch")
            frame = pd.read_parquet(root / "artifacts/runs" / key / "validation.parquet")
            windows.verify(root, key, frame)
            early = logistic.history_band(data[0], frame.index).isin(["0–4", "5–9"])
            if breakdown(frame, r["target"], early) != r["scores"]:
                raise ValueError("Tuning scores changed")
        results.extend(rows)
    lab.write(root / REPORT, dict(protocol=VERSION, dataset=data[2], validation=OUTER,
              development_only=True, comparison=table(results).to_dict("records"), candidates=results))
    return results

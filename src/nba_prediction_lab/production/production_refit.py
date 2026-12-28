"""Build immutable local candidates from the frozen, reviewed Phase 3.6 runs."""
from copy import deepcopy
from importlib.metadata import version as installed
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

import joblib
import numpy as np
import pandas as pd
from sklearn.base import clone
from threadpoolctl import threadpool_limits

import holdout_replay as h
import margin_review as review
from holdout_replay import cold, lab
from logistic_elo import refit_index
from tuning_core import fit_weighted

from nba_prediction_lab.shared.paths import ROOT
from nba_prediction_lab.shared.lineage import source_digest, code_matches, same_context
STORE = Path("artifacts/production")
INDEX = STORE/"registry.json"
REPORT = lab.MASTER.parent/"35_production_refit.json"
READY = lab.MASTER.parent/"36_production_readiness.json"
LIVE = h.sr.LIVE
# Canonical JSON checksums, independent of Windows line endings.
REVIEWED = ("9c2ff11771db6783ade68463608b90a29cf3de59b92d1daddd6d76fe433dce39",
            "df07725d2f92858be84a3bf9d0c0b47625942bb671a4254a7353b0201d312983")


def runtime():
    return dict(lab.versions(), lightgbm=installed("lightgbm"))


def decision(evaluation, diagnostic):
    if ((h.digest_json(evaluation), h.digest_json(diagnostic)) != REVIEWED
            or diagnostic["selection"] != h.PIN
            or evaluation["predictions_sha256"] != diagnostic["predictions_sha256"]
            or evaluation["failed"] != ["champion_margin.mae"]
            or evaluation["status"] != "INVESTIGATE"
            or diagnostic["production_approved"] is not False):
        raise ValueError("Expected reviewed evaluation and margin diagnostic")
    return dict(scope="local_candidate_only", official_status=evaluation["status"],
                home_win="accepted", total="accepted", margin="conditional",
                margin_mae=diagnostic["mae"], original_limit=diagnostic["limit"],
                limitation="Monitor rolling MAE, favorite bias and frequency of 20+ point results.",
                automatic_promotion=False, deployment_approved=False)


def prepare(root=ROOT):
    # Validate all source runs before the completed season enters training.
    b = h.preflight(root)
    f, receipt = h.saved(root, b["policy"])
    diag = lab.read(root/review.OUTPUT)
    evaluation = lab.read(root/h.OUT/"33_evaluation.json")
    ruling = decision(evaluation, diag)
    hx, hy, games, seal = h.snapshot(root, b)
    if (receipt["holdout"] != seal or evaluation["policy"] != b["policy"]
            or evaluation["predictions_sha256"] != receipt["predictions_sha256"]
            or not f.index.equals(hy.index) or not f[list(h.TARGETS)].eq(hy[list(h.TARGETS)]).all().all()
            or diag["source_report_sha256"] != lab.digest(root/h.OUT/"33_evaluation.json")):
        raise ValueError("Replay lineage mismatch")
    state = deepcopy(b["state"])
    extra = cold.replay(games, hy, state)
    np.testing.assert_allclose(extra, f[list(extra)], rtol=0, atol=1e-10)
    if state.ratings.season != h.SEASON or any(v[0] != 82 for v in state.current.values()):
        raise ValueError("Incomplete season state")
    sources = dict(protocol="refit-v1", selection=h.PIN, reports=list(REVIEWED),
                   dataset=b["policy"]["dataset"], replay=receipt["predictions_sha256"],
                   snapshot=seal["files"], cutoff=state.ratings.through, versions=runtime(),
                   code={name:source_digest(root, name) for name in
                         ("production_refit.py", "holdout_replay.py", "cold_start.py",
                          "tuning_core.py", "selection_lab.py", "boost_suite.py",
                          "experiments.py", Path(cold.elo.__file__).name, "logistic_elo.py")})
    # Do not create a new refit merely because the verified source was relocated.
    # Match every non-code input and validate the original signed-off source hashes.
    version = "season-2025-26-"+h.digest_json(sources)[:16]
    for existing, entry in registry(root)["candidates"].items():
        folder = root/STORE/existing
        path = folder/"manifest.json"
        if lab.digest(path) != entry["manifest_sha256"]:
            raise ValueError("Manifest changed")
        old = lab.read(path)
        comparable = ({k:v for k,v in old["sources"].items() if k != "code"}
                      == {k:v for k,v in sources.items() if k != "code"})
        if comparable and not same_context(root, old["sources"], sources):
            raise ValueError("Existing candidate source lineage differs; investigate, do not refit")
        if same_context(root, old["sources"], sources) and old["decision"] == ruling:
            load(root, existing)  # Existing model, monitoring and environment verification.
            sources, version = old["sources"], existing
            break
    return dict(bundle=b, state=state, x=hx, y=hy, extra=extra, decision=ruling,
                sources=sources, version=version,
                baseline=baseline(evaluation, f, hx))


def baseline(evaluation, frame, x):
    return dict(scope="frozen predecessors on 2025-26; no refit accuracy claim",
                overall=evaluation["overall"], slices=evaluation["slices"],
                limits=h.LIMITS, blowout_rate=float(frame.margin.abs().ge(20).mean()),
                feature_reference={k:dict(mean=float(x[k].mean()) if x[k].count() else None,
                                          sd=float(x[k].std(ddof=0)) if x[k].count() else None,
                                          missing=float(x[k].isna().mean())) for k in x},
                predictions={k:dict(mean=float(frame[k].mean()), sd=float(frame[k].std(ddof=0)))
                             for k in evaluation["overall"]})


def train_component(original, row, b, hx, hy, extra, state):
    t = original.target
    keep = refit_index(b["y"], hy, row["window"])
    labels = pd.concat([b["y"], hy], verify_integrity=True).loc[keep]
    if set(hy.season) != {h.SEASON} or labels.game_date.max() != hy.game_date.max():
        raise ValueError("Unexpected training cutoff")
    X = pd.concat([cold.design(b["x"], b["extra"], t, original.variant),
                   cold.design(hx, extra, t, original.variant)], verify_integrity=True).loc[keep]
    cfg = row.get("tuning_recipe") or {}
    if cfg and cfg["window"] != row["window"]:
        raise ValueError("Window differs from frozen recipe")
    half = cfg.get("half_life", 0)
    pipeline = fit_weighted(clone(original.pipeline), X, labels[t], labels.season, half)
    detail = dict(target=t, parent=row["run_id"], window=row["window"], half_life=half,
                  seasons=sorted(labels.season.unique().tolist()), games=len(labels),
                  columns=list(X), selected=row.get("model_columns", list(X)), recipe=cfg)
    return cold.Forecast(pipeline, state, t, original.variant), detail


def build(data):
    b, state = data["bundle"], data["state"]
    models, metadata, recipes = {}, {}, {}
    with threadpool_limits(limits=1):
        for name, original in b["models"].items():
            if name in b["rows"]:
                row = b["rows"][name]
                if original.method != "raw" or original.recipe not in {
                        "logistic", "ridge", "fade", "tuned-rf-tuned-ridge", "tuned-rf-ridge"}:
                    raise ValueError("Unsupported learned second-level model")
                models[name] = deepcopy(original)
                recipes[name] = {k:row[k] for k in ("model","target","inputs","run_id")}
                if "final_radii" in row:
                    recipes[name]["final_radii"] = row["final_radii"]
                continue
            print("Refitting", name, flush=True)
            parent = lab.read(b["folders"][name]/"run.json")
            models[name], metadata[name] = train_component(
                original, parent, b, data["x"], data["y"], data["extra"], state)
    for row in recipes.values():
        if not set(row["inputs"]) <= set(metadata) | {"history"}:
            raise ValueError("Missing recipe input")
    return dict(models=models, rows=recipes, state=state, features=list(data["x"]),
                version=data["version"]), metadata


def forecast(package, x, games):
    """Quote one pregame slate from an already current state without updating it."""
    if (not x.index.equals(games.index) or not x.index.is_unique or x.index.hasnans
            or list(x) != package["features"] or list(games) != cold.elo.FIELDS
            or set(games.season) != {LIVE} or np.isinf(x.to_numpy(dtype=float, na_value=np.nan)).any()):
        raise ValueError("Expected aligned pregame inputs and one live slate")
    state = deepcopy(package["state"])
    state.ratings.predict_proba(games)
    state.start(LIVE)
    if pd.concat([games.home_team_id, games.away_team_id]).duplicated().any():
        raise ValueError("Duplicate team on slate")
    info = []
    for key, home, away in games[["home_team_id","away_team_id"]].itertuples(name=None):
        for team, side in ((home,"home"),(away,"away")):
            n = x.at[key,side+"_history_games"]
            if pd.isna(n) or n != state.current.get(team,(0,))[0]:
                raise ValueError("History does not match current state")
        info.append(state.quote(home, away)[0])
    result = h.predict(package, x, pd.DataFrame(info, index=x.index))
    if not np.isfinite(result.to_numpy(float)).all():
        raise ValueError("Nonfinite forecast")
    return result


def probe(package, n=0):
    """Use fabricated opening and boundary fixtures, with no live outcomes."""
    simulated = dict(package, state=deepcopy(package["state"]))
    state = simulated["state"]
    teams = sorted(state.current)[:4]
    state.start(LIVE)
    for _ in range(n):
        for home, away in zip(teams[::2], teams[1::2]):
            state.update(home, away, 214., 6., state.quote(home, away)[1])
    games = pd.DataFrame(dict(season=LIVE, game_date=pd.Timestamp("2026-10-20")+pd.Timedelta(days=2*n),
                              home_team_id=teams[::2], away_team_id=teams[1::2]),
                         index=["synthetic-1","synthetic-2"])
    x = pd.DataFrame(np.nan, index=games.index, columns=package["features"])
    for side in ("home","away"):
        x[side+"_history_games"] = n
    x["diff_history_games"] = 0
    return simulated, x, games


def registry(root):
    if not (root/INDEX).exists():
        return dict(schema=1, candidates={})
    return lab.read(root/INDEX)


def load(root, version):
    entry = registry(root)["candidates"][version]
    folder = root/STORE/version
    if lab.digest(folder/"manifest.json") != entry["manifest_sha256"]:
        raise ValueError("Manifest changed")
    manifest = lab.read(folder/"manifest.json")
    if (manifest["version"] != version or manifest["sources"]["versions"] != runtime()
            or lab.digest(folder/"monitoring.json") != entry["monitoring_sha256"]
            or not code_matches(root, manifest["sources"]["code"])
            or lab.digest(folder/"model.joblib") != manifest["model_sha256"]):
        raise ValueError("Candidate checksum or environment mismatch")
    package = joblib.load(folder/"model.joblib")
    if package["version"] != version or package["features"] != manifest["features"]:
        raise ValueError("Feature schema mismatch")
    return package, manifest


def refit(root, data):
    version = data["version"]
    target = root/STORE/version
    index = registry(root)
    if version not in index["candidates"]:
        if target.exists():
            raise ValueError("Unindexed bundle exists. Preserve it for review.")
        model, components = build(data)
        target.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=target.parent) as temp:
            stage = Path(temp)/"candidate"
            stage.mkdir()
            joblib.dump(model, stage/"model.joblib", compress=3)
            restored = joblib.load(stage/"model.joblib")
            for n in (0, 9, 10, 20):
                np.testing.assert_allclose(forecast(*probe(model,n)), forecast(*probe(restored,n)),
                                           rtol=0, atol=1e-10)
            manifest = dict(version=version, sources=data["sources"], decision=data["decision"],
                            created=h.sr.now(), model_sha256=lab.digest(stage/"model.joblib"),
                            components=components, recipes=model["rows"], features=model["features"],
                            intervals="frozen development radii", scope="offline_candidate")
            lab.write(stage/"manifest.json", manifest)
            lab.write(stage/"monitoring.json", data["baseline"])
            entry = dict(manifest_sha256=lab.digest(stage/"manifest.json"),
                         monitoring_sha256=lab.digest(stage/"monitoring.json"), status="staged")
            stage.rename(target)
        index["candidates"][version] = entry
        lab.write(root/INDEX, index)
    _, manifest = load(root, version)
    if manifest["sources"] != data["sources"] or manifest["decision"] != data["decision"]:
        raise ValueError("Stale candidate")
    lab.write(root/REPORT, manifest)
    return manifest


def verify_outputs(out, n):
    def same(left, right):
        np.testing.assert_allclose(left, right, atol=1e-10, rtol=0)

    same(out.history, n)
    for t, base, other in (("home_win", "Tuned Linear", "HistGradientBoosting"),
                           ("margin", "Linear", "LightGBM")):
        primary = out[t+"__"+base]
        weight = max(0, 1-n/20)
        same(out["champion_"+t], primary)
        same(out["challenger_"+t], primary*(1-weight)+out[t+"__"+other]*weight)
    for role, late in (("champion_", "Tuned Linear"), ("challenger_", "Linear")):
        same(out[role+"total"], out["total__"+("Tuned Random Forest" if n < 10 else late)])
        if not out[role+"home_win"].between(0, 1).all():
            raise ValueError("Invalid probability")
        home, away = out[role+"home_score"], out[role+"away_score"]
        same(home-away, out[role+"margin"])
        same(home+away, out[role+"total"])
        for t in ("margin", "total"):
            key = role+t
            limits = out[[key+s for s in ("_lo95","_lo80","","_hi80","_hi95")]]
            if not (np.diff(limits.to_numpy(), axis=1) >= 0).all():
                raise ValueError("Invalid interval order")


def verify_readiness(root=ROOT):
    """Read-only comparison of the saved production probes against the original evidence."""
    report = lab.read(root/REPORT)
    saved = lab.read(root/READY)
    model, manifest = load(root, report["version"])
    entry = registry(root)["candidates"][report["version"]]
    if (manifest != report or saved["version"] != report["version"]
            or entry["status"] != "verified_offline" or saved["status"] != entry["status"]
            or saved["manifest_sha256"] != entry["manifest_sha256"]
            or saved["monitoring_sha256"] != entry["monitoring_sha256"]
            or saved["decision"] != manifest["decision"]
            or saved["cutoff"] != manifest["sources"]["cutoff"]
            or manifest["sources"]["reports"] != list(REVIEWED)
            or manifest["sources"]["selection"] != h.PIN
            or manifest["decision"]["deployment_approved"] is not False
            or model["state"].ratings.through != saved["cutoff"]):
        raise ValueError("Verified production readiness evidence mismatch")
    cases = (0, 9, 10, 19, 20)
    if len(saved["synthetic_probes"]) != len(cases):
        raise ValueError("Incomplete saved boundary probes")
    with threadpool_limits(limits=1):
        for n, reference in zip(cases, saved["synthetic_probes"]):
            case = probe(model, n)
            out = forecast(*case)
            verify_outputs(out, n)
            pd.testing.assert_frame_equal(out, forecast(*case))
            quote = out[["history", *model["rows"]]].iloc[0].to_dict()
            if quote.keys() != reference.keys():
                raise ValueError("Probe schema mismatch")
            np.testing.assert_allclose([quote[k] for k in reference], list(reference.values()),
                                       rtol=0, atol=1e-10)
    return saved


def readiness(root=ROOT):
    if (root/READY).exists():
        saved = lab.read(root/READY)
        report = lab.read(root/REPORT)
        if saved["version"] == report["version"]:
            return verify_readiness(root)
    report = lab.read(root/REPORT)
    version = report["version"]
    model, manifest = load(root, version)
    if (manifest != report or manifest["sources"]["reports"] != list(REVIEWED)
            or manifest["sources"]["selection"] != h.PIN
            or manifest["decision"]["deployment_approved"] is not False
            or model["state"].ratings.through != manifest["sources"]["cutoff"]):
        raise ValueError("Review manifest mismatch")
    samples, times = [], []
    with threadpool_limits(limits=1):
        for n in (0, 9, 10, 19, 20):
            case = probe(model, n)
            out = forecast(*case)
            verify_outputs(out, n)
            pd.testing.assert_frame_equal(out, forecast(*case))
            samples.append(out[["history", *model["rows"]]].iloc[0].to_dict())
        case = probe(model)
        for _ in range(20):
            start = perf_counter()
            forecast(*case)
            times.append(1000*(perf_counter()-start))
    index = registry(root)
    entry = index["candidates"][version]
    entry["status"] = "verified_offline"
    result = dict(version=version, status=entry["status"], decision=manifest["decision"],
                  manifest_sha256=entry["manifest_sha256"], monitoring_sha256=entry["monitoring_sha256"],
                  cutoff=manifest["sources"]["cutoff"], synthetic_probes=samples,
                  checks=["reload","repeatability","gates","probabilities","score arithmetic","interval order"],
                  two_game_latency_ms=dict(repeats=len(times), median=float(np.median(times)),
                                           p95=float(np.percentile(times,95))),
                  note="Synthetic slates only. No live accuracy or deployment approval.")
    lab.write(root/READY, result)
    lab.write(root/INDEX, index)
    return result

"""Deterministic comparisons; fresh run UUIDs and file serialization are not semantic identity."""
import json
import math
import re

from nba_prediction_lab.artifacts.catalog import safe
from nba_prediction_lab.execution.engine import file_hash

TOLERANCES = {"features_rtol": 0.0, "features_atol": 1e-10,
              "predictions_rtol": 1e-8, "predictions_atol": 1e-8,
              "metrics_rtol": 1e-8, "metrics_atol": 1e-8}


def read(root, relative):
    return json.loads(safe(root, relative).read_text(encoding="utf-8"))


def equal_values(left, right, location="value"):
    if type(left) is not type(right):
        raise ValueError(f"Type differs: {location}")
    if isinstance(left, dict):
        if left.keys() != right.keys():
            raise ValueError(f"Keys differ: {location}")
        for key in left:
            equal_values(left[key], right[key], f"{location}.{key}")
    elif isinstance(left, list):
        if len(left) != len(right):
            raise ValueError(f"Length differs: {location}")
        for i, (a,b) in enumerate(zip(left,right)):
            equal_values(a,b,f"{location}[{i}]")
    elif isinstance(left, float):
        if not math.isfinite(left) or not math.isfinite(right) or not math.isclose(
                left, right, rel_tol=TOLERANCES["metrics_rtol"], abs_tol=TOLERANCES["metrics_atol"]):
            raise ValueError(f"Metric differs: {location}")
    elif left != right:
        raise ValueError(f"Value differs: {location}")


def frames(left, right, *, features=False, exact=False):
    import pandas as pd
    tolerance = "features" if features else "predictions"
    a,b=pd.read_parquet(left),pd.read_parquet(right)
    pd.testing.assert_index_equal(a.index,b.index,exact=True)
    pd.testing.assert_index_equal(a.columns,b.columns,exact=True)
    for col in a:
        if not pd.api.types.is_float_dtype(a[col].dtype) or col == "actual" or exact:
            pd.testing.assert_series_equal(a[col],b[col],check_exact=True)
    pd.testing.assert_frame_equal(a,b,
        check_exact=exact, check_dtype=True, check_like=False,
        rtol=TOLERANCES[tolerance+"_rtol"], atol=TOLERANCES[tolerance+"_atol"])


def run_inventory(root, *, verify_models=False):
    """Read and verify original registry/OOF receipts without loading model pickle files."""
    registry = read(root,"artifacts/registry.json")["models"]
    rows = read(root,"results/local/model_results.json")["runs"]
    master = {row["run_id"]:row for row in rows}
    if len(master) != len(rows) or set(registry) != set(master):
        raise ValueError("Master and registry run IDs differ")
    result = {}
    for key, info in registry.items():
        if not re.fullmatch("[0-9a-f]{32}",key):
            raise ValueError("Invalid model ID")
        folder = f"artifacts/runs/{key}"
        row = read(root,folder+"/run.json")
        if (row["run_id"] != key or info["model_sha256"] != row["model_sha256"]
                or info["features"] != row["features"] or info["target"] != row["target"]
                or info["versions"] != row["versions"]
                or file_hash(safe(root,folder+"/validation.parquet")) != row["predictions_sha256"]
                or any(master[key][k] != row[k] for k in ("name","stage","parent","target","window","dataset","pooled","folds"))
                or info["name"] != row["name"] or info["feature_version"] != row["feature_version"]
                or info["training_seasons"] != row["training_seasons"]
                or info["path"] != folder+"/model.joblib"
                or (verify_models and file_hash(safe(root,folder+"/model.joblib")) != row["model_sha256"])):
            raise ValueError(f"Run evidence mismatch: {key}")
        semantic = json.dumps([row[k] for k in ("name","target","window","stage","features",
                                                "training_seasons","feature_version")],sort_keys=True)
        result.setdefault(semantic,[]).append((key,row,folder+"/validation.parquet"))
    identity = {row[0]: semantic for semantic, rows in result.items() for row in rows}
    for rows in result.values():
        for _, row, _ in rows:
            parent = row["parent"]
            if parent is not None and parent not in identity:
                raise ValueError(f"Unknown parent run: {parent}")
            row["_parent_semantic"] = identity.get(parent)
    return result


def compare(reference, candidate):
    """Compare features, exact labels, all comparable OOF runs, metrics and decisions."""
    issues = []
    counts = {"features":0, "labels":0, "runs":0, "selection":0}
    def check(label, fn):
        try:
            fn()
            return True
        except (AssertionError, ValueError, OSError, KeyError, TypeError) as exc:
            issues.append({"check":label,"error":str(exc)[:1200]})
            return False

    for name in ("predictors","labels"):
        path = f"data/development-v1/{name}.parquet"
        if check(name, lambda: frames(safe(reference,path),safe(candidate,path),
                                     features=name=="predictors",exact=name=="labels")):
            counts["features" if name=="predictors" else "labels"] = 1
    def manifest_contract():
        a,b = (read(root,"data/development-v1/manifest.json") for root in (reference,candidate))
        keys=("feature_version","sources","folds","locked_season","rows","columns","timing_audit")
        equal_values({k:a[k] for k in keys},{k:b[k] for k in keys},"dataset contract")
    check("dataset contract",manifest_contract)
    try:
        a,b = run_inventory(reference),run_inventory(candidate)
    except (ValueError,OSError,KeyError,TypeError) as exc:
        issues.append({"check":"registry","error":str(exc)})
        a,b={},{}
    for key in sorted(a.keys() | b.keys()):
        left,right = a.get(key,[]),b.get(key,[])
        label = json.loads(key)[0]+":"+json.loads(key)[1]
        if len(left)!=1 or len(right)!=1:
            issues.append({"check":label,"error":f"Missing/ambiguous run: original={len(left)}, rebuilt={len(right)}"})
            continue
        _,old,oldfile = left[0]
        _,new,newfile = right[0]
        def run_check():
            if old["_parent_semantic"] != new["_parent_semantic"]:
                raise ValueError("Parent run lineage differs")
            frames(safe(reference,oldfile),safe(candidate,newfile))
            equal_values(old["pooled"],new["pooled"],label+".pooled")
            equal_values(old["folds"],new["folds"],label+".folds")
        if check(label,run_check):
            counts["runs"]+=1
    def selection():
        original, rebuilt = (read(r,"results/local/28_selection.json") for r in (reference,candidate))
        for doc in (original,rebuilt):
            if doc["holdout_opened"] or doc["status"]!="development_selection_only":
                raise ValueError("Selection is not development-only")
        equal_values(original["rules"],rebuilt["rules"],"selection rules")
        def decisions(doc):
            return {t:{k:v for k,v in d.items() if k not in ("champion_id","challenger_id")}
                    for t,d in doc["decisions"].items()}
        equal_values(decisions(original),decisions(rebuilt),"selection decisions")
        def finalists(doc):
            return {f'{r["target"]}:{r["model"]}':{k:v for k,v in r.items() if k!="run_id"}
                    for r in doc["results"]}
        equal_values(finalists(original),finalists(rebuilt),"finalist scores")
    if check("selection",selection):
        counts["selection"]=1
    return {"schema":1,"status":"PASS" if not issues and counts["runs"] else "FAIL",
            "counts":counts,"tolerances":TOLERANCES,"issues":issues,
            "scope":"development rebuild; no independent holdout retest or promotion"}

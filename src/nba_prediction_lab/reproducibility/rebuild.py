"""Explicit isolated rebuild using frozen development inputs, never the protected holdout."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
from uuid import uuid4
import shutil

from nba_prediction_lab.artifacts.catalog import safe, files
from nba_prediction_lab.artifacts.management import writer
from nba_prediction_lab.execution.engine import file_hash
from nba_prediction_lab.execution.registry import REGISTRY
from nba_prediction_lab.reproducibility.compare import compare, read, run_inventory
from nba_prediction_lab.shared.paths import ROOT

REBUILDS = "workspace/rebuilds"
# Notebook 06 is a seal verification of a *specific original* development dataset;
# 32–39 depend on the reviewed immutable selection, so do not run against fresh UUIDs.
DEVELOPMENT = "00-05,07-31"
SOURCE_DIRS = ("src","notebooks")
SOURCE_FILES = ("runner.py","pyproject.toml","uv.lock")
REF_FILES = ("data/development-v1/predictors.parquet","data/development-v1/labels.parquet",
             "data/development-v1/manifest.json","data/integrity-report.json",
             "artifacts/registry.json","results/local/model_results.json","results/local/28_selection.json")


def frozen_inputs(root):
    from nba_prediction_lab.data.research_data import SEASONS, TABLES
    from nba_prediction_lab.features.research_integrity import TABLES as AUDIT_TABLES
    meta = read(root,"data/development-v1/manifest.json")
    audit = read(root,"data/integrity-report.json")
    if audit["dataset_manifest_sha256"] != file_hash(safe(root,REF_FILES[2])):
        raise ValueError("Original development audit changed")
    for season in SEASONS:
        for prefix, tables in (("data/hub-v1",TABLES),("data/integrity-v1",AUDIT_TABLES)):
            base = f"{prefix}/{season}"
            manifest = base+"/manifest.json"
            hashes = read(root,manifest)
            if prefix=="data/hub-v1":
                if meta["sources"][season] != file_hash(safe(root,manifest)):
                    raise ValueError(f"Frozen source manifest changed: {season}")
                expected = {t:hashes[t]["sha256"] for t in tables}
            else:
                if hashes != audit["seasons"][season]["raw_hashes"]:
                    raise ValueError(f"Frozen audit source changed: {season}")
                expected = hashes
            yield manifest
            for table in tables:
                path=base+"/"+table+".parquet"
                if file_hash(safe(root,path))!=expected[table]:
                    raise ValueError(f"Frozen source checksum mismatch: {path}")
                yield path


def checked_copy(source_root, target_root, relative):
    source,target = safe(source_root,relative),safe(target_root,relative)
    target.parent.mkdir(parents=True,exist_ok=True)
    if target.exists():
        raise ValueError(f"Refusing overwrite: {relative}")
    before = file_hash(source)
    shutil.copy2(source,target)
    if file_hash(source)!=before or file_hash(target)!=before:
        raise ValueError(f"Copy checksum mismatch: {relative}")
    return before


def snapshot(root, folder):
    root=Path(root).resolve()
    checkout, reference = folder/"checkout",folder/"reference"
    checkout.mkdir(parents=True)
    reference.mkdir()
    original = run_inventory(root, verify_models=True)
    from nba_prediction_lab.evaluation.holdout_replay import selected
    selected(read(root,"results/local/28_selection.json"))  # development manifest only
    refs = list(REF_FILES)
    for rows in original.values():
        for _,_,path in rows:
            refs.extend((path,str(Path(path).with_name("run.json")).replace("\\","/")))
    captured = {p:checked_copy(root,reference,p) for p in refs}
    meta=read(reference,REF_FILES[2])
    for name in ("predictors","labels"):
        p=f"data/development-v1/{name}.parquet"
        if captured[p] != meta[name+"_sha256"]:
            raise ValueError("Original reference export checksum mismatch")
    sources = {p:checked_copy(root,checkout,p) for p in frozen_inputs(root)}
    code = {p:checked_copy(root,checkout,p) for p in SOURCE_FILES}
    for path in SOURCE_DIRS:
        for file in files(root,path):
            rel=file.relative_to(root).as_posix()
            if ((path=="src" and file.suffix==".py") or
                    (path=="notebooks" and rel in {n.path for n in REGISTRY.values()})):
                code[rel]=checked_copy(root,checkout,rel)
    # No copied .secrets, .env, .git, holdout, production model or original generated output.
    return {"reference":captured,"sources":sources,"code":code}


def state(folder, doc):
    path = folder/"state.json"
    temp=folder/"state.tmp"
    temp.write_text(json.dumps(doc,indent=2),encoding="utf-8")
    temp.replace(path)


def invoke(checkout, *args):
    env=os.environ.copy()
    for name in list(env):
        if name.startswith("NBA_") or name=="PYTHONPATH":
            env.pop(name,None)
    env["PYTHONPATH"]=str(checkout/"src")
    subprocess.run([sys.executable,str(checkout/"runner.py"),*args],cwd=checkout,env=env,check=True)


def rebuild(root=ROOT, *, execute=False, allow_training=False, cached=False):
    print("Isolated development rebuild: frozen Hub/audit development snapshots -> export -> audit ->",DEVELOPMENT)
    print("Notebook 06 and protected holdout/production/monitoring 32–39 excluded; original evidence untouched.")
    if not execute:
        print("Preview only. Add --execute --allow-training to run locally; no Hub refresh.")
        return None
    if not allow_training:
        raise PermissionError("Rebuild requires --allow-training")
    root=Path(root).resolve()
    name=datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")+"-"+uuid4().hex[:12]
    folder=safe(root,REBUILDS+"/"+name)
    with writer(root):
        folder.mkdir(parents=True,exist_ok=False)
        doc={"id":name,"status":"preparing"}
        state(folder,doc)
        try:
            doc.update(snapshot(root,folder))
            doc["status"]="running"
            state(folder,doc)
            checkout=folder/"checkout"
            invoke(checkout,"data","export")
            invoke(checkout,"data","audit")
            invoke(checkout,"notebooks","run",DEVELOPMENT,"--allow-training",*(["--cached"] if cached else []))
            doc["status"]="completed"
            state(folder,doc)
        except BaseException:
            doc["status"]="failed/interrupted"
            state(folder,doc)
            raise
    print("Completed isolated rebuild:",name)
    return name


def reproduce(root=ROOT, *, run_id=None):
    parent=safe(root,REBUILDS)
    if not run_id:
        completed=[p for p in parent.iterdir() if not p.is_symlink() and not p.is_junction() and p.is_dir() and (p/"state.json").is_file()
                   and read(p,"state.json")["status"]=="completed"] if parent.exists() else []
        if not completed:
            raise FileNotFoundError("No completed isolated rebuild. Run rebuild --all --cached --execute --allow-training locally.")
        run_id=max(completed,key=lambda p:p.name).name
    if not run_id or "/" in run_id or "\\" in run_id or run_id in (".",".."):
        raise ValueError("Invalid rebuild ID")
    folder=safe(root,REBUILDS+"/"+run_id)
    doc=read(folder,"state.json")
    if doc["status"]!="completed" or doc["id"]!=run_id:
        raise ValueError("Only completed rebuilds may be compared")
    with writer(root):
        for group,base in (("reference",folder/"reference"),("sources",folder/"checkout"),
                           ("code",folder/"checkout")):
            for path,checksum in doc[group].items():
                if file_hash(safe(base,path))!=checksum:
                    raise ValueError(f"Rebuild {group} changed: {path}")
        run_inventory(folder/"checkout", verify_models=True)
        report=compare(folder/"reference",folder/"checkout")
        report["run_id"]=run_id
        destination=safe(root,f"results/reproducibility/{run_id}.json")
        destination.parent.mkdir(parents=True,exist_ok=True)
        payload=json.dumps(report,indent=2,allow_nan=False)
        if destination.exists():
            if json.loads(destination.read_text(encoding="utf-8"))!=report:
                raise ValueError("Existing reproducibility report differs; preserve it for investigation")
        else:
            with destination.open("x",encoding="utf-8") as f:
                f.write(payload+"\n")
    print(json.dumps(report,indent=2))
    return report

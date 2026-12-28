"""Verified copy archives and archive-first cleanup. No historical source deletion."""
from contextlib import contextmanager
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
from uuid import uuid4

from nba_prediction_lab.artifacts.catalog import belongs, files, inventory, restore_allowed, safe
from nba_prediction_lab.execution.engine import STATE, file_hash
from nba_prediction_lab.shared.paths import ROOT

ARCHIVES = "workspace/archives"


@contextmanager
def writer(root):
    lock = safe(root, (STATE/"execution.lock").as_posix())
    lock.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    try:
        with os.fdopen(fd, "w") as f:
            f.write(str(os.getpid()))
        yield
    finally:
        lock.unlink(missing_ok=True)


def selection(root, group=None, *, clean=False, level="generated"):
    items = [i for i in inventory(root) if belongs(i, group)]
    if clean:
        return [i for i in items if i.protection == "disposable" and
                (level == "generated" or i.level == "temporary")]
    # Archive copies only from allowlisted restorable paths, no frozen or protected reads.
    return [i for i in items if i.protection in ("historical", "disposable")]


def show(items):
    for i in items:
        print(f"{i.protection:12} {i.group:16} {i.path} -> {i.logical}")
    print(f"{len(items)} catalog item(s)")


def _payload(root, items):
    root = Path(root).resolve()
    for i in items:
        for path in files(root, i.path):
            rel = path.relative_to(root).as_posix()
            if not restore_allowed(rel):
                raise ValueError(f"Unrecognized archive member: {rel}; no files changed")
            suffix = path.relative_to(root/i.path).as_posix()
            logical = i.logical if suffix == "." else i.logical+"/"+suffix
            yield rel, "payload/"+logical, path


def _archive(root, items):
    name = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")+"-"+uuid4().hex[:12]
    directory = safe(root, ARCHIVES+"/"+name)
    directory.mkdir(parents=True, exist_ok=False)
    rows = []
    for original, payload, source in _payload(root, items):
        target = safe(directory, payload)
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            raise ValueError("Duplicate archive path")
        before = file_hash(source)
        shutil.copy2(source, target)
        if file_hash(target) != before or file_hash(source) != before:
            raise ValueError(f"Source changed during archival: {original}")
        rows.append(dict(path=original, payload=payload, sha256=before, bytes=target.stat().st_size))
    manifest = dict(schema=1, archive_id=name, files=rows)
    raw = json.dumps(manifest, sort_keys=True, indent=2).encode("utf-8")
    (directory/"manifest.json").write_bytes(raw)
    (directory/"manifest.sha256").write_text(sha256(raw).hexdigest(), encoding="ascii")
    verify_archive(root, name)
    return name, rows


def verify_archive(root, name):
    if not name or any(c not in "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz-_" for c in name):
        raise ValueError("Invalid archive ID")
    directory = safe(root, ARCHIVES+"/"+name)
    raw = safe(directory, "manifest.json").read_bytes()
    if sha256(raw).hexdigest() != safe(directory, "manifest.sha256").read_text(encoding="ascii"):
        raise ValueError("Archive manifest checksum mismatch")
    doc = json.loads(raw)
    if doc["schema"] != 1 or doc["archive_id"] != name:
        raise ValueError("Archive metadata mismatch")
    seen, payloads = set(), set()
    for row in doc["files"]:
        original, payload = row["path"], row["payload"]
        if (original in seen or payload in payloads or not restore_allowed(original)
                or not payload.startswith("payload/")):
            raise ValueError("Unexpected archive entry")
        safe(root, original)
        source = safe(directory, payload)
        if source.stat().st_size != row["bytes"] or file_hash(source) != row["sha256"]:
            raise ValueError(f"Archive payload checksum mismatch: {payload}")
        seen.add(original)
        payloads.add(payload)
    return directory, doc["files"]


def archive(root=ROOT, *, group=None, apply=False):
    items = selection(root, group)
    show(items)
    if not apply or not items:
        print("Preview only; use --apply to create a verified copy archive (no removal).")
        return None
    with writer(root):
        name, rows = _archive(root, selection(root, group))
    print(f"Archive {name}: {len(rows)} verified files; originals preserved.")
    return name


def clean(root=ROOT, *, group=None, level="generated", confirm=None):
    items = selection(root, group, clean=True, level=level)
    show(items)
    if confirm != "CLEAN" or not items:
        print("Preview only; --confirm CLEAN archives then removes only listed disposable files.")
        return None
    with writer(root):
        name, rows = _archive(root, selection(root, group, clean=True, level=level))
        # Validate the entire batch before removing even one file.
        allowed = {i.path for i in selection(root, group, clean=True, level=level)}
        if any(r["path"] not in allowed or file_hash(safe(root, r["path"])) != r["sha256"] for r in rows):
            raise ValueError("Cleanup candidates changed; archive preserved.")
        for row in rows:
            safe(root, row["path"]).unlink()
    print(f"Removed {len(rows)} disposable files; recover from archive {name}.")
    return name


def restore(root=ROOT, *, name, confirm=None):
    directory, rows = verify_archive(root, name)
    missing = []
    for row in rows:
        path = safe(root, row["path"])
        if path.exists():
            if not path.is_file() or file_hash(path) != row["sha256"]:
                raise ValueError(f"Restore conflict, refusing overwrite: {row['path']}")
        else:
            missing.append(row)
    print(f"{len(missing)} missing file(s); {len(rows)-len(missing)} identical files left unchanged.")
    if confirm != "RESTORE":
        print("Preview only; use --confirm RESTORE to restore missing files.")
        return
    with writer(root):
        for row in missing:
            path = safe(root, row["path"])
            source = safe(directory, row["payload"])
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as out, source.open("rb") as inp:
                shutil.copyfileobj(inp, out)
            if file_hash(path) != row["sha256"]:
                raise ValueError(f"Restore checksum mismatch: {path}")

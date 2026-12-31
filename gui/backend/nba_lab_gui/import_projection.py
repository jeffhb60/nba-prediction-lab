"""Validate and publish a batch of projections with recoverable backups."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import shutil
import tempfile
from uuid import uuid4
from nba_lab_gui.research import read_document, SEASONS, MAX_BYTES

NAMES = ("snapshot.json", "research.json", "lifecycle.json", *(f"season-{s}.json" for s in SEASONS))
TRANSACTION = ".projection-transaction"


@contextmanager
def locked(destination):
    with (destination / ".projection-publisher.lock").open("a+b") as lock:
        if os.name == "nt":
            import msvcrt
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def copy_private(source, target):
    if source.is_symlink() or not source.is_file():
        raise ValueError("Unsafe projection file")
    with source.open("rb") as original, target.open("xb") as output:
        body = original.read(MAX_BYTES + 1)
        if len(body) > MAX_BYTES:
            raise ValueError("Projection exceeds limit")
        output.write(body)
    target.chmod(0o600)


def retire(transaction):
    # Rename before cleanup so an interruption during cleanup cannot trigger
    # rollback of a successful import or a completed rollback.
    retired = transaction.with_name(".projection-retired-" + uuid4().hex)
    transaction.rename(retired)
    shutil.rmtree(retired, ignore_errors=True)


def rollback(destination, transaction):
    manifest = json.loads((transaction / "manifest.json").read_text(encoding="utf-8"))
    if not isinstance(manifest, dict) or not manifest or any(
            name not in NAMES or type(existed) is not bool for name, existed in manifest.items()):
        raise ValueError("Invalid projection recovery manifest")
    # Keep backups intact until every destination has been restored. Recovery
    # can be repeated if it is itself interrupted.
    for name, existed in manifest.items():
        target = destination / name
        if existed:
            temp = transaction / ("restore-" + name)
            temp.unlink(missing_ok=True)
            copy_private(transaction / "backup" / name, temp)
            os.replace(temp, target)
        else:
            target.unlink(missing_ok=True)
    retire(transaction)


def import_batch(source, destination, replace=os.replace):
    transaction = destination / TRANSACTION
    with locked(destination):
        if transaction.exists():
            if transaction.is_symlink() or not transaction.is_dir():
                raise ValueError("Unsafe projection recovery directory")
            rollback(destination, transaction)
        for retired in destination.glob(".projection-retired-*"):
            if retired.is_dir() and not retired.is_symlink():
                shutil.rmtree(retired, ignore_errors=True)
        # Staging is private and on the same volume as the destination.
        work = Path(tempfile.mkdtemp(prefix=".projection-stage-", dir=destination))
        try:
            (work / "new").mkdir(mode=0o700)
            (work / "backup").mkdir(mode=0o700)
            manifest = {}
            for name in NAMES:
                path = source / name
                if not path.exists() and not path.is_symlink():
                    continue
                staged = work / "new" / name
                copy_private(path, staged)
                document = read_document(staged)
                if name == "lifecycle.json":
                    from nba_lab_gui.lifecycle_review import validate
                    if validate(document) is None:
                        raise ValueError("Invalid lifecycle review")
                if document is None:
                    raise ValueError("Invalid projection: " + name)
                target = destination / name
                existed = target.exists() or target.is_symlink()
                if existed:
                    copy_private(target, work / "backup" / name)
                manifest[name] = existed
            if not manifest:
                raise ValueError("No projections found")
            (work / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
            work.rename(transaction)
            try:
                for name in manifest:
                    replace(transaction / "new" / name, destination / name)
            except Exception:
                rollback(destination, transaction)
                raise
            retire(transaction)
            return len(manifest)
        finally:
            if work.exists():
                shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    print("Imported private projections:", import_batch(
        Path("/run/gui-import"), Path("/var/lib/nba-lab")))

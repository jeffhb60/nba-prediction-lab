"""Isolated notebook execution, conservative content-addressed resume and safety gates."""
from hashlib import sha256
from importlib.metadata import distributions
from importlib.util import find_spec
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import NamedTemporaryFile
from time import perf_counter

from nba_prediction_lab.execution.registry import REGISTRY
from nba_prediction_lab.shared.paths import ROOT

SEASON = "2025-26"
STATE = Path("workspace/notebook-runs")
RENDERED = Path("workspace/executed_notebooks")


def authorize(entries, *, allow_training=False, confirm_holdout=None):
    forbidden = [n.number for n in entries if n.training and not allow_training]
    protected = [n.number for n in entries if n.holdout and confirm_holdout != SEASON]
    if forbidden or protected:
        raise PermissionError(f"Explicit permission required: training {forbidden} (--allow-training); "
                              f"protected holdout {protected} (--confirm-holdout {SEASON})")


def require_libraries(entries):
    names = {"nbformat", "IPython"} | {lib for n in entries for lib in n.libraries}
    missing = sorted(n for n in names if find_spec(n) is None)
    if missing:
        raise RuntimeError("Missing notebook dependencies: " + ", ".join(missing))


def paths_for(root, paths):
    missing = [p for p in paths if not (root/p).exists()]
    if missing:
        raise FileNotFoundError("Missing required inputs/outputs: " + ", ".join(missing))


def file_hash(path):
    h = sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024*1024), b""):
            h.update(chunk)
    return h.hexdigest()


def path_hash(root, relative):
    path = root/relative
    if path.is_symlink():
        raise ValueError(f"Refusing symlink in execution cache: {relative}")
    if not path.exists():
        return None
    if path.is_file():
        return file_hash(path)
    h = sha256()
    for child in sorted(path.rglob("*")):
        if child.is_symlink():
            raise ValueError(f"Refusing symlink in execution cache: {child}")
        if child.is_file():
            h.update(json.dumps([child.relative_to(path).as_posix(), file_hash(child)]).encode())
    return h.hexdigest()


def fingerprint(root, entry):
    # Existing run registries are shared mutable state; later additions conservatively
    # invalidate earlier notebook cache entries, rather than guessing which models matter.
    code = {p.relative_to(root).as_posix(): file_hash(p)
            for p in sorted((root/"src").rglob("*.py"))}
    return dict(notebook=path_hash(root, entry.path), code=code,
                python=sys.version, platform=sys.platform,
                environment=sorted([d.metadata["Name"], d.version] for d in distributions()
                                   if d.metadata["Name"]),
                config={p: path_hash(root, p) for p in ("runner.py", "pyproject.toml", "uv.lock")},
                inputs={p: path_hash(root, p) for p in entry.prerequisites+entry.optional_inputs},
                outputs={p: path_hash(root, p) for p in entry.outputs},
                rendered=path_hash(root, rendered_path(entry)))


def rendered_path(entry):
    return RENDERED/entry.group/(entry.name+".ipynb")


def receipt_path(entry):
    return STATE/f"{entry.number:02}.json"


def write_receipt(root, entry, doc):
    path = root/receipt_path(entry)
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf-8", delete=False) as f:
        tmp = Path(f.name)
        json.dump(doc, f, indent=2)
    try:
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def valid_cache(root, entry):
    path = root/receipt_path(entry)
    if not path.is_file() or not (root/rendered_path(entry)).is_file():
        return False
    try:
        cached = json.loads(path.read_text(encoding="utf-8"))
        return (cached["status"] == "completed"
                and all((root/p).exists() for p in entry.prerequisites+entry.outputs)
                and cached["fingerprint"] == fingerprint(root, entry))
    except (OSError, ValueError, KeyError, TypeError):
        return False


def execute(entry, root=ROOT):
    """Execute the approved source in a fresh process (same IPython semantics as legacy runner)."""
    import nbformat
    from IPython.core.interactiveshell import InteractiveShell
    from IPython.utils.capture import capture_output

    source = root/entry.path
    out = root/rendered_path(entry)
    out.parent.mkdir(parents=True, exist_ok=True)
    nb = nbformat.read(source, as_version=4)
    shell = InteractiveShell.instance()
    for position, cell in enumerate(nb.cells, 1):
        if cell.cell_type != "code":
            continue
        print(f"  Cell {position}/{len(nb.cells)}", flush=True)
        with capture_output() as output:
            result = shell.run_cell(cell.source, store_history=True)
        result.raise_error()
        cell.execution_count = result.execution_count
        cell.outputs = []
        for stream in ("stdout", "stderr"):
            value = getattr(output, stream)
            if value:
                cell.outputs.append(nbformat.v4.new_output("stream", name=stream, text=value))
                print(value, end="", flush=True)
        for display in output.outputs:
            cell.outputs.append(nbformat.v4.new_output("display_data", data=display.data,
                                                       metadata=display.metadata))
    nbformat.validate(nb)
    with NamedTemporaryFile(dir=out.parent, suffix=".ipynb", delete=False) as f:
        temp = Path(f.name)
    try:
        nbformat.write(nb, temp)
        temp.replace(out)
    finally:
        temp.unlink(missing_ok=True)
    print("Completed", out, flush=True)


def plan(entries):
    for n in entries:
        flags = (" [training/simulation]" if n.training else "") + (" [protected holdout]" if n.holdout else "")
        print(f"{n.number:02} {n.group}: {n.name}{flags}")
        print("   Prior notebooks:", ", ".join(f"{d:02}" for d in n.dependencies) or "none")
        print("   Required:", ", ".join(n.prerequisites) or "none")
        if n.optional_inputs:
            print("   Optional inputs:", ", ".join(n.optional_inputs))
        print("   Outputs:", ", ".join(n.outputs + (str(rendered_path(n)),)))
    print("Dependencies are never executed implicitly; existing reports/artifacts are required.")


def run(entries, *, root=ROOT, allow_training=False, confirm_holdout=None,
        cached=False, resume=False, refresh_current=False):
    authorize(entries, allow_training=allow_training, confirm_holdout=confirm_holdout)
    if refresh_current and 37 not in {e.number for e in entries}:
        raise ValueError("--refresh-current requires Notebook 37")
    require_libraries(entries)
    summary = []
    # Single writer: no overlapping notebook batches.
    lock = root/STATE/"execution.lock"
    lock.parent.mkdir(parents=True, exist_ok=True)
    try:
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        raise RuntimeError(f"Execution lock exists: {lock}. Check for a running process before removing it.")
    try:
        with os.fdopen(fd, "w") as f:
            f.write(str(os.getpid()))
        for n in entries:
            started = perf_counter()
            print(f"Running {n.number:02} {n.name}", flush=True)
            try:
                if n.number == 37 and refresh_current:
                    from nba_prediction_lab.monitoring.current_season import capture
                    capture(root)
                paths_for(root, n.prerequisites)
                if (cached or resume) and not (n.number == 37 and refresh_current) and valid_cache(root, n):
                    summary.append((n.number, "cached", perf_counter()-started))
                    continue
                # A failed or interrupted execution must never leave a valid completion receipt.
                write_receipt(root, n, {"status": "running"})
                cmd = [sys.executable, str(root/"runner.py"), "_execute", str(n.number)]
                if allow_training:
                    cmd.append("--allow-training")
                if confirm_holdout:
                    cmd.extend(["--confirm-holdout", confirm_holdout])
                env = os.environ.copy()
                env.pop("NBA_REPLAY_CONFIRM", None)
                subprocess.run(cmd, cwd=root, env=env, check=True)
                paths_for(root, n.outputs)
                write_receipt(root, n, {"status": "completed", "fingerprint": fingerprint(root, n)})
                summary.append((n.number, "completed", perf_counter()-started))
            except BaseException:
                summary.append((n.number, "failed/interrupted", perf_counter()-started))
                raise
    finally:
        lock.unlink(missing_ok=True)
        print("Execution summary")
        for number, status, elapsed in summary:
            print(f"  {number:02}  {status:19} {elapsed:.1f}s")
        done = {n for n, _, _ in summary}
        for n in entries:
            if n.number not in done:
                print(f"  {n.number:02}  not started")
    return summary

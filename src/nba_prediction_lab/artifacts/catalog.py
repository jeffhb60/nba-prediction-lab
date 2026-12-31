"""Logical layout for immutable historical artifacts and disposable execution state."""
from dataclasses import dataclass
import json
from pathlib import Path, PurePosixPath
import re

from nba_prediction_lab.execution.registry import REGISTRY
from nba_prediction_lab.execution.engine import rendered_path, receipt_path


@dataclass(frozen=True)
class Item:
    path: str
    logical: str
    group: str
    protection: str = "historical"
    level: str | None = None


def safe(root, relative):
    """Fail closed on traversal, symlinks, junctions and paths outside the checkout."""
    rel = PurePosixPath(relative)
    if (not rel.parts or rel.is_absolute() or ".." in rel.parts or
            any(":" in p or "\\" in p for p in rel.parts)):
        raise ValueError(f"Unsafe relative path: {relative}")
    root = Path(root).resolve()
    path = root.joinpath(*rel.parts)
    for parent in (path, *path.parents):
        if parent == root:
            break
        if parent.is_symlink() or parent.is_junction():
            raise ValueError(f"Refusing linked path: {parent}")
    if not path.resolve().is_relative_to(root):
        raise ValueError(f"Path leaves checkout: {relative}")
    return path


def files(root, relative):
    # safe() returns paths under the resolved root. Compare against that
    # same spelling, including Windows short (8.3) directory aliases.
    root = Path(root).resolve()
    path = safe(root, relative)
    if path.is_file():
        yield path
    elif path.is_dir():
        for child in sorted(path.rglob("*")):
            child = safe(root, child.relative_to(root).as_posix())
            if child.is_file():
                yield child


def model_group(row):
    name = row.get("name", "")
    stage = row.get("stage")
    if name.startswith(("score-", "scores-", "select-", "ensemble-")) or stage == "ensemble":
        return "ensemble"
    if name.startswith(("tuned-", "tune-")) or stage == "tuned":
        return "tuning"
    if name.startswith(("home-", "elo-", "logistic-", "ridge-")):
        return "baseline"
    return "experiments"


def inventory(root):
    """Only enumerate explicit legacy paths, never credentials or unknown directories."""
    root = Path(root).resolve()
    result = []
    fixed = (
        ("data/hub-v1", "data/raw/hub-v1", "data", "frozen"),
        ("data/integrity-v1", "data/raw/integrity-v1", "data", "frozen"),
        ("data/development-v1", "data/derived/development-v1", "data", "frozen"),
        ("data/integrity-report.json", "data/frozen/integrity-report.json", "data", "frozen"),
        ("data/phase4a-v1", "data/derived/phase4a-v1", "phase4a", "frozen"),
        ("artifacts/phase4a-v1", "artifacts/phase4a-v1", "phase4a", "historical"),
        ("data/holdout-v1", "data/frozen/holdout-v1", "holdout", "protected"),
        ("data/live-v1", "data/frozen/live-v1", "monitoring", "protected"),
        ("data/current-season-v1", "data/frozen/current-season-v1", "monitoring", "protected"),
        ("artifacts/registry.json", "artifacts/registry.json", "registry", "historical"),
        ("artifacts/production", "artifacts/production", "production", "protected"),
        ("results/holdout", "results/holdout", "holdout", "protected"),
        ("results/current-season", "results/monitoring/current-season", "monitoring", "protected"),
        ("results/local/model_results.json", "results/development/model_results.json", "registry", "historical"),
        ("results/local/tuning", "results/development/tuning", "tuning", "historical"),
        ("results/local/boost_diagnostics", "results/development/boost_diagnostics", "experiments", "historical"),
        ("results/local/executed", "workspace/legacy-executed", "legacy", "protected"),
        ("results/reproducibility", "results/reproducibility", "reproducibility", "historical"),
    )
    for path, logical, group, protection in fixed:
        if safe(root, path).exists():
            result.append(Item(path, logical, group, protection))
    directory = safe(root, "artifacts/runs")
    if directory.exists():
        for path in sorted(directory.iterdir()):
            relative = path.relative_to(root).as_posix()
            safe(root, relative)
            if not re.fullmatch("[0-9a-f]{32}", path.name) or not path.is_dir():
                continue  # Unknown files are never eligible.
            metadata = safe(root, relative+"/run.json")
            group = model_group(json.loads(metadata.read_text(encoding="utf-8")))
            result.append(Item(relative, f"artifacts/{group}/{path.name}", group))
    # Reports are classified by the registry, not arbitrary files in results/local.
    for n in REGISTRY.values():
        for path in n.outputs:
            if not re.fullmatch(r"results/local/\d\d_[^/]+\.(json|parquet)", path):
                continue
            if not safe(root, path).exists():
                continue
            group = "production" if n.number in (35, 36) else "monitoring" if n.number >= 37 else (
                "tuning" if n.group == "tuning" else "ensemble" if n.group == "selection" else "experiments")
            logical = f"results/{'development' if n.number < 32 else group}/{Path(path).name}"
            result.append(Item(path, logical, group, "protected" if n.number >= 32 else "historical"))
        for location, level in ((receipt_path(n), "temporary"), (rendered_path(n), "generated")):
            path = location.as_posix()
            if safe(root, path).is_file():
                result.append(Item(path, path, n.group,
                                   "protected" if n.holdout or 32 <= n.number <= 39 else "disposable", level))
    unique = {item.path: item for item in result}
    return tuple(sorted(unique.values(), key=lambda i: i.path))


def belongs(item, group):
    if group is None:
        return True
    equivalent = {"baselines": "baseline", "advanced_models": "experiments",
                  "selection": "ensemble"}
    return item.group == group or equivalent.get(item.group, item.group) == equivalent.get(group, group)


def restore_allowed(path):
    """Known exact locations or immutable run/report trees; never arbitrary source files."""
    parts = PurePosixPath(path).parts
    if path in ("artifacts/registry.json", "results/local/model_results.json"):
        return True
    if len(parts) == 4 and parts[:2] == ("artifacts", "runs") and re.fullmatch("[0-9a-f]{32}", parts[2]):
        return parts[3] in ("run.json", "model.joblib", "validation.parquet")
    if path in {receipt_path(n).as_posix() for n in REGISTRY.values() if not n.holdout and (n.number < 32 or n.group == "phase4a")} | {
            rendered_path(n).as_posix() for n in REGISTRY.values() if not n.holdout and (n.number < 32 or n.group == "phase4a")}:
        return True
    if path in {p for n in REGISTRY.values() if not n.holdout and (n.number < 32 or n.group == "phase4a") for p in n.outputs if re.fullmatch(
            r"results/local/\d\d_[^/]+\.(json|parquet)", p)}:
        return True
    if len(parts) == 5 and parts[:3] == ("artifacts", "phase4a-v1", "components"):
        return bool(re.fullmatch(r"[a-z0-9-]+--(?:full|without-team|without-player|without-matchup|full-recent)", parts[3])) and parts[4] in ("run.json", "model.joblib", "validation.parquet")
    if path in ("artifacts/phase4a-v1/experiments.json", "artifacts/phase4a-v1/review/review.json",
                "artifacts/phase4a-v1/review/calibrators.joblib", "artifacts/phase4a-v1/review/predictions.parquet"):
        return True
    return (all(not part.startswith(".") and not any(x in part.lower() for x in ("secret", "credential", "token")) for part in parts)
            and PurePosixPath(path).suffix in (".json", ".parquet", ".png", ".csv", ".db", ".sqlite", ".sqlite3")
            and any(path.startswith(prefix+"/") for prefix in ("results/local/tuning",
                "results/local/boost_diagnostics", "results/reproducibility")))

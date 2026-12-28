"""Offline repository documentation acceptance; only reads tracked source paths."""
import ast
from collections import Counter
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from nba_prediction_lab.execution.registry import REGISTRY, validate_registry


def check():
    validate_registry(ROOT)
    errors = []
    expected = set()
    for path in (ROOT / "tests").rglob("test_*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for cls in (node for node in tree.body if isinstance(node, ast.ClassDef)):
            for method in cls.body:
                if isinstance(method, ast.FunctionDef) and method.name.startswith("test_"):
                    expected.add((path.relative_to(ROOT).as_posix(), f"{cls.name}::{method.name}", method.lineno))
    catalog = (ROOT / "docs/development/TEST.md").read_text(encoding="utf-8")
    found = Counter((path, name, int(line)) for name, path, line in re.findall(
        r"\[`([^\x60]+::test_\w+)`\]\(\.\./\.\./(tests/[^)#]+)#L(\d+)\)", catalog))
    if expected != set(found) or any(n != 1 for n in found.values()):
        errors.append(f"Test catalog mismatch: missing={expected-set(found)}, extra={set(found)-expected}")
    notebook_catalog = (ROOT / "docs/research/notebooks.md").read_text(encoding="utf-8")
    notebook_paths = Counter(re.findall(r"\]\(\.\./\.\./(notebooks/[^)]+\.ipynb)\)", notebook_catalog))
    if set(notebook_paths) != {n.path for n in REGISTRY.values()} or any(n != 1 for n in notebook_paths.values()):
        errors.append("Notebook catalog mismatch")
    for n in REGISTRY.values():
        section = re.search(rf"^### {n.number:02} — .*?(?=^### |^## |\Z)", notebook_catalog, re.M | re.S)
        if not section:
            errors.append(f"Missing notebook section {n.number:02}")
            continue
        for label, values in (("Evidence notebooks", tuple(f"{i:02}" for i in n.dependencies)),
                              ("Prerequisites", n.prerequisites), ("Optional inputs", n.optional_inputs),
                              ("Required outputs", n.outputs), ("Libraries", n.libraries),
                              ("Permissions", tuple(name for name, flag in (("Train", n.training), ("Holdout", n.holdout)) if flag))):
            expected_text = ", ".join(f"`{v}`" for v in values) if label not in ("Evidence notebooks", "Permissions") else ", ".join(values)
            if not expected_text:
                expected_text = "None" if label in ("Evidence notebooks", "Permissions") else "—"
            if f"- {label}: {expected_text}\n" not in section.group():
                errors.append(f"Notebook {n.number:02}: stale {label}")
    for path in [ROOT/"README.md", ROOT/"CHANGELOG.md", *sorted((ROOT/"docs").rglob("*.md"))]:
        for link in re.findall(r"\]\(([^)\s]+)\)", path.read_text(encoding="utf-8")):
            if link.startswith(("https:", "http:", "mailto:", "#")):
                continue
            local = (path.parent / link.split("#")[0]).resolve()
            if not local.is_relative_to(ROOT) or not local.exists():
                errors.append(f"{path.relative_to(ROOT)}: broken local link {link}")
    if errors:
        print("\n".join(errors))
        return 1
    print(f"Documentation verified: {len(REGISTRY)} notebooks, {len(expected)} test methods, all Markdown local links present.")
    return 0


if __name__ == "__main__":
    raise SystemExit(check())

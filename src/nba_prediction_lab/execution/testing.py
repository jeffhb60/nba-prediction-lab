"""Domain-aware pytest runner with an explicit unittest compatibility backend."""
from importlib.util import find_spec
import os
from pathlib import Path
import subprocess
import sys

from nba_prediction_lab.shared.paths import ROOT

GROUPS = ("data", "features", "models", "research", "evaluation", "production",
          "monitoring", "operational", "execution", "artifacts", "reproducibility", "live")
QUICK = ("test_config.py", "test_hub.py", "test_dataset.py", "test_features.py",
         "test_execution_architecture.py", "test_artifacts.py", "test_reproducibility.py")
OPTIONAL_HEAVY = ("test_boost_suite.py", "test_delivery_a.py")


def selected(root, *, profile="standard", group=None, test=None, all_tests=False, live=False):
    if sum((group is not None, test is not None, all_tests)) > 1:
        raise ValueError("Select at most one of --group, --test or --all")
    if all_tests and live:
        raise ValueError("--all is offline; run live tests separately with --live")
    options = sorted((root/"tests").rglob("test_*.py"))
    options = [p for p in options if (p.parent.name == "live") == live]
    if group:
        options = [p for p in options if p.parent.name == group]
    elif test:
        file = test.split("::")[0]
        options = [p for p in options if file in (p.name, p.stem, p.relative_to(root).as_posix())]
    elif profile == "quick" and not all_tests and not live:
        options = [p for p in options if p.name in QUICK]
    elif profile == "standard" and not all_tests and not live:
        options = [p for p in options if p.name not in OPTIONAL_HEAVY]
    if not options:
        raise ValueError("No matching tests; live Hub tests require --live")
    if test and len(options) != 1:
        raise ValueError("Ambiguous test selector")
    return options


def run_tests(root=ROOT, *, profile="standard", group=None, test=None, all_tests=False,
              live=False, backend="pytest", dry_run=False):
    paths = selected(root, profile=profile, group=group, test=test, all_tests=all_tests, live=live)
    specific = test.split("::")[1:] if test else []
    if backend == "pytest":
        args = ["-m", "pytest", "-ra", "-q", "--capture=sys",
                *[p.relative_to(root).as_posix()+("::"+"::".join(specific) if specific else "") for p in paths]]
    else:
        args = ["-m", "unittest", "-v",
                *[".".join(p.relative_to(root).with_suffix("").parts + tuple(specific)) for p in paths]]
    print(f"Test profile: {'full' if all_tests else profile}; {len(paths)} file(s); backend={backend}; live={live}")
    if dry_run:
        print(sys.executable, *args)
        return 0
    if backend == "pytest" and find_spec("pytest") is None:
        raise RuntimeError("Install requirements-testing.txt or use --backend unittest")
    env = os.environ.copy()
    env.pop("NBA_LAB_TEST_LIVE", None)
    if live:
        env["NBA_LAB_TEST_LIVE"] = "1"
    env["PYTHONPATH"] = os.pathsep.join([str(root/"src"), str(root)])
    # Avoid undisclosed globally installed third-party pytest plugins.
    env["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
    return subprocess.run([sys.executable, *args], cwd=root, env=env).returncode

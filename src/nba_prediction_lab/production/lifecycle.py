"""Review local candidates and explicitly stage retraining without activation."""
import argparse
from contextlib import closing, contextmanager
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3

from nba_prediction_lab.shared.paths import ROOT

STORE = Path("artifacts/production")
REPORT = Path("results/local/35_production_refit.json")
READY = Path("results/local/36_production_readiness.json")
LEDGER = Path("data/operational-v1/ledger.sqlite3")
VERSION = re.compile(r"season-\d{4}-\d{2}-[0-9a-f]{16}")
HEX = re.compile(r"[0-9a-f]{64}")


class ReviewBlocked(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise ReviewBlocked(message)


def file_path(root, rel):
    path = root / rel
    require(path.resolve().is_relative_to(root.resolve()), "Artifact path escapes checkout")
    require(path.is_file(), "Required local artifact missing")
    return path


def read(root, rel):
    obj = json.loads(file_path(root, rel).read_text(encoding="utf-8"))
    require(isinstance(obj, dict), "Expected JSON object")
    return obj


def checksum(path):
    with path.open("rb") as handle:
        return sha256_file(handle)


def sha256_file(handle):
    result = sha256()
    for chunk in iter(lambda: handle.read(1024 * 1024), b""):
        result.update(chunk)
    return result.hexdigest()


def checked(root, rel, expected):
    require(isinstance(expected, str) and HEX.fullmatch(expected), "Invalid artifact checksum")
    path = file_path(root, rel)
    require(checksum(path) == expected, "Candidate artifact checksum mismatch")
    return path


def load_inventory(root):
    """Check trusted local bytes, not executable model contents or runtime compatibility."""
    index = read(root, STORE / "registry.json")
    require(index.get("schema") == 1 and isinstance(index.get("candidates"), dict),
            "Unsupported production registry")
    manifests, candidates = {}, []
    entries = index["candidates"]
    for version, entry in sorted(entries.items()):
        require(VERSION.fullmatch(version) and isinstance(entry, dict), "Invalid candidate identity")
        require(entry["status"] in ("staged", "verified_offline"), "Unknown candidate status")
        folder = STORE / version
        manifest = json.loads(checked(root, folder / "manifest.json", entry["manifest_sha256"]).read_text(encoding="utf-8"))
        require(manifest["version"] == version and manifest["scope"] == "offline_candidate"
                and manifest["decision"]["deployment_approved"] is False
                and manifest["decision"]["automatic_promotion"] is False, "Candidate scope mismatch")
        checked(root, folder / "model.joblib", manifest["model_sha256"])
        checked(root, folder / "monitoring.json", entry["monitoring_sha256"])
        features = manifest["features"]
        require(isinstance(features, list) and features and all(isinstance(f, str) for f in features)
                and len(set(features)) == len(features), "Invalid candidate feature schema")
        manifests[version] = manifest
        candidates.append(dict(version=version, registry_status=entry["status"],
                               integrity="CHECKSUMS_MATCH", manifest_sha256=entry["manifest_sha256"],
                               model_sha256=manifest["model_sha256"], feature_count=len(features),
                               training_cutoff=manifest["sources"]["cutoff"],
                               decision=manifest["decision"]))
    selected = None
    if (root / REPORT).exists() or (root / READY).exists():
        report, ready = read(root, REPORT), read(root, READY)
        selected = report["version"]
        require(selected in manifests, "Configured candidate is not registered")
        entry, manifest = entries[selected], manifests[selected]
        require(report == manifest and ready["version"] == selected
                and ready["status"] == entry["status"] == "verified_offline"
                and ready["decision"] == manifest["decision"]
                and ready["cutoff"] == manifest["sources"]["cutoff"]
                and all(ready[k] == entry[k] for k in ("manifest_sha256", "monitoring_sha256"))
                and isinstance(ready["synthetic_probes"], list) and len(ready["synthetic_probes"]) == 5,
                "Configured candidate readiness receipt mismatch")
    return dict(status="INVENTORY_REVIEWED", configured_local_candidate=selected,
                deployment_approved=False, model_loaded=False, candidates=candidates,
                note="Metadata and byte checksums only; use models verify --production-only for runtime probes."), manifests


def inventory(root=ROOT):
    from .retraining import inventory as staged_inventory
    result = load_inventory(root)[0]
    result["retraining_candidates"] = staged_inventory(root)
    from .activation import selected
    result["active_local_candidate"] = selected(root) or result["configured_local_candidate"]
    return result


@contextmanager
def read_connection(path):
    """No schema initialization, migrations or write transaction."""
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=30)) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        require(db.execute("PRAGMA user_version").fetchone()[0] == 1, "Unsupported operational ledger")
        yield db


def evidence(root, manifest, entry):
    from nba_prediction_lab.operational.ledger import Ledger, digest

    # Reuse the existing checksum and index validation without Ledger.__init__.
    class ReadOnlyLedger(Ledger):
        def __init__(self, path):
            self.path = path

        def connection(self):
            return read_connection(self.path)

    predictions, outcomes = ReadOnlyLedger(file_path(root, LEDGER)).entries()
    expected = dict(version=manifest["version"], model_sha256=manifest["model_sha256"],
                    manifest_sha256=entry["manifest_sha256"], schema_sha256=digest(manifest["features"]),
                    feature_columns=manifest["features"], recipe=manifest["recipes"])
    selected = []
    for p in predictions:
        if p["model"]["version"] != manifest["version"]:
            continue
        require(p["model"] == expected, "Prospective candidate provenance mismatch")
        selected.append(p)
    ids = {p["fixture"]["game_id"] for p in selected}
    return selected, [o for o in outcomes if o["game_id"] in ids]


def review(root=ROOT):
    from nba_prediction_lab.operational import reporting

    result, manifests = load_inventory(root)
    selected = result["configured_local_candidate"]
    require(selected is not None, "No verified local candidate is configured")
    entry = next(c for c in result["candidates"] if c["version"] == selected)
    predictions, outcomes = evidence(root, manifests[selected], entry)

    class Evidence:
        def entries(self):
            return predictions, outcomes

    report = reporting.report(Evidence())
    actual = report["models"].get(selected, {})
    proxy = report["schedule_only_models"].get(selected, {})
    count = report["counts"]["scored_actual_verified"]
    return dict(status="REVIEW_ONLY", version=selected, deployment_approved=False,
                automatic_promotion=False, retraining_authorized=False,
                recommendation="COLLECT_MORE_VERIFIED_EVIDENCE" if count < 200 else "MANUAL_REVIEW_REQUIRED",
                minimum_actual_verified_games=200,
                decision=entry["decision"], counts=report["counts"],
                actual_verified=actual, schedule_only=proxy,
                evaluated_at_utc=report["evaluated_at_utc"],
                note="Prospective ledger only; no retrospective rows or predecessor holdout pooled. "
                     "Ledger receipts checked; run operations.py verify separately for archived source bytes. "
                     "Sample size is descriptive, not an approval threshold.")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("inventory")
    commands.add_parser("review")
    train = commands.add_parser("train")
    mode = train.add_mutually_exclusive_group(required=True)
    mode.add_argument("--plan", action="store_true")
    mode.add_argument("--execute", action="store_true")
    train.add_argument("--confirm-plan")
    train.add_argument("--timeout-minutes", type=int, default=60)
    commands.add_parser("history")
    comparison = commands.add_parser("compare")
    comparison.add_argument("version")
    comparison.add_argument("--policy", type=Path)
    shadow = commands.add_parser("shadow")
    shadow.add_argument("version")
    shadow.add_argument("--execute", action="store_true", required=True)
    for name in ("promote", "rollback"):
        command = commands.add_parser(name)
        if name == "promote":
            command.add_argument("version")
            command.add_argument("--policy", type=Path)
        mode = command.add_mutually_exclusive_group(required=True)
        mode.add_argument("--plan", action="store_true")
        mode.add_argument("--execute", action="store_true")
        command.add_argument("--confirm-plan")
    args = parser.parse_args(argv)
    if args.command in ("train", "promote", "rollback") and (bool(args.confirm_plan) != args.execute):
        parser.error("--execute requires --confirm-plan; --plan does not accept it")
    try:
        if args.command == "train":
            from . import retraining
            result = (retraining.plan(timeout=args.timeout_minutes) if args.plan else
                      retraining.execute(args.confirm_plan, timeout=args.timeout_minutes))
        elif args.command in ("compare", "promote", "rollback", "shadow", "history"):
            from . import activation
            path = getattr(args, "policy", None)
            limits = json.loads(path.read_text(encoding="utf-8")) if path else None
            if args.command == "compare":
                result = activation.compare(args.version, thresholds=limits)
            elif args.command == "history":
                result = dict(status="ACTIVATION_HISTORY", events=activation.history())
            elif args.command == "shadow":
                result = activation.shadow(args.version)
            else:
                version = getattr(args, "version", None)
                result = (activation.proposal(args.command, version, thresholds=limits) if args.plan else
                          activation.apply(args.command, args.confirm_plan, version, thresholds=limits))
        else:
            result = inventory() if args.command == "inventory" else review()
        print(json.dumps(result, indent=2, allow_nan=False))
    except (OSError, ValueError, KeyError, TypeError, AttributeError, ImportError, sqlite3.Error) as exc:
        # Do not print raw file contents, paths or model internals in failure diagnostics.
        print(json.dumps(dict(status="BLOCKED", reason=str(exc) if isinstance(exc, ReviewBlocked) else type(exc).__name__,
                              deployment_approved=False)))
        return 1
    return 0

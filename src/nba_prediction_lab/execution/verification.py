"""Read-only validation of trusted local artifacts; never train or open holdout data."""
import re

from nba_prediction_lab.shared.paths import ROOT


def verify_models(root=ROOT, *, production_only=False):
    from nba_prediction_lab.research import experiments as lab
    from nba_prediction_lab.production import production_refit as production

    count = 0
    if not production_only:
        registry = lab.read(root/lab.REGISTRY)["models"]
        for key, info in registry.items():
            if not re.fullmatch(r"[0-9a-f]{32}", key):
                raise ValueError("Invalid research run ID")
            folder = root/"artifacts/runs"/key
            row = lab.read(folder/"run.json")
            model = folder/"model.joblib"
            if (info["versions"] != lab.versions() or row["versions"] != info["versions"]
                    or row["run_id"] != key or row["features"] != info["features"]
                    or row["target"] != info["target"]
                    or lab.digest(model) != info["model_sha256"]
                    or row["model_sha256"] != info["model_sha256"]
                    or lab.digest(folder/"validation.parquet") != row["predictions_sha256"]):
                raise ValueError("Research artifact or environment mismatch: "+key)
            lab.joblib.load(model)
            count += 1
    saved = production.verify_readiness(root)
    print(f"Verified {count} research model(s); production {saved['version']} matched five original synthetic probes.")
    print("Read-only; no holdout data accessed, no model trained, no registry or evidence rewritten.")
    return count, saved["version"]

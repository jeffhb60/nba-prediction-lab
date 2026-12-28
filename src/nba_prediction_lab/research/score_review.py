"""Matched development review. Never replace a frozen selection."""
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator

import score_lab as s
import score_sim as sim


def champions(root, data):
    _, y, _, ctx, doc = data
    out = pd.DataFrame(index=y.index[y.season.isin(s.e.SEASONS[1:])])
    for t in ("margin", "total", s.WIN):
        key = doc["decisions"][t]["champion_id"]
        row, frame = s.artifact(root, key)
        pinned = doc["artifacts"][key]
        path = root/"artifacts/runs"/key/"run.json"
        if (row["target"] != t or row["dataset"] != ctx["dataset"]
                or pinned["metadata"] != s.lab.digest(path) or pinned["model"] != row["model_sha256"]
                or pinned["validation"] != row["predictions_sha256"]):
            raise ValueError("Changed frozen champion")
        periods = s.e.SEASONS[2:] if t == s.WIN else s.e.SEASONS[1:]
        out[t] = s.e.aligned(frame, y.loc[y.season.isin(periods)], t)
    out["home_score"] = (out.total+out.margin)/2
    out["away_score"] = (out.total-out.margin)/2
    return out


class Blend(BaseEstimator):
    def predict(self, X):
        # Marginal blend. Its win probability is a separate prediction.
        p = pd.DataFrame({k: (X["sim_"+k]+X["frozen_"+k])/2
                          for k in ("margin", "total", s.WIN)})
        p["home_score"] = (p.total+p.margin)/2
        p["away_score"] = (p.total-p.margin)/2
        return p


def compare(y, baseline, p, name):
    truth = y.join(s.scores(y))
    rows = []
    for t in s.POINTS+[s.WIN]:
        ix = baseline.index[baseline[t].notna()]
        yy, base, pred = truth.loc[ix, t], baseline.loc[ix, t], p.loc[ix, t]
        if not np.isfinite(pred).all():
            raise ValueError("Missing matched predictions")
        metric = s.WIN if t == s.WIN else "margin"
        metrics = s.lab.metrics(metric, yy, pred)
        if t == s.WIN:
            metrics["ece"] = s.sel.reliability(yy, pred)["ece"]
        diff = s.e.loss(t, yy, base)-s.e.loss(t, yy, pred)
        ci = s.sel.bound(y.loc[ix], diff)
        seasons = diff.groupby(y.loc[ix, "season"]).mean().to_dict()
        eligible = ci[0] > 0 and sum(g > 0 for g in seasons.values()) > len(seasons)/2
        rows.append(dict(model=name, target=t, games=len(ix), gain=float(diff.mean()),
                         ci=ci, seasons=seasons, candidate=bool(eligible), **metrics))
    return rows


def review(root, data):
    direct, predictions = sim.read_runs(root, data, 29)
    samples, sims = sim.read_runs(root, data, 30)
    if s.lab.read(root/s.OUT/s.FILES[30])["parents"] != direct:
        raise ValueError("Refresh Notebook 30 after direct models")
    base = champions(root, data)
    fields = ["margin", "total", s.WIN]
    X = base[fields].add_prefix("frozen_").join(sims["empirical"][fields].add_prefix("sim_"))
    # 2022–23 has no frozen win forecasts. Leave that probability unavailable.
    parents = {t: d["champion_id"] for t, d in data[4]["decisions"].items()}
    parents.update(empirical=samples["empirical"], review_code=s.lab.digest(Path(__file__)))
    key, blend = s.register(root, "combined", data, X, lambda: (Blend(), Blend().predict(X)), parents)
    rows = []
    for label, pred in {"frozen": base, **predictions, **sims, "combined": blend}.items():
        rows.extend(compare(data[1], base, pred, label))
    s.save(root, 31, data, runs={**direct, **samples, "combined": key}, results=rows,
           status="exploratory_only", champions=data[4]["decisions"],
           flags=[(r["target"], r["model"]) for r in rows if r["candidate"]])
    return rows


def table(rows, t):
    result = pd.DataFrame([r for r in rows if r["target"] == t]).drop(columns="target")
    return result.sort_values("log_loss" if t == s.WIN else "mae")

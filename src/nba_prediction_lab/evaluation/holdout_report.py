"""Evaluate a completed replay. Champion thresholds are fixed before snapshot access."""
import numpy as np
import pandas as pd

import holdout_replay as h
from holdout_replay import TARGETS, ROLES, OUT, lab, sel


def gates(target, scores):
    return {k: bool(scores.get(k) is not None and lo <= scores[k] <= hi)
            for k, (lo, hi) in h.LIMITS[target].items()}


def measure(frame, role, t):
    key = role+"_"+t
    y, p = frame[t], frame[key]
    scores = lab.metrics(t, y, p)
    if t == "home_win":
        scores.update(sel.reliability(y, p))
    else:
        for level in ("80", "95"):
            lo, hi = frame[key+"_lo"+level], frame[key+"_hi"+level]
            scores["coverage"+level] = float(y.between(lo, hi).mean())
            scores["width"+level] = float((hi-lo).mean())
    return scores


def aggregate(frame, role):
    prob = frame[role+"_home_win"]
    return dict(games=len(frame), log_loss=lab.metrics("home_win", frame.home_win, prob)["log_loss"],
                accuracy=float(((prob >= .5) == frame.home_win).mean()),
                margin_mae=float(abs(frame.margin-frame[role+"_margin"]).mean()),
                total_mae=float(abs(frame.total-frame[role+"_total"]).mean()),
                total_bias=float((frame[role+"_total"]-frame.total).mean()))


def slices(frame, role):
    monthly = {str(m): aggregate(g, role) for m,g in frame.groupby(frame.game_date.dt.to_period("M"))}
    teams = {}
    for team in sorted(set(frame.home_team_id) | set(frame.away_team_id)):
        g = frame.loc[(frame.home_team_id == team) | (frame.away_team_id == team)]
        home = g.home_team_id.eq(team)
        predicted = g[role+"_home_score"].where(home, g[role+"_away_score"])
        actual = g.home_score.where(home, g.away_score)
        sign = np.where(home, 1, -1)
        teams[str(team)] = dict(**aggregate(g, role), score_mae=float(abs(predicted-actual).mean()),
                                score_bias=float((predicted-actual).mean()),
                                margin_bias=float(((g[role+"_margin"]-g.margin)*sign).mean()))
    return dict(monthly=monthly, teams=teams, early=aggregate(frame[frame.history < 10], role),
                established=aggregate(frame[frame.history >= 10], role))


def shift(before, after):
    a, b = before.astype(float), after.astype(float)
    scale = a.std(ddof=0)
    valid = a.notna().any() and b.notna().any()
    delta = float(b.mean()-a.mean()) if valid else None
    return dict(reference_mean=float(a.mean()) if a.notna().any() else None,
                holdout_mean=float(b.mean()) if b.notna().any() else None,
                mean_shift=delta, standardized_shift=delta/float(scale) if valid and scale > 0 else None,
                missing_shift=float(b.isna().mean()-a.isna().mean()))


def evaluate(root, bundle):
    frame, receipt = h.saved(root, bundle["policy"])
    if len(frame) != 1230 or not frame.index.is_unique or set(frame.season) != {h.SEASON}:
        raise ValueError("Incomplete replay")
    overall, comparisons = {}, {}
    for name, row in bundle["rows"].items():
        role, t = name.split("_", 1)
        scores = measure(frame, role, t)
        controls = pd.read_parquet(bundle["folders"][name]/"validation.parquet")
        before = controls.loc[controls.season.eq("2024-25"), "prediction"]
        loss = sel.e.loss(t, frame[t], frame[name])
        overall[name] = dict(target=t, role=role, model=row["model"], run_id=row["run_id"],
                             development=row["scores"], holdout=scores,
                             primary_ci=sel.bound(frame, loss), prediction_drift=shift(before, frame[name]))
        if role == "champion":
            overall[name]["checks"] = gates(t, scores)
            challenger = sel.e.loss(t, frame[t], frame["challenger_"+t])
            gain = loss-challenger
            comparisons[t] = dict(challenger_gain=float(gain.mean()), paired_ci=sel.bound(frame, gain))
    failed = [name+"."+field for name, info in overall.items()
              for field, ok in info.get("checks", {}).items() if not ok]
    ref = bundle["y"].season.eq("2024-25")
    folder = root/h.sr.PRIVATE
    if h.sr.verify(folder, bundle["policy"]["dataset"]) != receipt["holdout"]:
        raise ValueError("Changed holdout input")
    x = pd.read_parquet(folder/"predictors.parquet").loc[frame.index]
    before = bundle["x"].loc[ref].join(bundle["extra"].loc[ref])
    after = x.join(frame[list(bundle["extra"])])
    drift = {k:shift(before[k], after[k]) for k in before}
    projected = {role:{side:lab.metrics("margin", frame[side], frame[role+"_"+side])
                       for side in ("home_score", "away_score")} for role in ROLES}
    early = frame.loc[frame.history < 10]
    specialist = {name:lab.metrics("total", early.total, early[name]) for name in
                  ("total__Tuned Linear", "total__Tuned Random Forest")}
    report = dict(status="INVESTIGATE" if failed else "PASS", failed=failed,
                  policy=bundle["policy"], predictions_sha256=receipt["predictions_sha256"],
                  games=len(frame), overall=overall, comparisons=comparisons,
                  slices={r:slices(frame, r) for r in ROLES}, projected_scores=projected,
                  early_total_components=specialist, feature_drift=drift)
    path = root/OUT/"33_evaluation.json"
    if path.exists():
        if lab.read(path) != report:
            raise ValueError("Existing evaluation differs. Preserve the original report.")
    else:
        lab.write(path, report)
    return report

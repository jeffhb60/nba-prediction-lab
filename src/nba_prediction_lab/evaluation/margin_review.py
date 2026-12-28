"""Read-only diagnostics for the published Phase 3.6 replay."""
from pathlib import Path

import numpy as np
import pandas as pd

from nba_prediction_lab.evaluation import holdout_replay as h
from nba_prediction_lab.evaluation.holdout_report import gates, measure
from nba_prediction_lab.research.experiments import digest, read, write

from nba_prediction_lab.shared.paths import ROOT
OUTPUT = h.OUT/"34_margin_review.json"
BANDS = [0, 5, 10, 15, 20, 30, np.inf]
LABELS = ["0–<5", "5–<10", "10–<15", "15–<20", "20–<30", "30+"]
LIMIT = h.LIMITS["margin"]["mae"][1]


def band(values):
    return pd.cut(values.abs(), BANDS, labels=LABELS, right=False)


def diagnostics(frame):
    f = frame.copy()
    if f.empty or not f.index.is_unique or not np.isfinite(f[["actual", "prediction"]]).all().all():
        raise ValueError("Invalid margin data")
    f["error"] = f.prediction-f.actual
    f["ae"] = f.error.abs()
    f["favorite_error"] = f.error*np.sign(f.prediction).replace(0, np.nan)
    f["predicted_band"] = band(f.prediction)
    f["actual_band"] = band(f.actual)
    f["stage"] = np.where(f.history < 10, "early", "established")
    return f


def grouped(f, key):
    rows = []
    for label, g in f.groupby(key, observed=True, sort=True):
        fe = g.favorite_error.dropna()
        rows.append(dict(group=str(label), games=len(g), share=len(g)/len(f),
                         mae=float(g.ae.mean()), bias=float(g.error.mean()),
                         favorite_bias=float(fe.mean()) if len(fe) else None,
                         p90=float(g.ae.quantile(.90)),
                         abs_error_share=float(g.ae.sum()/f.ae.sum()) if f.ae.sum() else 0.,
                         excess_points=float((g.ae-LIMIT).sum())))
    return rows


def decompose(dev, test, key):
    """Weight development group loss by holdout group frequencies."""
    ref = {z["group"]: z for z in grouped(dev, key)}
    obs = {z["group"]: z for z in grouped(test, key)}
    rows = []
    for label in dict.fromkeys([*ref, *obs]):
        d, t = ref.get(label), obs.get(label)
        a, b = (d["share"] if d else 0.), (t["share"] if t else 0.)
        old, new = (d["mae"] if d else None), (t["mae"] if t else None)
        rows.append(dict(group=label, dev_games=d["games"] if d else 0,
                         games=t["games"] if t else 0, dev_mae=old, mae=new,
                         mix=(b-a)*old if d else None,
                         within=b*(new-old) if d and t else (0. if d else None),
                         contribution=b*(new or 0.)-a*(old or 0.)))
    if not np.isclose(sum(i["contribution"] for i in rows), test.ae.mean()-dev.ae.mean()):
        raise ValueError("Unreconciled decomposition")
    return rows


def minutes(value):
    if pd.isna(value) or not str(value).strip():
        return np.nan
    try:
        parts = str(value).split(":")
        if len(parts) == 1:
            return float(value)
        if len(parts) == 2 and 0 <= float(parts[1]) < 60:
            return int(parts[0])+float(parts[1])/60
    except ValueError:
        pass
    return np.nan


def overtime(players, games):
    """Infer possible OT only when both team-minute totals agree."""
    flags = pd.Series("unknown", index=games.index)
    keys = ["canonical_game_id", "canonical_team_id"]
    if not set(keys+["MIN", "PLAYER_ID"]).issubset(players):
        return flags
    p = players.copy()
    p["minutes"] = p.MIN.map(minutes)
    p.loc[p.duplicated(keys+["PLAYER_ID"], keep=False), "minutes"] = np.nan
    p.loc[~p.minutes.between(0, 90), "minutes"] = np.nan
    groups = p.groupby(keys).minutes
    totals = groups.sum().where(groups.count().eq(groups.size()))
    for key, home, away in games[["home_team_id","away_team_id"]].itertuples(name=None):
        values = np.array([totals.get((key, team), np.nan) for team in (home, away)])
        if not np.isfinite(values).all():
            continue
        periods = np.rint((values-240)/25)
        if (0 <= periods[0] == periods[1] <= 8 and
                np.max(abs(values-(240+25*periods))) <= 6):
            flags.at[key] = "likely_OT" if periods[0] else "likely_regulation"
    return flags


def winner_review(frame):
    home = frame.champion_home_win
    alt = frame.challenger_home_win
    if not home.between(0, 1).all() or not alt.between(0, 1).all():
        raise ValueError("Invalid probabilities")
    pick, other = home.ge(.5), alt.ge(.5)
    confidence = np.maximum(home, 1-home)
    bins = pd.cut(confidence, [.5,.6,.7,.8,.9,1.01], right=False,
                  labels=["50–<60%", "60–<70%", "70–<80%", "80–<90%", "90–100%"])
    rows = []
    groups = [("all", home.notna()), ("agree", pick == other), ("disagree", pick != other)]
    for group in bins.cat.categories:
        groups.append((group, bins == group))
    for name, mask in groups:
        actual = frame.home_win[mask]
        n = len(actual)
        correct = int(pick[mask].eq(actual).sum())
        challenger = int(other[mask].eq(actual).sum())
        rows.append(dict(group=name, games=n, correct=correct, challenger_correct=challenger,
                         accuracy=correct/n if n else None, challenger_accuracy=challenger/n if n else None,
                         mean_confidence=float(confidence[mask].mean()) if n else None))
    return rows


def verified(root):
    policy = read(root/h.OUT/"protocol.json")
    selection = read(root/h.sel.e.OUT/"28_selection.json")
    picks = h.selected(selection)
    report = read(root/h.OUT/"33_evaluation.json")
    if (policy["selection"] != h.PIN or policy["limits"] != h.LIMITS or report["policy"] != policy
            or policy["dataset"] != selection["context"]["dataset"]
            or any(policy["runs"][k] != v["run_id"] for k,v in picks.items())):
        raise ValueError("Mismatched evaluation or frozen models")
    f, receipt = h.saved(root, policy)
    if (receipt["predictions_sha256"] != report["predictions_sha256"] or len(f) != 1230
            or set(f.season) != {h.SEASON} or not f.index.is_unique
            or not f.margin.eq(f.home_score-f.away_score).all()
            or not f.home_win.eq(f.margin.gt(0)).all()):
        raise ValueError("Holdout results failed verification")
    failed = []
    for t in h.TARGETS:
        actual = measure(f, "champion", t)
        for metric, passed in gates(t, actual).items():
            if not np.isclose(actual[metric], report["overall"]["champion_"+t]["holdout"][metric],
                              rtol=0, atol=1e-10):
                raise ValueError("Published metric mismatch")
            if not passed:
                failed.append("champion_"+t+"."+metric)
    if sorted(failed) != sorted(report["failed"]) or report["status"] != ("INVESTIGATE" if failed else "PASS"):
        raise ValueError("Acceptance decision mismatch")
    key = policy["runs"]["champion_margin"]
    path = root/"artifacts/runs"/key/"validation.parquet"
    if digest(path) != selection["artifacts"][key]["validation"]:
        raise ValueError("Changed development predictions")
    dev = pd.read_parquet(path)
    folder = root/"data/development-v1"
    yfile, xfile = folder/"labels.parquet", folder/"predictors.parquet"
    manifest = read(folder/"manifest.json")
    if (digest(folder/"manifest.json") != policy["dataset"] or digest(xfile) != manifest["predictors_sha256"]
            or digest(yfile) != manifest["labels_sha256"]):
        raise ValueError("Changed development export")
    y = pd.read_parquet(yfile)
    ref = y.loc[y.season.isin(picks["champion_margin"]["fold_scores"])]
    h.sel.e.aligned(dev, ref, "margin")
    counts = pd.read_parquet(xfile, columns=["home_history_games", "away_history_games"])
    dev["history"] = counts.loc[dev.index].min(axis=1, skipna=False)
    if dev.history.isna().any() or not dev.index.intersection(f.index).empty:
        raise ValueError("Invalid development alignment")
    players = root/h.sr.PRIVATE/"regular-player-games.parquet"
    if players.exists():
        if digest(players) != receipt["holdout"]["files"][players.name]:
            raise ValueError("Unverified overtime source")
        f["overtime"] = overtime(pd.read_parquet(players), f)
    else:
        f["overtime"] = "unknown"
    return f, dev, report


def analyze(f, dev):
    base = diagnostics(dev)
    obs = diagnostics(f.assign(actual=f.margin, prediction=f.champion_margin))
    obs["month"] = obs.game_date.dt.strftime("%Y-%m")
    obs["winner"] = np.where(obs.champion_home_win.ge(.5).eq(obs.home_win), "correct", "incorrect")
    obs["blowout"] = np.where(obs.actual.abs().ge(20), "20+ points", "under 20")
    obs["favorite"] = np.where(obs.prediction.ge(0), "home", "away")
    base["blowout"] = np.where(base.actual.abs().ge(20), "20+ points", "under 20")
    teams = []
    for team in sorted(set(obs.home_team_id) | set(obs.away_team_id)):
        home = obs.home_team_id.eq(team)
        g = obs[home | obs.away_team_id.eq(team)]
        teams.append(dict(team=team, games=len(g), mae=float(g.ae.mean()),
                          bias=float(g.error.where(home, -g.error).mean()),
                          excess_points=float((g.ae-LIMIT).sum())))
    fields = ["game_date", "home_team_id", "away_team_id", "history", "prediction",
              "actual", "error", "ae", "overtime", "winner"]
    top = obs.nlargest(20,"ae")[fields].copy()
    top["game_date"] = top.game_date.dt.strftime("%Y-%m-%d")
    top.insert(0,"game_id",top.index.astype(str))
    return dict(games=len(obs), development_mae=float(base.ae.mean()), mae=float(obs.ae.mean()),
                change=float(obs.ae.mean()-base.ae.mean()), limit=LIMIT,
                excess_points=float((obs.ae-LIMIT).sum()),
                top20_error_share=float(top.ae.sum()/obs.ae.sum()), largest=top.to_dict("records"),
                slices={k:grouped(obs,k) for k in ("predicted_band","actual_band","blowout","stage",
                                                   "month","overtime","winner","favorite")},
                breakdown={k:decompose(base,obs,k) for k in ("predicted_band","actual_band","blowout","stage")},
                teams=sorted(teams,key=lambda r:-r["mae"]), winners=winner_review(f))


def run(root=ROOT):
    frame, dev, report = verified(root)
    result = analyze(frame, dev)
    result.update(official_status=report["status"], failed=report["failed"],
                  predictions_sha256=report["predictions_sha256"], selection=h.PIN,
                  source_report_sha256=digest(root/h.OUT/"33_evaluation.json"),
                  production_approved=False, purpose="diagnostic_only")
    path = root/OUTPUT
    if path.exists():
        if read(path) != result:
            raise ValueError("Existing margin diagnostic differs. Preserve original evidence.")
    else:
        write(path, result)
    return result


if __name__ == "__main__":
    raise SystemExit("Use runner.py notebooks run 34 --confirm-holdout 2025-26")

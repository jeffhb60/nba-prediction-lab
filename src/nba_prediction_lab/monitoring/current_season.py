"""Frozen 2026–27 retrospective replay, isolated from training and prospective logs."""
from copy import deepcopy
from dataclasses import asdict
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits

import production_refit as prod
import holdout_report as hr
from production_refit import h, lab
from research_data import Hub
from research_features import build_season
from research_integrity import audit_season

from nba_prediction_lab.shared.lineage import source_digest, code_matches, same_context

ROOT, LIVE = prod.ROOT, prod.LIVE
RAW = Path("data/current-season-v1") / LIVE
OUT = Path("results/current-season") / LIVE
REPORTS = {i: lab.MASTER.parent/name for i, name in (
    (37, "37_current_season_replay.json"), (38, "38_current_season_evaluation.json"),
    (39, "39_current_season_drift.json"))}
TABLES = ("regular-team-games", "team-features", "regular-player-games")
MIN_GAMES, MIN_WEEKS = 200, 8
MEAN_SHIFT, MISSING_SHIFT = .5, .10
MAE_INCREASE, LOG_LOSS_INCREASE = 1., .03


def candidate(root):
    report, ready = (lab.read(root/path) for path in (prod.REPORT, prod.READY))
    version = report["version"]
    model, manifest = prod.load(root, version)
    entry = prod.registry(root)["candidates"][version]
    if (manifest != report or ready["version"] != version or ready["status"] != "verified_offline"
            or entry["status"] != "verified_offline" or ready["decision"] != manifest["decision"]
            or ready["manifest_sha256"] != entry["manifest_sha256"]
            or ready["monitoring_sha256"] != entry["monitoring_sha256"]
            or ready["cutoff"] != manifest["sources"]["cutoff"]
            or manifest["decision"]["deployment_approved"] is not False
            or model["state"].ratings.season != h.SEASON
            or model["state"].ratings.through != ready["cutoff"]
            or any(s > h.SEASON for v in manifest["components"].values() for s in v["seasons"])):
        raise ValueError("Expected the verified Phase 3.7 frozen candidate")
    return model, manifest, entry


def dates(values):
    result = pd.to_datetime(values, errors="raise").dt.normalize()
    if result.isna().any() or result.dt.tz is not None:
        raise ValueError("Expected local NBA calendar dates")
    return result


def capture(root=ROOT, hub=None):
    # Check the frozen candidate before accessing current-season results.
    candidate(root)
    hub = Hub() if hub is None else hub
    folder = root/RAW
    folder.mkdir(parents=True, exist_ok=True)
    key = uuid4().hex
    started = pd.Timestamp.now(tz="UTC")
    before = str(started.tz_convert("America/New_York").date())
    with TemporaryDirectory(dir=folder) as temp:
        stage = Path(temp)/"snapshot"
        stage.mkdir()
        for table in TABLES:
            path = stage/(table+".parquet")
            path.write_bytes(hub.live_replay_export(table, LIVE))
            frame = pd.read_parquet(path)
            if list(frame) != [f[0] for f in hub.schemas[table]]:
                raise ValueError("Registry schema changed: "+table)
            print("Downloaded", table, len(frame), flush=True)
        meta = dict(season=LIVE, snapshot=key, before_date=before,
                    capture_started=started.isoformat(), capture_finished=h.sr.now(),
                    files=h.sr.checksums(stage), schedule_candidates=[
                        k for k in hub.schemas if "sched" in k or "fixture" in k])
        lab.write(stage/"manifest.json", meta)
        stage.rename(folder/key)
    lab.write(folder/"latest.json", meta)
    return meta


def raw_snapshot(root):
    meta = lab.read(root/RAW/"latest.json")
    folder = root/RAW/meta["snapshot"]
    if (meta["season"] != LIVE or lab.read(folder/"manifest.json") != meta
            or set(meta["files"]) != {t+".parquet" for t in TABLES}
            or meta["files"] != h.sr.checksums(folder)
            or str(pd.Timestamp(meta["capture_started"]).tz_convert("America/New_York").date())
            != meta["before_date"]):
        raise ValueError("Current-season snapshot changed")
    return meta, {t:pd.read_parquet(folder/(t+".parquet")) for t in TABLES}


BOX_FIELDS = {"PTS":"points", "FGA":"field_goals_attempted",
              "FTA":"free_throws_attempted", "OREB":"offensive_rebounds",
              "TOV":"turnovers", "AST":"assists", "STL":"steals", "BLK":"blocks"}


def operational_rows(frame, before):
    """Resolve native columns from the registry and documented payload fallback."""
    if not frame.season.eq(LIVE).fillna(False).all():
        raise ValueError("Wrong operational season")
    records = []
    for row in frame.to_dict("records"):
        payload = row.get("payload_json")
        payload = json.loads(payload) if isinstance(payload, str) and payload else {}
        if not isinstance(payload, dict):
            raise ValueError("Invalid native payload object")
        for name in ("GAME_ID", "TEAM_ID", "GAME_DATE", "MATCHUP", *BOX_FIELDS):
            if pd.isna(row.get(name)):
                row[name] = payload.get(name)
        if isinstance(row["TEAM_ID"], int):
            row["TEAM_ID"] = str(row["TEAM_ID"])
        row["payload_json"] = "{}"  # Values are normalized above.
        records.append(row)
    rows = pd.DataFrame(records)
    if rows.empty:
        raise ValueError("No operational rows")
    rows["GAME_DATE"] = dates(rows.GAME_DATE)
    return rows.loc[rows.GAME_DATE < before].copy()


def operational_games(rows):
    """Canonical views reconstructed from paired operational team game logs."""
    if rows.empty:
        raise ValueError("No completed past-day games")
    for name, prefix, native in (("canonical_game_id","nba:game:","GAME_ID"),
                                 ("canonical_team_id","nba:team:","TEAM_ID")):
        if (rows[native].isna().any() or not rows[native].map(
                lambda v: isinstance(v,str) and v.isdigit()).all()
                or not rows[name].eq(prefix+rows[native]).fillna(False).all()):
            raise ValueError("Native/canonical identity mismatch: "+name)
    if rows.duplicated(["canonical_game_id","canonical_team_id"]).any():
        raise ValueError("Duplicate operational team-game")
    # Reuse the reviewed home/away resolver, including the neutral-site exception.
    g = h.sr.completed_games(rows)
    g["game_id"] = "nba:game:"+g.game_id
    for side in ("home","away"):
        g[side+"_team_id"] = "nba:team:"+g[side+"_team"].astype(str)
    g["season_id"], g["game_type"] = "nba:season:"+LIVE, "regular_season"
    boxes = rows[["canonical_game_id","canonical_team_id"]].rename(
        columns={"canonical_game_id":"game_id","canonical_team_id":"team_id"}).copy()
    for native, canonical in BOX_FIELDS.items():
        values = pd.to_numeric(rows[native], errors="raise")
        invalid = values.isna() | ~np.isfinite(values) | (values < 0) | (values % 1 != 0)
        if invalid.any():
            raise ValueError(f"Missing or invalid {native} in {int(invalid.sum())} operational team rows; "
                             "verify the Hub source column or payload_json")
        boxes[canonical] = values.astype(int)
    return g, boxes


def prepare_frames(raw, before_date, schema):
    # Normalize operational identities without modifying raw snapshots.
    raw = {name: frame.copy() for name, frame in raw.items()}

    for table, native in (
        ("regular-team-games", "GAME_ID"),
        ("team-features", "game_id"),
        ("regular-player-games", "GAME_ID"),
    ):
        frame = raw[table]
        ids = frame[native]

        if not ids.map(
            lambda v: isinstance(v, str)
            and len(v) == 10
            and v.isascii()
            and v.isdigit()
        ).all():
            raise ValueError(f"Invalid native game IDs: {table}")

        expected = "nba:game:" + ids
        existing = frame["canonical_game_id"]

        conflicts = existing.notna() & existing.ne(expected)

        if conflicts.any():
            raise ValueError(f"Conflicting canonical IDs: {table}")

        frame["canonical_game_id"] = existing.fillna(expected)

    game_sets = [
        set(frame["canonical_game_id"])
        for frame in raw.values()
    ]

    if any(s != game_sets[0] for s in game_sets[1:]):
        raise ValueError("Operational game coverage mismatch")
    before = pd.Timestamp(before_date)
    rows = operational_rows(raw["regular-team-games"], before)
    g, boxes = operational_games(rows)
    g["game_date"] = dates(g.game_date)
    if (g.empty or not g.game_id.is_unique or not g.season_id.eq("nba:season:"+LIVE).fillna(False).all()
            or not g.game_type.eq("regular_season").fillna(False).all()
            or g.game_date.min() < pd.Timestamp("2026-10-01")
            or g.game_date.max() >= pd.Timestamp("2027-05-01")):
        raise ValueError("Wrong canonical regular-season games")
    g = g.loc[g.game_date < before].copy()
    if g.empty:
        raise ValueError("No completed past-day games")
    scores = g[["home_score","away_score"]].to_numpy(dtype=float, na_value=np.nan)
    if not np.isfinite(scores).all() or (scores <= 0).any() or (scores % 1).any() or (scores[:,0] == scores[:,1]).any():
        raise ValueError("Past-day games contain missing or invalid final scores")
    ids = set(g.game_id)
    counts = pd.concat([g.home_team_id, g.away_team_id]).value_counts()
    if len(counts) > 30 or counts.max() > 82:
        raise ValueError("Invalid regular-season coverage")
    # Full pair/score reconciliation within the native source, and independent
    # feature reconstruction using its raw statistics and player logs.
    native = boxes[["game_id","team_id","points"]]
    expected = pd.concat([g[["game_id",side+"_team_id",side+"_score"]].rename(
        columns={side+"_team_id":"team_id", side+"_score":"points"}) for side in ("home","away")])
    index = ["game_id","team_id"]
    native, expected = (v.set_index(index, verify_integrity=True).sort_index() for v in (native,expected))
    pd.testing.assert_frame_equal(native, expected, check_dtype=False, check_exact=True, check_like=True)
    f = raw["team-features"].copy()
    if not f.season.eq(LIVE).fillna(False).all():
        raise ValueError("Wrong live feature season")
    f = f.loc[dates(f.game_date) < before].copy()
    # Player log dates can be taken from the native team-game calendar if absent
    # from the export. Any unknown game must have a date proving it is excluded.
    players = raw["regular-player-games"].copy()
    if not players.season.eq(LIVE).fillna(False).all():
        raise ValueError("Wrong live player season")
    game_dates = g.set_index("game_id").game_date
    known_dates = players.canonical_game_id.map(game_dates)
    if "GAME_DATE" in players:
        source_dates = pd.to_datetime(players.GAME_DATE, errors="raise").dt.normalize()
        bad = source_dates.notna() & known_dates.notna() & source_dates.ne(known_dates)
        if bad.any():
            raise ValueError("Player/team game date mismatch")
        known_dates = known_dates.fillna(source_dates)
    if known_dates.isna().any():
        raise ValueError("Player log missing game date or canonical game identity")
    players = players.loc[known_dates < before].copy()
    for table, frame in (("team-features",f),("regular-player-games",players)):
        if frame.canonical_game_id.isna().any() or not set(frame.canonical_game_id) <= ids:
            raise ValueError("Unmatched source game in "+table+"; refresh consistent Hub data")
    x, y = build_season(g, f, LIVE, live=True)
    audit = audit_season(g, f, boxes, players, LIVE, x, live=True)
    if any(audit[k] for k in ("hub_mismatches","predictor_mismatches","unexpected_missing")):
        raise ValueError("Independent current-season replay mismatch: "+str(audit))
    audit["native_score_pairs"] = len(native)
    audit["score_source"] = "paired operational team logs; no independent canonical scores export"
    audit["box_source"] = "operational team columns and payload_json"
    if set(x) != set(schema) | {"neutral_site"}:
        raise ValueError("Candidate feature schema changed")
    order = y.sort_values("game_date", kind="stable").index
    fixtures = h.elo.fixtures(g, y)[h.elo.FIELDS]
    return x.loc[order,schema], y.loc[order], fixtures.loc[order], audit


def chronology(model, x, y, games):
    if (x.empty or not x.index.is_unique or not x.index.equals(y.index)
            or not x.index.equals(games.index) or set(y.season) != {LIVE}
            or not games.game_date.equals(y.game_date)
            or not np.isfinite(y[list(h.TARGETS)]).all().all()
            or y.margin.eq(0).any() or not y.total.gt(y.margin.abs()).all()
            or not y.margin.gt(0).eq(y.home_win).all()):
        raise ValueError("Invalid replay input")
    state = deepcopy(model["state"])
    parts = []
    with threadpool_limits(limits=1):
        for day, slate in games.groupby("game_date", sort=True):
            date = str(day.date())
            idx = slate.index
            # Full slate must be forecast before any score on that date enters state.
            pred = prod.forecast(dict(model, state=state), x.loc[idx], slate)
            parts.append(pred)
            state.start(LIVE)
            pending = [(key, home, away, state.quote(home, away)[1])
                       for key, home, away in slate[["home_team_id","away_team_id"]].itertuples(name=None)]
            for key, home, away, probability in pending:
                state.update(home, away, float(y.at[key,"total"]), float(y.at[key,"margin"]), probability)
            state.ratings.through = date
    result = games.join(pd.concat(parts, verify_integrity=True)).join(y[list(h.TARGETS)])
    result["home_score"] = (result.total+result.margin)/2
    result["away_score"] = (result.total-result.margin)/2
    result["prediction_type"] = "retrospective"
    return result, state


def replay(root=ROOT):
    model, manifest, entry = candidate(root)
    meta, raw = raw_snapshot(root)
    context = dict(protocol="current-replay-v2", version=manifest["version"],
                   manifest_sha256=entry["manifest_sha256"], model_sha256=manifest["model_sha256"],
                   source=meta, code={name:source_digest(root, name) for name in
                       ("current_season.py","research_data.py","research_features.py",
                        "research_integrity.py","holdout_report.py")})
    # Preserve the original retrospective receipt when only the reviewed
    # architecture changed. Never alter its context, files, or run ID.
    latest = root/REPORTS[37]
    if latest.is_file():
        old = lab.read(latest)
        if same_context(root, old["context"], context):
            verify_receipt(root, old)
            return old
    key = h.digest_json(context)[:24]
    folder = root/OUT/key
    if not folder.exists():
        x, y, games, audit = prepare_frames(raw, meta["before_date"], model["features"])
        result, state = chronology(model, x, y, games)
        if candidate(root)[2] != entry or raw_snapshot(root)[0] != meta:
            raise ValueError("Inputs changed during replay")
        folder.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=folder.parent) as temp:
            stage = Path(temp)/"replay"
            stage.mkdir()
            result.to_parquet(stage/"predictions.parquet")
            x.to_parquet(stage/"predictors.parquet")
            lab.write(stage/"history.json", asdict(state))
            files = {p.name:lab.digest(p) for p in stage.iterdir()}
            receipt = dict(run_id=key, context=context, games=len(result),
                           first_date=str(y.game_date.min().date()), last_date=state.ratings.through,
                           created=h.sr.now(), audit=audit, files=files,
                           prospective_predictions=0, deployment_approved=False,
                           note="Past-day retrospective estimates only; schedule completeness and historical publication times unverified.")
            lab.write(stage/"receipt.json", receipt)
            stage.rename(folder)
    receipt = lab.read(folder/"receipt.json")
    if receipt["context"] != context:
        raise ValueError("Replay context changed")
    verify_receipt(root, receipt)
    lab.write(root/REPORTS[37], receipt)
    return receipt


def verify_receipt(root, receipt):
    folder = root/OUT/receipt["run_id"]
    if (h.digest_json(receipt["context"])[:24] != receipt["run_id"]
            or lab.read(folder/"receipt.json") != receipt
            or set(receipt["files"]) != {"predictions.parquet","predictors.parquet","history.json"}
            or any(lab.digest(folder/name) != checksum for name,checksum in receipt["files"].items())):
        raise ValueError("Replay checksum mismatch")
    return folder


def checked(root):
    receipt = lab.read(root/REPORTS[37])
    folder = verify_receipt(root, receipt)
    _, manifest, entry = candidate(root)
    if (receipt["context"]["source"] != raw_snapshot(root)[0]
            or receipt["context"]["manifest_sha256"] != entry["manifest_sha256"]
            or receipt["context"]["model_sha256"] != manifest["model_sha256"]
            or receipt["context"]["version"] != manifest["version"]
            or not code_matches(root, receipt["context"]["code"])):
        raise ValueError("Re-run Notebook 37 on the matching candidate and code")
    f, x = [pd.read_parquet(folder/(k+".parquet")) for k in ("predictions","predictors")]
    if (len(f) != receipt["games"] or not f.index.equals(x.index) or not f.index.is_unique
            or not f.prediction_type.eq("retrospective").all() or set(f.season) != {LIVE}):
        raise ValueError("Invalid retrospective export")
    return f, x, receipt, manifest


def predecessor(root, manifest):
    # Preserve the original holdout lineage; use it only as a comparison reference.
    evaluation = lab.read(root/h.OUT/"33_evaluation.json")
    diagnostic = lab.read(root/h.OUT/"34_margin_review.json")
    prod.decision(evaluation, diagnostic)
    prior, saved = h.saved(root, evaluation["policy"])
    seal = h.sr.verify(root/h.sr.PRIVATE, manifest["sources"]["dataset"])
    if (seal["files"] != manifest["sources"]["snapshot"] or saved["holdout"] != seal
            or saved["predictions_sha256"] != manifest["sources"]["replay"]):
        raise ValueError("Predecessor source mismatch")
    x = pd.read_parquet(root/h.sr.PRIVATE/"predictors.parquet").loc[prior.index]
    return prior, x


def matched_prefix(prior, frame):
    elapsed = frame.game_date.max()-frame.game_date.min()
    return prior.loc[prior.game_date <= prior.game_date.min()+elapsed]


def measurements(frame):
    return {role+"_"+t:hr.measure(frame, role, t) for role in h.ROLES for t in h.TARGETS}


def enough(frame):
    return len(frame) >= MIN_GAMES and frame.game_date.dt.to_period("W").nunique() >= MIN_WEEKS


def compare_models(frame):
    result = {}
    for target in h.TARGETS:
        losses = [h.sel.e.loss(target, frame[target], frame[r+"_"+target]) for r in h.ROLES]
        gain = losses[0]-losses[1]
        result[target] = dict(challenger_gain=float(gain.mean()),
                              paired_ci=h.sel.bound(frame, gain) if enough(frame) else None,
                              metric="log_loss" if target == "home_win" else "absolute_error")
    return result


def performance_slices(frame):
    groups = {"early_0_9":frame.history.lt(10),
              "transition_10_19":frame.history.between(10,19),
              "established_20_plus":frame.history.ge(20)}
    result = {k:dict(games=int(mask.sum()), scores=measurements(frame.loc[mask]) if mask.any() else {})
              for k,mask in groups.items()}
    return result


def evaluate(root=ROOT):
    frame, _, receipt, manifest = checked(root)
    prior, _ = predecessor(root, manifest)
    matched = matched_prefix(prior, frame)
    overall = measurements(frame)
    reference = measurements(matched)
    full = measurements(prior)
    checks = {t:hr.gates(t, overall["champion_"+t]) for t in h.TARGETS}
    projected = {r:{s:lab.metrics("margin", frame[s], frame[r+"_"+s])
                    for s in ("home_score","away_score")} for r in h.ROLES}
    teams = {}
    for team in sorted(set(frame.home_team_id) | set(frame.away_team_id)):
        g = frame[(frame.home_team_id == team) | (frame.away_team_id == team)]
        sign = np.where(g.home_team_id.eq(team), 1, -1)
        teams[team] = dict(games=len(g), margin_mae=float(abs(g.champion_margin-g.margin).mean()),
                           margin_bias=float(((g.champion_margin-g.margin)*sign).mean()))
    report = dict(run_id=receipt["run_id"], version=manifest["version"], games=len(frame),
                  dates=[receipt["first_date"],receipt["last_date"]],
                  sufficient_sample=enough(frame), overall=overall, checks=checks,
                  reference=dict(type="frozen predecessor; comparable elapsed season days",
                                 games=len(matched), dates=[str(matched.game_date.min().date()),
                                 str(matched.game_date.max().date())], scores=reference,
                                 full_season_games=len(prior), full_season_scores=full),
                  paired_comparisons=compare_models(frame), slices=performance_slices(frame),
                  monthly={str(m):dict(games=len(g),scores=measurements(g))
                           for m,g in frame.groupby(frame.game_date.dt.to_period("M"))},
                  teams=teams, projected_scores=projected,
                  baseline_home_win=lab.metrics("home_win", frame.home_win,
                      np.repeat(float(prior.home_win.mean()),len(frame))),
                  scope="retrospective evaluation; no refit, selection or prospective predictions")
    path = root/OUT/receipt["run_id"]/"evaluation.json"
    if path.exists():
        if lab.read(path) != report:
            raise ValueError("Existing retrospective evaluation differs; preserve original report")
    else:
        lab.write(path, report)
    lab.write(root/REPORTS[38], report)
    return report


def margin_flags(frame):
    favorite = np.sign(frame.champion_margin)
    mask = favorite.ne(0)
    error = (frame.champion_margin-frame.margin)*favorite
    return dict(blowout_rate=float(frame.margin.abs().ge(20).mean()),
                favorite_bias=float(error[mask].mean()) if mask.any() else None,
                favorite_games=int(mask.sum()), margin_mae=float(abs(frame.champion_margin-frame.margin).mean()))


def drift(root=ROOT):
    frame, x, receipt, manifest = checked(root)
    evaluation = lab.read(root/REPORTS[38])
    if (evaluation["run_id"] != receipt["run_id"] or evaluation !=
            lab.read(root/OUT/receipt["run_id"]/"evaluation.json")):
        raise ValueError("Run Notebook 38 for the matching replay")
    prior, old_x = predecessor(root, manifest)
    matched = matched_prefix(prior, frame)
    feature = {k:hr.shift(old_x.loc[matched.index,k], x[k]) for k in x}
    full_feature = {k:hr.shift(old_x[k],x[k]) for k in x}
    def alert(v):
        return ((v["standardized_shift"] is not None and abs(v["standardized_shift"]) >= MEAN_SHIFT)
                or abs(v["missing_shift"]) >= MISSING_SHIFT)
    flagged = [k for k,v in feature.items() if alert(v)]
    prediction = {k:hr.shift(matched[k],frame[k]) for k in evaluation["overall"]}
    weekly = {}
    for week,g in frame.groupby(frame.game_date.dt.to_period("W")):
        end = g.game_date.max()
        recent = frame.loc[frame.game_date.between(end-pd.Timedelta(days=27),end)]
        weekly[str(week)] = dict(games=len(recent), through=str(end.date()),
            log_loss=hr.aggregate(recent,"champion")["log_loss"],
            **margin_flags(recent), total_mae=float(abs(recent.champion_total-recent.total).mean()))
    failed = [t+"."+metric for t,v in evaluation["checks"].items() for metric,passed in v.items() if not passed]
    deterioration = {}
    for t, metric, threshold in (("home_win","log_loss",LOG_LOSS_INCREASE),
                                 ("margin","mae",MAE_INCREASE),("total","mae",MAE_INCREASE)):
        key = "champion_"+t
        delta = evaluation["overall"][key][metric]-evaluation["reference"]["scores"][key][metric]
        deterioration[t] = dict(metric=metric, change=delta, limit=threshold, flagged=delta >= threshold)
    significant = evaluation["sufficient_sample"] and enough(matched)
    status = ("INSUFFICIENT_SAMPLE" if not significant else
              "INVESTIGATE" if failed or any(v["flagged"] for v in deterioration.values()) else
              "REVIEW_FEATURE_DRIFT" if flagged else "READY_FOR_PROSPECTIVE_REVIEW")
    result = dict(run_id=receipt["run_id"], version=manifest["version"], status=status,
                  games=len(frame), sufficient_sample=significant, failed_checks=failed,
                  deterioration=deterioration, flags=flagged, feature_drift=feature,
                  full_season_feature_drift=full_feature, prediction_drift=prediction,
                  rolling_28_day_by_week=weekly, margin_review=dict(current=margin_flags(frame),
                      matched_predecessor=margin_flags(matched), full_predecessor=margin_flags(prior)),
                  thresholds=dict(min_games=MIN_GAMES,min_weeks=MIN_WEEKS,
                                  standardized_mean_shift=MEAN_SHIFT,missing_rate_shift=MISSING_SHIFT,
                                  performance_limits=h.LIMITS, mae_increase=MAE_INCREASE,
                                  log_loss_increase=LOG_LOSS_INCREASE),
                  retrospective_through=receipt["last_date"], review_completed=h.sr.now(),
                  schedule_candidates=receipt["context"]["source"]["schedule_candidates"],
                  next_boundary="Before any prospective forecast, verify upcoming fixture and tipoff time, refresh prior-day history, and persist prediction with actual creation timestamp.",
                  prospective_predictions=0, deployment_approved=False,
                  original_decision=manifest["decision"],
                  limitations=["Historical source publication times are unverified.",
                               "Past-day coverage is cross-checked across operational Hub exports, with no independent schedule guarantee.",
                               "Canonical game and box-score views derive from one operational team source.",
                               "Comparisons use predecessor models and approximate elapsed-season matching.",
                               "Feature and deterioration thresholds are screening heuristics, not formal tests.",
                               "Small and correlated samples can distort calibration and drift estimates.",
                               "No automatic model promotion or training."])
    path = root/OUT/receipt["run_id"]/"drift.json"
    if path.exists():
        saved = lab.read(path)
        if dict(result, review_completed=saved["review_completed"]) != saved:
            raise ValueError("Existing retrospective drift differs; preserve original report")
        result = saved
    else:
        lab.write(path, result)
    lab.write(root/REPORTS[39], result)
    return result

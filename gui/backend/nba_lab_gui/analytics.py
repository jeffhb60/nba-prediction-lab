"""Read-only metrics. No training, persistence, network or production ledger access."""
from datetime import timedelta
import math
from statistics import mean
from typing import Literal

from .contracts import (CalibrationBin, DataProvider, DriftComparison, HistoryEntry,
    HistoryRecord, HistoryReport, Metrics, ModelPerformance, PerformanceReport, RollingPoint)

Timing = Literal["actual_verified", "schedule_only"]
WINDOWS = (7, 28, 56)


def timing(record: HistoryRecord):
    forecast = record.forecast
    if record.status in ("scheduled", "in_progress"):
        return "pending"
    if record.status != "final" or not record.final_verified or record.scheduled_start_utc is None or forecast is None or record.home_score is None or record.away_score is None:
        return "excluded"
    if forecast.model_version != record.model_version:
        return "excluded"
    if record.home_score < 0 or record.away_score < 0 or record.home_score == record.away_score:
        return "excluded"
    # Keep timing evidence classes distinct. Do not infer missing actual start.
    if forecast.created_at_utc >= record.scheduled_start_utc-timedelta(minutes=15):
        return "excluded"
    if record.actual_start_utc is not None:
        return "actual_verified" if forecast.created_at_utc < record.actual_start_utc else "excluded"
    return "schedule_only"


def actual(record):
    return int(record.home_score > record.away_score)


def score(rows):
    rows = tuple(r for r in rows if timing(r) in ("actual_verified","schedule_only"))
    if len({r.model_version for r in rows}) > 1:
        raise ValueError("Model versions must not be pooled.")
    if len({timing(r) for r in rows}) > 1:
        raise ValueError("Timing cohorts must not be pooled.")
    n = len(rows)
    if not n:
        return Metrics(n=0,accuracy=None,brier=None,log_loss=None,roc_auc=None,ece=None,margin_mae=None,
            margin_rmse=None,margin_bias=None,total_mae=None,total_rmse=None,total_bias=None,
            margin_coverage_80=None,total_coverage_80=None,mean_probability=None)
    probabilities = [r.forecast.home_win_probability for r in rows]
    wins = [actual(r) for r in rows]
    margins = [r.home_score-r.away_score for r in rows]
    totals = [r.home_score+r.away_score for r in rows]
    margin_error = [r.forecast.home_margin-y for r,y in zip(rows,margins)]
    total_error = [r.forecast.total-y for r,y in zip(rows,totals)]
    positive = [p for p,y in zip(probabilities,wins) if y]
    negative = [p for p,y in zip(probabilities,wins) if not y]
    auc = mean(1. if p>q else .5 if p==q else 0. for p in positive for q in negative) if positive and negative else None
    ece = sum(b.n/n*abs(b.mean_probability-b.observed_rate) for b in calibration(rows) if b.n)
    def clipped(p):
        return min(1-1e-15,max(1e-15,p))
    return Metrics(n=n,accuracy=mean(int((p>=.5)==bool(y)) for p,y in zip(probabilities,wins)),
        brier=mean((p-y)**2 for p,y in zip(probabilities,wins)),
        log_loss=-mean(y*math.log(clipped(p))+(1-y)*math.log(1-clipped(p)) for p,y in zip(probabilities,wins)),
        roc_auc=auc,ece=ece,margin_mae=mean(map(abs,margin_error)),margin_rmse=math.sqrt(mean(e*e for e in margin_error)),
        margin_bias=mean(margin_error),total_mae=mean(map(abs,total_error)),
        total_rmse=math.sqrt(mean(e*e for e in total_error)),total_bias=mean(total_error),
        margin_coverage_80=mean(int(r.forecast.margin_interval_80[0]<=y<=r.forecast.margin_interval_80[1]) for r,y in zip(rows,margins)),
        total_coverage_80=mean(int(r.forecast.total_interval_80[0]<=y<=r.forecast.total_interval_80[1]) for r,y in zip(rows,totals)),
        mean_probability=mean(probabilities))


def calibration(rows):
    bins = [[] for _ in range(10)]
    for r in rows:
        bins[min(9,int(r.forecast.home_win_probability*10))].append(r)
    return tuple(CalibrationBin(lower=i/10,upper=(i+1)/10,n=len(group),
        mean_probability=mean(r.forecast.home_win_probability for r in group) if group else None,
        observed_rate=mean(actual(r) for r in group) if group else None)
        for i,group in enumerate(bins))


def available(provider: DataProvider):
    snapshot = provider.snapshot()
    return (snapshot.status == "ready" or (snapshot.source == "live" and snapshot.status == "stale")) and bool(provider.analytics_models())


def history(provider: DataProvider, days: int):
    snap = provider.snapshot()
    ready = available(provider)
    entries = []
    if ready:
        for r in sorted(provider.analytics_history(),key=lambda r:(r.date,str(r.scheduled_start_utc),r.model_version),reverse=True):
            if r.date < snap.data_date-timedelta(days=days) or r.date > snap.data_date:
                continue
            t = timing(r)
            result = None
            if t in ("actual_verified","schedule_only"):
                result = "correct" if (r.forecast.home_win_probability>=.5)==bool(actual(r)) else "incorrect"
            entries.append(HistoryEntry(record=r,timing=t,result=result))
    return HistoryReport(source=snap.source,available=ready,message=("Simulated archive; no real forecasts." if snap.source=="synthetic" else "Saved prospective records from the local ledger; outcomes reflect the last published reconciliation.") if ready else snap.message,entries=tuple(entries))


def difference(a,b):
    return a-b if a is not None and b is not None else None


def performance(provider: DataProvider, days: int, evidence: Timing):
    snap = provider.snapshot()
    ready = available(provider)
    reports = []
    if ready:
        end = snap.data_date-timedelta(days=1)
        for model in provider.analytics_models():
            cohort = tuple(r for r in provider.analytics_history() if r.model_version==model.version and timing(r)==evidence and r.date<=end)
            def window(last, count):
                return tuple(r for r in cohort if last-timedelta(days=count-1)<=r.date<=last)
            selected = window(end,days)
            rolling = tuple(RollingPoint(date=d,metrics=score(window(d,7))) for d in
                (end-timedelta(days=offset) for offset in range(days-1,-1,-1)))
            recent = score(window(end,7))
            baseline = score(window(end-timedelta(days=7),21))
            reports.append(ModelPerformance(model=model,metrics=score(selected),
                calibration=calibration(selected),rolling=rolling,
                drift=DriftComparison(recent=recent,baseline=baseline,
                    brier_delta=difference(recent.brier,baseline.brier),
                    margin_mae_delta=difference(recent.margin_mae,baseline.margin_mae),
                    mean_probability_delta=difference(recent.mean_probability,baseline.mean_probability))))
    return PerformanceReport(source=snap.source,available=ready,message=("Calculated from paired synthetic outcomes; not model validation." if snap.source=="synthetic" else "Prospective local candidate; descriptive only. Small samples are not validation.") if ready else snap.message,
        data_date=snap.data_date,days=days,timing=evidence,models=tuple(reports))

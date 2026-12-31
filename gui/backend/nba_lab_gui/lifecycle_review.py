"""Strict display-only review contract. No access to research code or models."""
from datetime import date, datetime, timedelta, timezone
from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, Field, FiniteFloat, StringConstraints, ValidationError, model_validator

from .research import read_document

Version = Annotated[str, StringConstraints(pattern=r"^(season-\d{4}-\d{2}-[0-9a-f]{16}|retrain-[0-9a-f]{64})$")]
Metric = FiniteFloat | None
Count = Annotated[int, Field(ge=0, strict=True)]
Role = Literal["champion", "challenger"]
Target = Literal["home_win", "margin", "total"]
MetricName = Literal["accuracy", "log_loss", "brier", "roc_auc", "ece", "mae", "rmse", "bias",
                     "coverage80", "width80", "coverage95", "width95"]
Metrics = dict[Role, dict[Target, dict[MetricName, Metric]]]


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Cohort(Contract):
    games: Count
    parent: Metrics
    candidate: Metrics

    @model_validator(mode="after")
    def paired(self):
        for side in (self.parent, self.candidate):
            if self.games:
                if set(side) != {"champion", "challenger"} or any(
                        set(targets) != {"home_win", "margin", "total"} for targets in side.values()):
                    raise ValueError("Incomplete comparison")
                for targets in side.values():
                    for name, metrics in targets.items():
                        expected = ({"accuracy", "log_loss", "brier", "roc_auc", "ece"} if name == "home_win"
                                    else {"mae", "rmse", "bias", "coverage80", "width80", "coverage95", "width95"})
                        if set(metrics) != expected:
                            raise ValueError("Incomplete metric set")
                        for key, value in metrics.items():
                            if value is None:
                                if key != "roc_auc":
                                    raise ValueError("Missing required metric")
                                continue
                            if (key != "bias" and value < 0 or
                                    key in {"accuracy", "brier", "roc_auc", "ece", "coverage80", "coverage95"} and value > 1):
                                raise ValueError("Invalid metric range")
            elif side:
                raise ValueError("Metrics without evidence")
        return self


class Policy(Contract):
    min_retrospective: Count
    min_actual_verified: Count
    max_log_loss_increase: FiniteFloat
    max_brier_increase: FiniteFloat
    max_mae_increase: FiniteFloat


class Comparison(Contract):
    eligible: bool
    blockers: list[Annotated[str, StringConstraints(max_length=200)]] = Field(max_length=20)
    policy: Policy
    retrospective: Cohort
    prospective_actual_verified: Cohort
    prospective_schedule_only: Cohort

    @model_validator(mode="after")
    def eligibility(self):
        p = self.policy
        if (p.min_retrospective < 100 or p.min_actual_verified < 200 or
                not 0 <= p.max_log_loss_increase <= .03 or not 0 <= p.max_brier_increase <= .02 or
                not 0 <= p.max_mae_increase <= 1):
            raise ValueError("Invalid eligibility policy")
        if self.eligible and (self.blockers or self.retrospective.games < p.min_retrospective or
                              self.prospective_actual_verified.games < p.min_actual_verified):
            raise ValueError("Invalid eligibility")
        if self.eligible:
            for group in (self.retrospective, self.prospective_actual_verified):
                a, b = group.parent["champion"], group.candidate["champion"]
                changes = [(b["home_win"]["log_loss"]-a["home_win"]["log_loss"], p.max_log_loss_increase),
                           (b["home_win"]["brier"]-a["home_win"]["brier"], p.max_brier_increase),
                           *((b[t]["mae"]-a[t]["mae"], p.max_mae_increase) for t in ("margin", "total"))]
                if any(delta > maximum for delta, maximum in changes) or (
                        group is self.prospective_actual_verified and not any(delta < 0 for delta, _ in changes)):
                    raise ValueError("Metrics do not support eligibility")
        return self


class Candidate(Contract):
    version: Version
    integrity: Literal["CHECKSUMS_MATCH"]
    train_through: date
    validation_first: date
    validation_last: date
    validation_games: Count
    review_status: Literal["not_selected", "blocked", "compared"]
    comparison: Comparison | None

    @model_validator(mode="after")
    def consistency(self):
        if (not self.version.startswith("retrain-") or
                not self.train_through < self.validation_first <= self.validation_last or
                (self.comparison is not None) != (self.review_status == "compared") or
                (self.comparison is not None and self.comparison.retrospective.games != self.validation_games)):
            raise ValueError("Invalid candidate record")
        return self


class Event(Contract):
    sequence: Count
    action: Literal["promote", "rollback"]
    from_: Version = Field(alias="from")
    to: Version
    created_at_utc: datetime


class Review(Contract):
    contract: Literal["lifecycle-review-v1"]
    captured_at_utc: datetime
    original: Version
    active: Version
    deployment_approved: Literal[False]
    candidates: list[Candidate] = Field(max_length=100)
    event_count: Count
    events: list[Event] = Field(max_length=100)

    @model_validator(mode="after")
    def identity(self):
        ids = {c.version for c in self.candidates}
        if (not self.original.startswith("season-") or self.active not in ids | {self.original} or
                len(ids) != len(self.candidates) or self.captured_at_utc.utcoffset() != timedelta(0) or
                len(self.events) != min(self.event_count, 100)):
            raise ValueError("Invalid inventory")
        expected = self.active
        for i, e in enumerate(self.events):
            if (e.sequence != self.event_count-i or e.to != expected or
                    e.created_at_utc.utcoffset() != timedelta(0) or e.created_at_utc > self.captured_at_utc or
                    (e.action == "promote" and (e.from_ != self.original or e.to not in ids)) or
                    (e.action == "rollback" and (e.to != self.original or e.from_ not in ids))):
                raise ValueError("Invalid event sequence")
            expected = e.from_
        if self.event_count <= 100 and expected != self.original:
            raise ValueError("Invalid initial selection")
        if any(c.comparison and c.comparison.eligible for c in self.candidates) and self.active != self.original:
            raise ValueError("Invalid active eligibility")
        return self


def validate(value):
    try:
        return Review.model_validate(value)
    except (ValidationError, ValueError, TypeError):
        return None


def report(path, now=None):
    parsed = validate(read_document(path))
    if parsed is None:
        return {"available": False, "stale": True}
    age = (now or datetime.now(timezone.utc)) - parsed.captured_at_utc
    if age < timedelta(0):
        return {"available": False, "stale": True}
    return {"available": True, "stale": age > timedelta(hours=24),
            **parsed.model_dump(mode="json", by_alias=True)}

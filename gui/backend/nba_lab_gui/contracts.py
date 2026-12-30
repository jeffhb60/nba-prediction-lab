"""Versioned GUI-only read contracts; never the research/ledger storage schema."""
from datetime import date, datetime
from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)


class Team(Contract):
    id: str
    city: str
    name: str
    abbreviation: str
    color: str


class TeamForm(Contract):
    wins: int
    losses: int
    offensive_rating: float
    defensive_rating: float
    net_rating: float
    pace: float
    last5: tuple[Literal["W", "L"], ...]


class PlayerForm(Contract):
    id: str
    name: str
    minutes: float
    points: float
    rebounds: float
    assists: float


class Forecast(Contract):
    home_win_probability: float = Field(ge=0, le=1)
    home_margin: float
    total: float
    margin_interval_80: tuple[float, float]
    total_interval_80: tuple[float, float]
    model_version: str
    created_at_utc: datetime


class Game(Contract):
    id: str
    date: date
    scheduled_start_utc: datetime | None
    actual_start_utc: datetime | None
    status: Literal["scheduled", "final", "postponed", "in_progress", "cancelled"]
    home: Team
    away: Team
    home_score: int | None = None
    away_score: int | None = None
    forecast: Forecast | None = None
    advance_preview: Forecast | None = None


class Snapshot(Contract):
    contract_version: Literal["gui-v1"] = "gui-v1"
    source: Literal["synthetic", "live"]
    scenario: str
    status: Literal["ready", "stale", "unavailable"]
    snapshot_at_utc: datetime | None
    data_date: date
    message: str
    games: tuple[Game, ...]
    teams: tuple[Team, ...]


class Matchup(Contract):
    source: Literal["synthetic", "live"]
    game: Game
    home_form: TeamForm | None
    away_form: TeamForm | None
    home_players: tuple[PlayerForm, ...]
    away_players: tuple[PlayerForm, ...]


class HistoryRecord(Contract):
    final_verified: bool = True
    game_id: str
    date: date
    home: Team
    away: Team
    scheduled_start_utc: datetime | None
    actual_start_utc: datetime | None
    status: Literal["scheduled", "final", "postponed", "in_progress", "cancelled"]
    home_score: int | None
    away_score: int | None
    model_version: str
    forecast: Forecast | None


class ModelInfo(Contract):
    version: str
    family: str
    description: str


class Metrics(Contract):
    n: int
    accuracy: float | None
    brier: float | None
    log_loss: float | None
    roc_auc: float | None
    ece: float | None
    margin_mae: float | None
    margin_rmse: float | None
    margin_bias: float | None
    total_mae: float | None
    total_rmse: float | None
    total_bias: float | None
    margin_coverage_80: float | None
    total_coverage_80: float | None
    mean_probability: float | None


class CalibrationBin(Contract):
    lower: float
    upper: float
    n: int
    mean_probability: float | None
    observed_rate: float | None


class RollingPoint(Contract):
    date: date
    metrics: Metrics


class DriftComparison(Contract):
    recent: Metrics
    baseline: Metrics
    brier_delta: float | None
    margin_mae_delta: float | None
    mean_probability_delta: float | None


class ModelPerformance(Contract):
    model: ModelInfo
    metrics: Metrics
    calibration: tuple[CalibrationBin, ...]
    rolling: tuple[RollingPoint, ...]
    drift: DriftComparison


class PerformanceReport(Contract):
    contract_version: Literal["analytics-v1"] = "analytics-v1"
    source: Literal["synthetic", "live"]
    available: bool
    message: str
    data_date: date
    days: int
    timing: Literal["actual_verified", "schedule_only"]
    models: tuple[ModelPerformance, ...]


class HistoryEntry(Contract):
    record: HistoryRecord
    timing: Literal["actual_verified", "schedule_only", "excluded", "pending"]
    result: Literal["correct", "incorrect"] | None


class HistoryReport(Contract):
    contract_version: Literal["analytics-v1"] = "analytics-v1"
    source: Literal["synthetic", "live"]
    available: bool
    message: str
    entries: tuple[HistoryEntry, ...]


class RegistryEvent(Contract):
    sequence: int
    action: Literal["promote", "rollback", "retrain_plan"]
    actor: str
    target: str
    previous: str
    current: str
    recorded_at_utc: datetime


class RegistryReport(Contract):
    contract_version: Literal["analytics-v1"] = "analytics-v1"
    source: Literal["synthetic", "live"]
    available: bool
    message: str
    models: tuple[ModelInfo, ...]
    preview_champion: str | None
    rollback_target: str | None
    revision: int
    events: tuple[RegistryEvent, ...]


class DataProvider(Protocol):
    def snapshot(self) -> Snapshot: ...
    def matchup(self, game_id: str) -> Matchup | None: ...
    def analytics_history(self) -> tuple[HistoryRecord, ...]: ...
    def analytics_models(self) -> tuple[ModelInfo, ...]: ...

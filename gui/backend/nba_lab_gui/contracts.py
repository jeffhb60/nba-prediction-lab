"""Versioned GUI-only read contracts; never the research/ledger storage schema."""
from datetime import date, datetime
from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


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
    scheduled_start_utc: datetime
    actual_start_utc: datetime | None
    status: Literal["scheduled", "final", "postponed", "in_progress", "cancelled"]
    home: Team
    away: Team
    home_score: int | None = None
    away_score: int | None = None
    forecast: Forecast | None = None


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
    home_form: TeamForm
    away_form: TeamForm
    home_players: tuple[PlayerForm, ...]
    away_players: tuple[PlayerForm, ...]


class DataProvider(Protocol):
    def snapshot(self) -> Snapshot: ...
    def matchup(self, game_id: str) -> Matchup | None: ...

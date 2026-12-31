"""Read a private atomic Phase 4 projection; no Hub credentials or model runtime."""
from datetime import date, datetime, timedelta, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
from typing import Literal

from .contracts import Contract, Game, HistoryRecord, Matchup, ModelInfo, PlayerForm, Snapshot, Team, TeamForm
from .providers import ET

DEFAULT = Path.home()/".nba-prediction-lab"/"gui-live"/"snapshot.json"
MAX_BYTES = 24*1024*1024


class DateForm(Contract):
    forms: dict[str, TeamForm]
    players: dict[str, tuple[PlayerForm, ...]]


class Projection(Contract):
    contract_version: Literal["gui-live-v1"]
    source: Literal["live"]
    snapshot_at_utc: datetime
    exported_at_utc: datetime
    season: str
    form_date: date
    games: tuple[Game, ...]
    teams: tuple[Team, ...]
    history: tuple[HistoryRecord, ...]
    models: tuple[ModelInfo, ...]
    forms: dict[str, TeamForm]
    players: dict[str, tuple[PlayerForm, ...]]
    past_forms: dict[date, DateForm] = {}


class LiveProvider:
    def __init__(self, path, clock=lambda: datetime.now(timezone.utc)):
        self.path=Path(path)
        self.clock=clock

    def read(self):
        try:
            if self.path.is_symlink() or not self.path.is_file():
                return None
            if os.name!="nt" and self.path.stat().st_mode & 0o077:
                return None
            with self.path.open("rb") as f:
                raw=f.read(MAX_BYTES+1)
            if len(raw)>MAX_BYTES:
                return None
            envelope=json.loads(raw)
            payload=envelope["payload"]
            encoded=json.dumps(payload,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
            if set(envelope)!={"payload","sha256"} or sha256(encoded).hexdigest()!=envelope["sha256"]:
                return None
            value=Projection.model_validate(payload)
            now=self.clock()
            if not value.snapshot_at_utc<=value.exported_at_utc<=now:
                return None
            ids={g.id for g in value.games}
            models={m.version for m in value.models}
            teams={t.id:t for t in value.teams}
            if (not ids or len(ids)!=len(value.games) or len(models)!=len(value.models)
                or len(teams)!=len(value.teams)
                or any(not k.startswith("nba:team:") for k in teams)
                or any(not g.id.startswith("nba:game:") or teams.get(g.home.id)!=g.home or teams.get(g.away.id)!=g.away
                       or (g.forecast and g.forecast.model_version not in models)
                       or (g.advance_preview and (g.status!="scheduled" or g.date<=value.form_date or g.advance_preview.model_version not in models)) for g in value.games)
                or len({(r.game_id,r.model_version) for r in value.history})!=len(value.history)
                or any(r.game_id not in ids or r.model_version not in models or not r.forecast
                       or r.forecast.model_version!=r.model_version for r in value.history)):
                return None
            return value
        except (OSError,ValueError,KeyError,TypeError,OverflowError):
            return None

    def capture(self):
        """Pin a single projection and clock for one analytics response."""
        value=self.read()
        now=self.clock()
        captured=LiveProvider(self.path,lambda:now)
        captured.read=lambda:value
        return captured

    def view(self, value):
        now=self.clock()
        day=now.astimezone(ET).date()
        if value is None:
            return Snapshot(source="live",scenario="projection-missing",status="unavailable",
                snapshot_at_utc=None,data_date=day,message="No valid live projection. Run a Phase 4 cycle and export it.",games=(),teams=())
        fresh = day == value.form_date and now - value.snapshot_at_utc <= timedelta(hours=24)
        horizon = min(day, value.form_date) + timedelta(weeks=14)
        # A published quote is immutable evidence, not a request to issue a new forecast.
        # Older estimates remain dated; never show an advance preview past its scheduled start.
        games=tuple(g.model_copy(update={
            "advance_preview":g.advance_preview if g.status=="scheduled" and day<=g.date<=horizon
                and g.scheduled_start_utc and now<g.scheduled_start_utc else None
        }) for g in value.games)
        return Snapshot(source="live",scenario="local-candidate",status="ready" if fresh else "stale",
            snapshot_at_utc=value.snapshot_at_utc,data_date=day,games=games,teams=value.teams,
            message=(f"Data as of {value.form_date}; game-day and up to 14 weeks of advance estimates."
                     if fresh else f"Showing saved estimates from {value.form_date}. Daily refresh pending; schedule and form may have changed."))

    def snapshot(self):
        return self.view(self.read())

    def analytics_history(self):
        value=self.read()
        return value.history if value else ()

    def analytics_models(self):
        value=self.read()
        return value.models if value else ()

    def matchup(self, game_id):
        value=self.read()
        if value is None:
            return None
        snap=self.view(value)
        g=next((g for g in snap.games if g.id==game_id),None)
        if g is None:
            return None
        current=g.date==value.form_date or bool(g.advance_preview)
        past=value.past_forms.get(g.date)
        forms=value.forms if current else past.forms if past else {}
        players=value.players if current else past.players if past else {}
        return Matchup(source="live",game=g,
            home_form=forms.get(g.home.id),
            away_form=forms.get(g.away.id),
            home_players=players.get(g.home.id,()),
            away_players=players.get(g.away.id,()))

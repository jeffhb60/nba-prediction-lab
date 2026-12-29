"""Deterministic, isolated demo fixtures. No network, database or artifact access."""
import random
from datetime import date, datetime, time, timedelta, timezone
from typing import Literal
from zoneinfo import ZoneInfo

from .contracts import Forecast, Game, Matchup, PlayerForm, Snapshot, Team, TeamForm
from .demo_history import MODELS, generate_history

Scenario = Literal["normal", "stale", "unavailable", "missing-model", "empty"]
ET = ZoneInfo("America/New_York")
TEAMS = (
    ("ATL", "Atlanta", "Hawks", "#e03a3e"), ("BOS", "Boston", "Celtics", "#007a33"),
    ("BKN", "Brooklyn", "Nets", "#64748b"), ("CHA", "Charlotte", "Hornets", "#1d8b99"),
    ("CHI", "Chicago", "Bulls", "#ce1141"), ("CLE", "Cleveland", "Cavaliers", "#860038"),
    ("DAL", "Dallas", "Mavericks", "#0053bc"), ("DEN", "Denver", "Nuggets", "#d9aa36"),
    ("DET", "Detroit", "Pistons", "#1d42ba"), ("GSW", "Golden State", "Warriors", "#fdb927"),
    ("HOU", "Houston", "Rockets", "#ce1141"), ("IND", "Indiana", "Pacers", "#fdbb30"),
    ("LAC", "LA", "Clippers", "#c8102e"), ("LAL", "Los Angeles", "Lakers", "#a56bea"),
    ("MEM", "Memphis", "Grizzlies", "#5d76a9"), ("MIA", "Miami", "Heat", "#b52545"),
    ("MIL", "Milwaukee", "Bucks", "#47835e"), ("MIN", "Minnesota", "Timberwolves", "#4c9ed9"),
    ("NOP", "New Orleans", "Pelicans", "#ae985d"), ("NYK", "New York", "Knicks", "#f58426"),
    ("OKC", "Oklahoma City", "Thunder", "#008ecf"), ("ORL", "Orlando", "Magic", "#0077c0"),
    ("PHI", "Philadelphia", "76ers", "#3376db"), ("PHX", "Phoenix", "Suns", "#e56020"),
    ("POR", "Portland", "Trail Blazers", "#e03a3e"), ("SAC", "Sacramento", "Kings", "#8759c8"),
    ("SAS", "San Antonio", "Spurs", "#aeb5bd"), ("TOR", "Toronto", "Raptors", "#ce1141"),
    ("UTA", "Utah", "Jazz", "#8c65d5"), ("WAS", "Washington", "Wizards", "#cf2f44"),
)
TEAM_LIST = tuple(Team(id=f"demo:team:{a}", abbreviation=a, city=c, name=n, color=x)
                  for a, c, n, x in TEAMS)


class SyntheticProvider:
    def __init__(self, day: date, seed: int = 42, scenario: Scenario = "normal"):
        self.day, self.seed, self.scenario = day, seed, scenario
        rng = random.Random(seed)
        self.forms = {}
        for team in TEAM_LIST:
            offense, defense = round(rng.uniform(105, 123), 1), round(rng.uniform(106, 121), 1)
            wins = rng.randint(12, 27)
            self.forms[team.id] = TeamForm(
                wins=wins, losses=32-wins, offensive_rating=offense,
                defensive_rating=defense, net_rating=round(offense-defense, 1),
                pace=round(rng.uniform(95, 104), 1),
                last5=tuple(rng.choice(("W", "L")) for _ in range(5)),
            )
        games = []
        for offset in (-1, 0, 1):
            d = day + timedelta(days=offset)
            teams = list(TEAM_LIST)
            rng.shuffle(teams)
            for i in range(8):
                away, home = teams[i*2:i*2+2]
                start = datetime.combine(d, time(19 + i//2, 30*(i%2)), ET).astimezone(timezone.utc)
                status = "final" if offset < 0 else "scheduled"
                if offset == 0 and i == 7:
                    status = "postponed"
                margin = round((self.forms[home.id].net_rating-self.forms[away.id].net_rating)*.65+2, 1)
                total = round((self.forms[home.id].offensive_rating+self.forms[away.id].offensive_rating)*.98, 1)
                probability = round(max(.12, min(.88, .5+margin/35)), 3)
                forecast = None
                if status != "postponed" and scenario != "missing-model":
                    forecast = Forecast(home_win_probability=probability, home_margin=margin,
                        total=total, margin_interval_80=(round(margin-14,1), round(margin+14,1)),
                        total_interval_80=(round(total-21,1), round(total+21,1)),
                        model_version="demo-model-0.1", created_at_utc=min(start-timedelta(hours=2), datetime.combine(day, time(12), ET).astimezone(timezone.utc)))
                hs = rng.randint(96, 132) if status == "final" else None
                aws = rng.randint(96, 132) if status == "final" else None
                if hs is not None and hs == aws:
                    aws += 1
                games.append(Game(id=f"demo:game:{d.isoformat()}:{i+1:02}", date=d,
                    scheduled_start_utc=start,
                    actual_start_utc=start+timedelta(minutes=7) if status=="final" and i%2==0 else None,
                    status=status, home=home, away=away, home_score=hs, away_score=aws, forecast=forecast))
        self.games = tuple(games)
        self._history = generate_history(day, seed, TEAM_LIST, self.forms, self.games, ET) if scenario == "normal" else ()
        # Fictional rotation players, deliberately not real player identities.
        player_rng = random.Random(seed + 7000)
        self.players = {
            team.id: tuple(
                PlayerForm(id=f"demo:player:{team.abbreviation}:{i+1}",
                    name=f"{team.abbreviation} demo player {i+1}",
                    minutes=round(player_rng.uniform(16, 36), 1),
                    points=round(player_rng.uniform(5, 27), 1),
                    rebounds=round(player_rng.uniform(1, 11), 1),
                    assists=round(player_rng.uniform(1, 9), 1))
                for i in range(5))
            for team in TEAM_LIST
        }

    def analytics_history(self):
        return self._history

    def analytics_models(self):
        return MODELS if self.scenario == "normal" else ()

    def snapshot(self) -> Snapshot:
        status = "unavailable" if self.scenario == "unavailable" else "stale" if self.scenario == "stale" else "ready"
        observed = datetime.combine(self.day, time(12), ET).astimezone(timezone.utc)
        messages = {"normal":"Synthetic fixtures and forecasts; not real NBA data.",
                    "stale":"Simulated stale snapshot. Forecasts are withheld.",
                    "unavailable":"Simulated upstream outage. No games available.",
                    "missing-model":"Simulated missing model. Schedule only.",
                    "empty":"Simulated empty schedule."}
        games = self.games if self.scenario not in ("empty","unavailable") else ()
        if self.scenario == "stale":
            observed -= timedelta(days=2)
            games = tuple(g.model_copy(update={"forecast":None}) for g in games)
        return Snapshot(source="synthetic", scenario=self.scenario, status=status,
            snapshot_at_utc=None if status=="unavailable" else observed, data_date=self.day,
            message=messages[self.scenario], games=games, teams=TEAM_LIST)

    def matchup(self, game_id: str) -> Matchup | None:
        game = next((g for g in self.snapshot().games if g.id == game_id), None)
        if game is None:
            return None
        return Matchup(source="synthetic", game=game, home_form=self.forms[game.home.id],
                       away_form=self.forms[game.away.id], home_players=self.players[game.home.id],
                       away_players=self.players[game.away.id])


class UnavailableLiveProvider:
    """Explicit placeholder: live mode never falls back to demo data."""
    def __init__(self, day: date):
        self.day = day

    def snapshot(self) -> Snapshot:
        return Snapshot(source="live", scenario="not-integrated", status="unavailable",
            snapshot_at_utc=None, data_date=self.day, message="Live integration is pending Phase 4 acceptance.",
            games=(), teams=())

    def matchup(self, game_id: str) -> None:
        return None

    def analytics_history(self):
        return ()

    def analytics_models(self):
        return ()

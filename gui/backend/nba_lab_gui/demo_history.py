"""Deterministic archive generator, separate from the current schedule."""
import random
from datetime import datetime, time, timedelta, timezone

from .contracts import Forecast, Game, HistoryRecord, ModelInfo

MODELS = (
    ModelInfo(version="demo-model-0.1", family="Synthetic baseline",
              description="Original Phase 5A illustrative forecast version."),
    ModelInfo(version="demo-model-0.2", family="Synthetic challenger",
              description="Alternative simulated estimates; not a trained model."),
)


def generate_history(day, seed, teams, forms, games, eastern):
    rng = random.Random(seed + 5170)
    archive = []
    for offset in range(-56, -1):
        d = day + timedelta(days=offset)
        roster = list(teams)
        rng.shuffle(roster)
        for index in range(8):
            away, home = roster[2*index:2*index+2]
            start = datetime.combine(d, time(19+index//2, 30*(index%2)), eastern).astimezone(timezone.utc)
            strength = (forms[home.id].net_rating-forms[away.id].net_rating)*.65+2
            expected_total = (forms[home.id].offensive_rating+forms[away.id].offensive_rating)*.98
            actual_margin = strength + rng.gauss(0, 13)
            actual_total = expected_total + rng.gauss(0, 19)
            home_score = max(65, round((actual_total+actual_margin)/2))
            away_score = max(65, round((actual_total-actual_margin)/2))
            if home_score == away_score:
                away_score += 1
            # Reproducible alternate estimates; outcomes are not used as inputs.
            estimate = round(strength + rng.gauss(0, 4 if offset < -7 else 7), 1)
            total = round(expected_total+rng.gauss(0, 6), 1)
            first = Forecast(home_win_probability=round(min(.95,max(.05,.5+estimate/36)),3),
                home_margin=estimate,total=total,margin_interval_80=(round(estimate-14,1),round(estimate+14,1)),
                total_interval_80=(round(total-21,1),round(total+21,1)),model_version=MODELS[0].version,
                created_at_utc=start-timedelta(hours=2))
            archive.append(Game(id=f"demo:game:{d.isoformat()}:{index+1:02}",date=d,
                scheduled_start_utc=start,actual_start_utc=start+timedelta(minutes=6) if index%2==0 else None,
                status="final",home=home,away=away,home_score=home_score,away_score=away_score,forecast=first))
    # Exact Phase 5A records on overlapping dates.
    archive.extend(games)
    records = []
    for game in archive:
        for model in MODELS:
            forecast = game.forecast
            if forecast is not None and model.version != forecast.model_version:
                delta = rng.gauss(0, 2)
                margin = round(forecast.home_margin*.85+delta,1)
                total = round(forecast.total+rng.gauss(0, 4),1)
                forecast = Forecast(home_win_probability=round(min(.95,max(.05,.5+margin/38)),3),
                    home_margin=margin,total=total,margin_interval_80=(round(margin-16,1),round(margin+16,1)),
                    total_interval_80=(round(total-23,1),round(total+23,1)),model_version=model.version,
                    created_at_utc=forecast.created_at_utc)
            records.append(HistoryRecord(game_id=game.id,date=game.date,home=game.home,away=game.away,
                scheduled_start_utc=game.scheduled_start_utc,actual_start_utc=game.actual_start_utc,
                status=game.status,home_score=game.home_score,away_score=game.away_score,
                model_version=model.version,forecast=forecast))
    return tuple(records)

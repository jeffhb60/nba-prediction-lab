"""Offline development features; labels and predictors are returned separately."""
from research_data import CACHE, SEASONS, audit, read_season

VERSION = 'matchup-v1'
# Explicit allowlist: never infer predictors from numeric dtype alone.
BASE = ('history_games', 'rest_days', 'back_to_back', 'days_since_previous_game',
        'games_previous_7_days', 'games_previous_14_days', 'opponent_last10_margin',
        'previous_two_games_player_overlap', 'previous_top5_minutes_share')
STATS = ('points', 'margin', 'adjusted_margin', 'assists', 'blocks', 'rebounds',
         'turnovers', 'steals', 'pace', 'offensive_rating', 'defensive_rating',
         'net_rating', 'fg_pct', 'fg3_pct', 'ft_pct', 'fg3a', 'fga')
ALLOW = BASE + tuple(f'last{w}_{s}' for w in (5, 10, 20) for s in STATS)


def build_season(games, features, season, *, holdout=False, live=False):
    import pandas as pd
    report = audit(games, features, season, holdout=holdout, live=live)
    if any(report[k] for k in list(report)[3:]):
        raise ValueError('Structural audit failed')
    g = games.set_index('game_id').sort_index()
    f = features.set_index(['canonical_game_id', 'canonical_team_id'])
    cols = [c for c in ALLOW if c in f.columns]
    if not {'history_games', 'rest_days', 'last10_margin'}.issubset(cols):
        raise ValueError('Required historical feature columns missing')
    dates = pd.to_datetime(g.game_date, errors='raise').dt.normalize()
    if dates.isna().any():
        raise ValueError('Missing game date')
    x = pd.DataFrame(index=g.index)
    for side in ('home', 'away'):
        keys = pd.MultiIndex.from_arrays([g.index, g[side + '_team_id']])
        values = f.loc[keys, cols].apply(pd.to_numeric, errors='raise')
        values.index = g.index
        x = x.join(values.add_prefix(side + '_'))
    for c in cols:
        x['diff_' + c] = x['home_' + c] - x['away_' + c]
    for w in (5, 10, 20):
        off, defense = f'last{w}_offensive_rating', f'last{w}_defensive_rating'
        if off in cols and defense in cols:
            x[f'cross{w}_home'] = x['home_'+off] - x['away_'+defense]
            x[f'cross{w}_away'] = x['away_'+off] - x['home_'+defense]
    # League scoring reference uses only completed games on strictly earlier dates.
    total = g.home_score + g.away_score
    daily = total.groupby(dates).agg(['sum', 'count']).sort_index()
    prior = daily.cumsum().shift(1)
    reference = dates.map(prior['sum'] / (2 * prior['count']))
    x['prior_league_points'] = reference
    for side in ('home', 'away'):
        for w in (5, 10, 20):
            c = f'{side}_last{w}_points'
            if c in x:
                x[c+'_era_relative'] = x[c] - reference
    # Unknown venue stays unknown, never silently treated as a home venue.
    x['neutral_site'] = g.neutral_site.astype('Float64')
    y = pd.DataFrame({'season': season, 'game_date': dates,
                      'home_win': (g.home_score > g.away_score).astype(int),
                      'margin': g.home_score - g.away_score, 'total': total}, index=g.index)
    return x, y


def load_development(cache=CACHE):
    import pandas as pd
    xs, ys = [], []
    for season in SEASONS:
        games, features = read_season(cache / season, season)
        x, y = build_season(games, features, season)
        xs.append(x); ys.append(y)
    x, y = pd.concat(xs), pd.concat(ys)
    if not x.index.is_unique or not x.index.equals(y.index):
        raise ValueError('Game identity collision')
    return x, y

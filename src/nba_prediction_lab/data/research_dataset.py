"""Offline chronological development dataset; never opens the locked season."""
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from nba_prediction_lab.data.research_data import CACHE, SEASONS, read_season
from nba_prediction_lab.features.research_features import VERSION, build_season

VALIDATION = SEASONS[-4:]
LOCKED = '2025-26'


def folds(labels):
    if not labels.season.isin(SEASONS).all() or not labels.index.is_unique:
        raise ValueError('Invalid development labels')
    for season in VALIDATION:
        train = labels.loc[labels.season < season]
        valid = labels.loc[labels.season == season]
        if train.empty or valid.empty or train.game_date.max() >= valid.game_date.min():
            raise ValueError('Invalid chronological boundary')
        yield season, train.index, valid.index


def audit_timing(games, features):
    """Check source dates and prior-game counts against the complete game calendar."""
    import pandas as pd
    g = games.set_index('game_id')
    dates = pd.to_datetime(g.game_date).dt.normalize()
    f = features.copy()
    f['date'] = pd.to_datetime(f.canonical_game_id.map(dates)).dt.normalize()
    if f.date.isna().any() or not f.date.eq(pd.to_datetime(f.game_date).dt.normalize()).all():
        raise ValueError('Feature/game date mismatch')
    counts = f.groupby(['canonical_team_id', 'date']).size().sort_index()
    prior = counts.groupby(level=0).cumsum() - counts
    keys = pd.MultiIndex.from_frame(f[['canonical_team_id', 'date']])
    expected = prior.reindex(keys).to_numpy()
    if not f.history_games.eq(expected).all():
        raise ValueError('Prior-game count mismatch')
    # Validate rolling-window counts and performance statistics.
    for w in (5, 10, 20):
        count_col = f"last{w}_games"

        # Game counts are available before the window is complete.
        if count_col in f:
            expected_count = f["history_games"].clip(upper=w)
            invalid = f[count_col].ne(expected_count).fillna(True)

            if invalid.any():
                raise ValueError(
                    f"Invalid {count_col}: {invalid.sum()} rows"
                )

        # Performance statistics require a complete window.
        stat_cols = [
            c for c in f.columns
            if c.startswith(f"last{w}_") and c != count_col
        ]

        early = f.loc[f["history_games"] < w, stat_cols]
        violations = early.notna().sum()
        violations = violations[violations > 0]

        if not violations.empty:
            raise ValueError(
                f"Premature rolling window {w}: "
                f"{violations.to_dict()}"
            )


def prepare(cache=CACHE):
    import pandas as pd
    xs, ys, sources = [], [], {}
    for season in SEASONS:
        folder = cache / season
        g, f = read_season(folder, season)
        audit_timing(g, f)
        x, y = build_season(g, f, season)
        if xs and list(x.columns) != list(xs[0].columns):
            raise ValueError('Feature schema changed across seasons')
        xs.append(x); ys.append(y)
        sources[season] = hashlib.sha256((folder / 'manifest.json').read_bytes()).hexdigest()
    x, y = pd.concat(xs), pd.concat(ys)
    if not x.index.is_unique or not x.index.equals(y.index):
        raise ValueError('Invalid game identity')
    order = y.sort_values(['game_date', 'season'], kind='stable').index
    x, y = x.loc[order], y.loc[order]
    if x.columns.intersection(y.columns).size:
        raise ValueError('Target column collision')
    split = {s: {'train': len(t), 'validation': len(v)} for s,t,v in folds(y)}
    return x, y, {'feature_version': VERSION, 'sources': sources, 'folds': split,
                  'locked_season': LOCKED, 'rows': len(y), 'columns': list(x.columns),
                  'timing_audit': 'calendar and warmup checks; not independent source replay'}


def export(destination, cache=CACHE):
    destination = Path(destination)
    if destination.exists():
        raise FileExistsError(destination)
    x, y, manifest = prepare(cache)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination.parent) as tmp:
        stage = Path(tmp) / 'dataset'; stage.mkdir()
        for name, frame in [('predictors', x), ('labels', y)]:
            path = stage / (name + '.parquet')
            frame.to_parquet(path, engine='pyarrow')
            manifest[name + '_sha256'] = hashlib.sha256(path.read_bytes()).hexdigest()
        (stage / 'manifest.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')
        stage.rename(destination)
    return manifest


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=CACHE.parent / 'development-v1')
    args = parser.parse_args()
    print(json.dumps(export(args.output), indent=2))

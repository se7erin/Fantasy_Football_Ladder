"""Offline fixture forecasts and rolling season evaluation. Run with python -m ladderlab.forecast."""
import contextlib
import io
import json
import tempfile
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor

from . import features, fixture_context, panel, paths, snapshot_current, v5rules

SIGNALS = [
    'price_g', 'mins_last', 'starts_3', 'mins_3', 'mins_6', 'mins_pg_season',
    'start_share_season', 'pts_3', 'ppg_season', 'gws_season', 'xgi90_6',
    'xgi90_season', 'xg90_season', 'xgc90_season', 'bps90_season', 'saves90_season',
    'xg_3', 'xa_3', 'team_xg_pg', 'team_xgc_pg', 'tin_pct', 'tout_pct', 'own_all',
]
OUTCOMES = ['pts', 'minutes', 'starts', 'goals', 'assists', 'cs', 'bonus']
KEY = ['season', 'element', 'g']
OUTPUT = Path(paths.TABLES)


def expand(rows, schedule, horizon=3):
    fixtures = fixture_context.matches(rows.season.iloc[0], schedule, horizon)
    return rows.merge(fixtures, on=['season', 'team_g', 'g'], how='inner')


def training_rows(rows, horizon=3):
    # Past realized fixtures define the observations, including doubles. A missing
    # appearance for an otherwise eligible player contributes zero points.
    actual = panel.fixture_rows(rows.season.iloc[0])
    observed = actual[['element', 'fixture', *OUTCOMES]]
    games = expand(rows, 'final', horizon).merge(observed, on=['element', 'fixture'], how='left', validate='m:1')
    games[OUTCOMES] = games[OUTCOMES].fillna(0)
    return games


def matrix(games):
    cols = SIGNALS + ['lead'] + sorted(c for c in games if c.startswith('fx_'))
    frame = games[cols].copy()
    for pos in ('GKP', 'DEF', 'MID', 'FWD'):
        frame[pos] = games.pos.eq(pos).astype(int)
    return frame


def fit(games):
    # Scale minutes into appearance-point units so it cannot dominate the split loss.
    targets = games[OUTCOMES].copy()
    targets['minutes'] /= 45
    forest = RandomForestRegressor(n_estimators=40, min_samples_leaf=70, max_features=0.65,
                                   max_depth=12, bootstrap=False, random_state=217, n_jobs=2)
    return forest.fit(matrix(games), targets)


def predict(model, games):
    outputs = pd.DataFrame(model.predict(matrix(games)), columns=OUTCOMES, index=games.index)
    outputs['minutes'] *= 45
    return pd.concat([games[KEY + ['fixture', 'lead']], outputs], axis=1)


def simulate(model, train, games, draws=2000):
    """Draw historical player-match outcomes from the fitted leaves, independently per fixture."""
    rng = np.random.default_rng(217)
    samples = np.zeros((games.element.nunique(), draws))
    ids, players = pd.factorize(games.element, sort=True)
    x_train, x_games = matrix(train), matrix(games)
    points = train.pts.to_numpy()
    for tree, columns in zip(model.estimators_, np.array_split(np.arange(draws), len(model.estimators_))):
        leaves = tree.apply(x_train.to_numpy(dtype=np.float32))
        order = leaves.argsort()
        sorted_leaves = leaves[order]
        targets = tree.apply(x_games.to_numpy(dtype=np.float32))
        low = sorted_leaves.searchsorted(targets)
        high = sorted_leaves.searchsorted(targets, side='right')
        chosen = rng.integers(low[:, None], high[:, None], size=(len(ids), len(columns)))
        np.add.at(samples, (ids[:, None], columns), points[order[chosen]])
    return pd.DataFrame({'element': players, 'p10': np.quantile(samples, .1, axis=1),
                         'p90': np.quantile(samples, .9, axis=1), 'prob_15_plus': (samples >= 15).mean(axis=1)})


def evaluate(rows, model):
    results = rows[KEY + ['pos', 'starts_3', 'pts_next3']].copy().set_index(KEY)
    results['v5'] = [v5rules.level(row)[0] / 10 for row in rows.to_dict('records')]
    results['season_ppg'] = rows.ppg_season.to_numpy() * 3
    for schedule in ('original', 'final'):
        pred = predict(model, expand(rows, schedule))
        results[schedule] = pred.groupby(KEY).pts.sum().reindex(results.index, fill_value=0)
    return results.reset_index()


def metrics(results, methods=('v5', 'season_ppg', 'original', 'final')):
    records = []
    for season, group in results.groupby('season'):
        for cohort, rows in [('all', group), ('starters', group[group.starts_3 >= 2])]:
            for method in methods:
                err = rows[method] - rows.pts_next3
                ranks = rows.groupby(['g', 'pos'])[[method, 'pts_next3']].rank()
                correlations = [part[method].corr(part.pts_next3) for _, part in
                                ranks.groupby([rows.g, rows.pos]) if part.nunique().min() > 1]
                records.append(dict(season=season, cohort=cohort, model=method, rows=len(rows),
                                    mae=err.abs().mean(), rmse=np.sqrt((err ** 2).mean()), bias=err.mean(),
                                    rank=np.mean(correlations)))
    return pd.DataFrame(records)


@contextlib.contextmanager
def current_snapshot():
    # Redirect every snapshot write to a disposable directory. Keep the frozen study intact.
    with tempfile.TemporaryDirectory() as temp, patch.object(paths, 'CURRENT', temp):
        with contextlib.redirect_stdout(io.StringIO()):
            snapshot_current.main()
        manifest = json.loads((Path(temp) / 'MANIFEST.json').read_text())
        live_path = Path(paths.APP_VAR) / 'seasons' / paths.CURRENT_SEASON / 'live.json'
        live = json.loads(live_path.read_text())
        if live['fetched_at'] != manifest['live_json']['fetched_at']:
            raise ValueError('App data changed during the snapshot. Retry after the refresh.')
        rows, info = features.build_rows(paths.CURRENT_SEASON)
        latest = rows[rows.g == info['meta']['last']].copy()
        if latest.empty:
            raise ValueError('No current decision rows. Refresh the live app after the gameweek finishes.')
        if live['decision_gw'] != info['meta']['last'] + 1 or live['decision_gw'] > 36:
            raise ValueError('A full three-gameweek forecast requires three upcoming gameweeks.')
        confirmed = rows[(rows.g >= features.EVAL_FROM) & rows.pts_next3.notna() & rows.win_provisional3.eq(False)]
        yield live, confirmed, latest


def current(train, model):
    with current_snapshot() as (live, confirmed, latest):
        games = expand(latest, 'final')
        pred = predict(model, games)
        totals = pred.groupby('element')[OUTCOMES].sum()
        table = latest[['element', 'player', 'pos', 'g']].join(totals, on='element')
        table = table.merge(simulate(model, train, games), how='left', on='element')
        table['decision_gw'] = table.pop('g') + 1
        reference = pd.DataFrame(live['datasets']['players']['rows'])
        reference = reference[['id', 'team', 'level', 'avail', 'v5_ruled_out']].rename(
            columns={'id': 'element', 'level': 'v5', 'v5_ruled_out': 'excluded_by_planner'})
        table = table.merge(reference, on='element', how='left', validate='1:1')
        if table.excluded_by_planner.isna().any():
            raise ValueError('App player list differs from the cached forecast inputs.')
        table['fetched_at'] = live['fetched_at']
        table['provisional'] = live['results_provisional']
        table['season'] = paths.CURRENT_SEASON
        table = table.sort_values(['excluded_by_planner', 'pts'], ascending=[True, False])
        table.to_csv(OUTPUT / 'forecast_players.csv', index=False, float_format='%.3f')
        # First saved forecast per deadline is the prospective record. Refreshes only update the working copy.
        archive = OUTPUT / f"forecast_{paths.CURRENT_SEASON}_gw{live['decision_gw']}.csv"
        if not archive.exists():
            table.to_csv(archive, mode='x', index=False, float_format='%.3f')
        pred.to_csv(OUTPUT / 'forecast_matches.csv', index=False, float_format='%.3f')
        return evaluate(confirmed, model)


def historical_rows():
    datasets = [pd.read_csv(Path(paths.PROCESSED) / f'decision_rows{suffix}.csv.gz', low_memory=False)
                for suffix in ('_fresh', '')]
    data = pd.concat(datasets, ignore_index=True)
    data = data[data.pts_next3.notna() & data.g.ge(data.season.map(features.EVAL_FROM_SEASON).fillna(features.EVAL_FROM))]
    return data[data.season.isin(paths.VAASTAV_SEASONS)]


def main():
    data = historical_rows()
    train, scores = [], []
    for season in paths.VAASTAV_SEASONS:
        rows = data[data.season == season]
        if len(train) >= 2:
            model = fit(pd.concat(train, ignore_index=True))
            scores.append(evaluate(rows, model))
        train.append(training_rows(rows))
    history = pd.concat(train, ignore_index=True)
    model = fit(history)
    scores.append(current(history, model))
    summary = metrics(pd.concat(scores, ignore_index=True))
    summary.to_csv(OUTPUT / 'forecast_backtest.csv', index=False, float_format='%.5f')
    print(summary.round(3).to_string(index=False))


if __name__ == '__main__':
    main()

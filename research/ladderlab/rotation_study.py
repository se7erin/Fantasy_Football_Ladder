"""Rolling rotation study. Run from research with python -m ladderlab.rotation_study."""
import argparse
from pathlib import Path
from tempfile import NamedTemporaryFile

import pandas as pd

from . import forecast, panel, paths, rotation, transfer_metrics, v5rules
from .forecast import KEY, OUTPUT

METHODS = ['v5', 'fixture', 'rotation', 'blend']


def score_minutes(games):
    """Evaluate only matches actually played in the forecast lead, with recorded player rows."""
    season = games.season.iloc[0]
    actual = panel.fixture_rows(season)[['element', 'fixture', 'round', 'minutes', 'starts']]
    matched = games.merge(actual, on=['element', 'fixture'], validate='m:1')
    matched = matched[matched['round'] == matched.g + matched.lead]
    records = []
    for horizon, group in matched.groupby('lead'):
        played = group.minutes.ge(60).astype(float)
        records.append(dict(season=season, lead=horizon, rows=len(group),
                            start_brier=((group.start_prob - group.starts) ** 2).mean(),
                            season_start_brier=((group.start_share_season - group.starts) ** 2).mean(),
                            play60_brier=((group.play60_prob - played) ** 2).mean(),
                            minutes_mae=(group.projected_minutes - group.minutes).abs().mean(),
                            recent_minutes_mae=(group.mins_3 * 3 / group.n_fix_3 - group.minutes).abs().mean()))
    return pd.DataFrame(records)


def save_current(live, latest, games):
    players = pd.DataFrame(live['datasets']['players']['rows']).rename(columns={'id': 'element', 'level': 'v5'})
    totals = games.groupby('element').agg(rotation=('rot_points', 'sum'), minutes=('projected_minutes', 'sum'),
                                          expected_starts=('start_prob', 'sum'), fixtures=('fixture', 'size'))
    # Next match, even if there is a blank next week. Keep the lead explicit.
    first = games.sort_values(['lead', 'fixture']).drop_duplicates('element').set_index('element')
    table = players[players.element.isin(latest.element)][
        ['element', 'player', 'team', 'pos', 'price', 'avail', 'v5_ruled_out', 'v5']].copy()
    table = table.join(totals, on='element').join(first[['lead', 'start_prob', 'play60_prob']], on='element')
    table['blend'] = (table.v5 + table.rotation) / 2
    table['decision_gw'] = live['decision_gw']
    table['fetched_at'] = live['fetched_at']
    table['provisional'] = live['results_provisional']
    table['season'] = live['season']
    table = table.sort_values(['v5_ruled_out', 'blend'], ascending=[True, False])
    with NamedTemporaryFile(mode='w', dir=OUTPUT, encoding='utf-8', delete=False) as stream:
        temp = Path(stream.name)
        try:
            table.to_csv(stream, index=False, float_format='%.4f')
            stream.close()
            temp.replace(OUTPUT / 'rotation_players.csv')
        finally:
            temp.unlink(missing_ok=True)
    archive = OUTPUT / f"rotation_{live['season']}_gw{live['decision_gw']}.csv"
    if not archive.exists():
        table.to_csv(archive, mode='x', index=False, float_format='%.4f')


def fold(train, rows, live=None, latest=None):
    games = forecast.expand(rows, 'original')
    if latest is not None:
        games = pd.concat([games, forecast.expand(latest, 'final')], ignore_index=True)
    # Keep historical outcomes out of both prediction interfaces.
    inputs = games.drop(columns=forecast.features.TARGET_COLS, errors='ignore')
    predictions = rotation.fit_predict(train, inputs)
    if not predictions.index.equals(games.index) or predictions.isna().any().any():
        raise ValueError('Missing or misaligned rotation forecasts')
    games = games.join(predictions)
    if latest is not None:
        current = games.g.eq(live['results_through'])
        save_current(live, latest, games[current])
        games = games[~current]
    model = forecast.fit(train)
    fixture = forecast.predict(model, games)
    scores = rows[KEY + ['starts_3', 'pos', 'price_g', 'pts_next3']].set_index(KEY)
    scores['v5'] = [v5rules.level(row)[0] / 10 for row in rows.to_dict('records')]
    scores['fixture'] = fixture.groupby(KEY).pts.sum().reindex(scores.index, fill_value=0)
    scores['rotation'] = games.groupby(KEY).rot_points.sum().reindex(scores.index, fill_value=0)
    scores['blend'] = (scores.v5 + scores.rotation) / 2
    return scores.reset_index(), score_minutes(games)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--current-only', action='store_true', help='Update the live comparison without historical evaluation')
    args = parser.parse_args()
    data = forecast.historical_rows()
    training, folds = [], []
    for season in paths.VAASTAV_SEASONS:
        rows = data[data.season == season]
        if not args.current_only and len(training) >= 2:
            folds.append(fold(pd.concat(training, ignore_index=True), rows))
        training.append(forecast.training_rows(rows))
    with forecast.current_snapshot() as (live, confirmed, latest):
        train = pd.concat(training, ignore_index=True)
        if args.current_only:
            games = forecast.expand(latest, 'final')
            predictions = rotation.fit_predict(train, games)
            save_current(live, latest, games.join(predictions))
            return
        folds.append(fold(train, confirmed, live, latest))
    results = pd.concat([scores for scores, _ in folds], ignore_index=True)
    minutes = pd.concat([metrics for _, metrics in folds], ignore_index=True)
    tables = {'ranking': forecast.metrics(results, METHODS), 'minutes': minutes,
              'replacements': transfer_metrics.compare(results, METHODS)}
    for name, table in tables.items():
        table.to_csv(OUTPUT / f'rotation_{name}.csv', index=False, float_format='%.6f')
        print(table.round(4).to_string(index=False))


if __name__ == '__main__':
    main()

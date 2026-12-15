"""Point-in-time rolling replay data for the 2025-26 rotation study.

This module deliberately does not use decision_rows: those rows can disappear
when the player has no later history record. Blank gameweeks are padded with
zero-stat rows and metadata is carried forward only. The production decision
builder runs in decision-only mode, so forecasts do not depend on a next-week
player-history record. Forecasting is fitted once on 2022-23 through 2024-25
and predicted in one batch for the replay.
"""

import numpy as np
import pandas as pd
from unittest.mock import patch

from . import features, fixture_context, forecast, panel, rotation


REPLAY_SEASON = '2025-26'
TRAIN_SEASONS = ('2022-23', '2023-24', '2024-25')
MAX_GW = 32


def _pad_player_gw(fixture_rows, through_gw):
    """Dense point-in-time player-week panel, with no future values filled backward."""
    pgw = panel.player_gw(fixture_rows)
    pgw = pgw[pgw['round'] <= through_gw].copy()
    if pgw.empty:
        return pgw

    records = []
    stats = list(panel.SUM_COLS)
    metadata = ('name', 'pos', 'team', 'value', 'selected')
    transfers = ('t_in', 't_out', 't_bal')
    others = ('opp', 'home', 'kickoff')
    for element, group in pgw.groupby('element', sort=False):
        group = group.sort_values('round').set_index('round')
        season = str(group.season.iloc[-1])
        latest = {}
        first_known = int(group.index.min())
        for gw in range(first_known, through_gw + 1):
            if gw in group.index:
                row = group.loc[gw]
                if isinstance(row, pd.DataFrame):
                    row = row.iloc[-1]
                rec = row.to_dict()
                rec['season'], rec['element'], rec['round'] = season, element, gw
                for col in metadata:
                    if col in rec and pd.notna(rec[col]):
                        latest[col] = rec[col]
                records.append(rec)
                continue

            # A player blank or absent in this week remains in the information
            # set: stats and fixture count are zero; metadata carries forward.
            rec = dict(latest)
            rec.update({'season': season, 'element': element, 'round': gw,
                        'n_fix': 0, 'opp': np.nan, 'home': False, 'kickoff': ''})
            rec.update({c: 0.0 for c in stats})
            rec.update({c: 0.0 for c in transfers})
            records.append(rec)

    dense = pd.DataFrame.from_records(records)
    # Keep the schema panel.player_gw normally returns; feature builders use
    # these columns and ignore optional fields absent from a given source.
    for col in (*stats, *metadata, *transfers, *others):
        if col not in dense:
            dense[col] = np.nan
    return dense


def _training():
    historical = forecast.historical_rows()
    historical = historical[historical.season.isin(TRAIN_SEASONS)]
    parts = [forecast.training_rows(historical[historical.season == season], horizon=6)
             for season in TRAIN_SEASONS]
    train = pd.concat(parts, ignore_index=True)
    if train.empty:
        raise ValueError('No historical rotation training rows are available')
    return train


def _replay(season=REPLAY_SEASON, last=MAX_GW):
    raw = panel.fixture_rows(season)
    fixtures = panel.fixtures(season)
    done = fixtures[fixtures.done.astype(bool) & fixtures.event.notna()]
    if done.empty:
        raise ValueError(f'No completed gameweeks in {season}')
    last_done = int(done.event.max())
    last_g = min(last, last_done)
    padded = _pad_player_gw(raw, int(fixtures.event.max()))

    def dense_panel(_rows):
        return padded

    # The point-in-time builder uses h[g] as its price/team placeholder and
    # never demands an observed g+1 player-history row. Rows from all later
    # rounds remain inaccessible to the builder's g-bounded feature formulas.
    with patch.object(panel, 'player_gw', dense_panel), \
            patch.object(features, 'zero_minute_rule', lambda _season: (lambda _i, _gw, _own, _sel: True)):
        built, _ = features.build_rows(season, raw, fixtures, targets=False, decision_only=True)
    built = built[built.g.between(6, last_g)].copy()
    if built.empty:
        raise ValueError('No point-in-time replay rows were built')
    return raw, built


def weeks(season=REPLAY_SEASON, schedule='original', train=None, *, include_run_in=False, use_price=True):
    """Yield ``(g, players, points, actual)`` for replay weeks 6 through 32.
    With include_run_in, continue to 37 with zero forecasts beyond GW38.

    ``players`` has one row per player known by g and columns ``element``,
    ``player``, ``pos``, ``team``, ``price`` (GBP millions). ``points`` is a
    float ndarray shaped ``(6, len(players))`` containing summed rotation
    forecasts by lead gameweek. ``actual`` is next-week points for the same
    players, with a blank/no appearance scored as zero.
    """
    last = 37 if include_run_in else MAX_GW
    raw, rows = _replay(season, last)
    if train is None:
        if season != REPLAY_SEASON:
            raise ValueError('Provide historical training rows for alternative seasons')
        train = _training()
    if not (train.season < season).all():
        raise ValueError('Training must precede the replay season')

    games = rows.assign(team_g=rows['team_g'].astype(int))
    future = fixture_context.matches(season, schedule, horizon=6, include_run_in=include_run_in)
    expanded = games.merge(future, on=['season', 'team_g', 'g'], how='inner')
    if expanded.empty:
        raise ValueError('No future fixtures available for replay forecasts')
    predictions = rotation.fit_predict(train, expanded, use_price=use_price)
    expanded = expanded.join(predictions)
    totals = expanded.groupby(['g', 'element', 'lead'], as_index=False).rot_points.sum()
    actual_next = (raw[raw['round'].between(1, last + 1)]
                   .groupby(['element', 'round'], as_index=False).pts.sum())

    for g in sorted(rows.g.unique()):
        cohort = rows[rows.g == g].sort_values('element').reset_index(drop=True)
        ids = cohort.element.to_numpy()
        matrix = np.zeros((6, len(cohort)), dtype=float)
        forecast_week = totals[totals.g == g]
        if len(forecast_week):
            col = {int(e): j for j, e in enumerate(ids)}
            for item in forecast_week.itertuples(index=False):
                j = col.get(int(item.element))
                lead = int(item.lead)
                if j is not None and 1 <= lead <= 6:
                    matrix[lead - 1, j] = float(item.rot_points)

        actual_week = actual_next[actual_next['round'] == g + 1].set_index('element').pts
        actual = np.asarray([float(actual_week.get(element, 0.0)) for element in ids], dtype=float)
        players = pd.DataFrame({'element': ids,
                                'player': cohort.player.to_numpy(),
                                'pos': cohort.pos.to_numpy(),
                                'team': cohort.team_g.to_numpy(),
                                'price': pd.to_numeric(cohort.price_g, errors='coerce').to_numpy(float)})
        # Also retain last-known prices/clubs when the feature window has no
        # fresh value; these were forward-filled from rows dated no later than g.
        yield int(g), players.reset_index(drop=True), matrix, actual


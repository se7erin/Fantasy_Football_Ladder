"""Retrospective same-position transfer comparison for rolling forecasts.

For each regular-starter decision row, this compares his realized next-three
points with the realized points of the model's highest-forecast other regular
starter at the same position, priced from £1.0m below him through his price.
The candidate pool is held fixed across methods by requiring every supplied
prediction to be finite before any method is evaluated.

``mean_gain`` and ``win_rate`` describe the best predicted move at every
eligible decision, even when the forecast margin is small. ``policy_mean_gain``
assumes a move only when that margin is greater than 1 point; ``move_rate`` is
the fraction of eligible decisions on which that policy moves. A held decision
contributes zero to policy_mean_gain.

This is a player-level counterfactual, not a manager simulation. It omits
budget/team limits, free transfers, hits, captaincy, formation, and correlated
changes in ownership or prices. ``price_g`` must be the price known at the
decision. Outcomes are retrospective and are not valid inputs to a forecast.
"""

import numpy as np
import pandas as pd


REQUIRED = ('season', 'g', 'element', 'pos', 'price_g', 'starts_3', 'pts_next3')
RESULT_COLUMNS = ('season', 'model', 'decisions', 'mean_points', 'mean_gain',
                  'win_rate', 'policy_mean_gain', 'move_rate')


def compare(rows, methods):
    """Compare prediction columns on identical eligible outgoing/candidate rows.

    Args:
        rows: DataFrame with REQUIRED columns and one column per method.
        methods: Iterable of prediction column names; larger predictions rank
            higher. Predictions must be next-three-point forecasts.

    Returns:
        DataFrame with one row per season and method. ``mean_points`` is the
        actual next-three points of the chosen replacement; ``mean_gain`` is
        replacement minus outgoing actual points. See module docstring for the
        thresholded policy metrics.
    """
    methods = list(methods)
    if not methods:
        raise ValueError('methods must contain at least one prediction column')
    missing = [c for c in (*REQUIRED, *methods) if c not in rows.columns]
    if missing:
        raise ValueError(f'missing required columns: {missing}')

    d = rows.loc[:, list(dict.fromkeys((*REQUIRED, *methods)))].copy()
    for c in ('g', 'price_g', 'starts_3', 'pts_next3', *methods):
        d[c] = pd.to_numeric(d[c], errors='coerce')
    # Common complete-case population ensures every method gets precisely the
    # same outgoing rows and replacement candidate groups.
    valid = (d.starts_3.ge(2) & d.price_g.notna() & d.pts_next3.notna()
             & np.isfinite(d.price_g) & np.isfinite(d.pts_next3))
    for method in methods:
        valid &= d[method].notna() & np.isfinite(d[method])
    d = d.loc[valid].copy()
    if d.empty:
        return pd.DataFrame(columns=RESULT_COLUMNS)

    records = []
    for (season, _, _), group in d.groupby(['season', 'g', 'pos'], sort=False):
        prices = np.rint(group.price_g.to_numpy(float) * 10)
        actual = group.pts_next3.to_numpy(float)
        elements = group.element.to_numpy()
        # Rows are outgoing players, columns are possible replacements.
        savings = prices[:, None] - prices
        eligible = (savings >= 0) & (savings <= 10) & (elements[:, None] != elements)
        outgoing = np.flatnonzero(eligible.any(axis=1))
        if not len(outgoing):
            continue
        for method in methods:
            pred = group[method].to_numpy(float)
            order = np.lexsort((elements, prices, -pred))
            chosen = order[eligible[outgoing][:, order].argmax(axis=1)]
            gains = actual[chosen] - actual[outgoing]
            moved = pred[chosen] - pred[outgoing] > 1.0
            records.append(pd.DataFrame({
                'season': season, 'model': method, 'decisions': 1,
                'mean_points': actual[chosen], 'mean_gain': gains,
                'win_rate': gains > 0, 'policy_mean_gain': np.where(moved, gains, 0.0),
                'move_rate': moved,
            }))
    if not records:
        return pd.DataFrame(columns=RESULT_COLUMNS)
    aggregates = {name: 'mean' for name in RESULT_COLUMNS[3:]}
    return pd.concat(records).groupby(['season', 'model'], as_index=False).agg(
        {'decisions': 'sum', **aggregates})

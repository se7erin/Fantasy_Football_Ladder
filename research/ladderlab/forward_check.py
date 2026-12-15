"""Evaluate the frozen GW16 forecasts offline against completed official event files."""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from .forecast import OUTPUT

FROZEN = OUTPUT / 'gw16_forecasts.csv'
MODELS = ('rotation', 'unpriced', 'components', 'components_unpriced', 'consensus',
          'standalone', 'penalty_proxy', 'returns', 'scoreline', 'season_minutes')


def score(forecasts, events):
    """Score one week or the cumulative window. Do not discard zero-minute players."""
    weeks = sorted(events)
    if weeks not in ([16], [16, 17, 18]):
        raise ValueError('Supply GW16 alone or all of GW16–18')
    data = forecasts[forecasts.gw.isin(weeks)]
    if data.duplicated(['gw', 'element']).any() or not data.groupby('element').size().eq(len(weeks)).all():
        raise ValueError('Unmatched forecast rows')
    projected = data.groupby('element')[list(MODELS)].sum()
    actual = pd.Series(0., index=projected.index)
    for gw, event in events.items():
        scores = {e['id']: e['stats']['total_points'] for e in event['elements']}
        if not set(projected.index).issubset(scores):
            raise ValueError(f'Missing players in GW{gw}, check the event file')
        actual += pd.Series(scores).reindex(projected.index)
    eligible = data[data.gw == 16].set_index('element').eligible
    rows = []
    for group, ids in [('all', projected.index), ('regular', eligible[eligible].index)]:
        for name in MODELS:
            xp = projected.loc[ids, name]
            diff = xp - actual.loc[ids]
            top = xp.nlargest(10).index
            rows.append(dict(cohort=group, model=name, players=len(ids), mae=diff.abs().mean(),
                             rmse=np.sqrt((diff**2).mean()), bias=diff.mean(),
                             top10_actual=actual.loc[top].mean(), first_pick=xp.idxmax(),
                             first_actual=actual.loc[xp.idxmax()]))
    return pd.DataFrame(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path, help='Folder containing finished gw16.json etc.')
    parser.add_argument('--through', type=int, choices=(16, 18), default=16)
    args = parser.parse_args()
    events = {gw: json.loads((args.directory / f'gw{gw}.json').read_text())
              for gw in range(16, args.through + 1)}
    print(score(pd.read_csv(FROZEN), events).round(3).to_string(index=False))


if __name__ == '__main__':
    main()

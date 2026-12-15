"""Second exploratory group. Reuse identical rules for starts, chips and scoring."""
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd

from .duel import Account, ROOT, read, snapshot
from .duel_full import replay, weeks
from .duel_candidates import inputs, chip_plan
from .duel_forecasts import history
from .paths import VAASTAV

SIGNALS = ('minutes', 'defence', 'previous', 'buys', 'sales', 'net', 'recent_xgi', 'season')


def apply_signal(data, raw, key):
    previous = pd.read_csv(Path(VAASTAV) / '2025-26' / 'players_raw.csv').set_index('code')
    codes = {e['id']:e['code'] for e in snapshot(6)['elements']}
    result = []
    for week in data:
        d, g = week.players, week.gw
        h = raw[raw['round'] < g]
        recent = h[h['round'] >= g-3]
        def avg(part, col):
            return part.groupby('element')[col].mean().reindex(d.index, fill_value=0).to_numpy()
        share = avg(recent, 'minutes')/90
        x = week.x.copy()
        if key == 'minutes':
            x *= .5 + .5 * share
        elif key == 'defence':
            dc = recent.dc.ge(recent.pos.map({'GKP':999, 'DEF':10, 'MID':12, 'FWD':12}))
            x += avg(recent.assign(hit=dc.astype(float)), 'hit') * (x>0)
        elif key == 'previous':
            prior = previous.reindex([codes.get(i) for i in d.index])
            ppg = prior.total_points.to_numpy() / (prior.minutes.to_numpy()/90 + 5)
            weight = np.minimum(1, prior.minutes.fillna(0).to_numpy()/900)*5/(g+4)
            x = x*(1-weight)+weight*np.nan_to_num(ppg)*share*(x>0)
        elif key == 'recent_xgi':
            rate = avg(recent,'xgi') * 4
            x = x*.75 + .25 * (rate+3*share)*(x>0)
        elif key == 'season':
            x = x*.5 + .5*avg(h,'pts')*(x>0)
        else:
            if g < 6:
                early = raw[raw['round']==g].set_index('element').reindex(d.index)
                incoming, outgoing = early.t_in, early.t_out
            else:
                incoming, outgoing = d.transfers_in_event, d.transfers_out_event
            change = {'buys':incoming, 'sales':-outgoing, 'net':incoming-outgoing}[key]
            x += (change.to_numpy()/max(change.abs().max(), 1))*2*(x>0)
            x = np.maximum(0,x)
        result.append(replace(week, x=x))
    return result


def main():
    data, raw = weeks(), history()[0]
    rows = []
    for k in SIGNALS:
        adjusted = apply_signal(data, raw, k)
        for captain in ('anchor','model'):
            frames = inputs(adjusted,'anchor') if captain == 'anchor' else adjusted
            scores = replay(frames, [Account({},1000,1)], independent=True, chips=chip_plan())
            rows.append(scores.assign(model=k, schedule=captain))
            print('RESULT', k, captain, scores.points.sum(), scores.delta.sum(), flush=True)
    pd.concat(rows, ignore_index=True).to_csv(ROOT / 'full_signals.csv', index=False)


if __name__ == '__main__':
    main()

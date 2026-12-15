"""Exploratory comparisons on the full window. See DUEL.md for selection caveats."""
from dataclasses import replace

import numpy as np
import pandas as pd

from .duel import Account, ROOT, read
from .duel_full import replay, weeks

CANDIDATES = ('anchor', 'save1', 'save2', 'crowd', 'prior', 'form')


def chip_plan():
    # Prioritize a home fixture against a promoted side for the premium forward
    # after the first five weeks. Rebuild after six observations, then boost.
    matches = read('fixtures6')
    promoted = {7, 11, 12}
    next_home = min(m['event'] for m in matches if m['team_h'] == 15
                    and m['team_a'] in promoted and m['event'] >= 6)
    wc = 7 if next_home != 7 else 8
    boost = wc + (2 if next_home == wc+1 else 1)
    return {next_home: '3xc', wc: 'wildcard', boost: 'bboost'}


def inputs(data, model):
    early = pd.read_csv(ROOT / 'merged.csv', low_memory=False)
    result = []
    for week in data:
        g, d = week.gw, week.players
        x = week.x.copy()
        if model == 'crowd':
            if g < 6:
                owners = early[early.GW == g].set_index('element').selected.reindex(d.index)
                share = 15 * owners / owners.sum()
            else:
                share = d.selected_by_percent.astype(float) / 100
            x += 2 * share.to_numpy() * (x > 0)
        if model == 'prior':
            # A price-based prior fading with each observed week.
            weight = 4/(g-1+4)
            prior = np.clip(1.5 + .4 * d.now_cost.to_numpy()/10, 3, 7)
            x = (1-weight)*x + weight*prior*(x>0)
        if model == 'form':
            points = []
            for earlier in range(max(1,g-5), g):
                stats = read(f'gw{earlier}')['elements']
                points.append(pd.Series({e['id']:e['stats']['total_points'] for e in stats})
                              .reindex(d.index, fill_value=0).to_numpy())
            x = .5*x + .5*np.mean(points, axis=0)*(x>0)
        # Force the leading premium forward into both the squad and captain slot
        # when available. This constant is not an expected-points estimate.
        forward = d[d.pos == 'FWD'].now_cost.idxmax()
        if d.at[forward, 'availability'] == 1 and x[0,d.index.get_loc(forward)] > 0:
            x[:,d.index.get_loc(forward)] += 100
        result.append(replace(week, x=x))
    return result


def main():
    data = weeks()
    rows = []
    for model in CANDIDATES:
        frames = inputs(data, model)
        credit = {'save1':1., 'save2':2.}.get(model, 0.)
        for name, chips in [('own', chip_plan()), ('matched', None)]:
            scores = replay(frames, [Account({}, 1000, 1)], independent=True, credit=credit, chips=chips)
            rows.append(scores.assign(model=model, schedule=name))
            print('RESULT', model, name, scores.points.sum(), scores.delta.sum(), flush=True)
    pd.concat(rows, ignore_index=True).to_csv(ROOT / 'full_candidates.csv', index=False)


if __name__ == '__main__':
    main()

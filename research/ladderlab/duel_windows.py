"""Vary forecast horizon and the fraction of expected bench points in squad selection."""
from dataclasses import replace

import pandas as pd

from .duel import Account, ROOT
from .duel_candidates import chip_plan, inputs
from .duel_forecasts import history
from .duel_form import apply_signal
from .duel_full import replay, weeks


def window(data, horizon, bench):
    result = []
    for week in data:
        x = week.x.copy()
        x[horizon:] = 0
        result.append(replace(week, x=x, bench_weight=bench))
    return result


def main():
    data = weeks()
    rows = []
    for model in ('recent_xgi', 'anchor'):
        frames = inputs(apply_signal(data, history()[0], model) if model != 'anchor' else data, 'anchor')
        for horizon in (1, 2, 3):
            for bench in (.01, .10, .33, .66):
                scores = replay(window(frames, horizon, bench), [Account({},1000,1)],
                                independent=True, chips=chip_plan())
                rows.append(scores.assign(model=model, horizon=horizon, bench_weight=bench))
                print('RESULT', model, horizon, bench, scores.points.sum(), scores.delta.sum(), flush=True)
    pd.concat(rows, ignore_index=True).to_csv(ROOT / 'full_windows.csv', index=False)


if __name__ == '__main__':
    main()

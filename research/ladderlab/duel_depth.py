"""Test bench investment and patience on the leading from-scratch forecast."""
from dataclasses import replace

import pandas as pd

from .duel import Account, ROOT
from .duel_forecasts import history
from .duel_full import replay, weeks
from .duel_timing import candidates, plan


def main():
    data = weeks()
    frames = candidates(data, history()[0], .25)
    rows = []
    for weight in (.1,.33,.66,1.):
        for credit in (0.,1.,2.):
            trial = [replace(w, bench_weight=weight) for w in frames]
            scores = replay(trial,[Account({},1000,1)],independent=True,chips=plan(8),credit=credit)
            rows.append(scores.assign(weight=weight, credit=credit))
            print('RESULT', weight, credit, scores.points.sum(), scores.delta.sum(), flush=True)
    pd.concat(rows,ignore_index=True).to_csv(ROOT/'full_depth.csv',index=False)


if __name__ == '__main__':
    main()

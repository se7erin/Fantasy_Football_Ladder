"""From-scratch timing sensitivity. Vary rebuild date and recent attacking weight."""
import pandas as pd

from .duel import Account, ROOT
from .duel_candidates import inputs, chip_plan
from .duel_forecasts import history
from .duel_form import apply_signal
from .duel_full import replay, weeks
from .duel_windows import window


def plan(observations):
    triple = next(g for g,name in chip_plan().items() if name=='3xc')
    wc = observations+1
    if wc == triple:
        wc += 1
    boost = wc + (2 if wc+1 == triple else 1)
    return {triple:'3xc', wc:'wildcard', boost:'bboost'}


def candidates(data, raw, weight):
    enhanced = apply_signal(data, raw, 'recent_xgi')
    for x, w in zip(data, enhanced, strict=True):
        w.x = x.x + (w.x-x.x)*(weight/.25)
    return window(inputs(enhanced, 'anchor'), 3, .33)


def main():
    data, raw = weeks(), history()[0]
    rows = []
    for w in (.25, .5, .75):
        frames = candidates(data, raw, w)
        for n in (4, 6, 8, 10, 12):
            scores = replay(frames,[Account({},1000,1)],independent=True,chips=plan(n))
            rows.append(scores.assign(weight=w, after=n))
            print('RESULT', w, n, scores.points.sum(), scores.delta.sum(), flush=True)
    pd.concat(rows, ignore_index=True).to_csv(ROOT / 'full_timing.csv', index=False)


if __name__ == '__main__':
    main()

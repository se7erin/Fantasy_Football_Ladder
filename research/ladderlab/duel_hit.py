"""Spend Free Hit only when the projected one-week XI gain clears a threshold."""
import pandas as pd

from .duel import Account, ROOT, choose
from .duel_forecasts import history
from .duel_full import replay, weeks
from .duel_timing import candidates, plan
from .stochastic import value


def opportunity(frames, chips, thresholds, after_boost):
    state = Account({}, 1000, 1)
    result = dict.fromkeys(thresholds)
    for w in frames:
        d, g, x = w.players, w.gw, w.x
        chip = chips.get(g)
        ids, after, _ = choose(d, x, state, 'wildcard' if g==3 else chip, bench_weight=w.bench_weight)
        if g>3 and not chip and (not after_boost or g>max(chips)):
            temporary, _, _ = choose(d, x, state, 'freehit', bench_weight=.01)
            def score(players):
                slots = d.index.get_indexer(players)
                scores = x[0,slots].copy()
                scores[scores>90] -= 100
                return value(scores[None], d.pos.to_numpy()[slots])[0]
            gain = score(temporary) - score(ids)
            for k in result:
                if gain >= k and result[k] is None:
                    result[k] = g
        state = after
    return result


def main():
    data, raw = weeks(), history()[0]
    result = []
    for n in (8, 6):
        frames = candidates(data, raw, .25)
        chips = plan(n)
        tried = {}
        for late in (True, False):
            for threshold, date in opportunity(frames, chips, [4,8,12], late).items():
                if date not in tried:
                    schedule = chips.copy()
                    if date:
                        schedule[date] = 'freehit'
                    trial = [w if w.gw!=date else type(w)(w.gw,w.players,w.x,.01) for w in frames]
                    tried[date] = replay(trial,[Account({},1000,1)],independent=True,chips=schedule)
                scores = tried[date]
                result.append(scores.assign(after=n,late=late,threshold=threshold))
                print('RESULT', n, late, threshold, date, scores.points.sum(), flush=True)
    pd.concat(result, ignore_index=True).to_csv(ROOT / 'full_hit.csv', index=False)


if __name__ == '__main__':
    main()

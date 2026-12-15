"""Reprice and rescore £100m paths from the saved lineups. No optimizer calls."""
from collections import Counter
from functools import lru_cache

import pandas as pd

from .duel import ROOT, evaluate, human, read, roster, snapshot
from .stochastic import MINIMUM, SLOTS


@lru_cache(None)
def market(gw):
    if gw < 6:
        raw = pd.read_csv(ROOT/'merged.csv',low_memory=False)
        d = raw[raw.GW==gw].set_index('element').rename(columns={'position':'pos','value':'now_cost'})
        d['pos'] = d.pos.replace({'GK':'GKP'})
    else:
        d = roster(snapshot(gw))
    stats = {e['id']:e['stats'] for e in read(f'gw{gw}')['elements']}
    return d, stats, human(gw, stats)[0]


def check(path):
    paid, cash, frees, used = {}, 1000, 1, set()
    assert list(path.gw) == list(range(3,16))
    for r in path.itertuples():
        d, stats, actual = market(r.gw)
        chip = r.chip if pd.notna(r.chip) else None
        if chip:
            assert chip not in used
            used.add(chip)
        xi, bench = (list(map(int, s.split())) for s in (r.xi, r.bench))
        ids = set(xi + bench)
        assert len(xi)==11 and len(ids)==15
        assert Counter(d.loc[xi+bench,'pos']) == SLOTS
        assert d.loc[xi+bench,'team'].value_counts().max() <= 3
        counts = Counter(d.loc[xi,'pos'])
        assert counts['GKP']==1 and all(counts[p]>=n for p,n in MINIMUM.items())
        order = [(i,d.at[i,'pos'],i in xi) for i in xi+bench]
        assert evaluate(order, stats, chip)==(r.points,r.bonus)
        assert actual==r.actual and r.delta==r.points-actual
        bought, sold = ids-set(paid), set(paid)-ids
        if r.gw>3:
            assert len(bought)==r.moves and frees==r.free
            if chip not in ('freehit','wildcard'):
                assert len(bought)<=frees
                frees=min(5,frees-len(bought)+1)
        prices = d.now_cost
        receipts = sum(min(int(prices[i]),(int(prices[i])+paid[i])//2) for i in sold)
        balance = cash+receipts-sum(int(prices[i]) for i in bought)
        assert balance>=0
        if chip!='freehit':
            paid={i:paid.get(i,int(prices[i])) for i in ids}
            cash=balance
        assert cash==r.bank


def trials():
    groups = {'fresh': ['scenario'], 'candidates':['model','schedule'], 'signals':['model','schedule'],
              'windows':['model','horizon','bench_weight'], 'timing':['weight','after'],
              'hit':['after','late','threshold'], 'depth':['weight','credit']}
    for name, cols in groups.items():
        frame = pd.read_csv(ROOT/f'full_{name}.csv')
        for keys, path in frame.groupby(cols,sort=False):
            key = keys if isinstance(keys,tuple) else (keys,)
            title = name+' '+', '.join(f'{k}={v}' for k,v in zip(cols,key))
            yield title, path


def main():
    summaries = []
    for title, path in trials():
        check(path)
        summaries.append(dict(trial=title,points=path.points.sum(),gap=path.delta.sum(),
                              moves=path.moves.sum(),rolls=path['roll'].sum(),cap=path.cap.sum(),
                              weeks_ahead=(path.delta>0).sum(),without_best=path.delta.sum()-path.delta.max()))
    summary = pd.DataFrame(summaries).sort_values('points',ascending=False,kind='stable')
    summary.to_csv(ROOT/'full_audit.csv',index=False)
    print(len(summary),'verified configurations;', (summary.gap>0).sum(),'ahead')
    print(summary.head(6).to_string(index=False))


if __name__ == '__main__':
    main()

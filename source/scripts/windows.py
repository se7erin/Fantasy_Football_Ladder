# How much history should the model train on? Replays 2025-26 from gameweek 8, retraining every 6 gameweeks on
# (a) that season so far only, (b) plus 1 earlier season, (c) plus 2, (d) plus 3. Single total-points model, same settings for all.
import sys, numpy as np, pandas as pd
src = open('scripts/model.py').read().split("report = []")[0]
sys.argv = ['scripts/model.py', 'data']; exec(src)
T = CUR - 1; cur = (tg['s'] == T).values; tround = (tg['g0'] + tg['k']).values; g0 = tg['g0'].values
variants = {'This season only': [], 'This + 1 earlier season': [T - 1], 'This + 2 earlier seasons': [T - 2, T - 1], 'This + 3 earlier seasons': [T - 3, T - 2, T - 1]}
out = {v: np.full(len(tg), np.nan) for v in variants}
for b in (8, 14, 20, 26, 32):
    te = cur & (g0 >= b) & (g0 < b + 6)
    for v, E in variants.items():
        tr = (cur & (tround < b)) | np.isin(tg['s'].values, E)
        out[v][te] = fit(X[tr], y[tr], fast=True).predict(X[te])
        print(b, v, int(tr.sum()), flush=True)
d = tg.assign(y=y, last6=X['pts_6'], **out); d = d[cur & (d['g0'] >= 8)]; d['gkey'] = d['g0']
cols = {v: v for v in variants}; cols['Last 6 average'] = 'last6'
res = evaluate(d[d['k'] == 0], cols, 'next match')
h = d[(d['k'] >= 1)].groupby(['code', 'g0'], as_index=False).agg(y=('y', 'sum'), n=('y', 'size'), last6=('last6', 'first'), **{v: (v, 'sum') for v in variants})
h = h[h['g0'] <= h['g0'].max() - 5]; h['last6'] *= h['n']; h['gkey'] = h['g0']
res += evaluate(h, cols, 'next 5 gameweeks')
for r in res: print(f"{r['test']:18}{r['method']:28} rank {r['rank_corr']:.3f} best11 {r['top11_points']:6.1f} miss {r['mae']:.3f}")

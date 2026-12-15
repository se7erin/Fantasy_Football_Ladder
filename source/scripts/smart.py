# Does the ownership of managers who were doing well BEFORE each gameweek tell us anything the model does not know?
# "Good managers" = top tenth of a random sample of active managers by total points through the previous gameweek. No hindsight.
import sys, json, os, numpy as np, pandas as pd
from collections import Counter
from scipy.stats import spearmanr
src = open('scripts/model_crowd.py').read().split("report = []")[0]
sys.argv = ['scripts/model.py', 'data']; exec(src)
code = {e['id']: e['code'] for e in b['elements']}; elite = {int(g): v for g, v in json.load(open('data/rnd/elite.json')).items()}
rows = []
for g, es in elite.items():
    c = Counter(); cap = Counter(); n = 0
    for e in es:
        d = json.load(open(f'data/rnd/p_{e}_{g}.json'))
        if 'picks' not in d: continue
        n += 1
        for x in d['picks']:
            c[x['element']] += 1
            if x['is_captain']: cap[x['element']] += 1
    rows += [{'code': code[i], 'g0': g, 'eown': 100 * v / n, 'ecap': 100 * cap[i] / n} for i, v in c.items() if i in code]
E = pd.DataFrame(rows)
tr, te = (tg['s'] < CUR).values, (tg['s'] == CUR).values
BASE = [c for c in X.columns if c not in CROWD]
m = fit(X.loc[tr, BASE], y[tr], fast=True); d = tg[te].assign(pred=m.predict(X.loc[te, BASE]), y=y[te], min6=X.loc[te, 'min_6'].values)
own = M[M.s == CUR].groupby(['code', 'round'])['own'].first().to_dict()
d['own'] = [own.get((c, g), 0.0) for c, g in zip(d.code, d.g0)]
d = d.merge(E, on=['code', 'g0'], how='left'); d[['eown', 'ecap']] = d[['eown', 'ecap']].fillna(0); d = d[d.g0.between(4, 11)]
def stats(f, col):
    r = [spearmanr(g[col], g['y'])[0] for _, g in f.groupby('g0') if len(g) > 20]; t = [g.nlargest(11, col)['y'].sum() for _, g in f.groupby('g0')]
    return round(float(np.mean(r)), 3), round(float(np.mean(t)), 1)
def blend(f):
    """Leave one gameweek out: fit y ~ pred + eown + own on the other gameweeks."""
    out = pd.Series(np.nan, index=f.index)
    for g in sorted(f.g0.unique()):
        a = f[f.g0 != g]; A = np.c_[np.ones(len(a)), a.pred, a.eown, a.own]; w = np.linalg.lstsq(A, a.y, rcond=None)[0]
        t = f[f.g0 == g]; out[t.index] = np.c_[np.ones(len(t)), t.pred, t.eown, t.own] @ w
    return out, w
res = []
for label, f in (('Next match, all players', d[d.k == 0]), ('Next match, regular starters', d[(d.k == 0) & (d.min6 >= 60)])):
    f = f.copy(); f['combo'], w = blend(f)
    for name, col in (('Model alone', 'pred'), ('Good managers\' ownership alone', 'eown'), ('Everyone\'s ownership alone', 'own'), ('Model + ownership', 'combo')):
        r, t = stats(f, col); res.append({'test': label, 'method': name, 'rank_match': r, 'best11_points': t, 'gameweeks': f.g0.nunique(), 'samples': len(f)})
    print(label, 'weights [const, model, good managers, everyone]:', np.round(w, 3))
h = d[(d.k <= 4) & (d.g0 <= 7)].groupby(['code', 'g0'], as_index=False).agg(pred=('pred', 'sum'), y=('y', 'sum'), eown=('eown', 'first'), own=('own', 'first'))
h['combo'], w = blend(h); print('5 gameweeks weights:', np.round(w, 3))
for name, col in (('Model alone', 'pred'), ('Good managers\' ownership alone', 'eown'), ('Everyone\'s ownership alone', 'own'), ('Model + ownership', 'combo')):
    r, t = stats(h, col); res.append({'test': 'Next 5 gameweeks, all players', 'method': name, 'rank_match': r, 'best11_points': t, 'gameweeks': h.g0.nunique(), 'samples': len(h)})
for r in res: print(f"{r['test']:30}{r['method']:34} rank {r['rank_match']:.3f} best11 {r['best11_points']:6.1f}  ({r['gameweeks']} gws)")
# captain: the good managers' most-captained player against the model's top prediction among their popular picks
k0 = d[d.k == 0]; cap = []
for g, f in k0.groupby('g0'):
    a = f.loc[f.ecap.idxmax()]; mm = f[f.eown >= 5]; bm = mm.loc[mm.pred.idxmax()]; cap.append((g, int(a.y), int(bm.y)))
print('captain points per gw (good managers\' favourite, model\'s pick):', cap, 'totals', sum(x[1] for x in cap), sum(x[2] for x in cap))
json.dump(res, open('data/smart.json', 'w'))
d.to_pickle('data/smart_d.pkl')

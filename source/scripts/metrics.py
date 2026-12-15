# Benchmarks for the dashboard: the model's replayed scores beside yours, what the model relies on, and what was tried.
import sys, json, numpy as np
from scipy.stats import spearmanr
src = open('scripts/model_crowd.py').read().split("report = []")[0]
sys.argv = ['scripts/model.py', 'data']; exec(src)
BASE = [c for c in X.columns if c not in CROWD]
tr, te = (tg['s'] < CUR - 1).values, ((tg['s'] == CUR - 1) & (tg['k'] == 0)).values
m = fit(X.loc[tr, BASE], y[tr], fast=True); d = tg[te].assign(pred=m.predict(X.loc[te, BASE]), y=y[te], last6=X.loc[te, 'pts_6'], min6=X.loc[te, 'min_6'])
def rho(f, c): return round(float(np.mean([spearmanr(g[c], g['y'])[0] for _, g in f.groupby('g0') if len(g) > 20])), 3)
reg = d[d.min6 >= 60]
skill = [{'players': 'Everyone with recent minutes', 'count': len(d), 'model': rho(d, 'pred'), 'last6_average': rho(d, 'last6')},
         {'players': 'Regular starters only (60+ minutes a match lately)', 'count': len(reg), 'model': rho(reg, 'pred'), 'last6_average': rho(reg, 'last6')}]
print(skill)
sim = json.load(open('data/sim_test.json')); mg = json.load(open('data/mygw.json'))
A = {r['gw']: r for r in sim['no chips']}; Bc = {r['gw']: r for r in sim['same chips']}; cm = cc = 0
for r in mg['rows']:
    cm += A[r['gw']]['points']; cc += Bc[r['gw']]['points']
    r.update({'model': A[r['gw']]['points'], 'model_same_chips': Bc[r['gw']]['points'], 'cum_model': cm, 'cum_model_same_chips': cc, 'model_captain': Bc[r['gw']]['captain'], 'model_move': Bc[r['gw']]['move']})
levers = [
 {'order': 1, 'change': 'More seasons of history (1 earlier season to 3)', 'measure': 'Rank match, next match', 'before': 0.588, 'after': 0.603, 'kept': 'Yes'},
 {'order': 2, 'change': 'Separate predictions per points source, minutes detail, home and away team strength', 'measure': 'Rank match, next 5 gameweeks', 'before': 0.591, 'after': 0.606, 'kept': 'Yes'},
 {'order': 3, 'change': "This season's form for teams and players", 'measure': 'Rank match, next 5 gameweeks', 'before': 0.606, 'after': 0.616, 'kept': 'Yes'},
 {'order': 4, 'change': 'Bookmaker odds for the next match', 'measure': 'Rank match, next match', 'before': 0.593, 'after': 0.591, 'kept': 'No'},
 {'order': 5, 'change': 'Ownership and transfer flows, 2024-25 replay', 'measure': 'Season points', 'before': 2086, 'after': 2128, 'kept': 'No'},
 {'order': 6, 'change': 'Ownership and transfer flows, 2025-26 replay', 'measure': 'Season points', 'before': 2043, 'after': 1944, 'kept': 'No'},
 {'order': 7, 'change': 'Only transfer for 3+ predicted points, 2024-25 replay', 'measure': 'Season points', 'before': 2086, 'after': 2093, 'kept': 'Yes'},
 {'order': 8, 'change': 'Only transfer for 3+ predicted points, 2025-26 replay', 'measure': 'Season points', 'before': 2043, 'after': 2070, 'kept': 'Yes'}]
meta = [{'label': 'How these were made', 'value': 'scripts sim2.py (season replays under FPL rules, model trained on earlier seasons only) and metrics.py; inputs shuffled one group at a time on the 2025-26 test'}]
mg['meta'] = mg.get('meta', []) + meta
json.dump(mg, open('data/mygw.json', 'w'), ensure_ascii=False, separators=(',', ':'))
for n, rows in (('skill', skill), ('importance', sim['importance']), ('levers', levers)): json.dump({'rows': rows, 'meta': meta}, open(f'data/{n}.json', 'w'), ensure_ascii=False, separators=(',', ':'))
print(mg['rows'][-1])

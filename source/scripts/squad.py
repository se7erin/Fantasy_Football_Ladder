# Picks three 15-man squads: the one whose starting 11 has the highest predicted points over the next 1, 3 and 5 gameweeks.
# Rules: 100.0m budget, 2 GKP / 5 DEF / 5 MID / 3 FWD, at most 3 players per club, a valid formation for the 11.
# Bench players count for 15% of their points, so the bench is cheap but not useless.
import json, sys, itertools
import numpy as np
from scipy.optimize import milp, LinearConstraint, Bounds
D = sys.argv[1]; BUDGET = 100.0; BENCH = 0.15
P = [p for p in json.load(open(f'{D}/players.json'))['rows'] if p['xp_5'] is not None]
ALL = []
for H, FIELD in ((1, 'xp_next'), (3, 'xp_3'), (5, 'xp_5')):
    n = len(P); xp = np.array([p[FIELD] for p in P]); cost = np.array([p['price'] for p in P])
    pos = np.array([p['pos'] for p in P]); teams = sorted({p['team'] for p in P})
    # variables: x (in squad) then s (in starting 11)
    c = -np.concatenate([BENCH * xp, (1 - BENCH) * xp])
    A, lo, hi = [], [], []
    def add(row_x, row_s, l, h): A.append(np.concatenate([row_x, row_s])); lo.append(l); hi.append(h)
    z = np.zeros(n)
    add(cost, z, 0, BUDGET)
    for q, k in (('GKP', 2), ('DEF', 5), ('MID', 5), ('FWD', 3)): add((pos == q).astype(float), z, k, k)
    for t in teams: add(np.array([p['team'] == t for p in P], float), z, 0, 3)
    add(z, np.ones(n), 11, 11)
    for q, l, h in (('GKP', 1, 1), ('DEF', 3, 5), ('MID', 2, 5), ('FWD', 1, 3)): add(z, (pos == q).astype(float), l, h)
    for i in range(n):
        r = np.zeros(2 * n); r[i] = -1; r[n + i] = 1; A.append(r); lo.append(-1); hi.append(0)      # a starter must be in the squad
    res = milp(c, constraints=LinearConstraint(np.array(A), lo, hi), integrality=np.ones(2 * n), bounds=Bounds(0, 1))
    assert res.success, res.message
    sq = [P[i] for i in range(n) if res.x[i] > 0.5]
    # line-up for the next gameweek: best valid 11 by next-gameweek prediction
    best = None
    by = {q: sorted([p for p in sq if p['pos'] == q], key=lambda p: -p['xp_next']) for q in ('GKP', 'DEF', 'MID', 'FWD')}
    for d, m, f in itertools.product(range(3, 6), range(2, 6), range(1, 4)):
        if d + m + f != 10: continue
        xi = by['GKP'][:1] + by['DEF'][:d] + by['MID'][:m] + by['FWD'][:f]; v = sum(p['xp_next'] for p in xi)
        if best is None or v > best[0]: best = (v, xi, f'{d}-{m}-{f}')
    xi = best[1]; ids = {p['id'] for p in xi}; cap = max(xi, key=lambda p: p['xp_next'])
    bench = sorted([p for p in sq if p['id'] not in ids and p['pos'] != 'GKP'], key=lambda p: -p['xp_next'])
    rows = []
    order = {'GKP': 0, 'DEF': 1, 'MID': 2, 'FWD': 3}
    for p in sorted(xi, key=lambda p: (order[p['pos']], -p['xp_next'])):
        rows.append(dict(p, role='Captain' if p is cap else 'Starter', starts=1))
    for p in sq:
        if p['pos'] == 'GKP' and p['id'] not in ids: rows.append(dict(p, role='Bench keeper', starts=0))
    for i, p in enumerate(bench): rows.append(dict(p, role=f'Bench {i + 1}', starts=0))
    keep = ['id', 'player', 'team', 'pos', 'role', 'starts', 'price', 'next', 'xp_next', 'xp_3', 'xp_5', 'avail']
    ALL += [dict({k: r[k] for k in keep}, order=i, formation=best[2], horizon=H, xp_window=r[FIELD]) for i, r in enumerate(rows)]
    print('horizon', H, 'formation', best[2], 'cost', round(sum(r['price'] for r in rows), 1), 'XI next+cap', round(best[0] + cap['xp_next'], 1), 'XI window', round(sum(r[FIELD] for r in rows if r['role'] in ('Captain', 'Starter')), 1), [r['player'] for r in rows])
meta = [{'label': 'squad.py', 'value': open(sys.argv[0]).read(), 'type': 'code', 'lang': 'python'}, {'label': 'Input', 'value': 'players.json (prices from the game, predictions from model.py)'}]
json.dump({'rows': ALL, 'meta': meta}, open(f'{D}/squad.json', 'w'), ensure_ascii=False, separators=(',', ':'))

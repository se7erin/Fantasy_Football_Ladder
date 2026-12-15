# Would the model have beaten a real manager? Replays this season from START to the last finished gameweek.
# The model is trained only on earlier seasons, so it has never seen this season's results; its inputs for each gameweek
# use only matches played before it. Rules: 100.0m, 2-5-5-3, max 3 per club, one transfer a week at most, the game's selling-price rule,
# automatic substitutions, captain doubled (vice-captain if the captain does not play). No injury news: the model cannot see flags.
import sys, json, itertools, numpy as np, pandas as pd
from collections import defaultdict, Counter
from scipy.optimize import milp, LinearConstraint, Bounds
src = open('scripts/model.py').read().split("report = []")[0]
sys.argv = ['scripts/model.py', 'data']; START = 3; CHIPS = {'wildcard': 9, 'bboost': 11}; exec(src)
tr, te = (tg['s'] < CUR).values, (tg['s'] == CUR).values
pr = Blend(X[tr], tg[tr]).predict(X[te])['blend']
d = tg[te].assign(pred=np.clip(pr, 0, None)); d['rnd'] = d['g0'] + d['k']
PRED = defaultdict(lambda: defaultdict(dict))            # PRED[g0][code][round] = predicted points
for (g, c, r), v in d.groupby(['g0', 'code', 'rnd'])['pred'].sum().items(): PRED[g][c][r] = v
C = M[M.s == CUR]
ACT = {(c, r): (p, m) for (c, r), p, m in zip(*[C.groupby(['code', 'round'])[k].sum().pipe(lambda s: s.index if i == 0 else s.values) for i, k in enumerate(['pts', 'pts', 'minutes'])])}
first = C.groupby(['code', 'round']).first()
VAL = (first['value'] / 10).to_dict(); TEAM = first['team'].to_dict(); POSN = C.groupby('code')['pos'].first().to_dict()
NAME = {e['code']: e['web_name'] for e in b['elements']}
def lineup(sq, g0, r):
    by = {q: sorted([c for c in sq if POSN[c] == q], key=lambda c: -PRED[g0][c].get(r, 0)) for q in range(4)}; best = None
    for dn, mn, fn in itertools.product(range(3, 6), range(2, 6), range(1, 4)):
        if dn + mn + fn != 10: continue
        xi = by[0][:1] + by[1][:dn] + by[2][:mn] + by[3][:fn]; v = sum(PRED[g0][c].get(r, 0) for c in xi)
        if best is None or v > best[0]: best = (v, xi)
    order = sorted(best[1], key=lambda c: -PRED[g0][c].get(r, 0))
    return best[0] + PRED[g0][order[0]].get(r, 0), best[1], order[0], order[1]
value = lambda sq, g0: sum(lineup(sq, g0, r)[0] for r in range(g0, g0 + 5))
def pick_squad(g0, budget):
    pool = [c for c in PRED[g0] if (c, g0) in VAL]; n = len(pool)
    xp = np.array([sum(PRED[g0][c].get(r, 0) for r in range(g0, g0 + 5)) for c in pool]); cost = np.array([VAL[(c, g0)] for c in pool]); pos = np.array([POSN[c] for c in pool])
    A, lo, hi = [], [], []; z = np.zeros(n)
    def add(a, s_, l, h): A.append(np.concatenate([a, s_])); lo.append(l); hi.append(h)
    add(cost, z, 0, budget)
    for q, k in enumerate((2, 5, 5, 3)): add((pos == q).astype(float), z, k, k)
    for t in {TEAM[(c, g0)] for c in pool}: add(np.array([TEAM[(c, g0)] == t for c in pool], float), z, 0, 3)
    add(z, np.ones(n), 11, 11)
    for q, l, h in ((0, 1, 1), (1, 3, 5), (2, 2, 5), (3, 1, 3)): add(z, (pos == q).astype(float), l, h)
    for i in range(n): r = np.zeros(2 * n); r[i] = -1; r[n + i] = 1; A.append(r); lo.append(-1); hi.append(0)
    res = milp(-np.concatenate([0.15 * xp, 0.85 * xp]), constraints=LinearConstraint(np.array(A), lo, hi), integrality=np.ones(2 * n), bounds=Bounds(0, 1))
    return [pool[i] for i in range(n) if res.x[i] > 0.5]
sell = lambda c, g, buy: buy + np.floor((VAL[(c, g)] - buy) * 10 / 2 + 1e-9) / 10 if VAL[(c, g)] > buy else VAL[(c, g)]
def score(sq, g0, bench_boost):
    _, xi, cap, vice = lineup(sq, g0, g0)
    played = lambda c: ACT.get((c, g0), (0, 0))[1] > 0; pts = lambda c: ACT.get((c, g0), (0, 0))[0]
    bench = sorted([c for c in sq if c not in xi], key=lambda c: (POSN[c] == 0, -PRED[g0][c].get(g0, 0)))
    if bench_boost: team = list(sq)
    else:
        team = list(xi)
        for out in [c for c in xi if not played(c)]:                      # automatic substitutions, keeping a valid formation
            for sub in bench:
                if sub in team or not played(sub): continue
                trial = [sub if c == out else c for c in team]; cnt = Counter(POSN[c] for c in trial)
                if cnt[0] == 1 and cnt[1] >= 3 and cnt[2] >= 2 and cnt[3] >= 1: team = trial; break
    capn = cap if played(cap) else vice
    return sum(pts(c) for c in team) + pts(capn), cap, sum(pts(c) for c in sq if c not in team)
def run(chips):
    sq = pick_squad(START, 100.0); buy = {c: VAL[(c, START)] for c in sq}; bank = 100.0 - sum(buy.values()); log = []; total = 0
    for g in range(START, last + 1):
        move = ''
        if g > START and chips.get('wildcard') == g:
            money = bank + sum(sell(c, g, buy[c]) for c in sq); new = pick_squad(g, money)
            bank = money - sum(VAL[(c, g)] for c in new); buy = {c: buy[c] if c in sq else VAL[(c, g)] for c in new}; sq = new; move = 'wildcard'
        elif g > START:
            v0 = value(sq, g); best = (0.5, None)                         # only move for more than half a predicted point
            for out in sq:
                money = bank + sell(out, g, buy[out])
                for c in PRED[g]:
                    if c in sq or POSN[c] != POSN[out] or (c, g) not in VAL or VAL[(c, g)] > money + 1e-9: continue
                    new = [c if x == out else x for x in sq]
                    if max(Counter(TEAM.get((x, g), x) for x in new).values()) > 3: continue
                    gain = value(new, g) - v0
                    if gain > best[0]: best = (gain, (out, c, money - VAL[(c, g)]))
            if best[1]:
                out, c, bank = best[1]; sq = [c if x == out else x for x in sq]; del buy[out]; buy[c] = VAL[(c, g)]; move = f'{NAME.get(out, out)} > {NAME.get(c, c)}'
        p, cap, benchp = score(sq, g, chips.get('bboost') == g); total += p
        log.append({'gw': g, 'points': int(p), 'total': int(total), 'captain': NAME.get(cap, cap), 'move': move + (' + bench boost' if chips.get('bboost') == g else ''), 'bench': int(benchp), 'squad': [NAME.get(c, c) for c in sq]})
    return log
res = {'no_chips': run({}), 'same_chips': run(CHIPS)}
json.dump(res, open('data/sim.json', 'w'), ensure_ascii=False)
for k, lg in res.items():
    print(k, 'TOTAL', lg[-1]['total'])
    for r in lg: print(' ', r['gw'], r['points'], r['total'], 'C:', r['captain'], '|', r['move'], '| bench', r['bench'])
print('GW3 squad:', res['no_chips'][0]['squad']); print('final squad:', res['no_chips'][-1]['squad'])

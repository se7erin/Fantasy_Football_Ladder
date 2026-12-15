# Replay from gameweek 4: a team that simply follows the managers who were in the top tenth before each gameweek.
# A: squad, line-up and captain all by their ownership.  B: their squad, but the model picks the line-up and captain.
import sys, json, numpy as np, pandas as pd
from collections import Counter
from scipy.optimize import milp, LinearConstraint, Bounds
src = open('scripts/model_crowd.py').read().split("report = []")[0]
sys.argv = ['scripts/model.py', 'data']; exec(src)
d = pd.read_pickle('data/smart_d.pkl'); d = d[d.k == 0]
C = M[M.s == CUR]; a = C.groupby(['code', 'round']).agg(pts=('pts', 'sum'), minutes=('minutes', 'sum'), value=('value', 'first'), team=('team', 'first'))
ACT = {k: (p, m) for k, p, m in zip(a.index, a.pts, a.minutes)}; VAL = (a['value'] / 10).to_dict(); TEAM = a['team'].to_dict(); POSN = C.groupby('code')['pos'].first().to_dict()
NAME = {e['code']: e['web_name'] for e in b['elements']}
SC = {c: {} for c in ('eown', 'ecap', 'pred')}
for col in SC:
    for (g, c), v in d.groupby(['g0', 'code'])[col].sum().items(): SC[col].setdefault(g, {})[c] = v
FORMS = ((3,4,3),(3,5,2),(4,4,2),(4,3,3),(4,5,1),(5,3,2),(5,4,1),(5,2,3))
def lineup(sq, g, col):
    s = SC[col][g]; by = {q: sorted([c for c in sq if POSN[c] == q], key=lambda c: -s.get(c, 0)) for q in range(4)}; best = None
    for dn, mn, fn in FORMS:
        xi = by[0][:1] + by[1][:dn] + by[2][:mn] + by[3][:fn]; v = sum(s.get(c, 0) for c in xi)
        if best is None or v > best[0]: best = (v, xi)
    return best
def squad(g, money):
    pool = [c for c in SC['eown'][g] if (c, g) in VAL]; n = len(pool); s = np.array([SC['eown'][g][c] for c in pool]); cost = np.array([VAL[(c, g)] for c in pool]); pos = np.array([POSN[c] for c in pool])
    A = [cost]; lo = [0]; hi = [money]
    for q, k in enumerate((2, 5, 5, 3)): A.append((pos == q).astype(float)); lo.append(k); hi.append(k)
    for t in {TEAM[(c, g)] for c in pool}: A.append(np.array([TEAM[(c, g)] == t for c in pool], float)); lo.append(0); hi.append(3)
    r = milp(-s, constraints=LinearConstraint(np.array(A), lo, hi), integrality=np.ones(n), bounds=Bounds(0, 1)); return [pool[i] for i in range(n) if r.x[i] > 0.5]
sell = lambda c, g, buy: buy + np.floor((VAL.get((c, g), buy) - buy) * 10 / 2 + 1e-9) / 10 if VAL.get((c, g), buy) > buy else VAL.get((c, g), buy)
def run(pick):
    sq = squad(4, 100.0); buy = {c: VAL[(c, 4)] for c in sq}; bank = 100.0 - sum(buy.values()); log = []; tot = 0
    for g in range(4, last + 1):
        move = ''
        if g > 4:
            own = SC['eown'][g]; base = sum(own.get(c, 0) for c in sq); best = (0.0, None)
            for out in sq:
                money = bank + sell(out, g, buy[out])
                for c in own:
                    if c in sq or POSN.get(c) != POSN[out] or (c, g) not in VAL or VAL[(c, g)] > money + 1e-9: continue
                    new = [c if x == out else x for x in sq]
                    if max(Counter(TEAM.get((x, g), x) for x in new).values()) > 3: continue
                    gain = own[c] - own.get(out, 0)
                    if gain > best[0]: best = (gain, (out, c, money - VAL[(c, g)]))
            if best[1]: out, c, bank = best[1]; sq = [c if x == out else x for x in sq]; del buy[out]; buy[c] = VAL[(c, g)]; move = f'{NAME.get(out, out)} > {NAME.get(c, c)}'
        xi = lineup(sq, g, pick)[1]; cs = SC['ecap' if pick == 'eown' else 'pred'][g]; order = sorted(xi, key=lambda c: -cs.get(c, 0)); cap, vice = order[0], order[1]
        played = lambda c: ACT.get((c, g), (0, 0))[1] > 0; pts = lambda c: ACT.get((c, g), (0, 0))[0]
        bench = sorted([c for c in sq if c not in xi], key=lambda c: (POSN[c] == 0, -SC[pick][g].get(c, 0))); team = list(xi)
        for out in [c for c in xi if not played(c)]:
            for sub in bench:
                if sub in team or not played(sub): continue
                trial = [sub if c == out else c for c in team]; cnt = Counter(POSN[c] for c in trial)
                if cnt[0] == 1 and cnt[1] >= 3 and cnt[2] >= 2 and cnt[3] >= 1: team = trial; break
        p = sum(pts(c) for c in team) + pts(cap if played(cap) else vice); tot += p
        log.append({'gw': g, 'points': int(p), 'total': int(tot), 'captain': NAME.get(cap, cap), 'move': move, 'squad': [NAME.get(c, c) for c in sq]})
    return log
out = {'follow': run('eown'), 'follow_model_lineup': run('pred')}
for k, lg in out.items(): print(k, 'TOTAL', lg[-1]['total'], [r['points'] for r in lg], [r['captain'] for r in lg], [r['move'] for r in lg])
print('GW4 squad', out['follow'][0]['squad']); print('GW11 squad', out['follow'][-1]['squad'])
json.dump(out, open('data/sim_follow.json', 'w'), ensure_ascii=False)

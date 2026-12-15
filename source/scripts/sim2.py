# Season replays: a model-run team under FPL rules, for choosing between model versions on past seasons and then testing on this one.
# For each season the model is trained only on earlier seasons. One transfer a week at most, selling-price rule, automatic substitutions, captain doubled.
import sys, json, itertools, numpy as np, pandas as pd
from collections import defaultdict, Counter
from scipy.optimize import milp, LinearConstraint, Bounds
MODE = sys.argv[2] if len(sys.argv) > 2 else 'dev'
src = open('scripts/model_crowd.py').read().split("report = []")[0]
sys.argv = ['scripts/model.py', 'data']; exec(src)
PC = {}
def preds(S, cols):
    if (S, len(cols)) not in PC:
        tr, te = (tg['s'] < S).values, (tg['s'] == S).values
        PC[(S, len(cols))] = tg[te].assign(pred=np.clip(fit(X.loc[tr, cols], y[tr], fast=True).predict(X.loc[te, cols]), 0, None))
    return PC[(S, len(cols))]
def replay(S, cols, start, end, chips, budget=100.0, thresh=0.5, H=5):
    d = preds(S, cols).copy(); d['rnd'] = d['g0'] + d['k']
    PRED = defaultdict(lambda: defaultdict(dict))
    for (g, c, r), v in d.groupby(['g0', 'code', 'rnd'])['pred'].sum().items(): PRED[g][c][r] = v
    C = M[M.s == S]; a = C.groupby(['code', 'round']).agg(pts=('pts', 'sum'), minutes=('minutes', 'sum'), value=('value', 'first'), team=('team', 'first'))
    ACT = {k: (p, m) for k, p, m in zip(a.index, a.pts, a.minutes)}; VAL = (a['value'] / 10).to_dict(); TEAM = a['team'].to_dict(); POSN = C.groupby('code')['pos'].first().to_dict()
    def lineup(sq, g0, r):
        by = {q: sorted([c for c in sq if POSN[c] == q], key=lambda c: -PRED[g0][c].get(r, 0)) for q in range(4)}; best = None
        for dn, mn, fn in ((3,4,3),(3,5,2),(4,4,2),(4,3,3),(4,5,1),(5,3,2),(5,4,1),(5,2,3)):
            xi = by[0][:1] + by[1][:dn] + by[2][:mn] + by[3][:fn]; v = sum(PRED[g0][c].get(r, 0) for c in xi)
            if best is None or v > best[0]: best = (v, xi)
        order = sorted(best[1], key=lambda c: -PRED[g0][c].get(r, 0))
        return best[0] + PRED[g0][order[0]].get(r, 0), best[1], order[0], order[1]
    value = lambda sq, g0: sum(lineup(sq, g0, r)[0] for r in range(g0, g0 + H))
    def pick_squad(g0, money):
        pool = [c for c in PRED[g0] if (c, g0) in VAL]; n = len(pool)
        xp = np.array([sum(PRED[g0][c].get(r, 0) for r in range(g0, g0 + 5)) for c in pool]); cost = np.array([VAL[(c, g0)] for c in pool]); pos = np.array([POSN[c] for c in pool])
        A, lo, hi = [], [], []; z = np.zeros(n)
        def add(a_, s_, l, h): A.append(np.concatenate([a_, s_])); lo.append(l); hi.append(h)
        add(cost, z, 0, money)
        for q, k in enumerate((2, 5, 5, 3)): add((pos == q).astype(float), z, k, k)
        for t in {TEAM[(c, g0)] for c in pool}: add(np.array([TEAM[(c, g0)] == t for c in pool], float), z, 0, 3)
        add(z, np.ones(n), 11, 11)
        for q, l, h in ((0, 1, 1), (1, 3, 5), (2, 2, 5), (3, 1, 3)): add(z, (pos == q).astype(float), l, h)
        for i in range(n): r = np.zeros(2 * n); r[i] = -1; r[n + i] = 1; A.append(r); lo.append(-1); hi.append(0)
        res = milp(-np.concatenate([0.15 * xp, 0.85 * xp]), constraints=LinearConstraint(np.array(A), lo, hi), integrality=np.ones(2 * n), bounds=Bounds(0, 1))
        return [pool[i] for i in range(n) if res.x[i] > 0.5]
    sell = lambda c, g, buy: buy + np.floor((VAL.get((c, g), buy) - buy) * 10 / 2 + 1e-9) / 10 if VAL.get((c, g), buy) > buy else VAL.get((c, g), buy)
    def score(sq, g0, bb):
        _, xi, cap, vice = lineup(sq, g0, g0)
        played = lambda c: ACT.get((c, g0), (0, 0))[1] > 0; pts = lambda c: ACT.get((c, g0), (0, 0))[0]
        bench = sorted([c for c in sq if c not in xi], key=lambda c: (POSN[c] == 0, -PRED[g0][c].get(g0, 0)))
        team = list(sq) if bb else list(xi)
        if not bb:
            for out in [c for c in xi if not played(c)]:
                for sub in bench:
                    if sub in team or not played(sub): continue
                    trial = [sub if c == out else c for c in team]; cnt = Counter(POSN[c] for c in trial)
                    if cnt[0] == 1 and cnt[1] >= 3 and cnt[2] >= 2 and cnt[3] >= 1: team = trial; break
        return sum(pts(c) for c in team) + pts(cap if played(cap) else vice), cap
    sq = pick_squad(start, budget); buy = {c: VAL[(c, start)] for c in sq}; bank = budget - sum(buy.values()); log = []; total = 0
    for g in range(start, end + 1):
        move = ''
        if g > start and chips.get('wildcard') == g:
            money = bank + sum(sell(c, g, buy[c]) for c in sq); new = pick_squad(g, money)
            bank = money - sum(VAL[(c, g)] for c in new); buy = {c: buy[c] if c in sq else VAL[(c, g)] for c in new}; sq = new; move = 'wildcard'
        elif g > start:
            v0 = value(sq, g); best = (thresh, None)
            for out in sq:
                money = bank + sell(out, g, buy[out])
                cand = sorted([c for c in PRED[g] if c not in sq and POSN[c] == POSN[out] and (c, g) in VAL and VAL[(c, g)] <= money + 1e-9], key=lambda c: -sum(PRED[g][c].get(r, 0) for r in range(g, g + 5)))[:25]
                for c in cand:
                    new = [c if x == out else x for x in sq]
                    if max(Counter(TEAM.get((x, g), x) for x in new).values()) > 3: continue
                    gain = value(new, g) - v0
                    if gain > best[0]: best = (gain, (out, c, money - VAL[(c, g)]))
            if best[1]: out, c, bank = best[1]; sq = [c if x == out else x for x in sq]; del buy[out]; buy[c] = VAL[(c, g)]; move = (out, c)
        p, cap = score(sq, g, chips.get('bboost') == g); total += p
        log.append({'gw': g, 'points': int(p), 'total': int(total), 'captain': cap, 'move': move, 'squad': list(sq)})
    return log
ALL = list(X.columns); BASE = [c for c in ALL if c not in CROWD]
mode = MODE
out = {}
if mode == 'dev':
    for S in (CUR - 2, CUR - 1):
        for th, H in ((0.5, 5), (1.5, 5), (3.0, 5), (1.5, 3)):
            lg = replay(S, BASE, 1, 38, {}, thresh=th, H=H); out[f'{OLD[S]} th{th} H{H}'] = lg
            print(OLD[S], 'threshold', th, 'horizon', H, 'TOTAL', lg[-1]['total'], 'transfers', sum(1 for r in lg if r['move']), flush=True)
else:
    NAME = {e['code']: e['web_name'] for e in b['elements']}
    for cname, chips in (('no chips', {}), ('same chips', {'wildcard': 9, 'bboost': 11})):
        lg = replay(CUR, BASE, 3, last, chips, thresh=3.0, H=5)            # settings chosen on 2024-25 and 2025-26, run here once
        for r in lg: r['captain'] = NAME.get(r['captain'], r['captain']); r['squad'] = [NAME.get(c, c) for c in r['squad']]; r['move'] = ' > '.join(NAME.get(c, str(c)) for c in r['move']) if isinstance(r['move'], tuple) else r['move']
        out[cname] = lg
        print(cname, 'TOTAL', lg[-1]['total'], [r['points'] for r in lg], [r['captain'] for r in lg], [r['move'] for r in lg], flush=True)
    # which inputs the model leans on: shuffle one group at a time in the 2025-26 test and see how much the ranking suffers
    from scipy.stats import spearmanr
    tr, te = (tg['s'] < CUR - 1).values, ((tg['s'] == CUR - 1) & (tg['k'] == 0)).values
    m = fit(X.loc[tr, BASE], y[tr], fast=True); Xt = X.loc[te, BASE].copy(); yt = y[te].values; gk = tg.loc[te, 'g0'].values
    def rho(pred): return float(np.mean([spearmanr(pred[gk == g], yt[gk == g])[0] for g in np.unique(gk)]))
    def group(c):
        if c in ('home',): return 'Home or away'
        if c == 'pos': return 'Position'
        if c == 'value': return 'Price'
        if c.startswith('t_'): return 'Own team strength'
        if c.startswith('o_'): return 'Opponent strength'
        if c.startswith(('min_', 'start_', 'app_')) or c in ('since_played', 's_min', 's_rows', 'rows'): return 'Minutes and starts'
        if c.startswith(('xgc', 'gc90', 'cs90', 'saves', 'dc90')) or c == 's_cs90': return 'Defensive record'
        if c.startswith(('xg90', 'xa90', 'goals90', 'assists90', 's_xg', 's_xa', 's_goals', 's_assists')): return 'Goals, assists and expected goals'
        if c.endswith('_38'): return 'Long-run points'
        if c in ('k', 'era'): return None
        return 'Recent points and bonus'
    base_r = rho(m.predict(Xt)); base_e = float(np.abs(m.predict(Xt) - yt).mean()); rng = np.random.default_rng(0); imp = []
    for gname in sorted({group(c) for c in BASE} - {None}):
        cs = [c for c in BASE if group(c) == gname]; dr = []; de = []
        for _ in range(3):
            Xp = Xt.copy(); idx = rng.permutation(len(Xp)); Xp[cs] = Xt[cs].values[idx]; pp = m.predict(Xp); dr.append(base_r - rho(pp)); de.append(float(np.abs(pp - yt).mean()) - base_e)
        imp.append({'input': gname, 'columns': len(cs), 'rank_match_lost': round(float(np.mean(dr)), 3), 'extra_miss': round(float(np.mean(de)), 3)})
    imp.sort(key=lambda r: -r['rank_match_lost']); out['importance'] = imp; out['importance_base'] = {'rank_match': round(base_r, 3), 'miss': round(base_e, 3)}
    for r in imp: print(r, flush=True)
json.dump(out, open(f'data/sim_{mode}.json', 'w'), ensure_ascii=False, default=int)

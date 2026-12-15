# Your own FPL team: predicted points, the best transfers, and your gameweek scores against the game's average.
# Squad = your picks from the last gameweek played without a Free Hit. Selling prices are taken as current prices (the game's real
# selling price can be 0.1-0.2 lower for players who have risen since you bought them).
import json, sys, itertools
from collections import defaultdict, Counter
D, ENTRY = sys.argv[1], sys.argv[2]
E = f'{D}/entry/entry_{ENTRY}_'
b = json.load(open(f'{D}/bootstrap.json')); hist = json.load(open(E + 'history_.json'))
P = {p['id']: p for p in json.load(open(f'{D}/players.json'))['rows']}
FC = defaultdict(dict)
for r in json.load(open(f'{D}/forecast.json'))['rows']: FC[r['id']][r['gw']] = FC[r['id']].get(r['gw'], 0) + r['xp']
gws = sorted({g for f in FC.values() for g in f})
fh = {c['event'] for c in hist['chips'] if c['name'] == 'freehit'}
base = max(h['event'] for h in hist['current'] if h['event'] not in fh and h['event'] < gws[0])
picks = json.load(open(E + f'event_{base}_picks_.json'))
squad = [x['element'] for x in picks['picks']]; bank = hist['current'][-1]['bank'] / 10
ORD = {'GKP': 0, 'DEF': 1, 'MID': 2, 'FWD': 3}
def lineup(ids, g):
    """Best valid 11 for gameweek g: (points incl. captain, starters, captain)."""
    by = {q: sorted([i for i in ids if P[i]['pos'] == q], key=lambda i: -FC[i].get(g, 0)) for q in ORD}; best = None
    for d, m, f in itertools.product(range(3, 6), range(2, 6), range(1, 4)):
        if d + m + f != 10: continue
        xi = by['GKP'][:1] + by['DEF'][:d] + by['MID'][:m] + by['FWD'][:f]; v = sum(FC[i].get(g, 0) for i in xi)
        if best is None or v > best[0]: best = (v, xi)
    cap = max(best[1], key=lambda i: FC[i].get(g, 0))
    return best[0] + FC[cap].get(g, 0), best[1], cap
def value(ids, n): return sum(lineup(ids, g)[0] for g in gws[:n])
def legal(ids, money):
    c = Counter(P[i]['team'] for i in ids)
    return money >= -1e-9 and max(c.values()) <= 3
rows = []
pts0, xi0, cap0 = lineup(squad, gws[0])
for i in squad:
    p = P[i]; rows.append({'id': i, 'player': p['player'], 'team': p['team'], 'pos': p['pos'], 'price': p['price'], 'next': p['next'], 'avail': p['avail'],
                           'role': 'Captain' if i == cap0 else 'Starter' if i in xi0 else 'Bench', 'xp_next': p['xp_next'], 'xp_3': p['xp_3'], 'xp_5': p['xp_5'], 'xp_rank': p['xp_rank'], 'xp_pos_rank': p['xp_pos_rank']})
rows.sort(key=lambda r: ({'Captain': 0, 'Starter': 0, 'Bench': 1}[r['role']], ORD[r['pos']], -r['xp_next']))
for n, r in enumerate(rows): r['order'] = n
moves = []
for n in (1, 3, 5):
    v0 = value(squad, n); singles = []
    for out in squad:
        for i, p in P.items():
            if i in squad or p['pos'] != P[out]['pos'] or p['xp_5'] is None: continue
            new = [i if x == out else x for x in squad]; money = bank + P[out]['price'] - p['price']
            if legal(new, money): singles.append((value(new, n) - v0, out, i, money))
    singles.sort(reverse=True)
    for rank, (g, out, i, money) in enumerate(singles[:8]):
        moves.append({'horizon': n, 'transfers': 1, 'rank': rank + 1, 'out': P[out]['player'], 'in': P[i]['player'], 'in_team': P[i]['team'], 'pos': P[i]['pos'],
                      'out_price': P[out]['price'], 'in_price': P[i]['price'], 'bank_after': round(money, 1), 'gain': round(g, 1), 'team_before': round(v0, 1), 'team_after': round(v0 + g, 1)})
    # best pair: search among the strongest single moves
    best = []; top = singles[:60]
    for (g1, o1, i1, _), (g2, o2, i2, _) in itertools.combinations(top, 2):
        if o1 == o2 or i1 == i2: continue
        new = [i1 if x == o1 else i2 if x == o2 else x for x in squad]; money = bank + P[o1]['price'] + P[o2]['price'] - P[i1]['price'] - P[i2]['price']
        if legal(new, money): best.append((value(new, n) - v0, o1, i1, o2, i2, money))
    best.sort(reverse=True)
    for rank, (g, o1, i1, o2, i2, money) in enumerate(best[:5]):
        moves.append({'horizon': n, 'transfers': 2, 'rank': rank + 1, 'out': f"{P[o1]['player']} + {P[o2]['player']}", 'in': f"{P[i1]['player']} + {P[i2]['player']}", 'in_team': f"{P[i1]['team']}, {P[i2]['team']}", 'pos': f"{P[i1]['pos']}, {P[i2]['pos']}",
                      'out_price': round(P[o1]['price'] + P[o2]['price'], 1), 'in_price': round(P[i1]['price'] + P[i2]['price'], 1), 'bank_after': round(money, 1), 'gain': round(g, 1), 'team_before': round(v0, 1), 'team_after': round(v0 + g, 1)})
avg = {e['id']: e['average_entry_score'] for e in b['events']}
gwrows = []; cm = ca = 0
for h in hist['current']:
    if h['event'] not in {e['id'] for e in b['events'] if e['finished']}: continue
    cm += h['points'] - h['event_transfers_cost']; ca += avg[h['event']]
    gwrows.append({'gw': h['event'], 'points': h['points'] - h['event_transfers_cost'], 'average': avg[h['event']], 'diff': h['points'] - h['event_transfers_cost'] - avg[h['event']],
                   'cum_points': cm, 'cum_average': ca, 'cum_diff': cm - ca, 'overall_rank': h['overall_rank'], 'bench': h['points_on_bench']})
meta = [{'label': 'myteam.py', 'value': open(sys.argv[0]).read(), 'type': 'code', 'lang': 'python'}, {'label': 'Input', 'value': f'fantasy.premierleague.com/api/entry/{ENTRY} (public team page); forecast.json'}]
for n, r in (('myteam', rows), ('transfers', moves), ('mygw', gwrows)): json.dump({'rows': r, 'meta': meta}, open(f'{D}/{n}.json', 'w'), ensure_ascii=False, separators=(',', ':'))
print('base gw', base, 'bank', bank, 'gws', gws, 'next XI pts', round(pts0, 1), 'captain', P[cap0]['player'])
for r in rows: print(f"{r['role']:8}{r['pos']:4}{r['player']:14}{r['price']:5} {r['next']:9} {r['xp_next']} {r['xp_3']} {r['xp_5']} rank {r['xp_rank']} {r['avail']}")
for m in moves:
    if m['rank'] <= 3: print(m['horizon'], m['transfers'], m['out'], '->', m['in'], m['gain'], 'bank', m['bank_after'], m['team_before'], m['team_after'])
print(gwrows[-1])

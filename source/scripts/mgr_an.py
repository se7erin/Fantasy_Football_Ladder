import json, os, numpy as np, pandas as pd
from collections import Counter, defaultdict
D = 'data/mgr'; b = json.load(open('data/bootstrap.json')); EL = {e['id']: e for e in b['elements']}; POS = {1: 'GKP', 2: 'DEF', 3: 'MID', 4: 'FWD'}
team = {t['id']: t['short_name'] for t in b['teams']}; LAST = 11
price = {}; pts = {}
for e in b['elements']:
    p = f"data/hist/{e['id']}.json"
    if os.path.exists(p):
        for m in json.load(open(p)): price[(e['id'], m['round'])] = m['value'] / 10; pts[(e['id'], m['round'])] = pts.get((e['id'], m['round']), 0) + m['total_points']
grp = {}
for f in os.listdir(D):
    if f.startswith('st_'):
        pg = int(f[3:-5]); g = 'Top 200' if pg <= 4 else 'Rank 100k-1M' if pg <= 20000 else 'Rank ~5M'
        for r in json.load(open(f'{D}/{f}'))['standings']['results']: grp[r['entry']] = g
rows = []; cap = defaultdict(Counter); own = defaultdict(Counter); chips = defaultdict(Counter); n = Counter(grp.values())
for e, g in grp.items():
    h = json.load(open(f'{D}/h_{e}.json')); cur = {x['event']: x for x in h['current']}
    for c in h['chips']: chips[g][(c['name'], c['event'])] += 1
    r = {'entry': e, 'group': g, 'total': cur[LAST]['total_points'] if LAST in cur else np.nan, 'started': min(cur), 'transfers': sum(x['event_transfers'] for x in cur.values() if x['event'] <= LAST),
         'hits': sum(x['event_transfers_cost'] for x in cur.values() if x['event'] <= LAST), 'bench': sum(x['points_on_bench'] for x in cur.values() if x['event'] <= LAST),
         'value': cur[LAST]['value'] / 10 if LAST in cur else np.nan, 'bank': cur[LAST]['bank'] / 10 if LAST in cur else np.nan, 'chips_used': sum(1 for c in h['chips'] if c['event'] <= LAST)}
    cp = 0; capn = []; prem = []; spend = Counter(); form = Counter(); trip = []; benchcost = []; diffs = 0
    for gw in range(1, LAST + 1):
        p = f'{D}/p_{e}_{gw}.json'
        if not os.path.exists(p): continue
        d = json.load(open(p))
        if 'picks' not in d: continue
        pk = d['picks']; c = [x for x in pk if x['is_captain']]
        if c: cap[(g, gw)][c[0]['element']] += 1; cp += pts.get((c[0]['element'], gw), 0) * (c[0]['multiplier'] - 1 if c[0]['multiplier'] > 1 else 0); capn.append(c[0]['element'])
        if gw == LAST:
            for x in pk: own[g][x['element']] += 1
        st = [x for x in pk if x['position'] <= 11]
        form['-'.join(str(sum(1 for x in st if EL[x['element']]['element_type'] == t)) for t in (2, 3, 4))] += 1
        prem.append(sum(1 for x in pk if price.get((x['element'], gw), EL[x['element']]['now_cost'] / 10) >= 10))
        trip.append(sum(1 for v in Counter(EL[x['element']]['team'] for x in pk).values() if v == 3))
        benchcost.append(sum(price.get((x['element'], gw), EL[x['element']]['now_cost'] / 10) for x in pk if x['position'] > 11))
        for x in pk: spend[POS[EL[x['element']]['element_type']]] += price.get((x['element'], gw), EL[x['element']]['now_cost'] / 10)
    k = max(1, len(capn))
    r.update({'captain_bonus': cp, 'captains_used': len(set(capn)), 'premiums': np.mean(prem) if prem else np.nan, 'triple_ups': np.mean(trip) if trip else np.nan, 'bench_cost': np.mean(benchcost) if benchcost else np.nan,
              'formation': form.most_common(1)[0][0] if form else '', **{f'spend_{q}': spend[q] / k for q in POS.values()}})
    rows.append(r)
R = pd.DataFrame(rows); pd.set_option('display.width', 250)
num = ['total', 'started', 'transfers', 'hits', 'bench', 'captain_bonus', 'captains_used', 'chips_used', 'value', 'bank', 'premiums', 'triple_ups', 'bench_cost', 'spend_GKP', 'spend_DEF', 'spend_MID', 'spend_FWD']
print(R.groupby('group')[num].mean().round(2).T.to_string())
print('formations:', {g: R[R.group == g].formation.value_counts(normalize=True).round(2).head(4).to_dict() for g in n})
print('chips (share of group, by gameweek):')
for g in n: print(' ', g, sorted([(k[0], k[1], round(v / n[g], 2)) for k, v in chips[g].items() if v / n[g] >= 0.08], key=lambda x: (x[0], x[1])))
print('captain per gameweek: top pick and its share')
for gw in range(1, LAST + 1): print(' ', gw, {g: [(EL[i]['web_name'], round(v / sum(cap[(g, gw)].values()), 2)) for i, v in cap[(g, gw)].most_common(2)] for g in n}, 'pts', {EL[i]['web_name']: pts.get((i, gw)) for i, _ in cap[('Top 200', gw)].most_common(2)})
allown = {e['id']: float(e['selected_by_percent']) for e in b['elements']}
t = [(EL[i]['web_name'], team[EL[i]['team']], POS[EL[i]['element_type']], EL[i]['now_cost'] / 10, round(100 * v / n['Top 200']), round(100 * own['Rank 100k-1M'][i] / n['Rank 100k-1M']), allown[i], EL[i]['total_points']) for i, v in own['Top 200'].items()]
print('Top 200 most owned at GW11 (name, club, pos, price, top200 %, 100k-1M %, everyone %, season pts):')
for x in sorted(t, key=lambda x: -x[4])[:22]: print('  ', x)
print('biggest gaps top200 minus everyone:'); [print('  ', x) for x in sorted(t, key=lambda x: -(x[4] - x[6]))[:8]]
low = [(EL[i]['web_name'], round(100 * own['Top 200'][i] / n['Top 200']), allown[i], EL[i]['total_points']) for i in allown if allown[i] >= 15]
print('popular players the top 200 avoid:', sorted(low, key=lambda x: x[1] - x[2])[:8])
R.to_json('data/mgr_summary.json', orient='records')

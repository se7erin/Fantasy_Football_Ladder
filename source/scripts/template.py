# The current consensus of proven managers, set beside your squad. "Good managers" = top tenth of a random sample of active managers
# by points through the last finished gameweek; a manager on a Free Hit this week is read from the week before.
import json, os
from collections import Counter
b = json.load(open('data/bootstrap.json')); EL = {e['id']: e for e in b['elements']}; POS = {1: 'GKP', 2: 'DEF', 3: 'MID', 4: 'FWD'}; team = {t['id']: t['short_name'] for t in b['teams']}
P = {p['id']: p for p in json.load(open('data/players.json'))['rows']}
def owners(ids, folder, gw):
    c = Counter(); cap = Counter(); n = 0
    for e in ids:
        for g in (gw, gw - 1):
            p = f'{folder}/p_{e}_{g}.json'
            if not os.path.exists(p): continue
            d = json.load(open(p))
            if 'picks' not in d or d.get('active_chip') == 'freehit': continue
            n += 1
            for x in d['picks']:
                c[x['element']] += 1
                if x['is_captain']: cap[x['element']] += 1
            break
    return {i: 100 * v / n for i, v in c.items()}, {i: 100 * v / n for i, v in cap.items()}, n
good, gcap, n1 = owners(json.load(open('data/rnd/proven.json'))['12'], 'data/rnd', 12)
t200 = []
for f in os.listdir('data/mgr'):
    if f.startswith('st_') and int(f[3:-5]) <= 4: t200 += [r['entry'] for r in json.load(open(f'data/mgr/{f}'))['standings']['results']]
top, tcap, n2 = owners(t200, 'data/mgr', 11)
mine = {r['id'] for r in json.load(open('data/myteam.json'))['rows']}
rows = []
for i in set(good) | set(top) | mine:
    e = EL[i]; p = P.get(i, {})
    rows.append({'id': i, 'player': e['web_name'], 'team': team[e['team']], 'pos': POS[e['element_type']], 'price': e['now_cost'] / 10, 'good_pct': round(good.get(i, 0), 1), 'top200_pct': round(top.get(i, 0), 1),
                 'everyone_pct': float(e['selected_by_percent']), 'good_captain_pct': round(gcap.get(i, 0), 1), 'yours': 'Yes' if i in mine else '', 'xp_5': p.get('xp_5'), 'next': p.get('next', ''), 'avail': p.get('avail', ''), 'total': e['total_points']})
rows.sort(key=lambda r: -r['good_pct'])
keep = [r for r in rows if r['good_pct'] >= 8 or r['top200_pct'] >= 15 or r['yours']]
meta = [{'label': 'template.py', 'value': open(__file__).read(), 'type': 'code', 'lang': 'python'}, {'label': 'Input', 'value': f'{n1} proven managers from a random sample of 18,000 entry numbers; {n2} of the top 200 overall; public team pages'}]
json.dump({'rows': keep, 'meta': meta}, open('data/template.json', 'w'), ensure_ascii=False, separators=(',', ':'))
print(n1, n2, len(keep))
for r in keep[:24]: print(f"{r['player']:14}{r['team']:4}{r['pos']:4}{r['price']:5} good {r['good_pct']:5} top200 {r['top200_pct']:5} all {r['everyone_pct']:5} cap {r['good_captain_pct']:5} {r['yours']:3} xp5 {r['xp_5']} {r['avail']}")
print('YOURS:', [(r['player'], r['good_pct'], r['top200_pct']) for r in sorted(keep, key=lambda r: r['good_pct']) if r['yours']])
bank = 1.4
print('MISSING:', [(r['player'], r['pos'], r['price'], r['good_pct'], r['top200_pct']) for r in keep if not r['yours']][:10])

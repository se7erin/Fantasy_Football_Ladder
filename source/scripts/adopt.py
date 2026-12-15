# What do players look like just before good managers buy them?
# Panel = 700 managers (top 200 overall + 500 ranked 100k-1M). A "buy" in gameweek g+1 = in the squad at g+1 but not at g (Free Hit weeks skipped).
# Indicators are measured after gameweek g, i.e. what a manager could see before the g+1 deadline.
import json, os, sys, numpy as np, pandas as pd
from collections import Counter, defaultdict
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import roc_auc_score
b = json.load(open('data/bootstrap.json')); EL = {e['id']: e for e in b['elements']}; team = {t['id']: t['short_name'] for t in b['teams']}; POS = {1: 'GKP', 2: 'DEF', 3: 'MID', 4: 'FWD'}
LAST = 11
# --- panel squads
ents = []
for f in os.listdir('data/mgr'):
    if f.startswith('st_') and int(f[3:-5]) <= 20000: ents += [r['entry'] for r in json.load(open(f'data/mgr/{f}'))['standings']['results']]
sq = {}
for e in ents:
    for g in range(1, LAST + 1):
        d = json.load(open(f'data/mgr/p_{e}_{g}.json'))
        if 'picks' in d and d.get('active_chip') != 'freehit': sq[(e, g)] = {x['element'] for x in d['picks']}
buys = defaultdict(Counter); sells = defaultdict(Counter); owns = defaultdict(Counter); nT = Counter(); nO = Counter()
for (e, g), s in sq.items():
    nO[g] += 1
    for i in s: owns[g][i] += 1
    if (e, g - 1) in sq:
        nT[g] += 1
        for i in s - sq[(e, g - 1)]: buys[g][i] += 1
        for i in sq[(e, g - 1)] - s: sells[g][i] += 1
# --- player match rows this season
H = {}
for e in b['elements']:
    p = f"data/hist/{e['id']}.json"
    if os.path.exists(p): H[e['id']] = {m['round']: m for m in json.load(open(p))}
fx = json.load(open('data/fixtures.json'))
conc = defaultdict(list); tpts = defaultdict(list); nxt = defaultdict(dict)
for f in sorted(fx, key=lambda f: f['kickoff_time'] or ''):
    if f['event'] is None: continue
    nxt[f['team_h']][f['event']] = (f['team_a'], 1); nxt[f['team_a']][f['event']] = (f['team_h'], 0)
    if f['finished'] and f['event'] <= LAST:
        conc[f['team_h']].append((f['event'], f['team_a_score'])); conc[f['team_a']].append((f['event'], f['team_h_score']))
        hs, as_ = f['team_h_score'], f['team_a_score']; tpts[f['team_h']].append((f['event'], 3 if hs > as_ else 1 if hs == as_ else 0)); tpts[f['team_a']].append((f['event'], 3 if as_ > hs else 1 if hs == as_ else 0))
gapg = lambda t, g: np.mean([c for ev, c in conc[t] if ev <= g]) if any(ev <= g for ev, _ in conc[t]) else np.nan
rows = []
for i, h in H.items():
    e = EL[i]
    for g in range(3, LAST + 1):                  # indicators after g, buying into g+1 (the last g has no outcome yet)
        last3 = [h[r] for r in (g - 2, g - 1, g) if r in h]; prev3 = [h[r] for r in (g - 5, g - 4, g - 3) if r in h]
        if len(last3) < 3 or g + 1 not in h: continue
        mins = sum(m['minutes'] for m in last3)
        if mins == 0 and owns[g][i] / nO[g] < 0.03: continue        # keep owned players even when they stop playing: that is when they get sold
        f = lambda k: sum(float(m[k]) for m in last3)
        opp = [nxt[e['team']].get(r) for r in (g + 1, g + 2, g + 3)]; opp = [o for o in opp if o]
        rows.append({'id': i, 'g': g, 'player': e['web_name'], 'team': team[e['team']], 'pos': POS[e['element_type']],
            'pts_last': h[g]['total_points'], 'pts_3': f('total_points') / 3, 'haul_last': int(h[g]['total_points'] >= 9), 'mins_3': mins / 3, 'starts_3': f('starts'),
            'mins_rise': mins / 3 - (sum(m['minutes'] for m in prev3) / len(prev3) if prev3 else 0), 'xgi_3': f('expected_goal_involvements'), 'returns_3': f('goals_scored') + f('assists'),
            'luck_3': f('goals_scored') + f('assists') - f('expected_goal_involvements'), 'bonus_3': f('bonus'), 'ict_3': f('ict_index'), 'threat_3': f('threat'), 'creativity_3': f('creativity'),
            'defcon_3': f('defensive_contribution'), 'cs_3': f('clean_sheets'), 'price': h[g + 1]['value'] / 10, 'price_rise_3': (h[g + 1]['value'] - h[g - 2]['value']) / 10,
            'own_all': 100 * h[g]['selected'] / 11.3e6, 'crowd_net_prev': 100 * (h[g]['transfers_in'] - h[g]['transfers_out']) / 11.3e6,
            'opp_conceded_next3': np.mean([gapg(o[0], g) for o in opp]) if opp else np.nan, 'home_next3': sum(o[1] for o in opp), 'team_form_4': sum(p for ev, p in tpts[e['team']] if g - 3 <= ev <= g),
            'mins_last': h[g]['minutes'], 'blanks_3': sum(1 for m in last3 if m['total_points'] <= 2), 'sell_rate': 100 * sells[g + 1][i] / nT[g + 1] if nT[g + 1] else np.nan,
            'panel_own_before': 100 * owns[g][i] / nO[g], 'buy_rate': 100 * buys[g + 1][i] / nT[g + 1] if nT[g + 1] else np.nan, 'crowd_buy_next': 100 * h[g + 1]['transfers_in'] / 11.3e6,
            'pts_before3': f('total_points'), 'pts_after3': sum(h[r]['total_points'] for r in (g + 1, g + 2, g + 3) if r in h) if g + 3 <= LAST else np.nan, 'pts_next': h[g + 1]['total_points']})
ALLR = pd.DataFrame(rows); ALLR.to_pickle('data/adopt_all.pkl'); NOW = ALLR[ALLR.g == LAST].copy(); A = ALLR[ALLR.g < LAST].copy(); A['adopted'] = (A.buy_rate >= 5).astype(int)
print('player-weeks', len(A), 'adoption events (5%+ of the panel bought in one week):', int(A.adopted.sum()))
ev = A[A.adopted == 1].sort_values('buy_rate', ascending=False)
print(ev[['g', 'player', 'team', 'pos', 'price', 'buy_rate', 'panel_own_before', 'own_all', 'pts_last', 'pts_3', 'xgi_3', 'mins_3', 'price_rise_3', 'opp_conceded_next3', 'pts_after3']].head(25).round(1).to_string(index=False))
IND = ['pts_last', 'pts_3', 'haul_last', 'mins_3', 'starts_3', 'mins_rise', 'xgi_3', 'returns_3', 'luck_3', 'bonus_3', 'ict_3', 'threat_3', 'creativity_3', 'defcon_3', 'cs_3', 'price', 'price_rise_3', 'own_all', 'crowd_net_prev', 'opp_conceded_next3', 'home_next3', 'team_form_4', 'panel_own_before']
tab = []
for c in IND:
    x = A[[c, 'adopted']].dropna()
    tab.append({'indicator': c, 'bought': round(float(x[x.adopted == 1][c].mean()), 2), 'not_bought': round(float(x[x.adopted == 0][c].mean()), 2), 'auc': round(float(roc_auc_score(x.adopted, x[c])), 3)})
tab.sort(key=lambda r: -abs(r['auc'] - 0.5))
print(pd.DataFrame(tab).to_string(index=False))
# all indicators together, each gameweek predicted from the others
pred = pd.Series(np.nan, index=A.index)
for g in sorted(A.g.unique()):
    m = HistGradientBoostingClassifier(max_iter=150, learning_rate=0.06, max_leaf_nodes=8, min_samples_leaf=20, random_state=0).fit(A.loc[A.g != g, IND], A.loc[A.g != g, 'adopted'])
    pred[A.g == g] = m.predict_proba(A.loc[A.g == g, IND])[:, 1]
A['score'] = pred; print('all indicators together, held-out gameweeks: AUC', round(roc_auc_score(A.adopted, A.score), 3), '| share of real buys in the top 20 scores each week:', round(float(np.mean([A[A.g == g].nlargest(20, 'score').adopted.sum() / max(1, A[A.g == g].adopted.sum()) for g in A.g.unique()])), 2))
# did buying pay? before/after points for panel buys, crowd-only buys, everyone else
A['crowd_top'] = A.groupby('g')['crowd_buy_next'].rank(ascending=False) <= 15
grp = np.where(A.adopted == 1, 'Bought by good managers', np.where(A.crowd_top, 'Bought mainly by the crowd', 'Others who played'))
pay = A.assign(group=grp).groupby('group').agg(player_weeks=('g', 'size'), pts_before3=('pts_before3', 'mean'), pts_next=('pts_next', 'mean'), pts_after3=('pts_after3', 'mean'), price=('price', 'mean')).round(2)
print(pay.to_string())
A.to_pickle('data/adopt.pkl'); json.dump({'indicators': tab, 'pay': pay.reset_index().to_dict('records')}, open('data/adopt_summary.json', 'w'))

# --- watchlist: who looks like the next buy, after the last finished gameweek
m = HistGradientBoostingClassifier(max_iter=150, learning_rate=0.06, max_leaf_nodes=8, min_samples_leaf=20, random_state=0).fit(A[IND], A['adopted'])
NOW['score'] = m.predict_proba(NOW[IND])[:, 1]
T = {r['id']: r for r in json.load(open('data/template.json'))['rows']}
el11 = json.load(open('data/rnd/elite.json'))['11']; c = Counter(); n = 0
for e in el11:
    d = json.load(open(f'data/rnd/p_{e}_11.json'))
    if 'picks' in d and d.get('active_chip') != 'freehit':
        n += 1
        for x in d['picks']: c[x['element']] += 1
NOW['proven_now'] = [T.get(i, {}).get('good_pct', 0.0) for i in NOW.id]; NOW['proven_change'] = [round(T.get(i, {}).get('good_pct', 0.0) - 100 * c[i] / n, 1) for i in NOW.id]
mine = {r['id'] for r in json.load(open('data/myteam.json'))['rows']}; NOW['yours'] = ['Yes' if i in mine else '' for i in NOW.id]
P = {p['id']: p for p in json.load(open('data/players.json'))['rows']}
NOW['avail'] = [P.get(i, {}).get('avail', '') for i in NOW.id]; NOW['next'] = [P.get(i, {}).get('next', '') for i in NOW.id]; NOW['xp_5'] = [P.get(i, {}).get('xp_5') for i in NOW.id]
W = NOW[(NOW.proven_now < 35) & (NOW.avail != 'Out')].sort_values('score', ascending=False).head(15)
keep = ['id', 'player', 'team', 'pos', 'price', 'score', 'proven_now', 'proven_change', 'own_all', 'pts_3', 'xgi_3', 'luck_3', 'mins_3', 'mins_rise', 'price_rise_3', 'next', 'xp_5', 'yours', 'avail']
out = W[keep].round(2); out['score'] = (100 * out['score']).round(0)
print(out.to_string(index=False))
print('biggest movers among proven managers, GW11 to GW12:'); mv = NOW.sort_values('proven_change'); print(mv[['player', 'proven_now', 'proven_change']].head(6).to_string(index=False)); print(mv[['player', 'proven_now', 'proven_change']].tail(8).to_string(index=False))
meta = [{'label': 'adopt.py', 'value': open(sys.argv[0]).read(), 'type': 'code', 'lang': 'python'}, {'label': 'Input', 'value': 'weekly squads of 700 managers (top 200 overall and 500 ranked 100k-1M), player match data from the game'}]
json.dump({'rows': json.loads(out.to_json(orient='records')), 'meta': meta}, open('data/watch.json', 'w'), ensure_ascii=False, separators=(',', ':'))

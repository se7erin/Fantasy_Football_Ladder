import json, os, numpy as np, pandas as pd
from collections import Counter
from sklearn.metrics import roc_auc_score
A = pd.read_pickle('data/adopt.pkl'); b = json.load(open('data/bootstrap.json')); EL = {e['id']: e for e in b['elements']}
A['group'] = np.where(A.adopted == 1, 'good', np.where(A.crowd_top, 'crowd', 'other'))
# 1) among players in form that somebody is buying: what separates the good managers' buys from the crowd's?
hot = A[A.group != 'other']; cols = ['pts_3', 'pts_last', 'haul_last', 'returns_3', 'xgi_3', 'luck_3', 'threat_3', 'creativity_3', 'bonus_3', 'mins_3', 'starts_3', 'mins_rise', 'price', 'price_rise_3', 'own_all', 'panel_own_before', 'team_form_4', 'opp_conceded_next3', 'home_next3', 'cs_3', 'defcon_3']
t = []
for c in cols:
    x = hot[[c, 'adopted']].dropna(); t.append((c, round(x[x.adopted == 1][c].mean(), 2), round(x[x.adopted == 0][c].mean(), 2), round(roc_auc_score(x.adopted, x[c]), 2)))
print('good managers\' buys vs crowd-only buys (indicator, good, crowd, auc):'); [print('  ', r) for r in sorted(t, key=lambda r: -abs(r[3] - 0.5))]
print('positions good:', hot[hot.adopted == 1].pos.value_counts(normalize=True).round(2).to_dict(), 'crowd:', hot[hot.adopted == 0].pos.value_counts(normalize=True).round(2).to_dict())
print('crowd-only examples:', hot[hot.adopted == 0].sort_values('crowd_buy_next', ascending=False)[['g', 'player', 'pos', 'price', 'pts_last', 'pts_3', 'xgi_3', 'luck_3', 'mins_3', 'own_all', 'pts_after3']].head(14).round(1).to_string(index=False))
# 2) no-hindsight check: buys by the top tenth of the random sample (defined by points through the week before)
code = {e['id']: e['code'] for e in b['elements']}; el = {int(g): v for g, v in json.load(open('data/rnd/elite.json')).items()}; eo = {}
for g, es in el.items():
    c = Counter(); n = 0
    for e in es:
        d = json.load(open(f'data/rnd/p_{e}_{g}.json'))
        if 'picks' in d and d.get('active_chip') != 'freehit':
            n += 1
            for x in d['picks']: c[x['element']] += 1
    eo[g] = {i: 100 * v / n for i, v in c.items()}
A['e_rise'] = [eo[g + 1].get(i, 0) - eo[g].get(i, 0) if g in eo and g + 1 in eo else np.nan for i, g in zip(A.id, A.g)]
B = A.dropna(subset=['e_rise']); B = B.assign(grp=np.where(B.e_rise >= 4, 'Rising with proven managers', np.where(B.crowd_top, 'Bought mainly by the crowd', 'Others who played')))
print(B.groupby('grp').agg(n=('g', 'size'), before3=('pts_before3', 'mean'), next1=('pts_next', 'mean'), after3=('pts_after3', 'mean'), xgi_3=('xgi_3', 'mean'), luck_3=('luck_3', 'mean'), mins_3=('mins_3', 'mean'), price=('price', 'mean'), own_all=('own_all', 'mean')).round(2).to_string())
# 3) the road to "household": players in 50%+ of the panel by GW11 - when did they get there, and what had they done by then?
own = A.pivot_table(index='id', columns='g', values='panel_own_before'); fin = A[A.g == A.g.max()].set_index('id')
house = [i for i in own.index if own.loc[i].max() >= 50]
for i in house:
    r = A[A.id == i].sort_values('g'); first = r[r.panel_own_before >= 30].g.min(); pre = r[r.g == max(r.g.min(), (first if first == first else r.g.min()) - 1)].iloc[0]
    print(f"{EL[i]['web_name']:13} panel own by gw: {[int(round(v)) for v in r.panel_own_before]} | everyone: {[int(round(v)) for v in r.own_all]} | buy weeks: {[(int(g) + 1, round(v)) for g, v in zip(r.g, r.buy_rate) if v >= 5]}")

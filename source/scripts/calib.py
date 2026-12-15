import sys, numpy as np, pandas as pd, json
src = open('scripts/model.py').read().split("report = []")[0]
sys.argv = ['scripts/model.py', 'data']; exec(src)
# 1) Brighton this season: goals vs expected goals (from player rows)
T = M[M.s == CUR].groupby(['team', 'fixture'], as_index=False).agg(xg=('xg', 'sum'), gf=('gf', 'first'), ga=('ga', 'first'), opp=('opp', 'first'))
T = T.merge(T[['fixture', 'team', 'xg']].rename(columns={'team': 'opp', 'xg': 'xga'}), on=['fixture', 'opp'])
S = T.groupby('team').agg(gf=('gf', 'sum'), xg=('xg', 'sum'), ga=('ga', 'sum'), xga=('xga', 'sum')).round(1)
S['g_minus_xg'] = (S.gf - S.xg).round(1); S['ga_minus_xga'] = (S.ga - S.xga).round(1)
print(S.sort_values('g_minus_xg', ascending=False).head(6).to_string()); print(S.loc[['Brighton']].to_string())
# 2) the features the model sees for De Cuyper and Brighton now
b_ = json.load(open('data/bootstrap.json')); code = {e['web_name']: e['code'] for e in b_['elements']}
f = pget(code['De Cuyper'], CUR * 100 + last + 1)
print('De Cuyper:', {k: round(float(v), 2) for k, v in f.items() if k in ('pts_3', 'pts_6', 'pts_12', 'pts_38', 'min_6', 'min_38', 'xg90_12', 'xa90_12', 'xg90_38', 'xa90_38', 'cs90_12', 'cs90_38', 'gc90_12', 'rows')})
print('Brighton state [xgf,xga,gf,ga,cs,form,v_xgf,v_xga,v_cs] home/away:', [round(float(x), 2) for x in tget('Brighton', CUR * 100 + last + 1, 1)], [round(float(x), 2) for x in tget('Brighton', CUR * 100 + last + 1, 0)])
# 3) calibration on 2025-26: does the model under-predict players from teams on a hot start?
tr, te = (tg['s'] < CUR - 1).values, ((tg['s'] == CUR - 1) & (tg['k'] >= 1)).values
m = fit(X[tr], y[tr]); d = tg[te].assign(pred=m.predict(X[te]), y=y[te], min6=X[te]['min_6'], pts12=X[te]['pts_12'], pts38=X[te]['pts_38'])
d = d[(d.min6 >= 60) & (d.g0.between(9, 16))]
# team points per game before g0 in that season
tm = M[M.s == CUR - 1].groupby(['team', 'fixture'], as_index=False).agg(rnd=('round', 'first'), gf=('gf', 'first'), ga=('ga', 'first'))
tm['tp'] = np.where(tm.gf > tm.ga, 3, np.where(tm.gf == tm.ga, 1, 0))
rk = {}
for g0 in range(9, 17):
    t = tm[tm.rnd < g0].groupby('team').tp.mean().rank(ascending=False)
    for team, r in t.items(): rk[(team, g0)] = r
d['trank'] = [rk.get((t, g)) for t, g in zip(d.team, d.g0)]
d['bucket'] = pd.cut(d.trank, [0, 3, 6, 14, 20], labels=['top 3', '4-6', '7-14', '15-20'])
print(d.groupby('bucket', observed=True).agg(n=('y', 'size'), predicted=('pred', 'mean'), actual=('y', 'mean')).round(3).to_string())
# players running hot: last-12 points well above their long-run level
d['hot'] = pd.cut(d.pts12 - d.pts38, [-9, -0.75, 0.75, 1.5, 9], labels=['cold', 'level', 'warm (+0.75..1.5)', 'hot (+1.5)'])
print(d.groupby('hot', observed=True).agg(n=('y', 'size'), last12=('pts12', 'mean'), longrun=('pts38', 'mean'), predicted=('pred', 'mean'), actual=('y', 'mean')).round(3).to_string())
print(d[(d.trank <= 3)].groupby('hot', observed=True).agg(n=('y', 'size'), last12=('pts12', 'mean'), predicted=('pred', 'mean'), actual=('y', 'mean')).round(3).to_string())

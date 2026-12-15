# Sorts players into Trending, Buy, Hold and Sell from what good managers do.
#   buy signal  = how closely a player's last three games match players just before 5%+ of good managers bought them in one week
#   sell signal = the same for players just before 5%+ of good managers sold them
#   proven managers = top tenth of a random sample of active managers by points through the previous gameweek (no hindsight)
# Rules (fixed before testing):
#   Sell          : ruled out, or sell signal 50+, or proven managers' ownership fell 8+ points last week,
#                   or proven managers have left him (under 5% own him, 4%+ of all managers still do, under 3 points a game lately)
# A player you already own is shown as Hold when the rules say Buy or Trending.
#   Buy           : not Sell, and (40%+ of proven managers own him, or their ownership rose 8+ points last week)
#   Trending : not Sell or Buy, and buy signal 20+
#   Hold          : everything else
import json, os, sys, numpy as np, pandas as pd
from collections import Counter
from sklearn.ensemble import HistGradientBoostingClassifier
A = pd.read_pickle('data/adopt_all.pkl'); b = json.load(open('data/bootstrap.json')); EL = {e['id']: e for e in b['elements']}; LAST = int(A.g.max())
IND = ['pts_last', 'pts_3', 'haul_last', 'mins_3', 'mins_last', 'starts_3', 'mins_rise', 'blanks_3', 'xgi_3', 'returns_3', 'luck_3', 'bonus_3', 'ict_3', 'threat_3', 'creativity_3', 'defcon_3', 'cs_3', 'price', 'price_rise_3', 'own_all', 'crowd_net_prev', 'opp_conceded_next3', 'home_next3', 'team_form_4', 'panel_own_before']
from boxes import tick, BOX
TK = tick(A); NAMES = [n for n, _ in BOX]; A['boxes'] = TK[NAMES].sum(axis=1)
for n in NAMES: A['bx_' + n] = TK[n]
A = A.sort_values(['id', 'g']); A['boxes_prev'] = A.groupby('id').boxes.shift(1); A.loc[A.g - A.groupby('id').g.shift(1) != 1, 'boxes_prev'] = np.nan
A['bought'] = (A.buy_rate >= 5).astype(float); A['sold'] = (A.sell_rate >= 5).astype(float)
def signals(train, target):
    out = {}
    for name in ('bought', 'sold'):
        m = HistGradientBoostingClassifier(max_iter=150, learning_rate=0.06, max_leaf_nodes=8, min_samples_leaf=20, random_state=0).fit(train[IND], train[name])
        out[name] = 100 * m.predict_proba(target[IND])[:, 1]
    return out['bought'], out['sold']
def squad(e, gw):
    p = f'data/rnd/p_{e}_{gw}.json'
    if not os.path.exists(p): return None
    d = json.load(open(p))
    return None if 'picks' not in d or d.get('active_chip') == 'freehit' else {x['element'] for x in d['picks']}
PROVEN = {int(g): v for g, v in json.load(open('data/rnd/proven.json')).items()}       # top tenth of ~14,000 active managers by points through g-1
OWN = {}; CHG = {}
for g, es in PROVEN.items():
    now = Counter(); a = Counter(); bfr = Counter(); n = nb = 0
    for e in es:
        s1 = squad(e, g); s0 = squad(e, g - 1)
        if s1 is None: continue
        n += 1; now.update(s1)
        if s0 is not None: nb += 1; a.update(s1); bfr.update(s0)      # change is measured on the same managers in both weeks
    OWN[g] = {i: 100 * v / n for i, v in now.items()}; CHG[g] = {i: 100 * (a[i] - bfr[i]) / nb for i in set(a) | set(bfr)}
EO = OWN
band = lambda v: 'High' if v >= 50 else 'Medium' if v >= 20 else 'Low'
def label(buy, sell, own, chg, out, own_all=0, pts3=9):
    if out or sell >= 50 or chg <= -8 or (own < 5 and own_all >= 4 and pts3 < 3): return 'Sell'
    if own >= 40 or chg >= 8: return 'Buy'
    if buy >= 20: return 'Trending'
    return 'Hold'
# --- test without hindsight: at each gameweek, signals trained only on earlier weeks, ownership as it stood, then what the players scored next
test = []; HIST = []
for g in range(6, LAST + 1):
    cur = A[A.g == g].copy(); tr = A[(A.g < g) & A.buy_rate.notna()]
    cur['buy_signal'], cur['sell_signal'] = signals(tr, cur)
    cur['own'] = [OWN[g].get(i, 0) for i in cur.id]; cur['chg'] = [CHG[g].get(i, 0) for i in cur.id]
    cur['group'] = [label(bs, ss, o, c, False, oa, p3) for bs, ss, o, c, oa, p3 in zip(cur.buy_signal, cur.sell_signal, cur.own, cur.chg, cur.own_all, cur.pts_3)]
    HIST.append(cur[['id', 'g', 'group']].assign(gw=g + 1))           # the label a manager would have seen before gameweek g+1
    if g < LAST: test.append(cur)
TA = pd.concat(test); T = TA[(TA.own >= 3) | (TA.group != 'Hold')]          # holds only count if somebody good owns them
def edge(grp, T=None, col='group'):
    T = globals()['T'] if T is None else T
    d = []; H_ = T[T[col] == 'Hold']
    for r in T[T[col] == grp].itertuples():
        m = H_[(H_.g == r.g) & (H_.pos == r.pos) & ((H_.price - r.price).abs() <= 1.0)]
        if len(m): d.append(r.pts_next - m.pts_next.mean())
    return round(float(np.mean(d)), 2) if d else None
res = T.groupby('group').agg(players=('id', 'nunique'), player_weeks=('g', 'size'), points_next_game=('pts_next', 'mean'), points_next_3=('pts_after3', 'mean'), points_last_3=('pts_before3', 'mean')).round(2).reindex(['Trending', 'Buy', 'Hold', 'Sell']).reset_index()
res['vs_similar_holds'] = [None if g == 'Hold' else edge(g) for g in res.group]
print(res.to_string(index=False)); print('gameweeks tested:', sorted(T.g.unique() + 1))
# --- the same test with labels from boxes alone: all six = Buy, four or five and rising = Trending, two or fewer = Sell
TA['alt'] = ['Buy' if k == 6 else 'Sell' if k <= 2 else 'Trending' if (k >= 4 and kp < k) else 'Hold' for k, kp in zip(TA.boxes, TA.boxes_prev)]
TB = TA[(TA.own >= 3) | TA.alt.isin(['Buy', 'Trending'])]
rule = []
for nm, F, col in (('Labels used here (proven managers plus signals)', T, 'group'), ('Labels from boxes alone', TB, 'alt')):
    for grp in ('Trending', 'Buy', 'Sell'):
        f = F[F[col] == grp]; rule.append({'rule': nm, 'group': grp, 'players': int(f.id.nunique()), 'points_next_game': round(float(f.pts_next.mean()), 1), 'vs_similar_holds': edge(grp, F, col)})
print(pd.DataFrame(rule).to_string(index=False))
D = A[A.buy_rate.notna()]; O = D[D.panel_own_before >= 10]
bt = D.groupby('boxes').agg(players=('id', 'nunique'), player_weeks=('id', 'size'), bought_pct=('bought', lambda v: 100 * v.mean()), points_next_game=('pts_next', 'mean'), points_next_3=('pts_after3', 'mean')).round(1).reset_index()
so = O.groupby('boxes').agg(owned_weeks=('id', 'size'), sold_pct=('sold', lambda v: 100 * v.mean())).round(0).reset_index(); bt = bt.merge(so, how='left'); print(bt.to_string(index=False))
rec = []
for g, f in T.groupby('g'):
    a = f.groupby('group').pts_next.mean(); c = f.groupby('group').size()
    rec.append({'gw': int(g) + 1, 'kind': 'Replayed', 'buy_players': int(c.get('Buy', 0)), 'buy_points': round(float(a.get('Buy', np.nan)), 1), 'hold_points': round(float(a.get('Hold', np.nan)), 1), 'sell_points': round(float(a.get('Sell', np.nan)), 1),
                'buy_beat_hold': 'Yes' if a.get('Buy', 0) > a.get('Hold', 0) else 'No'})
# --- today
NOW = A[A.g == LAST].copy(); tr = A[A.buy_rate.notna()]; NOW['buy_signal'], NOW['sell_signal'] = signals(tr, NOW)
NOW['proven_now'] = [OWN[LAST + 1].get(i, 0) for i in NOW.id]; NOW['proven_change'] = [CHG[LAST + 1].get(i, 0) for i in NOW.id]
P = {p['id']: p for p in json.load(open('data/players.json'))['rows']}; mine = {r['id'] for r in json.load(open('data/myteam.json'))['rows']}
NOW['avail'] = [P.get(i, {}).get('avail', '') for i in NOW.id]; NOW['next'] = [P.get(i, {}).get('next', '') for i in NOW.id]; NOW['xp_5'] = [P.get(i, {}).get('xp_5') for i in NOW.id]; NOW['yours'] = ['Yes' if i in mine else '' for i in NOW.id]
out = lambda a: a == 'Out' or a in ('25%',)
NOW['group'] = [label(bs, ss, o, c, out(a), oa, p3) for bs, ss, o, c, a, oa, p3 in zip(NOW.buy_signal, NOW.sell_signal, NOW.proven_now, NOW.proven_change, NOW.avail, NOW.own_all, NOW.pts_3)]
def why(r):
    if r.group == 'Sell': return 'Ruled out or a major doubt' if out(r.avail) else f'Proven managers down {abs(r.proven_change):.0f} points this week' if r.proven_change <= -8 else 'Proven managers have left him' if (r.proven_now < 5 and r.sell_signal < 50) else 'Looks like players good managers sell'
    if r.group == 'Buy': return f'Proven managers up {r.proven_change:.0f} points this week' if r.proven_change >= 8 else f'{r.proven_now:.0f}% of proven managers own him'
    if r.group == 'Trending': return 'Fits the pattern before good managers buy'
    return 'No strong signal'
NOW['reason'] = [why(r) for r in NOW.itertuples()]
NOW['buy_band'] = NOW.buy_signal.map(band); NOW['sell_band'] = NOW.sell_signal.map(band)
bank = json.load(open('data/entry/entry_999999999_history_.json'))['current'][-1]['bank'] / 10
def swap(r):
    if r.yours == 'Yes' or r.group not in ('Buy', 'Trending'): return ''
    c = NOW[(NOW.yours == 'Yes') & (NOW.pos == r.pos) & (NOW.price + bank >= r.price - 1e-9)].sort_values('proven_now')
    return c.iloc[0].player if len(c) else 'Not affordable'
NOW['could_replace'] = [swap(r) for r in NOW.itertuples()]
NOW['results_through'] = LAST; NOW['squads_gw'] = LAST + 1; NOW['pulled'] = '28 Nov 2026'
NOW['boxes_text'] = [f'{int(k)} of 6' for k in NOW.boxes]; NOW['missing'] = [', '.join(n for n in NAMES if not getattr(r, 'bx_' + n)) or 'None' for r in NOW.itertuples()]
NOW['signal_group'] = NOW['group']; NOW.loc[(NOW.yours == 'Yes') & NOW.group.isin(['Buy', 'Trending']), 'group'] = 'Hold'
keep = NOW[(NOW.group != 'Hold') | (NOW.yours == 'Yes') | (NOW.proven_now >= 10)].copy()
keep = keep[(keep.group != 'Sell') | (keep.yours == 'Yes') | (keep.proven_now >= 5) | (keep.own_all >= 10)]
order = {'Trending': 0, 'Buy': 1, 'Hold': 2, 'Sell': 3}; keep['order'] = keep.group.map(order)
keep = keep.sort_values(['order', 'proven_now', 'buy_signal'], ascending=[True, False, False])
# --- how each listed player has moved: proven managers' ownership by gameweek, and the label he carried each week
H = pd.concat(HIST); lab = {(i, g): v for i, g, v in zip(H.id, H.gw, H.group)}; NXT = LAST + 2
for i, v in zip(NOW.id, NOW.signal_group): lab[(i, NXT)] = v
ini = {'Trending': 'T', 'Buy': 'B', 'Hold': 'H', 'Sell': 'S'}
keep['decision_gw'] = NXT
keep['path'] = [' '.join(ini.get(lab.get((i, g)), '\u00b7') for g in range(NXT - 4, NXT + 1)) for i in keep.id]
trend = []
for r in keep.itertuples():
    for g in sorted(EO):
        trend.append({'id': r.id, 'player': r.player, 'gw': g, 'proven': round(EO[g].get(r.id, 0.0), 1), 'label': lab.get((r.id, g + 1), ''), 'group': r.group, 'yours': r.yours})
json.dump({'rows': trend, 'meta': [{'label': 'How this was made', 'value': 'groups.py, the same script as the groups source: ownership among proven managers each gameweek, and the label each player carried the week after'}]}, open('data/trend.json', 'w'), ensure_ascii=False, separators=(',', ':'))
# --- boxes ticked by each listed player after each gameweek, and the checklist behind the latest count
bx = []; chk = []
VAL = {'Form': lambda r: f'{r.pts_3:.1f} points a game', 'Returns': lambda r: f'{int(r.returns_3)} goals or assists, {int(r.cs_3)} clean sheet' + ('' if r.cs_3 == 1 else 's'), 'Chances': lambda r: (f'{int(r.bonus_3)} bonus points' if r.pos in ('GKP', 'DEF') else f'{r.xgi_3:.2f} expected goals and assists'),
       'Starts': lambda r: f'{int(r.starts_3)} of 3 started', 'Steady': lambda r: f'{int(r.blanks_3)} blank' + ('' if r.blanks_3 == 1 else 's'), 'Demand': lambda r: ('More bought than sold' if r.crowd_net_prev > 0 else 'More sold than bought')}
for r in keep.itertuples():
    h = A[(A.id == r.id) & (A.g >= LAST - 6)]
    for q in h.itertuples():
        bx.append({'id': r.id, 'player': r.player, 'gw': int(q.g), 'boxes': int(q.boxes), 'ticked': ', '.join(n for n in NAMES if getattr(q, 'bx_' + n)) or 'None', 'label': lab.get((r.id, int(q.g) + (2 if q.g == LAST else 1)), ''), 'group': r.group, 'yours': r.yours})
        if q.g == LAST:
            for o, (n, need) in enumerate(BOX[:6]): chk.append({'key': f'{r.id}-{o}', 'id': r.id, 'player': r.player, 'order': o, 'box': n, 'needs': need[0].upper() + need[1:], 'value': VAL[n](q), 'ticked': 'Yes' if getattr(q, 'bx_' + n) else 'No'})
bmeta = [{'label': 'boxes.py', 'value': open('scripts/boxes.py').read(), 'type': 'code', 'lang': 'python'}, {'label': 'How the boxes were set', 'value': 'Each box is a round number that about three quarters or more of the 59 purchases by good managers in gameweeks 3 to 10 cleared, measured over the three games before the purchase. The thresholds were set after seeing those weeks.'}]
for nm, rows_ in (('boxes', bx), ('checklist', chk), ('boxes_test', json.loads(bt.to_json(orient='records'))), ('boxes_rule', rule)):
    json.dump({'rows': rows_, 'meta': bmeta}, open(f'data/{nm}.json', 'w'), ensure_ascii=False, separators=(',', ':'))
cols = ['id', 'player', 'team', 'pos', 'price', 'group', 'signal_group', 'decision_gw', 'path', 'reason', 'buy_band', 'sell_band', 'could_replace', 'boxes', 'boxes_text', 'missing', 'results_through', 'squads_gw', 'pulled', 'buy_signal', 'sell_signal', 'proven_now', 'proven_change', 'own_all', 'pts_3', 'xgi_3', 'mins_3', 'mins_rise', 'next', 'xp_5', 'yours', 'avail']
rows = json.loads(keep[cols].round(1).to_json(orient='records'))
meta = [{'label': 'groups.py', 'value': open(sys.argv[0]).read(), 'type': 'code', 'lang': 'python'}, {'label': 'Input', 'value': 'weekly squads of 700 good managers for the signals; a random sample of about 14,200 active managers for proven-manager ownership; player match data from the game'}]
json.dump({'rows': rows, 'meta': meta}, open('data/groups.json', 'w'), ensure_ascii=False, separators=(',', ':'))
json.dump({'rows': json.loads(res.to_json(orient='records')), 'meta': meta}, open('data/groups_test.json', 'w'), ensure_ascii=False, separators=(',', ':'))
rec.append({'gw': NXT, 'kind': 'Live, awaiting results', 'buy_players': int((NOW.signal_group == 'Buy').sum()), 'buy_points': None, 'hold_points': None, 'sell_points': None, 'buy_beat_hold': ''})
json.dump({'rows': rec, 'meta': meta}, open('data/record.json', 'w'), ensure_ascii=False, separators=(',', ':'))
json.dump({'pulled': '28 Nov 2026', 'decision_gw': NXT, 'labels': {str(i): g for i, g in zip(NOW.id, NOW.signal_group)}}, open(f'data/live_labels_gw{NXT}.json', 'w'))
print(keep.group.value_counts().to_dict())
for gname in order:
    print('==', gname); print(keep[keep.group == gname][['player', 'team', 'pos', 'price', 'buy_signal', 'sell_signal', 'proven_now', 'proven_change', 'own_all', 'pts_3', 'yours', 'reason']].head(14).round(1).to_string(index=False))
print('== YOUR SQUAD'); print(keep[keep.yours == 'Yes'][['player', 'group', 'reason', 'buy_signal', 'sell_signal', 'proven_now', 'proven_change', 'pts_3', 'mins_3']].round(1).to_string(index=False))

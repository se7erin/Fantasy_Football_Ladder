# Sorts players into Trending, Buy, Hold, Warning and Sell from six boxes and what proven managers do.
#   boxes           = how many of six things a player's last three games share with players just before good managers bought them (boxes.py)
#   proven managers = top tenth of a random sample of active managers by points through the previous gameweek (no hindsight)
# Rules, first match wins:
#   Sell     : ruled out, or proven managers' ownership fell 8+ points last week, or 2 or fewer boxes while under 20% of proven managers own him
#   Buy      : 5 or 6 boxes, and 30%+ of proven managers own him or their ownership rose 8+ points last week;
#              or all 6 boxes three weeks running with their ownership rising at all
#   Warning  : 20%+ of proven managers own him but he ticks 3 or fewer boxes
#   Trending : all 6 boxes, and proven managers' ownership rose 1.5+ points last week, or 0.5+ if he has ticked all 6 two weeks running
#   Hold     : everything else
# Labels are the same whether or not you own the player.
# A second model ignores managers altogether (boxes only). It is a ladder with memory: a player's label depends on last week's label
# and on his boxes in the last three weeks (k = this week, k1 = last week, s3 = the three weeks added up, out of 18).
#   Buy      : from anywhere, when k and k1 are both 5+ and s3 is 16+ (6,6,5 or 4,6,6 or 5,5,6). He stays Buy while k is 5+.
#   Must have: a Buy whose last three weeks were all on 6 boxes. It is still a Buy for the ladder; one week on 5 makes it a plain Buy again.
#   Hold     : a Buy whose latest week fell to 4 or fewer. Back to Buy only by meeting the Buy test again.
#   Warning  : a Hold with k of 3 or fewer, or s3 of 11 or fewer. Back to Hold with a week on 5+.
#   Sell     : a Warning with k of 3 or fewer, or s3 of 8 or fewer; also anyone ruled out. A sold player has to climb the ladder again.
#   Watch    : a Sell with a week on 5+.
#   Trending : a Watch with a week on all 6 (a week on 5 keeps him on Watch). A Trending week on 5 or 4 drops him back to Watch; 3 or fewer, or a Watch week under 5, to Sell.
# One step down a week at most, so a long-standing Buy passes through Hold and Warning before Sell.
import json, os, sys, numpy as np, pandas as pd
from collections import Counter
A = pd.read_pickle('data/adopt_all.pkl'); b = json.load(open('data/bootstrap.json')); EL = {e['id']: e for e in b['elements']}; LAST = int(A.g.max())
from boxes import tick, BOX
TK = tick(A); NAMES = [n for n, _ in BOX]; A['boxes'] = TK[NAMES].sum(axis=1)
for n in NAMES: A['bx_' + n] = TK[n]
A = A.sort_values(['id', 'g']); A['boxes_prev'] = A.groupby('id').boxes.shift(1); A.loc[A.g - A.groupby('id').g.shift(1) != 1, 'boxes_prev'] = np.nan
A['run6'] = A.groupby('id').boxes.transform(lambda v: (v == 6).astype(int).groupby((v != 6).cumsum()).cumsum())      # weeks running on all six boxes (a missed week does not break it)
_hi = (A.boxes >= 5).astype(int)
A['hi_prev5'] = _hi.groupby(A.id).transform(lambda v: v.shift(1).rolling(5, min_periods=1).sum()).fillna(0)      # of his previous five weeks, how many on 5+ boxes
A['run5'] = A.groupby('id').boxes.transform(lambda v: (v >= 5).astype(int).groupby((v < 5).cumsum()).cumsum())
A['bought'] = (A.buy_rate >= 5).astype(float); A['sold'] = (A.sell_rate >= 5).astype(float)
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
def label(k, own, chg, run=0, out=False):
    if out or chg <= -8 or (k <= 2 and own < 20): return 'Sell'
    if (k >= 5 and (own >= 30 or chg >= 8)) or (run >= 3 and chg > 0): return 'Buy'
    if own >= 20 and k <= 3: return 'Warning'
    if k == 6 and (chg >= 1.5 or (run >= 2 and chg >= 0.5)): return 'Trending'
    return 'Hold'
GROUPS = ['Trending', 'Buy', 'Hold', 'Warning', 'Sell']
def ladder(ks):
    out_ = []; st = None; hist = []
    for k in ks:
        hist.append(k); k1 = hist[-2] if len(hist) > 1 else k; k2 = hist[-3] if len(hist) > 2 else k1; s3 = k + k1 + k2
        if st is None: st = 'Hold' if k >= 5 else 'Sell'                      # first week on record
        if k >= 5 and k1 >= 5 and s3 >= 16 and len(hist) > 1: st = 'Buy'
        elif st == 'Buy': st = 'Buy' if k >= 5 else 'Hold'
        elif st == 'Hold': st = 'Warning' if (k <= 3 or s3 <= 11) else 'Hold'
        elif st == 'Warning': st = 'Hold' if k >= 5 else 'Sell' if (k <= 3 or s3 <= 8) else 'Warning'
        elif st == 'Sell': st = 'Watch' if k >= 5 else 'Sell'
        elif st == 'Watch': st = 'Trending' if k == 6 else 'Watch' if k == 5 else 'Sell'
        elif st == 'Trending': st = 'Trending' if k == 6 else 'Watch' if k >= 4 else 'Sell'
        out_.append(('Must have' if (st == 'Buy' and s3 == 18 and len(hist) > 2) else st, s3, k2, k1))
    return out_
_L = A.groupby('id').boxes.transform(lambda v: pd.Series(ladder(list(v)), index=v.index))
A['state_b'] = [t[0] for t in _L]; A['boxes_3wk'] = [int(t[1]) for t in _L]; A['last3'] = [f'{int(t[2])}, {int(t[3])}, {int(k)}' for t, k in zip(_L, A.boxes)]
# --- test without hindsight: at each gameweek, signals trained only on earlier weeks, ownership as it stood, then what the players scored next
test = []; HIST = []
for g in range(6, LAST + 1):
    cur = A[A.g == g].copy()
    cur['own'] = [OWN[g].get(i, 0) for i in cur.id]; cur['chg'] = [CHG[g].get(i, 0) for i in cur.id]
    cur['group'] = [label(k, o, c, r) for k, o, c, r in zip(cur.boxes, cur.own, cur.chg, cur.run6)]
    cur['group_b'] = cur.state_b
    HIST.append(cur[['id', 'g', 'group', 'group_b']].assign(gw=g + 1))           # the label a manager would have seen before gameweek g+1
    if g < LAST: test.append(cur)
TA = pd.concat(test); T = TA[(TA.own >= 3) | TA.group.isin(['Buy', 'Trending'])]          # holds only count if somebody good owns them
def edge(grp, T=None, col='group'):
    T = globals()['T'] if T is None else T
    d = []; H_ = T[T[col] == 'Hold']
    for r in T[T[col] == grp].itertuples():
        m = H_[(H_.g == r.g) & (H_.pos == r.pos) & ((H_.price - r.price).abs() <= 1.0)]
        if len(m): d.append(r.pts_next - m.pts_next.mean())
    return round(float(np.mean(d)), 1) + 0.0 if d else None
res = T.groupby('group').agg(players=('id', 'nunique'), player_weeks=('g', 'size'), points_next_game=('pts_next', 'mean'), points_next_3=('pts_after3', 'mean'), points_last_3=('pts_before3', 'mean')).round(2).reindex(GROUPS).reset_index()
res['vs_similar_holds'] = [None if g == 'Hold' else edge(g) for g in res.group]
res['model'] = 'managers'
TB = TA[(TA.own_all >= 5) | TA.group_b.isin(['Buy', 'Must have', 'Trending', 'Watch'])]      # boxes-only test: Hold, Warning and Sell only count where 5%+ of all managers own the player
resb = TB.groupby('group_b').agg(players=('id', 'nunique'), player_weeks=('g', 'size'), points_next_game=('pts_next', 'mean'), points_next_3=('pts_after3', 'mean'), points_last_3=('pts_before3', 'mean')).round(2).reindex(['Watch', 'Trending', 'Buy', 'Must have', 'Hold', 'Warning', 'Sell']).reset_index().rename(columns={'group_b': 'group'})
resb['vs_similar_holds'] = [None if g == 'Hold' else edge(g, TB, 'group_b') for g in resb.group]; resb['model'] = 'boxes'
res = pd.concat([res, resb], ignore_index=True); res['key'] = res.model + '-' + res.group
print(res.to_string(index=False)); print('gameweeks tested:', sorted(T.g.unique() + 1))
D = A[A.buy_rate.notna()]; O = D[D.panel_own_before >= 10]
bt = D.groupby('boxes').agg(players=('id', 'nunique'), player_weeks=('id', 'size'), bought_pct=('bought', lambda v: 100 * v.mean()), points_next_game=('pts_next', 'mean'), points_next_3=('pts_after3', 'mean')).round(1).reset_index()
so = O.groupby('boxes').agg(owned_weeks=('id', 'size'), sold_pct=('sold', lambda v: 100 * v.mean())).round(0).reset_index(); bt = bt.merge(so, how='left'); print(bt.to_string(index=False))
rec = []
for model, F_, col in (('managers', T, 'group'), ('boxes', TB, 'group_b')):
  for g, f in F_.groupby('g'):
    a = f.groupby(col).pts_next.mean(); c = f.groupby(col).size()
    rec.append({'key': f'{model}-{int(g) + 1}', 'model': model, 'gw': int(g) + 1, 'kind': 'Replayed', 'buy_players': int(c.get('Buy', 0)), 'trending_players': int(c.get('Trending', 0)), 'trending_points': (round(float(a['Trending']), 1) if 'Trending' in a else None), 'must_points': (round(float(a['Must have']), 1) if 'Must have' in a else None), 'buy_points': round(float(a.get('Buy', np.nan)), 1), 'warning_points': (round(float(a['Warning']), 1) if 'Warning' in a else None), 'hold_points': round(float(a.get('Hold', np.nan)), 1), 'sell_points': round(float(a.get('Sell', np.nan)), 1),
                'buy_beat_hold': 'Yes' if a.get('Buy', 0) > a.get('Hold', 0) else 'No'})
# --- today
NOW = A[A.g == LAST].copy()
NOW['proven_now'] = [OWN[LAST + 1].get(i, 0) for i in NOW.id]; NOW['proven_change'] = [CHG[LAST + 1].get(i, 0) for i in NOW.id]
P = {p['id']: p for p in json.load(open('data/players.json'))['rows']}; mine = {r['id'] for r in json.load(open('data/myteam.json'))['rows']}
NOW['avail'] = [P.get(i, {}).get('avail', '') for i in NOW.id]; NOW['next'] = [P.get(i, {}).get('next', '') for i in NOW.id]; NOW['xp_5'] = [P.get(i, {}).get('xp_5') for i in NOW.id]; NOW['yours'] = ['Yes' if i in mine else '' for i in NOW.id]
out = lambda a: a == 'Out' or a in ('25%',)
NOW['group'] = [label(k, o, c, r, out(a)) for k, o, c, r, a in zip(NOW.boxes, NOW.proven_now, NOW.proven_change, NOW.run6, NOW.avail)]
def why(r):
    k = int(r.boxes)
    if r.group == 'Sell': return 'Ruled out or a major doubt' if out(r.avail) else f'Proven managers down {abs(r.proven_change):.0f} points this week' if r.proven_change <= -8 else f'{k} of 6 boxes and few proven managers own him'
    if r.group == 'Buy': return f'All 6 boxes {int(r.run6)} weeks running, proven managers up {r.proven_change:.1f} points this week' if (r.proven_now < 30 and r.proven_change < 8) else f'{k} of 6 boxes, proven managers up {r.proven_change:.0f} points this week' if r.proven_now < 30 else f'{k} of 6 boxes, {r.proven_now:.0f}% of proven managers own him'
    if r.group == 'Warning': return f'{k} of 6 boxes, though {r.proven_now:.0f}% of proven managers own him'
    if r.group == 'Trending': return f'All 6 boxes, proven managers up {r.proven_change:.1f} points this week' if r.proven_change >= 1.5 else f'All 6 boxes {int(r.run6)} weeks running, proven managers up {r.proven_change:.1f} points this week'
    return f'{k} of 6 boxes, proven managers not moving' if k >= 5 else f'{k} of 6 boxes'
NOW['group_b'] = ['Sell' if out(a) else st for st, a in zip(NOW.state_b, NOW.avail)]
NOW['boxes_change'] = (NOW.boxes - NOW.boxes_prev).fillna(0).astype(int)
PREV = A[A.g == LAST - 1].set_index('id').state_b.to_dict()
def why_b(r):
    if out(r.avail): return 'Ruled out or a major doubt'
    p = PREV.get(r.id); base = f'Boxes {r.last3} in his last three weeks'
    return base + (f', was {p}' if p and p != r.group_b else '')
NOW['reason_b'] = [why_b(r) for r in NOW.itertuples()]
NOW['reason'] = [why(r) for r in NOW.itertuples()]
bank = json.load(open('data/entry/entry_999999999_history_.json'))['current'][-1]['bank'] / 10
def swap(r):
    if r.yours == 'Yes' or (r.group not in ('Buy', 'Trending') and r.group_b not in ('Buy', 'Must have', 'Trending')): return ''
    c = NOW[(NOW.yours == 'Yes') & (NOW.pos == r.pos) & (NOW.price + bank >= r.price - 1e-9)].sort_values('proven_now')
    return c.iloc[0].player if len(c) else 'Not affordable'
NOW['could_replace'] = [swap(r) for r in NOW.itertuples()]
NOW['results_through'] = LAST; NOW['squads_gw'] = LAST + 1; NOW['pulled'] = '28 Nov 2026'
NOW['boxes_text'] = [f'{int(k)} of 6' for k in NOW.boxes]; NOW['missing'] = [', '.join(n for n in NAMES if not getattr(r, 'bx_' + n)) or 'None' for r in NOW.itertuples()]
NOW['signal_group'] = NOW['group']
NOW['listed'] = ['Yes' if (g in ('Trending', 'Buy', 'Warning') or p >= 10 or (g == 'Sell' and oa >= 10)) else '' for g, p, oa in zip(NOW.group, NOW.proven_now, NOW.own_all)]       # shown in a group view of the managers model
NOW['listed_b'] = ['Yes' if (g in ('Trending', 'Buy', 'Must have', 'Watch') or oa >= 5 or p >= 10) else '' for g, p, oa in zip(NOW.group_b, NOW.proven_now, NOW.own_all)]      # shown in a group view of the boxes-only model
keep = NOW[(NOW.listed == 'Yes') | (NOW.listed_b == 'Yes') | (NOW.yours == 'Yes')].copy()
order = {'Trending': 0, 'Buy': 1, 'Hold': 2, 'Warning': 3, 'Sell': 4}; keep['order'] = keep.group.map(order)
keep = keep.sort_values(['order', 'proven_now', 'boxes'], ascending=[True, False, False])
# --- how each listed player has moved: proven managers' ownership by gameweek, and the label he carried each week
H = pd.concat(HIST); lab = {(i, g): v for i, g, v in zip(H.id, H.gw, H.group)}; labb = {(i, g): v for i, g, v in zip(H.id, H.gw, H.group_b)}; NXT = LAST + 2
for i, v, vb in zip(NOW.id, NOW.signal_group, NOW.group_b): lab[(i, NXT)] = v; labb[(i, NXT)] = vb
ini = {'Trending': 'T', 'Buy': 'B', 'Hold': 'H', 'Warning': 'W', 'Sell': 'S', 'Watch': 'O', 'Must have': 'M'}
keep['decision_gw'] = NXT
keep['path_b'] = [' '.join(ini.get(labb.get((i, g)), '\u00b7') for g in range(NXT - 4, NXT + 1)) for i in keep.id]
keep['weeks_on_six'] = keep.run6.astype(int)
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
        bx.append({'id': r.id, 'player': r.player, 'gw': int(q.g), 'boxes': int(q.boxes), 'ticked': ', '.join(n for n in NAMES if getattr(q, 'bx_' + n)) or 'None', 'label': lab.get((r.id, int(q.g) + (2 if q.g == LAST else 1)), ''), 'label_b': labb.get((r.id, int(q.g) + (2 if q.g == LAST else 1)), ''), 'group': r.group, 'yours': r.yours})
        if q.g == LAST:
            for o, (n, need) in enumerate(BOX[:6]): chk.append({'key': f'{r.id}-{o}', 'id': r.id, 'player': r.player, 'order': o, 'box': n, 'needs': need[0].upper() + need[1:], 'value': VAL[n](q), 'ticked': 'Yes' if getattr(q, 'bx_' + n) else 'No'})
bmeta = [{'label': 'boxes.py', 'value': open('scripts/boxes.py').read(), 'type': 'code', 'lang': 'python'}, {'label': 'How the boxes were set', 'value': 'Each box is a round number that about three quarters or more of the 59 purchases by good managers in gameweeks 3 to 10 cleared, measured over the three games before the purchase. The thresholds were set after seeing those weeks.'}]
for nm, rows_ in (('boxes', bx), ('checklist', chk), ('boxes_test', json.loads(bt.to_json(orient='records')))):
    json.dump({'rows': rows_, 'meta': bmeta}, open(f'data/{nm}.json', 'w'), ensure_ascii=False, separators=(',', ':'))
cols = ['id', 'player', 'team', 'pos', 'price', 'group', 'group_b', 'reason_b', 'path_b', 'boxes_change', 'weeks_on_six', 'boxes_3wk', 'last3', 'listed', 'listed_b', 'signal_group', 'decision_gw', 'path', 'reason', 'could_replace', 'boxes', 'boxes_text', 'missing', 'results_through', 'squads_gw', 'pulled', 'proven_now', 'proven_change', 'own_all', 'pts_3', 'xgi_3', 'mins_3', 'mins_rise', 'next', 'xp_5', 'yours', 'avail']
rows = json.loads(keep[cols].round(1).to_json(orient='records'))
meta = [{'label': 'groups.py', 'value': open(sys.argv[0]).read(), 'type': 'code', 'lang': 'python'}, {'label': 'Input', 'value': 'weekly squads of 700 good managers for the boxes; a random sample of about 14,200 active managers for proven-manager ownership; player match data from the game'}]
json.dump({'rows': rows, 'meta': meta}, open('data/groups.json', 'w'), ensure_ascii=False, separators=(',', ':'))
json.dump({'rows': json.loads(res.to_json(orient='records')), 'meta': meta}, open('data/groups_test.json', 'w'), ensure_ascii=False, separators=(',', ':'))
for model, col in (('managers', 'signal_group'), ('boxes', 'group_b')): rec.append({'key': f'{model}-{NXT}', 'model': model, 'gw': NXT, 'kind': 'Live, awaiting results', 'buy_players': int((NOW[col] == 'Buy').sum()), 'trending_players': int((NOW[col] == 'Trending').sum()), 'trending_points': None, 'must_points': None, 'buy_points': None, 'warning_points': None, 'hold_points': None, 'sell_points': None, 'buy_beat_hold': ''})
json.dump({'rows': rec, 'meta': meta}, open('data/record.json', 'w'), ensure_ascii=False, separators=(',', ':'))
json.dump({'pulled': '28 Nov 2026', 'decision_gw': NXT, 'labels': {str(i): g for i, g in zip(NOW.id, NOW.signal_group)}, 'labels_boxes_only': {str(i): g for i, g in zip(NOW.id, NOW.group_b)}}, open(f'data/live_labels_gw{NXT}.json', 'w'))
print(keep.group.value_counts().to_dict())
for gname in order:
    print('==', gname); print(keep[keep.group == gname][['player', 'team', 'pos', 'price', 'boxes', 'proven_now', 'proven_change', 'own_all', 'pts_3', 'yours', 'reason']].head(14).round(1).to_string(index=False))
print('== YOUR SQUAD'); print(keep[keep.yours == 'Yes'][['player', 'group', 'signal_group', 'reason', 'boxes', 'proven_now', 'proven_change']].round(1).to_string(index=False))

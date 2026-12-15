s = open('scripts/groups.py').read()
def rep(a, b):
    global s
    assert s.count(a) == 1, a[:60]; s = s.replace(a, b)
rep("A['bought'] = (A.buy_rate >= 5)", """from boxes import tick, BOX
TK = tick(A); NAMES = [n for n, _ in BOX]; A['boxes'] = TK[NAMES].sum(axis=1)
for n in NAMES: A['bx_' + n] = TK[n]
A = A.sort_values(['id', 'g']); A['boxes_prev'] = A.groupby('id').boxes.shift(1); A.loc[A.g - A.groupby('id').g.shift(1) != 1, 'boxes_prev'] = np.nan
A['bought'] = (A.buy_rate >= 5)""")
rep("T = pd.concat(test); T = T[", "TA = pd.concat(test); T = TA[")
rep("T = TA[(T.own >= 3) | (T.group != 'Hold')]", "T = TA[(TA.own >= 3) | (TA.group != 'Hold')]")
rep("def edge(grp):\n    d = []; H_ = T[T.group == 'Hold']\n    for r in T[T.group == grp].itertuples():", "def edge(grp, T=None, col='group'):\n    T = globals()['T'] if T is None else T\n    d = []; H_ = T[T[col] == 'Hold']\n    for r in T[T[col] == grp].itertuples():")
rep("rec = []\n", """# --- the same test with labels from boxes alone: all six = Buy, four or five and rising = Trending, two or fewer = Sell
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
""")
rep("NOW['signal_group'] = NOW['group'];", "NOW['boxes_text'] = [f'{int(k)} of 6' for k in NOW.boxes]; NOW['missing'] = [', '.join(n for n in NAMES if not getattr(r, 'bx_' + n)) or 'None' for r in NOW.itertuples()]\nNOW['signal_group'] = NOW['group'];")
rep("'could_replace', 'results_through'", "'could_replace', 'boxes', 'boxes_text', 'missing', 'results_through'")
rep("cols = ['id', 'player'", """# --- boxes ticked by each listed player after each gameweek, and the checklist behind the latest count
bx = []; chk = []
VAL = {'Form': lambda r: f'{r.pts_3:.1f} points a game', 'Returns': lambda r: f'{int(r.returns_3)} goals and assists, {int(r.cs_3)} clean sheets', 'Chances': lambda r: (f'{int(r.bonus_3)} bonus points' if r.pos in ('GKP', 'DEF') else f'{r.xgi_3:.2f} expected goals and assists'),
       'Starts': lambda r: f'{int(r.starts_3)} of 3 started', 'Steady': lambda r: f'{int(r.blanks_3)} blanks', 'Demand': lambda r: ('More bought than sold' if r.crowd_net_prev > 0 else 'More sold than bought')}
for r in keep.itertuples():
    h = A[(A.id == r.id) & (A.g >= LAST - 6)]
    for q in h.itertuples():
        bx.append({'id': r.id, 'player': r.player, 'gw': int(q.g), 'boxes': int(q.boxes), 'ticked': ', '.join(n for n in NAMES if getattr(q, 'bx_' + n)) or 'None', 'label': lab.get((r.id, int(q.g) + (2 if q.g == LAST else 1)), ''), 'group': r.group, 'yours': r.yours})
        if q.g == LAST:
            for o, (n, need) in enumerate(BOX[:6]): chk.append({'key': f'{r.id}-{o}', 'id': r.id, 'player': r.player, 'order': o, 'box': n, 'needs': need[0].upper() + need[1:], 'value': VAL[n](q), 'ticked': 'Yes' if getattr(q, 'bx_' + n) else 'No'})
bmeta = [{'label': 'boxes.py', 'value': open('scripts/boxes.py').read(), 'type': 'code', 'lang': 'python'}, {'label': 'How the boxes were set', 'value': 'Each box is a round number that about three quarters or more of the 59 purchases by good managers in gameweeks 3 to 10 cleared, measured over the three games before the purchase. The thresholds were set after seeing those weeks.'}]
for nm, rows_ in (('boxes', bx), ('checklist', chk), ('boxes_test', json.loads(bt.to_json(orient='records'))), ('boxes_rule', rule)):
    json.dump({'rows': rows_, 'meta': bmeta}, open(f'data/{nm}.json', 'w'), ensure_ascii=False, separators=(',', ':'))
cols = ['id', 'player'""")
open('scripts/groups.py', 'w').write(s)

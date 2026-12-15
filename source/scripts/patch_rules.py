import re
s = open('scripts/groups.py').read()
def rep(a, b, n=1):
    global s
    assert s.count(a) == n, (s.count(a), a[:70]); s = s.replace(a, b)
i = s.index('import json, os, sys')
s = '''# Sorts players into Trending, Buy, Hold, Warning and Sell from six boxes and what proven managers do.
#   boxes           = how many of six things a player's last three games share with players just before good managers bought them (boxes.py)
#   proven managers = top tenth of a random sample of active managers by points through the previous gameweek (no hindsight)
# Rules, first match wins:
#   Sell     : ruled out, or proven managers' ownership fell 8+ points last week, or 2 or fewer boxes while under 20% of proven managers own him
#   Buy      : 5 or 6 boxes, and 30%+ of proven managers own him or their ownership rose 8+ points last week
#   Warning  : 20%+ of proven managers own him but he ticks 3 or fewer boxes
#   Trending : all 6 boxes and proven managers' ownership rose 1.5+ points last week
#   Hold     : everything else
# A player you already own is shown as Hold when the rules say Buy or Trending.
# The thresholds were chosen on 28 Nov 2026 after replaying gameweeks 7 to 11, so those weeks flatter them; later weeks are the real test.
''' + s[i:]
rep("from sklearn.ensemble import HistGradientBoostingClassifier\n", "")
a = s.index("IND = ["); b = s.index("\n", a) + 1; s = s[:a] + s[b:]
a = s.index("def signals("); b = s.index("def squad("); s = s[:a] + s[b:]
a = s.index("band = lambda"); b = s.index("# --- test without hindsight")
s = s[:a] + '''def label(k, own, chg, out=False):
    if out or chg <= -8 or (k <= 2 and own < 20): return 'Sell'
    if k >= 5 and (own >= 30 or chg >= 8): return 'Buy'
    if own >= 20 and k <= 3: return 'Warning'
    if k == 6 and chg >= 1.5: return 'Trending'
    return 'Hold'
GROUPS = ['Trending', 'Buy', 'Hold', 'Warning', 'Sell']
''' + s[b:]
rep("    cur = A[A.g == g].copy(); tr = A[(A.g < g) & A.buy_rate.notna()]\n    cur['buy_signal'], cur['sell_signal'] = signals(tr, cur)\n", "    cur = A[A.g == g].copy()\n")
rep("cur['group'] = [label(bs, ss, o, c, False, oa, p3) for bs, ss, o, c, oa, p3 in zip(cur.buy_signal, cur.sell_signal, cur.own, cur.chg, cur.own_all, cur.pts_3)]", "cur['group'] = [label(k, o, c) for k, o, c in zip(cur.boxes, cur.own, cur.chg)]")
rep("T = TA[(TA.own >= 3) | (TA.group != 'Hold')]", "T = TA[(TA.own >= 3) | TA.group.isin(['Buy', 'Trending'])]")
rep(".reindex(['Trending', 'Buy', 'Hold', 'Sell'])", ".reindex(GROUPS)")
a = s.index("# --- the same test with labels from boxes alone"); b = s.index("D = A[A.buy_rate.notna()]")
s = s[:a] + s[b:]
rep("'buy_points': round(float(a.get('Buy', np.nan)), 1),", "'trending_players': int(c.get('Trending', 0)), 'trending_points': (round(float(a['Trending']), 1) if 'Trending' in a else None), 'buy_points': round(float(a.get('Buy', np.nan)), 1), 'warning_points': (round(float(a['Warning']), 1) if 'Warning' in a else None),")
rep("NOW = A[A.g == LAST].copy(); tr = A[A.buy_rate.notna()]; NOW['buy_signal'], NOW['sell_signal'] = signals(tr, NOW)\n", "NOW = A[A.g == LAST].copy()\n")
rep("NOW['group'] = [label(bs, ss, o, c, out(a), oa, p3) for bs, ss, o, c, a, oa, p3 in zip(NOW.buy_signal, NOW.sell_signal, NOW.proven_now, NOW.proven_change, NOW.avail, NOW.own_all, NOW.pts_3)]", "NOW['group'] = [label(k, o, c, out(a)) for k, o, c, a in zip(NOW.boxes, NOW.proven_now, NOW.proven_change, NOW.avail)]")
a = s.index("def why(r):"); b = s.index("NOW['reason'] =")
s = s[:a] + '''def why(r):
    k = int(r.boxes)
    if r.group == 'Sell': return 'Ruled out or a major doubt' if out(r.avail) else f'Proven managers down {abs(r.proven_change):.0f} points this week' if r.proven_change <= -8 else f'{k} of 6 boxes and few proven managers own him'
    if r.group == 'Buy': return f'{k} of 6 boxes, proven managers up {r.proven_change:.0f} points this week' if r.proven_now < 30 else f'{k} of 6 boxes, {r.proven_now:.0f}% of proven managers own him'
    if r.group == 'Warning': return f'{k} of 6 boxes, though {r.proven_now:.0f}% of proven managers own him'
    if r.group == 'Trending': return f'All 6 boxes, proven managers up {r.proven_change:.1f} points this week'
    return f'{k} of 6 boxes, proven managers not moving' if k >= 5 else f'{k} of 6 boxes'
''' + s[b:]
rep("NOW['buy_band'] = NOW.buy_signal.map(band); NOW['sell_band'] = NOW.sell_signal.map(band)\n", "")
rep("order = {'Trending': 0, 'Buy': 1, 'Hold': 2, 'Sell': 3}", "order = {'Trending': 0, 'Buy': 1, 'Hold': 2, 'Warning': 3, 'Sell': 4}")
rep("keep.sort_values(['order', 'proven_now', 'buy_signal'], ascending=[True, False, False])", "keep.sort_values(['order', 'proven_now', 'boxes'], ascending=[True, False, False])")
rep("ini = {'Trending': 'T', 'Buy': 'B', 'Hold': 'H', 'Sell': 'S'}", "ini = {'Trending': 'T', 'Buy': 'B', 'Hold': 'H', 'Warning': 'W', 'Sell': 'S'}")
rep("'buy_band', 'sell_band', ", ""); rep("'pulled', 'buy_signal', 'sell_signal', ", "'pulled', ")
rep("('boxes_test', json.loads(bt.to_json(orient='records'))), ('boxes_rule', rule)", "('boxes_test', json.loads(bt.to_json(orient='records')))")
rep("'Input', 'value': 'weekly squads of 700 good managers for the signals; a random sample", "'Input', 'value': 'weekly squads of 700 good managers for the boxes; a random sample")
rep("'buy_points': None, 'hold_points': None,", "'trending_players': int((NOW.signal_group == 'Trending').sum()), 'trending_points': None, 'buy_points': None, 'warning_points': None, 'hold_points': None,")
s = re.sub(r"print\(keep\[keep.group == gname\]\[\[.*?\]\]", "print(keep[keep.group == gname][['player', 'team', 'pos', 'price', 'boxes', 'proven_now', 'proven_change', 'own_all', 'pts_3', 'yours', 'reason']]", s)
s = re.sub(r"print\(keep\[keep.yours == 'Yes'\]\[\[.*?\]\]", "print(keep[keep.yours == 'Yes'][['player', 'group', 'signal_group', 'reason', 'boxes', 'proven_now', 'proven_change']]", s)
open('scripts/groups.py', 'w').write(s)

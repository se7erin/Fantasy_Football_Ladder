# Every player who has played this season, labelled by the six-box ladder. Players who are not interesting are N.
#   boxes = how many of six things a player's last three games share with players just before good managers bought them (boxes.py)
# The ladder has memory: this week's label depends on last week's label and the boxes in the last three weeks
# (k = this week, k1 = last week, s3 = the three weeks added up, out of 18).
#   Buy       : from anywhere, when k and k1 are both 5+ and s3 is 16+. He stays Buy while k is 5+.
#   Must have : a Buy whose last three weeks were all on 6 boxes.
#   Hold      : a Buy whose latest week fell to 4.
#   Warning   : a Buy whose latest week fell to 3 or fewer, or a Hold with a second week under 5. Back to Hold with a week on 5+.
#   Sell      : a Warning with another week under 5. Only players who were Buy, Must have or Hold can be Sell.
# The sell rules were chosen on two past seasons (hist_replay.py), where selling this early cost nothing: sold players scored no better afterwards.
#   N         : everyone else. A Sell becomes N the week after unless he is back on 5+.
#   Watch     : an N or Sell with a week on 5+.
#   Trending  : a Watch who then ticks all 6. A week on 5 keeps him on Watch; a Trending week on 5 or 4 drops him to Watch; anything lower is N.
# A player ruled out is shown as Sell if he was Buy, Must have, Hold or Warning, otherwise N.
import json, sys, warnings, io, contextlib, numpy as np, pandas as pd
warnings.filterwarnings('ignore')
src = open('scripts/groups.py').read().split("rec = []\n")[0]
with contextlib.redirect_stdout(io.StringIO()): exec(src)                  # boxes, proven managers' ownership and the managers-model label() come from groups.py
ORDER = ['Must have', 'Buy', 'Trending', 'Watch', 'Hold', 'Warning', 'Sell', 'N']
def ladder2(ks):
    out_ = []; st = None; hist = []
    for k in ks:
        hist.append(k); k1 = hist[-2] if len(hist) > 1 else k; k2 = hist[-3] if len(hist) > 2 else k1; s3 = k + k1 + k2
        if st is None: st = 'Watch' if k >= 5 else 'N'
        elif k >= 5 and k1 >= 5 and s3 >= 16: st = 'Buy'
        elif st == 'Buy': st = 'Buy' if k >= 5 else 'Hold' if k == 4 else 'Warning'
        elif st == 'Hold': st = 'Hold' if k >= 5 else 'Warning'
        elif st == 'Warning': st = 'Hold' if k >= 5 else 'Sell'
        elif st in ('Sell', 'N'): st = 'Watch' if k >= 5 else 'N'
        elif st == 'Watch': st = 'Trending' if k == 6 else 'Watch' if k == 5 else 'N'
        elif st == 'Trending': st = 'Trending' if k == 6 else 'Watch' if k >= 4 else 'N'
        out_.append('Must have' if (st == 'Buy' and s3 == 18 and len(hist) > 2) else st)
    return out_
A = A.sort_values(['id', 'g']); A['lad'] = A.groupby('id').boxes.transform(lambda v: pd.Series(ladder2(list(v)), index=v.index))
A['lad_prev'] = A.groupby('id').lad.shift(1)
# --- replay: what each label went on to score, gameweeks 7 to 11
X = A[(A.g >= 6) & (A.g < LAST)]
test = X.groupby('lad').agg(players=('id', 'nunique'), player_weeks=('id', 'size'), points_next_game=('pts_next', 'mean'), points_next_3=('pts_after3', 'mean')).round(2).reindex(ORDER).reset_index().rename(columns={'lad': 'group'})
sys.path.insert(0, 'scripts'); from hist_replay import ladder as hladder
HD = pd.read_pickle('data/hist_boxes.pkl'); HD['lad'] = HD.groupby('id').boxes.transform(lambda v: pd.Series(hladder(list(v), 'fast'), index=v.index))
ht = HD.groupby('lad').agg(players=('id', 'nunique'), player_weeks=('id', 'size'), points_next_game=('pts_next', 'mean'), points_next_3=('pts_after3', 'mean')).round(2)
test = test.rename(columns={'points_next_game': 'this_season', 'players': 'players_this_season'})[['group', 'this_season', 'players_this_season']]
for c in ht.columns: test[c] = [float(ht[c].get(g_, np.nan)) for g_ in test.group]
test['order'] = range(len(test)); print(test.to_string(index=False))
sp = []
def add(split, name, f, src): sp.append({'key': len(sp), 'split': split, 'case': name, 'player_weeks': int(len(f)), 'points_next_game': round(float(f.pts_next.mean()), 2), 'from': src})
HB = HD[HD.lad.isin(['Buy', 'Must have']) & HD.opp_conc.notna()].copy(); HB['ease'] = HB.groupby(['season', 'g']).opp_conc.transform(lambda v: pd.qcut(v.rank(method='first'), 3, labels=['hard', 'mid', 'easy']) if len(v) >= 3 else np.nan)
for nm, e in (('Next opponent concedes a lot', 'easy'), ('Next opponent in the middle', 'mid'), ('Next opponent concedes little', 'hard')): add('Next opponent', nm, HB[HB.ease == e], 'Two past seasons')
add('Venue', 'Next game at home', HB[HB.home_next], 'Two past seasons'); add('Venue', 'Next game away', HB[~HB.home_next], 'Two past seasons')
HB2 = HD[HD.lad.isin(['Buy', 'Must have'])]
for nm, lo, hi in (('Costs under £5.0m', 0, 5), ('Costs £5.0m to £6.5m', 5, 6.5), ('Costs £6.5m to £8.5m', 6.5, 8.5), ('Costs over £8.5m', 8.5, 99)): add('Price', nm, HB2[(HB2.price > lo) & (HB2.price <= hi)], 'Two past seasons')
A['proven'] = [OWN.get(g, {}).get(i, 0) for i, g in zip(A.id, A.g)]; A['gap'] = A.proven - A.own_all; XG = A[(A.g >= 5) & (A.g < LAST) & A.lad.isin(['Buy', 'Must have'])]
add('Proven managers', 'They own him 5+ points more than everyone', XG[XG.gap >= 5], 'This season, gameweeks 6 to 11'); add('Proven managers', 'They own him less than 5 points more', XG[XG.gap < 5], 'This season, gameweeks 6 to 11')
print(pd.DataFrame(sp).to_string(index=False))
rec = []
for g, f in X.groupby('g'):
    a = f.groupby('lad').pts_next.mean(); row = {'gw': int(g) + 1, 'kind': 'Replayed'}
    for nm, col in (('Must have', 'must'), ('Buy', 'buy'), ('Trending', 'trending'), ('Watch', 'watch'), ('Hold', 'hold'), ('Warning', 'warning'), ('Sell', 'sell'), ('N', 'n')): row[col] = round(float(a[nm]), 1) if nm in a else None
    rec.append(row)
NXT = LAST + 2
# next three opponents from the decision gameweek, rated by goals they have conceded per game so far
fxs = json.load(open('data/fixtures.json')); tid = {t['id']: t['short_name'] for t in b['teams']}; cc = {}
for f in fxs:
    if f['finished'] and f['event'] and f['event'] <= LAST: cc.setdefault(f['team_h'], []).append(f['team_a_score']); cc.setdefault(f['team_a'], []).append(f['team_h_score'])
cavg = {t: float(np.mean(v)) for t, v in cc.items()}; n3 = {}
for f in sorted(fxs, key=lambda f: f['kickoff_time'] or ''):
    if f['event'] and NXT <= f['event'] <= NXT + 2: n3.setdefault(f['team_h'], []).append(f['team_a']); n3.setdefault(f['team_a'], []).append(f['team_h'])
ease = {t: float(np.mean([cavg[o] for o in v])) for t, v in n3.items()}; cut1, cut2 = np.quantile(list(ease.values()), [1 / 3, 2 / 3])
FIX = {tid[t]: (('Easy' if e >= cut2 else 'Hard' if e <= cut1 else 'Medium') + ': ' + ', '.join(tid[o] for o in n3[t])) for t, e in ease.items()}
rec.append({'gw': NXT, 'kind': 'Live, awaiting results', **{c: None for c in ('must', 'buy', 'trending', 'watch', 'hold', 'warning', 'sell', 'n')}})
# --- today, for every player who has played this season
P = {p['id']: p for p in json.load(open('data/players.json'))['rows']}; mine = {r['id'] for r in json.load(open('data/myteam.json'))['rows']}
NOW = A[A.g == LAST].set_index('id'); out = lambda a: a == 'Out' or a in ('25%',)
ini = {'Trending': 'T', 'Buy': 'B', 'Must have': 'M', 'Hold': 'H', 'Warning': 'W', 'Sell': 'S', 'Watch': 'O', 'N': 'N'}
labat = {(i, g): v for i, g, v in zip(A.id, A.g, A.lad)}
rows = []; bx = []; chk = []
NAMES_ = [n for n, _ in BOX]
VAL = {'Form': lambda r: f'{r.pts_3:.1f} points a game', 'Returns': lambda r: f'{int(r.returns_3)} goals or assists, {int(r.cs_3)} clean sheet' + ('' if r.cs_3 == 1 else 's'), 'Chances': lambda r: (f'{int(r.bonus_3)} bonus points' if r.pos in ('GKP', 'DEF') else f'{r.xgi_3:.2f} expected goals and assists'),
       'Starts': lambda r: f'{int(r.starts_3)} of 3 started', 'Steady': lambda r: f'{int(r.blanks_3)} blank' + ('' if r.blanks_3 == 1 else 's'), 'Demand': lambda r: ('More bought than sold' if r.crowd_net_prev > 0 else 'More sold than bought')}
for i, p in P.items():
    av = p.get('avail', ''); base = {'id': i, 'player': p['player'], 'team': p['team'], 'pos': p['pos'], 'price': p['price'], 'total_points': p.get('total'), 'next': p.get('next', ''), 'avail': av, 'yours': 'Yes' if i in mine else '',
            'decision_gw': NXT, 'results_through': LAST, 'squads_gw': LAST + 1, 'pulled': '28 Nov 2026', 'own_all': round(float(p.get('owned_pct') or 0), 1),
            'proven_now': round(OWN[LAST + 1].get(i, 0), 1), 'proven_change': round(CHG[LAST + 1].get(i, 0), 1), 'fixtures': FIX.get(p['team'], '')}
    base['gap'] = round(base['proven_now'] - base['own_all'], 1)
    if i in NOW.index:
        r = NOW.loc[i]; g_ = r.lad
        if out(av): g_ = 'Sell' if g_ in ('Buy', 'Must have', 'Hold', 'Warning', 'Sell') else 'N'
        k = int(r.boxes); d = int(r.boxes - r.boxes_prev) if pd.notna(r.boxes_prev) else 0
        why = 'Ruled out or a major doubt' if out(av) else f'Boxes {r.last3} in his last three weeks' + (f', was {r.lad_prev}' if pd.notna(r.lad_prev) and r.lad_prev != g_ else '')
        mg = label(r.boxes, base['proven_now'], base['proven_change'], r.run6, out(av))
        base.update({'group': g_, 'path': ' '.join(ini.get(labat.get((i, g)), '·') for g in range(LAST - 4, LAST + 1)), 'boxes': k, 'boxes_text': f'{k} of 6', 'boxes_change': d, 'last3': r.last3, 'boxes_3wk': int(r.boxes_3wk),
                     'weeks_on_six': int(r.run6), 'reason': why, 'managers_label': mg, 'pts_3': round(float(r.pts_3), 1), 'missing': ', '.join(n for n in NAMES_ if not getattr(r, 'bx_' + n)) or 'None'})
        for q in A[(A.id == i) & (A.g >= LAST - 6)].itertuples():
            bx.append({'id': i, 'player': p['player'], 'gw': int(q.g), 'boxes': int(q.boxes), 'ticked': ', '.join(n for n in NAMES_ if getattr(q, 'bx_' + n)) or 'None', 'label': q.lad})
        for o, (n, need) in enumerate(BOX[:6]): chk.append({'key': f'{i}-{o}', 'id': i, 'player': p['player'], 'order': o, 'box': n, 'needs': need[0].upper() + need[1:], 'value': VAL[n](r), 'ticked': 'Yes' if getattr(r, 'bx_' + n) else 'No'})
    else:
        base.update({'group': 'N', 'path': '', 'boxes': 0, 'boxes_text': 'No recent games', 'boxes_change': 0, 'last3': '', 'boxes_3wk': 0, 'weeks_on_six': 0, 'reason': 'Has not played enough lately to score', 'managers_label': '', 'pts_3': None, 'missing': ''})
    base['backed'] = 'Yes' if (base['group'] in ('Buy', 'Must have') and base['gap'] >= 5) else ''
    rows.append(base)
rows.sort(key=lambda r: (ORDER.index(r['group']), -r['boxes_3wk'], -(r['pts_3'] or 0)))
meta = [{'label': 'all_players.py', 'value': open(sys.argv[0]).read(), 'type': 'code', 'lang': 'python'}, {'label': 'boxes.py', 'value': open('scripts/boxes.py').read(), 'type': 'code', 'lang': 'python'},
        {'label': 'Input', 'value': 'player match data from the Fantasy Premier League game; a random sample of about 14,200 active managers for proven-manager ownership; the box thresholds come from weekly squads of 700 good managers'}]
for nm, rr in (('players', rows), ('boxes', bx), ('checklist', chk), ('ladder_test', json.loads(test.to_json(orient='records'))), ('record', rec), ('splits', sp)):
    json.dump({'rows': rr, 'meta': meta}, open(f'data/all/{nm}.json', 'w'), ensure_ascii=False, separators=(',', ':'))
json.dump({'pulled': '28 Nov 2026', 'decision_gw': NXT, 'labels': {str(r['id']): r['group'] for r in rows}}, open(f'data/all/live_labels_gw{NXT}.json', 'w'))
from collections import Counter
print(len(rows), Counter(r['group'] for r in rows)); print(len(bx), len(chk))
print([(r['player'], r['group'], r['path']) for r in rows if r['yours'] == 'Yes'])
print([(r['player'], r['group'], r['path']) for r in rows if r['player'] in ('B.Fernandes', 'Ajayi', 'Pickford', 'Thiago', 'Wirtz', 'Palmer', 'Calvert-Lewin', 'Mbeumo')])

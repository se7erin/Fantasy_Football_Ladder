# Replays the six boxes and the ladder on past seasons (no manager squads needed), to test rules on weeks they were not tuned on.
import pandas as pd, numpy as np, warnings, sys
warnings.filterwarnings('ignore')
def season(s):
    d = pd.read_csv(f'data/v_{s}_merged_gw.csv', low_memory=False)
    d = d[d.position.isin(['GK', 'GKP', 'DEF', 'MID', 'FWD'])].copy(); d['pos'] = d.position.replace({'GK': 'GKP'})
    tot = d.groupby('GW').selected.sum() / 15                                    # managers that week, from squads of 15
    agg = d.groupby(['element', 'GW']).agg(player=('name', 'first'), pos=('pos', 'first'), team=('team', 'first'), pts=('total_points', 'sum'), mins=('minutes', 'sum'), starts=('starts', 'sum'), n=('fixture', 'size'),
        g=('goals_scored', 'sum'), a=('assists', 'sum'), cs=('clean_sheets', 'sum'), bonus=('bonus', 'sum'), xgi=('expected_goal_involvements', 'sum'), sel=('selected', 'max'), net=('transfers_balance', 'sum'),
        value=('value', 'max'), opp=('opponent_team', 'first'), home=('was_home', 'first')).reset_index()
    agg['own_all'] = 100 * agg.sel / agg.GW.map(tot)
    # goals conceded per game by each team so far (for fixture ease)
    f = pd.read_csv(f'data/v_{s}_fixtures.csv'); f = f[f.finished == True]
    con = pd.concat([f[['event', 'team_h', 'team_a_score']].set_axis(['gw', 'team', 'c'], axis=1), f[['event', 'team_a', 'team_h_score']].set_axis(['gw', 'team', 'c'], axis=1)])
    conc = {(t, g): v.c[v.gw <= g].mean() for t, v in con.groupby('team') for g in range(1, 39)}
    H = {i: v.set_index('GW').to_dict('index') for i, v in agg.groupby('element')}
    rows = []
    for i, h in H.items():
        for g in range(3, 38):
            if not all(r in h for r in (g - 2, g - 1, g, g + 1)): continue
            l3 = [h[r] for r in (g - 2, g - 1, g)]; m = h[g]
            if sum(x['mins'] for x in l3) == 0 and m['own_all'] < 3: continue
            S = lambda k: sum(x[k] for x in l3); back = m['pos'] in ('GKP', 'DEF')
            b = [S('pts') / 3 >= 4.5, (S('cs') >= 1 or S('g') + S('a') >= 1) if back else S('g') + S('a') >= 1, S('bonus') >= 1 if back else S('xgi') >= 0.5, S('starts') >= 3, sum(1 for x in l3 if x['pts'] <= 2) <= 1, m['net'] > 0]
            nx = h[g + 1]
            rows.append({'season': s, 'id': f'{s}-{i}', 'g': g, 'player': m['player'], 'pos': m['pos'], 'boxes': int(sum(b)), 'pts_3': S('pts') / 3, 'ret3': S('g') + S('a'), 'cs3': S('cs'), 'xgi3': S('xgi'), 'bonus3': S('bonus'), 'starts3': S('starts'), 'blanks3': sum(1 for x in l3 if x['pts'] <= 2), 'mins3': S('mins') / 3, 'netpct': 100 * m['net'] / max(m['sel'], 1) if m['sel'] else 0, 'pts_last': m['pts'], 'mins_last': m['mins'], 'dprice': (nx['value'] - l3[0]['value']) / 10, 'own_all': m['own_all'], 'price': nx['value'] / 10,
                         'pts_next': nx['pts'], 'pts_after3': sum(h[r]['pts'] for r in (g + 1, g + 2, g + 3) if r in h) if g + 3 <= 38 else np.nan, 'p2': h[g + 2]['pts'] if g + 2 in h else np.nan, 'p3': h[g + 3]['pts'] if g + 3 in h else np.nan,
                         'opp_conc': conc.get((nx['opp'], g), np.nan), 'home_next': bool(nx['home']), 'net': m['net'],
                         'opp_conc3': np.mean([conc.get((h[r]['opp'], g), np.nan) for r in (g + 1, g + 2, g + 3) if r in h])})
    return pd.DataFrame(rows)
def ladder(ks, sell='now'):
    out_ = []; st = None; hist = []
    for k in ks:
        hist.append(k); k1 = hist[-2] if len(hist) > 1 else k; k2 = hist[-3] if len(hist) > 2 else k1; s3 = k + k1 + k2
        if st is None: st = 'Watch' if k >= 5 else 'N'
        elif k >= 5 and k1 >= 5 and s3 >= 16: st = 'Buy'
        elif sell == 'merge' and st in ('Buy', 'Hold'): st = (st if k >= 5 else 'Hold' if (st == 'Buy' and k == 4) else 'Sell')
        elif st == 'Buy': st = 'Buy' if k >= 5 else ('Hold' if k == 4 else 'Warning') if sell == 'fast' else ('Hold' if (sell != 'direct3' or k >= 4) else 'Sell')
        elif st == 'Hold':
            if sell == 'now': st = 'Warning' if (k <= 3 or s3 <= 11) else 'Hold'
            elif sell == 'fast': st = 'Hold' if k >= 5 else 'Warning'                              # a second week under 5 is Warning
            elif sell in ('second', 'direct3'): st = 'Hold' if k >= 5 else 'Sell'                 # a second week under 5 is Sell; a week on 5+ keeps him Hold
            elif sell == 'second3': st = 'Hold' if k >= 5 else 'Sell' if k <= 3 else 'Warning'    # second week: 3 or fewer is Sell, 4 is Warning
        elif st == 'Warning':
            if sell == 'now': st = 'Hold' if k >= 5 else 'Sell' if (k <= 3 or s3 <= 8) else 'Warning'
            else: st = 'Hold' if k >= 5 else 'Sell'
        elif st in ('Sell', 'N'): st = 'Watch' if k >= 5 else 'N'
        elif st == 'Watch': st = 'Trending' if k == 6 else 'Watch' if k == 5 else 'N'
        elif st == 'Trending': st = 'Trending' if k == 6 else 'Watch' if k >= 4 else 'N'
        out_.append('Must have' if (st == 'Buy' and s3 == 18 and len(hist) > 2) else st)
    return out_
if __name__ == '__main__':
    D = pd.concat([season(s) for s in ('2024-25', '2025-26')], ignore_index=True).sort_values(['id', 'g']); D.to_pickle('data/hist_boxes.pkl')
    print(len(D), D.id.nunique(), D.groupby('season').g.agg(['min', 'max']).to_dict())

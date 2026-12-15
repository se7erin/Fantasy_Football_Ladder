"""Rules v4 (not frozen: the leave-one-season-out gate failed).  Level, labels, value and the reason for a row, from
outputs/v4_params.json, for reading the card and the face-validity check on 2026-27."""
import json
import os

import numpy as np
import pandas as pd

from . import common, paths, v2, v3, v4search

DASH = '–'


def load_params():
    with open(os.path.join(paths.OUT, 'v4_params.json')) as fh:
        return json.load(fh)


def apply(D, P=None):
    P = P or load_params()
    X = v4search.prepare(D, P['priors'])
    lv = pd.Series(v4search.card_tenths(X, P['card'], P['fill']) / 10, index=D.index)
    R = v3.labels(D, lv, P['labels'], v4search.ZERO_CURVE, v2.v1_labels(D))
    # value: level minus the mean level of the other secure starters of his position and price band that gameweek
    band = np.zeros(len(D), dtype=int)
    for p_, t in P['baseline'].items():
        m = (D.pos == p_).to_numpy()
        band[m] = np.searchsorted(t['edges'], D.price.to_numpy(float)[m], side='right')
    sec = (D.starts_3.astype(float) >= 2).to_numpy()
    t = pd.DataFrame({'k': list(zip(D.season, D.g, D.pos, band)), 'lv': lv.to_numpy(), 'sec': sec}, index=D.index)
    s = t.lv.where(t.sec, 0.0).groupby(t.k).transform('sum')
    n = t.sec.astype(float).groupby(t.k).transform('sum')
    own = t.sec.astype(float)
    R['value'] = (t.lv - (s - t.lv.where(t.sec, 0.0)) / (n - own).replace(0, np.nan)).round(1)
    return R.assign(X_index=X.index), X


def why(X, i, P=None):
    P = P or load_params()
    r = X.loc[i]
    card = P['card'][r.pos]
    lines = [f"base {r.pos} {card['base'] / 10:+.1f}"]
    tot = card['base']
    for c in card['components']:
        x = r[c['feature']]
        x = P['fill'][c['feature']] if x != x else float(x)
        b = int(np.searchsorted(c['edges'], [x], side='right')[0])
        pts = c['points'][b]
        tot += pts
        lines.append(f"{pts / 10:+.1f} {P['names'][c['feature']]} = {x:.3g}")
    lines.insert(0, f'expected next-3 points {tot / 10:.1f}')
    return ' | '.join(lines)


def face_validity(names=('Haaland', 'M.Salah', 'Salah', 'Palmer', 'Evanilson', 'Gabriel')):
    P = load_params()
    D = common.load()
    S = D[D.season == paths.CURRENT_SEASON].copy()
    R, X = apply(S, P)
    lab1 = v2.v1_labels(S)
    out = {'histories': {}, 'top15': []}
    picks = [n for n in names if (S.player == n).any()]
    last_g = int(S.g.max())
    Lw = S[S.g == last_g]
    prem = Lw[(Lw.price >= 9.5) & ~Lw.player.isin(picks)].sort_values('own_all', ascending=False)
    if len(prem):
        picks.insert(1, prem.player.iloc[0])                      # the most-owned premium other than those named
    pts = S.groupby('player').pts_last.sum()
    bud = S[(S.pos == 'DEF') & (S.price <= 4.6)].player.unique()
    gk = S[S.pos == 'GKP'].player.unique()
    if len(bud):
        picks.append(pts.loc[bud].sort_values(ascending=False).index[0])   # budget defender with the best run
    if len(gk):
        picks.append(pts.loc[gk].sort_values(ascending=False).index[0])    # the top-scoring keeper
    for nm in dict.fromkeys(picks):
        ix = S.index[S.player == nm]
        out['histories'][nm] = {'pos': S.pos[ix[0]], 'price_now': float(S.price[ix[-1]]), 'rows': [
            {'gw': int(S.g[i]), 'v1': lab1[i], 'v4': R.lab[i], 'level': float(R.level[i]), 'rank': int(R['rank'][i]),
             'value': None if pd.isna(R.value[i]) else float(R.value[i]), 'pts_next3': None if pd.isna(S.pts_next3[i]) else float(S.pts_next3[i])}
            for i in ix]}
    last = int(S.g.max())
    L = S[S.g == last].assign(level=R.level, lab=R.lab, rank=R['rank'], value=R.value).sort_values('rank').head(15)
    for i, r in L.iterrows():
        out['top15'].append({'rank': int(r['rank']), 'player': r.player, 'pos': r.pos, 'price': float(r.price), 'v4': r.lab,
                             'v1': lab1[i], 'level': float(r.level), 'value': None if pd.isna(r.value) else float(r.value),
                             'why': why(X, i, P)})
    out['gameweek'] = last
    with open(os.path.join(paths.TABLES, 'v4_face_validity.json'), 'w') as fh:
        json.dump(out, fh, indent=1, ensure_ascii=False)
    return out

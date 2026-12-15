"""Cold premium midfielders under v5 (definitions fixed in outputs/mid_definitions.json before any outcome was computed).
All on the seven seasons already examined (2019-20 to 2021-22 with Understat inputs; 2022-23 from GW18; 2023-24 to 2025-26)."""
import json
import os

import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from sklearn.linear_model import RidgeCV
from sklearn.preprocessing import StandardScaler

from . import paths, v4search, v5, v5_1, v5rules
from .v3eval import contrast, group_reps, spearman_reps

SEASONS = v5_1.SEASONS


def ci(parts, fn):
    pts, reps = group_reps(parts)
    return contrast(pts, reps, fn)


def cold_masks(E):
    sec = (E.starts_3 >= 2) & (E.gws_season >= 6)
    mid = sec & (E.pos == 'MID')
    prem9 = mid & (E.price >= 9.0)
    m9 = E[prem9].groupby(['season', 'g']).ppg_season.transform('mean').reindex(E.index)
    return {'D1': prem9 & (E.pts_6 < 3.5), 'D2': mid & (E.price >= 8.0) & (E.pts_6 < 3.5), 'D3': prem9 & (E.ppg_season <= m9 - 1.0),
            'DEF premium cold': sec & (E.pos == 'DEF') & (E.price >= 6.0) & (E.pts_6 < 3.0),
            'FWD premium cold': sec & (E.pos == 'FWD') & (E.price >= 9.0) & (E.pts_6 < 3.5)}, mid, prem9


def part_a(A, E, lv, v1):
    masks, mid, prem9 = cold_masks(E)
    out = {}
    res_ = (E.pts_next3 - lv.loc[E.index])
    for nm, m in masks.items():
        d = E[m]
        r = {'rows': int(m.sum()), 'players': int(d.pid.nunique()), 'mean_level_v5': float(lv.loc[d.index].mean()),
             'next3': float(d.pts_next3.mean()), 'next5': float(d.pts_next5.mean()),
             'residual_next3_minus_level': ci({'x': d.assign(_y=res_)}, lambda x: x['x']),
             'ppg_implied_next3': float(3 * d.ppg_season.mean()), 'v1_share_buy_or_must': float(v1.loc[d.index].isin(['Buy', 'Must have']).mean())}
        if nm in ('D1', 'D2', 'D3'):
            pos_prem = (mid & (E.price >= (8.0 if nm == 'D2' else 9.0))) & ~m
            lo, hi = np.percentile(d.ppg_season, [10, 90])
            npm = mid & (E.price < 7.0) & E.ppg_season.between(lo, hi)
            r['other_premium_residual'] = ci({'x': E[pos_prem].assign(_y=res_)}, lambda x: x['x'])
            r['non_premium_same_ppg_residual'] = ci({'x': E[npm].assign(_y=res_)}, lambda x: x['x'])
            r['non_premium_same_ppg_next3'] = float(E.pts_next3[npm].mean())
        out[nm] = r
    return out


def part_b(A, E, R):
    X = A.assign(_in=R.inform.astype(bool), _lab=R.lab).sort_values(['season', 'element', 'g'])
    grp = X.groupby(['season', 'element'])
    prev_in, prev_g = grp._in.shift(1), grp.g.shift(1)
    start = X._in & ~(prev_in.fillna(False).astype(bool) & (prev_g == X.g - 1))
    run_id = start.cumsum().where(X._in)
    runs = X[X._in].groupby(run_id[X._in]).agg(n=('g', 'size'), price=('price', 'first'), pos=('pos', 'first'))
    out = {'run_length': {nm: {'mean': float(r.n.mean()), 'median': float(r.n.median()), 'share_6_plus': float((r.n >= 6).mean()), 'runs': int(len(r))}
                          for nm, r in (('premium MID (>= 9.0)', runs[(runs.pos == 'MID') & (runs.price >= 9.0)]),
                                        ('other MID', runs[(runs.pos == 'MID') & (runs.price < 9.0)]), ('DEF and FWD', runs[runs.pos != 'MID']))}}
    Ein = E[R.inform.loc[E.index].astype(bool) & (E.pos == 'MID')]
    med = Ein.groupby(['season', 'g']).ppg_season.transform('median')
    pm = Ein[(R.lab.loc[Ein.index] == 'Must have') & (Ein.price >= 9.0)]
    out['premium_mid_must_weeks_below_median_inform_mid_ppg'] = float((pm.ppg_season < med.loc[pm.index]).mean())
    ex = X[(prev_in.fillna(False).astype(bool)) & (prev_g == X.g - 1) & ~X._in]
    pv = grp[['mins_3', 'price', 'xgi90_6']].shift(1).loc[ex.index]
    trig = pd.DataFrame({'minutes_loss': ex.mins_3 < pv.mins_3 - 20, 'price_drop': ex.price < pv.price,
                         'xgi_drop': ex.xgi90_6 < pv.xgi90_6 - 0.05})
    for nm, mask in (('premium MID', (ex.pos == 'MID') & (ex.price >= 9.0)), ('other', ~((ex.pos == 'MID') & (ex.price >= 9.0)))):
        t = trig[mask.to_numpy()]
        out[f'exits_{nm}'] = {'n': int(len(t)), **{k: float(t[k].mean()) for k in t}, 'without_minutes_loss': float((~t.minutes_loss).mean())}
    return out


def mid_features(X, pri):
    Y = v4search.prepare(X, pri)
    pa = Y.pos.map({p: v['a'] for p, v in pri['ppg'].items()}).astype(float)
    pb = Y.pos.map({p: v['b'] for p, v in pri['ppg'].items()}).astype(float)
    pp = pa + pb * Y.price.astype(float)
    gw = Y.gws_season.astype(float)
    ppg = Y.ppg_season.astype(float)
    for k in (4, 8, 12):
        Y[f'ppg_shr_k{k}'] = (gw * ppg + k * pp) / (gw + k)
    Y['ppg_gap'] = ppg - pp
    for k in (4, 8):
        Y[f'price_decay_k{k}'] = Y.price.astype(float) * k / (k + gw)
        Y[f'ppg_weight_k{k}'] = ppg * gw / (k + gw)
    return Y


BASE = ['mins_3', 'starts_3', 'xgi90_6_shr']
VARIANTS = {'v5': BASE + ['price'], 'ppg_shr_k4': BASE + ['ppg_shr_k4'], 'ppg_shr_k8': BASE + ['ppg_shr_k8'], 'ppg_shr_k12': BASE + ['ppg_shr_k12'],
            'price_plus_ppg_gap': BASE + ['price', 'ppg_gap'], 'decaying_price_k4': BASE + ['price_decay_k4', 'ppg_weight_k4'],
            'decaying_price_k8': BASE + ['price_decay_k8', 'ppg_weight_k8'], 'v5_plus_pts6': BASE + ['price', 'pts_6']}


def part_c(A, E):
    pred = {k: pd.Series(np.nan, index=E.index) for k in VARIANTS}
    M = E[E.pos == 'MID']
    for h in SEASONS:
        tr = M[M.season != h]
        pri = v4search.fit_priors(E[E.season != h])
        Ft, Fh = mid_features(tr, pri), mid_features(M[M.season == h], pri)
        for k, cols in VARIANTS.items():
            med = Ft[cols].astype(float).median()
            sc = StandardScaler().fit(Ft[cols].astype(float).fillna(med))
            m = RidgeCV(alphas=np.logspace(-1, 4, 12)).fit(sc.transform(Ft[cols].astype(float).fillna(med)), tr.pts_next3)
            pred[k].loc[Fh.index] = m.predict(sc.transform(Fh[cols].astype(float).fillna(med)))
    S = M[(M.starts_3 >= 2)]
    masks, _, _ = cold_masks(E)
    d1 = masks['D1'].loc[M.index]
    pts, reps = spearman_reps(S, {k: v.loc[S.index] for k, v in pred.items()}, 'pts_next3')
    out = {}
    for k in VARIANTS:
        top = M.assign(_p=pred[k].loc[M.index]).sort_values(['season', 'g', '_p'], ascending=[True, True, False]).groupby(['season', 'g']).head(4)
        top5 = M.assign(_p=pred['v5'].loc[M.index]).sort_values(['season', 'g', '_p'], ascending=[True, True, False]).groupby(['season', 'g']).head(4)
        early = S[S.g <= 8]
        r = {'spearman_starters': pts[k], 'spearman_minus_v5': contrast(pts, reps, lambda x, k=k: x[k] - x['v5']),
             'top4_next3': float(top.pts_next3.mean()),
             'top4_minus_v5': ci({'a': top.assign(_y=top.pts_next3), 'b': top5.assign(_y=top5.pts_next3)}, lambda x: x['a'] - x['b']),
             'calibration_slope': v4search.cal_slope(pred[k].loc[M.index], M.pts_next3),
             'd1_residual': float((M.pts_next3 - pred[k].loc[M.index])[d1].mean()),
             'early_gw6_8_spearman': float(spearmanr(pred[k].loc[early.index], early.pts_next3)[0])}
        dd = M[d1]
        r['d1_abs_residual_minus_v5'] = ci({'x': dd.assign(_y=(dd.pts_next3 - pred[k].loc[dd.index]).abs() - (dd.pts_next3 - pred['v5'].loc[dd.index]).abs())},
                                           lambda x: x['x'])
        r['d1_residual_minus_v5'] = ci({'x': dd.assign(_y=pred['v5'].loc[dd.index] - pred[k].loc[dd.index])}, lambda x: x['x'])
        prem = top[top.price >= 9.0].sort_values(['season', 'element', 'g'])
        g2 = prem.groupby(['season', 'element']).g
        st = (g2.diff() != 1).cumsum()
        r['premium_mean_weeks_in_top4'] = float(prem.groupby(st).size().mean()) if len(prem) else np.nan
        out[k] = r
    return out


def main():
    A = v5_1.assemble()
    R, _ = v5.apply(A, v5rules.PARAMS)
    E = A[A['eval'] & A.pts_next3.notna()]
    res = {'note': 'seven seasons already examined; definitions in outputs/mid_definitions.json', 'A': part_a(A, E, R.level, A.v1_label),
           'B': part_b(A, E, R), 'C': part_c(A, E)}
    from .v4eval import clean
    with open(os.path.join(paths.TABLES, 'mid_check.json'), 'w') as fh:
        json.dump(clean(res), fh, indent=1)
    return res

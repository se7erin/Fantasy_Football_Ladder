"""Rules v4 evaluation: the primary endpoints P1-P3, the guardrails and the secondary (reported, not judged) metrics of
the coordinator's v4 design.  The same code runs the leave-one-season-out GATE on the development seasons (fit on one,
evaluate on the other, both directions) and, only if the gate passes and v4 is frozen and the coordinator agrees, the
one evaluation on the fresh holdouts.

Intervals: two-way (player-season x season-gameweek) pigeonhole bootstrap, percentile 95%, shared weights (paired),
from ladderlab/v3eval.  Outcome: RAW points in gameweeks g+1..g+3 (double gameweeks both matches, blanks 0).
Actionable rows: 2+ starts in the previous three gameweeks.
"""
import hashlib
import json
import os

import numpy as np
import pandas as pd

from . import paths, q_labels, criteria, v3
from .v3eval import better, contrast, group_reps, no_higher, no_worse, sell_events, spearman_reps

Y = 'pts_next3'
GOOD = ('Buy', 'Must have')
DASH = '–'
DELTA = {'spearman': 0.02, 'must_points': 1.0, 'lag_weeks': 1.0}
SIZES = {'must': (3.0, 7.0), 'buylist': (10.0, 20.0), 'trending': (0.3, 4.0)}
LADDER = ['Must have', 'Buy', 'Trending', 'Watch', 'Hold', 'N', 'Sell', DASH]      # for the single monotone-trend test
FROZEN_FILES = ('outputs/proposal_v4.json', 'ladderlab/v4rules.py', 'outputs/preregistration_v4.json')
FROZEN = {}


def sha256(rel):
    with open(os.path.join(paths.RESEARCH, rel), 'rb') as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def confirm_frozen():
    if not FROZEN:
        raise SystemExit('v4 is not frozen (v4eval.FROZEN is empty): no evaluation on the fresh holdout seasons')
    bad = [f for f in FROZEN_FILES if sha256(f) != FROZEN.get(f)]
    if bad:
        raise SystemExit(f'frozen files changed since the freeze ({", ".join(bad)}): the fresh evaluation refuses to run')
    return True


# ------------------------------------------------------------------ baseline for P3
def baseline_table(T):
    """Per position: price-band edges (sextiles of the training prices) and the mean next-3 of regular starters in
    each band (training rows)."""
    out = {}
    for p_, g in T.groupby('pos'):
        edges = sorted(set(float(np.round(q, 1)) for q in np.quantile(g.price, [1 / 6, 2 / 6, 3 / 6, 4 / 6, 5 / 6])))
        b = np.searchsorted(edges, g.price.to_numpy(float), side='right')
        st = g.starts_3.astype(float).to_numpy() >= 2
        means = [float(g[Y].to_numpy(float)[st & (b == k)].mean()) if (st & (b == k)).any() else float(g[Y][st].mean())
                 for k in range(len(edges) + 1)]
        out[p_] = {'edges': edges, 'means': [round(m, 3) for m in means]}
    return out


def baseline_pred(X, tab):
    pred = np.full(len(X), np.nan)
    for p_, t in tab.items():
        m = (X.pos == p_).to_numpy()
        pred[m] = np.asarray(t['means'])[np.searchsorted(t['edges'], X.price.to_numpy(float)[m], side='right')]
    return pred


# ------------------------------------------------------------------ endpoints
def p1_rank(E, level):
    A = E[E.starts_3.astype(float) >= 2]
    sc = {'v4 level': level.loc[A.index], 'v1 three-week box sum': A.s3.astype(float),
          'minutes a gameweek, last 3': A.mins_3.astype(float), 'points a gameweek, season': A.ppg_season.astype(float),
          'price': A.price.astype(float)}
    pts, reps = spearman_reps(A, sc, Y)
    out = {'rho': pts}
    out['vs_v1'] = contrast(pts, reps, lambda x: x['v4 level'] - x['v1 three-week box sum'])
    out['vs_trivial'] = {k: contrast(pts, reps, lambda x, k=k: x['v4 level'] - x[k])
                         for k in ('minutes a gameweek, last 3', 'points a gameweek, season', 'price')}
    out['pass'] = bool(better(out['vs_v1']) and all(no_worse(c, DELTA['spearman']) for c in out['vs_trivial'].values()))
    return out


def same_size(E, lab_a, key_a, lab_b, key_b, ys=(Y,)):
    def cut(lab, key, sizes):
        t = E.assign(_on=lab.loc[E.index].isin(GOOD).to_numpy(), _k=key.loc[E.index].to_numpy())
        t = t[t._on].sort_values(['season', 'g', '_k', 'pts_3', 'element'], ascending=[True, True, False, False, True])
        t['_r'] = t.groupby(['season', 'g']).cumcount()
        t = t[t._r < [sizes.get((s, g), 0) for s, g in zip(t.season, t.g)]]
        return E.index.isin(t.index)
    na = E[lab_a.loc[E.index].isin(GOOD)].groupby(['season', 'g']).size()
    nb = E[lab_b.loc[E.index].isin(GOOD)].groupby(['season', 'g']).size()
    sizes = pd.concat([na, nb], axis=1).fillna(0).min(axis=1).to_dict()
    ma, mb = cut(lab_a, key_a, sizes), cut(lab_b, key_b, sizes)
    out = {'cut_size_per_week': float(np.mean(list(sizes.values()))) if sizes else np.nan}
    for y in ys:
        pts, reps = group_reps({'b': E[mb].assign(_y=E[y]), 'a': E[ma].assign(_y=E[y])})
        out[y] = dict(contrast(pts, reps, lambda x: x['b'] - x['a']), mean_v4=pts['b'], mean_v1=pts['a'])
    return out


def p2_by_position(E, sets):
    out = {}
    for p_ in ('GKP', 'DEF', 'MID', 'FWD'):
        Ep = E[E.pos == p_]
        r = same_size(Ep, sets['v1']['lab'], sets['v1']['key'], sets['v4']['lab'], sets['v4']['key'])
        out[p_] = dict(r[Y], cut_size_per_week=r['cut_size_per_week'])
    return out


def p2_buylist(E, sets):
    out = same_size(E, sets['v1']['lab'], sets['v1']['key'], sets['v4']['lab'], sets['v4']['key'], ys=(Y, 'adj_start3'))
    out['pass'] = better(out[Y])
    return out


def p3_calibration(E, level, base_tab, base_pred=None):
    lv = level.loc[E.index].to_numpy(float)
    cuts = np.quantile(lv, np.arange(1, 10) / 10)
    dec = np.searchsorted(cuts, lv, side='right')
    parts_y = {f'd{k}': E[dec == k].assign(_y=E[Y]) for k in range(10)}
    parts_p = {f'd{k}': E[dec == k].assign(_y=lv[dec == k]) for k in range(10)}
    py, ry = group_reps(parts_y)
    pp, rp = group_reps(parts_p)
    names = [f'd{k}' for k in range(10) if len(parts_y[f'd{k}'])]

    def slope(my, mp):
        x = np.array([mp[k] for k in names], float)
        y = np.array([my[k] for k in names], float)
        ok = np.isfinite(x) & np.isfinite(y)
        return float(np.polyfit(x[ok], y[ok], 1)[0]) if ok.sum() >= 3 else np.nan
    est = slope(py, pp)
    Bn = len(next(iter(ry.values())))
    reps = np.array([slope({k: ry[k][b] for k in names}, {k: rp[k][b] for k in names}) for b in range(Bn)])
    from .v3eval import ci
    lo, hi = ci(reps)
    A = E[E.starts_3.astype(float) >= 2]
    base = (pd.Series(baseline_pred(A, base_tab), index=A.index) if base_pred is None else base_pred.loc[A.index])
    d = (A[Y] - level.loc[A.index]).abs() - (A[Y] - base).abs()
    pts, rr = group_reps({'x': A.assign(_y=d)})
    mae = contrast(pts, rr, lambda x: x['x'])
    out = {'slope': {'est': est, 'lo': lo, 'hi': hi}, 'deciles': {'predicted': [pp[k] for k in names], 'realised': [py[k] for k in names]},
           'mean_predicted': float(lv.mean()), 'mean_realised': float(E[Y].mean()),
           'mae_actionable': float((A[Y] - level.loc[A.index]).abs().mean()), 'mae_baseline_actionable': float((A[Y] - base).abs().mean()),
           'mae_minus_baseline': mae}
    out['pass'] = bool(np.isfinite(est) and 0.8 <= est <= 1.2 and np.isfinite(mae['hi']) and mae['hi'] < 0)
    return out


def guardrails(D, E, sets, seasons):
    lab4, lab1 = sets['v4']['lab'], sets['v1']['lab']
    g = {'sizes': {}}
    ok = True
    for s in seasons:
        Es = E[E.season == s]
        sz = {'must': v3.per_week(Es, lab4, ['Must have']), 'buylist': v3.per_week(Es, lab4, GOOD),
              'trending': v3.per_week(Es, lab4, ['Trending'])}
        sz['pass'] = all(SIZES[k][0] <= sz[k] <= SIZES[k][1] for k in SIZES)
        g['sizes'][s] = sz
        ok &= sz['pass']
    from .v3eval import churn_rows
    C = churn_rows(D, seasons, lab4, lab1)
    pts, reps = group_reps({'x': C.assign(_y=C.ca - 1.25 * C.cb)})
    g['churn'] = dict(contrast(pts, reps, lambda x: x['x']), v4=float(C.ca.mean()), v1=float(C.cb.mean()))
    g['churn']['pass'] = bool(np.isfinite(g['churn']['hi']) and g['churn']['hi'] < 0)
    pts, reps = group_reps({'a': E[lab4.loc[E.index] == 'Must have'].assign(_y=E[Y]),
                            'b': E[lab1.loc[E.index] == 'Must have'].assign(_y=E[Y])})
    g['must_vs_v1'] = dict(contrast(pts, reps, lambda x: x['a'] - x['b']), v4=pts['a'], v1=pts['b'])
    g['must_vs_v1']['pass'] = no_worse(g['must_vs_v1'], DELTA['must_points'])
    ev4, ev1 = sell_events(D, lab4, seasons), sell_events(D, lab1, seasons)
    ev4 = ev4[ev4.idx.isin(E.index)] if len(ev4) else ev4
    ev1 = ev1[ev1.idx.isin(E.index)] if len(ev1) else ev1
    pts, reps = group_reps({'a': ev4.assign(_y=ev4.lag) if len(ev4) else pd.DataFrame(columns=['_y', 'pid', 'gw_id']),
                            'b': ev1.assign(_y=ev1.lag) if len(ev1) else pd.DataFrame(columns=['_y', 'pid', 'gw_id'])})
    g['sell_lag'] = dict(contrast(pts, reps, lambda x: x['a'] - x['b']), v4=pts['a'], v1=pts['b'], n_v4=len(ev4), n_v1=len(ev1))
    g['sell_lag']['pass'] = no_higher(g['sell_lag'], DELTA['lag_weeks'])
    W = v3.recent(D, lab4, ('Buy', 'Must have', 'Hold'), 3).loc[E.index]
    gap = v3.realized_gap(D, lab4).loc[E.index]
    le = lab4.loc[E.index]
    G = E.assign(_y=gap)
    parts = {'Sell': G[W & (le == 'Sell')].dropna(subset=['_y']), 'Kept': G[W & le.isin(['Buy', 'Must have', 'Hold'])].dropna(subset=['_y']),
             'Hold': G[W & (le == 'Hold')].dropna(subset=['_y'])}
    pts, reps = group_reps(parts)
    g['sell_minus_kept'] = dict(contrast(pts, reps, lambda x: x['Sell'] - x['Kept']), n_sell=len(parts['Sell']))
    g['sell_minus_kept']['pass'] = better(g['sell_minus_kept'])
    g['sell_minus_hold_secondary'] = contrast(pts, reps, lambda x: x['Sell'] - x['Hold'])
    g['pass'] = bool(ok and g['churn']['pass'] and g['must_vs_v1']['pass'] and g['sell_lag']['pass'] and g['sell_minus_kept']['pass'])
    return g


def secondary(D, E, sets):
    lab4, lab1 = sets['v4']['lab'], sets['v1']['lab']
    out = {}
    order = {L: len(LADDER) - i for i, L in enumerate(LADDER)}
    sc = {'v4 ladder order': lab4.loc[E.index].map(order).astype(float), 'v1 ladder order': lab1.loc[E.index].map(order).astype(float)}
    pts, reps = spearman_reps(E, sc, Y)
    out['ladder_trend'] = {'rho': pts, 'v4_minus_v1': contrast(pts, reps, lambda x: x['v4 ladder order'] - x['v1 ladder order'])}
    for tag, lab in (('v4', lab4), ('v1', lab1)):
        conv, rec = v3.trend_metrics(D, lab, E.season.iloc[0]) if E.season.nunique() == 1 else (np.nan, np.nan)
        out[f'trending_{tag}'] = {'conversion': conv, 'recall': rec}
    up = q_labels.future_in(D, lab4, targets=('Trending', 'Buy', 'Must have'), weeks=3).loc[E.index]
    le = lab4.loc[E.index]
    out['watch_step_up'] = {'Watch': float(up[(le == 'Watch') & up.notna()].mean()), 'N': float(up[(le == 'N') & up.notna()].mean())}
    sc = {'v4 level': sets['v4']['level'].loc[E.index], 'v1 three-week box sum': E.s3.astype(float)}
    A = E[E.starts_3.astype(float) >= 2]
    pts, reps = spearman_reps(A, {k: v.loc[A.index] for k, v in sc.items()}, 'adj_start3')
    out['price_adjusted_actionable'] = {'rho': pts, 'v4_minus_v1': contrast(pts, reps, lambda x: x['v4 level'] - x['v1 three-week box sum'])}
    out['per_position_rho_actionable'] = {p_: float(pd.Series(sets['v4']['level'].loc[A.index][A.pos == p_]).corr(A[Y][A.pos == p_], method='spearman'))
                                          for p_ in ('GKP', 'DEF', 'MID', 'FWD')}
    out['by_label'] = {L: {'n': int((le == L).sum()), 'next3': float(E[Y][le == L].mean()), 'p_high3': float(E.high3[le == L].mean()),
                           'p_high1': float(E.high1[le == L].mean()),
                           'lift_high1': float(E.high1[le == L].mean() / E.pos_rate_high1[le == L].mean()) if (le == L).any() else np.nan}
                       for L in LADDER if (le == L).any()}
    return out


def evaluate(D, sets, seasons, base_tab, with_secondary=True):
    E = D[D.season.isin(seasons) & D['eval'] & D[Y].notna()]
    lv = sets['v4']['level']
    res = {'seasons': list(seasons), 'rows': int(len(E)), 'actionable_rows': int((E.starts_3.astype(float) >= 2).sum())}
    res['P1'] = p1_rank(E, lv)
    res['P2'] = p2_buylist(E, sets)
    res['P3'] = p3_calibration(E, lv, base_tab)
    res['guardrails'] = guardrails(D, E, sets, seasons)
    if with_secondary:
        res['secondary'] = secondary(D, E, sets)
    res['pass_primary'] = bool(res['P1']['pass'] and res['P2']['pass'] and res['P3']['pass'])
    res['pass'] = bool(res['pass_primary'] and res['guardrails']['pass'])
    return res


def clean(o):
    if isinstance(o, dict):
        return {str(k): clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [clean(v) for v in o]
    if isinstance(o, (np.floating, float)):
        return None if not np.isfinite(o) else round(float(o), 5)
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, np.bool_):
        return bool(o)
    return o

"""Question 7: the boxes themselves.

7a equal versus fitted weights per position; 7b position-specific boxes (defence, saves, defensive contributions,
defenders' attacking returns, bonus/BPS for every position); 7c margins instead of ticks (levels, z-scores, capped
margins) and over-performance versus xG; 7d Demand magnitude and the (thin) top-manager tests on 2026-27;
7e minutes trend, fixtures over the next three, home/away, price band.

Scoring metrics (always within position, rows with a next-3 outcome, gameweek 6+):
  rho      Spearman correlation between the score and next-3 points (pooled over weeks, averaged over positions
           weighted by rows);
  top15    mean band-adjusted next-3 points of each week's 15 best-scored players (ties broken by points a game);
  ladder   the v1 state machine run on the modified boxes: Buy-list size per week and its next-3 points.
Thresholds and weights are fitted on 2024-25 only.
"""
import json
import os

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

from . import boot, common, paths, rules

DEV, H1, H2 = paths.DEV, paths.HOLD1, paths.HOLD2
SEASONS = paths.SEASONS
POSS = ['GKP', 'DEF', 'MID', 'FWD']
NAMES = ['Form', 'Returns', 'Chances', 'Starts', 'Steady', 'Demand']
BL = list(common.BUYLIST)


def evalrows(D, s):
    return D[(D.season == s) & D['eval'] & D.pts_next3.notna()]


def rho_within(E, score):
    tot, n = 0.0, 0
    per = {}
    for p in POSS:
        m = (E.pos == p).to_numpy()
        x, y = score[m], E.pts_next3.to_numpy()[m]
        ok = np.isfinite(x)
        if ok.sum() < 30 or np.nanstd(x[ok]) == 0:
            per[p] = np.nan
            continue
        r = spearmanr(x[ok], y[ok])[0]
        per[p] = r
        tot += r * ok.sum()
        n += ok.sum()
    return (tot / n if n else np.nan), per


def topn_mean(E, score, n=15, y='adj_band3'):
    t = pd.DataFrame({'g': E.g.to_numpy(), 's': score, 'tie': E.pts_3.to_numpy(), 'y': E[y].to_numpy()})
    t = t.sort_values(['g', 's', 'tie'], ascending=[True, False, False])
    top = t.groupby('g').head(n)
    return float(top.y.mean())


def topn_mask(E, score, sizes, tie=None):
    """Boolean mask over E: each week's best `sizes[g]` rows by score (ties broken by points a game)."""
    t = pd.DataFrame({'g': E.g.to_numpy(), 's': score, 'tie': (E.pts_3 if tie is None else tie).to_numpy(),
                      'i': np.arange(len(E))})
    t = t.sort_values(['g', 's', 'tie'], ascending=[True, False, False])
    t['r'] = t.groupby('g').cumcount()
    t['cap'] = t.g.map(sizes).fillna(0)
    keep = t[t.r < t.cap].i.to_numpy()
    m = np.zeros(len(E), bool)
    m[keep] = True
    return m


def score_metrics(D, scorefn, B=200, name='', compare_to=None):
    """rho and top15 for a score function per season, with paired bootstrap against compare_to (default v1 boxes)."""
    out = []
    for s in SEASONS:
        E = evalrows(D, s)
        sc = np.asarray(scorefn(E), float)
        base = np.asarray((compare_to or (lambda X: X.boxes))(E), float)

        def pair(X, sc=None):
            ix = X.index
            a = rho_within(X, sc_s.loc[ix].to_numpy())[0]
            b = rho_within(X, base_s.loc[ix].to_numpy())[0]
            return a, b
        sc_s, base_s = pd.Series(sc, index=E.index), pd.Series(base, index=E.index)
        r = boot.paired_boot_stat(E, pair, B=B)
        per = rho_within(E, sc)[1]
        out.append({'variant': name, 'season': s, 'rho': r['a'], 'rho_base': r['b'], 'rho_diff': r['diff'],
                    'rho_diff_lo': r['diff_lo'], 'rho_diff_hi': r['diff_hi'], 'top15_band3': topn_mean(E, sc),
                    'top15_band3_base': topn_mean(E, base), 'n': int(len(E)),
                    **{f'rho_{p}': per[p] for p in POSS}})
    return out


# ------------------------------------------------------------------ box definitions
def v1_ticks(X):
    return {n: X['bx_' + n].to_numpy(float) for n in NAMES}


def tick_sum(t):
    return sum(t[n] for n in t)


def modified_boxes(X, mod):
    """Box count after one modification {'replace': box, 'with': fn(X) -> bool array, 'pos': [...]}."""
    t = v1_ticks(X)
    if mod is None:
        return tick_sum(t)
    pos = X.pos.isin(mod['pos']).to_numpy()
    new = np.asarray(mod['with'](X), float)
    if mod.get('replace'):
        t[mod['replace']] = np.where(pos, new, t[mod['replace']])
        return tick_sum(t)
    return tick_sum(t) + np.where(pos, new, 0.0)        # an added 7th box


def q_thresholds(D, col, pos, qs=(0.3, 0.4, 0.5, 0.6, 0.7), lower_is_better=False):
    E = evalrows(D, DEV)
    v = E.loc[E.pos.isin(pos), col].dropna()
    return [(q, float(v.quantile(1 - q if not lower_is_better else q))) for q in qs]


CANDIDATES = [
    # name, box replaced (None = added), positions, column, direction, fixed threshold or None (fit on dev quantiles)
    ('Defence: team xGC per match (season) low, instead of bonus', 'Chances', ['GKP', 'DEF'], 'team_xgc_pg', 'low', None),
    ('Defence: team xGC per match (last 3) low, instead of bonus', 'Chances', ['GKP', 'DEF'], 'team_xgc_3', 'low', None),
    ('BPS (last 3) high, instead of bonus', 'Chances', ['GKP', 'DEF'], 'bps_3', 'high', None),
    ('xGI (last 3) high, instead of bonus (defenders)', 'Chances', ['DEF'], 'xgi_3', 'high', None),
    ('Saves (last 3) high, instead of bonus (keepers)', 'Chances', ['GKP'], 'saves_3', 'high', None),
    ('BPS (last 3) high, instead of xGI (midfielders, forwards)', 'Chances', ['MID', 'FWD'], 'bps_3', 'high', None),
    ('Bonus 1+, instead of xGI (midfielders, forwards)', 'Chances', ['MID', 'FWD'], 'bonus_3', 'high', 1.0),
    ('Quality: season points per gameweek high, instead of Steady', 'Steady', POSS, 'ppg_season', 'high', None),
    ('Quality: season points per gameweek high, instead of Demand', 'Demand', POSS, 'ppg_season', 'high', None),
    ('Minutes: season minutes per gameweek high, instead of Starts', 'Starts', POSS, 'mins_pg_season', 'high', None),
    ('Demand: net transfers in >= x% of owners, instead of net > 0', 'Demand', POSS, 'net_owner_pct', 'high', None),
    ('Demand: transfers in >= x% of all managers, instead of net > 0', 'Demand', POSS, 'tin_pct', 'high', None),
    ('Fixtures: next three opponents concede a lot, instead of Demand', 'Demand', POSS, 'opp_conc_next3', 'high', None),
    ('Fixtures: next three opponents concede a lot, as a 7th box', None, POSS, 'opp_conc_next3', 'high', None),
    ('Quality: season points per gameweek high, as a 7th box', None, POSS, 'ppg_season', 'high', None),
]
DC_CANDIDATE = ('Defensive contribution points (last 3) >= 2, instead of bonus (defenders)', 'Chances', ['DEF'], 'dc_pts_3', 'high', 2.0)


def fit_candidate(D, cand, dev=DEV):
    """Choose the threshold on `dev` (quantile grid) maximizing rho of the modified box count; returns mod dict."""
    name, rep, pos, col, direction, fixed = cand
    E = evalrows(D, dev)
    if fixed is not None:
        thr_list = [(None, fixed)]
    else:
        v = E.loc[E.pos.isin(pos), col].dropna()
        thr_list = [(q, float(v.quantile(q))) for q in (0.3, 0.4, 0.5, 0.6, 0.7)]
    best = None
    for q, thr in thr_list:
        if direction == 'high':
            fn = (lambda X, c=col, t=thr: (X[c].fillna(-np.inf) >= t).to_numpy())
        else:
            fn = (lambda X, c=col, t=thr: (X[c].fillna(np.inf) <= t).to_numpy())
        mod = {'replace': rep, 'with': fn, 'pos': pos}
        r = rho_within(E, modified_boxes(E, mod))[0]
        if best is None or r > best[0]:
            best = (r, q, thr, mod)
    r, q, thr, mod = best
    mod.update({'name': name, 'column': col, 'direction': direction, 'threshold': thr, 'quantile': q, 'dev_rho': r,
                'fitted_on': dev})
    return mod


def ladder_metrics(D, k):
    """v1 state machine and overlays on box counts k: Buy-list size per week and next-3 of listed rows, per season."""
    X = D.assign(_k=k)
    lab, st = rules.labels(X, None, k_col='_k')
    out = {}
    for s in SEASONS:
        E = D[(D.season == s) & D['eval']]
        on = lab.loc[E.index].isin(BL)
        size = E[on].groupby('g').size().reindex(sorted(E.g.unique()), fill_value=0)
        E3 = E[on & E.pts_next3.notna()]
        out[s] = {'size': float(size.mean()), 'next3': float(E3.pts_next3.mean()), 'band3': float(E3.adj_band3.mean()),
                  'n3': int(len(E3)), 'next1': float(E[on].pts_next1.mean())}
    return out, lab


def q7a(D, B):
    """Fitted per-position weights for the six ticks (OLS on next-3, 2024-25) versus the plain count."""
    E = evalrows(D, DEV)
    W = {}
    rows = []
    for p in POSS:
        P = E[E.pos == p]
        X = np.column_stack([np.ones(len(P))] + [P['bx_' + n].to_numpy(float) for n in NAMES])
        beta = np.linalg.lstsq(X, P.pts_next3.to_numpy(float), rcond=None)[0]
        W[p] = dict(zip(NAMES, beta[1:]))
        rows.append({'pos': p, 'intercept': beta[0], **{n: beta[1 + j] for j, n in enumerate(NAMES)}, 'n': len(P)})

    def fitted(X):
        out = np.zeros(len(X))
        for p in POSS:
            m = (X.pos == p).to_numpy()
            out[m] = sum(W[p][n] * X.loc[m, 'bx_' + n].to_numpy(float) for n in NAMES)
        return out
    met = score_metrics(D, fitted, B=B, name='fitted weights per position (OLS, 2024-25)')
    # ladder-compatible version: integer weights 0/1/2 rounded from the fitted ones (scaled so the mean weight is 1)
    return pd.DataFrame(rows), pd.DataFrame(met), W


def q7b(D, B):
    mods, met, lad = [], [], []
    base_lad, _ = ladder_metrics(D, D.boxes.to_numpy(float))
    for cand in CANDIDATES:
        mod = fit_candidate(D, cand)
        mods.append(mod)
    dc = fit_candidate(D, DC_CANDIDATE, dev=H1)                     # no defensive-contribution data in 2024-25
    mods.append(dc)
    for mod in mods:
        m_ = score_metrics(D, lambda X, mod=mod: modified_boxes(X, mod), B=B, name=mod['name'])
        for r in m_:
            r.update({'threshold': mod['threshold'], 'quantile': mod['quantile'], 'fitted_on': mod['fitted_on'],
                      'replaces': mod['replace'] or '(added as 7th box)', 'positions': '/'.join(mod['pos'])})
        met += m_
        if mod['replace']:                                              # the ladder only works with six boxes
            lm, _ = ladder_metrics(D, modified_boxes(D, mod))
            for s in SEASONS:
                lad.append({'variant': mod['name'], 'season': s, **{f'{k}': v for k, v in lm[s].items()},
                            **{f'v1_{k}': v for k, v in base_lad[s].items()}})
    return mods, pd.DataFrame(met), pd.DataFrame(lad)


def graded_scores(D):
    """Continuous versions of the boxes (7c).  Thresholds as v1: Form 4.5 points a game, Returns 1, Chances 0.5 xGI
    (bonus 1 for GKP/DEF), Starts 3, Steady at most 1 blank, Demand net > 0."""
    back = D.pos.isin(['GKP', 'DEF'])
    ret = np.where(back, D.returns_3 + D.cs_3, D.returns_3)
    ch = np.where(back, D.bonus_3, D.xgi_3)
    ch_thr = np.where(back, 1.0, 0.5)
    t = v1_ticks(D)
    lvl = {'Form': np.clip(D.pts_3 / 4.5, 0, 2), 'Returns': np.clip(ret / 1.0, 0, 2), 'Chances': np.clip(ch / ch_thr, 0, 2)}
    level = tick_sum({**t, **lvl})
    cap = {'Form': t['Form'] + np.clip((D.pts_3 - 4.5) / 4.5, 0, 1),
           'Returns': t['Returns'] + np.clip((ret - 1) / 1.0, 0, 1),
           'Chances': t['Chances'] + np.clip((ch - ch_thr) / ch_thr, 0, 1)}
    capped = tick_sum({**t, **cap})
    # z-scores within season x gameweek x position (only same-week data: no look-ahead)
    zcols = {'pts_3': 1, 'xgi_3': 1, 'returns_3': 1, 'bonus_3': 1, 'starts_3': 1, 'blanks_3': -1, 'crowd_net_prev': 1, 'cs_3': 1}
    Z = 0
    for c, sgn in zcols.items():
        grp = D.groupby(['season', 'g', 'pos'])[c]
        z = (D[c] - grp.transform('mean')) / grp.transform('std').replace(0, np.nan)
        Z = Z + sgn * z.fillna(0).clip(-3, 3)
    return {'level (capped at 2x the threshold)': level, 'tick + capped margin (up to +1 per box)': capped,
            'z-score sum within position and week': Z}


def q7c(D, B):
    met = []
    G = graded_scores(D)
    for nm, sc in G.items():
        s_ = pd.Series(np.asarray(sc, float), index=D.index)
        met += score_metrics(D, lambda X, s_=s_: s_.loc[X.index].to_numpy(), B=B, name=nm)
    # at v1's list size each week: does ranking by a graded score pick better players than v1's labels?
    eq = []
    for s in SEASONS:
        E = evalrows(D, s)
        on_v1 = E.v1.isin(BL).to_numpy()
        sizes = E[on_v1].groupby('g').size().to_dict()
        for nm, sc in G.items():
            sc_e = pd.Series(np.asarray(sc, float), index=D.index).loc[E.index].to_numpy()
            m = topn_mask(E, sc_e, sizes)
            r = boot.paired_diff(E, 'adj_band3', m, on_v1, B=B)
            eq.append({'season': s, 'variant': nm, 'list': 'top-N by score, N = v1 list size that week', **r})
        m = topn_mask(E, E.boxes.to_numpy(float), sizes)
        r = boot.paired_diff(E, 'adj_band3', m, on_v1, B=B)
        eq.append({'season': s, 'variant': 'v1 box count (ties by points a game)', 'list': 'top-N by score, N = v1 list size that week', **r})
    # over-performance versus xG (midfielders and forwards with the Form box ticked)
    luck = []
    for s in SEASONS:
        E = evalrows(D, s)
        P = E[E.pos.isin(['MID', 'FWD']) & (E.bx_Form == 1)].copy()
        P['luck'] = P.returns_3 - P.xgi_3
        qs = P.luck.quantile([1 / 3, 2 / 3]).to_numpy()
        P['tercile'] = np.where(P.luck <= qs[0], 'returns at or below xGI', np.where(P.luck <= qs[1], 'middle', 'returns well above xGI'))
        for tname in ('returns at or below xGI', 'middle', 'returns well above xGI'):
            for kind, y in (('raw', 'pts_next3'), ('band', 'adj_band3'), ('self', 'adj_self3')):
                r = boot.mean_ci(P, y, P.tercile == tname, B=B)
                luck.append({'season': s, 'group': tname, 'kind': kind, **r,
                             'luck_cut_low': float(qs[0]), 'luck_cut_high': float(qs[1])})
        r = boot.diff_means(P, 'adj_band3', (P.tercile == 'returns well above xGI').to_numpy(),
                            (P.tercile == 'returns at or below xGI').to_numpy(), B=B)
        luck.append({'season': s, 'group': 'top minus bottom tercile', 'kind': 'band', 'n': r['n_a'] + r['n_b'],
                     'mean': r['diff'], 'lo': r['lo'], 'hi': r['hi']})
    # regression of next-3 on points a game and xGI (MID/FWD): which carries forward?
    reg = []
    for s in SEASONS:
        E = evalrows(D, s)
        P = E[E.pos.isin(['MID', 'FWD'])]
        X = np.column_stack([np.ones(len(P)), P.pts_3, P.xgi_3 / 3, P.mins_3 / 90])
        y = P.pts_next3.to_numpy(float)
        beta = np.linalg.lstsq(X, y, rcond=None)[0]
        ids = P.pid.to_numpy()
        uniq = np.unique(ids)
        idx = {u: np.flatnonzero(ids == u) for u in uniq}
        rng = np.random.default_rng(boot.SEED)
        reps = []
        for _ in range(300):
            ix = np.concatenate([idx[u] for u in rng.choice(uniq, len(uniq))])
            reps.append(np.linalg.lstsq(X[ix], y[ix], rcond=None)[0])
        reps = np.array(reps)
        for j, nm in enumerate(['intercept', 'points a game (last 3)', 'xGI a game (last 3)', 'share of 90 minutes (last 3)']):
            reg.append({'season': s, 'term': nm, 'coef': beta[j], 'lo': np.percentile(reps[:, j], 2.5),
                        'hi': np.percentile(reps[:, j], 97.5), 'n': len(P)})
    return pd.DataFrame(met), pd.DataFrame(eq), pd.DataFrame(luck), pd.DataFrame(reg)


SIGNALS = ['pts_3', 'mins_3', 'starts_3', 'xgi_3', 'xg_3', 'xa_3', 'returns_3', 'bonus_3', 'bps_3', 'cs_3', 'ict_3',
           'saves_3', 'xgc_3', 'team_xgc_3', 'team_xgc_pg', 'dc_3', 'dc_pts_3', 'opp_conc_next', 'opp_conc_next3',
           'opp_xg_next', 'home_next', 'own_all', 'crowd_net_prev', 'net_owner_pct', 'tin_pct', 'own_change_3', 'price',
           'price_rise_3', 'ppg_season', 'mins_pg_season', 'xgi_pg_season', 'mins_trend', 'luck_3', 'blanks_3', 'boxes']


def signals(D):
    """Univariate Spearman of each signal with next-3 points, and with the part of next-3 the six ticks do not
    explain (residual of a per-position OLS on the ticks fitted in the same season), per position and season."""
    D = D.assign(mins_trend=D.mins_3 - D.mins_prev3, luck_3=D.returns_3 - D.xgi_3)
    rows = []
    for s in SEASONS:
        E = evalrows(D, s)
        for p in POSS:
            P = E[E.pos == p]
            X = np.column_stack([np.ones(len(P))] + [P['bx_' + n].to_numpy(float) for n in NAMES])
            y = P.pts_next3.to_numpy(float)
            res = y - X @ np.linalg.lstsq(X, y, rcond=None)[0]
            for f in SIGNALS:
                x = P[f].astype(float).to_numpy()
                ok = np.isfinite(x)
                if ok.sum() < 40 or np.std(x[ok]) == 0:
                    continue
                rows.append({'season': s, 'pos': p, 'signal': f, 'n': int(ok.sum()), 'rho': spearmanr(x[ok], y[ok])[0],
                             'rho_beyond_boxes': spearmanr(x[ok], res[ok])[0]})
    return pd.DataFrame(rows)


def q7d(D, B):
    """Demand magnitude: deciles of three transfer measures against next-1 and band-adjusted next-3."""
    out = []
    for s in SEASONS:
        E = evalrows(D, s)
        for col, nm in (('crowd_net_prev', 'net transfers / all managers'), ('net_owner_pct', 'net transfers / existing owners'),
                        ('tin_pct', 'transfers in / all managers')):
            q = pd.qcut(E[col].rank(method='first'), 10, labels=False)
            for d in range(10):
                m = (q == d).to_numpy()
                r = boot.mean_ci(E, 'adj_band3', m, B=B)
                r1 = boot.mean_ci(E, 'pts_next1', m, B=B)
                out.append({'season': s, 'measure': nm, 'decile': d + 1, 'lo_value': float(E.loc[m, col].min()),
                            'hi_value': float(E.loc[m, col].max()), 'n': r['n'], 'band3': r['mean'], 'band3_lo': r['lo'],
                            'band3_hi': r['hi'], 'next1': r1['mean'], 'positive_share': float((E.loc[m, 'crowd_net_prev'] > 0).mean())})
    return pd.DataFrame(out)


def top_managers(D, B):
    """2026-27 only.  (a) The research's 700-manager panel (top 200 overall + 500 ranked 100k-1M when it was picked,
    around GW11: chosen with hindsight): their buys for gameweek g (visible after the g deadline) against points in
    g+1.  (b) The proven panel of squads gameweek 12 (ranked through GW11, no hindsight): ownership and its change
    11->12 against GW12 points (one gameweek; not actionable, because squads are hidden until the deadline)."""
    with open(os.path.join(paths.CURRENT, 'panels.json')) as fh:
        pan = json.load(fh)
    E = D[(D.season == H2)].copy()
    flow = {int(g): v for g, v in pan['adopt_flow'].items()}
    own = {int(g): v for g, v in pan['adopt_own'].items()}
    E['panel_buy_pct'] = [100 * flow[g]['buys'].get(str(i), 0) / flow[g]['n_both'] if g in flow else np.nan for i, g in zip(E.element, E.g)]
    E['panel_own_pct'] = [100 * own[g]['own'].get(str(i), 0) / own[g]['n'] if g in own else np.nan for i, g in zip(E.element, E.g)]
    rows = []
    P = E[E.panel_buy_pct.notna() & E.pts_next1.notna()]
    P = P.assign(panel_buyer=P.panel_buy_pct >= 5)
    for kind, y in (('raw', 'pts_next1'), ('band', 'adj_band1')):
        r = boot.diff_means(P, y, P.panel_buyer.to_numpy(), (~P.panel_buyer).to_numpy(), B=B)
        rows.append({'test': '(a) 700-manager panel (picked with hindsight): 5%+ of it bought him for GW g -> GW g+1 points',
                     'gws': f'{int(P.g.min())}-{int(P.g.max())} (outcomes GW{int(P.g.min()) + 1}-{int(P.g.max()) + 1})',
                     'kind': kind, **r})
        for k_ in (5, 6):
            Pk = P[P.boxes == k_]
            r = boot.diff_means(Pk, y, Pk.panel_buyer.to_numpy(), (~Pk.panel_buyer).to_numpy(), B=B)
            rows.append({'test': f'(a) same, among players on {k_} boxes', 'gws': '', 'kind': kind, **r})
    pr = pan['proven'].get('12')
    if pr:
        L12 = E[E.g == 11].copy()            # labels for GW12 decisions; outcome = GW12 points (pts_next1 of g=11)
        L12['proven_now'] = [pr['own'].get(str(i), 0.0) for i in L12.element]
        L12['proven_chg'] = [pr['chg'].get(str(i), 0.0) for i in L12.element]
        L12 = L12[L12.pts_next1.notna()]
        for col, nm in (('proven_chg', 'change 11->12 of proven-manager ownership'), ('proven_now', 'proven-manager ownership GW12')):
            rho = spearmanr(L12[col], L12.pts_next1)[0]
            X = np.column_stack([np.ones(len(L12))] + [L12['bx_' + n].to_numpy(float) for n in NAMES])
            res = L12.pts_next1.to_numpy(float) - X @ np.linalg.lstsq(X, L12.pts_next1.to_numpy(float), rcond=None)[0]
            rows.append({'test': f'(b) proven panel (ranked through GW11, {pr["n"]} squads): {nm} vs GW12 points',
                         'gws': 'GW12 only (provisional bonus)', 'kind': 'Spearman', 'diff': rho, 'n_a': len(L12),
                         'rho_beyond_boxes': spearmanr(L12[col], res)[0]})
    return pd.DataFrame(rows)


def q7e(D, B):
    """Fixture difficulty over the next three versus the next one, home/away, price band, minutes trend: lifts on
    the relevant horizon (next-1 for next-game factors, next-3 for three-game factors)."""
    out = []
    D = D.assign(mins_trend=D.mins_3 - D.mins_prev3)
    for s in SEASONS:
        for k, y in ((1, 'adj_band1'), (3, 'adj_band3')):
            E = D[(D.season == s) & D['eval'] & D[f'pts_next{k}'].notna()]
            tests = {
                'next opponent Easy vs Hard (v1 ease)': ((E.ease == 'Easy'), (E.ease == 'Hard')),
                'next three opponents concede most (top third) vs least (bottom third)':
                    (E.opp_conc_next3 >= E.groupby('g').opp_conc_next3.transform(lambda v: v.quantile(2 / 3)),
                     E.opp_conc_next3 <= E.groupby('g').opp_conc_next3.transform(lambda v: v.quantile(1 / 3))),
                'next game at home vs away': (E.home_next == True, E.home_next == False),  # noqa: E712
                'minutes up 30+ a game vs not (on the three before)': (E.mins_trend >= 30, E.mins_trend < 30),
                'double gameweek next vs single': (E.n_fix_next >= 2, E.n_fix_next == 1),
            }
            for nm, (a, b) in tests.items():
                for pop, P in (('all players', E), ('Buy and Must have (v1)', E[E.v1.isin(BL)])):
                    am, bm = a.loc[P.index].fillna(False).to_numpy(bool), b.loc[P.index].fillna(False).to_numpy(bool)
                    r = boot.diff_means(P, y, am, bm, B=B)
                    out.append({'season': s, 'horizon': k, 'test': nm, 'population': pop, **r})
    return pd.DataFrame(out)

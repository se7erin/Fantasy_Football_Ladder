"""Questions 1-6: the labels (Must have, Trending, stuck at 5, Hold, entry/stay grid, Sell).

Every number is computed for the three seasons; anything chosen (a definition, a threshold) is chosen on the
development season 2024-25 only, by a criterion fixed in the code, and then read off on the two holdouts.
"""
import itertools

import numpy as np
import pandas as pd

from . import boot, common, paths, rules

DEV, H1, H2 = paths.DEV, paths.HOLD1, paths.HOLD2
SEASONS = paths.SEASONS
BL = list(common.BUYLIST)


def _row(q, analysis, season, group, horizon, kind, r, **kw):
    return dict(question=q, analysis=analysis, season=season, group=group, horizon=horizon, kind=kind,
                n=r.get('n'), players=r.get('players'), mean=r.get('mean'), lo=r.get('lo'), hi=r.get('hi'), **kw)


def _drow(q, analysis, season, a, b, horizon, kind, r, **kw):
    return dict(question=q, analysis=analysis, season=season, a=a, b=b, horizon=horizon, kind=kind,
                diff=r.get('diff'), lo=r.get('lo'), hi=r.get('hi'), n_a=r.get('n_a'), n_b=r.get('n_b'),
                mean_a=r.get('mean_a'), mean_b=r.get('mean_b'), **kw)


def future_in(D, lab, targets=BL, weeks=3):
    """1 if the player carries one of `targets` in any of his rows g+1..g+weeks, 0 if not; NaN when g+weeks is past
    the season's last finished gameweek."""
    t = D[['season', 'element', 'g', 'last_gw']].assign(on=lab.isin(targets).to_numpy())
    grp = t.groupby(['season', 'element'])
    hit = np.zeros(len(t), bool)
    for j in range(1, weeks + 1):
        f_on = grp.on.shift(-j)
        f_g = grp.g.shift(-j)
        hit |= (f_on.fillna(False).astype(bool) & (f_g - t.g <= weeks)).to_numpy()
    return pd.Series(np.where(t.g + weeks <= t.last_gw, hit.astype(float), np.nan), index=D.index)


def v1_tables(D, B):
    """The ladder as it is: every label, three horizons, raw and adjusted, three seasons; plus weekly counts."""
    rows = []
    for s in SEASONS:
        for k in common.HORIZONS:
            E = common.evalset(D, s, k)
            for kind in ('raw', 'band', 'self'):
                t = boot.group_means(E, common.target(kind, k), 'v1', B=B)
                for r in t.to_dict('records'):
                    rows.append(_row('v1', 'labels', s, r['group'], k, kind, r))
    counts = []
    for s in SEASONS:
        E = D[(D.season == s) & D['eval']]
        c = E.groupby(['g', 'v1']).size().unstack(fill_value=0)
        for lab in common.LABELS:
            v = c[lab] if lab in c else pd.Series(0, index=c.index)
            counts.append({'season': s, 'label': lab, 'mean_per_week': float(v.mean()), 'min': int(v.min()), 'max': int(v.max()),
                           'weeks': int(len(v))})
    return pd.DataFrame(rows), pd.DataFrame(counts)


# ------------------------------------------------------------------ Q1 Must have
MUST_DEFS = {
    'v1: (price >= 6.5 or owned >= 10%) and next opponent not Hard': lambda B: B.v1 == 'Must have',
    'price >= 6.5 or owned >= 10% (no fixture condition)': lambda B: (B.price >= 6.5) | (B.own_all >= 10),
    'next opponent not Hard (only)': lambda B: B.ease.isin(['Easy', 'Medium']),
    'price >= 6.5 (only)': lambda B: B.price >= 6.5,
    'owned >= 10% (only)': lambda B: B.own_all >= 10,
    'boxes over three weeks >= 17': lambda B: B.s3 >= 17,
    'boxes 6, 6, 6': lambda B: B.s3 == 18,
    '6 boxes this week': lambda B: B.boxes == 6,
    'points a game (last 3) >= 6': lambda B: B.pts_3 >= 6,
    'points a game (last 3) >= 7': lambda B: B.pts_3 >= 7,
    'season points per gameweek >= 5': lambda B: B.ppg_season >= 5,
    'xGI (last 3) >= 1.5, or 3+ bonus for GKP/DEF': lambda B: np.where(B.pos.isin(['GKP', 'DEF']), B.bonus_3 >= 3, B.xgi_3 >= 1.5),
    'Buy for 3+ weeks running': lambda B: B.buy_run >= 3,
    '6 boxes this week and next opponent not Hard': lambda B: (B.boxes == 6) & B.ease.isin(['Easy', 'Medium']),
    'season points per gameweek >= 5 and next opponent not Hard': lambda B: (B.ppg_season >= 5) & B.ease.isin(['Easy', 'Medium']),
}


def q1(D, B):
    rows, drows = [], []
    D = D.copy()
    D['buy_run'] = D.groupby(['season', 'element']).state_v1.transform(
        lambda s: s.eq('Buy').groupby((~s.eq('Buy')).cumsum()).cumsum())
    # (1) Must have vs Buy, raw and adjusted
    for s in SEASONS:
        for k in common.HORIZONS:
            E = common.evalset(D, s, k)
            for kind in ('raw', 'band', 'self', 'cell'):
                y = common.target(kind, k)
                r = boot.diff_means(E, y, (E.v1 == 'Must have').to_numpy(), (E.v1 == 'Buy').to_numpy(), B=B)
                drows.append(_drow('Q1', 'must_vs_buy', s, 'Must have', 'Buy', k, kind, r))
                if k == 1 and kind == 'raw':
                    r2 = boot.diff_means(E, y, (E.v1 == 'Must have').to_numpy(), (E.v1 == 'Buy').to_numpy(), B=B, gw='gw_id')
                    drows.append(_drow('Q1', 'must_vs_buy_twoway', s, 'Must have', 'Buy', k, kind, r2))
    # (2) decomposition: each condition's lift among Buys, and among non-Buys with 4+ boxes
    conds = {'price >= 6.5': lambda X: X.price >= 6.5, 'owned >= 10%': lambda X: X.own_all >= 10,
             'next opponent not Hard': lambda X: X.ease.isin(['Easy', 'Medium'])}
    for s in SEASONS:
        for k in (1, 3):
            E = common.evalset(D, s, k)
            for pop, P in (('Buys (state Buy)', E[E.state_v1 == 'Buy']), ('non-Buys with 4+ boxes', E[(E.state_v1 != 'Buy') & (E.boxes >= 4)])):
                for cn, cf in conds.items():
                    m = cf(P).to_numpy()
                    for kind in ('raw', 'band', 'self'):
                        r = boot.diff_means(P, common.target(kind, k), m, ~m, B=B)
                        drows.append(_drow('Q1', 'condition_lift', s, cn, 'not ' + cn, k, kind, r, population=pop))
    # joint regression among Buys: y ~ price + owned + not-Hard (bootstrap by player)
    for s in SEASONS:
        E = common.evalset(D, s, 3)
        P = E[E.state_v1 == 'Buy']
        X = np.column_stack([np.ones(len(P)), (P.price >= 6.5).astype(float), (P.own_all >= 10).astype(float),
                             P.ease.isin(['Easy', 'Medium']).astype(float)])
        for kind in ('raw', 'band'):
            yv = P[common.target(kind, 3)].to_numpy(float)
            coef = np.linalg.lstsq(X, yv, rcond=None)[0]
            ids = P.pid.to_numpy()
            uniq = np.unique(ids)
            pos = {u: np.flatnonzero(ids == u) for u in uniq}
            rng = np.random.default_rng(boot.SEED)
            reps = []
            for _ in range(min(B, 500)):
                pick = rng.choice(uniq, len(uniq))
                ix = np.concatenate([pos[u] for u in pick])
                reps.append(np.linalg.lstsq(X[ix], yv[ix], rcond=None)[0])
            reps = np.array(reps)
            for j, nm in enumerate(['intercept', 'price >= 6.5', 'owned >= 10%', 'next opponent not Hard']):
                drows.append(_drow('Q1', 'joint_regression_buys', s, nm, '', 3, kind,
                                   {'diff': coef[j], 'lo': np.percentile(reps[:, j], 2.5), 'hi': np.percentile(reps[:, j], 97.5),
                                    'n_a': len(P), 'n_b': None}))
    # (3) against same-price-band non-Buy players: y minus the mean of non-Buy rows in season x gw x position x band
    for s in SEASONS:
        for k in common.HORIZONS:
            E = common.evalset(D, s, k).copy()
            y = f'pts_next{k}'
            ref = E[~E.v1.isin(BL)].groupby(['g', 'pos', 'band6'])[y].mean().rename('ref')
            E = E.join(ref, on=['g', 'pos', 'band6'])
            E['vs_nonbuy'] = E[y] - E['ref']
            for lab in ('Must have', 'Buy'):
                r = boot.mean_ci(E, 'vs_nonbuy', (E.v1 == lab) & E.ref.notna(), B=B)
                rows.append(_row('Q1', 'vs_same_band_nonbuy', s, lab, k, 'vs non-Buy same band', r))
            r = boot.diff_means(E[E.ref.notna()], 'vs_nonbuy', (E[E.ref.notna()].v1 == 'Must have').to_numpy(),
                                (E[E.ref.notna()].v1 == 'Buy').to_numpy(), B=B)
            drows.append(_drow('Q1', 'vs_same_band_nonbuy_diff', s, 'Must have', 'Buy', k, 'vs non-Buy same band', r))
    # (4) alternative definitions (among Buys): definition vs rest of Buys
    alt = []
    for s in SEASONS:
        for k in (1, 3):
            E = common.evalset(D, s, k)
            P = E[E.state_v1 == 'Buy']
            for nm, f in MUST_DEFS.items():
                m = np.asarray(f(P), bool)
                for kind in ('raw', 'band', 'self'):
                    r = boot.diff_means(P, common.target(kind, k), m, ~m, B=B)
                    alt.append(_drow('Q1', 'alternative_must', s, nm, 'rest of Buys', k, kind, r, share=float(m.mean()) if len(m) else np.nan))
    alt = pd.DataFrame(alt)
    dev = alt[(alt.season == DEV) & (alt.horizon == 3) & (alt.kind == 'band') & alt.share.between(0.2, 0.6)]
    chosen = dev.sort_values('diff', ascending=False).iloc[0]['a']
    sel = {'criterion': 'largest 2024-25 difference in band-adjusted next-3 points versus the rest of the Buys, among '
                        'definitions covering 20-60% of Buys', 'chosen_on_dev': chosen, 'definitions_tested': len(MUST_DEFS)}
    return pd.DataFrame(rows), pd.DataFrame(drows), alt, sel


# ------------------------------------------------------------------ Q2 Trending
def trending_defs(E):
    nb = ~E.v1.isin(BL)
    k, k1, k2 = E.boxes, E.k1, E.k2
    return {
        'v1 Trending (Watch -> 6 boxes, price risen, not Buy)': E.v1 == 'Trending',
        'v1 Trending without the price condition': (E.state_v1 == 'Trending') & nb,
        'Watch (all)': E.v1 == 'Watch',
        'boxes rising three weeks running (e.g. 3,4,5), 4+ now': (k2 < k1) & (k1 < k) & (k >= 4) & nb,
        'boxes rising three weeks running, 5+ now': (k2 < k1) & (k1 < k) & (k >= 5) & nb,
        'boxes up 2+ over two weeks, never down, 5+ now': (k >= k1) & (k1 >= k2) & (k - k2 >= 2) & (k >= 5) & nb,
        'first week on 6 boxes (6 after 5 or fewer)': (k == 6) & (k1 <= 5) & nb,
        '5+ boxes two weeks running and price risen': (k >= 5) & (k1 >= 5) & (E.price_rise_3 > 0) & nb,
        'points a game up 2+ on the three before, 4+ boxes': (E.pts_3 - E.pts_prev3 >= 2) & (k >= 4) & nb,
        'minutes up 30+ a game on the three before, 4+ boxes': (E.mins_3 - E.mins_prev3 >= 30) & (k >= 4) & nb,
        '5+ boxes and net transfers in >= 5% of owners': (k >= 5) & (E.net_owner_pct >= 5) & nb,
        '6 boxes, not Buy': (k == 6) & nb,
        '5+ boxes, not Buy': (k >= 5) & nb,
    }


def q2(D, B):
    out = []
    for s in SEASONS:
        E = D[(D.season == s) & D['eval']]
        weeks = E.g.nunique()
        for nm, m in trending_defs(E).items():
            m = np.asarray(m, bool)
            base = {'question': 'Q2', 'season': s, 'definition': nm, 'per_week': m.sum() / weeks, 'player_weeks': int(m.sum()),
                    'players': int(E[m].pid.nunique())}
            for k in common.HORIZONS:
                for kind in ('raw', 'band'):
                    r = boot.mean_ci(E, common.target(kind, k), m & E[f'pts_next{k}'].notna(), B=B)
                    base.update({f'{kind}{k}': r['mean'], f'{kind}{k}_lo': r['lo'], f'{kind}{k}_hi': r['hi'], f'n{k}': r['n']})
            r = boot.mean_ci(E, 'buy_within3', m & E.buy_within3.notna(), B=B)
            base.update({'buy_within3': r['mean'], 'buy_within3_lo': r['lo'], 'buy_within3_hi': r['hi'], 'n_bw3': r['n']})
            # how long it lasts: mean run length of consecutive weeks on the definition
            t = E[['element', 'g']].assign(on=m)
            runs = []
            for _, gp in t[t.on].groupby('element'):
                gs = gp.g.to_numpy()
                br = np.flatnonzero(np.diff(gs) != 1)
                runs += list(np.diff(np.r_[0, br + 1, len(gs)]))
            base['mean_run_weeks'] = float(np.mean(runs)) if runs else np.nan
            out.append(base)
    T = pd.DataFrame(out)
    # paired comparisons against v1 Trending and against Watch (band-adjusted next 3)
    comp = []
    for s in SEASONS:
        E = D[(D.season == s) & D['eval'] & D.pts_next3.notna()]
        defs = trending_defs(E)
        for nm, m in defs.items():
            for ref in ('v1 Trending (Watch -> 6 boxes, price risen, not Buy)', 'Watch (all)'):
                if nm == ref:
                    continue
                r = boot.paired_diff(E, 'adj_band3', m, defs[ref], B=B)
                comp.append(_drow('Q2', 'vs_' + ('v1' if ref.startswith('v1') else 'watch'), s, nm, ref, 3, 'band', r))
    dev = T[T.season == DEV].set_index('definition')
    best = dev.drop(index=['Watch (all)']).sort_values('band3', ascending=False).index[0]
    sel = {'criterion': 'highest 2024-25 band-adjusted next-3 points among the Trending definitions',
           'chosen_on_dev': best, 'definitions_tested': len(dev) - 1}
    return T, pd.DataFrame(comp), sel


# ------------------------------------------------------------------ Q3 stuck at 5
def q3(D, B):
    out, comp = [], []
    for s in SEASONS:
        E = D[(D.season == s) & D['eval']]
        k, k1, k2 = E.boxes, E.k1, E.k2
        inb = E.v1.isin(BL)
        first = inb & ~E.v1_prev.isin(BL)
        groups = {
            '5, 5, 5 and not Buy': (k == 5) & (k1 == 5) & (k2 == 5) & ~inb,
            '5+ boxes two weeks running but under 16 over three, not Buy': (k >= 5) & (k1 >= 5) & (E.s3 <= 15) & ~inb,
            'Buy staying on under 16 over three (e.g. 5, 5, 5)': (E.s3 <= 15) & inb,
            'Buy entrants (first week on Buy)': first,
            'Buy entrants on 6, 6': first & (k == 6) & (k1 == 6),
            'all Buy and Must have': inb,
            'Watch (all)': E.v1 == 'Watch',
            'Watch with 5 boxes': (E.v1 == 'Watch') & (k == 5),
        }
        for nm, m in groups.items():
            for kk in common.HORIZONS:
                for kind in ('raw', 'band'):
                    r = boot.mean_ci(E, common.target(kind, kk), m & E[f'pts_next{kk}'].notna(), B=B)
                    out.append(_row('Q3', 'groups', s, nm, kk, kind, r))
        Ek = E[E.pts_next3.notna()]
        g3 = {nm: m.loc[Ek.index] for nm, m in groups.items()}
        for a, b in (('5+ boxes two weeks running but under 16 over three, not Buy', 'Buy entrants (first week on Buy)'),
                     ('5+ boxes two weeks running but under 16 over three, not Buy', 'Watch (all)'),
                     ('5+ boxes two weeks running but under 16 over three, not Buy', 'all Buy and Must have'),
                     ('Buy staying on under 16 over three (e.g. 5, 5, 5)', '5+ boxes two weeks running but under 16 over three, not Buy')):
            r = boot.paired_diff(Ek, 'adj_band3', g3[a], g3[b], B=B)
            comp.append(_drow('Q3', 'pairs', s, a, b, 3, 'band', r))
    return pd.DataFrame(out), pd.DataFrame(comp)


# ------------------------------------------------------------------ Q4 Hold
def q4(D, B):
    out, trans = [], []
    D = D.sort_values(['season', 'element', 'g'])
    nxt_k = D.groupby(['season', 'element']).boxes.shift(-1)
    nxt_g = D.groupby(['season', 'element']).g.shift(-1)
    nxt_lab = D.groupby(['season', 'element']).v1.shift(-1)
    nxt_y3 = D.groupby(['season', 'element']).pts_next3.shift(-1)
    nxt_b3 = D.groupby(['season', 'element']).adj_band3.shift(-1)
    D = D.assign(next_k=nxt_k, next_g=nxt_g, next_lab=nxt_lab, next_y3=nxt_y3, next_b3=nxt_b3)
    for s in SEASONS:
        E = D[(D.season == s) & D['eval']]
        H = E.v1 == 'Hold'
        groups = {'Hold, first week (fell to 4)': H & (E.boxes == 4), 'Hold, later week (5+ again)': H & (E.boxes >= 5),
                  'Buy (not Must have)': E.v1 == 'Buy', 'Must have': E.v1 == 'Must have', 'Watch': E.v1 == 'Watch'}
        for nm, m in groups.items():
            for kk in common.HORIZONS:
                for kind in ('raw', 'band'):
                    r = boot.mean_ci(E, common.target(kind, kk), m & E[f'pts_next{kk}'].notna(), B=B)
                    out.append(_row('Q4', 'hold_groups', s, nm, kk, kind, r))
        # what happens to a Hold the week after, by his boxes then
        Hn = E[H & (E.next_g == E.g + 1)]
        for lab_k, mk in (('6', Hn.next_k == 6), ('5', Hn.next_k == 5), ('4', Hn.next_k == 4), ('3 or fewer', Hn.next_k <= 3)):
            sub = Hn[mk]
            r = boot.mean_ci(Hn, 'next_y3', mk & Hn.next_y3.notna(), B=B)
            rb = boot.mean_ci(Hn, 'next_b3', mk & Hn.next_b3.notna(), B=B)
            trans.append({'question': 'Q4', 'season': s, 'boxes_next_week': lab_k, 'holds': int(len(Hn)), 'n': int(mk.sum()),
                          'share': float(mk.mean()) if len(Hn) else np.nan,
                          'label_next_week': ', '.join(f'{a} {b}' for a, b in sub.next_lab.value_counts().items()),
                          'next3_from_then': r['mean'], 'next3_lo': r['lo'], 'next3_hi': r['hi'],
                          'band3_from_then': rb['mean'], 'band3_lo': rb['lo'], 'band3_hi': rb['hi'], 'n3': r['n']})
    # re-entry rules: list quality and label means under each rule
    reent = []
    variants = {'v1 (needs the Buy test again, e.g. 6, 6)': {}, 'Hold back to Buy on one week of 5+': {'hold_reentry_k': 5},
                'Hold back to Buy on one week of 6': {'hold_reentry_k': 6}}
    for nm, p in variants.items():
        lab, st = rules.labels(D, p)
        for s in SEASONS:
            for kk in (1, 3):
                E = common.evalset(D, s, kk)
                on = lab.loc[E.index].isin(BL)
                lm = common.list_metrics(D, lab.isin(BL), s, k=kk)
                r = boot.mean_ci(E, common.target('band', kk), on, B=B)
                reent.append({'question': 'Q4', 'season': s, 'rule': nm, 'horizon': kk, 'list_size_per_week': lm['mean_size'],
                              'raw_mean': lm['mean'], 'band_mean': r['mean'], 'band_lo': r['lo'], 'band_hi': r['hi'], 'n': r['n']})
    return pd.DataFrame(out), pd.DataFrame(trans), pd.DataFrame(reent)


# ------------------------------------------------------------------ Q5 entry / stay grid
def grid_rules():
    g = []
    for ek, ek1, es3, st, hre, sym in itertools.product([5, 6], [4, 5, 6], [14, 15, 16, 17, 18], [4, 5, 6], [None, 5], [False, True]):
        if sym and (st != 5 or hre is not None):
            continue
        if es3 > ek + ek1 + 6 or es3 < ek + ek1:
            continue
        g.append(dict(entry_k=ek, entry_k1=ek1, entry_s3=es3, stay_k=st, hold_k=st - 1, hold_stay_k=st, hold_reentry_k=hre,
                      symmetric=sym))
    return g


def rule_name(p):
    s = f"enter {p['entry_k']}+ now, {p['entry_k1']}+ last week, {p['entry_s3']}+ over three; "
    s += 'stay only while the entry test holds' if p['symmetric'] else f"stay on {p['stay_k']}+"
    if p.get('hold_reentry_k'):
        s += f"; Hold back to Buy on {p['hold_reentry_k']}+"
    return s


def q5(D, B):
    grid = grid_rules()
    rows = []
    store = {}
    for j, p in enumerate(grid):
        st = rules.states(D, p)
        on = st == 'Buy'
        store[j] = on
        ch = rules.churn(D, st.where(st == 'Buy', 'x'), buy=('Buy',))
        for s in SEASONS:
            E = D[(D.season == s) & D['eval']]
            m = on.loc[E.index]
            size = E[m].groupby('g').size().reindex(sorted(E.g.unique()), fill_value=0)
            c = ch[(ch.season == s) & (ch.g >= common.EVAL_FROM)].groupby('g')[['enter', 'leave']].sum()
            sel3 = E[m & E.pts_next3.notna()]
            rows.append({'rule_id': j, 'rule': rule_name(p), **{k: p[k] for k in ('entry_k', 'entry_k1', 'entry_s3', 'stay_k', 'hold_reentry_k', 'symmetric')},
                         'season': s, 'size_per_week': float(size.mean()), 'empty_weeks': int((size == 0).sum()),
                         'next1': float(E[m].pts_next1.mean()), 'next3': float(sel3.pts_next3.mean()),
                         'band3': float(sel3.adj_band3.mean()), 'n3': int(len(sel3)),
                         'churn_per_week': float((c.enter + c.leave).mean()),
                         'churn_rate': float((c.enter + c.leave).mean() / max(size.mean(), 1e-9))})
    G = pd.DataFrame(rows)
    v1_id = next(j for j, p in enumerate(grid) if p['entry_k'] == 5 and p['entry_k1'] == 5 and p['entry_s3'] == 16
                 and p['stay_k'] == 5 and p['hold_reentry_k'] is None and not p['symmetric'])
    sym_id = next(j for j, p in enumerate(grid) if p['entry_k'] == 5 and p['entry_k1'] == 5 and p['entry_s3'] == 16 and p['symmetric'])
    dev = G[G.season == DEV].set_index('rule_id')
    v1_size = dev.loc[v1_id, 'size_per_week']
    cand = dev[(dev.size_per_week >= 0.8 * v1_size)]
    chosen = int(cand.sort_values('band3', ascending=False).index[0])
    # Pareto: rules that beat v1 on both list size and band3 in 2024-25
    dominating = dev[(dev.size_per_week >= v1_size) & (dev.band3 > dev.loc[v1_id, 'band3'])].index.tolist()
    comps = []
    for s in SEASONS:
        E = D[(D.season == s) & D['eval'] & D.pts_next3.notna()]
        for nm, j in (('chosen on 2024-25', chosen), ('symmetric (no hysteresis)', sym_id)):
            for kind in ('raw', 'band'):
                r = boot.paired_diff(E, common.target(kind, 3), store[j].loc[E.index], store[v1_id].loc[E.index], B=B)
                comps.append(_drow('Q5', 'vs_v1', s, f'{nm}: {rule_name(grid[j])}', 'v1', 3, kind, r))
        E1 = D[(D.season == s) & D['eval'] & D.pts_next1.notna()]
        r = boot.paired_diff(E1, 'pts_next1', store[chosen].loc[E1.index], store[v1_id].loc[E1.index], B=B, gw='gw_id')
        comps.append(_drow('Q5', 'vs_v1_twoway', s, f'chosen on 2024-25: {rule_name(grid[chosen])}', 'v1', 1, 'raw', r))
    # rank stability of the grid between seasons
    piv = G.pivot(index='rule_id', columns='season', values='band3')
    stab = {f'{a} vs {b}': float(piv[a].rank().corr(piv[b].rank())) for a, b in ((DEV, H1), (DEV, H2), (H1, H2))}
    sel = {'criterion': '2024-25: highest band-adjusted next-3 among rules whose list is at least 80% of v1\'s size',
           'chosen_rule_id': chosen, 'chosen_rule': rule_name(grid[chosen]), 'chosen_params': grid[chosen],
           'v1_rule_id': v1_id, 'symmetric_rule_id': sym_id, 'rules_tested': len(grid),
           'dominating_v1_on_dev': [rule_name(grid[j]) for j in dominating], 'rank_stability_spearman': stab}
    return G, pd.DataFrame(comps), sel, grid


# ------------------------------------------------------------------ Q6 Sell
def since_sell(D, lab):
    t = D[['season', 'element', 'g']].copy()
    t['sell_g'] = t.g.where(lab == 'Sell')
    t['sell_g'] = t.groupby(['season', 'element']).sell_g.ffill()
    t['bh_g'] = t.g.where(lab.isin(['Buy', 'Must have', 'Hold']))
    t['bh_g'] = t.groupby(['season', 'element']).bh_g.ffill()
    s = t.g - t.sell_g
    s[(t.bh_g > t.sell_g)] = np.nan
    return s


def q6(D, B):
    D = D.copy()
    D['since_sell'] = since_sell(D, D.v1)
    out = []
    for s in SEASONS:
        E = D[(D.season == s) & D['eval']].copy()
        ref_rows = E.since_sell.isna() | (E.since_sell > 5)
        for kk in (1, 3, 5):
            y = f'pts_next{kk}'
            cm = E[ref_rows].groupby(['g', 'pos', 'band6', 'boxes'])[y].mean().rename('ref')
            Ej = E.join(cm, on=['g', 'pos', 'band6', 'boxes'])
            Ej['d'] = Ej[y] - Ej['ref']
            for j in range(0, 6):
                m = (Ej.since_sell == j) & Ej.d.notna()
                r = boot.mean_ci(Ej, 'd', m, B=B)
                out.append(_row('Q6', 'ex_sell_vs_box_matched', s, f'{j} weeks after the Sell', kk, 'vs same boxes/position/band/week', r,
                                weeks_since=j, mean_boxes=float(Ej[m].boxes.mean()) if m.any() else np.nan))
                r2 = boot.mean_ci(Ej, f'adj_self{kk}', (Ej.since_sell == j) & Ej[f'adj_self{kk}'].notna(), B=B)
                out.append(_row('Q6', 'ex_sell_vs_own_average', s, f'{j} weeks after the Sell', kk, 'vs own season average', r2, weeks_since=j))
                r3 = boot.mean_ci(Ej, y, (Ej.since_sell == j) & Ej[y].notna(), B=B)
                out.append(_row('Q6', 'ex_sell_raw', s, f'{j} weeks after the Sell', kk, 'raw', r3, weeks_since=j))
        for kk in (1, 3):
            y = f'pts_next{kk}'
            for nm, m in (('N (all)', E.v1 == 'N'), ('Watch (all)', E.v1 == 'Watch'),
                          ('ex-Sell now on Watch (1-5 weeks after)', (E.v1 == 'Watch') & E.since_sell.between(1, 5)),
                          ('Watch, not an ex-Sell', (E.v1 == 'Watch') & ~E.since_sell.between(1, 5))):
                r = boot.mean_ci(E, y, m & E[y].notna(), B=B)
                out.append(_row('Q6', 'reference_groups', s, nm, kk, 'raw', r))
                rb = boot.mean_ci(E, f'adj_band{kk}', m & E[y].notna(), B=B)
                out.append(_row('Q6', 'reference_groups', s, nm, kk, 'band', rb))
    # persistence variants: what a longer Sell would do to the Watch list
    pers = []
    for w in (1, 2, 3):
        lab, st = rules.labels(D, {'sell_weeks': w})
        for s in SEASONS:
            E = D[(D.season == s) & D['eval'] & D.pts_next3.notna()]
            le = lab.loc[E.index]
            for L_ in ('Watch', 'Trending', 'Sell'):
                r = boot.mean_ci(E, 'adj_band3', le == L_, B=B)
                pers.append({'question': 'Q6', 'season': s, 'sell_weeks': w, 'label': L_, 'n': r['n'], 'band3': r['mean'],
                             'lo': r['lo'], 'hi': r['hi'], 'per_week': float((le == L_).sum() / E.g.nunique())})
    return pd.DataFrame(out), pd.DataFrame(pers)

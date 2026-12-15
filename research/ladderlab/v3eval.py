"""The v3 evaluation: criteria 1-11 of outputs/preregistration_v3.json for rules v1, v2 (v2.1, frozen as is) and v3
side by side.  The same code runs (a) on the development seasons as an in-sample dry run and (b) once on the fresh
holdout seasons 2022-23 and 2023-24, and only if the frozen files hash to FROZEN (sha256 of proposal_v3.json,
ladderlab/v3rules.py and preregistration_v3.json, recorded before the evaluation and reported to the coordinator).

Intervals: two-way (player-season x season-gameweek) pigeonhole bootstrap, percentile 95%, fixed seed.  Every
comparison between rule sets or label groups is computed on the same bootstrap weights (paired).  Decision rules:
'better' = the 95% interval of the difference excludes 0 in the stated direction; 'no worse' = the interval lies
above -delta (below +delta for quantities where lower is better), delta fixed in the pre-registration.
"""
import hashlib
import json
import os

import numpy as np
import pandas as pd
from scipy.stats import rankdata, spearmanr

from . import boot, build, common, criteria, paths, q_labels, v2, v3

B = int(os.environ.get('LADDER_BOOT', boot.B_DEFAULT))
B_RANK = max(200, B // 2)
SEED = 20261130
RULES = ('v1', 'v2', 'v3')
ADJ = 'adj_start3'
DELTA = {'points': 1.0, 'rate': 0.10, 'spearman': 0.02, 'lag_weeks': 1.0, 'share': 0.10}
ORDER_PAIRS = [('Must have', 'Buy'), ('Buy', 'Hold'), ('Hold', 'Sell'), ('Trending', 'Watch'), ('Watch', 'N'), ('N', '–')]
GOOD = ('Buy', 'Must have')
DASH = '–'
FROZEN_FILES = ('outputs/proposal_v3.json', 'ladderlab/v3rules.py', 'outputs/preregistration_v3.json')
# recorded at the freeze (2026-11-30T00:38:46Z, outputs/v3_freeze.json) and reported to the coordinator; the fresh
# evaluation refuses to run unless every file still hashes to these values
FROZEN = {'outputs/proposal_v3.json': 'a7893cd2bcd84c6f02df3e3de549328cd48616c5f41e3bd8ea2ffba30b5055a7',
          'ladderlab/v3rules.py': '06141be15fc245b7d65021e8983abc8c9c21a8bc8c14f352a0f59ef83316d722',
          'outputs/preregistration_v3.json': '7b6eab38755959f0e44d8f56029ea3a1f73459f7b739deea72377e40b1422afc'}


# ------------------------------------------------------------------ freeze guard
def sha256(rel):
    with open(os.path.join(paths.RESEARCH, rel), 'rb') as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def current_hashes():
    return {f: sha256(f) for f in FROZEN_FILES}


def confirm_frozen():
    if not FROZEN:
        raise SystemExit('v3 is not frozen (v3eval.FROZEN is empty): no evaluation on the fresh holdout seasons')
    now = current_hashes()
    bad = [f for f in FROZEN_FILES if now.get(f) != FROZEN.get(f)]
    if bad:
        raise SystemExit(f'frozen files changed since the freeze ({", ".join(bad)}): the fresh evaluation refuses to run')
    return True


# ------------------------------------------------------------------ bootstrap helpers
def _weights(df, Bn, seed):
    pc, pu = pd.factorize(df.pid, sort=True)
    gc, gu = pd.factorize(df.gw_id, sort=True)
    rng = np.random.default_rng(seed)
    U = rng.multinomial(len(pu), np.full(len(pu), 1 / len(pu)), size=Bn)
    V = rng.multinomial(len(gu), np.full(len(gu), 1 / len(gu)), size=Bn)
    return pc, gc, U, V


def group_reps(parts, y='_y', Bn=None, seed=SEED):
    """parts: {name: DataFrame with columns y, pid, gw_id}.  Returns (point means, replicate means) per name, all
    names on the same two-way weights (a player keeps one weight across every part, as does a gameweek)."""
    Bn = Bn or B
    st = pd.concat([d[[y, 'pid', 'gw_id']].assign(_grp=k) for k, d in parts.items() if len(d)], ignore_index=True)
    st = st.dropna(subset=[y])
    names = sorted(st._grp.unique())
    R = boot._rep_matrix(st, y, '_grp', 'pid', 'gw_id', Bn, seed)
    pts = {k: float(parts[k][y].mean()) if len(parts[k]) else np.nan for k in parts}
    reps = {k: (R[:, names.index(k)] if k in names else np.full(Bn, np.nan)) for k in parts}
    return pts, reps


def ci(x):
    x = np.asarray(x, float)
    x = x[np.isfinite(x)]
    return (float(np.percentile(x, 2.5)), float(np.percentile(x, 97.5))) if len(x) > 10 else (np.nan, np.nan)


def contrast(pts, reps, fn):
    est = fn(pts)
    lo, hi = ci(fn(reps))
    return {'est': float(est), 'lo': lo, 'hi': hi}


def better(c):
    return bool(np.isfinite(c['lo']) and c['lo'] > 0)


def no_worse(c, delta):
    return bool(np.isfinite(c['lo']) and c['lo'] > -delta)


def no_higher(c, delta):
    return bool(np.isfinite(c['hi']) and c['hi'] < delta)


def spearman_reps(df, scores, y, Bn=None, seed=SEED):
    """Spearman of each score with y, point and two-way bootstrap replicates (rows repeated by player weight x
    gameweek weight)."""
    Bn = Bn or B_RANK
    df = df.dropna(subset=[y])
    pc, gc, U, V = _weights(df, Bn, seed)
    yv = df[y].to_numpy(float)
    S = {k: np.asarray(v.loc[df.index], float) for k, v in scores.items()}
    pts = {k: float(spearmanr(s, yv)[0]) for k, s in S.items()}
    reps = {k: np.empty(Bn) for k in S}
    for b in range(Bn):
        w = U[b][pc] * V[b][gc]
        idx = np.repeat(np.arange(len(df)), w)
        ry = rankdata(yv[idx])
        ry = (ry - ry.mean()) / ry.std()
        for k, s in S.items():
            rs = rankdata(s[idx])
            sd = rs.std()
            reps[k][b] = float(np.mean(ry * (rs - rs.mean()) / sd)) if sd > 0 else np.nan
    return pts, reps


# ------------------------------------------------------------------ rule sets
def rule_sets(D):
    """Labels, levels and list-ranking keys of v1, v2.1 and v3 for decision rows D."""
    lab1 = v2.v1_labels(D)
    lab2, _, _, C2 = v2.labels(D)
    R3 = v3.apply(D)
    return {'v1': {'lab': lab1, 'level': D.boxes.astype(float), 'key': D.s3.astype(float)},
            'v2': {'lab': lab2, 'level': C2.score.astype(float), 'key': C2.score.astype(float)},
            'v3': {'lab': R3.lab, 'level': R3.level, 'key': -R3['rank'], 'R': R3}}


def label_maps(Ddev, sets_dev):
    E = Ddev[Ddev['eval'] & Ddev[ADJ].notna()]
    return {r: E.groupby(sets_dev[r]['lab'].loc[E.index])[ADJ].mean().to_dict() for r in RULES}


def level_cuts(Ddev, level_dev):
    E = Ddev[Ddev['eval']]
    return [float(np.quantile(level_dev.loc[E.index], q)) for q in (0.2, 0.4, 0.6, 0.8)]


# ------------------------------------------------------------------ per-criterion metrics
def ev_rows(D, seasons):
    return D[D.season.isin(seasons) & D['eval'] & D.pts_next3.notna()]


def c1_order(E, lab):
    parts = {L: E[lab.loc[E.index] == L].assign(_y=lambda d: d[ADJ]) for L in set(sum(ORDER_PAIRS, ()))}
    pts, reps = group_reps(parts)
    out = {}
    for a, b in ORDER_PAIRS:
        out[f'{a} - {b}'] = dict(contrast(pts, reps, lambda m, a=a, b=b: m[a] - m[b]), n_a=len(parts[a]), n_b=len(parts[b]))
    return {'pairs': out, 'pass': all(better(c) for c in out.values())}


def per_week(E, lab, targets):
    return v3.per_week(E, lab, targets)


def c2_must(E, sets, rule, weeks_ok=(3.0, 7.0)):
    m = {}
    l3, l1 = sets[rule]['lab'].loc[E.index], sets['v1']['lab'].loc[E.index]
    parts = {'r': E[l3 == 'Must have'].assign(_y=lambda d: d[ADJ]), 'v1': E[l1 == 'Must have'].assign(_y=lambda d: d[ADJ])}
    pts, reps = group_reps(parts)
    m['adj_next3_vs_v1'] = contrast(pts, reps, lambda x: x['r'] - x['v1'])
    parts = {'r': E[l3 == 'Must have'].assign(_y=lambda d: d.adj_start_high3), 'v1': E[l1 == 'Must have'].assign(_y=lambda d: d.adj_start_high3)}
    pts, reps = group_reps(parts)
    m['excess_high3_vs_v1'] = contrast(pts, reps, lambda x: x['r'] - x['v1'])
    mh = E[l3 == 'Must have']
    wk = E[['season', 'g']].drop_duplicates()
    m['per_week'] = per_week(E, sets[rule]['lab'], ['Must have'])
    cover = {}
    for p in ('DEF', 'MID', 'FWD'):
        has = mh[mh.pos == p][['season', 'g']].drop_duplicates()
        cover[p] = float(len(has) / len(wk))
    m['cover'] = cover
    m['share_under_6_5'] = float((mh.price < 6.5).mean()) if len(mh) else np.nan
    m['pass'] = bool(no_worse(m['adj_next3_vs_v1'], DELTA['points']) and no_worse(m['excess_high3_vs_v1'], DELTA['rate']) and
                     weeks_ok[0] <= m['per_week'] <= weeks_ok[1] and all(v >= 0.5 for v in cover.values()) and
                     m['share_under_6_5'] >= 0.2)
    return m


def same_size(E, sets, rule):
    """Each week both Buy+Must-have lists cut to the smaller size, each ranked by its own key (ties: points a game)."""
    def cut(lab, key, sizes):
        t = E.assign(_on=lab.loc[E.index].isin(GOOD).to_numpy(), _k=key.loc[E.index].to_numpy())
        t = t[t._on].sort_values(['season', 'g', '_k', 'pts_3', 'element'], ascending=[True, True, False, False, True])
        t['_r'] = t.groupby(['season', 'g']).cumcount()
        t = t[t._r < [sizes.get((s, g), 0) for s, g in zip(t.season, t.g)]]
        return E.index.isin(t.index)
    la, lb = sets['v1']['lab'], sets[rule]['lab']
    na = E[la.loc[E.index].isin(GOOD)].groupby(['season', 'g']).size()
    nb = E[lb.loc[E.index].isin(GOOD)].groupby(['season', 'g']).size()
    sizes = pd.concat([na, nb], axis=1).fillna(0).min(axis=1).to_dict()
    ma, mb = cut(la, sets['v1']['key'], sizes), cut(lb, sets[rule]['key'], sizes)
    out = {'cut_size_per_week': float(np.mean(list(sizes.values()))) if sizes else np.nan}
    for y in (ADJ, 'adj_start_high3', 'adj_band3', 'pts_next3'):
        parts = {'r': E[mb].assign(_y=lambda d, y=y: d[y]), 'v1': E[ma].assign(_y=lambda d, y=y: d[y])}
        pts, reps = group_reps(parts)
        out[y] = contrast(pts, reps, lambda x: x['r'] - x['v1'])
    out['pass'] = bool(better(out[ADJ]) and better(out['adj_start_high3']))
    return out


def trending_parts(D, E, lab):
    fut = q_labels.future_in(D, lab, targets=GOOD, weeks=3)
    tr = E[(lab.loc[E.index] == 'Trending') & fut.loc[E.index].notna()].assign(_y=fut)
    ent = criteria.entries(D, lab)
    hit, _ = criteria.trending_lookback(D, lab)
    en = E[ent.loc[E.index]].assign(_y=hit.astype(float))
    return tr, en


def c4_trending(D, E, sets, rule):
    tr_r, en_r = trending_parts(D, E, sets[rule]['lab'])
    tr_1, en_1 = trending_parts(D, E, sets['v1']['lab'])
    pts, reps = group_reps({'r': tr_r, 'v1': tr_1})
    conv = contrast(pts, reps, lambda x: x['r'] - x['v1'])
    conv.update(r=pts['r'], v1=pts['v1'], n_r=len(tr_r), n_v1=len(tr_1))
    pts, reps = group_reps({'r': en_r, 'v1': en_1})
    rec = contrast(pts, reps, lambda x: x['r'] - x['v1'])
    rec.update(r=pts['r'], v1=pts['v1'], n_r=len(en_r), n_v1=len(en_1))
    return {'conversion': conv, 'recall': rec, 'per_week': per_week(E, sets[rule]['lab'], ['Trending']),
            'pass': bool(no_worse(conv, DELTA['rate']) and no_worse(rec, DELTA['rate']))}


def c5_watch(D, E, sets, rule):
    def parts(lab, tag):
        up = q_labels.future_in(D, lab, targets=('Trending', 'Buy', 'Must have'), weeks=3)
        le = lab.loc[E.index]
        ok = up.loc[E.index].notna()
        return {f'{tag}W': E[(le == 'Watch') & ok].assign(_y=up), f'{tag}N': E[(le == 'N') & ok].assign(_y=up)}
    P = dict(parts(sets[rule]['lab'], 'r'), **parts(sets['v1']['lab'], 'v1'))
    pts, reps = group_reps(P)
    own = contrast(pts, reps, lambda x: x['rW'] - x['rN'])
    vs = contrast(pts, reps, lambda x: (x['rW'] - x['rN']) - (x['v1W'] - x['v1N']))
    ratio = pts['rW'] / pts['rN'] if pts['rN'] > 0 else np.inf
    return {'watch_rate': pts['rW'], 'n_rate': pts['rN'], 'ratio': float(ratio), 'watch_minus_n': own, 'vs_v1': vs,
            'v1_watch_rate': pts['v1W'], 'v1_n_rate': pts['v1N'],
            'pass_own': bool(better(own) and ratio >= 2), 'pass_vs_v1': bool(no_worse(vs, DELTA['rate']))}


def sell_events(D, lab, seasons):
    """First row of each Sell spell with the player's last Buy/Must-have row before it (same season): lag in
    gameweeks, and the share of the post-run points shortfall already realised when Sell fires.  Shortfall in week t
    (t = g_end+1 .. g_end+6) = max(0, pre - points in t), pre = mean points in g_end-2 .. g_end; realised = weeks
    t <= g_sell (known at the decision)."""
    X = D[D.season.isin(seasons)].sort_values(['season', 'element', 'g'])
    L = lab.loc[X.index].to_numpy()
    pts = X.set_index(['season', 'element', 'g']).pts_last.to_dict()
    out = []
    se, el, g, last = X.season.to_numpy(), X.element.to_numpy(), X.g.to_numpy(), X.last_gw.to_numpy()
    idx = X.index.to_numpy()
    start = 0
    n = len(X)
    while start < n:
        end = start
        while end + 1 < n and se[end + 1] == se[start] and el[end + 1] == el[start]:
            end += 1
        g_good = None
        for j in range(start, end + 1):
            if L[j] in GOOD:
                g_good = g[j]
            elif L[j] == 'Sell' and (j == start or L[j - 1] != 'Sell') and g_good is not None:
                ge, gs = g_good, g[j]
                pre = np.mean([pts.get((se[j], el[j], t), 0.0) for t in (ge - 2, ge - 1, ge)])
                if ge + 6 <= last[j]:
                    sf = {t: max(0.0, pre - pts.get((se[j], el[j], t), 0.0)) for t in range(ge + 1, ge + 7)}
                    tot = sum(sf.values())
                    share = sum(v for t, v in sf.items() if t <= gs) / tot if tot > 0 else np.nan
                else:
                    share = np.nan
                out.append({'idx': idx[j], 'season': se[j], 'element': el[j], 'g': gs, 'lag': float(gs - ge), 'share': share,
                            'pid': f'{se[j]}-{el[j]}', 'gw_id': f'{se[j]}-{gs}'})
        start = end + 1
    return pd.DataFrame(out)


def c6_sell(D, E, sets, rule, seasons):
    def rows(lab):
        W = v3.recent(D, lab, ('Buy', 'Must have', 'Hold'), 3).loc[E.index]
        gap = v3.realized_gap(D, lab).loc[E.index]
        le = lab.loc[E.index]
        G = E.assign(_y=gap)
        return {'Sell': G[W & (le == 'Sell')], 'Hold': G[W & (le == 'Hold')], 'Kept': G[W & le.isin(['Buy', 'Must have', 'Hold'])]}
    m = {}
    Pr = rows(sets[rule]['lab'])
    pts, reps = group_reps({k: d.dropna(subset=['_y']) for k, d in Pr.items()})
    m['sell_minus_kept'] = dict(contrast(pts, reps, lambda x: x['Sell'] - x['Kept']), n_sell=len(Pr['Sell']), n_kept=len(Pr['Kept']))
    m['sell_minus_hold'] = dict(contrast(pts, reps, lambda x: x['Sell'] - x['Hold']), n_hold=len(Pr['Hold']))
    m['gap_means'] = {k: pts[k] for k in pts}
    ev_r, ev_1 = sell_events(D, sets[rule]['lab'], seasons), sell_events(D, sets['v1']['lab'], seasons)
    ev_r = ev_r[ev_r.idx.isin(E.index)] if len(ev_r) else ev_r
    ev_1 = ev_1[ev_1.idx.isin(E.index)] if len(ev_1) else ev_1
    for k, lo in (('lag', 'lag_weeks'), ('share', 'share')):
        a = ev_r.assign(_y=ev_r[k]) if len(ev_r) else pd.DataFrame(columns=['_y', 'pid', 'gw_id'])
        b = ev_1.assign(_y=ev_1[k]) if len(ev_1) else pd.DataFrame(columns=['_y', 'pid', 'gw_id'])
        pts, reps = group_reps({'r': a.dropna(subset=['_y']), 'v1': b.dropna(subset=['_y'])})
        c = contrast(pts, reps, lambda x: x['r'] - x['v1'])
        c.update(r=pts['r'], v1=pts['v1'], n_r=int(a._y.notna().sum()), n_v1=int(b._y.notna().sum()),
                 median_r=float(a._y.median()) if len(a) else np.nan, median_v1=float(b._y.median()) if len(b) else np.nan)
        m[f'timeliness_{k}'] = c
    lr, l1 = sets[rule]['lab'].loc[E.index], sets['v1']['lab'].loc[E.index]
    pts, reps = group_reps({'r': E[lr == 'Sell'].assign(_y=lambda d: d.high3), 'v1': E[l1 == 'Sell'].assign(_y=lambda d: d.high3)})
    m['sold_then_scored'] = dict(contrast(pts, reps, lambda x: x['r'] - x['v1']), r=pts['r'], v1=pts['v1'])
    m['pass'] = bool(better(m['sell_minus_kept']) and better(m['sell_minus_hold']) and
                     no_higher(m['timeliness_lag'], DELTA['lag_weeks']) and no_higher(m['timeliness_share'], DELTA['share']) and
                     no_higher(m['sold_then_scored'], DELTA['rate']))
    m['pass_ab'] = bool(better(m['sell_minus_kept']) and better(m['sell_minus_hold']))
    return m


def sell_sensitivity(D, E, lab, R3=None):
    """Reported only: Sell's realized gap (next 3, +0.5m) under a selling-price loss (half of the rise since the
    first in-form week is lost, rounded down to 0.1m) and with replacements from clubs that already have 3 players
    on the rule's Buy/Must-have list that week left out; also Sells in their first vs second week."""
    le = lab.loc[E.index]
    sell = E[le == 'Sell']
    out = {}
    base = v3.realized_gap(D, lab).loc[sell.index]
    out['base'] = float(base.mean()) if len(base) else np.nan
    X = D.sort_values(['season', 'element', 'g'])
    on = lab.loc[X.index].isin(GOOD)
    first_price = X.price.where(on & ~on.groupby([X.season, X.element]).shift(1).fillna(False).astype(bool))
    bought = first_price.groupby([X.season, X.element]).ffill()
    sp = np.where(bought.notna() & (X.price > bought), bought + np.floor((X.price - bought) * 10 / 2) / 10, X.price)
    budget = pd.Series(sp, index=X.index).reindex(D.index)
    g2 = v3.realized_gap(D, lab, budget=budget.to_numpy()).loc[sell.index]
    out['selling_price_loss'] = float(g2.mean()) if len(g2) else np.nan
    club = D.groupby(['season', 'g', 'team_g']).apply(lambda d: int(lab.loc[d.index].isin(GOOD).sum())) if 'team_g' in D else None
    if club is not None:
        full = pd.Series([club.get((s, g, t), 0) >= 3 for s, g, t in zip(D.season, D.g, D.team_g)], index=D.index)
        g3 = v3.realized_gap(D, lab, exclude=full.to_numpy()).loc[sell.index]
        out['club_limit'] = float(g3.mean()) if len(g3) else np.nan
    prev = lab.groupby([D.season, D.element]).shift(1)
    second = (prev.loc[sell.index] == 'Sell')
    out['first_week_sells'] = float(base[~second].mean()) if (~second).any() else np.nan
    out['second_week_sells'] = float(base[second].mean()) if second.any() else np.nan
    out['n_first'], out['n_second'] = int((~second).sum()), int(second.sum())
    out['hit_share_gap_over_4'] = float((base > 4).mean()) if len(base) else np.nan
    return out


def c7_comparators(E, sets):
    sc = {'v3 level': sets['v3']['level'], 'minutes a gameweek, last 3': E.mins_3.astype(float),
          'points a gameweek, season': E.ppg_season.astype(float), 'price': E.price.astype(float), 'v1 box count': E.boxes.astype(float)}
    out = {}
    for tag, rows in (('actionable', E[E.starts_3 >= 2]), ('all', E)):
        pts, reps = spearman_reps(rows, {k: v.loc[rows.index] if hasattr(v, 'loc') else v for k, v in sc.items()}, ADJ)
        out[tag] = {k: {'rho': pts[k]} for k in sc}
        for k in sc:
            if k != 'v3 level':
                out[tag][k]['level_minus'] = contrast(pts, reps, lambda x, k=k: x['v3 level'] - x[k])
    out['pass'] = all(better(out[t][k]['level_minus']) for t in ('actionable', 'all') for k in sc if k != 'v3 level')
    return out


def churn_rows(D, seasons, lab_a, lab_b):
    """Consecutive decision pairs (same player, gameweeks g-1 and g, g an evaluation week) with whether each rule
    set's label changed."""
    X = D[D.season.isin(seasons)].sort_values(['season', 'element', 'g'])
    keys = [X.season, X.element]
    ok = (X.groupby(keys).g.shift(1) == X.g - 1) & X['eval']
    la, lb = lab_a.loc[X.index], lab_b.loc[X.index]
    ca = la != la.groupby(keys).shift(1)
    cb = lb != lb.groupby(keys).shift(1)
    return X[ok].assign(ca=ca[ok].astype(float), cb=cb[ok].astype(float))


def c8_churn(D, seasons, sets, rule):
    C = churn_rows(D, seasons, sets[rule]['lab'], sets['v1']['lab'])
    C = C.assign(_y=C.ca - 1.25 * C.cb)
    pts, reps = group_reps({'x': C})
    c = contrast(pts, reps, lambda x: x['x'])
    return {'churn': float(C.ca.mean()), 'churn_v1': float(C.cb.mean()), 'diff_vs_1_25_v1': c, 'pass': bool(np.isfinite(c['hi']) and c['hi'] < 0)}


def c9_level(E, level, cuts):
    lv = level.loc[E.index]
    band = np.searchsorted(np.asarray(cuts), lv.to_numpy(), side='right')
    parts = {f'b{k}': E[band == k].assign(_y=lambda d: d.pts_next3) for k in range(len(cuts) + 1)}
    pts, reps = group_reps(parts)
    pairs = {f'b{k + 1} - b{k}': contrast(pts, reps, lambda x, k=k: x[f'b{k + 1}'] - x[f'b{k}']) for k in range(len(cuts))}
    return {'cuts': cuts, 'means': {k: pts[k] for k in sorted(pts)}, 'n': {k: len(v) for k, v in parts.items()},
            'pairs': pairs, 'pass': all(better(c) for c in pairs.values())}


def c10_sizes(D, sets, rule, season):
    E = ev_rows(D, [season])
    lab = sets[rule]['lab']
    m = {'must': per_week(E, lab, ['Must have']), 'buylist': per_week(E, lab, GOOD), 'trending': per_week(E, lab, ['Trending'])}
    X = D[D.season == season].sort_values(['season', 'element', 'g'])
    lx = lab.loc[X.index]
    on = lx.isin(GOOD)
    grp = on.groupby([X.season, X.element])
    good_recent = pd.Series(False, index=X.index)
    for j in range(1, 5):                      # within the previous 4 decisions (WINDOW 3 + one more Sell week)
        good_recent |= grp.shift(j).fillna(False).astype(bool)
    hs = lx.isin(['Hold', 'Sell']) & X['eval']
    m['hold_sell_after_form'] = float(good_recent[hs].mean()) if hs.any() else np.nan
    m['pass'] = bool(3 <= m['must'] <= 7 and 10 <= m['buylist'] <= 20 and 0.3 <= m['trending'] <= 4 and
                     (m['hold_sell_after_form'] == 1.0 or not hs.any()))
    return m


def c11_rank(E, sets, maps):
    sc = {}
    for r in ('v1', 'v2', 'v3'):
        sc[f'{r} labels'] = sets[r]['lab'].loc[E.index].map(maps[r]).astype(float)
    sc['v3 level'] = sets['v3']['level'].loc[E.index]
    sc['v2 level'] = sets['v2']['level'].loc[E.index]
    out = {}
    for tag, rows in (('actionable', E[E.starts_3 >= 2]), ('all', E)):
        pts, reps = spearman_reps(rows, {k: v.loc[rows.index] for k, v in sc.items()}, ADJ)
        out[tag] = {k: {'rho': pts[k]} for k in sc}
        for k in ('v3 labels', 'v3 level', 'v2 labels', 'v2 level'):
            out[tag][k]['minus_v1_labels'] = contrast(pts, reps, lambda x, k=k: x[k] - x['v1 labels'])
    out['pass'] = all(better(out[t][k]['minus_v1_labels']) for t in ('actionable', 'all') for k in ('v3 labels', 'v3 level'))
    out['pass_v2'] = all(better(out[t][k]['minus_v1_labels']) for t in ('actionable', 'all') for k in ('v2 labels', 'v2 level'))
    return out


def display(E, lab):
    """Displayed probabilities per label: next-3 mean, P(at least one 6+ in next 3), next-game P(6+) and its lift
    over the typical player of the same position that week."""
    le = lab.loc[E.index]
    out = {}
    for L in ['Must have', 'Buy', 'Trending', 'Watch', 'Hold', 'Sell', 'N', DASH]:
        d = E[le == L]
        if len(d):
            out[L] = {'n': int(len(d)), 'next3': float(d.pts_next3.mean()), 'p_high3': float(d.high3.mean()),
                      'p_high1': float(d.high1.mean()),
                      'lift_high1': float(d.high1.mean() / d.pos_rate_high1.mean()) if d.pos_rate_high1.mean() > 0 else np.nan}
    return out


# ------------------------------------------------------------------ driver
def evaluate(D, seasons, maps, cuts, sets=None):
    sets = sets or rule_sets(D)
    E = ev_rows(D, seasons)
    res = {'seasons': list(seasons), 'rows': int(len(E)), 'actionable_rows': int((E.starts_3 >= 2).sum())}
    for r in RULES:
        lab = sets[r]['lab']
        m = {'c1': c1_order(E, lab), 'c8': c8_churn(D, seasons, sets, r) if r != 'v1' else None,
             'c10': {s: c10_sizes(D, sets, r, s) for s in seasons}, 'display': display(E, lab)}
        if r != 'v1':
            m['c2'] = c2_must(E, sets, r)
            m['c3'] = same_size(E, sets, r)
            m['c4'] = c4_trending(D, E, sets, r)
            m['c5'] = c5_watch(D, E, sets, r)
            m['c6'] = c6_sell(D, E, sets, r, seasons)
        else:
            m['c6'] = {'pass_ab': c6_sell(D, E, sets, 'v1', seasons)['pass_ab']}
            m['c2'] = {'per_week': per_week(E, lab, ['Must have'])}
        m['sell_sensitivity'] = sell_sensitivity(D, E, lab)
        res[r] = m
    res['v3']['c7'] = c7_comparators(E, sets)
    res['v3']['c9'] = c9_level(E, sets['v3']['level'], cuts)
    res['c11'] = c11_rank(E, sets, maps)
    res['v3']['c11'] = {'pass': res['c11']['pass']}
    res['v2']['c11'] = {'pass': res['c11']['pass_v2']}
    return res


def verdict(res, seasons):
    v = res['v3']
    c10 = all(v['c10'][s]['pass'] for s in seasons)
    passes = {1: v['c1']['pass'], 3: v['c3']['pass'], 6: v['c6']['pass'], 7: v['c7']['pass'], 8: v['c8']['pass'],
              9: v['c9']['pass'], 10: c10, 11: v['c11']['pass']}
    no_worse = {2: v['c2']['pass'], 4: v['c4']['pass'], 5: bool(v['c5']['pass_own'] and v['c5']['pass_vs_v1'])}
    return {'must_pass': passes, 'no_worse_than_v1': no_worse, 'success': bool(all(passes.values()) and all(no_worse.values()))}


def _clean(o):
    if isinstance(o, dict):
        return {str(k): _clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_clean(v) for v in o]
    if isinstance(o, (np.floating, float)):
        return None if not np.isfinite(o) else round(float(o), 5)
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.bool_,)):
        return bool(o)
    return o


def dev_context():
    D = common.load()
    Ddev = D[D.season.isin([paths.DEV, paths.HOLD1])].copy()
    sets = rule_sets(Ddev)
    return Ddev, sets, label_maps(Ddev, sets), level_cuts(Ddev, sets['v3']['level'])


def main_dev():
    """In-sample dry run on the development seasons (2024-25 + 2025-26): checks the machinery and shows what the
    criteria look like where v3 was fitted.  Not evidence for v3."""
    Ddev, sets, maps, cuts = dev_context()
    res = {'note': 'development seasons, in-sample for v3: a dry run of the evaluation code, not a test'}
    res['pooled'] = evaluate(Ddev, [paths.DEV, paths.HOLD1], maps, cuts, sets)
    res['verdict'] = verdict(res['pooled'], [paths.DEV, paths.HOLD1])
    res['label_maps'], res['level_cuts'] = maps, cuts
    paths.ensure(paths.TABLES)
    with open(os.path.join(paths.TABLES, 'v3_dev_dryrun.json'), 'w') as fh:
        json.dump(_clean(res), fh, indent=1, ensure_ascii=False)
    print('v3 dev dry run (in-sample):', res['verdict'])
    return res


def main_fresh():
    """The one evaluation on the fresh holdout seasons.  Refuses unless the frozen files hash to FROZEN."""
    confirm_frozen()
    out_p = os.path.join(paths.OUT, 'v3_fresh_evaluation.json')
    Ddev, sets_dev, maps, cuts = dev_context()
    F = common.prep(build.load_fresh(confirm_frozen))
    sets = rule_sets(F)
    res = {'frozen': FROZEN, 'label_maps_from_development': maps, 'level_cuts_from_development': cuts}
    for s in paths.FRESH_SEASONS:
        res[s] = evaluate(F, [s], maps, cuts, sets)
    res['pooled'] = evaluate(F, list(paths.FRESH_SEASONS), maps, cuts, sets)
    res['verdict'] = verdict(res['pooled'], list(paths.FRESH_SEASONS))
    rec = _clean(res)
    if os.path.exists(out_p):
        with open(out_p) as fh:
            old = json.load(fh)
        if old != rec:
            raise SystemExit('outputs/v3_fresh_evaluation.json exists and a re-run gives different numbers: not overwritten')
        print('fresh evaluation reproduced exactly')
        return old
    with open(out_p, 'w') as fh:
        json.dump(rec, fh, indent=1, ensure_ascii=False)
    print('v3 fresh evaluation:', res['verdict'])
    return rec


EXAMPLES = ('Evanilson', 'Haaland', 'Palmer', 'Gabriel', 'Pickford')


def examples(names=EXAMPLES):
    """Week by week on 2026-27 GW1-12 (development data): v1 and v3 labels, v3's level, rank and card lines, and the
    reason the reference implementation gives (v3rules.why).  Writes outputs/tables/v3_examples.json."""
    from . import v3rules
    D = common.load()
    S = D[D.season == paths.CURRENT_SEASON].sort_values(['element', 'g']).reset_index(drop=True)
    rows = v3.rows_for_reference(S)
    out_ref = v3rules.ladder(rows)
    lab1 = v2.v1_labels(S)
    out = {}
    for nm in names:
        ix = S.index[S.player == nm]
        if not len(ix):
            continue
        recs = []
        for i in ix:
            r, o = rows[i], out_ref[i]
            lv, parts = v3rules.level(r)
            recs.append({'gw': int(S.g[i]), 'v1': lab1[i], 'v1_boxes_last3': f'{int(S.k2[i])}, {int(S.k1[i])}, {int(S.boxes[i])}',
                         'v3': o['label'], 'level': lv, 'rank': o['rank'], 'expected_next3': round(o['expected_next3'], 2),
                         'expected_gap': None if o['expected_gap'] is None else round(o['expected_gap'], 2),
                         'card': [{'component': v3rules.PARAMS['names'].get(f, f), 'value': round(x, 3), 'points': p_}
                                  for f, x, lo, hi, p_ in parts],
                         'why': v3rules.why(r, o), 'price': float(S.price[i]),
                         'pts_next3': None if pd.isna(S.pts_next3[i]) else float(S.pts_next3[i])})
        out[nm] = {'pos': S.pos[ix[0]], 'rows': recs}
    paths.ensure(paths.TABLES)
    with open(os.path.join(paths.TABLES, 'v3_examples.json'), 'w') as fh:
        json.dump(_clean(out), fh, indent=1, ensure_ascii=False)
    return out


def write_freeze():
    """Record the freeze: sha256 of the frozen files and the time, in outputs/v3_freeze.json (written once).  The
    hashes are then copied into FROZEN above and reported to the coordinator before any fresh evaluation."""
    import datetime as dt
    p = os.path.join(paths.OUT, 'v3_freeze.json')
    if os.path.exists(p):
        with open(p) as fh:
            old = json.load(fh)
        if old['sha256'] != current_hashes():
            raise SystemExit('v3_freeze.json exists and the frozen files no longer match it')
        print('v3 already frozen', old['frozen_utc'])
        return old
    rec = {'frozen_utc': dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'), 'sha256': current_hashes(),
           'fresh_seasons_untouched': ('no label or outcome statistic of v1, v2 or v3 computed on 2022-23 or 2023-24 before '
                                       'this record'),
           'evaluation': 'ladderlab/v3eval.main_fresh (run.py fresh), once, after the coordinator records these hashes'}
    with open(p, 'w') as fh:
        json.dump(rec, fh, indent=1)
    print('v3 frozen', rec['frozen_utc'])
    return rec

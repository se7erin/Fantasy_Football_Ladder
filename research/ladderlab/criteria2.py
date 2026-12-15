"""Refined criteria (outputs/preregistration_v2.json): next three games, price-adjusted, Sell against replacements,
one level score for everyone.  Computes every metric for a label set on a season and the pass/fail against v1."""
import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from sklearn.metrics import roc_auc_score

from . import boot, criteria

GOOD_FORM = ('Buy', 'Must have')
ORDER_A = ['Must have', 'Buy', 'Hold', 'Sell']
ORDER_B = ['Trending', 'Watch', 'N', '–']
LEVEL_BUCKETS = [(0, 1, '0-1'), (2, 3, '2-3'), (4, 5, '4-5'), (6, 7, '6-7'), (8, 10, '8-10')]
PRICE_BANDS = [(0, 5.0, '<5.0'), (5.0, 6.5, '5.0-6.4'), (6.5, 8.5, '6.5-8.4'), (8.5, 99, '8.5+')]


def _band(p):
    for lo, hi, nm in PRICE_BANDS:
        if lo <= p < hi:
            return nm
    return '8.5+'


def replacement_gaps(D, lab, level, season, labels=('Sell', 'Hold'), deltas=(0.0, 0.5, 1.0), B=1000):
    """For every row of `labels`: the replacement set = rows labelled Buy/Must have in the same gameweek and position
    with price <= his price + delta (not himself).  Gap = replacement outcome - his own outcome, for next-3 and next-5;
    replacement outcome = set mean, the top 1 and the mean of the top 3 by v2 level (ties: points a game)."""
    E = D[(D.season == season) & D['eval']]
    le = lab.loc[E.index]
    lv = level.loc[E.index]
    pool = E[le.isin(GOOD_FORM)].assign(_lv=lv[le.isin(GOOD_FORM)])
    pool = pool.sort_values(['_lv', 'pts_3'], ascending=False)
    by = {k: g for k, g in pool.groupby(['g', 'pos'])}
    rows = []
    for L in labels:
        S = E[le == L]
        for i, r in S.iterrows():
            cand = by.get((r.g, r.pos))
            for dlt in deltas:
                rec = {'label': L, 'delta': dlt, 'pid': r.pid, 'g': r.g, 'pos': r.pos, 'price': r.price, 'level': lv[i]}
                if cand is None:
                    c = cand
                else:
                    c = cand[(cand.price <= r.price + dlt + 1e-9) & (cand.element != r.element)]
                rec['n_candidates'] = 0 if c is None else len(c)
                for k in (3, 5):
                    own = r[f'pts_next{k}']
                    if c is None or len(c) == 0 or pd.isna(own):
                        rec.update({f'gap{k}_mean': np.nan, f'gap{k}_top1': np.nan, f'gap{k}_top3': np.nan})
                        continue
                    cy = c[f'pts_next{k}'].dropna()
                    ct = c.dropna(subset=[f'pts_next{k}'])
                    rec[f'gap{k}_mean'] = cy.mean() - own if len(cy) else np.nan
                    rec[f'gap{k}_top1'] = ct[f'pts_next{k}'].iloc[0] - own if len(ct) else np.nan
                    rec[f'gap{k}_top3'] = ct[f'pts_next{k}'].iloc[:3].mean() - own if len(ct) else np.nan
                rows.append(rec)
    G = pd.DataFrame(rows)
    out = []
    if G.empty:
        return G, pd.DataFrame()
    for (L, dlt), g in G.groupby(['label', 'delta']):
        for stat in ('gap3_mean', 'gap3_top1', 'gap3_top3', 'gap5_mean', 'gap5_top1', 'gap5_top3'):
            x = g[g[stat].notna()]
            r = boot.mean_ci(x, stat, np.ones(len(x), bool), B=B) if len(x) else {'mean': np.nan, 'lo': np.nan, 'hi': np.nan, 'n': 0}
            out.append({'season': season, 'label': L, 'delta': dlt, 'stat': stat, 'n': r['n'], 'rows_without_candidates': int((g.n_candidates == 0).sum()),
                        'mean': r['mean'], 'lo': r['lo'], 'hi': r['hi'],
                        'free_transfer_pass': bool(r['lo'] > 0) if len(x) else False, 'hit_pass': bool(r['mean'] > 4) if len(x) else False})
    return G, pd.DataFrame(out)


def season_metrics2(D, lab, level, season, label_score=None, B=1000):
    E = D[(D.season == season) & D['eval'] & D.pts_next1.notna()]
    le = lab.loc[E.index]
    m = {'season': season}
    E3 = E[E.pts_next3.notna()]
    l3 = lab.loc[E3.index]
    for y, key, X, lx in (('adj_band3', 'band3', E3, l3), ('pts_next3', 'next3', E3, l3), ('high3', 'p_high3', E3, l3),
                          ('adj_high3', 'excess_high3', E3, l3), ('high1', 'p_high1', E, le), ('pts_next1', 'next1', E, le),
                          ('adj_band1', 'band1', E, le)):
        t = boot.group_means(X.assign(_l=lx), y, '_l', B=B)
        m[key] = {r['group']: {k: r[k] for k in ('n', 'players', 'mean', 'lo', 'hi')} for r in t.to_dict('records')}
    E5 = E[E.pts_next5.notna()]
    for y, key in (('adj_band5', 'band5'), ('pts_next5', 'next5')):
        t = boot.group_means(E5.assign(_l=lab.loc[E5.index]), y, '_l', B=B)
        m[key] = {r['group']: {k: r[k] for k in ('n', 'mean', 'lo', 'hi')} for r in t.to_dict('records')}
    # next-game lift over the typical player of the same position that week
    m['lift_high1'] = {L: float(E[le == L].high1.mean() / E[le == L].pos_rate_high1.mean()) for L in le.unique()
                       if (le == L).any() and E[le == L].pos_rate_high1.mean() > 0}
    b3 = {k: v['mean'] for k, v in m['band3'].items()}
    m['ordering_A'] = all(b3.get(a, np.nan) > b3.get(b, np.nan) for a, b in zip(ORDER_A[:-1], ORDER_A[1:]))
    m['ordering_B'] = all(b3.get(a, np.nan) > b3.get(b, np.nan) for a, b in zip(ORDER_B[:-1], ORDER_B[1:]))
    weeks = sorted(E.g.unique())
    mh = E[le == 'Must have']
    m['must_per_week'] = float(mh.groupby('g').size().reindex(weeks, fill_value=0).mean())
    m['must_cover'] = {p: float((mh[mh.pos == p].groupby('g').size().reindex(weeks, fill_value=0) > 0).mean())
                       for p in ('GKP', 'DEF', 'MID', 'FWD')}
    m['must_share_under_6_5'] = float((mh.price < 6.5).mean()) if len(mh) else np.nan
    m['buylist_per_week'] = float(E[le.isin(GOOD_FORM)].groupby('g').size().reindex(weeks, fill_value=0).mean())
    # price mix and level distribution per label
    m['price_mix'] = {L: {b: float((E[le == L].price.map(_band) == b).mean()) for _, _, b in PRICE_BANDS} for L in le.unique()}
    lv = level.loc[E.index]
    m['level_dist'] = {L: {q: float(lv[le == L].quantile(q)) for q in (0.1, 0.25, 0.5, 0.75, 0.9)} for L in le.unique()}
    # level monotonicity (v2 level for everyone)
    lb = {}
    lv3 = level.loc[E3.index]
    for lo, hi, nm in LEVEL_BUCKETS:
        mk = (lv3 >= lo) & (lv3 <= hi)
        r = boot.mean_ci(E3, 'pts_next3', mk, B=B)
        rb = boot.mean_ci(E3, 'adj_band3', mk, B=B)
        lb[nm] = {'n': r['n'], 'next3': r['mean'], 'lo': r['lo'], 'hi': r['hi'], 'band3': rb['mean']}
    m['level_buckets'] = lb
    seq = [lb[nm]['next3'] for _, _, nm in LEVEL_BUCKETS]
    m['level_monotone'] = bool(all(a < b for a, b in zip(seq[:-1], seq[1:])))
    # Trending, Watch (as before)
    base = criteria.season_metrics(D.assign(HIGH=D.high1, GOOD=(D.pts_next1 >= 5).astype(float).where(D.pts_next1.notna())),
                                   lab, level, season, None, None, B=B)
    for k in ('trending_conversion', 'trending_recall', 'trending_lead_weeks', 'trending_per_week', 'entries',
              'up_rate_Watch', 'up_rate_N', 'watch_minus_n', 'churn', 'buylist_moves_per_week'):
        m[k] = base[k]
    # discrimination on price-adjusted next 3 (label score = 2024-25 mean band-adjusted next 3 of the label)
    if label_score is not None:
        s3 = l3.map(label_score).astype(float)
        m['spearman_band3'] = float(spearmanr(s3, E3.adj_band3)[0])
        m['spearman_next3'] = float(spearmanr(s3, E3.pts_next3)[0])
        m['auc_high3'] = float(roc_auc_score(E3.high3, s3))
    return m


def same_size_lists2(D, lab_a, key_a, lab_b, key_b, season, B=1000):
    """Each week both Buy+Must-have lists cut to min size, each ranked by its own key (ties: points a game)."""
    E = D[(D.season == season) & D['eval'] & D.pts_next3.notna()]

    def cut(lab, key, sizes):
        t = E.assign(_on=lab.loc[E.index].isin(GOOD_FORM).to_numpy(), _k=key.loc[E.index].to_numpy())
        t = t[t._on].sort_values(['g', '_k', 'pts_3'], ascending=[True, False, False])
        t['_r'] = t.groupby('g').cumcount()
        t = t[t._r < t.g.map(sizes).fillna(0)]
        return E.index.isin(t.index)
    na = E[lab_a.loc[E.index].isin(GOOD_FORM)].groupby('g').size()
    nb = E[lab_b.loc[E.index].isin(GOOD_FORM)].groupby('g').size()
    sizes = pd.concat([na, nb], axis=1).fillna(0).min(axis=1).to_dict()
    ma, mb = cut(lab_a, key_a, sizes), cut(lab_b, key_b, sizes)
    out = {'season': season, 'cut_size_per_week': float(np.mean(list(sizes.values())))}
    for y in ('adj_band3', 'adj_high3', 'pts_next3', 'high3'):
        out[y] = boot.paired_diff(E, y, mb, ma, B=B)
    return out


def verdicts2(m1, m2, ss, gaps1, gaps2):
    b = lambda m, L: m['band3'].get(L, {}).get('mean', np.nan)  # noqa: E731
    v = {}
    v[1] = {'pass': bool(m2['ordering_A'] and m2['ordering_B']), 'v1_pass': bool(m1['ordering_A'] and m1['ordering_B'])}
    cover_ok = all(m2['must_cover'][p] >= 0.5 for p in ('DEF', 'MID', 'FWD'))
    v[2] = {'pass': bool(b(m2, 'Must have') > b(m1, 'Must have') and
                         m2['excess_high3']['Must have']['mean'] > m1['excess_high3']['Must have']['mean'] and
                         m2['must_per_week'] >= 4 and cover_ok and m2['must_share_under_6_5'] >= 0.2)}
    v[3] = {'pass': bool(ss['adj_band3']['diff'] > 0 and ss['adj_high3']['diff'] > 0)}
    v[4] = {'pass': bool(m2['trending_conversion']['mean'] > m1['trending_conversion']['mean'] and
                         m2['trending_recall']['mean'] > m1['trending_recall']['mean'])}
    w, n = m2['up_rate_Watch']['mean'], m2['up_rate_N']['mean']
    v[5] = {'pass': bool(w >= 2 * n and m2['watch_minus_n']['lo'] > 0)}

    def g(G, L, stat='gap3_mean', dlt=0.5):
        x = G[(G.label == L) & (G.stat == stat) & (G.delta == dlt)]
        return x.iloc[0] if len(x) else None
    s2, h2, s1 = g(gaps2, 'Sell'), g(gaps2, 'Hold'), g(gaps1, 'Sell')
    v[6] = {'pass': bool(s2 is not None and s2['lo'] > 0 and h2 is not None and h2['mean'] < s2['mean'] and
                         (s1 is None or s2['mean'] >= s1['mean']))}
    v[7] = {'pass': bool(m2.get('spearman_band3', -1) > m1.get('spearman_band3', 0))}
    v[8] = {'pass': bool(m2['churn'] <= 1.25 * m1['churn'])}
    v[9] = {'pass': bool(m2['level_monotone'])}
    return v


def label_score_band(D, lab, season):
    E = D[(D.season == season) & D['eval'] & D.pts_next3.notna()]
    return E.groupby(lab.loc[E.index]).adj_band3.mean().to_dict()

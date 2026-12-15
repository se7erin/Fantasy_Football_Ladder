"""The eight pre-registered criteria (outputs/preregistration.json) computed for any pair of label sets."""
import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from sklearn.metrics import roc_auc_score

from . import boot, q_labels, rules

GOOD_FORM = ('Buy', 'Must have')
ORDER_A = ['Must have', 'Buy', 'Hold', 'Sell']
ORDER_B = ['Trending', 'Watch', 'N', '–']
ALL_LABELS = ['Must have', 'Buy', 'Trending', 'Watch', 'Hold', 'Sell', 'N', '–']


def add_outcomes(D, high=6, good=5):
    D = D.copy()
    D['HIGH'] = (D.pts_next1 >= high).astype(float).where(D.pts_next1.notna())
    D['GOOD'] = (D.pts_next1 >= good).astype(float).where(D.pts_next1.notna())
    return D


def trending_lookback(D, lab, weeks=3):
    """For each row: Trending in any of the player's rows within gameweeks g-weeks..g-1, and the lead (weeks since the
    first such row)."""
    t = D[['season', 'element', 'g']].assign(tr=(lab == 'Trending').to_numpy())
    grp = t.groupby(['season', 'element'])
    hit = np.zeros(len(t), bool)
    lead = np.full(len(t), np.nan)
    for j in range(weeks, 0, -1):          # the earliest flag gives the lead
        f = grp.tr.shift(j).fillna(False).astype(bool) & (grp.g.shift(j) >= t.g - weeks)
        lead = np.where(f.to_numpy() & np.isnan(lead), (t.g - grp.g.shift(j)).to_numpy(), lead)
        hit |= f.to_numpy()
    return pd.Series(hit, index=D.index), pd.Series(lead, index=D.index)


def entries(D, lab):
    t = D[['season', 'element', 'g']].assign(on=lab.isin(GOOD_FORM).to_numpy())
    grp = t.groupby(['season', 'element'])
    prev_on = grp.on.shift(1).fillna(False).astype(bool) & (grp.g.shift(1) == t.g - 1)
    return pd.Series((t.on & ~prev_on).to_numpy(), index=D.index)


def churn(D, lab):
    t = D[['season', 'element', 'g']].assign(l=lab.to_numpy())
    grp = t.groupby(['season', 'element'])
    prev = grp.l.shift(1)
    ok = grp.g.shift(1) == t.g - 1
    return float((t.l[ok] != prev[ok]).mean())


def season_metrics(D, lab, rank_key, season, label_score=None, ridge=None, B=1000):
    """All criterion metrics for one label set on one season (evaluation rows from gameweek 6)."""
    E = D[(D.season == season) & D['eval'] & D.pts_next1.notna()]
    le = lab.loc[E.index]
    m = {'season': season}
    # 1. P(HIGH) per label
    t = boot.group_means(E.assign(_l=le), 'HIGH', '_l', B=B)
    m['p_high'] = {r['group']: {k: r[k] for k in ('n', 'players', 'mean', 'lo', 'hi')} for r in t.to_dict('records')}
    for y, key in (('pts_next1', 'next1'), ('GOOD', 'p_good')):
        t = boot.group_means(E.assign(_l=le), y, '_l', B=B)
        m[key] = {r['group']: {k: r[k] for k in ('n', 'mean', 'lo', 'hi')} for r in t.to_dict('records')}
    for k3, key in (('pts_next3', 'next3'), ('pts_next5', 'next5')):
        E3 = E[E[k3].notna()]
        t = boot.group_means(E3.assign(_l=lab.loc[E3.index]), k3, '_l', B=B)
        m[key] = {r['group']: {k: r[k] for k in ('n', 'mean', 'lo', 'hi')} for r in t.to_dict('records')}
    ph = {k: v['mean'] for k, v in m['p_high'].items()}
    m['ordering_A'] = all(ph.get(a, np.nan) > ph.get(b, np.nan) for a, b in zip(ORDER_A[:-1], ORDER_A[1:]))
    m['ordering_B'] = all(ph.get(a, np.nan) > ph.get(b, np.nan) for a, b in zip(ORDER_B[:-1], ORDER_B[1:]))
    # 2. Must have list
    weeks = sorted(E.g.unique())
    mh = E[le == 'Must have']
    m['must_per_week'] = float(mh.groupby('g').size().reindex(weeks, fill_value=0).mean())
    m['must_cover'] = {p: float((mh[mh.pos == p].groupby('g').size().reindex(weeks, fill_value=0) > 0).mean())
                       for p in ('GKP', 'DEF', 'MID', 'FWD')}
    on = le.isin(GOOD_FORM)
    m['buylist_per_week'] = float(E[on].groupby('g').size().reindex(weeks, fill_value=0).mean())
    m['buylist_by_pos_per_week'] = {p: float(E[on & (E.pos == p)].groupby('g').size().reindex(weeks, fill_value=0).mean())
                                    for p in ('GKP', 'DEF', 'MID', 'FWD')}
    # 4. Trending conversion, recall, lead
    fut = q_labels.future_in(D, lab, targets=GOOD_FORM, weeks=3).loc[E.index]
    tr = (le == 'Trending') & fut.notna()
    m['trending_per_week'] = float((le == 'Trending').groupby(E.g).sum().reindex(weeks, fill_value=0).mean())
    r = boot.mean_ci(E.assign(_y=fut), '_y', tr, B=B)
    m['trending_conversion'] = r
    ent = entries(D, lab).loc[E.index]
    hit, lead = trending_lookback(D, lab)
    ee = E[ent]
    r = boot.mean_ci(ee.assign(_y=hit.loc[ee.index].astype(float)), '_y', np.ones(len(ee), bool), B=B)
    m['trending_recall'] = r
    m['entries'] = int(len(ee))
    m['entries_per_week'] = float(len(ee) / len(weeks))
    m['trending_lead_weeks'] = float(np.nanmean(lead.loc[ee.index][hit.loc[ee.index]])) if hit.loc[ee.index].any() else np.nan
    m['trending_fizzle'] = 1 - m['trending_conversion']['mean']
    # 5. Watch versus N: Trending or better within 3
    up = q_labels.future_in(D, lab, targets=('Trending', 'Buy', 'Must have'), weeks=3).loc[E.index]
    for L_ in ('Watch', 'N', '–'):
        m[f'up_rate_{L_}'] = boot.mean_ci(E.assign(_y=up), '_y', (le == L_) & up.notna(), B=B)
    Eu = E[up.notna()].assign(_y=up[up.notna()])
    lu = le.loc[Eu.index]
    m['watch_minus_n'] = boot.diff_means(Eu, '_y', (lu == 'Watch').to_numpy(), (lu == 'N').to_numpy(), B=B)
    # 6. Hold versus Sell
    back = q_labels.future_in(D, lab, targets=GOOD_FORM, weeks=3).loc[E.index]
    for L_ in ('Hold', 'Sell'):
        m[f'back_{L_}'] = boot.mean_ci(E.assign(_y=back), '_y', (le == L_) & back.notna(), B=B)
    m['hold_minus_sell_good'] = boot.diff_means(E, 'GOOD', (le == 'Hold').to_numpy(), (le == 'Sell').to_numpy(), B=B)
    m['sold_then_scored'] = boot.mean_ci(E, 'HIGH', le == 'Sell', B=B)
    # 7. discrimination
    if label_score is not None:
        E3 = E[E.pts_next3.notna()]
        s3 = lab.loc[E3.index].map(label_score).astype(float)
        s1 = le.map(label_score).astype(float)
        m['spearman_next3'] = float(spearmanr(s3, E3.pts_next3)[0])
        m['auc_high'] = float(roc_auc_score(E.HIGH, s1))
        if ridge is not None:
            rr = float(spearmanr(ridge.loc[E3.index], E3.pts_next3)[0])
            m['ridge_spearman_next3'] = rr
            m['share_of_ceiling'] = m['spearman_next3'] / rr
    # 8. churn
    S = D[D.season == season]
    m['churn'] = churn(S, lab.loc[S.index])
    ch = rules.churn(S, lab.loc[S.index])
    ch = ch[ch.g >= 6].groupby('g')[['enter', 'leave']].sum()
    m['buylist_moves_per_week'] = float((ch.enter + ch.leave).mean())
    return m


def same_size_lists(D, lab_a, key_a, lab_b, key_b, season, B=1000):
    """Criterion 3: cut both Buy+Must-have lists to the same size each week (each ranked by its own key, ties by
    points a game), then compare mean next-3 points and P(GOOD)."""
    E = D[(D.season == season) & D['eval'] & D.pts_next1.notna()]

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
    E3 = E[E.pts_next3.notna()]
    i3 = E.index.isin(E3.index)
    out = {'season': season, 'cut_size_per_week': float(np.mean(list(sizes.values()))),
           'next3': boot.paired_diff(E3, 'pts_next3', mb[i3], ma[i3], B=B),
           'p_good': boot.paired_diff(E, 'GOOD', mb, ma, B=B),
           'next3_band': boot.paired_diff(E3, 'adj_band3', mb[i3], ma[i3], B=B)}
    return out


def verdicts(m1, m2, ss):
    """Pass/fail per pre-registered criterion for v2 (m2) against v1 (m1) on one season."""
    ph1 = {k: v['mean'] for k, v in m1['p_high'].items()}
    ph2 = {k: v['mean'] for k, v in m2['p_high'].items()}
    v = {}
    v[1] = {'pass': bool(m2['ordering_A'] and m2['ordering_B']), 'v1_pass': bool(m1['ordering_A'] and m1['ordering_B'])}
    cover_ok = all(m2['must_cover'][p] >= 0.5 for p in ('DEF', 'MID', 'FWD'))
    v[2] = {'pass': bool(ph2.get('Must have', 0) > ph1.get('Must have', 0) and
                         m2['next1']['Must have']['mean'] > m1['next1']['Must have']['mean'] and
                         m2['must_per_week'] >= 4 and cover_ok)}
    v[3] = {'pass': bool(ss['next3']['diff'] > 0 and ss['p_good']['diff'] > 0)}
    v[4] = {'pass': bool(m2['trending_conversion']['mean'] > m1['trending_conversion']['mean'] and
                         m2['trending_recall']['mean'] > m1['trending_recall']['mean'])}
    w, n = m2['up_rate_Watch']['mean'], m2['up_rate_N']['mean']
    v[5] = {'pass': bool(w >= 2 * n and m2['watch_minus_n']['lo'] > 0),
            'v1_pass': bool(m1['up_rate_Watch']['mean'] >= 2 * m1['up_rate_N']['mean'] and m1['watch_minus_n']['lo'] > 0)}
    hs = m2['hold_minus_sell_good']['diff']
    v[6] = {'pass': bool(hs >= 0.05 and m2['back_Hold']['mean'] > m2['back_Sell']['mean'] and
                         m2['next3']['Sell']['mean'] < m2['next3']['Hold']['mean'] and
                         m2['next5']['Sell']['mean'] < m2['next5']['Hold']['mean'] and
                         m2['sold_then_scored']['mean'] < m1['sold_then_scored']['mean'])}
    v[7] = {'pass': bool(m2.get('spearman_next3', -1) > m1.get('spearman_next3', 0) and m2.get('auc_high', -1) > m1.get('auc_high', 0))}
    v[8] = {'pass': bool(m2['churn'] <= 1.25 * m1['churn'])}
    return v


def label_score_map(D, lab, season):
    E = D[(D.season == season) & D['eval'] & D.pts_next3.notna()]
    return E.groupby(lab.loc[E.index]).pts_next3.mean().to_dict()

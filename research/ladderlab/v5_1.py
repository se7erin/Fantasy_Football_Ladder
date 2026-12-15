"""v5.1: nested leave-one-season-out choice of the re-specified tiers (Must have, Trending, Watch, Hold/Sell) around v5's
unchanged level and in-form rule, over seven season-blocks (2019-20, 2020-21, 2021-22 with Understat inputs; 2022-23
from GW18; 2023-24; 2024-25; 2025-26).  For each held-out season every choice is made on the other six; the estimate is
the pooled held-out result.  This estimates the performance of the SELECTION PROCEDURE; the candidate families were
written by people who had seen results on these seasons (researcher degrees of freedom); it is weaker than an
untouched test.  Loads: the old seasons through ladderlab/v5oldeval (its guard passes; that test has been run), the
fresh seasons through build.load_fresh with v5eval's guard, the development seasons from the decision rows.
"""
import json
import os

import numpy as np
import pandas as pd

from . import criteria, paths, q_labels, v2, v3, v5_1rules as R1, v5rules
from .v3eval import contrast, group_reps

SEASONS = ('2019-20', '2020-21', '2021-22', '2022-23', '2023-24', '2024-25', '2025-26')
GOOD = ('Buy', 'Must have')
DEFAULT = {'must': {'key': 'level', 'mode': 'slots'}, 'trending': {'kind': 'v5', 'below': 4, 'rise': 0.5, 'demand': 'price_or_transfers'},
           'watch': {'k': 3.5}, 'holdsell': {'kind': 'gap', 'G': 1.0, 'P': 1}}
EXTRA = ('home_next', 'opp_conc_next', 'xgi90_3', 'xgi90_season', 'boxes', 'v1_label')


def assemble():
    from . import build, common, v5eval, v5oldeval
    O = v5oldeval.build_eval_rows()
    F = common.prep(build.load_fresh(v5eval.confirm_frozen))
    D = common.load()
    A = pd.concat([O, F, D[D.season.isin(['2024-25', '2025-26'])]], ignore_index=True)
    A['v1_label'] = v2.v1_labels(A)
    return A


def rows_of(A):
    cols = [c for c in tuple(v5rules.FIELDS) + EXTRA if c in A.columns]
    return A[cols].astype(object).where(A[cols].notna(), None).to_dict('records')


def season_stats(A, lab):
    """Per-season sufficient statistics for every tier objective (evaluation rows with outcomes)."""
    L = pd.Series(lab, index=A.index)
    E = A['eval'] & A.pts_next3.notna()
    fut = q_labels.future_in(A, L, GOOD, 3)
    up = q_labels.future_in(A, L, ('Trending', 'Buy', 'Must have'), 3)
    ent = criteria.entries(A, L)
    hit, lead = criteria.trending_lookback(A, L)
    W = v3.recent(A, L, ('Buy', 'Must have', 'Hold'), 3)
    gap = v3.realized_gap(A, L)
    out = {}
    for s in SEASONS:
        m = E & (A.season == s)
        nw = A[m][['g']].drop_duplicates().shape[0]
        def sm(mask, y):
            mm = m & mask & y.notna()
            return float(y[mm].sum()), int(mm.sum())
        out[s] = {'weeks': nw,
                  'must_high1': sm(L == 'Must have', A.high1), 'must_pts1': sm(L == 'Must have', A.pts_next1),
                  'tr_conv': sm(L == 'Trending', fut), 'tr_rec': sm(ent, hit.astype(float)), 'tr_n': int((m & (L == 'Trending')).sum()),
                  'wa_up': sm(L == 'Watch', up), 'n_up': sm(L == 'N', up), 'wa_n': int((m & (L == 'Watch')).sum()),
                  'h_back': sm(L == 'Hold', fut), 's_back': sm(L == 'Sell', fut), 'h_n3': sm(L == 'Hold', A.pts_next3),
                  's_n3': sm(L == 'Sell', A.pts_next3), 'h_gap': sm(W & (L == 'Hold'), gap), 's_gap': sm(W & (L == 'Sell'), gap)}
    return out


def agg(st, seasons, k):
    a = sum(st[s][k][0] for s in seasons)
    n = sum(st[s][k][1] for s in seasons)
    return a / n if n else np.nan


def weeks(st, seasons):
    return sum(st[s]['weeks'] for s in seasons)


def choose(tier, stats, seasons):
    """Pick a family member on `seasons` by the pre-stated rule (outputs/v5_1_families.json)."""
    best = None
    for j, st in stats[tier].items():
        if tier == 'must':
            key = (agg(st, seasons, 'must_high1'), agg(st, seasons, 'must_pts1'))
        elif tier == 'trending':
            c, r = agg(st, seasons, 'tr_conv'), agg(st, seasons, 'tr_rec')
            pw = sum(st[s]['tr_n'] for s in seasons) / weeks(st, seasons)
            if not (c >= 0.25 and 2 <= pw <= 5):
                continue
            key = (2 * c * r / (c + r) if c + r > 0 else 0.0,)
        elif tier == 'watch':
            w, nn = agg(st, seasons, 'wa_up'), agg(st, seasons, 'n_up')
            pw = sum(st[s]['wa_n'] for s in seasons) / weeks(st, seasons)
            if not (10 <= pw <= 25) or not nn > 0:
                continue
            key = (w / nn, w - nn)
        else:
            hb, sb = agg(st, seasons, 'h_back'), agg(st, seasons, 's_back')
            hn, sn = agg(st, seasons, 'h_n3'), agg(st, seasons, 's_n3')
            hg, sg = agg(st, seasons, 'h_gap'), agg(st, seasons, 's_gap')
            hpw = sum(st[s]['h_back'][1] for s in seasons) / weeks(st, seasons)
            spw = sum(st[s]['s_back'][1] for s in seasons) / weeks(st, seasons)
            if not (hn > sn and sg > hg and hpw >= 0.5 and spw >= 0.5):
                continue
            key = (hb - sb, sg - hg)
        if best is None or key > best[0]:
            best = (key, j)
    return best[1] if best else None


def main():
    A = assemble()
    rows = rows_of(A)
    base = v5rules.ladder(rows)
    v5lab = np.array([b['label'] for b in base], dtype=object)
    stats, labs = {}, {}
    for tier in ('must', 'trending', 'holdsell'):
        stats[tier] = {}
        for j, mem in enumerate(R1.FAMILIES[tier]):
            ch = dict(DEFAULT, **{tier: mem})
            labs[(tier, j)] = R1.assign(rows, base, ch)
            stats[tier][j] = season_stats(A, labs[(tier, j)])
    nested, chosen = {}, {}
    watch_cache = {}
    for h in SEASONS:
        tr = [s for s in SEASONS if s != h]
        c = {t: choose(t, stats, tr) for t in ('must', 'trending', 'holdsell')}
        tj = c['trending']
        if tj not in watch_cache:
            watch_cache[tj] = {}
            for k, mem in enumerate(R1.FAMILIES['watch']):
                ch = dict(DEFAULT, trending=R1.FAMILIES['trending'][tj], watch=mem)
                watch_cache[tj][k] = season_stats(A, R1.assign(rows, base, ch))
        c['watch'] = choose('watch', {'watch': watch_cache[tj]}, tr)
        chosen[h] = c
        mem = {t: R1.FAMILIES[t][c[t]] for t in c}
        lab_h = R1.assign(rows, base, mem)
        for i in np.flatnonzero((A.season == h).to_numpy()):
            nested[i] = lab_h[i]
    nl = np.array([nested[i] for i in range(len(A))], dtype=object)
    # final choice on all seven seasons
    cf = {t: choose(t, stats, SEASONS) for t in ('must', 'trending', 'holdsell')}
    tj = cf['trending']
    if tj not in watch_cache:
        watch_cache[tj] = {k: season_stats(A, R1.assign(rows, base, dict(DEFAULT, trending=R1.FAMILIES['trending'][tj], watch=m)))
                           for k, m in enumerate(R1.FAMILIES['watch'])}
    cf['watch'] = choose('watch', {'watch': watch_cache[tj]}, SEASONS)
    final = {t: R1.FAMILIES[t][cf[t]] for t in cf}
    res = evaluate(A, nl, v5lab, A.v1_label.to_numpy(dtype=object))
    res['chosen_by_held_out_season'] = {h: {t: R1.FAMILIES[t][j] for t, j in c.items()} for h, c in chosen.items()}
    res['final_choice_all_seasons'] = final
    res['in_form_identical_to_v5'] = bool((np.isin(nl, GOOD) == np.isin(v5lab, GOOD)).all())
    res['displayed_figures_nested'] = figures(A, nl)
    res['caveat'] = ('nested leave-one-season-out over seven seasons that had all been looked at for v5: it estimates the performance of the '
                     'selection procedure; the candidate families were written by people who had seen results on these seasons; weaker '
                     'than an untouched test')
    from .v4eval import clean
    with open(os.path.join(paths.TABLES, 'v5_1_nested.json'), 'w') as fh:
        json.dump(clean(res), fh, indent=1, ensure_ascii=False)
    return res, A, rows, base, nl, final


def figures(A, lab):
    E = A[A['eval'] & A.pts_next3.notna()]
    L = pd.Series(lab, index=A.index).loc[E.index]
    out = {}
    for x in ('Must have', 'Buy', 'Trending', 'Watch', 'Hold', 'Sell', 'N', R1.DASH):
        d = E[L == x]
        if len(d):
            out[x] = {'player_weeks': int(len(d)), 'per_week': float(len(d) / E[['season', 'g']].drop_duplicates().shape[0]),
                      'next3_mean': float(d.pts_next3.mean()), 'p_at_least_one_6plus_next3': float(d.high3.mean()),
                      'p_6plus_next_game': float(d.high1.mean()), 'lift_next_game_vs_position': float(d.high1.mean() / d.pos_rate_high1.mean())}
    return out


def evaluate(A, l51, l5, l1):
    """Pooled held-out comparison of v5.1 (nested labels) with v5 and v1 on the label-specific measures."""
    E = A[A['eval'] & A.pts_next3.notna()]
    sets = {'v5.1': pd.Series(l51, index=A.index), 'v5': pd.Series(l5, index=A.index), 'v1': pd.Series(l1, index=A.index)}
    pre = {}
    for k, L in sets.items():
        pre[k] = {'fut': q_labels.future_in(A, L, GOOD, 3), 'up': q_labels.future_in(A, L, ('Trending', 'Buy', 'Must have'), 3),
                  'ent': criteria.entries(A, L), 'hit_lead': criteria.trending_lookback(A, L),
                  'W': v3.recent(A, L, ('Buy', 'Must have', 'Hold'), 3), 'gap': v3.realized_gap(A, L)}

    def parts(fn):
        return {k: fn(k, sets[k].loc[E.index]) for k in sets}

    def cmp(P):
        pts, reps = group_reps(P)
        return {'means': pts, 'v5.1 - v5': contrast(pts, reps, lambda x: x['v5.1'] - x['v5']),
                'v5.1 - v1': contrast(pts, reps, lambda x: x['v5.1'] - x['v1'])}
    out = {}
    out['must_p6_next_game'] = cmp(parts(lambda k, L: E[L == 'Must have'].assign(_y=E.high1)))
    out['must_next_game_points'] = cmp(parts(lambda k, L: E[L == 'Must have'].assign(_y=E.pts_next1)))
    out['must_next3'] = cmp(parts(lambda k, L: E[L == 'Must have'].assign(_y=E.pts_next3)))
    out['must_lift_vs_position'] = {k: float(E[L == 'Must have'].high1.mean() / E[L == 'Must have'].pos_rate_high1.mean())
                                    for k, L in ((k, sets[k].loc[E.index]) for k in sets)}
    out['trending_conversion'] = cmp(parts(lambda k, L: E[(L == 'Trending') & pre[k]['fut'].loc[E.index].notna()].assign(_y=pre[k]['fut'])))
    out['trending_recall'] = cmp(parts(lambda k, L: E[pre[k]['ent'].loc[E.index]].assign(_y=pre[k]['hit_lead'][0].astype(float))))
    out['trending_f1'] = {k: (lambda c, r: 2 * c * r / (c + r) if c + r else 0.0)(out['trending_conversion']['means'][k], out['trending_recall']['means'][k])
                          for k in sets}
    out['trending_lead_weeks'] = {k: float(np.nanmean(pre[k]['hit_lead'][1].loc[E.index][pre[k]['ent'].loc[E.index] & pre[k]['hit_lead'][0].loc[E.index]]))
                                  for k in sets}
    out['trending_next3'] = {k: float(E.pts_next3[sets[k].loc[E.index] == 'Trending'].mean()) for k in sets}
    wn = {}
    for k in sets:
        L = sets[k].loc[E.index]
        u = pre[k]['up'].loc[E.index]
        P = {'W': E[(L == 'Watch') & u.notna()].assign(_y=u), 'N': E[(L == 'N') & u.notna()].assign(_y=u)}
        pts, reps = group_reps(P)
        wn[k] = {'watch': pts['W'], 'n': pts['N'], 'ratio': pts['W'] / pts['N'] if pts['N'] else np.nan,
                 'difference': contrast(pts, reps, lambda x: x['W'] - x['N'])}
    out['watch_step_up'] = wn
    hs = {}
    for k in sets:
        L = sets[k].loc[E.index]
        f, g, W = pre[k]['fut'].loc[E.index], pre[k]['gap'].loc[E.index], pre[k]['W'].loc[E.index]
        Pb = {'H': E[(L == 'Hold') & f.notna()].assign(_y=f), 'S': E[(L == 'Sell') & f.notna()].assign(_y=f)}
        Pn = {'H': E[L == 'Hold'].assign(_y=E.pts_next3), 'S': E[L == 'Sell'].assign(_y=E.pts_next3)}
        Pg = {'H': E[W & (L == 'Hold')].assign(_y=g).dropna(subset=['_y']), 'S': E[W & (L == 'Sell')].assign(_y=g).dropna(subset=['_y']),
              'K': E[W & L.isin(['Buy', 'Must have', 'Hold'])].assign(_y=g).dropna(subset=['_y'])}
        b1, rb = group_reps(Pb)
        n1, rn = group_reps(Pn)
        g1, rg = group_reps(Pg)
        hs[k] = {'p_back_hold': b1['H'], 'p_back_sell': b1['S'], 'back_hold_minus_sell': contrast(b1, rb, lambda x: x['H'] - x['S']),
                 'next3_hold': n1['H'], 'next3_sell': n1['S'], 'next3_hold_minus_sell': contrast(n1, rn, lambda x: x['H'] - x['S']),
                 'gap_sell_minus_hold': contrast(g1, rg, lambda x: x['S'] - x['H']), 'gap_sell_minus_kept': contrast(g1, rg, lambda x: x['S'] - x['K'])}
    out['hold_sell'] = hs
    nwk = E[['season', 'g']].drop_duplicates().shape[0]
    out['per_week'] = {k: {x: float((sets[k].loc[E.index] == x).sum() / nwk) for x in ('Must have', 'Buy', 'Trending', 'Watch', 'Hold', 'Sell', 'N', R1.DASH)}
                       for k in sets}
    from .v3eval import churn_rows
    C = churn_rows(A, list(SEASONS), sets['v5.1'], sets['v5'])
    C1 = churn_rows(A, list(SEASONS), sets['v1'], sets['v5'])
    out['churn'] = {'v5.1': float(C.ca.mean()), 'v5': float(C.cb.mean()), 'v1': float(C1.ca.mean())}
    return out



def labels_pandas(D, choice):
    """Independent pandas implementation of the CHOSEN v5.1 tiers (for the equality test with v5_1rules)."""
    from . import v5
    P = v5rules.PARAMS
    R, _ = v5.apply(D, P)
    p5 = P['labels']
    X = D.assign(_lab5=R.lab, _in=R.inform.astype(bool), _rk=R.rank_pos, _t=R.tenths, _eg=R.egap).sort_values(['season', 'element', 'g'])
    B = X.pos.map(p5['B']).to_numpy()
    m = choice['must']
    assert m == {'key': 'level', 'mode': 'top5'} and choice['trending']['kind'] == 'v5' and choice['trending']['demand'] == 'none'
    assert choice['holdsell']['kind'] == 'gap'
    on = X[X._in].sort_values(['season', 'g', '_t', '_rk', 'element'], ascending=[True, True, False, True, True])
    must = set(on.groupby(['season', 'g']).head(5).index)
    tr, G, Pw, K = choice['trending'], choice['holdsell']['G'], choice['holdsell']['P'], choice['watch']['k']
    key = list(zip(X.season, X.element))
    ins, rk, t, eg, mins3 = X._in.to_numpy(), X._rk.to_numpy(), X._t.to_numpy(), X._eg.to_numpy(), X.mins_3.astype(float).to_numpy()
    out = []
    last = None
    for j in range(len(X)):
        if j == 0 or key[j] != key[j - 1]:
            since_last, sell_left, closed, last = None, 0, False, None
        if ins[j]:
            out.append('Must have' if X.index[j] in must else 'Buy')
            last, sell_left, closed = j, 0, False
            continue
        if sell_left > 0:
            out.append('Sell')
            sell_left -= 1
            closed = closed or sell_left == 0
            continue
        if last is not None and 1 <= j - last <= p5['WINDOW'] and not closed:
            if eg[j] == eg[j] and eg[j] >= 10 * G - 1e-9:
                out.append('Sell')
                sell_left = Pw - 1
                closed = sell_left == 0
            else:
                out.append('Hold')
            continue
        prev = j > 0 and key[j] == key[j - 1]
        if prev and B[j] < rk[j] <= B[j] + tr['below'] and t[j] - t[j - 1] >= int(round(10 * tr['rise'])):
            out.append('Trending')
        elif rk[j] <= int(K * B[j] + 0.5):
            out.append('Watch')
        elif mins3[j] == 0 or t[j] <= int(round(10 * p5['DASH_LEVEL'])):
            out.append(R1.DASH)
        else:
            out.append('N')
    return pd.Series(out, index=X.index).reindex(D.index)


def proposal(res):
    fam = json.load(open(os.path.join(paths.OUT, 'v5_1_families.json')))
    spec = {'name': 'FPL player ladder, rules v5.1', 'caveat': res['caveat'],
            'base': "v5's level and in-form rule unchanged (outputs/proposal_v5.json, ladderlab/v5rules.py); in-form list identical",
            'families_written_utc': fam['written_utc'], 'families': fam['families'], 'selection_rules': fam['selection_rules'],
            'chosen': R1.CHOSEN, 'chosen_by_held_out_season': res['chosen_by_held_out_season'],
            'rules_in_order': ['in form, Must have/Buy split: the five in-form players with the highest level each gameweek are Must have',
                               'Hold/Sell: within 3 decisions of leaving form, Sell when affordable in-form players of his position are expected '
                               'to score 2+ more over the next three (shown one decision), else Hold',
                               'Trending: not in form, within 4 places below his position\'s entry rank, expected points up 0.5+ on last week',
                               'Watch: within 3.5 x the in-form quota of his position', 'N and \u2013: as v5'],
            'displayed_figures_nested_held_out': res['displayed_figures_nested'], 'reference_implementation': 'ladderlab/v5_1rules.py'}
    with open(os.path.join(paths.OUT, 'proposal_v5_1.json'), 'w') as fh:
        json.dump(spec, fh, indent=1, ensure_ascii=False)

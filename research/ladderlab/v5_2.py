"""v5.2 on the nested held-out rows of the seven seasons (selection: nested leave-one-season-out over seasons already
examined; v5.2 itself involves no further choice).  Compares v5.2 with v5.1, v5 and v1; writes the app table."""
import json
import os

import numpy as np
import pandas as pd

from . import criteria, paths, q_labels, v3, v5_1, v5_1rules, v5_2rules, v5rules
from .v3eval import contrast, group_reps

GOOD = ('Buy', 'Must have')
CAVEAT = ('selection by nested leave-one-season-out over seven seasons that had all been examined for v5 (researcher degrees of '
          'freedom); estimates the selection procedure; weaker than an untouched test')


def labels_pandas(D):
    """Independent pandas implementation of v5.2 (equality test with v5_2rules)."""
    from . import v5
    R, _ = v5.apply(D, v5rules.PARAMS)
    p5 = v5rules.PARAMS['labels']
    c = v5_2rules.CHOSEN
    X = D.assign(_in=R.inform.astype(bool), _rk=R.rank_pos, _t=R.tenths, _eg=R.egap).sort_values(['season', 'element', 'g'])
    on = X[X._in].sort_values(['season', 'g', '_t', '_rk', 'element'], ascending=[True, True, False, True, True])
    must = set(on.groupby(['season', 'g']).head(5).index)
    B = X.pos.map(p5['B']).to_numpy()
    key = list(zip(X.season, X.element))
    ins, rk, t, eg = X._in.to_numpy(), X._rk.to_numpy(), X._t.to_numpy(), X._eg.to_numpy()
    mins3, pr, tin = X.mins_3.astype(float).to_numpy(), X.price_rise_3.astype(float).to_numpy(), X.tin_pct.astype(float).to_numpy()
    tr = c['trending']
    out, last, sell_left, closed = [], None, 0, False
    for j in range(len(X)):
        if j == 0 or key[j] != key[j - 1]:
            last, sell_left, closed = None, 0, False
        if ins[j]:
            out.append('Must have' if X.index[j] in must else 'Buy')
            last, sell_left, closed = j, 0, False
            continue
        if sell_left > 0:
            out.append('Sell'); sell_left -= 1; closed = closed or sell_left == 0
            continue
        if last is not None and 1 <= j - last <= p5['WINDOW'] and not closed:
            if eg[j] == eg[j] and eg[j] >= 10 * c['holdsell']['G'] - 1e-9:
                out.append('Sell'); sell_left = c['holdsell']['P'] - 1; closed = sell_left == 0
            else:
                out.append('Hold')
            continue
        prev = j > 0 and key[j] == key[j - 1]
        dem = (pr[j] > 0) or (prev and tin[j] == tin[j] and tin[j - 1] == tin[j - 1] and tin[j] > tin[j - 1])
        if prev and B[j] < rk[j] <= B[j] + tr['below'] and t[j] - t[j - 1] >= int(round(10 * tr['rise'])) and dem:
            out.append('Trending')
        elif rk[j] <= int(c['watch']['k'] * B[j] + 0.5):
            out.append('Watch')
        elif mins3[j] == 0 or t[j] <= int(round(10 * p5['DASH_LEVEL'])):
            out.append(v5_1rules.DASH)
        else:
            out.append('N')
    return pd.Series(out, index=X.index).reindex(D.index)


def main():
    A = v5_1.assemble()
    rows = v5_1.rows_of(A)
    base = v5rules.ladder(rows)
    l5 = np.array([b['label'] for b in base], dtype=object)
    l51 = np.array(v5_1rules.assign(rows, base, v5_1rules.CHOSEN), dtype=object)     # = every fold's nested choice
    l52 = np.array(v5_1rules.assign(rows, base, v5_2rules.CHOSEN), dtype=object)
    l1 = A.v1_label.to_numpy(dtype=object)
    E = A[A['eval'] & A.pts_next3.notna()]
    ev = A.index.isin(E.index)
    res = {'selection': 'nested leave-one-season-out over seasons already examined', 'caveat': CAVEAT}
    res['agreement'] = {'in_form_identical_to_v5': bool((np.isin(l52, GOOD) == np.isin(l5, GOOD)).all()),
                        'must_buy_hold_sell_equal_to_v5_1_share': float((l52 == l51)[ev & np.isin(l51, ['Must have', 'Buy', 'Hold', 'Sell'])].mean()),
                        'trending_watch_equal_to_v5_share': float((l52 == l5)[ev & np.isin(l5, ['Trending', 'Watch'])].mean()),
                        'rows_differing_from_v5_outside_must_buy_hold_sell': int(((l52 != l5) & ev & ~np.isin(l52, ['Must have', 'Buy', 'Hold', 'Sell'])
                                                                                  & ~np.isin(l5, ['Must have', 'Buy', 'Hold', 'Sell'])).sum())}
    ev52 = v5_1.evaluate(A, l52, l5, l1)
    res['vs_v5_v1'] = {k: (json.loads(json.dumps(v).replace('v5.1', 'v5.2')) if isinstance(v, dict) else v) for k, v in ev52.items()}
    # difference between v5.2's and v5's Hold-vs-Sell separation, two-way bootstrap on shared weights
    S = {'v5.2': pd.Series(l52, index=A.index), 'v5': pd.Series(l5, index=A.index)}
    pre = {k: (q_labels.future_in(A, L, GOOD, 3), v3.realized_gap(A, L), v3.recent(A, L, ('Buy', 'Must have', 'Hold'), 3)) for k, L in S.items()}
    diff = {}
    for meas in ('back', 'next3', 'gap'):
        P = {}
        for k, L in S.items():
            Le = L.loc[E.index]
            fut, gap, W = (x.loc[E.index] for x in pre[k])
            y = {'back': fut, 'next3': E.pts_next3, 'gap': gap}[meas]
            m = W if meas == 'gap' else pd.Series(True, index=E.index)
            for lab, tag in (('Hold', 'H'), ('Sell', 'S')):
                P[f'{tag}{k}'] = E[m & (Le == lab)].assign(_y=y).dropna(subset=['_y'])
        pts, reps = group_reps(P)
        sgn = -1 if meas == 'gap' else 1          # gap: Sell minus Hold; others: Hold minus Sell
        diff[meas] = contrast(pts, reps, lambda x, s=sgn: s * ((x['Hv5.2'] - x['Sv5.2']) - (x['Hv5'] - x['Sv5'])))
    res['hold_sell_separation_difference_v5_2_minus_v5'] = diff
    L52 = pd.Series(l52, index=A.index).loc[E.index]
    mh = E[L52 == 'Must have']
    nwk = E[['season', 'g']].drop_duplicates().shape[0]
    res['must_have_position_mix'] = {q: {'per_week': float((mh.pos == q).sum() / nwk),
                                         'share_of_weeks_with_one': float(mh[mh.pos == q][['season', 'g']].drop_duplicates().shape[0] / nwk)}
                                     for q in ('GKP', 'DEF', 'MID', 'FWD')}
    res['displayed_figures_nested'] = v5_1.figures(A, l52)
    fut = pre['v5.2'][0].loc[E.index]
    notin = ~L52.isin(GOOD)
    base_rates = {'Trending': float(fut[(L52 == 'Trending') & fut.notna()].mean()), 'Watch': float(fut[(L52 == 'Watch') & fut.notna()].mean()),
                  'N': float(fut[(L52 == 'N') & fut.notna()].mean()),
                  'all not-in-form regular starters': float(fut[notin & (E.starts_3 >= 2) & fut.notna()].mean())}
    base_rates['Trending multiple of not-in-form starters'] = base_rates['Trending'] / base_rates['all not-in-form regular starters']
    res['trending_absolute'] = {'p_enters_form_within_3': base_rates, 'recall': ev52['trending_recall']['means']['v5.1']}
    res['app_table'] = app_table(res)
    from .v4eval import clean
    with open(os.path.join(paths.TABLES, 'v5_2_nested.json'), 'w') as fh:
        json.dump(clean(res), fh, indent=1, ensure_ascii=False)
    return res


def app_table(res):
    v = res['vs_v5_v1']
    def row(label, measure, d, verdict):
        return {'label': label, 'measure': measure, 'v5.2': d['means']['v5.2'], 'v5': d['means']['v5'], 'v1': d['means']['v1'],
                'v5.2_minus_v5': d['v5.2 - v5'], 'v5.2_minus_v1': d['v5.2 - v1'], 'verdict_vs_v5': verdict, 'caveat': CAVEAT}
    hd = res['hold_sell_separation_difference_v5_2_minus_v5']
    t = [row('Must have', 'P(6+ next game)', v['must_p6_next_game'], 'no clear change'),
         row('Must have', 'next-game points', v['must_next_game_points'], 'improved'),
         row('Must have', 'next 3', v['must_next3'], 'improved'),
         row('Trending', 'conversion', v['trending_conversion'], 'unchanged (frozen v5 rule)'),
         row('Trending', 'recall', v['trending_recall'], 'unchanged (frozen v5 rule)')]
    for meas, nm in (('back', 'Hold minus Sell: P(back in form within 3)'), ('next3', 'Hold minus Sell: next 3'), ('gap', 'Sell minus Hold: replacement gap')):
        t.append({'label': 'Hold/Sell', 'measure': nm, 'v5.2_minus_v5': hd[meas], 'verdict_vs_v5': 'improved' if hd[meas]['lo'] > 0 else 'not distinguishable',
                  'caveat': CAVEAT})
    return t


def proposal(res):
    spec = {'name': 'FPL player ladder, rules v5.2', 'selection': res['selection'], 'caveat': CAVEAT,
            'composition': {'level and in-form list': 'v5, unchanged (byte-identical)', 'Must have': 'v5.1: the five in-form players with the highest level',
                            'Hold/Sell': 'v5.1: Sell when affordable in-form players of his position are expected to score 2+ more over the next three (shown one decision), else Hold',
                            'Trending': "frozen v5: within 4 places below his position's entry rank, expected points up 0.5+, price rising or transfers in rising",
                            'Watch': 'frozen v5: within 3.5 x the in-form quota of his position', 'N and –': 'v5'},
            'precedence_not_in_form': ['running Sell', 'Hold/Sell window (3 decisions after leaving form)', 'Trending', 'Watch', '–', 'N'],
            'chosen': v5_2rules.CHOSEN, 'must_have_position_mix': res['must_have_position_mix'],
            'displayed_figures_nested_held_out': res['displayed_figures_nested'], 'trending_absolute': res['trending_absolute'],
            'reference_implementation': 'ladderlab/v5_2rules.py'}
    with open(os.path.join(paths.OUT, 'proposal_v5_2.json'), 'w') as fh:
        json.dump(spec, fh, indent=1, ensure_ascii=False)

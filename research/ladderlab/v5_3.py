"""v5.3 figures on the seven seasons (chosen by leave-one-season-out over seasons already studied; effectively in-sample
for the chosen rule and likely somewhat optimistic; no untouched test exists), an independent pandas implementation, and
the app table."""
import json
import os

import numpy as np
import pandas as pd

from . import paths, q_labels, v3, v5_1, v5_3rules, v5rules
from .v3eval import contrast, group_reps

GOOD = ('Buy', 'Must have')
CAVEAT = ('chosen by leave-one-season-out over seven seasons already studied; effectively in-sample for the chosen rules and likely '
          'somewhat optimistic; no untouched test exists')
SELECTION = 'leave-one-season-out over seven seasons already studied (every fold chose the same rule; effectively in-sample)'


def labels_pandas(D):
    """Independent pandas implementation: v5's labels for in-form rows; v5.3 Hold/Sell; v5's Trending/Watch; '-'/N."""
    from . import v5
    R, _ = v5.apply(D, v5rules.PARAMS)
    p5 = v5rules.PARAMS['labels']
    X = D.assign(_l5=R.lab, _in=R.inform.astype(bool), _rk=R.rank_pos, _t=R.tenths, _eg=R.egap).sort_values(['season', 'element', 'g'])
    B = X.pos.map(p5['B']).to_numpy()
    key = list(zip(X.season, X.element))
    ins, rk, t, eg, l5 = X._in.to_numpy(), X._rk.to_numpy(), X._t.to_numpy(), X._eg.to_numpy(), X._l5.to_numpy()
    mins3, pr, tin = X.mins_3.astype(float).to_numpy(), X.price_rise_3.astype(float).to_numpy(), X.tin_pct.astype(float).to_numpy()
    T = p5['TREND']
    out, hbd, last, sell_left, closed = [], [], None, 0, False
    for j in range(len(X)):
        if j == 0 or key[j] != key[j - 1]:
            last, sell_left, closed = None, 0, False
        h = False
        if ins[j]:
            lab = l5[j]; last, sell_left, closed = j, 0, False
        elif sell_left > 0:
            lab = 'Sell'; sell_left -= 1; closed = closed or sell_left == 0
        elif last is not None and 1 <= j - last <= p5['WINDOW'] and not closed:
            if eg[j] == eg[j] and eg[j] >= 10 * v5_3rules.HOLD_SELL['G'] - 1e-9:
                lab = 'Sell'; sell_left = v5_3rules.HOLD_SELL['P'] - 1; closed = sell_left == 0
            else:
                lab, h = 'Hold', not (eg[j] == eg[j])
        else:
            prev = j > 0 and key[j] == key[j - 1]
            dem = (pr[j] > 0) or (prev and tin[j] == tin[j] and tin[j - 1] == tin[j - 1] and tin[j] > tin[j - 1])
            if prev and B[j] < rk[j] <= B[j] + T['below'] and t[j] - t[j - 1] >= int(round(10 * T['rise'])) and dem:
                lab = 'Trending'
            elif rk[j] <= int(p5['WATCH_K'] * B[j] + 0.5):
                lab = 'Watch'
            elif mins3[j] == 0 or t[j] <= int(round(10 * p5['DASH_LEVEL'])):
                lab = '–'
            else:
                lab = 'N'
        out.append(lab); hbd.append(h)
    return pd.DataFrame({'lab': out, 'hold_by_default': hbd}, index=X.index).reindex(D.index)


def main():
    A = v5_1.assemble()
    rows = v5_1.rows_of(A)
    ref = v5_3rules.ladder(rows)
    l53 = np.array([r['label'] for r in ref], dtype=object)
    l5 = np.array([r['v5_label'] for r in ref], dtype=object)
    l1 = A.v1_label.to_numpy(dtype=object)
    hbd = np.array([r['hold_by_default'] for r in ref])
    E = A[A['eval'] & A.pts_next3.notna()]
    ev = v5_1.evaluate(A, l53, l5, l1)
    res = {'selection': SELECTION, 'caveat': CAVEAT, 'adopted_tiers': ['Hold', 'Sell'],
           'unchanged_tiers': ['level', 'in-form list (Buy)', 'Must have (position slots)', 'Trending', 'Watch', 'N', '–']}
    res['identical_to_v5'] = {'in_form_and_must_have': bool(all((a == b) for a, b, r in zip(l53, l5, ref) if r['in_form']))}
    res['all'] = json.loads(json.dumps(ev).replace('v5.1', 'v5.3'))
    S = {'v5.3': pd.Series(l53, index=A.index), 'v5': pd.Series(l5, index=A.index)}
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
        sgn = -1 if meas == 'gap' else 1
        diff[meas] = contrast(pts, reps, lambda x, s=sgn: s * ((x['Hv5.3'] - x['Sv5.3']) - (x['Hv5'] - x['Sv5'])))
    res['separation_difference_v5_3_minus_v5'] = diff
    fut = pre['v5.3'][0]
    L = S['v5.3']
    res['separation_by_season'] = {s: {'back': float(fut[(L == 'Hold') & (A.season == s) & A.index.isin(E.index)].mean() -
                                                     fut[(L == 'Sell') & (A.season == s) & A.index.isin(E.index)].mean()),
                                       'next3': float(E.pts_next3[(L.loc[E.index] == 'Hold') & (E.season == s)].mean() -
                                                      E.pts_next3[(L.loc[E.index] == 'Sell') & (E.season == s)].mean())} for s in v5_1.SEASONS}
    H = pd.Series(hbd, index=A.index).loc[E.index]
    split = {}
    for nm, m in (('Hold with a computed gap', (L.loc[E.index] == 'Hold') & ~H), ('Hold by default (no affordable in-form player)', (L.loc[E.index] == 'Hold') & H),
                  ('Sell', L.loc[E.index] == 'Sell')):
        d = E[m]
        split[nm] = {'player_weeks': int(len(d)), 'share_of_holds': float(len(d) / max(((L.loc[E.index] == 'Hold')).sum(), 1)) if nm != 'Sell' else None,
                     'p_back_in_form_within_3': float(fut.loc[d.index].mean()), 'next3_mean': float(d.pts_next3.mean()),
                     'p_6plus_next_game': float(d.high1.mean()), 'p_at_least_one_6plus_next3': float(d.high3.mean())}
    res['hold_split'] = split
    res['displayed_figures'] = v5_1.figures(A, l53)
    res['per_week'] = {'v5.3': ev['per_week']['v5.1'], 'v5': ev['per_week']['v5']}
    res['notes'] = ['P(back in form within 3) partly reflects level persistence (it is computed from the same level that defines the labels); '
                    'own next-3 points and the realised replacement gap are outcome-based',
                    'not claimed: an improvement of the replacement gap over v5; "a Hold is twice as likely to be back" as a general property',
                    'the expected-gap profile is not monotone above 4 points (a small cell of about 35 rows)']
    res['app_table'] = app_table(res)
    from .v4eval import clean
    with open(os.path.join(paths.TABLES, 'v5_3_result.json'), 'w') as fh:
        json.dump(clean(res), fh, indent=1, ensure_ascii=False)
    return res, A, ref


def app_table(res):
    a, d = res['all'], res['separation_difference_v5_3_minus_v5']
    def row(lbl, meas, x, verdict):
        return {'label': lbl, 'measure': meas, 'v5.3': x['means']['v5.3'], 'v5': x['means']['v5'], 'v1': x['means']['v1'],
                'v5.3_minus_v5': x['v5.3 - v5'], 'v5.3_minus_v1': x['v5.3 - v1'], 'verdict': verdict, 'caveat': CAVEAT}
    t = [row('Must have', 'P(6+ next game)', a['must_p6_next_game'], 'unchanged from v5 (same rule)'),
         row('Must have', 'next 3', a['must_next3'], 'unchanged from v5 (same rule)'),
         row('Trending', 'conversion', a['trending_conversion'], 'v5 rule; slightly fewer flags because the Hold window stays open more often'),
         row('Trending', 'recall', a['trending_recall'], 'v5 rule; slightly lower recall for the same reason')]
    for meas, nm, verdict in (('back', 'Hold minus Sell: P(back in form within 3), difference from v5', 'separation better than v5 (partly definitional)'),
                              ('next3', 'Hold minus Sell: own next 3, difference from v5', 'separation better than v5 (outcome-based)'),
                              ('gap', 'Sell minus Hold: realised replacement gap, difference from v5', 'not distinguishable from v5')):
        t.append({'label': 'Hold/Sell', 'measure': nm, 'v5.3_minus_v5': d[meas], 'verdict': verdict, 'caveat': CAVEAT})
    return t


def proposal(res):
    spec = {'name': 'FPL player ladder, rules v5.3 (the app\'s rule set)', 'selection': res['selection'], 'caveat': CAVEAT,
            'adopted_tiers': res['adopted_tiers'], 'unchanged_tiers': res['unchanged_tiers'],
            'base': 'frozen v5: outputs/proposal_v5.json, ladderlab/v5rules.py (sha256 155f4816..., a7b70e0a...)',
            'hold_sell': {'window': 'the 3 decisions after leaving the in-form list',
                          'sell': ('the affordable in-form players of his position that gameweek (price <= his + 0.5m) are expected to score '
                                   '2+ more over the next three on average; shown one decision, then the window closes'),
                          'hold': 'otherwise; with no affordable in-form player the Hold is by default (flag hold_by_default)',
                          'per_row_outputs': ['label', 'weeks_since_form', 'sell_gap_expected', 'replacement_pool_size', 'hold_by_default', 'reason']},
            'precedence_not_in_form': ['running Sell', 'Hold/Sell window', 'Trending', 'Watch', '–', 'N'],
            'ruled_out_override': 'an app concern', 'displayed_figures': res['displayed_figures'], 'hold_split': res['hold_split'],
            'notes': res['notes'], 'reference_implementation': 'ladderlab/v5_3rules.py'}
    with open(os.path.join(paths.OUT, 'proposal_v5_3.json'), 'w') as fh:
        json.dump(spec, fh, indent=1, ensure_ascii=False)

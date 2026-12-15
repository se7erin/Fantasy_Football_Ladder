"""Post-hoc DESCRIPTION of rules v5 after its one fresh evaluation (nothing here is judged or changes any verdict).
Reads the fresh decision rows already on disk and the frozen rules (ladderlab/v5rules.PARAMS); never re-runs the
evaluation.  Writes outputs/tables/v5_label_figures_fresh.json (same shape as the proposal's label figures, for the app),
outputs/tables/v5_pooled_exploratory.json and outputs/tables/v5_posthoc.json."""
import json
import os

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

from . import build, common, paths, v2, v3, v4eval, v5, v5eval, v5rules
from .v3eval import contrast, group_reps

LABELS = ['Must have', 'Buy', 'Trending', 'Watch', 'Hold', 'Sell', 'N', '–']


def label_figures(E, lab):
    le = lab.loc[E.index]
    wk = E[['season', 'g']].drop_duplicates().set_index(['season', 'g']).index
    out = {}
    for L in LABELS:
        d = E[le == L]
        out[L] = {'player_weeks': int(len(d)), 'per_week': float(d.groupby(['season', 'g']).size().reindex(wk, fill_value=0).mean()),
                  'next3_mean': float(d.pts_next3.mean()), 'p_at_least_one_6plus_next3': float(d.high3.mean()),
                  'p_6plus_next_game': float(d.high1.mean()), 'lift_next_game_vs_position': float(d.high1.mean() / d.pos_rate_high1.mean())}
    return out


def main():
    P = v5rules.PARAMS
    F = common.prep(build.load_fresh(v5eval.confirm_frozen))
    R, _ = v5.apply(F, P)
    E = F[F['eval'] & F.pts_next3.notna()]
    A = E[E.starts_3 >= 2]
    lv = R.level
    v1 = v2.v1_labels(F)
    res = {'note': 'post-hoc description of the fresh seasons, not judged'}
    res['calibration_by_position_starters'] = {q: {'predicted': float(lv.loc[A.index][A.pos == q].mean()), 'realised': float(A.pts_next3[A.pos == q].mean()),
                                                   'rows': int((A.pos == q).sum())} for q in ('GKP', 'DEF', 'MID', 'FWD')}
    le = R.lab.loc[E.index]
    res['calibration_by_label'] = {L: {'predicted': float(lv.loc[E.index][le == L].mean()), 'realised': float(E.pts_next3[le == L].mean())}
                                   for L in LABELS if (le == L).any()}
    mae, base = float((A.pts_next3 - lv.loc[A.index]).abs().mean()), None
    Dd = common.load()
    tab = v4eval.baseline_table(Dd[Dd.season.isin(v5.v4search.DEV_PAIR) & Dd['eval'] & Dd.pts_next3.notna()])
    base = float((A.pts_next3 - v4eval.baseline_pred(A, tab)).abs().mean())
    res['mae'] = {'v5': mae, 'baseline': base, 'relative_gain': 1 - mae / base}
    res['trending'] = {s: dict(zip(('v5_conversion', 'v5_recall'), v3.trend_metrics(F, R.lab, s))) |
                       dict(zip(('v1_conversion', 'v1_recall'), v3.trend_metrics(F, v1, s))) for s in paths.FRESH_SEASONS}
    # form: level alone vs level + b x form, b = the development estimate (mean of the two directions' slopes)
    with open(os.path.join(paths.TABLES, 'v5_gate.json')) as fh:
        fg = json.load(fh)['form']
    b = float(np.mean([v['slope_on_residual'] for v in fg.values()]))
    fm = R.form.loc[A.index]
    ok = fm.notna()
    res['form'] = {'slope_from_development': b, 'rho_level': float(spearmanr(lv.loc[A.index][ok], A.pts_next3[ok])[0]),
                   'rho_level_plus_form': float(spearmanr((lv.loc[A.index] + b * fm)[ok], A.pts_next3[ok])[0])}
    G = A.assign(_y=A.pts_next3 - lv.loc[A.index])
    cat = R.form_cat.loc[A.index]
    pts, reps = group_reps({'hot': G[cat == 'hot'], 'exp': G[cat == 'as expected']})
    res['form']['hot_minus_as_expected_residual'] = contrast(pts, reps, lambda x: x['hot'] - x['exp'])
    res['must_have_mean_price'] = {'v5': float(E.price[le == 'Must have'].mean()), 'v1': float(E.price[v1.loc[E.index] == 'Must have'].mean())}
    figs = label_figures(E, R.lab)
    with open(os.path.join(paths.TABLES, 'v5_label_figures_fresh.json'), 'w') as fh:
        json.dump(v4eval.clean({'by_label': figs, 'note': 'fresh seasons 2022-23 (GW21 on) + 2023-24, frozen rules v5'}), fh, indent=1, ensure_ascii=False)
    # exploratory: the Buy-list difference with the frozen rules over four seasons (two of them in-sample for the card)
    D = Dd[Dd.season.isin(v5.v4search.DEV_PAIR)]
    rows, per = [], {}
    for X in (F, D):
        RX, _ = v5.apply(X, P)
        EX = X[X['eval'] & X.pts_next3.notna()]
        sets = {'v1': {'lab': v2.v1_labels(X), 'key': X.s3.astype(float)}, 'v4': {'lab': RX.lab, 'level': RX.level, 'key': RX.level}}
        for s in sorted(EX.season.unique()):
            per[s] = v4eval.same_size(EX[EX.season == s], sets['v1']['lab'], sets['v1']['key'], sets['v4']['lab'], sets['v4']['key'])['pts_next3']
        rows.append((EX, sets))
    allE = pd.concat([r[0] for r in rows])
    lab_a = pd.concat([r[1]['v1']['lab'].loc[r[0].index] for r in rows])
    key_a = pd.concat([r[1]['v1']['key'].loc[r[0].index] for r in rows])
    lab_b = pd.concat([r[1]['v4']['lab'].loc[r[0].index] for r in rows])
    key_b = pd.concat([r[1]['v4']['key'].loc[r[0].index] for r in rows])
    allE = allE.reset_index(drop=True)
    for s_ in (lab_a, key_a, lab_b, key_b):
        s_.index = allE.index
    pooled = v4eval.same_size(allE, lab_a, key_a, lab_b, key_b)['pts_next3']
    expl = {'pooled_four_seasons': pooled, 'per_season': per,
            'caveats': ['in-sample for the card on 2024-25 and 2025-26', 'pooling decided after the fresh result', 'exploratory, not confirmatory']}
    with open(os.path.join(paths.TABLES, 'v5_pooled_exploratory.json'), 'w') as fh:
        json.dump(v4eval.clean(expl), fh, indent=1)
    res['pooled_exploratory'] = expl
    with open(os.path.join(paths.TABLES, 'v5_posthoc.json'), 'w') as fh:
        json.dump(v4eval.clean(res), fh, indent=1, ensure_ascii=False)
    return res

"""Evaluate the revised v2 against v1 on the refined criteria (outputs/preregistration_v2.json).

Outputs (outputs/tables/): v21_criteria.json (all metrics, pass/fail per season, burn status), v21_gaps.csv (replacement
gaps, every variant), v21_label_table.csv (per label: price-adjusted and raw next 3, at least one 6+ in next 3, next-game
probability and lift), v21_price_mix.csv, v21_level.csv (level buckets and per-label level distribution)."""
import json
import os

import numpy as np
import pandas as pd

from . import boot, common, criteria2, paths, v2, v2eval, v2rules

DEV, H1, H2 = paths.DEV, paths.HOLD1, paths.HOLD2
B = int(os.environ.get('LADDER_BOOT', boot.B_DEFAULT))
# per refined criterion: was a closely related v2 number already read on this holdout before preregistration_v2.json?
BURNED = {1: True, 2: True, 3: True, 4: True, 5: True, 6: True, 7: True, 8: True, 9: True}   # 6 and 9: not fresh either (independent review, round 3)


def setup():
    D = common.load().sort_values(['season', 'element', 'g']).reset_index(drop=True)
    lab1 = v2.v1_labels(D)
    lab2, st2, run2, C = v2.labels(D)
    level = C.score.astype(float)
    maps = {'v1': criteria2.label_score_band(D, lab1, DEV), 'v2': criteria2.label_score_band(D, lab2, DEV)}
    return D, lab1, lab2, run2, C, level, maps


def evaluate(ctx, season, b=B):
    D, lab1, lab2, run2, C, level, maps = ctx
    m1 = criteria2.season_metrics2(D, lab1, level, season, maps['v1'], B=b)
    m2 = criteria2.season_metrics2(D, lab2, level, season, maps['v2'], B=b)
    ss = criteria2.same_size_lists2(D, lab1, D.s3.astype(float), lab2, level, season, B=b)
    g1rows, g1 = criteria2.replacement_gaps(D, lab1, level, season, B=b)
    g2rows, g2 = criteria2.replacement_gaps(D, lab2, level, season, B=b)
    vd = criteria2.verdicts2(m1, m2, ss, g1, g2)
    return {'season': season, 'v1': m1, 'v2': m2, 'same_size': ss, 'gaps_v1': g1.to_dict('records'),
            'gaps_v2': g2.to_dict('records'), 'verdicts': vd}


def persistence(ctx, b=B):
    """Does the replacement gap persist after a Sell?  v2 ex-Sells 1-3 gameweeks later (not back in form), against the
    replacement set of that later week (the decision for Sell's length was taken on 2024-25)."""
    D, lab1, lab2, run2, C, level, maps = ctx
    out = []
    for j in (1, 2, 3):
        was = ((lab2.groupby([D.season, D.element]).shift(j) == 'Sell') & (D.g - D.groupby(['season', 'element']).g.shift(j) == j))
        tmp = lab2.copy().astype(object)
        tmp[was & ~lab2.isin(['Buy', 'Must have'])] = 'exSell'
        for s in (DEV, H1, H2):
            _, S = criteria2.replacement_gaps(D, tmp, level, s, labels=('exSell',), deltas=(0.5,), B=b)
            for r in S.to_dict('records'):
                out.append(dict(r, weeks_after_sell=j))
    return pd.DataFrame(out)


def display_table(ctx):
    """What v2 would show next to each label: next-3 first (mean points, chance of at least one 6+), price-adjusted next 3,
    and the next game as a secondary figure (chance of 6+ and lift over the typical player of his position).  Past
    seasons = 2024-25 + 2025-26 pooled (gameweek 6 on); 2026-27 observed beside it."""
    D, lab1, lab2 = ctx[0], ctx[1], ctx[2]
    E = D[D['eval'] & D.pts_next3.notna()].assign(lab=lab2)
    rows = []
    for L, G in E.groupby('lab'):
        for nm, X in (('past', G[G.season.isin([DEV, H1])]), ('2026-27', G[G.season == H2])):
            if X.empty:
                continue
            rows.append({'label': L, 'sample': nm, 'player_weeks': len(X), 'next3': X.pts_next3.mean(),
                         'p_high3': X.high3.mean(), 'band3': X.adj_band3.mean(), 'p_high1': X.high1.mean(),
                         'lift_high1': X.high1.mean() / X.pos_rate_high1.mean() if X.pos_rate_high1.mean() > 0 else np.nan,
                         'share_under_6_5': (X.price < 6.5).mean()})
    return pd.DataFrame(rows)


def examples(ctx, names=v2eval.EXAMPLES):
    """Week-by-week v1 and v2 labels this season with the reason the app would show (v2 = the revised rules)."""
    D, lab1, lab2, run2, C, level, maps = ctx
    S = D[D.season == H2]
    out = {}
    for nm in names:
        P = S[S.player == nm]
        if P.empty:
            continue
        rows = []
        for i, r in P.iterrows():
            res = {'label': lab2[i], 'run': int(run2[i]), 'score': int(C.score[i]),
                   'components': {k: int(C.loc[i, k]) for k in v2rules.COMPONENTS}}
            rows.append({'gw': int(r.g), 'v1': lab1[i], 'v1_last3': f'{int(r.k2)}, {int(r.k1)}, {int(r.boxes)}', 'v2': lab2[i],
                         'level': int(C.score[i]), 'v2_why': v2rules.why(res), 'pts_3': round(float(r.pts_3), 2),
                         'returns_3': int(r.returns_3), 'xgi_3': round(float(r.xgi_3), 2), 'price': float(r.price),
                         'pts_next1': None if pd.isna(r.pts_next1) else float(r.pts_next1),
                         'pts_next3': None if pd.isna(r.pts_next3) else float(r.pts_next3)})
        out[nm] = {'pos': P.pos.iloc[0], 'rows': rows}
    return out


def counts_by_week(ctx):
    """Label counts per gameweek for v1 and the revised v2 (every decision row; players without a row are not counted)."""
    D, lab1, lab2 = ctx[0], ctx[1], ctx[2]
    rows = []
    for nm, lab in (('v1', lab1), ('v2', lab2)):
        for s in paths.SEASONS:
            S = D[D.season == s]
            c = S.assign(_l=lab.loc[S.index]).groupby(['g', '_l']).size().unstack(fill_value=0)
            for g, r in c.iterrows():
                rows.append({'rules': nm, 'season': s, 'g': int(g), **{L: int(r.get(L, 0)) for L in criteria2.ORDER_A + criteria2.ORDER_B}})
    return pd.DataFrame(rows)


def main():
    paths.ensure(paths.TABLES)
    ctx = setup()
    counts_by_week(ctx).to_csv(os.path.join(paths.TABLES, 'v21_counts_by_week.csv'), index=False)
    with open(os.path.join(paths.TABLES, 'v21_examples.json'), 'w') as fh:
        json.dump(examples(ctx), fh, indent=1, default=v2eval._jd)
    persistence(ctx).to_csv(os.path.join(paths.TABLES, 'v21_sell_persistence.csv'), index=False, float_format='%.4f')
    display_table(ctx).to_csv(os.path.join(paths.TABLES, 'v21_display.csv'), index=False, float_format='%.4f')
    res = {s: evaluate(ctx, s) for s in (DEV, H1, H2)}
    for s in (H1, H2):
        print(s, {k: v['pass'] for k, v in res[s]['verdicts'].items()}, flush=True)
    out = {'preregistration': 'outputs/preregistration_v2.json', 'params': v2rules.PARAMS,
           'burned_on_holdouts': {str(k): v for k, v in BURNED.items()}, 'results': res}
    with open(os.path.join(paths.TABLES, 'v21_criteria.json'), 'w') as fh:
        json.dump(out, fh, indent=1, default=v2eval._jd)
    gaps = []
    for s, r in res.items():
        for nm in ('v1', 'v2'):
            for g in r[f'gaps_{nm}']:
                gaps.append(dict(g, rules=nm))
    pd.DataFrame(gaps).to_csv(os.path.join(paths.TABLES, 'v21_gaps.csv'), index=False, float_format='%.4f')
    lt, pm, lv = [], [], []
    for s, r in res.items():
        for nm in ('v1', 'v2'):
            m = r[nm]
            for key in ('band3', 'next3', 'p_high3', 'excess_high3', 'p_high1', 'next1', 'band1', 'band5', 'next5'):
                for L, x in m[key].items():
                    lt.append({'season': s, 'rules': nm, 'label': L, 'metric': key, **x})
            for L, x in m['lift_high1'].items():
                lt.append({'season': s, 'rules': nm, 'label': L, 'metric': 'lift_high1', 'mean': x})
            for L, x in m['price_mix'].items():
                pm.append({'season': s, 'rules': nm, 'label': L, **x})
            for L, x in m['level_dist'].items():
                lv.append({'season': s, 'rules': nm, 'label': L, 'kind': 'level quantiles', **{str(k): v for k, v in x.items()}})
        for bk, x in r['v2']['level_buckets'].items():
            lv.append({'season': s, 'rules': 'v2', 'label': f'level {bk}', 'kind': 'bucket', **x})
    pd.DataFrame(lt).to_csv(os.path.join(paths.TABLES, 'v21_label_table.csv'), index=False, float_format='%.4f')
    pd.DataFrame(pm).to_csv(os.path.join(paths.TABLES, 'v21_price_mix.csv'), index=False, float_format='%.4f')
    pd.DataFrame(lv).to_csv(os.path.join(paths.TABLES, 'v21_level.csv'), index=False, float_format='%.4f')
    return out


if __name__ == '__main__':
    main()

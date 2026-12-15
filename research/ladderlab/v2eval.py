"""Evaluate rules v2 against v1 on the pre-registered criteria (outputs/preregistration.json), season by season.

The primary holdout 2025-26 is evaluated first; 2026-27 GW1-12 second.  Outputs (outputs/tables/):
  v2_criteria.json          every criterion metric and the pass/fail per season, plus sensitivity to the thresholds
  v2_label_table.csv        P(HIGH), P(GOOD), mean next-1/3/5 per label for v1 and v2, with CIs
  v2_counts_by_week.csv     label counts per week for v1 and v2
  v2_run_length.csv         form-run survival and outcomes by run length (v1 and v2)
  v2_display_probability.csv the probabilities v2 would show (past seasons 2024-25 + 2025-26), 2026-27 observed beside
  v2_examples.json          week-by-week v1 and v2 labels with the reason for five players this season
"""
import json
import os

import numpy as np
import pandas as pd

from . import boot, ceiling, common, criteria, paths, v2, v2rules

DEV, H1, H2 = paths.DEV, paths.HOLD1, paths.HOLD2
B = int(os.environ.get('LADDER_BOOT', boot.B_DEFAULT))
EXAMPLES = ('Evanilson', 'Haaland', 'Palmer', 'Gabriel', 'Pickford')


def _jd(o):
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating,)):
        return None if np.isnan(o) else float(o)
    if isinstance(o, (np.bool_,)):
        return bool(o)
    if isinstance(o, float) and np.isnan(o):
        return None
    return str(o)


def setup(high=6, good=5):
    D = common.load().sort_values(['season', 'element', 'g']).reset_index(drop=True)
    D = criteria.add_outcomes(D, high=high, good=good)
    lab1 = v2.v1_labels(D)
    lab2, st2, run2, C = v2.labels(D, v2rules.V2_0)      # the first v2, as evaluated under the first criteria
    models, _ = ceiling.fit_models(D)
    ridge = pd.Series(ceiling.predict(models, D)['ridge'], index=D.index)
    maps = {'v1': criteria.label_score_map(D, lab1, DEV), 'v2': criteria.label_score_map(D, lab2, DEV)}
    return D, lab1, lab2, st2, run2, C, ridge, maps


def evaluate_season(ctx, season, b=B):
    D, lab1, lab2, st2, run2, C, ridge, maps = ctx
    m1 = criteria.season_metrics(D, lab1, D.s3, season, maps['v1'], ridge, B=b)
    m2 = criteria.season_metrics(D, lab2, C.score, season, maps['v2'], ridge, B=b)
    ss = criteria.same_size_lists(D, lab1, D.s3, lab2, C.score, season, B=b)
    vd = criteria.verdicts(m1, m2, ss)
    return {'season': season, 'v1': m1, 'v2': m2, 'same_size': ss, 'verdicts': vd}


def sensitivity(season, b=200):
    out = {}
    for high, good in ((5, 4), (7, 6), (6, 4), (6, 6), (5, 5), (7, 5)):
        ctx = setup(high, good)
        r = evaluate_season(ctx, season, b)
        out[f'HIGH>={high}, GOOD>={good}'] = {k: v['pass'] for k, v in r['verdicts'].items()}
    return out


def label_table(ctx, b=B):
    D, lab1, lab2 = ctx[0], ctx[1], ctx[2]
    rows = []
    for nm, lab in (('v1', lab1), ('v2', lab2)):
        for s in paths.SEASONS:
            E = D[(D.season == s) & D['eval'] & D.pts_next1.notna()]
            for y, key in (('HIGH', 'p_high'), ('GOOD', 'p_good'), ('pts_next1', 'next1'), ('pts_next3', 'next3'),
                           ('pts_next5', 'next5'), ('adj_band3', 'band3')):
                Ey = E[E[y].notna()]
                t = boot.group_means(Ey.assign(_l=lab.loc[Ey.index]), y, '_l', B=b)
                for r in t.to_dict('records'):
                    rows.append({'rules': nm, 'season': s, 'label': r['group'], 'metric': key, 'n': r['n'],
                                 'players': r['players'], 'mean': r['mean'], 'lo': r['lo'], 'hi': r['hi']})
    return pd.DataFrame(rows)


def counts_by_week(ctx):
    D, lab1, lab2 = ctx[0], ctx[1], ctx[2]
    rows = []
    for nm, lab in (('v1', lab1), ('v2', lab2)):
        for s in paths.SEASONS:
            S = D[D.season == s]
            c = S.assign(_l=lab.loc[S.index]).groupby(['g', '_l']).size().unstack(fill_value=0)
            for g, r in c.iterrows():
                rows.append({'rules': nm, 'season': s, 'g': int(g), **{L: int(r.get(L, 0)) for L in criteria.ALL_LABELS}})
    return pd.DataFrame(rows)


def run_length(ctx, b=B):
    """Does the length of a form run change the chance of continuing?  For every row in good form: run length r
    (consecutive gameweeks in Buy/Must have), P(still in good form next gameweek), P(GOOD), P(HIGH), mean next-3."""
    D, lab1, lab2 = ctx[0], ctx[1], ctx[2]
    rows = []
    for nm, lab in (('v1', lab1), ('v2', lab2)):
        on = lab.isin(criteria.GOOD_FORM)
        t = D[['season', 'element', 'g']].assign(on=on.to_numpy())
        grp = t.groupby(['season', 'element'])
        prev_on = grp.on.shift(1).fillna(False).astype(bool) & (grp.g.shift(1) == t.g - 1)
        run = np.zeros(len(t), int)
        r = 0
        for j, (o, p_, new) in enumerate(zip(t.on.to_numpy(), prev_on.to_numpy(),
                                             (t.element != t.element.shift(1)).to_numpy() | (t.season != t.season.shift(1)).to_numpy())):
            r = (r + 1 if (p_ and not new) else 1) if o else 0
            run[j] = r
        nxt_on = grp.on.shift(-1)
        nxt_ok = grp.g.shift(-1) == t.g + 1
        cont = pd.Series(np.where(nxt_ok, nxt_on.fillna(False).astype(float), np.nan), index=D.index)
        for s in paths.SEASONS:
            m = (D.season == s) & D['eval'] & D.pts_next1.notna() & (run > 0)
            E = D[m].assign(rb=np.minimum(run[m.to_numpy()], 5), cont=cont[m])
            for rb, G in E.groupby('rb'):
                rec = {'rules': nm, 'season': s, 'run_length': ('5+' if rb == 5 else str(rb)), 'n': len(G),
                       'players': int(G.pid.nunique())}
                for y, key in (('cont', 'p_continue'), ('GOOD', 'p_good'), ('HIGH', 'p_high'), ('pts_next3', 'next3')):
                    Gy = G[G[y].notna()]
                    rr = boot.mean_ci(Gy, y, np.ones(len(Gy), bool), B=b) if len(Gy) else {'mean': np.nan, 'lo': np.nan, 'hi': np.nan}
                    rec.update({key: rr['mean'], key + '_lo': rr['lo'], key + '_hi': rr['hi']})
                rows.append(rec)
    return pd.DataFrame(rows)


def display_probability(ctx):
    """The probability v2 would show next to each label: frequencies on the two past seasons (2024-25 + 2025-26) by
    label, and by run-length bucket for Buy/Must have; 2026-27 observed beside it as a calibration check."""
    D, lab2, run2 = ctx[0], ctx[2], ctx[4]
    rows = []
    E = D[D['eval'] & D.pts_next1.notna()].assign(lab=lab2, rb=run2.map(v2rules.run_bucket))
    for key_cols in (['lab'], ['lab', 'rb']):
        for keys, G in E.groupby(key_cols):
            keys = keys if isinstance(keys, tuple) else (keys,)
            if len(key_cols) == 2 and keys[0] not in ('Buy', 'Must have'):
                continue
            past = G[G.season.isin([DEV, H1])]
            cur = G[G.season == H2]
            rows.append({'label': keys[0], 'run_bucket': keys[1] if len(keys) > 1 else 'all',
                         'past_n': len(past), 'past_p_high': past.HIGH.mean(), 'past_p_good': past.GOOD.mean(),
                         'past_next1': past.pts_next1.mean(),
                         '2026_27_n': len(cur), '2026_27_p_high': cur.HIGH.mean() if len(cur) else np.nan,
                         '2026_27_p_good': cur.GOOD.mean() if len(cur) else np.nan})
    return pd.DataFrame(rows)


def examples(ctx, names=EXAMPLES):
    D, lab1, lab2, st2, run2, C = ctx[:6]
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
            rows.append({'gw': int(r.g), 'decision_gw': int(r.g) + 1, 'v1': lab1[i], 'v1_boxes': int(r.boxes),
                         'v1_last3': f'{int(r.k2)}, {int(r.k1)}, {int(r.boxes)}', 'v2': lab2[i], 'v2_score': int(C.score[i]),
                         'v2_why': v2rules.why(res), 'pts_3': round(float(r.pts_3), 2), 'returns_3': int(r.returns_3),
                         'xgi_3': round(float(r.xgi_3), 2), 'ppg_season': round(float(r.ppg_season), 2),
                         'price': float(r.price), 'pts_next1': None if pd.isna(r.pts_next1) else float(r.pts_next1)})
        out[nm] = {'pos': P.pos.iloc[0], 'team_id': int(P.team_g.iloc[-1]), 'rows': rows}
    return out


def main(seasons=(H1, H2)):
    paths.ensure(paths.TABLES)
    ctx = setup()
    res = {}
    for s in seasons:
        res[s] = evaluate_season(ctx, s)
        print(s, {k: v['pass'] for k, v in res[s]['verdicts'].items()}, flush=True)
    res[DEV] = evaluate_season(ctx, DEV)
    out = {'preregistration': 'outputs/preregistration.json', 'results': res,
           'params': v2rules.V2_0, 'sensitivity': {s: sensitivity(s) for s in seasons}}
    with open(os.path.join(paths.TABLES, 'v2_criteria.json'), 'w') as fh:
        json.dump(out, fh, indent=1, default=_jd)
    label_table(ctx).to_csv(os.path.join(paths.TABLES, 'v2_label_table.csv'), index=False, float_format='%.4f')
    counts_by_week(ctx).to_csv(os.path.join(paths.TABLES, 'v2_counts_by_week.csv'), index=False)
    run_length(ctx).to_csv(os.path.join(paths.TABLES, 'v2_run_length.csv'), index=False, float_format='%.4f')
    dp = display_probability(ctx)
    dp.to_csv(os.path.join(paths.TABLES, 'v2_display_probability.csv'), index=False, float_format='%.4f')
    with open(os.path.join(paths.TABLES, 'v2_examples.json'), 'w') as fh:
        json.dump(examples(ctx), fh, indent=1, default=_jd)
    return out, ctx


if __name__ == '__main__':
    main()

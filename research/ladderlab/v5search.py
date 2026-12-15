"""Rules v5 search on the development seasons and the gate (fixed by the coordinator before v5 was run).

Same inputs, shrinkage and component selection as v4 (ladderlab/v4search).  New:
 level     banded card with 4, 5, 6 or 8 bands, or a linear ridge card (contributions w x (value - centre));
           choice: best mean leave-one-season-out actionable Spearman with raw next 3 among models whose decile
           calibration slope is 0.75-1.25 in both directions (ties to 0.001: the linear card, then fewer bands)
 tiers     Buy-list quotas per position: squad shapes x totals 12, 15, 18; Must have = best in-form DEF, MID, FWD (and
           GKP in the 'with GKP' variant) then the highest level above the position's typical starter, 5 in all.
           Admissible if, on the pooled leave-one-season-out labels of each test season, Buy + Must have averages 10-20
           and DEF, MID and FWD each have a Must have in >= 80% of weeks; choice: best worse-direction mean over
           positions of the same-size Buy-list difference with v1 (raw next 3) - a per-position objective, so the
           search is not pulled toward attackers
 Trending  27 rules (within 1, 2 or 4 places below the position's entry rank; level up >= 0.5, 1 or 2; demand none /
           price / price or transfers); admissible at 0.3-4 a week both directions; best worse-direction F1
 Sell      stay band H in 0, 1, 2 places x GAP 0-3 x SELL_WEEKS 1-2, judged on the POOLED intervals as the guardrails:
           Sell lag minus v1 upper bound < 1 week and Sell gap minus kept lower bound > 0; lowest pooled 'sold then
           scored' wins (ties: smaller H, smaller GAP)
 form      display only: points over the last 3 minus the level 3 decisions earlier; tested out of sample (does it add
           to the level?) in both directions
"""
import itertools
import json
import os

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

from . import common, paths, v2, v3, v4eval, v4search as V4, v5, v5eval
from .v3eval import group_reps, contrast, sell_events

DEV_PAIR = V4.DEV_PAIR
POS = V4.POS
Y = 'pts_next3'
QSETS = {**V4.QSETS, 8: (0.1, 0.2, 0.35, 0.5, 0.65, 0.8, 0.9, 0.97)}
SHAPES = {'squad 2-5-5-3': (2, 5, 5, 3), 'outfield 1-5-6-3': (1, 5, 6, 3), 'attack 1-4-6-4': (1, 4, 6, 4)}
TOTALS = (12, 15, 18)
MUST_VARIANTS = {'DEF, MID, FWD slots': ['DEF', 'MID', 'FWD'], 'all four slots': ['GKP', 'DEF', 'MID', 'FWD']}


def quotas(shape, total):
    s = np.array(SHAPES[shape], float)
    q = np.maximum(1, np.floor(s / s.sum() * total + 0.5)).astype(int)
    return {p: int(v) for p, v in zip(POS, q)}


def model_fit(T, comps, med, kind, nb=None):
    if kind == 'linear':
        return {'kind': 'linear', 'card': v5.fit_linear(T, comps)}
    added = nb not in V4.QSETS
    if added:
        V4.QSETS[nb] = QSETS[nb]               # v4's card code reads its band sets from V4.QSETS; restored below
    try:
        card = V4.fit_card(T, comps, med, nb)
    finally:
        if added:
            V4.QSETS.pop(nb)
    return {'kind': 'banded', 'bands': nb, 'card': card, 'fill': med}


def calibrate_watch_dash(D, rows, tenths, B, inform, v1lab):
    rk = v5.ranks_within(D, tenths)
    rkS = pd.Series(rk, index=D.index).loc[rows.index]
    inf = pd.Series(inform, index=D.index).loc[rows.index]
    Bq = rows.pos.map(B).astype(int)
    v1w = v3.per_week(rows, v1lab, ['Watch'])
    best = None
    for k in (1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 5.0, 6.0):
        depth = (k * Bq + 0.5).astype(int)
        cnt = float(((rkS <= depth) & ~inf).groupby([rows.season, rows.g]).sum().mean())
        if best is None or abs(cnt - v1w) < best[0] - 1e-12:
            best = (abs(cnt - v1w), k)
    share = float((v1lab.loc[rows.index] == v3.DASH).mean())
    lv = pd.Series(np.asarray(tenths) / 10, index=D.index).loc[rows.index]
    m0 = rows.mins_3.astype(float) == 0
    dl = min(np.arange(-5.0, 15.01, 0.5), key=lambda t: (abs(float((m0 | (lv <= t)).mean()) - share), t))
    return best[1], float(dl)


def main(write=True):
    log = V4.Log()
    D0 = common.load()
    D0 = D0[D0.season.isin(DEV_PAIR)].copy()
    E = D0[D0['eval'] & D0[Y].notna()]
    v1lab = v2.v1_labels(D0)
    lv3 = v3.apply(D0).level
    pri, X, med, sel, base_pred = {}, {}, {}, {}, {}
    for tr in DEV_PAIR:
        T0 = E[E.season == tr]
        pri[tr] = V4.fit_priors(T0)
        X[tr] = V4.prepare(D0, pri[tr])
        med[tr] = V4.medians(X[tr].loc[T0.index], V4.CANDIDATES)
        sel[tr] = V4.lasso_top(X[tr].loc[T0.index], med[tr])
        bt = v4eval.baseline_table(T0)
        base_pred[tr] = pd.Series(v4eval.baseline_pred(D0, bt), index=D0.index)
    comps = V4.keep_both(sel[DEV_PAIR[0]], sel[DEV_PAIR[1]])
    log.add('3 kept in both seasons', 'raw target', 'both', **{p: '|'.join(comps[p]) for p in POS})
    # ---- level models
    res, models = {}, {}
    kinds = [('linear', None)] + [('banded', nb) for nb in sorted(QSETS)]
    for tr, te in itertools.permutations(DEV_PAIR):
        T = X[tr].loc[E.index[E.season == tr]]
        V = X[tr].loc[E.index[E.season == te]]
        d = f'{tr}->{te}'
        for nm, sc in (('minutes a gameweek, last 3', V.mins_3), ('points a gameweek, season', V.ppg_season), ('price', V.price),
                       ('points a gameweek, last 3 (three-game form)', V.pts_3), ('xGI per 90, season (shrunk)', V.xgi90_season_shr),
                       ('v1 box count', V.boxes), ('v1 three-week box sum', V.s3), ('v3 level (in-sample)', lv3.loc[V.index])):
            log.add('1 comparators', nm, d, **V4.scores(V, sc.to_numpy(float), points=False))
        log.add('2 full ridge', 'all candidates', d, **V4.scores(V, V4.full_ridge(T, V, med[tr])))
        log.add('3 reduced ridge', 'kept components', d, **V4.scores(V, V4.reduced_ridge(T, V, comps, med[tr])))
        for kind, nb in kinds:
            m_ = model_fit(T, comps, med[tr], kind, nb)
            tag = 'linear ridge card' if kind == 'linear' else f'banded card, {nb} bands'
            s_ = V4.scores(V, v5.level_tenths(V, m_) / 10)
            res[(tag, tr)] = s_
            models[(tag, tr)] = m_
            log.add('4 level model', tag, d, **s_)
    tags = ['linear ridge card'] + [f'banded card, {nb} bands' for nb in sorted(QSETS)]
    elig = [t for t in tags if all(0.75 <= res[(t, tr)]['slope'] <= 1.25 for tr in DEV_PAIR)]
    mean = {t: float(np.mean([res[(t, tr)]['rho_act'] for tr in DEV_PAIR])) for t in tags}
    top = max(mean[t] for t in elig)
    chosen = [t for t in elig if mean[t] >= top - 0.001][0]
    log.add('4 level model', f'chosen {chosen}', 'rule', objective=mean[chosen], eligible=len(elig))
    tenths = {tr: v5.level_tenths(X[tr], models[(chosen, tr)]) for tr in DEV_PAIR}
    # ---- form: does it add to the level out of sample?
    form_res = {}
    for tr, te in itertools.permutations(DEV_PAIR):
        F = v5.form(D0, tenths[tr])
        lv = pd.Series(tenths[tr] / 10, index=D0.index)
        Tm = E[(E.season == tr) & F.form.loc[E.index].notna()]
        Vm = E[(E.season == te) & F.form.loc[E.index].notna()]
        b = float(np.polyfit(F.form.loc[Tm.index], Tm[Y] - lv.loc[Tm.index], 1)[0])
        A = Vm[Vm.starts_3 >= 2]
        adj = lv.loc[A.index] + b * F.form.loc[A.index]
        r0, r1 = spearmanr(lv.loc[A.index], A[Y])[0], spearmanr(adj, A[Y])[0]
        m0, m1 = (A[Y] - lv.loc[A.index]).abs().mean(), (A[Y] - adj).abs().mean()
        resid_rho = spearmanr(F.form.loc[A.index], A[Y] - lv.loc[A.index])[0]
        cats = F.form_cat.loc[A.index]
        form_res[f'{tr}->{te}'] = {'slope_on_residual': b, 'rho_level': r0, 'rho_level_plus_form': r1, 'mae_level': m0,
                                   'mae_level_plus_form': m1, 'rho_form_vs_residual': resid_rho,
                                   'residual_by_form': {c: float((A[Y] - lv.loc[A.index])[cats == c].mean()) for c in ('cold', 'as expected', 'hot')},
                                   'share_by_form': {c: float((cats == c).mean()) for c in ('cold', 'as expected', 'hot')}}
        log.add('5 form', 'level + slope x form (slope fitted on training)', f'{tr}->{te}', **{k: v for k, v in form_res[f'{tr}->{te}'].items()
                                                                                          if not isinstance(v, dict)})
    form_adds = all(r['rho_level_plus_form'] > r['rho_level'] and r['mae_level_plus_form'] < r['mae_level'] for r in form_res.values())
    log.add('5 form', f'form defines labels: {form_adds and "check intervals" or "no (display only)"}', 'rule')
    # ---- labels
    base = {'MUST_N': 5, 'WINDOW': 3, 'REPL_PRICE': 0.5, 'GAP': 1e9, 'SELL_WEEKS': 1,
            'TREND': {'below': 0, 'rise': 99.0, 'demand': 'none'}}
    Et = {s: E[E.season == s] for s in DEV_PAIR}

    def run(cfg, tr):
        """Labels for all rows with the model fitted on tr; Watch depth and '-' level calibrated on tr."""
        p = dict(base, **cfg)
        tmp = v5.labels(D0, tenths[tr], dict(p, WATCH_K=0.0, DASH_LEVEL=-99.0))
        k, dl = calibrate_watch_dash(D0, Et[tr], tenths[tr], p['B'], tmp.inform.to_numpy(), v1lab)
        p.update(WATCH_K=k, DASH_LEVEL=dl)
        return v5.labels(D0, tenths[tr], p), p

    def pooled(cfg):
        out, ps = {}, {}
        for tr, te in itertools.permutations(DEV_PAIR):
            R, p = run(cfg, tr)
            out[te], ps[tr] = R, p
        lab = pd.concat([out[s].lab[D0.season == s] for s in DEV_PAIR]).reindex(D0.index)
        lv = pd.concat([pd.Series(out[s].tenths, index=out[s].index)[D0.season == s] for s in DEV_PAIR]).reindex(D0.index) / 10
        return lab, lv, out, ps

    def sets_of(lab, lv):
        return {'v1': {'lab': v1lab, 'key': D0.s3.astype(float)}, 'v4': {'lab': lab, 'level': lv, 'key': lv}}

    best = None
    for (shape, total), (mv, slots) in itertools.product(itertools.product(SHAPES, TOTALS), MUST_VARIANTS.items()):
        cfg = {'B': quotas(shape, total), 'H': {p: 0 for p in POS}, 'MUST_SLOTS': slots}
        lab, lv, out, _ = pooled(cfg)
        ok, objs = True, []
        for s in DEV_PAIR:
            Es = Et[s]
            sz = v3.per_week(Es, lab, v5.GOOD)
            mh = Es[lab.loc[Es.index] == 'Must have']
            nwk = len(Es[['season', 'g']].drop_duplicates())
            cover = {q: len(mh[mh.pos == q][['season', 'g']].drop_duplicates()) / nwk for q in ('DEF', 'MID', 'FWD')}
            pp = v4eval.p2_by_position(Es, sets_of(lab, lv))
            obj = float(np.nanmean([pp[q]['est'] for q in POS if np.isfinite(pp[q]['est'])]))
            objs.append(obj)
            ok &= bool(10 <= sz <= 20 and min(cover.values()) >= 0.8)
            log.add('6 position tiers', f'{shape}, total {total}, {mv}', s, buylist_per_week=sz, must_per_week=v3.per_week(Es, lab, ['Must have']),
                    min_cover=min(cover.values()), per_position_p2_mean=obj, **{f'p2_{q}': pp[q]['est'] for q in POS})
        if ok and (best is None or min(objs) > best[0] + 1e-12):
            best = (min(objs), cfg, f'{shape}, total {total}, {mv}')
    cfg = best[1]
    log.add('6 position tiers', f'chosen {best[2]}', 'rule', objective=best[0])
    tbest = None
    for w, r_, dmd in itertools.product((1, 2, 4), (0.5, 1.0, 2.0), ('none', 'price', 'price_or_transfers')):
        tv = {'below': w, 'rise': r_, 'demand': dmd}
        f1s, okk = [], True
        for tr, te in itertools.permutations(DEV_PAIR):
            R, _ = run(dict(cfg, TREND=tv), tr)
            conv, rec = v3.trend_metrics(D0, R.lab, te)
            pw = v3.per_week(Et[te], R.lab, ['Trending'])
            f1 = 2 * conv * rec / (conv + rec) if conv + rec > 0 else 0.0
            log.add('7 Trending', f'below={w}, rise={r_}, demand={dmd}', f'{tr}->{te}', conversion=conv, recall=rec, f1=f1, per_week=pw)
            okk &= bool(0.3 <= pw <= 4.0)
            f1s.append(f1)
        if okk and (tbest is None or min(f1s) > tbest[0] + 1e-12):
            tbest = (min(f1s), tv)
    cfg['TREND'] = tbest[1] if tbest else {'below': 2, 'rise': 1.0, 'demand': 'price_or_transfers'}
    log.add('7 Trending', 'chosen ' + json.dumps(cfg['TREND'], sort_keys=True), 'rule')
    sbest = None
    for H, G, P in itertools.product((0, 1, 2), (0.0, 1.0, 2.0, 3.0), (1, 2)):
        c2 = dict(cfg, H={p: H for p in POS}, GAP=G, SELL_WEEKS=P)
        lab, lv, out, _ = pooled(c2)
        ev5, ev1 = sell_events(D0, lab, list(DEV_PAIR)), sell_events(D0, v1lab, list(DEV_PAIR))
        ev5, ev1 = ev5[ev5.idx.isin(E.index)], ev1[ev1.idx.isin(E.index)]
        pts, reps = group_reps({'a': ev5.assign(_y=ev5.lag), 'b': ev1.assign(_y=ev1.lag)})
        lag = contrast(pts, reps, lambda x: x['a'] - x['b'])
        W = v3.recent(D0, lab, ('Buy', 'Must have', 'Hold'), 3).loc[E.index]
        gap = v3.realized_gap(D0, lab).loc[E.index]
        le = lab.loc[E.index]
        Gp = E.assign(_y=gap)
        pts, reps = group_reps({'S': Gp[W & (le == 'Sell')].dropna(subset=['_y']), 'K': Gp[W & le.isin(['Buy', 'Must have', 'Hold'])].dropna(subset=['_y'])})
        sk = contrast(pts, reps, lambda x: x['S'] - x['K'])
        sts = float(E.high3[le == 'Sell'].mean())
        okk = bool(lag['hi'] < 1.0 and sk['lo'] > 0)
        log.add('8 Sell (pooled intervals)', f'stay band={H}, gap>={G}, sell weeks={P}', 'pooled', lag_diff=lag['est'], lag_hi=lag['hi'],
                sell_minus_kept=sk['est'], sell_minus_kept_lo=sk['lo'], sold_then_scored=sts, sell_per_week=v3.per_week(E, lab, ['Sell']),
                churn=v3.buy_churn(D0, lab), eligible=okk)
        if okk and (sbest is None or (sts, H, G) < sbest[0]):
            sbest = ((sts, H, G), c2)
    if sbest:
        cfg = sbest[1]
    log.add('8 Sell (pooled intervals)', 'chosen ' + (f"stay band={cfg['H']['DEF']}, gap>={cfg['GAP']}, sell weeks={cfg['SELL_WEEKS']}"
                                                      if sbest else 'none eligible: stay band 0, gap 0, one week'), 'rule')
    if not sbest:
        cfg = dict(cfg, H={p: 0 for p in POS}, GAP=0.0, SELL_WEEKS=1)
    # ---- gate
    lab, lv, out, ps = pooled(cfg)
    bp = pd.concat([base_pred[tr][D0.season == te] for tr, te in itertools.permutations(DEV_PAIR)]).reindex(D0.index)
    per_dir = {}
    for tr, te in itertools.permutations(DEV_PAIR):
        labd = out[te].lab
        lvd = pd.Series(out[te].tenths, index=out[te].index) / 10
        per_dir[f'{tr}->{te}'] = v5eval.endpoints(D0, sets_of(labd, lvd.reindex(D0.index)), [te], base_pred[tr])
    pooled_res = v5eval.endpoints(D0, sets_of(lab, lv), list(DEV_PAIR), bp, with_secondary=True)
    g = v5eval.gate(pooled_res, per_dir)
    log.add('9 gate', 'pooled + per direction', 'pooled', passed=g['passed'], **{k: v for k, v in g['conditions'].items()})
    # ---- final fit on both seasons (frozen only if the gate passed)
    priF = V4.fit_priors(E)
    XF = V4.prepare(D0, priF)
    medF = V4.medians(XF.loc[E.index], V4.CANDIDATES)
    kind, nb = ('linear', None) if chosen.startswith('linear') else ('banded', int(chosen.split(',')[1].split()[0]))
    mF = model_fit(XF.loc[E.index], comps, medF, kind, nb)
    tF = v5.level_tenths(XF, mF)
    tmp = v5.labels(D0, tF, dict(base, **cfg, WATCH_K=0.0, DASH_LEVEL=-99.0))
    kF, dlF = calibrate_watch_dash(D0, E, tF, cfg['B'], tmp.inform.to_numpy(), v1lab)
    labF = dict(base, **cfg, WATCH_K=kF, DASH_LEVEL=dlF)
    bands = {q: v['edges'] for q, v in v4eval.baseline_table(E).items()}
    params = {'priors': priF, 'M0': V4.M0, 'K_PPG': V4.K_PPG, 'model': mF if kind == 'linear' else
              {'kind': 'banded', 'bands': nb, 'card': mF['card'], 'fill': {c['feature']: medF[c['feature']] for p in POS for c in mF['card'][p]['components']}},
              'labels': labF, 'value_band_edges': bands, 'form_band': 4.0, 'components_kept': comps,
              'names': {f: V4.NAMES[f] for f in sorted(set(sum(comps.values(), [])))}, 'gate_passed': g['passed'], 'level_choice': chosen}
    L = pd.DataFrame(log.rows)
    params['configurations_tried'] = int(len(L[~L.direction.isin(['rule', 'both']) & ~L.step.str.startswith('9')].drop_duplicates(['step', 'config'])))
    if write:
        L.to_csv(os.path.join(paths.OUT, 'v5_search_log.csv'), index=False)
        with open(os.path.join(paths.OUT, 'v5_params.json'), 'w') as fh:
            json.dump(params, fh, indent=1, sort_keys=True)
        with open(os.path.join(paths.TABLES, 'v5_gate.json'), 'w') as fh:
            json.dump(v4eval.clean({'gate': g, 'pooled': pooled_res, 'per_direction': per_dir, 'form': form_res,
                                    'level_choice': chosen, 'labels_by_direction': ps}), fh, indent=1)
        print(f"v5 search: {len(L)} log rows, {params['configurations_tried']} configurations; level {chosen}; "
              f"tiers {cfg['B']}; GATE {'PASSED' if g['passed'] else 'FAILED'}")
    return params, L, g

"""v3 search: every fit and choice behind rules v3, made on the development seasons 2024-25 and 2025-26 only, with
leave-one-season-out (LOSO) checks in both directions (fit on one season, score on the other).  Deterministic; re-run
by run_all.sh.  Every configuration tried is logged with its LOSO scores to outputs/v3_search_log.csv and the chosen
parameters go to outputs/v3_params.json (ladderlab/v3rules.py embeds them; tests/test_v3.py checks they agree).
The fresh holdout seasons (2022-23, 2023-24) are never read here.

Scores (all pooled Spearman correlations over evaluation rows, gameweek 6 on):
  rho_start     level vs next-3 points adjusted against similarly priced regular starters (adj_start3), all rows
  rho_start_act the same on actionable rows: 2+ starts in the last three gameweeks (fixed before any v3 result)
  rho_band(_act) against the round-2 price adjustment (adj_band3: all players of the price sextile as reference)
  rho_raw(_act)  against raw next-3 points
Objective for every level choice: mean over the two directions of rho_start_act.  [The first runs used rho_band_act;
they chose a card of minutes plus a cheapness bonus, because cheap sextiles are mostly non-starters and adj_band3
rewards any cheap starter for playing.  The objective and the default target moved to adj_start3; see common.prep.]

Level steps, each with the rule that decides it (rules written before the step was run):
 1 comparators   minutes a gameweek (last 3), season points per gameweek, price, v1 box count, v2 score: logged only
 2 full ridge    all candidates of the position (goalkeepers: no attacking numbers; forwards: no defence), per position, for each fitting target (starter-adjusted, round-2 adjusted, raw,
                 half starter-adjusted and half raw)
 3 selection     lasso (5-fold player-grouped CV) on each season; the eight largest coefficients per position;
                 a component is kept only if both seasons select it (at least 3 per position: fill from the union in
                 order of the first season's ranking)
 4 card          kept components banded at rounded training quantiles (4 bands: 25/50/75/90%; 5: + 97%; 6: + 10%);
                 band points from the reduced ridge's contributions ('contrib'), from a ridge on band indicators
                 ('dummy') or that ridge made monotone ('mono'), rounded to half points; level = base + sum of points
 5 gates         the next-fixture candidates (built from the final schedule, see schedule.py) and price (a value
                 term: the target is price-adjusted) are each allowed only if adding them raises the objective by
                 >= 0.005 in BOTH directions for the same target, card variant and band count
 6 choice        best objective among allowed configurations with monotone cards ('mono', 'contrib'); ties (to
                 0.001): fewer bands, 'mono', starter-adjusted target.  The monotone requirement was added after the first run
                 of this search produced non-monotone 'dummy' cards (unreadable); 'dummy' stays in the log
Label steps are in v3.search_labels.
"""
import itertools
import json
import os

import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LassoCV, Ridge, RidgeCV
from sklearn.model_selection import GroupKFold
from sklearn.preprocessing import StandardScaler

from . import common, paths, v2

DEV_PAIR = (paths.DEV, paths.HOLD1)
POS = ('GKP', 'DEF', 'MID', 'FWD')
FIXTURE = ['opp_conc_next', 'opp_xg_next', 'home_next']
COMMON = ['pts_3', 'pts_6', 'mins_3', 'mins_6', 'starts_3', 'mins_pg_season', 'start_share_season', 'ppg_season',
          'bps90_season', 'log_tin', 'net_owner_pct']
ATTACK = ['xgi90_3', 'xgi90_6', 'xgi90_season', 'xg90_season', 'overperf_6', 'overperf_season']
CANDIDATES_BY_POS = {        # a goalkeeper's attacking numbers and a forward's defence earn him (almost) nothing
    'GKP': COMMON + ['team_xgc_pg', 'team_xgc_3', 'xgc90_season', 'saves90_season'],
    'DEF': COMMON + ATTACK + ['team_xg_pg', 'team_xgc_pg', 'team_xgc_3', 'xgc90_season'],
    'MID': COMMON + ATTACK + ['team_xg_pg', 'team_xgc_pg', 'team_xgc_3'],
    'FWD': COMMON + ATTACK + ['team_xg_pg']}
CANDIDATES = sorted(set(sum(CANDIDATES_BY_POS.values(), [])))
CANDIDATES_ALL = CANDIDATES + FIXTURE + ['price']
NAMES = {'pts_3': 'points a gameweek, last 3', 'pts_6': 'points a gameweek, last 6', 'xgi90_3': 'xGI per 90, last 3',
         'xgi90_6': 'xGI per 90, last 6', 'xgi90_season': 'xGI per 90, season', 'xg90_season': 'xG per 90, season',
         'mins_3': 'minutes a gameweek, last 3', 'mins_6': 'minutes a gameweek, last 6', 'starts_3': 'starts, last 3 gameweeks',
         'mins_pg_season': 'minutes a gameweek, season', 'start_share_season': 'share of team matches started, season',
         'ppg_season': 'points a gameweek, season', 'bps90_season': 'bonus points system score per 90, season',
         'team_xg_pg': 'team xG per match, season', 'team_xgc_pg': 'team xG conceded per match, season',
         'team_xgc_3': 'team xG conceded per match, last 3', 'xgc90_season': 'xG conceded per 90 on the pitch, season',
         'saves90_season': 'saves per 90, season', 'log_tin': 'transfers in last gameweek: log(1 + 100 x % of managers)',
         'net_owner_pct': 'net transfers last gameweek as % of owners (capped at +-50)',
         'opp_conc_next': 'next opponent: goals conceded per match', 'opp_xg_next': 'next opponent: xG per match',
         'home_next': 'next match at home (1), away (0)', 'overperf_6': 'goals + assists minus xGI, last 6',
         'overperf_season': 'goals + assists minus xGI, season', 'price': 'price (value: what his price already buys)'}
TARGETS = {'start': 'adj_start3', 'band': 'adj_band3', 'raw': 'pts_next3', 'half': 'half3'}
OBJECTIVE = 'rho_start_act'
QSETS = {4: (0.25, 0.5, 0.75, 0.9), 5: (0.25, 0.5, 0.75, 0.9, 0.97), 6: (0.1, 0.25, 0.5, 0.75, 0.9, 0.97)}
QUANTILES = QSETS[4]
RIDGE_ALPHA = 10.0
GATE_GAIN = 0.005
VARIANTS = ('dummy', 'mono', 'contrib')
MONOTONE = ('mono', 'contrib')     # eligible: every component's points rise (or fall) steadily, so the card reads plainly
LIST_TARGETS = {'must_per_week': [3.0, 7.0], 'buylist_per_week': [10.0, 20.0], 'trending_per_week': [0.3, 4.0]}
CONFIG_SCRATCH = 37    # exploratory fits run in scratch scripts while this module was written (logged as one row)


class Log:
    def __init__(self):
        self.rows = []

    def add(self, step, config, direction, **metrics):
        rec = {'step': step, 'config': config, 'direction': direction}
        for k, v in metrics.items():
            if isinstance(v, (bool, np.bool_)):
                rec[k] = bool(v)
            elif isinstance(v, (float, np.floating, int, np.integer)):
                rec[k] = round(float(v), 5)
            else:
                rec[k] = v
        self.rows.append(rec)

    def frame(self):
        return pd.DataFrame(self.rows)


def prepare(D):
    """Derived candidate columns (deterministic functions of the decision row)."""
    D = D.copy()
    D['log_tin'] = np.log1p(100 * D.tin_pct.astype(float).clip(lower=0))
    D['net_owner_pct'] = D.net_owner_pct.astype(float).clip(-50, 50)
    D['home_next'] = D.home_next.map(lambda v: np.nan if v is None or v != v else float(bool(v)))
    D['half3'] = (D.adj_start3 + D.pts_next3) / 2
    D['actionable'] = D.starts_3.astype(float) >= 2
    return D


def rho(X, score, y, mask=None):
    m = np.ones(len(X), bool) if mask is None else np.asarray(mask, bool)
    s = np.asarray(score, float)[m]
    t = X[y].to_numpy(float)[m]
    ok = np.isfinite(s) & np.isfinite(t)
    return float(spearmanr(s[ok], t[ok])[0]) if ok.sum() > 30 else np.nan


def scores(X, sc):
    return {'rho_start': rho(X, sc, 'adj_start3'), 'rho_start_act': rho(X, sc, 'adj_start3', X.actionable),
            'rho_band': rho(X, sc, 'adj_band3'), 'rho_band_act': rho(X, sc, 'adj_band3', X.actionable),
            'rho_raw': rho(X, sc, 'pts_next3'), 'rho_raw_act': rho(X, sc, 'pts_next3', X.actionable)}


def medians(T, cols):
    return {c: float(T[c].astype(float).median()) for c in cols}


def filled(X, cols, med):
    return X[cols].astype(float).fillna(pd.Series({c: med[c] for c in cols}))


# ------------------------------------------------------------------ fits
def pos_cols(cols, p):
    return [c for c in cols if c in CANDIDATES_BY_POS[p] or c in FIXTURE or c == 'price']


def full_ridge(T, V, target, cols0, med):
    pred = np.zeros(len(V))
    for p in POS:
        cols = pos_cols(cols0, p)
        mt, mv = (T.pos == p).to_numpy(), (V.pos == p).to_numpy()
        sc = StandardScaler().fit(filled(T[mt], cols, med))
        m = RidgeCV(alphas=np.logspace(-1, 4, 12)).fit(sc.transform(filled(T[mt], cols, med)), T.loc[mt, target])
        pred[mv] = m.predict(sc.transform(filled(V[mv], cols, med)))
    return pred


def lasso_top(T, target, cols0, med, k=8):
    out = {}
    for p in POS:
        cols = pos_cols(cols0, p)
        m = (T.pos == p).to_numpy()
        X = StandardScaler().fit_transform(filled(T[m], cols, med))
        y = T.loc[m, target].to_numpy(float)
        cv = list(GroupKFold(n_splits=5).split(X, y, T.loc[m, 'pid']))
        las = LassoCV(cv=cv, alphas=np.logspace(-3, 0.5, 40), max_iter=50000).fit(X, y)
        coef = pd.Series(np.abs(las.coef_), index=cols)
        order = coef.sort_values(ascending=False, kind='stable')
        out[p] = [f for f in order.index[:k] if order[f] > 0]
    return out


def keep_both(sel_a, sel_b):
    both = {}
    for p in POS:
        b = [f for f in sel_a[p] if f in sel_b[p]]
        for f in sel_a[p] + sel_b[p]:
            if len(b) >= 3:
                break
            if f not in b:
                b.append(f)
        both[p] = b
    return both


def reduced_ridge(T, V, target, comps, med):
    pred = np.zeros(len(V))
    for p in POS:
        cs = comps[p]
        mt, mv = (T.pos == p).to_numpy(), (V.pos == p).to_numpy()
        sc = StandardScaler().fit(filled(T[mt], cs, med))
        m = Ridge(alpha=RIDGE_ALPHA).fit(sc.transform(filled(T[mt], cs, med)), T.loc[mt, target])
        pred[mv] = m.predict(sc.transform(filled(V[mv], cs, med)))
    return pred


def nice(v):
    """Band edge rounded to two significant digits."""
    if v == 0 or not np.isfinite(v):
        return 0.0
    return float(f'{float(v):.2g}')


def half(x):
    return float(np.round(2 * x) / 2) + 0.0          # + 0.0 turns -0.0 into 0.0


def monotone(points):
    d = np.diff(points)
    return bool((d >= 0).all() or (d <= 0).all())


def edges_for(x, qs=None):
    return sorted(set(nice(q) for q in np.quantile(x, qs or QUANTILES)))


def band_of(x, edges):
    """Band index: number of edges <= x (band b covers edges[b-1] <= x < edges[b])."""
    return np.searchsorted(np.asarray(edges, float), np.asarray(x, float), side='right')


def fit_card(T, target, comps, med, variant, qs=None):
    """Points card per position.  Each component is cut at its rounded training quantiles.  'contrib': band points =
    mean reduced-ridge contribution in the band minus that of the band holding the median.  'dummy': ridge (alpha 10)
    on band indicators with the median band as reference.  'mono': 'dummy' projected onto a monotone sequence
    (weighted isotonic regression, direction = sign of the component's Spearman correlation with the target).
    Points rounded to 0.5; base = mean target minus mean card points (rounded to 0.5)."""
    card = {}
    for p in POS:
        cs = comps[p]
        m = (T.pos == p).to_numpy()
        X = filled(T[m], cs, med)
        y = T.loc[m, target].to_numpy(float)
        edges = {f: edges_for(X[f].to_numpy(), qs) for f in cs}
        bands = {f: band_of(X[f].to_numpy(), edges[f]) for f in cs}
        ref = {f: int(band_of([float(np.median(X[f]))], edges[f])[0]) for f in cs}
        pts = {}
        if variant == 'contrib':
            mu, sd = X.mean(), X.std(ddof=0).replace(0, 1)
            r = Ridge(alpha=RIDGE_ALPHA).fit((X - mu) / sd, y)
            for j, f in enumerate(cs):
                contrib = r.coef_[j] * (X[f].to_numpy() - mu[f]) / sd[f]
                means = {int(b): float(contrib[bands[f] == b].mean()) for b in np.unique(bands[f])}
                r0 = means.get(ref[f], 0.0)
                pts[f] = [half(means.get(b, r0) - r0) for b in range(len(edges[f]) + 1)]
        else:
            cols, names = [], []
            for f in cs:
                for b in range(len(edges[f]) + 1):
                    if b != ref[f]:
                        cols.append((bands[f] == b).astype(float))
                        names.append((f, b))
            Z = np.column_stack(cols) if cols else np.zeros((m.sum(), 0))
            r = Ridge(alpha=RIDGE_ALPHA).fit(Z, y)
            coef = dict(zip(names, r.coef_))
            for f in cs:
                nb = len(edges[f]) + 1
                vals = np.array([coef.get((f, b), 0.0) for b in range(nb)])
                if variant == 'mono':
                    w = np.array([max(float((bands[f] == b).sum()), 1e-6) for b in range(nb)])
                    up = spearmanr(X[f].to_numpy(), y)[0] >= 0
                    vals = IsotonicRegression(increasing=bool(up)).fit(np.arange(nb), vals, sample_weight=w).predict(np.arange(nb))
                    vals = vals - vals[ref[f]]
                pts[f] = [half(v) for v in vals]
        comp = [{'feature': f, 'edges': edges[f], 'points': pts[f]} for f in cs if any(v != 0 for v in pts[f])]
        tot = np.zeros(m.sum())
        for c in comp:
            tot += np.asarray(c['points'])[band_of(X[c['feature']].to_numpy(), c['edges'])]
        card[p] = {'base': half(y.mean() - tot.mean()), 'components': comp}
    return card


def card_level(X, card, med):
    lv = np.full(len(X), np.nan)
    for p in POS:
        m = (X.pos == p).to_numpy()
        if not m.any():
            continue
        tot = np.full(m.sum(), card[p]['base'])
        for c in card[p]['components']:
            x = X.loc[m, c['feature']].astype(float).fillna(med[c['feature']]).to_numpy()
            tot += np.asarray(c['points'])[band_of(x, c['edges'])]
        lv[m] = tot
    return lv


def price_curve(T, level):
    """Expected raw next-3 points = level + a_pos + b_pos * price (OLS of next-3 minus level on price, per position);
    coefficients rounded to 0.01."""
    out = {}
    for p in POS:
        m = (T.pos == p).to_numpy()
        x = T.loc[m, 'price'].to_numpy(float)
        y = T.loc[m, 'pts_next3'].to_numpy(float) - np.asarray(level, float)[m]
        b, a = np.polyfit(x, y, 1)
        out[p] = {'a': round(float(a), 2), 'b': round(float(b), 2)}
    return out


# ------------------------------------------------------------------ driver
def level_search(E, log):
    dev = DEV_PAIR
    C2 = v2.components(E)
    for tr, te in itertools.permutations(dev):
        V = E[E.season == te]
        for nm, sc in (('minutes a gameweek, last 3', V.mins_3), ('points a gameweek, season', V.ppg_season), ('price', V.price),
                       ('v1 box count', V.boxes), ('v2 score', C2.score.loc[V.index])):
            log.add('1 comparators', nm, f'{tr}->{te}', **scores(V, sc.to_numpy(float)))
    results = {}
    for fx_in, pr_in, (tkey, target) in itertools.product((False, True), (False, True), TARGETS.items()):
        cols = CANDIDATES + (FIXTURE if fx_in else []) + (['price'] if pr_in else [])
        tag = f'target={tkey}, fixtures={"in" if fx_in else "out"}, price={"in" if pr_in else "out"}'
        sel, med = {}, {}
        for tr, te in itertools.permutations(dev):
            T, V = E[E.season == tr], E[E.season == te]
            med[tr] = medians(T, cols)
            log.add('2 full ridge', tag, f'{tr}->{te}', **scores(V, full_ridge(T, V, target, cols, med[tr])))
            sel[tr] = lasso_top(T, target, cols, med[tr])
            log.add('3 lasso top-8', tag, f'fit {tr}', **{p: '|'.join(sel[tr][p]) for p in POS})
        comps = keep_both(sel[dev[0]], sel[dev[1]])
        log.add('3 kept in both seasons', tag, 'both', **{p: '|'.join(comps[p]) for p in POS})
        for tr, te in itertools.permutations(dev):
            T, V = E[E.season == tr], E[E.season == te]
            log.add('3 reduced ridge', tag, f'{tr}->{te}', **scores(V, reduced_ridge(T, V, target, comps, med[tr])))
        for variant, nb in itertools.product(VARIANTS, sorted(QSETS)):
            obj = []
            for tr, te in itertools.permutations(dev):
                T, V = E[E.season == tr], E[E.season == te]
                card = fit_card(T, target, comps, med[tr], variant, QSETS[nb])
                sc = scores(V, card_level(V, card, med[tr]))
                obj.append(sc[OBJECTIVE])
                log.add('4 card', f'{tag}, card={variant}, bands={nb}', f'{tr}->{te}', **sc,
                        components=sum(len(card[p]['components']) for p in POS))
            results[(fx_in, pr_in, tkey, variant, nb)] = {'comps': comps, 'objective': float(np.mean(obj)), 'by_direction': obj,
                                                          'monotone': variant in MONOTONE}
    allowed = {}
    for (fx_in, pr_in, tkey, variant, nb), r in results.items():
        ok = True
        for flag, other in ((fx_in, (False, pr_in, tkey, variant, nb)), (pr_in, (fx_in, False, tkey, variant, nb))):
            if flag:
                g = [x - y for x, y in zip(r['by_direction'], results[other]['by_direction'])]
                ok &= min(g) >= GATE_GAIN
        allowed[(fx_in, pr_in, tkey, variant, nb)] = ok
        if fx_in or pr_in:
            log.add('5 gates', f'target={tkey}, fixtures={"in" if fx_in else "out"}, price={"in" if pr_in else "out"}, '
                    f'card={variant}, bands={nb}', 'gain over the same without the added terms, both directions',
                    allowed=bool(ok), objective=r['objective'])
    cand = [(k, r) for k, r in results.items() if allowed[k] and r['monotone']]
    top = max(r['objective'] for _, r in cand)
    near = [(k, r) for k, r in cand if r['objective'] >= top - 0.001]
    near.sort(key=lambda kr: (kr[0][4], kr[0][3] != 'mono', kr[0][2] != 'start', -kr[1]['objective']))
    (fx_in, pr_in, tkey, variant, nb), r = near[0]
    log.add('6 choice', f'chosen: target={tkey}, fixtures={"in" if fx_in else "out"}, price={"in" if pr_in else "out"}, '
            f'card={variant}, bands={nb}', 'rule', objective=r['objective'], best_objective=top, within_0_001=len(near))
    return {'fixtures': fx_in, 'price': pr_in, 'target': tkey, 'variant': variant, 'bands': nb, 'comps': r['comps']}


def count_configurations(L):
    """Distinct configurations scored (one per step x config with LOSO scores or selections), plus the scratch fits."""
    scored = L[~L.direction.isin(['rule', 'n/a'])].drop_duplicates(['step', 'config'])
    return int(CONFIG_SCRATCH + len(scored))


def main(write=True):
    from . import v3
    log = Log()
    log.add('0 exploratory', 'scratch fits while this module was written: full ridge (2 targets), v2 score, box count, one '
            'failed lasso call; 16 ceiling fits (ridge or gradient boosting, all or actionable rows, with or without price, '
            '2 targets); 16 card or reduced-ridge fits with price as a candidate and 4-6 bands', 'n/a', configurations=CONFIG_SCRATCH)
    D = prepare(common.load())
    D = D[D.season.isin(DEV_PAIR)].copy()
    E = D[D['eval'] & D.pts_next3.notna()].copy()
    choice = level_search(E, log)
    target = TARGETS[choice['target']]
    cols = sorted(set(sum(choice['comps'].values(), [])))
    med = medians(E, cols)
    card = fit_card(E, target, choice['comps'], med, choice['variant'], QSETS[choice['bands']])
    D['level'] = card_level(D, card, med)
    curve = price_curve(E, D.level.loc[E.index])
    log.add('7 final card', f'target={choice["target"]}, card={choice["variant"]}', 'fit on both seasons (in-sample)',
            **scores(E, D.level.loc[E.index].to_numpy(float)))
    lab_params = v3.search_labels(D, E, choice, curve, log)
    params = {'target': choice['target'], 'target_column': target, 'card_variant': choice['variant'],
              'bands': choice['bands'], 'quantiles': list(QSETS[choice['bands']]), 'fixture_components': bool(choice['fixtures']),
              'price_component': bool(choice['price']), 'fill': med, 'card': card, 'price_curve': curve,
              'labels': lab_params, 'list_targets': LIST_TARGETS, 'names': {c: NAMES[c] for c in cols}}
    L = log.frame()
    params['configurations_tried'] = count_configurations(L)
    if write:
        paths.ensure(paths.OUT)
        L.to_csv(os.path.join(paths.OUT, 'v3_search_log.csv'), index=False)
        with open(os.path.join(paths.OUT, 'v3_params.json'), 'w') as fh:
            json.dump(params, fh, indent=1, sort_keys=True)
        print(f'v3 search: {len(L)} log rows, {params["configurations_tried"]} configurations; level target {choice["target"]}, '
              f'card {choice["variant"]} with {choice["bands"]} bands, fixtures {choice["fixtures"]}, price {choice["price"]}')
    return params, L


if __name__ == '__main__':
    main()

"""Rules v4 search on the development seasons (2024-25, 2025-26) with leave-one-season-out checks, and the GATE.

LEVEL = expected RAW points over the next three gameweeks (double gameweeks both matches, blanks 0), a readable
additive card in points (tenths of a point).  Fixtures: the next gameweek only (opponent, home, number of matches):
the drift analysis (schedule.py) shows the final schedule differs from the original for 17.8-29.6% of team-weeks over
three gameweeks in the fresh seasons, so g+2 and g+3 are not used.  Shrinkage: per-90 xGI rates are shrunk toward the
position's typical starter with 270 minutes of prior weight; season points per gameweek toward a price prior
(a + b x price, per position) with 4 gameweeks of weight.  All priors are fitted on the training season(s).

Steps and the rule deciding each (all logged to outputs/v4_search_log.csv):
 1 comparators   minutes, season ppg, price, v1 box count, v1 three-week box sum, v2 score, v3 level (Spearman), and
                 the points predictors 3 x season ppg and the position x price-band starter mean (Spearman and MAE)
 2 full ridge    all candidates of the position; gradient boosting as a sanity check (reported only)
 3 selection     lasso (player-grouped 5-fold CV) per season, eight largest per position, kept if chosen in BOTH seasons
                 (at least 3 per position: fill from the union in the first season's order)
 4 card          ridge (alpha 10) on band indicators (bands at rounded training quantiles; 4, 5 or 6 bands), made
                 monotone per component (isotonic, direction = sign of the Spearman with the target), points in
                 tenths; base = mean target minus mean card points.  Choice: best mean actionable Spearman with raw
                 next 3 among cards whose decile calibration slope is 0.8-1.2 in BOTH directions (ties to 0.001: fewer
                 bands)
 5 labels        see search_labels
 6 gate          P1-P3 and the guardrails (ladderlab/v4eval.py) on the other season, both directions
"""
import itertools
import json
import os

import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LassoCV, Ridge, RidgeCV
from sklearn.model_selection import GroupKFold
from sklearn.preprocessing import StandardScaler

from . import common, paths, v2, v3, v4eval

DEV_PAIR = (paths.DEV, paths.HOLD1)
POS = ('GKP', 'DEF', 'MID', 'FWD')
Y = 'pts_next3'
M0, K_PPG = 270.0, 4.0
COMMON = ['ppg_shr', 'price', 'pts_3', 'pts_6', 'mins_3', 'mins_6', 'starts_3', 'start_share_season', 'mins_pg_season',
          'bps90_season', 'log_tin', 'net_owner_pct', 'opp_conc_next', 'opp_xg_next', 'home_next', 'n_fix_next']
ATTACK = ['xgi90_3_shr', 'xgi90_6_shr', 'xgi90_season_shr', 'overperf_6', 'overperf_season', 'team_xg_pg', 'team_xg_3']
BY_POS = {'GKP': COMMON + ['team_xgc_pg', 'team_xgc_3', 'xgc90_season', 'saves90_season'],
          'DEF': COMMON + ATTACK + ['team_xgc_pg', 'team_xgc_3', 'xgc90_season'],
          'MID': COMMON + ATTACK + ['team_xgc_pg', 'team_xgc_3'],
          'FWD': COMMON + ATTACK}
CANDIDATES = sorted(set(sum(BY_POS.values(), [])))
NAMES = {'ppg_shr': 'season points a gameweek (shrunk to his price early on)', 'price': 'price',
         'pts_3': 'points a gameweek, last 3', 'pts_6': 'points a gameweek, last 6', 'mins_3': 'minutes a gameweek, last 3',
         'mins_6': 'minutes a gameweek, last 6', 'starts_3': 'starts in the last 3 gameweeks',
         'start_share_season': 'share of team matches started, season', 'mins_pg_season': 'minutes a gameweek, season',
         'bps90_season': 'bonus points system per 90, season', 'log_tin': 'demand: transfers in last gameweek (log of % of managers)',
         'net_owner_pct': 'net transfers as % of owners', 'opp_conc_next': 'next opponent: goals conceded a match',
         'opp_xg_next': 'next opponent: xG a match', 'home_next': 'next match at home', 'n_fix_next': 'matches next gameweek',
         'xgi90_3_shr': 'chances: xGI per 90, last 3 (shrunk)', 'xgi90_6_shr': 'chances: xGI per 90, last 6 (shrunk)',
         'xgi90_season_shr': 'chances: xGI per 90, season (shrunk)', 'overperf_6': 'goals + assists minus xGI, last 6',
         'overperf_season': 'goals + assists minus xGI, season', 'team_xg_pg': 'team attack: xG a match, season',
         'team_xg_3': 'team attack: xG a match, last 3', 'team_xgc_pg': 'team defence: xG conceded a match, season',
         'team_xgc_3': 'team defence: xG conceded a match, last 3', 'xgc90_season': 'xG conceded per 90 on the pitch, season',
         'saves90_season': 'saves per 90, season'}
QSETS = {4: (0.25, 0.5, 0.75, 0.9), 5: (0.25, 0.5, 0.75, 0.9, 0.97), 6: (0.1, 0.25, 0.5, 0.75, 0.9, 0.97)}
ZERO_CURVE = {p: {'a': 0.0, 'b': 0.0} for p in POS}
CONFIG_SCRATCH = 0


class Log:
    def __init__(self):
        self.rows = []

    def add(self, step, config, direction, **m):
        r = {'step': step, 'config': config, 'direction': direction}
        for k, v in m.items():
            r[k] = (bool(v) if isinstance(v, (bool, np.bool_)) else round(float(v), 5)
                    if isinstance(v, (float, int, np.floating, np.integer)) else v)
        self.rows.append(r)


# ------------------------------------------------------------------ features
def fit_priors(T):
    pri = {'xgi': {}, 'ppg': {}}
    for p in POS:
        g = T[T.pos == p]
        pri['xgi'][p] = round(float(g.loc[g.starts_3.astype(float) >= 2, 'xgi90_season'].median()), 3)
        h = g[g.gws_season >= 10]
        b, a = np.polyfit(h.price.to_numpy(float), h.ppg_season.to_numpy(float), 1)
        pri['ppg'][p] = {'a': round(float(a), 2), 'b': round(float(b), 2)}
    return pri


def prepare(D, pri):
    X = D.copy()
    X['log_tin'] = np.log1p(100 * X.tin_pct.astype(float).clip(lower=0))
    X['net_owner_pct'] = X.net_owner_pct.astype(float).clip(-50, 50)
    X['home_next'] = X.home_next.map(lambda v: np.nan if v is None or v != v else float(bool(v)))
    X['n_fix_next'] = X.n_fix_next.astype(float)
    prior = X.pos.map(pri['xgi']).astype(float)
    sm = np.maximum(X.mins_pg_season.astype(float) * X.gws_season.astype(float), 90.0)
    X['xgi90_season_shr'] = (X.xgi90_season.astype(float) * sm + prior * M0) / (sm + M0)
    m6 = np.maximum(6.0 * X.mins_6.astype(float), 90.0)
    X['xgi90_6_shr'] = (X.xgi90_6.astype(float) * m6 + prior * M0) / (m6 + M0)
    m3 = np.maximum(3.0 * X.mins_3.astype(float), 90.0)
    X['xgi90_3_shr'] = (X.xgi90_3.astype(float) * m3 + prior * M0) / (m3 + M0)
    pa = X.pos.map({p: v['a'] for p, v in pri['ppg'].items()}).astype(float)
    pb = X.pos.map({p: v['b'] for p, v in pri['ppg'].items()}).astype(float)
    pp = pa + pb * X.price.astype(float)
    gw = X.gws_season.astype(float)
    X['ppg_shr'] = (gw * X.ppg_season.astype(float) + K_PPG * pp) / (gw + K_PPG)
    X['actionable'] = X.starts_3.astype(float) >= 2
    return X


def medians(T, cols):
    return {c: float(T[c].astype(float).median()) for c in cols}


def filled(X, cols, med):
    return X[cols].astype(float).fillna(pd.Series({c: med[c] for c in cols}))


def nice(v):
    return 0.0 if v == 0 or not np.isfinite(v) else float(f'{float(v):.2g}')


# ------------------------------------------------------------------ models
def full_ridge(T, V, med):
    pred = np.zeros(len(V))
    for p in POS:
        cs = BY_POS[p]
        mt, mv = (T.pos == p).to_numpy(), (V.pos == p).to_numpy()
        sc = StandardScaler().fit(filled(T[mt], cs, med))
        m = RidgeCV(alphas=np.logspace(-1, 4, 12)).fit(sc.transform(filled(T[mt], cs, med)), T.loc[mt, Y])
        pred[mv] = m.predict(sc.transform(filled(V[mv], cs, med)))
    return pred


def gbm(T, V, med):
    pred = np.zeros(len(V))
    for p in POS:
        cs = BY_POS[p]
        mt, mv = (T.pos == p).to_numpy(), (V.pos == p).to_numpy()
        g = HistGradientBoostingRegressor(max_iter=300, learning_rate=0.05, max_leaf_nodes=15, min_samples_leaf=100,
                                          random_state=0).fit(filled(T[mt], cs, med), T.loc[mt, Y])
        pred[mv] = g.predict(filled(V[mv], cs, med))
    return pred


def lasso_top(T, med, k=8):
    out = {}
    for p in POS:
        cs = BY_POS[p]
        m = (T.pos == p).to_numpy()
        X = StandardScaler().fit_transform(filled(T[m], cs, med))
        y = T.loc[m, Y].to_numpy(float)
        cv = list(GroupKFold(n_splits=5).split(X, y, T.loc[m, 'pid']))
        las = LassoCV(cv=cv, alphas=np.logspace(-3, 0.5, 40), max_iter=50000).fit(X, y)
        coef = pd.Series(np.abs(las.coef_), index=cs).sort_values(ascending=False, kind='stable')
        out[p] = [f for f in coef.index[:k] if coef[f] > 0]
    return out


def keep_both(a, b):
    out = {}
    for p in POS:
        k = [f for f in a[p] if f in b[p]]
        for f in a[p] + b[p]:
            if len(k) >= 3:
                break
            if f not in k:
                k.append(f)
        out[p] = k
    return out


def reduced_ridge(T, V, comps, med):
    pred = np.zeros(len(V))
    for p in POS:
        cs = comps[p]
        mt, mv = (T.pos == p).to_numpy(), (V.pos == p).to_numpy()
        sc = StandardScaler().fit(filled(T[mt], cs, med))
        m = Ridge(alpha=10.0).fit(sc.transform(filled(T[mt], cs, med)), T.loc[mt, Y])
        pred[mv] = m.predict(sc.transform(filled(V[mv], cs, med)))
    return pred


def fit_card(T, comps, med, nb):
    """Points card per position, all points in TENTHS of a point (integers)."""
    card = {}
    for p in POS:
        cs = comps[p]
        m = (T.pos == p).to_numpy()
        X = filled(T[m], cs, med)
        y = T.loc[m, Y].to_numpy(float)
        edges = {f: sorted(set(nice(q) for q in np.quantile(X[f], QSETS[nb]))) for f in cs}
        bands = {f: np.searchsorted(edges[f], X[f].to_numpy(), side='right') for f in cs}
        ref = {f: int(np.searchsorted(edges[f], [float(np.median(X[f]))], side='right')[0]) for f in cs}
        cols, names = [], []
        for f in cs:
            for b in range(len(edges[f]) + 1):
                if b != ref[f]:
                    cols.append((bands[f] == b).astype(float))
                    names.append((f, b))
        Z = np.column_stack(cols) if cols else np.zeros((m.sum(), 0))
        coef = dict(zip(names, Ridge(alpha=10.0).fit(Z, y).coef_))
        comp = []
        for f in cs:
            k = len(edges[f]) + 1
            vals = np.array([coef.get((f, b), 0.0) for b in range(k)])
            w = np.array([max(float((bands[f] == b).sum()), 1e-6) for b in range(k)])
            up = spearmanr(X[f].to_numpy(), y)[0] >= 0
            vals = IsotonicRegression(increasing=bool(up)).fit(np.arange(k), vals, sample_weight=w).predict(np.arange(k))
            vals = vals - vals[ref[f]]
            pts = [int(np.round(10 * v)) for v in vals]
            if any(pts):
                comp.append({'feature': f, 'edges': edges[f], 'points': pts})
        tot = np.zeros(m.sum(), dtype=np.int64)
        for c in comp:
            tot += np.asarray(c['points'], dtype=np.int64)[np.searchsorted(c['edges'], X[c['feature']].to_numpy(), side='right')]
        card[p] = {'base': int(np.round(10 * y.mean() - tot.mean())), 'components': comp}
    return card


def card_tenths(X, card, med):
    out = np.zeros(len(X), dtype=np.int64)
    for p in POS:
        m = (X.pos == p).to_numpy()
        if not m.any():
            continue
        tot = np.full(m.sum(), card[p]['base'], dtype=np.int64)
        for c in card[p]['components']:
            x = X.loc[m, c['feature']].astype(float).fillna(med[c['feature']]).to_numpy()
            tot += np.asarray(c['points'], dtype=np.int64)[np.searchsorted(c['edges'], x, side='right')]
        out[m] = tot
    return out


def cal_slope(pred, y):
    pred, y = np.asarray(pred, float), np.asarray(y, float)
    cuts = np.quantile(pred, np.arange(1, 10) / 10)
    d = np.searchsorted(cuts, pred, side='right')
    mp = [pred[d == k].mean() for k in range(10) if (d == k).any()]
    my = [y[d == k].mean() for k in range(10) if (d == k).any()]
    return float(np.polyfit(mp, my, 1)[0])


def scores(V, pred, points=True):
    a = V.actionable.to_numpy()
    y = V[Y].to_numpy(float)
    pred = np.asarray(pred, float)
    r = {'rho_act': float(spearmanr(pred[a], y[a])[0]), 'rho_all': float(spearmanr(pred, y)[0])}
    if points:
        r.update(mae_act=float(np.abs(y[a] - pred[a]).mean()), mae_all=float(np.abs(y - pred).mean()), slope=cal_slope(pred, y))
    return r


# ------------------------------------------------------------------ labels
def label_params(base, **kw):
    p = dict(base)
    p.update(kw)
    return p


def search_labels(D, E, lv_dir, log):
    """Rules (each applied with thresholds set on the training season and scored on the other, both directions):
      sizes    MUST_N = 5: the five in-form players with the highest level.  In form: rank <= BUY_N among all players by
               level AND a secure starter (2+ starts in the last 3) to enter; stays while rank <= STAY_N.  BUY_N in 8-40
               = the entry rank whose training Buy list (Buy + Must have) averages closest to 15 a week; admissible if
               10-20.  WATCH_N (step 5) matches v1's Watch count; '-' = no minutes in the last 3 or level <= DASH_LEVEL
               (step 0.5) matching v1's share of '-' (0-1 boxes)
      stay     hysteresis h in 5, 10, 15 kept only if it cuts Buy-list churn >= 20% while costing <= 0.25 raw next-3
               points of Buy-list quality in BOTH directions; the smallest such h, else none
      Trending 27 rules: rank within 10, 20 or 40 places below BUY_N, level up >= 0.5, 1.0 or 2.0 points on the
               previous decision, demand none / price rise in the last 3 gameweeks / price rise or more transfers in
               than the week before.  Admissible if 0.3-4 a week in both directions; best worse-direction harmonic
               mean of conversion (own Buy within 3) and recall (own Buy entries flagged in the 3 weeks before)
      Sell     the v3 replacement design (3-decision window after leaving form; Sell when the mean expected next-3 of
               affordable in-form players of his position, price <= his + 0.5m, exceeds his own by >= GAP).  GAP in
               0-4 x SELL_WEEKS 1-2; admissible if in both directions Sell - kept > 0, Sell - Hold > 0, mean Sell lag <=
               v1's + 1 week, Sell and Hold >= 0.5 a week; lowest worse-direction 'sold then scored' (6+ in the next 3)
               wins (ties: smaller GAP)
    """
    dev = DEV_PAIR
    v1lab = v2.v1_labels(D)
    Et = {s: E[E.season == s] for s in dev}
    rk = {tr: v3.ranks(D, lv_dir[tr]) for tr in dev}
    base = {'MUST_N': 5, 'MUST_BY': 'level', 'ENTRY_WEEKS': 1, 'ENTRY_SECURE': True, 'WINDOW': 3, 'REPL_PRICE': 0.5,
            'GAP': 1e9, 'SELL_WEEKS': 1, 'WATCH_N': 0, 'DASH_LEVEL': -1e9, 'TREND': {'kind': 'v1'}}

    def lab(tr, p):
        return v3.labels(D, lv_dir[tr], p, ZERO_CURVE, v1lab).lab

    def sizes(tr, h, rows=None, lv=None, rks=None):
        rows = Et[tr] if rows is None else rows
        lv = lv_dir[tr] if lv is None else lv
        rks = rk[tr] if rks is None else rks
        best = None
        for b in range(8, 41):
            L = v3.labels(D, lv, label_params(base, BUY_N=b, STAY_N=b + h), ZERO_CURVE, v1lab).lab
            sz = v3.per_week(rows, L, ('Buy', 'Must have'))
            if best is None or abs(sz - 15) < best[0] - 1e-12:
                best = (abs(sz - 15), b, sz, L)
        _, b, sz, L = best
        v1w = v3.per_week(rows, v1lab, ['Watch'])
        free = ~L.isin(('Buy', 'Must have'))
        w = min(range(b + 5, 301, 5), key=lambda w_: (abs(float(((rks <= w_) & free).loc[rows.index].groupby([rows.season, rows.g]).sum().mean()) - v1w), w_))
        share = float((v1lab.loc[rows.index] == v3.DASH).mean())
        m0 = rows.mins_3.astype(float) == 0
        dl = min(np.arange(-5.0, 15.01, 0.5), key=lambda t: (abs(float((m0 | (lv.loc[rows.index] <= t)).mean()) - share), t))
        return {'BUY_N': b, 'STAY_N': b + h, 'WATCH_N': int(w), 'DASH_LEVEL': float(dl)}, sz

    res = {}
    for h in (0, 5, 10, 15):
        for tr, te in itertools.permutations(dev):
            t_, sz = sizes(tr, h)
            L = lab(tr, label_params(base, **t_))
            Dte = D[D.season == te]
            churn = v3.buy_churn(Dte, L.loc[Dte.index])
            q = float(Et[te][L.loc[Et[te].index].isin(('Buy', 'Must have'))][Y].mean())
            res[(h, tr)] = (t_, sz, churn, q)
            log.add('8 sizes and stay rule', f'hysteresis={h}', f'{tr}->{te}', train_buylist_per_week=sz, churn=churn, buylist_next3=q,
                    buylist_per_week=v3.per_week(Et[te], L, ('Buy', 'Must have')), **t_)
    ok = [h for h in (5, 10, 15) if all(10 <= res[(h, tr)][1] <= 20 and res[(h, tr)][2] <= 0.8 * res[(0, tr)][2] and
                                        res[(h, tr)][3] >= res[(0, tr)][3] - 0.25 for tr in dev)]
    h = min(ok) if ok else 0
    log.add('8 sizes and stay rule', f'chosen hysteresis={h}', 'rule', qualifying='|'.join(map(str, ok)) or 'none')
    thr = {tr: res[(h, tr)][0] for tr in dev}
    best = None
    for w, r_, dmd in itertools.product((10, 20, 40), (0.5, 1.0, 2.0), ('none', 'price', 'price_or_transfers')):
        tv = {'kind': 'below', 'below': w, 'rise': r_, 'demand': dmd}
        f1s, okk = [], True
        for tr, te in itertools.permutations(dev):
            L = lab(tr, label_params(base, **thr[tr], TREND=tv))
            conv, rec = v3.trend_metrics(D, L, te)
            pw = v3.per_week(Et[te], L, ['Trending'])
            f1 = 2 * conv * rec / (conv + rec) if conv + rec > 0 else 0.0
            log.add('9 Trending', f'below={w}, rise={r_}, demand={dmd}', f'{tr}->{te}', conversion=conv, recall=rec, f1=f1, per_week=pw)
            okk &= bool(0.3 <= pw <= 4.0)
            f1s.append(f1)
        if okk and (best is None or min(f1s) > best[0] + 1e-12):
            best = (min(f1s), tv)
    trend = best[1] if best else {'kind': 'v1'}
    log.add('9 Trending', 'chosen ' + json.dumps(trend, sort_keys=True), 'rule')
    from .v3eval import sell_events
    v1lag = {}
    for s in dev:
        ev = sell_events(D, v1lab, [s])
        v1lag[s] = float(ev[ev.idx.isin(Et[s].index)].lag.mean())
    grid = {}
    for G, P in itertools.product((0.0, 1.0, 2.0, 3.0, 4.0), (1, 2)):
        rr = []
        for tr, te in itertools.permutations(dev):
            L = lab(tr, label_params(base, **thr[tr], TREND=trend, GAP=G, SELL_WEEKS=P))
            W = v3.recent(D, L, ('Buy', 'Must have', 'Hold'), 3)
            gap = v3.realized_gap(D, L)
            e = Et[te]
            w_, le, g_ = W.loc[e.index], L.loc[e.index], gap.loc[e.index]
            ev = sell_events(D, L, [te])
            ev = ev[ev.idx.isin(e.index)] if len(ev) else ev
            r = {'sell_minus_kept': g_[w_ & (le == 'Sell')].mean() - g_[w_ & le.isin(['Buy', 'Must have', 'Hold'])].mean(),
                 'sell_minus_hold': g_[w_ & (le == 'Sell')].mean() - g_[w_ & (le == 'Hold')].mean(),
                 'lag': float(ev.lag.mean()) if len(ev) else np.nan, 'v1_lag': v1lag[te],
                 'sold_then_scored': float(e.high3[le == 'Sell'].mean()),
                 'sell_per_week': v3.per_week(e, L, ['Sell']), 'hold_per_week': v3.per_week(e, L, ['Hold'])}
            rr.append(r)
            log.add('10 Sell', f'gap>={G}, sell weeks={P}', f'{tr}->{te}', **r)
        okk = all(r['sell_minus_kept'] > 0 and r['sell_minus_hold'] > 0 and r['lag'] <= r['v1_lag'] + 1.0 and
                  r['sell_per_week'] >= 0.5 and r['hold_per_week'] >= 0.5 for r in rr)
        grid[(G, P)] = (okk, max(r['sold_then_scored'] for r in rr))
    el = sorted([(v[1], k[0], k[1]) for k, v in grid.items() if v[0]])
    G, P = (el[0][1], el[0][2]) if el else (0.0, 1)
    log.add('10 Sell', f'chosen gap>={G}, sell weeks={P}', 'rule', eligible=len(el))
    choice = {'h': h, 'TREND': trend, 'GAP': float(G), 'SELL_WEEKS': int(P)}
    return base, thr, choice, sizes


# ------------------------------------------------------------------ driver
def main(write=True):
    log = Log()
    D0 = common.load()
    D0 = D0[D0.season.isin(DEV_PAIR)].copy()
    lv3 = v3.apply(D0).level
    C2 = v2.components(D0).score
    pri, X, med, sel, cards, lv_dir, base_tabs = {}, {}, {}, {}, {}, {}, {}
    for tr in DEV_PAIR:
        T0 = D0[(D0.season == tr) & D0['eval'] & D0[Y].notna()]
        pri[tr] = fit_priors(T0)
        X[tr] = prepare(D0, pri[tr])
        T = X[tr].loc[T0.index]
        med[tr] = medians(T, CANDIDATES)
        sel[tr] = lasso_top(T, med[tr])
        log.add('3 lasso top-8', 'raw target', f'fit {tr}', **{p: '|'.join(sel[tr][p]) for p in POS})
        base_tabs[tr] = v4eval.baseline_table(T0)
    comps = keep_both(sel[DEV_PAIR[0]], sel[DEV_PAIR[1]])
    log.add('3 kept in both seasons', 'raw target', 'both', **{p: '|'.join(comps[p]) for p in POS})
    obj = {}
    for tr, te in itertools.permutations(DEV_PAIR):
        Xt = X[tr]
        T = Xt[(Xt.season == tr) & Xt['eval'] & Xt[Y].notna()]
        V = Xt[(Xt.season == te) & Xt['eval'] & Xt[Y].notna()]
        d = f'{tr}->{te}'
        for nm, sc in (('minutes a gameweek, last 3', V.mins_3), ('points a gameweek, season', V.ppg_season), ('price', V.price),
                       ('v1 box count', V.boxes), ('v1 three-week box sum', V.s3), ('v2 score', C2.loc[V.index]),
                       ('v3 level (fitted on both seasons)', lv3.loc[V.index])):
            log.add('1 comparators', nm, d, **scores(V, sc.to_numpy(float), points=False))
        log.add('1 comparators', '3 x season points a gameweek', d, **scores(V, 3 * V.ppg_season.to_numpy(float)))
        log.add('1 comparators', 'position x price-band starter mean', d, **scores(V, v4eval.baseline_pred(V, base_tabs[tr])))
        log.add('2 full ridge', 'all candidates', d, **scores(V, full_ridge(T, V, med[tr])))
        log.add('2 gradient boosting', 'all candidates (sanity check)', d, **scores(V, gbm(T, V, med[tr])))
        log.add('3 reduced ridge', 'kept components', d, **scores(V, reduced_ridge(T, V, comps, med[tr])))
        for nb in sorted(QSETS):
            card = fit_card(T, comps, med[tr], nb)
            s_ = scores(V, card_tenths(V, card, med[tr]) / 10)
            obj[(nb, tr)] = s_
            log.add('4 card', f'bands={nb}', d, **s_, components=sum(len(card[p]['components']) for p in POS))
    elig = [nb for nb in QSETS if all(0.8 <= obj[(nb, tr)]['slope'] <= 1.2 for tr in DEV_PAIR)]
    mean = {nb: float(np.mean([obj[(nb, tr)]['rho_act'] for tr in DEV_PAIR])) for nb in QSETS}
    top = max(mean[nb] for nb in elig) if elig else None
    nb = min(nb for nb in elig if mean[nb] >= top - 0.001) if elig else 4
    log.add('4 card', f'chosen bands={nb}', 'rule', eligible='|'.join(map(str, elig)) or 'none', objective=mean[nb])
    E = D0[D0['eval'] & D0[Y].notna()]
    for tr in DEV_PAIR:
        T = X[tr][(X[tr].season == tr) & X[tr]['eval'] & X[tr][Y].notna()]
        cards[tr] = fit_card(T, comps, med[tr], nb)
        lv_dir[tr] = pd.Series(card_tenths(X[tr], cards[tr], med[tr]) / 10, index=D0.index)
    base, thr, choice, sizes = search_labels(D0, E, lv_dir, log)
    gate = {}
    v1lab = v2.v1_labels(D0)
    for tr, te in itertools.permutations(DEV_PAIR):
        p = label_params(base, **thr[tr], TREND=choice['TREND'], GAP=choice['GAP'], SELL_WEEKS=choice['SELL_WEEKS'])
        R = v3.labels(D0, lv_dir[tr], p, ZERO_CURVE, v1lab)
        sets = {'v1': {'lab': v1lab, 'key': D0.s3.astype(float)}, 'v4': {'lab': R.lab, 'level': lv_dir[tr], 'key': lv_dir[tr]}}
        gate[f'{tr}->{te}'] = v4eval.evaluate(D0, sets, [te], base_tabs[tr])
        g = gate[f'{tr}->{te}']
        log.add('11 gate', 'P1-P3 and guardrails', f'{tr}->{te}', P1=g['P1']['pass'], P2=g['P2']['pass'], P3=g['P3']['pass'],
                guardrails=g['guardrails']['pass'], passed=g['pass'])
    passed = all(g['pass'] for g in gate.values())
    # final fit on both development seasons (always computed, frozen only if the gate passed)
    T0 = E
    pri_f = fit_priors(T0)
    Xf = prepare(D0, pri_f)
    med_f = medians(Xf.loc[T0.index], CANDIDATES)
    card_f = fit_card(Xf.loc[T0.index], comps, med_f, nb)
    lv_f = pd.Series(card_tenths(Xf, card_f, med_f) / 10, index=D0.index)
    t_f, _ = sizes(None, choice['h'], rows=E, lv=lv_f, rks=v3.ranks(D0, lv_f))
    lab_f = label_params(base, **t_f, TREND=choice['TREND'], GAP=choice['GAP'], SELL_WEEKS=choice['SELL_WEEKS'], HYSTERESIS=choice['h'])
    bt_f = v4eval.baseline_table(T0)
    feats = sorted({c['feature'] for p in POS for c in card_f[p]['components']})
    params = {'priors': pri_f, 'M0': M0, 'K_PPG': K_PPG, 'fill': {f: med_f[f] for f in feats}, 'card': card_f, 'bands': nb,
              'quantiles': list(QSETS[nb]), 'labels': lab_f, 'baseline': bt_f, 'names': {f: NAMES[f] for f in feats},
              'components_kept': comps, 'gate_passed': passed}
    L = pd.DataFrame(log.rows)
    params['configurations_tried'] = int(len(L[~L.direction.isin(['rule', 'both']) & ~L.step.str.startswith('11')]
                                         .drop_duplicates(['step', 'config'])) + CONFIG_SCRATCH)
    if write:
        L.to_csv(os.path.join(paths.OUT, 'v4_search_log.csv'), index=False)
        with open(os.path.join(paths.OUT, 'v4_params.json'), 'w') as fh:
            json.dump(params, fh, indent=1, sort_keys=True)
        paths.ensure(paths.TABLES)
        with open(os.path.join(paths.TABLES, 'v4_gate.json'), 'w') as fh:
            json.dump(v4eval.clean({'passed': passed, 'directions': gate, 'choice': choice, 'bands': nb,
                                    'cards_by_direction': cards, 'thresholds_by_direction': thr}), fh, indent=1)
        print(f'v4 search: {len(L)} log rows, {params["configurations_tried"]} configurations; bands {nb}; '
              f'labels {lab_f}; GATE {"PASSED" if passed else "FAILED"}')
    return params, L, gate

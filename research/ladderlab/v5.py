"""Rules v5 on the decision-row DataFrame (pandas).  The plain-Python reference is ladderlab/v5rules.py.

LEVEL = expected raw points over the next three gameweeks, in tenths of a point for ranking: either the banded card of
v4 (ladderlab/v4search.fit_card) or a linear 'ridge card' (base + w x (value - centre) per component; a typical secure
starter of the position sits at the centre of every component).  Inputs as v4 (shrunk xGI, shrunk season ppg, next
gameweek's fixture only).

LABELS by position tiers.  rank_pos = rank within the position that gameweek by level (ties: season ppg, then id).
  in form      enters when rank_pos <= B[pos] and a secure starter (2+ starts in the last 3); stays while
               rank_pos <= B[pos] + H[pos]
  Must have    each gameweek: the best in-form player of each position in MUST_SLOTS, then the in-form players with the
               highest level above their position's typical secure starter (rel), until MUST_N;  other in-form: Buy
  Hold / Sell  the WINDOW decisions after the last in-form one; expected gap (tenths) = mean level of this week's
               in-form players of his position costing <= his price + 0.5m, minus his level; Sell when >= GAP (shown
               SELL_WEEKS decisions, then the window closes); else Hold
  Trending     not in form, not in an open window: B < rank_pos <= B + TW, level up >= RISE on the previous decision,
               and the demand condition
  Watch        rank_pos <= int(WATCH_K x B[pos] + 0.5)
  -            no minutes in the last 3, or level <= DASH_LEVEL
  N            everyone else
VALUE (display): level minus the mean level of the other secure starters of his position and price band that week.
FORM (display): points over the last three gameweeks minus his level three decisions earlier (what he was expected to
score in them); hot >= +FORM_BAND, cold <= -FORM_BAND.
"""
import numpy as np
import pandas as pd

from . import v4search

DASH = '–'
GOOD = ('Buy', 'Must have')
POS = ('GKP', 'DEF', 'MID', 'FWD')


def sig3(x):
    return 0.0 if x == 0 or not np.isfinite(x) else float(f'{float(x):.3g}')


# ------------------------------------------------------------------ linear ridge card
def fit_linear(T, comps):
    """Per position: centres (median over secure starters), weights in natural units (ridge with CV alpha on
    standardised inputs, back-transformed, 3 significant digits), base = expected next 3 at the centres (0.1)."""
    from sklearn.linear_model import RidgeCV
    card = {}
    for p in POS:
        cs = comps[p]
        m = (T.pos == p).to_numpy()
        A = T[m & (T.starts_3.astype(float) >= 2).to_numpy()]
        cen = {f: sig3(float(A[f].astype(float).median())) for f in cs}
        X = T.loc[m, cs].astype(float).fillna(pd.Series(cen))
        y = T.loc[m, 'pts_next3'].to_numpy(float)
        mu, sd = X.mean(), X.std(ddof=0).replace(0, 1)
        r = RidgeCV(alphas=np.logspace(-1, 4, 12)).fit((X - mu) / sd, y)
        w = {f: sig3(r.coef_[j] / sd[f]) for j, f in enumerate(cs)}
        pred_at_mean = float(y.mean())
        base = pred_at_mean - sum(w[f] * (mu[f] - cen[f]) for f in cs)
        card[p] = {'base': float(np.round(base, 1)), 'components': [{'feature': f, 'centre': cen[f], 'weight': w[f]} for f in cs]}
    return card


def linear_tenths(X, card):
    out = np.zeros(len(X), dtype=np.int64)
    for p in POS:
        m = (X.pos == p).to_numpy()
        if not m.any():
            continue
        lv = np.full(m.sum(), card[p]['base'])
        for c in card[p]['components']:
            x = X.loc[m, c['feature']].astype(float).fillna(c['centre']).to_numpy()
            lv = lv + c['weight'] * (x - c['centre'])
        out[m] = np.floor(10 * lv + 0.5).astype(np.int64)
    return out


def level_tenths(X, model):
    if model['kind'] == 'linear':
        return linear_tenths(X, model['card'])
    return v4search.card_tenths(X, model['card'], model['fill'])


# ------------------------------------------------------------------ labels
def ranks_within(D, tenths):
    t = pd.DataFrame({'season': D.season.to_numpy(), 'g': D.g.to_numpy(), 'pos': D.pos.to_numpy(), 'lv': np.asarray(tenths),
                      'ppg': D.ppg_season.astype(float).fillna(0).to_numpy(), 'el': D.element.to_numpy()}, index=D.index)
    t = t.sort_values(['season', 'g', 'pos', 'lv', 'ppg', 'el'], ascending=[True, True, True, False, False, True], kind='stable')
    t['r'] = t.groupby(['season', 'g', 'pos']).cumcount() + 1
    return t.r.reindex(D.index).to_numpy()


def rel_level(D, tenths):
    lv = pd.Series(np.asarray(tenths) / 10, index=D.index)
    sec = D.starts_3.astype(float) >= 2
    med = lv.where(sec).groupby([D.season, D.g, D.pos]).transform('median')
    return (lv - med).to_numpy()


def labels(D, tenths, p):
    """Labels for every row of D (aligned to D.index): lab, rank_pos, inform, egap (tenths), rel."""
    order = D.sort_values(['season', 'element', 'g'], kind='stable').index
    X = D.loc[order]
    tn = pd.Series(np.asarray(tenths), index=D.index).loc[order].to_numpy()
    rk = pd.Series(ranks_within(D, tenths), index=D.index).loc[order].to_numpy()
    rel = pd.Series(rel_level(D, tenths), index=D.index).loc[order].to_numpy()
    pos = X.pos.to_numpy()
    B = np.array([p['B'][q] for q in pos])
    H = np.array([p['H'][q] for q in pos])
    se, el, gw = X.season.to_numpy(), X.element.to_numpy(), X.g.to_numpy()
    newp = np.r_[True, (se[1:] != se[:-1]) | (el[1:] != el[:-1])]
    secure = (X.starts_3.astype(float) >= 2).to_numpy()
    n = len(X)
    inform = np.zeros(n, bool)
    since = np.full(n, 10 ** 6)
    st, last = False, -1
    for j in range(n):
        if newp[j]:
            st, last = False, -1
        st = bool(rk[j] <= B[j] + H[j]) if st else bool(rk[j] <= B[j] and secure[j])
        inform[j] = st
        if st:
            last, since[j] = j, 0
        elif last >= 0:
            since[j] = j - last
    must = np.zeros(n, bool)
    wk = pd.DataFrame({'season': se, 'g': gw, 'pos': pos, 'rk': rk, 'rel': rel, 'el': el, 'on': inform})
    on = wk[wk.on]
    for _, grp in on.groupby(['season', 'g'], sort=False):
        pick = []
        for q in p['MUST_SLOTS']:
            gq = grp[grp.pos == q]
            if len(gq):
                pick.append(gq.rk.idxmin())
        rest = grp.drop(index=pick).sort_values(['rel', 'rk', 'el'], ascending=[False, True, True], kind='stable')
        for ix in rest.index:
            if len(pick) >= p['MUST_N']:
                break
            pick.append(ix)
        must[np.asarray(pick[:p['MUST_N']], dtype=int)] = True
    window = (~inform) & (since >= 1) & (since <= p['WINDOW'])
    egap = np.full(n, np.nan)
    price = X.price.to_numpy(float)
    keyw = pd.MultiIndex.from_arrays([se, gw, pos])
    codes, _ = pd.factorize(keyw)
    for c in np.unique(codes[window]):
        idx = np.flatnonzero(codes == c)
        mem = idx[inform[idx]]
        if not len(mem):
            continue
        for i in idx[window[idx]]:
            ok = mem[(price[mem] <= price[i] + p['REPL_PRICE'] + 1e-9) & (mem != i)]
            if len(ok):
                egap[i] = float(tn[ok].sum()) / len(ok) - tn[i]
    tr = p['TREND']
    price_up = X.price_rise_3.to_numpy(float) > 0
    tin = X.tin_pct.to_numpy(float)
    mins3 = X.mins_3.to_numpy(float)
    watch = np.array([int(p['WATCH_K'] * p['B'][q] + 0.5) for q in pos])
    lab = np.empty(n, dtype=object)
    sell_left, closed = 0, False
    for j in range(n):
        if newp[j]:
            sell_left, closed = 0, False
        if inform[j]:
            lab[j] = 'Must have' if must[j] else 'Buy'
            sell_left, closed = 0, False
            continue
        if sell_left > 0:
            lab[j] = 'Sell'
            sell_left -= 1
            closed = closed or sell_left == 0
            continue
        if window[j] and not closed:
            if egap[j] == egap[j] and egap[j] >= 10 * p['GAP'] - 1e-9:
                lab[j] = 'Sell'
                sell_left = p['SELL_WEEKS'] - 1
                closed = sell_left == 0
            else:
                lab[j] = 'Hold'
            continue
        prev = not newp[j]
        if tr['demand'] == 'none':
            dem = True
        elif tr['demand'] == 'price':
            dem = bool(price_up[j])
        else:
            dem = bool(price_up[j]) or (prev and tin[j] == tin[j] and tin[j - 1] == tin[j - 1] and tin[j] > tin[j - 1])
        rise_ok = prev and (tn[j] - tn[j - 1]) >= int(round(10 * tr['rise']))
        if B[j] < rk[j] <= B[j] + tr['below'] and rise_ok and dem:
            lab[j] = 'Trending'
        elif rk[j] <= watch[j]:
            lab[j] = 'Watch'
        elif mins3[j] == 0 or tn[j] <= int(round(10 * p['DASH_LEVEL'])):
            lab[j] = DASH
        else:
            lab[j] = 'N'
    out = pd.DataFrame({'lab': lab, 'rank_pos': rk, 'inform': inform, 'egap': egap, 'rel': rel, 'tenths': tn}, index=order)
    return out.reindex(D.index)


# ------------------------------------------------------------------ display
def value(D, tenths, band_edges):
    """Computed in integer tenths (exact sums), rounded half up to a tenth."""
    t = pd.Series(np.asarray(tenths, dtype=np.int64), index=D.index)
    band = np.zeros(len(D), dtype=int)
    for q, e in band_edges.items():
        m = (D.pos == q).to_numpy()
        band[m] = np.searchsorted(e, D.price.to_numpy(float)[m], side='right')
    sec = (D.starts_3.astype(float) >= 2)
    key = [D.season, D.g, D.pos, pd.Series(band, index=D.index)]
    own_t = t.where(sec, 0)
    S = own_t.groupby(key).transform('sum')
    k = sec.astype(int).groupby(key).transform('sum')
    o = sec.astype(int)
    d = t - (S - own_t) / (k - o).replace(0, np.nan)
    return np.floor(d + 0.5) / 10


def form(D, tenths, band=4.0):
    """Points over the last three gameweeks minus the level three decisions earlier; NaN when that row is missing."""
    t = pd.DataFrame({'season': D.season, 'element': D.element, 'g': D.g, 'lt': np.asarray(tenths, dtype=float),
                      'p3t': np.round(30 * D.pts_3.astype(float))}, index=D.index).sort_values(['season', 'element', 'g'])
    grp = t.groupby(['season', 'element'])
    lag_t, lag_g = grp.lt.shift(3), grp.g.shift(3)
    ft = (t.p3t - lag_t).where(lag_g == t.g - 3)              # tenths, exact
    bt = round(10 * band)
    cat = np.where(ft >= bt, 'hot', np.where(ft <= -bt, 'cold', np.where(ft.notna(), 'as expected', '')))
    return pd.DataFrame({'form': ft / 10, 'form_cat': cat}, index=t.index).reindex(D.index)


# ------------------------------------------------------------------ apply, reasons, face validity, run length
def load_params():
    import json
    import os
    from . import paths
    with open(os.path.join(paths.OUT, 'v5_params.json')) as fh:
        return json.load(fh)


def apply(D, P=None):
    P = P or load_params()
    X = v4search.prepare(D, P['priors'])
    t = level_tenths(X, P['model'])
    R = labels(D, t, P['labels'])
    R['level'] = t / 10
    R['value'] = value(D, t, P['value_band_edges'])
    R = R.join(form(D, t, P['form_band']))
    return R, X


def why(X, i, P):
    r = X.loc[i]
    c = P['model']['card'][r.pos]
    parts = [f"base {c['base']:.1f} (typical secure {r.pos} starter)"]
    for k in c['components']:
        x = r[k['feature']]
        x = k['centre'] if x != x else float(x)
        parts.append(f"{k['weight'] * (x - k['centre']):+.1f} {P['names'][k['feature']]} = {x:.3g} (typical {k['centre']:g})")
    return ' | '.join(parts)


def face_validity(names=('Haaland', 'B.Fernandes', 'Palmer', 'Evanilson', 'Gabriel', 'Bogle', 'Verbruggen')):
    import json
    import os
    from . import common, paths, v2
    P = load_params()
    D = common.load()
    S = D[D.season == paths.CURRENT_SEASON].copy()
    R, X = apply(S, P)
    v1 = v2.v1_labels(S)
    out = {'histories': {}, 'top5_by_position': {}}
    for nm in names:
        ix = S.index[S.player == nm]
        if len(ix):
            out['histories'][nm] = {'pos': S.pos[ix[0]], 'price_now': float(S.price[ix[-1]]), 'rows': [
                {'gw': int(S.g[i]), 'v1': v1[i], 'v5': R.lab[i], 'level': float(R.level[i]), 'rank_in_position': int(R.rank_pos[i]),
                 'form': None if pd.isna(R.form[i]) else float(R.form[i]), 'form_cat': R.form_cat[i]} for i in ix]}
    last = int(S.g.max())
    W = S[S.g == last]
    for q in POS:
        Wq = W[W.pos == q].assign(r=R.rank_pos).sort_values('r').head(5)
        out['top5_by_position'][q] = [{'rank': int(R.rank_pos[i]), 'player': S.player[i], 'price': float(S.price[i]), 'v1': v1[i],
                                       'v5': R.lab[i], 'level': float(R.level[i]), 'value': None if pd.isna(R.value[i]) else float(R.value[i]),
                                       'form': None if pd.isna(R.form[i]) else float(R.form[i]), 'form_cat': R.form_cat[i],
                                       'why': why(X, i, P)} for i in Wq.index]
    out['gameweek'] = last
    with open(os.path.join(paths.TABLES, 'v5_face_validity.json'), 'w') as fh:
        json.dump(out, fh, indent=1, ensure_ascii=False)
    return out


def run_length():
    """P(still in form next week) and mean next-3 points by weeks in form, v1 (Buy/Must have) and v5 (in form), on the
    development seasons (v5 with the both-season fit, in-sample)."""
    import os
    from . import common, paths, v2
    P = load_params()
    D = common.load()
    D = D[D.season.isin(v4search.DEV_PAIR)].copy()
    R, _ = apply(D, P)
    rows = []
    for tag, on in (('v1', v2.v1_labels(D).isin(GOOD)), ('v5', R.inform.astype(bool))):
        t = D[['season', 'element', 'g', 'eval', 'pts_next3']].assign(on=on.to_numpy()).sort_values(['season', 'element', 'g'])
        run = np.zeros(len(t), int)
        k, pk, pon = 0, None, False
        for j, (key, o) in enumerate(zip(zip(t.season, t.element), t.on)):
            k = k + 1 if (o and key == pk and pon) else (1 if o else 0)
            run[j], pk, pon = k, key, o
        t['run'] = np.minimum(run, 6)
        grp = t.groupby(['season', 'element'])
        t['next_on'], t['next_g'] = grp.on.shift(-1), grp.g.shift(-1)
        ok = t.on & t['eval'] & t.next_on.notna() & (t.next_g == t.g + 1)
        for r_, g_ in t[ok].groupby('run'):
            rows.append({'rule': tag, 'weeks_in_form': f'{r_}' if r_ < 6 else '6+', 'p_still_next_week': float(g_.next_on.mean()),
                         'mean_next3': float(g_.pts_next3.mean()), 'rows': int(len(g_))})
    T = pd.DataFrame(rows)
    T.to_csv(os.path.join(paths.TABLES, 'v5_run_length.csv'), index=False)
    return T

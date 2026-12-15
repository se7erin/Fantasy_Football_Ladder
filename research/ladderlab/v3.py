"""Rules v3 on the decision-row DataFrame: labels from the level (the points card) and its direction.  The plain-Python
reference is ladderlab/v3rules.py; tests/test_v3.py checks that both give identical labels on every season.

Rank: players of the gameweek ordered by level (high first), ties broken by season points per gameweek (high first)
and then by player id (low first); rank 1 is the best.  Per player, rows in gameweek order within a season (the
previous row is the previous decision, as in v1):
  in form      enters when rank <= BUY_N in this row (ENTRY_WEEKS = 1) or in this and the previous row (ENTRY_WEEKS =
               2); stays while rank <= STAY_N (STAY_N = BUY_N when there is no hysteresis)
  Must have    the MUST_N best-ranked in-form players of the gameweek          (other in-form players = Buy)
  Hold / Sell  the WINDOW rows after his last in-form row.  Expected raw next-3 = level + a_pos + b_pos x price.
               Expected gap = mean expected raw next-3 of the in-form players of his position that gameweek costing at
               most his price + 0.5m, minus his own.  Sell when the gap >= GAP (then Sell for SELL_WEEKS rows and the
               window closes); otherwise Hold
  Trending     not in form and not in an open window: the Trending rule ('breakthrough': rank <= BUY_N this row but
               not yet in form, i.e. the first week of a two-week entry, with the demand condition; 'below': rank
               just below BUY_N with a rising level and the demand condition; or v1's rule verbatim)
  Watch        rank <= WATCH_N
  -            no minutes in the last three gameweeks, or level <= DASH_LEVEL
  N            everyone else
"""
import itertools

import numpy as np
import pandas as pd

from . import criteria, q_labels

DASH = '–'
GOOD = ('Buy', 'Must have')
POS = ('GKP', 'DEF', 'MID', 'FWD')


def ranks(D, level):
    """Strict rank within season and gameweek: level desc, then ppg_season desc, then element asc."""
    t = pd.DataFrame({'season': D.season.to_numpy(), 'g': D.g.to_numpy(), 'lv': np.asarray(level, float),
                      'ppg': D.ppg_season.astype(float).fillna(0).to_numpy(), 'el': D.element.to_numpy()}, index=D.index)
    t = t.sort_values(['season', 'g', 'lv', 'ppg', 'el'], ascending=[True, True, False, False, True], kind='stable')
    t['rank'] = t.groupby(['season', 'g']).cumcount() + 1
    return t['rank'].reindex(D.index).astype(float)


def expected_raw(D, level, curve):
    a = D.pos.map({p: curve[p]['a'] for p in POS}).to_numpy(float)
    b = D.pos.map({p: curve[p]['b'] for p in POS}).to_numpy(float)
    return np.asarray(level, float) + (a + b * D.price.to_numpy(float))


def pool_mean(D, member, value, query, slack=0.5):
    """For each query row: mean of `value` over member rows of the same season, gameweek and position with
    price <= query price + slack, the query row itself excluded; NaN when there are none."""
    member, query = np.asarray(member, bool), np.asarray(query, bool)
    value = np.asarray(value, float)
    member = member & np.isfinite(value)
    out = np.full(len(D), np.nan)
    key = pd.MultiIndex.from_arrays([D.season.to_numpy(), D.g.to_numpy(), D.pos.to_numpy()])
    codes, _ = pd.factorize(key)
    price = D.price.to_numpy(float)
    mi = np.flatnonzero(member)
    qi = np.flatnonzero(query)
    if not len(mi) or not len(qi):
        return out
    order = np.lexsort((price[mi], codes[mi]))
    mi = mi[order]
    mc, mp, mv = codes[mi], price[mi], value[mi]
    csum = np.concatenate([[0.0], np.cumsum(mv)])
    for c in np.unique(codes[qi]):
        lo, hi = np.searchsorted(mc, c, 'left'), np.searchsorted(mc, c, 'right')
        if lo == hi:
            continue
        q = qi[codes[qi] == c]
        k = np.searchsorted(mp[lo:hi], price[q] + slack + 1e-9, 'right')
        s = csum[lo + k] - csum[lo]
        n = k.astype(float)
        own = member[q]
        s = s - np.where(own, value[q], 0.0)
        n = n - own
        with np.errstate(invalid='ignore', divide='ignore'):
            out[q] = np.where(n > 0, s / np.where(n > 0, n, 1), np.nan)
    return out


def labels(D, level, p, curve, v1lab=None):
    """Labels for every row of D.  Returns a DataFrame aligned to D.index: lab, rank, inform, egap, exp_raw."""
    order = D.sort_values(['season', 'element', 'g'], kind='stable').index
    X = D.loc[order]
    lv = pd.Series(np.asarray(level, float), index=D.index).loc[order].to_numpy()
    rk = ranks(D, level).loc[order].to_numpy()
    se, el = X.season.to_numpy(), X.element.to_numpy()
    newp = np.r_[True, (se[1:] != se[:-1]) | (el[1:] != el[:-1])]
    n = len(X)
    inform = np.zeros(n, bool)
    since = np.full(n, 10 ** 6)
    st, last = False, -1
    two = p.get('ENTRY_WEEKS', 1) == 2
    secure = (X.starts_3.astype(float) >= 2).to_numpy() if p.get('ENTRY_SECURE', False) else np.ones(n, bool)
    for j in range(n):
        if newp[j]:
            st, last = False, -1
        if st:
            st = bool(rk[j] <= p['STAY_N'])
        else:
            st = (bool(rk[j] <= p['BUY_N']) and bool(secure[j]) and
                  (not two or (not newp[j] and rk[j - 1] <= p['BUY_N'])))
        inform[j] = st
        if st:
            last = j
            since[j] = 0
        elif last >= 0:
            since[j] = j - last
    # Must have: the MUST_N best ranks among this gameweek's in-form players
    exp = expected_raw(X, lv, curve)
    # Must have: the MUST_N best in-form players of the gameweek, by level rank or by expected next-3 points (high
    # first, ties by rank)
    mb = p.get('MUST_BY', 'level')
    t = pd.DataFrame({'season': se, 'g': X.g.to_numpy(), 'rk': rk, 'nx': -exp if mb == 'expected' else np.zeros(n),
                      'on': inform, 'pos': X.pos.to_numpy()})
    on_ = t[t.on].sort_values(['season', 'g', 'nx', 'rk'], kind='stable')
    if mb == 'slots':               # best in-form DEF, MID and FWD by rank, then the next best in-form players by rank
        must = np.zeros(n, bool)
        pos_ix = {v: k for k, v in enumerate(t.index)}
        for _, grp in on_.groupby(['season', 'g'], sort=False):
            pick = []
            for q in ('DEF', 'MID', 'FWD'):
                gq = grp[grp.pos == q]
                if len(gq):
                    pick.append(gq.index[0])
            for ix in grp.index:
                if len(pick) >= p['MUST_N']:
                    break
                if ix not in pick:
                    pick.append(ix)
            for ix in pick[:p['MUST_N']]:
                must[pos_ix[ix]] = True
    else:
        t['ir'] = np.inf
        t.loc[on_.index, 'ir'] = on_.groupby(['season', 'g']).cumcount() + 1
        must = (t.ir <= p['MUST_N']).to_numpy()
    window = (~inform) & (since >= 1) & (since <= p['WINDOW'])
    egap = pool_mean(X, inform, exp, window, p['REPL_PRICE']) - exp
    egap = np.where(window, egap, np.nan)
    tr = p['TREND']
    v1 = v1lab.loc[order].to_numpy() if v1lab is not None else None
    mins3 = X.mins_3.to_numpy(float)
    price_up = X.price_rise_3.to_numpy(float) > 0
    tin = X.tin_pct.to_numpy(float)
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
            if sell_left == 0:
                closed = True
            continue
        if window[j] and not closed:
            if egap[j] == egap[j] and egap[j] >= p['GAP'] - 1e-9:
                lab[j] = 'Sell'
                sell_left = p['SELL_WEEKS'] - 1
                if sell_left == 0:
                    closed = True
            else:
                lab[j] = 'Hold'
            continue
        prev_ok = not newp[j]
        if tr['kind'] == 'v1':
            trending = v1 is not None and v1[j] == 'Trending'
        else:
            if tr['demand'] == 'none':
                dem = True
            elif tr['demand'] == 'price':
                dem = bool(price_up[j])
            else:
                dem = bool(price_up[j]) or (prev_ok and tin[j] == tin[j] and tin[j - 1] == tin[j - 1] and tin[j] > tin[j - 1])
            if tr['kind'] == 'breakthrough':
                trending = bool(rk[j] <= p['BUY_N'] and dem)
            else:
                rise = (lv[j] - lv[j - 1]) if prev_ok else 0.0
                near = p['BUY_N'] < rk[j] <= p['BUY_N'] + tr['below']
                trending = bool(near and prev_ok and rise >= tr['rise'] - 1e-9 and dem)
        if trending:
            lab[j] = 'Trending'
        elif rk[j] <= p['WATCH_N']:
            lab[j] = 'Watch'
        elif mins3[j] == 0 or lv[j] <= p['DASH_LEVEL']:
            lab[j] = DASH
        else:
            lab[j] = 'N'
    out = pd.DataFrame({'lab': lab, 'rank': rk, 'inform': inform, 'egap': egap, 'exp_raw': exp, 'level': lv}, index=order)
    return out.reindex(D.index)


def load_params():
    import json
    import os
    from . import paths
    with open(os.path.join(paths.OUT, 'v3_params.json')) as fh:
        return json.load(fh)


def apply(D, params=None):
    """Level and labels of rules v3 for decision rows D (any seasons).  Returns a DataFrame aligned to D.index with
    level, lab, rank, inform, egap, exp_raw."""
    from . import v3search
    params = params or load_params()
    from . import v2
    X = v3search.prepare(D)
    lv = v3search.card_level(X, params['card'], params['fill'])
    return labels(X, lv, params['labels'], params['price_curve'], v2.v1_labels(X))


def rows_for_reference(D):
    """Decision rows as the plain dicts v3rules.ladder takes (the fields in v3rules.FIELDS)."""
    from . import v2, v3rules
    D = D.assign(v1_label=v2.v1_labels(D))
    cols = [c for c in v3rules.FIELDS if c in D.columns]
    return D[cols].astype(object).where(D[cols].notna(), None).to_dict('records')


# ------------------------------------------------------------------ evaluation helpers (shared with v3eval)
def recent(D, lab, targets, weeks=3):
    """True where the player carried one of `targets` in a row of the previous `weeks` gameweeks (g-weeks..g-1)."""
    t = D[['season', 'element', 'g']].assign(on=lab.isin(targets).to_numpy())
    grp = t.groupby(['season', 'element'])
    hit = np.zeros(len(t), bool)
    for j in range(1, weeks + 1):
        hit |= (grp.on.shift(j).fillna(False).astype(bool) & (grp.g.shift(j) >= t.g - weeks)).to_numpy()
    return pd.Series(hit, index=D.index)


def realized_gap(D, lab, slack=0.5, y='pts_next3', budget=None, exclude=None):
    """Realized replacement gap for every row: mean `y` of this rule set's Buy/Must-have players of the same season,
    gameweek and position costing <= his price (or his `budget`) + slack, himself and rows in `exclude` left out,
    minus his own `y`."""
    member = lab.isin(GOOD).to_numpy()
    if exclude is not None:
        member = member & ~np.asarray(exclude, bool)
    v = D[y].to_numpy(float)
    if budget is None:
        pm = pool_mean(D, member, v, np.ones(len(D), bool), slack)
    else:
        pm = _pool_with_budget(D, member, v, budget, slack)
    return pd.Series(pm - v, index=D.index)


def _pool_with_budget(D, member, value, budget, slack):
    out = np.full(len(D), np.nan)
    t = pd.DataFrame({'s': D.season.to_numpy(), 'g': D.g.to_numpy(), 'pos': D.pos.to_numpy(), 'price': D.price.to_numpy(float),
                      'v': value, 'm': member, 'b': np.asarray(budget, float), 'el': D.element.to_numpy()})
    for _, grp in t.groupby(['s', 'g', 'pos']):
        mem = grp[grp.m & np.isfinite(grp.v)]
        if mem.empty:
            continue
        mp, mv, me = mem.price.to_numpy(), mem.v.to_numpy(), mem.el.to_numpy()
        for i, r in zip(grp.index, grp.itertuples()):
            ok = (mp <= r.b + slack + 1e-9) & (me != r.el)
            if ok.any():
                out[i] = mv[ok].mean()
    return out


def buy_churn(D, lab):
    """Buy-list moves (entries + exits between consecutive gameweeks) per Buy-list player-week."""
    t = D[['season', 'element', 'g']].assign(on=lab.isin(GOOD).to_numpy()).sort_values(['season', 'element', 'g'])
    grp = t.groupby(['season', 'element'])
    prev = grp.on.shift(1)
    ok = prev.notna() & (grp.g.shift(1) == t.g - 1)
    moves = (t.on != prev.fillna(False).astype(bool)) & ok
    return float(moves.sum() / max(t.on.sum(), 1))


def per_week(E, lab, targets):
    """Mean count per season-gameweek of rows labelled with one of `targets` (weeks without any count as 0)."""
    on = lab.loc[E.index].isin(targets)
    return float(on.groupby([E.season, E.g]).sum().mean())


def trend_metrics(D, lab, season):
    """Trending conversion (own Buy/Must have within 3 gameweeks) and recall (own Buy-list entries with a Trending
    row in the 3 gameweeks before), evaluation rows of `season`."""
    E = D[(D.season == season) & D['eval']]
    fut = q_labels.future_in(D, lab, targets=GOOD, weeks=3).loc[E.index]
    tr = (lab.loc[E.index] == 'Trending') & fut.notna()
    conv = float(fut[tr].mean()) if tr.any() else np.nan
    ent = criteria.entries(D, lab).loc[E.index]
    hit, _ = criteria.trending_lookback(D, lab)
    rec = float(hit.loc[E.index][ent].mean()) if ent.any() else np.nan
    return conv, rec


# ------------------------------------------------------------------ search
def search_labels(D, E, choice, curve, log):
    """Label parameters chosen on the development seasons by the rules below, each checked in both LOSO directions
    (thresholds set on the training season, scored on the other).
      sizes      MUST_N = 5 (the five best in-form players a week).  Entry rank BUY_N between 10 and 25 so Buy is a
                 tier below the Must-have top 5 [first runs capped it at 15, which kept the two-week-entry list
                 under 10 a week]; for a hysteresis width h, BUY_N = the entry rank whose training-season
                 Buy list (Buy + Must have) averages closest to 15 a week (per season-gameweek); STAY_N = BUY_N + h
      Watch      WATCH_N (step 5) so the training-season Watch count matches v1's Watch count per week
      -          DASH_LEVEL (step 0.5) so the share of '-' on the training season matches v1's share
      1 Trending 27 'below' rules with one-week entry (within 10, 20 or 40 places below BUY_N; level up >= 1, 2 or 3
                 points on the previous row; demand none, price rise in the last 3 gameweeks, or price rise or more
                 transfers in than the previous week) and 3 'breakthrough' rules with two-week entry (v1's structure:
                 the first week in the entry band is Trending; same demand conditions), all without hysteresis.  A rule
                 qualifies if its conversion AND recall beat v1's Trending in BOTH directions at 0.3-4 a week and its
                 Buy list costs <= 0.25 starter-adjusted points against one-week entry; best mean recall wins.  If none
                 qualifies: the nearest level equivalent of v1 ('breakthrough' with a price rise).  [The first version
                 fell back to v1 verbatim when the equivalent failed the quality condition; v1's flag predicts v1's Buy
                 entries, not v3's, and converted into the v3 list 16% of the time in the in-sample dry run]
      2 Sell     hysteresis h in 0, 5, 10, 15 x GAP in 0-4 expected points x SELL_WEEKS 1 or 2, jointly.  Eligible
                 in BOTH directions: training Buy list 10-20 a week; Sell and Hold each >= 0.5 a week; Sell timely
                 (mean lag from the run's last good week <= v1's + 1 week and mean share of the post-run shortfall
                 already realised <= v1's + 0.10, as criterion 6c); realized gap Sell > Hold (players in form in the
                 previous 3 gameweeks).  Best worse-direction Sell-Hold difference wins (ties: more hysteresis).
                 [Revised after an in-sample dry run of the criteria: hysteresis chosen for churn alone (stay rank 30)
                 made Sell fire about two weeks after v1's.]
      3 Must     Must have = five in-form players: the best by level rank ('level'), the best by expected next-3
                 points ('expected'), or the best in-form DEF, MID and FWD by rank plus the next two by rank
                 ('slots').  Admissible only if DEF, MID and FWD each have a Must have in >= 50% of weeks in BOTH
                 directions (criterion 2); the admissible option with the best worse-direction Must have minus Buy
                 (starter-adjusted next 3) wins; none admissible: 'level'.  [Coverage and 'slots' added after the
                 in-sample dry run showed the first two options leave a position without a Must have most weeks]
    """
    from . import v2, v3search
    dev = v3search.DEV_PAIR
    v1lab = v2.v1_labels(D)
    target = v3search.TARGETS[choice['target']]
    comps, variant, qs = choice['comps'], choice['variant'], v3search.QSETS[choice['bands']]
    cols = sorted(set(sum(comps.values(), [])))
    lv_dir, curve_dir = {}, {}
    for tr in dev:
        T = E[E.season == tr]
        med = v3search.medians(T, cols)
        card = v3search.fit_card(T, target, comps, med, variant, qs)
        lv_dir[tr] = pd.Series(v3search.card_level(D, card, med), index=D.index)
        curve_dir[tr] = v3search.price_curve(T, lv_dir[tr].loc[T.index])
    base = {'MUST_N': 5, 'ENTRY_WEEKS': 1, 'WINDOW': 3, 'REPL_PRICE': 0.5, 'GAP': 1e9, 'SELL_WEEKS': 1, 'WATCH_N': 0,
            'DASH_LEVEL': -1e9, 'TREND': {'kind': 'v1'}}
    rk_dir = {tr: ranks(D, lv_dir[tr]) for tr in dev}

    def sizes(lv, rk, rows, h, curve, entry=1):
        best = None
        for b in range(10, 26):
            p = dict(base, ENTRY_WEEKS=entry, BUY_N=b, STAY_N=b + h)
            L = labels(D, lv, p, curve, v1lab).lab
            sz = per_week(rows, L, GOOD)
            if best is None or abs(sz - 15) < best[0] - 1e-12:
                best = (abs(sz - 15), b, L, sz)
        b, L, sz = best[1], best[2], best[3]
        v1w = per_week(rows, v1lab, ['Watch'])
        wbest = None
        free = ~L.isin(GOOD)
        for w in range(b + 5, 201, 5):
            cnt = float(((rk <= w) & free).loc[rows.index].groupby([rows.season, rows.g]).sum().mean())
            if wbest is None or abs(cnt - v1w) < wbest[0] - 1e-12:
                wbest = (abs(cnt - v1w), w)
        share = float((v1lab.loc[rows.index] == DASH).mean())
        mins0 = (rows.mins_3.astype(float) == 0)
        lvr = lv.loc[rows.index]
        dl = None
        for t in np.arange(-10.0, 15.01, 0.5):
            sh = float((mins0 | (lvr <= t)).mean())
            if dl is None or abs(sh - share) < dl[0] - 1e-12:
                dl = (abs(sh - share), float(t))
        return {'BUY_N': b, 'STAY_N': b + h, 'WATCH_N': wbest[1], 'DASH_LEVEL': dl[1], 'ENTRY_WEEKS': entry}, sz

    E1 = {tr: E[E.season == tr] for tr in dev}
    v1c = {s_: trend_metrics(D, v1lab, s_) for s_ in dev}
    v1ev = {s_: _events_summary(D, v1lab, s_) for s_ in dev}
    # 1 entry rule and Trending, without hysteresis
    thr1 = {tr: sizes(lv_dir[tr], rk_dir[tr], E1[tr], 0, curve_dir[tr], entry=1)[0] for tr in dev}
    thr2 = {tr: sizes(lv_dir[tr], rk_dir[tr], E1[tr], 0, curve_dir[tr], entry=2)[0] for tr in dev}
    q1 = {}
    for tr, te in itertools.permutations(dev):
        L = labels(D, lv_dir[tr], dict(base, **thr1[tr]), curve_dir[tr], v1lab).lab
        q1[(tr, te)] = float(E1[te][L.loc[E1[te].index].isin(GOOD)].adj_start3.mean())
    variants = ([{'kind': 'below', 'below': b, 'rise': r, 'demand': d}
                 for b in (10, 20, 40) for r in (1.0, 2.0, 3.0) for d in ('none', 'price', 'price_or_transfers')] +
                [{'kind': 'breakthrough', 'demand': d} for d in ('none', 'price', 'price_or_transfers')])
    best, quality_ok = None, {}
    for tv in variants:
        ok, recs, qok = True, [], True
        for tr, te in itertools.permutations(dev):
            t_ = thr2[tr] if tv['kind'] == 'breakthrough' else thr1[tr]
            L = labels(D, lv_dir[tr], dict(base, **t_, TREND=tv), curve_dir[tr], v1lab).lab
            conv, rec = trend_metrics(D, L, te)
            pw = per_week(E1[te], L, ['Trending'])
            q = float(E1[te][L.loc[E1[te].index].isin(GOOD)].adj_start3.mean())
            qok &= bool(q >= q1[(tr, te)] - 0.25)
            name = (f'below={tv["below"]}, rise={tv["rise"]}, demand={tv["demand"]}' if tv['kind'] == 'below'
                    else f'breakthrough (two-week entry), demand={tv["demand"]}')
            log.add('8 labels: entry and Trending', name, f'{tr}->{te}', conversion=conv, recall=rec, per_week=pw,
                    buylist_quality=q, v1_conversion=v1c[te][0], v1_recall=v1c[te][1], buylist_per_week=per_week(E1[te], L, GOOD))
            ok &= bool(conv > v1c[te][0] and rec > v1c[te][1] and 0.3 <= pw <= 4.0)
            recs.append(rec)
        quality_ok[json_key(tv)] = qok
        if ok and qok and (best is None or np.mean(recs) > best[0] + 1e-12):
            best = (float(np.mean(recs)), tv)
    if best:
        trend, how = best[1], 'qualified'
    else:
        trend = {'kind': 'breakthrough', 'demand': 'price'}
        how = ('fallback: nearest level equivalent of v1' +
               ('' if quality_ok[json_key(trend)] else ' (its Buy list costs > 0.25 points against one-week entry; kept '
                'because v1 verbatim predicts v1 Buy entries, not v3 ones: 16% conversion into the v3 list in-sample)'))
    entry = 2 if trend['kind'] == 'breakthrough' else 1
    log.add('8 labels: entry and Trending', f'chosen {json_key(trend)} ({how})', 'rule')
    # 2 hysteresis, Sell threshold and Sell weeks, jointly
    grid = {}
    for h, G, P in itertools.product((0, 5, 10, 15), (0.0, 1.0, 2.0, 3.0, 4.0), (1, 2)):
        rec_ = []
        for tr, te in itertools.permutations(dev):
            t_, sz = sizes(lv_dir[tr], rk_dir[tr], E1[tr], h, curve_dir[tr], entry=entry)
            p = dict(base, **t_, TREND=trend, GAP=G, SELL_WEEKS=P)
            L = labels(D, lv_dir[tr], p, curve_dir[tr], v1lab).lab
            W = recent(D, L, ('Buy', 'Must have', 'Hold'), 3)
            gap = realized_gap(D, L)
            Et = E1[te]
            w, le, g = W.loc[Et.index], L.loc[Et.index], gap.loc[Et.index]
            s_, h_ = g[w & (le == 'Sell')].mean(), g[w & (le == 'Hold')].mean()
            ev = _events_summary(D, L, te)
            r = {'sell_minus_hold': s_ - h_, 'sell_per_week': per_week(Et, L, ['Sell']), 'hold_per_week': per_week(Et, L, ['Hold']),
                 'lag': ev['lag'], 'share': ev['share'], 'v1_lag': v1ev[te]['lag'], 'v1_share': v1ev[te]['share'],
                 'churn': buy_churn(D[D.season == te], L.loc[D.season == te]), 'train_buylist_per_week': sz,
                 'buylist_quality': float(Et[le.isin(GOOD)].adj_start3.mean())}
            rec_.append(r)
            log.add('9 labels: hysteresis and Sell', f'hysteresis={h}, gap>={G}, sell weeks={P}', f'{tr}->{te}', **r, **t_)
        ok = all(10 <= r['train_buylist_per_week'] <= 20 and r['sell_per_week'] >= 0.5 and r['hold_per_week'] >= 0.5 and
                 r['lag'] <= r['v1_lag'] + 1.0 and r['share'] <= r['v1_share'] + 0.10 and r['sell_minus_hold'] > 0 for r in rec_)
        grid[(h, G, P)] = (ok, min(r['sell_minus_hold'] for r in rec_))
    elig = sorted([(v[1], k[0], -k[1], k) for k, v in grid.items() if v[0]], reverse=True)
    if elig:
        h, G, P = elig[0][3]
        how = f'{len(elig)} eligible; best worse-direction Sell-Hold gap difference'
    else:
        h, G, P = 0, 0.0, 1
        how = 'none eligible: no hysteresis, Sell at any positive expected gap, one week'
    log.add('9 labels: hysteresis and Sell', f'chosen hysteresis={h}, gap>={G}, sell weeks={P}', 'rule', how=how)
    # 3 Must-have order: level rank or expected next-3 points
    mres, mcov = {}, {}
    for mb in ('level', 'expected', 'slots'):
        diffs, covs = [], []
        for tr, te in itertools.permutations(dev):
            t_, _ = sizes(lv_dir[tr], rk_dir[tr], E1[tr], h, curve_dir[tr], entry=entry)
            L = labels(D, lv_dir[tr], dict(base, **t_, TREND=trend, GAP=G, SELL_WEEKS=P, MUST_BY=mb), curve_dir[tr], v1lab).lab
            Et = E1[te]
            le = L.loc[Et.index]
            d_ = float(Et[le == 'Must have'].adj_start3.mean() - Et[le == 'Buy'].adj_start3.mean())
            diffs.append(d_)
            mh = Et[le == 'Must have']
            nwk = len(Et[['season', 'g']].drop_duplicates())
            cov = min(len(mh[mh.pos == q][['season', 'g']].drop_duplicates()) / nwk for q in ('DEF', 'MID', 'FWD'))
            covs.append(cov)
            log.add('10 labels: Must-have order', f'by {mb}', f'{tr}->{te}', must_minus_buy=d_,
                    must_quality=float(mh.adj_start3.mean()), min_position_cover=cov)
        mres[mb], mcov[mb] = diffs, covs
    okm = [mb for mb in mres if min(mcov[mb]) >= 0.5]
    must_by = max(okm, key=lambda mb: (min(mres[mb]), mb == 'level')) if okm else 'level'
    log.add('10 labels: Must-have order', f'chosen by {must_by}', 'rule')
    fin, _ = sizes(D.level, ranks(D, D.level), E, h, curve, entry=entry)
    params = dict(base, **fin, TREND=trend, GAP=float(G), SELL_WEEKS=int(P), HYSTERESIS=int(h), MUST_BY=must_by)
    L = labels(D, D.level, params, curve, v1lab).lab
    for s_ in dev:
        Es = E1[s_]
        log.add('11 final labels (in-sample)', 'v3', s_, **{f'per_week_{k}': per_week(Es, L, [k]) for k in
                                                           ('Must have', 'Buy', 'Trending', 'Watch', 'Hold', 'Sell', 'N', DASH)},
                buylist_churn=buy_churn(D[D.season == s_], L.loc[D.season == s_]))
    return params


def _events_summary(D, lab, season):
    from . import v3eval
    ev = v3eval.sell_events(D, lab, [season])
    ev = ev[ev.idx.isin(D.index[D['eval']])] if len(ev) else ev
    return {'lag': float(ev.lag.mean()) if len(ev) else np.nan, 'share': float(ev.share.mean()) if len(ev) else np.nan,
            'n': int(len(ev))}


def json_key(d):
    import json
    return json.dumps(d, sort_keys=True)

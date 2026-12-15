"""Rules v2 on the decision-row DataFrame (the analysis side).  Components are computed with vectorised numpy and the
state machine by its own array loop, independently of the plain-Python reference in v2rules.py; tests/test_v2.py
checks that both give identical labels on all three seasons."""
import numpy as np
import pandas as pd

from . import v2rules

DASH = v2rules.DASH


def components(D):
    pos = D.pos.to_numpy()
    pts3 = D.pts_3.fillna(0).to_numpy(float)
    st3 = D.starts_3.fillna(0).to_numpy(float)
    ppg = D.ppg_season.fillna(0).to_numpy(float)
    xgi = D.xgi_3.fillna(0).to_numpy(float)
    tin = D.tin_pct.fillna(0).to_numpy(float)
    txgc = np.nan_to_num(D.team_xgc_pg.to_numpy(float), nan=99.0)
    C = pd.DataFrame(index=D.index)
    C['Form'] = np.select([pts3 >= 6.0, pts3 >= 3.0], [2, 1], 0)
    C['Minutes'] = np.select([st3 >= 3, st3 >= 2], [2, 1], 0)
    C['Quality'] = np.select([ppg >= 4.0, ppg >= 2.5], [2, 1], 0)
    att = np.select([xgi >= 1.5, xgi >= 0.5], [2, 1], 0)
    dfn = (xgi >= 0.25).astype(int) + (txgc <= 1.2).astype(int)
    gk = np.select([txgc <= 1.1, txgc <= 1.5], [2, 1], 0)
    C['Chances'] = np.where(np.isin(pos, ['MID', 'FWD']), att, np.where(pos == 'DEF', dfn, gk))
    C['Demand'] = (tin >= 0.2).astype(int)
    C['Fixture'] = D.ease.isin(['Easy', 'Medium']).to_numpy().astype(int)
    C['score'] = C[list(v2rules.COMPONENTS)].sum(axis=1)
    C['haul'] = C.Quality + C.Chances + C.Fixture
    return C


def _machine(ks, hauls, mins, prices, p):
    n = len(ks)
    lab = np.empty(n, dtype=object)
    state = np.empty(n, dtype=object)
    run = np.zeros(n, dtype=int)
    st, r = None, 0
    for j in range(n):
        k = ks[j]
        k1 = ks[j - 1] if j else k
        if st is None:
            st = 'Watch' if k >= p['WATCH'] else ('N' if k > p['LOW'] else DASH)
        elif st != 'Buy' and st != 'Hold' and k >= p['ENTRY_MIN'] and k1 >= p['ENTRY_MIN'] and k + k1 >= p['ENTRY_SUM']:
            st = 'Buy'
        elif st == 'Buy':
            if k < p['STAY']:
                st = 'Sell' if k <= p['SELL_FAST'] else 'Hold'
        elif st == 'Hold':
            st = 'Buy' if k >= p['STAY'] else 'Sell'
        else:
            st = ('Trending' if k >= p['TREND'] else 'Watch' if k >= p['WATCH'] else 'N' if k > p['LOW'] else DASH)
        r = r + 1 if st == 'Buy' else 0
        state[j] = st
        run[j] = r
        ok_price = p['MUST_PRICE'] is None or prices[j] >= p['MUST_PRICE']
        lab[j] = 'Must have' if (st == 'Buy' and hauls[j] >= p['MUST_HAUL'] and k >= p['MUST_SCORE'] and mins[j] >= p['MUST_MINUTES'] and ok_price) else st
    return lab, state, run


def labels(D, p=None, C=None):
    """v2 labels for every decision row: (label, state, run, components).  Each player's rows are taken in gameweek
    order within each season."""
    p = dict(v2rules.PARAMS, **(p or {}))
    C = components(D) if C is None else C
    order = D.sort_values(['season', 'element', 'g']).index
    se, el = D.loc[order, 'season'].to_numpy(), D.loc[order, 'element'].to_numpy()
    cut = np.flatnonzero((se[1:] != se[:-1]) | (el[1:] != el[:-1])) + 1
    bounds = np.r_[0, cut, len(order)]
    ks, hs = C.loc[order, 'score'].to_numpy(), C.loc[order, 'haul'].to_numpy()
    mns = C.loc[order, 'Minutes'].to_numpy()
    prs = D.loc[order, 'price'].fillna(0).to_numpy(float)
    L, S, R = [], [], []
    for a, b in zip(bounds[:-1], bounds[1:]):
        l_, s_, r_ = _machine(ks[a:b], hs[a:b], mns[a:b], prs[a:b], p)
        L.append(l_)
        S.append(s_)
        R.append(r_)
    lab = pd.Series(np.concatenate(L), index=order).reindex(D.index)
    st = pd.Series(np.concatenate(S), index=order).reindex(D.index)
    run = pd.Series(np.concatenate(R), index=order).reindex(D.index)
    return lab, st, run, C


def v1_labels(D):
    """v1 with the app's display split of N as a label ('–' = N with 0-1 boxes this week)."""
    lab = D.v1.copy()
    lab[(lab == 'N') & (D.boxes <= 1)] = DASH
    return lab

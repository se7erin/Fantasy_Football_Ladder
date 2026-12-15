"""Ladder rule variants.  ladder_general() with V1 parameters is identical to the app's ladder.ladder2 (tested on
random sequences in tests/test_rules.py); the variants change one parameter at a time.

State machine (k = boxes this row, k1/k2 = previous two rows, s3 = k + k1 + k2):
  first row       : Watch if k >= watch_k else N
  Buy test        : k >= entry_k and k1 >= entry_k1 and s3 >= entry_s3  (checked before the state rules)
  Buy             : stays Buy while k >= stay_k (symmetric=True: only while the Buy test holds);
                    otherwise Hold if k >= hold_k, else Sell
  Hold            : back to Buy if hold_reentry_k is set and k >= hold_reentry_k; else Hold if k >= hold_stay_k,
                    else Sell
  Sell            : stays Sell for sell_weeks rows in total, then like N
  N / Sell        : Watch if k >= watch_k else N
  Watch           : Trending if k == 6, Watch if k >= watch_k, else N
  Trending        : Trending if k == 6, Watch if k >= 4, else N
Display overlays (do not feed back): Must have and the Trending price condition (ladder.adjust) or alternatives.
"""
import numpy as np
import pandas as pd

from . import paths

paths.use_server_modules()
import ladder as L      # noqa: E402

V1 = dict(entry_k=5, entry_k1=5, entry_s3=16, stay_k=5, hold_k=4, hold_stay_k=5, hold_reentry_k=None,
          watch_k=5, sell_weeks=1, symmetric=False)


def ladder_general(ks, p=None):
    p = dict(V1, **(p or {}))
    out, st, hist, sell_left = [], None, [], 0
    for k in ks:
        hist.append(k)
        k1 = hist[-2] if len(hist) > 1 else k
        k2 = hist[-3] if len(hist) > 2 else k1
        s3 = k + k1 + k2
        buy_test = k >= p['entry_k'] and k1 >= p['entry_k1'] and s3 >= p['entry_s3']
        if st is None:
            st = 'Watch' if k >= p['watch_k'] else 'N'
        elif buy_test:
            st = 'Buy'
        elif st == 'Buy':
            if k >= p['stay_k'] and not p['symmetric']:
                st = 'Buy'
            else:
                st = 'Hold' if k >= p['hold_k'] else 'Sell'
                if st == 'Sell':
                    sell_left = p['sell_weeks'] - 1
        elif st == 'Hold':
            if p['hold_reentry_k'] is not None and k >= p['hold_reentry_k']:
                st = 'Buy'
            elif k >= p['hold_stay_k']:
                st = 'Hold'
            else:
                st = 'Sell'
                sell_left = p['sell_weeks'] - 1
        elif st == 'Sell' and sell_left > 0:
            sell_left -= 1
        elif st in ('Sell', 'N'):
            st = 'Watch' if k >= p['watch_k'] else 'N'
        elif st == 'Watch':
            st = 'Trending' if k == 6 else 'Watch' if k >= p['watch_k'] else 'N'
        elif st == 'Trending':
            st = 'Trending' if k == 6 else 'Watch' if k >= 4 else 'N'
        out.append(st)
    return out


def states(D, p=None, k_col='boxes'):
    """State per decision row; a player's rows are taken in gameweek order within each season."""
    keys = ['season', 'element'] if 'season' in D else ['element']
    parts = []
    for _, grp in D.sort_values(keys + ['g']).groupby(keys, sort=False):
        parts.append(pd.Series(ladder_general(grp[k_col].tolist(), p), index=grp.index))
    return pd.concat(parts).reindex(D.index)


# ------------------------------------------------------------------ overlays
def must_v1(D, state):
    return (state == 'Buy') & ((D.price >= 6.5) | (D.own_all >= 10)) & D.ease.isin(['Easy', 'Medium'])


def trending_price(D, state):
    """v1: a Trending whose price has not risen over the last three gameweeks shows as Watch."""
    return (state == 'Trending') & (D.price_rise_3 > 0)


def labels(D, p=None, must=None, trending=None, k_col='boxes'):
    """Full label set: state machine + Must have overlay + Trending overlay.
    must(D, state) -> bool mask of Buy rows shown as Must have (default v1).
    trending(D, state) -> bool mask of rows shown as Trending (default v1: state Trending with a price rise);
    rows in state Trending that are not shown as Trending become Watch (v1).  An alternative Trending definition
    may also lift N/Watch rows into Trending (never Buy, Must have, Hold or Sell rows)."""
    st = states(D, p, k_col)
    lab = st.copy()
    mm = (must or must_v1)(D, st)
    lab[mm] = 'Must have'
    tr = (trending or trending_price)(D, st)
    lab[(st == 'Trending') & ~tr] = 'Watch'
    lab[tr & st.isin(['N', 'Watch', 'Trending'])] = 'Trending'
    return lab, st


def churn(D, lab, buy=('Buy', 'Must have')):
    """Weekly list churn: players entering or leaving the Buy list, per week, per season (rows of consecutive weeks)."""
    on = lab.isin(buy)
    t = D[['season', 'element', 'g']].assign(on=on.to_numpy())
    t = t.sort_values(['season', 'element', 'g'])
    prev = t.groupby(['season', 'element']).on.shift(1)
    gap = t.g - t.groupby(['season', 'element']).g.shift(1)
    valid = prev.notna() & (gap == 1)
    t['enter'] = valid & t.on & ~prev.fillna(False).astype(bool)
    t['leave'] = valid & ~t.on & prev.fillna(False).astype(bool)
    return t


def check_equal_v1(D):
    """Assert ladder_general(V1) == ladder.ladder2 on the given rows."""
    a = states(D, V1)
    keys = ['season', 'element'] if 'season' in D else ['element']
    parts = []
    for _, grp in D.sort_values(keys + ['g']).groupby(keys, sort=False):
        parts.append(pd.Series(L.ladder2(grp.boxes.tolist()), index=grp.index))
    b = pd.concat(parts).reindex(D.index)
    return bool((a == b).all())

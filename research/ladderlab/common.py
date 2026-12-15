"""Shared analysis helpers: evaluation sets, adjusted targets, label tables, list metrics."""
import numpy as np
import pandas as pd

from . import boot, build, features, paths

EVAL_FROM = features.EVAL_FROM
HORIZONS = (1, 3, 5)
LABELS = ['Must have', 'Buy', 'Trending', 'Watch', 'Hold', 'Sell', 'N']
BUYLIST = ('Buy', 'Must have')
SEASON_ROLE = {paths.DEV: 'development (in-sample)', paths.HOLD1: 'holdout 1', paths.HOLD2: 'holdout 2 (GW1-12, small)'}


def load():
    D = build.load()
    return prep(D)


def prep(D):
    """Evaluation flags and the baseline-adjusted targets.

    adj_self{k} = next-k points minus k x the player's season-to-date points per gameweek.
    adj_band{k} = next-k points minus what players of the same position and price sextile score (price sextiles
                  within season x position; the mean over evaluated rows of OTHER players in that cell, pooled over the
                  season) minus that gameweek's general scoring level (week mean minus season mean).  Leave-player-out
                  so a player is never compared with himself (the first version used same-week cells with the
                  original 4 price bands, which hold a single player for e.g. expensive defenders; kept as adj_cell{k}
                  for a sensitivity check).
    adj_start{k} = the same, but the reference is regular starters only (rows with 2+ starts in the last three
                  gameweeks) of the same position and price sextile, and the week level is the starters' week level.
                  Added in round 3: cheap price sextiles are mostly non-starters (20-46% starters in the cheapest
                  sextile), so adj_band rewards any cheap starter for playing at all; adj_start compares a player with
                  the similarly priced players a manager would actually consider.  adj_start_high3 likewise for high3.
    """
    D = D.copy()
    D['pid'] = D.season + '-' + D.element.astype(str)
    D['eval'] = D.g >= D.season.map(features.EVAL_FROM_SEASON).fillna(EVAL_FROM)
    D['gw_id'] = D.season + '-' + D.g.astype(str)
    D['band6'] = D.groupby(['season', 'pos']).price.transform(
        lambda p: pd.qcut(p.rank(method='first'), 6, labels=False)).astype(int)
    for k in HORIZONS:
        y = f'pts_next{k}'
        D[f'adj_self{k}'] = D[y] - k * D.ppg_season
        D[f'adj_cell{k}'] = D[y] - D.groupby(['season', 'g', 'pos', 'band'])[y].transform('mean')
        valid = (D[y].notna() & D['eval']).astype(float)
        Y = D[y].where(valid > 0, 0.0)
        cell = [D.season, D.pos, D.band6]
        S, N = Y.groupby(cell).transform('sum'), valid.groupby(cell).transform('sum')
        Sp, Np = Y.groupby(cell + [D.element]).transform('sum'), valid.groupby(cell + [D.element]).transform('sum')
        ref = (S - Sp) / (N - Np).replace(0, np.nan)
        Yv = D[y].where(valid > 0)
        week = Yv.groupby([D.season, D.g]).transform('mean') - Yv.groupby(D.season).transform('mean')
        D[f'adj_band{k}'] = D[y] - ref - week.fillna(0)
    # HIGH-score outcomes: next game 6+, at least one 6+ game in the next three; price-adjusted versions (excess over
    # players of the same position and price sextile, leave-player-out, minus the week's level) and the next-game
    # base rate of the player's position that week (for 'lift over the typical player of that position')
    D['high1'] = (D.pts_next1 >= 6).astype(float).where(D.pts_next1.notna())
    D['high3'] = (D.max_next3 >= 6).astype(float).where(D.max_next3.notna())
    for y in ('high1', 'high3'):
        valid = (D[y].notna() & D['eval']).astype(float)
        Y = D[y].where(valid > 0, 0.0)
        cell = [D.season, D.pos, D.band6]
        S, N = Y.groupby(cell).transform('sum'), valid.groupby(cell).transform('sum')
        Sp, Np = Y.groupby(cell + [D.element]).transform('sum'), valid.groupby(cell + [D.element]).transform('sum')
        ref = (S - Sp) / (N - Np).replace(0, np.nan)
        Yv = D[y].where(valid > 0)
        week = Yv.groupby([D.season, D.g]).transform('mean') - Yv.groupby(D.season).transform('mean')
        D[f'adj_{y}'] = D[y] - ref - week.fillna(0)
    D['pos_rate_high1'] = D.groupby(['season', 'g', 'pos']).high1.transform('mean')
    act = D.starts_3.astype(float) >= 2
    for y, out in [(f'pts_next{k}', f'adj_start{k}') for k in HORIZONS] + [('high3', 'adj_start_high3')]:
        valid = (D[y].notna() & D['eval'] & act).astype(float)
        Y = D[y].where(valid > 0, 0.0)
        cell = [D.season, D.pos, D.band6]
        S, N = Y.groupby(cell).transform('sum'), valid.groupby(cell).transform('sum')
        Sp, Np = Y.groupby(cell + [D.element]).transform('sum'), valid.groupby(cell + [D.element]).transform('sum')
        ref = (S - Sp) / (N - Np).replace(0, np.nan)
        Yv = D[y].where(valid > 0)
        week = Yv.groupby([D.season, D.g]).transform('mean') - Yv.groupby(D.season).transform('mean')
        D[out] = D[y] - ref - week.fillna(0)
    return D


def target(kind, k):
    return {'raw': f'pts_next{k}', 'band': f'adj_band{k}', 'self': f'adj_self{k}', 'cell': f'adj_cell{k}'}[kind]


def evalset(D, season, k=None):
    m = (D.season == season) & D['eval']
    if k is not None:
        m &= D[f'pts_next{k}'].notna()
    return D[m]


def label_table(D, lab_col, seasons=paths.SEASONS, kinds=('raw', 'band'), horizons=HORIZONS, B=boot.B_DEFAULT,
                labels=None, extra=None):
    """Long table: season, label, horizon, kind, n, players, mean, lo, hi."""
    out = []
    for s in seasons:
        for k in horizons:
            E = evalset(D, s, k)
            for kind in kinds:
                t = boot.group_means(E, target(kind, k), lab_col, B=B, groups=labels)
                t = t.rename(columns={'group': 'label'})
                t['season'], t['horizon'], t['kind'] = s, k, kind
                if extra:
                    for a, b in extra.items():
                        t[a] = b
                out.append(t)
    return pd.concat(out, ignore_index=True) if out else pd.DataFrame()


def weekly_counts(D, lab_col, season):
    E = D[(D.season == season)]
    t = E.groupby(['g', lab_col]).size().unstack(fill_value=0)
    return t


def list_metrics(D, on_mask, season, k=3, kind='raw'):
    """Quality of a weekly list (e.g. Buy + Must have): weeks, mean size, mean outcome of listed player-weeks."""
    E = D[(D.season == season) & D['eval']]
    m = on_mask.loc[E.index]
    size = E[m].groupby('g').size().reindex(sorted(E.g.unique()), fill_value=0)
    y = target(kind, k)
    sel = E[m & E[y].notna()]
    return {'season': season, 'weeks': int(len(size)), 'mean_size': float(size.mean()), 'min_size': int(size.min()),
            'max_size': int(size.max()), 'empty_weeks': int((size == 0).sum()), 'player_weeks': int(len(sel)),
            'mean': float(sel[y].mean()) if len(sel) else np.nan}


def fmt_ci(m, lo, hi, d=2):
    return f'{m:.{d}f} [{lo:.{d}f}, {hi:.{d}f}]'

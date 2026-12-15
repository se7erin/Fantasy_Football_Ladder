"""Empirical, offline scenario paths for six-week player forecasts.

Calibration uses only 2022-23 and 2023-24 panel fixture histories. It is a coarse
scenario model, not a medical/injury model or FPL price-change predictor.
"""
from functools import lru_cache

import numpy as np
import pandas as pd

from . import panel

SEASONS = ('2022-23', '2023-24')
WEEKS = 6


def _resid_bin(value):
    return int(np.digitize(float(value), [-2.0, 2.0]))


@lru_cache(maxsize=1)
def _calibration():
    parts = []
    for season in SEASONS:
        # No current-season/app cache, external data, or labels enter calibration.
        raw = panel.fixture_rows(season)
        d = panel.player_gw(raw).reset_index()
        d = d.sort_values(['element', 'round']).copy()
        gp = d.groupby('element', sort=False)
        d['prior_pts'] = gp.pts.transform(lambda x: x.shift().rolling(6, min_periods=1).mean())
        d['prior_n'] = gp.pts.transform(lambda x: x.shift().rolling(6, min_periods=1).count())
        group_mean = d.groupby('pos').pts.transform('mean')
        # Shrink short personal histories toward the position's historical mean.
        n = d.prior_n.fillna(0).to_numpy()
        personal = d.prior_pts.fillna(0).to_numpy()
        d['baseline'] = (personal * n + group_mean.to_numpy() * 3) / (n + 3)
        d['resid'] = d.pts.to_numpy(dtype=float) - d.baseline.to_numpy(dtype=float)
        d['absent'] = pd.to_numeric(d.minutes, errors='coerce').fillna(0).le(0)
        d['price_band'] = (pd.to_numeric(d.value, errors='coerce').fillna(50).astype(int) // 10).clip(0, 20)
        prev_round = gp['round'].shift()
        d['adjacent'] = d['round'].sub(prev_round).eq(1)
        d['prev_absent'] = gp.absent.shift().where(d.adjacent, False).fillna(False).astype(bool)
        d['prev_resid'] = gp.resid.shift().where(d.adjacent, 0).fillna(0)
        d['prev_bin'] = d.prev_resid.map(_resid_bin).astype(int)
        d['price_delta'] = (pd.to_numeric(d.value, errors='coerce') - gp.value.shift()).where(d.adjacent, 0).fillna(0)
        parts.append(d[['pos', 'price_band', 'prev_absent', 'prev_bin', 'resid', 'absent', 'price_delta']])
    hist = pd.concat(parts, ignore_index=True)
    hist['resid'] = pd.to_numeric(hist.resid, errors='coerce').fillna(0).clip(-30, 30).astype('float32')
    hist['absent'] = hist.absent.astype(bool)
    hist['price_delta'] = pd.to_numeric(hist.price_delta, errors='coerce').fillna(0).clip(-10, 10).astype('int16')
    pools = {}
    # Exact conditional pool and progressively broader fallbacks support sparse player/price strata.
    for pos in ('GKP', 'DEF', 'MID', 'FWD'):
        p = hist[hist.pos == pos]
        for band in range(21):
            pb = p[p.price_band == band]
            if len(pb):
                pools[(pos, band, None, None)] = _arrays(pb)
            for absent in (False, True):
                pa = pb[pb.prev_absent == absent]
                if len(pa):
                    pools[(pos, band, absent, None)] = _arrays(pa)
                for rb in range(3):
                    pr = pa[pa.prev_bin == rb]
                    if len(pr):
                        pools[(pos, band, absent, rb)] = _arrays(pr)
        if len(p):
            pools[(pos, None, None, None)] = _arrays(p)
            for absent in (False, True):
                pa = p[p.prev_absent == absent]
                if len(pa):
                    pools[(pos, None, absent, None)] = _arrays(pa)
                    for rb in range(3):
                        pr = pa[pa.prev_bin == rb]
                        if len(pr):
                            pools[(pos, None, absent, rb)] = _arrays(pr)
    pools[(None, None, None, None)] = _arrays(hist)
    return pools


def _arrays(frame):
    return (frame.resid.to_numpy(dtype=np.float32, copy=True),
            frame.absent.to_numpy(dtype=bool, copy=True),
            frame.price_delta.to_numpy(dtype=np.int16, copy=True))


def _pool(pools, pos, band, absent, resid_bin):
    for key in ((pos, band, absent, resid_bin), (pos, band, absent, None),
                (pos, band, None, None), (pos, None, absent, resid_bin),
                (pos, None, absent, None), (pos, None, None, None),
                (None, None, None, None)):
        if key in pools and (len(pools[key][0]) >= 30 or key[0] is None):
            return pools[key]
    raise ValueError('Historical scenario calibration is empty')


def simulate(players, points, draws, seed):
    """Sample joint forecasts, prices and realized points for six weeks.

    Args:
        players: DataFrame with ``pos``, ``price`` (£m or tenths), and ``element``.
        points: expected points array with shape ``(6, len(players))``.
        draws: number of scenario paths.
        seed: deterministic random seed. Repeated calls share the same random uniforms.

    Returns ``(forecasts, prices, realized)`` with shape ``(draws, 6, n)``. Forecasts
    and realized are float32; prices are integer tenths of £m (int16). Week-one forecasts
    and prices equal the supplied inputs in every draw. Realized points may be negative.
    Later forecasts condition on the simulated prior absence/performance state only.
    """
    if not isinstance(players, pd.DataFrame) or not {'pos', 'price', 'element'}.issubset(players.columns):
        raise ValueError('players must contain pos, price, and element')
    base = np.asarray(points, dtype=np.float32)
    n = len(players)
    if base.shape != (WEEKS, n):
        raise ValueError(f'points must have shape ({WEEKS}, {n})')
    if int(draws) < 1:
        raise ValueError('draws must be positive')
    base = np.nan_to_num(base, nan=0.0, posinf=0.0, neginf=0.0).clip(0)
    prices0 = np.array([int(round(float(p) * 10)) if float(p) <= 20 else int(round(float(p)))
                        for p in players.price], dtype=np.int16)
    pos = players.pos.fillna('MID').astype(str).to_numpy()
    forecasts = np.empty((draws, WEEKS, n), dtype=np.float32)
    realized = np.empty_like(forecasts)
    prices = np.empty((draws, WEEKS, n), dtype=np.int16)
    if n == 0:
        return forecasts, prices, realized
    pools = _calibration()
    rng = np.random.default_rng(seed)
    # Fixed-shape common uniforms pair shocks across forecasts that reuse this seed.
    uniforms = rng.random((draws, WEEKS, n), dtype=np.float32)
    previous_absent = np.zeros((draws, n), dtype=bool)
    previous_bin = np.ones((draws, n), dtype=np.int8)
    current_price = np.broadcast_to(prices0, (draws, n)).copy()

    positions, labels = pd.factorize(pos)
    for w in range(WEEKS):
        prices[:, w] = current_price
        # Freeze all conditioning states before sampling. Each draw receives exactly one shock.
        bands = np.clip(current_price // 10, 0, 20)
        codes = ((positions * 21 + bands) * 2 + previous_absent) * 3 + previous_bin
        order = np.argsort(codes.ravel(), kind='stable')
        sorted_codes = codes.ravel()[order]
        boundaries = np.r_[0, np.flatnonzero(np.diff(sorted_codes)) + 1, len(order)]
        play_rate = np.empty((draws, n), dtype=np.float32)
        mean_residual = np.empty_like(play_rate)
        error = np.empty_like(play_rate)
        for left, right in zip(boundaries[:-1], boundaries[1:]):
            code, residual = divmod(int(sorted_codes[left]), 3)
            code, absent = divmod(code, 2)
            role, band = divmod(code, 21)
            shocks, absences, deltas = _pool(pools, labels[role], band, bool(absent), residual)
            r, j = np.unravel_index(order[left:right], codes.shape)
            picks = (uniforms[r, w, j] * len(shocks)).astype(int)
            # A small floor avoids division by zero for all-absent historical strata.
            play_rate[r, j] = max(float((~absences).mean()), .01)
            mean_residual[r, j] = shocks[~absences].mean() if (~absences).any() else 0
            error[r, j] = shocks[picks] - mean_residual[r, j]
            previous_absent[r, j] = absences[picks]
            previous_bin[r, j] = np.digitize(shocks[picks], [-2., 2.])
            current_price[r, j] = np.clip(current_price[r, j] + deltas[picks], 1, 200)
        # The point model already prices in rotation. Recenter the conditional forecasts
        # across paths to avoid subtracting the same playing-time risk twice.
        raw = np.maximum(.05, base[w] + mean_residual) * play_rate
        forecasts[:, w] = base[w] if w == 0 else base[w] * (raw / raw.mean(axis=0, dtype=float))
        realized[:, w] = np.where(previous_absent | (base[w] == 0), 0,
                                  forecasts[:, w] / play_rate + error)
    return forecasts, prices, realized

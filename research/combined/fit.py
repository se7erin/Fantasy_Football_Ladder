"""Fit the forecast inside the combined score and export it for the app (server/reference/combined_model.json).

A ridge regression on one row per player, deadline and fixture up to six gameweeks ahead (build_rows.py). Every figure
quoted for a past season comes from a model that never saw that season (leave one season out); the exported model is
fitted on the four complete seasons 2022-23 to 2025-26, so 2026-27 is out of sample from its first gameweek.

  python fit.py --data DIR --out ../../server/reference/combined_model.json
"""
import argparse
import json
import os

import numpy as np
import pandas as pd

ALPHA = 3000.0
SHARE = 0.65          # forecast; the rest is season points a gameweek
FACTORS = ['mins1', 'mins3', 'minss', 'mw5', 'full3', 'since', 'ppg', 'form6', 'pw5', 'p90', 'bps_s', 'thr_s', 'cre_s', 'inf_s',
           'sav_s', 'dc_s', 'xgi_s', 'xgi_w', 'price', 'own', 'in_pct', 'out_pct', 'out_of_owners', 'in_of_owners', 'priort',
           'home', 'rest', 'h', 'o_ga', 'o_gf', 'o_xga', 'o_allow', 't_gf', 't_ga', 't_xg']
SQRT = ['in_pct', 'out_pct', 'in_of_owners', 'out_of_owners']          # transfers: square root of the share, capped at 100
BY_MINUTES = ['p90', 'thr_s', 'cre_s', 'bps_s', 'inf_s', 'o_ga', 'o_allow', 'o_gf', 't_gf', 't_ga', 'home', 'price', 'log_own']
BY_POSITION = ['o_ga', 'o_gf', 't_gf', 't_ga', 'o_allow', 'price', 'thr_s', 'cre_s', 'home', 'sav_s']


def terms():
    """[[kind, factor, position or None]]: how each regression term is built from the factors (missing = median)."""
    t = [['sqrt' if c in SQRT else 'plain', c, None] for c in FACTORS] + [['log1p', 'own', None]]
    t += [['minutes*log1p', 'own', None] if c == 'log_own' else ['minutes*', c, None] for c in BY_MINUTES]
    for k in range(4):
        t.append(['position', None, k])
        t += [['position*minutes*', c, k] for c in BY_POSITION]
    return t + [['ahead*', 'mins1', None], ['ahead*sqrt', 'out_of_owners', None]]


def matrix(F, med):
    f = {c: F[c].fillna(med[c]).to_numpy(float) for c in FACTORS}
    pl = np.clip(f['mw5'] / 90, 0, 1)
    pos = F.posc.to_numpy()
    sq = {c: np.sqrt(np.clip(F[c].fillna(0).to_numpy(float), 0, 100)) for c in SQRT}
    build = {'plain': lambda c, k: f[c], 'sqrt': lambda c, k: sq[c], 'log1p': lambda c, k: np.log1p(f[c]),
             'minutes*': lambda c, k: pl * f[c], 'minutes*log1p': lambda c, k: pl * np.log1p(f[c]),
             'position': lambda c, k: (pos == k).astype(float), 'position*minutes*': lambda c, k: (pos == k) * pl * f[c],
             'ahead*': lambda c, k: f['h'] * f[c], 'ahead*sqrt': lambda c, k: f['h'] * sq[c]}
    return np.column_stack([build[kind](c, k) for kind, c, k in terms()])


def ridge(X, y, alpha=ALPHA):
    m, s = X.mean(0), X.std(0)
    s[s == 0] = 1
    Z = (X - m) / s
    w = np.linalg.solve(Z.T @ Z + alpha * np.eye(Z.shape[1]), Z.T @ (y - y.mean())) / s
    return w, float(y.mean() - m @ w)


def main():
    a = argparse.ArgumentParser()
    a.add_argument('--data', required=True)
    a.add_argument('--out', required=True)
    args = a.parse_args()
    F = pd.read_pickle(os.path.join(args.data, 'rows.pkl'))
    med = {c: float(F[c].median()) for c in FACTORS}
    X, y, s = matrix(F, med), F.y.to_numpy(float), F.s.to_numpy()
    pred = np.full(len(F), np.nan)
    for k in range(4):
        w, b = ridge(X[s != k], y[s != k])
        pred[s == k] = X[s == k] @ w + b
    out = F[['s', 'g', 'gw', 'h', 'element', 'y', 'ppg']].copy()
    out['score'] = SHARE * pred + (1 - SHARE) * out.ppg
    out.to_pickle(os.path.join(args.data, 'pred.pkl'))
    w, b = ridge(X, y)
    json.dump({'name': 'combined score, linear forecast', 'fitted_on': ['2022-23', '2023-24', '2024-25', '2025-26'],
               'rows': len(y), 'alpha': ALPHA, 'forecast_share': SHARE, 'horizon': 6, 'factors': FACTORS,
               'medians': {c: round(v, 6) for c, v in med.items()}, 'intercept': round(b, 8),
               'terms': [[*t, float(f'{v:.8g}')] for t, v in zip(terms(), w)]},
              open(args.out, 'w', encoding='utf-8'), indent=1)
    print(len(w), 'terms;', len(y), 'rows')


if __name__ == '__main__':
    main()

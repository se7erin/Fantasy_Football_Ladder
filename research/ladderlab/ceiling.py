"""Reference ceiling (a yardstick, not a proposal): how much of the next-3 signal a statistical model on the raw
indicators finds, out of sample, compared with the boxes and the ladder.

Models (fitted on 2024-25 gameweek 3+ rows only; evaluated on 2025-26 and 2026-27 gameweek 6+):
  ridge  standardised features, alpha chosen by 5-fold player-grouped CV on 2024-25
  gbm    HistGradientBoostingRegressor, small fixed settings, early stopping inside 2024-25
Metrics: R^2 and Spearman (within position, averaged) on next-3 points, and the weekly list at the same size as
v1's Buy list: mean next-3 (raw and band-adjusted) of the model's top-N versus v1's listed players.
"""
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import Ridge
from sklearn.metrics import r2_score
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from . import boot, common, paths, q_boxes

FEATURES = ['pts_3', 'mins_3', 'starts_3', 'xgi_3', 'xg_3', 'xa_3', 'returns_3', 'bonus_3', 'bps_3', 'cs_3', 'ict_3',
            'saves_3', 'xgc_3', 'team_xgc_3', 'team_xgc_pg', 'team_xg_pg', 'opp_conc_next', 'opp_conc_next3',
            'opp_xg_next', 'opp_xgc_next', 'home_next', 'n_fix_next', 'n_fix_next3', 'own_all', 'crowd_net_prev',
            'net_owner_pct', 'tin_pct', 'own_change_3', 'price', 'price_rise_3', 'ppg_season', 'mins_pg_season',
            'xgi_pg_season', 'pts_prev3', 'mins_prev3', 'blanks_3', 'pts_last', 'mins_last', 'boxes']
POS_DUMMIES = ['is_GKP', 'is_DEF', 'is_MID', 'is_FWD']


def design(D):
    X = D[FEATURES].astype(float).copy()
    X['home_next'] = X['home_next'].fillna(0.5)
    for p in ('GKP', 'DEF', 'MID', 'FWD'):
        X['is_' + p] = (D.pos == p).astype(float)
    return X


def fit_models(D, target='pts_next3'):
    tr = D[(D.season == paths.DEV) & (D.g >= 3) & D[target].notna()]
    X, y = design(tr), tr[target].to_numpy(float)
    med = X.median()
    Xf = X.fillna(med)
    groups = tr.pid.to_numpy()
    best = None
    for a in (0.1, 1, 10, 100, 1000):
        sc = []
        for itr, ite in GroupKFold(n_splits=5).split(Xf, y, groups):
            m = make_pipeline(StandardScaler(), Ridge(alpha=a)).fit(Xf.iloc[itr], y[itr])
            sc.append(r2_score(y[ite], m.predict(Xf.iloc[ite])))
        if best is None or np.mean(sc) > best[0]:
            best = (np.mean(sc), a)
    ridge = make_pipeline(StandardScaler(), Ridge(alpha=best[1])).fit(Xf, y)
    gbm = HistGradientBoostingRegressor(max_iter=400, learning_rate=0.04, max_leaf_nodes=15, min_samples_leaf=40,
                                        l2_regularization=1.0, early_stopping=True, validation_fraction=0.15,
                                        random_state=0).fit(X, y)
    return {'ridge': (ridge, med), 'gbm': (gbm, None)}, {'ridge_alpha': best[1], 'ridge_cv_r2': best[0],
                                                          'gbm_iterations': int(gbm.n_iter_), 'train_rows': int(len(tr))}


def predict(models, D):
    X = design(D)
    out = {}
    for nm, (m, med) in models.items():
        out[nm] = m.predict(X.fillna(med) if med is not None else X)
    return out


def evaluate(D, B=500):
    models, info = fit_models(D)
    models_b, info_b = fit_models(D, 'adj_band3')
    info = {'trained_on_next3': info, 'trained_on_band_adjusted_next3': info_b}
    rows, lists = [], []
    for s in paths.SEASONS:
        E = q_boxes.evalrows(D, s)
        pr = predict(models, E)
        prb = predict(models_b, E)
        on_v1 = E.v1.isin(common.BUYLIST).to_numpy()
        sizes = E[on_v1].groupby('g').size().to_dict()
        scores = {'ridge (raw features)': pr['ridge'], 'gradient boosting (raw features)': pr['gbm'],
                  'ridge trained on band-adjusted next 3': prb['ridge'],
                  'gradient boosting trained on band-adjusted next 3': prb['gbm'],
                  'v1 box count': E.boxes.to_numpy(float), 'season points per gameweek only': E.ppg_season.to_numpy(float)}
        for nm, sc in scores.items():
            rho, per = q_boxes.rho_within(E, sc)
            if nm.startswith(('ridge', 'gradient')):
                r2 = r2_score(E.adj_band3 if 'band-adjusted' in nm else E.pts_next3, sc)
            else:
                r2 = np.nan
            rows.append({'season': s, 'score': nm, 'r2': r2, 'rho_within_position': rho, **{f'rho_{p}': per[p] for p in per},
                         'n': int(len(E))})
            m = q_boxes.topn_mask(E, sc, sizes)
            for kind in ('raw', 'band'):
                y = common.target(kind, 3)
                r = boot.paired_diff(E, y, m, on_v1, B=B)
                lists.append({'season': s, 'score': nm, 'kind': kind, 'list': 'top-N, N = v1 Buy-list size that week',
                              'mean_model_list': r['mean_a'], 'mean_v1_list': r['mean_b'], 'diff': r['diff'], 'lo': r['lo'],
                              'hi': r['hi'], 'n': r['n_a']})
    return pd.DataFrame(rows), pd.DataFrame(lists), info, models

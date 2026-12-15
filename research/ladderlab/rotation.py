"""Minute and rotation forecasts from information available at a decision week."""
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor
from threadpoolctl import threadpool_limits


def add_rotation(rows):
    """Return a copy with numeric rotation features derived only from the supplied rows."""
    d = rows.copy()

    def col(name):
        return pd.to_numeric(d[name], errors='coerce') if name in d else pd.Series(np.nan, index=d.index)

    nfix = col('n_fix_3').clip(lower=1)
    recent_mins = col('mins_3') * 3  # decision-row mins_3 is per gameweek, including doubles
    recent_start = col('starts_3')
    recent_share = (recent_mins / (90 * nfix)).clip(0, 1)
    season_minutes = (col('mins_pg_season') / 90).clip(0, 1)
    season_start = col('start_share_season').clip(0, 1)
    recent_start_share = (recent_start / nfix).clip(0, 1)
    d['rot_recent_min_share'] = recent_share.astype(float)
    d['rot_season_min_share'] = season_minutes.astype(float)
    d['rot_min_share_gap'] = (recent_share - season_minutes).astype(float)
    d['rot_recent_start_share'] = recent_start_share.astype(float)
    d['rot_season_start_share'] = season_start.astype(float)
    d['rot_start_share_gap'] = (recent_start_share - season_start).astype(float)
    d['rot_recent_missed_start_share'] = ((nfix - recent_start).clip(lower=0) / nfix).astype(float)
    # mins_last is aggregated by gameweek in decision_rows; clipping at one match avoids
    # treating a double as a 180-minute single outing, while retaining the appearance signal.
    d['rot_last_week_min_share'] = (col('mins_last').clip(lower=0, upper=90) / 90).astype(float)
    d['rot_recent_zero_minutes'] = (col('mins_3').fillna(0) <= 0).astype(float)
    return d


def _features(games, *, use_price=True):
    # Import locally to avoid a forecast <-> rotation import cycle and keep its feature contract.
    from . import forecast
    d = add_rotation(games)
    x = forecast.matrix(d)
    if not use_price:
        x = x.drop(columns="price_g")
    rot_cols = sorted(c for c in d if c.startswith('rot_'))
    for c in rot_cols:
        x[c] = pd.to_numeric(d[c], errors='coerce').to_numpy()
    x = x.replace([np.inf, -np.inf], np.nan)
    return x.astype(float)


def _probabilities(x, y, test, n_classes):
    valid = np.isfinite(y)
    labels = y[valid].astype(int)
    out = np.zeros((len(test), n_classes))
    if len(np.unique(labels)) < 2:
        out[:, labels[0] if len(labels) else 0] = 1
        return out
    model = HistGradientBoostingClassifier(max_iter=80, max_leaf_nodes=15, min_samples_leaf=35,
                                           l2_regularization=2.0, random_state=217)
    with threadpool_limits(limits=1):
        model.fit(x.loc[valid], labels)
        out[:, model.classes_] = model.predict_proba(test)
    return out


def _regressor(x, y):
    valid = np.isfinite(y)
    x, y = x.iloc[np.flatnonzero(valid)], y[valid]
    if not len(y):
        return None, 0.0
    fallback = float(np.mean(y))
    if len(y) < 40 or np.nanstd(y) < 1e-8:
        return None, fallback
    model = HistGradientBoostingRegressor(max_iter=80, max_leaf_nodes=15, min_samples_leaf=35,
                                          l2_regularization=2.0, loss='squared_error', random_state=217)
    with threadpool_limits(limits=1):
        model.fit(x, y)
    return model, fallback


def _predict_regressor(fitted, x):
    model, fallback = fitted
    if model is None:
        return np.full(len(x), fallback, dtype=float)
    with threadpool_limits(limits=1):
        return model.predict(x)


def fit_predict(train, test, *, use_price=True):
    """Fit an appearance-mixture model on ``train`` and forecast each test fixture.

    The return frame has exactly test's index. Outcome columns are read only from train;
    test features pass through forecast.matrix, which excludes all outcome fields.
    """
    features_train = _features(train, use_price=use_price)
    features_test = _features(test, use_price=use_price)
    cols = list(dict.fromkeys([*features_train.columns, *features_test.columns]))
    xtr = features_train.reindex(columns=cols)
    xte = features_test.reindex(columns=cols)

    minutes = train.minutes.to_numpy(float)
    pts = train.pts.to_numpy(float)
    starts = train.starts.to_numpy(float)
    if not np.isfinite(starts).any():
        starts = np.where(np.isfinite(minutes), (minutes >= 60).astype(float), np.nan)
    state = np.full(len(train), np.nan)
    ok = np.isfinite(minutes)
    state[ok] = np.where(minutes[ok] >= 60, 2, np.where(minutes[ok] > 0, 1, 0))
    probs = _probabilities(xtr, state, xte, 3)
    start_prob = _probabilities(xtr, starts, xte, 2)[:, 1]

    cond_points, cond_minutes = {}, {}
    for cls in (1, 2):
        mask = state == cls
        cond_points[cls] = _regressor(xtr.loc[mask], pts[mask])
        cond_minutes[cls] = _regressor(xtr.loc[mask], minutes[mask])
    expected_points = np.zeros(len(test), dtype=float)
    expected_minutes = np.zeros(len(test), dtype=float)
    for cls in (1, 2):
        ep = _predict_regressor(cond_points[cls], xte)
        bounds = (1, 59) if cls == 1 else (60, 90)
        em = np.clip(_predict_regressor(cond_minutes[cls], xte), *bounds)
        expected_points += probs[:, cls] * ep
        expected_minutes += probs[:, cls] * em
    return pd.DataFrame({'start_prob': np.clip(start_prob, 0, 1),
                         'play60_prob': np.clip(probs[:, 2], 0, 1),
                         'projected_minutes': expected_minutes,
                         'rot_points': expected_points}, index=test.index)

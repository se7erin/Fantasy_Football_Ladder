"""Cluster bootstrap for means and differences of means.

Resampling unit: the player-season (all weeks of a player move together), optionally crossed with the gameweek
(pigeonhole / two-way bootstrap: weight of a row = player weight x gameweek weight).  Implemented with
multinomial cluster weights so thousands of replicates are cheap.  Percentile intervals (2.5%, 97.5%).
"""
import numpy as np
import pandas as pd

SEED = 20261129
B_DEFAULT = 1000


def _codes(s):
    c, u = pd.factorize(s, sort=True)
    return c, u


def group_means(df, y, group, cluster='pid', gw=None, B=B_DEFAULT, seed=SEED, groups=None):
    """Mean of y per group with cluster-bootstrap CI.  Returns DataFrame: group, n, players, mean, lo, hi, se."""
    d = df[[y, group, cluster] + ([gw] if gw else [])].dropna(subset=[y])
    d = d[d[group].notna()]
    if groups is not None:
        d = d[d[group].isin(groups)]
    if d.empty:
        return pd.DataFrame(columns=['group', 'n', 'players', 'mean', 'lo', 'hi', 'se'])
    gc, gu = _codes(d[group])
    cc, cu = _codes(d[cluster])
    yv = d[y].to_numpy(float)
    G, C = len(gu), len(cu)
    rng = np.random.default_rng(seed)
    if gw is None:
        S = np.zeros((C, G))
        N = np.zeros((C, G))
        np.add.at(S, (cc, gc), yv)
        np.add.at(N, (cc, gc), 1)
        W = rng.multinomial(C, np.full(C, 1 / C), size=B).astype(float)
        num, den = W @ S, W @ N
    else:
        wc, wu = _codes(d[gw])
        Wn = len(wu)
        S = np.zeros((C, Wn * G))
        N = np.zeros((C, Wn * G))
        np.add.at(S, (cc, wc * G + gc), yv)
        np.add.at(N, (cc, wc * G + gc), 1)
        U = rng.multinomial(C, np.full(C, 1 / C), size=B).astype(float)
        V = rng.multinomial(Wn, np.full(Wn, 1 / Wn), size=B).astype(float)
        num = np.einsum('bwg,bw->bg', (U @ S).reshape(B, Wn, G), V)
        den = np.einsum('bwg,bw->bg', (U @ N).reshape(B, Wn, G), V)
    with np.errstate(invalid='ignore', divide='ignore'):
        reps = num / den
    out = []
    for j, g in enumerate(gu):
        m = d[group] == g
        r = reps[:, j]
        r = r[np.isfinite(r)]
        out.append({'group': g, 'n': int(m.sum()), 'players': int(d.loc[m, cluster].nunique()),
                    'mean': float(yv[m.to_numpy()].mean()),
                    'lo': float(np.percentile(r, 2.5)) if len(r) else np.nan,
                    'hi': float(np.percentile(r, 97.5)) if len(r) else np.nan,
                    'se': float(r.std(ddof=1)) if len(r) > 1 else np.nan})
    return pd.DataFrame(out)


def diff_means(df, y, a_mask, b_mask, cluster='pid', gw=None, B=B_DEFAULT, seed=SEED):
    """mean(y | a) - mean(y | b) with cluster-bootstrap CI (the two groups resampled together)."""
    d = df.assign(_grp=np.where(a_mask, 'a', np.where(b_mask, 'b', None)))
    t = group_means(d, y, '_grp', cluster=cluster, gw=gw, B=B, seed=seed, groups=['a', 'b'])
    if len(t) < 2:
        return {'diff': np.nan, 'lo': np.nan, 'hi': np.nan, 'n_a': int(a_mask.sum()), 'n_b': int(b_mask.sum())}
    # recompute replicate differences with the same seed/weights
    reps = _rep_matrix(d[d._grp.notna()], y, '_grp', cluster, gw, B, seed)
    dif = reps[:, 0] - reps[:, 1]
    dif = dif[np.isfinite(dif)]
    ta, tb = t.set_index('group').loc['a'], t.set_index('group').loc['b']
    return {'diff': float(ta['mean'] - tb['mean']), 'lo': float(np.percentile(dif, 2.5)), 'hi': float(np.percentile(dif, 97.5)),
            'n_a': int(ta['n']), 'n_b': int(tb['n']), 'players_a': int(ta['players']), 'players_b': int(tb['players']),
            'mean_a': float(ta['mean']), 'mean_b': float(tb['mean']), 'p_le_0': float((dif <= 0).mean())}


def _rep_matrix(d, y, group, cluster, gw, B, seed):
    d = d.dropna(subset=[y])
    gc, gu = _codes(d[group])
    cc, cu = _codes(d[cluster])
    yv = d[y].to_numpy(float)
    G, C = len(gu), len(cu)
    rng = np.random.default_rng(seed)
    if gw is None:
        S = np.zeros((C, G))
        N = np.zeros((C, G))
        np.add.at(S, (cc, gc), yv)
        np.add.at(N, (cc, gc), 1)
        W = rng.multinomial(C, np.full(C, 1 / C), size=B).astype(float)
        num, den = W @ S, W @ N
    else:
        wc, wu = _codes(d[gw])
        Wn = len(wu)
        S = np.zeros((C, Wn * G))
        N = np.zeros((C, Wn * G))
        np.add.at(S, (cc, wc * G + gc), yv)
        np.add.at(N, (cc, wc * G + gc), 1)
        U = rng.multinomial(C, np.full(C, 1 / C), size=B).astype(float)
        V = rng.multinomial(Wn, np.full(Wn, 1 / Wn), size=B).astype(float)
        num = np.einsum('bwg,bw->bg', (U @ S).reshape(B, Wn, G), V)
        den = np.einsum('bwg,bw->bg', (U @ N).reshape(B, Wn, G), V)
    with np.errstate(invalid='ignore', divide='ignore'):
        return num / den


def mean_ci(df, y, mask, cluster='pid', gw=None, B=B_DEFAULT, seed=SEED):
    """Mean of y over the rows in mask, with cluster-bootstrap CI."""
    d = df.loc[np.asarray(mask, bool)].assign(_g='x')
    t = group_means(d, y, '_g', cluster=cluster, gw=gw, B=B, seed=seed)
    if t.empty:
        return {'n': 0, 'players': 0, 'mean': np.nan, 'lo': np.nan, 'hi': np.nan}
    r = t.iloc[0]
    return {'n': int(r['n']), 'players': int(r['players']), 'mean': float(r['mean']), 'lo': float(r['lo']), 'hi': float(r['hi'])}


def paired_diff(df, y, mask_a, mask_b, cluster='pid', gw=None, B=B_DEFAULT, seed=SEED):
    """mean(y | a) - mean(y | b) where a and b may overlap (e.g. two rules' lists on the same rows): the rows are
    stacked and each player (and gameweek) keeps one weight across both copies, so the comparison is paired."""
    a = df.loc[np.asarray(mask_a, bool)].assign(_grp='a')
    b = df.loc[np.asarray(mask_b, bool)].assign(_grp='b')
    st = pd.concat([a, b], ignore_index=True).dropna(subset=[y])
    out = {'n_a': int(a[y].notna().sum()), 'n_b': int(b[y].notna().sum()),
           'mean_a': float(a[y].mean()) if len(a) else np.nan, 'mean_b': float(b[y].mean()) if len(b) else np.nan}
    if not (out['n_a'] and out['n_b']):
        return dict(out, diff=np.nan, lo=np.nan, hi=np.nan)
    reps = _rep_matrix(st, y, '_grp', cluster, gw, B, seed)
    dif = reps[:, 0] - reps[:, 1]
    dif = dif[np.isfinite(dif)]
    return dict(out, diff=out['mean_a'] - out['mean_b'], lo=float(np.percentile(dif, 2.5)),
                hi=float(np.percentile(dif, 97.5)), p_le_0=float((dif <= 0).mean()))


def boot_stat(df, fn, cluster='pid', B=200, seed=SEED):
    """Generic player-cluster bootstrap of a statistic fn(DataFrame) -> float (slow path; B small)."""
    ids = df[cluster].unique()
    rng = np.random.default_rng(seed)
    idx = {c: np.flatnonzero(df[cluster].to_numpy() == c) for c in ids}
    est = fn(df)
    reps = []
    for _ in range(B):
        pick = rng.choice(ids, size=len(ids), replace=True)
        rows = np.concatenate([idx[c] for c in pick])
        reps.append(fn(df.iloc[rows]))
    reps = np.array(reps, float)
    reps = reps[np.isfinite(reps)]
    return {'est': float(est), 'lo': float(np.percentile(reps, 2.5)), 'hi': float(np.percentile(reps, 97.5)),
            'se': float(reps.std(ddof=1))}


def paired_boot_stat(df, fn_pair, cluster='pid', B=200, seed=SEED):
    """Bootstrap of (fn_a(df), fn_b(df), fn_a - fn_b) on the same resamples; fn_pair returns (a, b)."""
    ids = df[cluster].unique()
    rng = np.random.default_rng(seed)
    codes, uniq = pd.factorize(df[cluster])
    order = np.argsort(codes, kind='stable')
    bounds = np.searchsorted(codes[order], np.arange(len(uniq) + 1))
    a0, b0 = fn_pair(df)
    ra, rb = [], []
    for _ in range(B):
        pick = rng.integers(0, len(uniq), size=len(uniq))
        rows = np.concatenate([order[bounds[c]:bounds[c + 1]] for c in pick])
        a, b = fn_pair(df.iloc[rows])
        ra.append(a)
        rb.append(b)
    ra, rb = np.array(ra), np.array(rb)
    d = ra - rb
    ok = np.isfinite(d)
    return {'a': float(a0), 'b': float(b0), 'diff': float(a0 - b0),
            'diff_lo': float(np.percentile(d[ok], 2.5)), 'diff_hi': float(np.percentile(d[ok], 97.5)),
            'a_lo': float(np.percentile(ra[ok], 2.5)), 'a_hi': float(np.percentile(ra[ok], 97.5)),
            'b_lo': float(np.percentile(rb[ok], 2.5)), 'b_hi': float(np.percentile(rb[ok], 97.5)), 'B': int(ok.sum())}

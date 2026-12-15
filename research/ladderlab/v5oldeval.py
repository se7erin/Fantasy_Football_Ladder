"""Confirmatory test of the FROZEN rules v5 against v1 on the old seasons 2019-20, 2020-21, 2021-22 (Understat-substituted
expected stats).  This module is the ONLY place where outcomes (next-1/3/5 points) and labels for those seasons are
computed, and every entry point first checks specific sha256 hashes (not "any callable"): the frozen v5 files, the
old-season pre-registration, the old-season feature file, and this module's own source (outside the FROZEN block).
Until the coordinator has witnessed the hashes, FROZEN is empty and everything here refuses to run.
"""
import hashlib
import os

import numpy as np
import pandas as pd

from . import paths

FROZEN_FILES = ('outputs/proposal_v5.json', 'ladderlab/v5rules.py', 'outputs/preregistration_v5.json',
                'outputs/preregistration_v5_old_seasons.json', 'ladderlab/understat.py', 'data/processed/feature_rows_old.csv.gz')
SELF = 'ladderlab/v5oldeval.py (source outside the FROZEN block)'
# FROZEN-BEGIN
FROZEN = {'outputs/proposal_v5.json': '155f48165d3bdbc5a6984487390b3962b53f5500385b51b6802b3420beb1c3c0',
          'ladderlab/v5rules.py': 'a7b70e0aa789a553bbacdb422cbe8796dfa8be786389be2a561950e04e188e32',
          'outputs/preregistration_v5.json': '76b97b6e7fa26ee9fd7588125eaff7f367c95ff293f33b6c558c1d52314d7ed3',
          'outputs/preregistration_v5_old_seasons.json': 'd560bf07b84084797d49dad9c900408f9286c63065943e856a75f0b6b679a879',
          'ladderlab/understat.py': 'dae65bfd75176eec2deebe4b4387c3e36672919abd81180b7a01e66d91963499',
          'data/processed/feature_rows_old.csv.gz': 'a4afecb4d94392f921e8ba4ad319e1e665bbf539c9a12ec4ad98ce2a3910fa2a',
          'ladderlab/v5oldeval.py (source outside the FROZEN block)': '006f9e94c0b7ff1f1596a1c12174a0394aafef118cd060be6f7ea445e82ad841'}
# FROZEN-END


def _sha(rel):
    with open(os.path.join(paths.RESEARCH, rel), 'rb') as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def self_hash():
    with open(os.path.abspath(__file__), encoding='utf-8') as fh:
        src = fh.read()
    a, b = src.index('# FROZEN-BEGIN'), src.index('# FROZEN-END')
    return hashlib.sha256((src[:a] + src[b:]).encode()).hexdigest()


def confirm_frozen():
    if not FROZEN:
        raise SystemExit('old-season test not frozen (v5oldeval.FROZEN is empty): no outcome or label is computed for 2019-20 to 2021-22')
    for f in FROZEN_FILES:
        if _sha(f) != FROZEN.get(f):
            raise SystemExit(f'{f} differs from its frozen hash: the old-season evaluation refuses to run')
    if self_hash() != FROZEN.get(SELF):
        raise SystemExit('ladderlab/v5oldeval.py changed since the freeze: the old-season evaluation refuses to run')
    return True


def load_features():
    confirm_frozen()
    return pd.read_csv(os.path.join(paths.PROCESSED, 'feature_rows_old.csv.gz'), low_memory=False)


def targets(season, D):
    """Outcomes for the decision rows D of an old season: next-1/3/5 points (blanks 0, double gameweeks both matches),
    best single gameweek in the next 3 and 5, minutes next gameweek.  Refuses before the hash check."""
    confirm_frozen()
    from . import panel
    rows = panel.fixture_rows(season)
    pg = panel.player_gw(rows)
    last = int(panel.fixtures(season).event.max())
    pts = pg.pivot_table(index='element', columns='round', values='pts', aggfunc='sum')
    mins = pg.pivot_table(index='element', columns='round', values='minutes', aggfunc='sum')
    out = {k: np.full(len(D), np.nan) for k in ('pts_next1', 'pts_next3', 'pts_next5', 'max_next3', 'max_next5', 'mins_next1')}
    for j, (el, g) in enumerate(zip(D.element.to_numpy(), D.g.to_numpy())):
        p = pts.loc[el] if el in pts.index else None
        for k in (1, 3, 5):
            if g + k <= last:
                vals = [float(p.get(r, np.nan)) if p is not None else np.nan for r in range(g + 1, g + k + 1)]
                vals = [0.0 if v != v else v for v in vals]
                out[f'pts_next{k}'][j] = sum(vals)
                if k in (3, 5):
                    out[f'max_next{k}'][j] = max(vals)
        if g + 1 <= last:
            m = mins.loc[el].get(g + 1, np.nan) if el in mins.index else np.nan
            out['mins_next1'][j] = 0.0 if m != m else float(m)
    return D.assign(**out)


# ------------------------------------------------------------------ the one evaluation (after the coordinator's go-ahead)
def build_eval_rows():
    """Old-season decision rows with outcomes, v1 ticks and labels: computed only here, after the hash check."""
    confirm_frozen()
    from . import common, features, panel
    D = load_features()
    parts = []
    for s in paths.OLD_SEASONS:
        Ds = targets(s, D[D.season == s].reset_index(drop=True))
        Ds = features.add_v1(Ds)
        Ds['band'] = Ds.price.map(features.price_band)
        Ds['last_gw'] = int(panel.fixtures(s).event.max())
        parts.append(Ds)
    return common.prep(pd.concat(parts, ignore_index=True))


def adoption(p):
    """The pre-registered adoption rule: all primary endpoints and all harm checks, old seasons pooled."""
    p1, p2, p3, g = p['P1'], p['P2'], p['P3'], p['guardrails']
    triv = ('minutes a gameweek, last 3', 'points a gameweek, season', 'price')
    primary = {'P2 same-size Buy list, v5 - v1: interval > 0': bool(p2['pts_next3']['lo'] > 0),
               'P1 v5 - v1 rank among starters: interval > 0': bool(p1['vs_v1']['lo'] > 0),
               'P1 v5 - each trivial comparator: interval > -0.03': all(p1['vs_trivial'][k]['lo'] > -0.03 for k in triv),
               'P3 calibration slope 0.8-1.2': bool(0.8 <= p3['slope']['est'] <= 1.2),
               'P3 MAE - baseline: interval < 0': bool(p3['mae_minus_baseline']['hi'] < 0)}
    harm = {'list sizes on each old season': all(v['pass'] for v in g['sizes'].values()),
            'churn <= 1.25 x v1: interval < 0': bool(g['churn']['pass']),
            'Must have v5 - v1: point >= -1.0': bool(g['must_vs_v1']['est'] >= -1.0),
            'Sell lag - v1: interval < +1 week': bool(g['sell_lag']['pass']),
            'Sell gap - kept in-form: point >= 0': bool(g['sell_minus_kept']['est'] >= 0)}
    return {'primary': primary, 'harm_checks': harm, 'adopt_v5_as_default': bool(all(primary.values()) and all(harm.values()))}


def _pooled_same_size(frames):
    from . import v4eval
    E = pd.concat([f[0] for f in frames], ignore_index=True)
    cols = [pd.concat([f[i] for f in frames], ignore_index=True) for i in (1, 2, 3, 4)]
    for c in cols:
        c.index = E.index
    return v4eval.same_size(E, *cols)['pts_next3']


def main():
    import json
    from . import build, common, v2, v4eval, v4search, v5, v5eval, v5rules
    confirm_frozen()
    out_p = os.path.join(paths.OUT, 'v5_old_evaluation.json')
    X = build_eval_rows()
    R, _ = v5.apply(X, v5rules.PARAMS)
    v1 = v2.v1_labels(X)
    Dd = common.load()
    tab = v4eval.baseline_table(Dd[Dd.season.isin(v4search.DEV_PAIR) & Dd['eval'] & Dd.pts_next3.notna()])
    bp = pd.Series(v4eval.baseline_pred(X, tab), index=X.index)
    sets = {'v1': {'lab': v1, 'key': X.s3.astype(float)}, 'v4': {'lab': R.lab, 'level': R.level, 'key': R.level}}
    old = list(paths.OLD_SEASONS)
    res = {'frozen': FROZEN, 'pooled': v5eval.endpoints(X, sets, old, bp, with_secondary=True)}
    for s in old:
        res[s] = v5eval.endpoints(X, sets, [s], bp, with_secondary=True)
    res['adoption'] = adoption(res['pooled'])
    E = X[X['eval'] & X.pts_next3.notna()]
    A = E[E.starts_3 >= 2]
    res['calibration_by_position_starters'] = {q: {'predicted': float(R.level.loc[A.index][A.pos == q].mean()),
                                                   'realised': float(A.pts_next3[A.pos == q].mean())} for q in ('GKP', 'DEF', 'MID', 'FWD')}
    res['sensitivity_without_2019_20'] = v5eval.endpoints(X, sets, ['2020-21', '2021-22'], bp)
    M = X[X.us_matched6.astype(bool)]
    res['rows_with_matched_expected_stats'] = {'share_of_evaluation_rows': float(E.us_matched6.astype(bool).mean()),
                                               'endpoints': v5eval.endpoints(M, {k: {kk: (vv.loc[M.index] if hasattr(vv, 'loc') else vv)
                                                                                     for kk, vv in v.items()} for k, v in sets.items()},
                                                                             old, bp.loc[M.index])}
    # zero-tuning variant: v5 labels with v1's Trending and Watch rules
    p = v5rules.PARAMS['labels']
    keep = R.lab.isin(['Buy', 'Must have', 'Hold', 'Sell'])
    dash = (X.mins_3.astype(float) == 0) | (R.tenths <= int(round(10 * p['DASH_LEVEL'])))
    var = R.lab.where(keep, np.where(v1.isin(['Trending', 'Watch']), v1, np.where(dash, '–', 'N')))
    sv = {'v1': sets['v1'], 'v4': {'lab': var, 'level': R.level, 'key': R.level}}
    res['variant_v5_with_v1_trending_watch'] = {'pooled': v5eval.endpoints(X, sv, old, bp, with_secondary=True),
                                                **{s: {'secondary': v5eval.endpoints(X, sv, [s], bp, with_secondary=True)['secondary']} for s in old}}
    # cumulative P2 over the five seasons untouched when first tested (2022-23 and 2023-24 already seen)
    F = common.prep(build.load_fresh(v5eval.confirm_frozen))
    RF, _ = v5.apply(F, v5rules.PARAMS)
    EF = F[F['eval'] & F.pts_next3.notna()]
    v1F = v2.v1_labels(F)
    res['cumulative_five_seasons_partly_seen'] = _pooled_same_size([
        (E, v1.loc[E.index], X.s3.astype(float).loc[E.index], R.lab.loc[E.index], R.level.loc[E.index]),
        (EF, v1F.loc[EF.index], F.s3.astype(float).loc[EF.index], RF.lab.loc[EF.index], RF.level.loc[EF.index])])
    rec = v4eval.clean(res)
    if os.path.exists(out_p):
        with open(out_p) as fh:
            if json.load(fh) != rec:
                raise SystemExit('v5_old_evaluation.json exists and a re-run differs: not overwritten')
        return rec
    with open(out_p, 'w') as fh:
        json.dump(rec, fh, indent=1, ensure_ascii=False)
    print('v5 old-season evaluation:', rec['adoption'])
    return rec

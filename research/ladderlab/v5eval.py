"""Rules v5: the gate fixed by the coordinator before v5 was run, and (only if v5 is frozen and agreed) the fresh-season
evaluation.  Pooled = leave-one-season-out predictions of both directions together (each development season labelled
by the model fitted on the other), two-way clustered bootstrap over player-seasons and season-gameweeks; each direction
is also reported.  Endpoint code from ladderlab/v4eval (P1 rank, P2 same-size list, P3 calibration, guardrails)."""
import hashlib
import os

import numpy as np

from . import paths, v4eval

FROZEN_FILES = ('outputs/proposal_v5.json', 'ladderlab/v5rules.py', 'outputs/preregistration_v5.json')
# recorded at the freeze (2026-11-30T01:25:00Z, outputs/v5_freeze.json) and sent to the coordinator; the fresh
# evaluation refuses to run unless every file still hashes to these values
FROZEN = {'outputs/proposal_v5.json': '155f48165d3bdbc5a6984487390b3962b53f5500385b51b6802b3420beb1c3c0',
          'ladderlab/v5rules.py': 'a7b70e0aa789a553bbacdb422cbe8796dfa8be786389be2a561950e04e188e32',
          'outputs/preregistration_v5.json': '76b97b6e7fa26ee9fd7588125eaff7f367c95ff293f33b6c558c1d52314d7ed3'}
TRIVIAL = ('minutes a gameweek, last 3', 'points a gameweek, season', 'price')


def confirm_frozen():
    if not FROZEN:
        raise SystemExit('v5 is not frozen (v5eval.FROZEN is empty): no evaluation on the fresh holdout seasons')
    for f in FROZEN_FILES:
        with open(os.path.join(paths.RESEARCH, f), 'rb') as fh:
            if hashlib.sha256(fh.read()).hexdigest() != FROZEN.get(f):
                raise SystemExit(f'{f} changed since the freeze: the fresh evaluation refuses to run')
    return True


def endpoints(D, sets, seasons, base_pred, with_secondary=False):
    E = D[D.season.isin(seasons) & D['eval'] & D.pts_next3.notna()]
    lv = sets['v4']['level']
    r = {'P1': v4eval.p1_rank(E, lv), 'P2': v4eval.p2_buylist(E, sets), 'P2_by_position': v4eval.p2_by_position(E, sets),
         'P3': v4eval.p3_calibration(E, lv, None, base_pred=base_pred), 'guardrails': v4eval.guardrails(D, E, sets, seasons)}
    if with_secondary:
        r['secondary'] = v4eval.secondary(D, E, sets)
    return r


def gate(pooled, per_dir):
    """The coordinator's conditions (fixed before v5 was run)."""
    p1, p2, p3, g = pooled['P1'], pooled['P2'], pooled['P3'], pooled['guardrails']
    c = {}
    c['P1 vs v1: pooled interval > 0'] = bool(p1['vs_v1']['lo'] > 0)
    c['P1 vs v1: positive in each direction'] = all(d['P1']['vs_v1']['est'] > 0 for d in per_dir.values())
    c['P1 vs best trivial: pooled interval > -0.03'] = all(p1['vs_trivial'][k]['lo'] > -0.03 for k in TRIVIAL)
    c['P2: pooled interval > 0'] = bool(p2['pts_next3']['lo'] > 0)
    c['P2: positive in each direction'] = all(d['P2']['pts_next3']['est'] > 0 for d in per_dir.values())
    c['P3: pooled slope 0.8-1.2'] = bool(0.8 <= p3['slope']['est'] <= 1.2)
    c['P3: pooled MAE below baseline'] = bool(p3['mae_minus_baseline']['hi'] < 0)
    c['P3: slope 0.75-1.25 in each direction'] = all(0.75 <= d['P3']['slope']['est'] <= 1.25 for d in per_dir.values())
    c['guardrail: list sizes per season'] = all(v['pass'] for v in g['sizes'].values())
    c['guardrail: churn <= 1.25 x v1'] = bool(g['churn']['pass'])
    c['guardrail: Must have no worse than v1 (delta 1.0)'] = bool(g['must_vs_v1']['pass'])
    c['guardrail: Sell lag - v1 < +1 week'] = bool(g['sell_lag']['pass'])
    c['guardrail: Sell gap - kept > 0'] = bool(g['sell_minus_kept']['pass'])
    return {'conditions': c, 'passed': all(c.values())}


def pooled_series(per_season):
    """Assemble a pooled Series from {test season: Series over all rows} by taking each season's rows from its model."""
    import pandas as pd
    parts = [s[s.index.isin(idx)] for s, idx in per_season.values()]
    return pd.concat(parts).sort_index()


def ci_ok(c):
    return bool(np.isfinite(c.get('lo', np.nan)))


# ------------------------------------------------------------------ the one fresh evaluation (run only after the go-ahead)
def fresh_verdict(pooled):
    """The pre-registered success rule (outputs/preregistration_v5.json)."""
    p1, p2, p3, g = pooled['P1'], pooled['P2'], pooled['P3'], pooled['guardrails']
    primary = {'P1 vs v1: pooled interval > 0': bool(p1['vs_v1']['lo'] > 0),
               'P1 vs best trivial comparator: pooled interval > -0.03': all(p1['vs_trivial'][k]['lo'] > -0.03 for k in TRIVIAL),
               'P2 same-size Buy list: pooled interval > 0': bool(p2['pts_next3']['lo'] > 0),
               'P3 calibration slope 0.8-1.2 (pooled)': bool(0.8 <= p3['slope']['est'] <= 1.2),
               'P3 MAE below the price-band baseline: pooled interval < 0': bool(p3['mae_minus_baseline']['hi'] < 0)}
    guard = {'list sizes on each fresh season': all(v['pass'] for v in g['sizes'].values()),
             'churn <= 1.25 x v1: pooled interval < 0': bool(g['churn']['pass']),
             'Must have: pooled point estimate >= -1.0 (interval reported; cannot establish non-inferiority)':
                 bool(g['must_vs_v1']['est'] >= -1.0),
             'Sell lag - v1: pooled interval < +1.0 week': bool(g['sell_lag']['pass']),
             'Sell gap - kept in-form: pooled interval > 0': bool(g['sell_minus_kept']['pass'])}
    return {'primary': primary, 'guardrails': guard, 'success': bool(all(primary.values()) and all(guard.values()))}


def write_freeze():
    import datetime as dt
    import json
    p = os.path.join(paths.OUT, 'v5_freeze.json')
    now = {}
    for f in FROZEN_FILES:
        with open(os.path.join(paths.RESEARCH, f), 'rb') as fh:
            now[f] = hashlib.sha256(fh.read()).hexdigest()
    if os.path.exists(p):
        with open(p) as fh:
            old = json.load(fh)
        if old['sha256'] != now:
            raise SystemExit('v5_freeze.json exists and the frozen files no longer match it')
        return old
    rec = {'frozen_utc': dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'), 'sha256': now,
           'fresh_seasons_untouched': 'no label or outcome statistic of v1 or v5 computed on 2022-23 or 2023-24 before this record',
           'evaluation': "ladderlab/v5eval.main_fresh (run.py fresh5), once, after the coordinator's reply"}
    with open(p, 'w') as fh:
        json.dump(rec, fh, indent=1)
    return rec


def main_fresh():
    import json
    import pandas as pd
    from . import build, common, v2, v5, v5rules, v4search
    confirm_frozen()
    out_p = os.path.join(paths.OUT, 'v5_fresh_evaluation.json')
    P = v5rules.PARAMS
    Dd = common.load()
    Ed = Dd[Dd.season.isin(v4search.DEV_PAIR) & Dd['eval'] & Dd.pts_next3.notna()]
    tab = v4eval.baseline_table(Ed)
    F = common.prep(build.load_fresh(confirm_frozen))
    R, _ = v5.apply(F, P)
    sets = {'v1': {'lab': v2.v1_labels(F), 'key': F.s3.astype(float)}, 'v4': {'lab': R.lab, 'level': R.level, 'key': R.level}}
    bp = pd.Series(v4eval.baseline_pred(F, tab), index=F.index)
    seasons = list(paths.FRESH_SEASONS)
    res = {'frozen': FROZEN, 'pooled': endpoints(F, sets, seasons, bp, with_secondary=True)}
    for s in seasons:
        res[s] = endpoints(F, sets, [s], bp, with_secondary=True)
    Ef = F[F['eval'] & F.pts_next3.notna() & (F.starts_3 >= 2)]
    resid = Ef.pts_next3 - R.level.loc[Ef.index]
    fm = R.form.loc[Ef.index]
    ok = fm.notna()
    from scipy.stats import spearmanr
    res['form_secondary'] = {'residual_by_form': {c: float(resid[R.form_cat.loc[Ef.index] == c].mean()) for c in ('cold', 'as expected', 'hot')},
                             'share_by_form': {c: float((R.form_cat.loc[Ef.index] == c).mean()) for c in ('cold', 'as expected', 'hot')},
                             'spearman_form_vs_residual': float(spearmanr(fm[ok], resid[ok])[0])}
    # v2 exactly as frozen in round 2 (v2.1), side by side (its score is not in points: P3 does not apply)
    lab2, _, _, C2 = v2.labels(F)
    sets2 = {'v1': sets['v1'], 'v4': {'lab': lab2, 'level': C2.score.astype(float), 'key': C2.score.astype(float)}}
    res['v2'] = {'pooled': endpoints(F, sets2, seasons, bp, with_secondary=True)}
    for s in seasons:
        res['v2'][s] = endpoints(F, sets2, [s], bp)
    S = Dd[Dd.season == paths.CURRENT_SEASON]
    RS, _ = v5.apply(S, P)
    setsS = {'v1': {'lab': v2.v1_labels(S), 'key': S.s3.astype(float)}, 'v4': {'lab': RS.lab, 'level': RS.level, 'key': RS.level}}
    res['2026-27 GW1-12 (secondary)'] = endpoints(S, setsS, [paths.CURRENT_SEASON],
                                                  pd.Series(v4eval.baseline_pred(S, tab), index=S.index))
    res['verdict'] = fresh_verdict(res['pooled'])
    rec = v4eval.clean(res)
    if os.path.exists(out_p):
        with open(out_p) as fh:
            if json.load(fh) != rec:
                raise SystemExit('v5_fresh_evaluation.json exists and a re-run differs: not overwritten')
        return rec
    with open(out_p, 'w') as fh:
        json.dump(rec, fh, indent=1, ensure_ascii=False)
    print('v5 fresh evaluation:', rec['verdict'])
    return rec

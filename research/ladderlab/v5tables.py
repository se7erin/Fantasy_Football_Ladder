"""App-readable result tables for the two confirmatory studies of frozen v5 (fresh seasons; old seasons), built from the
saved evaluation outputs only.  Same structure for both: seasons, adoption/verdict, tests (pooled and per season)."""
import json
import os

from . import paths

TRIV = {'season points per game': 'points a gameweek, season', 'minutes': 'minutes a gameweek, last 3', 'price': 'price'}


def _ci(c):
    return {'est': c.get('est'), 'lo': c.get('lo'), 'hi': c.get('hi')}


def tests(r, rules):
    g = r['guardrails']
    out = [{'id': 'P2', 'kind': 'primary', 'name': 'same-size Buy + Must-have list, next 3, v5 minus v1', **_ci(r['P2']['pts_next3'])},
           {'id': 'P1', 'kind': 'primary', 'name': 'rank among regular starters, v5 minus v1 three-week box sum', **_ci(r['P1']['vs_v1'])}]
    out += [{'id': f'P1-{k}', 'kind': 'primary', 'name': f'rank among starters, v5 minus {k}', **_ci(r['P1']['vs_trivial'][v])} for k, v in TRIV.items()]
    out += [{'id': 'P3-slope', 'kind': 'primary', 'name': 'calibration slope', **{k: r['P3']['slope'][k] for k in ('est', 'lo', 'hi')}},
            {'id': 'P3-MAE', 'kind': 'primary', 'name': 'MAE minus price-band baseline (starters)', **_ci(r['P3']['mae_minus_baseline'])},
            {'id': 'churn', 'kind': rules, 'name': 'weekly label churn, v5 minus 1.25 x v1', **_ci(g['churn'])},
            {'id': 'must-have', 'kind': rules, 'name': 'Must have next 3, v5 minus v1', **_ci(g['must_vs_v1'])},
            {'id': 'sell-lag', 'kind': rules, 'name': 'Sell lag minus v1 (gameweeks)', **_ci(g['sell_lag'])},
            {'id': 'sell-gap', 'kind': rules, 'name': 'Sell gap minus kept in-form', **_ci(g['sell_minus_kept'])}]
    out.append({'id': 'list-sizes', 'kind': rules, 'name': 'Must have / Buy + Must have / Trending per week',
                'value': {s: {k: v[k] for k in ('must', 'buylist', 'trending')} for s, v in g['sizes'].items()}})
    return out


def study(R, seasons, verdict, rules, title):
    return {'study': title, 'seasons': list(seasons), 'adoption': verdict, 'pooled': tests(R['pooled'], rules),
            'per_season': {s: tests(R[s], rules) for s in seasons}}


def main():
    with open(os.path.join(paths.OUT, 'v5_old_evaluation.json')) as fh:
        O = json.load(fh)
    o = study(O, paths.OLD_SEASONS, O['adoption'], 'harm check', 'frozen v5 vs v1, old seasons 2019-20 to 2021-22 (Understat-substituted inputs)')
    o['secondary'] = {'cumulative_five_seasons_partly_seen_P2': O['cumulative_five_seasons_partly_seen'],
                      'without_2019_20_P2': _ci(O['sensitivity_without_2019_20']['P2']['pts_next3']),
                      'calibration_by_position_starters': O['calibration_by_position_starters']}
    with open(os.path.join(paths.TABLES, 'v5_old_seasons_result.json'), 'w') as fh:
        json.dump(o, fh, indent=1)
    with open(os.path.join(paths.OUT, 'v5_fresh_evaluation.json')) as fh:
        Fr = json.load(fh)
    f = study(Fr, paths.FRESH_SEASONS, Fr['verdict'], 'guardrail', 'frozen v5 vs v1, fresh seasons 2022-23 and 2023-24')
    with open(os.path.join(paths.TABLES, 'v5_fresh_result.json'), 'w') as fh:
        json.dump(f, fh, indent=1)
    return o, f

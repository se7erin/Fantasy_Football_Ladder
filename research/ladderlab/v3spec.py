"""outputs/proposal_v3.json: the complete, implementable specification of rules v3, generated from
outputs/v3_params.json (the logged search) and the development seasons.  Deterministic.  Once v3 is frozen
(outputs/v3_freeze.json exists) this module only verifies that a fresh generation is byte-identical to the frozen
file and never overwrites it."""
import json
import os

import numpy as np
import pandas as pd

from . import common, paths, v3, v3rules, v3search

API_FIELDS = {
    'bootstrap-static elements': ['id', 'element_type (position)', 'team', 'now_cost (price, 0.1m)'],
    'bootstrap-static': ['total_players (managers, for the transfers-in share)'],
    'element-summary history (one row per player and fixture)': [
        'round (gameweek)', 'fixture', 'minutes', 'total_points', 'starts', 'expected_goals_conceded',
        'transfers_in', 'value (price at the time, 0.1m)'],
    'fixtures': ['id', 'event', 'team_h', 'team_a', 'finished'],
}
DERIVED = {
    'mins_3': 'mean minutes per gameweek over the player\'s last 3 gameweeks (double gameweeks summed)',
    'pts_6': 'mean points per gameweek over the last 6 gameweeks',
    'ppg_season': 'season points / gameweeks played in the season so far (gameweeks with a row)',
    'start_share_season': 'season starts / team matches so far',
    'team_xgc_3': ("team xG conceded per match over the team's matches in the last 3 gameweeks; a match's team xGC = the "
                   'largest expected_goals_conceded of the team\'s players in that fixture'),
    'log_tin': 'log(1 + 100 x tin_pct), tin_pct = transfers_in in the gameweek / managers x 100',
    'price': 'now_cost / 10 at the decision (before the next deadline)',
    'price_rise_3': 'price now minus price two gameweeks earlier (Trending demand condition)',
}


def _r(x, d=4):
    if isinstance(x, dict):
        return {k: _r(v, d) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_r(v, d) for v in x]
    if isinstance(x, (float, np.floating)):
        return None if not np.isfinite(x) else round(float(x), d)
    if isinstance(x, (np.integer,)):
        return int(x)
    return x


def loso_summary():
    L = pd.read_csv(os.path.join(paths.OUT, 'v3_search_log.csv'))
    num = ['rho_start_act', 'rho_start', 'rho_band_act', 'rho_band', 'rho_raw_act', 'rho_raw']
    with open(os.path.join(paths.OUT, 'v3_params.json')) as fh:
        P = json.load(fh)
    tag = (f"target={P['target']}, fixtures={'in' if P['fixture_components'] else 'out'}, "
           f"price={'in' if P['price_component'] else 'out'}")
    rows = {}
    pick = {'full ridge (all candidates of the position)': ('2 full ridge', tag),
            'reduced ridge (kept components)': ('3 reduced ridge', tag),
            'points card (v3 level)': ('4 card', f"{tag}, card={P['card_variant']}, bands={P['bands']}")}
    for nm, (step, cfg) in pick.items():
        X = L[(L.step == step) & (L.config == cfg)]
        rows[nm] = {'mean': X[num].mean().to_dict(), 'by_direction': X.set_index('direction')[num].to_dict('index')}
    for nm in ('v2 score', 'v1 box count', 'minutes a gameweek, last 3', 'points a gameweek, season', 'price'):
        X = L[(L.step == '1 comparators') & (L.config == nm)]
        rows[nm] = {'mean': X[num].mean().to_dict(), 'by_direction': X.set_index('direction')[num].to_dict('index')}
    return rows


def display_tables(P):
    D = common.load()
    D = D[D.season.isin(v3search.DEV_PAIR)].copy()
    R = v3.apply(D, P)
    E = D[D['eval'] & D.pts_next3.notna()]
    le = R.lab.loc[E.index]
    out = {}
    for L in ['Must have', 'Buy', 'Trending', 'Watch', 'Hold', 'Sell', 'N', v3.DASH]:
        d = E[le == L]
        out[L] = {'player_weeks': int(len(d)), 'per_week': v3.per_week(E, R.lab, [L]), 'next3_mean': float(d.pts_next3.mean()),
                  'p_at_least_one_6plus_next3': float(d.high3.mean()), 'p_6plus_next_game': float(d.high1.mean()),
                  'lift_next_game_vs_position': float(d.high1.mean() / d.pos_rate_high1.mean())}
    lv = R.level.loc[E.index]
    cuts = [float(np.quantile(lv, q)) for q in (0.2, 0.4, 0.6, 0.8)]
    band = np.searchsorted(np.asarray(cuts), lv.to_numpy(), side='right')
    lvl = {}
    for k in range(5):
        d = E[band == k]
        lvl[f'band {k + 1} of 5'] = {'level_from': cuts[k - 1] if k else None, 'level_below': cuts[k] if k < 4 else None,
                                     'player_weeks': int(len(d)), 'next3_mean': float(d.pts_next3.mean()),
                                     'p_at_least_one_6plus_next3': float(d.high3.mean())}
    return out, lvl, cuts


def build():
    with open(os.path.join(paths.OUT, 'v3_params.json')) as fh:
        P = json.load(fh)
    labels_tab, level_tab, cuts = display_tables(P)
    lp = P['labels']
    spec = {
        'name': 'FPL player ladder, rules v3',
        'status': 'frozen candidate: to be judged once on 2022-23 + 2023-24 by outputs/preregistration_v3.json',
        'reference_implementation': 'ladderlab/v3rules.py (standard library only; tests/test_v3.py: identical labels to the '
                                    'pandas version on every season)',
        'inputs': {'fpl_api_fields': API_FIELDS, 'derived': {k: DERIVED[k] for k in sorted(DERIVED)},
                   'fixture_features': ('none: next-fixture candidates did not raise the objective by 0.005 in both '
                                        'directions (and the final schedule moves fixtures: outputs/tables/v3_schedule_drift.csv)')},
        'level': {
            'meaning': ('expected points over the next three gameweeks compared with regular starters of the same position '
                        'and price (starter-adjusted next-3 points); base + the points of the band each component falls in'),
            'band_rule': 'band b covers edges[b-1] <= value < edges[b]; points[b] is added',
            'missing_values': {k: P['fill'][k] for k in sorted(v3rules.PARAMS['fill'])},
            'card': {pos: {'base': c['base'], 'components': [
                {'feature': x['feature'], 'name': P['names'][x['feature']], 'edges': x['edges'], 'points': x['points']}
                for x in c['components']]} for pos, c in P['card'].items()},
            'expected_next3_points': {'formula': 'level + a + b x price', 'by_position': P['price_curve']},
            'fitted': (f"ridge on band indicators made monotone ({P['card_variant']}), {P['bands']} bands at rounded "
                       f"training quantiles {P['quantiles']}, points rounded to 0.5, fitted on 2024-25 + 2025-26 to "
                       f"{P['target_column']}"),
        },
        'labels': {
            'parameters': lp,
            'rank': 'players of the gameweek by level (high first), ties by season points per gameweek (high first), then player id',
            'rules_in_order': [
                f"in form: rank <= {lp['BUY_N']}" + (' in this and the previous decision' if lp['ENTRY_WEEKS'] == 2 else '') +
                f"; stays in form while rank <= {lp['STAY_N']}",
                f"Must have: {lp['MUST_N']} in-form players a week ("
                + {'slots': 'the best-ranked in-form DEF, MID and FWD, then the next best-ranked in-form players',
                   'level': 'the best ranks', 'expected': 'the highest expected next-3 points'}[lp['MUST_BY']] + '); other in-form: Buy',
                (f"Hold / Sell: the {lp['WINDOW']} decisions after the last in-form one; expected gap = mean expected next-3 "
                 f"points of this week's in-form players of his position costing <= his price + {lp['REPL_PRICE']}m, minus "
                 f"his own; Sell when the gap >= {lp['GAP']} (shown {lp['SELL_WEEKS']} decision(s), then the window closes), "
                 'else Hold'),
                ('Trending: ' + (f"rank <= {lp['BUY_N']} but not yet in form (first week of the two-week entry) and price up "
                                 'over the last three gameweeks' if lp['TREND']['kind'] == 'breakthrough' else "v1's Trending")),
                f"Watch: rank <= {lp['WATCH_N']}",
                f"-: no minutes in the last three gameweeks, or level <= {lp['DASH_LEVEL']} (maps to v1's 0-1 boxes in spirit: "
                "the bottom of the pool; its share was matched to v1's on 2024-25 + 2025-26)",
                'N: everyone else',
            ],
            'double_gameweeks': 'both matches count in every input and outcome (gameweek totals)',
        },
        'displayed_probabilities_development': {'by_label': labels_tab, 'by_level_band': level_tab, 'level_band_cuts': cuts,
                                                'note': 'in-sample on 2024-25 + 2025-26; re-checked on the fresh holdouts'},
        'development': {'configurations_tried': P['configurations_tried'], 'search_log': 'outputs/v3_search_log.csv',
                        'leave_one_season_out_spearman': loso_summary()},
        'list_size_targets': P['list_targets'],
    }
    return _r(spec)


def text(spec):
    return json.dumps(spec, indent=1, sort_keys=True, ensure_ascii=False) + '\n'


def main():
    p = os.path.join(paths.OUT, 'proposal_v3.json')
    new = text(build())
    frozen = os.path.exists(os.path.join(paths.OUT, 'v3_freeze.json'))
    if frozen and os.path.exists(p):
        with open(p, encoding='utf-8') as fh:
            old = fh.read()
        if old != new:
            raise SystemExit('proposal_v3.json is frozen and a fresh generation differs: not overwritten (check determinism)')
        print('proposal_v3.json: frozen, regenerated identically')
        return
    with open(p, 'w', encoding='utf-8') as fh:
        fh.write(new)
    print('proposal_v3.json written')

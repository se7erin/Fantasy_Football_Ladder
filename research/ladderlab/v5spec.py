"""outputs/proposal_v5.json: the complete, implementable specification of rules v5, generated from
outputs/v5_params.json, the search log, the gate record and the development seasons.  Deterministic.  Once v5 is
frozen (outputs/v5_freeze.json exists) this only verifies that a fresh generation is byte-identical."""
import json
import os

import numpy as np
import pandas as pd

from . import common, paths, v4search, v5, v5rules
from .v3spec import API_FIELDS as _A3, DERIVED as _D3, _r

API_FIELDS = {k: list(v) for k, v in _A3.items()}
API_FIELDS['element-summary history (one row per player and fixture)'] += [
    'expected_goal_involvements (xGI, midfield chances)', 'expected_goals (summed per team and match: team xG)']
API_FIELDS['fixtures'] += ['team_h_score', 'team_a_score (goals conceded per match: next opponent strength)']

DERIVED = dict(_D3, **{
    'ppg_shr': 'season points per gameweek shrunk toward a + b x price (per position) with K_PPG gameweeks of weight',
    'xgi90_6_shr': "xGI per 90 over the last 6 gameweeks shrunk toward the position's typical starter with M0 minutes",
    'mins_pg_season': 'season minutes per gameweek played', 'team_xg_pg': 'team xG per match this season',
    'opp_conc_next': "next opponent's goals conceded per match so far (next gameweek's first fixture)",
    'starts_3': 'starts in the last 3 gameweeks'})


def build():
    with open(os.path.join(paths.OUT, 'v5_params.json')) as fh:
        P = json.load(fh)
    with open(os.path.join(paths.TABLES, 'v5_gate.json')) as fh:
        G = json.load(fh)
    D = common.load()
    D = D[D.season.isin(v4search.DEV_PAIR)].copy()
    R, _ = v5.apply(D, P)
    E = D[D['eval'] & D.pts_next3.notna()]
    le = R.lab.loc[E.index]
    disp = {}
    for L in ['Must have', 'Buy', 'Trending', 'Watch', 'Hold', 'Sell', 'N', v5.DASH]:
        d = E[le == L]
        disp[L] = {'player_weeks': int(len(d)), 'per_week': float(d.groupby(['season', 'g']).size().reindex(
            E[['season', 'g']].drop_duplicates().set_index(['season', 'g']).index, fill_value=0).mean()),
            'next3_mean': float(d.pts_next3.mean()), 'p_at_least_one_6plus_next3': float(d.high3.mean()),
            'p_6plus_next_game': float(d.high1.mean()), 'lift_next_game_vs_position': float(d.high1.mean() / d.pos_rate_high1.mean())}
    L_ = pd.read_csv(os.path.join(paths.OUT, 'v5_search_log.csv'))
    X = L_[L_.step.str.match(r'^[1-4] ') & ~L_.direction.isin(['rule', 'both'])]
    loso = {r.config: {'spearman_actionable': r.rho_act, 'spearman_all': r.rho_all, 'mae_actionable': r.mae_act, 'slope': r.slope}
            for r in X.groupby(['step', 'config'], sort=False)[['rho_act', 'rho_all', 'mae_act', 'slope']].mean().reset_index().itertuples()}
    lp = P['labels']
    feats = sorted({c['feature'] for q in P['model']['card'].values() for c in q['components']})
    spec = {
        'name': 'FPL player ladder, rules v5',
        'status': ('frozen: judged once on 2022-23 + 2023-24 by outputs/preregistration_v5.json (which records the coordinator\'s '
                   'decision to change the Must-have guardrail after the development gate)'),
        'reference_implementation': 'ladderlab/v5rules.py (standard library; tests/test_v5.py: identical to the pandas version on '
                                    '2024-25, 2025-26 and 2026-27)',
        'inputs': {'fpl_api_fields': API_FIELDS, 'derived': {k: DERIVED[k] for k in feats if k in DERIVED},
                   'priors': P['priors'], 'M0_minutes': P['M0'], 'K_PPG_gameweeks': P['K_PPG'],
                   'fixtures': 'next gameweek only (the final schedule moves 17.8-29.6% of three-gameweek windows in the fresh seasons)'},
        'level': {'meaning': 'expected points over the next three gameweeks (double gameweeks both matches, blanks 0)',
                  'formula': 'base + sum of weight x (value - centre); a missing value counts as the centre; tenths = floor(10 x level + 0.5)',
                  'card': {q: {'base': c['base'], 'components': [{'feature': k['feature'], 'name': P['names'][k['feature']],
                                                                  'centre': k['centre'], 'weight_per_unit': k['weight']}
                                                                 for k in c['components']]} for q, c in P['model']['card'].items()},
                  'chosen_because': f"best leave-one-season-out rank among starters with calibration 0.75-1.25 ({P['level_choice']})"},
        'labels': {'parameters': lp, 'rules_in_order': [
            f"rank_pos: rank within the position that gameweek (tenths high first, then season ppg, then id)",
            f"in form: rank_pos <= {lp['B']} and 2+ starts in the last 3 to enter; stays while within {lp['H']['DEF']} more places",
            f"Must have: the best in-form {', '.join(lp['MUST_SLOTS'])} by rank, then the in-form players highest above their position's "
            f"typical secure starter, {lp['MUST_N']} in all; other in-form: Buy",
            f"Hold / Sell: the {lp['WINDOW']} decisions after leaving form; Sell when affordable (price <= his + {lp['REPL_PRICE']}m) in-form "
            f"players of his position are expected to score {lp['GAP']:g}+ more (shown {lp['SELL_WEEKS']} decision), else Hold",
            f"Trending: within {lp['TREND']['below']} places below the entry rank, expected points up >= {lp['TREND']['rise']:g}, price or "
            f"transfers in rising", f"Watch: rank_pos <= int({lp['WATCH_K']:g} x B + 0.5)",
            f"-: no minutes in the last 3 or expected points <= {lp['DASH_LEVEL']:g}", 'N: everyone else']},
        'display': {'value': ('expected next 3 minus the mean of the other secure starters of his position and price band that '
                              'gameweek (exact tenths, rounded half up)'), 'value_band_edges': P['value_band_edges'],
                    'form': (f"points over the last three gameweeks minus his level three decisions earlier (tenths); hot >= "
                             f"+{P['form_band']:g}, cold <= -{P['form_band']:g}; display only (adds nothing to the level out of sample)")},
        'displayed_probabilities_development': {'by_label': disp, 'note': 'in-sample on 2024-25 + 2025-26'},
        'development': {'configurations_tried': P['configurations_tried'], 'search_log': 'outputs/v5_search_log.csv',
                        'leave_one_season_out': loso, 'gate': G['gate']},
        'list_size_targets': {'must_per_week': [3, 7], 'buylist_per_week': [10, 20], 'trending_per_week': [0.3, 4]},
    }
    return _r(spec)


def main():
    p = os.path.join(paths.OUT, 'proposal_v5.json')
    new = json.dumps(build(), indent=1, sort_keys=True, ensure_ascii=False) + '\n'
    if os.path.exists(os.path.join(paths.OUT, 'v5_freeze.json')) and os.path.exists(p):
        with open(p, encoding='utf-8') as fh:
            if fh.read() != new:
                raise SystemExit('proposal_v5.json is frozen and a fresh generation differs: not overwritten')
        print('proposal_v5.json: frozen, regenerated identically')
        return
    with open(p, 'w', encoding='utf-8') as fh:
        fh.write(new)
    print('proposal_v5.json written')

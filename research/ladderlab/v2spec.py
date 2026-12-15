"""Write outputs/proposal_v2.json: the complete, implementable specification of rules v2, its evaluation against the
pre-registered criteria, and the per-label probabilities to display."""
import datetime as dt
import json
import os

import pandas as pd

from . import paths, v2rules

API_FIELDS = {
    'element-summary history (per player, per match)': ['round', 'fixture', 'was_home', 'opponent_team', 'total_points',
                                                         'minutes', 'starts', 'expected_goal_involvements',
                                                         'expected_goals_conceded', 'transfers_in', 'transfers_balance',
                                                         'selected', 'value'],
    'bootstrap-static elements': ['id', 'element_type', 'team', 'now_cost', 'status', 'chance_of_playing_next_round',
                                  'minutes'],
    'fixtures': ['id', 'event', 'team_h', 'team_a', 'team_h_score', 'team_a_score', 'finished', 'finished_provisional',
                 'kickoff_time'],
}
CHECKED = ('All listed fields are present per match in the app\'s cached 2026-27 element-summary histories (checked on the '
           'frozen snapshot, data/raw/2026-27) and in the vaastav 2024-25 and 2025-26 files. starts and '
           'expected_* exist from 2022-23 on; defensive_contribution exists only from 2025-26 and is NOT used by v2.')


def weaknesses(c21):
    r1, r2 = c21['results'][paths.HOLD1], c21['results'][paths.HOLD2]
    a, b = r1['v1'], r1['v2']
    gv2 = {(g['label'], g['delta'], g['stat']): g for g in r1['gaps_v2']}
    hold, sell = gv2.get(('Hold', 0.5, 'gap3_mean')), gv2.get(('Sell', 0.5, 'gap3_mean'))
    out = [f"Must have, price-adjusted: on 2025-26 v2 Must have beat its price peers by {b['band3']['Must have']['mean']:.2f} points over "
           f"three gameweeks against {a['band3']['Must have']['mean']:.2f} for v1's (criterion 2 "
           + ('failed' if not r1['verdicts']['2']['pass'] else 'passed') + "); v1's edge comes from expensive Buys, an effect that did not "
           "hold out of sample in Q1. In raw points and chance of a 6+ game the two are close.",
           f"Trending: v2 converts to Buy/Must have within 3 weeks {b['trending_conversion']['mean']:.0%} of the time against v1's "
           f"{a['trending_conversion']['mean']:.0%} (2025-26), while catching {b['trending_recall']['mean']:.0%} of new form runs against "
           f"{a['trending_recall']['mean']:.0%}; criterion 4 failed on both holdouts",
           (f"Hold and Sell: on 2025-26 both are worth replacing on a free transfer (gap to affordable Buys {hold['mean']:+.2f} for Hold, "
            f"{sell['mean']:+.2f} for Sell over three gameweeks), so the line between them is thin; neither clears a -4 hit") if hold and sell else '',
           f"The Buy list (Buy + Must have) is longer than v1's: {b['buylist_per_week']:.0f} a week against {a['buylist_per_week']:.0f} in 2025-26",
           'Both holdouts were read for the first v2 before the refined criteria were written, so criteria 1-5, 7 and 8 are not clean '
           'tests of this version; criteria 6 and 9 are. A clean test needs 2026-27 from GW13 on.']
    return [w for w in out if w]


def main():
    with open(os.path.join(paths.TABLES, 'v2_criteria.json')) as fh:
        crit = json.load(fh)
    with open(os.path.join(paths.TABLES, 'v21_criteria.json')) as fh:
        c21 = json.load(fh)
    with open(os.path.join(paths.OUT, 'preregistration.json')) as fh:
        prereg = json.load(fh)
    with open(os.path.join(paths.OUT, 'preregistration_v2.json')) as fh:
        prereg2 = json.load(fh)
    dt_ = pd.read_csv(os.path.join(paths.TABLES, 'v21_display.csv'))
    prob = {}
    for r in dt_[dt_['sample'] == 'past'].to_dict('records'):
        cur = dt_[(dt_['sample'] == '2026-27') & (dt_.label == r['label'])]
        prob[r['label']] = {'mean_next3_points': round(r['next3'], 1), 'p_at_least_one_6plus_in_next3': round(r['p_high3'], 3),
                            'price_adjusted_next3': round(r['band3'], 2), 'next_game_p_6plus': round(r['p_high1'], 3),
                            'next_game_lift_over_typical_player_of_position': round(r['lift_high1'], 2),
                            'share_under_6_5m': round(r['share_under_6_5'], 2), 'player_weeks': int(r['player_weeks']),
                            'observed_2026_27': None if cur.empty else {'player_weeks': int(cur.player_weeks.iloc[0]),
                                                                         'p_at_least_one_6plus_in_next3': round(cur.p_high3.iloc[0], 3)}}
    names = {int(c['id']): c['name'] for c in prereg['criteria']}
    names2 = {int(c['id']): c['name'] for c in prereg2['criteria']}
    results = {s: {names[int(k)]: v['pass'] for k, v in crit['results'][s]['verdicts'].items()}
               for s in (paths.HOLD1, paths.HOLD2, paths.DEV)}
    results2 = {s: {names2[int(k)]: v['pass'] for k, v in c21['results'][s]['verdicts'].items()}
                for s in (paths.HOLD1, paths.HOLD2, paths.DEV)}
    spec = {
        'name': 'FPL player ladder rules v2 (research proposal)',
        'status': 'proposal only; not wired into the app',
        'built_utc': dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
        'reference_implementation': 'research/ladderlab/v2rules.py (standard library only); tests: research/tests/test_v2.py',
        'version': 'v2.1 (2026-11-30): the first v2 with Must have on merit (no price condition), a level score for every player, Sell judged against replacements',
        'fitted_on': '2024-25 only',
        'criteria_results': {
            'refined': {'pre_registration': 'outputs/preregistration_v2.json (written ' + prereg2['written_utc'] + ')',
                        'pass_fail': results2, 'burned_on_holdouts': c21['burned_on_holdouts'],
                        'details': 'outputs/tables/v21_criteria.json, v21_gaps.csv, v21_label_table.csv, v21_price_mix.csv, v21_level.csv'},
            'first_criteria_first_v2': {'pre_registration': 'outputs/preregistration.json (written ' + prereg['written_utc'] + ')',
                                        'pass_fail': results, 'details': 'outputs/tables/v2_criteria.json',
                                        'sensitivity_HIGH_GOOD_thresholds': crit['sensitivity'],
                                        'note': 'the first v2 had Must have = haul 5/5 and price >= 6.0m (parameters v2rules.V2_0)'}},
        'outcomes': {'first': prereg['outcomes'], 'refined': prereg2['outcomes']},
        'inputs': {'row_fields': v2rules.NEEDS, 'api_fields_used': API_FIELDS, 'availability': CHECKED},
        'decision_row': ('one row per player and gameweek g = what is known before the g+1 deadline; exists when the player '
                         'has history rows for rounds g-2, g-1 and g and a row for g+1 (or, for the latest gameweek, his team '
                         'has a fixture in g+1), exactly as the app engine builds its indicator rows; zero-minute rows follow '
                         'the engine\'s existing rule'),
        'components': {
            'Form': {'all': 'pts_3 = mean total_points over rounds g-2..g; 2 if >= 6.0, 1 if >= 3.0, else 0'},
            'Minutes': {'all': 'starts_3 = sum of starts over rounds g-2..g; 2 if 3, 1 if 2, else 0'},
            'Quality': {'all': 'ppg_season = mean total_points per gameweek over all history rows with round <= g; 2 if >= 4.0, 1 if >= 2.5, else 0'},
            'Chances': {'MID, FWD': 'xgi_3 = sum of expected_goal_involvements over rounds g-2..g; 2 if >= 1.5, 1 if >= 0.5, else 0',
                        'DEF': '1 if xgi_3 >= 0.25, plus 1 if team_xgc_pg <= 1.2 (0-2)',
                        'GKP': '2 if team_xgc_pg <= 1.1, 1 if team_xgc_pg <= 1.5, else 0',
                        'team_xgc_pg': v2rules.NEEDS['team_xgc_pg']},
            'Demand': {'all': 'tin_pct = 100 x transfers_in of round g / 11.3 million; 1 if >= 0.2, else 0'},
            'Fixture': {'all': 'the app\'s ease of the next opponent (tertiles of goals conceded per game by the 20 teams up to g); 1 if Easy or Medium, 0 if Hard'},
            'score': 'Form + Minutes + Quality + Chances + Demand + Fixture (0-10)',
            'haul': 'Quality + Chances + Fixture (0-5)',
            'thresholds_inclusive': True,
        },
        'state_machine': {
            'order': ['first row of the player', 'Buy test (not from Buy or Hold)', 'Buy rules', 'Hold rules',
                      'Trending / Watch / N / - by score'],
            'first_row': 'Watch if score >= 5, N if 3-4, - if 0-2 (never Buy on the first row)',
            'buy_test': 'score >= 8 and previous row score >= 8 and score + previous score >= 17',
            'buy': 'stays Buy while score >= 5; score 3-4 -> Hold; score <= 2 -> Sell',
            'hold': 'next row: score >= 5 -> Buy; otherwise Sell',
            'sell': 'lasts one row; the following row is decided like N (Buy test, then Trending/Watch/N/-)',
            'trending': 'not Buy/Hold: score >= 9 (one more row at 8+ makes him a Buy)',
            'watch': 'score 5-8', 'n': 'score 3-4', 'dash': 'score 0-2; also every player without a current row ("no recent games")',
            'must_have': 'display overlay on Buy: score >= 9, haul = 5 (Quality 2, Chances 2, Fixture 1) and Minutes = 2 (started all three); no price or ownership condition',
            'sell_persistence': ('one row: on 2024-25 the gap between the sold player and affordable Buys disappeared one week after the '
                                 'Sell (outputs/tables/v21_sell_persistence.csv); on 2025-26 it partly persisted, worth a prospective test of two weeks'),
            'previous_row': 'k1 is the previous decision row (as the app\'s ladder2), so a blank gameweek freezes the ladder',
            'run_length': 'consecutive rows in Buy (incl. Must have); shown, not used: the chance of continuing does not change with run length (outputs/tables/v2_run_length.csv)',
            'parameters': v2rules.PARAMS,
        },
        'edge_cases': {
            'new player or fewer than 3 gameweeks': 'no decision row -> shown as - with the reason "no recent games" (as the app today)',
            'blank gameweek': 'no row for that gameweek (rows need g-2..g and g+1); the state freezes; reason says his team had no fixture (as the app today)',
            'double gameweek': ('sum both matches of the round for pts_3, starts_3, xgi_3, ppg_season and transfers taken once; '
                                'the app engine currently keeps only the later match of a round (by_round) and needs this change '
                                'before the first double gameweek'),
            'ruled out or a major doubt': 'the app\'s override is kept: a ruled-out Buy, Must have, Hold or Sell shows as Sell; anyone else as -',
            'latest gameweek between rounds': 'current price from bootstrap and a fixture check for g+1, exactly as the app engine',
            'missing team_xgc_pg': 'treated as no Chances points for keepers and no defence point for defenders',
        },
        'level': ('LEVEL = the score (0-10), output for every player with a row (players without one: level 0, label -). It is the '
                  'strength used to rank a squad weakest first; a Sell can have a higher level than an N. Mean next-3 points rise '
                  'monotonically over level buckets 0-1, 2-3, 4-5, 6-7, 8-10 on every season (outputs/tables/v21_level.csv).'),
        'reason_shown_in_app': 'e.g. "Form 2/2 · Minutes 2/2 · Quality 2/2 · Chances 2/2 · Demand 0/1 · Fixture 1/1 = 9/10 · haul 5/5 · Must have" plus the label figures below (v2rules.why)',
        'display_probability': {'source': 'player-weeks from gameweek 6 on, 2024-25 and 2025-26 pooled (2026-27 observed alongside)',
                                'what_to_show': 'next three gameweeks first (mean points, chance of at least one 6+), then the next game as a chance and as a multiple of the typical player of his position',
                                'table': prob},
        'sell_against_replacements': 'outputs/tables/v21_gaps.csv: for each Sell/Hold week, affordable Buy/Must-have players of the same position (+0.0/+0.5/+1.0m) minus his own next-3/next-5',
        'optional_annotation': 'proven-manager ownership (server/deep.py) may be shown beside the label; it is not part of any rule (no history to test it)',
        'known_weaknesses': weaknesses(c21),
    }
    with open(os.path.join(paths.OUT, 'proposal_v2.json'), 'w') as fh:
        json.dump(spec, fh, indent=1, ensure_ascii=False)
    print('proposal_v2.json written')
    return spec


if __name__ == '__main__':
    main()

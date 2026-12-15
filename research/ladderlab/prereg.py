"""Pre-registered success criteria for v2, fixed before v2 was designed or evaluated on any holdout.

Written to outputs/preregistration.json by `python -I run.py prereg` (the file keeps its first timestamp; the
pipeline never rewrites it, so the record shows when the criteria were fixed).  The report prints this file
verbatim next to the pass/fail results.
"""
import datetime as dt
import json
import os

from . import paths

PREREG = {
    'fixed_before': 'v2 design (2024-25 only) and before any v2 number on 2025-26 or 2026-27 was computed',
    'outcomes': {
        'HIGH': 'points in gameweek g+1 >= 6 (one threshold for every position)',
        'GOOD': 'points in gameweek g+1 >= 5 (one threshold for every position)',
        'why_these': ('6 points is a return-level game in every position under FPL scoring (GKP/DEF clean sheet with 60+ '
                      'minutes = 6, FWD goal with 60+ minutes = 6, MID goal = 7, any assist with 60+ minutes = 5). On 2024-25 '
                      '(development) the share of 60+-minute games reaching 6+ was GKP 24%, DEF 26%, MID 19%, FWD 35%: '
                      'the same order of magnitude, so one threshold excludes no position. Position-specific thresholds '
                      'would equalise base rates but make "Must have" mean a different number of points per position, '
                      'while a manager banks points. GOOD = 5+ is "a return": every goal, assist or defender clean sheet '
                      'with 60+ minutes reaches it. FPL scoring is lumpy, so GOOD and HIGH differ mainly by assist-only games.'),
        'sensitivity': 'HIGH at 5+ and 7+, GOOD at 4+ and 6+ are reported beside the main results',
        'next_game': 'gameweek g+1; both matches of a double gameweek count; decision rows need a fixture in g+1',
        'good_form': 'label Buy or Must have',
    },
    'seasons': {'fit': '2024-25 only', 'primary_holdout': '2025-26', 'second_check': '2026-27 GW1-12 (small)',
                'note': ('v2 components may draw on Q7 results that held out of sample (the coordinator allowed this), so '
                         '2025-26 is not perfectly clean for the choice of components; weights and thresholds are fitted on '
                         '2024-25 only. If any rule is changed after reading 2025-26 results, 2025-26 is burned and 2026-27 is '
                         'the clean check.')},
    'labels_compared': ('v1 = the app rules (server/ladder.py) with the app display split of N applied as a label: an N with '
                        '0-1 boxes this week is "–". v2 = the proposed rules. Evaluation rows: gameweek 6 onward.'),
    'uncertainty': 'player-clustered bootstrap, 1000 replicates, 95% percentile intervals; pass rules use point estimates unless stated',
    'criteria': [
        {'id': 1, 'name': 'Ordering',
         'metric': 'P(HIGH) per label',
         'pass': 'point estimates strictly ordered Must have > Buy > Hold > Sell and Trending > Watch > N > –'},
        {'id': 2, 'name': 'Must have',
         'metric': "P(HIGH) and mean next-game points of Must have; Must have list size per week; weeks with a DEF, MID and FWD Must have",
         'pass': ("v2 Must have P(HIGH) > v1 Must have P(HIGH) AND v2 mean next-game points > v1's AND v2 averages >= 4 Must haves "
                  "per week AND DEF, MID and FWD each have at least one Must have in >= 50% of weeks")},
        {'id': 3, 'name': 'Buy list quality at comparable size',
         'metric': ('each week both Buy+Must-have lists are cut to N_w = min(|v1|, |v2|) players, each ranked by its own rule set '
                    '(v1: boxes over three weeks, then points a game; v2: v2 score, then points a game); mean next-3 points and '
                    'P(GOOD) over the cut lists; paired player-clustered bootstrap'),
         'pass': 'v2 cut list has higher mean next-3 points AND higher P(GOOD) than v1 cut list'},
        {'id': 4, 'name': 'Trending',
         'metric': ('conversion = P(Buy or Must have in any of the next 3 gameweeks | Trending), rows with 3 observable weeks; '
                    'recall = share of form-run entries (first week of Buy/Must have after a week without) whose player was '
                    'Trending in at least one of the 3 previous gameweeks; lead time = weeks from the first such Trending week '
                    'to the entry'),
         'pass': "v2 conversion > v1 conversion AND v2 recall > v1 recall"},
        {'id': 5, 'name': 'Watch',
         'metric': 'P(Trending, Buy or Must have in any of the next 3 gameweeks | Watch) versus | N',
         'pass': 'Watch rate >= 2 x N rate AND the 95% interval of the difference excludes zero (judged for v2; v1 reported)'},
        {'id': 6, 'name': 'Hold versus Sell',
         'metric': ('P(GOOD) of Hold and Sell; P(Buy or Must have within 3 | Hold) and | Sell; mean next-3 and next-5 points; '
                    '"sold then immediately scored" = share of Sell player-weeks followed by HIGH next game'),
         'pass': ("v2: Hold P(GOOD) - Sell P(GOOD) >= 5 percentage points AND Hold's return-to-form rate > Sell's AND Sell's "
                  "mean next-3 and next-5 < Hold's AND v2's sold-then-scored share < v1's")},
        {'id': 7, 'name': 'Overall discrimination',
         'metric': ("label score = each label's mean next-3 points on 2024-25 under the same rule set; Spearman(label score, "
                    "next-3 points) and AUC(label score, HIGH) over all evaluation rows; share of the ceiling = Spearman of the "
                    "label score / Spearman of the ridge reference model (fitted on 2024-25)"),
         'pass': 'v2 > v1 on both Spearman and AUC, on each holdout'},
        {'id': 8, 'name': 'Stability',
         'metric': ("weekly label churn = share of players' consecutive-week rows whose label changes; Buy-list entries + exits "
                    "per week reported"),
         'pass': 'v2 churn <= 1.25 x v1 churn'},
    ],
    'verdict_rule': ('Each criterion is reported pass/fail literally for 2025-26 (primary) and 2026-27 (second check). A label '
                     'whose criterion fails keeps v1 behaviour unless a 2024-25-only iteration fixes it; any iteration after '
                     'reading 2025-26 is disclosed and 2026-27 then serves as the clean check.'),
}


def main():
    p = os.path.join(paths.OUT, 'preregistration.json')
    if os.path.exists(p):
        with open(p) as fh:
            old = json.load(fh)
        if {k: v for k, v in old.items() if k != 'written_utc'} != PREREG:
            raise SystemExit('outputs/preregistration.json differs from prereg.PREREG: the criteria were fixed earlier '
                             'and must not change silently')
        print('pre-registration unchanged, written', old['written_utc'])
        return old
    paths.ensure(paths.OUT)
    rec = dict(PREREG, written_utc=dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'))
    with open(p, 'w') as fh:
        json.dump(rec, fh, indent=1)
    print('pre-registration written', rec['written_utc'])
    return rec


if __name__ == '__main__':
    main()


PREREG2 = {
    'supersedes': 'outputs/preregistration.json (kept unchanged as the record of the first criteria)',
    'reason': ('four refinements approved by the user on 2026-11-30: next-three-game horizon for Must have and Buy; '
               'price-adjusted judgement for every label and no promotion for price or ownership as such; Sell judged '
               'against realistic replacements; one level score for every player'),
    'fixed_before': 'any revised-v2 number on 2025-26 or 2026-27 was computed; revised v2 is fitted on 2024-25 only',
    'already_seen_before_this_file': {
        'first_v2_frozen_2026_11_29': ('on 2025-26 and on 2026-27 GW1-12, all eight original criteria for v2 and v1: P(6+ next '
                                       'game), mean next-game points and P(5+) per label; Must-have list size and position '
                                       'coverage; same-size Buy-list next-3 (raw and band-adjusted) and P(5+); Trending '
                                       'conversion, recall and lead; Watch and N step-up rates; Hold and Sell P(5+), '
                                       'return-to-form, next-3 and next-5; Spearman and AUC of label means; churn. Also the '
                                       'pooled 2024-25+2025-26 label frequencies, run-length tables for all seasons and the '
                                       '2026-27 example histories.'),
        'v1': 'raw and band-adjusted next-1/3/5 points per v1 label on all three seasons (questions 1-7), the ceiling models',
        'consequence': ('both holdouts are burned for criteria 1, 2, 3, 4, 5, 7 and 8 as far as the score-based v2 family is '
                        'concerned (the revised v2 keeps the first v2\'s score and entry rule). Criteria 6 (replacement gap) and '
                        '9 (level monotonicity) were never computed on a holdout and are fresh. Every rule change from here is '
                        'made on 2024-25 only. A clean test needs new data: 2026-27 from GW13 on.'),
    },
    'outcomes': {
        'next3': 'points in gameweeks g+1..g+3 (double gameweeks both matches, blanks 0)',
        'high3': 'at least one gameweek with 6+ points among g+1..g+3',
        'price_adjusted': ('minus what players of the same position and price sextile scored (other players only, pooled over the '
                           'season) and minus that gameweek\'s general level; for high3 the excess probability'),
        'next_game_secondary': 'P(6+ in g+1) and lift = P(6+ | label) / P(6+) of all players of the same position that week',
    },
    'criteria': [
        {'id': 1, 'name': 'Ordering (price-adjusted, next 3)',
         'pass': 'band-adjusted next-3 points strictly ordered Must have > Buy > Hold > Sell and Trending > Watch > N > –'},
        {'id': 2, 'name': 'Must have on merit',
         'pass': ("v2 Must have beats v1 Must have on band-adjusted next-3 AND on excess P(at least one 6+ in next 3); v2 averages "
                  ">= 4 a week; DEF, MID and FWD each have one in >= 50% of weeks; >= 20% of v2 Must-have player-weeks cost under "
                  "6.5m; v2's rule has no price or ownership condition")},
        {'id': 3, 'name': 'Buy list at comparable size',
         'pass': 'lists cut to the same size each week (own ranking): v2 > v1 on band-adjusted next-3 AND on excess P(at least one 6+ in next 3)'},
        {'id': 4, 'name': 'Trending', 'pass': 'v2 conversion > v1 AND v2 recall > v1 (definitions as before)'},
        {'id': 5, 'name': 'Watch', 'pass': 'P(Trending+ within 3 | Watch) >= 2 x the N rate, difference interval above zero'},
        {'id': 6, 'name': 'Sell against replacements',
         'metric': ("replacement set = the rule set's own Buy/Must-have players that week in the same position costing <= his price + "
                    "0.5m; gap = the set's mean next-3 points minus his next-3 points; also reported: + 0.0m and + 1.0m, top 1 and top "
                    "3 of the set by v2 level, next-5, and the -4 hit framing (gap > 4)"),
         'pass': 'v2 Sell gap > 0 with the 95% interval above zero (a free transfer pays) AND v2 Hold gap < v2 Sell gap AND v2 Sell gap >= v1 Sell gap'},
        {'id': 7, 'name': 'Discrimination (price-adjusted)',
         'pass': "Spearman(label score, band-adjusted next 3) v2 > v1, label score = the label's 2024-25 mean band-adjusted next 3"},
        {'id': 8, 'name': 'Stability', 'pass': 'v2 weekly label churn <= 1.25 x v1'},
        {'id': 9, 'name': 'Level orders next-3 points',
         'pass': 'mean next-3 points strictly increasing over v2 level buckets 0-1, 2-3, 4-5, 6-7, 8-10'},
    ],
    'thin_cells': 'cells under about 100 player-weeks (Must have, Hold, Sell, Trending per season) are reported as real but unproven',
}


def main2():
    p = os.path.join(paths.OUT, 'preregistration_v2.json')
    if os.path.exists(p):
        with open(p) as fh:
            old = json.load(fh)
        if {k: v for k, v in old.items() if k != 'written_utc'} != PREREG2:
            raise SystemExit('outputs/preregistration_v2.json differs from prereg.PREREG2: fixed earlier, must not change silently')
        print('refined pre-registration unchanged, written', old['written_utc'])
        return old
    rec = dict(PREREG2, written_utc=dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'))
    with open(p, 'w') as fh:
        json.dump(rec, fh, indent=1, ensure_ascii=False)
    print('refined pre-registration written', rec['written_utc'])
    return rec


PREREG3 = {
    'title': 'Rules v3: criteria for the one evaluation on the fresh holdout seasons 2022-23 and 2023-24',
    'fixed_before': ('any label or outcome statistic of rules v1, v2 or v3 on 2022-23 or 2023-24.  Seen on those seasons '
                     'before this file: column availability and feature-level checks (tests/test_fresh_panel.py), row '
                     'counts, duplicate counts, and the fixture-schedule drift (fixtures only, schedule.py)'),
    'rule_sets': {'v1': "the app's rules (server/ladder.py); '-' = N with 0-1 boxes",
                  'v2': 'v2.1 exactly as frozen in round 2 (ladderlab/v2rules.PARAMS)',
                  'v3': 'outputs/proposal_v3.json = ladderlab/v3rules.py (sha256 of both recorded at the freeze)'},
    'data': ('fresh holdouts: 2022-23 (decision rows from gameweek 18, evaluation rows from gameweek 21: expected stats '
             'and starts are missing before gameweek 16) and 2023-24 (evaluation from gameweek 6); vaastav commit '
             '7ca01d3821a68ced454cd1f2195be40ed697629b; rows de-duplicated on (element, fixture) (no duplicates found in '
             'either season); verdicts on the two seasons pooled, each season also reported'),
    'outcomes': {
        'next3': 'points in gameweeks g+1..g+3 (double gameweeks both matches, blanks 0)',
        'adj': ('PRIMARY: next3 minus the mean next3 of regular starters (2+ starts in the previous three gameweeks) of '
                'the same season, position and price sextile, leave-player-out, minus the starters\' gameweek level '
                '(adj_start3).  Replaces the round-2 adjustment (all players of the sextile) as the primary outcome: '
                'cheap sextiles are mostly non-starters (20-46% starters in the cheapest sextile, development data), so '
                'the round-2 adjustment rewards any cheap starter for playing at all; a level fitted to it became '
                'minutes plus a cheapness bonus.  The round-2 adjustment (adj_band3) is reported alongside, not judged'),
        'high3': 'at least one gameweek with 6+ points among g+1..g+3; excess = the same starter-relative adjustment',
        'actionable': 'rows with 2+ starts in the previous three gameweeks (fixed before any v3 result)'},
    'intervals': ('two-way pigeonhole bootstrap over player-seasons and season-gameweeks (each row weighted by its '
                  "player's and its gameweek's multinomial counts), percentile 95% intervals, B = 1000 (rank "
                  'correlations B = 500), seed 20261130; every comparison computed on shared weights (paired); '
                  'replacement gaps therefore clustered by gameweek as well as player'),
    'decision_rules': {'better': 'the 95% interval of the difference lies entirely above 0',
                       'no_worse': 'the 95% interval of the difference lies above -delta',
                       'no_higher': 'the 95% interval of the difference lies below +delta (quantities where lower is better)',
                       'delta': {'next-3 points': 1.0, 'rates and probabilities': 0.10, 'Spearman': 0.02,
                                 'Sell lag (gameweeks)': 1.0, 'share of the drop realised': 0.10}},
    'label_scores': ("for rank correlations of labels, each label of each rule set scores its mean adj on the development "
                     "seasons 2024-25 + 2025-26 (computed by ladderlab/v3eval.label_maps; deterministic)"),
    'criteria': [
        {'id': 1, 'name': 'Ordering (adj)', 'tests': 6,
         'pass': ('v3: each adjacent difference Must have - Buy, Buy - Hold, Hold - Sell, Trending - Watch, Watch - N, '
                  'N - "-" is better (interval above 0)')},
        {'id': 2, 'name': 'Must have on merit', 'tests': 5,
         'pass': ('v3 Must have minus v1 Must have: adj no worse (delta 1.0) AND excess high3 no worse (delta 0.10); v3 '
                  'averages 3-7 Must haves a week; DEF, MID and FWD each have one in >= 50% of weeks; >= 20% of v3 '
                  'Must-have player-weeks cost under 6.5m; the rule has no price or ownership condition')},
        {'id': 3, 'name': 'Buy list at the same size', 'tests': 2,
         'pass': ('each week both Buy+Must-have lists cut to the smaller size, each ranked by its own key (v1: three-week '
                  'box sum; v2: score; v3: level rank; ties by points a game): v3 minus v1 is better on adj AND on '
                  'excess high3')},
        {'id': 4, 'name': 'Trending', 'tests': 2,
         'pass': ('conversion (own Buy/Must have within 3 gameweeks) and recall (share of own Buy-list entries with a '
                  'Trending row in the 3 gameweeks before): v3 minus v1 no worse (delta 0.10) on both')},
        {'id': 5, 'name': 'Watch', 'tests': 3,
         'pass': ('v3: P(Trending or better within 3 | Watch) minus P(same | N) is better AND the ratio is >= 2; and '
                  "v3's Watch-minus-N difference minus v1's is no worse (delta 0.10)")},
        {'id': 6, 'name': 'Sell and Hold against replacements, timely', 'tests': 5,
         'population': ('rows of players the same rule set labelled Buy, Must have or Hold in any of the previous 3 '
                        'gameweeks'),
         'gap': ("realized replacement gap = mean next3 of the rule set's own Buy/Must-have players of the same position "
                 'that gameweek costing <= his price + 0.5m (himself excluded) minus his own next3'),
         'pass': ('v3: (a) gap(Sell) - gap(Buy/Must have/Hold) better; (b) gap(Sell) - gap(Hold) better; (c) timeliness, '
                  "per Sell spell: lag = gameweeks from the run's last Buy/Must-have week to the first Sell, v3 minus v1 "
                  'no higher (delta 1.0); share of the post-run shortfall already realised when Sell fires (shortfall in '
                  'week t = max(0, mean points of the run\'s last 3 weeks - points in t), t = 1..6 weeks after the run, '
                  'realised = weeks up to the Sell decision) v3 minus v1 no higher (delta 0.10); (d) sold then scored = '
                  'P(6+ in one of the next 3 | Sell), v3 minus v1 no higher (delta 0.10)'),
         'reported_not_judged': ('selling-price loss (budget = purchase price at the first in-form week plus half the '
                                 'rise, rounded down to 0.1m), three-per-club (replacements from clubs with 3 players on '
                                 "the rule's list that week left out), first- vs second-week Sells, share of Sells with "
                                 'gap > 4 (the -4 hit framing), +0.0m and +1.0m')},
        {'id': 7, 'name': 'Level beats trivial comparators', 'tests': 8,
         'pass': ('Spearman(v3 level, adj) minus Spearman(comparator, adj) better for each of: minutes a gameweek over the '
                  'last 3, season points per gameweek, price, v1 box count; on actionable rows AND on all rows')},
        {'id': 8, 'name': 'Stability', 'tests': 1,
         'pass': ('weekly label churn (share of consecutive player-weeks whose label changes) v3 minus 1.25 x v1: '
                  'interval entirely below 0')},
        {'id': 9, 'name': 'Level orders next-3 points', 'tests': 4,
         'pass': ('mean next3 over the five v3-level bands cut at the development-season quintiles of the level: each '
                  'adjacent difference better')},
        {'id': 10, 'name': 'List sizes (binding), each fresh season separately', 'tests': 8,
         'pass': ('v3 per gameweek on average: Must have 3-7; Buy + Must have 10-20; Trending 0.3-4; and every Hold/Sell '
                  'row follows a Buy/Must-have row of the same player within the previous 4 decisions')},
        {'id': 11, 'name': 'Rank quality against v1 where decisions happen', 'tests': 4,
         'pass': ("Spearman with adj: v3 label scores minus v1 label scores better, AND v3 level minus v1 label scores "
                  'better, on actionable rows AND on all rows (the same-size Buy-list test is criterion 3)')},
    ],
    'tests_total': 48,
    'success_rule': ('v3 succeeds if and only if, on the pooled fresh holdouts, it passes criteria 1, 3, 6, 7, 8, 9 and 11, '
                     'passes criterion 10 on each fresh season, and passes the no-worse-than-v1 criteria 2, 4 and 5 (each '
                     'in full as defined above).  Otherwise it fails; the failing criteria are reported and nothing is '
                     'changed on the fresh seasons.  v2 is evaluated with the same tests for the side-by-side table but '
                     'has no success rule.'),
    'multiplicity': ('48 tests (36 interval tests, 12 property checks); the success rule is conjunctive, so multiplicity '
                     'works against v3 (any one failure fails it); a single marginal pass is weak evidence and is reported '
                     'as such'),
    'power_note': ('in the in-sample dry run on the development seasons (outputs/tables/v3_dev_dryrun.json, B=300) the '
                   'small-cell intervals are wide: Must have v3 minus v1 on adj about +-2.5 points, Hold minus Sell about '
                   '+-3.5; criteria 1 and 2 are hard to pass for any rule set on two seasons'),
    'development_record': ('v3 was fitted on 2024-25 and 2025-26 with leave-one-season-out checks (ladderlab/v3search.py, '
                           'every configuration in outputs/v3_search_log.csv); in the in-sample dry run on those seasons '
                           'v3 already fails criteria 1, 2, 3, 4 and 5 (they are in-sample and not evidence either way)'),
    'forward_test': '2026-27 from gameweek 13 on, when available, with the same criteria and code',
}


def main3():
    p = os.path.join(paths.OUT, 'preregistration_v3.json')
    if os.path.exists(p):
        with open(p) as fh:
            old = json.load(fh)
        if {k: v for k, v in old.items() if k != 'written_utc'} != PREREG3:
            raise SystemExit('outputs/preregistration_v3.json differs from prereg.PREREG3: fixed earlier, must not change silently')
        print('v3 pre-registration unchanged, written', old['written_utc'])
        return old
    rec = dict(PREREG3, written_utc=dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'))
    with open(p, 'w') as fh:
        json.dump(rec, fh, indent=1, ensure_ascii=False)
    print('v3 pre-registration written', rec['written_utc'])
    return rec


PREREG5 = {
    'title': 'Rules v5: success rule for the one evaluation on the fresh holdout seasons 2022-23 and 2023-24',
    'decision_record': {
        'coordinator_decision_verbatim': (
            'Decision, and I own it: the Must-have guardrail as I wrote it (interval above −1.0 on two five-player lists) cannot '
            'be passed by any rule set at this sample size — you warned me of exactly this in the v3 round and I carried it '
            'forward. It is a mis-specified test, not evidence against v5, whose point estimate is +0.40 in v5\'s favour while '
            'every primary endpoint and every other guardrail passed pooled and in both directions. The development gate exists '
            'only to avoid wasting the clean seasons on a model that is not ready; v5 is ready.'),
        'what_changed': ('the Must-have guardrail was changed AFTER the development gate (where it failed: pooled +0.40, interval '
                         '[-2.08, +2.60]) and BEFORE any fresh-season number existed: from "interval above -1.0" to "pooled point '
                         'estimate >= -1.0, interval reported". Nothing else in v5 or in the success rule changed; v5 is frozen exactly '
                         'as gated, with its card refitted on both development seasons as planned'),
    },
    'rule_sets': {'v1': "the app's rules (server/ladder.py); '-' = N with 0-1 boxes",
                  'v5': 'outputs/proposal_v5.json = ladderlab/v5rules.py (sha256 of both recorded at the freeze); fitted on 2024-25 + '
                        '2025-26'},
    'data': ('fresh holdouts 2022-23 and 2023-24 (vaastav commit 7ca01d3821a68ced454cd1f2195be40ed697629b), pooled for the verdict, '
             'each season reported.  LIMITATION: 2022-23 has no expected stats or starts before gameweek 16 (starts proxied by 60+ '
             'minutes where missing), so its decision rows start at gameweek 18 and its evaluation rows at gameweek 21; 2023-24 is '
             'evaluated from gameweek 6.  Rows de-duplicated on (element, fixture)'),
    'outcome': 'raw points in gameweeks g+1..g+3 (double gameweeks both matches, blanks 0)',
    'actionable_rows': 'players with 2+ starts in the previous three gameweeks',
    'intervals': ('two-way pigeonhole bootstrap over player-seasons and season-gameweeks, percentile 95%, B = 1000 (rank correlations '
                  'B = 500), seed 20261130, shared weights (paired); replacement gaps clustered by gameweek as well as player'),
    'primary_all_required': {
        'P1': ('among actionable rows, Spearman(v5 level, next 3) minus Spearman(v1 three-week box sum, next 3): pooled interval above '
               '0; and v5 level minus each of the trivial comparators (season points per gameweek, minutes a gameweek over the last 3, '
               'price): pooled interval above -0.03 (a tie is acceptable and is reported as a tie)'),
        'P2': ('each gameweek both Buy + Must-have lists cut to the smaller size, each ranked by its own key (v1: three-week box sum; '
               'v5: level; ties by points a game, then id): v5 minus v1 mean next 3, pooled interval above 0'),
        'P3': ('decile calibration slope of realised on expected next 3 (pooled, all evaluation rows) between 0.8 and 1.2; and among '
               'actionable rows, mean absolute error of the level minus that of the position x price-band baseline (mean next 3 of '
               'regular starters of the same position and price band on the development seasons): pooled interval below 0'),
    },
    'guardrails_all_required': {
        'list_sizes': 'per fresh season, per gameweek on average: Must have 3-7, Buy + Must have 10-20, Trending 0.3-4',
        'churn': 'weekly label churn of v5 minus 1.25 x that of v1: pooled interval below 0',
        'must_have': ('pooled POINT ESTIMATE of (v5 Must-have mean next 3 minus v1 Must-have mean next 3) >= -1.0; the two-way clustered '
                      '95% interval is reported beside it.  This guardrail cannot establish non-inferiority, only rule out a visible '
                      'deficit'),
        'sell_lag': ("mean gameweeks from the run's last Buy/Must-have week to the first Sell, v5 minus v1: pooled interval below +1.0"),
        'sell_gap': ('among players labelled Buy, Must have or Hold in the previous 3 gameweeks: realized replacement gap (mean next 3 of '
                     "the rule set's own Buy/Must-have players of the same position that gameweek costing <= his price + 0.5m, himself "
                     'excluded, minus his own next 3) of Sell rows minus that of Buy/Must-have/Hold rows: pooled interval above 0'),
    },
    'secondary_reported_not_judged': ['single monotone-trend test across the ladder (Spearman of ladder order with next 3, v5 vs v1)',
                                      'Trending conversion and recall vs v1', 'Watch step-up (P(Trending or better within 3) Watch vs N)',
                                      'per-position results (P1 per position, P2 per position)',
                                      'value-adjusted versions (next 3 against regular starters of the same position and price)',
                                      'per-label displayed probabilities (mean next 3, P(6+ in one of next 3), next-game P(6+), lift)',
                                      'form indicator (does it add to the level?)', '2026-27 gameweeks 1-12 (the user\'s season)'],
    'success_rule': ('v5 succeeds if and only if all three PRIMARY endpoints and all GUARDRAILS hold on the pooled fresh seasons (list '
                     'sizes on each season).  Otherwise it fails and the failing items are reported; nothing is changed on the fresh '
                     'seasons'),
    'development_gate': ('leave-one-season-out on 2024-25 and 2025-26, pooled and per direction: every primary endpoint and every '
                         'guardrail passed except the Must-have guardrail as then written (+0.40, interval [-2.08, +2.60]).  The gate was '
                         'slightly optimistic: the Buy-list quotas and the Sell settings were chosen on the same pooled predictions'),
    'configurations_explored_on_development_data': '85 (v5) + 57 (v4) + 433 (v3) + about 300 (v2, round 2, not kept as code)',
    'forward_test': '2026-27 from gameweek 13 on, when available, with the same rule and code',
}


def main5():
    p = os.path.join(paths.OUT, 'preregistration_v5.json')
    if os.path.exists(p):
        with open(p) as fh:
            old = json.load(fh)
        if {k: v for k, v in old.items() if k != 'written_utc'} != PREREG5:
            raise SystemExit('outputs/preregistration_v5.json differs from prereg.PREREG5: fixed earlier, must not change silently')
        print('v5 pre-registration unchanged, written', old['written_utc'])
        return old
    rec = dict(PREREG5, written_utc=dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'))
    with open(p, 'w') as fh:
        json.dump(rec, fh, indent=1, ensure_ascii=False)
    print('v5 pre-registration written', rec['written_utc'])
    return rec

"""The gameweek being played: provisionally complete (all matches finished_provisional), partly played, the BPS bonus
rule, the launch rule, status fields, and the user's chips in /api/data (no network)."""
import datetime as dt
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, 'server'))
sys.path.insert(0, HERE)

import engine                      # noqa: E402
import squads                      # noqa: E402
import test_engine_offline as T    # noqa: E402


def stat(identifier, pairs_h, pairs_a=()):
    return {'identifier': identifier, 'h': [{'element': e, 'value': v} for e, v in pairs_h],
            'a': [{'element': e, 'value': v} for e, v in pairs_a]}


def gameweek5(done_matches=2, bonus_given=True):
    """Season with GW1-4 finished and GW5 being played; the first `done_matches` GW5 matches are finished_provisional.
    GW5 pairs team 1 v team 3 (match one) and team 2 v team 4 (match two): players 1 and 3 play match one,
    player 2 plays match two."""
    b, fx = T.season(last=4)
    for e in b['events']:
        e['average_entry_score'] = 40 + e['id']
    g5 = [f for f in fx if f['event'] == 5]
    for n, f in enumerate(g5):
        f['started'] = True
        if n < done_matches:
            f['finished_provisional'] = True
            f['team_h_score'], f['team_a_score'] = 2, 1
            f['stats'] = [stat('bps', [(1, 40), (11, 30)], [(2, 30), (12, 10)])]
            if bonus_given:
                f['stats'].append(stat('bonus', [(1, 3), (11, 2)], [(2, 2)]))
    T.player(b, 1, 1, now_cost=71, owned='20.0')
    T.player(b, 2, 2)
    T.player(b, 3, 3)
    hist = {i: [T.m(fx, t, r, value=65, pts=8, xgi='0.60', selected=1_500_000, bonus=0 if r == 5 else 1) for r in range(1, 6)]
            for i, t in ((1, 1), (2, 2), (3, 3))}
    return b, fx, hist


def inputs(b, fx, hist, history=None):
    return {'bootstrap': b, 'fixtures': fx, 'hist': hist, 'gs': engine.gameweek_state(b, fx),
            'entry': {'error': None, 'history': history, 'picks': {'picks': []}, 'base': 5}, 'deep': {'adopt_own': {}, 'proven': None}}


class State(unittest.TestCase):
    def test_provisionally_complete(self):
        b, fx, _ = gameweek5(done_matches=2)
        gs = engine.gameweek_state(b, fx)
        self.assertEqual((gs['results_through'], gs['confirmed_through'], gs['squads_gw'], gs['decision_gw']), (5, 4, 5, 6))
        self.assertTrue(gs['results_provisional'])
        self.assertTrue(gs['next_round_open'])
        self.assertEqual(gs['in_play_info'], {'gw': 5, 'matches_played': 2, 'matches_total': 2})
        self.assertEqual(gs['results_note'], 'Gameweek 5 results are provisional: all 2 matches have been played, '
                                             'but FPL has not confirmed the bonus points yet.')

    def test_partly_played(self):
        b, fx, _ = gameweek5(done_matches=1)
        gs = engine.gameweek_state(b, fx)
        self.assertEqual((gs['results_through'], gs['results_provisional']), (4, False))
        self.assertEqual(gs['in_play_info'], {'gw': 5, 'matches_played': 1, 'matches_total': 2})
        self.assertIn('being played (1 of 2 matches done)', gs['results_note'])

    def test_between_gameweeks(self):
        b, fx = T.season(last=5, current_finished=True)
        gs = engine.gameweek_state(b, fx)
        self.assertEqual((gs['in_play_info'], gs['results_provisional'], gs['results_note']), (None, False, None))

    def test_every_step_changes_the_cache_state(self):
        keys = []
        for done in (0, 1, 2):
            b, fx, _ = gameweek5(done_matches=done)
            keys.append(engine.gameweek_state(b, fx)['state_key'])
        b, fx = T.season(last=5, current_finished=True)                  # confirmed (event finished, data checked)
        keys.append(engine.gameweek_state(b, fx)['state_key'])
        b['events'][4]['data_checked'] = False                            # finished but not checked yet
        keys.append(engine.gameweek_state(b, fx)['state_key'])
        self.assertEqual(len(set(keys)), 5, keys)


class Provisional(unittest.TestCase):
    def setUp(self):
        b, fx, hist = gameweek5(done_matches=2)
        history = {'current': [{'event': e, 'points': 50 + e, 'event_transfers_cost': 0, 'overall_rank': 9 - e,
                                'points_on_bench': 1} for e in range(1, 6)],
                   'chips': [{'name': 'wildcard', 'event': 2}, {'name': 'freehit', 'event': 5}]}
        self.out = engine.compute(inputs(b, fx, hist, history))
        self.b = b

    def test_labels_include_the_provisional_gameweek(self):
        o = self.out
        self.assertEqual((o['results_through'], o['results_provisional'], o['decision_gw'], o['squads_gw']), (5, True, 6, 5))
        self.assertEqual(o['in_play'], {'gw': 5, 'matches_played': 2, 'matches_total': 2})
        p1 = next(r for r in o['datasets']['players']['rows'] if r['id'] == 1)
        self.assertEqual(p1['last3'], '6, 6, 6')
        A = {(r['id'], r['g']): r for r in o['_A']}
        self.assertEqual((A[(1, 5)]['price'], A[(1, 5)]['price_rise_3']), (7.1, 0.6))     # current price, as between gameweeks
        self.assertNotEqual(p1['fixtures'], '')                                          # ease uses GW5 results, opponent in GW6
        self.assertEqual(p1['total_points'], 5 * 8)                                      # the provisional gameweek counts

    def test_rows_of_the_provisional_gameweek_are_flagged(self):
        bx = [r for r in self.out['datasets']['boxes']['rows'] if r['id'] == 1]
        self.assertEqual([r.get('provisional', False) for r in bx], [r['gw'] == 5 for r in bx])
        gw = [r for r in self.out['datasets']['gw']['rows'] if r['id'] == 1]
        self.assertEqual([r['round'] for r in gw], [1, 2, 3, 4, 5])
        self.assertEqual([r.get('provisional', False) for r in gw], [False] * 4 + [True])

    def test_mygw_provisional_row_and_chips(self):
        rows = self.out['datasets']['mygw']['rows']
        self.assertEqual([r['gw'] for r in rows], [1, 2, 3, 4, 5])
        last = rows[-1]
        self.assertEqual((last['provisional'], last['points'], last['average'], last['diff'], last['cum_average'], last['cum_points']),
                         (True, 55, None, None, None, 51 + 52 + 53 + 54 + 55))
        self.assertNotIn('provisional', rows[0])
        self.assertEqual(self.out['chips'], [{'gw': 2, 'name': 'wildcard'}, {'gw': 5, 'name': 'freehit'}])

    def test_bonus_already_given_is_not_added_again(self):
        bc = self.out['bonus_check']
        self.assertEqual((bc['matches'], bc['bonus_from_fpl'], bc['fpl_matches_rule'], bc['bonus_computed']), (2, 2, 2, 0))
        g5 = [r for r in self.out['datasets']['gw']['rows'] if r['round'] == 5 and r['id'] == 1]
        self.assertEqual(g5[0]['pts'], 8)


class PartlyPlayed(unittest.TestCase):
    def test_labels_stay_and_played_matches_are_listed(self):
        b, fx, hist = gameweek5(done_matches=1)
        out = engine.compute(inputs(b, fx, hist))
        self.assertEqual((out['results_through'], out['results_provisional']), (4, False))
        self.assertEqual(out['in_play'], {'gw': 5, 'matches_played': 1, 'matches_total': 2})
        g5 = {r['id']: r for r in out['datasets']['gw']['rows'] if r['round'] == 5}
        self.assertEqual(sorted(g5), [1, 3])                         # player 2's match has not finished: not listed
        self.assertTrue(all(r['provisional'] for r in g5.values()))
        self.assertTrue(all(r['gw'] <= 4 for r in out['datasets']['boxes']['rows']))


class Bonus(unittest.TestCase):
    def test_rule_and_ties(self):
        f = engine.bonus_from_bps
        self.assertEqual(f([(1, 40), (2, 30), (3, 20), (4, 10)]), {1: 3, 2: 2, 3: 1})
        self.assertEqual(f([(1, 40), (2, 40), (3, 20), (4, 10)]), {1: 3, 2: 3, 3: 1})          # tie for first
        self.assertEqual(f([(1, 40), (2, 30), (3, 30), (4, 10)]), {1: 3, 2: 2, 3: 2})          # tie for second
        self.assertEqual(f([(1, 40), (2, 30), (3, 20), (4, 20)]), {1: 3, 2: 2, 3: 1, 4: 1})    # tie for third
        self.assertEqual(f([(1, 40), (2, 40), (3, 40), (4, 10)]), {1: 3, 2: 3, 3: 3})          # three level at the top
        self.assertEqual(f([(1, 40), (2, 40), (3, 20), (4, 20)]), {1: 3, 2: 3, 3: 1, 4: 1})
        self.assertEqual(f([]), {})

    def test_unassigned_bonus_is_computed_once(self):
        b, fx, hist = gameweek5(done_matches=2, bonus_given=False)
        out = engine.compute(inputs(b, fx, hist))
        self.assertEqual(out['bonus_check']['bonus_computed'], 2)
        g5 = {r['id']: r['pts'] for r in out['datasets']['gw']['rows'] if r['round'] == 5}
        self.assertEqual((g5[1], g5[2]), (8 + 3, 8 + 2))             # player 1 top BPS 40 -> 3; player 2 tied second -> 2
        A = {(r['id'], r['g']): r for r in out['_A']}
        self.assertEqual(A[(1, 5)]['bonus_3'], 1 + 1 + 3)
        hist2, rep = engine.provisional_bonus(fx, out and {1: [dict(m, bonus=3) if m['round'] == 5 else m for m in hist[1]]},
                                              engine.gameweek_state(b, fx))
        self.assertEqual([m['bonus'] for m in hist2[1] if m['round'] == 5], [3])  # a row that already has bonus keeps it


class LaunchRule(unittest.TestCase):
    def test_provisional_results_are_rechecked(self):
        cfg = {'stale_after_minutes': 120}
        now = dt.datetime(2026, 11, 29, 20, 0, tzinfo=dt.timezone.utc)
        base = {'schedule': {'next_deadline': '2026-12-01T18:30:00Z', 'squads_gw_end_estimate': '2026-11-29T19:30:00Z'},
                'result_version': engine.RESULT_VERSION}
        fresh = dict(base, fetched_at='2026-11-29T19:45:00Z', results_provisional=True)
        self.assertFalse(engine.needs_refresh(fresh, cfg, now)[0])
        older = dict(fresh, fetched_at='2026-11-29T19:20:00Z')
        need, why = engine.needs_refresh(dict(older, schedule={}), cfg, now)
        self.assertTrue(need)
        self.assertIn('provisional', why)
        partly = dict(base, fetched_at='2026-11-29T19:20:00Z', results_provisional=False,
                      in_play={'gw': 12, 'matches_played': 4, 'matches_total': 10}, schedule={})
        self.assertTrue(engine.needs_refresh(partly, cfg, now)[0])
        confirmed = dict(base, fetched_at='2026-11-29T19:20:00Z', results_provisional=False, in_play=None, schedule={})
        self.assertFalse(engine.needs_refresh(confirmed, cfg, now)[0])


class SquadsInProvisionalState(unittest.TestCase):
    def test_imported_squad_track_has_the_provisional_row(self):
        b, fx, _ = gameweek5(done_matches=2)
        gs = engine.gameweek_state(b, fx)
        raw = {'summary': {'id': 9, 'name': 'X'}, 'picks': None, 'base': None,
               'history': {'current': [{'event': e, 'points': 40, 'event_transfers_cost': 0} for e in range(1, 6)], 'chips': []}}
        sq = squads.build(9, raw, b, fx, gs, 'x')
        self.assertEqual([r['gw'] for r in sq['mygw']['rows']], [1, 2, 3, 4, 5])
        self.assertTrue(sq['mygw']['rows'][-1]['provisional'])


if __name__ == '__main__':
    unittest.main()

import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd

from ladderlab import deadlines, fixture_context, horizon_audit as audit, panel, stochastic as st


class AnnouncementTests(unittest.TestCase):
    def test_deadlines(self):
        for season, changes in deadlines.CHANGES.items():
            f, _, _ = fixture_context._source(season)
            for first, fixture, week in changes:
                before = deadlines.known_weeks(f, season, first - 1, 'confirmed')
                after = deadlines.known_weeks(f, season, first, 'confirmed')
                self.assertNotEqual(before[f.id == fixture].item(), week)
                self.assertEqual(after[f.id == fixture].item(), week)
            final = deadlines.known_weeks(f, season, 38, 'confirmed')
            np.testing.assert_array_equal(final, f.event)

    def test_no_early_double_and_no_unannounced_return(self):
        f = fixture_context.matches('2025-26', 'confirmed', horizon=6)
        def leads(gw, fixture):
            return sorted(f.loc[(f.g == gw - 1) & (f.fixture == fixture), 'lead'])
        for fixture in (332, 333, 334):
            self.assertEqual(leads(31, fixture), [4, 4])
            self.assertEqual(leads(32, fixture), [2, 2])
            self.assertEqual(leads(33, fixture), [1, 1])
        self.assertEqual(leads(33, 307), [])
        self.assertEqual(leads(26, 307), [])
        self.assertEqual(leads(24, 310), [])
        self.assertEqual(leads(25, 310), [2, 2])
        self.assertEqual(leads(27, 310), [])

    def test_final_event_does_not_schedule_future_games(self):
        season = '2024-25'
        f = panel.fixtures(season)
        first = fixture_context.matches(season, 'confirmed', 6)
        f.loc[f.id == 144, 'event'] = 30
        with patch.object(panel, 'fixtures', return_value=f):
            changed = fixture_context.matches(season, 'confirmed', 6)
        pd.testing.assert_frame_equal(first[first.g <= 23], changed[changed.g <= 23])


class PolicyTests(unittest.TestCase):
    def setUp(self):
        pos = np.repeat(list(st.SLOTS), list(st.SLOTS.values()))
        self.players = pd.DataFrame(dict(pos=np.r_[pos, ['FWD', 'MID']], element=np.arange(17),
                                         player=list(map(str, range(17))), team=np.arange(17),
                                         price=[5.0]*15 + [4., 6.]))
        self.squad = st.Squad(np.arange(15), np.full(15, 50), 0, 1)
        self.xp = np.full((6, 17), 3.)
        self.xp[:, 16] = 10
        self.xp[:, 15] = 4
        self.xp[0, 12:15] = 8
        self.xp[0, 15] = 1

    def test_pair_is_better_later_and_current_single_cannot_buy_the_premium(self):
        d = audit.Deadline(6, self.players, self.xp, None)
        choice, info = d.decide(self.squad, 'pair')
        np.testing.assert_array_equal(choice, self.squad.ids)
        self.assertEqual(set(info['targets'].split()), {'15', '16'})
        self.assertGreater(info['edge'], 0)
        self.xp[0, 15] = 12
        d = audit.Deadline(6, self.players, self.xp, None)
        choice, info = d.decide(self.squad, 'pair')
        self.assertIn(15, choice)
        self.assertFalse(info)

    def test_credit_cannot_reward_a_wasted_free_at_the_cap(self):
        choices = np.stack([self.squad.ids, self.squad.ids.copy()])
        choices[1, 12] = 15
        scores = np.array([60., 61.])
        np.testing.assert_array_equal(audit.with_credit(self.squad, choices, scores, 2), choices[0])
        self.squad.free = 5
        np.testing.assert_array_equal(audit.with_credit(self.squad, choices, scores, 2), choices[1])

    def test_hold_uses_no_recourse_and_common_prefix(self):
        choices = st.first_actions(self.players, self.xp, self.squad)
        news = np.stack([self.xp.copy()] * 2)
        prices = np.tile((self.players.price.to_numpy() * 10).astype(int), (2, 6, 1))
        with patch.object(st, 'adapt', side_effect=AssertionError):
            def report():
                return st.rollouts(self.players, self.xp, self.squad, 2, horizon=3, recourse=False,
                                   paths=(news, prices, news), actions=choices)[1]
            before = report()
            news[:, 3:] *= 30
            pd.testing.assert_frame_equal(before, report())


class OutputTests(unittest.TestCase):
    def test_actual_points_captain_and_carry(self):
        from ladderlab.forecast import OUTPUT
        df = pd.read_csv(OUTPUT / 'horizon_decisions.csv')
        audit.check_original(df)
        keys = ['season', 'schedule', 'strategy', 'team']
        for _, group in df.groupby(keys):
            group = group.sort_values('gw')
            self.assertEqual(group.gw.tolist(), list(range(7, 34)))
            self.assertEqual(group.free.iloc[0], 1)
            self.assertTrue((group.transfers <= group.free).all())
            self.assertTrue((group.bank >= 0).all())
            expected = (group.free + 1 - group.transfers).clip(upper=5)
            np.testing.assert_array_equal(expected.iloc[:-1], group.free.iloc[1:])
        for season, group in df.groupby('season'):
            raw = panel.fixture_rows(season)
            totals = raw.groupby(['round', 'element']).pts.sum().to_dict()
            names = raw.groupby('element').name.last().to_dict()
            for row in group.itertuples():
                squad = set(map(int, row.squad.split()))
                xi = set(map(int, row.xi.split()))
                self.assertTrue(len(squad) == 15 and len(xi) == 11 and xi <= squad)
                scores = {e: totals.get((row.gw, e), 0) for e in xi}
                self.assertIn(row.bonus, [scores[e] for e in xi if names[e] == row.captain])
                self.assertEqual(row.points, sum(scores.values()) + row.bonus)
        pd.testing.assert_frame_equal(audit.summary(df), pd.read_csv(OUTPUT / 'horizon_audit.csv'))

    def test_unaffected_prefix(self):
        from ladderlab.forecast import OUTPUT
        df = pd.read_csv(OUTPUT / 'horizon_decisions.csv')
        df = df[(df.season == '2025-26') & df.strategy.isin(audit.ORIGINAL)]
        for prefix, source in [('', 'original'), ('archive_', 'archive')]:
            for name, first in [('gw33', 32), ('confirmed', 25)]:
                def before(label):
                    return df[(df.schedule == label) & (df.gw < first)].drop(columns='schedule').reset_index(drop=True)
                pd.testing.assert_frame_equal(before(source), before(prefix + name))

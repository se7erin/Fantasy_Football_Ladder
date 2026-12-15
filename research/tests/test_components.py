import unittest

import numpy as np
import pandas as pd

from ladderlab import components, component_study, forward_check
from ladderlab.forecast import OUTPUT


class ComponentsTest(unittest.TestCase):
    def setUp(self):
        self.history = pd.DataFrame([
            dict(element=i, team=i, opp=3-i, fixture=g, home=i==1, pos='MID',
                 round=g, kickoff=str(g), minutes=90 if g == i else 0,
                 pts=2, goals=0, assists=0, cs=0, xg=.3, xa=.1, pen_miss=0)
            for g in [1, 2, 3] for i in [1, 2]])
        self.players = pd.DataFrame(dict(element=[2, 1], pos=['MID']*2, team=[2, 1]))
        self.schedule = pd.DataFrame([
            dict(fixture=j, team_g=t, fx_home=t-1, fx_xg_for=1.5, fx_clean_sheet_prob=.25, lead=2, g=2)
            for j in [3, 4] for t in [1, 2]])

    def predict(self, history, schedule):
        return components.project(2, self.players, history, schedule, np.zeros((6, 2)))

    def test_future_results_cannot_change_forecast(self):
        forecasts, _ = self.predict(self.history, self.schedule)
        changed = self.history.copy()
        changed.loc[changed['round'] > 2, ['pts', 'xg', 'minutes', 'pen_miss']] = 99
        other, _ = self.predict(changed, self.schedule)
        for k in forecasts:
            np.testing.assert_array_equal(other[k], forecasts[k])

    def test_blank_double_and_minutes(self):
        forecasts, minutes = self.predict(self.history, self.schedule)
        single, _ = self.predict(self.history, self.schedule.iloc[:2])
        for k, x in forecasts.items():
            np.testing.assert_array_equal(x[0], [0, 0])
            np.testing.assert_allclose(x[1], 2*single[k][1])
        np.testing.assert_array_equal(minutes['season'][0], [45, 45])
        self.assertGreater(minutes['recent'][0, 0], minutes['recent'][0, 1])
        self.assertGreater(forecasts['standalone'][1].sum(), 0)

    def test_penalty_proxy_separate(self):
        base, _ = self.predict(self.history, self.schedule)
        np.testing.assert_allclose(base['components'], base['penalty_proxy'])
        changed = self.history.copy()
        changed.loc[0, ['xg', 'goals']] = [.79, 1]
        scored, _ = self.predict(changed, self.schedule)
        self.assertNotEqual(scored['components'][1, 1], scored['penalty_proxy'][1, 1])
        self.assertEqual(scored['components'][1, 0], scored['penalty_proxy'][1, 0])

    def test_no_price_alignment_and_consensus(self):
        f, _ = self.predict(self.history, self.schedule)
        y = np.zeros(2)
        other = (2, self.players, np.ones((6, 2)), y)
        component_study.add_unpriced(f, 2, self.players, y, other)
        np.testing.assert_allclose(f['consensus'], f['components'] + .25)
        with self.assertRaises(ValueError):
            component_study.add_unpriced(f, 3, self.players, y, other)

    def test_historical_paths(self):
        data = pd.read_csv(OUTPUT / 'component_weeks.csv')
        self.assertEqual(len(data), 32*15*2*9)
        self.assertTrue(data.total.eq(data.starter + data.subs + data.captain).all())
        self.assertTrue((data.transfers <= data.free).all())
        ctrl = pd.read_csv(OUTPUT / 'challenger_weeks.csv')
        cols = ['season', 'gw', 'seed', 'total', 'starter', 'subs', 'captain', 'free', 'transfers']
        def ordered(d):
            return d[cols].sort_values(cols[:3]).reset_index(drop=True)
        pd.testing.assert_frame_equal(ordered(data[data.policy=='rotation']), ordered(ctrl[ctrl.policy=='short']))
        pd.testing.assert_frame_equal(component_study.summarize(data),
                                      pd.read_csv(OUTPUT / 'component_squads.csv'))

    def test_forward_check_preserves_zeroes_and_requires_matching_files(self):
        data = pd.read_csv(forward_check.FROZEN)
        self.assertEqual(len(data), 677*3)
        np.testing.assert_allclose(data.components, (data.rotation + data.standalone)/2, atol=1e-6)
        events = {'elements': [{'id': i, 'stats': {'total_points': 0}} for i in data.element.unique()]}
        scored = forward_check.score(data, {16: events})
        self.assertTrue(scored.first_actual.eq(0).all())
        self.assertTrue(scored[scored.cohort == 'all'].players.eq(677).all())
        with self.assertRaises(ValueError):
            forward_check.score(data, {16: {'elements': []}})
        with self.assertRaises(ValueError):
            forward_check.score(data, {17: events})

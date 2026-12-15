"""Regression checks for fixture selection and the decision-time boundary."""
import unittest
from unittest.mock import patch

import pandas as pd

from ladderlab import fixture_context, forecast, panel


class ForecastTests(unittest.TestCase):
    def test_later_scores_do_not_change_forecast_features(self):
        season = '2024-25'
        fixtures = panel.fixtures(season)
        for schedule in ['original', 'final']:
            before = fixture_context.matches(season, schedule)
            changed = fixtures.copy()
            changed.loc[changed.event > 15, ['team_h_score', 'team_a_score']] = [8, 0]
            with patch.object(panel, 'fixtures', return_value=changed):
                after = fixture_context.matches(season, schedule)
            pd.testing.assert_frame_equal(before[before.g <= 15], after[after.g <= 15])
            self.assertFalse(before.duplicated(['g', 'team_g', 'fixture']).any())
            self.assertTrue(before.lead.between(1, 3).all())

    def test_double_blank_and_postponement(self):
        fixtures = pd.DataFrame([
            (1, 1, 1, 2, 1, 0, True),
            (11, 5, 2, 1, 0, 2, True),
            (21, 3, 1, 2, 1, 1, True),
            (31, 3, 2, 1, 0, 0, True),
        ], columns=['id', 'event', 'team_h', 'team_a', 'team_h_score', 'team_a_score', 'done'])
        with patch.object(panel, 'fixtures', return_value=fixtures):
            actual = fixture_context.matches('test', 'final')
            original = fixture_context.matches('test')
        self.assertEqual(actual.query('team_g == 1 and g == 1').lead.tolist(), [2, 2])
        self.assertEqual(original.query('team_g == 1 and g == 1').lead.tolist(), [1, 2, 3])
        self.assertFalse((original.query('g == 3').fixture == 31).any())

    def test_targets_and_future_prices_excluded(self):
        frame = pd.DataFrame([{**dict.fromkeys(forecast.SIGNALS, 1), 'pos': 'MID',
                               'lead': 1, 'fx_home': 1, 'price': 9, 'pts_next3': 14,
                               'mins_next1': 90, 'team_next': 3, 'win_irregular3': True}])
        x = forecast.matrix(frame)
        self.assertTrue({'price', 'pts_next3', 'mins_next1', 'team_next', 'win_irregular3'}.isdisjoint(x))
        self.assertIn('fx_home', x)

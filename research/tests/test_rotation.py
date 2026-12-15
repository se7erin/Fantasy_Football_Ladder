import unittest

import pandas as pd

from ladderlab import transfer_metrics


class ReplacementTests(unittest.TestCase):
    def test_aggregates_per_decision_and_keeps_same_pool(self):
        # Only A has a replacement in week 1. B costs exactly £1m less.
        # The predicted margin is exactly one, so the threshold policy holds.
        rows = [
            (1, 1, 'MID', 7, 2, 3, 5, 5),
            (1, 2, 'MID', 6, 3, 8, 6, 7),
            (1, 3, 'MID', 6, 1, 20, 15, 15),
            (1, 4, 'FWD', 7, 3, 17, 12, 12),
            (1, 5, 'MID', 6, 3, 17, 12, None),
            (2, 1, 'MID', 7, 2, 9, 9, 9),
            (2, 2, 'MID', 7, 2, 6, 5, 5),
        ]
        frame = pd.DataFrame(rows, columns=['g', 'element', 'pos', 'price_g', 'starts_3', 'pts_next3', 'a', 'b'])
        result = transfer_metrics.compare(frame.assign(season='test'), ['a', 'b']).set_index('model')
        self.assertEqual(len(result), 2)
        self.assertTrue(result.decisions.eq(3).all())
        self.assertAlmostEqual(result.at['a', 'mean_gain'], 5 / 3)
        self.assertAlmostEqual(result.at['a', 'policy_mean_gain'], 1)
        self.assertAlmostEqual(result.at['b', 'policy_mean_gain'], 8 / 3)
        self.assertAlmostEqual(result.at['a', 'move_rate'], 1 / 3)

    def test_ties_favor_cheaper_then_lower_id(self):
        frame = pd.DataFrame({'season': 'test', 'g': 5, 'pos': 'MID', 'starts_3': 3,
                              'element': [1, 4, 3, 2], 'price_g': [7, 6.5, 6, 6],
                              'pts_next3': [0, 10, 4, 2], 'model': [1, 5, 5, 5]})
        result = transfer_metrics.compare(frame, ['model'])
        # Both more expensive players choose 2. The two cheapest must choose one another.
        self.assertEqual(result.mean_points.iloc[0], 2.5)


class RotationTests(unittest.TestCase):
    def test_future_outcomes_cannot_change_features_or_predictions(self):
        from ladderlab import forecast, rotation
        train = pd.DataFrame([{**dict.fromkeys(forecast.SIGNALS, 1), 'pos': 'DEF',
                               'lead': 1, 'fx_home': 0, 'n_fix_3': 4, 'starts_3': 3,
                               'mins_3': 90, 'pts': 6, 'minutes': 85, 'starts': 1}])
        test = train.copy().rename(index={0: 7})
        changed = test.assign(pts=0, minutes=0, starts=0, pts_next3=0, mins_next1=0)
        pd.testing.assert_frame_equal(rotation._features(test), rotation._features(changed))
        predicted = rotation.fit_predict(train, changed)
        self.assertEqual(predicted.at[7, 'rot_points'], 6)
        self.assertEqual(predicted.at[7, 'projected_minutes'], 85)
        self.assertEqual(predicted.at[7, 'play60_prob'], 1)
        self.assertEqual(rotation.add_rotation(test).at[7, 'rot_recent_start_share'], .75)
        missed = rotation.fit_predict(train.assign(minutes=0, starts=0, pts=0), test)
        self.assertEqual(missed.at[7, 'rot_points'], 0)
        self.assertEqual(missed.at[7, 'start_prob'], 0)

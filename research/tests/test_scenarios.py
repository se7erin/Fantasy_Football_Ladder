import unittest

import numpy as np
import pandas as pd

from ladderlab import scenarios


class ScenarioSimulationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # The calibration is intentionally offline and restricted to these two panel seasons.
        scenarios._calibration.cache_clear()
        cls.players = pd.DataFrame({'pos': ['MID', 'DEF', 'FWD'],
                                    'price': [5.5, 4.5, 8.0],
                                    'element': [123, 234, 345]})
        cls.points = np.array([[4.0, 3.0, 5.0], [4.2, 3.1, 5.1], [4.1, 3.0, 5.2],
                               [4.3, 3.2, 5.0], [4.1, 3.1, 5.2], [4.2, 3.0, 5.1]], dtype=np.float32)

    def test_shape_first_week_and_determinism(self):
        forecasts, prices, realized = scenarios.simulate(self.players, self.points, 120, 20261215)
        again = scenarios.simulate(self.players, self.points, 120, 20261215)
        self.assertEqual(forecasts.shape, (120, 6, 3))
        self.assertEqual(prices.shape, forecasts.shape)
        self.assertEqual(realized.shape, forecasts.shape)
        self.assertEqual(forecasts.dtype, np.float32)
        self.assertTrue(np.issubdtype(prices.dtype, np.integer))
        self.assertEqual(realized.dtype, np.float32)
        np.testing.assert_array_equal(forecasts[:, 0], np.broadcast_to(self.points[0], (120, 3)))
        np.testing.assert_array_equal(prices[:, 0], np.broadcast_to([55, 45, 80], (120, 3)))
        for left, right in zip((forecasts, prices, realized), again):
            np.testing.assert_array_equal(left, right)

    def test_future_forecasts_are_nonnegative_and_prices_are_tenths(self):
        forecasts, prices, realized = scenarios.simulate(self.players, self.points, 300, 71)
        self.assertTrue(np.isfinite(forecasts).all())
        self.assertTrue(np.isfinite(realized).all())
        self.assertTrue((forecasts >= 0).all())
        self.assertTrue((prices >= 0).all())
        self.assertTrue((prices <= 200).all())
        # Price updates and news are sampled only after the first deadline.
        self.assertTrue(np.any(prices[:, 1:] != prices[:, :1]))
        self.assertTrue(np.any(forecasts[:, 1:] != np.broadcast_to(self.points[1:][None, ...], forecasts[:, 1:].shape)))

    def test_inputs_are_not_mutated_and_invalid_shape_is_rejected(self):
        players = self.players.copy(deep=True)
        points = self.points.copy()
        scenarios.simulate(players, points, 2, 5)
        pd.testing.assert_frame_equal(players, self.players)
        np.testing.assert_array_equal(points, self.points)
        with self.assertRaises(ValueError):
            scenarios.simulate(players, points[:5], 2, 5)


if __name__ == '__main__':
    unittest.main()

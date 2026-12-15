import itertools
import unittest

import numpy as np
import pandas as pd

from ladderlab import stochastic


def exhaustive_lineup(scores, positions):
    """Return each draw's maximum starter total plus its best captain bonus."""
    groups = {pos: np.flatnonzero(positions == pos) for pos in ('GKP', 'DEF', 'MID', 'FWD')}
    best = np.full(scores.shape[0], -np.inf)
    for defenders in range(3, 6):
        for midfielders in range(2, 6):
            forwards = 10 - defenders - midfielders
            if not 1 <= forwards <= 3:
                continue
            if (defenders > len(groups['DEF']) or midfielders > len(groups['MID'])
                    or forwards > len(groups['FWD']) or not len(groups['GKP'])):
                continue
            for gk in groups['GKP']:
                for defs in itertools.combinations(groups['DEF'], defenders):
                    for mids in itertools.combinations(groups['MID'], midfielders):
                        for fwds in itertools.combinations(groups['FWD'], forwards):
                            xi = np.array((gk, *defs, *mids, *fwds))
                            vals = scores[:, xi]
                            best = np.maximum(best, vals.sum(axis=1) + vals.max(axis=1))
    return best


class LineupTests(unittest.TestCase):
    def test_matches_exhaustive_legal_xi_and_captain_for_each_draw(self):
        # Deliberately interleave positions: the input order is unrelated to formation slots.
        positions = np.array(['MID', 'GKP', 'FWD', 'DEF', 'MID', 'DEF', 'FWD', 'MID',
                              'DEF', 'GKP', 'MID', 'DEF', 'FWD', 'MID', 'DEF'])
        rng = np.random.default_rng(261215)
        scores = rng.integers(0, 13, size=(7, 15)).astype(float)
        scores[0] = 5  # many tied optimal XIs and captains are permitted

        weights = stochastic.lineup(scores, positions)

        self.assertEqual(weights.shape, scores.shape)
        self.assertTrue(np.isin(weights, (0, 1, 2)).all())
        for draw in range(len(scores)):
            starters = np.flatnonzero(weights[draw] > 0)
            captains = np.flatnonzero(weights[draw] == 2)
            self.assertEqual(len(starters), 11)
            self.assertEqual(len(captains), 1)
            self.assertEqual(np.count_nonzero(weights[draw] == 1), 10)
            selected = positions[starters]
            self.assertEqual(np.count_nonzero(selected == 'GKP'), 1)
            self.assertIn(np.count_nonzero(selected == 'DEF'), (3, 4, 5))
            self.assertIn(np.count_nonzero(selected == 'MID'), (2, 3, 4, 5))
            self.assertIn(np.count_nonzero(selected == 'FWD'), (1, 2, 3))

        actual = (scores * weights).sum(axis=1)
        np.testing.assert_allclose(actual, exhaustive_lineup(scores, positions))


class SaleValueTests(unittest.TestCase):
    def test_scalar_integer_tenths_rounds_half_rises_down_and_keeps_losses(self):
        # Prices are integer tenths of a million: gains of 0.1/0.3 retain 0/0.1;
        # a loss is passed through at its full market value.
        self.assertEqual(stochastic.sale_value(60, 61), 60)
        self.assertEqual(stochastic.sale_value(60, 63), 61)
        self.assertEqual(stochastic.sale_value(60, 57), 57)
        self.assertEqual(stochastic.sale_value(60, 60), 60)

    def test_numpy_arrays_apply_the_same_rule_elementwise(self):
        paid = np.array([60, 60, 60, 60])
        market = np.array([61, 63, 57, 60])
        np.testing.assert_array_equal(stochastic.sale_value(paid, market), np.array([60, 61, 57, 60]))


class TransferTests(unittest.TestCase):
    def test_recourse_respects_available_cash_and_free_transfers(self):
        roles = np.repeat(list(stochastic.SLOTS), list(stochastic.SLOTS.values()))
        positions = np.append(roles, ['FWD', 'FWD'])
        ids = np.tile(np.arange(15), (3, 1))
        market = np.full((3, 17), 50)
        market[:, 15] = 51
        paid = np.full_like(ids, 50)
        cash = np.array([0, 1, 2])
        free = np.array([1, 1, 0])
        signal = np.ones((3, 17))
        signal[:, 15:] = [10, 8]
        stochastic.adapt(ids, paid, cash, free, market, signal,
                         positions, np.arange(17), roles, 1)
        self.assertIn(16, ids[0])
        self.assertIn(15, ids[1])
        np.testing.assert_array_equal(ids[2], np.arange(15))
        np.testing.assert_array_equal(free, [0, 0, 0])
        np.testing.assert_array_equal(cash, [0, 0, 2])

    def test_roll_at_cap_and_transfer_after_price_rise(self):
        ids = np.arange(15)
        prices = np.full(16, 50)
        prices[0] = 53
        prices[15] = 51
        squad = stochastic.Squad(ids, np.full(15, 50), 0, 5)
        self.assertEqual(stochastic.apply(squad, ids, prices).free, 5)
        new = ids.copy()
        new[0] = 15
        after = stochastic.apply(squad, new, prices)
        self.assertEqual(after.bank, 0)
        self.assertEqual(after.paid[0], 51)
        self.assertEqual(after.free, 5)

    def test_club_change_allows_a_roll_but_moves_must_restore_compliance(self):
        positions = np.repeat(list(stochastic.SLOTS), list(stochastic.SLOTS.values()))
        players = pd.DataFrame({'pos': np.append(positions, ['DEF', 'MID']),
                                'team': [0] * 4 + list(range(1, 14)), 'price': 5})
        current = np.arange(15)
        squad = stochastic.Squad(current, np.full(15, 50), 0, 1)
        choices, _ = stochastic.first_actions(players, np.ones((6, 17)), squad)
        np.testing.assert_array_equal(choices[0], current)
        self.assertGreater(len(choices), 1)
        for choice in choices[1:]:
            self.assertLessEqual(players.team.iloc[choice].value_counts().max(), 3)

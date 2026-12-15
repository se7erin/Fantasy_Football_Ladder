"""Ladder state machine, display adjustments and box ticking against hand-built cases from the original rules
(comment block of research scripts/all_players.py, scripts/boxes.py, scripts/groups.py)."""
import os
import statistics
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, 'server'))

import ladder as L   # noqa: E402


def row(**kw):
    base = {'pos': 'MID', 'pts_3': 0.0, 'cs_3': 0.0, 'returns_3': 0.0, 'bonus_3': 0.0, 'xgi_3': 0.0, 'starts_3': 0.0,
            'blanks_3': 3, 'crowd_net_prev': 0.0}
    base.update(kw)
    return base


class Ladder2(unittest.TestCase):
    def test_first_week(self):
        # first week on record: Watch on 5+, otherwise N
        self.assertEqual(L.ladder2([5]), ['Watch'])
        self.assertEqual(L.ladder2([6]), ['Watch'])
        self.assertEqual(L.ladder2([4]), ['N'])
        self.assertEqual(L.ladder2([0]), ['N'])

    def test_buy_needs_k_and_k1_5_plus_and_s3_16(self):
        # "Buy: from anywhere, when k and k1 are both 5+ and s3 is 16+"
        self.assertEqual(L.ladder2([6, 6]), ['Watch', 'Buy'])            # s3 = 6+6+6 (k2 falls back to k1)
        self.assertEqual(L.ladder2([5, 5]), ['Watch', 'Watch'])          # s3 = 15
        self.assertEqual(L.ladder2([5, 5, 6]), ['Watch', 'Watch', 'Buy'])  # 5+5+6 = 16
        self.assertEqual(L.ladder2([4, 6, 6]), ['N', 'Watch', 'Buy'])      # 4+6+6 = 16
        self.assertEqual(L.ladder2([3, 6, 6])[-1], 'Trending')           # 3+6+6 = 15: Watch -> Trending on a 6
        self.assertEqual(L.ladder2([6, 4, 6])[-1], 'Watch')              # k1 = 4: no Buy; N -> Watch

    def test_buy_from_anywhere(self):
        # the Buy test is checked before the state rules, so N, Watch, Trending and Hold can jump straight to Buy
        self.assertEqual(L.ladder2([6, 6, 4, 6, 6]), ['Watch', 'Buy', 'Hold', 'Hold', 'Buy'])       # 4+6+6 = 16
        self.assertEqual(L.ladder2([0, 5, 6, 6]), ['N', 'Watch', 'Trending', 'Buy'])               # 5+6+6 = 17
        self.assertEqual(L.ladder2([6, 6, 4, 5, 6]), ['Watch', 'Buy', 'Hold', 'Hold', 'Hold'])     # 4+5+6 = 15
        # a Sell cannot: his Sell week had k under 5, so next week's k1 fails; he climbs via Watch/Trending
        self.assertEqual(L.ladder2([6, 6, 3, 6, 6]), ['Watch', 'Buy', 'Sell', 'Watch', 'Trending'])  # 3+6+6 = 15
        self.assertEqual(L.ladder2([6, 6, 3, 6, 6, 6])[-1], 'Buy')

    def test_buy_stays_while_5_plus(self):
        # "He stays Buy while k is 5+" (even when s3 drops below 16)
        self.assertEqual(L.ladder2([6, 6, 5, 5, 5, 5]), ['Watch', 'Buy', 'Buy', 'Buy', 'Buy', 'Buy'])

    def test_hold_and_sell(self):
        # "Hold: a Buy whose latest week fell to 4."  "Sell: a Buy whose latest week fell to 3 or fewer,
        #  or a Hold with a second week under 5."
        self.assertEqual(L.ladder2([6, 6, 4]), ['Watch', 'Buy', 'Hold'])
        self.assertEqual(L.ladder2([6, 6, 3]), ['Watch', 'Buy', 'Sell'])
        self.assertEqual(L.ladder2([6, 6, 0]), ['Watch', 'Buy', 'Sell'])
        self.assertEqual(L.ladder2([6, 6, 4, 4]), ['Watch', 'Buy', 'Hold', 'Sell'])
        self.assertEqual(L.ladder2([6, 6, 4, 5]), ['Watch', 'Buy', 'Hold', 'Hold'])   # Hold stays Hold on 5+
        self.assertEqual(L.ladder2([6, 6, 4, 5, 3]), ['Watch', 'Buy', 'Hold', 'Hold', 'Sell'])

    def test_sell_becomes_n_unless_5_plus(self):
        # "A Sell becomes N the week after unless he is back on 5+" (then Watch)
        self.assertEqual(L.ladder2([6, 6, 2, 1]), ['Watch', 'Buy', 'Sell', 'N'])
        self.assertEqual(L.ladder2([6, 6, 2, 5]), ['Watch', 'Buy', 'Sell', 'Watch'])

    def test_only_buy_hold_become_sell(self):
        # "Only a Buy, Must have or Hold can become Sell"
        for ks in ([5, 0], [6, 6 - 6], [5, 6, 0], [0, 0, 0], [5, 5, 4, 0]):
            labs = L.ladder2(ks)
            for prev, cur in zip(labs, labs[1:]):
                if cur == 'Sell':
                    self.assertIn(prev, ('Buy', 'Hold'), (ks, labs))

    def test_watch_and_trending(self):
        # "Watch: an N or Sell with a week on 5+"; "Trending: a Watch who then ticks all 6"
        self.assertEqual(L.ladder2([0, 5, 6]), ['N', 'Watch', 'Trending'])  # 0+5+6 = 11: no Buy
        self.assertEqual(L.ladder2([0, 5, 5]), ['N', 'Watch', 'Watch'])
        self.assertEqual(L.ladder2([0, 5, 4]), ['N', 'Watch', 'N'])
        # Trending: 6 stays, 4 or 5 back to Watch, 3 or fewer to N
        self.assertEqual(L.ladder2([0, 5, 6, 3])[-1], 'N')
        self.assertEqual(L.ladder2([0, 5, 6, 4])[-1], 'Watch')
        self.assertEqual(L.ladder2([0, 0, 5, 6, 5])[-1], 'Buy')           # 6+5 and 5+6+5=16: the Buy test wins
        self.assertEqual(L.ladder2([4, 0, 5, 6, 4])[-1], 'Watch')

    def test_five_then_six_is_buy_not_trending(self):
        # k1 = 5, k = 6, and the first-row fallback k2 = k1 = 5 -> s3 = 16 -> Buy
        self.assertEqual(L.ladder2([5, 6]), ['Watch', 'Buy'])

    def test_k1_k2_are_previous_rows(self):
        # ORIGINAL quirk: gaps in gameweeks are ignored, the previous rows count
        self.assertEqual(L.three_week([6, 5, 4]), [(18, 6, 6), (17, 6, 6), (15, 6, 5)])   # row 2: k2 falls back to k1


class Adjust(unittest.TestCase):
    def test_must_have(self):
        # "Must have: a Buy who costs 6.5m or more or is owned by 10%+ of all managers, and whose next opponent is not
        #  among the third of teams conceding fewest"
        self.assertEqual(L.adjust('Buy', 6.5, 0.0, 'Medium', 0), 'Must have')
        self.assertEqual(L.adjust('Buy', 5.0, 10.0, 'Easy', 0), 'Must have')
        self.assertEqual(L.adjust('Buy', 6.4, 9.99, 'Easy', 0), 'Buy')
        self.assertEqual(L.adjust('Buy', 9.0, 30.0, 'Hard', 0), 'Buy')
        self.assertEqual(L.adjust('Buy', 9.0, 30.0, '', 0), 'Buy')       # no fixture known: not Must have
        self.assertEqual(L.adjust('Hold', 9.0, 30.0, 'Easy', 0), 'Hold')

    def test_trending_needs_rising_price(self):
        # "Trending: a Watch who then ticks all 6 while his price has risen over the last three gameweeks"
        self.assertEqual(L.adjust('Trending', 5.0, 1.0, 'Easy', 0.1), 'Trending')
        self.assertEqual(L.adjust('Trending', 5.0, 1.0, 'Easy', 0.0), 'Watch')
        self.assertEqual(L.adjust('Trending', 5.0, 1.0, 'Easy', -0.1), 'Watch')

    def test_ruled_out(self):
        # "A player ruled out is shown as Sell if he was Buy, Must have, Hold or Warning, otherwise N."
        for lab in ('Buy', 'Must have', 'Hold', 'Sell'):
            self.assertEqual(L.shown_group(lab, 'Out'), 'Sell')
            self.assertEqual(L.shown_group(lab, '25%'), 'Sell')
        for lab in ('Watch', 'Trending', 'N'):
            self.assertEqual(L.shown_group(lab, 'Out'), 'N')
        self.assertEqual(L.shown_group('Buy', '50%'), 'Buy')            # 50% and 75% doubts are not "out"
        self.assertEqual(L.shown_group('Buy', '75%'), 'Buy')
        self.assertEqual(L.shown_group('Buy', ''), 'Buy')


class Boxes(unittest.TestCase):
    def test_form(self):
        self.assertEqual(L.tick(row(pts_3=14 / 3))['Form'], 1)          # 4.67
        self.assertEqual(L.tick(row(pts_3=13 / 3))['Form'], 0)          # 4.33
        self.assertEqual(L.tick(row(pts_3=4.5))['Form'], 1)

    def test_returns_back_line_counts_clean_sheets(self):
        self.assertEqual(L.tick(row(pos='DEF', cs_3=1.0))['Returns'], 1)
        self.assertEqual(L.tick(row(pos='GKP', cs_3=2.0))['Returns'], 1)
        self.assertEqual(L.tick(row(pos='DEF', returns_3=1.0))['Returns'], 1)
        self.assertEqual(L.tick(row(pos='MID', cs_3=1.0))['Returns'], 0)  # a midfielder needs a goal or assist
        self.assertEqual(L.tick(row(pos='FWD', returns_3=1.0))['Returns'], 1)
        self.assertEqual(L.tick(row(pos='DEF'))['Returns'], 0)

    def test_chances(self):
        self.assertEqual(L.tick(row(pos='DEF', bonus_3=1.0, xgi_3=0.0))['Chances'], 1)
        self.assertEqual(L.tick(row(pos='DEF', bonus_3=0.0, xgi_3=2.0))['Chances'], 0)   # back line: bonus only
        self.assertEqual(L.tick(row(pos='MID', xgi_3=0.2 + 0.3))['Chances'], 1)          # 0.5 exactly ticks
        self.assertEqual(L.tick(row(pos='FWD', xgi_3=0.49, bonus_3=3.0))['Chances'], 0)  # attackers: xGI only

    def test_starts_steady_demand(self):
        self.assertEqual(L.tick(row(starts_3=3.0))['Starts'], 1)
        self.assertEqual(L.tick(row(starts_3=2.0))['Starts'], 0)
        self.assertEqual(L.tick(row(blanks_3=1))['Steady'], 1)
        self.assertEqual(L.tick(row(blanks_3=2))['Steady'], 0)
        self.assertEqual(L.tick(row(crowd_net_prev=0.0001))['Demand'], 1)
        self.assertEqual(L.tick(row(crowd_net_prev=0.0))['Demand'], 0)   # "more bought than sold": a tie is not

    def test_all_six(self):
        r = row(pos='DEF', pts_3=6.0, cs_3=2.0, bonus_3=2.0, starts_3=3.0, blanks_3=0, crowd_net_prev=0.4)
        self.assertEqual(sum(L.tick(r).values()), 6)

    def test_checklist_texts(self):
        v = L.box_values(row(pos='DEF', pts_3=13 / 3, returns_3=1.0, cs_3=1.0, bonus_3=2.0, starts_3=2.0, blanks_3=1, crowd_net_prev=-0.1))
        self.assertEqual(v['Form'], '4.3 points a game')
        self.assertEqual(v['Returns'], '1 goals or assists, 1 clean sheet')
        self.assertEqual(v['Chances'], '2 bonus points')
        self.assertEqual(v['Starts'], '2 of 3 started')
        self.assertEqual(v['Steady'], '1 blank')
        self.assertEqual(v['Demand'], 'More sold than bought')
        v = L.box_values(row(pos='FWD', xgi_3=0.1 + 0.2 + 0.3, cs_3=0.0, blanks_3=0))
        self.assertEqual(v['Chances'], '0.60 expected goals and assists')
        self.assertEqual(v['Returns'], '0 goals or assists, 0 clean sheets')
        self.assertEqual(v['Steady'], '0 blanks')


class Misc(unittest.TestCase):
    def test_run_of_six(self):
        self.assertEqual(L.run_of_six([6, 6, 5, 6, 6, 6]), [1, 2, 0, 1, 2, 3])

    def test_managers_label(self):
        self.assertEqual(L.managers_label(6, 40, 0, 0, out=True), 'Sell')
        self.assertEqual(L.managers_label(6, 40, -8), 'Sell')
        self.assertEqual(L.managers_label(2, 19.9, 0), 'Sell')
        self.assertEqual(L.managers_label(5, 30, 0), 'Buy')
        self.assertEqual(L.managers_label(5, 5, 8), 'Buy')
        self.assertEqual(L.managers_label(4, 5, 0.1, run=3), 'Buy')
        self.assertEqual(L.managers_label(3, 20, 0), 'Warning')
        self.assertEqual(L.managers_label(6, 10, 1.5), 'Trending')
        self.assertEqual(L.managers_label(6, 10, 0.5, run=2), 'Trending')
        self.assertEqual(L.managers_label(6, 10, 0.4, run=2), 'Hold')

    def test_quantile_matches_linear_method(self):
        for vals in ([0.5, 1.0, 1.5, 2.25, 0.8, 1.1, 1.9], [float(x) / 7 for x in range(20)], [1.0, 1.0, 2.0]):
            for q in (1 / 3, 2 / 3):
                want = statistics.quantiles(vals, n=3, method='inclusive')[0 if q < 0.5 else 1]
                self.assertAlmostEqual(L.np_quantile(vals, q), want, places=12)
        self.assertEqual(L.np_quantile(range(20), 1 / 3), 19 / 3)
        self.assertEqual(L.np_quantile([2.0], 0.5), 2.0)


if __name__ == '__main__':
    unittest.main()

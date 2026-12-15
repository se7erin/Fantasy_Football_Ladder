"""Offline rolling transfer experiment over six gameweeks, with no chips or hits."""
import argparse

import numpy as np
import pandas as pd
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import coo_matrix

from . import forecast, paths, rotation

WEEKS = 6


def projections():
    data = forecast.historical_rows()
    training = [forecast.training_rows(data[data.season == season], WEEKS)
                for season in paths.VAASTAV_SEASONS]
    with forecast.current_snapshot() as (live, _, latest):
        if live['decision_gw'] + WEEKS - 1 > 38:
            raise ValueError('Fewer than six weeks left')
        games = forecast.expand(latest, 'final', WEEKS)
        games = games.join(rotation.fit_predict(pd.concat(training, ignore_index=True), games))
        weekly = games.pivot_table(index='element', columns='lead', values='rot_points', aggfunc='sum')
        players = pd.DataFrame(live['datasets']['players']['rows'])
        owned = {r['id'] for r in live['datasets']['myteam']['rows']}
        players['owned'] = players.id.isin(owned)
        players = players[players.owned | (players.id.isin(weekly.index) & ~players.v5_ruled_out)].copy()
        players = players.reset_index(drop=True)
        if len(owned) != 15 or not owned.issubset(set(latest.element)):
            raise ValueError('Incomplete live squad or player history')
        points = weekly.reindex(index=players.id, columns=range(1, WEEKS + 1)).fillna(0).to_numpy().T.copy()
        points[:, players.v5_ruled_out.to_numpy()] = 0
        counts = games.groupby(['element', 'lead']).size().unstack(fill_value=0)
        players['fixture_counts'] = list(counts.reindex(index=players.id, columns=range(1, WEEKS + 1), fill_value=0).to_numpy())
        return live, players, points


def solve(players, points, bank, free, first, captaincy=True):
    """Maximize starting XI points. Each row of indices is one week of decisions."""
    weeks, n = points.shape
    size = 4 * weeks * n
    squad, xi, buys, captain = np.arange(size).reshape(4, weeks, n)
    cost = np.zeros(size)
    cost[xi] = -points
    cost[captain] = -points
    integer = np.zeros(size)
    integer[squad] = 1
    # Given a squad, picking a legal XI is a bounded positional allocation with
    # integral optima. Transfer flags are forced up by changes in membership.
    rows, cols, values, lower, upper = [], [], [], [], []

    def rule(indices, weights, lo, hi):
        rows.extend([len(lower)] * len(indices))
        cols.extend(indices)
        values.extend(np.broadcast_to(weights, len(indices)))
        lower.append(lo)
        upper.append(hi)

    initial = players.owned.to_numpy(dtype=int)
    prices = np.rint(players.price.to_numpy() * 10)
    budget = prices @ initial + round(bank * 10)
    for t in range(weeks):
        rule(xi[t], 1, 11, 11)
        rule(captain[t], 1, int(captaincy), int(captaincy))
        rule(squad[t], prices, 0, budget)
        for pos, total, minimum, maximum in [('GKP', 2, 1, 1), ('DEF', 5, 3, 5),
                                              ('MID', 5, 2, 5), ('FWD', 3, 1, 3)]:
            mask = players.pos.eq(pos).to_numpy()
            rule(squad[t, mask], 1, total, total)
            rule(xi[t, mask], 1, minimum, maximum)
        for club in players.team.unique():
            rule(squad[t, players.team.eq(club).to_numpy()], 1, 0, 3)
        for i in range(n):
            rule([captain[t, i], xi[t, i]], [1, -1], -np.inf, 0)
            rule([xi[t, i], squad[t, i]], [1, -1], -np.inf, 0)
            if t == 0:
                rule([squad[t, i], buys[t, i]], [1, -1], -np.inf, initial[i])
            else:
                rule([squad[t, i], squad[t - 1, i], buys[t, i]], [1, -1, -1], -np.inf, 0)
        # Any interval starts with at most five banked transfers, then earns one per week.
        for start in range(t + 1):
            allowance = (free if start == 0 else 5) + t - start
            rule(buys[start:t + 1].ravel(), 1, 0, allowance)
    rule(squad[0, initial == 0], 1, first, first)
    matrix = coo_matrix((values, (rows, cols)), shape=(len(lower), size)).tocsr()
    result = milp(cost, integrality=integer, bounds=Bounds(0, 1),
                  constraints=LinearConstraint(matrix, lower, upper),
                  options={'time_limit': 25, 'mip_rel_gap': 0.0001})
    if result.x is None:
        raise RuntimeError(result.message)
    return result.x[squad] > .5, result.x[xi] + result.x[captain], -result.mip_dual_bound


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--free', type=int, choices=range(1, 6), default=1)
    args = parser.parse_args()
    live, players, points = projections()
    print(live['fetched_at'], live['decision_gw'], live['bank'], len(players))
    # Sensitivity check: shrink weekly projections toward the existing three-week
    # player rate. Preserve blank and double gameweeks by scaling per fixture.
    alternative = points.copy()
    for i, player in players.iterrows():
        if pd.notna(player.level) and not player.v5_ruled_out:
            alternative[:, i] = (points[:, i] + player.level / 3 * player.fixture_counts) / 2
    for label, scores, captaincy in [('rotation', points, False), ('rotation + captain', points, True),
                                     ('50% v5 rate + captain', alternative, True)]:
        print(label)
        for first in range(args.free + 1):
            squads, lineups, bound = solve(players, scores, live['bank'], args.free, first, captaincy)
            previous = players.owned.to_numpy()
            print('First moves', first, 'total', round((lineups * scores).sum(), 3), 'upper bound', round(bound, 3))
            for t, squad in enumerate(squads):
                print(t + live['decision_gw'], list(players.player[previous & ~squad]), '->',
                      list(players.player[squad & ~previous]), round(lineups[t] @ scores[t], 2),
                      'captain', list(players.player[lineups[t] > 1.5]))
                previous = squad


if __name__ == '__main__':
    main()

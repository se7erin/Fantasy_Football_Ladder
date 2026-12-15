"""Compare first moves on shared six-week scenarios, or replay weekly decisions on past results."""
import argparse

import numpy as np
import pandas as pd
from scipy.optimize import Bounds, LinearConstraint, milp

from . import horizon, stochastic
from .forecast import OUTPUT
from .stochastic import Squad


def moves(players, before, after):
    pairs = [f'{players.player.iat[a]} → {players.player.iat[b]}'
             for a, b in zip(before, after) if a != b]
    return ' / '.join(pairs) or 'Roll'


def choose(report):
    # Ignore small apparent wins over rolling that could be simulation noise.
    winner = report.gain.idxmax()
    return winner if report.gain[winner] > 2 * report.sampling_se[winner] else 0


def current(draws, free):
    live, players, points = horizon.projections()
    players = players.rename(columns={'id': 'element'})
    ids = np.flatnonzero(players.owned)
    paid = np.rint(players.price.to_numpy()[ids] * 10).astype(int)
    squad = Squad(ids, paid, round(live['bank'] * 10), free)
    choices, report = stochastic.rollouts(players, points, squad, draws)
    report.insert(0, 'moves', [moves(players, ids, choice) for choice in choices])
    report['selected'] = report.index == choose(report)
    report['gw'] = live['decision_gw']
    report['draws'] = draws
    report['free'] = free
    report['bank'] = live['bank']
    report['snapshot'] = live['fetched_at']
    report['provisional'] = live['results_provisional']
    report = report.sort_values('expected', ascending=False)
    report.to_csv(OUTPUT / 'stochastic_plans.csv', index=False, float_format='%.5f')
    print(report.round(3).to_string(index=False))


def starting_squad(players, points, seed):
    """A legal £100m synthetic squad, selected from pre-deadline forecasts with random preference noise."""
    price = np.rint(players.price.to_numpy() * 10).astype(int)
    rules = [LinearConstraint(price, 0, 1000)]
    for pos, count in stochastic.SLOTS.items():
        rules.append(LinearConstraint(players.pos.eq(pos).to_numpy(float), count, count))
    for team in players.team.unique():
        rules.append(LinearConstraint(players.team.eq(team).to_numpy(float), 0, 3))
    utility = points[:3].sum(axis=0) + np.random.default_rng(seed).normal(0, 2, len(players))
    result = milp(-utility, integrality=1, bounds=Bounds(0, (points.sum(axis=0) > 0).astype(float)),
                  constraints=rules)
    if not result.success:
        raise RuntimeError(result.message)
    ids = np.flatnonzero(result.x > .5)
    return Squad(players.element.to_numpy()[ids], price[ids], 1000 - price[ids].sum(), 1)


def replay(draws, teams):
    from . import replay_data
    states, records = {}, []
    for g, players, points, actual in replay_data.weeks():
        lookup = pd.Index(players.element)
        prices = np.rint(players.price.to_numpy() * 10).astype(int)
        for team in range(teams):
            if (team, 'short') not in states:
                initial = starting_squad(players, points, 217 + team)
                for name in ('short', 'adaptive'):
                    states[team, name] = initial
            for name in ('short', 'adaptive'):
                state = states[team, name]
                ids = lookup.get_indexer(state.ids)
                if (ids < 0).any():
                    raise ValueError('Missing owned player in historical panel')
                squad = Squad(ids, state.paid, state.bank, state.free)
                if name == 'short':
                    choices, short = stochastic.first_actions(players, points, squad)
                    choice = choices[short.argmax()]
                else:
                    choices, report = stochastic.rollouts(players, points, squad, draws, seed=217 + g)
                    choice = choices[choose(report)]
                after = stochastic.apply(squad, choice, prices)
                weights = stochastic.lineup(points[:1, choice], players.pos.to_numpy()[choice])[0]
                records.append(dict(team=team, gw=g + 1, strategy=name, free=state.free,
                                    moves=moves(players, ids, choice), transfers=(ids != choice).sum(),
                                    points=weights @ actual[choice], bank=after.bank / 10))
                states[team, name] = Squad(players.element.to_numpy()[choice], after.paid, after.bank, after.free)
        print('Scored GW', g + 1, flush=True)
    results = pd.DataFrame(records)
    results.to_csv(OUTPUT / 'stochastic_replay.csv', index=False)
    print(results.groupby(['team', 'strategy'])[['points', 'transfers']].sum())


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--free', type=int, choices=range(1, 6), default=1)
    parser.add_argument('--draws', type=int)
    parser.add_argument('--replay', action='store_true')
    parser.add_argument('--teams', type=int, default=3)
    args = parser.parse_args()
    if args.draws is not None and args.draws < 2 or args.teams < 1:
        parser.error('Use at least two draws and one team')
    if args.replay:
        replay(args.draws or 128, args.teams)
    else:
        current(args.draws or 2000, args.free)

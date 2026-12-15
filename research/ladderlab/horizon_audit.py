"""Offline banking study. Run from research with python -m ladderlab.horizon_audit."""
from functools import cached_property

import numpy as np
import pandas as pd

from . import planning_study as study, replay_data, replay_training, scenarios, stochastic as st
from .forecast import OUTPUT

ORIGINAL = ('short', 'adaptive')
MATCHED = ('weekly3', 'weekly6', 'adaptive3', 'hold3', 'hold6', 'credit1', 'credit2', 'pair', 'fixed1', 'fixed2')
DRAWS = 128


def with_credit(squad, choices, score, credit):
    remaining = np.minimum(5, squad.free + 1 - (choices != squad.ids).sum(axis=1))
    return choices[(score + remaining * credit).argmax()]


def weekly(points, choices, roles):
    return np.array([st.value(week[choices], roles) for week in points])


class Deadline:
    def __init__(self, g, players, points, actual):
        self.gw = g + 1
        self.players = players
        self.points = points
        self.actual = actual
        self.price = np.rint(players.price.to_numpy() * 10).astype(int)
        self.pos = players.pos.to_numpy()
        self.lookup = pd.Index(players.element)
        self.cache = {}

    @cached_property
    def paths(self):
        return scenarios.simulate(self.players, self.points, DRAWS, 216 + self.gw)

    def decide(self, squad, policy):
        key = (tuple(squad.ids), tuple(squad.paid), squad.bank, squad.free)
        if policy in (*ORIGINAL, 'adaptive3', 'hold3', 'hold6'):
            if key not in self.cache:
                self.cache[key] = st.first_actions(self.players, self.points, squad)
            actions = self.cache[key]
            choices, short = actions
            if policy == 'short':
                return choices[short.argmax()], {}
            _, report = st.rollouts(self.players, self.points, squad, DRAWS,
                                    horizon=3 if policy.endswith('3') else 6,
                                    recourse=policy.startswith('adaptive'), paths=self.paths, actions=actions)
            return choices[study.choose(report)], {}
        roles = self.pos[squad.ids]
        if policy in ('fixed1', 'fixed2'):
            # Hold short's fixed XI scoring constant. Rank all generated moves
            # since the credit can change the best transfer count.
            choices = st.legal_actions(self.players, self.points, squad)
            score = st.value(self.points[:3].sum(axis=0)[choices], roles)
            credit = int(policy[-1])
            return with_credit(squad, choices, score, credit), {}
        if ('all', key) not in self.cache:
            choices = st.legal_actions(self.players, self.points, squad)
            self.cache['all', key] = choices, weekly(self.points, choices, roles)
        choices, xp = self.cache['all', key]
        if policy == 'pair':
            return wait_for_pair(self, squad, choices, xp)
        credit = {'weekly3': 0, 'weekly6': 0, 'credit1': 1, 'credit2': 2}[policy]
        score = xp[:6 if policy == 'weekly6' else 3].sum(axis=0)
        return with_credit(squad, choices, score, credit), {}

    def play(self, state, policy, recorded=None):
        ids = self.lookup.get_indexer(state.ids)
        if (ids < 0).any():
            raise ValueError('Missing owned player')
        squad = st.Squad(ids, state.paid, state.bank, state.free)
        if recorded is None:
            choice, detail = self.decide(squad, policy)
        else:
            # Reconstruction control only. Verify feasibility before scoring.
            choice, detail = ids.copy(), {}
            for part in [] if recorded == 'Roll' else recorded.split(' / '):
                sold, bought = part.split(' → ')
                slot = np.flatnonzero(self.players.player.to_numpy()[ids] == sold).item()
                choice[slot] = np.flatnonzero(self.players.player.to_numpy() == bought).item()
        after = st.apply(squad, choice, self.price)
        if len(set(choice)) != 15 or not np.array_equal(self.pos[choice], self.pos[ids]):
            raise ValueError('Invalid squad')
        if (choice != ids).any() and self.players.team.iloc[choice].value_counts().max() > 3:
            raise ValueError('Club cap exceeded')
        weights = st.lineup(self.points[:1, choice], self.pos[choice])[0]
        captain = choice[weights.argmax()]
        new = st.Squad(self.lookup.to_numpy()[choice], after.paid, after.bank, after.free)
        row = dict(gw=self.gw, strategy=policy, free=state.free, moves=study.moves(self.players, ids, choice),
                   transfers=int((choice != ids).sum()), points=int(weights @ self.actual[choice]),
                   bank=after.bank / 10, captain=self.players.player.iat[captain],
                   bonus=int(self.actual[captain]), squad=' '.join(map(str, new.ids)),
                   xi=' '.join(map(str, new.ids[weights > 0])), **detail)
        return new, row


def run(weeks, season, schedule, policies, prefix=None):
    records, states = [], {}
    archived = {}
    if schedule == 'archive':
        cols = ['gw', 'strategy', 'team', 'moves']
        archive = pd.read_csv(OUTPUT / 'stochastic_replay.csv', usecols=cols)
        archived = archive.set_index(['gw', 'team', 'strategy']).moves.to_dict()
    for week in weeks:
        d = Deadline(*week)
        for team in range(3):
            if d.gw == 7:
                initial = study.starting_squad(d.players, d.points, 217 + team)
                for policy in policies:
                    states[team, policy] = initial
            for policy in policies:
                key = team, policy
                if prefix is not None and d.gw < prefix[0]:
                    states[key], row = prefix[1][d.gw, *key]
                else:
                    states[key], row = d.play(states[key], policy, archived.get((d.gw, *key)))
                records.append((states[key], dict(row, season=season, schedule=schedule, team=team)))
        print(season, schedule, policies[0], d.gw, flush=True)
    return records


def wait_for_pair(d, squad, choices, xp):
    """Only bank for an identified pair that beats spending now at current prices."""
    spend = 1 + xp[:3, 1:].sum(axis=0).argmax() if len(choices) > 1 else 0
    now = choices[spend]
    if squad.free != 1 or not spend:
        return now, {}
    roles = d.pos[squad.ids]
    later = d.points[1:3]
    waiting = st.Squad(squad.ids, squad.paid, squad.bank, 2)
    options = st.legal_actions(d.players, later, waiting)
    future = weekly(later, options, roles).sum(axis=0)
    best = options[future.argmax()]
    slots = np.flatnonzero(best != squad.ids)
    if len(slots) != 2:
        return now, {}
    # Compare with buying the best weekly3 move now and optimizing a single next week.
    spent = st.apply(squad, now, d.price)
    continuation = st.legal_actions(d.players, later, spent)
    spend_value = xp[0, spend] + weekly(later, continuation, roles).sum(axis=0).max()
    # Also reject waiting if either legal first leg can be staged without losing points.
    # Both legs concern distinct slots, so the final cash and club tests already hold.
    singles = options[(options != squad.ids).sum(axis=1) == 1]
    for slot in slots:
        if (singles[:, slot] == best[slot]).any():
            staged = squad.ids.copy()
            staged[slot] = best[slot]
            spend_value = max(spend_value, st.value(d.points[:1, staged], roles)[0] + future.max())
    margin = xp[0, 0] + future.max() - spend_value
    if margin <= 1e-8:
        return now, {}
    return squad.ids, dict(plan=study.moves(d.players, squad.ids, best),
                           targets=' '.join(map(str, d.lookup.to_numpy()[best[slots]])),
                           edge=margin, alternative=study.moves(d.players, squad.ids, now))


def summary(df):
    keys = ['season', 'schedule', 'strategy', 'team']
    rows = df.assign(rolls=df.transfers.eq(0), cap=df.free.eq(5))
    out = rows.groupby(keys)[['points', 'bonus', 'transfers', 'rolls', 'cap']].sum().reset_index()
    base = out[out.strategy == 'short'].drop(columns='strategy').rename(columns={'points': 'baseline'})
    join = ['season', 'schedule', 'team']
    out = out.merge(base[join + ['baseline']], on=join, validate='m:1')
    out['delta'] = out.points - out.pop('baseline')
    return out


def check_original(df):
    reference = pd.read_csv(OUTPUT / 'stochastic_replay.csv')
    replayed = df[df.schedule == 'archive']
    replayed = replayed[replayed.strategy.isin(ORIGINAL)][reference.columns]
    sort = ['gw', 'team', 'strategy']
    pd.testing.assert_frame_equal(reference.sort_values(sort).reset_index(drop=True),
                                  replayed.sort_values(sort).reset_index(drop=True), check_dtype=False)


def save(records):
    df = pd.DataFrame([row for state, row in records])
    check_original(df)
    table = summary(df)
    table.to_csv(OUTPUT / 'horizon_audit.csv', index=False)
    keys = ['season', 'schedule', 'strategy', 'team', 'gw']
    df = df.sort_values(keys)
    df.to_csv(OUTPUT / 'horizon_decisions.csv', index=False, float_format='%.6f')
    print(table.groupby(['season', 'schedule', 'strategy']).sum(numeric_only=True).drop(columns='team'))


def main():
    season = '2025-26'
    train = replay_training.training(season)
    original = list(replay_data.weeks(season, 'original', train))
    baseline = run(original, season, 'original', ORIGINAL)
    archive = run(original, season, 'archive', ORIGINAL)
    check_original(pd.DataFrame([row for state, row in archive]))
    records = archive + baseline + run(original, season, 'original', ('weekly3', 'weekly6'))
    for schedule, first in (('gw33', 32), ('confirmed', 25)):
        weeks = list(replay_data.weeks(season, schedule, train))
        for old, new in zip(original[:first-7], weeks[:first-7], strict=True):
            np.testing.assert_array_equal(old[2], new[2])
        for label, source in ((schedule, baseline), ('archive_' + schedule, archive)):
            prefix = {(r['gw'], r['team'], r['strategy']): (state, r) for state, r in source}
            records += run(weeks, season, label, ORIGINAL, (first, prefix))
    records += run(weeks, season, 'confirmed', MATCHED)
    from . import banking_forks
    forks = [banking_forks.compare(weeks, records)]
    season = '2024-25'
    holdout = list(replay_data.weeks(season, 'confirmed', replay_training.training(season)))
    second = run(holdout, season, 'confirmed', ORIGINAL + MATCHED)
    forks.append(banking_forks.compare(holdout, second))
    save(records + second)
    pd.concat(forks, ignore_index=True).to_csv(OUTPUT / 'banking_forks.csv', index=False, float_format='%.6f')


if __name__ == '__main__':
    main()

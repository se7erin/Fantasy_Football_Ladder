"""Forecast and captain stress test, offline. See CHALLENGER.md."""
from itertools import combinations

import numpy as np
import pandas as pd

from . import fixture_context, panel, planning_study, replay_data, replay_training, stochastic
from .forecast import OUTPUT
from .horizon_audit import Deadline

POLICIES = {'short': 'short', 'weekly3': 'weekly3', 'credit2': 'credit2',
            'blend_fixed': 'short', 'blend_weekly': 'weekly3', 'blend_credit': 'credit2'}
SEEDS = range(217, 232)


def blend(g, players, rotation, raw, schedule, *, use_price=True):
    """Half rotation, half a season scoring rate adjusted for minutes and opponents."""
    history = raw.loc[raw['round'] <= g].sort_values(['element', 'round', 'kickoff']).copy()
    goals = history.pos.map({'GKP': 6, 'DEF': 6, 'MID': 5, 'FWD': 4})
    history['attack'] = goals * history.goals + 3 * history.assists
    history['expected'] = goals * history.xg + 3 * history.xa
    history['full'] = (history.minutes >= 60).astype(float)
    history['played'] = (history.minutes > 0).astype(float)
    ids = players.element
    def average(frame, col):
        return frame.groupby('element')[col].mean().reindex(ids, fill_value=0).to_numpy()

    # Use the last matches, so a blank GW does not signal a new injury.
    recent = history.groupby('element').tail(3)
    last = recent.groupby('element').tail(1)
    reliability = sum(weight * average(frame, 'full')
                      for weight, frame in ((.25, history), (.5, recent), (.25, last)))
    cameos = np.maximum(average(recent, 'played') - average(recent, 'full'), 0)
    full = history[history.full == 1]
    sums = full.groupby('element')[['full', 'pts', 'attack', 'expected']].sum().reindex(ids, fill_value=0)
    n = sums.full.to_numpy()
    # Four prior starts. Preserve non-attacking points including defensive contributions.
    prior = np.clip(1.5 + .4 * players.price.to_numpy(), 3, 7) if use_price else 4.0
    attacking = (.5 * (sums.attack + sums.expected).to_numpy() + 4 * (prior - 3)) / (n + 4)
    rate = (sums.pts.to_numpy() - sums.attack.to_numpy() + 12) / (n + 4) + attacking
    clean = players.pos.map({'GKP': 4, 'DEF': 4, 'MID': 1, 'FWD': 0}).to_numpy()
    fx = schedule.loc[schedule.g == g]
    model = np.zeros_like(rotation)
    teams = players.team.to_numpy()
    for match in fx.itertuples():
        team = teams == match.team_g
        attack_factor = np.clip(match.fx_xg_for / 1.5, .5, 1.8) ** .5
        adjustment = (attack_factor - 1) * attacking[team] + clean[team] * (match.fx_clean_sheet_prob - .25)
        model[match.lead-1, team] += np.maximum(0, rate[team] + adjustment) * reliability[team] + cameos[team]
    return (rotation + model) / 2


def cover(roles, scores, starters, appeared):
    """Order by projections, admit the highest priority legal set of available substitutes."""
    missing = np.flatnonzero(starters & ~appeared)
    available = np.flatnonzero(~starters & appeared)
    eligible = available[np.argsort(-scores[available], kind='stable')]
    for count in range(min(len(missing), len(eligible)), 0, -1):
        for incoming in combinations(eligible, count):
            for outgoing in combinations(missing, count):
                xi = starters.copy()
                xi[list(outgoing)] = False
                xi[list(incoming)] = True
                pos = roles[xi]
                if (pos == 'GKP').sum() == 1 and all((pos == p).sum() >= m for p, m in stochastic.MINIMUM.items()):
                    return list(incoming)
    return []


def captain(scores, starters, appeared):
    ranked = np.argsort(np.where(starters, -scores, np.inf), kind='stable')
    first, vice = ranked[:2]
    return first if appeared[first] else vice


def score(d, state, row, played, alternative):
    ids = d.lookup.get_indexer(state.ids)
    roles, xp = d.pos[ids], d.points[0, ids]
    starters = stochastic.lineup(xp[None, :], roles)[0] > 0
    actual, appeared = d.actual[ids], played[ids]
    incoming = cover(roles, xp, starters, appeared)
    bonus = actual[captain(xp, starters, appeared)]
    alt_bonus = actual[captain(alternative[ids], starters, appeared)]
    return dict(gw=d.gw, transfers=row['transfers'], free=row['free'], raw=row['points'],
                starter=int(actual[starters].sum()), captain=int(bonus), subs=int(actual[incoming].sum()),
                total=int(actual[starters].sum() + bonus + actual[incoming].sum()),
                blend_captain=int(alt_bonus), absent=int((starters & ~appeared).sum()))


def replay(season, weeks, seeds=SEEDS):
    raw = panel.fixture_rows(season)
    schedule = fixture_context.matches(season, 'confirmed', 6, include_run_in=True)
    states, records = {}, []
    for g, players, rotation, actual in weeks:
        enhanced = blend(g, players, rotation, raw, schedule)
        base = Deadline(g, players, rotation, actual)
        challenger = Deadline(g, players, enhanced, actual)
        results = raw.loc[raw['round'] == g+1]
        played = players.element.isin(results.loc[(results.minutes > 0) | (results.rc > 0), 'element']).to_numpy()
        for seed in seeds:
            if g == 6:
                initial = planning_study.starting_squad(players, rotation, seed)
                states[seed] = dict.fromkeys(POLICIES, initial)
            if g == 33:
                # Restart the five-week check from exactly the same short squad, cash and frees.
                states[seed] = dict.fromkeys(POLICIES, states[seed]['short'])
            for name, policy in POLICIES.items():
                d = challenger if name.startswith('blend') else base
                after, row = d.play(states[seed][name], policy)
                states[seed][name] = after
                records.append(dict(season=season, seed=seed, policy=name,
                                    **score(d, after, row, played, enhanced[0])))
        print(season, g+1, flush=True)
    return pd.DataFrame(records)


def summarize(frame, *, benchmark='short', alternate='blend_captain'):
    data = frame.assign(window=np.where(frame.gw <= 33, '07-33', '34-38'),
                        rolls=frame.transfers.eq(0), cap=frame.free.eq(5))
    keys = ['season', 'window', 'seed']
    stats = ['total', 'raw', 'starter', 'captain', 'subs', 'absent', 'transfers', 'rolls', 'cap', alternate]
    out = data.groupby(keys + ['policy'])[stats].sum().reset_index()
    control = out.loc[out.policy == benchmark, keys + ['total']].rename(columns={'total': 'control'})
    out = out.merge(control, on=keys, validate='m:1')
    out['delta'] = out.total - out.pop('control')
    return out


def main():
    parts = []
    for season in ('2025-26', '2024-25'):
        train = replay_training.training(season)
        weeks = replay_data.weeks(season, 'confirmed', train, include_run_in=True)
        parts.append(replay(season, weeks))
    save(pd.concat(parts, ignore_index=True))


def save(frame):
    from . import scoreboard
    frame.to_csv(OUTPUT / 'challenger_weeks.csv', index=False)
    totals = summarize(frame)
    totals.to_csv(OUTPUT / 'challenger_squads.csv', index=False)
    scoreboard.render(totals)


if __name__ == '__main__':
    main()

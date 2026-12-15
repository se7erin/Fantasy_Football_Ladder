"""Exploratory selection using only past scores from three simulated managers."""
import numpy as np
import pandas as pd

from . import challenger as c, fixture_context, panel, planning_study, replay_data, replay_training
from .horizon_audit import Deadline
from .forecast import OUTPUT


def leader(rows, season, gw):
    past = rows.loc[(rows.season == season) & rows.seed.isin([217, 218, 219]) & (rows.gw < gw)]
    scores = past.groupby('policy').total.sum().reindex(list(c.POLICIES), fill_value=0)
    return scores.idxmax()


def run(season, weeks, rows):
    raw = panel.fixture_rows(season)
    schedule = fixture_context.matches(season, 'confirmed', 6, include_run_in=True)
    states, records = {}, []
    for g, players, rotation, actual in weeks:
        name = leader(rows, season, g+1)
        enhanced = c.blend(g, players, rotation, raw, schedule)
        base = Deadline(g, players, rotation, actual)
        d = Deadline(g, players, enhanced, actual) if name.startswith('blend') else base
        results = raw.loc[raw['round'] == g+1]
        played = players.element.isin(results.loc[(results.minutes > 0) | (results.rc > 0), 'element']).to_numpy()
        for seed in range(220, 232):
            if g == 6:
                initial = planning_study.starting_squad(players, rotation, seed)
                states[seed] = initial, initial
            fixed, own = states[seed]
            if g == 33:
                own = fixed
            after, row = d.play(own, c.POLICIES[name])
            fixed, control = base.play(fixed, 'short')
            states[seed] = fixed, after
            score = c.score(d, after, row, played, enhanced[0])
            benchmark = c.score(base, fixed, control, played, enhanced[0])['total']
            records.append(dict(season=season, seed=seed, method=name, baseline=benchmark,
                                delta=score['total']-benchmark, **score))
        print(season, g+1, name, flush=True)
    return pd.DataFrame(records)


def main():
    rows = pd.read_csv(OUTPUT / 'challenger_weeks.csv')
    trials = []
    for season in ('2025-26', '2024-25'):
        train = replay_training.training(season)
        weeks = replay_data.weeks(season, 'confirmed', train, include_run_in=True)
        trials.append(run(season, weeks, rows))
    pd.concat(trials, ignore_index=True).to_csv(OUTPUT / 'shadow_weeks.csv', index=False)


if __name__ == '__main__':
    main()

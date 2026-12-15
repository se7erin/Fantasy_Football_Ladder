"""Matched three-week replay of alternative player projections. See COMPONENTS.md."""
import numpy as np
import pandas as pd

from . import challenger, components, fixture_context, panel, planning_study, replay_data, replay_training
from .forecast import OUTPUT
from .horizon_audit import Deadline


def add_unpriced(forecasts, g, players, actual, other):
    g2, cohort, no_price, y = other
    if g != g2 or not players.equals(cohort) or not np.array_equal(actual, y):
        raise ValueError('Unmatched no-price replay')
    forecasts['components_unpriced'] = (no_price + forecasts['standalone']) / 2
    forecasts['consensus'] = (forecasts['components'] + forecasts['components_unpriced']) / 2


def replay(season, weeks, seeds=challenger.SEEDS, *, unpriced):
    raw = panel.fixture_rows(season)
    schedule = fixture_context.matches(season, 'confirmed', 6, include_run_in=True)
    records, errors, minutes, states = [], [], [], {}
    pairs = zip(weeks, unpriced, strict=True)
    for (g, players, rotation, actual), other in pairs:
        forecasts, exposures = components.project(g, players, raw, schedule, rotation)
        add_unpriced(forecasts, g, players, actual, other)
        results = raw[raw['round'] == g+1]
        played = players.element.isin(results.loc[(results.minutes > 0) | (results.rc > 0), 'element']).to_numpy()
        regular = raw[raw['round'].between(g-2, g)].groupby('element').starts.sum()
        recent = regular.reindex(players.element, fill_value=0).to_numpy() >= 2
        if g <= 35:
            future = raw[raw['round'].between(g+1, g+3)].groupby('element').pts.sum()
            target = future.reindex(players.element, fill_value=0).to_numpy()
            for model, matrix in forecasts.items():
                errors.append(pd.DataFrame(dict(season=season, model=model, gw=g+1, regular=recent,
                                                price=players.price, xp=matrix[:3].sum(axis=0), actual=target)))
        # Observed matches only, including unused players. Evaluate doubles per fixture.
        known = results[results.element.isin(players.element)]
        slots = pd.Index(players.element).get_indexer(known.element)
        for name, (expected, play, full) in exposures.items():
            minutes.append(pd.DataFrame(dict(season=season, model=name, regular=recent[slots],
                                             error=expected[slots]-known.minutes.to_numpy(),
                                             brier=(full[slots]-known.minutes.ge(60).to_numpy())**2)))
        models = {k: Deadline(g, players, v, actual) for k, v in forecasts.items()}
        for seed in seeds:
            if g == 6:
                initial = planning_study.starting_squad(players, rotation, seed)
                states[seed] = dict.fromkeys(models, initial)
            if g == 33:
                states[seed] = dict.fromkeys(models, states[seed]['rotation'])
            for model, deadline in models.items():
                after, row = deadline.play(states[seed][model], 'short')
                states[seed][model] = after
                scores = challenger.score(deadline, after, row, played, forecasts['components'][0])
                scores['component_captain'] = scores.pop('blend_captain')
                records.append(dict(season=season, seed=seed, policy=model, **scores))
        print(season, g+1, flush=True)
    return pd.DataFrame(records), accuracy(pd.concat(errors)), minute_errors(pd.concat(minutes))


def accuracy(frame):
    error = frame.xp - frame.actual
    data = frame.assign(bias=error, mae=error.abs(), mse=error**2)
    rows = []
    for name, mask in [('all', frame.price.notna()), ('regular', frame.regular),
                       ('premium', frame.regular & (frame.price >= 9))]:
        for (season, model), group in data[mask].groupby(['season', 'model']):
            rows.append(dict(season=season, model=model, cohort=name, n=len(group), bias=group.bias.mean(),
                             mae=group.mae.mean(), rmse=np.sqrt(group.mse.mean())))
    return pd.DataFrame(rows)


def minute_errors(frame):
    rows = []
    for name, group in [('all', frame), ('regular', frame[frame.regular])]:
        for (season, model), part in group.groupby(['season', 'model']):
            rows.append(dict(season=season, model=model, cohort=name, n=len(part), bias=part.error.mean(),
                             mae=part.error.abs().mean(), brier60=part.brier.mean()))
    return pd.DataFrame(rows)


def summarize(weeks):
    return challenger.summarize(weeks, benchmark='rotation', alternate='component_captain')


def save(parts):
    weeks, errors, minutes = [pd.concat(items, ignore_index=True) for items in zip(*parts, strict=True)]
    totals = summarize(weeks)
    for name, data in [('weeks', weeks), ('squads', totals), ('accuracy', errors), ('minutes', minutes)]:
        data.to_csv(OUTPUT / f'component_{name}.csv', index=False, float_format='%.6f')
    from . import scoreboard
    scoreboard.render(pd.read_csv(OUTPUT / 'challenger_squads.csv'))
    print(totals.groupby(['season', 'window', 'policy']).delta.mean().round(2))


def main():
    parts = []
    for season in ('2025-26', '2024-25'):
        train = replay_training.training(season)
        weeks = replay_data.weeks(season, 'confirmed', train, include_run_in=True)
        unpriced = replay_data.weeks(season, 'confirmed', train, include_run_in=True, use_price=False)
        parts.append(replay(season, weeks, unpriced=unpriced))
    save(parts)


if __name__ == '__main__':
    main()

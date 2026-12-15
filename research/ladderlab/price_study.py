"""Matched price ablation. See PRICE.md. All budgets and sales use actual replay prices."""
import numpy as np
import pandas as pd

from . import challenger, fixture_context, panel, planning_study, replay_data, replay_training
from .forecast import OUTPUT
from .horizon_audit import Deadline

CONTROL = {'rotation': 'rotation', 'rotation_no_price': 'rotation',
           'blend': 'blend', 'blend_no_tree_price': 'blend', 'blend_no_price': 'blend'}


def replay(season, priced, unpriced, seeds=challenger.SEEDS):
    raw = panel.fixture_rows(season)
    schedule = fixture_context.matches(season, 'confirmed', 6, include_run_in=True)
    records, states = [], {}
    for (g, players, base, actual), (g2, other, removed, y) in zip(priced, unpriced, strict=True):
        if g != g2 or not players.equals(other) or not np.array_equal(actual, y):
            raise ValueError('Unmatched replays')
        forecasts = {
            'rotation': base,
            'rotation_no_price': removed,
            'blend': challenger.blend(g, players, base, raw, schedule),
            'blend_no_tree_price': challenger.blend(g, players, removed, raw, schedule),
            'blend_no_price': challenger.blend(g, players, removed, raw, schedule, use_price=False),
        }
        models = {k: Deadline(g, players, matrix, actual) for k, matrix in forecasts.items()}
        results = raw[raw['round'] == g+1]
        played = players.element.isin(results.loc[(results.minutes > 0) | (results.rc > 0), 'element']).to_numpy()
        for seed in seeds:
            if g == 6:
                initial = planning_study.starting_squad(players, base, seed)
                states[seed] = dict.fromkeys(models, initial)
            if g == 33:
                states[seed] = dict.fromkeys(models, states[seed]['rotation'])
            for model, d in models.items():
                state, row = d.play(states[seed][model], 'short')
                states[seed][model] = state
                # Isolate captain choice on the control's own XI with identical transfers.
                alt = forecasts[CONTROL[model] + '_no_price'][0]
                scores = challenger.score(d, state, row, played, alt)
                scores['no_price_captain'] = scores.pop('blend_captain')
                records.append(dict(season=season, seed=seed, model=model, **scores))
        print(season, g+1, flush=True)
    return pd.DataFrame(records)


def summarize(frame):
    keys = ['season', 'window', 'seed']
    d = frame.assign(window=np.where(frame.gw <= 33, '07-33', '34-38'),
                     rolls=frame.transfers.eq(0), cap=frame.free.eq(5))
    cols = ['total', 'starter', 'captain', 'subs', 'transfers', 'rolls', 'cap', 'no_price_captain']
    out = d.groupby(keys + ['model'])[cols].sum().reset_index()
    out['control'] = out.model.map(CONTROL)
    ref = out[out.model == out.control][keys + ['control', 'total']].rename(columns={'total': 'base'})
    out = out.merge(ref, on=keys+['control'], validate='m:1')
    out['delta'] = out.total - out.pop('base')
    return out


def accuracy(season, priced, unpriced):
    """Price-defined evaluation cohorts never feed the forecasts. Use full three-week windows."""
    raw = panel.fixture_rows(season)
    starts = raw.groupby(['round', 'element']).starts.sum().unstack(fill_value=0)
    points = raw.groupby(['round', 'element']).pts.sum().unstack(fill_value=0)
    rows = []
    for (g, players, base, _), (_, _, removed, _) in zip(priced, unpriced, strict=True):
        if g > 35:
            continue
        ids = players.element
        recent = starts.loc[g-2:g].sum().reindex(ids, fill_value=0).to_numpy()
        actual = points.loc[g+1:g+3].sum().reindex(ids, fill_value=0).to_numpy()
        for name, matrix in [('rotation', base), ('rotation_no_price', removed)]:
            rows.append(pd.DataFrame(dict(model=name, season=season, gw=g+1, player=players.player,
                                          pos=players.pos, price=players.price, starts=recent, actual=actual,
                                          forecast=matrix[:3].sum(axis=0))))
    frame = pd.concat(rows, ignore_index=True)
    error = frame.forecast - frame.actual
    frame = frame.assign(error=error, absolute=error.abs(), square=error**2)
    regular = frame.starts >= 2
    premium = regular & (frame.price >= 9)
    groups = {'all': np.ones(len(frame), dtype=bool), 'regular': regular, 'premium': premium,
              'premium_mid': premium & frame.pos.eq('MID')}
    results = []
    for cohort, mask in groups.items():
        for model, group in frame[mask].groupby('model'):
            results.append(dict(season=season, cohort=cohort, model=model, rows=len(group),
                                actual=group.actual.mean(), forecast=group.forecast.mean(),
                                bias=group.error.mean(), mae=group.absolute.mean(),
                                rmse=np.sqrt(group.square.mean())))
    return pd.DataFrame(results)


def save(records, metrics):
    weeks = pd.concat(records, ignore_index=True)
    weeks.to_csv(OUTPUT / 'price_weeks.csv', index=False)
    squads = summarize(weeks)
    squads.to_csv(OUTPUT / 'price_squads.csv', index=False)
    pd.concat(metrics, ignore_index=True).to_csv(OUTPUT / 'price_accuracy.csv',
                                                 index=False, float_format='%.5f')
    print(squads.groupby(['season', 'window', 'model']).delta.mean().round(2))


def main():
    records, metrics = [], []
    for season in ('2025-26', '2024-25'):
        train = replay_training.training(season)
        inputs = [list(replay_data.weeks(season, 'confirmed', train, include_run_in=True, use_price=flag))
                  for flag in (True, False)]
        records.append(replay(season, *inputs))
        metrics.append(accuracy(season, *inputs))
    save(records, metrics)


if __name__ == '__main__':
    main()

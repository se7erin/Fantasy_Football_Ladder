"""Private GW3–15 challenge. Independent decisions from the first scored week."""
from dataclasses import dataclass
from itertools import product

import numpy as np
import pandas as pd

from . import components
from .duel import Account, ROOT, choose, evaluate, human, lineup, read, roster, snapshot
from .duel_forecasts import history
from .stochastic import sale_value


@dataclass
class Week:
    gw: int
    players: pd.DataFrame
    x: np.ndarray
    bench_weight: float = .10


def forecast(gw, raw, fixtures):
    """Keep forecast inputs separate from manager picks, chips and match outcomes."""
    if gw < 6:
        # Read only deadline metadata, without requiring an appearance or minutes.
        d = raw.loc[raw['round'] == gw, ['element','pos','team','value','name']].set_index('element')
        d = d.rename(columns={'value':'now_cost', 'name':'web_name'}).sort_index()
        d['availability'], d['status'] = 1., 'a'
    else:
        d = roster(snapshot(gw))
    p = d.rename_axis('element').reset_index()
    matches = []
    for m in fixtures[fixtures.event.between(gw, gw+2)].itertuples():
        for home, team in ((1, m.team_h), (0, m.team_a)):
            # Standalone ignores the placeholders used only by the scoreline variant.
            matches.append(dict(g=gw-1, team_g=team, fixture=m.id, fx_home=home,
                                lead=m.event-gw+1, fx_xg_for=1.5, fx_clean_sheet_prob=.25))
    estimates, _ = components.project(gw-1, p, raw[raw['round'] < gw], pd.DataFrame(matches),
                                      np.zeros((3, len(d))))
    x = estimates['standalone'].copy()
    x[0] *= d.availability.to_numpy()
    if not np.isfinite(x).all():
        raise ValueError('Nonfinite estimates')
    return Week(gw, d, x)


def weeks():
    raw, fx = history()
    if not (fx.event == (fx.id+9)//10).all():
        raise ValueError('Early fixture reconstruction needs a schedule audit')
    return [forecast(g, raw, fx) for g in range(3, 16)]


def starts():
    """All budget-balanced original prices in the observed early price ranges."""
    raw = pd.read_csv(ROOT / 'merged.csv', low_memory=False)
    picks = read('picks3')
    bank = picks['entry_history']['bank']
    ids = sorted(p['element'] for p in picks['picks'])
    bounds = raw[raw.GW <= 3].groupby('element').value.agg(['min','max'])
    ranges = [range(int(bounds.at[i,'min']), int(bounds.at[i,'max'])+1) for i in ids]
    for paid in product(*ranges):
        if sum(paid) + bank == 1000:
            yield Account(dict(zip(ids, paid)), bank, 1)


def select(week, account, chip, independent, cache, credit=0.):
    d, g = week.players, week.gw
    if g == 3 and not independent:
        return sorted(account.paid), account, 0
    owned = sorted(account.paid)
    paid = np.array([account.paid[i] for i in owned], dtype=int)
    sale = sale_value(paid, d.loc[owned, 'now_cost'].to_numpy())
    key = (tuple(owned), tuple(sale), account.bank, account.free)
    if key not in cache:
        cache[key] = choose(d, week.x, account, 'wildcard' if g == 3 else chip, credit, bench_weight=week.bench_weight)
    ids, after, count = cache[key]
    if chip == 'freehit':
        return ids, account, count
    # Two accounts can have the same selling power today but different future sale prices.
    paid = {i: account.paid.get(i, int(d.at[i,'now_cost'])) for i in ids}
    return ids, Account(paid, after.bank, after.free), count if g > 3 else 0


def replay(inputs, accounts, independent=False, credit=0., chips=None):
    accounts = list(accounts)
    if not accounts:
        raise ValueError('No accounts')
    rows = []
    for week in inputs:
        g, d = week.gw, week.players
        picks = read(f'picks{g}')
        chip = picks['active_chip'] if chips is None else chips.get(g)
        outcome = {e['id']:e['stats'] for e in read(f'gw{g}')['elements']}
        target, target_bonus = human(g, outcome)
        cache, scored = {}, {}
        for j, state in enumerate(accounts):
            ids, after, moves = select(week, state, chip, independent, cache, credit)
            accounts[j] = after
            if tuple(ids) not in scored:
                order = lineup(ids, d, week.x[0])
                points, bonus = evaluate(order, outcome, chip)
                xi = [i for i, _, yes in order if yes]
                bench = [i for i, _, yes in order if not yes]
                scored[tuple(ids)] = dict(points=points, bonus=bonus, captain=d.at[xi[0],'web_name'],
                                          xi=' '.join(map(str, xi)), bench=' '.join(map(str, bench)))
            detail = scored[tuple(ids)]
            rows.append(dict(scenario=j, gw=g, chip=chip, actual=target, target_bonus=target_bonus,
                             delta=detail['points']-target, moves=moves, free=state.free if g>3 else 0,
                             bank=after.bank, roll=g>3 and moves==0 and chip not in ('freehit','wildcard'),
                             cap=state.free==5, **detail))
        print(g, len(cache), len(scored), flush=True)
    return pd.DataFrame(rows)


def save(name, data):
    data.to_csv(ROOT / f'full_{name}.csv', index=False)
    totals = data.groupby('scenario')[['points','actual','delta','bonus','target_bonus','moves','roll','cap']].sum()
    print(name, totals.agg(['min','median','max']).to_string(), flush=True)


def main():
    inputs = weeks()
    save('fresh', replay(inputs, [Account({}, 1000, 1)], independent=True))
    save('matched', replay(inputs, starts()))


if __name__ == '__main__':
    main()

"""Bound the effect of missing original purchase prices without looking up later sales."""
from itertools import product

import numpy as np
import pandas as pd

from .duel import Account, DATES, ROOT, choose, evaluate, human, initial, lineup, projection, read, roster, snapshot
from .stochastic import sale_value


def possibilities():
    early = pd.read_csv(ROOT / 'merged.csv', low_memory=False)
    start = read('picks3')
    ids = [p['element'] for p in start['picks']]
    prices = early[early.GW <= 3].groupby('element').value
    bounds = [range(int(prices.min().at[i]), int(prices.max().at[i])+1) for i in ids]
    budget = 1000 - start['entry_history']['bank']
    account = initial()
    # Prices for the GW4 and GW5 additions are known. Collapse equal remaining squads.
    seen = set()
    for paid in product(*bounds):
        if sum(paid) != budget:
            continue
        costs = account.paid | {i: price for i, price in zip(ids, paid) if i in account.paid}
        key = tuple(sorted(costs.items()))
        if key not in seen:
            seen.add(key)
            yield Account(costs, account.bank, account.free)


def run(model='standalone'):
    table = pd.read_csv(ROOT / 'forecasts.csv')
    accounts = list(possibilities())
    if not accounts:
        raise ValueError('No purchase scenarios')
    totals = np.zeros(len(accounts), dtype=int)
    records = []
    for gw in DATES:
        d = roster(snapshot(gw))
        chip = read(f'picks{gw}')['active_chip']
        outcome = {e['id']: e['stats'] for e in read(f'gw{gw}')['elements']}
        actual, _ = human(gw, outcome)
        x = projection(d, table[table.gw == gw], model)
        cache = {}
        for j, account in enumerate(accounts):
            owned = sorted(account.paid)
            market = d.loc[owned, 'now_cost'].to_numpy()
            sale = sale_value(np.array([account.paid[i] for i in owned]), market)
            key = (tuple(owned), tuple(sale), account.bank, account.free)
            if key not in cache:
                ids, after, _ = choose(d, x, account, chip)
                points, _ = evaluate(lineup(ids, d, x[0]), outcome, chip)
                cache[key] = (ids, after, points)
            ids, after, points = cache[key]
            if chip != 'freehit':
                costs = {i: account.paid.get(i, int(d.at[i, 'now_cost'])) for i in ids}
                accounts[j] = Account(costs, after.bank, after.free)
            totals[j] += points
            records.append((j, gw, points, actual))
        print(gw, len(cache), totals.min(), totals.max(), flush=True)
    report = pd.DataFrame(records, columns=['scenario', 'gw', 'points', 'actual'])
    report.to_csv(ROOT / f'{model}_sensitivity.csv', index=False)
    print(pd.Series(totals).value_counts().sort_index())


if __name__ == '__main__':
    run()

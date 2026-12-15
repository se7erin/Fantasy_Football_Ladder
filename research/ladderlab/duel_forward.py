"""Commit private GW16 squad decisions before results, then score the locked choices."""
import argparse
import json

import pandas as pd

from .duel import choose, evaluate, human, initial, lineup, projection, read, roster
from .duel_data import ROOT
from .forecast import OUTPUT

LOCK = ROOT / 'gw16_locked.json'
PRIMARY = 'standalone'


def freeze():
    d = roster(read('bootstrap-static16'))
    table = pd.read_csv(OUTPUT / 'gw16_forecasts.csv').assign(lead=lambda x: x.gw - 15)
    d = d.loc[sorted(table.element.unique())]
    alternatives = pd.read_csv(OUTPUT / 'duel_signals.csv').set_index('element')
    state = initial(15)
    choices = {}
    for model in [PRIMARY, 'market', 'ownership', 'components', 'rotation', 'bank']:
        if model in ('market', 'ownership'):
            rows = table.copy()
            mask = rows.lead.eq(1)
            rows.loc[mask, PRIMARY] = rows.loc[mask, 'element'].map(alternatives[model])
            x = projection(d, rows, PRIMARY)
        else:
            x = projection(d, table, model)
        ids, after, count = choose(d, x, state, None, 2. if model == 'bank' else 0.)
        order = lineup(ids, d, x[0])
        choices[model] = dict(order=order, bank=after.bank, free=after.free, paid=after.paid,
                              out=sorted(set(state.paid)-set(ids)), incoming=sorted(set(ids)-set(state.paid)),
                              transfers=count)
    content = json.dumps(dict(primary=PRIMARY, choices=choices), sort_keys=True, indent=2)
    if LOCK.exists() and LOCK.read_text() != content:
        raise ValueError('GW16 selections already frozen. Refusing to replace them.')
    if not LOCK.exists():
        with LOCK.open('x') as f:
            f.write(content)
    for model, choice in choices.items():
        def names(ids):
            return ', '.join(d.loc[ids, 'web_name'])
        xi = [i for i, _, yes in choice['order'] if yes]
        print(model, names(choice['out']), '->', names(choice['incoming']), 'captain and vice', names(xi[:2]))
        if model == PRIMARY:
            print('XI', names(xi), 'Bench', names([i for i, _, yes in choice['order'] if not yes]))


def score():
    lock = json.loads(LOCK.read_text())
    stats = {e['id']: e['stats'] for e in read('gw16')['elements']}
    target, _ = human(16, stats)
    print('Official net score', target, 'chip', read('picks16')['active_chip'])
    for model, value in lock['choices'].items():
        total, bonus = evaluate(value['order'], stats, None)
        print(model, total, 'captain bonus', bonus, 'gap', total-target)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['freeze', 'score'])
    args = parser.parse_args()
    freeze() if args.action == 'freeze' else score()

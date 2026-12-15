"""Private manager benchmark. All manager-specific outputs remain under ignored data/."""
from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import csr_matrix, diags

from . import challenger, panel, stochastic as st
from .duel_data import DATES, ROOT
from .duel_forecasts import read, snapshot

MODELS = ('rotation', 'components', 'returns', 'components_unpriced', 'consensus', 'standalone',
          'official', 'bank', 'takers')


@dataclass
class Account:
    paid: dict
    bank: int
    free: int


def initial(gw=5, price_round=3):
    early = pd.read_csv(ROOT / 'merged.csv', low_memory=False)
    prices = early[early.GW == price_round].set_index('element').value.to_dict()
    paid = {p['element']: int(prices[p['element']]) for p in read('picks3')['picks']}
    history = read('history')
    chips = {c['event']: c['name'] for c in history['chips']}
    free = 1
    for h in history['current']:
        if 3 < h['event'] <= gw and chips.get(h['event']) not in ('wildcard', 'freehit'):
            free = min(5, max(0, free-h['event_transfers']) + 1)
    for t in reversed(read('transfers')):
        if 3 < t['event'] <= gw and chips.get(t['event']) != 'freehit':
            paid.pop(t['element_out'], None)
            paid[t['element_in']] = t['element_in_cost']
    picks = read(f'picks{gw}')
    owned = {p['element'] for p in picks['picks']}
    if set(paid) != owned:
        raise ValueError('Transfer history differs from owned players')
    return Account(paid, picks['entry_history']['bank'], free)


def roster(bootstrap):
    d = pd.DataFrame(bootstrap['elements']).set_index('id').sort_index()
    d['pos'] = d.element_type.map(panel.POS)
    d['availability'] = d.chance_of_playing_next_round.fillna(100).astype(float) / 100
    d.loc[d.status.isin(['i', 's', 'u', 'n']), 'availability'] = 0
    return d


def projection(d, forecasts, model):
    key = 'components' if model in ('official', 'bank', 'takers') else model
    matrix = forecasts.pivot(index='lead', columns='element', values=key).reindex(columns=d.index)
    x = matrix.to_numpy(dtype=float, copy=True)
    if x.shape != (3, len(d)) or not np.isfinite(x).all():
        raise ValueError('Missing forecast or player')
    if model == 'takers':
        # Small sensitivity only. Existing xG includes penalties.
        x += .20 * d.penalties_order.eq(1).to_numpy(dtype=float)
    x[0] *= d.availability.to_numpy()
    if model == 'official':
        x[0] = pd.to_numeric(d.ep_next).to_numpy()
    return x


def choose(d, x, state, chip, credit=0., *, bench_weight=.10):
    """Optimize squad, one projected XI and captain over the window. Currency in tenths."""
    n = len(d)
    owned = d.index.isin(state.paid)
    market = d.now_cost.to_numpy()
    cost = market.copy()
    old = d.index[owned]
    cost[owned] = st.sale_value(np.array([state.paid[i] for i in old]), market[owned])
    cash = int(cost[owned].sum()) + state.bank
    unlimited = chip in ('wildcard', 'freehit')
    # Variables are 15 squad places, 11 starters and a captain, each indexed by player.
    score = x[0] if chip == 'freehit' else x.sum(axis=0)
    bench = bench_weight * score
    if chip == 'bboost':
        bench = x[0] + bench_weight * x[1:].sum(axis=0)
    captain = score + (x[0] if chip == '3xc' else 0)
    objective = np.r_[bench + (0 if unlimited else credit)*owned, score-bench, captain]
    rows, lo, hi = [], [], []
    def add(block, mask, lower, upper):
        row = np.zeros(3*n)
        row[block*n:(block+1)*n] = mask
        rows.append(row)
        lo.append(lower)
        hi.append(upper)
    for pos, count in st.SLOTS.items():
        mask = d.pos.eq(pos).to_numpy()
        add(0, mask, count, count)
        add(1, mask, st.MINIMUM[pos], 1 if pos == 'GKP' else count)
    for team in d.team.unique():
        add(0, d.team.eq(team), 0, 3)
    add(0, cost, 0, cash)
    if not unlimited:
        add(0, owned, 15-state.free, 15)
    add(1, 1, 11, 11)
    add(2, 1, 1, 1)
    # A starter must be owned, a captain must start.
    links = diags([-1., 1.], [0, n], shape=(2*n, 3*n))
    allowed = owned | (d.status.eq('a').to_numpy() & (score > 0))
    result = milp(-objective, integrality=1, bounds=Bounds(0, np.tile(allowed, 3).astype(float)),
                  constraints=[LinearConstraint(csr_matrix(rows), lo, hi), LinearConstraint(links, -np.inf, 0)],
                  options={'mip_rel_gap': 1e-6})
    if not result.success:
        raise ValueError(result.message)
    selected = result.x[:n] > .5
    ids = d.index[selected].tolist()
    paid = {i: state.paid.get(i, int(d.at[i, 'now_cost'])) for i in ids}
    count = len(set(ids) - set(state.paid))
    bank = cash - int(cost[selected].sum())
    if bank < 0 or (not unlimited and count > state.free) or len(ids) != 15:
        raise ValueError('Infeasible selection')
    free = state.free if unlimited else min(5, state.free + 1 - count)
    after = state if chip == 'freehit' else Account(paid, bank, free)
    return ids, after, count


def lineup(ids, d, xp):
    ix = d.index.get_indexer(sorted(ids))
    if (ix < 0).any() or len(set(ix)) != 15:
        raise ValueError('Missing or duplicate player')
    scores, positions = xp[ix], d.pos.to_numpy()[ix]
    starts = st.lineup(scores[None], positions)[0] > 0
    rank = np.argsort(-scores, kind='stable')
    return [(int(d.index[ix[i]]), str(positions[i]), bool(starts[i])) for i in rank]


def evaluate(order, outcome, chip):
    """Use precommitted order for captain, vice and bench. Never re-rank on actuals."""
    ids = [i for i, _, _ in order]
    starters = np.array([yes for _, _, yes in order])
    roles = np.array([pos for _, pos, _ in order])
    priority = -np.arange(len(ids))
    points = np.array([outcome[i]['total_points'] for i in ids])
    played = np.array([outcome[i]['played'] for i in ids], dtype=bool)
    incoming = challenger.cover(roles, priority, starters, played)
    captain = challenger.captain(priority, starters, played)
    extra = int(points[captain]) * (2 if chip == '3xc' else 1) if played[captain] else 0
    regular = int(points.sum() if chip == 'bboost' else points[starters].sum() + points[incoming].sum())
    return regular + extra, extra


def human(gw, outcome):
    rec = read(f'picks{gw}')
    picks = rec['picks']
    total = sum(p['multiplier'] * outcome[p['element']]['total_points'] for p in picks)
    bonus = sum(max(0, p['multiplier']-1)*outcome[p['element']]['total_points'] for p in picks)
    if total != rec['entry_history']['points']:
        raise ValueError(f'GW{gw} official points mismatch')
    return total - rec['entry_history']['event_transfers_cost'], bonus


def run(price_round=3, models=MODELS):
    table = pd.read_csv(ROOT / 'forecasts.csv')
    # Validate the original league total separately from the scored window.
    for gw in (3, 4, 5):
        human(gw, {e['id']: e['stats'] for e in read(f'gw{gw}')['elements']})
    states = {model: initial(price_round=price_round) for model in models}
    rows = []
    for gw in DATES:
        d = roster(snapshot(gw))
        picks = read(f'picks{gw}')
        chip = picks['active_chip']
        actual_ids = [row['element'] for row in picks['picks']]
        outcome = {e['id']: e['stats'] for e in read(f'gw{gw}')['elements']}
        actual, bonus = human(gw, outcome)
        for model, state in states.items():
            x = projection(d, table[table.gw == gw], model)
            ids, after, transfers = choose(d, x, state, chip, 2. if model == 'bank' else 0.)
            states[model] = after
            order = lineup(ids, d, x[0])
            fixed = lineup(actual_ids, d, x[0])
            points, captain = evaluate(order, outcome, chip)
            same, same_bonus = evaluate(fixed, outcome, chip)
            rows.append(dict(gw=gw, model=model, chip=chip, actual=actual, bonus=bonus,
                             points=points, captain=captain, delta=points-actual,
                             same=same, same_bonus=same_bonus, same_delta=same-actual,
                             free=state.free, bank=after.bank, moves=transfers,
                             roll=transfers==0 and chip not in ('wildcard', 'freehit'),
                             cap=state.free==5, xi=' '.join(str(i) for i, _, yes in order if yes),
                             bench=' '.join(str(i) for i, _, yes in order if not yes)))
        print('Completed', gw, flush=True)
    return pd.DataFrame(rows)


def main():
    for price_round in (3, 1):
        data = run(price_round)
        data.to_csv(ROOT / f'comparison{price_round}.csv', index=False)
        print(data.groupby('model')[['points','delta','actual','bonus','captain','same','same_bonus',
                                     'same_delta','roll','cap']].sum().to_string(), flush=True)


if __name__ == '__main__':
    main()

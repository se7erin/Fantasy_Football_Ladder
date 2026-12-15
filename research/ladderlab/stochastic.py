"""Six-week paired rollouts. All currency in this module is in integer tenths of £1m."""
from dataclasses import dataclass
from itertools import combinations

import numpy as np
import pandas as pd

from . import scenarios

SLOTS = {'GKP': 2, 'DEF': 5, 'MID': 5, 'FWD': 3}
MINIMUM = {'GKP': 1, 'DEF': 3, 'MID': 2, 'FWD': 1}


def sale_value(paid, market):
    return np.minimum(market, paid + (market - paid) // 2)


def lineup(scores, positions):
    """Select the positional minimums, the best four remaining outfielders and a captain."""
    rows = np.arange(len(scores))
    weights = np.zeros(scores.shape, dtype=np.int8)
    for pos, count in MINIMUM.items():
        slots = np.flatnonzero(positions == pos)
        rank = np.argsort(-scores[:, slots], axis=1, kind='stable')
        weights[rows[:, None], slots[rank[:, :count]]] = 1
    eligible = (weights == 0) & (positions != 'GKP')
    extra = np.argsort(np.where(eligible, -scores, np.inf), axis=1, kind='stable')[:, :4]
    weights[rows[:, None], extra] = 1
    captain = np.where(weights, scores, -np.inf).argmax(axis=1)
    weights[rows, captain] += 1
    return weights


@dataclass
class Squad:
    ids: np.ndarray
    paid: np.ndarray
    bank: int
    free: int


def value(scores, positions):
    return (lineup(scores, positions) * scores).sum(axis=1)


def legal_actions(players, points, squad):
    """Roll, affordable singles and selected pairs before scoring the shortlist."""
    pos = players.pos.to_numpy()
    price = np.rint(players.price.to_numpy() * 10).astype(int)
    club = pd.factorize(players.team)[0]
    ids = squad.ids
    roles = pos[ids]
    owned = np.isin(np.arange(len(players)), ids)
    selling = sale_value(squad.paid, price[ids])
    candidates = [ids.copy()]
    targets = []
    for slot, player in enumerate(ids):
        pool = np.flatnonzero((pos == roles[slot]) & ~owned & (points.sum(axis=0) > 0))
        affordable = pool[price[pool] <= selling[slot] + squad.bank]
        singles = np.tile(ids, (len(affordable), 1))
        singles[:, slot] = affordable
        candidates.extend(singles)
        # Retain both high scorers and budget releases, even if they cannot be bought individually.
        ranked = [pool[np.argsort(-window[pool])[:5]] for window in
                  (points[0], points[:3].sum(axis=0), points.sum(axis=0))]
        targets.append(np.unique(np.concatenate(ranked + [pool[np.argsort(price[pool])[:3]]])))
    if squad.free >= 2:
        for a, b in combinations(range(15), 2):
            left, right = np.meshgrid(targets[a], targets[b])
            ok = (left != right) & (price[left] + price[right] <= selling[a] + selling[b] + squad.bank)
            pairs = np.tile(ids, (ok.sum(), 1))
            pairs[:, a], pairs[:, b] = left[ok], right[ok]
            candidates.extend(pairs)
    choices = np.asarray(candidates)
    clubs = np.sort(club[choices], axis=1)
    legal = ~(clubs[:, 3:] == clubs[:, :-3]).any(axis=1)
    # A real-world club move can put a previously legal squad over the club cap.
    # Rolling keeps that squad, but a transfer must restore compliance.
    legal[0] = True
    choices = choices[legal]
    _, unique = np.unique(np.sort(choices, axis=1), axis=0, return_index=True)
    choices = choices[np.sort(unique)]
    return choices


def first_actions(players, points, squad):
    """Keep roll and leading legal moves across short and long windows, including funded pairs."""
    ids = squad.ids
    price = np.rint(players.price.to_numpy() * 10).astype(int)
    selling = sale_value(squad.paid, price[ids])
    roles = players.pos.to_numpy()[ids]
    choices = legal_actions(players, points, squad)
    counts = (choices != ids).sum(axis=1)
    # The short benchmark ranks a fixed XI on summed next-three projections.
    short = value(points[:3].sum(axis=0)[choices], roles)
    weekly = np.array([value(week[choices], roles) for week in points])
    selected = {0}
    for count in range(1, min(2, squad.free) + 1):
        options = np.flatnonzero(counts == count)
        for metric in (short, weekly[0], weekly.sum(axis=0)):
            selected.update(options[np.argsort(-metric[options], kind='stable')[:2]])
    # Include a sale that unlocks a premium target next week, even when
    # it scores poorly as a standalone swap. Keep one leader per position.
    released = ((selling - price[choices]) * (choices != ids)).sum(axis=1)
    for pos_name in SLOTS:
        outgoing = ((choices != ids) & (roles == pos_name)).any(axis=1)
        funding = np.flatnonzero((counts == 1) & outgoing & (released >= 30))
        if len(funding):
            selected.add(funding[weekly[:, funding].sum(axis=0).argmax()])
    if 'level' in players:
        # Include the app's leading single transfers in live sensitivity comparisons.
        v5 = players.level.fillna(0).to_numpy(float)
        singles = np.flatnonzero(counts == 1)
        if len(singles):
            for projected in (v5, (v5 + points[:3].sum(axis=0)) / 2):
                scores = projected[choices[singles]]
                plain = (np.minimum(lineup(scores, roles), 1) * scores).sum(axis=1)
                # Preserve ties in XI gain with different bench players sold.
                tied = singles[np.isclose(plain, plain.max())]
                selected.update(tied[:10])
    keep = sorted(selected)
    return choices[keep], short[keep]


def apply(squad, choice, prices):
    changed = choice != squad.ids
    cash = squad.bank + (sale_value(squad.paid, prices[squad.ids])[changed] - prices[choice][changed]).sum()
    if cash < 0 or changed.sum() > squad.free:
        raise ValueError('Infeasible transfer')
    return Squad(choice.copy(), np.where(changed, prices[choice], squad.paid),
                 int(cash), min(5, squad.free - int(changed.sum()) + 1))


def adapt(ids, paid, bank, free, market, signal, pos, clubs, roles, threshold):
    """Choose the strongest affordable one-slot change in each path, with a second pass if banked."""
    active = np.flatnonzero(free > 0)
    moved = np.zeros_like(ids, dtype=bool)
    for _ in range(2):
        if not len(active):
            break
        current = ids[active]
        prices = market[active]
        score = signal[active].copy()
        local = np.arange(len(active))
        score[local[:, None], current] = -np.inf
        counts = np.zeros((len(active), clubs.max() + 1), dtype=np.int8)
        np.add.at(counts, (local[:, None], clubs[current]), 1)
        sell = sale_value(paid[active], prices[local[:, None], current])
        alternatives = np.empty_like(current)
        for slot, role in enumerate(roles):
            pool = np.flatnonzero(pos == role)
            can_buy = prices[:, pool] <= (bank[active] + sell[:, slot])[:, None]
            retained = counts.copy()
            retained[local, clubs[current[:, slot]]] -= 1
            can_buy &= (retained[:, clubs[pool]] < 3) & (retained.max(axis=1)[:, None] <= 3)
            options = np.where(can_buy, score[:, pool], -np.inf)
            best = options.argmax(axis=1)
            valid = np.isfinite(options[local, best]) & ~moved[active, slot]
            alternatives[:, slot] = np.where(valid, pool[best], current[:, slot])
        original = signal[active[:, None], current]
        changes = np.repeat(original[:, None, :], 15, axis=1)
        slots = np.arange(15)
        changes[:, slots, slots] = signal[active[:, None], alternatives]
        gains = value(changes.reshape(-1, 15), roles).reshape(-1, 15) - value(original, roles)[:, None]
        slot = gains.argmax(axis=1)
        take = gains[local, slot] > np.where(free[active] == 5, 0, threshold)
        if not take.any():
            break
        # An inactive path cannot gain from repeating the identical search.
        chosen, dest = active[take], slot[take]
        incoming = alternatives[take, dest]
        ids[chosen, dest] = incoming
        paid[chosen, dest] = market[chosen, incoming]
        bank[chosen] += sell[take, dest] - market[chosen, incoming]
        free[chosen] -= 1
        moved[chosen, dest] = True
        active = chosen[free[chosen] > 0]


def rollouts(players, points, squad, draws=2000, seed=217, *, horizon=6, recourse=True,
             paths=None, actions=None):
    """Use a common six-week draw and candidate set, truncating only the evaluation."""
    choices, short = first_actions(players, points, squad) if actions is None else actions
    forecast, prices, actual = scenarios.simulate(players, points, draws, seed) if paths is None else paths
    forecast = forecast[:, :horizon]
    points = points[:horizon]
    pos = players.pos.to_numpy()
    roles = pos[squad.ids]
    clubs = pd.factorize(players.team)[0]
    rows = np.arange(draws)[:, None]
    reports = []
    for choice in choices:
        after = apply(squad, choice, prices[0, 0])
        ids = np.tile(choice, (draws, 1))
        paid = np.tile(after.paid, (draws, 1))
        cash = np.full(draws, after.bank)
        free = np.full(draws, after.free)
        expectation = np.zeros(draws)
        realized = np.zeros(draws)
        for t, news in enumerate(forecast.transpose(1, 0, 2)):
            if t and recourse:
                # Use only news revealed at this deadline and the original fixture outlook.
                # Future simulated surprises stay hidden until their own week.
                outlook = points[t + 1:t + 3].sum(axis=0)
                signal = news + outlook
                adapt(ids, paid, cash, free, prices[:, t], signal, pos, clubs, roles,
                      threshold=0 if t == len(points) - 1 else 1)
                free = np.minimum(5, free + 1)
            if t == 1:
                additions = np.bincount(ids[ids != choice].ravel(), minlength=len(players))
                target = players.player.iat[additions.argmax()] if additions.max() else ''
                target_share = additions.max() / draws
            scores = news[rows, ids]
            weights = lineup(scores, roles)
            expectation += (weights * scores).sum(axis=1)
            realized += (weights * actual[:, t][rows, ids]).sum(axis=1)
        if not reports:
            roll_expected, roll_actual = expectation, realized
        difference = expectation - roll_expected
        reports.append(dict(expected=expectation.mean(), gain=difference.mean(),
                            next_target=target, target_share=target_share,
                            sampling_se=difference.std(ddof=1) / np.sqrt(draws),
                            beats_roll=np.mean(realized > roll_actual),
                            downside=np.quantile(realized - roll_actual, .1)))
    report = pd.DataFrame(reports)
    report['short'] = short
    return choices, report

"""Same-state, three-gameweek outcomes of forcing a roll versus taking weekly3's single."""
from collections import defaultdict

import numpy as np
import pandas as pd

from . import planning_study, stochastic as st


def compare(weeks, records):
    from .horizon_audit import Deadline, weekly, wait_for_pair
    paths = defaultdict(dict)
    for state, row in records:
        if row['schedule'] == 'confirmed' and row['strategy'] == 'weekly3':
            paths[row['team']][row['gw']] = (state, row)

    output = []
    for team, history in paths.items():
        for i, week in enumerate(weeks[:-2]):
            d = Deadline(*week)
            _, move = history[d.gw]
            if move['free'] != 1 or move['transfers'] != 1:
                continue
            before = history[d.gw-1][0] if i else planning_study.starting_squad(d.players, d.points, 217+team)
            ids = d.lookup.get_indexer(before.ids)
            squad = st.Squad(ids, before.paid, before.bank, 1)
            choices = st.legal_actions(d.players, d.points, squad)
            xp = weekly(d.points[:3], choices, d.pos[ids])
            _, plan = wait_for_pair(d, squad, choices, xp)
            gain = xp.sum(axis=0)
            # Only the first move is overridden. Neither path can see the next deadline yet.
            rolled, first = d.play(before, 'weekly3', recorded='Roll')
            second, follow = Deadline(*weeks[i+1]).play(rolled, 'weekly3')
            _, last = Deadline(*weeks[i+2]).play(second, 'weekly3')
            wait = first['points'] + follow['points'] + last['points']
            spend = sum(history[d.gw+j][1]['points'] for j in range(3))
            output.append(dict(season=move['season'], team=team, gw=d.gw, spend=move['moves'],
                               forecast_gain=gain.max()-gain[0], pair_signal=bool(plan),
                               next_after_roll=follow['moves'], transfers_next=follow['transfers'],
                               roll_points=wait, spend_points=spend, delta=wait-spend, **plan))
    return pd.DataFrame(output)

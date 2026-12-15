"""Two optional one-week sensitivities from archived public web tables. See DUEL.md."""
import html
import re

import numpy as np
import pandas as pd

from . import components
from .duel import roster
from .duel_data import ROOT
from .duel_forecasts import history, read
from .forecast import OUTPUT


def table(name, index):
    page = (ROOT / name).read_text()
    group = re.findall(r'<table.*?</table>', page, re.S)[index]
    for row in re.findall(r'<tr.*?</tr>', group, re.S)[1:]:
        yield [' '.join(html.unescape(re.sub('<[^>]*>', '', cell)).split())
               for cell in re.findall(r'<td.*?</td>', row, re.S)]


def signals():
    # Never use the current version of a rolling web page to replace an older observation.
    if 'GW15' not in (ROOT / 'elite.html').read_text() or '15 December 2026' not in (ROOT / 'odds.html').read_text():
        raise ValueError('Need the archived 15 December pages')
    b = read('bootstrap-static16')
    d = roster(b)
    base = pd.read_csv(OUTPUT / 'gw16_forecasts.csv')
    base = base[base.gw == 16].set_index('element').sort_index()
    d = d.loc[base.index]
    raw, fx = history(through=15)
    clubs = {t['name']: t['id'] for t in b['teams']}
    clubs.update({'Man City': 15, 'Man Utd': 16})
    goals = {}
    for row in table('odds.html', 1):
        h, a = (clubs[k] for k in row[1].split(' v '))
        if not ((fx.event == 16) & (fx.team_h == h) & (fx.team_a == a)).any():
            raise ValueError('Fixture mismatch')
        scored, conceded = map(float, row[2].split(' - '))
        goals[h], goals[a] = (scored, conceded, 1.1), (conceded, scored, .9)
    if len(goals) != 20:
        raise ValueError('Incomplete market')
    top = list(table('elite.html', 0))
    if len(top) != 10:
        raise ValueError('Incomplete ownership table')
    tilt = pd.Series(0., index=d.index)
    for name, _, role, _, share in top:
        hit = d[d.pos.eq(role) & d.web_name.map(lambda x: name.endswith(' ' + x.split('.')[-1]))]
        if len(hit) != 1:
            raise ValueError(f'Check name match for {name}')
        tilt.loc[hit.index] = .5 * float(share.strip('%')) / 100
    players = d.rename_axis('element').reset_index()
    minutes, _, full = components.exposure(raw, players.element, True)
    attack = components.attacks(raw, players)
    avg, strengths, weaknesses = components.rates(raw)
    adj = np.zeros(len(d))
    for game in fx[fx.event == 16].itertuples():
        for team, opp in [(game.team_h, game.team_a), (game.team_a, game.team_h)]:
            gf, ga, venue = goals[team]
            ix = d.team.to_numpy() == team
            old_cs = np.exp(-avg * strengths[opp] * weaknesses[team] * (2-venue))
            old_factor = np.clip(weaknesses[opp]*venue, .5, 1.8)
            new_factor = np.clip(gf / (avg * strengths[team]), .5, 1.8)
            cs = d.pos.map({'GKP': 4, 'DEF': 4, 'MID': 1, 'FWD': 0}).to_numpy()
            change = (new_factor-old_factor)*minutes/90*attack + (np.exp(-ga)-old_cs)*full*cs
            adj[ix] = change[ix]
    return pd.DataFrame(dict(market=np.maximum(0, base.standalone + adj),
                             ownership=base.standalone + tilt))


if __name__ == '__main__':
    signals().to_csv(OUTPUT / 'duel_signals.csv', index_label='element', float_format='%.6f')

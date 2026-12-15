"""Create forecasts using prior-season fits and pre-deadline 2026–27 snapshots only."""
import json
from unittest.mock import patch

import numpy as np
import pandas as pd

from . import components, features, fixture_context, panel, paths, replay_training, rotation
from .duel_data import DATES, ROOT

SEASON = 'duel'


def read(stem):
    return json.loads((ROOT / f'{stem}.json').read_text())


def snapshot(gw):
    b = read(f'bootstrap-static{gw}')
    event = b['events'][gw-1]
    if not event['is_next'] or DATES[gw] >= event['deadline_time'].replace(':', ''):
        raise ValueError('Expected a pre-deadline snapshot')
    return b


def history(through=14):
    # The first five rounds predate the daily snapshot series.
    early = pd.read_csv(ROOT / 'merged.csv', low_memory=False)
    early = early[early.GW <= 5].rename(columns=panel.RENAME).copy()
    early['pos'] = early.position.replace({'GK': 'GKP'})
    early['team'] = np.where(early.home, early.fixture.map({r['id']: r['team_h'] for r in read('fixtures6')}),
                              early.fixture.map({r['id']: r['team_a'] for r in read('fixtures6')}))
    reference = None
    rows = []
    for gw in DATES:
        b = snapshot(gw)
        fixtures = pd.DataFrame(read(f'fixtures{gw}'))
        signature = fixtures.set_index('id')[['team_h', 'team_a', 'event']].sort_index()
        if reference is None:
            reference = signature
        if not reference.equals(signature):
            raise ValueError('Use the schedule at each cutoff when fixtures change')
        if not fixtures[fixtures.event < gw].finished.all():
            raise ValueError('Incomplete prior match')
        if gw > through:
            break
        opponents = {}
        for m in fixtures[fixtures.event == gw].itertuples():
            for team, opp in [(m.team_h, m.team_a), (m.team_a, m.team_h)]:
                if team in opponents:
                    raise ValueError('This study assumes one match per club per week')
                opponents[team] = dict(opp=opp, home=team == m.team_h, fixture=m.id, kickoff=m.kickoff_time)
        stats = {e['id']: e for e in read(f'gw{gw}')['elements']}
        for e in b['elements']:
            item = stats[e['id']]
            if any(x['fixture'] != opponents[e['team']]['fixture'] for x in item['explain']):
                raise ValueError('Player has a different fixture')
            rows.append(dict(item['stats'], **opponents[e['team']], element=e['id'], team=e['team'],
                             pos=panel.POS[e['element_type']], name=e['web_name'], round=gw,
                             selected=round(float(e['selected_by_percent']) * b['total_players']/100),
                             t_in=e['transfers_in_event'], t_out=e['transfers_out_event'],
                             t_bal=e['transfers_in_event']-e['transfers_out_event'], value=e['now_cost']))
    raw = pd.concat([early, pd.DataFrame(rows).rename(columns=panel.RENAME)], ignore_index=True)
    raw['season'] = SEASON
    for col in panel.SUM_COLS:
        raw[col] = pd.to_numeric(raw[col]) if col in raw else 0
    if raw.duplicated(['element', 'round']).any():
        raise ValueError('Repeated player week')
    return raw, fixtures.assign(done=fixtures.finished)


def panel_rows(raw, fixtures):
    with patch.object(paths, 'VAASTAV_SEASONS', (SEASON,)), \
         patch.object(panel, 'fixtures', return_value=fixtures), \
         patch.object(features, 'zero_minute_rule', lambda s: lambda *a: True):
        rows, _ = features.build_rows(SEASON, raw, fixtures, targets=False, decision_only=True)
        schedule = fixture_context.matches(SEASON, 'final', 3)
    rows = rows[rows.g.between(5, 14)]
    return rows.merge(schedule, on=['season', 'g', 'team_g']), schedule


def main():
    raw, fixtures = history()
    games, schedule = panel_rows(raw, fixtures)
    print(len(games), 'forecast rows', flush=True)
    train = replay_training.training('2026-27')
    for col, price in [('rotation', True), ('unpriced', False)]:
        print('Fitting', col, flush=True)
        games[col] = rotation.fit_predict(train, games, use_price=price).rot_points
    frames = []
    for gw in DATES:
        roster = pd.DataFrame(snapshot(gw)['elements']).sort_values('id')
        players = pd.DataFrame(dict(element=roster.id, team=roster.team, pos=roster.element_type.map(panel.POS)))
        block = games[games.g == gw-1]
        def matrix(col):
            return block.pivot(index='lead', columns='element', values=col).reindex(
                columns=players.element, fill_value=0).to_numpy()
        variants, _ = components.project(gw-1, players, raw, schedule, matrix('rotation'))
        variants['unpriced'] = matrix('unpriced')
        variants['components_unpriced'] = (variants['unpriced'] + variants['standalone']) / 2
        variants['consensus'] = (variants['components_unpriced'] + variants['components']) / 2
        for i in range(3):
            frames.append(pd.DataFrame(dict(gw=gw, element=players.element, lead=i+1,
                                            **{k: v[i] for k, v in variants.items()})))
    pd.concat(frames).to_csv(ROOT / 'forecasts.csv', index=False)


if __name__ == '__main__':
    main()

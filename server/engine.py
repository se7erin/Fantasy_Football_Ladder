"""Recompute the live ladder datasets from the public FPL API.

    python3 server/engine.py --refresh [--deep]    fetch, recompute and write var/live.json
    python3 server/engine.py --validate [...]      compare against the saved snapshot (tests/engine/validate_against_snapshot.py)
    python3 server/engine.py --plan-deep           how many requests a deep refresh would make now

Datasets recomputed (same row shapes as the saved files): players, boxes, checklist (research
scripts/all_players.py), gw (scripts/build.py) and myteam (scripts/myteam.py, without the model fields).

Which gameweeks (the original hard-coded LAST = 11 and the dates):
  results_through = the last gameweek the API marks finished (LAST).
  squads_gw       = the gameweek whose deadline passed most recently (the API's is_current event).
                    While that gameweek is being played it is LAST + 1 (the snapshot: 12); between
                    gameweeks it is LAST itself.
  decision_gw     = the next deadline (the API's is_next event): LAST + 2 while a gameweek is being
                    played (the snapshot: 13), LAST + 1 between gameweeks.
Indicators "after gameweek g" use the player's price going into g + 1 (history row g + 1), which only
exists once the g + 1 deadline has passed; that is why the original used LAST = 11 on 28 Nov when GW12 was
being played.  Between gameweeks the g = LAST row instead takes the current price from bootstrap-static
and requires that the player's team has a fixture in LAST + 1 (what the history row's existence meant).
The fixture-ease lookahead for the g = LAST row is the decision gameweek (the original's g + 2 while a
gameweek is in play); earlier rows look at g + 1 as in the original.
"""
import datetime as _dt
import json
import os
import sys
import threading
import time

if __package__ in (None, ''):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import config                      # noqa: E402
import deep                        # noqa: E402
import ladder as L                 # noqa: E402
import squads                      # noqa: E402
import combined as COMBINED        # noqa: E402
import v5 as V5                    # noqa: E402
import elite as ELITE              # noqa: E402
from squads import (MYGW_STUDY_FIELDS, by_round, free_transfers, myteam_base, picks_max_age,   # noqa: E402,F401
                    price_as_of, season_points, season_track, selling_prices, squad_rows)
from fpl_api import ApiError, Cancelled, FplClient, NotCached   # noqa: E402

POS = {1: 'GKP', 2: 'DEF', 3: 'MID', 4: 'FWD'}
OWN_DENOM = 11.3e6       # ORIGINAL (adopt.py): ownership and transfer shares divide by a fixed 11.3 million managers
HIST_MAX_AGE = 12 * 3600
IN_PLAY_HIST_MAX_AGE = 3600     # while a gameweek is being played or provisional, numbers (bonus) can still move
PROVISIONAL_RECHECK_MINUTES = 30   # launch rule: re-check provisional / in-play results after this long
RESULT_VERSION = 11                # 11 = the combined score as the default, free transfers and selling prices worked out, 10 = when to play the chips (models[combined].chips), 9 = the combined score (rows' `combined`, models[combined]) and v5.4 (matches ahead), 8 = the elite panel (elite fields, elite_history, elite_meta, elite_squad_template)
                                   # 2 = rules-v5 fields, 3 = v5 study stability/form/sell + tiers, 4 = fresh label
                                   # figures, Trending, P1/P3/Must-have extras, pooled_exploratory, 5 = v5 the default
                                   # (default_model, adopted, study_old, points_caveat), 6 = v5's Hold/Sell from v5.3
                                   # (group_v5_frozen, Hold/Sell flags, version, study_tiers), 7 = cold_premium flags and
                                   # models[v5].cold_premium; older: refresh at launch
SHORT_MAX_AGE = 300
ENTRY_MAX_AGE = 1800

UNAVAILABLE = {
    'players.p_buy': 'Chance of Buy next week comes from a scikit-learn model fitted on two past seasons (a pickle); it cannot run here. 0 is kept where the original used a constant 0 (players without recent games).',
    'players.p_sell': 'Chance of Sell next week: same model. Only Buy, Must have and Hold rows are null; the original shows a constant 0 for everyone else.',
    'players.proven_now': "Ownership among proven managers needs their squads (deep refresh). Null until a deep refresh has fetched them for this squads gameweek.",
    'players.proven_change': 'Weekly change of that ownership: same as proven_now.',
    'players.gap': 'proven_now minus own_all: same as proven_now.',
    'players.backed': "Needs gap; blank ('') is still exact for players who are not Buy or Must have.",
    'players.managers_label': "The older managers model needs proven_now and proven_change; 'Sell' is still exact for ruled-out players.",
    'myteam.role': "The model's best eleven and captain; the expected-points model (scikit-learn, four past seasons) cannot run here.",
    'myteam.xp_next': 'Expected points come from that model.',
    'myteam.xp_3': 'Expected points come from that model.',
    'myteam.xp_5': 'Expected points come from that model.',
    'myteam.xp_rank': 'Expected points come from that model.',
    'myteam.xp_pos_rank': 'Expected points come from that model.',
}


class EngineError(Exception):
    """Readable reason why a refresh could not produce data."""


# ------------------------------------------------------------------ gameweek state
def done_fixture(f):
    """A match that has been played: final, or provisionally finished (bonus not yet confirmed)."""
    return bool(f.get('finished') or f.get('finished_provisional'))


def gameweek_state(b, fixtures=None):
    """Which gameweeks the labels use.  results_through is the last gameweek whose results count: the last one the
    API marks finished, or the gameweek being played once every one of its matches is finished_provisional
    ('provisionally complete': results_provisional, bonus not yet confirmed).  While only some of its matches are
    done, the labels stay on the last complete gameweek and in_play counts the matches."""
    events = b.get('events')
    if not isinstance(events, list) or not events:
        raise EngineError('bootstrap-static has no events list (the API format may have changed)')
    fin = [e['id'] for e in events if e.get('finished')]
    cur = next((e for e in events if e.get('is_current')), None)
    nxt = next((e for e in events if e.get('is_next')), None)
    if not fin or cur is None:
        raise EngineError('no gameweek has finished yet this season, so there are no results to label')
    confirmed = max(fin)
    squads = cur['id']
    in_play = squads == confirmed + 1 and not cur.get('finished')
    if not in_play and squads != confirmed:
        raise EngineError(f'unexpected gameweek state: current {squads}, last finished {confirmed}')
    lastev = next(e for e in events if e['id'] == confirmed)
    season = config.season_of(b)
    if season is None:
        raise EngineError('cannot tell the season from bootstrap-static (no gameweek deadlines)')
    played = total = None
    if in_play and isinstance(fixtures, list):
        mine = [f for f in fixtures if f.get('event') == squads]
        total, played = len(mine), sum(1 for f in mine if done_fixture(f))
    provisional = bool(in_play and total and played == total)
    last = squads if provisional else confirmed
    if provisional:
        note = (f'Gameweek {squads} results are provisional: all {total} matches have been played, but FPL has not '
                'confirmed the bonus points yet.')
    elif in_play and played is not None:
        note = (f'Gameweek {squads} is being played ({played} of {total} matches done), so the labels still use results '
                f'through gameweek {confirmed}.')
    else:
        note = None
    key = f"{confirmed}|{int(bool(lastev.get('data_checked')))}|{squads}"
    if in_play and played is not None:
        key += f'|{played}/{total}'                 # each finished match (and provisional -> confirmed) is a change
    return {
        'season': season,                       # '2026-27'; caches and saved panels are per season
        'results_through': last,
        'confirmed_through': confirmed,         # the last gameweek the API marks finished
        'results_provisional': provisional,
        'results_note': note,
        'squads_gw': squads,
        'decision_gw': nxt['id'] if nxt else None,
        'season_over': nxt is None,             # the last deadline of the season has passed
        'in_play': in_play,                     # True: gameweek squads_gw is being played (not confirmed)
        'in_play_info': {'gw': squads, 'matches_played': played, 'matches_total': total} if in_play else None,
        'next_round_open': (not in_play) or provisional,   # True: round LAST + 1 has no history rows yet
        'next_deadline': nxt.get('deadline_time') if nxt else None,
        'state_key': key,
    }


def schedule_hints(gs, fixtures):
    """When the persisted result should be considered out of date even if it is young (used at launch)."""
    hints = {'next_deadline': gs['next_deadline'], 'squads_gw_end_estimate': None}
    if gs['in_play']:
        ko = [f.get('kickoff_time') for f in fixtures if f.get('event') == gs['squads_gw'] and f.get('kickoff_time')]
        if ko:
            end = _parse_iso(max(ko)) + _dt.timedelta(hours=3)
            hints['squads_gw_end_estimate'] = end.strftime('%Y-%m-%dT%H:%M:%SZ')
    return hints


def _parse_iso(s):
    return _dt.datetime.strptime(s[:19], '%Y-%m-%dT%H:%M:%S').replace(tzinfo=_dt.timezone.utc)


def _now_iso():
    return _dt.datetime.now(_dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def _pulled_text(ts=None):
    d = _dt.datetime.fromtimestamp(ts or time.time())
    return f'{d.day} {d:%b} {d.year}'


# ------------------------------------------------------------------ fetching
def fetch_inputs(client, cfg, progress=None, deep_mode='cache', vdir=None, elite_sync=None):
    """Everything compute() needs.  deep_mode: 'off' | 'cache' (use deep data only if already cached) | 'fetch'.
    elite_sync(season) -> a started thread copying the elite aggregate from the collector (joined before returning);
    without it only the local copy is read."""
    step = progress or (lambda *a: None)
    step('bootstrap-static', 0, 2)
    p = config.paths(vdir)
    b = client.get('bootstrap-static/', max_age=SHORT_MAX_AGE, attempts=3,     # offline: fail within seconds
                   cache_dir=p['current_cache'])                               # it tells which season's cache to use
    _check_bootstrap(b)
    season = config.season_of(b)
    if season is None:
        raise EngineError('cannot tell the season from bootstrap-static (no gameweek deadlines)')
    client.cache_dir = config.paths(vdir, season)['cache']
    elite_thread = elite_sync(season) if elite_sync else None      # runs while the FPL answers come in
    step('fixtures', 1, 2)
    fixtures = client.get('fixtures/', max_age=SHORT_MAX_AGE)
    if not isinstance(fixtures, list) or not fixtures:
        raise EngineError('fixtures endpoint returned no fixtures')
    gs = gameweek_state(b, fixtures)
    ids = [e['id'] for e in b['elements'] if (e.get('minutes') or 0) > 0]     # ORIGINAL fetch.py: minutes > 0
    paths = [f'element-summary/{i}/' for i in ids]
    summ = client.get_many(paths, max_age=IN_PLAY_HIST_MAX_AGE if gs['in_play'] else HIST_MAX_AGE, state=gs['state_key'],
                           progress=lambda d, t: step('player histories', d, t))
    hist, past = {}, {}
    for i, p in zip(ids, paths):
        s = summ.get(p)
        if s is None:
            continue                                   # 404: player removed from the game
        if not isinstance(s, dict) or not isinstance(s.get('history'), list):
            raise EngineError(f'element-summary for player {i} has no history list (the API format may have changed)')
        hist[i] = s['history']
        past[i] = s['history_past'] if isinstance(s.get('history_past'), list) else []     # last season's points (combined.py)
    es = config.entry_season(cfg)
    if es is not None and es != gs['season']:
        entry = {'error': None, 'history': None, 'picks': None, 'base': None,
                 'notice': (f"Your FPL team for {gs['season']} is not set: team id {cfg['entry_id']} belongs to the {es} season "
                            f"(FPL gives every team a new id each season), so it is not shown. Add \"entry_id\": <your team id> and "
                            f"\"entry_season\": \"{gs['season']}\" to var/config.json.")}
    else:
        entry = _fetch_entry(client, cfg['entry_id'], gs, step)
    deep_data = None
    if deep_mode != 'off':
        deep_data = deep.with_history(client, gs, deep.collect(client, gs, fetch=(deep_mode == 'fetch'), progress=step, vdir=vdir))
    if elite_thread is not None:
        elite_thread.join(timeout=2 * ELITE.SYNC_TIMEOUT + 5)
    return {'bootstrap': b, 'fixtures': fixtures, 'hist': hist, 'past': past, 'gs': gs, 'entry': entry, 'deep': deep_data,
            'elite': ELITE.load_local(vdir, season, cfg)}


def _check_bootstrap(b):
    if not isinstance(b, dict):
        raise EngineError('bootstrap-static did not return an object')
    for k in ('events', 'elements', 'teams', 'element_types'):
        if not isinstance(b.get(k), list) or not b[k]:
            raise EngineError(f"bootstrap-static has no '{k}' (the API format may have changed)")
    need = ('id', 'web_name', 'team', 'element_type', 'now_cost', 'minutes', 'status', 'selected_by_percent')
    miss = [k for k in need if k not in b['elements'][0]]
    if miss:
        raise EngineError(f'player records lack {", ".join(miss)} (the API format may have changed)')


def _fetch_entry(client, entry_id, gs, step):
    step('your team', 0, 2)
    try:
        hist = client.get(f'entry/{entry_id}/history/', max_age=ENTRY_MAX_AGE, state=gs['state_key'])
    except ApiError:
        raise
    if not hist or not isinstance(hist.get('current'), list):
        return {'error': f'FPL entry {entry_id} not found', 'history': None, 'picks': None, 'base': None}
    base = myteam_base(hist, gs['decision_gw'])
    picks = None
    if base is not None:
        step('your team', 1, 2)
        picks = client.get(f'entry/{entry_id}/event/{base}/picks/', max_age=picks_max_age(gs, base))
    # your squad in every gameweek played (history rows: 'yours' as of then); fixed once each deadline has passed
    evs = [c['event'] for c in hist['current'] if isinstance(c, dict) and isinstance(c.get('event'), int) and c['event'] <= gs['squads_gw']]
    paths = [f'entry/{entry_id}/event/{g}/picks/' for g in evs]
    try:
        got = client.get_many(paths, max_age=None, progress=lambda d, t: step('your squads by gameweek', d, t))
    except NotCached:                                    # cache-only runs: use what is there ('yours' in history rows)
        got = {}
        for p in paths:
            ent = client.cached(p)
            if ent is not None:
                got[p] = ent['body'] if ent['status'] == 200 else None
    by_gw = {g: got.get(f'entry/{entry_id}/event/{g}/picks/') for g in evs}
    try:                                                 # what each player was bought for: only the selling prices need it
        transfers = client.get(f'entry/{entry_id}/transfers/', max_age=ENTRY_MAX_AGE, state=gs['state_key'])
    except (ApiError, NotCached):
        transfers = None
    return {'error': None, 'history': hist, 'picks': picks, 'base': base, 'picks_by_gw': by_gw, 'transfers': transfers}


# ------------------------------------------------------------------ compute
def compute(inp, fetched_at=None):
    """All live datasets from fetched inputs.  Pure: no network, no files."""
    b, fx, hist, gs = inp['bootstrap'], inp['fixtures'], inp['hist'], inp['gs']
    deep_data = inp.get('deep') or {}
    LAST = gs['results_through']
    team = {t['id']: t['short_name'] for t in b['teams']}
    EL = {e['id']: e for e in b['elements']}
    keep_zero, zero_rule = _zero_minutes_rule(deep_data, LAST)
    hist, bonus_check = provisional_bonus(fx, hist, gs)
    prov_gw = LAST if gs.get('results_provisional') else None

    # --- indicator rows per player and gameweek (adopt.py)
    fix_teams = {}
    for f in fx:
        if f.get('event'):
            fix_teams.setdefault(f['event'], set()).update((f['team_h'], f['team_a']))
    A = []
    for e in b['elements']:
        i = e['id']
        if i not in hist:
            continue
        h = {}
        for m in hist[i]:
            h[m['round']] = m              # ORIGINAL: keyed by round; the later match of a double gameweek wins
        for g in range(3, LAST + 1):
            last3 = [h[r] for r in (g - 2, g - 1, g) if r in h]
            if len(last3) < 3:
                continue
            nx = h.get(g + 1)
            if nx is None and g == LAST and gs['next_round_open'] and e['team'] in fix_teams.get(LAST + 1, ()):
                nx = {'value': e['now_cost']}           # between gameweeks: the current price
            if nx is None:
                continue
            mins = sum(m['minutes'] for m in last3)
            if mins == 0 and not keep_zero(i, g, h[g]):
                continue

            def f(k, last3=last3):
                return sum(float(m[k]) for m in last3)
            A.append({'id': i, 'g': g, 'player': e['web_name'], 'team': team[e['team']], 'pos': POS[e['element_type']],
                      'pts_3': f('total_points') / 3, 'mins_3': mins / 3, 'starts_3': f('starts'),
                      'xgi_3': f('expected_goal_involvements'), 'returns_3': f('goals_scored') + f('assists'),
                      'bonus_3': f('bonus'), 'cs_3': f('clean_sheets'), 'price': nx['value'] / 10,
                      'price_rise_3': (nx['value'] - h[g - 2]['value']) / 10,
                      'own_all': 100 * h[g]['selected'] / OWN_DENOM,
                      'crowd_net_prev': 100 * (h[g]['transfers_in'] - h[g]['transfers_out']) / OWN_DENOM,
                      'blanks_3': sum(1 for m in last3 if m['total_points'] <= 2), 'mins_zero': mins == 0})
    A.sort(key=lambda r: (r['id'], r['g']))

    # --- boxes, ladder and the three-week numbers per player (groups.py first half, all_players.py)
    EASE, OPP = fixture_ease(b, fx, LAST, gs['decision_gw'])
    by_id = {}
    for r in A:
        tk = L.tick(r)
        for n in L.NAMES:
            r['bx_' + n] = tk[n]
        r['boxes'] = sum(tk[n] for n in L.NAMES)
        by_id.setdefault(r['id'], []).append(r)
    for i, rs in by_id.items():
        ks = [r['boxes'] for r in rs]
        for r, lad, (s3, k2, k1), r6 in zip(rs, L.ladder2(ks), L.three_week(ks), L.run_of_six(ks)):
            r['state'] = lad
            r['boxes_3wk'] = s3
            r['last3'] = f'{int(k2)}, {int(k1)}, {int(r["boxes"])}'
            r['run6'] = r6
        prev = None
        for r in rs:
            r['boxes_prev'] = prev['boxes'] if prev is not None and r['g'] - prev['g'] == 1 else None
            r['ease'] = EASE.get((r['team'], r['g']), '')
            r['lad'] = L.adjust(r['state'], r['price'], r['own_all'], r['ease'], r['price_rise_3'])
            r['lad_prev'] = prev['lad'] if prev is not None else None
            prev = r

    # --- players as build.py lists them (the ladder's universe)
    P = players_universe(b, fx, hist, gs)
    entry = inp.get('entry') or {}
    mine = set()
    if entry.get('picks') and isinstance(entry['picks'].get('picks'), list):
        mine = {x['element'] for x in entry['picks']['picks']}
    proven = deep_data.get('proven') if deep_data else None     # {'own': {id: pct}, 'chg': {id: pct}} for squads_gw
    NOW = {r['id']: r for r in A if r['g'] == LAST}
    labat = {(r['id'], r['g']): r['lad'] for r in A}
    pulled = _pulled_text(fetched_at)
    rows, bx, chk = [], [], []
    for i, p in P.items():
        av = p['avail']
        base = {'id': i, 'player': p['player'], 'team': p['team'], 'pos': p['pos'], 'price': p['price'],
                'total_points': p['total'], 'next': p['next'], 'avail': av, 'yours': 'Yes' if i in mine else '',
                'decision_gw': gs['decision_gw'], 'results_through': LAST, 'squads_gw': gs['squads_gw'],
                'pulled': pulled, 'own_all': round(float(p['owned_pct'] or 0), 1),
                'proven_now': round(proven['own'].get(i, 0), 1) if proven else None,
                'proven_change': round(proven['chg'].get(i, 0), 1) if proven else None,
                'fixtures': (EASE.get((p['team'], LAST), '') + ': ' + OPP[(p['team'], LAST)]) if (p['team'], LAST) in OPP else ''}
        base['gap'] = round(base['proven_now'] - base['own_all'], 1) if proven else None
        r = NOW.get(i)
        if r is not None:
            g_ = L.shown_group(r['lad'], av)
            out = L.is_out(av)
            k = int(r['boxes'])
            d = int(r['boxes'] - r['boxes_prev']) if r['boxes_prev'] is not None else 0
            shown = L.split(g_, k)
            if out:
                why = 'Ruled out or a major doubt'
            elif shown == L.DASH:
                why = f'{k} of 6 boxes this week'
            elif g_ == 'Must have':
                why = (f"A Buy who costs £{r['price']:.1f}m" if r['price'] >= 6.5 else f"A Buy owned by {r['own_all']:.0f}% of managers") \
                    + f", next opponent not hard, boxes {r['last3']}"
            else:
                why = f"Boxes {r['last3']} in his last three weeks" + \
                    (f", was {r['lad_prev']}" if r['lad_prev'] is not None and r['lad_prev'] != g_ else '')
            if proven:
                mg = L.managers_label(r['boxes'], base['proven_now'], base['proven_change'], r['run6'], out)
            else:
                mg = 'Sell' if out else None
            base.update({'group': shown, 'group_original': g_,
                         'path': ' '.join(L.INITIAL.get(labat.get((i, g)), '·') for g in range(LAST - 4, LAST + 1)),
                         'boxes': k, 'boxes_text': f'{k} of 6', 'boxes_change': d, 'last3': r['last3'],
                         'boxes_3wk': int(r['boxes_3wk']), 'weeks_on_six': int(r['run6']), 'reason': why,
                         'p_buy': None, 'p_sell': None if g_ in ('Buy', 'Must have', 'Hold') else 0,
                         'managers_label': mg, 'pts_3': round(float(r['pts_3']), 1),
                         'missing': ', '.join(n for n in L.NAMES if not r['bx_' + n]) or 'None'})
            for q in by_id[i]:
                if q['g'] >= LAST - 6:
                    bx.append({'id': i, 'player': p['player'], 'gw': int(q['g']), 'boxes': int(q['boxes']),
                               'ticked': ', '.join(n for n in L.NAMES if q['bx_' + n]) or 'None',
                               'label': L.split(q['lad'], q['boxes']), 'label_original': q['lad'],
                               **({'provisional': True} if q['g'] == prov_gw else {})})
            vals = L.box_values(r)
            for o, (n, need) in enumerate(L.BOX[:6]):
                chk.append({'key': f'{i}-{o}', 'id': i, 'player': p['player'], 'order': o, 'box': n,
                            'needs': need[0].upper() + need[1:], 'value': vals[n], 'ticked': 'Yes' if r['bx_' + n] else 'No'})
        else:
            base.update({'group': L.DASH, 'group_original': 'N', 'path': '', 'boxes': 0, 'boxes_text': 'No recent games',
                         'boxes_change': 0, 'last3': '', 'boxes_3wk': 0, 'weeks_on_six': 0, 'p_buy': 0, 'p_sell': 0,
                         'reason': no_row_reason(EL[i], hist.get(i, []), LAST, gs, fix_teams),
                         'managers_label': '', 'pts_3': None, 'missing': ''})
        if base['group'] in ('Buy', 'Must have'):
            base['backed'] = ('Yes' if base['gap'] >= 5 else '') if proven else None
        else:
            base['backed'] = ''
        rows.append(base)
    rows.sort(key=lambda r: (L.ORDER.index(r['group']), -r['boxes_3wk'], -(r['pts_3'] or 0)))

    # --- the ladder as it stood after each earlier gameweek (time travel) and how each label went on to score
    counted = counted_gameweeks(b, gs)
    hist_rows = history_dataset(b, fx, hist, gs, A, labat, EASE, OPP, counted, entry, deep_data, fix_teams)
    gws_with_rows = sorted({r['g'] for r in A})
    gameweeks = [{'gw': g, 'decision_gw': g + 1 if g < LAST else gs['decision_gw'], 'provisional': g == prov_gw}
                 for g in gws_with_rows]

    # --- rules v5 (expected points): the level and position-tier labels on the same rows
    v5map = V5.compute(A, hist, fx, b, gs)
    for r in rows:
        r.update(V5.fields(v5map.get((r['id'], LAST)), r['avail'], current=True, no_row_reason=_no_row_reason(r)))
    for r in hist_rows:
        r.update(V5.fields(v5map.get((r['id'], r['gw'])), no_row_reason=_no_row_reason(r)))
    # --- the combined score (a choice beside the two above): six gameweeks ahead, blanks and doubles counted
    cmap = COMBINED.compute(hist, fx, b, gs, inp.get('past'))
    for r in rows:
        r['combined'] = COMBINED.fields(cmap.get((r['id'], LAST)), r['avail'], current=True, no_row_reason=_no_row_reason(r))
    for r in hist_rows:
        r['combined'] = COMBINED.fields(cmap.get((r['id'], r['gw'])), no_row_reason=_no_row_reason(r))
    scores = label_scores(hist_rows, gs['confirmed_through'])
    scores['v5'] = label_scores(hist_rows, gs['confirmed_through'], key='group_v5')                 # v5.4, the app's rules
    scores['combined'] = label_scores([dict(r, _c=r['combined']['group']) for r in hist_rows], gs['confirmed_through'], key='_c')
    scores['v5_frozen'] = label_scores(hist_rows, gs['confirmed_through'], key='group_v5_frozen')
    elite_out = ELITE.compute(inp.get('elite'), b, hist, gs, rows)       # the top 0.1% (needs the collector's aggregate)
    gw_rows = gw_dataset(b, fx, hist, gs)
    myteam_rows, myteam_note = myteam_dataset(b, fx, gs, entry, P, hist)
    mygw_rows = season_track(b, entry.get('history'), prov_gw) if entry.get('history') else []
    chips = [{'gw': c.get('event'), 'name': c.get('name')} for c in (entry.get('history') or {}).get('chips') or [] if isinstance(c, dict)]
    before = {(r['id'], r['gw'] + 1): r['combined'].get('next') for r in hist_rows}       # what the combined score said before each gameweek
    points_from = season_points(b, entry.get('history'), entry.get('picks_by_gw'), hist, [r['gw'] for r in mygw_rows],
                                lambda i, g: before.get((i, g)))

    reasons = {k: v for k, v in UNAVAILABLE.items()
               if not (proven and k.split('.')[1] in ('proven_now', 'proven_change', 'gap', 'backed', 'managers_label'))}
    if not myteam_rows:                                   # no squad: say why instead of showing nothing silently
        why_not = entry.get('notice') or myteam_note or 'your squad could not be read'
        reasons['myteam'] = why_not
        reasons['players.yours'] = why_not
    if not mygw_rows:
        reasons['mygw'] = entry.get('notice') or entry.get('error') or 'no finished gameweek for your team yet'
    for k in MYGW_STUDY_FIELDS:
        reasons['mygw.' + k] = ("From the research's random sample of active managers (saved study); the app shows the "
                                "saved values for the gameweeks the study covers.")
    unavailable = sorted(k for k in reasons if '.' in k)
    src = (f"Live from fantasy.premierleague.com, results through gameweek {LAST}, " +
           (f"labels for gameweek {gs['decision_gw']}" if gs['decision_gw'] is not None else 'season finished (no deadlines left)'))
    meta = [{'label': 'Source', 'value': src}, {'label': 'Pulled', 'value': pulled}]
    return {
        'source': 'live',
        'datasets': {
            'players': {'rows': rows, 'meta': meta},
            'boxes': {'rows': bx, 'meta': meta},
            'checklist': {'rows': chk, 'meta': meta},
            'gw': {'rows': gw_rows, 'meta': meta},
            'myteam': {'rows': myteam_rows, 'meta': meta + ([{'label': 'Note', 'value': myteam_note}] if myteam_note else [])},
            'mygw': {'rows': mygw_rows, 'meta': meta},
            'history': {'rows': hist_rows, 'meta': meta + [{'label': 'Note', 'value': HISTORY_NOTE}]},
            'elite_history': {'rows': elite_out['history'], 'meta': meta + [{'label': 'Note', 'value': ELITE_NOTE}]},
        },
        'elite_meta': elite_out['meta'],
        'elite_squad_template': elite_out['template'],
        'gameweeks': gameweeks,
        'label_scores_live': scores,
        'result_version': RESULT_VERSION,
        'default_model': V5.DEFAULT_MODEL,
        'models': V5.models() + [COMBINED.model_block(hist_rows, gs, b)],
        'forward_test': V5.forward_test(hist_rows, gs),
        'bank': _money((last_entry_event(entry) or {}).get('bank')),
        'squad_value': _money((last_entry_event(entry) or {}).get('value')),
        'free_transfers': free_transfers(entry.get('history')),
        'season_points': points_from,
        'saved': config.saved_datasets(),
        'unavailable_fields': unavailable,
        'unavailable_reasons': {k: reasons[k] for k in sorted(reasons)},
        'season': gs['season'], 'season_over': gs['season_over'],
        'results_provisional': gs.get('results_provisional', False), 'results_note': gs.get('results_note'),
        'in_play': gs.get('in_play_info'), 'bonus_check': bonus_check, 'chips': chips,
        'decision_gw': gs['decision_gw'], 'results_through': LAST, 'squads_gw': gs['squads_gw'], 'pulled': pulled,
        'zero_minutes_rule': zero_rule,
        'proven': ({'squads_gw': gs['squads_gw'], 'panel': deep_data.get('proven_panel'), 'managers': deep_data.get('proven_n')}
                   if proven else None),
        'counts': {'players': len(rows), 'boxes': len(bx), 'checklist': len(chk), 'gw': len(gw_rows), 'myteam': len(myteam_rows),
                   'mygw': len(mygw_rows), 'history': len(hist_rows), 'elite_history': len(elite_out['history']),
                   'indicator_rows': len(A)},
        '_A': A,                                       # internal, dropped before persisting
    }


def _zero_minutes_rule(deep_data, LAST):
    """adopt.py keeps a player-gameweek whose last three games had no minutes only if 3%+ of its 700-manager
    panel owned him that week.  Exact when the panel's squads for that gameweek are cached (deep refresh);
    otherwise a proxy on ownership among all managers (history 'selected' / 11.3m), see PROXY_ALL_OWN_PCT."""
    own = (deep_data or {}).get('adopt_own') or {}

    def keep(i, g, hg):
        o = own.get(g)
        if o is not None:
            return not (o['own'].get(i, 0) / o['n'] < 0.03)      # ORIGINAL: owns[g][i] / nO[g] < 0.03 -> dropped
        return 100 * hg['selected'] / OWN_DENOM >= PROXY_ALL_OWN_PCT
    exact = sorted(g for g in own if 3 <= g <= LAST)
    proxy = [g for g in range(3, LAST + 1) if g not in own]
    return keep, {'exact_gws': exact, 'proxy_gws': proxy,
                  'proxy': f'owned by {PROXY_ALL_OWN_PCT:g}%+ of all managers' if proxy else None}


# Calibrated on 2026-27 GW3-11 against the exact panel rule: of 683 zero-minute player-gameweeks the panel kept 2
# (28.6% and 34.2% of all managers owned them); the highest one it dropped was owned by 5.8%.  Every threshold
# between those agrees on all 683; 10% sits in the middle of the gap.
PROXY_ALL_OWN_PCT = 10.0


def no_row_reason(e, hl, LAST, gs, fix_teams):
    """Why a player who has played has no indicator row for gameweek LAST (the 'No recent games' rows).
    ORIGINAL rule kept: a row needs history in rounds LAST-2..LAST and a round LAST+1.  When the only missing rounds
    are ones in which his team had no fixture (blank gameweek), or the season is over, say so instead of the
    original 'Has not played enough lately to score'."""
    if gs['season_over'] and gs['next_round_open']:
        return 'Season finished: there is no next gameweek to label'
    h = {m['round'] for m in hl}
    t = e['team']
    missing = []
    for r in (LAST - 2, LAST - 1, LAST, LAST + 1):
        if r in h or (r == LAST + 1 and gs['next_round_open'] and t in fix_teams.get(r, ())):
            continue
        missing.append(r)
    blanks = [r for r in missing if t not in fix_teams.get(r, ())]
    if missing and blanks == missing:
        verb = 'has' if all(r > LAST for r in blanks) else 'had'
        return f"No label this week: his team {verb} no fixture in " + ' and '.join(f'GW {r}' for r in blanks)
    return 'No recent games'


def fixture_ease(b, fxs, LAST, decision_gw):
    """all_players.py EASE/OPP: the next opponent after each gameweek, rated by goals conceded per game so far."""
    tid = {t['id']: t['short_name'] for t in b['teams']}
    srt = sorted(fxs, key=lambda f: f.get('kickoff_time') or '')
    EASE, OPP = {}, {}
    for g in range(3, LAST + 1):
        cc = {}
        for f in fxs:
            if done_fixture(f) and f.get('event') and f['event'] <= g:
                cc.setdefault(f['team_h'], []).append(f['team_a_score'])
                cc.setdefault(f['team_a'], []).append(f['team_h_score'])
        c = {t: sum(v) / len(v) for t, v in cc.items()}
        ev = decision_gw if g == LAST else g + 1        # ORIGINAL: g + 2 for g == LAST while a gameweek is in play
        o = {}
        for f in srt:
            if ev is not None and f.get('event') == ev:
                o.setdefault(f['team_h'], (f['team_a'], 'H'))
                o.setdefault(f['team_a'], (f['team_h'], 'A'))
        if not c:
            continue
        lo, hi = L.np_quantile(c.values(), 1 / 3), L.np_quantile(c.values(), 2 / 3)
        for t, (op, ha) in o.items():
            if op not in c:
                continue
            EASE[(tid[t], g)] = 'Easy' if c[op] >= hi else 'Hard' if c[op] <= lo else 'Medium'
            OPP[(tid[t], g)] = f'{tid[op]} ({ha})'
    return EASE, OPP


def players_universe(b, fx, hist, gs):
    """The subset of build.py's players.json that all_players.py reads: who has played, and their current
    price, availability, ownership, total and next opponent.  Order = bootstrap order (as build.py)."""
    done = counted_gameweeks(b, gs)
    team = {t['id']: t['short_name'] for t in b['teams']}
    pos = {t['id']: t['singular_name_short'] for t in b['element_types']}
    nxt = {}
    NEXT = gs['decision_gw']
    if NEXT is not None:
        ups = [f for f in fx if f.get('event') and f['event'] >= NEXT and not f.get('started')]
        for f in sorted(ups, key=lambda f: f.get('kickoff_time') or ''):
            nxt.setdefault(f['team_h'], (f['team_a'], 'H', f['event']))
            nxt.setdefault(f['team_a'], (f['team_h'], 'A', f['event']))
    P = {}
    for e in b['elements']:
        if (e.get('minutes') or 0) <= 0 or e['id'] not in hist:
            continue
        played = [m for m in hist[e['id']] if m['round'] in done and m['minutes'] > 0]
        if not played:
            continue
        no, nv, _ = nxt.get(e['team'], (None, None, None))
        cop = e.get('chance_of_playing_next_round')
        P[e['id']] = {'player': e['web_name'], 'team': team[e['team']], 'pos': pos[e['element_type']],
                      'price': e['now_cost'] / 10, 'total': sum(m['total_points'] for m in played),
                      'owned_pct': float(e['selected_by_percent']),
                      'avail': '' if e['status'] == 'a' else ('Out' if not cop else f'{cop}%'),
                      'next': f'{team[no]} ({nv})' if no else ''}
    return P


def _season_table(fixt):
    """build.py season(): league rank by points per game (then goal difference) and team form before each match."""
    pts, gd, pl, log = {}, {}, {}, {}
    for f in sorted(fixt, key=lambda f: f[1]):
        i, k, h, a, hs, as_ = f
        ph, pa = (3, 0) if hs > as_ else (0, 3) if hs < as_ else (1, 1)
        for t, p, g in ((h, ph, hs - as_), (a, pa, as_ - hs)):
            pts[t] = pts.get(t, 0) + p
            gd[t] = gd.get(t, 0) + g
            pl[t] = pl.get(t, 0) + 1
            log.setdefault(t, []).append((i, p))
    order = sorted(pl, key=lambda t: (-pts[t] / pl[t], -gd[t]))
    rank = {t: n + 1 for n, t in enumerate(order)}
    before = {}
    for t, lg in log.items():
        for n, (i, p) in enumerate(lg):
            before[(i, t)] = sum(q for _, q in lg[n - 4:n]) if n >= 4 else None
    return rank, before


def _r1(x):
    return None if x is None else round(x + 1e-9, 1)


ELITE_NOTE = ('One row per gameweek and player the top 0.1% held (that week or the week before): elite = {tier: {own, '
              'own_prev, change, start, capt, in, out, weeks_core, first_core_gw, peak_own}} in percent of the tier\'s squads '
              '(change in points; in/out = managers without a chip that week). Labels only for gameweeks with 95%+ of the '
              'panel\'s squads (labelled: true). See elite_meta.')


def start_elite_sync(cfg, vdir, season):
    """A daemon thread copying the elite aggregate from the collector machine (elite.sync never raises)."""
    t = threading.Thread(target=ELITE.sync, args=(cfg, vdir, season), name='elite-sync', daemon=True)
    t.start()
    return t


HISTORY_NOTE = ('One row per player and earlier gameweek g: the ladder as it stood after gameweek g, computed only from data '
                'known then (price going into g+1, ownership at g, opponent in g+1).  avail, p_buy and p_sell are null and the '
                'ruled-out override is not applied.  pts_next (his points in gameweek g+1) and pts_next3 (g+1..g+3) are hindsight.')
LABEL_SCORES_FROM = 6       # as the research's this-season replay: the ladder needs a few weeks of history first


def _money(v):
    return round(v / 10, 1) if isinstance(v, int) and not isinstance(v, bool) else None


def last_entry_event(entry):
    cur = ((entry or {}).get('history') or {}).get('current') or []
    return cur[-1] if cur and isinstance(cur[-1], dict) else None


def squad_ids_as_of(entry, g):
    """The user's squad as it stood after gameweek g: the picks of the last gameweek <= g that was not a Free Hit."""
    hist, by_gw = (entry or {}).get('history'), (entry or {}).get('picks_by_gw') or {}
    if not hist:
        return set()
    base = myteam_base(hist, g + 1)
    p = by_gw.get(base) if base is not None else None
    return {x['element'] for x in p['picks']} if isinstance(p, dict) and isinstance(p.get('picks'), list) else set()


def history_dataset(b, fx, hist, gs, A, labat, EASE, OPP, counted, entry, deep_data, fix_teams):
    """players-shaped rows for every earlier gameweek g (g < results_through) and every player who had played by then,
    using only what was known after gameweek g.  No ruled-out override (availability then is not known); hindsight only
    in pts_next / pts_next3."""
    LAST = gs['results_through']
    team = {t['id']: t['short_name'] for t in b['teams']}
    pos = {t['id']: t['singular_name_short'] for t in b['element_types']}
    Arow = {(r['id'], r['g']): r for r in A}
    proven_at = (deep_data or {}).get('proven_by_gw') or {}
    hgs = {'season_over': False, 'next_round_open': False}
    out = []
    for g in sorted({r['g'] for r in A if r['g'] < LAST}):
        mine_g = squad_ids_as_of(entry, g)
        prov = proven_at.get(g)
        for e in b['elements']:
            i = e['id']
            hl = hist.get(i)
            if not hl or (e.get('minutes') or 0) <= 0:
                continue
            upto = [m for m in hl if m['round'] in counted and m['round'] <= g]
            if not any(m['minutes'] > 0 for m in upto):
                continue                                   # not in the ladder's list yet at gameweek g
            h = by_round(hl)
            r = Arow.get((i, g))
            short = team[e['team']]
            own = r['own_all'] if r else (100 * h[g]['selected'] / OWN_DENOM if g in h else None)
            row = {'id': i, 'player': e['web_name'], 'team': short, 'pos': pos[e['element_type']],
                   'price': r['price'] if r else price_as_of(h, g, e.get('now_cost')),
                   'total_points': sum(m['total_points'] for m in upto if m['minutes'] > 0),
                   'next': OPP.get((short, g), ''), 'avail': None, 'yours': 'Yes' if i in mine_g else '',
                   'decision_gw': g + 1, 'results_through': g, 'squads_gw': g, 'pulled': None,
                   'own_all': round(own, 1) if own is not None else None,
                   'proven_now': round(prov['own'].get(i, 0), 1) if prov else None,
                   'proven_change': round(prov['chg'].get(i, 0), 1) if prov else None,
                   'fixtures': (EASE.get((short, g), '') + ': ' + OPP[(short, g)]) if (short, g) in OPP else ''}
            row['gap'] = round(row['proven_now'] - row['own_all'], 1) if prov and row['own_all'] is not None else None
            if r is not None:
                k = int(r['boxes'])
                shown = L.split(r['lad'], k)
                if shown == L.DASH:
                    why = f'{k} of 6 boxes this week'
                elif r['lad'] == 'Must have':
                    why = (f"A Buy who costs £{r['price']:.1f}m" if r['price'] >= 6.5 else f"A Buy owned by {r['own_all']:.0f}% of managers") \
                        + f", next opponent not hard, boxes {r['last3']}"
                else:
                    why = f"Boxes {r['last3']} in his last three weeks" + \
                        (f", was {r['lad_prev']}" if r['lad_prev'] is not None and r['lad_prev'] != r['lad'] else '')
                vals = L.box_values(r)
                row.update({'group': shown, 'group_original': r['lad'],
                            'path': ' '.join(L.INITIAL.get(labat.get((i, x)), '·') for x in range(g - 4, g + 1)),
                            'boxes': k, 'boxes_text': f'{k} of 6',
                            'boxes_change': int(r['boxes'] - r['boxes_prev']) if r['boxes_prev'] is not None else 0,
                            'last3': r['last3'], 'boxes_3wk': int(r['boxes_3wk']), 'weeks_on_six': int(r['run6']), 'reason': why,
                            'p_buy': None, 'p_sell': None,
                            'managers_label': L.managers_label(r['boxes'], row['proven_now'], row['proven_change'], r['run6']) if prov else None,
                            'pts_3': round(float(r['pts_3']), 1), 'missing': ', '.join(n for n in L.NAMES if not r['bx_' + n]) or 'None',
                            'checks': [{'box': n, 'needs': need[0].upper() + need[1:], 'value': vals[n], 'ticked': 'Yes' if r['bx_' + n] else 'No'}
                                       for n, need in L.BOX[:6]]})
            else:
                row.update({'group': L.DASH, 'group_original': 'N', 'path': '', 'boxes': 0, 'boxes_text': 'No recent games',
                            'boxes_change': 0, 'last3': '', 'boxes_3wk': 0, 'weeks_on_six': 0,
                            'reason': no_row_reason(e, hl, g, hgs, fix_teams), 'p_buy': None, 'p_sell': None,
                            'managers_label': None, 'pts_3': None, 'missing': '', 'checks': []})
            if row['group'] in ('Buy', 'Must have'):
                row['backed'] = ('Yes' if row['gap'] >= 5 else '') if row['gap'] is not None else None
            else:
                row['backed'] = ''
            nxt = [m for m in hl if m['round'] == g + 1]
            row['gw'] = g
            row['pts_next'] = sum(m['total_points'] for m in nxt) if nxt and g + 1 in counted else None
            row['pts_next3'] = (sum(m['total_points'] for m in hl if g + 1 <= m['round'] <= g + 3)
                                if all(x in counted for x in (g + 1, g + 2, g + 3)) else None)
            if gs.get('results_provisional') and LAST in (g + 1, g + 2, g + 3) and (row['pts_next'] is not None and g + 1 == LAST
                                                                                 or row['pts_next3'] is not None):
                row['provisional'] = True                  # its hindsight points include the provisional gameweek
            out.append(row)
    return out


def _no_row_reason(r):
    """v5 reason for a row without a v5 row: v1's sentence when v1 has no row either (no recent games)."""
    return r['reason'] if r.get('boxes_text') == 'No recent games' else 'No recent games'


def label_scores(hist_rows, confirmed, gw_from=LABEL_SCORES_FROM, key='group'):
    """How each label (with the N / '–' split) went on to score this season: history rows from gw_from whose next
    gameweek is finished (confirmed); points_next_game = mean pts_next; points_next_3 = mean pts_next3 over the rows whose
    three following gameweeks are all finished.  '–' includes players without a current row (no recent games)."""
    use = [r for r in hist_rows if r['gw'] >= gw_from and r['pts_next'] is not None and r['gw'] + 1 <= confirmed]
    by = {}
    for r in use:
        by.setdefault(r[key], []).append(r)
    rows = []
    for lab in L.ORDER:
        rs = by.get(lab)
        if not rs:
            continue
        n3 = [r['pts_next3'] for r in rs if r['pts_next3'] is not None and r['gw'] + 3 <= confirmed]   # all three finished
        rows.append({'label': lab, 'players': len({r['id'] for r in rs}), 'player_weeks': len(rs),
                     'points_next_game': round(sum(r['pts_next'] for r in rs) / len(rs), 2),
                     'points_next_3': round(sum(n3) / len(n3), 2) if n3 else None})
    return {'gw_from': min((r['gw'] for r in use), default=None), 'gw_to': max((r['gw'] for r in use), default=None), 'rows': rows}


def counted_gameweeks(b, gs):
    """Gameweeks whose results count: the finished ones, plus a provisionally complete gameweek."""
    out = {e['id'] for e in b['events'] if e.get('finished')}
    if gs and gs.get('results_provisional'):
        out.add(gs['results_through'])
    return out


def gw_dataset(b, fx, hist, gs=None):
    """build.py gw.json: one row per player match in the gameweeks that count.  Matches already played in the
    gameweek being played are included too, marked provisional (as are all matches of a provisionally complete one).
    The league table behind opp_tier/odds uses the counted gameweeks (as build.py: the current table for every row);
    team_form uses every played match before the row's match."""
    done = counted_gameweeks(b, gs)
    prov = gs['squads_gw'] if gs and gs.get('in_play') else None
    team = {t['id']: t['short_name'] for t in b['teams']}
    F = {f['id']: f for f in fx}
    rank, _ = _season_table([(f['id'], f['kickoff_time'], f['team_h'], f['team_a'], f['team_h_score'], f['team_a_score'])
                             for f in fx if f.get('event') in done and done_fixture(f)])
    _, before = _season_table([(f['id'], f['kickoff_time'], f['team_h'], f['team_a'], f['team_h_score'], f['team_a_score'])
                               for f in fx if f.get('event') and done_fixture(f)])

    def tier(r):
        return 'Top 6' if r <= 6 else 'Bottom 6' if r >= 15 else 'Mid-table'

    def odds(own, opp):
        return 'Underdog' if opp <= own - 3 else 'Favourite' if opp >= own + 3 else 'Even'

    def formb(p):
        return None if p is None else 'Good' if p >= 8 else 'Poor' if p <= 3 else 'Mixed'
    out = []
    for e in b['elements']:
        if (e.get('minutes') or 0) <= 0 or e['id'] not in hist:
            continue
        h = [m for m in hist[e['id']] if m['round'] in done or
             (m['round'] == prov and m.get('fixture') in F and done_fixture(F[m['fixture']]))]
        h.sort(key=lambda m: (m['round'], m['kickoff_time']))
        cum = 0
        recent = []
        for m in h:
            f = F.get(m['fixture'])
            if f is None:
                raise EngineError(f"fixture {m['fixture']} of player {e['id']} is missing from the fixtures list")
            own, opp = (f['team_h'], f['team_a']) if m['was_home'] else (f['team_a'], f['team_h'])
            on = m['minutes'] > 0
            cum += m['total_points']
            if on:
                recent.append(m['total_points'])
            row = {'id': e['id'], 'fixture': m['fixture'], 'round': m['round'], 'opp': team[m['opponent_team']],
                   'venue': 'H' if m['was_home'] else 'A', 'pts': m['total_points'], 'mins': m['minutes'], 'cum': cum,
                   'ma4': _r1(sum(recent[-4:]) / len(recent[-4:])) if on else None,
                   'opp_tier': tier(rank[opp]), 'odds': odds(rank[own], rank[opp]), 'team_form': formb(before.get((m['fixture'], own))) or ''}
            if m['round'] == prov:
                row['provisional'] = True
            out.append(row)
    return out


def bonus_from_bps(pairs):
    """FPL's bonus rule for one match, from [(element, bps)]: the three best BPS get 3, 2 and 1; tied players share the
    higher award and the following award is skipped (a tie for first gives 3, 3, 1; for second 3, 2, 2; for third
    3, 2, 1, 1; three level at the top all get 3)."""
    vals = sorted((v for _, v in pairs), reverse=True)
    out = {}
    for el, v in pairs:
        rank = 1 + sum(1 for w in vals if w > v)
        if rank <= 3:
            out[el] = 4 - rank
    return out


def provisional_bonus(fx, hist, gs):
    """Bonus in the gameweek being played.  FPL normally adds provisional bonus to a match as soon as it is
    finished_provisional (checked 29 Nov 2026: element-summary history, event/12/live stats and explain all carry it,
    and it equals bonus_from_bps in 10 of 10 GW12 matches), so nothing is added then.  A finished_provisional match
    whose bonus list is still empty gets its bonus from BPS: added to bonus and total_points of its history rows
    (marked provisional_bonus).  Returns (history, report or None)."""
    G = gs['squads_gw'] if gs.get('in_play') else None
    if G is None:
        return hist, None
    mine = [f for f in fx if f.get('event') == G and f.get('finished_provisional') and not f.get('finished')]
    report = {'gw': G, 'matches': len(mine), 'bonus_from_fpl': 0, 'fpl_matches_rule': 0, 'bonus_computed': 0}
    add = {}
    for f in mine:
        st = {s.get('identifier'): s for s in f.get('stats') or [] if isinstance(s, dict)}
        bps = [(x['element'], x['value']) for side in ('h', 'a') for x in (st.get('bps') or {}).get(side) or []]
        given = {x['element']: x['value'] for side in ('h', 'a') for x in (st.get('bonus') or {}).get(side) or []}
        rule = bonus_from_bps(bps) if bps else {}
        if given:
            report['bonus_from_fpl'] += 1
            report['fpl_matches_rule'] += int(given == rule)
        elif rule:
            report['bonus_computed'] += 1
            for el, bn in rule.items():
                add[(f['id'], el)] = bn
    if not add:
        return hist, report
    out = {}
    for i, rows in hist.items():
        new = []
        for m in rows:
            bn = add.get((m.get('fixture'), i))
            if bn and m.get('round') == G and not m.get('bonus'):
                m = dict(m, bonus=bn, total_points=m['total_points'] + bn, provisional_bonus=bn)
            new.append(m)
        out[i] = new
    return out, report


def myteam_dataset(b, fx, gs, entry, P, matches=None):
    """The user's own squad (see squad_rows), with what FPL pays for each player when the transfer list is known."""
    if not entry or entry.get('notice'):
        return [], (entry or {}).get('notice') or 'your squad could not be read'
    if entry.get('error') or not entry.get('picks'):
        return [], entry.get('error') or 'your squad could not be read'
    rows, _ = squad_rows(b, fx, gs, entry['picks'])
    sell = selling_prices(b, entry.get('history'), entry['picks'], entry.get('transfers'), matches)
    for r in rows:
        if r['id'] in sell:
            r['sell_price'] = sell[r['id']] / 10
    before = f" before gameweek {gs['decision_gw']}" if gs['decision_gw'] is not None else ''
    note = (f"Squad = your picks for gameweek {entry['base']} (the last one without a Free Hit{before}). "
            "Order = your pick order. Role and expected points need the forecast model and are empty in live mode.")
    return rows, note


# ------------------------------------------------------------------ refresh + persistence
def load_live(vdir=None):
    """The newest live result on disk (var/seasons/<season>/live.json, latest season first), or None."""
    for season, path in config.live_files(vdir):
        try:
            with open(path, encoding='utf-8') as fh:
                d = json.load(fh)
        except (OSError, ValueError):
            continue
        if isinstance(d, dict) and d.get('source') == 'live':
            d.setdefault('season', season)
            return d
    return None


def refresh(cfg=None, deep_fetch=False, cancel_event=None, progress=None, vdir=None, client=None, hub_sync=False):
    """Fetch, compute and persist.  Returns the persisted result.  Raises Cancelled, ApiError, NotCached or
    EngineError (any other failure is wrapped into an EngineError with a readable message, cause attached);
    on any failure the season's live.json is left as it was.  hub_sync: copy the elite aggregate from the collector
    machine first (the app server's refreshes do; tests and the validator do not)."""
    cfg = cfg or config.load_config(vdir)
    config.migrate_legacy(vdir, log=lambda m: print(m, file=sys.stderr, flush=True))
    t0 = time.time()
    cl = client or FplClient(None, max_concurrency=cfg['max_concurrency'], timeout=cfg['request_timeout_s'],
                             min_interval=cfg['min_request_interval_s'], cancel_event=cancel_event)
    try:
        inp = fetch_inputs(cl, cfg, progress, deep_mode='fetch' if deep_fetch else 'cache', vdir=vdir,
                           elite_sync=(lambda season: start_elite_sync(cfg, vdir, season)) if hub_sync else None)
        if progress:
            progress('computing labels', 0, 1)
        res = compute(inp, fetched_at=time.time())
        res.pop('_A', None)
        res['fetched_at'] = _now_iso()
        res['schedule'] = schedule_hints(inp['gs'], inp['fixtures'])
        res['state_key'] = inp['gs']['state_key']
        res['refresh'] = {'seconds': round(time.time() - t0, 1), 'deep': bool(deep_fetch), **dict(cl.stats)}
        try:
            res['deep_plan'] = deep.plan(cl, inp['gs'], vdir)   # what a deep refresh would still have to fetch now
        except (OSError, ValueError, KeyError) as ex:
            res['deep_plan'] = {'error': str(ex)}
        try:                                                    # imported squads: never fail the main refresh
            res['squads_refresh'] = squads.refresh_stored(cl, inp['gs'], inp['bootstrap'], inp['fixtures'], cfg, vdir, progress)
        except Exception as ex:                                 # includes Cancelled: the main result is kept
            res['squads_refresh'] = {'error': f'{type(ex).__name__}: {ex}'}
    except (Cancelled, ApiError, NotCached, EngineError):
        raise
    except Exception as ex:                                     # a shape we did not foresee, a bug: never escape raw
        raise EngineError(f'the live data could not be computed ({type(ex).__name__}: {ex})') from ex
    target = config.paths(vdir, inp['gs']['season'])['live']
    try:
        config.write_json_atomic(target, res)
    except (OSError, ValueError, TypeError) as ex:
        raise EngineError(f'could not save {target} ({type(ex).__name__}: {ex})') from ex
    return res


def needs_refresh(live, cfg, now=None):
    """Launch rule: refresh if there is no live result, it was made by an older version of the app (RESULT_VERSION),
    it is older than stale_after_minutes, or a deadline or the estimated end of the gameweek being played has passed
    since it was fetched (a newer gameweek may have finished)."""
    if not live or not live.get('fetched_at'):
        return True, 'no live data yet'
    now = now or _dt.datetime.now(_dt.timezone.utc)
    try:
        fetched = _parse_iso(live['fetched_at'])
    except (TypeError, ValueError):
        return True, 'unreadable fetch time'
    if (live.get('result_version') or 1) < RESULT_VERSION:
        return True, 'the saved data was made by an older version of the app'
    age_min = (now - fetched).total_seconds() / 60
    if age_min > cfg['stale_after_minutes']:
        return True, f'live data is {age_min:.0f} minutes old'
    if age_min > PROVISIONAL_RECHECK_MINUTES and (live.get('results_provisional') or live.get('in_play')):
        return True, ('the results were provisional' if live.get('results_provisional') else 'a gameweek was being played') + \
            f' {age_min:.0f} minutes ago'
    sch = live.get('schedule') or {}
    for k, why in (('next_deadline', 'a deadline has passed'), ('squads_gw_end_estimate', 'the gameweek being played has probably finished')):
        v = sch.get(k)
        try:
            if v and fetched < _parse_iso(v) <= now:
                return True, why
        except (TypeError, ValueError):
            continue
    return False, f'live data is {age_min:.0f} minutes old'


# ------------------------------------------------------------------ CLI
def _cli_progress():
    last = {'t': 0, 'step': None}

    def cb(step, done, total):
        now = time.time()
        if step != last['step'] or done == total or now - last['t'] > 2:
            print(f'  {step}: {done}/{total}', file=sys.stderr, flush=True)
            last.update(t=now, step=step)
    return cb


def main(argv=None):
    import argparse
    import traceback
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument('--refresh', action='store_true', help="fetch from the FPL API, recompute and write the season's live.json")
    g.add_argument('--validate', action='store_true', help='compare a recompute with the saved snapshot')
    g.add_argument('--plan-deep', action='store_true', help='count the requests a deep refresh would make now')
    g.add_argument('--elite', action='store_true', help="print a summary of the elite panel (the local copy of the "
                   "collector's aggregate, on cached FPL data)")
    ap.add_argument('--sync', action='store_true', help='with --refresh or --elite: first copy the elite aggregate from the '
                    'collector machine (read only, fixed ssh options)')
    ap.add_argument('--deep', action='store_true', help='with --refresh: also fetch manager squads (proven managers, zero-minutes panel)')
    ap.add_argument('--snapshot', help='with --validate: folder holding the saved data (data/all/*.json, data/gw.json, data/myteam.json)')
    ap.add_argument('--offline', action='store_true', help='with --validate: use cached API answers only')
    a, rest = ap.parse_known_args(argv)
    cfg = config.load_config()
    config.migrate_legacy(log=lambda m: print(m, file=sys.stderr, flush=True))
    if a.refresh:
        cancel = threading.Event()
        try:
            res = refresh(cfg, deep_fetch=a.deep, cancel_event=cancel, progress=_cli_progress(), hub_sync=a.sync)
        except KeyboardInterrupt:
            cancel.set()
            print('cancelled; live data unchanged', file=sys.stderr)
            return 130
        except Exception as ex:                       # Cancelled, ApiError, NotCached, EngineError and anything else
            if ex.__cause__ is not None:
                traceback.print_exception(ex.__cause__, file=sys.stderr)
            print(f'refresh failed: {ex}; live data unchanged', file=sys.stderr)
            return 1
        r = res['refresh']
        print(json.dumps({'season': res['season'], 'season_over': res['season_over'], 'decision_gw': res['decision_gw'],
                          'results_through': res['results_through'], 'squads_gw': res['squads_gw'], 'pulled': res['pulled'],
                          'counts': res['counts'], 'zero_minutes_rule': res['zero_minutes_rule'], 'proven': res['proven'],
                          'refresh': r}, indent=1))
        return 0
    if a.elite:
        try:
            inp = fetch_inputs(FplClient(None, cache_only=True, allow_stale=True), cfg, deep_mode='cache',
                               elite_sync=(lambda season: start_elite_sync(cfg, None, season)) if a.sync else None)
        except (ApiError, NotCached, EngineError, ValueError) as ex:
            print(f'cannot read the cached FPL data ({ex}); run --refresh first', file=sys.stderr)
            return 1
        res = compute(inp)
        print(ELITE.summary_text(res['datasets']['players']['rows'], res['elite_meta']))
        return 0
    if a.plan_deep:
        p = config.paths()
        cl = FplClient(None, max_concurrency=cfg['max_concurrency'])
        try:
            b = cl.get('bootstrap-static/', max_age=SHORT_MAX_AGE, attempts=3, cache_dir=p['current_cache'])
            cl.cache_dir = config.paths(None, config.season_of(b))['cache']
            gs = gameweek_state(b, cl.get('fixtures/', max_age=SHORT_MAX_AGE, attempts=3))
        except (ApiError, EngineError, ValueError) as ex:
            print(f'could not read the gameweek state: {ex}', file=sys.stderr)
            return 1
        print(json.dumps(deep.plan(cl, gs), indent=1))
        return 0
    if a.validate:
        here = os.path.dirname(os.path.abspath(__file__))
        sys.path.insert(0, os.path.join(os.path.dirname(here), 'tests', 'engine'))
        import validate_against_snapshot as v
        args = rest + (['--snapshot', a.snapshot] if a.snapshot else []) + (['--offline'] if a.offline else [])
        return v.main(args)
    return 2


if __name__ == '__main__':
    sys.exit(main())

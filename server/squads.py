"""Squads: the user's own FPL team and imported teams of other managers, analysed the same way.

An imported team comes from a pasted link or number.  The text is reduced to a team id by a strict pattern and is
never fetched itself: every request is built from the validated integer against the fixed FPL API base
(entry/<id>/ for names, rank, bank and value; entry/<id>/history/ for the season track and chips; the picks of the
squad gameweek, chosen by the same rule as the user's own team).  About 3 requests per team.

Imported teams are stored per season in var/seasons/<season>/squads/<id>.json (atomic writes).  At most MAX_SQUADS
are kept: importing one more is refused with a readable error (nothing is evicted silently).  A normal refresh
re-fetches the stored teams whose squads or decision gameweek has changed since they were fetched, and rebuilds the
others from their stored answers with the fresh prices and fixtures (no requests); one team failing never fails the
refresh.
"""
import datetime as _dt
import json
import os
import re
import threading

import config
from fpl_api import ApiError, Cancelled, FplClient

MAX_SQUADS = 30
MAX_ENTRY_ID = 10 ** 9
SHORT_MAX_AGE = 300
MYGW_STUDY_FIELDS = ('active_median', 'active_top10', 'cum_active_median', 'cum_active_top10', 'active_sample')
SQUAD_UNAVAILABLE = (['myteam.role', 'myteam.xp_next', 'myteam.xp_3', 'myteam.xp_5', 'myteam.xp_rank', 'myteam.xp_pos_rank'] +
                     ['mygw.' + k for k in MYGW_STUDY_FIELDS])

_BARE = re.compile(r'[0-9]{1,10}', re.ASCII)
_LINK = re.compile(r'(?:(?:https?://)?(?:www\.)?fantasy\.premierleague\.com/|/)?'   # optional site, or a leading /
                   r'entry/([0-9]{1,10})'                                              # the team id
                   r'(?:/[A-Za-z0-9_/-]*)?'                                            # /event/12, /history, /
                   r'(?:\?[^\s#]*)?(?:#\S*)?', re.ASCII | re.IGNORECASE)               # query, fragment
_FILE = re.compile(r'([0-9]{1,10})\.json', re.ASCII)
BAD_LINK = ('Paste a link to an FPL team, for example https://fantasy.premierleague.com/entry/123456/event/12, '
            'or just the team number.')


def parse_entry_link(text):
    """The team id in a pasted FPL link or number, or None.  Accepted: '123456', 'entry/123456', '/entry/123456/history',
    'fantasy.premierleague.com/entry/123456/event/12' with or without http(s)://, www., a trailing path, query or
    fragment.  Anything else (other hosts, user info, non-ASCII digits, ids <= 0 or > 10^9) gives None."""
    if not isinstance(text, str) or len(text) > 500:
        return None
    t = text.strip()
    m = _BARE.fullmatch(t)
    if m:
        n = int(m.group(0))
    else:
        m = _LINK.fullmatch(t)
        if not m:
            return None
        n = int(m.group(1))
    return n if 0 < n <= MAX_ENTRY_ID else None


class SquadError(Exception):
    """A readable problem with an HTTP status for the API."""

    def __init__(self, status, message):
        super().__init__(message)
        self.status, self.message = status, message


def _now_iso():
    return _dt.datetime.now(_dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


# ------------------------------------------------------------------ rules shared with the user's own team
def myteam_base(hist, decision_gw):
    """myteam.py: the squad is the picks of the last gameweek played without a Free Hit before the decision gameweek."""
    fh = {c.get('event') for c in hist.get('chips') or [] if c.get('name') == 'freehit'}
    lim = decision_gw if decision_gw is not None else 10 ** 6
    evs = [h['event'] for h in hist.get('current') or [] if h['event'] not in fh and h['event'] < lim]
    return max(evs) if evs else None


MAX_FREE_TRANSFERS = 5


def free_transfers(hist):
    """Free transfers in hand for the next gameweek, counted from the team's own weeks: none before its first gameweek,
    then one a week, saved up to five.  A Wildcard or Free Hit week uses none and adds none.  None without weeks."""
    chips = {c.get('event'): c.get('name') for c in (hist or {}).get('chips') or [] if isinstance(c, dict)}
    n = None
    for h in (hist or {}).get('current') or []:
        if not isinstance(h, dict) or 'event' not in h:
            continue
        if n is None:                                   # the squad picked before the first deadline costs no transfers
            n = 1
        elif chips.get(h['event']) not in ('wildcard', 'freehit'):
            n = min(MAX_FREE_TRANSFERS, max(0, n - (h.get('event_transfers') or 0)) + 1)
    return n


def selling_prices(b, hist, picks, transfers, matches=None):
    """What FPL pays for each player of the squad, in tenths: the price he was bought at plus half of any rise since
    (rounded down), or today's price when it has not risen.  Bought at: his last transfer in (a Free Hit week's do not
    last), else the price in the team's first gameweek (matches: {player: his matches}), else the price he started the
    season with.  {} without the transfer list."""
    if not isinstance(transfers, list) or not isinstance((picks or {}).get('picks'), list):
        return {}
    first = next((h['event'] for h in (hist or {}).get('current') or [] if isinstance(h, dict) and 'event' in h), None)
    free_hits, bought = _free_hits(hist or {}), {}
    for t in sorted((t for t in transfers if isinstance(t, dict)), key=lambda t: str(t.get('time') or '')):
        if t.get('event') not in free_hits and isinstance(t.get('element_in_cost'), int):
            bought[t.get('element_in')] = t['element_in_cost']
    out, el = {}, {e['id']: e for e in b['elements']}
    for x in picks['picks']:
        e = el.get(x.get('element'))
        if e is None:
            continue
        now = e['now_cost']
        start = next((m['value'] for m in (matches or {}).get(e['id']) or [] if m.get('round') == first and isinstance(m.get('value'), int)), None)
        paid = bought.get(e['id'], start if start is not None else now - (e.get('cost_change_start') or 0))
        out[e['id']] = paid + (now - paid) // 2 if now > paid else now
    return out


def season_points(b, hist, picks_by_gw, matches, gws, score=None):
    """Where a team's points came from over the gameweeks gws, or None without its squads:
    players: per player the points he gave the team (captain's extra included) and how often he counted;
    captains: per gameweek the captain, the best score among those who counted, and the player the app would have picked
    (score(player, gameweek) = his expected points before that gameweek, None when not known).
    FPL's multipliers are the ones after automatic substitutions (0 on the bench, 2 or 3 for the captain), so a
    gameweek's points are the sum of points times multiplier; exact says whether that matched FPL's total every week."""
    el = {e['id']: e for e in b['elements']}
    team = {t['id']: t['short_name'] for t in b['teams']}
    pos = {t['id']: t['singular_name_short'] for t in b['element_types']}
    total = {c['event']: c.get('points') for c in (hist or {}).get('current') or [] if isinstance(c, dict) and 'event' in c}
    pts = {}
    for i in {x.get('element') for p in (picks_by_gw or {}).values() for x in (p or {}).get('picks') or []}:
        for m in (matches or {}).get(i) or []:             # both matches of a double gameweek count
            pts[(i, m['round'])] = pts.get((i, m['round']), 0) + (m.get('total_points') or 0)
    players, captains, exact, used = {}, [], True, []
    for g in gws:
        picks = [x for x in ((picks_by_gw or {}).get(g) or {}).get('picks') or [] if x.get('element') in el]
        if not picks:
            continue
        used.append(g)
        got = 0
        for x in picks:
            i, k, v = x['element'], x.get('multiplier') or 0, pts.get((x['element'], g), 0)
            r = players.setdefault(i, {'id': i, 'player': el[i]['web_name'], 'team': team[el[i]['team']], 'pos': pos[el[i]['element_type']],
                                       'points': 0, 'captain_points': 0, 'captain': 0, 'counted': 0, 'weeks': 0, 'bench_points': 0})
            r['weeks'] += 1
            r['points'] += k * v
            got += k * v
            if k:
                r['counted'] += 1
            else:
                r['bench_points'] += v
            if k > 1:
                r['captain'] += 1
                r['captain_points'] += (k - 1) * v
        exact = exact and got == total.get(g)
        cap = next((x for x in picks if (x.get('multiplier') or 0) > 1), None) or next((x for x in picks if x.get('is_captain')), None)
        counted = [x['element'] for x in picks if x.get('multiplier')]
        if cap is None or not counted:
            continue

        def who(i):
            return {'id': i, 'player': el[i]['web_name'], 'points': pts.get((i, g), 0)}
        rated = [(score(i, g), i) for i in counted] if score else []
        rated = [(v, i) for v, i in rated if v is not None]
        captains.append({'gw': g, 'extra': max((cap.get('multiplier') or 0) - 1, 0), 'captain': who(cap['element']),
                         'best': who(max(counted, key=lambda i: (pts.get((i, g), 0), i == cap['element'], -i))),
                         'app': who(max(rated, key=lambda t: (t[0], t[1] == cap['element'], -t[1]))[1]) if rated else None})
    if not used:
        return None
    return {'gws': used, 'exact': exact, 'captains': captains,
            'players': sorted(players.values(), key=lambda r: (-r['points'], -r['counted'], r['player']))}


def picks_max_age(gs, gw):
    """Squads are fixed once their deadline has passed (gameweek <= squads_gw): cache them for the season.
    A later gameweek's picks (deadline still ahead) may change, so they only get a short cache life."""
    return None if gw is not None and gw <= gs['squads_gw'] else SHORT_MAX_AGE


def squad_rows(b, fx, gs, picks):
    """myteam.py rows without the model for any FPL squad (a picks answer): who is in it, price, next match,
    availability, in pick order; plus what the picks say for that gameweek (captain, vice-captain, multiplier, bench).
    Players missing from the players dataset (no minutes yet) still get a row from bootstrap.
    Returns (rows, number of picked players bootstrap does not know)."""
    EL = {e['id']: e for e in b['elements']}
    team = {t['id']: t['short_name'] for t in b['teams']}
    pos = {t['id']: t['singular_name_short'] for t in b['element_types']}
    nxt = {}
    if gs['decision_gw'] is not None:
        for f in sorted((f for f in fx if f.get('event') and f['event'] >= gs['decision_gw'] and not f.get('started')),
                        key=lambda f: f.get('kickoff_time') or ''):
            nxt.setdefault(f['team_h'], (f['team_a'], 'H'))
            nxt.setdefault(f['team_a'], (f['team_h'], 'A'))
    rows, unknown = [], 0
    for x in sorted((picks or {}).get('picks') or [], key=lambda x: x.get('position', 0)):
        e = EL.get(x.get('element'))
        if e is None:
            unknown += 1
            continue
        cop = e.get('chance_of_playing_next_round')
        no = nxt.get(e['team'])
        rows.append({'id': e['id'], 'player': e['web_name'], 'team': team[e['team']], 'pos': pos[e['element_type']],
                     'price': e['now_cost'] / 10, 'next': f'{team[no[0]]} ({no[1]})' if no else '',
                     'avail': '' if e['status'] == 'a' else ('Out' if not cop else f'{cop}%'),
                     'role': None, 'xp_next': None, 'xp_3': None, 'xp_5': None, 'xp_rank': None, 'xp_pos_rank': None,
                     'order': len(rows), 'is_captain': bool(x.get('is_captain')), 'is_vice': bool(x.get('is_vice_captain')),
                     'multiplier': x.get('multiplier'), 'on_bench': (x.get('position') or 0) > 11})
    return rows, unknown


def by_round(hl):
    """A player's history keyed by round; the later match of a double gameweek wins (as the research's indicators)."""
    h = {}
    for m in hl or []:
        h[m['round']] = m
    return h


def price_as_of(h, g, now_cost=None):
    """A player's price as it stood after gameweek g: the value of his gameweek g+1 match (the price going into
    g+1, as the indicators use), else his gameweek g value, else the current price."""
    m = h.get(g + 1) or h.get(g)
    if m is not None and isinstance(m.get('value'), int):
        return m['value'] / 10
    return now_cost / 10 if isinstance(now_cost, int) else None


def next_as_of(fx, team_id, g, short):
    """The opponent in gameweek g+1 (first match by kickoff), as 'ABC (H)', or ''."""
    for f in sorted((f for f in fx if f.get('event') == g + 1), key=lambda f: f.get('kickoff_time') or ''):
        if f['team_h'] == team_id:
            return f"{short[f['team_a']]} (H)"
        if f['team_a'] == team_id:
            return f"{short[f['team_h']]} (A)"
    return ''


def season_track(b, hist, provisional_gw=None):
    """myteam.py mygw rows: one per finished gameweek the team has played, points net of transfer hits
    (points - event_transfers_cost), the game's average (events[].average_entry_score), running totals from the
    team's first gameweek.  The research's median/top-tenth columns come from its saved sample: null here.
    provisional_gw (a provisionally complete gameweek) adds that week's row marked provisional; its average, diff,
    cum_average and cum_diff are null because FPL's average is only final once the gameweek is."""
    fin = {e['id'] for e in b['events'] if e.get('finished')}
    avg = {e['id']: e.get('average_entry_score') for e in b['events']}
    rows, cm, ca = [], 0, 0
    for h in (hist or {}).get('current') or []:
        ev = h.get('event')
        prov = provisional_gw is not None and ev == provisional_gw and ev not in fin
        if ev in fin:
            if avg.get(ev) is None:
                continue
            a = avg[ev]
        elif prov:
            a = None
        else:
            continue
        pts = h['points'] - h['event_transfers_cost']
        cm += pts
        if a is not None:
            ca += a
        row = {'gw': ev, 'points': pts, 'average': a, 'diff': None if a is None else pts - a, 'cum_points': cm,
               'cum_average': None if a is None else ca, 'cum_diff': None if a is None else cm - ca,
               'overall_rank': h.get('overall_rank'), 'bench': h.get('points_on_bench'), **{k: None for k in MYGW_STUDY_FIELDS}}
        if prov:
            row['provisional'] = True
        rows.append(row)
    return rows


# ------------------------------------------------------------------ an imported squad
def squad_note(hist, picks, base, gs, unknown):
    """One or two sentences: which gameweek's squad this is and why, and anything unusual about it."""
    dec = gs['decision_gw']
    played = sorted(c['event'] for c in (hist or {}).get('current') or [] if isinstance(c, dict) and 'event' in c)
    fh = {c.get('event') for c in (hist or {}).get('chips') or [] if c.get('name') == 'freehit'}
    parts = []
    if base is None:
        if not played:
            parts.append('This team has not played a gameweek yet this season, so there is no squad to show' +
                         (f' until the gameweek {dec} deadline has passed.' if dec else '.'))
        else:
            parts.append('Every gameweek this team has played so far was a Free Hit, so there is no regular squad to show.')
    elif picks is None:
        parts.append(f'Fantasy Premier League returned no squad for gameweek {base} for this team.')
    else:
        later_fh = [g for g in played if g in fh and g > base and (dec is None or g < dec)]
        if later_fh:
            parts.append(f'Their squad for gameweek {base}: gameweek {later_fh[-1]} was a Free Hit, whose team does not carry '
                         'over, so this is their last regular squad' + (f' before gameweek {dec}.' if dec else '.'))
        else:
            parts.append(f'Their squad for gameweek {base}' + (f', the last deadline before gameweek {dec}.' if dec
                                                                else ', their last squad of the season.'))
        n = len(picks.get('picks') or [])
        if n < 15:
            parts.append(f'Only {n} player{"s were" if n != 1 else " was"} picked for that gameweek.')
        if unknown:
            parts.append(f'{unknown} picked player{"s are" if unknown != 1 else " is"} no longer in the game\'s player list.')
    if played and played[0] > 1:
        parts.append(f'The team joined in gameweek {played[0]}, so its season track starts there.')
    return ' '.join(parts)


def build(entry_id, raw, b, fx, gs, fetched_at):
    """The Squad object of the API from the stored FPL answers and the current game data."""
    s = raw.get('summary') or {}
    h = raw.get('history') or {}
    picks, base = raw.get('picks'), raw.get('base')
    rows, unknown = squad_rows(b, fx, gs, picks) if picks else ([], 0)

    def num(v):
        return v if isinstance(v, int) and not isinstance(v, bool) else None

    def money(v):
        return round(v / 10, 1) if num(v) is not None else None
    manager = ' '.join(str(x).strip() for x in (s.get('player_first_name'), s.get('player_last_name')) if x and str(x).strip())
    return {'entry_id': int(entry_id), 'team_name': str(s.get('name') or f'Team {entry_id}'), 'manager_name': manager,
            'overall_rank': num(s.get('summary_overall_rank')), 'total_points': num(s.get('summary_overall_points')),
            'bank': money(s.get('last_deadline_bank')), 'squad_value': money(s.get('last_deadline_value')),
            'season': gs['season'], 'squad_gw': base, 'squad_note': squad_note(h, picks, base, gs, unknown),
            'fetched_at': fetched_at, 'myteam': {'rows': rows},
            'mygw': {'rows': season_track(b, h, gs['results_through'] if gs.get('results_provisional') else None)},
            'unavailable_fields': list(SQUAD_UNAVAILABLE),
            'free_transfers': free_transfers(h),
            'chips': [{'gw': c.get('event'), 'name': c.get('name')} for c in h.get('chips') or [] if isinstance(c, dict)]}


def _api_error(ex):
    msg = str(ex)
    if '503' in msg or 'updat' in msg:
        return SquadError(502, 'Fantasy Premier League is updating its data right now. Try again in a few minutes.')
    return SquadError(502, 'Could not reach Fantasy Premier League just now. Check the internet connection and try again in a minute.')


def fetch_raw(client, entry_id, gs, force=True, attempts=3):
    """The three FPL answers behind a squad (about 3 requests).  force: ignore cached team answers."""
    age = 0 if force else 1800
    gone = SquadError(404, f'Fantasy Premier League has no team with id {entry_id} this season. Check the link or the number.')
    try:
        summary = client.get(f'entry/{entry_id}/', max_age=age, attempts=attempts)
        if summary is None:
            raise gone
        history = client.get(f'entry/{entry_id}/history/', max_age=age, attempts=attempts)
        if history is None:
            raise gone
        base = myteam_base(history, gs['decision_gw'])
        picks = None
        if base is not None:
            picks = client.get(f'entry/{entry_id}/event/{base}/picks/', max_age=picks_max_age(gs, base), attempts=attempts)
    except ApiError as ex:
        raise _api_error(ex) from ex
    return {'summary': summary, 'history': history, 'picks': picks, 'base': base}


def picks_path(e, g):
    return f'entry/{e}/event/{g}/picks/'


def _free_hits(hist):
    return {c.get('event') for c in hist.get('chips') or [] if isinstance(c, dict) and c.get('name') == 'freehit'}


def _ids(picks):
    return {x['element'] for x in picks['picks']} if isinstance(picks, dict) and isinstance(picks.get('picks'), list) else None


def _transfers(prev, nxt, row_next):
    """What changed for the next gameweek: players in and out (net, so a sold-and-rebought player does not count) and the
    points spent on extra transfers that week.  chip names a chip played in that next gameweek (e.g. a Free Hit,
    whose changes are temporary)."""
    a, z = _ids(prev), _ids(nxt)
    if a is None or z is None:
        return None
    return {'in': sorted(z - a), 'out': sorted(a - z), 'cost': row_next.get('event_transfers_cost') or 0,
            'chip': nxt.get('active_chip')}


def squad_rows_as_of(b, fx, g, picks, client):
    """squad_rows for gameweek g: prices and next opponents as of then (the same rules as the history rows), avail
    unknown in hindsight.  Player histories come from the cache only (no requests); without one the current price is
    used."""
    EL = {e['id']: e for e in b['elements']}
    team = {t['id']: t['short_name'] for t in b['teams']}
    pos = {t['id']: t['singular_name_short'] for t in b['element_types']}
    rows, unknown = [], 0
    for x in sorted(picks.get('picks') or [], key=lambda x: x.get('position', 0)):
        e = EL.get(x.get('element'))
        if e is None:
            unknown += 1
            continue
        ent = client.cached(f'element-summary/{e["id"]}/') if hasattr(client, 'cached') else None
        h = by_round(ent['body'].get('history')) if ent and ent.get('status') == 200 else {}
        rows.append({'id': e['id'], 'player': e['web_name'], 'team': team[e['team']], 'pos': pos[e['element_type']],
                     'price': price_as_of(h, g, e.get('now_cost')), 'next': next_as_of(fx, e['team'], g, team), 'avail': None,
                     'role': None, 'xp_next': None, 'xp_3': None, 'xp_5': None, 'xp_rank': None, 'xp_pos_rank': None,
                     'order': len(rows), 'is_captain': bool(x.get('is_captain')), 'is_vice': bool(x.get('is_vice_captain')),
                     'multiplier': x.get('multiplier'), 'on_bench': (x.get('position') or 0) > 11})
    return rows, unknown


CHIP_NOTE = {'freehit': 'They played their Free Hit: this is the temporary Free Hit squad, and their regular squad came back the week after.',
             'bboost': 'They played their Bench Boost: all 15 players scored.', '3xc': 'They played their Triple Captain.',
             'wildcard': 'They played a Wildcard: their transfers that week were free.'}


def gw_note(g, picks, transfers, unknown, cur):
    parts = [f'Their squad as played in gameweek {g}.']
    chip = picks.get('active_chip')
    if chip:
        parts.append(CHIP_NOTE.get(chip, f'They played the {chip} chip.'))
    n = len(picks.get('picks') or [])
    if n < 15:
        parts.append(f'Only {n} player{"s were" if n != 1 else " was"} picked.')
    if unknown:
        parts.append(f'{unknown} picked player{"s are" if unknown != 1 else " is"} no longer in the game\'s player list.')
    if transfers is None and g + 1 not in cur:
        parts.append(f'Gameweek {g + 1} has not started yet, so their changes for it are not known.')
    elif transfers and transfers.get('chip') == 'freehit':
        parts.append(f'The changes for gameweek {g + 1} are their temporary Free Hit squad.')
    return ' '.join(parts)


# ------------------------------------------------------------------ the store
def store_dir(vdir, season):
    return os.path.join(config.paths(vdir, season)['season_dir'], 'squads')


def _path(vdir, season, entry_id):
    return os.path.join(store_dir(vdir, season), f'{int(entry_id)}.json')


def stored_ids(vdir, season):
    try:
        names = os.listdir(store_dir(vdir, season))
    except OSError:
        return []
    return sorted(int(m.group(1)) for m in map(_FILE.fullmatch, names) if m)


def load(vdir, season, entry_id):
    try:
        with open(_path(vdir, season, entry_id), encoding='utf-8') as fh:
            rec = json.load(fh)
    except (OSError, ValueError):
        return None
    return rec if isinstance(rec, dict) and isinstance(rec.get('squad'), dict) and isinstance(rec.get('raw'), dict) else None


def save(vdir, season, rec):
    config.write_json_atomic(_path(vdir, season, rec['squad']['entry_id']), rec)


def delete(vdir, season, entry_id):
    try:
        os.unlink(_path(vdir, season, entry_id))
        return True
    except FileNotFoundError:
        return False


def record(raw, squad, gs, fetched_at):
    return {'version': 1, 'squad': squad, 'raw': raw, 'fetched_at': fetched_at, 'note': squad['squad_note'],
            'gs': {'squads_gw': gs['squads_gw'], 'decision_gw': gs['decision_gw']}}


def refresh_stored(client, gs, b, fx, cfg, vdir=None, progress=None):
    """Part of a normal refresh: re-fetch the stored teams whose squads or decision gameweek changed (about 3 requests
    each), rebuild the rest from their stored answers with the fresh prices and fixtures.  A team that fails keeps its
    last squad, with a sentence about the failed update in squad_note.  Cancelled stops the loop (raised)."""
    season = gs['season']
    key = {'squads_gw': gs['squads_gw'], 'decision_gw': gs['decision_gw']}
    ids = stored_ids(vdir, season)
    out = {'squads': len(ids), 'refetched': [], 'rebuilt': [], 'failed': []}
    net0 = client.stats.get('network', 0) if isinstance(getattr(client, 'stats', None), dict) else 0
    ids = [e for e in ids if e != cfg.get('entry_id')]           # your own team is never refreshed as an import
    out['squads'] = len(ids)
    for n, eid in enumerate(ids):
        if progress:
            progress('imported squads', n, len(ids))
        rec = load(vdir, season, eid)
        if rec is None:
            out['failed'].append({'entry_id': eid, 'error': 'the stored file could not be read'})
            continue
        try:
            if rec.get('gs') != key:
                raw = fetch_raw(client, eid, gs, force=True)
                fetched_at = _now_iso()
                out['refetched'].append(eid)
            else:
                raw, fetched_at = rec['raw'], rec.get('fetched_at') or rec['squad'].get('fetched_at')
                out['rebuilt'].append(eid)
            squad = dict(build(eid, raw, b, fx, gs, fetched_at), is_mine=False)
            save(vdir, season, record(raw, squad, gs, fetched_at))
        except Cancelled:
            raise
        except Exception as ex:                     # one team must never fail the refresh
            msg = ex.message if isinstance(ex, SquadError) else f'{type(ex).__name__}: {ex}'
            out['failed'].append({'entry_id': eid, 'error': msg})
            try:
                sq = rec['squad']
                sq['squad_note'] = (rec.get('note') or sq.get('squad_note') or '') + \
                    f' The update on {_dt.date.today():%d %b %Y} failed ({msg}); this is the squad fetched at {sq.get("fetched_at")}.'
                save(vdir, season, rec)
            except (OSError, KeyError, TypeError, ValueError):
                pass
    if progress and ids:
        progress('imported squads', len(ids), len(ids))
    out['requests'] = (client.stats.get('network', 0) if isinstance(getattr(client, 'stats', None), dict) else 0) - net0
    return out


class SquadService:
    """What the server's /api/squads routes call.  client_factory makes an FPL client (a stub in tests)."""

    def __init__(self, cfg, vdir=None, client_factory=None):
        self.cfg, self.vdir = cfg, vdir
        self.client_factory = client_factory or (lambda: FplClient(None, max_concurrency=3, timeout=cfg['request_timeout_s'],
                                                                   min_interval=cfg['min_request_interval_s'], attempts=3))
        self.lock = threading.Lock()

    def season(self):
        """The season of the latest game data on disk (cached bootstrap, else the newest live result)."""
        ent = config._read_json(config.cache_path(config.paths(self.vdir)['current_cache'], config.API_BASE + 'bootstrap-static/'))
        s = config.season_of(ent.get('body')) if isinstance(ent, dict) else None
        if s is None:
            lf = config.live_files(self.vdir)
            s = lf[0][0] if lf else config.REFERENCE_SEASON
        return s

    def _game(self, client):
        import engine                                   # late import: engine imports this module
        p = config.paths(self.vdir)
        try:
            b = client.get('bootstrap-static/', max_age=SHORT_MAX_AGE, attempts=3, cache_dir=p['current_cache'])
            engine._check_bootstrap(b)
            season = config.season_of(b)
            if season is None:
                raise engine.EngineError('no gameweek deadlines in bootstrap-static')
            client.cache_dir = config.paths(self.vdir, season)['cache']
            fx = client.get('fixtures/', max_age=SHORT_MAX_AGE, attempts=3)
            gs = engine.gameweek_state(b, fx)
        except ApiError as ex:
            raise _api_error(ex) from ex
        except engine.EngineError as ex:
            raise SquadError(502, f'The game data from Fantasy Premier League could not be read ({ex}). Try again later.') from ex
        return b, fx, gs

    def mine(self, entry_id):
        return entry_id == self.cfg.get('entry_id')

    def purge_mine(self):
        """Delete stored copies of the user's own team (it lives in /api/data, never in the store). Returns the files."""
        gone = []
        root = config.paths(self.vdir)['seasons']
        try:
            seasons = [n for n in os.listdir(root) if config.SEASON_RE.match(n)]
        except OSError:
            return gone
        for season in seasons:
            eid = self.cfg.get('entry_id')
            if isinstance(eid, int) and delete(self.vdir, season, eid):
                gone.append(_path(self.vdir, season, eid))
        return gone

    def list(self):
        season, mine = self.season(), self.cfg.get('entry_id')
        out = []
        for eid in stored_ids(self.vdir, season):
            if eid == mine:
                continue
            rec = load(self.vdir, season, eid)
            if rec:
                sq = rec['squad']
                out.append({'entry_id': sq['entry_id'], 'team_name': sq.get('team_name'), 'manager_name': sq.get('manager_name'),
                            'squad_gw': sq.get('squad_gw'), 'fetched_at': sq.get('fetched_at'), 'is_mine': sq['entry_id'] == mine})
        return sorted(out, key=lambda r: (str(r['team_name']).lower(), r['entry_id']))

    def get(self, entry_id):
        rec = None if self.mine(entry_id) else load(self.vdir, self.season(), entry_id)
        if rec is None:
            raise SquadError(404, 'That team has not been imported. Import it from its link first.')
        return rec['squad']

    def import_link(self, link):
        eid = parse_entry_link(link)
        if eid is None:
            raise SquadError(400, BAD_LINK)
        return self._fetch_store(eid, new=True)

    def refresh(self, entry_id):
        if not self.mine(entry_id) and load(self.vdir, self.season(), entry_id) is None:
            raise SquadError(404, 'That team has not been imported. Import it from its link first.')
        return self._fetch_store(entry_id, new=False)

    def delete(self, entry_id):
        with self.lock:
            delete(self.vdir, self.season(), entry_id)

    # ------------------------------------------------------------ a squad as it stood in gameweek g
    def gw_view(self, who, g):
        """The squad a manager held in gameweek g ('mine' = the configured team; others must be imported): picks of
        event g as played (captain, vice, bench, multipliers, chip), prices and next opponents as of g (as the history
        rows), what changed for g+1 (transfers_next) and their g+1 score (points_next).  1-3 requests, cached."""
        mine = who == 'mine'
        eid = self.cfg.get('entry_id') if mine else int(who)
        client = self.client_factory()
        b, fx, gs = self._game(client)
        season = gs['season']
        if mine:
            es = config.entry_season(self.cfg)
            if not isinstance(eid, int) or (es is not None and es != season):
                raise SquadError(404, f'Your FPL team for {season} is not set. Add "entry_id" and "entry_season" to var/config.json.')
        elif not self.mine(eid) and load(self.vdir, season, eid) is None:
            raise SquadError(404, 'That team has not been imported. Import it from its link first.')
        if g < 1 or g > gs['squads_gw']:
            raise SquadError(404, f'Gameweek {g} has not started yet, so nobody\'s squad for it is known.' if g > gs['squads_gw']
                             else f'There is no gameweek {g}.')
        try:
            hist = client.get(f'entry/{eid}/history/', max_age=1800, attempts=3)
            if hist is None:
                raise SquadError(404, f'Fantasy Premier League has no team with id {eid} this season.')
            cur = {c['event']: c for c in hist.get('current') or [] if isinstance(c, dict) and 'event' in c}
            if g not in cur:
                first = min(cur) if cur else None
                raise SquadError(404, f'This team did not play gameweek {g}' +
                                 (f'; its first gameweek was {first}.' if first and first > g else '.'))
            picks = client.get(picks_path(eid, g), max_age=None, attempts=3)
            if not isinstance(picks, dict) or not picks.get('picks'):
                raise SquadError(404, f'Fantasy Premier League has no squad for this team in gameweek {g}.')
            rec = None if mine else load(self.vdir, season, eid)
            summary = rec['raw'].get('summary') if rec else client.get(f'entry/{eid}/', max_age=1800, attempts=3)
            transfers = None
            if g + 1 <= gs['squads_gw'] and g + 1 in cur:
                nxt = client.get(picks_path(eid, g + 1), max_age=None, attempts=3)
                prev = picks
                if picks.get('active_chip') == 'freehit':           # the Free Hit squad reverts: compare with the regular one
                    regular = [e for e in sorted(cur) if e < g and e not in _free_hits(hist)]
                    prev = client.get(picks_path(eid, regular[-1]), max_age=None, attempts=3) if regular else None
                transfers = _transfers(prev, nxt, cur[g + 1])
        except ApiError as ex:
            raise _api_error(ex) from ex
        rows, unknown = squad_rows_as_of(b, fx, g, picks, client)
        c = cur[g]
        nxt_row = cur.get(g + 1)
        prov = gs['results_through'] if gs.get('results_provisional') else None
        s = summary or {}
        return {'entry_id': eid, 'team_name': str(s.get('name') or f'Team {eid}'),
                'manager_name': ' '.join(str(x).strip() for x in (s.get('player_first_name'), s.get('player_last_name')) if x and str(x).strip()),
                'overall_rank': c.get('overall_rank'), 'total_points': c.get('total_points'),
                'bank': round(c['bank'] / 10, 1) if isinstance(c.get('bank'), int) else None,
                'squad_value': round(c['value'] / 10, 1) if isinstance(c.get('value'), int) else None,
                'season': season, 'squad_gw': g, 'chip': picks.get('active_chip'),
                'squad_note': gw_note(g, picks, transfers, unknown, cur),
                'fetched_at': _now_iso(), 'myteam': {'rows': rows},
                'mygw': {'rows': [r for r in season_track(b, hist, prov) if r['gw'] <= g]},
                'unavailable_fields': list(SQUAD_UNAVAILABLE) + ['myteam.avail'],
                'chips': [{'gw': x.get('event'), 'name': x.get('name')} for x in hist.get('chips') or [] if isinstance(x, dict) and (x.get('event') or 0) <= g],
                'is_mine': mine or self.mine(eid), 'transfers_next': transfers,
                'points_next': (nxt_row['points'] - nxt_row['event_transfers_cost'])
                if nxt_row and g + 1 <= gs['results_through'] else None}

    def _full(self, season, eid):
        return load(self.vdir, season, eid) is None and len(stored_ids(self.vdir, season)) >= MAX_SQUADS

    def _fetch_store(self, eid, new):
        client = self.client_factory()
        b, fx, gs = self._game(client)
        season = gs['season']
        if self.mine(eid):                        # your own team: shown, never stored (it lives in /api/data)
            raw = fetch_raw(client, eid, gs, force=True)
            return dict(build(eid, raw, b, fx, gs, _now_iso()), is_mine=True)
        if new and self._full(season, eid):
            raise SquadError(409, f'You already have {MAX_SQUADS} imported teams. Remove one before importing another.')
        raw = fetch_raw(client, eid, gs, force=True)
        fetched_at = _now_iso()
        squad = dict(build(eid, raw, b, fx, gs, fetched_at), is_mine=False)
        with self.lock:
            if new and self._full(season, eid):
                raise SquadError(409, f'You already have {MAX_SQUADS} imported teams. Remove one before importing another.')
            save(self.vdir, season, record(raw, squad, gs, fetched_at))
        return squad

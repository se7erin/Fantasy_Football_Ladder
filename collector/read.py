#!/usr/bin/env python3
"""Read the FPL market collector's snapshots (standard library only; import it or run it).

  import read
  for row in read.iter_rows('data', '2026-12-01T00:00:00Z', '2026-12-02T00:00:00Z', players={430}):
      ...                                  # one compact dict per player and snapshot
  for d in read.iter_deltas('data', start, end):
      ...                                  # what happened to each player between two consecutive snapshots

  python3 read.py [--data DIR] [--from ISO] [--to ISO] [--player ID ...] [--deltas]     CSV on stdout

Rows: utc (snapshot time), event (the current gameweek then) and the player fields in FIELDS, as FPL served them.
Deltas: transfers in/out between the two snapshots, the price and ownership change, and the status, chance and news
before and after.  FPL's transfers_in_event / transfers_out_event count from the last deadline and restart at the next
one; when a gameweek rolled over between two snapshots (or a counter went down), the flow is taken from the season
totals transfers_in / transfers_out instead (which FPL keeps up to date during the week: on 30 Nov 2026 the season total
equalled the finished gameweeks plus the current counter for 59 of 60 players checked) and the delta says rollover:
true, flow_method: 'season_total'.
"""
import argparse
import csv
import datetime as dt
import gzip
import json
import os
import sys

FIELDS = ('id', 'web_name', 'team', 'element_type', 'now_cost', 'cost_change_event', 'cost_change_start',
          'transfers_in_event', 'transfers_out_event', 'transfers_in', 'transfers_out', 'selected_by_percent', 'status',
          'chance_of_playing_next_round', 'chance_of_playing_this_round', 'news', 'news_added', 'form', 'minutes',
          'total_points')
DELTA_FIELDS = ('id', 'web_name', 'utc_from', 'utc_to', 'hours', 'event_from', 'event_to', 'rollover', 'flow_method',
                'transfers_in', 'transfers_out', 'net_transfers', 'now_cost_from', 'now_cost_to', 'price_change',
                'selected_from', 'selected_to', 'selected_change', 'status_from', 'status_to', 'chance_next_from',
                'chance_next_to', 'news_changed', 'news_to')


def parse_utc(s):
    """An aware UTC datetime from an ISO 8601 text or a datetime (naive = UTC); None for None."""
    if s is None or isinstance(s, dt.datetime):
        t = s
    else:
        t = dt.datetime.fromisoformat(str(s).replace('Z', '+00:00'))
    if t is None:
        return None
    return (t if t.tzinfo else t.replace(tzinfo=dt.timezone.utc)).astimezone(dt.timezone.utc)


def iso(t):
    return t.astimezone(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def iter_index(data, start=None, end=None):
    """The index entries that have a snapshot file, oldest first, with start <= utc <= end."""
    lo, hi = parse_utc(start), parse_utc(end)
    out = []
    try:
        with open(os.path.join(data, 'index.jsonl'), encoding='utf-8') as fh:
            for line in fh:
                try:
                    e = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(e, dict) or not e.get('file'):
                    continue
                t = parse_utc(e.get('utc'))
                if t is None or (lo and t < lo) or (hi and t > hi):
                    continue
                out.append((t, e))
    except FileNotFoundError:
        return
    for t, e in sorted(out, key=lambda x: x[0]):
        yield e


def load(data, entry):
    """The parsed bootstrap-static answer of an index entry (or of a path relative to data)."""
    rel = entry['file'] if isinstance(entry, dict) else entry
    with gzip.open(os.path.join(data, *rel.split('/')), 'rb') as fh:
        return json.loads(fh.read().decode('utf-8'))


def current_event(snap):
    return next((e.get('id') for e in snap.get('events') or [] if e.get('is_current')), None)


def rows(snap, utc=None):
    """One compact dict per player: utc, event (the current gameweek at the time) and FIELDS."""
    t = iso(parse_utc(utc)) if utc is not None else None
    ev = current_event(snap)
    return [dict({'utc': t, 'event': ev}, **{f: e.get(f) for f in FIELDS}) for e in snap.get('elements') or []]


def iter_snapshots(data, start=None, end=None):
    """(index entry, parsed snapshot) pairs, oldest first."""
    for e in iter_index(data, start, end):
        try:
            yield e, load(data, e)
        except (OSError, EOFError, ValueError):
            continue                       # a missing or damaged file (collect.py --verify reports it)


def iter_rows(data, start=None, end=None, players=None):
    want = set(players) if players else None
    for e, snap in iter_snapshots(data, start, end):
        for r in rows(snap, e['utc']):
            if want is None or r['id'] in want:
                yield r


def _num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def _flow(prev, cur, kind, same_event):
    """Transfers in or out between two rows: the gameweek counter while it keeps counting, else the season total."""
    pe, ce = prev.get(f'transfers_{kind}_event'), cur.get(f'transfers_{kind}_event')
    if same_event and isinstance(pe, int) and isinstance(ce, int) and ce >= pe:
        return ce - pe, 'event'
    ps, cs = prev.get(f'transfers_{kind}'), cur.get(f'transfers_{kind}')
    if isinstance(ps, int) and isinstance(cs, int) and cs >= ps:
        return cs - ps, 'season_total'
    return None, None


def delta(prev, cur):
    """What happened to one player between two consecutive rows of his (prev, cur from rows())."""
    t0, t1 = parse_utc(prev['utc']), parse_utc(cur['utc'])
    same_event = prev.get('event') == cur.get('event')
    fin, m_in = _flow(prev, cur, 'in', same_event)
    fout, m_out = _flow(prev, cur, 'out', same_event)
    counters_reset = any(isinstance(prev.get(k), int) and isinstance(cur.get(k), int) and cur[k] < prev[k]
                         for k in ('transfers_in_event', 'transfers_out_event'))
    s0, s1 = _num(prev.get('selected_by_percent')), _num(cur.get('selected_by_percent'))
    c0, c1 = prev.get('now_cost'), cur.get('now_cost')
    return {'id': cur.get('id'), 'web_name': cur.get('web_name'), 'utc_from': prev['utc'], 'utc_to': cur['utc'],
            'hours': round((t1 - t0).total_seconds() / 3600, 3) if t0 and t1 else None,
            'event_from': prev.get('event'), 'event_to': cur.get('event'), 'rollover': (not same_event) or counters_reset,
            'flow_method': m_in if m_in == m_out else (m_in or m_out) and 'mixed',
            'transfers_in': fin, 'transfers_out': fout,
            'net_transfers': fin - fout if fin is not None and fout is not None else None,
            'now_cost_from': c0, 'now_cost_to': c1,
            'price_change': c1 - c0 if isinstance(c0, int) and isinstance(c1, int) else None,
            'selected_from': s0, 'selected_to': s1,
            'selected_change': round(s1 - s0, 3) if s0 is not None and s1 is not None else None,
            'status_from': prev.get('status'), 'status_to': cur.get('status'),
            'chance_next_from': prev.get('chance_of_playing_next_round'), 'chance_next_to': cur.get('chance_of_playing_next_round'),
            'news_changed': prev.get('news') != cur.get('news'), 'news_to': cur.get('news')}


def deltas(prev_rows, cur_rows):
    """delta() for every player in both snapshots (rows() lists), in the order of cur_rows."""
    before = {r['id']: r for r in prev_rows}
    return [delta(before[r['id']], r) for r in cur_rows if r['id'] in before]


def iter_deltas(data, start=None, end=None, players=None):
    """Deltas between each pair of consecutive snapshots in the period."""
    want = set(players) if players else None
    prev = None
    for e, snap in iter_snapshots(data, start, end):
        cur = [r for r in rows(snap, e['utc']) if want is None or r['id'] in want]
        if prev is not None:
            yield from deltas(prev, cur)
        prev = cur


def main(argv=None, out=None):
    ap = argparse.ArgumentParser(description="Read the FPL market collector's snapshots as CSV.")
    ap.add_argument('--data', default=os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data'))
    ap.add_argument('--from', dest='start', help='first snapshot time, ISO 8601 (UTC if no zone)')
    ap.add_argument('--to', dest='end', help='last snapshot time, ISO 8601')
    ap.add_argument('--player', type=int, action='append', help='player id (repeatable); default all')
    ap.add_argument('--deltas', action='store_true', help='flows between consecutive snapshots instead of rows')
    a = ap.parse_args(argv)
    out = out or sys.stdout
    cols = DELTA_FIELDS if a.deltas else ('utc', 'event') + FIELDS
    w = csv.DictWriter(out, fieldnames=cols, extrasaction='ignore', lineterminator='\n')
    w.writeheader()
    it = iter_deltas(a.data, a.start, a.end, a.player) if a.deltas else iter_rows(a.data, a.start, a.end, a.player)
    for r in it:
        w.writerow(r)
    return 0


if __name__ == '__main__':
    sys.exit(main())

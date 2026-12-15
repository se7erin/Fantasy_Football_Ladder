"""Freeze the 2026-27 inputs from the app's local cache (var/, read-only) into data/raw/2026-27/.

Run explicitly (python -I run.py snapshot); run_all.sh uses the frozen copy so results stay reproducible after the
app refreshes its cache.  No network access: cache files are read directly as JSON (the app's FplClient is not used
because its cache reader deletes entries it considers damaged).

Written:
  bootstrap.json            bootstrap-static as cached by the app (var/cache/_current)
  fixtures.json             fixtures
  histories.json.gz         {element id: element-summary history list} for every cached player (minutes > 0)
  panels.json               aggregated manager-panel data only (no entry ids, no squads):
                              adopt_own[g]   = {n, own{element: count}}   700-manager panel (adopt.py), complete gws only
                              adopt_flow[g]  = {n_both, buys{}, sells{}}  same panel, squad g vs g-1 (Free Hit skipped)
                              proven[G]      = {own{}, chg{}, n, nb}      proven panel of squads gameweek G (deep.py)
  live_reference.json.gz    the app's own labels from var/seasons/2026-27/live.json (history rows g < LAST and the
                            players rows for g = LAST), label_scores_live and result metadata
  MANIFEST.json             sources, sha256 of each written file, cache fetch times and state keys
"""
import datetime as dt
import gzip
import hashlib
import json
import os
from collections import Counter

from . import paths

paths.use_server_modules()
import config as app_config       # noqa: E402  (server/config.py: cache_path only)
import deep as app_deep           # noqa: E402  (server/deep.py: saved panels, squad(), ownership())

BASE = 'https://fantasy.premierleague.com/api/'


def _read(cache_dir, path):
    p = app_config.cache_path(cache_dir, BASE + path)
    try:
        with open(p, encoding='utf-8') as fh:
            ent = json.load(fh)
    except (OSError, ValueError):
        return None
    return ent if isinstance(ent, dict) and ent.get('status') in (200, 404) else None


def _sha(path):
    h = hashlib.sha256()
    with open(path, 'rb') as fh:
        h.update(fh.read())
    return h.hexdigest()


def _dump(obj, name, gz=False):
    p = os.path.join(paths.CURRENT, name)
    data = json.dumps(obj, separators=(',', ':'), sort_keys=True).encode()
    if gz:
        with gzip.GzipFile(p, 'wb', mtime=0) as fh:
            fh.write(data)
    else:
        with open(p, 'wb') as fh:
            fh.write(data)
    return p


def main():
    season = paths.CURRENT_SEASON
    cache = os.path.join(paths.APP_VAR, 'seasons', season, 'cache')
    current = os.path.join(paths.APP_VAR, 'cache', '_current')
    paths.ensure(paths.CURRENT)
    boot = _read(current, 'bootstrap-static/')
    fx = _read(cache, 'fixtures/')
    if not boot or not fx:
        raise SystemExit('bootstrap-static or fixtures missing from the app cache')
    b, fixtures = boot['body'], fx['body']
    ids = [e['id'] for e in b['elements'] if (e.get('minutes') or 0) > 0]
    hist, states, times, missing = {}, Counter(), [], []
    for i in ids:
        ent = _read(cache, f'element-summary/{i}/')
        if ent is None:
            missing.append(i)
            continue
        if ent['status'] == 200:
            hist[str(i)] = ent['body']['history']
        states[ent.get('state')] += 1
        times.append(ent['fetched_at'])
    # --- manager panels (aggregates only)
    picks_cache = {}

    def squad(e, g):
        k = (e, g)
        if k not in picks_cache:
            ent = _read(cache, app_deep.picks_path(e, g))
            picks_cache[k] = (ent['body'] if ent and ent['status'] == 200 else None) if ent else 'missing'
        v = picks_cache[k]
        return 'missing' if v == 'missing' else app_deep.squad(v)

    adopt = app_deep.adopt_panel(season)
    adopt_own, adopt_flow = {}, {}
    for g in range(3, 40):
        sq = {e: squad(e, g) for e in adopt}
        if any(v == 'missing' for v in sq.values()):
            continue
        own, n = Counter(), 0
        for s in sq.values():
            if s is not None:
                n += 1
                own.update(s)
        adopt_own[g] = {'n': n, 'own': {str(k): v for k, v in own.items()}}
        if g - 1 in adopt_own:
            buys, sells, nb = Counter(), Counter(), 0
            for e in adopt:
                s1, s0 = sq[e], squad(e, g - 1)
                if s1 is None or s0 is None or s0 == 'missing':
                    continue
                nb += 1
                buys.update(s1 - s0)
                sells.update(s0 - s1)
            adopt_flow[g] = {'n_both': nb, 'buys': {str(k): v for k, v in buys.items()},
                             'sells': {str(k): v for k, v in sells.items()}}
    proven = {}
    for G, panel in sorted(app_deep.saved_panels(season).items()):
        got = {}
        complete = True
        for e in panel:
            for x in (G, G - 1):
                ent = _read(cache, app_deep.picks_path(e, x))
                if ent is None:
                    complete = False
                    break
                got[(e, x)] = ent['body'] if ent['status'] == 200 else None
            if not complete:
                break
        if not complete:
            continue
        own, chg, n, nb = app_deep.ownership(panel, G, got)
        proven[G] = {'own': {str(k): v for k, v in own.items()}, 'chg': {str(k): v for k, v in chg.items()},
                     'n': n, 'nb': nb, 'panel_size': len(panel)}
    # --- the app's own labels (reference for the equality check)
    live_p = os.path.join(paths.APP_VAR, 'seasons', season, 'live.json')
    with open(live_p, encoding='utf-8') as fh:
        live = json.load(fh)
    keep = ('id', 'gw', 'group', 'group_original', 'boxes', 'last3', 'boxes_3wk', 'price', 'own_all', 'pts_3',
            'pts_next', 'pts_next3', 'proven_now', 'proven_change', 'provisional')
    hrows = [{k: r.get(k) for k in keep} for r in live['datasets']['history']['rows']]
    prow = [{k: r.get(k) for k in keep if k not in ('gw', 'pts_next', 'pts_next3')} for r in live['datasets']['players']['rows']]
    ref = {'history': hrows, 'players': prow, 'label_scores_live': live.get('label_scores_live'),
           'meta': {k: live.get(k) for k in ('season', 'results_through', 'results_provisional', 'results_note',
                                              'decision_gw', 'squads_gw', 'fetched_at', 'state_key', 'zero_minutes_rule',
                                              'proven', 'counts')}}
    written = {
        'bootstrap.json': _dump(b, 'bootstrap.json'),
        'fixtures.json': _dump(fixtures, 'fixtures.json'),
        'histories.json.gz': _dump(hist, 'histories.json.gz', gz=True),
        'panels.json': _dump({'adopt_own': adopt_own, 'adopt_flow': adopt_flow, 'proven': proven}, 'panels.json'),
        'live_reference.json.gz': _dump(ref, 'live_reference.json.gz', gz=True),
    }
    ts = lambda t: dt.datetime.fromtimestamp(t, dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    man = {'source': 'local app cache (read-only): var/cache/_current and var/seasons/2026-27/{cache,live.json}',
           'frozen_utc': dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
           'bootstrap_fetched_utc': ts(boot['fetched_at']), 'fixtures_fetched_utc': ts(fx['fetched_at']),
           'histories': {'players': len(hist), 'missing': missing, 'state_keys': dict(states),
                         'fetched_utc_min': ts(min(times)), 'fetched_utc_max': ts(max(times))},
           'adopt_panel_gws': sorted(adopt_own), 'adopt_flow_gws': sorted(adopt_flow), 'proven_gws': sorted(proven),
           'live_json': {k: live.get(k) for k in ('fetched_at', 'state_key', 'results_through', 'results_provisional')},
           'fpl_api_requests': 0,
           'files': {k: {'sha256': _sha(p), 'bytes': os.path.getsize(p)} for k, p in written.items()}}
    with open(os.path.join(paths.CURRENT, 'MANIFEST.json'), 'w') as fh:
        json.dump(man, fh, indent=1, sort_keys=True)
    print(json.dumps({k: man[k] for k in ('histories', 'adopt_panel_gws', 'adopt_flow_gws', 'proven_gws', 'live_json')}, indent=1))


if __name__ == '__main__':
    main()

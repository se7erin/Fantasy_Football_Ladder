"""Deep refresh: manager squads behind the proven-manager fields and adopt.py's zero-minutes rule.

Two fixed groups of FPL managers matter (ids in server/reference/, taken from the research project):

1. Proven managers (groups.py): for squads gameweek g, the top tenth (len // 10) of the "active all season"
   managers of a random sample of entry numbers, ranked by total points through g - 1.  The research
   project saved the panels for g = 4..12 (reference/proven_panel.json).  For a later g the panel is
   re-ranked the same way: the sample is rebuilt from its seeds (random.seed(7) 6000 + random.seed(11)
   12000 entry numbers out of range(1, 11340412); every saved panel id is inside the rebuilt sample) and
   each sampled manager's history is fetched.  Ties at the cut-off are broken by entry id (the original
   used directory-listing order, which cannot be reproduced).
   proven_now    = % of the panel owning the player in their squads_gw squad (Free Hit squads skipped)
   proven_change = change from g - 1 to g among the panel managers who have both squads
2. The 700-manager panel of adopt.py (top 200 overall + 500 ranked 100k-1M when the research fetched the
   standings): a player-gameweek whose last three games had no minutes is kept only if 3%+ of this panel
   owned him that gameweek.  Needs the panel's squads for every gameweek 3..LAST.

Both groups, and the sample, belong to the 2026-27 season (the reference files carry "season"); FPL reuses entry
ids every season, so in any other season nothing here is used: proven fields stay null and the zero-minutes rule
uses its proxy.  Squads of a passed deadline never change, so they are cached for the rest of the season; a
cancelled deep refresh resumes where it stopped.  Request counts: plan().
"""
import json
import os
import random
from collections import Counter

import config

SAMPLE_SEEDS = ((7, 6000), (11, 12000))
SAMPLE_RANGE = 11340412


def _load(name):
    with open(os.path.join(config.REFERENCE_DIR, name), encoding='utf-8') as fh:
        return json.load(fh)


def reference_season():
    return _load('proven_panel.json').get('season')


def saved_panels(season):
    """{squads gameweek: panel entry ids} saved by the research, or {} in any other season."""
    d = _load('proven_panel.json')
    return {int(k): v for k, v in d['panels'].items()} if d.get('season') == season else {}


def adopt_panel(season):
    """The 700 entry ids of adopt.py's panel, or [] in any other season."""
    d = _load('adopt_panel.json')
    return list(d['entries']) if d.get('season') == season else []


def sample_available(season):
    s = _load('proven_panel.json').get('sample') or {}
    return s.get('season') == season


def rebuild_sample():
    """The research project's random sample of entry numbers (rnd_fetch.py seed 7, rnd_fetch2.py seed 11)."""
    ids = set()
    for seed, n in SAMPLE_SEEDS:
        rnd = random.Random(seed)
        ids.update(rnd.sample(range(1, SAMPLE_RANGE), n))
    return sorted(ids)


def picks_path(e, g):
    return f'entry/{e}/event/{g}/picks/'


def history_path(e):
    return f'entry/{e}/history/'


def squad(d):
    """groups.squad / adopt.py: the set of players in a picks answer, None for no squad or a Free Hit week."""
    if not isinstance(d, dict) or 'picks' not in d or d.get('active_chip') == 'freehit':
        return None
    return {x['element'] for x in d['picks']}


def ownership(panel, g, picks):
    """groups.py OWN[g], CHG[g] and the number of managers behind each."""
    now, a, bfr = Counter(), Counter(), Counter()
    n = nb = 0
    for e in panel:
        s1 = squad(picks.get((e, g)))
        s0 = squad(picks.get((e, g - 1)))
        if s1 is None:
            continue
        n += 1
        now.update(s1)
        if s0 is not None:
            nb += 1
            a.update(s1)
            bfr.update(s0)
    own = {i: 100 * v / n for i, v in now.items()} if n else {}
    chg = {i: 100 * (a[i] - bfr[i]) / nb for i in set(a) | set(bfr)} if nb else {}
    return own, chg, n, nb


def rank_panel(histories, through):
    """rnd_fetch2.py: active-all-season managers (an entry for every gameweek 1..through) ranked by total points
    through `through`; the top tenth.  histories: {entry: history answer or None}."""
    H = {}
    for e in sorted(histories):
        d = histories[e]
        cur = {x['event']: x for x in (d or {}).get('current', []) if isinstance(x, dict) and 'event' in x}
        if all(g in cur for g in range(1, through + 1)):
            H[e] = cur[through]['total_points']
    ranked = sorted(H, key=lambda e: -H[e])
    return ranked[:len(ranked) // 10], len(H)


def _state(gs):
    """Cache state of the sample histories: good for ranking through G - 1 once that gameweek's data is checked.
    (The same panel serves squads gameweek G both while G is played and after it has finished.)"""
    G, LAST = gs['squads_gw'], gs['results_through']
    checked = gs['state_key'].split('|')[1] if G - 1 == LAST else '1'
    return f'rank{G - 1}|{checked}'


def plan(client, gs, vdir=None):
    """Requests a deep refresh would make now (cached answers are not counted)."""
    LAST, G, season = gs['results_through'], gs['squads_gw'], gs['season']
    if not sample_available(season):
        return {'squads_gw': G, 'season': season, 'available': False, 'total_known': 0,
                'reason': f'the manager panels are from the {reference_season()} season; FPL reuses entry ids every season'}
    ap = adopt_panel(season)
    adopt_paths = [picks_path(e, g) for g in range(3, LAST + 1) for e in ap]
    out = {'squads_gw': G, 'season': season, 'available': True, 'adopt_panel_squads': client.count_missing(adopt_paths)}
    panels = saved_panels(season)
    if G in panels:
        pp = [picks_path(e, g) for e in panels[G] for g in (G, G - 1)]
        out.update(proven_panel='saved', proven_squads=client.count_missing(pp), sample_histories=0)
    else:
        active = _active_sample(G, season, vdir)
        sample = active or rebuild_sample()
        size = len(active) // 10 if active else len(panels[max(panels)])      # the panel is a tenth of the active managers
        out.update(proven_panel='re-ranked', sample_histories=client.count_missing([history_path(e) for e in sample], state=_state(gs)),
                   proven_squads=f'up to {2 * size} (known after ranking)')
    out['total_known'] = sum(v for v in (out['adopt_panel_squads'], out['sample_histories'], out['proven_squads']) if isinstance(v, int))
    return out


def _active_file(season, vdir=None):
    return os.path.join(config.paths(vdir, season)['deep'], 'active_sample.json')


def _active_sample(G, season, vdir=None):
    """Managers known to be active all season (saved after the first re-rank), to skip ~3,800 dead entry numbers."""
    try:
        with open(_active_file(season, vdir), encoding='utf-8') as fh:
            d = json.load(fh)
        return d['active'] if d.get('through', 0) <= G - 1 and isinstance(d.get('active'), list) else None
    except (OSError, ValueError, KeyError):
        return None


def _get(client, paths, fetch, progress, label, state=None):
    """{path: answer} from the network (fetch=True) or only from the cache (missing paths left out)."""
    if fetch:
        return client.get_many(paths, max_age=None, state=state, progress=lambda d, t: progress(label, d, t))
    out = {}
    for p in paths:
        ent = client.cached(p)
        if ent is not None and (state is None or ent.get('state') == state):
            out[p] = ent['body'] if ent['status'] == 200 else None
    return out


def proven_by_gw(client, gs):
    """OWN[g], CHG[g] for every saved panel whose squads (gameweeks g and g-1) are all in the cache; nothing is fetched.
    Used for the history rows (the ladder as it stood after gameweek g)."""
    out = {}
    panels = saved_panels(gs['season'])
    for g in sorted(panels):
        if g > gs['squads_gw']:
            continue
        paths = [picks_path(e, x) for e in panels[g] for x in (g, g - 1)]
        if not all(os.path.exists(client._cache_path(client_base(client) + p)) for p in paths):
            continue
        got = {}
        for e in panels[g]:
            for x in (g, g - 1):
                ent = client.cached(picks_path(e, x))
                got[(e, x)] = ent['body'] if ent and ent['status'] == 200 else None
        own, chg, n, nb = ownership(panels[g], g, got)
        if n:
            out[g] = {'own': own, 'chg': chg}
    return out


def client_base(client):
    import fpl_api
    return fpl_api.BASE


def collect(client, gs, fetch=False, progress=None, vdir=None):
    """Deep data for compute(): {'adopt_own': {g: {'n': managers, 'own': {id: count}}}, 'proven': {...} or None, ...}.
    fetch=False uses only cached answers (nothing for gameweeks or panels that are not complete in the cache)."""
    progress = progress or (lambda *a: None)
    LAST, G, season = gs['results_through'], gs['squads_gw'], gs['season']
    res = {'adopt_own': {}, 'proven': None, 'proven_panel': None, 'proven_n': None}
    if not sample_available(season):
        res['note'] = f'manager panels are from {reference_season()}, not {season}'
        return res
    ap = adopt_panel(season)
    for g in range(3, LAST + 1):
        paths = [picks_path(e, g) for e in ap]
        got = _get(client, paths, fetch, progress, f'zero-minutes panel, gameweek {g}')
        if len(got) < len(paths):
            continue                                  # incomplete in the cache: compute() uses the proxy for g
        own, n = Counter(), 0
        for p in paths:
            s = squad(got[p])
            if s is not None:
                n += 1
                own.update(s)
        if n:
            res['adopt_own'][g] = {'n': n, 'own': dict(own)}
    panels = saved_panels(season)
    if G in panels:
        panel, kind = panels[G], 'saved'
    else:
        sample = _active_sample(G, season, vdir) or rebuild_sample()
        paths = [history_path(e) for e in sample]
        got = _get(client, paths, fetch, progress, 'proven managers: sample histories', state=_state(gs))
        if len(got) < len(paths):
            return res
        hist = {e: got[history_path(e)] for e in sample}
        panel, active = rank_panel(hist, G - 1)
        kind = 're-ranked'
        if fetch:
            act = [e for e in sample if hist[e] and all(g in {x['event'] for x in hist[e].get('current', [])} for g in range(1, G))]
            config.write_json_atomic(_active_file(season, vdir), {'through': G - 1, 'active': act})
    paths = [picks_path(e, g) for e in panel for g in (G, G - 1)]
    got = _get(client, paths, fetch, progress, 'proven managers: squads')
    if len(got) < len(paths):
        return res
    picks = {(e, g): got[picks_path(e, g)] for e in panel for g in (G, G - 1)}
    own, chg, n, nb = ownership(panel, G, picks)
    if n:
        res.update(proven={'own': own, 'chg': chg}, proven_panel=kind, proven_n={'squads': n, 'both_weeks': nb, 'panel': len(panel)})
    return res


def with_history(client, gs, res):
    """Add proven_by_gw (cache only) to collect()'s result."""
    try:
        res['proven_by_gw'] = proven_by_gw(client, gs)
    except (OSError, ValueError, KeyError, AttributeError, RuntimeError):
        res['proven_by_gw'] = {}
    return res

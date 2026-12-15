"""Elite-manager research, phase 1: exploratory, this season (2026-27) only.

The user's new target replaces "predict points": which players are about to become regular inventory of the best
managers, which ones those managers are dropping, and what their regular inventory is.  This module
  A  inventories the manager data already on disk,
  B  tests the user's premises on it (do good managers move first; what players look like before they are bought or
     dropped; how stable their inventory is; can next week's panel moves be predicted before the deadline),
  C  works out what a proper elite panel would cost,
  E  studies precursors visible before a deadline (definitions fixed in outputs/elite_phase1_definitions.json first),
  F  studies how prices move,
and writes outputs/tables/elite_phase1.json and elite_phase1.html.  Sections C4, D and F(i) are written up from web
reading and judgment (the numbers that back them are in the JSON).

No FPL API request is made and nothing is downloaded.  Inputs (all already on disk, read-only):
  * squads of the original study's 700-manager panel (top 200 + 500 ranked about 100k-1M, chosen with hindsight around
    GW11) for GW3-12, and of the GW12 proven panel (1,420 managers) for GW11-12, from the app's cache var/seasons/
    2026-27/cache; frozen pseudonymised (no entry ids) by `snapshot` into data/raw/elite_phase1/squads.json.gz;
  * the original study's files (mgr_summary.json, rnd/*.json) from ~/Downloads/fpl-ladder-project.tgz (read in memory
    with tarfile, never extracted, .pkl members never touched) or the identical copies in Projects/fpl-ladder;
  * bootstrap-static answers saved at eight moments of the GW13 transfer window (app cache, research snapshot, test
    snapshot and copies made while the app was tested), frozen as compact extracts;
  * the frozen 2026-27 player data in data/raw/2026-27, the decision rows (common.load), vaastav per-gameweek files of
    2019-20 to 2025-26 (prices and transfers only), source/data/{trend,template,signals,habits}.json.

Run from research/:  .venv/bin/python -I ladderlab/elite_phase1.py [snapshot] [analyse] [report]
(default: analyse and report once data/raw/elite_phase1 exists; `snapshot` must be asked for, needs the app cache, refuses
to replace frozen squads when any are missing from the cache, and keeps frozen bootstrap snapshots whose sources are gone).
"""
import datetime
import gzip
import hashlib
import io
import json
import math
import os
import sys
import tarfile
import time

_RESEARCH = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _RESEARCH not in sys.path:
    sys.path.insert(0, _RESEARCH)

import numpy as np                     # noqa: E402
import pandas as pd                    # noqa: E402
from scipy import stats                # noqa: E402

from ladderlab import common, panel, paths, v2, v5_1, v5_3rules      # noqa: E402

SEASON = '2026-27'
OWN_DENOM = 11.3e6                     # the engine's number of managers for 2026-27 shares (features.OWN_DENOM_CURRENT)
OWNER_FLOOR = 0.1                      # % of all managers: floor of the base of "% of owners" figures
SEED = 20261130
B = 2000                               # bootstrap replicates

RAW_EP = os.path.join(paths.RAW, 'elite_phase1')
DEFS = os.path.join(paths.OUT, 'elite_phase1_definitions.json')
DEFS_SHA = None                        # filled on first check; the file must not change once section E has run
OUT_JSON = os.path.join(paths.TABLES, 'elite_phase1.json')
REPORT = os.path.join(paths.RESEARCH, 'elite_phase1.html')

API = 'https://fantasy.premierleague.com/api/'
VAR_CACHE = os.path.join(paths.APP_VAR, 'seasons', SEASON, 'cache')
REF = os.path.join(paths.SERVER, 'reference')
TGZ = os.path.expanduser('~/Downloads/fpl-ladder-project.tgz')
SIBLING = os.path.join(os.path.dirname(paths.PROJECT), 'fpl-ladder', 'source', 'data')
ORIGINAL_FILES = {             # original-study files used, with their sha256 (identical in the tgz and the sibling copy)
    'mgr_summary.json': 'd717bd26f99df343',
    'rnd/proven.json': 'a5c88128126b4d14',
    'rnd/elite.json': '4906559020a6b202',
    'rnd/elite12.json': '6ed854bcd5886517',
    'rnd/bench.json': 'f69c9e2d944973d6',
    'adopt_summary.json': '67cb35a405435737',
    'smart.json': '2dd08556788acbc7',
}
# Bootstrap-static answers known to exist on disk from the GW13 transfer window.  The scratch copies were made while
# the app was tested on 28-29 Nov 2026 (session scratchpad); `snapshot` freezes compact extracts so that later runs do
# not need them.
SCRATCH = 'data/scratchpad'
BOOT_SOURCES = [
    os.path.join(paths.PROJECT, 'tests', 'engine', 'snapshot', 'data', 'bootstrap.json'),
    os.path.join(VAR_CACHE, '1e', '56b5a0a729f818299c547b16026cff1b846a2170.json'),
    os.path.join(SCRATCH, 'e2e-squads', 'var-vv4ye3bu', 'cache', '_current', '1e', '56b5a0a729f818299c547b16026cff1b846a2170.json'),
    os.path.join(SCRATCH, 'probe2', 'bootstrap.json'),
    os.path.join(SCRATCH, 'varcopy', 'cache', '_current', '1e', '56b5a0a729f818299c547b16026cff1b846a2170.json'),
    os.path.join(SCRATCH, 'varcopy2', 'cache', '_current', '1e', '56b5a0a729f818299c547b16026cff1b846a2170.json'),
    os.path.join(paths.CURRENT, 'bootstrap.json'),
    os.path.join(paths.APP_VAR, 'cache', '_current', '1e', '56b5a0a729f818299c547b16026cff1b846a2170.json'),
]
BOOT_FIELDS = ('id', 'web_name', 'team', 'element_type', 'now_cost', 'cost_change_event', 'cost_change_event_fall',
               'cost_change_start', 'selected_by_percent', 'transfers_in_event', 'transfers_out_event', 'transfers_in',
               'transfers_out', 'form', 'status', 'chance_of_playing_next_round', 'chance_of_playing_this_round', 'news',
               'news_added', 'ep_next', 'price_change_percent', 'price_change_hourly_rate', 'price_change_locked_until',
               'price_change_calibrating', 'price_change_projections')


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def utcnow():
    return datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def dump(obj, path):
    paths.ensure(os.path.dirname(path))
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as fh:
        json.dump(obj, fh, indent=1, ensure_ascii=False, default=_json_default)
    os.replace(tmp, path)


def _json_default(o):
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating,)):
        return None if not np.isfinite(o) else float(o)
    if isinstance(o, np.ndarray):
        return o.tolist()
    if isinstance(o, (pd.Timestamp, datetime.datetime)):
        return o.isoformat()
    raise TypeError(type(o))


def clean(o):
    """JSON-safe copy: NaN/inf -> None, numpy scalars -> Python."""
    if isinstance(o, dict):
        return {str(k): clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [clean(v) for v in o]
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (float, np.floating)):
        return None if not np.isfinite(o) else round(float(o), 6)
    if isinstance(o, np.bool_):
        return bool(o)
    return o


# ===================================================================================== sources (read-only) ==========
def cache_entry(url):
    """An answer of the app's cache, read directly (the app's FplClient.cached() deletes bad entries; this never writes)."""
    h = hashlib.sha256(url.encode()).hexdigest()
    p = os.path.join(VAR_CACHE, h[:2], h[2:42] + '.json')
    if not os.path.exists(p):
        return None
    with open(p, encoding='utf-8') as fh:
        return json.load(fh)


def original_json(name):
    """An original-study JSON file: from the tgz (in memory) or the sibling copy, checked against its sha256 prefix."""
    raw = None
    if os.path.exists(TGZ):
        with tarfile.open(TGZ, 'r:gz') as t:
            try:
                raw = t.extractfile('data/' + name).read()
            except KeyError:
                raw = None
    if raw is None and os.path.exists(os.path.join(SIBLING, name)):
        with open(os.path.join(SIBLING, name), 'rb') as fh:
            raw = fh.read()
    if raw is None:
        raise FileNotFoundError(name)
    got = hashlib.sha256(raw).hexdigest()
    if not got.startswith(ORIGINAL_FILES[name]):
        raise ValueError(f'{name}: sha256 {got[:16]} != {ORIGINAL_FILES[name]}')
    return json.loads(raw)


def _read_json(path):
    with open(path, encoding='utf-8') as fh:
        return json.load(fh)


# ===================================================================================== snapshot =====================
def snapshot():
    """Freeze pseudonymised squads, compact bootstrap snapshots and original-study summaries into data/raw/elite_phase1.
    Entry ids are replaced by sequential codes (sorted by entry id); team and manager names are never read."""
    paths.ensure(RAW_EP)
    man = {'created_utc': utcnow(), 'fpl_api_requests': 0, 'downloads': 0, 'files': {}}
    # --- panels
    adopt = _read_json(os.path.join(REF, 'adopt_panel.json'))
    proven = _read_json(os.path.join(REF, 'proven_panel.json'))
    assert adopt['season'] == SEASON and proven['season'] == SEASON
    msum = {r['entry']: r for r in original_json('mgr_summary.json')}
    p12 = proven['panels']['12']
    entries = sorted(set(adopt['entries']) | set(p12))
    code = {e: f'm{j:04d}' for j, e in enumerate(entries)}
    panels_of = {}
    for e in adopt['entries']:
        panels_of.setdefault(e, []).append({'Top 200': 'T200', 'Rank 100k-1M': 'R500'}[msum[e]['group']])
    for e in p12:
        panels_of.setdefault(e, []).append('P12')
    managers, missing, chips = [], 0, {}
    for e in entries:
        gws = range(3, 13) if any(p in ('T200', 'R500') for p in panels_of[e]) else (11, 12)
        rec = {'m': code[e], 'panels': panels_of[e], 'gws': {}}
        if e in msum:
            s = msum[e]
            rec['summary_gw11'] = {k: s[k] for k in ('total', 'transfers', 'hits', 'chips_used', 'captain_bonus', 'value', 'bench')}
        for g in gws:
            ent = cache_entry(f'{API}entry/{e}/event/{g}/picks/')
            if ent is None:
                missing += 1
                continue
            if ent['status'] != 200:
                rec['gws'][str(g)] = {'status': ent['status']}
                continue
            b = ent['body']
            eh = b.get('entry_history') or {}
            chips[b.get('active_chip')] = chips.get(b.get('active_chip'), 0) + 1
            rec['gws'][str(g)] = {'s': sorted(x['element'] for x in b['picks']), 'chip': b.get('active_chip'),
                                  'rank': eh.get('overall_rank'), 'pts': eh.get('points'), 'total': eh.get('total_points'),
                                  'tr': eh.get('event_transfers'), 'hit': eh.get('event_transfers_cost'),
                                  'cap': next((x['element'] for x in b['picks'] if x.get('is_captain')), None)}
        managers.append(rec)
    sq = {'about': 'Squads of the original study\'s 700-manager panel (T200 = top 200 overall, R500 = 500 ranked about '
                   '100k-1M, both chosen with hindsight around GW11; GW3-12) and of the GW12 proven panel (P12: top tenth of '
                   '14,207 active sampled managers by points through GW11; GW11-12). Pseudonymised: codes are positions in '
                   'the sorted list of entry ids; ids and names are not stored.',
          'season': SEASON, 'managers': managers}
    p = os.path.join(RAW_EP, 'squads.json.gz')
    if missing and os.path.exists(p):
        raise RuntimeError(f'snapshot: {missing} squads missing from the app cache; keeping the frozen {p}')
    with gzip.open(p, 'wt', encoding='utf-8') as fh:
        json.dump(sq, fh, separators=(',', ':'))
    man['files']['squads.json.gz'] = {'sha256': sha256(p), 'managers': len(managers), 'missing_squads': missing,
                                      'chips': {str(k): v for k, v in chips.items()},
                                      'source': 'var/seasons/2026-27/cache (read directly, read-only)'}
    # --- proven panel turnover and the original study's panels (aggregates only)
    pan = {int(k): set(v) for k, v in proven['panels'].items()}
    adopt_set = set(adopt['entries'])
    el = original_json('rnd/elite.json')
    el12 = original_json('rnd/elite12.json')
    turnover = {'proven_overlap_with_previous_week': {g: len(pan[g] & pan[g - 1]) for g in range(5, 13)},
                'proven_size': {g: len(pan[g]) for g in pan},
                'proven_gw4_still_in_gw12': len(pan[4] & pan[12]),
                'proven_ever': len(set().union(*pan.values())),
                'adopt_in_any_proven': len(adopt_set & set().union(*pan.values())),
                'elite_sizes': {k: len(v) for k, v in el.items()}, 'elite12_size': len(el12),
                'elite_overlap_with_previous_week': {int(k): len(set(el[k]) & set(el[str(int(k) - 1)])) for k in el if str(int(k) - 1) in el},
                'elite_in_proven_same_week': {int(k): len(set(el[k]) & pan.get(int(k), set())) for k in el}}
    orig = {'bench': original_json('rnd/bench.json'), 'adopt_summary': original_json('adopt_summary.json'),
            'smart_meta': original_json('smart.json').get('meta'), 'turnover': turnover,
            'mgr_summary_groups': {g: sum(1 for r in msum.values() if r['group'] == g) for g in sorted({r['group'] for r in msum.values()})},
            'mgr_summary_keys': sorted(next(iter(msum.values())).keys())}
    p = os.path.join(RAW_EP, 'original_summary.json')
    dump(orig, p)
    man['files']['original_summary.json'] = {'sha256': sha256(p), 'source': {n: ('tgz ' + TGZ if os.path.exists(TGZ) else SIBLING) for n in ORIGINAL_FILES},
                                             'tgz_sha256': sha256(TGZ) if os.path.exists(TGZ) else None}
    # --- bootstrap snapshots of the GW13 window
    snaps, seen = [], set()
    for src in BOOT_SOURCES:
        if not os.path.exists(src):
            continue
        d = _read_json(src)
        b = d['body'] if isinstance(d, dict) and 'body' in d else d
        st = (b.get('game_config') or {}).get('status', {}).get('price_change_last_updated')
        key = (st, b.get('total_players'))
        if key in seen:
            continue
        seen.add(key)
        snaps.append({'source': src.replace(SCRATCH, '<session scratchpad>').replace(paths.PROJECT, '<project>'),
                      'source_sha256': sha256(src),
                      'fetched_at': d.get('fetched_at') if isinstance(d, dict) and 'body' in d else None,
                      'price_change_last_updated': st, 'total_players': b.get('total_players'),
                      'price_change_deadlines': (b.get('game_config') or {}).get('settings', {}).get('price_change_deadlines'),
                      'events': [{k: e.get(k) for k in ('id', 'deadline_time', 'is_current', 'is_next', 'finished', 'data_checked',
                                                          'transfers_made', 'average_entry_score')} for e in b['events']],
                      'game_settings': {k: b['game_settings'].get(k) for k in ('transfers_sell_on_fee', 'element_sell_at_purchase_price',
                                                                               'stats_form_days', 'squad_total_spend', 'max_extra_free_transfers')},
                      'elements': [{k: e.get(k) for k in BOOT_FIELDS} for e in b['elements']]})
    p = os.path.join(RAW_EP, 'bootstrap_snapshots.json.gz')
    if os.path.exists(p):                       # never lose a frozen snapshot whose source has since disappeared
        with gzip.open(p, 'rt', encoding='utf-8') as fh:
            for s in json.load(fh)['snapshots']:
                if (s['price_change_last_updated'], s['total_players']) not in seen:
                    seen.add((s['price_change_last_updated'], s['total_players']))
                    snaps.append(s)
    snaps.sort(key=lambda s: s['price_change_last_updated'] or '')
    with gzip.open(p, 'wt', encoding='utf-8') as fh:
        json.dump({'about': 'Compact extracts of bootstrap-static answers saved during the GW13 transfer window '
                            '(GW12 deadline 27 Nov 18:30 UTC, GW13 deadline 1 Dec 18:30 UTC).', 'snapshots': snaps}, fh, separators=(',', ':'))
    man['files']['bootstrap_snapshots.json.gz'] = {'sha256': sha256(p), 'snapshots': len(snaps),
                                                   'times': [s['price_change_last_updated'] for s in snaps]}
    dump(man, os.path.join(RAW_EP, 'MANIFEST.json'))
    print(json.dumps({k: (v if k != 'files' else {f: {kk: vv for kk, vv in x.items() if kk in ('managers', 'missing_squads', 'snapshots', 'times')} for f, x in v.items()}) for k, v in man.items()}, indent=1))
    return man


# ===================================================================================== foundation ===================
PANELS = ('T200', 'R500', 'P12')
PANEL_NAME = {'T200': 'Top 200 overall (chosen ~GW11, hindsight)', 'R500': 'Ranked 100k-1M (chosen ~GW11, hindsight)',
              'P12': 'Proven panel for GW12 (top tenth of a random sample through GW11; no hindsight)',
              'PROVEN_TREND': 'Proven panels GW4-12, 93 players listed at GW12 (trend.json)'}
SQ_GWS = {'T200': list(range(3, 13)), 'R500': list(range(3, 13)), 'P12': [11, 12]}


class Squads:
    """Pseudonymised squads.  sq[(m, g)] = frozenset of element ids, or None for a Free Hit week (deep.py's rule: a Free
    Hit squad is not the manager's team); missing key = not fetched."""

    def __init__(self):
        with gzip.open(os.path.join(RAW_EP, 'squads.json.gz'), 'rt', encoding='utf-8') as fh:
            d = json.load(fh)
        self.managers = d['managers']
        self.sq, self.meta = {}, {}
        self.members = {p: [] for p in PANELS}
        for r in self.managers:
            for p in r['panels']:
                self.members[p].append(r['m'])
            for g, x in r['gws'].items():
                if 's' not in x:
                    continue
                g = int(g)
                self.sq[(r['m'], g)] = None if x['chip'] == 'freehit' else frozenset(x['s'])
                self.meta[(r['m'], g)] = x
        self.summary = {r['m']: r.get('summary_gw11') for r in self.managers}

    def own(self, panel, g, members=None):
        """(Series element -> % of the panel's non-Free-Hit squads holding him, n squads)."""
        c, n = {}, 0
        for m in (members or self.members[panel]):
            s = self.sq.get((m, g))
            if s is None:
                continue
            n += 1
            for i in s:
                c[i] = c.get(i, 0) + 1
        return pd.Series({i: 100.0 * v / n for i, v in c.items()}, dtype=float), n

    def change(self, panel, g0, g1, members=None):
        """Same-manager change g0 -> g1 in percentage points (managers with non-Free-Hit squads in both weeks)."""
        a, b, n = {}, {}, 0
        for m in (members or self.members[panel]):
            s0, s1 = self.sq.get((m, g0)), self.sq.get((m, g1))
            if s0 is None or s1 is None:
                continue
            n += 1
            for i in s1:
                a[i] = a.get(i, 0) + 1
            for i in s0:
                b[i] = b.get(i, 0) + 1
        keys = set(a) | set(b)
        return pd.Series({i: 100.0 * (a.get(i, 0) - b.get(i, 0)) / n for i in keys}, dtype=float), n


def ownership_tables(S):
    """own[p][g], chg[p][g] (window g: g-1 -> g), chg3[p][g] (g -> g+3) as DataFrames element x gameweek, with n."""
    out = {}
    for p in PANELS:
        gws = SQ_GWS[p]
        own = {g: S.own(p, g) for g in gws}
        chg = {g: S.change(p, g - 1, g) for g in gws if g - 1 in gws}
        chg3 = {g: S.change(p, g, g + 3) for g in gws if g + 3 in gws}
        out[p] = {'own': pd.DataFrame({g: v[0] for g, v in own.items()}).fillna(0.0),
                  'chg': pd.DataFrame({g: v[0] for g, v in chg.items()}).fillna(0.0),
                  'chg3': pd.DataFrame({g: v[0] for g, v in chg3.items()}).fillna(0.0),
                  'n': {g: v[1] for g, v in own.items()}, 'n_chg': {g: v[1] for g, v in chg.items()},
                  'n_chg3': {g: v[1] for g, v in chg3.items()}}
    return out


def proven_trend():
    """trend.json: proven ownership OWN[g] (each week's own panel) for the 93 players listed at GW12."""
    T = pd.DataFrame(_read_json(os.path.join(paths.PROJECT, 'source', 'data', 'trend.json'))['rows'])
    own = T.pivot_table(index='id', columns='gw', values='proven', aggfunc='first')
    return own, T


def deadlines(last=14):
    b = panel.bootstrap()
    return {e['id']: pd.Timestamp(e['deadline_time']) for e in b['events'] if e['id'] <= last}


def form_table(R, fx, dl):
    """FPL form at each deadline: points in the team's finished matches with kickoff in the 30 days before the moment,
    divided by the number of those team matches (0 if none).  Reproduces bootstrap `form` for all 462 players in the
    snapshots of 29 Nov 21:35 and 30 Nov 11:05 (checked in check_form())."""
    fxd = fx[fx.done].copy()
    fxd['ko'] = pd.to_datetime(fxd.kickoff_time, utc=True)
    Rk = R.copy()
    Rk['ko'] = pd.to_datetime(Rk.kickoff, utc=True)
    Rk = Rk.sort_values('ko')
    hist = {i: (g.ko.dt.tz_convert(None).to_numpy(), g.team.to_numpy(), g.cur_team.iloc[-1]) for i, g in Rk.groupby('element')}
    out = {}
    for k, T in dl.items():
        lo = T - pd.Timedelta(days=30)
        tm = fxd[(fxd.ko >= lo) & (fxd.ko < T)]
        nmatch = pd.concat([tm.team_h, tm.team_a]).value_counts().to_dict()
        pts = Rk[(Rk.ko >= lo) & (Rk.ko < T)].groupby('element').pts.sum()
        for i, (kos, teams, cur) in hist.items():
            j = np.searchsorted(kos, T.tz_convert(None).to_datetime64(), side='left') - 1   # his team then: last match before it
            t = teams[j] if j >= 0 else teams[0]
            n = nmatch.get(t, 0)
            out[(i, k)] = round(float(pts.get(i, 0)) / n, 1) if n else 0.0
    return pd.Series(out)


def check_form(F, snaps):
    """Reconstructed form vs the bootstrap `form` field for snapshots taken after the last finished match."""
    R = panel.fixture_rows(SEASON)
    fx = panel.fixtures(SEASON)
    res = []
    for s in snaps:
        T = pd.Timestamp(s['price_change_last_updated'])
        if T < pd.Timestamp('2026-11-29T21:00:00Z'):
            continue                        # GW12 matches still being played or bonus not yet added
        f = form_table(R, fx, {99: T})
        ok = tot = 0
        for e in s['elements']:
            v = f.get((e['id'], 99))
            if v is None:
                continue
            tot += 1
            ok += abs(v - float(e['form'])) < 0.051
        res.append({'snapshot': s['price_change_last_updated'], 'players': tot, 'exact_to_0.1': ok})
    return res


def load_snapshots():
    with gzip.open(os.path.join(RAW_EP, 'bootstrap_snapshots.json.gz'), 'rt', encoding='utf-8') as fh:
        return json.load(fh)['snapshots']


def labels_2026(D):
    """v1 (with the app's '–' split) and v5.3 labels, v5 level, for the 2026-27 decision rows."""
    C = D[D.season == SEASON].copy()
    C['v1_label'] = v2.v1_labels(C)
    ref = v5_3rules.ladder(v5_1.rows_of(C))
    C['v53_label'] = [r['label'] for r in ref]
    C['v5_level'] = [float(r['level']) if r['level'] is not None and r['level'] == r['level'] else np.nan for r in ref]
    return C


def foundation():
    """Everything the sections share: squads, ownership tables, per-gameweek player series, decision rows with extra
    signals and panel targets."""
    t0 = time.time()
    S = Squads()
    O = ownership_tables(S)
    PT, PTrows = proven_trend()
    D = common.load()
    C = labels_2026(D)
    R = panel.fixture_rows(SEASON)
    fx = panel.fixtures(SEASON)
    P = panel.player_gw(R)
    TG = panel.team_gw(R, fx)
    dl = deadlines()
    F = form_table(R, fx, dl)
    # --- per-gameweek series (one row per player and round; blank gameweeks absent)
    P = P.sort_values(['element', 'round']).copy()
    P['g'] = P['round'].astype(int)
    prev = P.groupby('element').shift(1)
    contiguous = (P.g - prev.g) == 1
    P['own_all'] = 100 * P.selected / OWN_DENOM
    P['tin_w'] = 100 * P.t_in / OWN_DENOM
    P['tout_w'] = 100 * P.t_out / OWN_DENOM
    P['net_w'] = 100 * P.t_bal / OWN_DENOM
    floor = OWNER_FLOOR * OWN_DENOM / 100          # "% of owners" is unstable for nearly unowned players: floor the base
    P['net_owners_w'] = (100 * P.t_bal / prev.selected.clip(lower=floor)).where(contiguous)
    P['tin_owners_w'] = (100 * P.t_in / prev.selected.clip(lower=floor)).where(contiguous)
    P['tout_owners_w'] = (100 * P.t_out / prev.selected.clip(lower=floor)).where(contiguous)
    P['dc_w'] = (100 * (P.selected - prev.selected) / OWN_DENOM).where(contiguous)
    P['dprice_w'] = ((P.value - prev.value) / 10).where(contiguous)
    P['price_w'] = P.value / 10
    P['net_owners_accel'] = P.net_owners_w - P.groupby('element').net_owners_w.shift(1)
    P['tin_accel_w'] = P.tin_w - P.groupby('element').tin_w.shift(1)
    P['xgi90_w'] = 90 * P.xgi / P.minutes.clip(lower=90)
    team_g = TG[TG.done].groupby(['team', 'event']).agg(team_xg_w=('team_xg', 'sum'), team_xga_w=('team_xgc', 'sum')).reset_index()
    P = P.merge(team_g, left_on=['team', 'g'], right_on=['team', 'event'], how='left').drop(columns='event')
    P['form_dl'] = [F.get((i, g)) for i, g in zip(P.element, P.g)]       # form at deadline g (matches before it)
    # --- decision rows (row g: known before deadline g+1) with extra signals
    key = P.set_index(['element', 'g'])
    def lag(col, k):
        return [key[col].get((i, g - k), np.nan) for i, g in zip(C.element, C.g)]
    C['form'] = [F.get((i, g + 1), np.nan) for i, g in zip(C.element, C.g)]            # form at deadline g+1
    xs = {(i, g): (x, m) for i, g, x, m in zip(P.element, P.g, P.xgi, P.minutes)}
    def per90_prev3(i, g):
        rows_ = [xs[(i, r)] for r in (g - 5, g - 4, g - 3) if (i, r) in xs]
        if not rows_:
            return np.nan
        return 90 * sum(x for x, _ in rows_) / max(sum(m for _, m in rows_), 90)
    C['xgi90_prev3'] = [per90_prev3(i, g) for i, g in zip(C.element, C.g)]
    st = {(i, g): s for i, g, s in zip(P.element, P.g, P.starts)}
    C['starts_prev3'] = [sum(st.get((i, r), 0) for r in (g - 5, g - 4, g - 3)) if any((i, r) in st for r in (g - 5, g - 4, g - 3)) else np.nan
                         for i, g in zip(C.element, C.g)]
    C['dxgi90_3v3'] = C.xgi90_3 - C.xgi90_prev3
    C['dxgi90_3vS'] = C.xgi90_3 - C.xgi90_season
    C['dmins'] = C.mins_3 - C.mins_prev3
    C['dstarts'] = C.starts_3 - C.starts_prev3
    C['team_xg_trend'] = C.team_xg_3 - C.team_xg_pg
    C['team_xga_trend'] = C.team_xgc_3 - C.team_xgc_pg
    C['tin_prev'] = lag('tin_w', 1)
    C['tin_accel'] = C.tin_pct - C.tin_prev
    C['net_owner_pct'] = lag('net_owners_w', 0)            # replaces the research column: same idea, floored base
    C['net_owner_prev'] = lag('net_owners_w', 1)
    C['net_owner_accel'] = C.net_owner_pct - C.net_owner_prev
    C['dprice_w'] = lag('dprice_w', 0)                     # price change during window g
    C['dc_w'] = lag('dc_w', 0)
    C['net_all'] = C.crowd_net_prev                        # net transfers in window g, % of all managers
    C['bps_3'] = C.bps_3.astype(float)
    # --- panel ownership and targets
    for p in ('T200', 'R500', 'P12'):
        own, chg, chg3 = O[p]['own'], O[p]['chg'], O[p]['chg3']
        def get(df, i, g):
            if g not in df.columns:
                return np.nan
            return float(df[g].get(i, 0.0))
        C[f'own_{p}'] = [get(own, i, g) for i, g in zip(C.element, C.g)]
        C[f'chg_{p}'] = [get(chg, i, g) for i, g in zip(C.element, C.g)]               # window g (already happened)
        C[f'next1_{p}'] = [get(chg, i, g + 1) for i, g in zip(C.element, C.g)]         # window g+1 (target)
        C[f'next3_{p}'] = [get(chg3, i, g) for i, g in zip(C.element, C.g)]            # g -> g+3 (target)
    C['own_PT'] = [float(PT[g].get(i, np.nan)) if g in PT.columns else np.nan for i, g in zip(C.element, C.g)]
    C['next1_PT'] = [float(PT[g + 1].get(i, np.nan) - PT[g].get(i, np.nan)) if (g + 1) in PT.columns and g in PT.columns else np.nan
                     for i, g in zip(C.element, C.g)]
    C['pid'] = C.element
    print(f'foundation: {len(C)} decision rows, {P.element.nunique()} players, {time.time() - t0:.1f}s')
    return {'S': S, 'O': O, 'PT': PT, 'PTrows': PTrows, 'D': D, 'C': C, 'P': P, 'R': R, 'fx': fx, 'TG': TG, 'dl': dl, 'F': F}


# ===================================================================================== statistics helpers ===========
def boot_weights(players, gws=None, nb=B, seed=SEED):
    """Bootstrap row weights (nb x n).  With gws: pigeonhole (player weight x gameweek weight), else player clusters."""
    pc, pu = pd.factorize(np.asarray(players))
    rng = np.random.default_rng(seed)
    U = rng.multinomial(len(pu), np.full(len(pu), 1 / len(pu)), size=nb).astype(float)
    W = U[:, pc]
    if gws is not None:
        wc, wu = pd.factorize(np.asarray(gws))
        V = rng.multinomial(len(wu), np.full(len(wu), 1 / len(wu)), size=nb).astype(float)
        W = W * V[:, wc]
    return W


def pct_ci(reps):
    r = np.asarray(reps, float)
    r = r[np.isfinite(r)]
    return (float(np.percentile(r, 2.5)), float(np.percentile(r, 97.5))) if len(r) > 10 else (np.nan, np.nan)


def wmean(W, y, mask=None):
    y = np.asarray(y, float)
    if mask is not None:
        W, y = W[:, mask], y[mask]
    with np.errstate(invalid='ignore', divide='ignore'):
        return (W @ y) / W.sum(1)


def mean_ci(y, players, gws=None, mask=None, W=None):
    y = np.asarray(y, float)
    ok = np.isfinite(y) if mask is None else (np.isfinite(y) & mask)
    if ok.sum() == 0:
        return {'n': 0, 'mean': np.nan, 'lo': np.nan, 'hi': np.nan}
    if W is None:
        W = boot_weights(np.asarray(players)[ok], None if gws is None else np.asarray(gws)[ok])
        lo, hi = pct_ci(wmean(W, y[ok]))
    else:
        lo, hi = pct_ci(wmean(W, np.where(ok, y, 0.0), ok))
    return {'n': int(ok.sum()), 'players': int(pd.Series(np.asarray(players)[ok]).nunique()), 'mean': float(y[ok].mean()), 'lo': lo, 'hi': hi}


def diff_ci(y, mA, mB, players, gws=None, scale=1.0, W=None):
    """mean(y | A) - mean(y | B), divided by scale, with a bootstrap interval (shared weights over all rows)."""
    y = np.asarray(y, float)
    ok = np.isfinite(y)
    mA, mB = np.asarray(mA) & ok, np.asarray(mB) & ok
    if mA.sum() == 0 or mB.sum() == 0:
        return {'nA': int(mA.sum()), 'nB': int(mB.sum()), 'diff': np.nan, 'lo': np.nan, 'hi': np.nan}
    if W is None:
        W = boot_weights(players, gws)
    yy = np.where(ok, y, 0.0)
    reps = (wmean(W, yy, mA) - wmean(W, yy, mB)) / scale
    lo, hi = pct_ci(reps)
    return {'nA': int(mA.sum()), 'nB': int(mB.sum()), 'meanA': float(y[mA].mean()), 'meanB': float(y[mB].mean()),
            'diff': float((y[mA].mean() - y[mB].mean()) / scale), 'lo': lo, 'hi': hi}


def wpearson(W, x, y):
    sw = W.sum(1)
    mx, my = W @ x / sw, W @ y / sw
    cxy = W @ (x * y) / sw - mx * my
    vx, vy = W @ (x * x) / sw - mx ** 2, W @ (y * y) / sw - my ** 2
    with np.errstate(invalid='ignore', divide='ignore'):
        return cxy / np.sqrt(vx * vy)


def spearman_ci(x, y, players, gws=None):
    x, y = np.asarray(x, float), np.asarray(y, float)
    ok = np.isfinite(x) & np.isfinite(y)
    x, y = x[ok], y[ok]
    if len(x) < 10:
        return {'n': int(len(x)), 'rho': np.nan, 'lo': np.nan, 'hi': np.nan}
    rx, ry = stats.rankdata(x), stats.rankdata(y)
    W = boot_weights(np.asarray(players)[ok], None if gws is None else np.asarray(gws)[ok])
    lo, hi = pct_ci(wpearson(W, rx, ry))
    return {'n': int(len(x)), 'rho': float(stats.spearmanr(x, y)[0]), 'lo': lo, 'hi': hi}


def week_rank(df, col, wcol):
    """Percentile rank within each week (ties averaged), centred on 0."""
    return df.groupby(wcol)[col].rank(pct=True) - 0.5


def wls_coef(W, X, y):
    """Weighted least squares coefficients for each bootstrap weight row (nb x k)."""
    out = np.empty((W.shape[0], X.shape[1]))
    for b in range(W.shape[0]):
        w = W[b]
        XtW = X.T * w
        try:
            out[b] = np.linalg.solve(XtW @ X, XtW @ y)
        except np.linalg.LinAlgError:
            out[b] = np.nan
    return out


def auc_reps(y, s, W):
    """Weighted AUC for every bootstrap weight row at once (ties count one half)."""
    y, s = np.asarray(y).astype(int), np.asarray(s, float)
    ok = np.isfinite(s)
    y, s, W = y[ok], s[ok], W[:, ok]
    order = np.argsort(s, kind='mergesort')
    ss, ys, Wd = s[order], y[order], W[:, order]
    starts = np.r_[0, np.flatnonzero(ss[1:] != ss[:-1]) + 1]
    negG = np.add.reduceat(Wd * (ys == 0), starts, axis=1)
    posG = np.add.reduceat(Wd * (ys == 1), starts, axis=1)
    below = np.cumsum(negG, axis=1) - negG
    with np.errstate(invalid='ignore', divide='ignore'):
        return (posG * (below + 0.5 * negG)).sum(1) / (posG.sum(1) * negG.sum(1))


def _auc_parts(y, s, W):
    order = np.argsort(s, kind='mergesort')
    ss, ys, Wd = s[order], y[order], W[:, order]
    starts = np.r_[0, np.flatnonzero(ss[1:] != ss[:-1]) + 1]
    negG = np.add.reduceat(Wd * (ys == 0), starts, axis=1)
    posG = np.add.reduceat(Wd * (ys == 1), starts, axis=1)
    below = np.cumsum(negG, axis=1) - negG
    return (posG * (below + 0.5 * negG)).sum(1), posG.sum(1) * negG.sum(1)


def auc_strat_reps(y, s, week, W=None):
    """Within-week (stratified) AUC: positives are compared only with negatives of the same gameweek, which is the decision
    the user faces; pooling held-out scores across weeks with different base rates biases leave-one-week-out AUCs."""
    y, s, week = np.asarray(y).astype(int), np.asarray(s, float), np.asarray(week)
    ok = np.isfinite(s)
    y, s, week = y[ok], s[ok], week[ok]
    W = np.ones((1, len(y))) if W is None else W[:, ok]
    num = np.zeros(W.shape[0])
    den = np.zeros(W.shape[0])
    for w in np.unique(week):
        m = week == w
        if y[m].min() == y[m].max():
            continue
        a, b = _auc_parts(y[m], s[m], W[:, m])
        num += a
        den += b
    with np.errstate(invalid='ignore', divide='ignore'):
        return num / den


def auc_strat(y, s, week):
    return float(auc_strat_reps(y, s, week)[0])


def auc(y, s, w=None):
    from sklearn.metrics import roc_auc_score
    y, s = np.asarray(y), np.asarray(s, float)
    ok = np.isfinite(s)
    if w is not None:
        w = np.asarray(w)[ok]
    if len(np.unique(y[ok])) < 2:
        return np.nan
    return float(roc_auc_score(y[ok], s[ok], sample_weight=w))


# ===================================================================================== section A ====================
def section_A(F):
    S, O = F['S'], F['O']
    snaps = load_snapshots()
    orig = _read_json(os.path.join(RAW_EP, 'original_summary.json'))
    ranks = {}
    for p in PANELS:
        for g in SQ_GWS[p]:
            r = [S.meta[(m, g)]['rank'] for m in S.members[p] if (m, g) in S.meta and S.meta[(m, g)].get('rank')]
            fh = sum(1 for m in S.members[p] if (m, g) in S.sq and S.sq[(m, g)] is None)
            if r:
                r = np.sort(r)
                ranks.setdefault(p, {})[g] = {'squads': len(r), 'free_hit': fh, 'rank_median': float(np.median(r)),
                                              'rank_p10': float(np.percentile(r, 10)), 'rank_p90': float(np.percentile(r, 90)),
                                              'rank_min': int(r[0]), 'rank_max': int(r[-1]),
                                              'top_0_1pct': int((r <= 11351).sum()), 'top_1pct': int((r <= 113513).sum()),
                                              'top_10pct': int((r <= 1135134).sum())}
    PT = F['PT']
    tmpl = pd.DataFrame(_read_json(os.path.join(paths.PROJECT, 'source', 'data', 'template.json'))['rows'])
    sig = _read_json(os.path.join(paths.PROJECT, 'source', 'data', 'signals.json'))['rows']
    hab = _read_json(os.path.join(paths.PROJECT, 'source', 'data', 'habits.json'))['rows']
    histories_cached = []
    for d in os.listdir(VAR_CACHE):
        for f in os.listdir(os.path.join(VAR_CACHE, d)):
            with open(os.path.join(VAR_CACHE, d, f), encoding='utf-8') as fh:
                ent = json.load(fh)
            u = ent.get('url', '')
            if u.endswith('/history/') and '/entry/' in u and ent.get('status') == 200:
                b = ent['body']
                histories_cached.append({'current_gws': len(b.get('current', [])), 'past_seasons': len(b.get('past', [])),
                                         'past_keys': sorted(b['past'][0].keys()) if b.get('past') else [],
                                         'current_keys': sorted(b['current'][0].keys()) if b.get('current') else []})
    trend_players = int(PT.shape[0])
    rows = [
        {'source': 'Adopt panel, top 200 (T200)', 'managers': len(S.members['T200']),
         'how_chosen': 'top 200 of the overall standings when the original study fetched them (pages 1-4, around GW11)', 'hindsight': 'yes, strong: median overall rank 57k at GW3 and 100 at GW11',
         'gameweeks': 'squads GW3-12 (var cache)', 'squads': sum(1 for m in S.members['T200'] for g in range(3, 13) if (m, g) in S.meta),
         'supports': 'weekly same-manager ownership changes for every player, holdings, turnover', 'cannot': 'stand for a top-0.1% panel chosen without hindsight; its moves "worked" by selection'},
        {'source': 'Adopt panel, ranked 100k-1M (R500)', 'managers': len(S.members['R500']),
         'how_chosen': '50 managers on each of the standings pages 2,000, 4,000, ... 20,000 (ranks ~100k, 200k, ... 1M) at the same moment', 'hindsight': 'yes, milder (selected on rank at ~GW11)',
         'gameweeks': 'squads GW3-12', 'squads': sum(1 for m in S.members['R500'] for g in range(3, 13) if (m, g) in S.meta),
         'supports': 'a second, larger fixed panel (top ~1-9%) for the same analyses', 'cannot': 'stand for the top 0.1%'},
        {'source': 'Proven panel for squads GW12 (P12)', 'managers': len(S.members['P12']),
         'how_chosen': 'top tenth (1,420) of 14,207 managers active all season in a random sample of 18,000 entry numbers, ranked by points through GW11', 'hindsight': 'no (one week of selection overlap for its GW11 squads)',
         'gameweeks': 'squads GW11 and GW12 only', 'squads': sum(1 for m in S.members['P12'] for g in (11, 12) if (m, g) in S.meta),
         'supports': 'one week of no-hindsight ownership change (GW11 to GW12) for every player', 'cannot': 'any time series; it is the top ~8%, not the top 0.1% (13 of 1,420 in the top 0.1% at GW11)'},
        {'source': 'Proven panels GW4-11 (ids)', 'managers': 1420,
         'how_chosen': 'as P12, re-ranked every week', 'hindsight': 'no',
         'gameweeks': 'ids for GW4-12 (server/reference/proven_panel.json); their squads for GW3-10 are NOT on disk', 'squads': 0,
         'supports': 'panel turnover only', 'cannot': 'ownership for GW4-11 beyond the 93 players in trend.json'},
        {'source': 'trend.json (proven ownership)', 'managers': 1420,
         'how_chosen': 'each week\'s proven panel', 'hindsight': 'no for the panel; but the 93 players were chosen at GW12 (listed in the original dashboard)',
         'gameweeks': 'GW4-12', 'squads': 0, 'players': trend_players,
         'supports': 'proven ownership levels for 93 players, a check on the hindsight panels', 'cannot': 'players not listed at GW12 (selection on the end state); weekly change mixes panel turnover with real moves'},
        {'source': 'rnd/elite.json, elite12.json (original study)', 'managers': orig['turnover']['elite_sizes'].get('4'),
         'how_chosen': 'top tenth of the 4,776 active managers of the first 6,000-entry sample, by points through g-1', 'hindsight': 'no',
         'gameweeks': 'ids GW4-11 (+ a GW12 list); squads NOT on disk', 'squads': 0,
         'supports': 'nothing beyond turnover', 'cannot': 'ownership'},
        {'source': 'rnd/bench.json', 'managers': orig['bench']['1']['n'],
         'how_chosen': 'all active sampled managers', 'hindsight': 'no', 'gameweeks': 'GW1-11', 'squads': 0,
         'supports': 'weekly median and top-tenth-cutoff scores of active managers', 'cannot': 'anything about players'},
        {'source': 'mgr_summary.json / habits.json', 'managers': sum(orig['mgr_summary_groups'].values()),
         'how_chosen': 'T200, R500 and 50 managers ranked ~5M (standings page 100,000)', 'hindsight': 'yes', 'gameweeks': 'season totals through GW11', 'squads': 0,
         'supports': 'habits (transfers, hits, chips, captaincy) by rank group', 'cannot': 'player-level timing'},
        {'source': 'template.json', 'managers': 1420, 'how_chosen': 'P12 and T200 at GW12', 'hindsight': 'mixed', 'gameweeks': 'GW12',
         'squads': 0, 'players': int(len(tmpl)), 'supports': 'ownership levels of the 40 most-owned players (proven, top 200, everyone)', 'cannot': 'changes'},
        {'source': 'signals.json / adopt_summary.json', 'managers': 700, 'how_chosen': 'the 700 adopt managers; a buy = 5%+ of them added the player in one week',
         'hindsight': 'yes', 'gameweeks': 'GW4-11 buys (decision rows GW3-10)', 'squads': 0, 'players': int(sig[0]['good_managers']),
         'supports': 'the v1 profile of 59 panel buys vs 75 crowd buys', 'cannot': 'a no-hindsight answer'},
        {'source': 'Entry histories in the cache', 'managers': len(histories_cached), 'how_chosen': 'your team and imported teams', 'hindsight': '-',
         'gameweeks': 'season so far + past seasons', 'squads': 0, 'supports': 'shows the `past` field format (season, points, rank, rank %)',
         'cannot': 'any statement about the random sample: its ~18,000 histories are NOT on disk (neither in var/ nor in the original tgz)'},
        {'source': 'Bootstrap snapshots, GW13 window', 'managers': None, 'how_chosen': 'saved by the app and its tests', 'hindsight': '-',
         'gameweeks': f'{len(snaps)} moments, {snaps[0]["price_change_last_updated"][:16]} to {snaps[-1]["price_change_last_updated"][:16]} UTC', 'squads': 0,
         'supports': 'intra-week transfer flows, FPL\'s price-change meter, locks', 'cannot': 'earlier windows'},
    ]
    return {'sources': rows, 'ranks': ranks, 'panel_turnover': orig['turnover'], 'histories_cached': histories_cached,
            'n_own': {p: O[p]['n'] for p in PANELS}, 'n_chg': {p: O[p]['n_chg'] for p in PANELS},
            'trend_players': trend_players, 'template_players': int(len(tmpl)), 'signals_v1': sig, 'habits': hab,
            'bench': orig['bench'], 'adopt_summary': orig['adopt_summary']}


# ===================================================================================== section B ====================
B1_X = (3, 5, 10)
CROWD_COLS = ['dc_w', 'net_w', 'net_owners_w', 'tin_w', 'tout_w', 'dprice_w', 'own_all', 'price_w']


def window_table(F, p):
    """One row per player and transfer window w (4..12; P12: 12) for players with a decision row at w-1: the panel's change
    in window w, its ownership before, and crowd series at windows w-2..w+3."""
    C, P, O = F['C'], F['P'], F['O']
    key = {(i, g): k for k, (i, g) in enumerate(zip(P.element, P.g))}
    arr = {c: P[c].to_numpy() for c in CROWD_COLS}
    lo = min(O[p]['chg'].columns) - 1
    rows = C[(C.g >= lo) & (C.g <= 11)][['element', 'g', 'pos', 'price', 'own_all', 'mins_pg_season']].copy()
    rows['w'] = rows.g + 1
    chg, own = O[p]['chg'], O[p]['own']
    rows['dE'] = [float(chg[w].get(i, 0.0)) if w in chg.columns else np.nan for i, w in zip(rows.element, rows.w)]
    rows['dE_next'] = [float(chg[w + 1].get(i, 0.0)) if (w + 1) in chg.columns else np.nan for i, w in zip(rows.element, rows.w)]
    rows['ownE_before'] = [float(own[w - 1].get(i, 0.0)) for i, w in zip(rows.element, rows.w)]
    for L in range(-2, 4):
        for c in CROWD_COLS:
            rows[f'{c}@{L:+d}'] = [arr[c][key[(i, w + L)]] if (i, w + L) in key else np.nan for i, w in zip(rows.element, rows.w)]
    return rows.dropna(subset=['dE']).reset_index(drop=True)


def own_band(x):
    return np.select([x < 1, x < 5, x < 15], ['<1%', '1-5%', '5-15%'], '15%+')


def section_B1(F):
    out = {}
    snaps = load_snapshots()
    last = snaps[-1]
    tp = last['total_players']
    gw13 = {e['id']: (e['transfers_in_event'] - e['transfers_out_event']) for e in last['elements']}
    for p in ('T200', 'R500', 'P12'):
        Wt = window_table(F, p)
        if p == 'P12':                       # window 13 so far (bootstrap of 30 Nov 11:05, ~2.7 of 4 days)
            Wt['net_w@+1'] = [100 * gw13.get(i, np.nan) / OWN_DENOM for i in Wt.element]
        res = {'windows': sorted(Wt.w.unique().tolist()), 'rows': int(len(Wt)), 'players': int(Wt.element.nunique())}
        Wb = boot_weights(Wt.element, Wt.w)
        ev_tab = []
        for x in B1_X:
            for kind, m in (('rise', Wt.dE >= x), ('fall', Wt.dE <= -x)):
                base = (Wt.dE.abs() < x).to_numpy()
                m = m.to_numpy()
                rec = {'x': x, 'kind': kind, 'events': int(m.sum()), 'players': int(Wt.element[m].nunique())}
                for L in (-1, 0, 1, 2, 3):
                    col = f'net_w@{L:+d}'
                    if col not in Wt or Wt.loc[m, col].notna().sum() == 0:
                        continue
                    y = Wt[col].to_numpy(float)
                    d = diff_ci(y, m, base, Wt.element, Wt.w, W=Wb)
                    pos = np.nanmean(y[m] > 0) if np.isfinite(y[m]).any() else np.nan
                    rec[f'L{L:+d}'] = {'event_mean': d.get('meanA'), 'others_mean': d.get('meanB'), 'diff': d['diff'], 'lo': d['lo'], 'hi': d['hi'],
                                       'n_event': d['nA'], 'share_event_positive': float(pos) if pos == pos else None,
                                       'event_median_owners': float(np.nanmedian(Wt.loc[m, f'net_owners_w@{L:+d}'])) if f'net_owners_w@{L:+d}' in Wt and Wt.loc[m, f'net_owners_w@{L:+d}'].notna().any() else None}
                ev_tab.append(rec)
        res['events'] = ev_tab
        # lead/lag correlation: elite change in window w vs crowd ownership change in window w+L
        rel = ((Wt.own_all >= 0.5) | (Wt.ownE_before >= 1)).to_numpy()
        ll = []
        for L in range(-2, 4):
            col = 'dc_w@{:+d}'.format(L) if not (p == 'P12' and L == 1) else 'net_w@+1'
            if col not in Wt:
                continue
            y = Wt[col].to_numpy(float)
            ok = rel & np.isfinite(y)
            if ok.sum() < 20:
                continue
            r = spearman_ci(Wt.dE[ok], y[ok], Wt.element[ok], Wt.w[ok] if Wt.w[ok].nunique() > 1 else None)
            per_week = [stats.spearmanr(Wt.dE[ok & (Wt.w == w).to_numpy()], y[ok & (Wt.w == w).to_numpy()])[0]
                        for w in sorted(Wt.w[ok].unique()) if (ok & (Wt.w == w).to_numpy()).sum() >= 20]
            r.update({'lag': L, 'mean_weekly_rho': float(np.nanmean(per_week)) if per_week else np.nan, 'weeks': len(per_week),
                      'note': 'window 13 so far (net transfers to 30 Nov 11:05)' if (p == 'P12' and L == 1) else ''})
            ll.append(r)
        res['lead_lag'] = ll
        # does the elite move add to the crowd's own momentum?  within-week percentile ranks, OLS
        if p != 'P12':
            Z = Wt[rel].copy()
            Z = Z.dropna(subset=['dc_w@+0', 'dc_w@+1', 'dE'])
            Z['y'] = week_rank(Z, 'dc_w@+1', 'w')
            Z['x_crowd'] = week_rank(Z, 'dc_w@+0', 'w')
            Z['x_elite'] = week_rank(Z, 'dE', 'w')
            X = np.column_stack([np.ones(len(Z)), Z.x_crowd, Z.x_elite])
            beta = np.linalg.lstsq(X, Z.y.to_numpy(), rcond=None)[0]
            reps = wls_coef(boot_weights(Z.element, Z.w, nb=1000), X, Z.y.to_numpy())
            res['crowd_next_on_elite'] = {'n': int(len(Z)), 'coef_crowd_now': float(beta[1]), 'coef_elite_now': float(beta[2]),
                                          'elite_lo': pct_ci(reps[:, 2])[0], 'elite_hi': pct_ci(reps[:, 2])[1],
                                          'crowd_lo': pct_ci(reps[:, 1])[0], 'crowd_hi': pct_ci(reps[:, 1])[1],
                                          'what': "crowd ownership change next window ~ crowd change this window + panel change this window (within-week percentile ranks)"}
            Z2 = Wt[rel].dropna(subset=['dE_next', 'dE', 'dc_w@+0']).copy()
            Z2['y'] = week_rank(Z2, 'dE_next', 'w')
            Z2['x_elite'] = week_rank(Z2, 'dE', 'w')
            Z2['x_crowd'] = week_rank(Z2, 'dc_w@+0', 'w')
            X2 = np.column_stack([np.ones(len(Z2)), Z2.x_elite, Z2.x_crowd])
            beta2 = np.linalg.lstsq(X2, Z2.y.to_numpy(), rcond=None)[0]
            reps2 = wls_coef(boot_weights(Z2.element, Z2.w, nb=1000), X2, Z2.y.to_numpy())
            res['elite_next_on_crowd'] = {'n': int(len(Z2)), 'coef_elite_now': float(beta2[1]), 'coef_crowd_now': float(beta2[2]),
                                          'crowd_lo': pct_ci(reps2[:, 2])[0], 'crowd_hi': pct_ci(reps2[:, 2])[1],
                                          'elite_lo': pct_ci(reps2[:, 1])[0], 'elite_hi': pct_ci(reps2[:, 1])[1],
                                          'what': 'panel change next window ~ panel change this window + crowd change this window (within-week percentile ranks)'}
        # price rises around panel rises (x = 5): same window, next, next two; baseline standardised by crowd-ownership band
        m = (Wt.dE >= 5).to_numpy()
        base = (Wt.dE.abs() < 5).to_numpy()
        band = own_band(Wt.own_all.to_numpy())
        pr = {}
        for lab, cols in (('same window', ['dprice_w@+0']), ('next window', ['dprice_w@+1']), ('next two windows', ['dprice_w@+1', 'dprice_w@+2']),
                          ('previous window', ['dprice_w@-1'])):
            if not all(c in Wt for c in cols):
                continue
            V = Wt[cols].to_numpy(float)
            okv = np.isfinite(V).all(axis=1)
            rise = (np.nan_to_num(V) > 0).any(axis=1)
            ev_rate = float(rise[m & okv].mean()) if (m & okv).sum() else np.nan
            std = 0.0
            for b_ in np.unique(band[m & okv]):
                share = ((band == b_) & m & okv).sum() / (m & okv).sum()
                bb = (band == b_) & base & okv
                std += share * (rise[bb].mean() if bb.sum() else np.nan)
            pr[lab] = {'n_events': int((m & okv).sum()), 'event_rate': ev_rate, 'baseline_same_ownership': float(std)}
        res['price_rises_after_panel_rise'] = pr
        out[p] = res
    return out


B2_SIGNALS = [
    ('dxgi90_3v3', 'xG+xA per 90: last 3 minus previous 3'), ('dxgi90_3vS', 'xG+xA per 90: last 3 minus season'),
    ('xgi90_3', 'xG+xA per 90, last 3'), ('dmins', 'minutes a game: last 3 minus previous 3'),
    ('dstarts', 'starts: last 3 minus previous 3'), ('mins_3', 'minutes a game, last 3'),
    ('team_xg_trend', 'team xG a game: last 3 minus season'), ('team_xga_trend', 'team xGA a game: last 3 minus season (DEF/GKP)'),
    ('opp_conc_next3', 'goals a game conceded by the next 3 opponents'), ('opp_xg_next3', 'xG a game of the next 3 opponents'),
    ('price', 'price (GBP m)'), ('own_all', 'ownership, all managers (%)'), ('tin_pct', 'crowd transfers in, last window (% of all managers)'),
    ('tin_accel', 'crowd transfers in: last window minus the one before'), ('net_owner_pct', 'crowd net transfers, last window (% of owners)'),
    ('net_owner_accel', 'crowd net (% of owners): last window minus the one before'), ('dprice_w', 'price change in the last window'),
    ('bonus_3', 'bonus points, last 3'), ('bps_3', 'BPS, last 3'), ('form', 'FPL form at the deadline'), ('pts_3', 'points a game, last 3')]


def b2_frame(F, p):
    """Rows = decision row r (known before deadline r+1) with the panel's change in window r+1 and the groups."""
    C, P = F['C'], F['P']
    A = C[(C.g >= 3) & (C.g <= 11)].copy()
    A['w'] = A.g + 1
    A['dE'] = A[f'next1_{p}']
    A['ownE'] = A[f'own_{p}']
    A = A.dropna(subset=['dE']).copy()
    tin_next = P.set_index(['element', 'g']).t_in
    tout_next = P.set_index(['element', 'g']).t_out
    A['tin_w_next'] = [tin_next.get((i, w), np.nan) for i, w in zip(A.element, A.w)]
    A['tout_w_next'] = [tout_next.get((i, w), np.nan) for i, w in zip(A.element, A.w)]
    # crowd's 15 most bought / sold players of window w among all players with a per-gameweek row
    Pw = P[['element', 'g', 't_in', 't_out']]
    top_in = {(i, g) for g, d in Pw.groupby('g') for i in d.nlargest(15, 't_in').element}
    top_out = {(i, g) for g, d in Pw.groupby('g') for i in d.nlargest(15, 't_out').element}
    A['crowd_top_in'] = [(i, w) in top_in for i, w in zip(A.element, A.w)]
    A['crowd_top_out'] = [(i, w) in top_out for i, w in zip(A.element, A.w)]
    A.loc[~A.pos.isin(['DEF', 'GKP']), 'team_xga_trend'] = np.nan
    return A


def logo_auc_gain(A, ycol, sig, base='form', nb=500):
    """Leave-one-gameweek-out logistic regression: AUC of [base] vs [base, sig] on held-out weeks; bootstrap of the gain
    over held-out weeks x players."""
    from sklearn.linear_model import LogisticRegression
    d = A[[ycol, base, sig, 'w', 'element']].copy()
    d = d[np.isfinite(d[base])]
    y = d[ycol].to_numpy().astype(int)
    if y.sum() < 10:
        return None
    pa, pb = np.full(len(d), np.nan), np.full(len(d), np.nan)
    for w in sorted(d.w.unique()):
        tr, te = (d.w != w).to_numpy(), (d.w == w).to_numpy()
        if y[tr].sum() < 5 or len(np.unique(y[tr])) < 2:
            continue
        Xa = d[[base]].to_numpy(float)
        Xb = d[[base, sig]].to_numpy(float)
        med = np.nanmedian(Xb[tr], axis=0)
        Xb = np.where(np.isfinite(Xb), Xb, med)
        mu, sd = Xb[tr].mean(0), Xb[tr].std(0) + 1e-9
        Xa_ = (Xa - mu[:1]) / sd[:1]
        Xb_ = (Xb - mu) / sd
        pa[te] = LogisticRegression(C=1.0, max_iter=1000).fit(Xa_[tr], y[tr]).decision_function(Xa_[te])
        pb[te] = LogisticRegression(C=1.0, max_iter=1000).fit(Xb_[tr], y[tr]).decision_function(Xb_[te])
    ok = np.isfinite(pa) & np.isfinite(pb)
    y, pa, pb = y[ok], pa[ok], pb[ok]
    wk = d.w.to_numpy()[ok]
    W = boot_weights(d.element[ok], wk, nb=nb)
    reps = auc_strat_reps(y, pb, wk, W) - auc_strat_reps(y, pa, wk, W)
    a0, a1 = auc_strat(y, pa, wk), auc_strat(y, pb, wk)
    lo, hi = pct_ci(reps)
    return {'n': int(len(y)), 'events': int(y.sum()), 'auc_form': a0, 'auc_form_plus': a1, 'gain': a1 - a0, 'lo': lo, 'hi': hi}


def v1_minutes_check(F):
    """Reproduce adopt.py's 'rise in minutes' (minutes a game over the last 3 minus the average of the previous 3 that
    exist, or minus 0 when none exist) for its event definition (5%+ of the 700-manager panel bought the player in the
    next window), with and without decision row GW3, where no previous games exist."""
    S, P = F['S'], F['P']
    members = S.members['T200'] + S.members['R500']
    buys, nT = {}, {}
    for g in range(4, 13):
        c, n = {}, 0
        for m in members:
            s0, s1 = S.sq.get((m, g - 1)), S.sq.get((m, g))
            if s0 is None or s1 is None:
                continue
            n += 1
            for i in s1 - s0:
                c[i] = c.get(i, 0) + 1
        buys[g], nT[g] = c, n
    mins = {(i, g): v for i, g, v in zip(P.element, P.g, P.minutes)}
    tin = {(i, g): v for i, g, v in zip(P.element, P.g, P.t_in)}
    top = {g: set(P[P.g == g].nlargest(15, 't_in').element) for g in range(4, 12)}
    rows_ = []
    for i in P.element.unique():
        for g in range(3, 11):
            if not all((i, r) in mins for r in (g - 2, g - 1, g, g + 1)):
                continue
            last = sum(mins[(i, r)] for r in (g - 2, g - 1, g)) / 3
            prev = [mins[(i, r)] for r in (g - 5, g - 4, g - 3) if (i, r) in mins]
            rise = last - (sum(prev) / len(prev) if prev else 0)
            rate = 100 * buys[g + 1].get(i, 0) / nT[g + 1]
            rows_.append({'g': g, 'rise': rise, 'event': rate >= 5, 'crowd': (i in top.get(g + 1, set())) and rate < 5})
    R = pd.DataFrame(rows_)
    def grp(d):
        return {'events': int(d.event.sum()), 'rise_events': float(d[d.event].rise.mean()), 'rise_crowd': float(d[d.crowd].rise.mean()),
                'rise_others': float(d[~d.event & ~d.crowd].rise.mean())}
    return {'definition': 'adopt.py mins_rise; events = 5%+ of the 700 panel bought in the next window (decision rows GW3-10)',
            'all_rows': grp(R), 'without_gw3': grp(R[R.g > 3]), 'gw3_only': grp(R[R.g == 3]),
            'share_events_at_gw3': float((R.event & (R.g == 3)).sum() / max(1, R.event.sum()))}


def section_B2(F):
    out = {'v1_minutes_check': v1_minutes_check(F)}
    for p in ('T200', 'R500'):
        A = b2_frame(F, p)
        res = {}
        for kind in ('buy', 'drop'):
            if kind == 'buy':
                ev = (A.dE >= 5).to_numpy()
                crowd = (A.crowd_top_in & ~(A.dE >= 5)).to_numpy()
                other = ~ev & ~crowd
                frame = np.ones(len(A), bool)
            else:
                owned = (A.ownE >= 5).to_numpy()
                ev = (A.dE <= -5).to_numpy() & owned
                crowd = (A.crowd_top_out & ~(A.dE <= -5)).to_numpy() & owned
                other = owned & ~ev & ~crowd
                frame = owned
            W = boot_weights(A.element, A.w)
            tab = []
            for col, what in B2_SIGNALS:
                y = A[col].to_numpy(float)
                sd = float(np.nanstd(y[frame]))
                if not sd:
                    continue
                d1 = diff_ci(y, ev, other, A.element, A.w, scale=sd, W=W)
                d2 = diff_ci(y, ev, crowd, A.element, A.w, scale=sd, W=W)
                tab.append({'signal': col, 'what': what, 'mean_panel': d1.get('meanA'), 'mean_crowd': d2.get('meanB'), 'mean_others': d1.get('meanB'),
                            'smd_vs_others': d1['diff'], 'lo_vs_others': d1['lo'], 'hi_vs_others': d1['hi'],
                            'smd_vs_crowd': d2['diff'], 'lo_vs_crowd': d2['lo'], 'hi_vs_crowd': d2['hi'], 'sd': sd})
            res[kind] = {'n_panel': int(ev.sum()), 'n_crowd': int(crowd.sum()), 'n_others': int(other.sum()),
                         'players_panel': int(A.element[ev].nunique()), 'table': tab}
            # against FPL form: does the signal add to form in predicting a panel buy/drop (held-out weeks)?
            A['_y'] = ev.astype(int)
            sub = A[frame].copy()
            if kind == 'drop':
                sub['form'] = -sub['form']
            gains = []
            for col, what in B2_SIGNALS:
                if col == 'form':
                    continue
                g = logo_auc_gain(sub, '_y', col)
                if g:
                    g.update({'signal': col, 'what': what, 'auc_signal_alone': auc_strat(sub['_y'], sub[col], sub.w)})
                    gains.append(g)
            res[kind]['vs_form'] = gains
            res[kind]['auc_form_alone'] = auc_strat(sub['_y'], sub['form'], sub.w)
        out[p] = res
    return out


def spells(S, p):
    """Holding spells per manager and player over the panel's non-Free-Hit weeks (a Free Hit week is skipped, the real
    squad continues).  Returns DataFrame: m, element, start, end, length, left_censored, right_censored."""
    gws = SQ_GWS[p]
    rec = []
    for m in S.members[p]:
        seq = [(g, S.sq[(m, g)]) for g in gws if (m, g) in S.sq and S.sq[(m, g)] is not None]
        if not seq:
            continue
        first, last = seq[0][0], seq[-1][0]
        open_ = {}
        for k, (g, s) in enumerate(seq):
            for i in s:
                if i not in open_:
                    open_[i] = (g, k)
            for i in list(open_):
                if i not in s:
                    g0, k0 = open_.pop(i)
                    rec.append((m, i, g0, seq[k - 1][0], k - k0, g0 == first, False))
        for i, (g0, k0) in open_.items():
            rec.append((m, i, g0, last, len(seq) - k0, g0 == first, True))
    return pd.DataFrame(rec, columns=['m', 'element', 'start', 'end', 'length', 'left_censored', 'right_censored'])


def km(lengths, censored, horizon=9):
    """Kaplan-Meier survival S(k) = P(still held after k gameweeks) and the median."""
    L = np.asarray(lengths)
    c = np.asarray(censored, bool)
    s, out = 1.0, {}
    for k in range(1, horizon + 1):
        at_risk = (L >= k).sum()
        ended = ((L == k) & ~c).sum()
        if at_risk:
            s *= 1 - ended / at_risk
        out[k] = s
    med = next((k for k, v in out.items() if v <= 0.5), None)
    return out, med


def section_B3(F):
    S, O, P = F['S'], F['O'], F['P']
    out = {}
    for p in PANELS:
        own = O[p]['own']
        gws = SQ_GWS[p]
        stab = []
        for g in gws[1:]:
            a, b = own[g - 1], own[g]
            ok = (a > 0) | (b > 0)
            moved = []
            for m in S.members[p]:
                s0, s1 = S.sq.get((m, g - 1)), S.sq.get((m, g))
                if s0 is None or s1 is None:
                    continue
                chip = S.meta[(m, g)].get('chip')
                moved.append((len(s1 - s0), chip == 'wildcard'))
            mv = np.array([x for x, _ in moved])
            nowc = np.array([x for x, w in moved if not w])
            stab.append({'gw': g, 'corr_ownership': float(np.corrcoef(a[ok], b[ok])[0, 1]),
                         'mean_abs_change_owned': float((b - a)[(a >= 1) | (b >= 1)].abs().mean()),
                         'players_changed_per_manager': float(mv.mean()), 'players_changed_excl_wildcard': float(nowc.mean()),
                         'managers': int(len(mv))})
        levels = []
        for g in gws:
            v = own[g]
            levels.append({'gw': g, 'n_50plus': int((v >= 50).sum()), 'n_30_50': int(((v >= 30) & (v < 50)).sum()),
                           'n_10_30': int(((v >= 10) & (v < 30)).sum()), 'n_3_10': int(((v >= 3) & (v < 10)).sum()),
                           'slots_50plus': float(v[v >= 50].sum() / 100), 'slots_30plus': float(v[v >= 30].sum() / 100),
                           'slots_10_30': float(v[(v >= 10) & (v < 30)].sum() / 100), 'slots_below10': float(v[v < 10].sum() / 100)})
        pers = []
        for c in (10, 30, 50):
            for k in (1, 3):
                num = den = 0
                for g in gws:
                    if g + k not in gws:
                        continue
                    a, b = own[g], own[g + k]
                    sel = a >= c
                    den += int(sel.sum())
                    num += int((b[sel] >= c).sum())
                if den:
                    pers.append({'level': c, 'weeks_ahead': k, 'n': den, 'stay_rate': num / den})
        rise = []
        for k in (1, 3):
            num = den = 0
            for g in gws:
                if g + k not in gws:
                    continue
                a, b = own[g], own[g + k]
                sel = (a >= 3) & (a < 10)
                den += int(sel.sum())
                num += int((b[sel] >= 30).sum())
            if den:
                rise.append({'from': '3-10%', 'to': '30%+', 'weeks_ahead': k, 'n': den, 'rate': num / den})
        res = {'stability': stab, 'levels': levels, 'persistence': pers, 'punt_to_core': rise}
        if p != 'P12':
            Sp = spells(S, p)
            Sp['own_start'] = [float(own[g].get(i, 0.0)) for i, g in zip(Sp.element, Sp.start)]
            fresh = Sp[~Sp.left_censored]
            curves = {}
            for lab, mask in (('all new holdings', np.ones(len(fresh), bool)), ('player owned by 30%+ of panel at start', (fresh.own_start >= 30).to_numpy()),
                              ('10-30%', ((fresh.own_start >= 10) & (fresh.own_start < 30)).to_numpy()), ('under 10% (punts)', (fresh.own_start < 10).to_numpy())):
                f = fresh[mask]
                s, med = km(f.length, f.right_censored, horizon=8)
                curves[lab] = {'n': int(len(f)), 'median_gws': med, 'survival': s, 'share_censored': float(f.right_censored.mean()) if len(f) else None}
            res['holding_spells'] = curves
            res['spells_total'] = int(len(Sp))
            res['left_censored_at_gw3'] = int(Sp.left_censored.sum())
            # decay before wide crowd selling: first window w (5..12) with crowd net <= -1% of all managers, owned by 5%+ before
            Pk = P.set_index(['element', 'g'])
            ev = []
            for i, d in P.groupby('element'):
                d = d.set_index('g')
                for w in range(5, 13):
                    if w in d.index and (w - 1) in d.index and d.loc[w, 'net_w'] <= -1.0 and d.loc[w - 1, 'own_all'] >= 5:
                        ev.append((i, w))
                        break
            paths_ = []
            for i, w in ev:
                base_e = float(own[w - 4].get(i, np.nan)) if (w - 4) in own.columns else np.nan
                base_c = Pk.own_all.get((i, w - 4), np.nan)
                if not (base_e >= 5):
                    continue
                for k in range(-4, 3):
                    g = w + k
                    e = float(own[g].get(i, 0.0)) if g in own.columns else np.nan
                    c = Pk.own_all.get((i, g), np.nan)
                    paths_.append({'element': i, 'w': w, 'k': k, 'elite_rel': e / base_e if base_e else np.nan, 'crowd_rel': c / base_c if base_c else np.nan})
            Dd = pd.DataFrame(paths_)
            if len(Dd):
                agg = Dd.groupby('k').agg(elite=('elite_rel', 'mean'), crowd=('crowd_rel', 'mean'), n=('element', 'nunique')).reset_index()
                res['decay_before_crowd_selling'] = {'events': int(Dd[['element', 'w']].drop_duplicates().shape[0]),
                                                     'path': agg.to_dict('records'),
                                                     'definition': 'first window with crowd net transfers <= -1% of all managers, owned by 5%+ of all managers and 5%+ of the panel 4 windows earlier; ownership relative to 4 windows before'}
        out[p] = res
    return out


# ----------------------------------------------------------------------------------------------- B4: prediction ------
LABEL_ADD = {'Must have': 6, 'Buy': 5, 'Trending': 4, 'Watch': 3, 'N': 2, 'Hold': 1, 'Sell': 0, '–': 0}
LABEL_DROP = {'Sell': 5, '–': 4, 'Hold': 3, 'N': 2, 'Watch': 1, 'Trending': 0, 'Buy': 0, 'Must have': 0}
MODEL_FEATS = ['form', 'tin_pct', 'net_all', 'net_owner_pct', 'tin_accel', 'net_owner_accel', 'dprice_w', 'price_rise_3',
               'own_all', 'price', 'xgi90_3', 'dxgi90_3v3', 'dxgi90_3vS', 'mins_3', 'dmins', 'starts_3', 'dstarts',
               'team_xg_trend', 'team_xga_dg', 'opp_conc_next3', 'bonus_3', 'bps_3', 'pts_3', 'ppg_season', 'v5_level',
               'is_def', 'is_mid', 'is_fwd']


def precision_at_k(y, s, k=10):
    """Expected precision of the top k under random tie-breaking."""
    s = np.asarray(s, float)
    y = np.asarray(y, float)
    ok = np.isfinite(s)
    s, y = s[ok], y[ok]
    if len(s) < k:
        return np.nan
    t = np.sort(s)[::-1][k - 1]
    above, tie = s > t, s == t
    need = k - above.sum()
    return float((y[above].sum() + need * y[tie].mean()) / k)


def b4_frame(F, p):
    C = F['C'].copy()
    C = C[(C.g >= 3) & (C.g <= 11)].copy()
    C['w'] = C.g + 1
    C['team_xga_dg'] = np.where(C.pos.isin(['DEF', 'GKP']), C.team_xga_trend, 0.0)
    C['is_def'] = (C.pos == 'DEF').astype(float)
    C['is_mid'] = (C.pos == 'MID').astype(float)
    C['is_fwd'] = (C.pos == 'FWD').astype(float)
    C['momentum'] = C[f'chg_{p}']
    C['ownE'] = C[f'own_{p}']
    key = F['P'].set_index(['element', 'g'])
    C['nowcast_net_all'] = [key.net_w.get((i, w), np.nan) for i, w in zip(C.element, C.w)]
    C['nowcast_net_owners'] = [key.net_owners_w.get((i, w), np.nan) for i, w in zip(C.element, C.w)]
    C['v1_add'] = C.v1_label.map(LABEL_ADD)
    C['v53_add'] = C.v53_label.map(LABEL_ADD)
    C['v1_drop'] = C.v1_label.map(LABEL_DROP)
    C['v53_drop'] = C.v53_label.map(LABEL_DROP)
    return C


def logo_scores(C, feats, y, rows_train, C_reg=0.3):
    """Leave-one-gameweek-out logistic regression scores (held-out week w gets a model fitted on the other weeks)."""
    from sklearn.linear_model import LogisticRegression
    X = C[feats].to_numpy(float)
    out = np.full(len(C), np.nan)
    for w in sorted(C.w.unique()):
        tr = rows_train & (C.w != w).to_numpy() & np.isfinite(y)
        te = (C.w == w).to_numpy()
        yt = y[tr]
        if len(np.unique(yt)) < 2:
            continue
        med = np.nanmedian(X[tr], axis=0)
        Xf = np.where(np.isfinite(X), X, med)
        mu, sd = Xf[tr].mean(0), Xf[tr].std(0) + 1e-9
        Z = (Xf - mu) / sd
        mdl = LogisticRegression(C=C_reg, max_iter=2000).fit(Z[tr], yt.astype(int))
        out[te] = mdl.decision_function(Z[te])
    return out


def evaluate_scores(C, scores, target, event, elig, k=10):
    """Per held-out week: AUC for the event, Spearman with the continuous target, precision of the top k; means over weeks
    with a week bootstrap, pooled AUC with a players x weeks bootstrap."""
    res = {}
    weeks = sorted(C.w[elig & np.isfinite(target)].unique())
    rng = np.random.default_rng(SEED)
    for name, s in scores.items():
        s = np.asarray(s, float)
        per = []
        for w in weeks:
            m = elig & (C.w == w).to_numpy() & np.isfinite(target) & np.isfinite(s)
            if m.sum() < k + 5 or event[m].sum() == 0:
                continue
            per.append({'w': int(w), 'n': int(m.sum()), 'events': int(event[m].sum()), 'auc': auc(event[m], s[m]),
                        'rho': float(stats.spearmanr(s[m], target[m])[0]), 'p_at_k': precision_at_k(event[m], s[m], k),
                        'base_rate': float(event[m].mean())})
        if not per:
            continue
        Pw = pd.DataFrame(per)
        idx = rng.integers(0, len(Pw), size=(B, len(Pw)))
        def ci_of(col):
            v = Pw[col].to_numpy(float)
            return pct_ci(np.nanmean(v[idx], axis=1))
        m = elig & np.isfinite(target) & np.isfinite(s)
        wk = C.w.to_numpy()[m]
        Wb = boot_weights(C.element[m], wk, nb=1000)
        a_lo, a_hi = pct_ci(auc_strat_reps(event[m], s[m], wk, Wb))
        res[name] = {'weeks': int(len(Pw)), 'n': int(Pw.n.sum()), 'events': int(Pw.events.sum()),
                     'auc_within_week': auc_strat(event[m], s[m], wk), 'auc_lo': a_lo, 'auc_hi': a_hi,
                     'rho_mean': float(Pw.rho.mean()), 'rho_lo': ci_of('rho')[0], 'rho_hi': ci_of('rho')[1],
                     'p_at_k_mean': float(Pw.p_at_k.mean()), 'p_lo': ci_of('p_at_k')[0], 'p_hi': ci_of('p_at_k')[1],
                     'hits_per_week': float(Pw.p_at_k.mean() * k), 'base_rate': float(Pw.base_rate.mean()), 'per_week': per}
    return res


def paired_vs(scores, ref):
    """Per-week difference in top-10 hits and within-week AUC between `ref` and every other score (same weeks), with a
    week-bootstrap interval."""
    if ref not in scores:
        return {}
    R = {d['w']: d for d in scores[ref]['per_week']}
    rng = np.random.default_rng(SEED)
    out = {}
    for name, s in scores.items():
        if name == ref:
            continue
        pw = [(R[d['w']]['p_at_k'] - d['p_at_k'], R[d['w']]['auc'] - d['auc']) for d in s['per_week'] if d['w'] in R]
        if len(pw) < 3:
            continue
        a = np.array(pw, float)
        idx = rng.integers(0, len(a), size=(B, len(a)))
        hits = np.nanmean(a[:, 0][idx], axis=1) * 10
        aucd = np.nanmean(a[:, 1][idx], axis=1)
        out[name] = {'weeks': int(len(a)), 'extra_hits_per_week': float(np.nanmean(a[:, 0]) * 10), 'hits_lo': pct_ci(hits)[0], 'hits_hi': pct_ci(hits)[1],
                     'auc_diff_mean_weekly': float(np.nanmean(a[:, 1])), 'auc_lo': pct_ci(aucd)[0], 'auc_hi': pct_ci(aucd)[1]}
    return out


def section_B4(F):
    out = {'k': 10, 'note': 'held-out gameweek scores; nowcast uses the crowd flow of the window itself, known only by the deadline'}
    trained = {}
    for p in ('T200', 'R500'):
        C = b4_frame(F, p)
        feats = MODEL_FEATS + ['momentum', 'ownE']
        res = {}
        for horizon, tcol, x in (('next week', f'next1_{p}', 5), ('next 3 weeks', f'next3_{p}', 10)):
            target = C[tcol].to_numpy(float)
            ownE = C.ownE.to_numpy(float)
            add_elig = ownE < 40
            add_ev = (target >= x).astype(float)
            drop_elig = ownE >= 10
            drop_ev = (target <= -x).astype(float)
            s_add = logo_scores(C, feats, np.where(add_elig, add_ev, np.nan), add_elig)
            s_drop = logo_scores(C, feats, np.where(drop_elig, drop_ev, np.nan), drop_elig)
            if horizon == 'next week':
                trained[p] = (C, s_add, s_drop)
            add_scores = {'FPL form': C.form, 'Crowd transfers in, last window': C.tin_pct, 'Crowd net transfers, last window': C.net_all,
                          'v1 label': C.v1_add, 'v5.3 label': C.v53_add, 'v5 level (xP next 3)': C.v5_level,
                          'Panel momentum (its change last window)': C.momentum, 'Combined model': s_add}
            drop_scores = {'FPL form (low)': -C.form, 'Crowd net transfers (% of owners, most sold)': -C.net_owner_pct,
                           'v1 label': C.v1_drop, 'v5.3 label': C.v53_drop, 'v5 level (low)': -C.v5_level,
                           'Panel momentum (falling)': -C.momentum, 'Combined model': s_drop}
            if horizon == 'next week':
                add_scores['Nowcast: crowd net transfers during the window (live only)'] = C.nowcast_net_all
                drop_scores['Nowcast: crowd net (% of owners) during the window (live only)'] = -C.nowcast_net_owners
            res[horizon] = {'threshold': x,
                            'adds': evaluate_scores(C, add_scores, target, add_ev, add_elig),
                            'drops': evaluate_scores(C, drop_scores, -target, drop_ev, drop_elig)}
            for kind in ('adds', 'drops'):
                res[horizon][kind + '_paired'] = paired_vs(res[horizon][kind], 'Combined model')
        out[p] = res
    # cross-panel check: R500 model (held-out weeks 4..11) applied to the proven panel's GW12 change, and the trend panel
    C, s_add, s_drop = trained['R500']
    Cp = b4_frame(F, 'P12')
    m11 = (Cp.g == 11).to_numpy()
    feats = MODEL_FEATS + ['momentum', 'ownE']
    from sklearn.linear_model import LogisticRegression
    Ctr = C[C.g <= 10]
    y = (Ctr['next1_R500'] >= 5).astype(int).to_numpy()
    el = (Ctr.ownE < 40).to_numpy()
    X = Ctr[feats].to_numpy(float)
    med = np.nanmedian(X[el], axis=0)
    Xf = np.where(np.isfinite(X), X, med)
    mu, sd = Xf[el].mean(0), Xf[el].std(0) + 1e-9
    mdl = LogisticRegression(C=0.3, max_iter=2000).fit(((Xf - mu) / sd)[el], y[el])
    Ct = Cp[m11].copy()
    Ct['momentum'] = Ct['chg_R500']                      # P12 has no earlier change; the R500 change is a public-panel proxy
    Ct['ownE'] = Ct['own_P12']
    Xt = Ct[feats].to_numpy(float)
    Xt = np.where(np.isfinite(Xt), Xt, med)
    st = mdl.decision_function((Xt - mu) / sd)
    tgt = Ct['next1_P12'].to_numpy(float)
    cross = {}
    for x in (3, 5):
        ev = (tgt >= x).astype(float)
        el2 = (Ct.own_P12 < 40).to_numpy() & np.isfinite(tgt)
        rows_ = {}
        for name, s in {'Combined model (trained on R500, GW4-11)': st, 'FPL form': Ct.form.to_numpy(float),
                        'Crowd transfers in, last window': Ct.tin_pct.to_numpy(float), 'v1 label': Ct.v1_label.map(LABEL_ADD).to_numpy(float),
                        'v5.3 label': Ct.v53_label.map(LABEL_ADD).to_numpy(float), 'R500 change last window': Ct.chg_R500.to_numpy(float)}.items():
            rows_[name] = {'auc': auc(ev[el2], s[el2]), 'p_at_10': precision_at_k(ev[el2], s[el2], 10),
                           'rho': float(stats.spearmanr(s[el2], tgt[el2])[0])}
        cross[f'x{x}'] = {'events': int(ev[el2].sum()), 'n': int(el2.sum()), 'scores': rows_}
    out['cross_panel_P12_gw12'] = cross
    # the 93 trend players (proven panels, re-ranked): Spearman of held-out R500 model scores with their proven change
    C['next1_PT'] = F['C'].set_index(['element', 'g']).next1_PT.reindex(list(zip(C.element, C.g))).to_numpy()
    okp = np.isfinite(C.next1_PT.to_numpy(float)) & np.isfinite(s_add)
    if okp.sum() > 30:
        out['trend_players_check'] = {'n': int(okp.sum()), 'players': int(C.element[okp].nunique()),
                                      'combined_vs_proven_change': spearman_ci(s_add[okp], C.next1_PT[okp], C.element[okp], C.w[okp]),
                                      'form_vs_proven_change': spearman_ci(C.form[okp], C.next1_PT[okp], C.element[okp], C.w[okp]),
                                      'crowd_vs_proven_change': spearman_ci(C.tin_pct[okp], C.next1_PT[okp], C.element[okp], C.w[okp])}
    return out


# ===================================================================================== section C ====================
def section_C(F):
    S, O = F['S'], F['O']
    out = {}
    # --- C1: how the panels scored after they were chosen (GW12; T200/R500 chosen ~GW11, P12 through GW11)
    snaps = load_snapshots()
    ev = {e['id']: e for e in snaps[-1]['events']}
    perf = {}
    for p in PANELS:
        rows_ = []
        for g in SQ_GWS[p]:
            if g == 12:
                continue          # GW12 squads were cached from 28 Nov 21:33, before GW12 ended (29 Nov): their points are partial
            ms = [m for m in S.members[p] if (m, g) in S.meta]
            pts = np.array([S.meta[(m, g)]['pts'] - (S.meta[(m, g)].get('hit') or 0) for m in ms], float)
            avg = ev[g]['average_entry_score']
            if len(pts) == 0 or avg is None:
                continue
            Wb = boot_weights(ms, None, nb=B)
            lo, hi = pct_ci(wmean(Wb, pts - avg))
            rows_.append({'gw': g, 'managers': int(len(pts)), 'mean_net_points': float(pts.mean()), 'game_average': avg,
                          'diff': float(pts.mean() - avg), 'lo': lo, 'hi': hi, 'period': 'selection period'})
        perf[p] = rows_
    out['performance'] = perf
    out['performance_note'] = ('Net points (minus hits) against FPL\'s average entry score. Every gameweek shown is inside the '
                               'selection period (T200/R500 chosen on totals after GW11, P12 on points through GW11), so the '
                               'margins mix skill and luck. GW12 would be the first week after selection, but its squads were '
                               'cached while GW12 was being played, so their points are partial: no clean after-selection test '
                               'exists on disk.')
    # how many of today's elite were elite earlier (T200/R500 overall ranks by gameweek, from their cached squads)
    early = {}
    for p in ('T200', 'R500'):
        r3 = [S.meta[(m, 3)]['rank'] for m in S.members[p] if (m, 3) in S.meta]
        r6 = [S.meta[(m, 6)]['rank'] for m in S.members[p] if (m, 6) in S.meta]
        early[p] = {'gw3_top_0_1pct': int(sum(r <= 11351 for r in r3)), 'gw3_top_1pct': int(sum(r <= 113513 for r in r3)),
                    'gw6_top_0_1pct': int(sum(r <= 11351 for r in r6)), 'gw6_top_1pct': int(sum(r <= 113513 for r in r6)),
                    'managers': len(r3)}
    out['earlier_ranks'] = early
    # --- C2: how small can a panel be?  split-half reliability of the weekly ownership change
    sub = {}
    rng = np.random.default_rng(SEED)
    for p in PANELS:
        windows = sorted(O[p]['chg'].columns)
        res = []
        for g in windows:
            ms = [m for m in S.members[p] if S.sq.get((m, g)) is not None and S.sq.get((m, g - 1)) is not None]
            players = sorted(set().union(*[S.sq[(m, g)] | S.sq[(m, g - 1)] for m in ms]))
            col = {i: k for k, i in enumerate(players)}
            M0 = np.zeros((len(ms), len(players)), np.float32)
            M1 = np.zeros((len(ms), len(players)), np.float32)
            for r, m in enumerate(ms):
                M0[r, [col[i] for i in S.sq[(m, g - 1)]]] = 1
                M1[r, [col[i] for i in S.sq[(m, g)]]] = 1
            full_own = np.maximum(M0.mean(0), M1.mean(0)) * 100
            rel = full_own >= 1
            full_chg = (M1.mean(0) - M0.mean(0)) * 100
            for n in (25, 50, 100, 200, 300, 450, 675):
                if 2 * n > len(ms):
                    continue
                rs, ov, sdv = [], [], []
                for _ in range(200):
                    perm = rng.permutation(len(ms))
                    a, b = perm[:n], perm[n:2 * n]
                    ca = (M1[a].mean(0) - M0[a].mean(0)) * 100
                    cb = (M1[b].mean(0) - M0[b].mean(0)) * 100
                    rs.append(np.corrcoef(ca[rel], cb[rel])[0, 1])
                    ta = set(np.argsort(-ca)[:10])
                    tb = set(np.argsort(-cb)[:10])
                    ov.append(len(ta & tb) / 10)
                    big = np.abs(full_chg) >= 5
                    if big.any():
                        sdv.append(np.mean(np.abs(ca[big] - full_chg[big])))
                res.append({'window': int(g), 'n': n, 'managers_available': len(ms), 'split_half_r': float(np.nanmean(rs)),
                            'top10_risers_overlap': float(np.mean(ov)), 'mean_abs_error_movers': float(np.mean(sdv)) if sdv else None})
        R = pd.DataFrame(res)
        agg = R.groupby('n').agg(split_half_r=('split_half_r', 'mean'), top10_overlap=('top10_risers_overlap', 'mean'),
                                 abs_err=('mean_abs_error_movers', 'mean'), windows=('window', 'nunique')).reset_index()
        proj = {}
        if len(agg):
            n0 = int(agg.n.max())
            r0 = float(agg.loc[agg.n == n0, 'split_half_r'].iloc[0])
            rho1 = r0 / (n0 - (n0 - 1) * r0)
            for N in (100, 200, 500, 1000, 2000, 11000):
                proj[N] = N * rho1 / (1 + (N - 1) * rho1)
            proj = {'from_n': n0, 'r_at_n': r0, 'projected_r': proj}
        sub[p] = {'by_size': agg.to_dict('records'), 'spearman_brown': proj}
    out['subsampling'] = sub
    # --- C2: request budgets
    sizes = {'picks': [], 'history': []}
    for d in os.listdir(VAR_CACHE):
        for f in os.listdir(os.path.join(VAR_CACHE, d)):
            p_ = os.path.join(VAR_CACHE, d, f)
            with open(p_, encoding='utf-8') as fh:
                u = json.load(fh).get('url', '')
            if '/picks/' in u:
                sizes['picks'].append(os.path.getsize(p_))
            elif u.endswith('/history/') and '/entry/' in u:
                sizes['history'].append(os.path.getsize(p_))
    kb_picks = float(np.mean(sizes['picks'])) / 1024
    kb_hist = float(np.mean(sizes['history'])) / 1024 if sizes['history'] else 3.0
    kb_page = 8.0                                   # estimate: 50 standings rows of ~150 bytes plus wrapper (none on disk)
    rate, slow = 9140 / 697, 8.0                    # measured deep refresh (requests per second, <= 6 at a time); a slower day
    def cost(name, reqs, kb, what, weekly=None, weekly_kb=None):
        return {'design': name, 'requests': int(reqs), 'minutes_at_13_per_s': reqs / rate / 60, 'minutes_at_8_per_s': reqs / slow / 60,
                'cache_mb': reqs and kb / 1024, 'what': what, 'weekly_requests': weekly,
                'weekly_minutes_at_13_per_s': (weekly / rate / 60) if weekly else None}
    N = 11351                                      # top 0.1% of 11.35m managers
    pages = lambda k: math.ceil(k / 50)
    tab = [
        cost('Standings pages, top 2k', pages(2000), pages(2000) * kb_page, 'ids and current ranks'),
        cost('Standings pages, top 11k (0.1%)', pages(N), pages(N) * kb_page, 'ids and current ranks'),
        cost('Standings pages, top 50k', pages(50000), pages(50000) * kb_page, 'ids and current ranks'),
        cost('Entry histories, 2k candidates', 2000, 2000 * kb_hist, 'past seasons (rank) + this season by gameweek'),
        cost('Entry histories, 11k candidates', N, N * kb_hist, 'same'),
        cost('Entry histories, 50k candidates', 50000, 50000 * kb_hist, 'same'),
    ]
    for n in (500, 1000, 2000, N):
        tab.append(cost(f'Squads (picks), {n:,} managers x 12 gameweeks', 12 * n, 12 * n * kb_picks, 'squads GW1-12, one-off',
                        weekly=n, weekly_kb=n * kb_picks))
    r1000 = (sub.get('P12', {}).get('spearman_brown') or {}).get('projected_r', {}).get(1000)
    designs = [
        {'design': 'D1 Fixed top-0.1% panel by current rank, 1,000 sampled from the top 11k', 'one_off': pages(N) + 12 * 1000, 'weekly': 1000 + pages(N),
         'hindsight': 'this season\'s rank (some luck); re-ranking weekly would add turnover',
         'signal': f'elite moves for every player; split-half r of the weekly change about {r1000:.2f} at 1,000 (projected from the proven panel)' if r1000 else 'elite moves for every player'},
        {'design': 'D2 Fixed prior-record panel: 2+ top-100k finishes in the last 3 seasons, ~1,000 found by screening the current top 50k', 'one_off': pages(50000) + 50000 + 12 * 1000, 'weekly': 1000,
         'hindsight': 'none from this season if the screen ignores this season\'s rank; screening the top 50k adds mild current selection', 'signal': 'skill-based elite; yield unknown until a pilot'},
        {'design': 'D3 Pilot for D2: 20 pages (1,000 managers) + 1,000 histories', 'one_off': 20 + 1000, 'weekly': 0,
         'hindsight': '-', 'signal': 'measures how many current top managers have strong past records'},
        {'design': 'D4 Blend: top 11k this season AND 1+ top-100k finish in the last 3 seasons, 1,000 kept', 'one_off': pages(N) + N + 12 * 1000, 'weekly': 1000,
         'hindsight': 'mixed', 'signal': 'elite now and before'},
        {'design': 'D5 Full top 11k by current rank', 'one_off': pages(N) + 12 * N, 'weekly': N + pages(N),
         'hindsight': 'this season\'s rank', 'signal': 'exact top-0.1% ownership; costly'},
        {'design': 'Status quo: proven panel re-ranked weekly (app deep refresh)', 'one_off': 18700 + 2840, 'weekly': 14200 + 700 + 2840,
         'hindsight': 'none', 'signal': 'top ~8% of managers, not elite; moves with the crowd (rho 0.88 same window)'},
    ]
    for d in designs:
        d['one_off_minutes'] = d['one_off'] / rate / 60
        d['weekly_minutes'] = d['weekly'] / rate / 60
        d['one_off_cache_mb'] = None
    out['costs'] = {'items': tab, 'designs': designs, 'rate_measured_per_s': rate, 'rate_slow_per_s': slow,
                    'kb_per_picks': kb_picks, 'kb_per_history': kb_hist, 'kb_per_page_estimate': kb_page,
                    'measured_from': 'deep refresh of 28 Nov 2026: 9,140 requests in 697 s at <= 6 concurrent (server/README.md)'}
    return out


# ===================================================================================== section E ====================
DEFS_SHA256 = '71cac84d16e8918d0d301da21046737b27eb6599443ef1ed12bcc094e1c041fd'     # written 2026-11-30T11:40Z
E_X = (5, 3, 10)
E_PANELS = ('T200', 'R500', 'PROVEN_TREND')
OFFSETS = list(range(-4, 4))
PATH_SIGNALS = [
    ('net_owners_w', 'P', 'crowd net transfers (% of owners)', 'market'),
    ('tin_owners_w', 'P', 'crowd transfers in (% of owners)', 'market'),
    ('tout_owners_w', 'P', 'crowd transfers out (% of owners)', 'market'),
    ('net_w', 'P', 'crowd net transfers (% of all managers)', 'market'),
    ('tin_w', 'P', 'crowd transfers in (% of all managers)', 'market'),
    ('net_owners_accel', 'P', 'acceleration of net transfers (% of owners)', 'market'),
    ('dprice_w', 'P', 'price change in the window (GBP m)', 'market'),
    ('own_all', 'P', 'ownership among all managers (%)', 'market'),
    ('form', 'F', 'FPL form at the deadline', 'numbers'),
    ('minutes', 'P', 'minutes in the gameweek', 'numbers'),
    ('starts', 'P', 'started the gameweek', 'numbers'),
    ('xgi', 'P', 'xG+xA in the gameweek', 'numbers'),
    ('xgi90_3', 'C', 'xG+xA per 90, last three gameweeks', 'numbers'),
    ('threat', 'P', 'threat (FPL; shots proxy)', 'numbers'),
    ('creativity', 'P', 'creativity (FPL; key-pass proxy)', 'numbers'),
    ('bonus', 'P', 'bonus points', 'numbers'),
    ('bps', 'P', 'BPS', 'numbers'),
    ('team_xg_w', 'P', 'team xG in the gameweek', 'team'),
    ('team_xga_w', 'P', 'team xGA in the gameweek (DEF/GKP)', 'team'),
    ('fixture_run', 'Cprev', 'next three opponents: goals conceded a game (as seen at the deadline)', 'team'),
]
RISE_PRE = {
    'R1a_crowd_buying': lambda r: r.tin_pct >= 0.5,
    'R1b_crowd_net_owners': lambda r: r.net_owner_pct >= 10,
    'R2_crowd_acceleration': lambda r: r.net_owner_accel >= 5,
    'R3_price_rise': lambda r: r.dprice_w > 0,
    'R4_xgi90_rising': lambda r: r.dxgi90_3v3 >= 0.15,
    'R5_minutes_rising': lambda r: r.dmins >= 20,
    'R6_form_high': lambda r: r.form >= 5.0,
    'R7_bonus': lambda r: r.bonus_3 >= 2,
    'R8_easy_fixtures': lambda r: r.opp_conc_next3 >= 1.5,
    'R9_team_trend': lambda r: np.where(r.pos.isin(['MID', 'FWD']), r.team_xg_trend >= 0.3, r.team_xga_trend <= -0.3),
}
DROP_PRE = {
    'D1_crowd_selling': lambda r: r.net_owner_pct <= -5,
    'D2_crowd_sell_acceleration': lambda r: r.net_owner_accel <= -3,
    'D3_price_fall': lambda r: r.dprice_w < 0,
    'D4_minutes_falling': lambda r: r.dmins <= -20,
    'D5_no_minutes_last': lambda r: r.mins_last == 0,
    'D6_form_low': lambda r: r.form <= 2.0,
    'D7_xgi90_falling': lambda r: r.dxgi90_3v3 <= -0.15,
    'D8_hard_fixtures': lambda r: r.opp_conc_next3 <= 1.1,
    'D9_team_trend': lambda r: np.where(r.pos.isin(['MID', 'FWD']), r.team_xg_trend <= -0.3, r.team_xga_trend >= 0.3),
}
COMBOS = {
    'rise': {'R1a and R6': lambda f: f['R1a_crowd_buying'] & f['R6_form_high'],
             'R1a and R5': lambda f: f['R1a_crowd_buying'] & f['R5_minutes_rising'],
             'R4 and R5': lambda f: f['R4_xgi90_rising'] & f['R5_minutes_rising'],
             'R1b and R3': lambda f: f['R1b_crowd_net_owners'] & f['R3_price_rise'],
             'R6 and R8': lambda f: f['R6_form_high'] & f['R8_easy_fixtures'],
             'R1a or R5': lambda f: f['R1a_crowd_buying'] | f['R5_minutes_rising'],
             'any two of R1a, R4, R5, R6': lambda f: (f['R1a_crowd_buying'].astype(int) + f['R4_xgi90_rising'] + f['R5_minutes_rising'] + f['R6_form_high']) >= 2},
    'drop': {'D1 and D4': lambda f: f['D1_crowd_selling'] & f['D4_minutes_falling'],
             'D4 or D5': lambda f: f['D4_minutes_falling'] | f['D5_no_minutes_last'],
             'D1 and D6': lambda f: f['D1_crowd_selling'] & f['D6_form_low'],
             'D1 and D3': lambda f: f['D1_crowd_selling'] & f['D3_price_fall'],
             'any two of D1, D4, D6, D8': lambda f: (f['D1_crowd_selling'].astype(int) + f['D4_minutes_falling'] + f['D6_form_low'] + f['D8_hard_fixtures']) >= 2},
}


def check_definitions():
    got = sha256(DEFS)
    if got != DEFS_SHA256:
        raise RuntimeError(f'{DEFS} changed (sha256 {got[:12]}); section E definitions are fixed')
    return _read_json(DEFS)


def panel_series(F, p):
    if p == 'PROVEN_TREND':
        own = F['PT']
        chg = own.diff(axis=1)
        return own, chg
    return F['O'][p]['own'], F['O'][p]['chg']


def find_events(F, p, x, kind):
    own, chg = panel_series(F, p)
    have = set(zip(F['C'].element, F['C'].g))
    ev = []
    for i in chg.index:
        seen = False
        for g in range(4, 13):
            if g not in chg.columns:
                continue
            d = chg.at[i, g]
            if not np.isfinite(d):
                continue
            hit = d >= x if kind == 'rise' else d <= -x
            if g >= 5 and not seen and hit and (i, g - 1) in have and (g - 1) in own.columns:
                o = own.at[i, g - 1]
                if (kind == 'rise' and o < 40) or (kind == 'drop' and o >= x + 5):
                    ev.append((int(i), g))
                    break
            seen = seen or hit
    return ev


def mins_band(v):
    return np.select([v >= 60, v >= 20], [2, 1], 0)


def own_band_drop(v):
    return np.select([v >= 30, v >= 15], [2, 1], 0)


def match_controls(F, p, x, kind, events):
    C = F['C']
    own, chg = panel_series(F, p)
    any_hit = set()
    for j in chg.index:
        for g in chg.columns:
            d = chg.at[j, g]
            if np.isfinite(d) and ((kind == 'rise' and d >= x) or (kind == 'drop' and d <= -x)):
                any_hit.add((int(j), int(g)))
    rng = np.random.default_rng(SEED)
    by_g = {g: d for g, d in C.groupby('g')}
    restrict = set(int(i) for i in own.index) if p == 'PROVEN_TREND' else None
    out = {}
    for i, g in events:
        r = by_g[g - 1][by_g[g - 1].element == i].iloc[0]
        c = by_g[g - 1]
        c = c[(c.element != i) & (c.pos == r.pos) & ((c.price - r.price).abs() <= 0.5 + 1e-9)]
        c = c[mins_band(c.mins_pg_season.to_numpy()) == mins_band(np.array([r.mins_pg_season]))[0]]
        if restrict is not None:
            c = c[c.element.isin(restrict)]
        keep = []
        for j in c.element:
            if any((int(j), w) in any_hit for w in range(g - 2, g + 3)):
                continue
            dj = chg.at[j, g] if (j in chg.index and g in chg.columns) else 0.0
            dj = 0.0 if not np.isfinite(dj) else dj
            if (kind == 'rise' and dj >= x) or (kind == 'drop' and dj <= -x):
                continue
            if kind == 'drop':
                oj = own.at[j, g - 1] if (j in own.index and (g - 1) in own.columns) else 0.0
                if own_band_drop(np.array([oj]))[0] != own_band_drop(np.array([own.at[i, g - 1]]))[0] or oj < 5:
                    continue
            keep.append(int(j))
        if keep:
            cc = c[c.element.isin(keep)].copy()
            cc['dist'] = (cc.price - r.price).abs()
            cc['tie'] = rng.random(len(cc))
            out[(i, g)] = cc.sort_values(['dist', 'tie']).element.head(5).astype(int).tolist()
        else:
            out[(i, g)] = []
    return out


def path_lookup(F):
    P, C, Fm = F['P'], F['C'], F['F']
    Pk = {c: dict(zip(zip(P.element, P.g), P[c])) for c in [s for s, src, _, _ in PATH_SIGNALS if src == 'P']}
    Ck = {'xgi90_3': dict(zip(zip(C.element, C.g), C.xgi90_3)), 'fixture_run': dict(zip(zip(C.element, C.g), C.opp_conc_next3))}
    pos = dict(zip(C.element, C.pos))

    def val(sig, src, i, g):
        if sig == 'team_xga_w' and pos.get(i) not in ('DEF', 'GKP'):
            return np.nan
        if src == 'P':
            return Pk[sig].get((i, g), np.nan)
        if src == 'F':
            return Fm.get((i, g), np.nan)
        if src == 'C':
            return Ck[sig].get((i, g), np.nan)
        if src == 'Cprev':
            return Ck['fixture_run'].get((i, g - 1), np.nan)
        return np.nan
    return val


def event_paths(F, p, x, kind, events, controls, val):
    own, _ = panel_series(F, p)
    rng = np.random.default_rng(SEED)
    rows_ = []
    sigs = PATH_SIGNALS + [('panel_own', 'own', 'panel ownership (%)', 'panel')]
    for sig, src, what, grp in sigs:
        for k in OFFSETS:
            dif, evv, cov = [], [], []
            for (i, g) in events:
                ctl = controls.get((i, g), [])
                if not ctl:
                    continue
                if src == 'own':
                    f = lambda j, gg: float(own.at[j, gg]) if (j in own.index and gg in own.columns) else np.nan
                    e = f(i, g + k)
                    cv = [f(j, g + k) for j in ctl]
                else:
                    e = val(sig, src, i, g + k)
                    cv = [val(sig, src, j, g + k) for j in ctl]
                cv = [v for v in cv if np.isfinite(v)]
                if not np.isfinite(e) or not cv:
                    continue
                evv.append(e)
                cov.append(float(np.mean(cv)))
                dif.append(e - float(np.mean(cv)))
            if len(dif) < 5:
                rows_.append({'signal': sig, 'what': what, 'group': grp, 'k': k, 'n': len(dif)})
                continue
            d = np.array(dif)
            Wm = rng.multinomial(len(d), np.full(len(d), 1 / len(d)), size=B) / len(d)
            lo, hi = pct_ci(Wm @ d)
            rows_.append({'signal': sig, 'what': what, 'group': grp, 'k': k, 'n': len(d), 'event_mean': float(np.mean(evv)),
                          'control_mean': float(np.mean(cov)), 'diff': float(d.mean()), 'lo': lo, 'hi': hi})
    return rows_


def lead_class(rows_, sig):
    r = {x['k']: x for x in rows_ if x['signal'] == sig and 'lo' in x}
    excl = {k: (v['lo'] > 0 or v['hi'] < 0) for k, v in r.items()}
    before = [k for k in (-2, -1) if excl.get(k)]
    first = next((k for k in OFFSETS if excl.get(k) and k >= -2), None)
    if before:
        cls = 'before'
    elif first == 0:
        cls = 'with'
    elif first is not None and first >= 1:
        cls = 'after'
    else:
        cls = 'none'
    lead = None
    if cls == 'before':
        lead = min(before)
    sign = None
    if first is not None:
        sign = '+' if r[first]['diff'] > 0 else '-'
    return {'class': cls, 'first_offset': first, 'earliest_before': lead, 'sign': sign,
            'excluded_offsets': [k for k, v in excl.items() if v]}


def precursors(F, p, x, kind, events):
    C = F['C']
    own, chg = panel_series(F, p)
    R = C[(C.g >= 4) & (C.g <= 11)].copy()
    R['w'] = R.g + 1
    if p == 'PROVEN_TREND':
        R = R[R.element.isin(own.index)]
    R['dE'] = [float(chg.at[i, w]) if (i in chg.index and w in chg.columns and np.isfinite(chg.at[i, w])) else 0.0 for i, w in zip(R.element, R.w)]
    R['ownE'] = [float(own.at[i, g]) if (i in own.index and g in own.columns) else 0.0 for i, g in zip(R.element, R.g)]
    evs = set(events)
    is_ev = np.array([(i, w) in evs for i, w in zip(R.element, R.w)])
    if kind == 'rise':
        elig = (R.ownE < 40).to_numpy()
        non = (R.dE < x).to_numpy()
        pre = RISE_PRE
    else:
        elig = (R.ownE >= x + 5).to_numpy()
        non = (R.dE > -x).to_numpy()
        pre = DROP_PRE
    fires = {}
    for name, fn in pre.items():
        with np.errstate(invalid='ignore'):
            v = np.asarray(fn(R), dtype=float)
        fires[name] = np.nan_to_num(v, nan=0.0) > 0
    for name, fn in COMBOS[kind].items():
        fires[name] = np.asarray(fn(fires), bool)
    E_, N_ = elig & is_ev, elig & non & ~is_ev
    base = E_.sum() / max(1, E_.sum() + N_.sum())
    tab = []
    for name, f in fires.items():
        hits, fa = int((f & E_).sum()), int((f & N_).sum())
        prec = hits / (hits + fa) if (hits + fa) else np.nan
        tab.append({'precursor': name, 'events': int(E_.sum()), 'non_events': int(N_.sum()), 'fired_events': hits, 'fired_non_events': fa,
                    'hit_rate': hits / E_.sum() if E_.sum() else np.nan, 'false_alarm_rate': fa / N_.sum() if N_.sum() else np.nan,
                    'precision': prec, 'lift': prec / base if (base and prec == prec) else np.nan})
    return {'base_rate': float(base), 'table': tab}


def price_order(F, events):
    """For rise events: was there a price rise in the 3 windows before, in the same window, in the 3 windows after?"""
    P = F['P']
    dp = dict(zip(zip(P.element, P.g), P.dprice_w))
    cats = {'before (windows -3..-1)': 0, 'same window': 0, 'after (windows +1..+3)': 0, 'none in -3..+3': 0}
    first_cat = {'before': 0, 'same': 0, 'after': 0, 'none': 0}
    n = 0
    for i, g in events:
        b = any(dp.get((i, g + k), 0) > 0 for k in (-3, -2, -1))
        s = dp.get((i, g), 0) > 0
        a = any(dp.get((i, g + k), 0) > 0 for k in (1, 2, 3))
        n += 1
        cats['before (windows -3..-1)'] += b
        cats['same window'] += s
        cats['after (windows +1..+3)'] += a
        cats['none in -3..+3'] += not (b or s or a)
        first_cat['before' if b else 'same' if s else 'after' if a else 'none'] += 1
    return {'events': n, 'any_rise': cats, 'first_rise': first_cat,
            'post_window_note': 'events from GW10 on have fewer than 3 later windows observed'}


def section_E(F):
    defs = check_definitions()
    val = path_lookup(F)
    out = {'definitions_written_utc': defs['written_utc'], 'definitions_sha256': DEFS_SHA256}
    for p in E_PANELS:
        res = {}
        for x in E_X:
            for kind in ('rise', 'drop'):
                ev = find_events(F, p, x, kind)
                ctl = match_controls(F, p, x, kind, ev)
                key = f'{kind}_x{x}'
                rec = {'events': len(ev), 'with_controls': sum(1 for e in ev if ctl.get(e)),
                       'controls_mean': float(np.mean([len(v) for v in ctl.values()])) if ctl else 0,
                       'event_weeks': pd.Series([g for _, g in ev]).value_counts().sort_index().to_dict() if ev else {}}
                if x == 5 or (x in (3, 10) and p != 'PROVEN_TREND'):
                    rows_ = event_paths(F, p, x, kind, ev, ctl, val) if ev else []
                    rec['paths'] = rows_ if x == 5 else None
                    rec['lead'] = {s: lead_class(rows_, s) for s, _, _, _ in PATH_SIGNALS + [('panel_own', '', '', '')]} if rows_ else {}
                rec['precursors'] = precursors(F, p, x, kind, ev)
                if kind == 'rise':
                    rec['price_order'] = price_order(F, ev)
                res[key] = rec
        out[p] = res
    return out


# ===================================================================================== section F ====================
PRICE_SEASONS = ('2019-20', '2020-21', '2021-22', '2022-23', '2023-24', '2024-25', '2025-26', '2026-27')


def season_prices(season, F):
    if season == SEASON:
        P = F['P'][['element', 'g', 'value', 'selected', 't_in', 't_out', 't_bal']].copy()
        man = {g: OWN_DENOM for g in P.g.unique()}
    else:
        if season in paths.OLD_SEASONS:
            f = os.path.join(paths.RAW, 'vaastav_git', 'data', season, 'gws', 'merged_gw.csv')
        else:
            f = os.path.join(paths.VAASTAV, season, 'gws__merged_gw.csv')
        d = pd.read_csv(f, encoding='latin-1')
        gcol = 'GW' if 'GW' in d.columns else 'round'
        d = d.rename(columns={gcol: 'g', 'transfers_in': 't_in', 'transfers_out': 't_out', 'transfers_balance': 't_bal'})
        P = d.groupby(['element', 'g'], as_index=False)[['value', 'selected', 't_in', 't_out', 't_bal']].first()
        man = (P.groupby('g').selected.sum() / 15).to_dict()
    P = P.sort_values(['element', 'g']).reset_index(drop=True)
    prev = P.groupby('element').shift(1)
    nxt = P.groupby('element').shift(-1)
    ok = (P.g - prev.g) == 1
    P['managers'] = P.g.map(man)
    floor = OWNER_FLOOR * P.managers / 100
    P['dprice'] = (P.value - prev.value).where(ok)
    P['dprice_next'] = (nxt.value - P.value).where((nxt.g - P.g) == 1)
    P['net_all'] = 100 * P.t_bal / P.managers
    P['net_owner'] = (100 * P.t_bal / np.maximum(prev.selected, floor)).where(ok)
    P['own_prev'] = (100 * prev.selected / P.managers).where(ok)
    P['season'] = season
    return P[ok & (P.g >= 3)].copy()


def logistic_threshold(x, y):
    """50% point of a logistic fit of y on x (x in % of managers)."""
    from sklearn.linear_model import LogisticRegression
    x = np.asarray(x, float)
    y = np.asarray(y, int)
    if y.sum() < 5 or (1 - y).sum() < 5:
        return np.nan
    m = LogisticRegression(C=1e4, max_iter=2000).fit(x.reshape(-1, 1), y)
    b0, b1 = m.intercept_[0], m.coef_[0][0]
    return float(-b0 / b1) if b1 > 0 else np.nan


def section_F(F, E):
    out = {}
    # --- F(ii) history: all seasons on disk
    frames = [season_prices(s, F) for s in PRICE_SEASONS]
    A = pd.concat(frames, ignore_index=True)
    per = []
    for s, d in A.groupby('season'):
        d = d.dropna(subset=['dprice', 'net_all', 'net_owner'])
        rise, fall = (d.dprice > 0).astype(int), (d.dprice < 0).astype(int)
        rec = {'season': s, 'rows': int(len(d)), 'windows': int(d.g.nunique()), 'rise_share': float(rise.mean()), 'fall_share': float(fall.mean()),
               'rho_same_abs': float(stats.spearmanr(d.dprice, d.net_all)[0]), 'rho_same_rel': float(stats.spearmanr(d.dprice, d.net_owner)[0])}
        dn = d.dropna(subset=['dprice_next'])
        rec['rho_next_abs'] = float(stats.spearmanr(dn.dprice_next, dn.net_all)[0])
        rec['rho_next_rel'] = float(stats.spearmanr(dn.dprice_next, dn.net_owner)[0])
        rec['auc_rise_abs'] = auc(rise, d.net_all)
        rec['auc_rise_rel'] = auc(rise, d.net_owner)
        rec['auc_fall_abs'] = auc(fall, -d.net_all)
        rec['auc_fall_rel'] = auc(fall, -d.net_owner)
        rec['max_rise_in_window'] = float(d.dprice.max() / 10)
        rec['max_fall_in_window'] = float(d.dprice.min() / 10)
        rec['share_windows_rise_ge_0_3'] = float((d.dprice >= 3).mean())
        # thresholds by ownership band: absolute (% of managers) vs relative (% of owners)
        th = []
        for lo_, hi_ in ((0, 1), (1, 5), (5, 15), (15, 100)):
            b = d[(d.own_prev >= lo_) & (d.own_prev < hi_) & (d.t_bal > 0)]
            t_abs = logistic_threshold(b.net_all, (b.dprice > 0))
            own_mid = float(b.own_prev.median()) if len(b) else np.nan
            b2 = d[(d.own_prev >= lo_) & (d.own_prev < hi_) & (d.t_bal < 0)]
            t_abs_f = logistic_threshold(-b2.net_all, (b2.dprice < 0))
            th.append({'own_band': f'{lo_}-{hi_}%', 'rows_pos': int(len(b)), 'rows_neg': int(len(b2)), 'owners_median_pct': own_mid,
                       'rise_threshold_pct_managers': t_abs, 'rise_threshold_pct_owners': (100 * t_abs / own_mid) if own_mid else np.nan,
                       'fall_threshold_pct_managers': t_abs_f, 'fall_threshold_pct_owners': (100 * t_abs_f / own_mid) if own_mid else np.nan})
        rec['thresholds'] = th
        per.append(rec)
    out['history'] = per
    # pooled rise rate by net transfers (% of managers) bins x ownership band: absolute or relative?
    Ap = A.dropna(subset=['dprice', 'net_all', 'own_prev'])
    Ap = Ap[Ap.t_bal > 0]
    bins = [0, 0.25, 0.5, 1, 2, 4, 100]
    Ap = Ap.assign(nb=pd.cut(Ap.net_all, bins, right=False), ob=pd.cut(Ap.own_prev, [0, 1, 5, 15, 100], right=False))
    grid = Ap.groupby(['ob', 'nb'], observed=True).agg(n=('dprice', 'size'), rise_rate=('dprice', lambda v: float((v > 0).mean()))).reset_index()
    grid['ob'] = grid.ob.astype(str)
    grid['nb'] = grid.nb.astype(str)
    out['rise_grid_pooled'] = grid.to_dict('records')
    # wildcard / free hit: are their moves in the per-player transfer counts?  2026-27: sum of transfers_in vs transfers_made
    b = panel.bootstrap()
    P26 = F['P']
    tin = P26.groupby('g').t_in.sum()
    dsel = P26.sort_values(['element', 'g']).groupby('element').selected.diff()
    gap = (dsel - P26.t_bal).abs().groupby(P26.g).sum() / 2
    wc = []
    for e in b['events']:
        if e['id'] < 2 or e['id'] > 12:
            continue
        cp = {c['chip_name']: c['num_played'] for c in e.get('chip_plays', [])}
        wc.append({'gw': e['id'], 'transfers_made': e.get('transfers_made'), 'sum_transfers_in_players': int(tin.get(e['id'], 0)),
                   'ratio': float(tin.get(e['id'], 0) / e['transfers_made']) if e.get('transfers_made') else None,
                   'wildcards': cp.get('wildcard', 0), 'free_hits': cp.get('freehit', 0),
                   'uncounted_squad_changes': float(gap.get(e['id'], np.nan))})
    W_ = pd.DataFrame(wc)
    out['wildcard_check'] = {'rows': wc,
                             'corr_gap_vs_wildcards': float(np.corrcoef(W_.uncounted_squad_changes, W_.wildcards)[0, 1]),
                             'corr_gap_vs_freehits': float(np.corrcoef(W_.uncounted_squad_changes, W_.free_hits)[0, 1]),
                             'slope_gap_per_wildcard': float(np.polyfit(W_.wildcards, W_.uncounted_squad_changes, 1)[0])}
    # --- price rise vs elite rise order (from section E, x = 5, first rises)
    out['price_vs_elite'] = {p: E[p]['rise_x5'].get('price_order') for p in ('T200', 'R500', 'PROVEN_TREND') if p in E}
    # --- F(i)/(iii): what FPL publishes in 2026-27 (eight bootstrap snapshots of the GW13 window)
    snaps = load_snapshots()
    X = []
    for k, s in enumerate(snaps):
        T = pd.Timestamp(s['price_change_last_updated'])
        for e in s['elements']:
            pr = e['price_change_projections'] or []
            X.append({'snap': k, 'T': T, 'id': e['id'], 'cost': e['now_cost'], 'tin': e['transfers_in_event'], 'tout': e['transfers_out_event'],
                      'sel': float(e['selected_by_percent']) * s['total_players'] / 100, 'selp': float(e['selected_by_percent']),
                      'pct': float(e['price_change_percent']), 'rate': e['price_change_hourly_rate'], 'lock': e['price_change_locked_until'],
                      'cal': bool(e['price_change_calibrating']), 'status': e['status'], 'form': e['form'], 'news': e['news'],
                      'l0': pr[0]['likelihood'] if pr else None, 'p0': float(pr[0]['projected_percent']) if pr else np.nan,
                      'tp': s['total_players']})
    X = pd.DataFrame(X)
    X['net'] = X.tin - X.tout
    times = [s['price_change_last_updated'] for s in snaps]
    mins_ = sorted({pd.Timestamp(t).minute for t in times})
    tot = X.groupby('snap').agg(T=('T', 'first'), tin=('tin', 'sum'), tout=('tout', 'sum'), locked=('lock', lambda v: int(v.notna().sum())),
                                calibrating=('cal', 'sum'), players=('id', 'size')).reset_index()
    changed_fields = []
    for k in range(1, len(snaps)):
        a = X[X.snap == k - 1].set_index('id')
        bb = X[X.snap == k].set_index('id')
        ids = a.index.intersection(bb.index)
        changed_fields.append({'from': times[k - 1][:16], 'to': times[k][:16],
                               'players_tin_changed': int((a.loc[ids, 'tin'] != bb.loc[ids, 'tin']).sum()),
                               'players_selected_pct_changed': int((a.loc[ids, 'selp'] != bb.loc[ids, 'selp']).sum()),
                               'players_pct_changed': int((a.loc[ids, 'pct'] != bb.loc[ids, 'pct']).sum()),
                               'players_form_changed': int((a.loc[ids, 'form'] != bb.loc[ids, 'form']).sum()),
                               'players_news_changed': int((a.loc[ids, 'news'] != bb.loc[ids, 'news']).sum()),
                               'players_cost_changed': int((a.loc[ids, 'cost'] != bb.loc[ids, 'cost']).sum())})
    # price changes at the nightly price-change times straddled by consecutive snapshots
    nights = []
    for k in range(1, len(snaps)):
        a = X[X.snap == k - 1].set_index('id')
        bb = X[X.snap == k].set_index('id')
        ids = a.index.intersection(bb.index)
        ch = bb.loc[ids, 'cost'] - a.loc[ids, 'cost']
        if (ch != 0).sum() == 0:
            continue
        up, dn = ch[ch > 0].index, ch[ch < 0].index
        rest = ids.difference(up.union(dn))
        nights.append({'from': times[k - 1][:16], 'to': times[k][:16], 'rises': int(len(up)), 'falls': int(len(dn)),
                       'meter_before_rises': sorted(a.loc[up, 'pct'].round(1).tolist()), 'meter_before_falls': sorted(a.loc[dn, 'pct'].round(1).tolist()),
                       'meter_after_rises': sorted(bb.loc[up, 'pct'].round(1).tolist()),
                       'unchanged_with_meter_ge_100': int((a.loc[rest, 'pct'] >= 100).sum()), 'unchanged_with_meter_le_minus_100': int((a.loc[rest, 'pct'] <= -100).sum()),
                       'likelihood_before_rises': a.loc[up, 'l0'].tolist(), 'likelihood_before_falls': a.loc[dn, 'l0'].tolist(),
                       'unchanged_with_likelihood_5': int((a.loc[rest, 'l0'].abs() >= 5).sum())})
    # what moves the meter: change in meter vs change in net transfers between snapshots without a price change
    mv = []
    for a_, b_ in ((0, 1), (2, 6), (6, 7)):
        a = X[X.snap == a_].set_index('id')
        bb = X[X.snap == b_].set_index('id')
        ids = a.index.intersection(bb.index)
        d = pd.DataFrame({'dnet': bb.loc[ids, 'net'] - a.loc[ids, 'net'], 'dpct': bb.loc[ids, 'pct'] - a.loc[ids, 'pct'],
                          'sel': a.loc[ids, 'sel'], 'selp': a.loc[ids, 'selp'], 'same': bb.loc[ids, 'cost'] == a.loc[ids, 'cost'],
                          'locked': a.loc[ids, 'lock'].notna() | bb.loc[ids, 'lock'].notna(), 'rate': bb.loc[ids, 'rate'],
                          'hours': (bb.loc[ids, 'T'] - a.loc[ids, 'T']).dt.total_seconds() / 3600})
        d = d[d.same & ~d.locked]
        big = d[(d.dnet.abs() >= 2000) & (d.dpct.abs() >= 1)].copy()
        if len(big) < 10:
            continue
        big['implied'] = 100 * big.dnet / big.dpct
        q = big[big.implied > 0]
        bands = []
        for lo_, hi_ in ((0, 1), (1, 5), (5, 15), (15, 30), (30, 101)):
            bq = q[(q.selp >= lo_) & (q.selp < hi_)]
            if len(bq):
                bands.append({'own_band': f'{lo_}-{hi_}%', 'n': int(len(bq)), 'implied_net_transfers_per_100': float(bq.implied.median()),
                              'as_pct_of_owners': float((100 * bq.implied / bq.sel).median())})
        mv.append({'from': times[a_][:16], 'to': times[b_][:16], 'hours': float(big.hours.iloc[0]), 'n': int(len(big)),
                   'share_same_sign': float((np.sign(big.dnet) == np.sign(big.dpct)).mean()),
                   'r_meter_vs_net': float(np.corrcoef(big.dpct, big.dnet)[0, 1]),
                   'r_meter_vs_net_over_owners': float(np.corrcoef(big.dpct, big.dnet / big.sel)[0, 1]),
                   'slope_log_threshold_vs_log_owners': float(np.polyfit(np.log10(q.sel), np.log10(q.implied), 1)[0]) if len(q) > 5 else None,
                   'implied_median': float(q.implied.median()) if len(q) else None, 'by_ownership': bands,
                   'r_hourly_rate_vs_net_per_hour': float(np.corrcoef(big.rate, big.dnet / big.hours)[0, 1])})
    # projections: likelihood vs projected meter
    lk = X.dropna(subset=['p0'])
    proj = {'likelihood_values': sorted(int(v) for v in lk.l0.dropna().unique()),
            'share_l5_with_projection_ge_100': float((lk[lk.l0 == 5].p0 >= 100).mean()) if (lk.l0 == 5).any() else None,
            'share_projection_ge_100_with_l5': float((lk[lk.p0 >= 100].l0 == 5).mean()) if (lk.p0 >= 100).any() else None,
            'share_lminus5_with_projection_le_minus100': float((lk[lk.l0 == -5].p0 <= -100).mean()) if (lk.l0 == -5).any() else None}
    locks = X[X.lock.notna()]
    lock_info = {'per_snapshot': tot[['T', 'locked']].assign(T=tot['T'].astype(str)).to_dict('records'),
                 'status_of_locked_latest': locks[locks.snap == len(snaps) - 1].status.value_counts().to_dict(),
                 'meter_of_locked_abs_max': float(locks.pct.abs().max()) if len(locks) else None,
                 'flagged_not_locked_latest': int(((X.snap == len(snaps) - 1) & X.status.isin(['i', 'd', 's', 'u']) & X.lock.isna()).sum()),
                 'flagged_latest': int(((X.snap == len(snaps) - 1) & X.status.isin(['i', 'd', 's', 'u'])).sum()),
                 'flagged_locked_latest': int(((X.snap == len(snaps) - 1) & X.status.isin(['i', 'd', 's', 'u']) & X.lock.notna()).sum()),
                 'hours_to_unlock_latest': sorted(((pd.to_datetime(locks[locks.snap == len(snaps) - 1].lock) - locks[locks.snap == len(snaps) - 1]['T']).dt.total_seconds() / 3600).round(0).astype(int).tolist())}
    gs = snaps[-1]['game_settings']
    out['fpl_2026'] = {'snapshots': times, 'status_minutes': mins_, 'flows': tot.assign(T=tot['T'].astype(str)).to_dict('records'),
                       'field_changes_between_snapshots': changed_fields, 'nights': nights, 'meter_movement': mv,
                       'projections': proj, 'locks': lock_info, 'price_change_deadlines_latest': snaps[-1]['price_change_deadlines'],
                       'game_settings': gs, 'events_transfers_made': {e['id']: e['transfers_made'] for e in snaps[-1]['events'] if e['id'] in (12, 13)}}
    # --- F(iii) collector sizing: a compact snapshot of the fields that matter
    keep = ('id', 'now_cost', 'cost_change_event', 'transfers_in_event', 'transfers_out_event', 'selected_by_percent', 'status',
            'chance_of_playing_next_round', 'news_added', 'price_change_percent', 'price_change_hourly_rate', 'price_change_locked_until', 'form')
    comp = [[e.get(k) for k in keep] for e in snaps[-1]['elements']]
    raw = json.dumps({'t': times[-1], 'fields': keep, 'rows': comp}, separators=(',', ':')).encode()
    gz = gzip.compress(raw, 9)
    boot_path = os.path.join(paths.CURRENT, 'bootstrap.json')
    with open(boot_path, 'rb') as fh:
        full = fh.read()
    out['collector'] = {'fields': keep, 'compact_bytes_raw': len(raw), 'compact_bytes_gzip': len(gz),
                        'bootstrap_bytes_raw': len(full), 'bootstrap_bytes_gzip': len(gzip.compress(full, 6)),
                        'per_week': {'hourly + extra': None}}
    cadences = {'every hour': 7 * 24, 'every 3 hours': 7 * 8, 'hourly + 15-min around 00:00 UTC and the 3 h before the deadline': 7 * 24 + 7 * 8 + 12}
    out['collector']['per_week'] = {k: {'snapshots': n, 'requests': n, 'storage_mb_gzip': n * len(gz) / 1e6,
                                        'download_mb': n * len(gzip.compress(full, 6)) / 1e6} for k, n in cadences.items()}
    return out


# ===================================================================================== web reading (C4, F(i)) ======
# Collected on 30 Nov 2026 by a web-only lookup (WebSearch/WebFetch; no FPL API request, nothing downloaded).  Links
# as found; the Wayback contents were not opened (the archive blocked the fetch tool; captures listed via its API).
DATASETS = [
    {'name': 'vaastav/Fantasy-Premier-League', 'url': 'https://github.com/vaastav/Fantasy-Premier-League', 'kind': 'dataset',
     'contains': 'player-level data per gameweek (overall ownership only); the only manager data is the 2019-20 top-10 overall managers\' picks per gameweek (data/2019-20/managers/top_managers_gwPicks.csv)',
     'coverage': '2016-17 to 2026-27 (player level); top 10 managers 2019-20 only', 'licence': 'MIT', 'status': 'commits continue (24 Nov 2026), README says weekly updates stopped after 2024-25'},
    {'name': 'Kaggle: FPL Top 50 Managers 19/20', 'url': 'https://www.kaggle.com/datasets/plavak10/fpl-top-50-managers-1920', 'kind': 'dataset',
     'contains': 'season totals of the 2019-20 top 50 (formations, captaincy, chips, transfers, hits); no ownership by gameweek', 'coverage': '2019-20', 'licence': 'CC0', 'status': 'stale (Aug 2020)'},
    {'name': 'PLOS ONE (2021), top-1M teams', 'url': 'https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0246698', 'kind': 'not public',
     'contains': 'per-gameweek teams of the top 1M managers', 'coverage': '2018-19', 'licence': 'not shared (GDPR); on request from the authors', 'status': '-'},
    {'name': '"Elite 64" EO CSVs', 'url': 'https://github.com/flusskrebs-max/fpl-rank-solver/pull/1', 'kind': 'dataset',
     'contains': 'hand-transcribed effective ownership of an elite set', 'coverage': '2026-27 GW1-5 only', 'licence': 'none (attribution in NOTICE)', 'status': 'one-off'},
    {'name': 'LiveFPL top-10k pages', 'url': 'https://plan.livefpl.net/top10k_summary', 'kind': 'website',
     'contains': 'per-gameweek top-10k effective ownership (players above 10% EO) and captaincy; also /EO, /rank_tiers (top 100 to 6M), /elite ("Best 1000 Managers of All Time", season ranks 2014/15-2025/26)',
     'coverage': 'current season', 'licence': 'none stated (HTML only)', 'status': 'live'},
    {'name': 'Wayback captures of LiveFPL top10k_summary', 'url': 'http://web.archive.org/web/20220525025000/https://www.livefpl.net/top10k_summary', 'kind': 'archive',
     'contains': 'probably the season\'s per-gameweek top-10k EO (above 10%) and captaincy in end-of-season captures; content not verified',
     'coverage': 'captures 2021-01, 2021-05, 2022-05, 2023-06, 2024-11, 2024-12, 2025-03, 2025-06, 2026-05 (no 2023-24 end-of-season capture)', 'licence': 'none stated', 'status': 'best historical lead'},
    {'name': 'FPL Template top 10k', 'url': 'https://fpltemplate.com/top-10k', 'kind': 'website',
     'contains': 'top-10k ownership, EO, captaincy, chips "read at the deadline"; a 2024 blog said top-100k teams were downloadable as CSV (not confirmed now)', 'coverage': '2026-27 GW5-12 browsable', 'licence': 'none stated', 'status': 'live'},
    {'name': 'Fantasy Football Pundit top-10k table', 'url': 'https://www.fantasyfootballpundit.com/fpl-top-10k-ownership-table/', 'kind': 'website',
     'contains': 'top 10k/1k/100 ownership and captaincy', 'coverage': 'current gameweek; Wayback captures from Dec 2021', 'licence': 'none stated', 'status': 'live'},
    {'name': 'FPL Focal', 'url': 'https://fpl.page/top10k', 'kind': 'website', 'contains': 'EO for top 1k, 10k, 100k, 500k, 1M',
     'coverage': 'current gameweek; Wayback from Mar 2024', 'licence': 'all rights reserved', 'status': 'live'},
    {'name': 'FPL Review "Elite 1000"', 'url': 'https://docs.fplreview.com/team-analysis/elite-1000/', 'kind': 'website',
     'contains': 'a fixed sample of 1,000 strong managers chosen before the season', 'coverage': 'not verified (JavaScript page)', 'licence': 'not stated; possibly paywalled', 'status': 'live'},
    {'name': 'Fantasy Football Fix weekly stats posts', 'url': 'https://www.fantasyfootballfix.com/blog-index/fpl-gameweek-32-stats/', 'kind': 'article archive',
     'contains': 'top-10k/100k/1M EO, captaincy and chips tables for headline players', 'coverage': 'per gameweek posts, e.g. 2024-25', 'licence': 'none stated', 'status': 'archive'},
    {'name': 'Fantasy Football Scout "top 10k" articles', 'url': 'https://www.fantasyfootballscout.co.uk/2022/04/16/fpl-top-10k-chip-usage-and-players-owned-for-double-gameweek-33/', 'kind': 'article archive',
     'contains': 'headline top-10k ownership and chips in some gameweeks', 'coverage': '2018-2023 (seen in search results)', 'licence': 'none stated', 'status': 'archive'},
]
PRICE_FACTS = [
    {'statement': 'Prices move with each player\'s popularity in the transfer market; FPL does not reveal the formula, and both the formula and the timing include variable factors.',
     'status': 'official', 'source': 'https://www.premierleague.com/en/news/2174907; FPL FAQ quoted at https://www.fantasyfootballscout.co.uk/2023/06/01/when-do-fpl-price-changes-take-place'},
    {'statement': 'From 2026-27 changes happen each day at 00:00 UK time (earlier seasons: around 01:30 GMT, widely reported).',
     'status': 'official', 'source': 'https://www.premierleague.com/en/news/4679873; https://www.premierleague.com/en/news/4680462', 'observed': 'nights'},
    {'statement': 'A player moves at most GBP 0.1m a day and at most GBP 0.3m in a gameweek.', 'status': 'official',
     'source': 'https://www.premierleague.com/en/news/2858775; https://www.premierleague.com/en/news/4680462', 'observed': 'max_window'},
    {'statement': 'The 2026-27 Price Change Predictor shows each player\'s progress towards the threshold; above 100% a change is expected; it updates every 15 minutes and has a calibration period of at least one gameweek.',
     'status': 'official', 'source': 'https://www.premierleague.com/en/news/4680462', 'observed': 'meter'},
    {'statement': 'Selling price: you keep half of any rise, rounded down to GBP 0.1m (bought at 5.0, risen 0.3: sells at 5.1); falls are passed on in full.',
     'status': 'official (rise rule); widely reported (falls)', 'source': 'https://www.premierleague.com/en/news/2858775; the API\'s game_settings.transfers_sell_on_fee = 0.5'},
    {'statement': 'The net-transfer counter resets after a change.', 'status': 'widely reported', 'source': 'Fantasy Football Scout 2015; FPL Core 2026', 'observed': 'reset'},
    {'statement': 'Wildcard (and Free Hit) transfers do not count towards price changes.', 'status': 'widely reported for Wildcards, never confirmed by FPL; uncertain for Free Hit',
     'source': 'Fantasy Football Scout 2023/2026; OneFPL 2026 (not confirmed); livefpl.com blog 2026 says they count', 'observed': 'wildcards'},
    {'statement': 'What the threshold depends on: ownership (FPL Core part 2, fploracle), a fixed ~200-240k net transfers (FPL Core part 3), or active managers for rises and owners for falls (Fantasy Football Scout 2015).',
     'status': 'uncertain', 'source': 'https://www.fplcore.com/blog/720000-rows-of-obsession-cracking-the-fpl-price-algorithm-part-2-of-7; https://fplcore.wordpress.com/2026/02/23/one-threshold-to-rule-them-all-cracking-the-fpl-price-algorithm-part-3-of-7/', 'observed': 'threshold'},
    {'statement': 'Newly listed players are locked for a while; flagged players need more transfers or are locked for days after a flag.', 'status': 'widely reported (new players); uncertain (flags: "three days", "a week", or "no lock mechanic")',
     'source': 'Fantasy Football Scout 2015; fploracle 2026; allaboutfpl 2021/2023; FPLSquid 2026', 'observed': 'locks'},
    {'statement': 'Other managers\' squads and transfers for the coming gameweek are not visible before its deadline (picks answer 404 until then).', 'status': 'widely reported, consistent with the app\'s cache',
     'source': 'https://dev.to/odeeb/fpl-api-endpoints-complete-reference-for-202627-5g3d; GitHub issues 2026'},
    {'statement': 'bootstrap-static is served with cache-control max-age=300 (at most about 5 minutes stale); entry and live endpoints return 503 "the game is being updated" for a while after deadlines.',
     'status': 'widely reported', 'source': 'dev.to 2026; github.com/United-4-Sports/go-fantasy-pl/issues/66'},
]
LABELS_D = [
    {'label': 'Core', 'kind': 'observed', 'rule': 'owned by 30%+ of the elite panel at each of the last 3 deadlines', 'why': 'core holdings persist: 84-93% are still 30%+ three weeks later; they fill most of an elite squad'},
    {'label': 'Rising', 'kind': 'observed (one deadline old)', 'rule': 'elite ownership up 5+ points at the last deadline from under 40%', 'why': 'the move itself; the crowd keeps buying for 1-2 windows after, and price rises usually follow'},
    {'label': 'Watch', 'kind': 'predicted', 'rule': 'not yet rising among the elite, but in the model\'s weekly top 10 (or crowd buying 0.5%+ of managers with form 5+)', 'why': 'best simple precursors; expect roughly 2-3 of 10 to be added within a week'},
    {'label': 'Fading / Hold', 'kind': 'observed + predicted', 'rule': 'still 10%+ owned but down 2-5 points at the last deadline, or flat after a peak, or in the model\'s drop list', 'why': 'elite ownership flattens about one window before the crowd sells'},
    {'label': 'Dropped / Sell', 'kind': 'observed (one deadline old)', 'rule': 'elite ownership down 5+ points at the last deadline from 10%+', 'why': 'the move itself; drops are hard to foresee'},
    {'label': 'N', 'kind': 'observed', 'rule': 'under 3% elite ownership and no Watch signal', 'why': '-'},
    {'label': '–', 'kind': 'observed', 'rule': 'not playing (as now: 0-1 boxes or no recent games)', 'why': '-'},
]


# ===================================================================================== report (HTML) ================
import html as _html     # noqa: E402

CSS = """
:root{--bg:#fbfaf7;--surface:#fff;--ink:#1d1d1b;--muted:#5d5a53;--line:#e2ded5;--accent:#2457a6;--good:#1f7a4d;--warn:#9a5b00;--bad:#a33a2b;--chip:#efece4;
--font:system-ui,-apple-system,"Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif;--mono:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace}
@media (prefers-color-scheme: dark){:root:not([data-theme="light"]){--bg:#15161a;--surface:#1d1f24;--ink:#ecebe7;--muted:#a9a59c;--line:#33363d;--accent:#8db3f0;--good:#6cc79a;--warn:#e0b060;--bad:#f08b7a;--chip:#2a2d33}}
:root[data-theme="dark"]{--bg:#15161a;--surface:#1d1f24;--ink:#ecebe7;--muted:#a9a59c;--line:#33363d;--accent:#8db3f0;--good:#6cc79a;--warn:#e0b060;--bad:#f08b7a;--chip:#2a2d33}
*{box-sizing:border-box}html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.55 var(--font)}
main{max-width:860px;margin:0 auto;padding:16px 16px 64px}
h1{font-size:1.6rem;line-height:1.25;margin:.4rem 0 .2rem}h2{font-size:1.25rem;margin:2.2rem 0 .6rem;padding-top:.6rem;border-top:1px solid var(--line)}
h3{font-size:1.05rem;margin:1.4rem 0 .4rem}p,li{max-width:72ch}a{color:var(--accent);overflow-wrap:anywhere}
.sub{color:var(--muted);margin:0 0 .8rem}.badge{display:inline-block;background:var(--chip);border-radius:999px;padding:.1rem .6rem;font-size:.8rem;color:var(--muted);margin:.1rem .2rem .1rem 0}
.box{background:var(--surface);border:1px solid var(--line);border-radius:10px;padding:.8rem 1rem;margin:.8rem 0}
.box h3{margin-top:.2rem}.yes{color:var(--good)}.no{color:var(--bad)}.thin{color:var(--warn)}
.tw{overflow-x:auto;margin:.6rem 0 1rem;border:1px solid var(--line);border-radius:8px;background:var(--surface)}
table{border-collapse:collapse;width:100%;font-size:.86rem}th,td{padding:.35rem .5rem;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}
th{font-weight:600;color:var(--muted);background:var(--surface)}td.n,th.n{text-align:right;font-variant-numeric:tabular-nums}td.n{white-space:nowrap}
tr:last-child td{border-bottom:0}caption{caption-side:bottom;text-align:left;color:var(--muted);font-size:.8rem;padding:.4rem .5rem}
details{margin:.6rem 0}summary{cursor:pointer;color:var(--accent)}code{font-family:var(--mono);font-size:.85em;background:var(--chip);padding:0 .25rem;border-radius:4px;overflow-wrap:anywhere}
nav.toc{font-size:.9rem;columns:2;column-gap:1.5rem}nav.toc a{display:block;padding:.1rem 0}
.k{font-size:.8rem;color:var(--muted)}.st{font-size:.75rem;border-radius:4px;padding:0 .3rem;-webkit-box-decoration-break:clone;box-decoration-break:clone}
.st.official{background:color-mix(in srgb,var(--good) 18%,transparent)}.st.widely{background:color-mix(in srgb,var(--accent) 18%,transparent)}.st.uncertain{background:color-mix(in srgb,var(--warn) 22%,transparent)}.st.ours{background:var(--chip)}
button.theme{float:right;background:var(--chip);color:var(--ink);border:1px solid var(--line);border-radius:999px;padding:.2rem .7rem;font:inherit;font-size:.8rem;cursor:pointer}
@media (max-width:520px){body{font-size:15px}nav.toc{columns:1}h1{font-size:1.35rem}
.tw{overflow-x:visible}.tw table,.tw tbody,.tw tr,.tw td,.tw caption{display:block;width:100%}.tw thead{display:none}
.tw tr{padding:.35rem 0;border-bottom:1px solid var(--line)}.tw tr:last-child{border-bottom:0}
.tw td{border:0;padding:.12rem .6rem;text-align:left!important;white-space:normal!important;font-size:.84rem}
.tw td::before{content:attr(data-label);display:block;font-size:.7rem;line-height:1.25;color:var(--muted)}
.tw td:first-child{font-weight:600}.tw td:first-child::before{display:none}}
"""
JS = """(function(){var r=document.documentElement,k='elite-phase1-theme';try{var s=localStorage.getItem(k);if(s)r.setAttribute('data-theme',s)}catch(e){}
var b=document.getElementById('theme');if(!b)return;b.addEventListener('click',function(){var cur=r.getAttribute('data-theme')||(matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light');
var nx=cur==='dark'?'light':'dark';r.setAttribute('data-theme',nx);try{localStorage.setItem(k,nx)}catch(e){}})})();"""


def _e(x):
    return _html.escape(str(x))


def _f(x, d=2, pct=False, plus=False):
    if x is None or (isinstance(x, float) and not np.isfinite(x)):
        return '—'
    v = 100 * x if pct else x
    s = f'{v:+.{d}f}' if plus else f'{v:.{d}f}'
    return s + ('%' if pct else '')


def _ci(m, lo, hi, d=2, plus=False, pct=False):
    if m is None:
        return '—'
    return f'{_f(m, d, pct, plus)} [{_f(lo, d, pct, plus)}, {_f(hi, d, pct, plus)}]'


def _tbl(head, rows, num=(), caption=None, cls=''):
    h = ''.join(f'<th class="n">{_e(c)}</th>' if j in num else f'<th>{_e(c)}</th>' for j, c in enumerate(head))
    body = ''
    lab = [_e(c) for c in head]
    for r in rows:
        body += '<tr>' + ''.join(f'<td class="n" data-label="{lab[j]}">{c}</td>' if j in num else f'<td data-label="{lab[j]}">{c}</td>'
                                 for j, c in enumerate(r)) + '</tr>'
    cap = f'<caption>{caption}</caption>' if caption else ''
    return f'<div class="tw {cls}"><table>{cap}<thead><tr>{h}</tr></thead><tbody>{body}</tbody></table></div>'


def _get_score(d, name):
    return d.get(name) or {}


def write_report(res, path):
    A, B1, B2, B3, B4, C_, E, Fp = (res[k] for k in ('A', 'B1', 'B2', 'B3', 'B4', 'C', 'E', 'F'))
    ranks = A['ranks']
    o = []
    add = o.append
    # -------- numbers used in the summary
    t200, r500, p12 = B1['T200'], B1['R500'], B1['P12']
    ll = {p: {x['lag']: x for x in B1[p]['lead_lag']} for p in ('T200', 'R500', 'P12')}
    cn = t200['crowd_next_on_elite']
    en = t200['elite_next_on_crowd']
    ev5 = next(e for e in t200['events'] if e['x'] == 5 and e['kind'] == 'rise')
    lv12 = next(l for l in B3['T200']['levels'] if l['gw'] == 12)
    lv3 = next(l for l in B3['T200']['levels'] if l['gw'] == 3)
    pers = {(x['level'], x['weeks_ahead']): x for x in B3['T200']['persistence']}
    pr = B1['T200']['price_rises_after_panel_rise']
    b4t = B4['T200']['next week']['adds']
    b4r = B4['R500']['next week']['adds']
    prt = B4['T200']['next week']['adds_paired']
    prr = B4['R500']['next week']['adds_paired']
    e_r = E['R500']['rise_x5']['precursors']['table']
    e_t = E['T200']['rise_x5']['precursors']['table']
    pre = {x['precursor']: x for x in e_r}
    pre_t = {x['precursor']: x for x in e_t}
    sub = C_['subsampling']
    f26 = Fp['fpl_2026']
    hist = Fp['history']

    def hits(d, n):
        s = _get_score(d, n)
        return _ci(s.get('hits_per_week'), (s.get('p_lo') or 0) * 10, (s.get('p_hi') or 0) * 10, 1)

    add('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">')
    add('<title>Elite managers, phase 1</title><meta name="color-scheme" content="light dark">')
    add(f'<style>{CSS}</style></head><body><main>')
    add('<button class="theme" id="theme" type="button" aria-label="Switch light or dark">Theme</button>')
    add('<h1>Elite managers, phase 1</h1>')
    add(f'<p class="sub">What the manager data already on disk can and cannot say about the best managers\' moves, 2026-27 GW1-12. '
        f'Written {_e(res["meta"]["created_utc"][:10])}. No FPL API request was made.</p>')
    add('<p><span class="badge">exploratory</span><span class="badge">one season</span><span class="badge">9 transfer windows of panel moves</span>'
        '<span class="badge">panels chosen with hindsight</span><span class="badge">intervals: bootstrap over players and gameweeks</span></p>')
    add('<nav class="toc box"><a href="#findings">Findings in plain English</a><a href="#A">A. Manager data on disk</a><a href="#B1">B1. Do top managers move first?</a>'
        '<a href="#B2">B2. What players look like before a move</a><a href="#B3">B3. Regular inventory</a><a href="#B4">B4. Can next week\'s moves be predicted?</a>'
        '<a href="#E">E. Precursors visible before the deadline</a><a href="#C">C. A proper elite panel: options and costs</a><a href="#C4">C4. Public datasets</a>'
        '<a href="#F">F. How prices move</a><a href="#D">D. Proposed labels</a><a href="#design">Recommended design</a><a href="#limits">Limitations and provenance</a></nav>')

    # ================================================================ findings
    add('<h2 id="findings">Findings in plain English</h2>')
    add('<div class="box"><h3>How thin the data is</h3><ul>')
    add(f'<li><b>There is no top-0.1% panel on disk.</b> The only manager panels with several weeks of squads are the original study\'s '
        f'<b>top 200</b> overall and <b>500 managers ranked about 100k-1M</b>, both picked from the standings around GW11, with squads for GW3-12. '
        f'That is <b>hindsight</b>: the top 200 had a median overall rank of {ranks["T200"]["3"]["rank_median"]:,.0f} at GW3 and '
        f'{ranks["T200"]["11"]["rank_median"]:,.0f} at GW11; they are in the top 200 partly because their moves worked.</li>')
    add(f'<li>The no-hindsight <b>proven panel</b> (top tenth of a random sample, ranked on points through the week before) has squads for only '
        f'GW11 and GW12, and it is the top ~8% of managers, not the top 0.1%: at GW11 its median overall rank was {ranks["P12"]["11"]["rank_median"]:,.0f} '
        f'and {ranks["P12"]["11"]["top_0_1pct"]} of its 1,420 managers were in the top 0.1%.</li>')
    add(f'<li>Proven-panel ownership over GW4-12 exists for only {A["trend_players"]} players (chosen at GW12), and its weekly changes mix real moves with the '
        f'panel being re-ranked on points every week. The ~18,000 random-sample histories the brief expected are <b>not on disk</b> '
        f'(only {len(A["histories_cached"])} entry histories are cached), so prior-season records cannot be measured yet.</li>')
    add(f'<li>Everything below rests on 9 transfer windows (GW4-12). Panel "buys" (5+ points of the panel adding a player in one week): '
        f'{ev5["events"]} for the top 200. First-time rises in section E: {E["T200"]["rise_x5"]["events"]} (top 200), {E["R500"]["rise_x5"]["events"]} (rank 100k-1M). Treat every number as exploratory.</li></ul></div>')
    add('<div class="box"><h3 class="yes">Supported this season</h3><ul>')
    add(f'<li><b>Regular inventory is real and concentrated.</b> At GW12, players owned by 30%+ of the top 200 fill {lv12["slots_30plus"]:.1f} of the 15 '
        f'squad places of an average top-200 team (up from {lv3["slots_30plus"]:.1f} at GW3). A 30%+ holding is still 30%+ a week later '
        f'{_f(pers[(30, 1)]["stay_rate"], 0, pct=True)} of the time and three weeks later {_f(pers[(30, 3)]["stay_rate"], 0, pct=True)}. '
        f'Punts (3-10%) almost never become core within three weeks (2-4%).</li>')
    add(f'<li><b>The top 200 move slightly before the crowd; the wider good-manager panels move with it.</b> The top 200\'s weekly change '
        f'matches the crowd\'s change the next week (rho {_f(ll["T200"][1]["rho"])}) more than the week before ({_f(ll["T200"][-1]["rho"])}), and it '
        f'helps predict the crowd\'s next move beyond the crowd\'s own momentum (coefficient {_ci(cn["coef_elite_now"], cn["elite_lo"], cn["elite_hi"])}), '
        f'while the crowd adds little to predicting the top 200\'s next move ({_ci(en["coef_crowd_now"], en["crowd_lo"], en["crowd_hi"])}). '
        f'The rank 100k-1M panel and the proven panel move mostly in the same week as the crowd (same-week rho {_f(ll["R500"][0]["rho"])} and {_f(ll["P12"][0]["rho"])}).</li>')
    add(f'<li><b>Price rises follow top-200 buys.</b> After the top 200 add a player (5+ points), his price rose in the next window '
        f'{_f(pr["next window"]["event_rate"], 0, pct=True)} of the time and within two windows {_f(pr["next two windows"]["event_rate"], 0, pct=True)} '
        f'(similarly owned players: {_f(pr["next window"]["baseline_same_ownership"], 0, pct=True)} and {_f(pr["next two windows"]["baseline_same_ownership"], 0, pct=True)}).</li>')
    add(f'<li><b>Before a panel buys, the player is already in form, playing and being bought by the crowd</b>, more than he is "rising". '
        f'FPL form alone separates top-200 buys from everyone else with a within-week AUC of {_f(B2["T200"]["buy"]["auc_form_alone"])} '
        f'(rank 100k-1M: {_f(B2["R500"]["buy"]["auc_form_alone"])}). Of the user\'s candidate signals only crowd transfers in added '
        f'measurably to form (rank 100k-1M: {(lambda g: _ci(g["gain"], g["lo"], g["hi"], 3, plus=True))(next(g for g in B2["R500"]["buy"]["vs_form"] if g["signal"] == "tin_pct"))} AUC; '
        f'top 200: {(lambda g: _ci(g["gain"], g["lo"], g["hi"], 3, plus=True))(next(g for g in B2["T200"]["buy"]["vs_form"] if g["signal"] == "tin_pct"))}). '
        f'Top-200 buys were less crowded than crowd buys (owned by {_f(next(t["mean_panel"] for t in B2["T200"]["buy"]["table"] if t["signal"] == "own_all"), 1)}% '
        f'vs {_f(next(t["mean_crowd"] for t in B2["T200"]["buy"]["table"] if t["signal"] == "own_all"), 1)}% of all managers).</li>')
    add(f'<li><b>A simple combined score beats form and crowd transfers at flagging next week\'s adds, and mostly beats the app\'s labels.</b> Of 10 players flagged per week, '
        f'the top 200 added (5+ points) {_f(b4t["Combined model"]["hits_per_week"], 1)} on average, against {_f(b4t["FPL form"]["hits_per_week"], 1)} for form, '
        f'{_f(b4t["Crowd transfers in, last window"]["hits_per_week"], 1)} for crowd transfers, {_f(b4t["v1 label"]["hits_per_week"], 1)} for v1 and '
        f'{_f(b4t["v5.3 label"]["hits_per_week"], 1)} for v5.3 labels (rank 100k-1M: {_f(b4r["Combined model"]["hits_per_week"], 1)} vs '
        f'{_f(b4r["FPL form"]["hits_per_week"], 1)}-{_f(max(b4r[k]["hits_per_week"] for k in ("FPL form", "Crowd transfers in, last window", "v1 label", "v5.3 label")), 1)}). '
        f'Paired over weeks, the extra hits over form are {_ci(prt["FPL form"]["extra_hits_per_week"], prt["FPL form"]["hits_lo"], prt["FPL form"]["hits_hi"], 1, plus=True)} '
        f'(top 200) and {_ci(prr["FPL form"]["extra_hits_per_week"], prr["FPL form"]["hits_lo"], prr["FPL form"]["hits_hi"], 1, plus=True)} (rank 100k-1M); over the v5.3 labels '
        f'{_ci(prt["v5.3 label"]["extra_hits_per_week"], prt["v5.3 label"]["hits_lo"], prt["v5.3 label"]["hits_hi"], 1, plus=True)} (top 200, not established) and '
        f'{_ci(prr["v5.3 label"]["extra_hits_per_week"], prr["v5.3 label"]["hits_lo"], prr["v5.3 label"]["hits_hi"], 1, plus=True)}. For the top 200 the panel\'s own last move '
        f'does as well as the combined score ({_ci(-prt["Panel momentum (its change last window)"]["extra_hits_per_week"], -prt["Panel momentum (its change last window)"]["hits_hi"], -prt["Panel momentum (its change last window)"]["hits_lo"], 1, plus=True)} hits), '
        f'and over three weeks the combined score reaches {_f(B4["T200"]["next 3 weeks"]["adds"]["Combined model"]["hits_per_week"], 1)} and '
        f'{_f(B4["R500"]["next 3 weeks"]["adds"]["Combined model"]["hits_per_week"], 1)} hits of 10 (10+ point adds).</li>')
    add(f'<li><b>The best pre-deadline precursors are crowd buying and form, not rising underlying numbers.</b> Before a first rise of the rank 100k-1M panel, '
        f'"0.5%+ of all managers bought him last window" fired {_f(pre["R1a_crowd_buying"]["hit_rate"], 0, pct=True)} of the time '
        f'(false alarms {_f(pre["R1a_crowd_buying"]["false_alarm_rate"], 0, pct=True)}); with form 5+ as well: hit {_f(pre["R1a and R6"]["hit_rate"], 0, pct=True)}, '
        f'false alarms {_f(pre["R1a and R6"]["false_alarm_rate"], 1, pct=True)}, {_f(pre["R1a and R6"]["lift"], 0)} times the base rate. '
        f'"Minutes rising" and "xG+xA rising" fired about as often before rises as at random.</li>')
    add(f'<li><b>Prices:</b> in eight seasons a window\'s chance of a rise follows absolute net transfers (50% at about 1.5-2.5% of all managers, whatever '
        f'the ownership), while falls scale with owners. This season FPL publishes its own price meter: at both nightly changes we straddled, every '
        f'riser was at 100%+ and every faller near -100% beforehand, and nobody else was.</li></ul></div>')
    add('<div class="box"><h3 class="no">Not supported, or not testable here</h3><ul>')
    vm = B2['v1_minutes_check']
    add('<li><b>Rising xG/xA, minutes or starts rising, falling team xGA:</b> no detectable difference before panel buys (intervals span zero). '
        f'The original study\'s "minutes rising 27 vs 4" reproduces exactly ({vm["all_rows"]["events"]} buys, {_f(vm["all_rows"]["rise_events"], 1)} vs '
        f'{_f(vm["all_rows"]["rise_crowd"], 1)}), but it comes from GW3, where adopt.py had no earlier games and subtracted zero: '
        f'{_f(vm["share_events_at_gw3"], 0, pct=True)} of the buys are there. Without GW3 it is {_f(vm["without_gw3"]["rise_events"], 1)} vs {_f(vm["without_gw3"]["rise_crowd"], 1)} minutes.</li>')
    add('<li><b>Drops are hard to foresee:</b> the best scores get about 3 of 10 flagged owned players right against a base rate of about 1.7, and '
        'matched comparisons were possible for few drop events. Injury flags cannot be tested: FPL keeps no history of them.</li>')
    add('<li><b>Skill versus luck:</b> no clean after-selection week exists (GW12 squads were cached while GW12 was being played), and prior-season '
        'records need entry histories that are not on disk.</li>')
    add('<li><b>Seeing elite moves before a deadline:</b> not possible. Squads become public only after the deadline; before it, they can only be '
        'predicted, best from the crowd\'s live flow in the same window (a "nowcast", which needs intra-week snapshots the app does not keep yet).</li></ul></div>')

    # ================================================================ A
    add('<h2 id="A">A. Manager data already on disk</h2>')
    add('<p>Every source found, who the managers are, how they were chosen and what each can support. Squads come from the app\'s cache '
        '(<code>var/seasons/2026-27/cache</code>, read only) and were frozen pseudonymised into <code>research/data/raw/elite_phase1/</code>.</p>')
    rows_ = [[f'<b>{_e(s["source"])}</b>', _e(s['managers'] if s['managers'] is not None else '—'), _e(s['how_chosen']), _e(s['hindsight']), _e(s['gameweeks']),
              _e(s['supports']) + '<br><span class="k">Cannot: ' + _e(s['cannot']) + '</span>'] for s in A['sources']]
    add(_tbl(['Source', 'Managers', 'How chosen', 'Hindsight', 'Gameweeks', 'Supports'], rows_, num=(1,)))
    rr = []
    for p in PANELS:
        for g, v in ranks[p].items():
            if p != 'P12' and g not in ('3', '6', '9', '11', '12'):
                continue
            rr.append([p, g, f'{v["squads"]}', f'{v["free_hit"]}', f'{v["rank_median"]:,.0f}', f'{v["rank_max"]:,}', f'{v["top_0_1pct"]}', f'{v["top_1pct"]}'])
    add('<details><summary>Overall ranks of each panel by gameweek (from the squads\' entry history)</summary>')
    add(_tbl(['Panel', 'GW', 'Squads', 'Free Hit', 'Median rank', 'Worst rank', 'In top 0.1%', 'In top 1%'], rr, num=(1, 2, 3, 4, 5, 6, 7),
             caption='Free Hit squads are left out of ownership (deep.py\'s rule). Top 0.1% = rank 11,351 or better of 11.35m.'))
    tv = A['panel_turnover']
    add(f'<p class="k">Proven panels are re-ranked weekly: overlap with the previous week rose from {tv["proven_overlap_with_previous_week"]["5"]} to '
        f'{tv["proven_overlap_with_previous_week"]["12"]} of 1,420; {tv["proven_gw4_still_in_gw12"]} of the GW4 panel were still in the GW12 panel. '
        f'The cached entry histories show the <code>past</code> field holds each earlier season\'s points, rank and rank percentage.</p></details>')

    # ================================================================ B1
    add('<h2 id="B1">B1. Do the better managers move first?</h2>')
    add('<p>Rank correlation between a panel\'s ownership change in one transfer window and the crowd\'s ownership change L windows later '
        '(players owned by 0.5%+ of all managers or 1%+ of the panel). L below 0 means the crowd moved first.</p>')
    rows_ = []
    for L in range(-2, 4):
        row = [f'{L:+d}']
        for p in ('T200', 'R500', 'P12'):
            x = ll[p].get(L)
            row.append(_ci(x['rho'], x['lo'], x['hi']) + (f' <span class="k">n={x["n"]}</span>' if x else '') if x else '—')
        rows_.append(row)
    add(_tbl(['Lag L', 'Top 200', 'Rank 100k-1M', 'Proven GW12'], rows_,
             caption='Proven panel: one window (GW12); its L=+1 uses net transfers of window 13 up to 30 Nov 11:05 (about 2.7 of 4 days).'))
    rows_ = []
    for p in ('T200', 'R500'):
        a, b = B1[p]['crowd_next_on_elite'], B1[p]['elite_next_on_crowd']
        rows_.append([PANEL_NAME[p], _ci(a['coef_elite_now'], a['elite_lo'], a['elite_hi']), _ci(b['coef_crowd_now'], b['crowd_lo'], b['crowd_hi']), str(a['n'])])
    add(_tbl(['Panel', 'Panel move -> crowd next week', 'Crowd move -> panel next week', 'n'], rows_, num=(3,),
             caption='Within-week percentile ranks; each coefficient controls for the other side\'s own momentum. Interval: bootstrap over players and weeks.'))
    rows_ = []
    for p in ('T200', 'R500', 'P12'):
        for e_ in B1[p]['events']:
            if e_['x'] != 5:
                continue
            cells = [PANEL_NAME[p].split(' (')[0], e_['kind'], str(e_['events'])]
            for L in ('L-1', 'L+0', 'L+1', 'L+2'):
                v = e_.get(L)
                cells.append(f'{_f(v["event_mean"], 2, plus=True)} <span class="k">({_f(v["share_event_positive"], 0, pct=True)} &gt;0)</span>' if v and v.get('event_mean') is not None else '—')
            rows_.append(cells)
    add(_tbl(['Panel', 'Move', 'Events', 'Crowd net, window before', 'Same window', 'Next', 'Next but one'], rows_, num=(2,),
             caption='Crowd net transfers in % of all managers, mean for player-weeks where the panel changed by 5+ points (others: about 0.0). '
                     'In brackets: share of events where the crowd was a net buyer.'))
    rows_ = []
    for p in ('T200', 'R500', 'P12'):
        for lab, v in B1[p]['price_rises_after_panel_rise'].items():
            rows_.append([PANEL_NAME[p].split(' (')[0], lab, str(v['n_events']), _f(v['event_rate'], 0, pct=True), _f(v['baseline_same_ownership'], 0, pct=True)])
    add('<details><summary>Price rises around panel rises (5+ points)</summary>')
    add(_tbl(['Panel', 'Price rose in', 'Events', 'Rate', 'Others, same ownership band'], rows_, num=(2, 3, 4)))
    add('</details>')

    # ================================================================ B2
    add('<h2 id="B2">B2. What players looked like just before a panel bought or dropped them</h2>')
    add('<p>Rows are player-weeks known before the deadline (decision rows); a panel buy is a 5+ point rise of panel ownership in the next window; '
        'crowd buys are the crowd\'s 15 most bought players that window without a panel buy. Effect = standardised mean difference (in standard '
        'deviations of the signal) with a 95% interval from a bootstrap over players and gameweeks.</p>')
    for p in ('T200', 'R500'):
        d = B2[p]['buy']
        rows_ = [[_e(t['what']), _f(t['mean_panel']), _f(t['mean_crowd']), _f(t['mean_others']), _ci(t['smd_vs_others'], t['lo_vs_others'], t['hi_vs_others'], plus=True),
                  _ci(t['smd_vs_crowd'], t['lo_vs_crowd'], t['hi_vs_crowd'], plus=True)] for t in d['table']]
        add(f'<h3>{_e(PANEL_NAME[p])}: buys (n = {d["n_panel"]} panel, {d["n_crowd"]} crowd, {d["n_others"]} others)</h3>')
        add(_tbl(['Signal', 'Panel buys', 'Crowd buys', 'Others', 'Panel vs others', 'Panel vs crowd'], rows_, num=(1, 2, 3)))
    add('<h3>Which signals survive against FPL form?</h3>')
    add('<p>Leave-one-gameweek-out logistic regression for "the panel buys him next window": within-week AUC of form alone vs form plus one signal. '
        'Only gains whose interval excludes zero would count as surviving.</p>')
    rows_ = []
    for p in ('T200', 'R500'):
        for kind in ('buy', 'drop'):
            d = B2[p][kind]
            top = sorted(d['vs_form'], key=lambda g: -g['gain'])[:5]
            for g in top:
                ok = g['lo'] is not None and g['lo'] > 0
                rows_.append([PANEL_NAME[p].split(' (')[0], kind, _e(g['what']), _f(g['auc_form'], 3), _ci(g['gain'], g['lo'], g['hi'], 3, plus=True),
                              '<span class="yes">yes</span>' if ok else 'no'])
    add(_tbl(['Panel', 'Move', 'Signal added to form', 'AUC form', 'AUC gain', 'Survives'], rows_, num=(3,),
             caption='Five largest gains per panel and move. Drops: owned players (5%+ of the panel) only; form enters as "low form".'))
    add('<details><summary>Drops: full signal table</summary>')
    for p in ('T200', 'R500'):
        d = B2[p]['drop']
        rows_ = [[_e(t['what']), _f(t['mean_panel']), _f(t['mean_crowd']), _f(t['mean_others']), _ci(t['smd_vs_others'], t['lo_vs_others'], t['hi_vs_others'], plus=True)] for t in d['table']]
        add(f'<h3>{_e(PANEL_NAME[p])}: drops (n = {d["n_panel"]} panel, {d["n_crowd"]} crowd, {d["n_others"]} other owned)</h3>')
        add(_tbl(['Signal', 'Panel drops', 'Crowd drops', 'Other owned', 'Panel vs others'], rows_, num=(1, 2, 3)))
    add('</details>')

    # ================================================================ B3
    add('<h2 id="B3">B3. Regular inventory</h2>')
    rows_ = []
    for p in ('T200', 'R500', 'P12'):
        st = B3[p]['stability']
        lv = B3[p]['levels'][-1]
        normal = [s for s in st if s['players_changed_per_manager'] < 2]
        rows_.append([PANEL_NAME[p].split(' (')[0], _f(np.median([s['corr_ownership'] for s in st]), 3),
                      _f(np.median([s['players_changed_per_manager'] for s in normal]) if normal else None, 2),
                      f'{lv["n_50plus"]} / {lv["n_30_50"]} / {lv["n_10_30"]}', _f(lv['slots_30plus'], 1)])
    add(_tbl(['Panel', 'Week-to-week ownership correlation (median)', 'Players changed per manager per week (normal weeks)', 'Players at 50%+ / 30-50% / 10-30% (latest)', 'Squad places filled by 30%+ players'],
             rows_, num=(1, 2, 4), caption='Wildcard-heavy weeks (GW4, GW9) drop the correlation to 0.79-0.92 and lift changes to 2.2-4.8 a manager.'))
    rows_ = []
    for p in ('T200', 'R500'):
        for x in B3[p]['persistence']:
            rows_.append([PANEL_NAME[p].split(' (')[0], f'{x["level"]}%+', f'{x["weeks_ahead"]}', str(x['n']), _f(x['stay_rate'], 0, pct=True)])
    add('<h3>Persistence: is a held player still held?</h3>')
    add(_tbl(['Panel', 'Ownership level', 'Weeks later', 'Player-weeks', 'Still at that level'], rows_, num=(2, 3, 4)))
    rows_ = []
    for p in ('T200', 'R500'):
        for lab, v in B3[p]['holding_spells'].items():
            s = v['survival']
            rows_.append([PANEL_NAME[p].split(' (')[0], _e(lab), str(v['n']), _f(s.get('2'), 0, pct=True), _f(s.get('4'), 0, pct=True), _f(s.get('8'), 0, pct=True),
                          _e(v['median_gws'] if v['median_gws'] else 'over 8'), _f(v['share_censored'], 0, pct=True)])
    add('<h3>How long does an elite holding last?</h3>')
    add(_tbl(['Panel', 'Holdings starting GW4+', 'n', 'Held 2+ GWs', 'Held 4+', 'Held 8+', 'Median (GWs)', 'Still held at GW12'], rows_, num=(2, 3, 4, 5, 6, 7),
             caption='Kaplan-Meier over each manager\'s holding spells (Free Hit weeks skipped); split by the player\'s panel ownership when the spell began.'))
    rows_ = []
    for p in ('T200', 'R500'):
        d = B3[p].get('decay_before_crowd_selling')
        if not d:
            continue
        for x in d['path']:
            rows_.append([PANEL_NAME[p].split(' (')[0], f'{x["k"]:+d}', _f(x['elite'], 2), _f(x['crowd'], 2), str(x['n'])])
    add('<h3>How fast elite ownership fades before the crowd sells</h3>')
    add('<p>Windows where the crowd sold 1%+ of all managers\' worth of a player owned by 5%+ (first such window), ownership relative to four windows earlier.</p>')
    add(_tbl(['Panel', 'Window (0 = crowd sells)', 'Panel ownership', 'Crowd ownership', 'Events'], rows_, num=(1, 2, 3, 4)))

    # ================================================================ B4
    add('<h2 id="B4">B4. Can next week\'s panel moves be predicted before the deadline?</h2>')
    add('<p>Leave-one-gameweek-out on this season: each week is scored by rules or a model fitted on the other weeks. "Hits" = of the 10 players '
        'flagged that week (not already 40%+ owned by the panel), how many the panel added by 5+ points (next week) or 10+ points (next three weeks); '
        'ties broken at random in expectation. AUC is within-week. The combined score is a regularised logistic regression on form, crowd transfers '
        'and their acceleration, price changes, ownership, price, xG+xA level and trend, minutes and starts and their trend, team trends, fixtures, '
        'bonus/BPS, points, the v5 level, position, and the panel\'s own last change and ownership.</p>')
    for p in ('T200', 'R500'):
        for h in ('next week', 'next 3 weeks'):
            d = B4[p][h]['adds']
            pd_ = B4[p][h]['adds_paired']
            rows_ = []
            for n, s in d.items():
                pv = pd_.get(n)
                rows_.append([_e(n), hits(d, n), _ci(s['auc_within_week'], s['auc_lo'], s['auc_hi'], 3),
                              _ci(pv['extra_hits_per_week'], pv['hits_lo'], pv['hits_hi'], 1, plus=True) if pv else '—'])
            base = next(iter(d.values()))
            add(f'<h3>{_e(PANEL_NAME[p].split(" (")[0])}, adds, {h} (base rate {_f(base["base_rate"], 1, pct=True)}, {base["weeks"]} weeks, {base["events"]} adds)</h3>')
            add(_tbl(['Score', 'Hits of 10 per week', 'Within-week AUC', 'Combined model minus this (hits)'], rows_))
    rows_ = []
    for p in ('T200', 'R500'):
        d = B4[p]['next week']['drops']
        for n, s in d.items():
            rows_.append([PANEL_NAME[p].split(' (')[0], _e(n), hits(d, n), _f(s['base_rate'] * 10, 1), _ci(s['auc_within_week'], s['auc_lo'], s['auc_hi'], 3)])
    add('<h3>Drops, next week (players owned by 10%+ of the panel)</h3>')
    add(_tbl(['Panel', 'Score', 'Hits of 10 per week', 'Expected by chance', 'Within-week AUC'], rows_))
    cp = B4['cross_panel_P12_gw12']['x3']
    rows_ = [[_e(n), _f(v['p_at_10'] * 10, 1), _f(v['auc'], 3)] for n, v in cp['scores'].items()]
    add(f'<h3>Check on the no-hindsight proven panel (one week, GW12)</h3>')
    add(f'<p>The model fitted on the rank 100k-1M panel (GW4-11) applied to the proven panel\'s GW12 change: {cp["events"]} players were added by 3+ points among {cp["n"]}.</p>')
    add(_tbl(['Score', 'Hits of 10', 'AUC'], rows_, num=(1, 2), caption='One gameweek and 8 events: indicative only.'))
    tc = B4.get('trend_players_check')
    if tc:
        add(f'<p class="k">For the {tc["players"]} trend players, the proven panels\' weekly ownership change correlates with form '
            f'({_ci(tc["form_vs_proven_change"]["rho"], tc["form_vs_proven_change"]["lo"], tc["form_vs_proven_change"]["hi"])}) more than with the combined score '
            f'({_ci(tc["combined_vs_proven_change"]["rho"], tc["combined_vs_proven_change"]["lo"], tc["combined_vs_proven_change"]["hi"])}). '
            f'Part of that is mechanical: the proven panel is re-ranked on points, so owners of in-form players rise into it and the player\'s '
            f'"ownership" goes up without anyone buying him. A fixed panel avoids this.</p>')

    # ================================================================ E
    add('<h2 id="E">E. Precursors visible before the deadline</h2>')
    add(f'<p>Event study around the <b>first</b> week a panel\'s ownership of a player jumps by x points (or falls by x), with matched non-event '
        f'players (same position, price within GBP 0.5m, same minutes band; drops also same ownership band). The definitions, thresholds and '
        f'precursor rules were written to <code>outputs/elite_phase1_definitions.json</code> at {_e(E["definitions_written_utc"])} before any path or hit rate '
        f'was computed. Offset k is gameweek g+k: transfers and prices at k belong to window k (offset 0 = the window of the move); match '
        f'statistics at k are gameweek g+k, so -1 is the last match seen before the move.</p>')
    rows_ = []
    for p in E_PANELS:
        cells = [PANEL_NAME[p].split(' (')[0]]
        for key in ('rise_x5', 'rise_x3', 'rise_x10', 'drop_x5', 'drop_x3', 'drop_x10'):
            v = E[p][key]
            cells.append(f'{v["events"]} <span class="k">({v["with_controls"]})</span>')
        rows_.append(cells)
    add(_tbl(['Panel', 'Rises x=5', 'x=3', 'x=10', 'Drops x=5', 'x=3', 'x=10'], rows_, num=(1, 2, 3, 4, 5, 6),
             caption='Events (with at least one matched control). GW4, a Wildcard-heavy week, absorbs many first rises, so first events are few.'))
    pth = {p: {(x['signal'], x['k']): x for x in (E[p]['rise_x5'].get('paths') or [])} for p in ('T200', 'R500')}

    def dv(p, s, k, d=1):
        return _f(pth[p].get((s, k), {}).get('diff'), d, plus=True)
    add('<div class="box"><h3>In words (first rises, x = 5; rank 100k-1M first, top 200 in brackets)</h3><ul>'
        f'<li><b>Already different one or two windows before the move:</b> FPL form at the last deadline before it ({dv("R500", "form", -1)} points a game above '
        f'matched players; {dv("T200", "form", -1)}), minutes in the last match ({dv("R500", "minutes", -1, 0)}; {dv("T200", "minutes", -1, 0)}), xG+xA per 90 '
        f'({dv("R500", "xgi90_3", -1, 2)}; {dv("T200", "xgi90_3", -1, 2)}), BPS, and crowd buying in the window before ({dv("R500", "tin_w", -1, 2)} points of all managers; '
        f'{dv("T200", "tin_w", -1, 2)}). These are mostly levels (the player is good and already being bought), not fresh rises.</li>'
        f'<li><b>With the move (same window):</b> the crowd\'s buying spikes (net transfers {dv("R500", "net_owners_w", 0, 0)}% of owners above matched players; '
        f'{dv("T200", "net_owners_w", 0, 0)}%), the price rises ({dv("R500", "dprice_w", 0, 2)}; {dv("T200", "dprice_w", 0, 2)} GBP m) and starts go up.</li>'
        f'<li><b>After it, the crowd following:</b> ownership among all managers keeps climbing ({dv("R500", "own_all", 1)} points above matched players a window later; '
        f'{dv("T200", "own_all", 1)}), crowd buying stays high and the price keeps rising ({dv("R500", "dprice_w", 1, 2)}; {dv("T200", "dprice_w", 1, 2)}).</li>'
        '<li><b>No use as early signs:</b> minutes or xG+xA rising as trends, team xG/xGA trends, a price rise in the window before.</li>'
        f'<li><b>Drops:</b> matched comparisons exist for only {E["T200"]["drop_x5"]["with_controls"]} and {E["R500"]["drop_x5"]["with_controls"]} first drops. In the rank 100k-1M ones, '
        'minutes and crowd buying were already down in the window before, which is anecdotal at that size. As stand-alone precursors only hard fixtures and low form '
        'fire about twice as often before drops as otherwise.</li></ul></div>')
    keysig = ['net_owners_w', 'tin_w', 'net_owners_accel', 'dprice_w', 'own_all', 'form', 'minutes', 'starts', 'xgi90_3', 'threat', 'bps', 'team_xg_w', 'team_xga_w', 'fixture_run', 'panel_own']
    for p in ('T200', 'R500'):
        v = E[p]['rise_x5']
        paths_ = {(x['signal'], x['k']): x for x in (v.get('paths') or [])}
        rows_ = []
        for s in keysig:
            l = v['lead'].get(s, {})
            what = next((w for ss, _, w, _ in PATH_SIGNALS if ss == s), 'panel ownership (%)')
            cells = [_e(what), _e({'before': 'before', 'with': 'with the move', 'after': 'after (crowd following)', 'none': 'no detectable move'}.get(l.get('class'), '—'))]
            for k in (-2, -1, 0, 1):
                x = paths_.get((s, k), {})
                cells.append(_ci(x.get('diff'), x.get('lo'), x.get('hi'), 2, plus=True) if 'diff' in x else '—')
            rows_.append(cells)
        add(f'<h3>{_e(PANEL_NAME[p].split(" (")[0])}: first rises of 5+ points ({v["events"]} events)</h3>')
        add(_tbl(['Signal', 'Moves', 'k = -2', '-1', '0', '+1'], rows_,
                 caption='Event minus matched-control mean, 95% interval over events. "Before" includes levels that are already higher two windows ahead '
                         '(form, minutes, crowd buying), not only changes that start then.'))
    add('<h3>How reliable is each precursor on its own and in combinations?</h3>')
    add('<p>Fired at the decision row before the move. Hit rate = share of first rises where it fired; false alarm = share of non-rising '
        'player-weeks where it fired; precision = rises among firings.</p>')
    sel = ['R1a_crowd_buying', 'R1b_crowd_net_owners', 'R2_crowd_acceleration', 'R3_price_rise', 'R4_xgi90_rising', 'R5_minutes_rising', 'R6_form_high', 'R7_bonus',
           'R8_easy_fixtures', 'R9_team_trend', 'R1a and R6', 'R6 and R8', 'R1a or R5', 'any two of R1a, R4, R5, R6']
    defs = _read_json(DEFS)
    combo_lab = {'R1a and R6': 'crowd buying 0.5%+ of managers AND form 5+', 'R6 and R8': 'form 5+ AND easy fixtures',
                 'R1a or R5': 'crowd buying OR minutes rising', 'any two of R1a, R4, R5, R6': 'any two of: crowd buying, xG+xA rising, minutes rising, form 5+',
                 'D4 or D5': 'minutes falling OR no minutes last match', 'any two of D1, D4, D6, D8': 'any two of: crowd selling, minutes falling, form 2 or less, hard fixtures'}
    desc = dict(defs['precursors_rise'], **combo_lab)
    rows_ = []
    for name in sel:
        cells = [_e(desc.get(name, name))]
        for p in ('T200', 'R500'):
            t = {x['precursor']: x for x in E[p]['rise_x5']['precursors']['table']}[name]
            cells.append(f'{_f(t["hit_rate"], 0, pct=True)} / {_f(t["false_alarm_rate"], 1, pct=True)} <span class="k">({_f(t["precision"], 1, pct=True)})</span>')
        rows_.append(cells)
    nt = E['T200']['rise_x5']['precursors']['table'][0]
    nr = E['R500']['rise_x5']['precursors']['table'][0]
    add(_tbl(['Precursor (rises, x = 5)', f'Top 200: hit / false alarm (precision); {nt["events"]} rises, {nt["non_events"]} others',
              f'Rank 100k-1M; {nr["events"]} rises, {nr["non_events"]} others'], rows_))
    sel = ['D1_crowd_selling', 'D2_crowd_sell_acceleration', 'D3_price_fall', 'D4_minutes_falling', 'D5_no_minutes_last', 'D6_form_low', 'D7_xgi90_falling',
           'D8_hard_fixtures', 'D9_team_trend', 'D4 or D5', 'any two of D1, D4, D6, D8']
    desc = dict(defs['precursors_drop'], **combo_lab)
    rows_ = []
    for name in sel:
        cells = [_e(desc.get(name, name))]
        for p in ('T200', 'R500'):
            t = {x['precursor']: x for x in E[p]['drop_x5']['precursors']['table']}[name]
            cells.append(f'{_f(t["hit_rate"], 0, pct=True)} / {_f(t["false_alarm_rate"], 1, pct=True)} <span class="k">({_f(t["precision"], 0, pct=True)})</span>')
        rows_.append(cells)
    nt = E['T200']['drop_x5']['precursors']['table'][0]
    nr = E['R500']['drop_x5']['precursors']['table'][0]
    add(_tbl(['Precursor (drops, x = 5)', f'Top 200; {nt["events"]} drops, {nt["non_events"]} others', f'Rank 100k-1M; {nr["events"]} drops, {nr["non_events"]} others'], rows_,
             caption=f'Drop base rates {_f(E["T200"]["drop_x5"]["precursors"]["base_rate"], 0, pct=True)} and {_f(E["R500"]["drop_x5"]["precursors"]["base_rate"], 0, pct=True)}. '
                     'Matched paths were possible for only a few drops. Injury flags cannot be tested (no history).'))
    add('<details><summary>The proven trend panel (93 players) and the other thresholds</summary><p>All counts, paths and reliability tables for x = 3 and 10 '
        'and for the proven trend panel are in the JSON (<code>E</code>). The trend panel tells the same story but its false-alarm rates are higher, because '
        'its 93 players were chosen as interesting at GW12.</p></details>')

    # ================================================================ C
    add('<h2 id="C">C. A proper elite panel: options and costs</h2>')
    add('<h3>C1. Choosing "excellent managers" without this season\'s luck</h3>')
    perf = C_['performance']
    rows_ = [[PANEL_NAME[p].split(' (')[0], ', '.join(f'GW{x["gw"]} {_f(x["diff"], 1, plus=True)}' for x in perf[p])] for p in PANELS]
    add(_tbl(['Panel', 'Net points above the game average, by gameweek (selection period)'], rows_, caption=_e(C_['performance_note'])))
    er = C_['earlier_ranks']
    add('<div class="box"><ul>'
        f'<li><b>Rank through the previous gameweek</b> (what the proven panel does): cheap and current, but it carries this season\'s luck and turns over: '
        f'{A["panel_turnover"]["proven_gw4_still_in_gw12"]} of 1,420 GW4 proven managers were still in the GW12 panel. Of today\'s top 200, '
        f'{er["T200"]["gw3_top_0_1pct"]} were in the top 0.1% at GW3 and {er["T200"]["gw6_top_0_1pct"]} at GW6.</li>'
        '<li><b>Prior-season finishes</b> via the entry history\'s <code>past</code> field (season, points, rank): free of this season\'s luck. Team ids change '
        'every season, but <code>past</code> belongs to the manager, so this season\'s ids reveal earlier ranks. Candidates must come from this season\'s '
        'standings (or a random sample), and the share with strong records is unknown until measured: it cannot be measured from disk.</li>'
        '<li><b>Multi-season consistency</b> (for example 2+ top-100k finishes in the last three seasons): the most skill-like, smallest pool; the same '
        'screening cost as prior finishes. LiveFPL publishes a "Best 1000 Managers of All Time" list, which could seed it if its terms allow.</li>'
        '<li><b>Blend</b>: top 0.1% this season and at least one strong earlier season; the recommended compromise after a pilot.</li></ul></div>')
    add('<h3>C2. Request budgets</h3>')
    co = C_['costs']
    rows_ = [[_e(x['design']), f'{x["requests"]:,}', _f(x['minutes_at_13_per_s'], 1), _f(x['minutes_at_8_per_s'], 1), _f(x['cache_mb'], 1),
              (f'{x["weekly_requests"]:,} ({_f(x["weekly_minutes_at_13_per_s"], 1)} min)' if x.get('weekly_requests') else '—')] for x in co['items']]
    add(_tbl(['Item', 'Requests', 'Minutes at 13/s', 'Minutes at 8/s', 'Cache MB', 'Weekly upkeep'], rows_, num=(1, 2, 3, 4),
             caption=f'At most 6 requests at a time. 13/s is the app\'s measured deep refresh ({_e(co["measured_from"])}); 8/s a slow day. '
                     f'Cache: {co["kb_per_picks"]:.1f} KB per squad and {co["kb_per_history"]:.1f} KB per history as cached by the app; standings pages estimated at 8 KB.'))
    rows_ = [[_e(d['design']), f'{d["one_off"]:,} ({_f(d["one_off_minutes"], 0)} min)', f'{d["weekly"]:,} ({_f(d["weekly_minutes"], 1)} min)', _e(d['hindsight']), _e(d['signal'])]
             for d in co['designs']]
    add(_tbl(['Design', 'One-off requests', 'Every week', 'Hindsight', 'What it gives'], rows_))
    add('<h3>How small can the panel be?</h3>')
    add('<p>Split-half test: two disjoint random halves of n managers each, correlation of their weekly ownership changes across players '
        '(200 draws per size and week), and how many of each half\'s 10 biggest risers the other half shares.</p>')
    sizes = sorted({x['n'] for p in PANELS for x in sub[p]['by_size']})
    rows_ = []
    for n in sizes:
        cells = [str(n)]
        for p in ('P12', 'R500', 'T200'):
            x = next((x for x in sub[p]['by_size'] if x['n'] == n), None)
            cells.append(f'{_f(x["split_half_r"], 2)} / {_f(x["top10_overlap"] * 10, 1)}' if x else '—')
        rows_.append(cells)
    sb = sub['P12']['spearman_brown']
    add(_tbl(['Managers per half', 'Proven GW12: r / top-10 shared', 'Rank 100k-1M', 'Top 200'], rows_, num=(0,),
             caption=f'Projected from the proven panel (Spearman-Brown from n = {sb["from_n"]}): r = '
                     + ', '.join(f'{_f(v, 3)} at {int(k):,}' for k, v in sb['projected_r'].items()) + '. A real top-0.1% panel may be more alike than the top 8%, which helps.'))
    add('<h3>C3. Timing</h3><div class="box"><ul>'
        '<li>Squads for gameweek g become public only after deadline g (the picks answer is 404 until then; the app\'s cache matches). At the next deadline, '
        'the latest observed elite move is therefore one deadline old.</li>'
        '<li>Before a deadline the public API shows, for every player: <code>transfers_in_event</code>/<code>transfers_out_event</code> (cumulative since the '
        'last deadline, all managers), <code>cost_change_event</code>, <code>selected_by_percent</code>, <code>form</code>, news, flags, and since 2026-27 '
        'FPL\'s price meter (<code>price_change_percent</code>, hourly rate, projections for the next three nights, locks). Nothing splits flows by rank.</li>'
        f'<li>So elite moves can only be <b>predicted</b>, not inferred. The best predictor is the crowd\'s live flow in the same window (section B4 "nowcast": '
        f'{_f(b4t["Nowcast: crowd net transfers during the window (live only)"]["hits_per_week"], 1)} and {_f(b4r["Nowcast: crowd net transfers during the window (live only)"]["hits_per_week"], 1)} '
        'hits of 10 for the two panels, an upper bound because the full window is known only at the deadline). The app keeps no intra-week history yet (section F).</li></ul></div>')

    # ================================================================ C4
    add('<h2 id="C4">C4. Public datasets of elite ownership for earlier seasons</h2>')
    add('<p>A web search (30 Nov 2026) found <b>no maintained, openly licensed dataset</b> of top-10k or elite ownership by gameweek for past seasons. '
        'Without one, everything here is this season only and exploratory.</p>')
    rows_ = [[f'<a href="{_e(d["url"])}">{_e(d["name"])}</a><br><span class="k">{_e(d["kind"])}</span>', _e(d['contains']), _e(d['coverage']), _e(d['licence'])] for d in res['C4_datasets']]
    add(_tbl(['Source', 'What it holds', 'Coverage', 'Licence / status'], rows_))

    # ================================================================ F
    add('<h2 id="F">F. How FPL prices move</h2>')
    add('<h3>(i) What is known, and what our data shows</h3>')
    obs = {
        'nights': f'Seen: <code>price_change_deadlines</code> lists 00:00 UTC for the next three nights; prices changed only across midnight in our snapshots.',
        'max_window': f'Seen: the largest rise in one window was +0.3 (2022-23 onwards; +0.2 before), in at most 0.04% of windows; the largest fall -0.2.',
        'meter': (f'Seen: at both nights straddled, all {sum(n["rises"] for n in f26["nights"])} risers had the meter at 100+ and all {sum(n["falls"] for n in f26["nights"])} fallers at '
                  f'{max(max(n["meter_before_falls"]) for n in f26["nights"]):.1f} or lower in the last snapshot before midnight (2.5-3.5 hours before, with selling still going on); '
                  f'no player whose price stayed put was at |100|+. Status times fall on :05/:20/:35/:50.'),
        'reset': 'Seen: risers\' meters were back at 0.4-9.8 after the change.',
        'wildcards': (f'Seen (indirect): the per-player transfers in add up to {min(r_["ratio"] for r_ in Fp["wildcard_check"]["rows"]):.0%}-{max(r_["ratio"] for r_ in Fp["wildcard_check"]["rows"]):.0%} '
                      f'of FPL\'s transfers made per gameweek, lowest in chip-heavy weeks (correlation with Wildcards {Fp["wildcard_check"]["corr_gap_vs_wildcards"]:.2f}, 11 weeks): consistent with chip moves not counting, not proof.'),
        'threshold': ('Seen: over eight seasons, rises follow absolute net transfers (50% point about 1.5-2.5% of all managers in every ownership band), falls follow owners; '
                      f'this season\'s meter moves with net transfers (r about {np.mean([m["r_meter_vs_net"] for m in f26["meter_movement"]]):.2f}) far more than with net transfers per owner '
                      f'(r {min(m["r_meter_vs_net_over_owners"] for m in f26["meter_movement"]):.2f}-{max(m["r_meter_vs_net_over_owners"] for m in f26["meter_movement"]):.2f}), '
                      f'about {np.mean([m["implied_median"] for m in f26["meter_movement"]]) / 1000:.0f}k net transfers per 100 points almost regardless of ownership.'),
        'locks': (f'Seen: {min(x["locked"] for x in f26["locks"]["per_snapshot"])}-{max(x["locked"] for x in f26["locks"]["per_snapshot"])} players carry '
                  f'<code>price_change_locked_until</code> at a time, mostly available players; only {f26["locks"]["flagged_locked_latest"]} of {f26["locks"]["flagged_latest"]} '
                  f'flagged players (injured, doubtful, suspended, unavailable) were locked; a locked meter sits at 0. The rule is not visible.'),
    }
    rows_ = []
    for x in res['F_known']:
        st = x['status']
        cls = 'official' if st.startswith('official') else 'uncertain' if st.startswith('uncertain') else 'widely'
        rows_.append([_e(x['statement']) + (f'<br><span class="k">{obs[x["observed"]]}</span>' if x.get('observed') in obs else ''),
                      f'<span class="st {cls}">{_e(st)}</span>', '<span class="k">' + _e(x['source']) + '</span>'])
    add(_tbl(['Statement', 'Status', 'Source'], rows_))
    add('<h3>(ii) Tested on our data: eight seasons of per-gameweek prices and transfers</h3>')
    rows_ = []
    for h in hist:
        th = {t['own_band']: t for t in h['thresholds']}
        rows_.append([h['season'], f'{h["windows"]}', f'{_f(h["auc_rise_abs"], 2)} / {_f(h["auc_rise_rel"], 2)}', f'{_f(h["auc_fall_abs"], 2)} / {_f(h["auc_fall_rel"], 2)}',
                      ' · '.join(_f(th[b]['rise_threshold_pct_managers'], 1) for b in ('1-5%', '5-15%', '15-100%')),
                      ' · '.join(_f(th[b]['fall_threshold_pct_owners'], 0) for b in ('1-5%', '5-15%', '15-100%')),
                      f'{_f(h["rho_same_abs"], 2)} / {_f(h["rho_next_abs"], 2)}'])
    add(_tbl(['Season', 'Windows', 'Rise AUC: net % of managers / % of owners', 'Fall AUC: same', 'Rise 50% point, % of managers (owned 1-5 · 5-15 · 15%+)',
              'Fall 50% point, % of owners (same bands)', 'Rank corr. price change vs net: same / next window'], rows_, num=(1,),
             caption='Window = the transfer window before a gameweek (net transfers of that gameweek\'s history row; price change from the previous gameweek\'s price). '
                     'The rise threshold in % of managers is flat across ownership; the fall threshold is flat in % of owners.'))
    po = Fp['price_vs_elite']
    rows_ = [[PANEL_NAME[p].split(' (')[0], str(v['events']), str(v['first_rise']['before']), str(v['first_rise']['same']), str(v['first_rise']['after']), str(v['first_rise']['none'])]
             for p, v in po.items() if v]
    add('<p>Does a price rise precede or follow the first elite rise (section E events, x = 5)? First price rise within three windows either side:</p>')
    add(_tbl(['Panel', 'First rises', 'Price rose before', 'Same window', 'After', 'None'], rows_, num=(1, 2, 3, 4, 5)))
    rows_ = [[n['from'] + ' to ' + n['to'], str(n['rises']), str(n['falls']), ', '.join(_f(v, 1) for v in n['meter_before_rises']),
              ', '.join(_f(v, 0) for v in n['meter_before_falls']), str(n['unchanged_with_meter_ge_100'] + n['unchanged_with_meter_le_minus_100'])] for n in f26['nights']]
    add('<p>FPL\'s 2026-27 meter across the two nightly price changes we straddled (snapshots before and after midnight UTC):</p>')
    add(_tbl(['Snapshots', 'Rises', 'Falls', 'Meter before (risers)', 'Meter before (fallers)', 'Unchanged with |meter| >= 100'], rows_, num=(1, 2, 5)))
    rows_ = []
    for m in f26['meter_movement']:
        for b in m['by_ownership']:
            rows_.append([m['from'] + ' to ' + m['to'], b['own_band'], str(b['n']), f'{b["implied_net_transfers_per_100"]:,.0f}', _f(b['as_pct_of_owners'], 1)])
    add('<details><summary>Net transfers per 100 meter points, by ownership band</summary>')
    add(_tbl(['Interval', 'Owned by', 'Players', 'Net transfers per 100 points', 'As % of owners'], rows_, num=(2, 3, 4),
             caption='Players whose price did not change and who were not locked, with 2,000+ net transfers and a 1+ point meter move in the interval.'))
    add('</details>')
    add('<h3>(iii) What can be observed during the week, and a collector</h3>')
    fc = f26['field_changes_between_snapshots']
    add('<div class="box"><ul>'
        f'<li>Between consecutive snapshots (15 minutes to 13.5 hours apart), transfer counts changed for {min(x["players_tin_changed"] for x in fc)}-{max(x["players_tin_changed"] for x in fc)} players, '
        f'the meter for {min(x["players_pct_changed"] for x in fc)}-{max(x["players_pct_changed"] for x in fc)}, ownership % for {min(x["players_selected_pct_changed"] for x in fc)}-{max(x["players_selected_pct_changed"] for x in fc)}; '
        'the price fields refresh on a 15-minute cycle and bootstrap-static is cached for up to 5 minutes. None of this can be recovered afterwards: '
        'the API keeps only the current values, and per-gameweek totals in the player history.</li>'
        f'<li><b>Collector (specification only, not built):</b> one <code>bootstrap-static</code> request per snapshot; keep per player {", ".join("<code>" + _e(k) + "</code>" for k in Fp["collector"]["fields"][1:])}, '
        'plus <code>game_config.status.price_change_last_updated</code>, <code>price_change_deadlines</code>, <code>total_players</code> and the next event\'s <code>transfers_made</code>.</li>'
        f'<li>Cadence: hourly, plus every 15 minutes from 23:00 to 00:30 UTC (the nightly price change) and in the 3 hours before each deadline; skip while '
        f'"the game is being updated". About {Fp["collector"]["per_week"]["hourly + 15-min around 00:00 UTC and the 3 h before the deadline"]["snapshots"]} requests a week '
        f'(~{_f(Fp["collector"]["per_week"]["hourly + 15-min around 00:00 UTC and the 3 h before the deadline"]["download_mb"], 0)} MB downloaded; {Fp["collector"]["bootstrap_bytes_gzip"] / 1e3:.0f} KB each gzipped), '
        f'stored compactly at {Fp["collector"]["compact_bytes_gzip"] / 1e3:.0f} KB a snapshot, about '
        f'{_f(Fp["collector"]["per_week"]["hourly + 15-min around 00:00 UTC and the 3 h before the deadline"]["storage_mb_gzip"], 1)} MB a week.</li>'
        '<li>After a few gameweeks it enables daily flow curves per player, early-week versus late-week movers, flows after press conferences and team news '
        '(<code>news_added</code>), a check of FPL\'s meter and of price-change forecasts, and, with an elite panel, whether the crowd\'s early-week flow foreshadows elite moves.</li></ul></div>')

    # ================================================================ D
    add('<h2 id="D">D. Proposed label meanings (draft, not built)</h2>')
    rows_ = [[f'<b>{_e(x["label"])}</b>', _e(x['kind']), _e(x['rule']), _e(x['why'])] for x in res['D_labels']]
    add(_tbl(['Label', 'Observed or predicted', 'Draft rule', 'Why'], rows_))
    add('<p>Observed labels come from elite squads and are always one deadline old; predicted labels come from the pre-deadline score and must say so. '
        'The v5 level (expected points over the next three gameweeks) would sit beside every label as context ("xP 13.6, 4th MID"), not as the label: '
        'it answers "will he score", the labels answer "are the best managers moving".</p>')

    # ================================================================ design
    add('<h2 id="design">Recommended design</h2><ol>')
    add('<li><b>Pilot first (about 1,020 requests, 1-2 minutes):</b> 20 random standings pages from the top 11,351 plus those 1,000 managers\' entry histories. '
        'It measures what the disk cannot: how many current top-0.1% managers have strong earlier seasons, and how stable rank is within a season.</li>')
    add('<li><b>Then a fixed panel of about 1,000 managers</b> sampled from the current top 0.1% (fixed, not re-ranked weekly, so ownership changes are '
        'real moves), each tagged with its prior record from the pilot\'s histories so "elite now" and "elite before" can be shown separately. Backfill '
        'squads GW1-12 once (12,000 requests, about 15 minutes at the app\'s pace); afterwards about 1,000 requests (~1.3 minutes) after each deadline. '
        f'1,000 managers measure weekly changes with split-half r about {_f(sb["projected_r"].get("1000"), 2)}; 500 would do (r {_f(sb["projected_r"].get("500"), 2)}), 200 is too noisy for top-10 lists.</li>')
    add('<li><b>Start the intra-week snapshot collector now</b> (about 236 requests a week): it is the only way to see flows within a week and it '
        'cannot be backfilled.</li>')
    add('<li><b>Labels:</b> Core, Rising and Dropped observed from the panel; Watch and Fading predicted from a simple pre-deadline score (crowd flow, '
        'form and the panel\'s last move), with xP shown beside. Do not build on "rising xG" or "minutes rising" alone.</li>')
    add('<li><b>Keep it exploratory until it has earned trust:</b> fix the rules before GW20, then judge them on GW20-30 of the new panel only.</li></ol>')

    # ================================================================ limits
    add('<h2 id="limits">Limitations and provenance</h2><ul>')
    add('<li>Hindsight: the top-200 and rank 100k-1M panels were chosen on GW11 rank; their buys "worked" partly by construction, and their behaviour may '
        'differ from a top-0.1% panel chosen in advance. The only no-hindsight panel covers one week and is the top ~8%.</li>')
    add('<li>Few gameweeks: 9 transfer windows; the Wildcard-heavy GW4 and GW9 dominate some weekly figures. Intervals are wide and several tests were run, '
        'so a single interval excluding zero is weak evidence.</li>')
    add('<li>The proven trend panel\'s 93 players were chosen at GW12 and its weekly changes include panel re-ranking.</li>')
    add('<li>FPL form was reconstructed (team matches in the 30 days before each deadline); it matches the bootstrap value for all 462 players at two moments.</li>')
    add('<li>"% of owners" figures use a floor of 0.1% of all managers in the denominator.</li>')
    add('<li><b>Data loaded:</b> the app cache (<code>var/seasons/2026-27/cache</code>, read directly and read-only: the cached squads of the 700 + 1,420 panel managers and the 3 entry histories), '
        '<code>server/reference/{adopt,proven}_panel.json</code>, the original study\'s files from <code>~/Downloads/fpl-ladder-project.tgz</code> (JSON members read in memory; '
        'no .pkl touched; identical copies in <code>Projects/fpl-ladder/source/data</code>), eight bootstrap-static answers saved during the GW13 window (app cache, '
        'research snapshot, test snapshot and copies made while testing the app), <code>research/data/raw/2026-27</code>, the decision rows, vaastav per-gameweek files 2019-20 to 2025-26, '
        '<code>source/data/{trend,template,signals,habits}.json</code>.</li>')
    add('<li><b>Requests:</b> no FPL API request; nothing downloaded. Web pages were read (search engines, GitHub, Kaggle, premierleague.com, community sites, '
        'the Wayback availability API) only to list datasets and price facts.</li>')
    add('<li>Files: <code>research/ladderlab/elite_phase1.py</code>, <code>research/outputs/tables/elite_phase1.json</code>, '
        '<code>research/outputs/elite_phase1_definitions.json</code>, <code>research/data/raw/elite_phase1/</code>, this page.</li></ul>')
    add(f'<script>{JS}</script></main></body></html>')
    with open(path, 'w', encoding='utf-8') as fh:
        fh.write('\n'.join(o))


# ===================================================================================== assembly =====================
def analyse():
    t0 = time.time()
    F = foundation()
    res = {'meta': {'created_utc': utcnow(), 'season': SEASON, 'fpl_api_requests': 0, 'downloads': 0,
                    'bootstrap_replicates': B, 'seed': SEED, 'exploratory': True,
                    'form_check': check_form(F['F'], load_snapshots())}}
    for name, fn in (('A', section_A), ('B1', section_B1), ('B2', section_B2), ('B3', section_B3), ('B4', section_B4),
                     ('C', section_C), ('E', section_E)):
        t = time.time()
        res[name] = fn(F)
        print(f'section {name}: {time.time() - t:.1f}s')
    res['F'] = section_F(F, res['E'])
    res['C4_datasets'] = DATASETS
    res['F_known'] = PRICE_FACTS
    res['D_labels'] = LABELS_D
    res['meta']['seconds'] = time.time() - t0
    dump(clean(res), OUT_JSON)
    print(f'wrote {OUT_JSON} ({time.time() - t0:.0f}s)')
    return res


def main(argv):
    frozen = os.path.exists(os.path.join(RAW_EP, 'MANIFEST.json'))
    steps = argv or (['analyse', 'report'] if frozen else ['snapshot', 'analyse', 'report'])
    res = None
    if 'snapshot' in steps:
        if os.path.exists(VAR_CACHE) and os.path.exists(os.path.join(REF, 'proven_panel.json')):
            snapshot()
        else:
            print('snapshot: sources not present; keeping data/raw/elite_phase1 as it is')
    if 'analyse' in steps:
        res = analyse()
    if 'report' in steps:
        if res is None:
            res = _read_json(OUT_JSON)
        write_report(clean(res), REPORT)
        print(f'wrote {REPORT}')


if __name__ == '__main__':
    main(sys.argv[1:])


"""Paths and settings for the FPL ladder backend.

All runtime state lives under ``var/`` in the project folder:
    var/config.json                    user settings (defaults below apply to missing keys)
    var/server.log                     server log, trimmed when it passes ~1 MB
    var/cache/_current/                bootstrap-static only (it tells which season the API is in)
    var/seasons/<season>/cache/        every other API answer, keyed by URL
    var/seasons/<season>/deep/         deep-refresh state
    var/seasons/<season>/live.json     the last successful live result of that season
FPL reuses URLs, element ids and entry ids every season, so everything except bootstrap-static is kept per season.
"""
import hashlib
import json
import os
import re
import shutil
import tempfile

SERVER_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(SERVER_DIR)
APP_DIR = os.path.join(ROOT, 'app')
REFERENCE_DIR = os.path.join(SERVER_DIR, 'reference')
DEFAULT_VAR_DIR = os.path.join(ROOT, 'var')

DEFAULT_ENTRY_ID = 999999999          # demo placeholder, override in var/config.json
DEFAULT_ENTRY_SEASON = '2026-27'     # FPL gives every team a new id each season
REFERENCE_SEASON = '2026-27'         # season of server/reference/*.json and of the saved snapshot
DEFAULTS = {
    'entry_id': DEFAULT_ENTRY_ID,
    'port': 8765,
    'max_concurrency': 6,            # never more than 6 requests in flight
    'min_request_interval_s': 0.05,  # and at most ~20 request starts per second
    'request_timeout_s': 25,
    'stale_after_minutes': 120,      # auto-refresh on launch when the live result is older than this
}
SEASON_RE = re.compile(r'^\d{4}-\d{2}$')
_HEX2 = re.compile(r'^[0-9a-f]{2}$')
API_BASE = 'https://fantasy.premierleague.com/api/'

# Fallbacks for what the bundled snapshot says about itself; normally read from app/build-manifest.json.
SAVED_META_FALLBACK = {'decision_gw': 13, 'results_through': 11, 'squads_gw': 12, 'pulled': '28 Nov 2026'}
LIVE_DATASETS = ['players', 'boxes', 'checklist', 'gw', 'myteam', 'mygw', 'history', 'elite_history']
SAVED_DATASETS_FALLBACK = ['ladder_test', 'record', 'splits', 'next_steps', 'chance_check',
                           'follow', 'template', 'signals', 'habits', 'trend',
                           'p2_boxes', 'p2_checklist', 'p2_record', 'groups', 'groups_test', 'boxes_test']


def var_dir():
    return os.environ.get('FPL_LADDER_VAR') or DEFAULT_VAR_DIR


def paths(vdir=None, season=None):
    v = vdir or var_dir()
    out = {'var': v, 'config': os.path.join(v, 'config.json'), 'log': os.path.join(v, 'server.log'),
           'current_cache': os.path.join(v, 'cache', '_current'), 'seasons': os.path.join(v, 'seasons')}
    if season:
        if not SEASON_RE.match(season):
            raise ValueError(f'bad season id {season!r}')
        s = os.path.join(v, 'seasons', season)
        out.update(season_dir=s, cache=os.path.join(s, 'cache'), live=os.path.join(s, 'live.json'), deep=os.path.join(s, 'deep'))
    return out


def cache_path(cache_dir, url):
    """Where the answer for a URL is cached inside a cache directory."""
    h = hashlib.sha256(url.encode()).hexdigest()
    return os.path.join(cache_dir, h[:2], h[2:42] + '.json')


def season_of(bootstrap):
    """'2026-27' from the year of the first gameweek deadline in bootstrap-static; None if it cannot be told."""
    evs = bootstrap.get('events') if isinstance(bootstrap, dict) else None
    if not isinstance(evs, list):
        return None
    ds = sorted(e['deadline_time'] for e in evs if isinstance(e, dict) and isinstance(e.get('deadline_time'), str))
    if not ds or not ds[0][:4].isdigit():
        return None
    y = int(ds[0][:4])
    return f'{y}-{(y + 1) % 100:02d}'


def entry_season(cfg):
    """The season the configured entry id belongs to: entry_season if set, 2026-27 for the built-in id, else unknown."""
    s = cfg.get('entry_season')
    if isinstance(s, str) and SEASON_RE.match(s):
        return s
    return DEFAULT_ENTRY_SEASON if cfg.get('entry_id') == DEFAULT_ENTRY_ID else None


def live_files(vdir=None):
    """[(season, path)] of the live results on disk, newest season first."""
    d = paths(vdir)['seasons']
    try:
        names = sorted((n for n in os.listdir(d) if SEASON_RE.match(n)), reverse=True)
    except OSError:
        return []
    return [(n, os.path.join(d, n, 'live.json')) for n in names if os.path.isfile(os.path.join(d, n, 'live.json'))]


def _valid(key, value):
    want = type(DEFAULTS[key])
    if want is float:
        return isinstance(value, (int, float)) and not isinstance(value, bool) and value >= 0
    return isinstance(value, want) and not isinstance(value, bool) and value > 0


def load_config(vdir=None, create=True):
    """Settings from var/config.json merged over DEFAULTS. Invalid values fall back to the default.
    Optional key entry_season ('2027-28') states which season entry_id belongs to."""
    p = paths(vdir)['config']
    cfg = dict(DEFAULTS)
    try:
        with open(p, encoding='utf-8') as fh:
            user = json.load(fh)
        if isinstance(user, dict):
            for k, v in user.items():
                if k in ('hub', 'elite'):
                    if isinstance(v, dict):
                        cfg[k] = v              # checked by elite.hub_config / elite.thresholds
                elif k in DEFAULTS and _valid(k, v):
                    cfg[k] = v
                elif k == 'entry_season' and isinstance(v, str) and SEASON_RE.match(v):
                    cfg[k] = v
    except FileNotFoundError:
        if create:
            os.makedirs(os.path.dirname(p), exist_ok=True)
            write_json_atomic(p, DEFAULTS, indent=2)
    except (OSError, ValueError):
        pass
    cfg['max_concurrency'] = max(1, min(6, int(cfg['max_concurrency'])))
    return cfg


# ------------------------------------------------------------------ the bundled snapshot (front-end build)
_manifest_cache = {}


def _manifest(app_dir=None):
    p = os.path.join(app_dir or APP_DIR, 'build-manifest.json')
    try:
        mt = os.stat(p).st_mtime_ns
    except OSError:
        return None
    hit = _manifest_cache.get(p)
    if hit and hit[0] == mt:
        return hit[1]
    try:
        with open(p, encoding='utf-8') as fh:
            m = json.load(fh)
    except (OSError, ValueError):
        m = None
    m = m if isinstance(m, dict) else None
    _manifest_cache[p] = (mt, m)
    return m


def saved_meta(app_dir=None):
    """decision_gw, results_through, squads_gw and pulled of the bundled snapshot, from app/build-manifest.json
    (written by tools/build.py); the fallback constants if the manifest is missing or unreadable."""
    out = dict(SAVED_META_FALLBACK, origin='fallback')
    m = _manifest(app_dir)
    snap = m.get('snapshot') if m else None
    if isinstance(snap, dict):
        vals = {k: snap.get(k) for k in ('decision_gw', 'results_through', 'squads_gw', 'pulled')}
        ints_ok = all(isinstance(vals[k], int) and not isinstance(vals[k], bool) for k in ('decision_gw', 'results_through', 'squads_gw'))
        if ints_ok and isinstance(vals['pulled'], str) and vals['pulled']:
            out.update(vals, origin='build-manifest')
    return out


def saved_datasets(app_dir=None):
    """Dataset ids the front-end bundles that the live refresh does not recompute."""
    m = _manifest(app_dir)
    ds = m.get('datasets') if m else None
    if isinstance(ds, dict) and ds and all(isinstance(k, str) for k in ds):
        return [k for k in ds if k not in LIVE_DATASETS]
    return list(SAVED_DATASETS_FALLBACK)


# ------------------------------------------------------------------ files
def write_json_atomic(path, obj, indent=None):
    """Write JSON so that a crash never leaves a half-written file behind."""
    d = os.path.dirname(path) or '.'
    os.makedirs(d, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix='.tmp-', dir=d)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as fh:
            json.dump(obj, fh, ensure_ascii=False, indent=indent, separators=None if indent else (',', ':'), allow_nan=False)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _read_json(path):
    try:
        with open(path, encoding='utf-8') as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def _fetched_at(path):
    d = _read_json(path)
    return d.get('fetched_at', 0) if isinstance(d, dict) and isinstance(d.get('fetched_at'), (int, float)) else 0


def migrate_legacy(vdir=None, log=None):
    """Move the first, season-less layout (var/cache/<xx>/, var/live.json, var/deep/) into var/seasons/<season>/,
    the season read from the cached bootstrap-static.  Nothing is refetched.  Returns the season, or None when
    there was nothing to move (or its season could not be told; then the files are left where they are)."""
    log = log or (lambda *a: None)
    v = vdir or var_dir()
    legacy = os.path.join(v, 'cache')
    try:
        hexdirs = sorted(d for d in os.listdir(legacy) if _HEX2.match(d) and os.path.isdir(os.path.join(legacy, d)))
    except OSError:
        hexdirs = []
    old_live, old_deep = os.path.join(v, 'live.json'), os.path.join(v, 'deep')
    if not hexdirs and not os.path.isfile(old_live) and not os.path.isdir(old_deep):
        return None
    boot_url = API_BASE + 'bootstrap-static/'
    p0 = paths(v)
    ent = _read_json(cache_path(legacy, boot_url)) if hexdirs else None
    season = season_of(ent.get('body')) if isinstance(ent, dict) and ent.get('status') == 200 else None
    if season is None:
        cur = _read_json(cache_path(p0['current_cache'], boot_url))
        season = season_of(cur.get('body')) if isinstance(cur, dict) else None
    if season is None:
        lv = _read_json(old_live)
        season = lv.get('season') if isinstance(lv, dict) and isinstance(lv.get('season'), str) and SEASON_RE.match(lv['season']) else None
    if season is None:
        log('found the old season-less var/ layout but could not tell its season; left it as it is')
        return None
    dest = paths(v, season)
    moved = 0
    if isinstance(ent, dict) and not os.path.exists(cache_path(p0['current_cache'], boot_url)):
        write_json_atomic(cache_path(p0['current_cache'], boot_url), ent)      # season-neutral copy for cache-only runs
    for d in hexdirs:
        src_d, dst_d = os.path.join(legacy, d), os.path.join(dest['cache'], d)
        if not os.path.exists(dst_d):
            os.makedirs(dest['cache'], exist_ok=True)
            n = len(os.listdir(src_d))
            os.rename(src_d, dst_d)
            moved += n
            continue
        for f in os.listdir(src_d):
            s_, t_ = os.path.join(src_d, f), os.path.join(dst_d, f)
            if not os.path.exists(t_) or _fetched_at(s_) > _fetched_at(t_):
                os.replace(s_, t_)
                moved += 1
            else:
                os.unlink(s_)                       # an older copy of an answer that is already in the season cache
        try:
            os.rmdir(src_d)
        except OSError:
            pass
    if os.path.isfile(old_live):
        lv, cur = _read_json(old_live), _read_json(dest['live'])
        newer = isinstance(lv, dict) and (not isinstance(cur, dict) or str(lv.get('fetched_at') or '') > str(cur.get('fetched_at') or ''))
        if newer:
            lv['season'] = season
            write_json_atomic(dest['live'], lv)
            os.unlink(old_live)
        else:
            os.replace(old_live, os.path.join(v, 'live.json.pre-season-layout'))
    if os.path.isdir(old_deep):
        os.makedirs(dest['deep'], exist_ok=True)
        for f in os.listdir(old_deep):
            t_ = os.path.join(dest['deep'], f)
            if not os.path.exists(t_):
                shutil.move(os.path.join(old_deep, f), t_)
        try:
            os.rmdir(old_deep)
        except OSError:
            pass
    log(f'moved the old var/ layout into var/seasons/{season}/ ({moved} cached answers)')
    return season

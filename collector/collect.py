#!/usr/bin/env python3
"""FPL market collector: keeps the public FPL bootstrap-static answer (live transfer totals, prices, availability flags)
over time.  FPL only ever serves these as "now", so a market that happened is lost unless it was logged.

Run it from cron every 30 minutes; it decides itself whether a snapshot is due:
  (a) there is none yet, or the last one is an hour old;
  (b) every run from 6 hours before a gameweek deadline until 2 hours after it (the deadlines come from the last
      stored snapshot, so deciding to skip needs no request);
  (c) every run from 23:30 to 03:30 Europe/London (FPL's nightly price changes, reported between 00:00 and ~02:30);
  (d) --force.
Cron runs a few seconds late, so the hourly rule and the ends of the windows allow 5 minutes' grace.

Polite: one GET per snapshot (fixtures once a day as well), User-Agent "fpl-market-collector", gzip transfer, 30 s
timeout, at most 3 tries with backoff.  Robust: the body must be JSON with non-empty events and elements before it is
stored (FPL serves another page while the game is updating: that is logged and indexed as "updating", exit 0); files
are written to a temp file and linked into place, an existing snapshot is never replaced; a lock file (stale after 20
minutes or when its process is gone) keeps overlapping runs apart.  Standard library only; everything on disk in UTC.

  collect.py [--data DIR] [--force] [--verbose]   take a snapshot if one is due (silent unless --verbose or failing)
  collect.py [--data DIR] --status                a short summary
  collect.py [--data DIR] --verify                check every indexed file against its sha256
Exit status: 0 = snapshot taken, not due, game updating or another run busy; 1 = failed (after retries).

Data directory (default: data/ next to this file):
  bootstrap/YYYY/MM/DD/bootstrap-YYYYMMDDTHHMMSSZ.json.gz   the raw response, gzip level 9
  fixtures/fixtures-YYYYMMDD.json.gz                         the raw fixtures response, once a day
  index.jsonl          one line per snapshot (and per "updating" answer)
  state.json           last snapshot, the gameweek deadlines, the values the change counts compare with
  collector.log        what happened (rotated at about 1 MB: collector.log.1)
  collector.lock       present while a run is busy
"""
import argparse
import datetime as dt
import gzip
import hashlib
import json
import os
import sys
import tempfile
import time
import traceback
import urllib.error
import urllib.request

try:
    from zoneinfo import ZoneInfo
except ImportError:                      # pragma: no cover - very old Python
    ZoneInfo = None

BOOTSTRAP_URL = 'https://fantasy.premierleague.com/api/bootstrap-static/'
FIXTURES_URL = 'https://fantasy.premierleague.com/api/fixtures/'
USER_AGENT = 'fpl-market-collector'
TIMEOUT = 30                             # seconds per request
TRIES = 3
BACKOFF = (10, 30)                       # seconds before the second and the third try
RETRY_STATUS = frozenset({429, 500, 502, 503, 504})
MAX_BODY = 64 * 1024 * 1024              # a bootstrap answer is about 2 MB
INTERVAL = dt.timedelta(hours=1)
BEFORE_DEADLINE = dt.timedelta(hours=6)
AFTER_DEADLINE = dt.timedelta(hours=2)
GRACE = dt.timedelta(minutes=5)
NIGHT = (dt.time(23, 30), dt.time(3, 30))  # Europe/London, across midnight
LOCK_STALE = dt.timedelta(minutes=20)
LOG_MAX = 1_000_000
CHANGE_FIELDS = ('transfers_in_event', 'transfers_out_event', 'now_cost', 'status', 'news', 'chance_of_playing_next_round')
STATE_VERSION = 1


class FetchError(Exception):
    """No answer after all tries."""


# ------------------------------------------------------------------ time
def utcnow():
    return dt.datetime.now(dt.timezone.utc)


def iso(t):
    return t.astimezone(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def parse_utc(s):
    """An aware UTC datetime from an ISO 8601 text (FPL's '2026-12-01T18:30:00Z' or ours); None if it is not one."""
    if not isinstance(s, str) or not s:
        return None
    try:
        t = dt.datetime.fromisoformat(s.replace('Z', '+00:00'))
    except ValueError:
        return None
    return (t if t.tzinfo else t.replace(tzinfo=dt.timezone.utc)).astimezone(dt.timezone.utc)


def _last_sunday(year, month):
    d = dt.date(year + (month == 12), month % 12 + 1, 1) - dt.timedelta(days=1)
    return d - dt.timedelta(days=(d.weekday() + 1) % 7)


def uk_offset(utc):
    """UK time without a tz database: BST (UTC+1) from 01:00 UTC on the last Sunday of March to 01:00 UTC on the last
    Sunday of October, GMT otherwise (the rule since 1996)."""
    y = utc.year
    start = dt.datetime.combine(_last_sunday(y, 3), dt.time(1), dt.timezone.utc)
    end = dt.datetime.combine(_last_sunday(y, 10), dt.time(1), dt.timezone.utc)
    return dt.timedelta(hours=1) if start <= utc < end else dt.timedelta(0)


def london(utc, use_zoneinfo=True):
    """The time in London (zoneinfo when the tz database is there, else the UK rule above)."""
    if use_zoneinfo and ZoneInfo is not None:
        try:
            return utc.astimezone(ZoneInfo('Europe/London'))
        except Exception:                # no tz database on this machine
            pass
    return utc.astimezone(dt.timezone(uk_offset(utc)))


def in_night_window(utc, use_zoneinfo=True):
    """London time within NIGHT (start inclusive, end + GRACE exclusive; the window may span midnight)."""
    t = london(utc, use_zoneinfo).time().replace(tzinfo=None)
    start, end = NIGHT[0], (dt.datetime.combine(dt.date(2000, 1, 1), NIGHT[1]) + GRACE).time()
    return start <= t < end if start < end else (t >= start or t < end)


# ------------------------------------------------------------------ files
class Paths:
    def __init__(self, root):
        self.root = os.path.abspath(root)
        self.index = os.path.join(self.root, 'index.jsonl')
        self.state = os.path.join(self.root, 'state.json')
        self.log = os.path.join(self.root, 'collector.log')
        self.lock = os.path.join(self.root, 'collector.lock')

    @staticmethod
    def snapshot_rel(t):
        return f'bootstrap/{t:%Y}/{t:%m}/{t:%d}/bootstrap-{t:%Y%m%dT%H%M%SZ}.json.gz'

    @staticmethod
    def fixtures_rel(t):
        return f'fixtures/fixtures-{t:%Y%m%d}.json.gz'

    def abs(self, rel):
        return os.path.join(self.root, *rel.split('/'))


def write_json_atomic(path, obj):
    d = os.path.dirname(path)
    os.makedirs(d, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix='.tmp-', dir=d)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as fh:
            json.dump(obj, fh, separators=(',', ':'), ensure_ascii=False)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except FileNotFoundError:
            pass
        raise


def write_new_gz(path, raw):
    """raw, gzip level 9, into path: written to a temp file in the same directory, synced, then linked into place, so a
    reader never sees half a file and an existing file is never replaced.  Returns the gz size, or None if path exists."""
    d = os.path.dirname(path)
    os.makedirs(d, exist_ok=True)
    if os.path.exists(path):
        return None
    fd, tmp = tempfile.mkstemp(prefix='.tmp-', dir=d)
    try:
        with os.fdopen(fd, 'wb') as fh:
            with gzip.GzipFile(filename='', mode='wb', fileobj=fh, compresslevel=9, mtime=0) as gz:
                gz.write(raw)
            fh.flush()
            os.fsync(fh.fileno())
        size = os.path.getsize(tmp)
        try:
            os.link(tmp, path)               # fails if path exists: never overwrites
        except FileExistsError:
            return None
        except OSError:                      # a filesystem without hard links: replace, the lock keeps runs apart
            if os.path.exists(path):
                return None
            os.replace(tmp, path)
        try:
            dfd = os.open(d, os.O_RDONLY)
            try:
                os.fsync(dfd)
            finally:
                os.close(dfd)
        except OSError:
            pass
        return size
    finally:
        try:
            os.unlink(tmp)
        except FileNotFoundError:
            pass


def append_line(path, obj):
    with open(path, 'a', encoding='utf-8') as fh:
        fh.write(json.dumps(obj, separators=(',', ':'), ensure_ascii=False) + '\n')
        fh.flush()
        os.fsync(fh.fileno())


def load_state(paths):
    try:
        with open(paths.state, encoding='utf-8') as fh:
            st = json.load(fh)
        return st if isinstance(st, dict) else {}
    except (OSError, ValueError):
        return {}


class Log:
    def __init__(self, path, verbose=False, clock=utcnow):
        self.path, self.verbose, self.clock = path, verbose, clock

    def __call__(self, msg, level='INFO'):
        try:
            if os.path.exists(self.path) and os.path.getsize(self.path) > LOG_MAX:
                os.replace(self.path, self.path + '.1')
            with open(self.path, 'a', encoding='utf-8') as fh:
                fh.write(f'{iso(self.clock())} {level} {msg}\n')
        except OSError:
            pass
        if self.verbose:
            print(msg)


# ------------------------------------------------------------------ lock
def pid_alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except (OSError, OverflowError, ValueError):
        return False
    return True


def acquire(path, now, alive=pid_alive, log=None):
    """True when this run holds the lock.  A lock older than LOCK_STALE, unreadable, or whose process is gone is
    removed (once) and taken over."""
    for _ in range(2):
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
        except FileExistsError:
            try:
                with open(path, encoding='utf-8') as fh:
                    info = json.load(fh)
            except (OSError, ValueError):
                info = {}
            started = parse_utc(info.get('utc')) if isinstance(info, dict) else None
            pid = info.get('pid') if isinstance(info, dict) else None
            stale = started is None or now - started > LOCK_STALE or (isinstance(pid, int) and not alive(pid))
            if not stale:
                return False
            if log:
                log(f'removing a stale lock (pid {pid}, taken {info.get("utc") if isinstance(info, dict) else "?"})', 'WARN')
            try:
                os.unlink(path)
            except FileNotFoundError:
                pass
            continue
        with os.fdopen(fd, 'w', encoding='utf-8') as fh:
            json.dump({'pid': os.getpid(), 'utc': iso(now)}, fh)
        return True
    return False


def release(path):
    try:
        os.unlink(path)
    except FileNotFoundError:
        pass


# ------------------------------------------------------------------ network
def http_get(url, timeout=TIMEOUT):
    """(status, body bytes) for one GET; the body is un-gzipped.  HTTP errors are answers too (status, body)."""
    req = urllib.request.Request(url, headers={'User-Agent': USER_AGENT, 'Accept': 'application/json',
                                               'Accept-Encoding': 'gzip'})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            status, enc, raw = r.status, r.headers.get('Content-Encoding'), r.read(MAX_BODY + 1)
    except urllib.error.HTTPError as e:
        status, enc = e.code, (e.headers.get('Content-Encoding') if e.headers else None)
        try:
            raw = e.read(MAX_BODY + 1)
        except OSError:
            raw = b''
    if enc and enc.lower() == 'gzip':
        raw = gzip.decompress(raw)
    return status, raw


def fetch(url, http, sleep, log):
    """(status, body) after at most TRIES tries: network errors and statuses in RETRY_STATUS are retried with backoff.
    Raises FetchError when no answer came at all."""
    status = body = None
    why = ''
    for attempt in range(TRIES):
        try:
            status, body = http(url)
        except Exception as e:           # URLError, timeouts, connection resets, bad gzip, ...
            status = body = None
            why = f'{type(e).__name__}: {e}'
        else:
            if status not in RETRY_STATUS:
                return status, body
            why = f'HTTP {status}'
        if attempt + 1 < TRIES:
            log(f'try {attempt + 1} of {url} failed ({why}); trying again in {BACKOFF[attempt]} s', 'WARN')
            sleep(BACKOFF[attempt])
    if status is not None:
        return status, body
    raise FetchError(why)


def bootstrap_problem(body):
    """(parsed bootstrap, None) or (None, why it is not one)."""
    if not body:
        return None, 'empty body'
    if len(body) > MAX_BODY:
        return None, 'body too large'
    try:
        d = json.loads(body.decode('utf-8'))
    except (UnicodeDecodeError, ValueError):
        return None, 'not JSON'
    if not isinstance(d, dict):
        return None, 'JSON but not an object'
    for k in ('events', 'elements'):
        if not isinstance(d.get(k), list) or not d[k]:
            return None, f'no {k}'
    return d, None


# ------------------------------------------------------------------ the decision
def deadlines(state):
    out = []
    for v in (state.get('deadlines') or {}).values():
        t = parse_utc(v)
        if t is not None:
            out.append(t)
    return sorted(out)


def due(state, now, force=False, use_zoneinfo=True):
    """Why a snapshot is due now ('forced', 'first', 'deadline', 'night', 'interval'), or None."""
    if force:
        return 'forced'
    last = parse_utc(state.get('last_snapshot_utc'))
    if last is None:
        return 'first'
    for d in deadlines(state):
        if d - BEFORE_DEADLINE <= now <= d + AFTER_DEADLINE + GRACE:
            return 'deadline'
    if in_night_window(now, use_zoneinfo):
        return 'night'
    if now < last or now - last >= INTERVAL - GRACE:     # (a clock that went back must not stop the collector)
        return 'interval'
    return None


# ------------------------------------------------------------------ a snapshot
def element_values(elements):
    return {str(e.get('id')): [e.get(f) for f in CHANGE_FIELDS] for e in elements if isinstance(e, dict)}


def change_counts(prev, cur):
    """How many elements changed each CHANGE_FIELDS value since the previous snapshot (None without one)."""
    if not prev:
        return None
    out = {f: 0 for f in CHANGE_FIELDS}
    for i, vals in cur.items():
        old = prev.get(i)
        if old is None:
            continue
        for f, a, b in zip(CHANGE_FIELDS, old, vals):
            if a != b:
                out[f] += 1
    out['new_elements'] = sum(1 for i in cur if i not in prev)
    out['gone_elements'] = sum(1 for i in prev if i not in cur)
    return out


def event_info(data):
    evs = [e for e in data.get('events') or [] if isinstance(e, dict)]
    cur = next((e for e in evs if e.get('is_current')), None)
    nxt = next((e for e in evs if e.get('is_next')), None)
    return ({str(e.get('id')): e.get('deadline_time') for e in evs if e.get('deadline_time')},
            cur.get('id') if cur else None, nxt.get('id') if nxt else None, nxt.get('deadline_time') if nxt else None)


def take_fixtures(paths, state, now, http, sleep, log):
    """Today's fixtures (UTC date), once a day; failures are logged and retried at the next snapshot."""
    day = now.strftime('%Y-%m-%d')
    if state.get('last_fixtures_date') == day:
        return None
    rel = Paths.fixtures_rel(now)
    try:
        status, body = fetch(FIXTURES_URL, http, sleep, log)
        data = json.loads(body.decode('utf-8')) if status == 200 and body else None
        if not isinstance(data, list) or not data:
            raise FetchError(f'HTTP {status}, not a fixtures list')
        size = write_new_gz(paths.abs(rel), body)
    except Exception as e:               # never costs the snapshot: logged, tried again at the next snapshot
        log(f'fixtures not stored: {type(e).__name__}: {e}', 'WARN')
        state['fixtures_error'] = {'utc': iso(now), 'message': f'{type(e).__name__}: {e}'}
        return None
    state['last_fixtures_date'] = day
    state.pop('fixtures_error', None)
    if size is None:
        log(f'fixtures for {day} already stored; kept {rel}')
        return None
    log(f'fixtures stored: {rel} ({len(body)} B, {size} B gz)')
    return {'file': rel, 'sha256': hashlib.sha256(body).hexdigest(), 'bytes_raw': len(body), 'bytes_gz': size}


def take(paths, state, now, reason, http, sleep, log):
    """One snapshot (and the day's fixtures).  Returns the exit status."""
    try:
        status, body = fetch(BOOTSTRAP_URL, http, sleep, log)
    except FetchError as e:
        return failed(paths, state, now, f'bootstrap-static: no answer after {TRIES} tries ({e})', log)
    data, problem = bootstrap_problem(body) if status == 200 else (None, f'HTTP {status}')
    if data is None:
        if status in (200, 503):
            append_line(paths.index, {'utc': iso(now), 'file': None, 'reason': 'updating', 'due': reason, 'status': status,
                                      'bytes_raw': len(body or b''), 'detail': problem})
            state.update(last_updating_utc=iso(now), last_result='updating')
            write_json_atomic(paths.state, state)
            log(f'game updating (HTTP {status}, {problem}); nothing stored')
            return 0
        return failed(paths, state, now, f'bootstrap-static: HTTP {status}', log)
    rel = Paths.snapshot_rel(now)
    size = write_new_gz(paths.abs(rel), body)
    if size is None:
        log(f'{rel} exists already; kept it, nothing written')
        return 0
    dls, cur, nxt, nxt_deadline = event_info(data)
    vals = element_values(data['elements'])
    entry = {'utc': iso(now), 'file': rel, 'sha256': hashlib.sha256(body).hexdigest(), 'bytes_raw': len(body),
             'bytes_gz': size, 'current_event': cur, 'next_event': nxt, 'next_deadline': nxt_deadline, 'reason': reason,
             'elements': len(vals), 'changes': change_counts(state.get('elements'), vals)}
    state.update(version=STATE_VERSION, last_snapshot_utc=iso(now), last_file=rel, deadlines=dls, current_event=cur,
                 next_event=nxt, next_deadline=nxt_deadline, elements=vals, last_result='snapshot')
    fx = take_fixtures(paths, state, now, http, sleep, log)
    if fx:
        entry['fixtures'] = fx
    append_line(paths.index, entry)
    write_json_atomic(paths.state, state)
    log(f'snapshot {rel} ({reason}): {len(body)} B, {size} B gz, GW{cur} current, GW{nxt} next')
    return 0


def failed(paths, state, now, msg, log):
    state.update(last_error={'utc': iso(now), 'message': msg}, last_result='failed')
    try:
        write_json_atomic(paths.state, state)
    except OSError:
        pass
    log(msg, 'ERROR')
    print(f'collect.py: {msg}', file=sys.stderr)
    return 1


# ------------------------------------------------------------------ status and verify
def read_index(paths):
    out = []
    try:
        with open(paths.index, encoding='utf-8') as fh:
            for n, line in enumerate(fh, 1):
                line = line.strip()
                if not line:
                    continue
                try:
                    out.append(json.loads(line))
                except ValueError:
                    out.append({'_bad_line': n})
    except FileNotFoundError:
        pass
    return out


def _du(root):
    total = {'bootstrap': 0, 'fixtures': 0, 'other': 0}
    for d, _, files in os.walk(root):
        part = os.path.relpath(d, root).split(os.sep)[0]
        for f in files:
            try:
                total[part if part in total else 'other'] += os.path.getsize(os.path.join(d, f))
            except OSError:
                pass
    return total


def _mb(n):
    return f'{n / 1e6:.1f} MB'


def _ago(delta):
    s = int(delta.total_seconds())
    if s < 0:
        return 'in the future (clock?)'
    d, s = divmod(s, 86400)
    h, s = divmod(s, 3600)
    return (f'{d} d ' if d else '') + (f'{h} h ' if h or d else '') + f'{s // 60} min'


def status(paths, now, out=print):
    idx = read_index(paths)
    snaps = [e for e in idx if e.get('file')]
    today = now.strftime('%Y-%m-%d')
    upd = [e for e in idx if e.get('reason') == 'updating']
    st = load_state(paths)
    out(f'FPL market collector, data in {paths.root}')
    if snaps:
        last = parse_utc(snaps[-1]['utc'])
        out(f'snapshots: {sum(1 for e in snaps if e["utc"].startswith(today))} today (UTC), {len(snaps)} in total; last '
            f'{last:%Y-%m-%d %H:%M:%S} UTC, {_ago(now - last)} ago ({snaps[-1].get("reason")})')
        if now - last > dt.timedelta(hours=3):
            out('warning: the last snapshot is more than 3 hours old - is the cron job running?')
    else:
        out('snapshots: none yet')
    if upd:
        out(f'game updating: {sum(1 for e in upd if e["utc"].startswith(today))} today, {len(upd)} in total (last {upd[-1]["utc"]})')
    du = _du(paths.root)
    out(f'disk used: {_mb(sum(du.values()))} (snapshots {_mb(du["bootstrap"])}, fixtures {_mb(du["fixtures"])}, '
        f'index/state/log {_mb(du["other"])})')
    nxt = [(d, k) for k, d in ((k, parse_utc(v)) for k, v in (st.get('deadlines') or {}).items()) if d and d > now]
    if nxt:
        d, k = min(nxt)
        out(f'next deadline: GW{k} {d:%Y-%m-%d %H:%M} UTC (in {_ago(d - now)})')
    else:
        out('next deadline: not known')
    err = st.get('last_error')
    out(f"last error: {err['utc']} {err['message']}" if err else 'last error: none')
    if st.get('fixtures_error'):
        out(f"fixtures: last attempt failed {st['fixtures_error']['utc']}: {st['fixtures_error']['message']}")
    bad = [e['_bad_line'] for e in idx if '_bad_line' in e]
    if bad:
        out(f'index: {len(bad)} unreadable line(s), e.g. line {bad[0]}')
    return 0


def verify(paths, out=print):
    """Every file listed in the index exists and its gunzipped content has the listed sha256."""
    checked = ok = 0
    problems = []
    for e in read_index(paths):
        if '_bad_line' in e:
            problems.append(f'index line {e["_bad_line"]} is not JSON')
            continue
        for item in (e, e.get('fixtures') or {}):
            rel, want = item.get('file'), item.get('sha256')
            if not rel:
                continue
            checked += 1
            path = paths.abs(rel)
            try:
                with gzip.open(path, 'rb') as fh:
                    got = hashlib.sha256(fh.read()).hexdigest()
            except FileNotFoundError:
                problems.append(f'missing: {rel}')
                continue
            except (OSError, EOFError) as ex:
                problems.append(f'unreadable: {rel} ({type(ex).__name__})')
                continue
            if got != want:
                problems.append(f'sha256 differs: {rel}')
            else:
                ok += 1
    for p in problems[:50]:
        out(p)
    if len(problems) > 50:
        out(f'... and {len(problems) - 50} more')
    out(f'verified {ok} of {checked} files' + (f'; {len(problems)} problem(s)' if problems else '; all good'))
    return 0 if not problems else 1


# ------------------------------------------------------------------ main
def main(argv=None, now=None, http=None, sleep=None, alive=None):
    ap = argparse.ArgumentParser(description='Log the public FPL bootstrap-static answer (run from cron every 30 minutes).')
    ap.add_argument('--data', default=os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data'),
                    help='data directory (default: data/ next to this script)')
    ap.add_argument('--force', action='store_true', help='take a snapshot now')
    ap.add_argument('--verbose', action='store_true', help='say what happened')
    ap.add_argument('--status', action='store_true', help='print a short summary')
    ap.add_argument('--verify', action='store_true', help='check every indexed file against its sha256')
    a = ap.parse_args(argv)
    paths = Paths(a.data)
    clock = (lambda: now) if now is not None else utcnow
    t0 = clock()
    if a.status:
        return status(paths, t0)
    if a.verify:
        return verify(paths)
    try:
        os.makedirs(paths.root, exist_ok=True)
    except OSError as e:
        print(f'collect.py: cannot use {paths.root}: {e}', file=sys.stderr)
        return 1
    log = Log(paths.log, a.verbose, clock)
    if not acquire(paths.lock, t0, alive or pid_alive, log):
        log('another run holds the lock; not running')
        return 0
    try:
        state = load_state(paths)
        reason = due(state, t0, a.force)
        if reason is None:
            if a.verbose:
                print('no snapshot due')
            return 0
        return take(paths, state, t0, reason, http or http_get, sleep or time.sleep, log)
    except Exception as e:               # anything unexpected: logged, exit 1, the lock released
        log('unexpected error: ' + ''.join(traceback.format_exception(type(e), e, e.__traceback__)).strip().replace('\n', ' | '),
            'ERROR')
        try:
            st = load_state(paths)
            st['last_error'] = {'utc': iso(t0), 'message': f'{type(e).__name__}: {e}'}
            write_json_atomic(paths.state, st)
        except Exception:
            pass
        print(f'collect.py: {type(e).__name__}: {e}', file=sys.stderr)
        return 1
    finally:
        release(paths.lock)


if __name__ == '__main__':
    sys.exit(main())

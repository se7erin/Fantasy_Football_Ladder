#!/usr/bin/env python3
"""FPL elite panel: what the top 0.1% of FPL managers hold, buy and drop, from public endpoints (no login).

  panel.py [options] select      build the panel once: the overall league's top ceil(0.001 x total_players) by rank
  panel.py [options] histories   each panel entry's season history once (past-season ranks, chips, gameweek rows)
  panel.py [options] backfill    picks of every panel entry for every gameweek whose deadline has passed
  panel.py [options] update      picks for the passed gameweeks since selection that are not complete yet (for cron:
                                 up to date = no work, one small request, or none with --snapshots DIR)
  panel.py [options] aggregate   data/panel/agg/elite.json: holdings, starts, captaincy, moves by tier and gameweek
  panel.py [options] status      a short summary
  panel.py [options] verify      check the stored files

Endpoints: leagues-classic/314/standings/?page_standings=N ("Overall", 50 a page), entry/{id}/history/,
entry/{id}/event/{gw}/picks/, and bootstrap-static/ or event-status/ for the gameweek state.  Stored: entry ids and
numbers only, never team or manager names.

Throttle: one global rate limit (default 5 requests/second, --rps, at most 10) shared by at most 4 keep-alive HTTPS
connections; gzip transfer; User-Agent "fpl-panel-collector"; exponential backoff on 429 and 5xx honouring Retry-After;
a 10-minute pause after 3 429s in a row or when the game is updating; --daily-budget, --max-requests, --max-minutes
for bounded runs.  Resumable: the work list is what the store does not hold yet; results are appended line by line, so
a killed run loses at most the requests in flight.  A lock file (with a heartbeat) keeps runs apart.  Exit status: 0 =
done or stopped cleanly (limit, budget, nothing to do, another run busy); 1 = failed; 2 = usage.

Store (data/panel/ under --data, default data/ next to this file):
  panel.json                 the panel: [entry, rank, total] at selection, selection time, cutoff, gameweek state
  histories.jsonl.gz         {e, cur: [[event, points, total_points, rank, overall_rank, bank, value, event_transfers,
                             event_transfers_cost, points_on_bench], ...], past: [[season, total_points, rank], ...],
                             chips: [[name, event], ...]} or {e, none: 404}
  picks/gwNN.jsonl.gz        {e, p: [[element, multiplier, is_captain, is_vice, position] x 15], chip, pts, rank, bank,
                             value, tr, cost} or {e, none: 404} (no squad that gameweek); 1/0 for the two flags
  *.jsonl                    the same while in progress (appended); compressed into *.jsonl.gz when complete
  manifest.json              sha256, bytes and lines of every completed .gz;  stats.json  request counts
  agg/elite.json             the aggregate;  panel.log  progress and problems (rotated at ~1 MB);  panel.lock
"""
import argparse
import collections
import concurrent.futures as cf
import datetime as dt
import email.utils
import gzip
import hashlib
import http.client
import json
import math
import os
import random
import sys
import tempfile
import threading
import time
import traceback

HOST = 'fantasy.premierleague.com'
API = '/api/'
USER_AGENT = 'fpl-panel-collector'
OVERALL_LEAGUE = 314                     # "Overall" (checked 30 Nov 2026: league.name == "Overall", type "s")
PAGE_SIZE = 50
SHARE = 0.001                            # the top 0.1%
DEFAULT_RPS, MAX_RPS = 5.0, 10.0
DEFAULT_CONCURRENCY, MAX_CONCURRENCY = 4, 4
TIMEOUT = 30
MAX_TRIES = 6
BACKOFF_BASE, BACKOFF_MAX = 2.0, 120.0
RETRY_AFTER_MAX = 900.0
PAUSE_SECONDS = 600.0
PAUSE_AFTER_429 = 3
NOT_READY_LIMIT = 20                     # 404s for a gameweek before any squad of it is stored: not published yet
ERROR_LIMIT = 30                         # consecutive failed items: stop (network down?)
PROGRESS_EVERY = 500
HEARTBEAT_SECONDS = 60.0
LOCK_STALE_SECONDS = 600.0
FSYNC_EVERY = 50
LOG_MAX = 1_000_000
TOP_TIERS = (('top1000', 1000), ('top100', 100))
PROVEN = (('proven_top1k_x1', 1000, 1), ('proven_top10k_x2', 10000, 2), ('proven_top100k_x3', 100000, 3))
PREV_TIERS = (('top1000_prev', 1000), ('top100_prev', 100))
CROSSINGS = (5, 10, 20, 30)
COLUMNS = ('hold', 'start', 'capt', 'in', 'out', 'in_x', 'out_x')
CHIP_WEEKS = ('freehit', 'wildcard')
HIST_CUR = ('event', 'points', 'total_points', 'rank', 'overall_rank', 'bank', 'value', 'event_transfers',
            'event_transfers_cost', 'points_on_bench')


class Stopped(Exception):
    """The run is stopping; the item was not attempted."""


# ------------------------------------------------------------------ small helpers
def utcnow():
    return dt.datetime.now(dt.timezone.utc)


def iso(t):
    return t.astimezone(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def parse_utc(s):
    if not isinstance(s, str) or not s:
        return None
    try:
        t = dt.datetime.fromisoformat(s.replace('Z', '+00:00'))
    except ValueError:
        return None
    return (t if t.tzinfo else t.replace(tzinfo=dt.timezone.utc)).astimezone(dt.timezone.utc)


def write_json_atomic(path, obj, indent=None):
    d = os.path.dirname(path)
    os.makedirs(d, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix='.tmp-', dir=d)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as fh:
            json.dump(obj, fh, separators=(',', ':') if indent is None else None, indent=indent, ensure_ascii=False)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except FileNotFoundError:
            pass
        raise


def read_json(path, default=None):
    try:
        with open(path, encoding='utf-8') as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return default


def read_lines(path):
    """Parsed JSON lines of a .jsonl or .jsonl.gz file; a torn or damaged line is skipped (the last one of a file in
    progress can be torn if a run was killed while writing it)."""
    if not path:
        return
    try:
        fh = gzip.open(path, 'rt', encoding='utf-8') if path.endswith('.gz') else open(path, encoding='utf-8')
    except FileNotFoundError:
        return
    with fh:
        for line in fh:
            if not line.endswith('\n'):
                break                    # torn last line
            try:
                obj = json.loads(line)
            except ValueError:
                continue
            if isinstance(obj, dict):
                yield obj


class Appender:
    """Appends JSON lines to a file in progress: a torn last line from a killed run is cut off first; every line is
    flushed (a killed process loses nothing written), synced to disk every FSYNC_EVERY lines and on close."""

    def __init__(self, path):
        self.path, self.fh, self.n = path, None, 0

    def write(self, obj):
        if self.fh is None:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            if os.path.exists(self.path):
                with open(self.path, 'rb+') as fh:
                    data = fh.read()
                    if data and not data.endswith(b'\n'):
                        fh.truncate(data.rfind(b'\n') + 1)
            self.fh = open(self.path, 'a', encoding='utf-8')
        self.fh.write(json.dumps(obj, separators=(',', ':')) + '\n')
        self.fh.flush()
        self.n += 1
        if self.n % FSYNC_EVERY == 0:
            os.fsync(self.fh.fileno())

    def close(self):
        if self.fh is not None:
            self.fh.flush()
            os.fsync(self.fh.fileno())
            self.fh.close()
            self.fh = None


# ------------------------------------------------------------------ the store
class Store:
    def __init__(self, data):
        self.data = os.path.abspath(data)
        self.root = os.path.join(self.data, 'panel')
        j = lambda *p: os.path.join(self.root, *p)   # noqa: E731
        self.panel_path, self.select_part = j('panel.json'), j('select.part.jsonl')
        self.hist_gz, self.hist_part = j('histories.jsonl.gz'), j('histories.jsonl')
        self.manifest_path, self.stats_path = j('manifest.json'), j('stats.json')
        self.log_path, self.lock_path, self.agg_path = j('panel.log'), j('panel.lock'), j('agg', 'elite.json')

    def gw_gz(self, g):
        return os.path.join(self.root, 'picks', f'gw{g:02d}.jsonl.gz')

    def gw_part(self, g):
        return os.path.join(self.root, 'picks', f'gw{g:02d}.jsonl')

    def rel(self, path):
        return os.path.relpath(path, self.root).replace(os.sep, '/')

    def panel(self):
        return read_json(self.panel_path)

    def entries_done(self, gz, part):
        """{entry: line} of a file pair (complete .gz and/or the .jsonl in progress); first line per entry wins."""
        out = {}
        for path in (gz, part):
            for obj in read_lines(path):
                e = obj.get('e')
                if isinstance(e, int) and e not in out:
                    out[e] = obj
        return out

    def done_ids(self, gz, part):
        return set(self.entries_done(gz, part))

    def gameweeks_stored(self):
        out = set()
        d = os.path.join(self.root, 'picks')
        for f in (os.listdir(d) if os.path.isdir(d) else []):
            if f.startswith('gw') and (f.endswith('.jsonl') or f.endswith('.jsonl.gz')):
                try:
                    out.add(int(f[2:4]))
                except ValueError:
                    pass
        return sorted(out)

    def finalize(self, gz, part, log):
        """Compress a complete file in progress into its .gz (entries sorted, duplicates dropped), record it in the
        manifest, then remove the .jsonl.  An existing .gz is never replaced."""
        if os.path.exists(gz):
            if os.path.exists(part):
                os.unlink(part)
            return False
        lines = sorted(self.entries_done(None, part).values(), key=lambda o: o['e'])
        d = os.path.dirname(gz)
        fd, tmp = tempfile.mkstemp(prefix='.tmp-', dir=d)
        try:
            with os.fdopen(fd, 'wb') as fh:
                with gzip.GzipFile(filename='', mode='wb', fileobj=fh, compresslevel=9, mtime=0) as z:
                    for o in lines:
                        z.write((json.dumps(o, separators=(',', ':')) + '\n').encode())
                fh.flush()
                os.fsync(fh.fileno())
            try:
                os.link(tmp, gz)
            except FileExistsError:
                return False
            except OSError:
                if os.path.exists(gz):
                    return False
                os.replace(tmp, gz)
        finally:
            try:
                os.unlink(tmp)
            except FileNotFoundError:
                pass
        with open(gz, 'rb') as fh:
            blob = fh.read()
        man = read_json(self.manifest_path, {})
        man[self.rel(gz)] = {'sha256': hashlib.sha256(blob).hexdigest(), 'bytes': len(blob), 'lines': len(lines),
                             'completed_utc': iso(utcnow())}
        write_json_atomic(self.manifest_path, man, indent=1)
        os.unlink(part)
        log(f'completed {self.rel(gz)}: {len(lines)} lines, {len(blob)} bytes')
        return True


class Log:
    def __init__(self, path, verbose=False):
        self.path, self.verbose = path, verbose
        self.lock = threading.Lock()

    def __call__(self, msg, level='INFO'):
        with self.lock:
            try:
                os.makedirs(os.path.dirname(self.path), exist_ok=True)
                if os.path.exists(self.path) and os.path.getsize(self.path) > LOG_MAX:
                    os.replace(self.path, self.path + '.1')
                with open(self.path, 'a', encoding='utf-8') as fh:
                    fh.write(f'{iso(utcnow())} {level} {msg}\n')
            except OSError:
                pass
            if self.verbose:
                print(msg, flush=True)


class Stats:
    """Request counts: per UTC day, per command, in total (data/panel/stats.json)."""

    def __init__(self, path):
        self.path = path
        self.data = read_json(path, {}) or {}
        self.data.setdefault('daily', {})
        self.data.setdefault('by_command', {})
        self.data.setdefault('total', 0)
        self.base_today = self.data['daily'].get(utcnow().strftime('%Y-%m-%d'), 0)

    def today(self):
        return self.data['daily'].get(utcnow().strftime('%Y-%m-%d'), 0)

    def save(self, command, run_requests, extra=None):
        day = utcnow().strftime('%Y-%m-%d')
        prev = self.data.get('_run', {})
        added = run_requests - prev.get('counted', 0) if prev.get('id') == id(self) else run_requests
        self.data['daily'][day] = self.data['daily'].get(day, 0) + added
        self.data['by_command'][command] = self.data['by_command'].get(command, 0) + added
        self.data['total'] += added
        self.data['_run'] = {'id': id(self), 'counted': run_requests}
        if extra:
            self.data.update(extra)
        out = {k: v for k, v in self.data.items() if k != '_run'}
        out['daily'] = dict(sorted(out['daily'].items())[-60:])
        write_json_atomic(self.path, out, indent=1)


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


class Lock:
    """A lock file with a heartbeat: stale when the heartbeat is older than LOCK_STALE_SECONDS or the process is gone."""

    def __init__(self, path, alive=pid_alive, clock=time.time):
        self.path, self.alive, self.clock, self.held, self.last_beat = path, alive, clock, False, 0.0

    def acquire(self, log=None):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        for _ in range(2):
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
            except FileExistsError:
                info = read_json(self.path, {}) or {}
                beat, pid = info.get('heartbeat'), info.get('pid')
                stale = (not isinstance(beat, (int, float)) or self.clock() - beat > LOCK_STALE_SECONDS
                         or (isinstance(pid, int) and not self.alive(pid)))
                if not stale:
                    return False
                if log:
                    log(f'removing a stale lock {info}', 'WARN')
                try:
                    os.unlink(self.path)
                except FileNotFoundError:
                    pass
                continue
            with os.fdopen(fd, 'w', encoding='utf-8') as fh:
                json.dump({'pid': os.getpid(), 'heartbeat': self.clock(), 'started_utc': iso(utcnow())}, fh)
            self.held, self.last_beat = True, self.clock()
            return True
        return False

    def beat(self, force=False):
        if self.held and (force or self.clock() - self.last_beat >= HEARTBEAT_SECONDS):
            info = read_json(self.path, {}) or {}
            info.update(pid=os.getpid(), heartbeat=self.clock())
            write_json_atomic(self.path, info)
            self.last_beat = self.clock()

    def release(self):
        if self.held:
            try:
                os.unlink(self.path)
            except FileNotFoundError:
                pass
            self.held = False


# ------------------------------------------------------------------ network
class Transport:
    """One keep-alive HTTPS connection per worker thread: (status, headers with lower-case names, body un-gzipped)."""

    def __init__(self, timeout=TIMEOUT):
        self.timeout, self.local = timeout, threading.local()

    def __call__(self, path):
        conn = getattr(self.local, 'conn', None)
        if conn is None:
            conn = self.local.conn = http.client.HTTPSConnection(HOST, timeout=self.timeout)
        try:
            conn.request('GET', API + path, headers={'User-Agent': USER_AGENT, 'Accept': 'application/json',
                                                     'Accept-Encoding': 'gzip'})
            r = conn.getresponse()
            body = r.read()
            headers = {k.lower(): v for k, v in r.getheaders()}
            if r.will_close:
                conn.close()
                self.local.conn = None
        except Exception:
            conn.close()
            self.local.conn = None
            raise
        if headers.get('content-encoding', '').lower() == 'gzip':
            body = gzip.decompress(body)
        return r.status, headers, body


class Gate:
    """The global rate limit (evenly spaced slots at rps) and the global pause, shared by all workers."""

    def __init__(self, rps, clock=time.monotonic, sleep=time.sleep, limit=None):
        self.interval = 1.0 / rps
        self.clock, self.sleep = clock, sleep
        self.limit = limit                   # at most this many requests in this run (--max-requests, daily budget)
        self.next = 0.0
        self.pause_until = 0.0
        self.requests = 0
        self.pauses = 0
        self.c429 = 0
        self.lock = threading.Lock()

    def wait(self, stop=None):
        while True:
            if stop is not None and stop.is_set():
                raise Stopped()
            with self.lock:
                if self.limit is not None and self.requests >= self.limit:
                    raise Stopped()
                now = self.clock()
                if now >= self.pause_until:
                    slot = max(now, self.next)
                    self.next = slot + self.interval
                    self.requests += 1
                    delay = slot - now
                    break
                delay = self.pause_until - now
            self.sleep(min(delay, 1.0))
        if delay > 0:
            self.sleep(delay)

    def pause(self, seconds):
        with self.lock:
            until = self.clock() + seconds
            started = until > self.pause_until + 1.0
            self.pause_until = max(self.pause_until, until)
            if started:
                self.pauses += 1
            return started

    def paused(self):
        return self.clock() < self.pause_until

    def saw_429(self):
        with self.lock:
            self.c429 += 1
            hit = self.c429 >= PAUSE_AFTER_429
            if hit:
                self.c429 = 0
        return hit

    def saw_ok(self):
        with self.lock:
            self.c429 = 0


def retry_after(value, now=None):
    """Seconds from a Retry-After header (a number or an HTTP date), capped; None if absent or unreadable."""
    if not value:
        return None
    try:
        return max(0.0, min(float(value), RETRY_AFTER_MAX))
    except ValueError:
        pass
    try:
        t = email.utils.parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return None
    if t.tzinfo is None:
        t = t.replace(tzinfo=dt.timezone.utc)
    return max(0.0, min((t - (now or utcnow())).total_seconds(), RETRY_AFTER_MAX))


def parse_json(body):
    try:
        return json.loads(body.decode('utf-8'))
    except (UnicodeDecodeError, ValueError, AttributeError):
        return None


class Client:
    """GET with retries.  Returns (kind, status, data, detail): kind 'ok' (parsed JSON), 'notfound', 'updating' (FPL
    serves another page while the game is updating), or 'error' (no usable answer after the tries)."""

    def __init__(self, transport, gate, log, sleep=time.sleep, jitter=random.random):
        self.transport, self.gate, self.log, self.sleep, self.jitter = transport, gate, log, sleep, jitter
        self.backoffs = []                   # (seconds) for tests and the log

    def backoff(self, attempt, ra, stop):
        delay = ra if ra is not None else min(BACKOFF_MAX, BACKOFF_BASE * 2 ** attempt) * (0.75 + 0.5 * self.jitter())
        self.backoffs.append(round(delay, 3))
        end = self.gate.clock() + delay
        while True:
            if stop is not None and stop.is_set():
                raise Stopped()
            left = end - self.gate.clock()
            if left <= 0:
                return
            self.sleep(min(left, 1.0))

    def get(self, path, stop=None):
        why = ''
        for attempt in range(MAX_TRIES):
            self.gate.wait(stop)
            try:
                status, headers, body = self.transport(path)
            except Stopped:
                raise
            except Exception as e:
                why = f'{type(e).__name__}: {e}'
                self.backoff(attempt, None, stop)
                continue
            if status == 200:
                data = parse_json(body)
                if data is None:
                    return 'updating', status, None, 'not JSON'
                self.gate.saw_ok()
                return 'ok', status, data, None
            if status == 404:
                self.gate.saw_ok()
                return 'notfound', status, None, None
            if status == 503 and parse_json(body) is None:
                return 'updating', status, None, 'HTTP 503'
            if status in (429, 500, 502, 503, 504):
                why = f'HTTP {status}'
                if status == 429 and self.gate.saw_429():
                    if self.gate.pause(PAUSE_SECONDS):
                        self.log(f'{PAUSE_AFTER_429} answers 429 in a row: pausing {PAUSE_SECONDS / 60:.0f} minutes', 'WARN')
                self.backoff(attempt, retry_after(headers.get('retry-after')), stop)
                continue
            return 'error', status, None, f'HTTP {status}'
        return 'error', None, None, why


# ------------------------------------------------------------------ running a work list
class Limits:
    def __init__(self, max_requests=None, max_minutes=None, daily_budget=None):
        self.max_requests, self.max_minutes, self.daily_budget = max_requests, max_minutes, daily_budget


class Runner:
    """Feeds work items to at most `concurrency` workers; results are handled (written) in this thread only."""

    def __init__(self, client, gate, log, lock, stats, limits, concurrency=DEFAULT_CONCURRENCY, progress=PROGRESS_EVERY,
                 clock=time.monotonic):
        self.client, self.gate, self.log, self.lock, self.stats, self.limits = client, gate, log, lock, stats, limits
        self.concurrency, self.progress, self.clock = concurrency, progress, clock
        self.stop = threading.Event()
        self.stop_reason = None

    def should_stop(self, t0):
        L = self.limits
        if L.max_requests is not None and self.gate.requests >= L.max_requests:
            return f'--max-requests {L.max_requests} reached'
        if L.daily_budget is not None and self.stats.base_today + self.gate.requests >= L.daily_budget:
            return f'daily budget {L.daily_budget} reached'
        if L.max_minutes is not None and self.clock() - t0 >= L.max_minutes * 60:
            return f'--max-minutes {L.max_minutes:g} reached'
        return None

    def run(self, label, items, handle, total):
        """items: list of (path, payload); handle(payload, result) -> 'done' | 'retry' | 'error'.  Returns the count of
        items done in this run.  Stops cleanly at the limits; unfinished items stay in the store's work list."""
        work = collections.deque(items)
        t0 = self.clock()
        done = errors_in_row = 0
        next_progress = self.progress
        self.log(f'{label}: {len(work)} to fetch ({total} in all)')
        with cf.ThreadPoolExecutor(max_workers=self.concurrency) as ex:
            inflight = {}
            while True:
                reason = self.stop_reason or self.should_stop(t0)
                if reason and not self.stop.is_set():
                    self.stop_reason = reason
                    self.stop.set()
                while not self.stop.is_set() and work and len(inflight) < 2 * self.concurrency:
                    path, payload = work.popleft()
                    inflight[ex.submit(self.client.get, path, self.stop)] = (path, payload)
                if not inflight:
                    break
                finished, _ = cf.wait(list(inflight), timeout=1.0, return_when=cf.FIRST_COMPLETED)
                for fut in finished:
                    path, payload = inflight.pop(fut)
                    try:
                        res = fut.result()
                    except Stopped:
                        continue
                    verdict = handle(payload, res)
                    if verdict == 'done':
                        done += 1
                        errors_in_row = 0
                    elif verdict == 'retry':
                        work.append((path, payload))
                    else:
                        errors_in_row += 1
                        work.append((path, payload))
                        if errors_in_row >= ERROR_LIMIT and not self.stop.is_set():
                            self.stop_reason = f'{ERROR_LIMIT} failures in a row (last: {res[3]})'
                            self.stop.set()
                if self.gate.requests >= next_progress:
                    el = max(self.clock() - t0, 1e-9)
                    rate = done / el
                    left = len(work) + len(inflight)
                    eta = f'{left / rate / 3600:.1f} h' if rate > 0 else '?'
                    self.log(f'{label}: {done} done this run, {left} left, {self.gate.requests} requests, '
                             f'{self.gate.requests / el:.2f} req/s, ETA {eta}, pauses {self.gate.pauses}')
                    next_progress += self.progress
                    self.stats.save(label, self.gate.requests)
                self.lock.beat()
        el = self.clock() - t0
        self.log(f'{label}: {done} done in {el / 60:.1f} min, {self.gate.requests} requests'
                 + (f', stopped: {self.stop_reason}' if self.stop_reason else '') + (f', {len(work)} left' if work else ''))
        return done


# ------------------------------------------------------------------ game state
def state_from_bootstrap(b):
    evs = [e for e in b.get('events') or [] if isinstance(e, dict)]
    cur = next((e for e in evs if e.get('is_current')), None)
    nxt = next((e for e in evs if e.get('is_next')), None)
    return {'total_players': b.get('total_players'), 'deadlines': {str(e['id']): e.get('deadline_time') for e in evs},
            'current': cur['id'] if cur else None, 'current_finished': bool(cur and cur.get('finished')),
            'next': nxt['id'] if nxt else None, 'next_deadline': nxt.get('deadline_time') if nxt else None}


def state_from_snapshots(snapdir, need_total=False):
    """The gameweek state from the market collector's data (state.json, and its newest snapshot for total_players)."""
    st = read_json(os.path.join(snapdir, 'state.json'), {}) or {}
    if not st.get('deadlines'):
        return None
    out = {'deadlines': st['deadlines'], 'current': st.get('current_event'), 'next': st.get('next_event'),
           'next_deadline': st.get('next_deadline'), 'source': f'snapshots {st.get("last_snapshot_utc")}'}
    if need_total:
        rel = st.get('last_file')
        try:
            with gzip.open(os.path.join(snapdir, *rel.split('/')), 'rb') as fh:
                b = json.loads(fh.read().decode('utf-8'))
        except (OSError, ValueError, AttributeError, EOFError):
            return None
        out.update(state_from_bootstrap(b), source=f'snapshot {rel}')
    return out


def passed_gameweeks(state, now):
    out = []
    for k, v in (state.get('deadlines') or {}).items():
        t = parse_utc(v)
        if t is not None and t <= now:
            out.append(int(k))
    return sorted(out)


# ------------------------------------------------------------------ line formats
def history_line(e, h):
    cur = [[r.get(k) for k in HIST_CUR] for r in h.get('current') or [] if isinstance(r, dict)]
    past = [[r.get('season_name'), r.get('total_points'), r.get('rank')] for r in h.get('past') or [] if isinstance(r, dict)]
    chips = [[c.get('name'), c.get('event')] for c in h.get('chips') or [] if isinstance(c, dict)]
    return {'e': e, 'cur': cur, 'past': past, 'chips': chips}


def picks_line(e, d):
    eh = d.get('entry_history') or {}
    picks = [[p.get('element'), p.get('multiplier'), int(bool(p.get('is_captain'))), int(bool(p.get('is_vice_captain'))),
              p.get('position')] for p in d.get('picks') or [] if isinstance(p, dict)]
    return {'e': e, 'p': picks, 'chip': d.get('active_chip'), 'pts': eh.get('points'), 'rank': eh.get('overall_rank'),
            'bank': eh.get('bank'), 'value': eh.get('value'), 'tr': eh.get('event_transfers'),
            'cost': eh.get('event_transfers_cost')}


# ------------------------------------------------------------------ commands
class App:
    def __init__(self, args, transport=None, sleep=time.sleep, clock=time.monotonic, wall=utcnow, alive=pid_alive,
                 jitter=random.random):
        self.args = args
        self.store = Store(args.data)
        self.log = Log(self.store.log_path, args.verbose)
        self.wall = wall
        rps = min(max(args.rps, 0.1), MAX_RPS)
        if rps != args.rps:
            self.log(f'--rps {args.rps} out of range; using {rps}', 'WARN')
        self.stats = Stats(self.store.stats_path)
        self.limits = Limits(args.max_requests, args.max_minutes, args.daily_budget)
        caps = [x for x in (args.max_requests, None if args.daily_budget is None else
                            max(args.daily_budget - self.stats.base_today, 0)) if x is not None]
        self.gate = Gate(rps, clock=clock, sleep=sleep, limit=min(caps) if caps else None)
        self.client = Client(transport or Transport(), self.gate, self.log, sleep=sleep, jitter=jitter)
        self.lock = Lock(self.store.lock_path, alive=alive)
        self.runner = Runner(self.client, self.gate, self.log, self.lock, self.stats, self.limits,
                             concurrency=min(max(args.concurrency, 1), MAX_CONCURRENCY), progress=args.progress, clock=clock)

    # -------------------------------------------------- shared
    def one(self, path):
        """A single request outside the worker pool (still rate-limited and retried)."""
        return self.client.get(path, self.runner.stop)

    def game_state(self, need_total=False):
        if self.args.snapshots:
            st = state_from_snapshots(self.args.snapshots, need_total)
            if st:
                return st
            self.log(f'no usable market snapshots in {self.args.snapshots}; asking FPL', 'WARN')
        kind, status, data, detail = self.one('bootstrap-static/')
        if kind != 'ok' or not isinstance(data, dict) or not data.get('events'):
            return {'error': kind, 'detail': detail or f'HTTP {status}'}
        return dict(state_from_bootstrap(data), source='bootstrap-static')

    def need_panel(self):
        p = self.store.panel()
        if not p or not p.get('entries'):
            print('panel.py: no panel yet: run "panel.py select" first', file=sys.stderr)
            return None
        return p

    def finish(self, command, extra=None):
        self.stats.save(command, self.gate.requests, extra)

    # -------------------------------------------------- select
    def cmd_select(self):
        st = self.store
        if st.panel():
            print(f'panel.py: a panel exists already ({st.panel_path}); it is fixed and is not selected again')
            return 0
        if not self.lock.acquire(self.log):
            self.log('another run holds the lock; not running')
            return 0
        pages = {}
        for obj in read_lines(st.select_part):
            if isinstance(obj.get('page'), int):
                pages[obj['page']] = obj
        meta = pages.get(0)
        if meta is None:
            gs = self.game_state(need_total=self.args.cutoff is None)
            if 'error' in gs:
                self.log(f'select: no gameweek state ({gs["error"]}: {gs["detail"]})', 'ERROR')
                return 0 if gs['error'] == 'updating' else 1
            total = gs.get('total_players')
            cutoff = self.args.cutoff or math.ceil(SHARE * total)
            meta = {'page': 0, 'cutoff': cutoff, 'total_players': total, 'gameweek_state': {k: gs.get(k) for k in (
                'current', 'current_finished', 'next', 'next_deadline')}, 'state_source': gs.get('source'),
                'started_utc': iso(self.wall()), 'league': OVERALL_LEAGUE}
            app = Appender(st.select_part)
            app.write(meta)
            app.close()
        cutoff = meta['cutoff']
        out = Appender(st.select_part)
        league_info = {}

        def handle(page, res):
            kind, status, data, detail = res
            if kind == 'updating':
                if self.gate.pause(PAUSE_SECONDS):
                    self.log(f'game updating ({detail}): pausing {PAUSE_SECONDS / 60:.0f} minutes', 'WARN')
                return 'retry'
            if kind != 'ok' or not isinstance(data, dict):
                self.log(f'select: page {page}: {kind} {detail or status}', 'ERROR')
                return 'error'
            lg = data.get('league') or {}
            league_info.update(id=lg.get('id'), name=lg.get('name'), standings_updated=data.get('last_updated_data'))
            s = data.get('standings') or {}
            rows = [[r.get('entry'), r.get('rank'), r.get('total')] for r in s.get('results') or [] if isinstance(r, dict)]
            out.write({'page': page, 'has_next': bool(s.get('has_next')), 'rows': rows, 'utc': iso(self.wall())})
            pages[page] = {'page': page, 'has_next': bool(s.get('has_next')), 'rows': rows}
            return 'done'

        try:
            while True:
                last = max((p for p in pages if p > 0), default=0)
                want = max(math.ceil(cutoff / PAGE_SIZE), 1)
                if last >= want:
                    lp = pages[last]
                    ranks = [r[1] for r in lp['rows'] if isinstance(r[1], int)]
                    if lp['has_next'] and ranks and max(ranks) <= cutoff:
                        want = last + 1                      # ties at the cut-off spill onto the next page
                missing = [p for p in range(1, want + 1) if p not in pages]
                if not missing:
                    break
                self.runner.run('select', [(f'leagues-classic/{OVERALL_LEAGUE}/standings/?page_standings={p}', p)
                                           for p in missing], handle, want)
                if self.runner.stop_reason:
                    out.close()
                    self.finish('select')
                    return 0 if 'failures in a row' not in self.runner.stop_reason else 1
            out.close()
            rows = {}
            for p in sorted(x for x in pages if x > 0):
                for e, rank, total in pages[p]['rows']:
                    if isinstance(e, int) and isinstance(rank, int) and rank <= cutoff and e not in rows:
                        rows[e] = [e, rank, total]
            entries = sorted(rows.values(), key=lambda r: (r[1], r[0]))
            panel = {'version': 1, 'league': OVERALL_LEAGUE, 'league_name': league_info.get('name'),
                     'cutoff': cutoff, 'share': SHARE, 'total_players': meta['total_players'],
                     'selected_utc': iso(self.wall()), 'selection_started_utc': meta['started_utc'],
                     'standings_updated': league_info.get('standings_updated'), 'gameweek_state': meta['gameweek_state'],
                     'state_source': meta.get('state_source'), 'pages': max(pages), 'size': len(entries),
                     'entries_format': ['entry', 'rank', 'total'], 'entries': entries,
                     'formats': {'histories': {'cur': list(HIST_CUR), 'past': ['season', 'total_points', 'rank'],
                                               'chips': ['name', 'event']},
                                 'picks': {'p': ['element', 'multiplier', 'is_captain', 'is_vice', 'position'],
                                           'fields': {'chip': 'active_chip', 'pts': 'points', 'rank': 'overall_rank',
                                                      'bank': 'bank', 'value': 'value', 'tr': 'event_transfers',
                                                      'cost': 'event_transfers_cost'}}}}
            write_json_atomic(st.panel_path, panel, indent=None)
            os.unlink(st.select_part)
            self.log(f'select: panel of {len(entries)} entries (rank <= {cutoff} of {meta["total_players"]}), '
                     f'{max(pages)} pages, league {league_info.get("id")} "{league_info.get("name")}"')
            self.finish('select', {'last_select_utc': iso(self.wall())})
            return 0
        finally:
            out.close()
            self.lock.release()

    # -------------------------------------------------- histories
    def cmd_histories(self):
        p = self.need_panel()
        if not p:
            return 1
        st = self.store
        ids = [r[0] for r in p['entries']]
        done = st.done_ids(st.hist_gz, st.hist_part)
        todo = [e for e in ids if e not in done]
        if not todo:
            if os.path.exists(st.hist_part):
                st.finalize(st.hist_gz, st.hist_part, self.log)
            if self.args.verbose:
                print('histories: complete')
            return 0
        if not self.lock.acquire(self.log):
            self.log('another run holds the lock; not running')
            return 0
        out = Appender(st.hist_part)
        try:
            def handle(e, res):
                kind, status, data, detail = res
                if kind == 'ok' and isinstance(data, dict):
                    out.write(history_line(e, data))
                    return 'done'
                if kind == 'notfound':
                    out.write({'e': e, 'none': 404})
                    return 'done'
                if kind == 'updating':
                    if self.gate.pause(PAUSE_SECONDS):
                        self.log(f'game updating ({detail}): pausing {PAUSE_SECONDS / 60:.0f} minutes', 'WARN')
                    return 'retry'
                return 'error'
            self.runner.run('histories', [(f'entry/{e}/history/', e) for e in todo], handle, len(ids))
            out.close()
            if len(st.done_ids(None, st.hist_part) | done) >= len(ids):
                st.finalize(st.hist_gz, st.hist_part, self.log)
            self.finish('histories')
            return 1 if self.runner.stop_reason and 'failures in a row' in self.runner.stop_reason else 0
        finally:
            out.close()
            self.lock.release()

    # -------------------------------------------------- picks (backfill and update)
    def fetch_picks(self, label, gameweeks, panel):
        st = self.store
        ids = [r[0] for r in panel['entries']]
        done = {g: st.done_ids(st.gw_gz(g), st.gw_part(g)) for g in gameweeks}
        squads = {g: any('p' in o for o in st.entries_done(st.gw_gz(g), st.gw_part(g)).values()) for g in gameweeks}
        for g in gameweeks:
            if len(done[g]) >= len(ids) and os.path.exists(st.gw_part(g)):
                st.finalize(st.gw_gz(g), st.gw_part(g), self.log)
        items = [(f'entry/{e}/event/{g}/picks/', (g, e)) for g in gameweeks for e in ids if e not in done[g]]
        if not items:
            return 0
        if not self.lock.acquire(self.log):
            self.log('another run holds the lock; not running')
            return 0
        outs = {g: Appender(st.gw_part(g)) for g in gameweeks}
        not_ready = collections.Counter()
        try:
            def handle(payload, res):
                g, e = payload
                kind, status, data, detail = res
                if kind == 'ok' and isinstance(data, dict) and isinstance(data.get('picks'), list):
                    outs[g].write(picks_line(e, data))
                    squads[g] = True
                    done[g].add(e)
                    return 'done'
                if kind == 'notfound' or (kind == 'ok' and isinstance(data, dict)):
                    if squads[g]:
                        outs[g].write({'e': e, 'none': 404})
                        done[g].add(e)
                        return 'done'
                    not_ready[g] += 1                    # no squad of this gameweek yet: not published?
                    if not_ready[g] >= NOT_READY_LIMIT:
                        not_ready[g] = 0
                        if self.gate.pause(PAUSE_SECONDS):
                            self.log(f'GW{g}: {NOT_READY_LIMIT} entries without picks and none with: not published yet? '
                                     f'pausing {PAUSE_SECONDS / 60:.0f} minutes', 'WARN')
                    return 'retry'
                if kind == 'updating':
                    if self.gate.pause(PAUSE_SECONDS):
                        self.log(f'game updating ({detail}): pausing {PAUSE_SECONDS / 60:.0f} minutes', 'WARN')
                    return 'retry'
                return 'error'
            self.runner.run(label, items, handle, len(ids) * len(gameweeks))
        finally:
            for a in outs.values():
                a.close()
            self.lock.release()
        for g in gameweeks:
            if len(done[g]) >= len(ids) and os.path.exists(st.gw_part(g)):
                st.finalize(st.gw_gz(g), st.gw_part(g), self.log)
        return 1 if self.runner.stop_reason and 'failures in a row' in self.runner.stop_reason else 0

    def cmd_backfill(self):
        p = self.need_panel()
        if not p:
            return 1
        if self.args.gameweeks:
            gws = sorted({int(x) for x in self.args.gameweeks.split(',') if x.strip()}, reverse=True)
        else:
            gs = self.game_state()
            if 'error' in gs:
                self.log(f'backfill: no gameweek state ({gs["error"]}: {gs["detail"]})', 'ERROR')
                return 0 if gs['error'] == 'updating' else 1
            gws = sorted(passed_gameweeks(gs, self.wall()), reverse=True)     # newest first
        code = self.fetch_picks('backfill', gws, p)
        self.finish('backfill', {'last_backfill_utc': iso(self.wall())})
        return code

    def cmd_update(self):
        p = self.need_panel()
        if not p:
            return 1
        sel = (p.get('gameweek_state') or {}).get('current') or 1
        st = self.store
        if self.args.snapshots:
            gs = state_from_snapshots(self.args.snapshots)
            newest = max(passed_gameweeks(gs, self.wall()), default=None) if gs else None
        else:
            gs, newest = None, None
        if newest is None:
            kind, status, data, detail = self.one('event-status/')
            if kind == 'updating':
                self.log('update: the game is updating; trying again later')
                self.finish('update')
                return 0
            if kind != 'ok' or not isinstance(data, dict):
                self.log(f'update: event-status: {kind} {detail or status}', 'ERROR')
                self.finish('update')
                return 1
            evs = [s.get('event') for s in data.get('status') or [] if isinstance(s, dict) and isinstance(s.get('event'), int)]
            newest = max(evs, default=None)
        if newest is None:
            return 0
        ids = [r[0] for r in p['entries']]
        todo = [g for g in range(newest, sel - 1, -1)
                if not os.path.exists(st.gw_gz(g)) and len(st.done_ids(st.gw_gz(g), st.gw_part(g))) < len(ids)]
        if not todo:
            if self.args.verbose:
                print(f'update: up to date (GW{newest})')
            self.finish('update')
            return 0
        code = self.fetch_picks('update', todo, p)
        self.finish('update', {'last_update_utc': iso(self.wall())})
        return code

    # -------------------------------------------------- aggregate
    def cmd_aggregate(self):
        p = self.need_panel()
        if not p:
            return 1
        out = aggregate(self.store, p, self.wall())
        write_json_atomic(self.store.agg_path, out)
        size = os.path.getsize(self.store.agg_path)
        self.log(f'aggregate: {self.store.rel(self.store.agg_path)} written ({size} bytes, {len(out["gameweeks"])} gameweeks)')
        if self.args.verbose:
            print(f'{self.store.agg_path}: {size} bytes')
        return 0

    # -------------------------------------------------- status and verify
    def cmd_status(self):
        st = self.store
        p = st.panel()
        print(f'FPL elite panel, data in {st.root}')
        if not p:
            pages = sum(1 for o in read_lines(st.select_part) if o.get('page', 0) > 0)
            print(f'panel: not selected yet' + (f' ({pages} standings pages stored)' if pages else ''))
        else:
            print(f'panel: {p["size"]} entries (rank <= {p["cutoff"]} of {p["total_players"]} managers), selected '
                  f'{p["selected_utc"]}, GW{(p.get("gameweek_state") or {}).get("current")} current then')
            n = len(p['entries'])
            hd = len(st.done_ids(st.hist_gz, st.hist_part))
            print(f'histories: {hd} of {n}' + (' (complete)' if os.path.exists(st.hist_gz) else ''))
            gws = st.gameweeks_stored()
            if gws:
                parts = []
                for g in gws:
                    if os.path.exists(st.gw_gz(g)):
                        parts.append(f'GW{g} complete')
                    else:
                        parts.append(f'GW{g} {len(st.done_ids(None, st.gw_part(g)))}/{n}')
                print('picks: ' + ', '.join(parts))
            else:
                print('picks: none yet')
        s = read_json(st.stats_path, {}) or {}
        print(f'requests: {s.get("daily", {}).get(utcnow().strftime("%Y-%m-%d"), 0)} today, {s.get("total", 0)} in total '
              f'{s.get("by_command", {})}')
        for k in ('last_select_utc', 'last_backfill_utc', 'last_update_utc'):
            if s.get(k):
                print(f'{k}: {s[k]}')
        lk = read_json(st.lock_path)
        if lk:
            print(f'lock: held by pid {lk.get("pid")} since {lk.get("started_utc")}')
        if os.path.exists(st.agg_path):
            print(f'aggregate: {st.agg_path} ({os.path.getsize(st.agg_path)} bytes)')
        total = sum(os.path.getsize(os.path.join(d, f)) for d, _, fs in os.walk(st.root) for f in fs) if os.path.isdir(st.root) else 0
        print(f'disk used: {total / 1e6:.1f} MB')
        return 0

    def cmd_verify(self):
        st = self.store
        problems = []
        p = st.panel()
        ids = set()
        if p:
            ids = {r[0] for r in p['entries']}
            if len(ids) != len(p['entries']) or p.get('size') != len(ids):
                problems.append('panel.json: duplicate entries or wrong size')
        man = read_json(st.manifest_path, {}) or {}
        for rel, m in sorted(man.items()):
            path = os.path.join(st.root, *rel.split('/'))
            try:
                with open(path, 'rb') as fh:
                    blob = fh.read()
            except FileNotFoundError:
                problems.append(f'missing: {rel}')
                continue
            if hashlib.sha256(blob).hexdigest() != m.get('sha256'):
                problems.append(f'sha256 differs: {rel}')
                continue
            try:
                lines = gzip.decompress(blob).decode('utf-8').splitlines()
                objs = [json.loads(x) for x in lines]
            except (OSError, EOFError, ValueError, UnicodeDecodeError):
                problems.append(f'unreadable: {rel}')
                continue
            es = [o.get('e') for o in objs]
            if len(objs) != m.get('lines') or len(set(es)) != len(es):
                problems.append(f'{rel}: {len(objs)} lines, {len(set(es))} entries, manifest says {m.get("lines")}')
            if ids and set(es) != ids:
                problems.append(f'{rel}: entries differ from the panel ({len(set(es) - ids)} extra, {len(ids - set(es))} missing)')
            for o in objs:
                if 'p' in o and (not isinstance(o['p'], list) or not all(isinstance(x, list) and len(x) == 5 for x in o['p'])):
                    problems.append(f'{rel}: entry {o.get("e")} has a malformed squad')
                    break
        for f in [st.hist_part] + [st.gw_part(g) for g in st.gameweeks_stored()]:
            if os.path.exists(f):
                n = sum(1 for _ in read_lines(f))
                extra = {o['e'] for o in read_lines(f)} - ids if ids else set()
                if extra:
                    problems.append(f'{st.rel(f)}: {len(extra)} entries not in the panel')
                print(f'in progress: {st.rel(f)} ({n} lines)')
        for x in problems:
            print(x)
        print(f'verified {len(man)} completed file(s)' + (f'; {len(problems)} problem(s)' if problems else '; all good'))
        return 0 if not problems else 1


# ------------------------------------------------------------------ the aggregate
def aggregate(store, panel, now):
    """The elite aggregate (see the README): per gameweek, tier and element, holders, starters, captains and moves."""
    rank_at_sel = {r[0]: r[1] for r in panel['entries']}
    members = set(rank_at_sel)
    hist = {o['e']: o for o in read_lines(store.hist_gz) if o.get('e') in members}
    hist.update({o['e']: o for o in read_lines(store.hist_part) if o.get('e') in members and o['e'] not in hist})
    tiers = {'all': members}
    defs = {'all': f'every panel entry: the top {panel["cutoff"]} of {panel["total_players"]} managers overall when the '
                   f'panel was selected ({panel["selected_utc"]})'}
    for name, n in TOP_TIERS:
        tiers[name] = {e for e, r in rank_at_sel.items() if r <= n}
        defs[name] = f'panel entries ranked {n:,} or better overall when the panel was selected'
    for name, cut, k in PROVEN:
        tiers[name] = {e for e, h in hist.items()
                       if sum(1 for s in h.get('past') or [] if isinstance(s[2], int) and s[2] <= cut) >= k}
        defs[name] = f'panel entries with at least {k} previous season(s) finishing in the top {cut:,} (history "past")'
    prev_rank = {}                       # (e, g) -> overall rank after gameweek g, from the histories
    for e, h in hist.items():
        for row in h.get('cur') or []:
            if isinstance(row[0], int) and isinstance(row[4], int):
                prev_rank[(e, row[0])] = row[4]
    prev_defs = {name: f'panel entries ranked {n:,} or better overall after gameweek g-1 (their history), so a week can be '
                       f'read with the ranking known before its moves; only among panel members'
                 for name, n in PREV_TIERS}
    last_seen, last_nonfh = {}, {}
    gameweeks, coverage = {}, {}
    crossing = {t: {} for t in list(tiers) + [n for n, _ in PREV_TIERS]}
    ids_n = len(members)
    for g in store.gameweeks_stored():
        lines = store.entries_done(store.gw_gz(g), store.gw_part(g))
        squads = {e: o for e, o in lines.items() if 'p' in o and e in members}
        coverage[str(g)] = {'squads': len(squads), 'no_squad': sum(1 for o in lines.values() if 'none' in o),
                            'missing': ids_n - len([e for e in lines if e in members]),
                            'complete': os.path.exists(store.gw_gz(g))}
        moves = {}
        for e, o in squads.items():
            S = {x[0] for x in o['p']}
            chip = o.get('chip')
            if last_seen.get(e) == g - 1 and e in last_nonfh:
                P = last_nonfh[e]
                moves[e] = (S - P, P - S, chip in CHIP_WEEKS)
            last_seen[e] = g
            if chip != 'freehit':
                last_nonfh[e] = S
        tier_sets = dict(tiers)
        for name, n in PREV_TIERS:
            if g > 1 and any((e, g - 1) in prev_rank for e in members):
                tier_sets[name] = {e for e in members if prev_rank.get((e, g - 1), 10 ** 9) <= n}
        gw_out = {}
        for tname, tset in tier_sets.items():
            el = collections.defaultdict(lambda: [0] * len(COLUMNS))
            sq = [e for e in squads if e in tset]
            chips = collections.Counter(squads[e].get('chip') for e in sq if squads[e].get('chip'))
            for e in sq:
                for elem, mult, capt, vice, pos in squads[e]['p']:
                    c = el[elem]
                    c[0] += 1
                    if isinstance(pos, int) and pos <= 11:
                        c[1] += 1
                    if capt:
                        c[2] += 1
            comp = [e for e in sq if e in moves]
            comp_x = [e for e in comp if not moves[e][2]]
            for e in comp:
                ins, outs, chipweek = moves[e]
                for elem in ins:
                    el[elem][3] += 1
                    if not chipweek:
                        el[elem][5] += 1
                for elem in outs:
                    el[elem][4] += 1
                    if not chipweek:
                        el[elem][6] += 1
            n_sq = len(sq)
            for elem, c in el.items():
                share = 100.0 * c[0] / n_sq if n_sq else 0.0
                for thr in CROSSINGS:
                    if share >= thr:
                        crossing[tname].setdefault(str(elem), {}).setdefault(str(thr), g)
            gw_out[tname] = {'members': len(tset), 'squads': n_sq, 'compared': len(comp), 'compared_x': len(comp_x),
                             'chips': dict(chips), 'el': {str(k): v for k, v in sorted(el.items())}}
        gameweeks[str(g)] = gw_out
    s = read_json(store.stats_path, {}) or {}
    return {
        'version': 1, 'generated_utc': iso(now),
        'note': ('Panel membership was fixed when the panel was selected (the top 0.1% overall at that moment) and is '
                 'not re-ranked afterwards: figures for gameweeks before the selection carry hindsight, because these '
                 'managers were chosen for where they stood at selection. The proven tiers use previous seasons only; '
                 'the *_prev tiers rank panel members by their overall rank after gameweek g-1, but only among panel '
                 'members (managers who fell out before the selection are not in the panel).'),
        'columns': list(COLUMNS),
        'columns_note': ('hold = squads with him; start = in the starting XI (positions 1-11); capt = captain; in/out = '
                         'moves into/out of the squad against the previous squad (after a Free Hit week: against the last '
                         'squad before the Free Hit, which the squad reverts to); in_x/out_x = the same excluding managers '
                         'who played Free Hit or Wildcard that week. Shares: hold/start/capt divided by squads, in/out by '
                         'compared, in_x/out_x by compared_x (all per tier and gameweek).'),
        'panel': {'size': len(members), 'league': panel.get('league'), 'cutoff': panel.get('cutoff'),
                  'total_players_at_selection': panel.get('total_players'), 'selected_utc': panel.get('selected_utc'),
                  'selection_gameweek': (panel.get('gameweek_state') or {}).get('current'),
                  'histories': len(hist), 'coverage': coverage,
                  'last_update_utc': s.get('last_update_utc') or s.get('last_backfill_utc'),
                  'requests': {'total': s.get('total', 0), 'by_command': s.get('by_command', {})}},
        'tiers': {t: {'definition': defs[t], 'members': len(tiers[t])} for t in tiers},
        'prev_tiers': {t: {'definition': prev_defs[t]} for t, _ in PREV_TIERS},
        'gameweeks': gameweeks,
        'first_crossing': {'thresholds_percent': list(CROSSINGS), 'by_tier': crossing},
    }


# ------------------------------------------------------------------ main
def build_parser():
    ap = argparse.ArgumentParser(description='Track the top 0.1% of FPL managers (public endpoints, ids only).')
    ap.add_argument('--data', default=os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data'),
                    help='data directory (default: data/ next to this script; the panel lives in DIR/panel/)')
    ap.add_argument('--rps', type=float, default=DEFAULT_RPS, help=f'requests per second (default {DEFAULT_RPS:g}, at most {MAX_RPS:g})')
    ap.add_argument('--concurrency', type=int, default=DEFAULT_CONCURRENCY, help=f'connections (at most {MAX_CONCURRENCY})')
    ap.add_argument('--max-requests', type=int, help='stop cleanly after this many requests')
    ap.add_argument('--max-minutes', type=float, help='stop cleanly after this many minutes')
    ap.add_argument('--daily-budget', type=int, help='stop cleanly when today\'s requests (UTC) reach this')
    ap.add_argument('--progress', type=int, default=PROGRESS_EVERY, help='log a progress line every N requests')
    ap.add_argument('--snapshots', help="the market collector's data directory: gameweek state without a request")
    ap.add_argument('--verbose', action='store_true')
    sub = ap.add_subparsers(dest='command', required=True)
    s = sub.add_parser('select', help='build the panel once')
    s.add_argument('--cutoff', type=int, help='take this many ranks instead of 0.1%% of all managers (testing)')
    sub.add_parser('histories', help="each panel entry's history once")
    b = sub.add_parser('backfill', help='picks for every passed gameweek')
    b.add_argument('--gameweeks', help='only these gameweeks, e.g. 1,2,3')
    sub.add_parser('update', help='picks for the newest passed gameweeks not complete yet (cron)')
    sub.add_parser('aggregate', help='write data/panel/agg/elite.json')
    sub.add_parser('status', help='a short summary')
    sub.add_parser('verify', help='check the stored files')
    return ap


def main(argv=None, **inject):
    args = build_parser().parse_args(argv)
    app = App(args, **inject)
    try:
        return getattr(app, 'cmd_' + args.command)()
    except KeyboardInterrupt:
        app.log('interrupted; work stored so far is kept', 'WARN')
        return 0
    except Exception as e:
        app.log('unexpected error: ' + ''.join(traceback.format_exception(type(e), e, e.__traceback__)).strip()
                .replace('\n', ' | '), 'ERROR')
        print(f'panel.py: {type(e).__name__}: {e}', file=sys.stderr)
        return 1
    finally:
        app.lock.release()


if __name__ == '__main__':
    sys.exit(main())

"""Polite client for the public Fantasy Premier League API with an on-disk cache.

* At most ``max_concurrency`` (<= 6) requests in flight and a small gap between request starts.
* Retries with exponential backoff on timeouts, connection errors, 429 and 5xx (honours Retry-After).
* Every answer is checked for the shape the engine relies on BEFORE it is cached (``shape_problem``); a malformed
  200 answer is retried like a network error and never stored.
* Answers are cached keyed by URL in ``cache_dir`` (the season's cache; bootstrap-static goes to a season-neutral
  directory given per call).  A caller states how fresh a cached copy must be:
    max_age=None  -> any cached copy is good (immutable data such as squads of a past deadline)
    max_age=600   -> good for ten minutes
    state='...'   -> good only while the game's gameweek state is unchanged (see engine.gameweek_state)
  404 answers are cached too where 404 is a real answer (a manager without a squad that week stays without one).
  A cache entry that cannot be read or has the wrong shape is deleted and fetched again.
* Generic User-Agent, system CA store, gzip.
* ``cancel()`` stops all work promptly: queued requests are dropped and backoff sleeps are interrupted.
"""
import gzip
import http.client
import json
import os
import random
import re
import socket
import ssl
import tempfile
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed

from config import cache_path

BASE = 'https://fantasy.premierleague.com/api/'
USER_AGENT = 'fpl-ladder-local/1.0 (personal dashboard; python-urllib)'
RETRY_STATUS = {429, 500, 502, 503, 504, 520, 522, 524}
_IN_FLIGHT = threading.BoundedSemaphore(6)     # all clients in this process together: at most 6 requests at a time
NO_404 = ('bootstrap-static/', 'fixtures/')          # for these a 404 is an outage, not an answer
_ES = re.compile(r'^element-summary/\d+/$')
_EH = re.compile(r'^entry/\d+/history/$')
_EP = re.compile(r'^entry/\d+/event/\d+/picks/$')
_EN = re.compile(r'^entry/\d+/$')


class Cancelled(Exception):
    """The refresh was cancelled."""


class ApiError(Exception):
    """The API could not be reached or answered with something unusable."""


class NotCached(Exception):
    """Cache-only mode and no usable cached copy."""


def shape_problem(path, body):
    """None if a 200 answer for this API path has the shape the engine relies on, else a short description."""
    if path == 'bootstrap-static/':
        if not isinstance(body, dict):
            return 'bootstrap-static is not an object'
        for k in ('events', 'elements', 'teams', 'element_types'):
            if not isinstance(body.get(k), list) or not body[k]:
                return f"bootstrap-static has no '{k}' list"
        return None
    if path == 'fixtures/':
        return None if isinstance(body, list) and body else 'fixtures is not a non-empty list'
    if _ES.match(path):
        return None if isinstance(body, dict) and isinstance(body.get('history'), list) else "element-summary has no 'history' list"
    if _EH.match(path):
        return None if isinstance(body, dict) and isinstance(body.get('current'), list) else "entry history has no 'current' list"
    if _EP.match(path):
        return None if isinstance(body, dict) and isinstance(body.get('picks'), list) else "picks answer has no 'picks' list"
    if _EN.match(path):
        return None if isinstance(body, dict) and isinstance(body.get('id'), int) else 'team summary has no id'
    return None if isinstance(body, (dict, list)) else 'answer is neither an object nor a list'


class FplClient:
    def __init__(self, cache_dir, max_concurrency=6, timeout=25, min_interval=0.05, attempts=5,
                 cache_only=False, allow_stale=False, cancel_event=None, opener=None):
        self.cache_dir = cache_dir            # the season's cache; may be set once the season is known
        self.max_concurrency = max(1, min(6, int(max_concurrency)))
        self.timeout = timeout
        self.min_interval = min_interval
        self.attempts = attempts
        self.cache_only = cache_only          # never touch the network
        self.allow_stale = allow_stale        # in cache_only mode, accept cached copies whatever their age
        self.cancel_event = cancel_event or threading.Event()
        self._sem = threading.BoundedSemaphore(self.max_concurrency)
        self._pace = threading.Lock()
        self._next_start = 0.0
        self._lock = threading.Lock()
        self.stats = {'network': 0, 'cache_hits': 0, 'retries': 0, 'not_found': 0, 'bytes': 0, 'malformed': 0, 'healed': 0}
        self._ctx = ssl.create_default_context()      # system CA store
        self._opener = opener or urllib.request.build_opener(urllib.request.HTTPSHandler(context=self._ctx))

    # ---------------------------------------------------------------- cache
    def _cache_path(self, url, cache_dir=None):
        d = cache_dir or self.cache_dir
        if not d:
            raise RuntimeError('no cache directory set (the season is not known yet)')
        return cache_path(d, url)

    def cached(self, path, cache_dir=None):
        """The cache entry for an API path (dict with fetched_at, status, state, body) or None.
        An entry that cannot be read or has the wrong shape is deleted, so the next request fetches it again."""
        p = self._cache_path(BASE + path, cache_dir)
        try:
            with open(p, encoding='utf-8') as fh:
                ent = json.load(fh)
        except FileNotFoundError:
            return None
        except (OSError, ValueError):
            ent = None
        ok = (isinstance(ent, dict) and isinstance(ent.get('fetched_at'), (int, float)) and
              (ent.get('status') == 200 and shape_problem(path, ent.get('body')) is None or
               ent.get('status') == 404 and path not in NO_404))
        if ok:
            return ent
        try:
            os.unlink(p)
            with self._lock:
                self.stats['healed'] += 1
        except OSError:
            pass
        return None

    def _store(self, url, status, body, state, cache_dir=None):
        p = self._cache_path(url, cache_dir)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        ent = {'url': url, 'fetched_at': time.time(), 'status': status, 'state': state, 'body': body}
        fd, tmp = tempfile.mkstemp(prefix='.tmp-', dir=os.path.dirname(p))
        try:
            with os.fdopen(fd, 'w', encoding='utf-8') as fh:
                json.dump(ent, fh, separators=(',', ':'))
            os.replace(tmp, p)
        except BaseException:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise

    @staticmethod
    def _fresh(ent, max_age, state):
        if ent is None:
            return False
        if state is not None and ent.get('state') != state:
            return False
        if max_age is not None and time.time() - ent.get('fetched_at', 0) > max_age:
            return False
        return True

    # ---------------------------------------------------------------- network
    def cancel(self):
        self.cancel_event.set()

    def _check_cancel(self):
        if self.cancel_event.is_set():
            raise Cancelled('cancelled')

    def _wait_turn(self):
        with self._pace:
            now = time.monotonic()
            start = max(now, self._next_start)
            self._next_start = start + self.min_interval
        delay = start - time.monotonic()
        if delay > 0:
            self._sleep(delay)

    def _sleep(self, delay, abort=None):
        """Sleep, but wake up (and raise Cancelled) as soon as the client or this batch is cancelled."""
        end = time.monotonic() + delay
        while True:
            left = end - time.monotonic()
            if left <= 0:
                return
            if self.cancel_event.wait(min(0.25, left)) or (abort is not None and abort.is_set()):
                raise Cancelled('cancelled')

    def _fetch(self, url, abort=None, attempts=None):
        """(status, parsed JSON or None for 404). A malformed answer counts as a failed attempt.
        Raises ApiError after the retries are spent."""
        path = url[len(BASE):] if url.startswith(BASE) else url
        last = 'no attempt made'
        attempts = attempts or self.attempts
        for attempt in range(attempts):
            self._check_cancel()
            if abort is not None and abort.is_set():
                raise Cancelled('batch aborted')
            retry_after = None
            with self._sem, _IN_FLIGHT:
                self._wait_turn()
                req = urllib.request.Request(url, headers={'User-Agent': USER_AGENT, 'Accept': 'application/json',
                                                           'Accept-Encoding': 'gzip'})
                try:
                    with self._opener.open(req, timeout=self.timeout) as resp:
                        raw = resp.read()
                        if resp.headers.get('Content-Encoding', '').lower() == 'gzip':
                            raw = gzip.decompress(raw)
                    with self._lock:
                        self.stats['network'] += 1
                        self.stats['bytes'] += len(raw)
                    try:
                        body = json.loads(raw)
                    except ValueError:
                        # FPL serves an HTML page ("The game is being updated") during gameweek updates
                        body, problem = None, 'the answer is not JSON (the game may be updating)'
                    else:
                        problem = shape_problem(path, body)
                    if problem is None:
                        return 200, body
                    last = f'unexpected answer: {problem}'
                    with self._lock:
                        self.stats['malformed'] += 1
                except urllib.error.HTTPError as ex:
                    with self._lock:
                        self.stats['network'] += 1
                    if ex.code == 404 and path not in NO_404:
                        with self._lock:
                            self.stats['not_found'] += 1
                        return 404, None
                    if ex.code not in RETRY_STATUS:
                        raise ApiError(f'HTTP {ex.code} from {url}') from None
                    last = f'HTTP {ex.code}' + (' (the game is being updated)' if ex.code == 503 else '')
                    ra = ex.headers.get('Retry-After') if ex.headers else None
                    if ra and ra.strip().isdigit():
                        retry_after = min(60, int(ra.strip()))
                except (urllib.error.URLError, socket.timeout, TimeoutError, ConnectionError,
                        http.client.HTTPException, ssl.SSLError, OSError, EOFError) as ex:
                    reason = getattr(ex, 'reason', ex)
                    last = f'{type(ex).__name__}: {reason}'
            if attempt + 1 < attempts:
                with self._lock:
                    self.stats['retries'] += 1
                delay = retry_after if retry_after is not None else min(30.0, 1.5 * 2 ** attempt) + random.random()
                self._sleep(delay, abort)
        raise ApiError(f'could not fetch {url}: {last}')

    # ---------------------------------------------------------------- public
    def get(self, path, max_age=None, state=None, attempts=None, cache_dir=None):
        """JSON for an API path such as 'bootstrap-static/'; None if the API answered 404.
        attempts overrides the retry count (the first request of a refresh uses fewer, so offline fails fast);
        cache_dir overrides the cache directory (bootstrap-static lives outside the season caches)."""
        url = BASE + path
        ent = self.cached(path, cache_dir)
        if self._fresh(ent, max_age, state) or (self.cache_only and self.allow_stale and ent is not None):
            with self._lock:
                self.stats['cache_hits'] += 1
            return ent['body'] if ent['status'] == 200 else None
        if self.cache_only:
            raise NotCached(path)
        status, body = self._fetch(url, attempts=attempts)
        self._store(url, status, body, state, cache_dir)
        return body

    def get_many(self, paths, max_age=None, state=None, progress=None):
        """{path: JSON or None}. Cached paths are answered first; the rest go out max_concurrency at a time.
        progress(done, total) is called as answers arrive. Raises the first ApiError/Cancelled."""
        paths = list(dict.fromkeys(paths))
        out, todo = {}, []
        for p in paths:
            ent = self.cached(p)
            if self._fresh(ent, max_age, state) or (self.cache_only and self.allow_stale and ent is not None):
                out[p] = ent['body'] if ent['status'] == 200 else None
            elif self.cache_only:
                raise NotCached(p)
            else:
                todo.append(p)
        with self._lock:
            self.stats['cache_hits'] += len(out)
        total = len(paths)
        if progress:
            progress(len(out), total)
        if not todo:
            return out
        self._check_cancel()
        abort = threading.Event()             # set when one request fails for good: the rest stop quickly
        pool = ThreadPoolExecutor(max_workers=self.max_concurrency, thread_name_prefix='fpl')
        futs = {}
        try:
            futs = {pool.submit(self._get_one, p, state, abort): p for p in todo}
            for fut in as_completed(futs):
                out[futs[fut]] = fut.result()
                if progress:
                    progress(len(out), total)
        except BaseException:
            abort.set()
            for f in futs:
                f.cancel()
            raise
        finally:
            pool.shutdown(wait=True, cancel_futures=True)
        return out

    def _get_one(self, path, state, abort=None):
        self._check_cancel()
        url = BASE + path
        status, body = self._fetch(url, abort)
        self._store(url, status, body, state)
        return body

    def count_missing(self, paths, max_age=None, state=None):
        """How many of these paths would need a network request."""
        n = 0
        for p in dict.fromkeys(paths):
            if max_age is None and state is None:              # immutable: existence is enough
                n += not os.path.exists(self._cache_path(BASE + p))
            else:
                n += not self._fresh(self.cached(p), max_age, state)
        return n

"""Local app server for the FPL ladder: serves app/ and a small JSON API on 127.0.0.1 only.

    python3 server/app_server.py [--port N] [--no-auto-refresh] [--verbose]

The port comes from --port (0 = any free port), else $FPL_LADDER_PORT, else var/config.json (default 8765).
If that port is taken by this app already (its /api/status answers "app": "fpl-ladder-claude"), the URL of the
running instance is printed and this process exits 0; if something else holds it, a free port is used.
The last line on stdout is always  URL http://127.0.0.1:PORT/  (everything else goes to stderr and var/server.log).

API (JSON):
  GET  /api/status     state of the background refresh and of the data being served
  POST /api/refresh    {"deep": bool} optional; 202; starts a refresh unless one is running
  POST /api/cancel     stops a running refresh (the previous data stays)
  GET  /api/data       the last successful live result (404 {"source": "saved"} if there is none yet)
  GET  /api/rotation   the latest offline rotation forecast snapshot (empty players if unavailable)
  POST /api/heartbeat  keeps the server alive
Lifetime: once the app page has connected the server exits 180 s after the page's last API request (closing the
window stops it); if no page ever connects it exits after 10 minutes.  Only /api/* requests made by the app page
itself count (same-origin Origin or Sec-Fetch-Site: same-origin), not static files or other local clients.
Safety: bound to 127.0.0.1; requests whose Host is not 127.0.0.1:PORT or localhost:PORT are refused (DNS
rebinding); non-GET requests with a foreign Origin (or Sec-Fetch-Site: cross-site) are refused (CSRF); static
files are served only from inside app/ (no '..', no dot-files, symlinks resolved and checked).  There is no
per-launch token: any local process can call the API (start or cancel a refresh).
Launch rule: a refresh starts by itself when there is no live result, when it is older than stale_after_minutes
(var/config.json, default 120), or when a deadline or the estimated end of the gameweek being played has passed
since it was fetched (see engine.needs_refresh).
"""
import errno
import gzip
import http.client
import http.server
import json
import mimetypes
import os
import re
import signal
import sys
import threading
import time
import traceback
import urllib.parse

if __package__ in (None, ''):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import config                                   # noqa: E402
import elite                                    # noqa: E402
import engine                                   # noqa: E402
import rotation_bridge                          # noqa: E402
import squads                                   # noqa: E402
from fpl_api import ApiError, Cancelled, NotCached   # noqa: E402

APP_ID = 'fpl-ladder-claude'
IDLE_TIMEOUT = 180
CONNECT_TIMEOUT = 600
MAX_BODY = 4096
SQUAD_ROUTE = re.compile(r'/api/squads/([0-9]{1,10})(/refresh)?', re.ASCII)
SQUAD_GW_ROUTE = re.compile(r'/api/squads/([0-9]{1,10}|mine)/gw/([0-9]{1,3})', re.ASCII)
LOG_MAX_BYTES = 1_000_000
LOG_KEEP_BYTES = 250_000
TYPES = {'.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8', '.mjs': 'text/javascript; charset=utf-8',
         '.css': 'text/css; charset=utf-8', '.json': 'application/json; charset=utf-8', '.svg': 'image/svg+xml',
         '.png': 'image/png', '.ico': 'image/x-icon', '.webp': 'image/webp', '.woff2': 'font/woff2', '.txt': 'text/plain; charset=utf-8',
         '.map': 'application/json; charset=utf-8', '.webmanifest': 'application/manifest+json'}


def log(*a):
    print(time.strftime('%Y-%m-%d %H:%M:%S'), *a, file=sys.stderr, flush=True)


class TeeLog:
    """Stands in for sys.stderr: writes to the real stream and appends to a log file that is trimmed to its last
    ~250 kB whenever it grows past ~1 MB (run.sh does not keep the server's output)."""

    def __init__(self, path, stream, max_bytes=LOG_MAX_BYTES, keep_bytes=LOG_KEEP_BYTES):
        self.path, self.stream, self.max_bytes, self.keep_bytes = path, stream, max_bytes, keep_bytes
        self.lock = threading.Lock()

    def write(self, s):
        if self.stream is not None:
            try:
                self.stream.write(s)
            except (OSError, ValueError):
                pass
        with self.lock:
            try:
                with open(self.path, 'a', encoding='utf-8', errors='replace') as fh:
                    fh.write(s)
                if os.path.getsize(self.path) > self.max_bytes:
                    self._trim()
            except OSError:
                pass
        return len(s)

    def _trim(self):
        with open(self.path, 'rb') as fh:
            fh.seek(-self.keep_bytes, os.SEEK_END)
            tail = fh.read()
        nl = tail.find(b'\n')
        tail = tail[nl + 1:] if nl >= 0 else tail
        tmp = self.path + '.tmp'
        with open(tmp, 'wb') as fh:
            fh.write(b'... (older lines dropped)\n' + tail)
        os.replace(tmp, self.path)

    def flush(self):
        if self.stream is not None:
            try:
                self.stream.flush()
            except (OSError, ValueError):
                pass

    def isatty(self):
        return False

    def fileno(self):
        return self.stream.fileno()


def setup_logging(vdir=None):
    """Send stderr (log lines, tracebacks, request errors) to var/server.log as well."""
    path = config.paths(vdir)['log']
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if not isinstance(sys.stderr, TeeLog):
        sys.stderr = TeeLog(path, sys.__stderr__)

    def hook(args):
        log(f'uncaught error in thread {args.thread.name if args.thread else "?"}:\n' +
            ''.join(traceback.format_exception(args.exc_type, args.exc_value, args.exc_traceback)))
    threading.excepthook = hook
    return path


def readable_error(ex):
    if isinstance(ex, ApiError):
        return f'Could not get data from the FPL API ({ex}). The previous data is still shown.'
    if isinstance(ex, engine.EngineError):
        return f'The live data could not be computed: {ex}. The previous data is still shown.'
    if isinstance(ex, NotCached):
        return f'No cached copy of {ex}. The previous data is still shown.'
    if isinstance(ex, OSError):
        return f'Could not save the live data ({ex}). The previous data is still shown.'
    return f'Unexpected error ({type(ex).__name__}: {ex}). The previous data is still shown.'


class AppState:
    """Refresh state machine and the data being served.  refresher/loader are injectable for tests."""

    def __init__(self, cfg, vdir=None, refresher=None, loader=None, idle_timeout=IDLE_TIMEOUT, connect_timeout=CONNECT_TIMEOUT,
                 app_dir=None, squad_service=None):
        self.cfg, self.vdir, self.app_dir = cfg, vdir, app_dir
        self.squads = squad_service or squads.SquadService(cfg, vdir)
        self.refresher = refresher or (lambda deep, cancel, progress: engine.refresh(cfg, deep_fetch=deep, cancel_event=cancel,
                                                                                     progress=progress, vdir=vdir, hub_sync=True))
        self.loader = loader or (lambda: engine.load_live(vdir))
        self.lock = threading.Lock()
        self.state, self.error = 'idle', None
        self.progress = {'step': '', 'done': 0, 'total': 0}
        self.cancel_event = None
        self.thread = None
        self.info = {'last_result': None, 'auto_refresh': None, 'deep': False}
        self.idle_timeout, self.connect_timeout = idle_timeout, connect_timeout
        self.started = time.monotonic()
        self.last_seen = self.started
        self.connected = False
        self._set_live(self.loader())

    def _set_live(self, live):
        self.live = live
        self.live_bytes = json.dumps(live, ensure_ascii=False, separators=(',', ':')).encode() if live else None
        self.live_gz = None

    def live_gzip(self):
        """The /api/data body gzip-compressed, made once per data update."""
        with self.lock:
            if self.live_gz is None and self.live_bytes:
                self.live_gz = gzip.compress(self.live_bytes, 6)
            return self.live_gz

    def touch(self):
        """Activity from the app page (see Handler._from_page)."""
        with self.lock:
            self.last_seen = time.monotonic()
            self.connected = True

    def status(self):
        saved = config.saved_meta(self.app_dir)
        with self.lock:
            lv = self.live
            if lv:
                data = {'source': 'live', 'decision_gw': lv.get('decision_gw'), 'results_through': lv.get('results_through'),
                        'pulled': lv.get('pulled'), 'fetched_at': lv.get('fetched_at'), 'season_over': bool(lv.get('season_over')),
                        'results_provisional': bool(lv.get('results_provisional')), 'results_note': lv.get('results_note'),
                        'in_play': lv.get('in_play')}
            else:
                data = {'source': 'saved', 'decision_gw': saved['decision_gw'], 'results_through': saved['results_through'],
                        'pulled': saved['pulled'], 'fetched_at': None, 'season_over': False,
                        'results_provisional': False, 'results_note': None, 'in_play': None}
            extra = {'season': lv.get('season') if lv else config.REFERENCE_SEASON,
                     'squads_gw': lv.get('squads_gw') if lv else saved['squads_gw'], 'saved_meta_from': saved['origin'],
                     'proven_available': bool(lv and lv.get('proven')), 'zero_minutes_rule': lv.get('zero_minutes_rule') if lv else None,
                     'deep_plan': lv.get('deep_plan') if lv else None}
            return {'app': APP_ID, 'state': self.state, 'progress': dict(self.progress), 'error': self.error, 'data': data,
                    'info': {**self.info, **extra}}

    def start_refresh(self, deep=False, reason='requested'):
        with self.lock:
            if self.state == 'refreshing':
                return False
            self.state, self.error = 'refreshing', None
            self.progress = {'step': 'starting', 'done': 0, 'total': 0}
            self.info['deep'] = bool(deep)
            self.info['reason'] = reason
            self.cancel_event = threading.Event()
            cancel = self.cancel_event
            self.thread = threading.Thread(target=self._run, args=(deep, cancel), name='refresh', daemon=True)
            self.thread.start()
            return True

    def _progress(self, step, done, total):
        with self.lock:
            self.progress = {'step': str(step), 'done': int(done), 'total': int(total)}

    def _run(self, deep, cancel):
        try:
            res = self.refresher(deep, cancel, self._progress)
            # a cancel that arrives after the refresher returned is too late: the result is already persisted
            live = res if isinstance(res, dict) and res.get('source') == 'live' else self.loader()
            with self.lock:
                self._set_live(live)
                self.state, self.error = 'idle', None
                self.progress = {'step': 'done', 'done': 1, 'total': 1}
                self.info['last_result'] = 'ok'
            log(f"refresh done: season {live.get('season')}, results through GW{live.get('results_through')}" if live else 'refresh done')
        except Cancelled:
            with self.lock:
                self.state, self.error = 'idle', None
                self.progress = {'step': 'cancelled', 'done': 0, 'total': 0}
                self.info['last_result'] = 'cancelled'
            log('refresh cancelled')
        except BaseException as ex:                       # keep serving whatever went wrong
            if ex.__cause__ is not None:
                log('refresh failed; cause:\n' + ''.join(traceback.format_exception(ex.__cause__)))
            elif not isinstance(ex, (ApiError, engine.EngineError, NotCached)):
                log('refresh failed:\n' + traceback.format_exc())
            else:
                log(f'refresh failed: {ex}')
            with self.lock:
                self.state, self.error = 'error', readable_error(ex)
                self.info['last_result'] = 'error'

    def cancel(self):
        with self.lock:
            if self.state != 'refreshing' or self.cancel_event is None:
                return False
            self.cancel_event.set()
            return True

    def should_exit(self):
        now = time.monotonic()
        with self.lock:
            if self.connected:
                return now - self.last_seen > self.idle_timeout
            return now - self.started > self.connect_timeout

    def stop(self, wait=5):
        with self.lock:
            ev, th = self.cancel_event, self.thread
        if ev is not None:
            ev.set()
        if th is not None:
            th.join(wait)


class Handler(http.server.BaseHTTPRequestHandler):
    server_version = 'fpl-ladder'
    sys_version = ''
    # HTTP/1.1 with keep-alive for GET/HEAD: closing the connection right after a large body (HTTP/1.0) makes Node's
    # built-in fetch crash (undici: assert(!this.paused) when the socket ends while the body is still being read).
    # Other methods close the connection after the reply (a refused request's body may be left unread).
    protocol_version = 'HTTP/1.1'
    timeout = 30                            # also how long an idle keep-alive connection stays open

    # ------------------------------------------------------------ plumbing
    def log_message(self, fmt, *args):
        if getattr(self.server, 'verbose', False):
            log('%s - %s' % (self.address_string(), fmt % args))

    def log_error(self, fmt, *args):
        if fmt.startswith('Request timed out'):            # an idle keep-alive connection closing: not an error
            return
        log('request error: %s - %s' % (self.address_string(), fmt % args))

    def _accepts_gzip(self):
        for part in (self.headers.get('Accept-Encoding') or '').split(','):
            token, _, params = part.strip().partition(';')
            if token.strip().lower() not in ('gzip', 'x-gzip', '*'):
                continue
            q = 1.0
            for prm in params.split(';'):
                k, _, v = prm.strip().partition('=')
                if k.strip().lower() == 'q':
                    try:
                        q = float(v)
                    except ValueError:
                        q = 0.0
            return q > 0
        return False

    def _send(self, code, body=b'', ctype='application/json; charset=utf-8', head=False, extra=None, gz=None):
        if ctype.startswith('application/json') and len(body) > 1024 and self._accepts_gzip():
            body = gz if gz is not None else gzip.compress(body, 6)
            extra = dict(extra or {}, **{'Content-Encoding': 'gzip', 'Vary': 'Accept-Encoding'})
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('X-Frame-Options', 'DENY')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('Cache-Control', 'no-store' if ctype.startswith('application/json') else 'no-cache')
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        if self.command not in ('GET', 'HEAD'):
            self.send_header('Connection', 'close')         # sets close_connection
        self.end_headers()
        if not head and body:
            self.wfile.write(body)

    def _json(self, code, obj, head=False, extra=None):
        self._send(code, json.dumps(obj, ensure_ascii=False, separators=(',', ':')).encode(), head=head, extra=extra)

    def _allowed_hosts(self):
        p = self.server.server_address[1]
        return {f'127.0.0.1:{p}', f'localhost:{p}'}

    def _from_page(self):
        """True for a request made by the app page itself: same-origin Origin (sent on POST) or
        Sec-Fetch-Site: same-origin (sent by browsers on same-origin fetches)."""
        origin = (self.headers.get('Origin') or '').strip().lower()
        if origin and origin in {'http://' + h for h in self._allowed_hosts()}:
            return True
        return (self.headers.get('Sec-Fetch-Site') or '').strip().lower() == 'same-origin'

    def _guard(self, unsafe):
        host = (self.headers.get('Host') or '').strip().lower()
        if host not in self._allowed_hosts():
            self._json(403, {'error': 'forbidden host'})
            return False
        if unsafe:
            origin = self.headers.get('Origin')
            if origin is not None and origin.strip().lower() not in {'http://' + h for h in self._allowed_hosts()}:
                self._json(403, {'error': 'forbidden origin'})
                return False
            if (self.headers.get('Sec-Fetch-Site') or '').lower() == 'cross-site':
                self._json(403, {'error': 'cross-site request refused'})
                return False
        return True

    def _route(self):
        return urllib.parse.urlsplit(self.path).path

    # ------------------------------------------------------------ verbs
    def do_GET(self, head=False):
        if not self._guard(unsafe=False):
            return
        path = self._route()
        app = self.server.app
        if path.startswith('/api/'):
            if self._from_page():
                app.touch()
            if path == '/api/status':
                return self._json(200, app.status(), head=head)
            if path == '/api/data':
                with app.lock:
                    body = app.live_bytes
                if body is None:
                    return self._json(404, {'source': 'saved'}, head=head)
                return self._send(200, body, head=head, gz=app.live_gzip() if self._accepts_gzip() else None)
            if path == '/api/rotation':
                return self._json(200, rotation_bridge.load_snapshot(), head=head)
            if path == '/api/squads':
                return self._json(200, {'squads': app.squads.list()}, head=head)
            m = SQUAD_GW_ROUTE.fullmatch(path)
            if m:
                who = m.group(1)
                if who != 'mine' and not 0 < int(who) <= squads.MAX_ENTRY_ID:
                    return self._json(404, {'error': 'unknown endpoint'}, head=head)
                return self._squad_call(lambda: {'squad': app.squads.gw_view(who, int(m.group(2)))}, head=head)
            sq = self._squad_id(path)
            if sq is not None and not sq[1]:
                return self._squad_call(lambda: {'squad': app.squads.get(sq[0])}, head=head)
            if path in ('/api/refresh', '/api/cancel', '/api/heartbeat', '/api/squads/import') or (sq is not None and sq[1]):
                return self._json(405, {'error': 'use POST'}, head=head, extra={'Allow': 'POST'})
            return self._json(404, {'error': 'unknown endpoint'}, head=head)
        return self._static(path, head)

    def do_HEAD(self):
        return self.do_GET(head=True)

    def do_POST(self):
        if not self._guard(unsafe=True):
            return
        path = self._route()
        app = self.server.app
        n = self.headers.get('Content-Length')
        try:
            n = int(n) if n else 0
        except ValueError:
            return self._json(400, {'error': 'bad Content-Length'})
        if n < 0 or n > MAX_BODY:
            return self._json(413, {'error': 'body too large'})
        raw = self.rfile.read(n) if n else b''
        if path.startswith('/api/') and self._from_page():
            app.touch()
        if path == '/api/rotation':
            if app.state == 'refreshing':
                return self._json(409, {'error': 'Wait for the live refresh to finish.'})
            status, payload = rotation_bridge.update_snapshot()
            return self._json(status, payload)
        if path == '/api/heartbeat':
            return self._json(200, {'ok': True})
        if path == '/api/refresh':
            deep = False
            if raw.strip():
                try:
                    body = json.loads(raw)
                except ValueError:
                    return self._json(400, {'error': 'body must be JSON'})
                if not isinstance(body, dict) or not isinstance(body.get('deep', False), bool):
                    return self._json(400, {'error': 'expected {"deep": true|false}'})
                deep = body.get('deep', False)
            started = app.start_refresh(deep=deep)
            return self._json(202, {'started': started, 'state': 'refreshing'})
        if path == '/api/cancel':
            return self._json(202, {'cancelled': app.cancel()})
        if path == '/api/squads/import':
            try:
                body = json.loads(raw) if raw.strip() else None
            except ValueError:
                body = None
            if not isinstance(body, dict) or not isinstance(body.get('link'), str):
                return self._json(400, {'error': 'Send the pasted link as JSON, for example {"link": "https://fantasy.premierleague.com/entry/123456/event/12"}.'})
            return self._squad_call(lambda: {'squad': app.squads.import_link(body['link'])})
        sq = self._squad_id(path)
        if sq is not None and sq[1]:
            return self._squad_call(lambda: {'squad': app.squads.refresh(sq[0])})
        if path in ('/api/status', '/api/data', '/api/squads') or sq is not None:
            return self._json(405, {'error': 'use GET'}, extra={'Allow': 'GET, DELETE' if sq else 'GET'})
        return self._json(404, {'error': 'unknown endpoint'})

    def do_DELETE(self):
        if not self._guard(unsafe=True):
            return
        path = self._route()
        if path.startswith('/api/') and self._from_page():
            self.server.app.touch()
        sq = self._squad_id(path)
        if sq is None or sq[1]:
            return self._refuse()
        try:
            self.server.app.squads.delete(sq[0])
        except OSError:
            log('could not delete a stored squad:\n' + traceback.format_exc())
            return self._json(500, {'error': 'The team could not be removed (see var/server.log).'})
        self.send_response(204)
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Connection', 'close')
        self.end_headers()

    # ------------------------------------------------------------ squads
    @staticmethod
    def _squad_id(path):
        """(entry id, is_refresh) for /api/squads/<id>[/refresh] with a plausible id, else None."""
        m = SQUAD_ROUTE.fullmatch(path)
        if not m:
            return None
        n = int(m.group(1))
        return (n, bool(m.group(2))) if 0 < n <= squads.MAX_ENTRY_ID else None

    def _squad_call(self, fn, head=False):
        try:
            return self._json(200, fn(), head=head)
        except squads.SquadError as ex:
            return self._json(ex.status, {'error': ex.message}, head=head)
        except Exception:                                 # a bug: say so plainly, details in the log
            log('squad request failed:\n' + traceback.format_exc())
            return self._json(500, {'error': 'Something went wrong with that team (details in var/server.log).'}, head=head)

    def _refuse(self):
        self._json(405, {'error': 'method not allowed'}, extra={'Allow': 'GET, HEAD, POST, DELETE'})

    do_PUT = do_PATCH = do_OPTIONS = do_TRACE = do_CONNECT = _refuse

    # ------------------------------------------------------------ static files
    def _static(self, path, head):
        root = self.server.app_root
        try:
            path = urllib.parse.unquote(path, errors='strict')
        except UnicodeDecodeError:
            return self._json(400, {'error': 'bad path'}, head=head)
        if '\x00' in path or '\\' in path:
            return self._json(400, {'error': 'bad path'}, head=head)
        parts = [p for p in path.split('/') if p not in ('', '.')]
        if any(p == '..' or p.startswith('.') for p in parts):
            return self._json(404, {'error': 'not found'}, head=head)
        real_root = os.path.realpath(root)
        full = os.path.realpath(os.path.join(real_root, *parts))
        if full != real_root and not full.startswith(real_root + os.sep):
            return self._json(404, {'error': 'not found'}, head=head)
        if os.path.isdir(full):
            full = os.path.join(full, 'index.html')
        if not os.path.isfile(full):
            return self._json(404, {'error': 'not found'}, head=head)
        ext = os.path.splitext(full)[1].lower()
        ctype = TYPES.get(ext) or mimetypes.guess_type(full)[0] or 'application/octet-stream'
        try:
            with open(full, 'rb') as fh:
                body = fh.read()
        except OSError:
            return self._json(404, {'error': 'not found'}, head=head)
        return self._send(200, body, ctype=ctype, head=head)


class Server(http.server.ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def is_our_server(port, timeout=2.0):
    """True if 127.0.0.1:port answers /api/status as this app does."""
    try:
        c = http.client.HTTPConnection('127.0.0.1', port, timeout=timeout)
        try:
            c.request('GET', '/api/status', headers={'Host': f'127.0.0.1:{port}', 'Accept': 'application/json'})
            r = c.getresponse()
            body = r.read(1 << 20)
        finally:
            c.close()
        d = json.loads(body) if r.status == 200 else None
        return isinstance(d, dict) and d.get('app') == APP_ID
    except (OSError, ValueError, http.client.HTTPException):
        return False


def open_server(port):
    """('existing', port) if this app already listens on the port; else ('new', Server) bound to 127.0.0.1:port,
    or to a free port when the port is held by something else."""
    try:
        return 'new', Server(('127.0.0.1', port), Handler)
    except OSError as ex:
        if ex.errno not in (errno.EADDRINUSE, errno.EACCES):
            raise
        if ex.errno == errno.EADDRINUSE and port and is_our_server(port):
            return 'existing', port
        return 'new', Server(('127.0.0.1', 0), Handler)


def make_server(app, app_root, port, verbose=False):
    """Bind 127.0.0.1:port (a free port if it is taken) and attach the app (used by tests)."""
    kind, srv = open_server(port)
    if kind == 'existing':
        srv = Server(('127.0.0.1', 0), Handler)
    srv.app, srv.app_root, srv.verbose = app, app_root, verbose
    return srv


def watchdog(srv, app, interval=2.0):
    def loop():
        while True:
            time.sleep(interval)
            if app.should_exit():
                log('no page activity; shutting down')
                app.stop(wait=3)
                srv.shutdown()
                return
    t = threading.Thread(target=loop, name='watchdog', daemon=True)
    t.start()
    return t


def startup_elite_sync(app, cfg):
    """At launch without a refresh: copy the elite aggregate from the collector machine (never blocks the app); when it
    is newer than the one in the served data, refresh so it reaches the page."""
    try:
        lv = app.live or {}
        season = lv.get('season') or config.REFERENCE_SEASON
        rec = elite.sync(cfg, app.vdir, season)
        have = (lv.get('elite_meta') or {}).get('aggregate_generated_utc')
        if rec.get('generated_utc') and rec['generated_utc'] != have:
            log(f"elite: new aggregate from the collector ({rec['generated_utc']}); refreshing")
            app.start_refresh(deep=False, reason='new elite data from the collector')
        elif rec.get('error'):
            log(f"elite: {rec['error']} (the last copy is kept)")
    except Exception as ex:                    # never take the server down for this
        log(f'elite sync at launch failed: {type(ex).__name__}: {ex}')


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description='FPL ladder local server')
    ap.add_argument('--port', type=int)
    ap.add_argument('--no-auto-refresh', action='store_true')
    ap.add_argument('--verbose', action='store_true')
    ap.add_argument('--app-dir', default=config.APP_DIR)
    a = ap.parse_args(argv)
    setup_logging()
    config.migrate_legacy(log=log)
    cfg = config.load_config()
    for f in squads.SquadService(cfg).purge_mine():
        log(f'removed a stored copy of your own team: {f}')
    if a.port is not None:
        port = a.port                                  # 0 = any free port
    elif os.environ.get('FPL_LADDER_PORT', '').isdigit():
        port = int(os.environ['FPL_LADDER_PORT'])
    else:
        port = cfg['port']
    if not 0 <= port <= 65535:
        ap.error('port must be 0-65535')
    kind, srv = open_server(port)
    if kind == 'existing':
        log(f'the FPL ladder server is already running on port {port}; not starting a second one')
        print(f'URL http://127.0.0.1:{port}/', flush=True)
        return 0
    app = AppState(cfg, app_dir=a.app_dir)
    srv.app, srv.app_root, srv.verbose = app, a.app_dir, a.verbose
    log(f'serving {a.app_dir} on 127.0.0.1:{srv.server_address[1]}')
    if not a.no_auto_refresh:
        need, why = engine.needs_refresh(app.live, cfg)
        app.info['auto_refresh'] = why
        if need:
            log(f'auto-refresh: {why}')
            app.start_refresh(deep=False, reason=f'launch: {why}')     # its refresh copies the elite aggregate too
        else:
            threading.Thread(target=startup_elite_sync, args=(app, cfg), name='elite-sync', daemon=True).start()
    watchdog(srv, app)

    def on_term(signum, frame):
        threading.Thread(target=srv.shutdown, daemon=True).start()
    signal.signal(signal.SIGTERM, on_term)
    print(f'URL http://127.0.0.1:{srv.server_address[1]}/', flush=True)
    try:
        srv.serve_forever(poll_interval=0.5)
    except KeyboardInterrupt:
        pass
    finally:
        app.stop(wait=3)
        srv.server_close()
    return 0


if __name__ == '__main__':
    sys.exit(main())

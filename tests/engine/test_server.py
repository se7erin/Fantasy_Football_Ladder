"""Server tests with a stubbed engine: loopback binding, Host/Origin checks, static serving and traversal,
the status/data/refresh/cancel contract, failure handling, idle shutdown, port fallback and the URL line."""
import http.client
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, 'server'))

import app_server        # noqa: E402
import config            # noqa: E402
from fpl_api import ApiError, Cancelled   # noqa: E402

LIVE = {'source': 'live', 'decision_gw': 14, 'results_through': 12, 'squads_gw': 13, 'pulled': '2 Dec 2026',
        'fetched_at': '2026-12-02T10:00:00Z', 'saved': config.saved_datasets(), 'unavailable_fields': ['players.p_buy'],
        'datasets': {k: {'rows': [{'id': 1}]} for k in config.LIVE_DATASETS}}


def build_tree(tmp):
    app = os.path.join(tmp, 'app')
    os.makedirs(os.path.join(app, 'js'))
    with open(os.path.join(app, 'index.html'), 'w') as fh:
        fh.write('<!doctype html><title>FPL</title>INDEXPAGE')
    with open(os.path.join(app, 'js', 'app.js'), 'w') as fh:
        fh.write('console.log(1)')
    with open(os.path.join(app, '.hidden'), 'w') as fh:
        fh.write('TOPSECRET hidden')
    with open(os.path.join(tmp, 'secret.txt'), 'w') as fh:
        fh.write('TOPSECRET outside')
    os.symlink(tmp, os.path.join(app, 'escape'))             # a symlink inside app/ pointing outside it
    return app


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix='fpl-srv-')
        self.app_root = build_tree(self.tmp)
        self.vdir = os.path.join(self.tmp, 'var')
        self.live = {'live': None}
        self.calls = []

    def tearDown(self):
        if getattr(self, 'srv', None):
            self.srv.shutdown()
            self.srv.server_close()
            self.app.stop(wait=2)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def start(self, refresher=None, idle=90, connect=600):
        cfg = dict(config.DEFAULTS)
        self.app = app_server.AppState(cfg, vdir=self.vdir, refresher=refresher or self.ok_refresher,
                                       loader=lambda: self.live['live'], idle_timeout=idle, connect_timeout=connect)
        self.srv = app_server.make_server(self.app, self.app_root, 0)
        self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, kwargs={'poll_interval': 0.05}, daemon=True).start()

    def ok_refresher(self, deep, cancel, progress):
        self.calls.append(deep)
        progress('player histories', 5, 10)
        self.live['live'] = dict(LIVE)
        return self.live['live']

    def req(self, method, path, body=None, host='default', headers=None):
        c = http.client.HTTPConnection('127.0.0.1', self.port, timeout=10)
        c.putrequest(method, path, skip_host=True, skip_accept_encoding=True)
        if host == 'default':
            host = f'127.0.0.1:{self.port}'
        if host is not None:
            c.putheader('Host', host)
        for k, v in (headers or {}).items():
            c.putheader(k, v)
        data = body.encode() if isinstance(body, str) else body
        if data is not None:
            c.putheader('Content-Length', str(len(data)))
            c.putheader('Content-Type', 'application/json')
        c.endheaders(data)
        r = c.getresponse()
        out = (r.status, dict(r.getheaders()), r.read())
        c.close()
        return out

    def jreq(self, *a, **kw):
        st, hd, body = self.req(*a, **kw)
        return st, json.loads(body) if body else None

    def wait_state(self, want, timeout=5):
        end = time.time() + timeout
        while time.time() < end:
            st, s = self.jreq('GET', '/api/status')
            if s['state'] == want:
                return s
            time.sleep(0.02)
        self.fail(f'state never became {want}: {s}')


class Security(Base):
    def test_binds_loopback_only(self):
        self.start()
        self.assertEqual(self.srv.server_address[0], '127.0.0.1')

    def test_host_header(self):
        self.start()
        self.assertEqual(self.req('GET', '/', host=f'localhost:{self.port}')[0], 200)
        self.assertEqual(self.req('GET', '/', host=f'LOCALHOST:{self.port}')[0], 200)
        for bad in ('evil.example', f'evil.example:{self.port}', '127.0.0.1', f'127.0.0.1:{self.port + 1}', f'0.0.0.0:{self.port}', ''):
            self.assertEqual(self.req('GET', '/api/status', host=bad)[0], 403, bad)
        self.assertEqual(self.req('GET', '/api/status', host=None)[0], 403)
        self.assertEqual(self.req('POST', '/api/heartbeat', host='attacker.example')[0], 403)

    def test_origin_on_unsafe_methods(self):
        self.start()
        ok = f'http://127.0.0.1:{self.port}'
        self.assertEqual(self.req('POST', '/api/heartbeat', headers={'Origin': ok})[0], 200)
        self.assertEqual(self.req('POST', '/api/heartbeat', headers={'Origin': f'http://localhost:{self.port}'})[0], 200)
        self.assertEqual(self.req('POST', '/api/heartbeat')[0], 200)          # no Origin: not a browser
        for bad in ('http://evil.example', 'null', f'https://127.0.0.1:{self.port}', f'http://127.0.0.1:{self.port + 1}'):
            self.assertEqual(self.req('POST', '/api/refresh', headers={'Origin': bad})[0], 403, bad)
        self.assertEqual(self.req('POST', '/api/refresh', headers={'Sec-Fetch-Site': 'cross-site'})[0], 403)
        self.assertEqual(self.calls, [])                                      # no refused request started a refresh
        self.assertEqual(self.req('GET', '/api/status', headers={'Origin': 'http://evil.example'})[0], 200)   # GET is read-only

    def test_static_and_traversal(self):
        self.start()
        st, hd, body = self.req('GET', '/')
        self.assertEqual((st, hd['Content-Type']), (200, 'text/html; charset=utf-8'))
        self.assertIn(b'INDEXPAGE', body)
        st, hd, body = self.req('GET', '/js/app.js')
        self.assertEqual((st, hd['Content-Type'], hd['X-Content-Type-Options']), (200, 'text/javascript; charset=utf-8', 'nosniff'))
        self.assertEqual(self.req('HEAD', '/index.html')[2], b'')
        for p in ('/../secret.txt', '/%2e%2e/secret.txt', '/..%2fsecret.txt', '/js/../../secret.txt', '/%2E%2E%2Fsecret.txt',
                  '/js/%2e%2e/%2e%2e/secret.txt', '/.hidden', '/escape/secret.txt', '/..\\secret.txt',
                  '/%00', '/%ff', '//secret.txt', '/nope.html', '/js/'):
            st, hd, body = self.req('GET', p)
            self.assertIn(st, (400, 404), p)
            self.assertNotIn(b'TOPSECRET', body, p)
        # a symlinked path that resolves back inside app/ is fine: it can only reach files under app/
        st, hd, body = self.req('GET', '/escape/app/index.html')
        self.assertEqual(st, 200)
        self.assertIn(b'INDEXPAGE', body)

    def test_methods_and_body_limits(self):
        self.start()
        self.assertEqual(self.req('PUT', '/api/status')[0], 405)
        self.assertEqual(self.req('DELETE', '/')[0], 405)
        self.assertEqual(self.req('GET', '/api/refresh')[0], 405)
        self.assertEqual(self.req('POST', '/api/status')[0], 405)
        self.assertEqual(self.req('POST', '/api/refresh', body='x' * 5000)[0], 413)
        self.assertEqual(self.req('POST', '/api/refresh', body='not json')[0], 400)
        self.assertEqual(self.req('POST', '/api/refresh', body='{"deep": "yes"}')[0], 400)
        self.assertEqual(self.req('GET', '/api/nothing')[0], 404)


class Contract(Base):
    def check_status(self, s):
        self.assertEqual(set(s) - {'info'}, {'app', 'state', 'progress', 'error', 'data'})
        self.assertEqual(s['app'], 'fpl-ladder-claude')
        self.assertIn(s['state'], ('idle', 'refreshing', 'error'))
        self.assertEqual(set(s['progress']), {'step', 'done', 'total'})
        self.assertIsInstance(s['progress']['step'], str)
        self.assertIsInstance(s['progress']['done'], int)
        self.assertIsInstance(s['progress']['total'], int)
        self.assertTrue(s['error'] is None or isinstance(s['error'], str))
        d = s['data']
        self.assertEqual(set(d), {'source', 'decision_gw', 'results_through', 'pulled', 'fetched_at', 'season_over',
                                  'results_provisional', 'results_note', 'in_play'})
        self.assertIn(d['source'], ('live', 'saved'))
        self.assertIsInstance(d['season_over'], bool)
        self.assertIsInstance(d['results_provisional'], bool)
        self.assertTrue(d['results_note'] is None or isinstance(d['results_note'], str))
        self.assertTrue(d['in_play'] is None or set(d['in_play']) == {'gw', 'matches_played', 'matches_total'})
        self.assertTrue(isinstance(d['decision_gw'], int) or (d['decision_gw'] is None and d['season_over']))
        self.assertIsInstance(d['results_through'], int)
        self.assertIsInstance(d['pulled'], str)
        self.assertTrue(d['fetched_at'] is None or isinstance(d['fetched_at'], str))

    def test_saved_then_live(self):
        self.start()
        st, s = self.jreq('GET', '/api/status')
        self.check_status(s)
        self.assertEqual((s['state'], s['data']['source'], s['data']['decision_gw'], s['data']['fetched_at']), ('idle', 'saved', 13, None))
        self.assertEqual(self.jreq('GET', '/api/data'), (404, {'source': 'saved'}))
        st, r = self.jreq('POST', '/api/refresh', body='{"deep": true}', headers={'Origin': f'http://127.0.0.1:{self.port}'})
        self.assertEqual((st, r['started']), (202, True))
        s = self.wait_state('idle')
        self.check_status(s)
        self.assertEqual(self.calls, [True])
        self.assertEqual((s['data']['source'], s['data']['decision_gw'], s['data']['results_through'], s['data']['pulled']), ('live', 14, 12, '2 Dec 2026'))
        st, d = self.jreq('GET', '/api/data')
        self.assertEqual((st, d['source'], sorted(d['datasets'])), (200, 'live', sorted(config.LIVE_DATASETS)))
        self.assertIn('ladder_test', d['saved'])
        self.assertIsInstance(d['unavailable_fields'], list)
        self.assertEqual(d['fetched_at'], LIVE['fetched_at'])

    def test_failed_refresh_keeps_previous_data(self):
        self.live['live'] = dict(LIVE)

        def boom(deep, cancel, progress):
            raise ApiError('could not fetch https://fantasy.premierleague.com/api/bootstrap-static/: URLError: offline')
        self.start(refresher=boom)
        self.assertEqual(self.jreq('POST', '/api/refresh')[0], 202)
        s = self.wait_state('error')
        self.check_status(s)
        self.assertIn('FPL API', s['error'])
        self.assertIn('previous data is still shown', s['error'])
        st, d = self.jreq('GET', '/api/data')
        self.assertEqual((st, d['pulled']), (200, '2 Dec 2026'))
        self.assertEqual(s['data']['source'], 'live')

    def test_unexpected_exception_is_reported(self):
        def bug(deep, cancel, progress):
            raise KeyError('elements')
        self.start(refresher=bug)
        self.jreq('POST', '/api/refresh')
        s = self.wait_state('error')
        self.assertIn('KeyError', s['error'])
        self.assertEqual(self.jreq('GET', '/api/data')[0], 404)

    def test_cancel(self):
        self.live['live'] = dict(LIVE)
        started = threading.Event()

        def slow(deep, cancel, progress):
            started.set()
            for _ in range(500):
                progress('player histories', 1, 500)
                if cancel.wait(0.01):
                    raise Cancelled('cancelled')
            return {'source': 'live', 'pulled': 'never'}
        self.start(refresher=slow)
        self.assertEqual(self.jreq('POST', '/api/refresh')[1]['started'], True)
        started.wait(2)
        st, s = self.jreq('GET', '/api/status')
        self.assertEqual(s['state'], 'refreshing')
        self.assertEqual(self.jreq('POST', '/api/refresh')[1]['started'], False)    # one at a time
        self.assertEqual(self.jreq('POST', '/api/cancel'), (202, {'cancelled': True}))
        s = self.wait_state('idle')
        self.assertEqual((s['progress']['step'], s['error']), ('cancelled', None))
        self.assertEqual(self.jreq('GET', '/api/data')[1]['pulled'], '2 Dec 2026')
        self.assertEqual(self.jreq('POST', '/api/cancel'), (202, {'cancelled': False}))


class Lifetime(Base):
    def test_exits_after_idle_once_connected(self):
        cfg = dict(config.DEFAULTS)
        app = app_server.AppState(cfg, vdir=self.vdir, refresher=self.ok_refresher, loader=lambda: None, idle_timeout=0.4, connect_timeout=600)
        srv = app_server.make_server(app, self.app_root, 0)
        self.port = srv.server_address[1]
        th = threading.Thread(target=srv.serve_forever, kwargs={'poll_interval': 0.05}, daemon=True)
        th.start()
        app_server.watchdog(srv, app, interval=0.1)
        page = {'Origin': f'http://127.0.0.1:{self.port}'}
        self.assertEqual(self.req('POST', '/api/heartbeat', headers=page)[0], 200)
        time.sleep(0.2)
        self.assertEqual(self.req('POST', '/api/heartbeat', headers=page)[0], 200)   # heartbeats keep it alive
        self.assertTrue(th.is_alive())
        th.join(5)
        self.assertFalse(th.is_alive(), 'server did not stop after the idle timeout')
        srv.server_close()

    def test_exits_if_no_page_connects(self):
        cfg = dict(config.DEFAULTS)
        app = app_server.AppState(cfg, vdir=self.vdir, refresher=self.ok_refresher, loader=lambda: None, idle_timeout=600, connect_timeout=0.3)
        srv = app_server.make_server(app, self.app_root, 0)
        th = threading.Thread(target=srv.serve_forever, kwargs={'poll_interval': 0.05}, daemon=True)
        th.start()
        app_server.watchdog(srv, app, interval=0.1)
        th.join(5)
        self.assertFalse(th.is_alive())
        srv.server_close()

    def test_refused_requests_do_not_count_as_a_page(self):
        cfg = dict(config.DEFAULTS)
        app = app_server.AppState(cfg, vdir=self.vdir, refresher=self.ok_refresher, loader=lambda: None)
        self.app, self.srv = app, app_server.make_server(app, self.app_root, 0)
        self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, kwargs={'poll_interval': 0.05}, daemon=True).start()
        self.req('GET', '/api/status', host='evil.example', headers={'Sec-Fetch-Site': 'same-origin'})
        self.assertFalse(app.connected)
        self.req('GET', '/api/status', headers={'Sec-Fetch-Site': 'same-origin'})
        self.assertTrue(app.connected)

    def test_only_the_page_api_requests_count_as_activity(self):
        cfg = dict(config.DEFAULTS)
        self.assertEqual(app_server.IDLE_TIMEOUT, 180)
        app = app_server.AppState(cfg, vdir=self.vdir, refresher=self.ok_refresher, loader=lambda: None)
        self.app, self.srv = app, app_server.make_server(app, self.app_root, 0)
        self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, kwargs={'poll_interval': 0.05}, daemon=True).start()
        self.assertEqual(self.req('GET', '/')[0], 200)                                 # static page load
        self.assertEqual(self.req('GET', '/js/app.js', headers={'Sec-Fetch-Site': 'same-origin'})[0], 200)
        self.assertEqual(self.req('GET', '/api/status')[0], 200)                       # a local tool, not the page
        self.assertEqual(self.req('POST', '/api/heartbeat')[0], 200)
        self.assertEqual(self.req('GET', '/api/status', headers={'Sec-Fetch-Site': 'cross-site'})[0], 200)
        self.assertFalse(app.connected)
        self.assertEqual(self.req('POST', '/api/heartbeat', headers={'Origin': f'http://localhost:{self.port}'})[0], 200)
        self.assertTrue(app.connected)
        app.connected = False
        self.assertEqual(self.req('GET', '/api/data', headers={'Sec-Fetch-Site': 'same-origin'})[0], 404)
        self.assertTrue(app.connected)


class Process(unittest.TestCase):
    def test_port_fallback_and_url_line(self):
        tmp = tempfile.mkdtemp(prefix='fpl-proc-')
        try:
            app_root = build_tree(tmp)
            busy = socket.socket()
            busy.bind(('127.0.0.1', 0))
            busy.listen(1)
            taken = busy.getsockname()[1]
            env = dict(os.environ, FPL_LADDER_VAR=os.path.join(tmp, 'var'))
            p = subprocess.Popen([sys.executable, '-I', os.path.join(ROOT, 'server', 'app_server.py'), '--port', str(taken),
                                  '--no-auto-refresh', '--app-dir', app_root], stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, text=True)
            try:
                line = p.stdout.readline().strip()
                self.assertRegex(line, r'^URL http://127\.0\.0\.1:\d+/$')
                port = int(line.rsplit(':', 1)[1].strip('/'))
                self.assertNotEqual(port, taken)
                c = http.client.HTTPConnection('127.0.0.1', port, timeout=5)
                c.request('GET', '/api/status', headers={'Host': f'127.0.0.1:{port}'})
                r = c.getresponse()
                s = json.loads(r.read())
                self.assertEqual((r.status, s['data']['source']), (200, 'saved'))
                self.assertTrue(os.path.exists(os.path.join(tmp, 'var', 'config.json')))
            finally:
                p.terminate()
                out, err = p.communicate(timeout=10)
                busy.close()
            self.assertEqual(out.strip(), '', 'nothing may follow the URL line on stdout')
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


def start_server(tmp, *args):
    env = dict(os.environ, FPL_LADDER_VAR=os.path.join(tmp, 'var'))
    p = subprocess.Popen([sys.executable, '-I', os.path.join(ROOT, 'server', 'app_server.py'), '--no-auto-refresh',
                          '--app-dir', os.path.join(tmp, 'app'), *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, text=True)
    line = p.stdout.readline().strip()
    return p, line


def port_of(line):
    return int(line.rsplit(':', 1)[1].strip('/'))


class SingleInstance(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix='fpl-one-')
        build_tree(self.tmp)
        self.procs = []

    def tearDown(self):
        for p in self.procs:
            if p.poll() is None:
                p.terminate()
            p.communicate(timeout=10)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_second_launch_reuses_the_running_server(self):
        a, line_a = start_server(self.tmp, '--port', '0')
        self.procs.append(a)
        port = port_of(line_a)
        t0 = time.time()
        b, line_b = start_server(self.tmp, '--port', str(port))
        self.procs.append(b)
        self.assertEqual(line_b, f'URL http://127.0.0.1:{port}/')
        self.assertEqual(b.wait(10), 0)
        self.assertLess(time.time() - t0, 8)
        self.assertIsNone(a.poll())                                        # the first one keeps running
        self.assertTrue(app_server.is_our_server(port))

    def test_port_held_by_something_else(self):
        busy = socket.socket()
        busy.bind(('127.0.0.1', 0))
        busy.listen(1)                                                     # accepts TCP but never answers HTTP
        try:
            taken = busy.getsockname()[1]
            self.assertFalse(app_server.is_our_server(taken, timeout=0.5))
            p, line = start_server(self.tmp, '--port', str(taken))
            self.procs.append(p)
            self.assertRegex(line, r'^URL http://127\.0\.0\.1:\d+/$')
            self.assertNotEqual(port_of(line), taken)
        finally:
            busy.close()


class ServerLog(unittest.TestCase):
    def test_log_file_is_written_and_trimmed(self):
        tmp = tempfile.mkdtemp(prefix='fpl-log-')
        try:
            path = os.path.join(tmp, 'server.log')
            t = app_server.TeeLog(path, None, max_bytes=10_000, keep_bytes=2_000)
            for n in range(500):
                t.write(f'line {n:04d} ' + 'x' * 40 + '\n')
            size = os.path.getsize(path)
            self.assertLessEqual(size, 10_000 + 60)
            with open(path, encoding='utf-8') as fh:
                text = fh.read()
            self.assertTrue(text.startswith('... (older lines dropped)\n'))
            self.assertIn('line 0499', text)
            self.assertNotIn('line 0000', text)
            build_tree(tmp)
            p, line = start_server(tmp, '--port', '0')
            p.terminate()
            p.communicate(timeout=10)
            with open(os.path.join(tmp, 'var', 'server.log'), encoding='utf-8') as fh:
                log = fh.read()
            self.assertIn('serving', log)
            self.assertIn(f'127.0.0.1:{port_of(line)}', log)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class SeasonOverStatus(Base):
    def test_status_says_season_over(self):
        self.live['live'] = dict(LIVE, decision_gw=None, season_over=True)
        self.start()
        st, s = self.jreq('GET', '/api/status')
        Contract.check_status(self, s)
        self.assertEqual((s['data']['decision_gw'], s['data']['season_over']), (None, True))
        self.assertTrue(self.jreq('GET', '/api/data')[1]['season_over'])



class Framing(Base):
    """HTTP/1.1 keep-alive for GET/HEAD with exact Content-Length; other methods close.  Regression: with HTTP/1.0 the
    server closed the socket right after a large /api/data body and Node's built-in fetch crashed
    (undici: assert(!this.paused)) while curl and browsers read it fine."""

    def big_live(self):
        import random
        rnd = random.Random(3)
        live = dict(LIVE)
        live['datasets'] = dict(LIVE['datasets'])
        live['datasets']['players'] = {'rows': [{'id': i, 'x': '%030x' % rnd.getrandbits(120)} for i in range(60000)]}
        return live

    def test_keep_alive_and_lengths(self):
        self.live['live'] = self.big_live()
        self.start()
        c = http.client.HTTPConnection('127.0.0.1', self.port, timeout=10)
        try:
            for enc in ('gzip', 'identity', 'gzip'):                   # three requests on one connection
                c.request('GET', '/api/data', headers={'Host': f'127.0.0.1:{self.port}', 'Accept-Encoding': enc})
                r = c.getresponse()
                body = r.read()
                self.assertEqual((r.status, r.version, r.getheader('Connection'), r.will_close), (200, 11, None, False))
                self.assertEqual(int(r.getheader('Content-Length')), len(body))
                self.assertEqual(r.getheader('Content-Encoding'), 'gzip' if enc == 'gzip' else None)
            c.request('HEAD', '/api/data', headers={'Host': f'127.0.0.1:{self.port}'})
            r = c.getresponse()
            self.assertEqual((r.status, r.read(), r.will_close), (200, b'', False))
            c.request('POST', '/api/heartbeat', body=b'{}', headers={'Host': f'127.0.0.1:{self.port}',
                                                                    'Content-Type': 'application/json'})
            r = c.getresponse()
            r.read()
            self.assertEqual((r.getheader('Connection'), r.will_close), ('close', True))
        finally:
            c.close()

    @unittest.skipUnless(shutil.which('node'), 'node is not installed')
    def test_node_fetch_reads_the_data(self):
        self.live['live'] = self.big_live()
        self.start()
        script = ("const url = process.argv[1];"
                  "(async () => { for (const enc of [undefined, 'identity', undefined, undefined]) {"
                  " const r = await fetch(url, enc ? {headers: {'Accept-Encoding': enc}} : {});"
                  " const d = await r.json(); if (!d.datasets || d.datasets.players.rows.length !== 60000) throw new Error('bad body'); }"
                  " console.log('ok'); })().catch(e => { console.error('FAILED', e); process.exit(2); });")
        p = subprocess.run(['node', '-e', script, f'http://127.0.0.1:{self.port}/api/data'], capture_output=True, text=True,
                           timeout=60)
        self.assertEqual((p.returncode, p.stdout.strip()), (0, 'ok'), p.stderr[-800:])

if __name__ == '__main__':
    unittest.main()

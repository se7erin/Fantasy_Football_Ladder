// Minimal Chrome DevTools Protocol client for headless Brave (Node 22: built-in WebSocket and fetch).
// Used by tests/browser/check.mjs. Brave's --dump-dom / --screenshot CLI modes hang in this Brave
// build, so the browser check drives a headless instance over CDP instead.
import { spawn } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

export function braveBinary() {
  if (process.env.BRAVE_BIN) return process.env.BRAVE_BIN;
  for (const p of ['/opt/brave.com/brave/brave', '/usr/bin/brave-browser']) if (fs.existsSync(p)) return p;
  throw new Error('Brave not found (set BRAVE_BIN)');
}

// Starts a throwaway headless Brave with remote debugging on a free port. Chromium puts its singleton socket in
// $TMPDIR and gives up (without exiting) when that path is longer than a Unix socket allows, so the browser gets
// its own short temporary folder under /tmp, removed again by close().
export async function launch({ userDataDir, args = [], env = {} } = {}) {
  const dir = userDataDir || fs.mkdtempSync(path.join(os.tmpdir(), 'ladder-brave-'));
  fs.mkdirSync(dir, { recursive: true });
  const sockTmp = fs.mkdtempSync('/tmp/lb-');
  const portFile = path.join(dir, 'DevToolsActivePort');
  try { fs.unlinkSync(portFile); } catch { /* not there */ }
  const argv = ['--headless=new', '--disable-gpu', '--no-first-run', '--no-default-browser-check', `--user-data-dir=${dir}`,
    '--disable-component-update', '--disable-background-networking', '--disable-sync', '--no-pings', '--disable-domain-reliability',
    '--disable-extensions', '--hide-scrollbars', '--mute-audio', '--remote-debugging-port=0', ...args, 'about:blank'];
  const proc = spawn(braveBinary(), argv, { stdio: ['ignore', 'ignore', 'pipe'], env: { ...process.env, TMPDIR: sockTmp, ...env } });
  let stderr = '';
  proc.stderr.on('data', (d) => { stderr = (stderr + d).slice(-20000); });
  const close = async () => {
    if (proc.exitCode == null) {
      proc.kill('SIGTERM');
      for (let i = 0; i < 30 && proc.exitCode == null; i++) await sleep(100);
      if (proc.exitCode == null) proc.kill('SIGKILL');
    }
    fs.rmSync(sockTmp, { recursive: true, force: true });
  };
  for (let i = 0; i < 300; i++) {
    if (proc.exitCode != null) { await close(); throw new Error('Brave exited early: ' + stderr.slice(-2000)); }
    if (fs.existsSync(portFile)) {
      const [port] = fs.readFileSync(portFile, 'utf8').split('\n');
      if (port) return { proc, dir, port: Number(port), stderr: () => stderr, close };
    }
    await sleep(100);
  }
  await close();
  throw new Error('Brave did not open a debugging port: ' + stderr.slice(-1500));
}

export class Session {
  constructor(ws) {
    this.ws = ws; this.id = 0; this.pending = new Map(); this.handlers = new Map();
    ws.addEventListener('message', (ev) => {
      const msg = JSON.parse(typeof ev.data === 'string' ? ev.data : Buffer.from(ev.data).toString());
      if (msg.id && this.pending.has(msg.id)) {
        const { resolve, reject, method } = this.pending.get(msg.id); this.pending.delete(msg.id);
        if (msg.error) reject(new Error(method + ': ' + msg.error.message)); else resolve(msg.result);
      } else if (msg.method) {
        for (const fn of this.handlers.get(msg.method) || []) fn(msg.params);
      }
    });
  }
  static async connect(url) {
    const ws = new WebSocket(url);
    await new Promise((resolve, reject) => { ws.addEventListener('open', resolve, { once: true }); ws.addEventListener('error', reject, { once: true }); });
    return new Session(ws);
  }
  send(method, params = {}) {
    const id = ++this.id;
    this.ws.send(JSON.stringify({ id, method, params }));
    return new Promise((resolve, reject) => this.pending.set(id, { resolve, reject, method }));
  }
  on(method, fn) { if (!this.handlers.has(method)) this.handlers.set(method, []); this.handlers.get(method).push(fn); }
  once(method, timeout = 15000) {
    return new Promise((resolve, reject) => {
      const t = setTimeout(() => reject(new Error('timeout waiting for ' + method)), timeout);
      const fn = (p) => { clearTimeout(t); this.handlers.set(method, (this.handlers.get(method) || []).filter((f) => f !== fn)); resolve(p); };
      this.on(method, fn);
    });
  }
  async eval(expression, { awaitPromise = true } = {}) {
    const r = await this.send('Runtime.evaluate', { expression, awaitPromise, returnByValue: true });
    if (r.exceptionDetails) throw new Error('eval failed: ' + (r.exceptionDetails.exception?.description || r.exceptionDetails.text));
    return r.result.value;
  }
  close() { try { this.ws.close(); } catch { /* closed */ } }
}

// Opens the first page target of a launched browser.
export async function pageSession(port) {
  for (let i = 0; i < 50; i++) {
    const list = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
    const page = list.find((t) => t.type === 'page');
    if (page) return Session.connect(page.webSocketDebuggerUrl);
    await sleep(100);
  }
  throw new Error('no page target');
}

export async function waitFor(session, expression, { timeout = 15000, interval = 100 } = {}) {
  const end = Date.now() + timeout;
  while (Date.now() < end) {
    try { if (await session.eval(expression)) return true; } catch { /* page navigating */ }
    await sleep(interval);
  }
  throw new Error('timed out waiting for: ' + expression);
}

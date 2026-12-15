// Loads the BUILT app (app/index.html) in jsdom with its real scripts: vendor/d3.min.js, data.js and the app code.
// Nothing is mocked except what jsdom lacks (layout, scrollTo, fetch over http is bridged to Node's fetch).
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { JSDOM, VirtualConsole } from 'jsdom';

export const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');
export const APP = path.join(ROOT, 'app');
export const rows = (rel) => JSON.parse(fs.readFileSync(path.join(ROOT, 'source', rel), 'utf8')).rows;
export const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

export async function waitFor(fn, { timeout = 8000, interval = 20, what = 'condition' } = {}) {
  const end = Date.now() + timeout;
  let last;
  while (Date.now() < end) {
    try { last = fn(); if (last) return last; } catch (e) { last = e; }
    await sleep(interval);
  }
  throw new Error('timed out waiting for ' + what + (last instanceof Error ? ': ' + last.message : ''));
}

// Opens a page. url defaults to app/index.html as a file; pass an http URL (stub server) for live mode.
// model: the remembered rules seeded before the app starts ('v1' or 'v5'; null for none, i.e. the helper's default).
// Live pages default to 'v1', so the tests written before expected points became the default keep the original ladder.
export async function open({ url, hash = '', file = 'index.html', width = 1400, options = {}, init = null, model } = {}) {
  const seed = model === undefined ? (url ? 'v1' : null) : model;
  const userInit = init;
  init = (w) => { if (seed) w.localStorage.setItem('ladder-model-2', seed); if (userInit) userInit(w); };
  const errors = [];
  const vc = new VirtualConsole();
  vc.on('error', (...a) => errors.push('console.error: ' + a.map((x) => (x && x.stack) || String(x)).join(' ')));
  vc.on('warn', (...a) => errors.push('console.warn: ' + a.map(String).join(' ')));
  vc.on('jsdomError', (e) => errors.push('jsdomError: ' + (e && (e.stack || e.message))));
  const target = url ? url + hash : pathToFileURL(path.join(APP, file)).href + hash;
  const beforeParse = (window) => {
    Object.defineProperty(window, 'innerWidth', { value: width, configurable: true });
    window.scrollTo = () => {};
    window.LADDER_OPTIONS = options;
    if (url) {   // jsdom has no fetch: bridge to Node's, resolving against the page and dropping jsdom's AbortSignal
      window.fetch = (input, init = {}) => { const { signal, ...rest } = init; return globalThis.fetch(new URL(String(input), window.location.href), rest); };
    }
    window.addEventListener('error', (ev) => errors.push('window.onerror: ' + (ev.error && ev.error.stack || ev.message)));
    if (init) init(window);          // e.g. seed localStorage before the app's scripts run
  };
  const dom = url
    ? await JSDOM.fromURL(target, { runScripts: 'dangerously', resources: 'usable', pretendToBeVisual: true, virtualConsole: vc, beforeParse })
    : new JSDOM(fs.readFileSync(path.join(APP, file), 'utf8'), { url: target, runScripts: 'dangerously', resources: 'usable', pretendToBeVisual: true, virtualConsole: vc, beforeParse });
  const { window } = dom;
  await new Promise((resolve) => (window.document.readyState === 'complete' ? resolve() : window.addEventListener('load', resolve)));
  await waitFor(() => window.document.documentElement.dataset.ready === '1' || window.document.documentElement.getAttribute('data-ready') === '1', { what: 'app ready' });
  const document = window.document;
  const $ = (s) => document.querySelector(s);
  const $$ = (s) => Array.from(document.querySelectorAll(s));
  const text = (s) => { const e = typeof s === 'string' ? $(s) : s; return e ? e.textContent.replace(/\s+/g, ' ').trim() : null; };
  const go = async (h) => { window.location.hash = h; await sleep(30); };
  const click = (el) => { (typeof el === 'string' ? $(el) : el).dispatchEvent(new window.MouseEvent('click', { bubbles: true, cancelable: true })); };
  const key = (k, target) => (target || document).dispatchEvent(new window.KeyboardEvent('keydown', { key: k, bubbles: true, cancelable: true }));
  const input = (el, value) => { const e = typeof el === 'string' ? $(el) : el; e.value = value; e.dispatchEvent(new window.Event('input', { bubbles: true })); };
  const change = (el, value) => { const e = typeof el === 'string' ? $(el) : el; e.value = value; e.dispatchEvent(new window.Event('change', { bubbles: true })); };
  return { dom, window, document, errors, $, $$, text, go, click, key, input, change, close: () => window.close() };
}

// Independent facts from the source JSON (not from the app's own code). `shown` is each player's label as the app
// shows it: the helper's "–" split of N (0 or 1 boxes in the latest week, or no box row for it), written out here
// on its own from the rule in server/README.md.
export const DASH = '–';
export function facts() {
  const players = rows('data/all/players.json');
  const LABELS = ['Must have', 'Buy', 'Trending', 'Watch', 'Hold', 'Sell', 'N', DASH];
  const latest = Math.max(...players.map((p) => p.results_through));
  const box = new Map(rows('data/all/boxes.json').filter((r) => r.gw === latest).map((r) => [r.id, r]));
  const shown = new Map(players.map((p) => [p.id, p.group === 'N' && !(box.has(p.id) && box.get(p.id).boxes >= 2) ? DASH : p.group]));
  const counts = Object.fromEntries(LABELS.map((l) => [l, players.filter((p) => shown.get(p.id) === l).length]));
  return { players, LABELS, counts, shown, nBeforeSplit: players.filter((p) => p.group === 'N').length, byId: new Map(players.map((p) => [p.id, p])), yours: players.filter((p) => p.yours === 'Yes') };
}
// The weakest-first order of a squad, written out independently: ruled out or a doubt of 25% or less first, then
// fewest boxes over three weeks, fewest points a game over three, fewest boxes in the latest week; ties keep order.
// the squad advice with the level (live data): ruled out first, then the lowest expected points over the next three
// (none counts as 0), then fewer points a game over the last three, then squad order
export function weakestByLevel(list) {
  const out = (p) => (p.avail === 'Out' || (/^\d+%$/.test(p.avail || '') && parseInt(p.avail, 10) <= 25) ? 0 : 1);
  const lvl = (p) => (typeof p.level === 'number' ? p.level : 0);
  return list.map((p, i) => ({ p, i })).sort((a, b) => out(a.p) - out(b.p) || lvl(a.p) - lvl(b.p) || (a.p.pts_3 || 0) - (b.p.pts_3 || 0) || a.i - b.i).map((x) => x.p);
}
export function weakestFirst(list) {
  const out = (p) => (p.avail === 'Out' || (/^\d+%$/.test(p.avail || '') && parseInt(p.avail, 10) <= 25) ? 0 : 1);
  return list.map((p, i) => ({ p, i })).sort((a, b) => out(a.p) - out(b.p) || (a.p.boxes_3wk || 0) - (b.p.boxes_3wk || 0) || (a.p.pts_3 || 0) - (b.p.pts_3 || 0)
    || (a.p.boxes || 0) - (b.p.boxes || 0) || a.i - b.i).map((x) => x.p);
}

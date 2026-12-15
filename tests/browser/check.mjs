// Real-browser check: loads the built app in headless Brave (over CDP), takes screenshots of every view at
// desktop (1400x1000) and phone (390x844) widths in both themes, plus an open player, and reports console
// errors, exceptions, requests that leave the machine, leftover skeletons and horizontal page scroll.
//
//   node browser/check.mjs [--out DIR] [--url BASE_URL] [--only ladder,player] [--themes dark,light] [--sizes desktop,phone]
//                          [--full] [--import 1234567,1414141] [--player 112] [--elite-player 400] [--refresh-first]
//
// --player sets the player opened on the player pages; --elite-player the one whose "Among top managers" block is shown. --refresh-first (served app only) starts one quick update on
// the helper (POST /api/refresh, as "Update now" does) and waits for it to finish before the pages are checked.
//
// BASE_URL defaults to the file:// URL of app/index.html. Pass http://127.0.0.1:PORT/ to check the served app; then
// the import pages run too: the import dialog, a refused link, each --import team id imported through the dialog
// (typed, submitted with Enter; once per run, later pages reuse the helper's stored copy), and the ladder with the
// first one active. Against the real helper each first import costs a few FPL requests. localStorage is cleared
// before every page so a squad chosen on one page never leaks into the next.
// Exit code 1 when any page has errors, external requests, skeletons or horizontal scroll.
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { launch, pageSession, waitFor } from './cdp.mjs';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');
const arg = (name, dflt) => { const i = process.argv.indexOf('--' + name); return i > 0 ? process.argv[i + 1] : dflt; };
const OUT = path.resolve(arg('out', path.join(os.tmpdir(), 'ladder-screens')));
const BASE = arg('url', pathToFileURL(path.join(ROOT, 'app', 'index.html')).href);
const FULL = process.argv.includes('--full');
const SIZES = { desktop: { width: 1400, height: 1000, mobile: false }, phone: { width: 390, height: 844, mobile: true } };
const HTTP = BASE.startsWith('http');
const IMPORTS = (arg('import', '1234567') || '').split(',').filter((x) => /^\d+$/.test(x)).map(Number);
const PLAYER = /^\d+$/.test(arg('player', '') || '') ? arg('player') : '112';
const PAST = /^\d+$/.test(arg('past', '') || '') ? Number(arg('past')) : 9;          // the past gameweek the time-travel pages show
const PLAYER2 = PLAYER === '411' ? '379' : '411';                                      // the second player of the compare page
const ELITE_PLAYER = /^\d+$/.test(arg('elite-player', '') || '') ? arg('elite-player') : '400';
const PAGES = {
  ladder: '#/ladder', squad: '#/squad', 'squad-season': '#/squad', explore: '#/explore', evidence: '#/evidence', player: '#/player/' + PLAYER,
  'player-lower': '#/player/' + PLAYER, 'player-n': '#/player/400', 'classic-ladder': 'classic/ladder.html', 'classic-squad': 'classic/squad.html',
  dashboard: '../dashboard.html', 'status-panel': '#/ladder', whattodo: '#/squad', 'evidence-ndash': '#/evidence', 'stepper-menu': '#/ladder',
};
const HTTP_ONLY = new Set(), FILE_ONLY = new Set(['dashboard', 'import-explain']);
PAGES['import-explain'] = '#/squad';
if (HTTP) {
  PAGES['import-dialog'] = '#/squad'; PAGES['import-error'] = '#/squad';
  for (const id of IMPORTS) PAGES['squad-' + id] = '#/squad';
  if (IMPORTS.length) PAGES['ladder-imported'] = '#/ladder';
  PAGES['ladder-past'] = '#/ladder?gw=' + PAST; PAGES['player-past'] = '#/player/' + PLAYER + '?gw=' + PAST;
  if (IMPORTS.length) PAGES['squad-past-imported'] = '#/squad';
  // the level and the experimental rules (live data only)
  Object.assign(PAGES, { 'ladder-v5': '#/ladder?model=v5', 'ladder-original': '#/ladder?model=v1', 'evidence-holdsell': '#/evidence', 'evidence-cold': '#/evidence', 'player-why': '#/player/' + PLAYER, 'player-why-v5': '#/player/' + PLAYER + '?model=v5', 'explore-level': '#/explore',
    'compare-level': '#/explore', 'whattodo-v5': '#/squad?model=v5', 'evidence-study': '#/evidence', 'evidence-forward': '#/evidence' });
  for (const k of ['ladder-v5', 'ladder-original', 'evidence-holdsell', 'evidence-cold', 'player-why', 'player-why-v5', 'explore-level', 'compare-level', 'whattodo-v5', 'evidence-study', 'evidence-forward']) HTTP_ONLY.add(k);
  // top managers (live data only; without their data each page shows the view's empty state)
  Object.assign(PAGES, { top: '#/top', 'top-squad': '#/top', 'top-core': '#/top', 'top-lists': '#/top', 'top-watch': '#/top', 'top-tier': '#/top?tier=top100', 'player-elite': '#/player/' + ELITE_PLAYER,
    'explore-elite': '#/explore?elite=core', 'evidence-elite': '#/evidence', 'squad-elite': '#/squad' });
  for (const k of ['top', 'top-squad', 'top-core', 'top-lists', 'top-watch', 'top-tier', 'player-elite', 'explore-elite', 'evidence-elite', 'squad-elite']) HTTP_ONLY.add(k);
  for (const k of Object.keys(PAGES)) if (k.startsWith('import-') || k.startsWith('squad-') || k === 'ladder-imported' || k.endsWith('-past')) HTTP_ONLY.add(k);
  HTTP_ONLY.delete('import-explain');
}

// real key presses and typing, so Enter really submits the form
const KEYS = { Enter: 13, Escape: 27 };
const press = async (s, key) => {
  const k = { key, code: key, windowsVirtualKeyCode: KEYS[key], nativeVirtualKeyCode: KEYS[key] };
  await s.send('Input.dispatchKeyEvent', { type: 'keyDown', ...k, ...(key === 'Enter' ? { text: '\r' } : {}) });
  await s.send('Input.dispatchKeyEvent', { type: 'keyUp', ...k });
};
const openImport = async (s) => {
  await s.eval("(document.getElementById('import-open').click(), true)");
  await waitFor(s, "document.activeElement && document.activeElement.id === 'import-link'");
};
const showSquad = async (s, id) => {
  const have = await s.eval(`fetch('/api/squads').then((r) => r.json()).then((d) => d.squads.some((x) => x.entry_id === ${id}))`);
  if (!have) {
    await openImport(s);
    await s.send('Input.insertText', { text: 'https://fantasy.premierleague.com/entry/' + id + '/event/12' });
    await press(s, 'Enter');
  } else {
    await s.eval(`(location.hash = '#/squad/${id}', true)`);
  }
  await waitFor(s, `location.hash === '#/squad/${id}' && !document.getElementById('import-dialog') && !document.getElementById('squad-banner').hidden && !!document.getElementById('squad-heading')`, { timeout: 45000 });
  await s.eval('window.scrollTo(0, 0), true');
};
// extra steps after load, for views that need scrolling or opening to be seen
const ACTIONS = {
  'player-lower': "(() => { for (const s of ['.drawer-body', '.drawer']) { const b = document.querySelector(s); if (b) b.scrollTop = 700; } return true; })()",
  'squad-season': "(() => { const s = document.getElementById('season'); if (s) s.scrollIntoView({ block: 'start' }); return true; })()",
  'status-panel': "(document.getElementById('status-pill').click(), true)",
  whattodo: "(() => { const s = document.getElementById('todo'); if (s) s.scrollIntoView({ block: 'start' }); return true; })()",
  'evidence-ndash': "(() => { const s = document.getElementById('ev-n-dash'); if (s) s.scrollIntoView({ block: 'start' }); return true; })()",
  'stepper-menu': async (s) => {          // the stepper is enabled once the live data with its history is in
    if (HTTP) await waitFor(s, "!document.getElementById('gw-menu-btn').disabled", { timeout: 30000 });
    await s.eval("(() => { const b = document.getElementById('gw-menu-btn'); if (b && !b.disabled) b.click(); return true; })()");
  },
  'ladder-past': async (s) => { await waitFor(s, "!document.getElementById('past-banner').hidden && (document.getElementById('brief-eyebrow') || {}).textContent === 'As it stood after GW" + PAST + "'", { timeout: 30000 }); },
  'player-past': async (s) => {
    await waitFor(s, "!document.getElementById('past-banner').hidden && !!document.querySelector('#drawer .chart-points')", { timeout: 30000 });
    await s.eval("(() => { for (const q of ['.drawer-body', '.drawer']) { const b = document.querySelector(q); if (b) b.scrollTop = 520; } return true; })()");
  },
  'squad-past-imported': async (s) => {
    await showSquad(s, IMPORTS[0]);
    await s.eval("(location.hash = '#/squad/" + IMPORTS[0] + "?gw=" + PAST + "', true)");
    await waitFor(s, "!document.getElementById('past-banner').hidden && (!!document.getElementById('pitch') || (document.getElementById('no-squad') || {}).dataset && document.getElementById('no-squad').dataset.state !== 'loading')", { timeout: 45000 });
    await s.eval('window.scrollTo(0, 0), true');
  },
  'import-explain': "(document.getElementById('import-open').click(), true)",
  'ladder-v5': async (s) => { await waitFor(s, "window.Ladder.store.isV5()", { timeout: 30000 }); },
  'ladder-original': async (s) => { await waitFor(s, "window.Ladder.store.isLive() && !window.Ladder.store.isV5() && !document.getElementById('model-tag').hidden", { timeout: 30000 }); },
  'player-why': async (s) => {
    await waitFor(s, "!!document.getElementById('drawer-level')", { timeout: 30000 });
    await s.eval("(() => { const el = document.getElementById('drawer-level'); if (el) el.scrollIntoView({ block: 'start' }); return true; })()");
  },
  'player-why-v5': async (s) => {
    await waitFor(s, "window.Ladder.store.isV5() && !!document.getElementById('drawer-level')", { timeout: 30000 });
    await s.eval("(() => { const el = document.getElementById('drawer-level'); if (el) el.scrollIntoView({ block: 'start' }); return true; })()");
  },
  'explore-level': async (s) => {
    await waitFor(s, "!!document.querySelector('#xtable [data-sort=\"level\"]')", { timeout: 30000 });
    await s.eval("(document.querySelector('#xtable [data-sort=\"level\"]').click(), true)");
  },
  'compare-level': async (s) => {
    await waitFor(s, "window.Ladder.store.hasLevel()", { timeout: 30000 });
    await s.eval("(() => { const c = window.Ladder.views.explore.compare; c.clear(); c.toggle(" + PLAYER + "); c.toggle(" + PLAYER2 + "); window.Ladder.app.rerender(); return true; })()");
    await waitFor(s, "!!document.getElementById('open-compare') && !document.getElementById('open-compare').disabled");
    await s.eval("(document.getElementById('open-compare').click(), true)");
    await waitFor(s, "!!document.querySelector('#compare .cmp-level')");
  },
  'whattodo-v5': async (s) => {
    await waitFor(s, "window.Ladder.store.isV5() && !!document.getElementById('todo')", { timeout: 30000 });
    await s.eval("(document.getElementById('todo').scrollIntoView({ block: 'start' }), window.scrollBy(0, -84), true)");
  },
  'evidence-study': async (s) => {
    await waitFor(s, "!!document.getElementById('ev-study')", { timeout: 30000 });
    await s.eval("(document.getElementById('ev-study').scrollIntoView({ block: 'start' }), window.scrollBy(0, -84), true)");
  },
  'evidence-holdsell': async (s) => {
    await waitFor(s, "!!document.getElementById('ev-study')", { timeout: 30000 });
    await s.eval("(() => { const el = document.getElementById('ev-holdsell') || document.getElementById('ev-study'); el.scrollIntoView({ block: 'start' }); window.scrollBy(0, -84); return true; })()");
  },
  'evidence-cold': async (s) => {
    await waitFor(s, "!!document.getElementById('ev-study')", { timeout: 30000 });
    await s.eval("(() => { const el = document.getElementById('ev-cold') || document.getElementById('ev-study'); el.scrollIntoView({ block: 'start' }); window.scrollBy(0, -84); return true; })()");
  },
  'evidence-forward': async (s) => {
    await waitFor(s, "!!document.getElementById('ev-forward')", { timeout: 30000 });
    await s.eval("(document.getElementById('ev-forward').scrollIntoView({ block: 'start' }), window.scrollBy(0, -84), true)");
  },
  top: async (s) => { await waitFor(s, "!!(document.getElementById('top-head') || document.getElementById('top-empty'))", { timeout: 30000 }); },
  'top-squad': async (s) => {
    await waitFor(s, "!!(document.getElementById('top-yours') || document.getElementById('top-empty'))", { timeout: 30000 });
    await s.eval("(() => { const el = document.getElementById('top-yours'); if (el) { el.scrollIntoView({ block: 'start' }); window.scrollBy(0, -84); } return true; })()");
  },
  'top-core': async (s) => {
    await waitFor(s, "!!(document.getElementById('top-core') || document.getElementById('top-empty'))", { timeout: 30000 });
    await s.eval("(() => { const el = document.getElementById('top-core'); if (el) { el.scrollIntoView({ block: 'start' }); window.scrollBy(0, -84); } return true; })()");
  },
  'top-lists': async (s) => {
    await waitFor(s, "!!(document.getElementById('top-rising') || document.getElementById('top-empty'))", { timeout: 30000 });
    await s.eval("(() => { const el = document.getElementById('top-rising'); if (el) { el.scrollIntoView({ block: 'start' }); window.scrollBy(0, -84); } return true; })()");
  },
  'top-watch': async (s) => {
    await waitFor(s, "!!(document.getElementById('top-watch') || document.getElementById('top-empty'))", { timeout: 30000 });
    await s.eval("(() => { const el = document.getElementById('top-watch'); if (el) { el.scrollIntoView({ block: 'start' }); window.scrollBy(0, -84); } return true; })()");
  },
  'top-tier': async (s) => { await waitFor(s, "!!(document.querySelector('#top-tiers [aria-current]') || document.getElementById('top-empty'))", { timeout: 30000 }); },
  'player-elite': async (s) => {
    await waitFor(s, "window.Ladder.store.isLive() && !!document.querySelector('#drawer .drawer-body')", { timeout: 30000 });
    await s.eval("(() => { const el = document.getElementById('drawer-elite'); if (el) el.scrollIntoView({ block: 'start' }); return true; })()");
  },
  'explore-elite': async (s) => {
    await waitFor(s, "window.Ladder.store.isLive() && !!document.getElementById('xtable')", { timeout: 30000 });
    await s.eval("(() => { const b = document.querySelector('#xtable [data-sort=\"elite_own\"]'); if (b) b.click(); return true; })()");
  },
  'evidence-elite': async (s) => {
    await waitFor(s, "!!document.getElementById('ev-elite')", { timeout: 30000 });
    await s.eval("(document.getElementById('ev-elite').scrollIntoView({ block: 'start' }), window.scrollBy(0, -84), true)");
  },
  'squad-elite': async (s) => { await waitFor(s, "window.Ladder.store.isLive() && !!document.getElementById('squad-heading')", { timeout: 30000 }); },
  'import-dialog': async (s) => { await openImport(s); await s.send('Input.insertText', { text: 'fantasy.premierleague.com/entry/' + (IMPORTS[0] || 1234567) + '/event/12' }); },
  'import-error': async (s) => {
    await openImport(s);
    await s.send('Input.insertText', { text: 'https://example.com/team/' + (IMPORTS[0] || 1234567) });     // refused by the helper itself: no FPL request
    await press(s, 'Enter');
    await waitFor(s, "!!(document.getElementById('import-error') || {}).textContent && !document.getElementById('import-submit').disabled");
  },
  'ladder-imported': async (s) => {
    await showSquad(s, IMPORTS[0]);
    await s.eval("(location.hash = '#/ladder', true)");
    await waitFor(s, "document.documentElement.dataset.view === 'ladder' && !!document.querySelector('.brief-squad-name')");
  },
};
for (const id of IMPORTS) ACTIONS['squad-' + id] = (s) => showSquad(s, id);
// the browser logs every non-2xx answer; the refused link is the point of that page
const EXPECTED = { 'import-error': /^Failed to load resource: the server responded with a status of 400 \(Bad Request\) http:\/\/127\.0\.0\.1:\d+\/api\/squads\/import$/ };
const only = (arg('only', '') || '').split(',').filter(Boolean);
const themes = (arg('themes', 'dark,light')).split(',');
const sizes = (arg('sizes', 'desktop,phone')).split(',');
fs.mkdirSync(OUT, { recursive: true });

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const urlFor = (key) => {
  const p = PAGES[key];
  if (p.startsWith('#')) return BASE.replace(/#.*$/, '') + p;
  return new URL(p, BASE.replace(/index\.html(#.*)?$/, '').replace(/#.*$/, '')).href;
};

const profile = fs.mkdtempSync(path.join(os.tmpdir(), 'ladder-brave-'));
fs.mkdirSync(path.join(profile, 'home'), { recursive: true });   // keep the throwaway browser out of the real home folder
const browser = await launch({ userDataDir: path.join(profile, 'data'), env: { HOME: path.join(profile, 'home') } });
const results = [];
let failed = false;
try {
  const s = await pageSession(browser.port);
  const events = [];
  s.on('Runtime.exceptionThrown', (p) => events.push({ kind: 'exception', text: p.exceptionDetails.exception?.description || p.exceptionDetails.text }));
  s.on('Runtime.consoleAPICalled', (p) => { if (p.type === 'error' || p.type === 'warning' || p.type === 'assert') events.push({ kind: 'console.' + p.type, text: p.args.map((a) => a.value ?? a.description ?? '').join(' ') }); });
  s.on('Log.entryAdded', (p) => { if (p.entry.level === 'error' || p.entry.level === 'warning') events.push({ kind: 'log.' + p.entry.level, text: p.entry.text + (p.entry.url ? ' ' + p.entry.url : '') }); });
  s.on('Network.requestWillBeSent', (p) => { const u = p.request.url; if (!/^(file|data|blob|about):/.test(u) && !(BASE.startsWith('http') && u.startsWith(new URL(BASE).origin))) events.push({ kind: 'external-request', text: u }); });
  await s.send('Page.enable'); await s.send('Runtime.enable'); await s.send('Log.enable'); await s.send('Network.enable');
  if (HTTP && process.argv.includes('--refresh-first')) {      // one quick update on the helper, from the page (same origin)
    await s.send('Page.navigate', { url: BASE });
    await waitFor(s, "document.documentElement.dataset.ready === '1'", { timeout: 20000 });
    const status = "fetch('/api/status', { cache: 'no-store' }).then((r) => r.json())";
    const before = await s.eval(status + '.then((d) => (d.data && d.data.fetched_at) || null)');
    const code = await s.eval("fetch('/api/refresh', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ deep: false }) }).then((r) => r.status)");
    console.log(`refresh-first: POST /api/refresh answered ${code}; last result before: ${before}`);
    const t0 = Date.now();
    await waitFor(s, `${status}.then((d) => d.state !== 'refreshing' && (((d.data && d.data.fetched_at) || null) !== ${JSON.stringify(before)} || d.state === 'error'))`, { timeout: 20 * 60000, interval: 3000 });
    const after = await s.eval(status);
    console.log(`refresh-first: done in ${Math.round((Date.now() - t0) / 1000)} s; state ${after.state}; data ${JSON.stringify(after.data)}${after.error ? '; error ' + after.error : ''}`);
    events.length = 0;
  }
  for (const theme of themes) {
    await s.send('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-color-scheme', value: theme }, { name: 'prefers-reduced-motion', value: 'reduce' }] });
    for (const size of sizes) {
      const vp = SIZES[size];
      await s.send('Emulation.setDeviceMetricsOverride', { width: vp.width, height: vp.height, deviceScaleFactor: 1, mobile: vp.mobile });
      await s.send('Emulation.setTouchEmulationEnabled', { enabled: vp.mobile });
      for (const key of Object.keys(PAGES)) {
        if (only.length && !only.includes(key)) continue;
        if ((FILE_ONLY.has(key) && HTTP) || (HTTP_ONLY.has(key) && !HTTP)) continue;   // the server only serves app/; imports need it
        events.length = 0;
        await s.send('Page.navigate', { url: 'about:blank' });
        if (HTTP) await s.send('Storage.clearDataForOrigin', { origin: new URL(BASE).origin, storageTypes: 'local_storage' });
        await sleep(50);
        await s.send('Page.navigate', { url: urlFor(key) });
        const classic = key.startsWith('classic');
        await waitFor(s, "document.documentElement.dataset.ready === '1'", { timeout: 20000 });
        await s.eval('document.fonts ? document.fonts.ready.then(() => true) : true');
        // served by a helper: wait until the first status check is done and any live result is in (it can be several MB)
        if (HTTP && !classic) await waitFor(s, "(() => { const L = window.Ladder, lv = L && L.live; if (!lv || lv.state === 'connecting') return false; const sv = lv.server; return !sv || sv.source !== 'live' || L.store.isLive() || !!lv.dataError; })()", { timeout: 30000 }).catch(() => {});
        if (typeof ACTIONS[key] === 'function') await ACTIONS[key](s);
        else if (ACTIONS[key]) await s.eval(ACTIONS[key]);
        await sleep(350);
        const facts = await s.eval(`(() => {
          const de = document.documentElement;
          return { theme: de.getAttribute('data-theme'), view: de.dataset.view || null,
            scrollW: de.scrollWidth, clientW: de.clientWidth, height: Math.max(de.scrollHeight, document.body.scrollHeight),
            skeletons: document.querySelectorAll('.dash-skeleton').length,
            // fixed layers (dialog, indicator, toasts, status panel) do not widen the page, so check them against the viewport
            wide: Array.from(document.querySelectorAll('.dialog, .dialog *, .viewing, .toast, .popover:not([hidden]), .popover:not([hidden]) *')).filter((e) => { const r = e.getBoundingClientRect(); return r.width > 0 && (r.right > innerWidth + 1 || r.left < -1); }).map((e) => e.tagName.toLowerCase() + (e.id ? '#' + e.id : '') + '.' + String(e.className).trim().split(/\\s+/)[0]).slice(0, 5),
            title: document.title, pill: (document.getElementById('status-pill') || {}).textContent || null,
            drawer: !!document.getElementById('drawer') && !document.getElementById('drawer').hidden,
            fonts: document.fonts ? Array.from(document.fonts).filter((f) => f.status === 'loaded').map((f) => f.family + ' ' + f.weight).join(', ') : null,
            classicErrors: (document.getElementById('classic-errors') || {}).textContent || null };
        })()`);
        const base = `${key}-${size}-${theme}`;
        const shot = await s.send('Page.captureScreenshot', { format: 'png' });
        fs.writeFileSync(path.join(OUT, base + '.png'), Buffer.from(shot.data, 'base64'));
        if (FULL) {
          const m = await s.send('Page.getLayoutMetrics');
          const h = Math.min(16000, Math.ceil(m.cssContentSize.height));
          const full = await s.send('Page.captureScreenshot', { format: 'png', captureBeyondViewport: true, clip: { x: 0, y: 0, width: vp.width, height: h, scale: 1 } });
          fs.writeFileSync(path.join(OUT, base + '-full.png'), Buffer.from(full.data, 'base64'));
        }
        const problems = [];
        if (facts.scrollW > facts.clientW + 1) problems.push(`horizontal scroll: ${facts.scrollW} > ${facts.clientW}`);
        if (facts.skeletons) problems.push(`${facts.skeletons} skeletons left`);
        if (facts.wide && facts.wide.length) problems.push('wider than the viewport: ' + facts.wide.join(', '));
        if (facts.classicErrors) problems.push('classic page error: ' + facts.classicErrors);
        for (const e of events) if (!(EXPECTED[key] && EXPECTED[key].test(e.text))) problems.push(`${e.kind}: ${e.text}`);
        if (problems.length) failed = true;
        results.push({ page: key, size, theme, file: path.join(OUT, base + '.png'), facts, problems });
        console.log(`${problems.length ? 'FAIL' : 'ok  '} ${base.padEnd(30)} theme=${facts.theme} h=${facts.height} ${facts.pill ? '| ' + facts.pill.replace(/\s+/g, ' ').slice(0, 60) : ''}${problems.length ? '\n       ' + problems.join('\n       ') : ''}`);
        if (!classic && key === 'ladder' && size === 'desktop' && theme === themes[0]) console.log('       fonts loaded: ' + facts.fonts);
      }
    }
  }
  s.close();
} finally {
  await browser.close();
  fs.rmSync(profile, { recursive: true, force: true });
}
fs.writeFileSync(path.join(OUT, 'report.json'), JSON.stringify(results, null, 2));
console.log(`\n${results.length} pages checked, ${results.filter((r) => r.problems.length).length} with problems. Screenshots: ${OUT}`);
process.exit(failed ? 1 : 0);

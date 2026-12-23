// Top managers: the view, its header and
// its states (full, partial backfill, stale, still filling, absent, a past gameweek, file mode), the observed sections
// (Core by position, Rising, Dropping) apart from the prediction (Watch, possible drops), the squad against theirs, the
// tier switch, the player card block, Explore's columns and filter, the chips' figure, the one-line headline on
// This week, the summary on How it works, and the wording (nothing pushy or imperative).
// The stub sends what server/elite.py sends (percentages, elite null for players not held, nested history rows).
// Expected values are computed here from the stub's rows (tests/fixtures/elite-stub.mjs), never from the app's code.
import { test, describe, before, after } from 'node:test';
import assert from 'node:assert/strict';
import { open, sleep, waitFor } from './helpers.mjs';
import { startStub, livePayload, EVIL_NAME } from '../fixtures/stub-server.mjs';
import { ELITE_ROLES, ELITE_ZERO_ID, ELITE_NULL_GONE_ID, ELITE_NULL_WATCH_ID, ELITE_TIERS, ELITE_PANEL, ELITE_RULE, ELITE_WATCH_SUMMARY, ELITE_DROP_SUMMARY, ELITE_SYNC_ERROR } from '../fixtures/elite-stub.mjs';

const OPTS = { heartbeatMs: 120, pollMs: 50, recheckMs: 300, maxBackoffMs: 200, offlineAfter: 3 };
const post = async (S, what) => (await fetch(S.url + '__stub/' + what, { method: 'POST' })).json();
const POS = ['GKP', 'DEF', 'MID', 'FWD'];
// the groups offered (the "_prev" check groups are left out) and their names in the app
const NAMES = { all: 'All top 0.1%', top1000: 'Top 1,000', top100: 'Top 100', proven_top1k_x1: 'Proven: top 1k once', proven_top10k_x2: 'Proven: top 10k twice', proven_top100k_x3: 'Proven: top 100k 3+ times' };
const SHOWN = ELITE_TIERS.filter((t) => !/_prev$/.test(t.id));
const pct = (share, d = 0) => (d ? (Math.round(share * 1000) / 10).toFixed(1) : String(Math.round(share * 100))) + '%';
const signed = (share) => { const p = Math.round(share * 100); return p > 0 ? '+' + p : p < 0 ? '−' + Math.abs(p) : '±0'; };
const plural = (n, w) => n + ' ' + w + (n === 1 ? '' : 's');
const cap = (s) => s.charAt(0).toUpperCase() + s.slice(1);
const live = (P) => waitFor(() => P.$('#status-pill').classList.contains('is-live'), { what: 'live data' });
const viewIs = (P, v) => waitFor(() => P.document.documentElement.dataset.view === v, { what: 'view ' + v }).catch((e) => { throw new Error(e.message + ' (view is ' + P.document.documentElement.dataset.view + ')'); });
const ids = (els) => els.map((e) => Number(e.dataset.id));

// one payload per mode, and what the tests read from it (shares = the helper's percentages / 100)
function facts(mode) {
  const pay = livePayload({ elite: mode });
  const rows = pay.datasets.players.rows, by = new Map(rows.map((r) => [r.id, r]));
  const hist = pay.datasets.elite_history.rows, mine = new Set(pay.datasets.myteam.rows.map((r) => r.id));
  const done = pay.elite_meta.coverage.filter((c) => c.labelled).map((c) => c.gw);
  return { pay, rows, by, hist, mine, done, meta: pay.elite_meta, G: pay.elite_meta.latest_gw, history: pay.datasets.history.rows };
}
const F = facts('full');
const fig = (r, tier, k) => (r.elite && r.elite[tier] && r.elite[tier][k] != null ? r.elite[tier][k] / 100 : null);
const own = (r, tier = 'all') => fig(r, tier, 'own') || 0;

// the label in a group: the helper's elite_label for the default group; for another, the helper's rule (server/elite.py
// label()) written out here on that group's own figures
function labelIn(r, tier) {
  if (tier === 'all') return r.elite_label;
  const e = r.elite && r.elite[tier];
  if (!e) return null;
  const o = e.own, prev = e.own_prev, ch = e.change, crossed = prev != null && [5, 10, 20, 30].some((x) => prev < x && x <= o);
  if (ch != null && ch <= -5) return o >= 30 ? 'Core, falling' : 'Dropping';
  if ((o < 30 || (prev != null && prev < 30)) && ch != null && (ch >= 5 || crossed)) return 'Rising';
  return o >= 30 ? 'Core' : null;
}
// Core = owned by 30%+ of the group
const coreIn = (f, tier) => f.rows.filter((r) => own(r, tier) >= 0.3).sort((a, b) => own(b, tier) - own(a, tier) || a.id - b.id);
// his share at each complete gameweek, 0 where the history has no row for him
function series(f, id, tier = 'all') {
  const by = new Map(f.hist.filter((r) => r.id === id).map((r) => [r.gw, r]));
  return f.done.map((g) => ({ gw: g, y: by.get(g) && by.get(g).elite[tier] ? by.get(g).elite[tier].own / 100 : 0 }));
}
const peakOf = (f, r, tier = 'all') => (fig(r, tier, 'peak_own') != null ? fig(r, tier, 'peak_own') : Math.max(0, ...series(f, r.id, tier).map((x) => x.y)));
function sincePeak(f, id, tier = 'all') {
  const s = series(f, id, tier);
  if (s.length < 2) return null;
  let peak = s[0];
  for (const x of s) if (x.y >= peak.y) peak = x;
  const last = s[s.length - 1];
  return peak.gw < last.gw && last.y < peak.y ? last.gw - peak.gw : null;
}
// the squad against theirs, from the rows: owned and missing core; selling (Dropping or Core, falling); gone (under 3%
// now after a peak of 10%+); rare (the rest under 3%)
function versus(f, tier = 'all') {
  const core = coreIn(f, tier), mine = f.rows.filter((r) => f.mine.has(r.id));
  const byOwn = (a, b) => own(a, tier) - own(b, tier) || a.id - b.id;
  const selling = mine.filter((r) => ['Dropping', 'Core, falling'].includes(labelIn(r, tier))).sort(byOwn);
  const gone = mine.filter((r) => !selling.includes(r) && own(r, tier) < 0.03 && peakOf(f, r, tier) >= 0.1).sort(byOwn);
  const rare = mine.filter((r) => !selling.includes(r) && !gone.includes(r) && own(r, tier) < 0.03).sort(byOwn);
  return { core, owned: core.filter((r) => f.mine.has(r.id)), missing: core.filter((r) => !f.mine.has(r.id)), selling, gone, rare };
}
function headline(x) {
  let s = 'You own ' + x.owned.length + ' of their ' + x.core.length + ' core players';
  if (x.selling.length) s += '; ' + x.selling.length + ' of your players ' + (x.selling.length === 1 ? 'is' : 'are') + ' being sold by them';
  if (x.gone.length) s += x.selling.length ? ', and they no longer hold ' + x.gone.length + ' more' : '; they no longer hold ' + x.gone.length + ' of your players';
  return s + '.';
}
const change = (r) => fig(r, 'all', 'change') || 0;
const rising = (f) => f.rows.filter((r) => r.elite_label === 'Rising').concat(f.rows.filter((r) => r.elite_label !== 'Rising' && own(r) >= 0.3 && r.elite.all.weeks_core === 1))
  .sort((a, b) => change(b) - change(a) || a.id - b.id);
const dropping = (f) => f.rows.filter((r) => ['Dropping', 'Core, falling'].includes(r.elite_label)).sort((a, b) => change(a) - change(b) || a.id - b.id);
const watchIds = (f) => f.rows.filter((r) => r.elite_watch && r.elite_watch.flag === true).sort((a, b) => b.elite_watch.crowd_buy_share - a.elite_watch.crowd_buy_share || a.id - b.id).map((r) => r.id);
const dropIds = (f) => f.rows.filter((r) => r.elite_watch && r.elite_watch.drop_flag === true).sort((a, b) => own(b) - own(a) || a.id - b.id).map((r) => r.id);

// Advice wording: no "must"/"should" and no sentence that starts with an order. The ladder's own labels, shown small
// for context, are names (Must have, Buy, Sell), not advice, so they are left out of the check.
const PUSHY = /\b(must|should|need to|needs to|have to|has to|ought to|don['’]t miss)\b|(^|[.!?:;—]\s*)(Buy|Sell|Get|Drop|Keep|Transfer|Bring|Consider|Avoid|Add|Remove|Replace|Swap|Take|Captain|Bench|Hold|Act|Move)\b/;
function calm(el, where) {
  assert.ok(el, where + ': element missing');
  const c = el.cloneNode(true);
  for (const x of c.querySelectorAll('.top-context, .badge, .sr-only')) x.remove();
  for (const x of c.querySelectorAll('*')) x.insertAdjacentText('beforebegin', ' ');    // block boundaries are word boundaries
  const t = c.textContent.replace(/\s+/g, ' ').trim(), m = PUSHY.exec(t);
  assert.equal(m, null, where + ': "' + (m ? t.slice(Math.max(0, m.index - 70), m.index + 40) : '') + '"');
}

describe('Top managers with the full data (stub scenario elite)', () => {
  let S, P;
  before(async () => { S = await startStub({ scenario: 'elite' }); P = await open({ url: S.url, options: OPTS, model: null }); await live(P); });
  after(async () => { if (P) P.close(); if (S) await S.close(); });

  test('the stub has the roles these tests rely on', () => {
    const x = versus(F);
    assert.deepEqual(x.owned.map((r) => r.id).sort((a, b) => a - b), ELITE_ROLES.coreMine.concat(ELITE_ROLES.coreFallingMine).sort((a, b) => a - b));
    assert.deepEqual(x.missing.map((r) => r.id).sort((a, b) => a - b), ELITE_ROLES.coreMissing.slice().sort((a, b) => a - b));
    assert.deepEqual(x.selling.map((r) => r.id).sort(), ELITE_ROLES.coreFallingMine.concat(ELITE_ROLES.droppingMine).sort());
    assert.deepEqual(x.gone.map((r) => r.id).sort(), ELITE_ROLES.goneMine.slice().sort());
    assert.deepEqual(x.rare.map((r) => r.id).sort(), ELITE_ROLES.rareMine.slice().sort());
    assert.equal(F.by.get(ELITE_NULL_GONE_ID).elite, null, 'a player no longer held comes without figures');
    assert.equal(F.by.get(ELITE_ZERO_ID).elite, null);
    assert.equal(F.by.get(542).elite_label, 'Rising', 'newly Core is labelled Rising');
    assert.notDeepEqual(coreIn(F, 'top100').map((r) => r.id).sort(), coreIn(F, 'all').map((r) => r.id).sort(), 'the groups disagree on core');
  });

  test('it is the fourth page; the home page stays This week whatever data is in', async () => {
    await viewIs(P, 'squad');
    assert.equal(P.window.location.hash, '');
    P.key('4'); await viewIs(P, 'top');
    assert.equal(P.window.location.hash, '#/top');
    assert.equal(P.text('#view-title'), 'Top managers');
    assert.equal(P.text('#view-sub'), 'What the top 0.1% hold, as of the GW' + F.G + ' deadline');
    assert.deepEqual(P.$$('.rail .nav a').map((a) => a.dataset.nav), ['squad', 'ladder', 'season', 'top', 'evidence']);
    assert.deepEqual(P.$$('.rail .nav kbd').map((k) => k.textContent), ['1', '2', '3', '4', '5']);
    assert.deepEqual(P.$$('.tabbar a').map((a) => a.dataset.nav), ['squad', 'ladder', 'season', 'top', 'evidence']);
    assert.equal(P.$('.rail .nav [data-nav="top"]').getAttribute('aria-current'), 'page');
    assert.equal(P.$('.brand').getAttribute('href'), '#/');
    await P.go('#/'); await viewIs(P, 'squad');
  });

  test('the header: who, as of which deadline, how fresh, which group, how they were picked, what the labels mean', async () => {
    await P.go('#/top'); await viewIs(P, 'top');
    assert.equal(P.text('#top-title'), 'The top 0.1%: ' + ELITE_PANEL.toLocaleString('en-GB') + ' managers');
    assert.equal(P.$('#top-title').getAttribute('title'), cap(ELITE_RULE));
    assert.equal(P.text('#top-asof'), 'Squads as of the GW' + F.G + ' deadline — public only after each deadline.');
    assert.equal(P.text('#top-sync'), 'Synced 5 hours ago; the collector wrote it 5 hours ago.');
    assert.equal(P.$('#top-sync').classList.contains('is-warn'), false);
    assert.equal(P.$('#top-fill'), null, 'no progress once the season is filled');
    assert.deepEqual(P.$$('#top-tiers a').map((a) => [a.dataset.tier, a.firstChild.textContent, a.querySelector('small').textContent, a.getAttribute('title')]),
      SHOWN.map((t) => [t.id, NAMES[t.id], t.members.toLocaleString('en-GB'), cap(t.definition)]));
    assert.deepEqual(P.$$('#top-tiers a[aria-current]').map((a) => a.dataset.tier), ['all']);
    assert.equal(P.text('#top-hindsight'), cap(ELITE_RULE) + '. Thresholds provisional.');
    const defs = P.$$('#top-defs li').map((li) => li.textContent);
    assert.deepEqual(defs.slice(0, 4), ['Core: owned by 30%+ of the group’s squads.', 'Rising: not Core, or newly Core, and up 5+ points or crossing 5/10/20/30% at the last deadline.',
      'Dropping: down 5+ points at the last deadline.', 'Core, falling: down 5+ points but still 30%+.']);
    assert.ok(defs[4].includes('the “core for” count shows it') && !defs.join(' ').includes('weeks_core') && !defs.join(' ').includes('tier'));
    assert.equal(defs[5], 'Watch (a prediction): the crowd bought him (0.5%+ of all managers in the last transfer window) and his FPL form is 5.0+, while under 40% of top managers hold him.');
  });

  test('Core: by position, most owned first, each with bar, change, weeks core, started, captained, price, next fixture, the squad mark', async () => {
    const core = coreIn(F, 'all');
    for (const pos of POS) assert.deepEqual(ids(P.$$('#top-core .top-pos[data-pos="' + pos + '"] .erow')), core.filter((r) => r.pos === pos).map((r) => r.id), pos);
    for (const r of core) {
      const li = P.$('#top-core .erow[data-id="' + r.id + '"]'), e = r.elite.all, t = P.text(li);
      assert.equal(P.text(li.querySelector('.erow-own')), pct(own(r)), r.player + ' share');
      assert.equal(P.text(li.querySelector('.elite-chg')), signed(e.change / 100), r.player + ' change');
      assert.ok(li.querySelector('.ebar i'), r.player + ' bar');
      assert.ok(t.includes(e.weeks_core === 1 ? 'new in their core' : 'core for ' + plural(e.weeks_core, 'gameweek')), r.player + ' weeks core: ' + t);
      assert.ok(t.includes('started by ' + pct(e.start / 100)), r.player + ' started');
      assert.equal(t.includes('captained by'), e.capt / 100 >= 0.005, r.player + ' captained');
      if (e.capt / 100 >= 0.005) assert.ok(t.includes('captained by ' + pct(e.capt / 100)));
      assert.ok(P.text(li.querySelector('.erow-meta')).endsWith('£' + r.price.toFixed(1) + 'm'), r.player + ' price');
      assert.ok(li.querySelector('.erow-head .fx'), r.player + ' next fixture');
      assert.equal(!!li.querySelector('.top-owned'), F.mine.has(r.id), r.player + ' squad mark');
      const b = li.querySelector('.elite-badge');
      assert.equal(b.firstChild.nextSibling.textContent, r.elite_label, r.player + ' label');
      assert.ok(b.classList.contains('is-observed') && !b.classList.contains('is-predicted'));
    }
  });

  test('their most-owned 15 (the helper\'s template), by position, under Core', () => {
    const t = F.pay.elite_squad_template;
    assert.equal(P.text('#top-template summary'), 'Their most-owned 15 at the GW' + t.gw + ' deadline');
    assert.deepEqual(P.$$('#top-template li').map((li) => li.textContent),
      POS.map((pos) => pos + ' ' + t.players.filter((x) => x.pos === pos).map((x) => x.player + ' ' + pct(x.own / 100)).join(', ')));
    assert.equal(t.players.length, 15);
  });

  test('Rising and Dropping: who joined and who left at the last deadline, from and to, the shares that moved, the market before', async () => {
    assert.deepEqual(ids(P.$$('#top-rising .erow')), rising(F).map((r) => r.id));
    for (const r of rising(F)) {
      const t = P.text(P.$('#top-rising .erow[data-id="' + r.id + '"]')), e = r.elite.all;
      assert.ok(t.includes(pct(e.own_prev / 100) + ' → ' + pct(e.own / 100)), r.player + ': ' + t);
      assert.ok(t.includes('bought by ' + pct(e.in / 100) + ' of them'), r.player + ' bought');
      if (e.weeks_core === 1) assert.ok(t.includes('new in their core'));
      // the market before: crowd ownership and price, latest history row up to the deadline against two gameweeks before
      const hs = F.history.filter((h) => h.id === r.id && h.gw <= F.G).sort((a, b) => a.gw - b.gw), b = hs[hs.length - 1], a = hs.find((h) => h.gw >= b.gw - 2 && h.gw < b.gw);
      const dp = Math.round((b.price - a.price) * 10) / 10;
      assert.ok(t.includes('before that: all managers ' + pct(a.own_all / 100, 1) + ' → ' + pct(b.own_all / 100, 1) + ', ' + (Math.abs(dp) < 0.05 ? 'price unchanged' : 'price +£' + dp.toFixed(1) + 'm')), r.player + ' market: ' + t);
    }
    assert.deepEqual(ids(P.$$('#top-dropping .erow')), dropping(F).map((r) => r.id));
    for (const r of dropping(F)) {
      const t = P.text(P.$('#top-dropping .erow[data-id="' + r.id + '"]')), e = r.elite.all;
      assert.ok(t.includes(pct(e.own_prev / 100) + ' → ' + pct(e.own / 100)) && t.includes('sold by ' + pct(e.out / 100) + ' of them'), r.player + ': ' + t);
      assert.equal(t.includes('still core'), r.elite_label === 'Core, falling', r.player + ' still core');
    }
    // names are text, never markup
    assert.ok(P.text('#top-rising').includes(EVIL_NAME));
    assert.equal(P.$$('#view img').length, 0);
    assert.equal(P.window.__pwned, undefined);
  });

  test('Watch is a prediction, set apart: dashed, said in words, with the evidence; possible drops are a weak signal', async () => {
    const w = P.$('#top-watch');
    assert.ok(w.classList.contains('is-predicted'));
    assert.equal(P.text('#top-watch-tag'), 'Prediction');
    assert.ok(P.$('#top-watch-tag').classList.contains('is-predicted'));
    assert.equal(P.text('#top-watch-evidence'), ELITE_WATCH_SUMMARY);
    assert.equal(P.text('#top-watch-info'), F.meta.watch.note);
    assert.deepEqual(ids(P.$$('#top-watch > .erows .erow')), watchIds(F));
    assert.ok(watchIds(F).includes(ELITE_NULL_WATCH_ID) && F.by.get(ELITE_NULL_WATCH_ID).elite === null, 'a Watch player the panel does not hold yet is listed');
    for (const id of watchIds(F)) {
      const li = P.$('#top-watch .erow[data-id="' + id + '"]'), r = F.by.get(id), b = li.querySelector('.elite-badge'), t = P.text(li);
      assert.ok(b.classList.contains('is-predicted') && !b.classList.contains('is-observed'));
      assert.equal(P.text(b), 'Watch prediction');
      assert.ok(t.includes('bought by ' + pct(r.elite_watch.crowd_buy_share / 100, 1) + ' of all managers in the last window'), t);
      assert.ok(t.includes(pct(r.elite_watch.live_buy_share / 100, 1) + ' so far this week'), t);
      assert.ok(t.includes(own(r) >= 0.005 ? 'held by ' + pct(own(r)) + ' of top managers' : 'held by almost none of them') && t.includes('FPL form ' + r.elite_watch.form.toFixed(1)), t);
      assert.equal(li.querySelector('.erow-bar'), null, 'no ownership bar on a prediction');
    }
    assert.deepEqual(ids(P.$$('#top-drops .erow')), dropIds(F));
    assert.ok(P.text('#top-drops h3').includes('a weak signal'));
    assert.equal(P.text('#top-drop-evidence'), ELITE_DROP_SUMMARY);
    for (const id of dropIds(F)) {
      const li = P.$('#top-drops .erow[data-id="' + id + '"]'), b = li.querySelector('.elite-badge');
      assert.ok(b.classList.contains('is-weak') && b.classList.contains('is-predicted'));
      assert.equal(P.text(b), 'Possible drop weak signal');
      assert.ok(P.text(li).includes('net selling by ' + pct(Math.abs(F.by.get(id).elite_watch.crowd_net_owners) / 100) + ' of his owners in the last window'));
    }
    // what they did carries no prediction, and the prediction carries no observed label
    assert.equal(P.$$('#top-head .is-predicted, #top-yours .is-predicted, #top-core .is-predicted, #top-rising .is-predicted, #top-dropping .is-predicted').length, 0);
    assert.equal(P.$$('#top-watch .elite-badge.is-observed').length, 0);
    assert.equal(w.parentElement.closest('.top-sec'), null, 'its own section, outside the observed ones');
  });

  test('your squad against theirs: the arithmetic, computed here from the rows', async () => {
    const x = versus(F);
    assert.equal(P.text('#top-yours-headline'), headline(x));
    assert.equal(P.text('#top-yours-headline'), 'You own 4 of their 13 core players; 2 of your players are being sold by them, and they no longer hold 2 more.');
    for (const pos of POS) {
      const want = x.missing.filter((r) => r.pos === pos).map((r) => r.id), box = P.$('#top-missing .top-pos[data-pos="' + pos + '"]');
      assert.deepEqual(box ? ids(Array.from(box.querySelectorAll('li'))) : [], want, 'missing ' + pos);
    }
    for (const r of x.missing) assert.ok(P.text(P.$('#top-missing li[data-id="' + r.id + '"]')).endsWith(pct(own(r))), r.player);
    assert.deepEqual(ids(P.$$('#top-leaving li')), x.selling.concat(x.gone).map((r) => r.id));
    for (const r of x.selling.concat(x.gone)) {
      const t = P.text(P.$('#top-leaving li[data-id="' + r.id + '"]')), n = sincePeak(F, r.id), pk = peakOf(F, r);
      assert.ok(t.includes(' ' + pct(own(r)) + ' — '), r.player + ' now: ' + t);
      if (pk > own(r) + 0.005) assert.ok(t.includes('peak ' + pct(pk)), r.player + ' peak: ' + t);
      assert.ok(n != null && t.includes('top managers started selling him ' + plural(n, 'gameweek') + ' ago'), r.player + ' since: ' + t);
    }
    assert.ok(P.text('#top-leaving li[data-id="400"]').includes('started selling him 4 gameweeks ago'));
    assert.ok(P.text('#top-leaving li[data-id="' + ELITE_NULL_GONE_ID + '"]').includes('0% — peak 15%; top managers started selling him 9 gameweeks ago'), 'from the history alone');
    assert.deepEqual(ids(P.$$('#top-rare li')), x.rare.map((r) => r.id));
    calm(P.$('#top-yours'), 'squad comparison');
  });

  test('the tier switch: Top 100 uses its own figures and the same rules, and back', async () => {
    P.click('#top-tiers a[data-tier="top100"]');
    await waitFor(() => P.window.location.hash === '#/top?tier=top100' && !!P.$('#top-tiers a[data-tier="top100"][aria-current]'), { what: 'top 100 shown' });
    assert.equal(P.text('#top-tier-note'), 'Figures below: Top 100 (100 managers). Labels for this group use the same rules on its own ownership.');
    assert.equal(P.$('#top-template'), null, 'the most-owned 15 is the whole panel’s');
    const core = coreIn(F, 'top100');
    assert.deepEqual(ids(P.$$('#top-core .erow')), POS.flatMap((pos) => core.filter((r) => r.pos === pos).map((r) => r.id)));
    assert.ok(!ids(P.$$('#top-core .erow')).includes(504) && ids(P.$$('#top-core .erow')).includes(496), 'Vuskovic out, Kinsky in');
    assert.equal(P.text('#top-core .erow[data-id="411"] .erow-own'), pct(own(F.by.get(411), 'top100')));
    for (const r of core) {
      const b = P.$('#top-core .erow[data-id="' + r.id + '"] .elite-badge');
      assert.equal(b ? b.firstChild.nextSibling.textContent : null, labelIn(r, 'top100'), r.player + ' label in the top 100');
    }
    assert.equal(P.text('#top-yours-headline'), headline(versus(F, 'top100')));
    assert.ok(P.text('#top-yours .card-sub').startsWith('Compared with Top 100'));
    P.click('#top-tiers a[data-tier="all"]');
    await waitFor(() => P.window.location.hash === '#/top' && !!P.$('#top-tiers a[data-tier="all"][aria-current]'), { what: 'all shown' });
    assert.equal(P.$('#top-tier-note'), null);
  });

  test('wording on the whole view, in every group: nothing pushy, no "must"', async () => {
    for (const t of SHOWN) {
      await P.go('#/top' + (t.id === 'all' ? '' : '?tier=' + t.id));
      await waitFor(() => !!P.$('#top-tiers a[data-tier="' + t.id + '"][aria-current]'), { what: 'tier ' + t.id });
      calm(P.$('#view'), 'Top managers, ' + NAMES[t.id]);
    }
    await P.go('#/top');
  });

  test('the player card: the observed label and reason, every group, the season line, price steps; zero, Watch and possible drop', async () => {
    await P.go('#/player/400');
    await waitFor(() => !!P.$('#drawer-elite'), { what: 'card block' });
    const r = F.by.get(400);
    assert.ok(P.text('#drawer-elite h3').startsWith('Among top managers'));
    assert.ok(P.text('#drawer-elite h3 small').endsWith('as of the GW' + F.G + ' deadline'));
    const b = P.$('#drawer-elite-label .elite-badge');
    assert.ok(b.classList.contains('is-observed'));
    assert.equal(b.firstChild.nextSibling.textContent, 'Dropping');
    assert.equal(P.text('#drawer-elite-reason'), r.elite_reason);
    assert.deepEqual(P.$$('#drawer-elite-tiers tbody tr').map((tr) => Array.from(tr.children).map((td) => td.textContent)),
      SHOWN.map((t) => [NAMES[t.id], pct(own(r, t.id)), signed(r.elite[t.id].change / 100), pct(r.elite[t.id].start / 100), pct(r.elite[t.id].capt / 100)]));
    const lines = ['all', 'top1000', 'top100', 'proven_top100k_x3'];
    assert.equal(P.$$('#drawer-elite-season svg path.series').length, lines.length + 1, 'the main groups and all managers');
    assert.deepEqual(P.$$('#drawer-elite-season .legend span').map((s) => s.textContent), lines.map((t) => NAMES[t]).concat(['All managers']));
    assert.ok(P.text('#drawer-elite-price').startsWith('Price: '));
    assert.equal(P.$('#drawer-elite-watch'), null);
    calm(P.$('#drawer-elite'), 'card 400');
    // a player the helper sends without figures: no longer held, but his season is in the history
    await P.go('#/player/' + ELITE_NULL_GONE_ID);
    await waitFor(() => P.text('#drawer-title') === F.by.get(ELITE_NULL_GONE_ID).player && !!P.$('#drawer-elite'), { what: 'card 124' });
    assert.equal(P.text('#drawer-elite-label'), 'Not held by top managers.');
    assert.ok(P.$('#drawer-elite-season svg path.series'), 'his season line from the history');
    await P.go('#/player/' + ELITE_ZERO_ID);
    await waitFor(() => P.text('#drawer-title') === F.by.get(ELITE_ZERO_ID).player && !!P.$('#drawer-elite'), { what: 'zero card' });
    assert.equal(P.text('#drawer-elite-label'), 'Not held by top managers.');
    assert.equal(P.$('#drawer-elite-season'), null, 'no line for a player never held');
    assert.equal(P.$('#drawer-elite-tiers'), null);
    const wid = watchIds(F)[0], wr = F.by.get(wid);
    await P.go('#/player/' + wid);
    await waitFor(() => P.text('#drawer-title') === wr.player && !!P.$('#drawer-elite-watch'), { what: 'watch card' });
    assert.ok(P.$('#drawer-elite-watch .elite-badge').classList.contains('is-predicted'));
    assert.ok(P.text('#drawer-elite-watch').includes('Before the next deadline: ' + cap(wr.elite_watch.note) + '.'));
    assert.ok(P.text('#drawer-elite-watch').includes('So far this week ' + pct(wr.elite_watch.live_buy_share / 100, 1) + ' of all managers have bought him.'));
    assert.ok(P.text('#drawer-elite-watch').includes(ELITE_WATCH_SUMMARY));
    calm(P.$('#drawer-elite'), 'card ' + wid);
    await P.go('#/player/60');
    await waitFor(() => P.text('#drawer-title') === 'Hill' && !!P.$('#drawer-elite-watch'), { what: 'drop card' });
    assert.ok(P.$('#drawer-elite-watch .elite-badge').classList.contains('is-weak'));
    assert.ok(P.text('#drawer-elite-watch').includes('Possible drop before the next deadline: ' + cap(F.by.get(60).elite_watch.drop_note) + '.'));
    await P.go('#/top');
  });

  test('Explore: share, change and label columns; the Core / Rising / Dropping / Watch filter', async () => {
    await P.go('#/explore?elite=core');
    await waitFor(() => !!P.$('#xtable'), { what: 'table' });
    assert.equal(P.$('#x-elite').value, 'core');
    for (const k of ['elite_own', 'elite_change', 'elite_label']) assert.ok(P.$('#xtable [data-sort="' + k + '"]'), k);
    const shown = () => ids(P.$$('#xtable tbody tr')).sort((a, b) => a - b);
    assert.deepEqual(shown(), coreIn(F, 'all').map((r) => r.id).sort((a, b) => a - b));
    const col = (k) => P.$$('#xtable thead th').findIndex((th) => th.querySelector('[data-sort="' + k + '"]'));
    const cell = (id, k) => P.text(P.$('#xtable tr[data-id="' + id + '"]').children[col(k)]);
    assert.equal(cell(411, 'elite_own'), pct(own(F.by.get(411))));
    assert.equal(cell(1, 'elite_change'), signed(F.by.get(1).elite.all.change / 100));
    assert.ok(cell(1, 'elite_label').startsWith('Core, falling'));
    P.change('#x-elite', 'watch');
    assert.deepEqual(shown(), watchIds(F).slice().sort((a, b) => a - b));
    assert.ok(P.$('#xtable tr[data-id="' + watchIds(F)[0] + '"] .elite-badge.is-predicted'));
    P.change('#x-elite', 'rising');
    assert.deepEqual(shown(), rising(F).map((r) => r.id).sort((a, b) => a - b));
    P.change('#x-elite', 'dropping');
    assert.deepEqual(shown(), dropping(F).map((r) => r.id).sort((a, b) => a - b));
    P.change('#x-elite', 'all');
  });

  test('chips carry the share; This week carries one line linking here', async () => {
    const line = 'Top managers, GW' + F.G + ' deadline: ' + headline(versus(F));
    await P.go('#/ladder'); await viewIs(P, 'ladder');
    const chip = P.$$('.rung .chip').find((c) => { const r = F.by.get(Number(c.dataset.id)); return r.elite && own(r) > 0.05; }), share = pct(own(F.by.get(Number(chip.dataset.id))));
    assert.equal(P.text(chip.querySelector('.elite-mini')), 'Top managers: ' + share);
    assert.ok(chip.querySelector('.elite-mini').getAttribute('title').startsWith('Owned by ' + share + ' of the top 0.1% of managers at the GW' + F.G + ' deadline'));
    assert.ok(chip.getAttribute('aria-label').includes('owned by ' + share + ' of top managers'));
    assert.equal(P.$('.chip[href="#/player/' + ELITE_NULL_GONE_ID + '"] .elite-mini'), null, 'no figure for a player the helper sends without one');
    await P.go('#/squad'); await viewIs(P, 'squad');
    assert.equal(P.text('#squad-elite'), line);
    assert.equal(P.$('#squad-elite a').getAttribute('href'), '#/top');
    calm(P.$('#squad-elite'), 'the line');
  });

  test('How it works: following the top managers, what held, what did not, how far to trust it, where the write-up is', async () => {
    await P.go('#/evidence'); await viewIs(P, 'evidence');
    assert.equal(P.text('#fold-elite > summary'), 'Following the top managers');
    assert.equal(P.text('#ev-elite-title'), 'Following the top managers');
    const held = P.$$('#elite-held li').map((l) => l.textContent), not = P.$$('#elite-not li').map((l) => l.textContent);
    assert.equal(held.length, 3); assert.equal(not.length, 3);
    assert.ok(/sticky/.test(held[0]) && /before the crowd/.test(held[1]) && /Prices follow/.test(held[2]));
    // the helper's phase-1 figures: how sticky core was and how rarely a punt became core, as ranges over the two panels
    assert.ok(held[0].includes('In phase 1, 91–93% of players held by 30%+ of a panel still were a week later, and 77–84% three weeks later.'), held[0]);
    assert.ok(held[0].includes('Players held by only 3–10% rarely became core: 1% within a week, 2–4% within three weeks.'), held[0]);
    assert.ok(/xG\+xA.*no detectable effect/.test(not[0]) && /“minutes rising”.*artefact/.test(not[2]));
    assert.ok(not[1].startsWith(ELITE_DROP_SUMMARY), 'the helper’s own sentence on drops');
    assert.ok(P.text('#elite-caveat').startsWith('How far to trust it. One season (2026-27'));
    assert.ok(P.text('#elite-caveat').includes('Watch, the prediction: of the elite rises of 5+ points'));
    assert.equal(P.text('#elite-panel'), 'The panel shown in Top managers: ' + cap(ELITE_RULE) + '.');
    assert.equal(P.$('#elite-report').tagName, 'SPAN', 'served: a path, not a link the helper cannot serve');
    assert.ok(P.text('#elite-report').includes('research/elite_phase1.html'));
    calm(P.$('#ev-elite'), 'Evidence card');
  });

  test('a past gameweek: Top managers shows the latest deadline only; chips, briefing and Explore leave the figures out', async () => {
    await P.go('#/top?gw=9');
    await waitFor(() => !!P.$('#top-past'), { what: 'past note' });
    assert.ok(P.text('#top-past').startsWith('Top managers shows the squads at the latest deadline; it does not go back to GW9.'));
    assert.equal(P.$('#top-head'), null);
    await P.go('#/ladder?gw=9');
    await waitFor(() => P.window.Ladder.store.isPast() && !!P.$('.chip'), { what: 'past ladder' });
    assert.equal(P.$$('.elite-mini').length, 0);
    assert.equal(P.$('.elite-line'), null);
    await P.go('#/explore?gw=9');
    await waitFor(() => !!P.$('#xtable'), { what: 'past table' });
    assert.equal(P.$('#xtable [data-sort="elite_own"]'), null);
    assert.equal(P.$('#x-elite'), null);
    await P.go('#/top');
  });

  test('no errors on the way', () => { assert.deepEqual(P.errors, []); });
});

describe('Top managers while the collector is still filling the season (stub scenario elite-partial)', () => {
  const f = facts('partial');
  let S, P;
  before(async () => { S = await startStub({ scenario: 'elite-partial' }); P = await open({ url: S.url, hash: '#/top', options: OPTS, model: null }); await live(P); await waitFor(() => !!P.$('#top-head'), { what: 'header' }); });
  after(async () => { if (P) P.close(); if (S) await S.close(); });

  test('it says which gameweek is still being collected, how far the collector has got, and that the figures are a deadline behind', () => {
    assert.equal(f.G, 12);
    assert.equal(P.text('#top-asof'), 'Squads as of the GW12 deadline — public only after each deadline. GW13: 62% of their squads collected so far.');
    assert.ok(P.$('#top-sync').classList.contains('is-warn'));
    assert.equal(P.text('#top-sync'), 'Synced less than an hour ago; the collector wrote it less than an hour ago. A deadline has passed: the GW13 squads are still being collected, so these are the GW12 figures.');
    const picks = f.meta.hub_status.picks_by_gw, done = picks.filter((x) => x.complete).length, cur = picks.filter((x) => !x.complete && x.done > 0).slice(-1)[0];
    assert.equal(P.text('#top-fill p'), 'Still filling the season: squads for ' + done + ' of ' + picks.length + ' gameweeks collected; GW' + cur.gw + ': ' + cur.done.toLocaleString('en-GB') + ' of ' + cur.total.toLocaleString('en-GB') + ' squads collected so far. Season lines and “core for” counts grow as it fills.');
    const bar = P.$('#top-fill [role="progressbar"]');
    assert.equal(bar.getAttribute('aria-valuenow'), String(done));
    assert.equal(bar.getAttribute('aria-valuemax'), String(picks.length));
    const hp = f.meta.hub_status.histories_progress;
    assert.equal(P.text('#top-fill-hist p'), 'Past-season histories, which the Proven groups need: ' + hp.done.toLocaleString('en-GB') + ' of ' + hp.total.toLocaleString('en-GB') + ' managers so far.');
  });
  test('the figures are the partial ones: weeks core, the lists and the squad comparison from the rows of this payload', () => {
    const h = f.by.get(411).elite.all;
    assert.equal(h.weeks_core, 5, 'five complete gameweeks collected');
    assert.ok(P.text('#top-core .erow[data-id="411"]').includes('core for 5 gameweeks'));
    assert.deepEqual(ids(P.$$('#top-dropping .erow')), dropping(f).map((r) => r.id));
    assert.equal(P.text('#top-yours-headline'), headline(versus(f)));
    for (const r of versus(f).gone) assert.ok(P.text('#top-leaving li[data-id="' + r.id + '"]').includes('started selling him ' + plural(sincePeak(f, r.id), 'gameweek') + ' ago'));
  });
  test('the player card marks the gameweek still being collected as hollow', async () => {
    await P.go('#/player/411');
    await waitFor(() => !!P.$('#drawer-elite-season svg'), { what: 'season line' });
    assert.ok(P.$$('#drawer-elite-season svg circle.is-prov').length > 0, 'hollow points for GW13');
    assert.ok(P.text('#drawer-elite-season .legend').includes('hollow: still being collected'));
    await P.go('#/top');
  });
  test('no errors', () => { assert.deepEqual(P.errors, []); });
});

describe('Top managers a deadline behind after a failed sync (stub scenario elite-stale)', () => {
  const f = facts('stale');
  let S, P;
  before(async () => { S = await startStub({ scenario: 'elite-stale' }); P = await open({ url: S.url, hash: '#/top', options: OPTS, model: null }); await live(P); await waitFor(() => !!P.$('#top-head'), { what: 'header' }); });
  after(async () => { if (P) P.close(); if (S) await S.close(); });

  test('it says the last sync failed, how old the copy is, and that the figures are a deadline behind', () => {
    assert.equal(f.G, 12);
    assert.ok(P.$('#top-sync').classList.contains('is-warn'));
    assert.equal(P.text('#top-sync'), 'The last sync failed (' + ELITE_SYNC_ERROR + '); the copy shown is from 3 days ago. A deadline has passed since these squads: the figures are a deadline behind until the next sync.');
    assert.equal(P.text('#top-asof'), 'Squads as of the GW12 deadline — public only after each deadline.');
    assert.equal(P.text('#view-sub'), 'What the top 0.1% hold, as of the GW12 deadline');
  });
  test('the lists and the comparison are those of that deadline', () => {
    assert.deepEqual(ids(P.$$('#top-rising .erow')), rising(f).map((r) => r.id));
    assert.deepEqual(ids(P.$$('#top-dropping .erow')), dropping(f).map((r) => r.id));
    assert.equal(P.text('#top-yours-headline'), headline(versus(f)));
  });
  test('no errors', () => { assert.deepEqual(P.errors, []); });
});

describe('Top managers before the first complete gameweek (stub scenario elite-filling)', () => {
  const f = facts('filling');
  let S, P;
  before(async () => { S = await startStub({ scenario: 'elite-filling' }); P = await open({ url: S.url, options: OPTS, model: null }); await live(P); });
  after(async () => { if (P) P.close(); if (S) await S.close(); });

  test('Top managers shows the collector at work, nothing invented', async () => {
    await sleep(200);
    assert.equal(P.document.documentElement.dataset.view, 'squad');
    await P.go('#/top'); await viewIs(P, 'top');
    assert.equal(P.text('#top-empty h2'), 'Not in the data yet');
    assert.equal(P.text('#top-empty-why'), 'No gameweek has 95% of their squads yet, which the labels need.');
    const cur = f.meta.hub_status.picks_by_gw[0];
    assert.equal(P.text('#top-fill p'), 'GW' + cur.gw + ': ' + cur.done.toLocaleString('en-GB') + ' of ' + cur.total.toLocaleString('en-GB') + ' squads collected so far.');
    assert.ok(P.$('#top-fill-hist'));
    assert.equal(P.text('#top-sync'), 'Synced less than an hour ago; the collector wrote it less than an hour ago.');
    assert.equal(P.$('#top-head'), null);
    calm(P.$('#top-empty'), 'filling state');
  });
  test('no chip figures, no lines, an honest card line', async () => {
    await P.go('#/ladder'); await viewIs(P, 'ladder');
    assert.equal(P.$$('.elite-mini').length, 0);
    assert.equal(P.$('.elite-line'), null);
    await P.go('#/player/411');
    await waitFor(() => !!P.$('#drawer-elite'), { what: 'card' });
    assert.equal(P.text('#drawer-elite-none'), 'The top managers’ squads are not in the live data yet.');
  });
  test('no errors', () => { assert.deepEqual(P.errors, []); });
});

describe('Top managers without their data (stub scenario live)', () => {
  let S, P;
  before(async () => { S = await startStub({ scenario: 'live' }); P = await open({ url: S.url, options: OPTS, model: null }); await live(P); });
  after(async () => { if (P) P.close(); if (S) await S.close(); });

  test('without a collector Top managers is not in the navigation; its page still says what it is and what it needs', async () => {
    await sleep(200);
    assert.equal(P.document.documentElement.dataset.view, 'squad');
    const shown = () => P.$$('.rail .nav a').filter((a) => !a.hidden);
    assert.deepEqual(shown().map((a) => a.dataset.nav), ['squad', 'ladder', 'season', 'evidence']);
    assert.deepEqual(shown().map((a) => a.querySelector('kbd').textContent), ['1', '2', '3', '4'], 'the keys follow what is shown');
    assert.deepEqual(P.$$('.tabbar a').filter((a) => !a.hidden).map((a) => a.dataset.nav), ['squad', 'ladder', 'season', 'evidence']);
    P.document.body.dispatchEvent(new P.window.KeyboardEvent('keydown', { key: '4', bubbles: true }));
    await viewIs(P, 'evidence');
    await P.go('#/top'); await viewIs(P, 'top');
    assert.equal(shown().length, 5, 'shown while it is open');
    assert.match(P.text('#top-empty'), /gathered by a separate collector, which is not set up on this computer/);
    assert.equal(P.text('#top-empty h2'), 'Not in the data yet');
    assert.equal(P.text('#top-empty-why'), 'The top managers’ squads are not in the live data yet.');
    assert.equal(P.$('#top-head'), null);
    assert.equal(P.text('#view-sub'), 'What the top 0.1% of managers hold');
    calm(P.$('#top-empty'), 'empty state');
  });
  test('nothing elsewhere pretends: no chip figures, no lines, an honest card line, no Explore columns; Evidence keeps the research summary', async () => {
    await P.go('#/ladder'); await viewIs(P, 'ladder');
    assert.equal(P.$$('.elite-mini').length, 0);
    assert.equal(P.$('.elite-line'), null);
    await P.go('#/player/400');
    await waitFor(() => !!P.$('#drawer-elite'), { what: 'card' });
    assert.equal(P.text('#drawer-elite-none'), 'The top managers’ squads are not in the live data yet.');
    await P.go('#/explore');
    await waitFor(() => !!P.$('#xtable'), { what: 'table' });
    assert.equal(P.$('#xtable [data-sort="elite_own"]'), null);
    assert.equal(P.$('#x-elite'), null);
    await P.go('#/evidence'); await viewIs(P, 'evidence');
    assert.equal(P.$$('#elite-held li').length, 3);
    assert.ok(!P.text('#elite-held').includes('In phase 1,'), 'no figures without the helper');
    assert.ok(!P.text('#elite-caveat').includes('Watch, the prediction'));
  });
  test('when their data arrives, the page fills and This week gets its line', async () => {
    await P.go('#/'); await viewIs(P, 'squad');
    assert.equal(P.$('.elite-line'), null);
    await post(S, 'elite?mode=full');
    await waitFor(() => P.$('#squad-elite'), { what: 'the line on This week' });
    assert.equal(P.$('.rail .nav [data-nav="top"]').hidden, false, 'and it is in the navigation');
    assert.equal(P.document.documentElement.dataset.view, 'squad');
    await P.go('#/top'); await viewIs(P, 'top');
    assert.ok(P.$('#top-head'));
  });
  test('no errors', () => { assert.deepEqual(P.errors, []); });
});

describe('Top managers when a helper sends shares (0-1) instead of percentages', () => {
  let P;
  before(async () => { P = await open({}); });
  after(() => P && P.close());
  test('the store reads both the same way', () => {
    const pay = JSON.parse(JSON.stringify(livePayload({ elite: 'full' })));
    for (const r of pay.datasets.players.rows) if (r.elite) for (const s of Object.values(r.elite)) for (const k of ['own', 'own_prev', 'change', 'start', 'capt', 'in', 'out', 'peak_own']) if (s[k] != null) s[k] = s[k] / 100;
    for (const r of pay.datasets.elite_history.rows) for (const s of Object.values(r.elite)) for (const k of ['own', 'own_prev', 'change', 'start', 'capt', 'in', 'out', 'peak_own']) if (s[k] != null) s[k] = s[k] / 100;
    const st = P.window.Ladder.store;
    assert.equal(st.applyLive(pay).ok !== false, true);
    const h = st.ds.players.find((r) => r.id === 411);
    assert.equal(st.eliteOf(h, 'all').own, F.by.get(411).elite.all.own / 100);
    assert.equal(st.eliteLabelOf(st.ds.players.find((r) => r.id === 504), 'top100'), labelIn(F.by.get(504), 'top100'));
    // and the percentages of the real helper the same
    const st2 = JSON.parse(JSON.stringify(livePayload({ elite: 'full' })));
    st.applyLive(st2);
    assert.equal(st.eliteOf(st.ds.players.find((r) => r.id === 411), 'all').own, F.by.get(411).elite.all.own / 100);
    assert.equal(st.eliteHistoryById.get(124).find((x) => x.gw === 4).all, 0.15);
  });
});

describe('Top managers opened as a file', () => {
  let P;
  before(async () => { P = await open({ hash: '#/top' }); });
  after(() => P && P.close());
  test('it needs the live app; How it works links the write-up next to the app', async () => {
    await viewIs(P, 'top');
    assert.equal(P.text('#top-empty h2'), 'Needs the live app');
    await P.go('#/'); await viewIs(P, 'squad');
    await P.go('#/evidence'); await viewIs(P, 'evidence');
    assert.equal(P.$('#elite-report').tagName, 'A');
    assert.equal(P.$('#elite-report').getAttribute('href'), '../research/elite_phase1.html');
    assert.deepEqual(P.errors, []);
  });
});

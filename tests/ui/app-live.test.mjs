// The built app served over http by the stub helper (tests/fixtures/stub-server.mjs), exercising live mode:
// swapping in live data, null fields, freshness (stale, failed, offline), retries, refreshes picked up without a
// click, the end of the season, and keeping the route while data changes.
import { test, describe, before, after } from 'node:test';
import assert from 'node:assert/strict';
import { open, facts, rows, sleep, waitFor } from './helpers.mjs';
import { startStub, livePayload, EVIL_NAME, BLANK_REASON, NO_SQUAD_REASON } from '../fixtures/stub-server.mjs';

const F = facts();
const BOARD = ['Must have', 'Buy', 'Trending', 'Watch', 'Hold', 'Sell'];
const OPTS = { heartbeatMs: 120, pollMs: 50, recheckMs: 300, maxBackoffMs: 200, offlineAfter: 3 };
const control = async (S, what) => (await fetch(S.url + '__stub/' + what, { method: what === 'state' ? 'GET' : 'POST' })).json();
const live = livePayload().datasets.players.rows;
const hm = (iso) => { const d = new Date(iso); return String(d.getHours()).padStart(2, '0') + ':' + String(d.getMinutes()).padStart(2, '0'); };
const BAD_TEXT = /GWnull|GW null|[Gg]ameweek null|GW-\d|GW0\b|NaN|undefined/;
const rungCount = (P, l) => Number(P.$(`.rung[data-label="${l}"] .rung-count`).dataset.count);

describe('live mode: a fresh live result', () => {
  let S, P;
  before(async () => { S = await startStub({ scenario: 'live' }); P = await open({ url: S.url, hash: '#/ladder', options: OPTS }); });
  after(async () => { if (P) P.close(); if (S) await S.close(); });

  test('live data replaces the snapshot; the pill says when it was fetched, the stepper for which gameweek', async () => {
    await waitFor(() => P.$('#status-pill').classList.contains('is-live'), { what: 'live pill' });
    const t = hm(S.state.fetchedAt);
    assert.match(P.text('#status-pill .pill-long'), new RegExp(`^Updated (\\d{1,2} \\w{3,4} )?${t}$`));
    assert.match(P.text('#status-pill .pill-short'), /^Updated (\d{2}:\d{2}|\d{1,2} \w{3,4})$/);
    assert.equal(P.text('#gw-long'), 'Gameweek 14');
    assert.equal(P.text('#view-sub'), 'Labels for gameweek 14');
    P.click('#status-pill');
    assert.match(P.text('#status-pop'), /Labels forGameweek 14Results throughGameweek 13/);
    P.click('#status-pill');
    assert.equal(P.$('#live-banner').hidden, true);
  });

  test('rung counts follow the live rows', () => {
    for (const l of BOARD) assert.equal(rungCount(P, l), live.filter((p) => p.group === l).length, l);
    assert.notEqual(live.filter((p) => p.group === 'Sell').length, F.counts.Sell, 'the stub moved a player, so live differs from saved');
  });

  test('fields the live refresh cannot compute show a dash and a hint, never the saved value', async () => {
    await P.go('#/player/112');
    const t = P.text('#stat-pbuy');
    assert.match(t, /Not available in live data/);
    assert.ok(!t.includes(F.byId.get(112).p_buy + '%'), 'saved chance must not appear');
    assert.ok(!P.text('.drawer-head').includes('Backed by proven managers'), 'saved backing must not appear');
    assert.match(P.text('.owns'), /Proven managers—/);
    await P.go('#/explore');
    for (const f of ['p_buy', 'p_sell', 'proven_now', 'gap']) assert.equal(P.$(`.sort-btn[data-sort="${f}"]`), null, f + ' column hidden');
    assert.match(P.text('.result-line'), /Hidden in live data: chance of Buy, chance of Sell, proven-manager ownership, proven minus everyone/);
    await P.go('#/squad');
    // the saved model's next-game expected points stay hidden; the figure on a shirt is the live level (next three)
    for (const b of P.$$('#pitch .shirt-sub b')) {
      const lv = P.window.Ladder.store.byId.get(Number(b.closest('.shirt').dataset.id)).level;
      assert.ok(b.classList.contains('shirt-xp'), 'saved expected points hidden');
      assert.equal(b.textContent, lv.toFixed(1), 'the live level');
      assert.match(b.title, /next three gameweeks/);
    }
  });

  test('sections that stay on saved data are labelled, and How it works says which study is saved', async () => {
    await P.go('#/season');
    const tagged = (id) => !!P.$(id).closest('section').querySelector('.source-tag');
    assert.equal(tagged('#follow-title'), true, 'the copy team is the saved study');
    assert.equal(tagged('#tpl-title'), true, 'the template is the saved study');
    assert.equal(tagged('#season-title'), false, 'your season track is live now');
    assert.equal(P.$$('.chart-mygw path.bar').length, livePayload().datasets.mygw.rows.length);
    // the copy team is compared with the points of the live team, not with the team the study was made with
    const mine = new Map(livePayload().datasets.mygw.rows.map((r) => [r.gw, r.points])), fw = rows('data/follow.json').filter((r) => mine.has(r.gw));
    const t = P.text(P.$('#follow-title').closest('section').querySelector('.takeaway'));
    assert.ok(t.includes('you scored ' + fw.reduce((x, r) => x + mine.get(r.gw), 0) + ' '), t);
    await P.go('#/evidence');
    assert.match(P.text('.ev-intro'), /Live data does not change the saved study/);
    assert.match(P.text('.ev-intro'), /pulled on 28 Nov 2026/);
  });

  test('live squad: your real picks give starters, bench, captain and vice-captain', async () => {
    await P.go('#/squad');
    const team = livePayload().datasets.myteam.rows;
    const sortNum = (a) => a.slice().sort((x, y) => x - y);
    assert.deepEqual(sortNum(P.$$('#pitch .shirt').map((x) => Number(x.dataset.id))), sortNum(team.filter((r) => !r.on_bench).map((r) => r.id)));
    assert.deepEqual(P.$$('.bench .shirt').map((x) => Number(x.dataset.id)), team.filter((r) => r.on_bench).map((r) => r.id));
    const badge = (t) => P.$$('.shirt').filter((s) => { const c = s.querySelector('.shirt-cap'); return c && c.textContent === t; }).map((s) => Number(s.dataset.id));
    assert.deepEqual(badge('C'), team.filter((r) => r.is_captain).map((r) => r.id));
    assert.deepEqual(badge('V'), team.filter((r) => r.is_vice).map((r) => r.id));
    assert.match(P.text('#pitch-caption'), /captain and bench are your own picks/);
  });

  test('a reason text the old pipeline never used is shown as it comes', async () => {
    await P.go('#/player/2');
    assert.equal(P.text('.drawer-reason'), BLANK_REASON);
    await P.go('#/ladder');
  });

  test('player names are text, never parsed as HTML', async () => {
    await P.go('#/ladder');
    assert.equal(P.window.__pwned, undefined);
    assert.equal(P.$$('#view img').length, 0);
    assert.ok(P.text('#view').includes(EVIL_NAME));
  });

  test('heartbeats are sent while the page is open', async () => {
    await sleep(400);
    assert.ok((await control(S, 'state')).heartbeats >= 3);
  });

  test('no console errors', () => assert.deepEqual(P.errors, []));
});

describe('live mode: nothing live yet, then "Update now"', () => {
  let S, P;
  before(async () => { S = await startStub({ scenario: 'saved', tick: 40 }); P = await open({ url: S.url, hash: '#/player/1', options: OPTS }); });
  after(async () => { if (P) P.close(); if (S) await S.close(); });

  test('the normal "no live result yet" answer raises no notice; the panel offers updates and the deep plan', async () => {
    await waitFor(() => P.window.Ladder.live.state === 'idle', { what: 'status read' });
    assert.equal(P.$('#status-pill').dataset.kind, 'saved');
    assert.equal(P.text('#status-pill .pill-long'), `Saved snapshot, ${F.players[0].pulled.replace(' ' + new Date().getFullYear(), '')}`);
    assert.equal(P.$$('#toasts .toast').length, 0);
    assert.equal(P.$('#live-banner').hidden, true);
    P.click('#status-pill');
    assert.ok(P.$('#live-refresh') && P.$('#live-deep'));
    assert.match(P.text('#status-pop'), /about 9,140 requests/);
    assert.match(P.text('#status-pop'), /Proven-manager figures need a deep update/);
    P.click('#status-pill');
  });

  test('Update now shows progress in the pill, then swaps live data in place keeping the open player', async () => {
    assert.equal(P.text('.drawer-title .badge-t'), 'Hold');
    P.click('#status-pill');
    P.click('#live-refresh');
    await waitFor(() => /^Updating… \d+\/10$/.test(P.text('#status-pill .pill-long')), { what: 'progress in pill' });
    await waitFor(() => P.$('#status-pill').classList.contains('is-live'), { what: 'live after refresh' });
    assert.equal(P.window.location.hash, '#/player/1');
    assert.equal(P.$('#drawer').hidden, false);
    assert.equal(P.text('.drawer-title .badge-t'), 'Sell', 'the open player re-rendered with his live label');
    assert.deepEqual((await control(S, 'state')).refreshes, [{ deep: false }]);
  });

  test('no console errors', () => assert.deepEqual(P.errors, []));
});

describe('live mode: refreshes started elsewhere and newer results are picked up without a click', () => {
  let S, P;
  before(async () => { S = await startStub({ scenario: 'saved', tick: 40 }); P = await open({ url: S.url, hash: '#/ladder', options: OPTS }); });
  after(async () => { if (P) P.close(); if (S) await S.close(); });

  test('a refresh the page did not start is followed and its result loaded', async () => {
    await waitFor(() => P.window.Ladder.live.state === 'idle', { what: 'idle' });
    await control(S, 'start-refresh');
    await waitFor(() => P.$('#status-pill').dataset.kind === 'busy', { what: 'busy pill from the periodic check' });
    await waitFor(() => P.$('#status-pill').classList.contains('is-live'), { what: 'live' });
    assert.deepEqual((await control(S, 'state')).refreshes, [], 'the page itself never asked for a refresh');
  });

  test('a newer live result appearing on the helper is loaded on the next check', async () => {
    const before = P.window.Ladder.store.meta.fetched_at;
    await sleep(20);
    const st = await control(S, 'bump');
    assert.notEqual(st.fetchedAt, before);
    await waitFor(() => P.window.Ladder.store.meta.fetched_at === st.fetchedAt, { what: 'new fetch time loaded' });
  });

  test('no console errors', () => assert.deepEqual(P.errors, []));
});

describe('live mode: the helper stops and comes back', () => {
  let S, P;
  before(async () => { S = await startStub({ scenario: 'saved', tick: 60 }); P = await open({ url: S.url, hash: '#/ladder', options: OPTS }); });
  after(async () => { if (P) P.close(); if (S) await S.close(); });

  test('failed checks back off, then a persistent banner; data stays; a running refresh is loaded once it is back', async () => {
    await waitFor(() => P.window.Ladder.live.state === 'idle', { what: 'idle' });
    P.click('#status-pill');
    P.click('#live-refresh');
    await waitFor(() => P.$('#status-pill').dataset.kind === 'busy', { what: 'busy' });
    await control(S, 'down');
    await waitFor(() => P.$('#status-pill').dataset.kind === 'offline', { what: 'offline after repeated failures' });
    assert.equal(P.$('#live-banner').hidden, false);
    assert.equal(P.text('#live-banner'), 'The local helper has stopped. Start the app again to update. Showing the saved snapshot of 28 Nov 2026.');
    assert.ok(P.$('#status-pill').classList.contains('is-warn'));
    assert.match(P.text('#status-pill .pill-long'), /, offline$/);
    assert.equal(P.text('#status-pill .pill-short'), 'Offline');
    for (const l of BOARD) assert.equal(rungCount(P, l), F.counts[l], 'data kept on screen: ' + l);
    await control(S, 'up');
    await waitFor(() => P.$('#status-pill').classList.contains('is-live'), { what: 'recovered and loaded the refresh result' });
    assert.equal(P.$('#live-banner').hidden, true);
    assert.equal(rungCount(P, 'Sell'), live.filter((p) => p.group === 'Sell').length);
  });

  test('no console errors', () => assert.deepEqual(P.errors, []));
});

describe('live mode: a refresh already running when the page opens', () => {
  let S, P;
  before(async () => { S = await startStub({ scenario: 'refreshing', tick: 120 }); P = await open({ url: S.url, hash: '#/ladder', options: OPTS }); });
  after(async () => { if (P) P.close(); if (S) await S.close(); });

  test('the pill shows progress, then the live data arrives', async () => {
    await waitFor(() => /^Updating… [3-9]\/10$/.test(P.text('#status-pill .pill-long')), { what: 'progress' });
    await waitFor(() => P.$('#status-pill').classList.contains('is-live'), { what: 'live' });
    assert.equal(rungCount(P, 'Sell'), live.filter((p) => p.group === 'Sell').length);
  });

  test('no console errors', () => assert.deepEqual(P.errors, []));
});

describe('live mode: cancel', () => {
  let S, P;
  before(async () => { S = await startStub({ scenario: 'saved', tick: 400 }); P = await open({ url: S.url, hash: '#/ladder', options: OPTS }); });
  after(async () => { if (P) P.close(); if (S) await S.close(); });

  test('Cancel stops the update and keeps the saved snapshot', async () => {
    await waitFor(() => P.window.Ladder.live.state === 'idle', { what: 'idle' });
    P.click('#status-pill');
    P.click('#live-refresh');
    await waitFor(() => P.$('#live-cancel'), { what: 'cancel button' });
    P.click('#live-cancel');
    await waitFor(() => P.window.Ladder.live.state === 'idle', { what: 'idle after cancel' });
    await sleep(200);
    assert.equal(P.$('#status-pill').dataset.kind, 'saved');
    assert.equal((await control(S, 'state')).live, false);
  });

  test('no console errors', () => assert.deepEqual(P.errors, []));
});

describe('live mode: out-of-date data is never shown as current', () => {
  let S, P;
  before(async () => { S = await startStub({ scenario: 'stale', tick: 40 }); P = await open({ url: S.url, hash: '#/ladder', options: OPTS }); });
  after(async () => { if (P) P.close(); if (S) await S.close(); });

  test('an old result after a deadline is amber everywhere, with its date, until updated', async () => {
    await waitFor(() => P.$('#status-pill').dataset.kind === 'stale', { what: 'stale pill' });
    assert.ok(P.$('#status-pill').classList.contains('is-warn'));
    assert.match(P.text('#status-pill .pill-long'), /^Updated \d{1,2} \w{3,4} \d{2}:\d{2}, out of date$/);
    assert.equal(P.text('#status-pill .pill-short'), 'Out of date');
    assert.match(P.text('#live-banner'), /^This data is from \d{1,2} \w{3,4} \d{2}:\d{2} and may be out of date: a deadline has passed since\./, 'the banner keeps the date');
    P.click('#banner-action');
    await waitFor(() => P.$('#status-pill').classList.contains('is-live'), { what: 'fresh after Update now' });
    assert.equal(P.$('#live-banner').hidden, true);
  });

  test('no console errors', () => assert.deepEqual(P.errors, []));
});

describe('live mode: failures keep what is shown, with a persistent notice', () => {
  test('a failed refresh: amber "could not update" pill and a banner with the error', async () => {
    const S = await startStub({ scenario: 'error' });
    const P = await open({ url: S.url, hash: '#/ladder', options: OPTS });
    try {
      await waitFor(() => P.$('#status-pill').dataset.kind === 'failed', { what: 'failed pill' });
      assert.match(P.text('#status-pill .pill-long'), /^Saved snapshot, 28 Nov( 2026)?, could not update$/);
      assert.equal(P.text('#status-pill .pill-short'), 'Not updated');
      assert.equal(P.text('#live-banner'), 'Could not update: FPL API answered 503 for bootstrap-static. Showing the saved snapshot of 28 Nov 2026.Try again');
      for (const l of BOARD) assert.equal(rungCount(P, l), F.counts[l]);
      assert.deepEqual(P.errors, []);
    } finally { P.close(); await S.close(); }
  });

  test('a malformed live payload is refused and reported', async () => {
    const S = await startStub({ scenario: 'malformed' });
    const P = await open({ url: S.url, hash: '#/ladder', options: { pollMs: 50 } });   // heartbeat and re-check left at their defaults
    try {
      await waitFor(() => P.$('#status-pill').dataset.kind === 'failed', { what: 'failed pill' });
      assert.match(P.text('#live-banner'), /^Could not update: the live data could not be used \(the live player list was missing or malformed\)\./);
      assert.match(P.text('#status-pill .pill-long'), /^Saved snapshot, .*, could not update$/);
      assert.equal(P.window.Ladder.live.HEARTBEAT_MS, 20000, 'default heartbeat every 20 s');
      assert.equal(P.window.Ladder.live.RECHECK_MS, 180000, 'default re-check every 3 minutes');
      assert.deepEqual(P.errors, []);
    } finally { P.close(); await S.close(); }
  });

  test('when the helper goes away, live data stays on screen under an "offline" pill and banner', async () => {
    const S = await startStub({ scenario: 'live' });
    const P = await open({ url: S.url, hash: '#/ladder', options: OPTS });
    try {
      await waitFor(() => P.$('#status-pill').classList.contains('is-live'), { what: 'live' });
      await S.close();
      await waitFor(() => P.$('#status-pill').dataset.kind === 'offline', { what: 'offline' });
      assert.match(P.text('#status-pill .pill-long'), /^Updated (\d{1,2} \w{3,4} )?\d{2}:\d{2}, offline$/);
      assert.match(P.text('#live-banner'), /^The local helper has stopped\. Start the app again to update\. Showing data from /);
      for (const l of BOARD) assert.equal(rungCount(P, l), live.filter((p) => p.group === l).length);
      assert.deepEqual(P.errors, []);
    } finally { P.close(); }
  });
});

describe('live mode: no squad for the season', () => {
  test('This week shows the helper\'s reason instead of an empty squad', async () => {
    const S = await startStub({ scenario: 'no-squad' });
    const P = await open({ url: S.url, hash: '#/ladder', options: OPTS });
    try {
      await waitFor(() => P.$('#status-pill').classList.contains('is-live'), { what: 'live' });
      await P.go('#/squad');
      assert.match(P.text('#no-squad'), new RegExp('Your squad is not in the data shown now\\.' + NO_SQUAD_REASON.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')));
      assert.equal(P.$('#pitch'), null);
      assert.deepEqual(P.errors, []);
    } finally { P.close(); await S.close(); }
  });
});

describe('live mode: the season has ended', () => {
  let S, P;
  before(async () => { S = await startStub({ scenario: 'season-over' }); P = await open({ url: S.url, hash: '#/ladder', options: OPTS }); });
  after(async () => { if (P) P.close(); if (S) await S.close(); });

  test('no "GWnull": the stepper, the board and This week say the season is finished, from the data', async () => {
    await waitFor(() => P.$('#status-pill').classList.contains('is-live'), { what: 'live' });
    assert.equal(P.text('#gw-long'), 'After gameweek 38');
    assert.equal(P.text('#gw-short'), 'Season over');
    assert.match(P.text('.page-lede'), /sorted by what to do with them at the end of the season\./);
    assert.equal(P.text('#view-sub'), 'Season finished, results through gameweek 38');
    await P.go('#/squad');
    assert.equal(P.text('.week-when'), 'Season finished');
    for (const route of ['#/ladder', '#/squad', '#/season', '#/explore', '#/evidence', '#/player/112', '#/player/1']) {
      await P.go(route);
      P.click('#status-pill');
      assert.doesNotMatch(P.document.body.textContent, BAD_TEXT, route);
      P.click('#status-pill');
    }
  });

  test('no console errors', () => assert.deepEqual(P.errors, []));
});

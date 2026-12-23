// Gameweek time travel against the stub helper (results through GW11; history for GW5-10): the stepper, the URL and
// Back; every view reading only the rows as they stood (a value from later must never appear); "What happened next";
// the squad fetched per gameweek (loading, 404, Free Hit weeks); wording for an imported squad in a past week; file
// mode; provisional hindsight; and the N versus "–" evidence card. Expected values come from the stub's own rows.
import { test, describe, before, after } from 'node:test';
import assert from 'node:assert/strict';
import { open, sleep, waitFor, weakestByLevel, DASH } from './helpers.mjs';
import { startStub, livePayload, mySquadPlan, transfersNext, MY_CHIPS, MY_BANK, BLANK_REASON } from '../fixtures/stub-server.mjs';

const OPTS = { heartbeatMs: 120, pollMs: 50, recheckMs: 300, maxBackoffMs: 200, offlineAfter: 3 };
const post = async (S, what) => (await fetch(S.url + '__stub/' + what, { method: 'POST' })).json();
const stubState = async (S) => (await fetch(S.url + '__stub/state')).json();
const PAY = livePayload({ phase: 'partly' });
const HIST = PAY.datasets.history.rows;
const at = (g) => HIST.filter((r) => r.gw === g);
const LATEST = new Map(PAY.datasets.players.rows.map((p) => [p.id, p]));
const LID = { 'Must have': 'must', Buy: 'buy', Trending: 'trend', Watch: 'watch', Hold: 'hold', Sell: 'sell', N: 'n', [DASH]: 'dash' };
const OWN_WORDS = /your squad|you do not own|your 15\b|your season|your points|your own pick|template you lack|\bmy squad\b/i;
const live = (P) => waitFor(() => P.$('#status-pill').classList.contains('is-live'), { what: 'live data' });
const hashIs = (P, h) => waitFor(() => P.window.location.hash === h, { what: 'hash ' + h }).catch((e) => { throw new Error(e.message + ' (hash is ' + P.window.location.hash + '; toasts: ' + P.text('#toasts') + '; errors: ' + P.errors.join(' | ') + ')'); });
const price = (v) => '£' + v.toFixed(1) + 'm';
// no wording that calls someone else's squad "yours": reports where it was found
function noOwnWords(P, where) {
  const t = P.document.body.textContent.replace(/\s+/g, ' '), m = OWN_WORDS.exec(t);
  assert.equal(m, null, where + ': "' + (m ? t.slice(Math.max(0, m.index - 90), m.index + 50) : '') + '"');
  for (const e of P.$$('[aria-label],[title]')) for (const a of ['aria-label', 'title']) assert.doesNotMatch(e.getAttribute(a) || '', OWN_WORDS, where + ' ' + a);
}

describe('time travel: stepping through past gameweeks', () => {
  let S, P;
  before(async () => { S = await startStub({ scenario: 'partly-played' }); P = await open({ url: S.url, hash: '#/ladder', options: OPTS }); await live(P); });
  after(async () => { if (P) P.close(); if (S) await S.close(); });

  test('the stepper names the gameweek decided; the arrows, [ and ] and the menu step; the URL carries ?gw=; Back and "Back to now" work', async () => {
    await waitFor(() => P.text('#gw-long') === 'Gameweek 13', { what: 'stepper' });               // GW12 is being played: the next deadline is GW13's
    assert.equal(P.$('#gw-menu-btn').disabled, false);
    assert.equal(P.$('#gw-next').disabled, true);
    assert.equal(P.$('#past-banner').hidden, true);
    assert.equal(P.$('#gw-prev').disabled, false, 'prev enabled; hist ' + P.window.Ladder.store.hist.gws.join(',') + ' gw ' + P.window.Ladder.store.gw);
    P.click('#gw-prev');
    await hashIs(P, '#/ladder?gw=10');
    await waitFor(() => !P.$('#past-banner').hidden, { what: 'banner' });
    assert.equal(P.text('#past-banner .past-text'), 'Gameweek 11 as it looked before its deadline, with results to gameweek 10.');
    assert.equal(P.text('#gw-long'), 'Gameweek 11');
    assert.equal(P.text('#gw-short'), 'GW11');
    P.key('[');
    await hashIs(P, '#/ladder?gw=9');
    P.key(']');
    await hashIs(P, '#/ladder?gw=10');
    P.click('#gw-menu-btn');
    assert.deepEqual(P.$$('#gw-menu .gw-opt').map((b) => b.dataset.gw), ['latest', '10', '9', '8', '7', '6', '5']);
    assert.equal(P.$('#gw-menu [aria-selected="true"]').dataset.gw, '10');
    assert.deepEqual(P.$$('#gw-menu .gw-opt').slice(0, 2).map((b) => P.text(b)), ['Gameweek 13now, results to GW11', 'Gameweek 11results to GW10']);
    P.click(P.$('#gw-menu .gw-opt[data-gw="7"]'));
    await hashIs(P, '#/ladder?gw=7');
    assert.equal(P.$('#gw-menu').hidden, true);
    P.window.history.back();
    await hashIs(P, '#/ladder?gw=10');
    await waitFor(() => P.text('#gw-long') === 'Gameweek 11', { what: 'stepper follows Back' });
    assert.equal(P.$('#past-back').getAttribute('href'), '#/ladder');
    await P.go(P.$('#past-back').getAttribute('href'));
    await waitFor(() => P.$('#past-banner').hidden && P.text('#gw-long') === 'Gameweek 13', { what: 'latest again' });
  });

  test('links and player cards keep the gameweek being viewed', async () => {
    await P.go('#/ladder?gw=9');
    await waitFor(() => P.text('#gw-long') === 'Gameweek 10', { what: 'GW9' });
    const chip = P.$('.rung .chip');
    P.click(chip);              // the click handler adds ?gw=9 before the link is followed
    assert.match(chip.getAttribute('href'), /^#\/player\/\d+\?gw=9$/);
    P.window.Ladder.nav.openPlayer(Number(chip.dataset.id));
    await hashIs(P, '#/player/' + chip.dataset.id + '?gw=9');
    await P.go('#/ladder?gw=9');
  });

  test('as of GW9, the board reads only the GW9 rows: counts, prices, reasons; nothing from later, no "updated" time', async () => {
    await P.go('#/ladder?gw=9');
    const rows9 = at(9);
    for (const l of Object.keys(LID)) {
      const n = rows9.filter((r) => r.group === l).length;
      assert.equal(P.text(l === 'N' || l === DASH ? `#rung-${LID[l]} .n-count` : `.tally a[data-l="${LID[l]}"] b`), String(n), l + ' at GW9');
    }
    assert.equal(P.$$('.rung .chip').length, rows9.filter((r) => r.group !== 'N' && r.group !== DASH).length);
    assert.match(P.text('.page-lede'), new RegExp(`^${rows9.length} players, sorted by what to do with them before gameweek 10, as they stood then\\.`));
    assert.doesNotMatch(P.text('#board-head'), /updated \d|pulled on/);
    assert.ok(!P.document.body.textContent.includes(BLANK_REASON), 'a reason only in the latest rows never shows');
    const changed = rows9.find((r) => r.group !== 'N' && r.group !== DASH && LATEST.get(r.id) && LATEST.get(r.id).price !== r.price && P.$(`.rung .chip[data-id="${r.id}"]`));
    assert.ok(changed, 'a player whose price moved since GW9');
    assert.equal(P.text(`.rung .chip[data-id="${changed.id}"] .chip-price`), price(changed.price));
    assert.notEqual(price(changed.price), price(LATEST.get(changed.id).price));
  });

  test('the player card as of GW9: reason and six boxes from the GW9 row, later weeks greyed or set apart, what happened next, no chances', async () => {
    const r = at(9).find((x) => x.group === 'Buy' || x.group === 'Must have') || at(9)[0];
    await P.go('#/player/' + r.id + '?gw=9');
    await waitFor(() => P.$('#drawer-title') && P.$('#drawer .chart-points'), { what: 'drawer' });
    assert.equal(P.text('.drawer-reason'), r.reason);
    assert.notEqual(r.reason, LATEST.get(r.id).reason === r.reason ? null : LATEST.get(r.id).reason);
    assert.equal(P.$$('#drawer-checklist .check.is-on').length, r.checks.filter((c) => c.ticked === 'Yes').length);
    assert.match(P.text(Array.from(P.$$('#drawer .d-section h3')).find((h) => h.firstChild.textContent === 'The six boxes').querySelector('small')), /, to GW9$/);
    const boxesLater = PAY.datasets.boxes.rows.filter((b) => b.id === r.id && b.gw > 9).length;
    assert.equal(P.$$('#drawer .chart-climb .pt.is-later').length, boxesLater);
    const gamesLater = PAY.datasets.gw.rows.filter((g) => g.id === r.id && g.round > 9 && g.mins > 0).length;
    assert.equal(P.$$('#drawer .chart-points path.bar.is-after').length, gamesLater);
    if (gamesLater) assert.equal(P.text('#drawer .after-label'), 'after this point');
    assert.match(P.text('#drawer-hindsight'), new RegExp('He scored ' + r.pts_next + ' points? in GW10'));
    assert.match(P.text('#stat-pbuy'), /Not known for past gameweeks/);
    await P.go('#/ladder?gw=9');
  });

  test('"What happened next": the strip averages next-gameweek points by label from the GW9 rows; chips show each player\'s', async () => {
    await P.go('#/ladder?gw=9');
    assert.match(P.text('#hindsight'), /^What happened next ?In GW10 these went on to score:/);
    const rows9 = at(9);
    for (const [l, id] of Object.entries(LID)) {
      const v = rows9.filter((r) => r.group === l && r.pts_next != null).map((r) => r.pts_next);
      const el = P.$(`#hindsight .hind-l[data-l="${id}"]`);
      if (!v.length) { assert.equal(el, null, l); continue; }
      assert.equal(el.dataset.avg, (v.reduce((a, b) => a + b, 0) / v.length).toFixed(1), l + ' average');
      assert.equal(el.dataset.n, String(v.length), l + ' players');
    }
    const chip = P.$('.rung .chip');
    const row = rows9.find((r) => r.id === Number(chip.dataset.id));
    if (row.pts_next != null) assert.equal(chip.querySelector('.hind').dataset.pts, String(row.pts_next));
  });

  test('Explore at GW9: the GW9 rows, a column for what happened next, and what was not known then hidden with a reason', async () => {
    await P.go('#/explore?gw=9');
    await waitFor(() => P.$('#xtable'), { what: 'table' });
    assert.equal(P.$$('#xtable tbody tr').length, at(9).length);
    assert.equal(P.text('#xtable th.is-hind'), 'Then: GW10');
    for (const f of ['p_buy', 'p_sell', 'proven_now', 'gap']) assert.equal(P.$(`.sort-btn[data-sort="${f}"]`), null, f + ' hidden');
    assert.match(P.text('.result-line'), /Not known for past gameweeks: .*proven-manager ownership.*availability/);
  });

  test('My team as held in GW9: fetched once, the picks of that week, ranked from the GW9 rows, with what happened next and the bank then', async () => {
    const plan = mySquadPlan();
    await P.go('#/squad?gw=9');
    await waitFor(() => P.$('#pitch'), { what: 'past squad' });
    const ids = (sel) => P.$$(sel).map((s) => Number(s.dataset.id)).sort((a, b) => a - b);
    assert.deepEqual(ids('#pitch .shirt, .bench .shirt'), plan(9).slice().sort((a, b) => a - b));
    const byId = new Map(at(9).map((r) => [r.id, r]));
    const expected = weakestByLevel(plan(9).map((id) => byId.get(id)).filter(Boolean));     // the GW9 rows carry the level as it was then
    assert.deepEqual(P.$$('#todo li.todo').map((li) => Number(li.dataset.id)).slice(0, 3), expected.slice(0, 3).map((p) => p.id));
    const track = PAY.datasets.mygw.rows;
    assert.equal(P.text('#todo-hindsight p:not(.eyebrow)'), 'You scored ' + track.find((r) => r.gw === 10).points + ' points in GW10.');
    assert.equal(P.text('#todo-transfers'), 'No transfers made for GW10.');
    assert.match(P.text('#todo .card-sub'), new RegExp('In the bank: ' + price(Math.round((MY_BANK + 0.2) * 10) / 10).replace('.', '\\.')));
    assert.match(P.text('#pitch-caption'), /^Your squad as it stood in gameweek 9\. Starting eleven \(\d-\d-\d\), captain and bench are your own picks\./);
    P.app = P.window.Ladder.app; P.app.rerender();
    assert.equal((await stubState(S)).pastRequests.filter((x) => x === 'mine:9').length, 1, 'fetched once, not on every render');
  });

  test('transfers as made: real transfers with labels as of that week; a Free Hit said to be a one-week team', async () => {
    const plan = mySquadPlan(), name = (g, id) => { const r = at(g).find((x) => x.id === id); return r.player + ' (' + r.group + ')'; };
    await P.go('#/squad?gw=10');
    await waitFor(() => P.$('#todo-transfers'), { what: 'GW10 squad' });
    const tn10 = transfersNext(plan, 10, MY_CHIPS);
    assert.equal(P.text('#todo-transfers'), 'Transfers made for GW11: in ' + tn10.in.map((id) => name(10, id)).join(', ') + '; out ' + tn10.out.map((id) => name(10, id)).join(', ') + '.');
    await P.go('#/squad?gw=6');
    await waitFor(() => P.$('#todo-transfers'), { what: 'GW6 squad' });
    const tn6 = transfersNext(plan, 6, MY_CHIPS);
    assert.equal(tn6.chip, 'freehit');
    assert.equal(P.text('#todo-transfers'), 'Free Hit in GW7: a one-week team (in ' + tn6.in.map((id) => name(6, id)).join(', ') + '; out ' + tn6.out.map((id) => name(6, id)).join(', ') + '), not lasting transfers; the squad went back afterwards.');
    await P.go('#/squad?gw=7');
    await waitFor(() => P.$('#pitch-caption'), { what: 'GW7 squad' });
    assert.match(P.text('#pitch-caption'), /Chip that week: Free hit\./);
  });

  test('an imported squad in a past week: worded as theirs, the comparison hidden; a team that did not play gives the helper\'s sentence', async () => {
    await post(S, 'preload?ids=1234567,3333333');
    await P.go('#/squad/1234567?gw=9');
    await waitFor(() => P.text('#squad-heading') === 'Kloppage Time on the ladder' && P.$('#pitch'), { what: 'imported GW9' });
    assert.equal(P.text('.squad-head .week-when'), 'Gameweek 10As held after gameweek 9');
    assert.equal(P.text('#view-title'), 'Gameweek 10');
    assert.equal(P.text('#view-sub'), 'Kloppage Time, as held after gameweek 9');
    assert.ok(P.$('#compare-hidden'));
    assert.match(P.text('#todo-hindsight'), /They scored \d+ points in GW10\./);
    assert.equal(P.text('#past-banner .past-text'), 'Gameweek 10 as it looked before its deadline, with results to gameweek 9.');
    noOwnWords(P, 'squad view, GW9');
    await P.go('#/ladder?gw=9');
    assert.deepEqual(P.$$('[id^="board-own-"]').map((b) => P.text(b)), ['Everyone', 'Theirs', 'Not theirs']);
    noOwnWords(P, 'ladder, GW9');
    await P.go('#/squad/3333333?gw=9');
    await waitFor(() => P.$('#no-squad') && P.$('#no-squad').dataset.state === 'missing', { what: '404' });
    assert.ok(P.text('#no-squad').includes('Late Starters did not play gameweek 9.'));
    await P.go('#/squad?gw=9');
  });

  test('How it works is not time-travelled, and the banner says so', async () => {
    await P.go('#/evidence?gw=9');
    assert.match(P.text('#past-banner'), /This page does not go back in time\./);
    assert.ok(P.$('#n-dash-take'));
  });

  test('a gameweek the live data does not have falls back to the latest, with a note', async () => {
    await P.go('#/ladder?gw=99');
    await hashIs(P, '#/ladder');
    assert.ok(P.text('#toasts').includes('There is no past gameweek 99 in the live data. Showing the latest.'));
    assert.equal(P.$('#past-banner').hidden, true);
  });

  test('N versus –: the live scores beside the saved study, with the caveat', async () => {
    await P.go('#/evidence');
    const ls = PAY.label_scores_live, n = ls.rows.find((r) => r.label === 'N'), d = ls.rows.find((r) => r.label === DASH);
    const t = P.text('#n-dash-take');
    assert.ok(t.startsWith('In GW' + ls.gw_from + '–' + ls.gw_to + ', N players went on to score ' + n.points_next_game.toFixed(1) + ' points in their next game and “–” players ' + d.points_next_game.toFixed(1)), t);
    assert.ok(t.includes((n.points_next_game - d.points_next_game).toFixed(1) + ' more for N'), t);
    assert.match(P.text('#n-dash-caveat'), /include the ones the rules were tuned on/);
    assert.equal(P.$$('#ev-n-dash .chart-n-dash path.bar').length, 3);
  });

  test('no console errors', () => assert.deepEqual(P.errors, []));
});

describe('time travel when GW12 is provisional', () => {
  let S, P;
  before(async () => { S = await startStub({ scenario: 'provisional' }); P = await open({ url: S.url, hash: '#/ladder?gw=11', options: OPTS }); await live(P); });
  after(async () => { if (P) P.close(); if (S) await S.close(); });

  test('a deep link to a past week waits for the live data, then shows it; GW12 points are marked provisional', async () => {
    await waitFor(() => P.text('#gw-long') === 'Gameweek 12', { what: 'GW11 after load' });
    assert.match(P.text('#hindsight'), /\(provisional: FPL has not confirmed GW12 yet\)\./);
    assert.ok(P.$('.chip .hind.is-prov'));
    const r = livePayload({ phase: 'provisional' }).datasets.history.rows.find((x) => x.gw === 11 && x.pts_next != null && x.provisional);
    await P.go('#/player/' + r.id + '?gw=11');
    await waitFor(() => P.$('#drawer-hindsight'), { what: 'drawer' });
    assert.match(P.text('#drawer-hindsight'), new RegExp('He scored ' + r.pts_next + ' points? in GW12 \\(provisional\\)'));
    // at GW9 the next week (GW10) is confirmed; only the three-week sum (GW10-12) includes the provisional GW12
    const r9 = livePayload({ phase: 'provisional' }).datasets.history.rows.find((x) => x.gw === 9 && x.pts_next != null && x.pts_next3 != null);
    assert.equal(r9.provisional, true, 'the helper marks the row: its hindsight includes GW12');
    await P.go('#/player/' + r9.id + '?gw=9');
    await waitFor(() => P.text('#drawer-hindsight') && P.text('#drawer-hindsight').includes('GW10'), { what: 'GW9 drawer' });
    assert.ok(!/GW10 \(provisional\)/.test(P.text('#drawer-hindsight')), P.text('#drawer-hindsight'));
    assert.match(P.text('#drawer-hindsight'), /over GW10–12 \(GW12 provisional\)/);
    await P.go('#/ladder?gw=9');
    // the next game (GW10) is confirmed; the expected-against-scored line covers GW10-12, so it says GW12 is provisional
    assert.doesNotMatch(P.text(P.$('#hindsight > p:not(.eyebrow):not(#hindsight-level)')), /provisional/);
    assert.match(P.text('#hindsight-level'), /\(GW12 provisional\)\.$/);
    assert.equal(P.$('.chip .hind.is-prov'), null);
  });

  test('no console errors', () => assert.deepEqual(P.errors, []));
});

describe('time travel in file mode', () => {
  let P;
  before(async () => { P = await open({ hash: '#/ladder' }); });
  after(() => P && P.close());

  test('the stepper is there but disabled, saying past gameweeks need the live app; a ?gw= link falls back to the latest', async () => {
    assert.equal(P.$('#gw-menu-btn').disabled, true);
    assert.equal(P.$('#gw-menu-btn').title, 'Past gameweeks need the live app');
    assert.equal(P.text('#gw-long'), 'Gameweek 13');
    await P.go('#/ladder?gw=9');
    await hashIs(P, '#/ladder');
    assert.ok(P.text('#toasts').includes('Past gameweeks need the live app'));
    await P.go('#/evidence');
    assert.match(P.text('#n-dash-hidden'), /Needs the live app/);
  });

  test('no console errors', () => assert.deepEqual(P.errors, []));
});

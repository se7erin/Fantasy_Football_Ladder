// The built app opened as a file (saved snapshot): routing, This week, Players (board and table), the player drawer, Season,
// How it works and search, checked against facts computed independently from source/data.
import { test, describe, before, after } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { open, facts, rows, sleep, waitFor, ROOT, weakestFirst, DASH } from './helpers.mjs';

const F = facts();
const P0 = F.players[0];
const BOARD = ['Must have', 'Buy', 'Trending', 'Watch', 'Hold', 'Sell'];
const LID = { 'Must have': 'must', Buy: 'buy', Trending: 'trend', Watch: 'watch', Hold: 'hold', Sell: 'sell', N: 'n' };
const num = (a) => a.slice().sort((x, y) => x - y);

describe('opened as a file: the home page and the board', () => {
  let P;
  before(async () => { P = await open(); });
  after(() => P && P.close());

  test('opens on This week with the saved-snapshot status read from the data', () => {
    assert.equal(P.document.documentElement.dataset.view, 'squad');
    assert.equal(P.$('.nav [data-nav="squad"]').getAttribute('aria-current'), 'page');
    const year = Number(/\d{4}$/.exec(P0.pulled)[0]);
    const shortDate = year === new Date().getFullYear() ? P0.pulled.replace(/\s+\d{4}$/, '') : P0.pulled;
    assert.equal(P.text('#status-pill .pill-long'), `Saved snapshot, ${shortDate}`);
    assert.equal(P.text('#status-pill .pill-short'), `Saved ${shortDate}`, 'the short pill keeps the date');
    assert.equal(P.text('#gw-long'), 'Gameweek ' + P0.decision_gw);
    assert.equal(P.text('#gw-short'), 'GW' + P0.decision_gw);
    assert.equal(P.text('.week-when'), 'Gameweek ' + P0.decision_gw);
    assert.match(P.text('#week-how'), new RegExp(`saved snapshot of ${P0.pulled}.*run\\.sh for live data and a plan for the week`));
    assert.equal(P.$('#live-banner').hidden, true, 'no live banner when opened as a file');
  });

  test('every rung count equals the count computed from players.json', async () => {
    await P.go('#/ladder');
    for (const l of BOARD) {
      const rung = P.$(`.rung[data-label="${l}"]`);
      assert.ok(rung, 'rung for ' + l);
      assert.equal(Number(rung.querySelector('.rung-count').dataset.count), F.counts[l], l + ' count');
      const chips = Array.from(rung.querySelectorAll('.chip'));
      assert.equal(chips.length, F.counts[l], l + ' chips');
      for (const c of chips) assert.equal(F.byId.get(Number(c.dataset.id)).group, l, 'chip on the ' + l + ' rung');
      assert.equal(P.text(`.tally a[data-l="${LID[l]}"] b`), String(F.counts[l]), l + ' in the head');
    }
    assert.equal(P.$$('.rung .chip').length, F.players.length - F.counts.N - F.counts[DASH]);
    assert.equal(P.text('#rung-n .n-count'), String(F.counts.N));
    assert.equal(P.$('#rung-n').getAttribute('href'), '#/explore?labels=n');
    // "–", the app's split of N, computed here from the saved rows the same way the helper does
    assert.equal(F.counts.N + F.counts[DASH], F.nBeforeSplit);
    assert.ok(F.counts[DASH] > 0 && F.counts.N > 0);
    assert.equal(P.text('#rung-dash .n-count'), String(F.counts[DASH]));
    assert.equal(P.$('#rung-dash').getAttribute('href'), '#/explore?labels=dash');
    assert.match(P.text('#rung-dash'), /No or one box this week, or no recent games/);
  });

  test('the head says what the board is; the table is one click away', () => {
    assert.match(P.text('.page-lede'), new RegExp(`^${F.players.length} players, sorted by what to do with them before gameweek ${P0.decision_gw}\\. The labels do not depend on who you own\\.`));
    assert.deepEqual(P.$$('.seg-links a').map((a) => [P.text(a), a.getAttribute('href'), a.getAttribute('aria-current')]), [['Board', '#/ladder', 'page'], ['Table', '#/explore', null]]);
  });

  test('position, club, name and my-squad filters act on the board', async () => {
    const labelled = F.players.filter((p) => p.group !== 'N');
    P.click('.board-bar .seg button[data-pos="DEF"]');
    let chips = P.$$('.rung .chip');
    assert.equal(chips.length, labelled.filter((p) => p.pos === 'DEF').length);
    for (const c of chips) assert.equal(F.byId.get(Number(c.dataset.id)).pos, 'DEF');
    assert.equal(P.text('#board-count'), `${chips.length} of ${labelled.length} match`);
    P.click('.board-bar .seg button[data-pos="all"]');
    P.change('#board-team', 'BHA');
    chips = P.$$('.rung .chip');
    assert.equal(chips.length, labelled.filter((p) => p.team === 'BHA').length);
    for (const l of BOARD) assert.equal(Number(P.$(`.rung[data-label="${l}"] .rung-count`).dataset.count), labelled.filter((p) => p.team === 'BHA' && p.group === l).length, 'BHA ' + l);
    P.change('#board-team', 'all');
    P.input('#board-q', 'haal');
    await sleep(220);
    assert.deepEqual(P.$$('.rung .chip').map((c) => F.byId.get(Number(c.dataset.id)).player), ['Haaland']);
    P.input('#board-q', '');
    await sleep(220);
    P.click('#board-own-yes');
    assert.deepEqual(num(P.$$('.rung .chip').map((c) => Number(c.dataset.id))), num(F.yours.filter((p) => p.group !== 'N').map((p) => p.id)));
    P.click('#board-own-no');
    assert.deepEqual(num(P.$$('.rung .chip').map((c) => Number(c.dataset.id))), num(labelled.filter((p) => p.yours !== 'Yes').map((p) => p.id)));
    P.click('#board-own-all');
    assert.equal(P.$$('.rung .chip').length, labelled.length);
  });

  test('no console errors', () => assert.deepEqual(P.errors, []));
});

describe('routing and the player drawer', () => {
  let P;
  before(async () => { P = await open(); });
  after(() => P && P.close());

  test('each route renders its view and marks the navigation', async () => {
    // the table is the other half of Players
    for (const [v, title, nav = v] of [['squad', 'This week'], ['explore', 'Players', 'ladder'], ['season', 'Season'], ['evidence', 'How it works'], ['ladder', 'Players']]) {
      await P.go('#/' + v);
      assert.equal(P.document.documentElement.dataset.view, v);
      assert.equal(P.text('#view-title'), title);
      assert.equal(P.$(`.nav [data-nav="${nav}"]`).getAttribute('aria-current'), 'page');
      assert.equal(P.$$('.nav [aria-current="page"]').length, 1);
    }
  });

  test('the number keys open the pages in the navigation: four, as Top managers has no data here', async () => {
    assert.deepEqual(P.$$('.rail .nav a').filter((x) => !x.hidden).map((x) => x.dataset.nav), ['squad', 'ladder', 'season', 'evidence']);
    for (const [k, v] of [['2', 'ladder'], ['3', 'season'], ['4', 'evidence'], ['1', 'squad']]) { P.key(k); await waitFor(() => P.document.documentElement.dataset.view === v, { what: k + ' opens ' + v }); }
    P.key('5'); await sleep(50);
    assert.equal(P.document.documentElement.dataset.view, 'squad', 'no fifth page, nothing happens');
  });

  test('an unknown route falls back to This week with a notice', async () => {
    await P.go('#/no-such-page');
    assert.equal(P.document.documentElement.dataset.view, 'squad');
    assert.match(P.text('#toasts'), /There is no page at #\/no-such-page/);
  });

  test('a player opens over the current view, arrows step through the list, Esc closes', async () => {
    await P.go('#/explore');
    await P.go('#/player/112');
    assert.equal(P.$('#drawer').hidden, false);
    assert.equal(P.document.documentElement.dataset.view, 'explore', 'base view kept');
    assert.equal(P.text('#drawer-title'), F.byId.get(112).player);
    const before = P.text('#drawer-title');
    P.key('ArrowRight');
    await sleep(40);
    assert.notEqual(P.text('#drawer-title'), before, 'next player');
    assert.match(P.window.location.hash, /^#\/player\/\d+$/);
    P.key('Escape');
    await waitFor(() => P.$('#drawer').hidden, { what: 'drawer closed' });
    assert.equal(P.window.location.hash, '#/explore');
  });

  test('opening a player fills the six-box checklist and his charts from the data', async () => {
    const id = 112;
    await P.go('#/player/' + id);
    const chk = rows('data/all/checklist.json').filter((r) => r.id === id);
    assert.equal(P.$$('#drawer-checklist .check').length, 6);
    assert.equal(P.$$('#drawer-checklist .check.is-on').length, chk.filter((r) => r.ticked === 'Yes').length);
    assert.deepEqual(P.$$('#drawer-checklist .check').map((c) => c.dataset.box), chk.sort((a, b) => a.order - b.order).map((r) => r.box));
    assert.equal(P.$$('.chart-climb .pt').length, rows('data/all/boxes.json').filter((r) => r.id === id).length, 'one climb point per gameweek of box history');
    assert.equal(P.$$('.chart-points path.bar').length, rows('data/gw.json').filter((r) => r.id === id && r.mins > 0).length, 'one bar per game played');
    assert.equal(P.$$('.chart-labelhist path.bar').length, 7);
    assert.match(P.text('#stat-pbuy'), new RegExp(F.byId.get(id).p_buy + '%'));
    assert.equal(P.text('.drawer-reason'), F.byId.get(id).reason);
    assert.equal(P.text('.drawer-title .badge-t'), F.byId.get(id).group);
  });

  test('a player with no box history gets empty states, not invented values', async () => {
    const withChecklist = new Set(rows('data/all/checklist.json').map((r) => r.id));
    const p = F.players.find((x) => !withChecklist.has(x.id));
    await P.go('#/player/' + p.id);
    assert.equal(P.text('#drawer-title'), p.player);
    assert.equal(P.$('#drawer-checklist'), null);
    assert.equal(P.$$('#drawer-panel .empty').length >= 2, true);
    assert.match(P.text('#drawer-panel'), /No box history/);
  });

  test('a deep link opens the player over This week and closing returns there', async () => {
    const Q = await open({ hash: '#/player/1' });
    try {
      assert.equal(Q.$('#drawer').hidden, false);
      assert.equal(Q.text('#drawer-title'), F.byId.get(1).player);
      Q.click('#drawer-close');
      await waitFor(() => Q.$('#drawer').hidden, { what: 'closed' });
      assert.equal(Q.window.location.hash, '#/squad');
      assert.deepEqual(Q.errors, []);
    } finally { Q.close(); }
  });

  test('global search finds a player, Enter opens him, "/" focuses the box', async () => {
    await P.go('#/ladder');
    P.key('/');
    assert.equal(P.document.activeElement.id, 'search');
    P.input('#search', 'haal');
    const first = P.$('#search-results .sr-item');
    assert.equal(F.byId.get(Number(first.dataset.id)).player, 'Haaland');
    P.key('Enter', P.$('#search'));
    await sleep(40);
    assert.equal(P.window.location.hash, '#/player/' + first.dataset.id);
  });

  test('early in a season the label path never names a gameweek before GW1', () => {
    const S = P.window.Ladder.store, keep = S.meta.results_through;
    try {
      S.meta.results_through = 3;
      const el = P.window.Ladder.ui.labelPath({ trail: ['N', null, 'Watch', 'Buy', 'Buy'] });
      const titles = Array.from(el.querySelectorAll('i')).map((i) => i.getAttribute('title'));
      assert.deepEqual(titles, ['N', 'no label', 'After GW1: Watch', 'After GW2: Buy', 'After GW3: Buy']);
    } finally { S.meta.results_through = keep; }
  });

  test('the theme toggle switches theme', async () => {
    const t0 = P.document.documentElement.getAttribute('data-theme');
    P.click('.rail [data-theme-toggle]');
    assert.notEqual(P.document.documentElement.getAttribute('data-theme'), t0);
    P.click('.rail [data-theme-toggle]');
    assert.equal(P.document.documentElement.getAttribute('data-theme'), t0);
  });

  test('no console errors', () => assert.deepEqual(P.errors, []));
});

describe('This week and Season, from the saved snapshot', () => {
  let P;
  const team = rows('data/myteam.json');
  before(async () => { P = await open({ hash: '#/squad' }); });
  after(() => P && P.close());

  test('the pitch shows exactly the 15 players marked yours: 11 starting, 4 on the bench', () => {
    assert.deepEqual(num(P.$$('.shirt').map((s) => Number(s.dataset.id))), num(F.yours.map((p) => p.id)));
    assert.equal(P.$$('#pitch .shirt').length, team.filter((r) => r.role !== 'Bench').length);
    assert.deepEqual(P.$$('.bench .shirt').map((s) => Number(s.dataset.id)), team.filter((r) => r.role === 'Bench').sort((a, b) => a.order - b.order).map((r) => r.id));
    const cap = P.$$('.shirt').filter((s) => s.querySelector('.shirt-cap'));
    assert.deepEqual(cap.map((s) => Number(s.dataset.id)), team.filter((r) => r.role === 'Captain').map((r) => r.id));
    for (const s of P.$$('.shirt')) assert.equal(s.dataset.l, LID[F.byId.get(Number(s.dataset.id)).group], 'the label on each shirt');
    // the shirts themselves are in the club's colours
    for (const s of P.$$('.shirt')) assert.equal(s.querySelector('svg.kit').dataset.team, F.byId.get(Number(s.dataset.id)).team);
  });

  test('What to do: all 15 weakest first; swaps for the weakest three and any Sell, same position, not in the squad, at most 3 a club', () => {
    const team = rows('data/myteam.json').slice().sort((a, b) => a.order - b.order).map((r) => F.byId.get(r.id));
    const ranked = weakestFirst(team);
    const flagged = ranked.filter((p, i) => i < 3 || p.group === 'Sell' || p.avail === 'Out');
    const keep = ranked.filter((p) => !flagged.includes(p) && (p.group === 'Buy' || p.group === 'Must have'));
    assert.deepEqual(P.$$('#todo-list > li.todo').map((li) => Number(li.dataset.id)), ranked.filter((p) => !keep.includes(p)).map((p) => p.id));
    assert.deepEqual(P.$$('#todo-keep li.todo').map((li) => Number(li.dataset.id)), keep.map((p) => p.id));
    assert.equal(P.text('#todo-keep summary'), 'Keep: ' + keep.length + ' players on Buy or Must have');
    for (const li of P.$$('#todo li.todo')) assert.equal(Number(li.dataset.rank), ranked.findIndex((p) => p.id === Number(li.dataset.id)) + 1);
    assert.deepEqual(P.$$('#todo li.todo.is-flag').map((li) => Number(li.dataset.id)), flagged.map((p) => p.id));
    assert.match(P.text('#todo .todo-rule'), /this app’s own rule; the saved study tested the labels, not this ranking/);
    const inSquad = new Set(team.map((p) => p.id));
    for (const li of P.$$('#todo li.todo.is-flag')) {
      const out = F.byId.get(Number(li.dataset.id));
      const clubs = {};
      for (const p of team) if (p.id !== out.id) clubs[p.team] = (clubs[p.team] || 0) + 1;
      const alts = Array.from(li.querySelectorAll('.alt')).map((a) => F.byId.get(Number(a.dataset.id)));
      assert.ok(alts.length >= 1 && alts.length <= 3, 'one to three suggestions for ' + out.player);
      for (const q of alts) assert.ok(q.pos === out.pos && (q.group === 'Buy' || q.group === 'Must have') && !inSquad.has(q.id) && (clubs[q.team] || 0) < 3, q.player + ' for ' + out.player);
      const order = alts.map((q) => (q.group === 'Must have' ? 0 : 1));
      assert.deepEqual(order, order.slice().sort(), 'Must have first');
    }
  });

  test('Season: the headline, and the season, rank and copy-team charts are drawn from the data', async () => {
    await P.go('#/season');
    const all = rows('data/mygw.json').sort((a, b) => a.gw - b.gw), last = all[all.length - 1], gap = last.cum_points - last.cum_average;
    assert.equal(P.text('#season-headline'), `${last.cum_points} points, ${Math.abs(gap)} ${gap > 0 ? 'more' : 'fewer'} than the average manager.`);
    const facts = P.text('.season-facts'), best = Math.max(...all.map((r) => r.points));
    assert.match(facts, new RegExp(`Best gameweek${best}gameweek ${all.filter((r) => r.points === best)[0].gw}`));
    assert.match(facts, new RegExp(`Weeks above the average${all.filter((r) => r.points > r.average).length} of ${all.length}`));
    const mygw = rows('data/mygw.json'), follow = rows('data/follow.json').sort((a, b) => a.gw - b.gw);
    assert.equal(P.$$('.chart-mygw path.bar').length, mygw.length);
    assert.equal(P.$$('.chart-cum path.series').length, 1, 'one line: the lead');
    assert.equal(P.$$('.chart-rank path.series').length, 1);
    assert.equal(P.$('#season-study').open, false, 'the study is folded');
    assert.equal(P.$('#season-from'), null, 'where the points came from needs the live data');
    assert.equal(P.$$('.chart-follow path.series').length, 3);
    const z = follow[follow.length - 1];
    assert.match(P.text('#follow-title').toLowerCase(), /copying/);
    const t = P.text(P.$('#follow-title').closest('section').querySelector('.takeaway'));
    assert.ok(t.includes(String(z.cum_follow)) && t.includes(String(z.cum_you)) && t.includes(String(z.cum_average)), t);
  });

  test('the season caption states the totals from mygw, not the inherited "average is lower" claim', () => {
    const z = rows('data/mygw.json').sort((a, b) => a.gw - b.gw).slice(-1)[0];
    const t = P.text('#mygw-caption');
    assert.equal(t, `The average is the one FPL publishes for all managers: ${z.cum_average.toLocaleString('en-GB')} points from gameweek 3 to ${z.gw}.`);
    assert.equal(P.$$('.chart-mygw .ref-average').length, rows('data/mygw.json').length, 'one mark a week: the average');
    assert.equal(P.$$('.chart-mygw .ref').length, rows('data/mygw.json').length);
  });

  test('template: the players you lack, highest proven-manager share first', () => {
    const tpl = rows('data/template.json');
    const mine = new Set(F.yours.map((p) => p.id));
    const lack = tpl.filter((r) => !mine.has(r.id)).sort((a, b) => b.good_pct - a.good_pct);
    const shown = P.$$('#tpl-lack .tpl-row').map((r) => Number(r.dataset.id));
    assert.deepEqual(shown, lack.slice(0, 10).map((r) => r.id));
    assert.equal(P.$$('#tpl-own .tpl-row').length, tpl.length - lack.length);
  });

  test('no console errors', () => assert.deepEqual(P.errors, []));
});

describe('explore', () => {
  let P;
  before(async () => { P = await open({ hash: '#/explore' }); });
  after(() => P && P.close());
  const ids = () => P.$$('#xtable tbody tr').map((r) => Number(r.dataset.id));

  test('lists every player; label toggles filter; columns sort both ways', () => {
    assert.equal(ids().length, F.players.length);
    P.click('.ltog[data-l="buy"]');
    assert.equal(ids().length, F.counts.Buy);
    for (const id of ids()) assert.equal(F.byId.get(id).group, 'Buy');
    P.click('.ltog[data-l="buy"]');
    assert.equal(ids().length, F.players.length);
    P.click('.sort-btn[data-sort="price"]');
    assert.equal(F.byId.get(ids()[0]).price, Math.max(...F.players.map((p) => p.price)));
    assert.equal(P.$('th[aria-sort] .sort-btn').dataset.sort, 'price');
    P.click('.sort-btn[data-sort="price"]');
    assert.equal(F.byId.get(ids()[0]).price, Math.min(...F.players.map((p) => p.price)));
  });

  test('search, club, position and price filters combine', async () => {
    P.input('#x-q', 'haaland');
    await sleep(160);
    assert.deepEqual(ids().map((id) => F.byId.get(id).player), ['Haaland']);
    P.input('#x-q', '');
    await sleep(160);
    P.change('#x-team', 'ARS');
    assert.equal(ids().length, F.players.filter((p) => p.team === 'ARS').length);
    P.click('.filters .seg button[data-pos="DEF"]');
    assert.equal(ids().length, F.players.filter((p) => p.team === 'ARS' && p.pos === 'DEF').length);
    P.change('#x-team', 'all');
    P.click('.filters .seg button[data-pos="all"]');
    P.change('#x-pmax', '5');
    assert.equal(ids().length, F.players.filter((p) => p.price <= 5).length);
    P.change('#x-pmax', '99');
    P.change('#x-own', 'yes');
    assert.deepEqual(num(ids()), num(F.yours.map((p) => p.id)));
    P.change('#x-own', 'all');
    assert.equal(ids().length, F.players.length);
  });

  test('a query in the route sets the filters (#/explore?labels=n)', async () => {
    await P.go('#/explore?labels=n');
    assert.equal(ids().length, F.counts.N);
    await P.go('#/explore?labels=dash');
    assert.equal(ids().length, F.counts[DASH]);
    for (const id of ids()) assert.equal(F.shown.get(id), DASH);
    await P.go('#/explore?labels=must,buy&own=no');
    assert.equal(ids().length, F.players.filter((p) => (p.group === 'Buy' || p.group === 'Must have') && p.yours !== 'Yes').length);
    await P.go('#/explore?labels=');
  });

  test('a row opens the player; the compare tray holds three', async () => {
    await P.go('#/explore');
    P.click(P.$$('#xtable tbody tr')[1].querySelector('td:nth-child(3)'));
    await sleep(40);
    assert.equal(P.window.location.hash, '#/player/' + ids()[1]);
    P.key('Escape');
    await waitFor(() => P.$('#drawer').hidden, { what: 'drawer closed' });
    const boxes = P.$$('#xtable .cmp-box');
    for (const b of boxes.slice(0, 4)) P.click(b);
    assert.equal(P.$$('#tray .tray-slot:not(.is-empty)').length, 3);
    assert.match(P.text('#toasts'), /holds three players/);
    P.click('#open-compare');
    assert.equal(P.$$('#compare .cmp-col').length, 3);
    assert.equal(P.$$('#compare .chart-cmp path.bar').length > 0, true);
    P.key('Escape');
    assert.equal(P.$('#compare'), null);
  });

  test('no console errors', () => assert.deepEqual(P.errors, []));
});

describe('evidence', () => {
  let P;
  before(async () => { P = await open({ hash: '#/evidence' }); });
  after(() => P && P.close());

  test('charts are drawn from the saved study with takeaways computed from it', () => {
    const lt = rows('data/all/ladder_test.json');
    assert.equal(P.$$('#ev-ladder-test path.bar').length, lt.filter((r) => r.points_next_game != null).length + lt.filter((r) => r.this_season != null).length);
    const rec = rows('data/all/record.json'), done = rec.filter((r) => r.kind === 'Replayed');
    assert.equal(P.$$('#ev-record .panel').length, 6);
    assert.match(P.text('#ev-record .takeaway'), new RegExp(`Must have outscored N in ${done.filter((r) => r.must > r.n).length} of ${done.length} replayed weeks`));
    const cc = rows('data/all/chance_check.json');
    const band = (t) => { let m; if ((m = /^Under (\d+)%$/.exec(t))) return [0, +m[1]]; if ((m = /^(\d+)% to (\d+)%$/.exec(t))) return [+m[1], +m[2]]; m = /^(\d+)% or more$/.exec(t); return [+m[1], 100]; };
    const inside = cc.filter((r) => { const [lo, hi] = band(r.chance_given); return r.happened_pct >= lo && r.happened_pct <= hi; }).length;
    assert.equal(P.$$('#ev-chances .pt').length, cc.length);
    assert.match(P.text('#ev-chances .takeaway'), new RegExp(`In ${inside} of ${cc.length} bands`));
    assert.equal(P.$$('#ev-splits path.bar').length, rows('data/all/splits.json').length);
    assert.equal(P.$$('#ev-signals tbody tr').length, rows('data/signals.json').length);
    assert.equal(P.$$('#ev-habits tbody tr').length, rows('data/habits.json').length);
    assert.equal(P.$$('#ev-next-steps .ib-row:not(.head)').length, rows('data/all/next_steps.json').length);
  });

  test('captions are true of the chart beside them and computed from its rows', () => {
    const lt = rows('data/all/ladder_test.json');
    const pw = lt.reduce((s, r) => s + r.player_weeks, 0).toLocaleString('en-GB');
    const seasons = /on the (\d{4}\/\d{2}) and (\d{4}\/\d{2}) seasons/.exec(fs.readFileSync(path.join(ROOT, 'source/README.md'), 'utf8'));
    const study = rows('data/all/record.json').filter((r) => r.kind === 'Replayed').map((r) => r.gw);
    const lc = P.text('#lt-caption');
    assert.doesNotMatch(lc, /first four number columns|which is why its Must have figure is higher/);
    assert.ok(lc.includes(`${seasons[1]} and ${seasons[2]}, ${pw} player-weeks the rules were not tuned on`), lc);
    assert.ok(lc.includes(`gameweeks ${Math.min(...study)} to ${Math.max(...study)}, the weeks the rules were tuned on`), lc);
    const up = lt.filter((r) => r.this_season > r.points_next_game).map((r) => r.group);
    const down = lt.filter((r) => r.this_season < r.points_next_game).map((r) => r.group);
    const list = (a) => (a.length <= 1 ? a.join('') : a.slice(0, -1).join(', ') + ' and ' + a[a.length - 1]);
    assert.ok(lc.includes('Higher this season: ' + list(up) + '.') && lc.includes('Lower this season: ' + list(down) + '.'), lc);
    const pending = rows('data/all/record.json').filter((r) => r.kind !== 'Replayed');
    assert.ok(P.text('#rec-caption').includes(`Gameweek ${pending[0].gw} is marked “${pending[0].kind}” in the saved study`));
    assert.doesNotMatch(P.text('#rec-caption'), /fill in when the data is refreshed/);
    for (const from of new Set(rows('data/all/splits.json').map((r) => r.from))) assert.ok(P.text('#splits-caption').includes(from.toLowerCase()), from);
    assert.doesNotMatch(P.text('#splits-caption'), /ignores fixtures, price and who owns the player/);
    const sigNote = JSON.parse(fs.readFileSync(path.join(ROOT, 'source/data/signals.json'), 'utf8')).meta.map((m) => m.value).join(' ');
    const g = /gameweeks (\d+) to (\d+)/i.exec(sigNote);
    assert.match(P.text('#ev-signals .card-sub'), new RegExp(`gameweeks ${g[1]} to ${g[2]}`));
    const upTo = rows('data/habits.json').map((r) => /^Points after gameweek (\d+)/.exec(r.habit)).find(Boolean)[1];
    assert.match(P.text('#ev-habits .card-sub'), new RegExp(`^Season to gameweek ${upTo},`));
  });

  test('the methodology is the original wording', () => {
    const page3 = fs.readFileSync(path.join(ROOT, 'source/page3/index.html'), 'utf8');
    const defs = /<p class="fpl-note" id="definitions">([\s\S]*?)<\/p>/.exec(page3)[1].replace(/\s+/g, ' ').trim();
    assert.ok(P.text('#ev-method').includes(defs), 'definitions paragraph from page3');
    assert.equal(P.$$('#ev-method .rule-item').length, 7);
    assert.equal(P.$$('#ev-method .boxdef').length, 6);
    assert.match(P.text('#ev-method pre.source-block'), /^Every player who has played this season, labelled by the six-box ladder/);
    const study = rows('data/all/record.json').filter((r) => r.kind === 'Replayed').map((r) => r.gw);
    assert.match(P.text('.ev-intro'), new RegExp(`GW${Math.min(...study)}–${Math.max(...study)}`));
  });

  test('no console errors', () => assert.deepEqual(P.errors, []));
});

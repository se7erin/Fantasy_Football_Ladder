// This week, the plan before the deadline: the headline, the four decisions, the pitch and the next six gameweeks, plus what
// a player's card says about him and the squad. The squad's and the market's expected points are set here, so every answer on
// screen can be worked out from them; the players themselves are the stub's.
import { test, describe, before, after } from 'node:test';
import assert from 'node:assert/strict';
import { open, sleep, waitFor } from './helpers.mjs';
import { livePayload, EVIL_NAME } from '../fixtures/stub-server.mjs';

const PLANNER = { horizon: 6, week_weight: 0.75, min_gain: 3, hit_min_gain: 6, max_saved: 5, bench_weight: 0.12 };
const CHIPS = { windows: [['wildcard', 2], ['freehit', 2], ['3xc', 1], ['bboost', 1]].flatMap(([name, from]) => [{ name, from, to: 19 }, { name, from: 20, to: 38 }]),
  rules: { triple_captain: 12, bench_boost: 25, free_hit: 20, wildcard_from: [16, 27], wildcard_to: [19, 31], bench_boost_from: [1, 25] },
  replay: { seasons: ['2022-23', '2023-24'], gameweeks: [20, 38], added: { by_season: [40, 60], mean: 50 }, held_out: { by_season: [30, 45], mean: 37.5 } } };
const GW = 14, FIX = ['AAA (H)', 'NEW (A)', 'BBB (H)', 'CCC (A)', 'DDD (H)', 'EEE (A)'];
const SHAPE = { GKP: 1, DEF: 4, MID: 4, FWD: 2 };                 // last week's eleven, taken from the squad in this order

// points of the fifteen: by position, in the squad's own order (the first ones started last week)
const OWN = { GKP: [4, 3], DEF: [4.4, 4.3, 4.2, 4.1, 5], MID: [5.5, 5, 4.6, 4.5, 4.9], FWD: [6, 4, 3.5] };

function payload(change = () => {}) {
  const pay = livePayload({ fetchedAt: new Date().toISOString(), schedule: { next_deadline: new Date(Date.now() + 3 * 864e5 + 6e5).toISOString(), squads_gw_end_estimate: null } });
  const all = pay.datasets.players.rows, byId = new Map(all.map((r) => [r.id, r]));
  // the squad: two keepers, five defenders, five midfielders, three forwards, at most two a club, in pick order
  const clubs = {}, left = { GKP: 2, DEF: 5, MID: 5, FWD: 3 }, squad = [];
  for (const r of all) if (left[r.pos] && r.player !== EVIL_NAME && (clubs[r.team] || 0) < 2) { left[r.pos]--; clubs[r.team] = (clubs[r.team] || 0) + 1; squad.push(r); }
  const n = { GKP: 0, DEF: 0, MID: 0, FWD: 0 }, own = new Map(), start = new Set();
  for (const r of squad) { own.set(r.id, OWN[r.pos][n[r.pos]]); if (n[r.pos] < SHAPE[r.pos]) start.add(r.id); n[r.pos]++; }
  const week = (pts, i) => ({ gw: GW + i, points: pts, matches: [FIX[i]] });
  for (const r of all) {
    const pts = own.get(r.id) ?? 1.5, mine = own.has(r.id);
    r.avail = ''; r.v5_ruled_out = false; r.price = mine ? 6 : 5.8;             // no cheap player to raise money with
    r.combined = { level: Math.round(30 * pts) / 10, level_rank_pos: 1, level_parts: [{ key: 'base', label: 'typical regular starter', points: Math.round(30 * pts) / 10 }], value: 1, form: { delta: null, category: null }, secure_starter: true,
      group: mine ? 'Watch' : 'N', group_original: mine ? 'Watch' : 'N', ruled_out: false, hold_by_default: false, sell_gap_expected: null, replacement_pool_size: null, weeks_since_form: null, next: pts, reason: 'Reason ' + r.id, weeks: FIX.map((_, i) => week(pts, i)) };
  }
  const order = squad.filter((r) => start.has(r.id)).concat(squad.filter((r) => !start.has(r.id) && r.pos === 'GKP'), squad.filter((r) => !start.has(r.id) && r.pos !== 'GKP'));
  const cap = squad.find((r) => r.pos === 'MID').id, vice = squad.find((r) => r.pos === 'FWD').id;        // last week's armband: the first midfielder
  pay.datasets.myteam.rows = order.map((r, i) => ({ id: r.id, player: r.player, team: r.team, pos: r.pos, price: 6, next: 'AAA (H)', avail: '', order: i, is_captain: r.id === cap, is_vice: r.id === vice, multiplier: 1, on_bench: i >= 11, sell_price: 5.8 }));
  Object.assign(pay, { season: '2026-27', default_model: 'combined', result_version: 11, decision_gw: GW, results_through: GW - 1, bank: 0.2, free_transfers: 1, chips: [] });
  pay.gameweeks = pay.gameweeks.filter((g) => g.gw < GW - 1).concat([{ gw: GW - 1, decision_gw: GW, provisional: false }]);
  pay.models = pay.models.map((m) => ({ ...m, default: false })).concat({ id: 'combined', name: 'Combined score', default: true, version: '1.0', summary: 'A summary.', planner: PLANNER, chips: CHIPS, tiers: pay.models.find((m) => m.id === 'v5').tiers, label_figures: {}, label_figures_note: '' });
  const market = (id, pos, pts, price, o = {}) => { const r = all.find((x) => x.pos === pos && !own.has(x.id) && !x._used && (o.team ? x.team === o.team : !(clubs[x.team] > 0)) ) || all.find((x) => x.pos === pos && !own.has(x.id) && !x._used); r._used = true;
    r.price = price; r.combined = { ...r.combined, level: Math.round(30 * pts) / 10, group: 'Buy', weeks: FIX.map((_, i) => week(pts, i)) }; return r; };
  const ctx = { pay, all, byId, squad, own, start, cap, vice, market };
  change(ctx);
  for (const r of all) delete r._used;
  return ctx;
}
async function page(change, hash = '#/squad') {
  const P = await open({ hash: '#/ladder', model: null }), x = payload(change);
  P.window.Ladder.live.enabled = true;                          // the views are told the helper is there; the data is applied by hand
  assert.equal(P.window.Ladder.store.applyLive(x.pay).ok, true);
  await P.go(hash);
  if (/squad/.test(hash)) await waitFor(() => P.$('#week-headline') && P.$('#week-headline').dataset.ready === 'true', { what: 'the plan' });
  return Object.assign(P, { x });
}
const by = (x, pos) => x.squad.filter((r) => r.pos === pos);
const SUM6 = 1 + 0.75 + 0.75 ** 2 + 0.75 ** 3 + 0.75 ** 4 + 0.75 ** 5;

describe('nothing on the market is worth a transfer', () => {
  let P, x, D, M, F;
  const names = (rs) => x.pay.datasets.myteam.rows.filter((r) => rs.some((q) => q.id === r.id)).map((r) => r.player).join(' and ');       // in pick order
  before(async () => { P = await page(); x = P.x; D = by(x, 'DEF'); M = by(x, 'MID'); F = by(x, 'FWD'); });
  after(() => P && P.close());

  test('the combined score is the default: no tag, and This week opens on the plan', () => {
    assert.equal(P.window.Ladder.store.model, 'combined');
    assert.equal(P.$('#model-tag').hidden, true);
    assert.doesNotMatch(P.window.location.hash, /model=/);
  });

  test('one headline is the whole answer, with the deadline above it', () => {
    // the best eleven swaps in the fifth defender (5.0) and the fifth midfielder (4.9)
    assert.equal(P.text('#week-headline'), `Save your transfer, captain ${F[0].player} and start ${D[4].player} and ${M[4].player}.`);
    assert.match(P.text('.week-when'), /^Gameweek 14Deadline \w+day \d+ \w+ at \d\d:\d\d3 days left$/);
  });

  test('the points of the best line-up, and against last week’s eleven and captain', () => {
    const pts = (r) => x.own.get(r.id);
    // 1 keeper, the best of the rest within the rules, the forward's points twice
    const best = 4 + [5, 4.4, 4.3, 4.2].reduce((a, b) => a + b) + [5.5, 5, 4.9, 4.6, 4.5].reduce((a, b) => a + b) + 6 + 6;
    const last = x.squad.filter((r) => x.start.has(r.id)).reduce((a, r) => a + pts(r), 0) + x.own.get(x.cap);
    assert.equal(P.text('.week-sum'), `Your best line-up is expected to score ${best.toFixed(1)} points, ${(best - last).toFixed(1)} more than last week’s eleven and captain would.`);
    assert.equal(P.text('#week-points'), best.toFixed(1));
  });

  test('four decisions: an answer and one reason each', () => {
    const row = (id) => [P.text(`#dec-${id} .dec-k`), P.text(`#dec-${id} .dec-a`), P.text(`#dec-${id} .dec-why`)];
    assert.deepEqual(row('transfer'), ['Transfer', 'Save it', 'No player you can afford is expected to add anything over the next six gameweeks.']);
    assert.deepEqual(row('captain'), ['Captain', F[0].player, `6.0 points expected, at home to AAA. ${M[0].player}, captain last week, is next with 5.5.`]);
    // out: the fourth defender (4.1) and the second forward (4.0)
    assert.deepEqual(row('lineup'), ['Line-up', `Start ${D[4].player} and ${M[4].player}`, `In for ${names([D[3], F[1]])}, for 1.8 points more.`]);
    assert.equal(row('chip')[1], 'None this week');
  });

  test('the pitch: this week’s eleven with the changes marked, and last week’s one click away', async () => {
    const ids = (s) => P.$$(s).map((a) => Number(a.dataset.id)).sort((a, b) => a - b), want = (rs) => rs.map((r) => r.id).sort((a, b) => a - b);
    const bench = [by(x, 'GKP')[1], D[3], F[1], F[2]];
    assert.deepEqual(ids('.dugout .pl'), want(bench));
    assert.deepEqual(P.$$('.dugout .pl').map((a) => Number(a.dataset.id)), [bench[0], bench[1], bench[2], bench[3]].map((r) => r.id), 'the keeper, then by expected points');
    assert.deepEqual(ids('#pitch .pl'), want(x.squad.filter((r) => !bench.includes(r))));
    assert.deepEqual(P.$$('#pitch .pl-tag').map((t) => [t.textContent, Number(t.closest('.pl').dataset.id)]), [['In', D[4].id], ['In', M[4].id]]);
    const mark = (m) => P.$$('.pl-mark').filter((c) => c.textContent === m).map((c) => Number(c.closest('.pl').dataset.id));
    assert.deepEqual([mark('C'), mark('V')], [[F[0].id], [M[0].id]]);
    assert.match(P.$(`#pitch .pl[data-id="${F[0].id}"]`).getAttribute('aria-label'), /, captain, AAA \(H\), 6\.0 points expected$/);
    P.click('.week-pitch .seg button[data-show="last"]');
    assert.deepEqual(ids('#pitch .pl'), want(x.squad.filter((r) => x.start.has(r.id))));
    assert.deepEqual([mark('C'), mark('V')], [[x.cap], [x.vice]]);
    assert.equal(P.$$('#pitch .pl-tag').length, 0);
    P.click('.week-pitch .seg button[data-show="plan"]');
    assert.equal(P.$$('#pitch .pl-tag').length, 2);
  });

  test('the next six gameweeks: shaded exactly where a player is in that week’s eleven, with the totals', () => {
    const A = P.window.Ladder.advice, xs = A.planSquad(x.pay.datasets.myteam.rows, P.window.Ladder.store.players);
    assert.equal(P.$$('.six-table tbody tr').length, 15);
    for (let w = 0; w < 6; w++) {
      const l = A.lineup(xs, w), on = P.$$(`.six-table td[data-gw="${GW + w}"][data-on="1"]`).map((td) => Number(td.closest('tr').dataset.id));
      assert.deepEqual(on.sort((a, b) => a - b), [...l.xi].map((q) => q.p.id).sort((a, b) => a - b), 'gameweek ' + (GW + w));
    }
    assert.deepEqual(P.$$('.six-table thead th').map((t) => t.textContent), ['Player', ...FIX.map((_, i) => 'GW' + (GW + i)), 'Total']);
    const tr = P.$(`.six-table tr[data-id="${F[0].id}"]`);
    assert.deepEqual(Array.from(tr.querySelectorAll('td')).map((td) => td.textContent), [...FIX.map((f) => '6.0C' + f.replace(/ \((\w)\)/, ' $1')), '36.0']);
    assert.equal(P.$$('.six-table tfoot td')[0].textContent, String(Math.round(Number(P.text('#week-points')))));
  });

  test('names from FPL stay text; no console errors', async () => {
    await P.go('#/ladder');
    assert.ok(P.text('#view').includes(EVIL_NAME) || !P.$('#view img'));
    assert.equal(P.window.__pwned, undefined);
    await P.go('#/squad');
    assert.deepEqual(P.errors, []);
  });
});

describe('a transfer worth making', () => {
  let P, x, M, F, star;
  before(async () => {
    P = await page((c) => { star = c.market(1, 'MID', 7.5, 6); c.market(2, 'DEF', 4.6, 5.5); c.market(3, 'FWD', 9, 8); });
    x = P.x; M = by(x, 'MID'); F = by(x, 'FWD');
  });
  after(() => P && P.close());

  test('the swap leads the headline, and he is in the eleven, marked New', async () => {
    const S = P.window.Ladder.store, name = P.window.Ladder.ui.nameOf(S.byId.get(star.id));
    // 5.8 for the man going out and 0.2 in the bank pay for a 6.0 midfielder, not for the 8.0 forward
    assert.match(P.text('#week-headline'), new RegExp(`^Swap .+ for ${name}, captain ${name}`));
    assert.match(P.text('#dec-transfer .dec-a'), new RegExp(`^Swap .+ for ${name}$`));
    const g = Number(/\+([\d.]+) points over the next six gameweeks\. It needed more than 3\./.exec(P.text('#dec-transfer .dec-why'))[1]);
    // he takes the armband: at least his edge over the weakest starter and over the old captain, every week
    assert.ok(g > (7.5 - 5.5) * SUM6 && g < 2 * (7.5 - 3.5) * SUM6, String(g));
    assert.equal(P.text(`#pitch .pl[data-id="${star.id}"] .pl-tag`), 'New');
    assert.ok(P.$(`.six-table tr[data-id="${star.id}"] em`), 'new in the table too');
  });

  test('the best swap for each player going out, best first, the first one what the plan does', () => {
    const li = P.$$('.swap-list li'), gains = li.map((l) => Number(l.dataset.gain));
    assert.equal(li.length, 5);
    assert.deepEqual(gains, gains.slice().sort((a, b) => b - a));
    assert.equal(new Set(li.map((l) => l.dataset.out)).size, 5);
    assert.equal(Number(li[0].dataset.in), star.id);
    assert.ok(li[0].querySelector('.gauge.is-over'));
    assert.match(P.text('.gauge-key'), /^worth it from 3$/);
  });

  test('free transfers, bank and selling prices come from FPL and can be changed', async () => {
    assert.equal(P.$('#week-ft').value, '1');
    assert.equal(P.$('#week-bank').value, '0.2');
    assert.ok(P.$$('.sell-grid input').every((i) => i.value === '5.8'));
    assert.match(P.text('.set-sell .dec-note'), /^What FPL pays for each player/);
    const ready = () => waitFor(() => P.$('#week-headline').dataset.ready === 'true', { what: 'worked out again' });
    // a little short of him: no swap
    P.change('#week-bank', '0');
    await ready();
    assert.equal(P.$('#dec-transfer').id && P.$$('.swap-list li').filter((l) => Number(l.dataset.in) === star.id).length, 0);
    // with 2.2 the forward is within reach
    P.change('#week-bank', '2.2');
    await ready();
    assert.equal(P.window.Ladder.store.byId.get(Number(P.$('.swap-list li').dataset.in)).price, 8);
    // no free transfer: a hit has to add more than 6
    P.change('#week-ft', '0');
    await ready();
    assert.match(P.text('.gauge-key'), /^worth it from 6$/);
    assert.match(P.text('#dec-transfer .dec-a'), /, for a −4 hit$/);
    assert.match(P.text('#week-headline'), / for a −4 hit, captain /);
    P.click('#week-reset');
    await ready();
    assert.deepEqual([P.$('#week-ft').value, P.$('#week-bank').value, P.$('#week-reset')], ['1', '0.2', null]);
  });

  test('a player’s card says what he would do for the squad', async () => {
    const card = async (id) => { await P.go('#/player/' + id); await waitFor(() => P.$('#drawer-team') && !/Working out/.test(P.text('#drawer-team')), { what: 'his part in the plan' }); return [P.text('#drawer-team h3'), P.text('#drawer-team p')]; };
    const head = P.text('#week-headline'), out = /^Swap (.+?) for /.exec(head)[1];
    assert.deepEqual(await card(star.id), ['Comes into your team this week', `The plan brings him in for ${out}.`]);
    assert.equal((await card(M[0].id))[0], 'Starts this week');
    const fwd = x.all.find((r) => r.price === 8 && r.pos === 'FWD' && r.combined.group === 'Buy');
    assert.deepEqual(await card(fwd.id), ['Not in your team', 'One swap cannot pay for him: he costs £2.0m too much.']);
    await P.go('#/player/' + F[0].id);
    assert.equal(P.$$('#drawer-timeline .bar.is-next').length, 6, 'his next six gameweeks are drawn');
    assert.match(P.text('#drawer-timeline h3'), /^36 points expected in the next six gameweeks$/);
  });

  test('no console errors', () => assert.deepEqual(P.errors, []));
});

describe('blanks, doubles and labels', () => {
  let P, x;
  before(async () => {
    P = await page((c) => {
      const f = c.squad.filter((r) => r.pos === 'FWD'), m = c.squad.filter((r) => r.pos === 'MID');
      f[0].combined.weeks[1] = { gw: GW + 1, points: 0, matches: [] };
      m[0].combined.weeks[2] = { gw: GW + 2, points: 11, matches: ['BBB (H)', 'LIV (A)'] };
      m[3].combined.group = m[3].combined.group_original = 'Sell';
      c.market(1, 'MID', 5.2, 6);
      // two players of one name
      const twin = c.all.find((r) => r.pos === 'GKP' && !c.own.has(r.id)); twin.player = f[0].player;
    });
    x = P.x;
  });
  after(() => P && P.close());

  test('a blank is a dash and never in the eleven; a double names both and takes the armband', () => {
    const f = by(x, 'FWD')[0], m = by(x, 'MID')[0], cell = (id, w) => P.$(`.six-table tr[data-id="${id}"] td[data-gw="${GW + w}"]`);
    assert.equal(cell(f.id, 1).textContent, '—none');
    assert.equal(cell(f.id, 1).dataset.on, '0');
    assert.equal(cell(m.id, 2).textContent, '11.0CBBB H, LIV A');
    assert.ok(cell(m.id, 2).classList.contains('is-double'));
  });

  test('a player marked Sell whom the plan keeps: the page says why both are right', () => {
    const m = by(x, 'MID')[3];
    assert.match(P.text('#week-sells'), new RegExp(`^${m.player} is marked Sell on the Players page: .* The best swap for him adds [\\d.]+, so he stays for now\\.$`));
  });

  test('two players of one name: the club tells them apart', () => {
    const f = by(x, 'FWD')[0];
    assert.equal(P.text('#dec-captain .dec-a'), `${f.player} (${f.team})`);
  });

  test('no console errors', () => assert.deepEqual(P.errors, []));
});

describe('the chips', () => {
  test('a chip over its bar is in the headline and in its own row; the rest say what they wait for', async () => {
    const P = await page((c) => { const f = c.squad.find((r) => r.pos === 'FWD'); f.combined.weeks[0].points = 13; });
    try {
      const f = by(P.x, 'FWD')[0];
      assert.match(P.text('#week-headline'), new RegExp(`, triple-captain ${f.player} and `));
      assert.equal(P.text('#dec-chip .dec-a'), `Play the Triple captain on ${f.player}`);
      assert.match(P.text('#dec-chip .dec-why'), /is expected to score 13\.0, and the chip counts that once more\./);
      assert.equal(P.$('#chip-plan').dataset.play, '3xc');
      assert.deepEqual(P.$$('#chip-plan .chip-list li').map((li) => [li.dataset.chip, li.dataset.state]), [['wildcard', 'open'], ['freehit', 'open'], ['3xc', 'open'], ['bboost', 'open']]);
      assert.match(P.text('#chip-plan .dec-note'), /2 past seasons this way of playing them added 38 points from Gameweek 20 on \(30 to 45\)/);
      assert.deepEqual(P.errors, []);
    } finally { P.close(); }
  });

  test('a Wildcard replaces the transfer: the team it would buy is on the pitch', async () => {
    const P = await page((c) => { c.pay.models.find((m) => m.id === 'combined').chips = { ...CHIPS, rules: { ...CHIPS.rules, wildcard_from: [13, 27] } }; c.market(1, 'MID', 7.5, 5); c.market(2, 'FWD', 7, 5); });
    try {
      assert.match(P.text('#week-headline'), /^Play your Wildcard and captain /);
      assert.equal(P.text('#dec-transfer .dec-a'), 'None, with the Wildcard');
      assert.match(P.text('#chip-plan .chip-buys'), /^It would buy: .*New players in bold\.$/);
      assert.equal(P.$$('#pitch .pl-tag').filter((t) => t.textContent === 'New').length, 2);
      assert.deepEqual(P.errors, []);
    } finally { P.close(); }
  });
});

describe('with other rules, an imported squad and a passed deadline', () => {
  let P, x;
  before(async () => { P = await page(); x = P.x; });
  after(() => P && P.close());

  test('expected points and the original ladder: the squad and what to do, with the way back to the plan', async () => {
    await P.go('#/squad?model=v5');
    await waitFor(() => P.window.Ladder.store.model === 'v5', { what: 'v5' });
    assert.equal(P.$('#week-headline'), null);
    assert.ok(P.$('#todo') && P.$('#transfer-planner'));
    assert.match(P.text('#model-tag'), /^Expected points is on/);
    assert.match(P.text('#model-back'), /^Switch to the combined score$/);
    P.click('#week-how .link');
    await waitFor(() => P.$('#week-headline'), { what: 'the plan again' });
    assert.equal(P.window.Ladder.store.model, 'combined');
    assert.equal(P.$('#model-tag').hidden, true);
  });

  test('an imported squad gets the same plan, and nothing calls it yours', async () => {
    const S = P.window.Ladder.store, sq = { entry_id: 777, team_name: 'Rovers', manager_name: 'Ann Lee', season: '2026-27', squad_gw: 12, bank: 0.2, free_transfers: 2, fetched_at: new Date().toISOString(), chips: [], mygw: { rows: [] },
      myteam: { rows: x.pay.datasets.myteam.rows.map(({ sell_price, ...r }) => r) }, unavailable_fields: [] };
    assert.equal(S.upsertSquad(sq), true);
    await P.go('#/squad/777');
    await waitFor(() => P.$('#week-headline') && P.$('#week-headline').dataset.ready === 'true' && P.$('#week-ft').value === '2', { what: 'their plan' });
    assert.match(P.text('.week-sum'), /^Their best line-up/);
    assert.match(P.text('.set-sell .dec-note'), /^Today’s prices\./);
    assert.doesNotMatch(P.text('.week').replace(/Save your transfer/, ''), /\byou(r|rs)?\b/i);
    assert.equal(P.text('#view-sub'), 'Rovers, an imported team');
    S.setActive('mine');
    await P.go('#/squad');
  });

  test('a deadline that has passed says so', async () => {
    P.window.Ladder.store.meta.schedule = { next_deadline: new Date(Date.now() - 6e4).toISOString() };
    P.window.Ladder.app.rerender();
    assert.match(P.text('.week-when'), /The deadline has passed\. Update the data for the next one\./);
    P.window.Ladder.store.meta.schedule = { next_deadline: new Date(Date.now() + 5 * 36e5 + 6e4).toISOString() };
    P.window.Ladder.app.rerender();
    assert.match(P.text('#week-left'), /^5 hours left$/);
    assert.ok(P.$('#week-left').classList.contains('is-soon'));
    await sleep(5);
  });

  test('no console errors', () => assert.deepEqual(P.errors, []));
});

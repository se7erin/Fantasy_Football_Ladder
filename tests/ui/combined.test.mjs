// The combined score among the three choices of rules, here with a helper whose default is still expected points: the switch,
// one source for every label and figure while it is on, the fallback without its data, its planner (six gameweeks, the
// 3-point bar, hits, five saved transfers, the line-up) and when to play the chips. The page it draws: week.test.mjs.
import { test, describe, before, after } from 'node:test';
import assert from 'node:assert/strict';
import { open, sleep, waitFor } from './helpers.mjs';
import { livePayload } from '../fixtures/stub-server.mjs';

const LABELS = ['Must have', 'Buy', 'Trending', 'Watch', 'Hold', 'Sell', 'N', '–'];
const PLANNER = { horizon: 6, week_weight: 0.75, min_gain: 3, hit_min_gain: 6, max_saved: 5, bench_weight: 0.12 };
const CHIPS = { windows: [['wildcard', 2], ['freehit', 2], ['3xc', 1], ['bboost', 1]].flatMap(([name, from]) => [{ name, from, to: 19 }, { name, from: 20, to: 38 }]),
  rules: { triple_captain: 12, bench_boost: 12, free_hit: 20, wildcard_from: [9, 27], wildcard_to: [19, 31], bench_boost_from: [1, 25] },
  replay: { seasons: ['2022-23', '2023-24'], gameweeks: [20, 38], added: { by_season: [40, 60], mean: 50 }, held_out: { by_season: [30, 45], mean: 37.5 }, at_once: 20.2,
    alone: Object.fromEntries([['wildcard', 20.6], ['freehit', 19.5], ['3xc', 14.5], ['bboost', 11.3]].map(([k, mean]) => [k, { mean, by_season: [mean, mean] }])), wildcard_by_gameweek: [{ from: 20, to: 26, mean: 11.8 }, { from: 27, to: 31, mean: 22.4 }] } };
const WEEK = (gw, points, matches = ['AAA (H)']) => ({ gw, points, matches });

function withCombined() {
  const pay = livePayload({ fetchedAt: new Date().toISOString() });
  pay.season = '2026-27';
  pay.datasets.players.rows = pay.datasets.players.rows.map((p, i) => ({ ...p, combined: { level: 5 + (i % 90) / 10, level_rank_pos: 1 + (i % 50), level_parts: [{ key: 'base', label: 'typical regular MID starter', points: 5 }],
    value: 1, form: { delta: null, category: null }, secure_starter: true, group: LABELS[i % 8], group_original: LABELS[i % 8], ruled_out: false, hold_by_default: false, sell_gap_expected: null, replacement_pool_size: null,
    weeks_since_form: null, next: 2, reason: 'Combined reason ' + p.id, weeks: [WEEK(13, 2), WEEK(14, 0, []), WEEK(15, 4, ['BBB (A)', 'CCC (H)'])] } }));
  pay.models = pay.models.concat({ id: 'combined', name: 'Combined score', default: false, version: '1.0', summary: 'A summary.', planner: PLANNER, chips: CHIPS, tiers: pay.models.find((m) => m.id === 'v5').tiers,
    points_caveat: { statement: 'read the figure as about a point high' }, label_figures: { 'Must have': { mean_next3: 16.4, p_high3: 0.78 }, Buy: { mean_next3: 12.2, p_high3: 0.67 } }, label_figures_note: '2022-23 to 2025-26',
    replay: { seasons: ['2022-23', '2023-24'], gameweeks: [10, 38], weeks: 58, points_a_week: { combined: { by_season: [66, 60], mean: 63 }, v5: { by_season: [60, 56], mean: 58 } },
      combined_minus_v5: { est: 5, lo: 4, hi: 6, interval: '90%', weeks_better: 40 }, calibration: { buy_list_expected: 14.7, buy_list_scored: 13.7 } },
    this_season: { gw_from: 6, gw_to: 12, models: { v1: { list: 4.4, list_rows: 90, must_have: 4.3, must_have_rows: 40 }, v5: { list: 4.6, list_rows: 90, must_have: 4.5, must_have_rows: 35 }, combined: { list: 4.5, list_rows: 90, must_have: 4.7, must_have_rows: 35 } } } });
  return pay;
}

describe('the combined score on screen', () => {
  let P, pay, rows;
  before(async () => {
    P = await open({ hash: '#/ladder', model: null });
    P.window.Ladder.live.enabled = true;                       // the views are told the helper is there; the data is applied by hand
    pay = withCombined(); rows = new Map(pay.datasets.players.rows.map((r) => [r.id, r]));
    assert.equal(P.window.Ladder.store.applyLive(pay).ok, true);
    await sleep(30);
  });
  after(() => P && P.close());

  test('three choices; the helper\'s default applies', async () => {
    await P.go('#/evidence');
    assert.deepEqual(P.$$('#how-model .seg button').map((b) => [b.dataset.model, b.disabled]), [['combined', false], ['v5', false], ['v1', false]]);
    assert.equal(P.window.Ladder.store.model, 'v5');
  });

  test('switched on: in the URL, tagged; every label, reason and figure is its own', async () => {
    P.click('#how-model button[data-model="combined"]');
    await waitFor(() => P.window.Ladder.store.model === 'combined', { what: 'combined' });
    await sleep(30);
    assert.match(P.window.location.hash, /model=combined/);
    assert.equal(P.$('#model-tag').hidden, false);
    assert.match(P.text('#model-tag'), /^Combined score/);
    for (const p of P.window.Ladder.store.players) {
      const c = rows.get(p.id).combined;
      assert.deepEqual([p.lab.key, p.reason, p.level, p.level_rank_pos], [c.group, c.reason, c.level, c.level_rank_pos], p.player);
      assert.equal(p.cold_premium, false);
    }
    await P.go('#/ladder?model=combined');
    assert.equal(P.text('#rung-must .rung-count'), String(pay.datasets.players.rows.filter((r) => r.combined.group === 'Must have').length));
  });

  test('the player card shows the weeks, with the blank and the double', async () => {
    const id = pay.datasets.players.rows[0].id;
    await P.go('#/player/' + id + '?model=combined');
    await waitFor(() => P.$('#drawer-timeline'), { what: 'weeks' });
    const next = P.$$('#drawer-timeline details.twin tbody tr').map((tr) => Array.from(tr.cells).map((c) => c.textContent)).filter((r) => /expected$/.test(r[2]));
    assert.deepEqual(next, [['13', 'AAA (H)', '2.0 expected'], ['14', 'No match', '0.0 expected'], ['15', 'BBB (A), CCC (H)', '4.0 expected']]);
    assert.deepEqual(P.$$('#drawer-timeline .bar.is-next').map((b) => b.getAttribute('data-gw')), ['13', '15'], 'no bar for a week without a match');
    assert.match(P.text('#lv-caveat'), /about a point high/);
  });

  test('How it works has the replay and this season', async () => {
    await P.go('#/evidence?model=combined');
    await waitFor(() => P.$('#ev-combined'), { what: 'card' });
    assert.match(P.text('#combined-take'), /63\.0 points a week against 58\.0/);
    assert.equal(P.$$('#combined-table tbody tr').length, 2);
    assert.equal(P.$$('#combined-season tbody tr').length, 3);
    assert.match(P.text('#combined-chips'), /added 50 points .*2022-23 40, 2023-24 60.*against 20 for playing them as soon as they open.*best on the other three it added 38 \(30, 45\).*wildcard 21, free hit 20, triple captain 15, bench boost 11.*12 points in GW20–26 and 22 points in GW27–31/);
  });

  test('This week says when to play each chip, and only under these rules', async () => {
    await P.go('#/squad?model=combined');
    await waitFor(() => P.$('#chip-plan'), { what: 'chips', timeout: 20000 });
    const S = P.window.Ladder.store, gw = S.decisionGw();
    assert.ok(gw < 20);
    // the stub's own chips: the Wildcard in GW6 and the Bench Boost in GW9
    const li = Object.fromEntries(P.$$('#chip-plan .chip-list li').map((x) => [x.dataset.chip, x]));
    assert.deepEqual(Object.keys(li), ['wildcard', 'freehit', '3xc', 'bboost']);
    const used = new Set(S.activeTeam().chips.map((c) => c.name));
    for (const [k, x] of Object.entries(li)) {
      assert.equal(x.dataset.state, used.has(k) ? 'later' : 'open', k);
      assert.match(P.text(x), used.has(k) ? /opens in GW20/ : /open until GW19/);
    }
    assert.match(P.text('#dec-chip .dec-a'), /^(None this week|Play the .+)$/);
    assert.match(P.text('#chip-plan .dec-note'), /added 38 points from Gameweek 20 on \(30 to 45\)/);
    assert.match(P.text(li.wildcard), /Best around Gameweeks (9 to 19|27 to 31)/);
    assert.match(P.text(li.bboost), used.has('bboost') ? /Worth it from Gameweek 25, .*not in sight yet/ : /Best in sight: [\d.]+ in Gameweek \d+ \((\D+ [\d.]+(, )?){4}\)\.Worth it when the bench/);
    assert.deepEqual(P.errors, []);
    P.click('#model-back');
    await waitFor(() => S.model === 'v5', { what: 'v5' });
    await sleep(30);
    assert.equal(P.$('#chip-plan'), null);
    await P.go('#/evidence?model=combined');
    await waitFor(() => S.model === 'combined', { what: 'combined again' });
  });

  test('back to expected points: the row\'s own v5 figures again', async () => {
    P.click('#model-back');
    await waitFor(() => P.window.Ladder.store.model === 'v5', { what: 'v5' });
    for (const p of P.window.Ladder.store.players) assert.equal(p.level, rows.get(p.id).level);
    assert.deepEqual(P.errors, []);
  });

  test('data without the combined score: the choice falls back to expected points and the button is off', async () => {
    const old = livePayload({ fetchedAt: new Date().toISOString() });
    P.window.Ladder.store.applyLive(old);
    await P.go('#/evidence?model=combined');
    await waitFor(() => P.window.Ladder.store.model === 'v5', { what: 'fallback' });
    await sleep(40);
    assert.match(P.text('#toasts'), /no combined score/);
    assert.equal(P.$('#how-model button[data-model="combined"]').disabled, true);
  });
});

describe('the combined planner', () => {
  let P, A;
  before(async () => { P = await open({ hash: '#/ladder' }); A = P.window.Ladder.advice; });
  after(() => P && P.close());

  // 15 players, each worth the same every week; clubs differ so the three-a-club rule stays out of the way
  const POS = ['GKP', 'GKP', 'DEF', 'DEF', 'DEF', 'DEF', 'DEF', 'MID', 'MID', 'MID', 'MID', 'MID', 'FWD', 'FWD', 'FWD'];
  const pl = (id, pos, pts, price = 5, team = 'T' + id) => ({ id, player: 'P' + id, pos, team, price, xp_weeks: (Array.isArray(pts) ? pts : Array(6).fill(pts)).map((x, i) => WEEK(13 + i, x)), avail: '' });
  const squad = () => POS.map((pos, i) => pl(i + 1, pos, 4 - i * 0.01));
  const plan = (extra, o = {}, sq = squad()) => A.planSix({ squadRows: sq.map((p) => ({ id: p.id })), pool: sq.concat(extra), bank: 0, freeTransfers: 1, maxTransfers: 2, ...o });
  const S = 1 + 0.75 + 0.75 ** 2 + 0.75 ** 3 + 0.75 ** 4 + 0.75 ** 5;

  test('a small gain is saved, a gain over three points is made', () => {
    // a midfielder who starts every week and takes the armband: gain is his edge over the man he replaces and over the captain
    const small = plan([pl(50, 'MID', 4.2)]), big = plan([pl(50, 'MID', 6)]);
    assert.equal(small.action, null);
    assert.ok(small.plans[0].gain > 0 && small.plans[0].gain < 3);
    assert.equal(big.action.moves.length, 1);
    assert.equal(big.action.moves[0].incoming.id, 50);
    assert.equal(big.action.hit, 0);
    assert.ok(big.action.gain > 3 && big.action.gain < 2 * 2.2 * S);
  });

  test('with five saved the first transfer has no bar', () => {
    const r = plan([pl(50, 'MID', 4.2)], { freeTransfers: 5 });
    assert.equal(r.action.moves.length, 1);
    assert.equal(r.action.bar, 0);
  });

  test('a hit needs six points on top, and never more than one hit', () => {
    const two = [pl(50, 'MID', 5.2), pl(51, 'DEF', 5.2)];
    const one = plan(two), free = plan(two, { freeTransfers: 2 });
    assert.equal(free.action.moves.length, 2);
    assert.equal(free.action.hit, 0);
    assert.equal(one.plans.find((p) => p.moves.length === 2).bar, 9);
    assert.equal(plan([pl(50, 'MID', 9), pl(51, 'DEF', 9)]).action.hit, 4);
    const none = plan([pl(50, 'MID', 9), pl(51, 'DEF', 9)], { freeTransfers: 0 });
    assert.equal(none.action.moves.length, 1);
    assert.equal(none.action.hit, 4);
  });

  test('budget, club limit and players already owned are respected', () => {
    assert.equal(plan([pl(50, 'MID', 9, 5.1)]).plans.length, 0);
    const sq = squad().map((p, i) => (i < 3 ? { ...p, team: 'SAME' } : p));
    const r = plan([pl(50, 'MID', 9, 5, 'SAME')], {}, sq);
    assert.ok(r.plans.every((p) => p.moves.some((m) => m.out.team === 'SAME') || p.moves.every((m) => m.incoming.id !== 50)));
  });

  test('a double raises a player and a blank does not count', () => {
    const r = plan([pl(50, 'MID', [4, 12, 4, 4, 4, 4]), pl(51, 'MID', [4, 0, 4, 4, 4, 4])]);
    assert.equal(r.action.moves[0].incoming.id, 50);
  });

  test('the line-up: legal, best eleven, captain the highest outfielder, keeper first on the bench', () => {
    const sq = squad(); sq[0].xp_weeks[0].points = 9; sq[14].xp_weeks[0].points = 8; sq[13].xp_weeks[0].points = 0;
    const l = A.lineup(A.planSquad(sq.map((p) => ({ id: p.id })), sq));
    const n = (pos) => l.xi.filter((x) => x.pos === pos).length;
    assert.equal(l.xi.length, 11);
    assert.deepEqual([n('GKP'), l.bench.length, l.bench[0].pos], [1, 4, 'GKP']);
    assert.ok(n('DEF') >= 3 && n('MID') >= 2 && n('FWD') >= 1);
    assert.equal(l.captain.p.id, 15);
    assert.ok(l.bench.some((x) => x.p.id === 14));
  });

  test('not a full squad: no plan', () => assert.equal(A.planSix({ squadRows: [{ id: 1 }], pool: [], bank: 0 }), null));

  test('two transfers: the search skips only pairs that cannot win', () => {
    let seed = 11;
    const rnd = () => (seed = (seed * 1103515245 + 12345) % 2147483648) / 2147483648;
    const some = (id, pos) => pl(id, pos, Array.from({ length: 6 }, () => Math.round(rnd() * 80) / 10 * [1, 1, 0, 2][Math.floor(rnd() * 4)]), 4 + Math.round(rnd() * 40) / 10, 'C' + Math.floor(rnd() * 9));
    for (let round = 0; round < 12; round++) {
      const sq = POS.map((pos, i) => ({ ...some(i + 1, pos), team: 'C' + (i % 9) })), extra = Array.from({ length: 24 }, (_, i) => some(100 + i, ['GKP', 'DEF', 'MID', 'FWD'][i % 4])), bank = Math.round(rnd() * 30) / 10;
      const got = A.planSix({ squadRows: sq.map((p) => ({ id: p.id })), pool: sq.concat(extra), bank, freeTransfers: 2, maxTransfers: 2 }).plans.find((p) => p.moves.length === 2);
      // every pair of swaps, valued one by one
      const val = (ps) => { let v = 0; for (let w = 0; w < 6; w++) { const xs = A.planSquad(ps.map((p) => ({ id: p.id })), ps), l = A.lineup(xs, w), b = l.bench.filter((x) => x.pos !== 'GKP').map((x) => x.w[w]).sort((x, y) => y - x);
        v += 0.75 ** w * (l.xi.reduce((t, x) => t + x.w[w], 0) + l.captain.w[w] + 0.12 * (1.3 * b[0] + 0.6 * b[1] + 0.25 * b[2] + 0.35 * l.bench.find((x) => x.pos === 'GKP').w[w])); } return v; };
      const base = val(sq);
      let best = -Infinity;
      for (let i = 0; i < 15; i++) for (let j = i + 1; j < 15; j++) for (const x of extra) for (const y of extra) {
        if (x === y || x.pos !== sq[i].pos || y.pos !== sq[j].pos || x.price + y.price > bank + sq[i].price + sq[j].price + 1e-9) continue;
        const n = sq.slice(); n[i] = x; n[j] = y;
        const clubs = {}; for (const p of n) clubs[p.team] = (clubs[p.team] || 0) + 1;
        if (Object.values(clubs).every((c) => c <= 3)) best = Math.max(best, val(n) - base);
      }
      assert.ok(got ? Math.abs(got.gain - best) < 1e-6 : best === -Infinity, 'round ' + round + ': ' + (got && got.gain) + ' against ' + best);
    }
  });
});

describe('when to play the chips', () => {
  let P, A;
  before(async () => {
    P = await open({ hash: '#/ladder' }); A = P.window.Ladder.advice;
    P.window.Ladder.store.modelInfo = (id) => (id === 'combined' ? { id, planner: PLANNER, chips: CHIPS } : null);
  });
  after(() => P && P.close());

  const POS = ['GKP', 'GKP', 'DEF', 'DEF', 'DEF', 'DEF', 'DEF', 'MID', 'MID', 'MID', 'MID', 'MID', 'FWD', 'FWD', 'FWD'];
  const week = (v) => (Array.isArray(v) ? v : Array(6).fill(v)).map((points, i) => ({ gw: i, points, matches: [] }));
  const pl = (id, pos, v, price = 5) => ({ id, player: 'P' + id, pos, team: 'T' + id, price, xp_weeks: week(v), avail: '' });
  // points of the fifteen in this gameweek; the other five gameweeks are plain
  const plan = (now, { gw = 22, used = [], extra = [], later = 3, bank = 0 } = {}) => {
    const sq = POS.map((pos, i) => pl(i + 1, pos, [now[i], later, later, later, later, later])), pool = sq.concat(extra), start = A.planSquad(sq.map((p) => ({ id: p.id })), pool);
    return A.chipPlan({ start, pool, bank, used, gw });
  };
  const plain = Array(15).fill(3), by = (r, n) => r.chips.find((x) => x.name === n);
  const FIRST = ['wildcard', 'freehit', '3xc', 'bboost'].map((name, i) => ({ name, gw: 9 + i }));

  test('each set has its own gameweeks: used, open, still to open', () => {
    const a = plan(plain, { gw: 17, used: FIRST });
    assert.equal(a.play, null);
    assert.deepEqual([...a.chips].map((x) => [x.open, x.from, x.to]), Array(4).fill([false, 20, 38]));
    assert.deepEqual([...a.chips].map((x) => x.since), [27, 20, 20, 25]);
    assert.equal(by(a, 'wildcard').until, 31);
    assert.deepEqual([...a.chips].map((x) => !!x.best), [false, true, true, false]);          // the bench boost's gameweeks are not in sight
    assert.deepEqual([...a.weeks].map((w) => w.freehit === null), [true, true, true, false, false, false]);        // valued only where it can be played
    const b = plan(plain, { gw: 7 });
    assert.ok([...b.chips].every((x) => x.open && x.to === 19));
    assert.equal(b.play, null);
    const c = plan(plain, { gw: 30, used: FIRST.concat(FIRST.map((x) => ({ ...x, gw: x.gw + 12 }))) });
    assert.ok([...c.chips].every((x) => !x.open && x.to === null && x.usedGw > 20));
    assert.equal(c.play, null);
  });

  test('triple captain and bench boost: over their bars, not at an ordinary gameweek', () => {
    const cap = plain.slice(); cap[14] = 12.5;
    assert.equal(plan(plain).play, null);
    assert.equal(plan(cap).play, '3xc');
    assert.equal(plan(cap).weeks[0].captain.p.id, 15);
    assert.equal(plan(cap, { used: [{ name: '3xc', gw: 21 }] }).play, null);
    assert.equal(plan(cap, { used: [{ name: '3xc', gw: 14 }] }).play, '3xc');                 // the first set's does not count
    const bench = Array(15).fill(3.1);
    assert.equal(plan(bench).play, null);                                                     // the second one waits for gameweek 25
    assert.equal(plan(bench, { gw: 25 }).play, 'bboost');
    assert.equal(plan(bench, { gw: 5 }).play, 'bboost');
    const both = bench.slice(); both[14] = 12.5;
    assert.equal(plan(both, { gw: 25 }).play, '3xc');                                         // one a gameweek
    const gk = plain.slice(); gk[0] = 15;
    assert.equal(plan(gk).play, null);                                                        // no armband for a keeper
  });

  test('free hit: the best 15 of the gameweek beat the squad by more than 20; never twice in a row', () => {
    const blank = plain.map((x, i) => (i > 1 && i < 12 ? 0 : x)), extra = POS.map((pos, i) => pl(100 + i, pos, [4, 3, 3, 3, 3, 3]));
    const a = plan(blank, { extra });
    assert.equal(a.play, 'freehit');
    assert.ok(a.weeks[0].freehit > 20);
    assert.equal(a.weeks[0].team.length, 15);
    assert.equal(plan(blank, { extra, gw: 20, used: [{ name: 'freehit', gw: 19 }] }).play, null);
    assert.equal(plan(blank, { extra: extra.map((p) => ({ ...p, price: 9 })) }).play, null);     // out of reach
    assert.ok(plan(plain, { extra }).weeks[0].freehit < 20);
  });

  test('the wildcard goes by the gameweek, before the others', () => {
    const cap = plain.slice(); cap[14] = 12.5;
    assert.equal(plan(cap, { gw: 26 }).play, '3xc');
    assert.equal(plan(cap, { gw: 27 }).play, 'wildcard');
    assert.equal(plan(plain, { gw: 29 }).play, 'wildcard');
    assert.equal(plan(cap, { gw: 28, used: [{ name: 'wildcard', gw: 27 }] }).play, '3xc');
    assert.equal(plan(plain, { gw: 9 }).play, 'wildcard');
  });

  test('the bars come down at the end of a set, and nothing is left unused', () => {
    const cap = plain.slice(); cap[14] = 9.5;
    const wc = { name: 'wildcard', gw: 27 }, fh = { name: 'freehit', gw: 30 };
    assert.equal(plan(cap, { gw: 33, used: [wc, fh] }).play, null);
    assert.equal(plan(cap, { gw: 36, used: [wc, fh] }).play, '3xc');                          // 12 x 0.75
    const low = Array(15).fill(1);
    assert.equal(plan(low, { gw: 35, used: [wc], later: 1 }).play, null);
    const a = plan(low, { gw: 36, used: [wc], later: 1 }), z = plan(low, { gw: 38, used: [wc, fh, { name: 'bboost', gw: 31 }], later: 1 });
    assert.deepEqual([a.play, a.forced], ['bboost', true]);                                    // three chips, three gameweeks: four on the bench beat one captain
    assert.deepEqual([z.play, z.forced], ['3xc', true]);
    assert.equal(plan(cap, { gw: 36, used: [wc, fh] }).forced, false);
  });

  test('a wildcard team keeps the money, the clubs and the shape', () => {
    const sq = POS.map((pos, i) => pl(i + 1, pos, 3)), extra = POS.map((pos, i) => ({ ...pl(100 + i, pos, 5 + i / 10, 5 + (i % 3) / 2), team: i < 8 ? 'SAME' : 'T' + (100 + i) }));
    const pool = sq.concat(extra), start = A.planSquad(sq.map((p) => ({ id: p.id })), pool), w = A.wildcardTeam({ start, pool, bank: 2 });
    const n = {}, clubs = {};
    for (const x of w.xs) { n[x.pos] = (n[x.pos] || 0) + 1; clubs[x.team] = (clubs[x.team] || 0) + 1; }
    assert.deepEqual(n, { GKP: 2, DEF: 5, MID: 5, FWD: 3 });
    assert.ok(Math.max(...Object.values(clubs)) <= 3);
    assert.ok(w.cash >= -1e-9 && Math.abs(w.xs.reduce((t, x) => t + x.price, 0) + w.cash - 77) < 1e-6);
    assert.ok(w.gain > 5);
    assert.equal(new Set(w.xs.map((x) => x.p.id)).size, 15);
  });

  test('no chip list from the helper: nothing to say', () => {
    const keep = P.window.Ladder.store.modelInfo;
    P.window.Ladder.store.modelInfo = () => ({ planner: PLANNER });
    assert.equal(plan(plain), null);
    P.window.Ladder.store.modelInfo = keep;
  });
});

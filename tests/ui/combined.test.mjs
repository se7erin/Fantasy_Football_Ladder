// The combined score as a third choice of rules: the switch, one source for every label and figure while it is on, the
// fallback without its data, and its planner (six gameweeks, the 3-point bar, hits, five saved transfers, the line-up).
import { test, describe, before, after } from 'node:test';
import assert from 'node:assert/strict';
import { open, sleep, waitFor } from './helpers.mjs';
import { livePayload } from '../fixtures/stub-server.mjs';

const LABELS = ['Must have', 'Buy', 'Trending', 'Watch', 'Hold', 'Sell', 'N', '–'];
const PLANNER = { horizon: 6, week_weight: 0.75, min_gain: 3, hit_min_gain: 6, max_saved: 5, bench_weight: 0.12 };
const WEEK = (gw, points, matches = ['AAA (H)']) => ({ gw, points, matches });

function withCombined() {
  const pay = livePayload({ fetchedAt: new Date().toISOString() });
  pay.season = '2026-27';
  pay.datasets.players.rows = pay.datasets.players.rows.map((p, i) => ({ ...p, combined: { level: 5 + (i % 90) / 10, level_rank_pos: 1 + (i % 50), level_parts: [{ key: 'base', label: 'typical regular MID starter', points: 5 }],
    value: 1, form: { delta: null, category: null }, secure_starter: true, group: LABELS[i % 8], group_original: LABELS[i % 8], ruled_out: false, hold_by_default: false, sell_gap_expected: null, replacement_pool_size: null,
    weeks_since_form: null, next: 2, reason: 'Combined reason ' + p.id, weeks: [WEEK(13, 2), WEEK(14, 0, []), WEEK(15, 4, ['BBB (A)', 'CCC (H)'])] } }));
  pay.models = pay.models.concat({ id: 'combined', name: 'Combined score', default: false, version: '1.0', summary: 'A summary.', planner: PLANNER, tiers: pay.models.find((m) => m.id === 'v5').tiers,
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

  test('three choices; the default stays expected points', () => {
    assert.deepEqual(P.$$('#ladder-model .seg button').map((b) => [b.dataset.model, b.disabled]), [['v5', false], ['combined', false], ['v1', false]]);
    assert.equal(P.window.Ladder.store.model, 'v5');
  });

  test('switched on: in the URL, tagged; every label, reason and figure is its own', async () => {
    P.click('#ladder-model button[data-model="combined"]');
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
    assert.equal(P.text('#rung-must .rung-count'), String(pay.datasets.players.rows.filter((r) => r.combined.group === 'Must have').length));
  });

  test('the player card shows the weeks, with the blank and the double', async () => {
    const id = pay.datasets.players.rows[0].id;
    await P.go('#/player/' + id + '?model=combined');
    await waitFor(() => P.$('#weeks-ahead'), { what: 'weeks' });
    assert.deepEqual(P.$$('#weeks-ahead li').map((li) => [li.dataset.gw, li.className, P.text(li.querySelector('.wk-opp'))]), [['13', '', 'AAA (H)'], ['14', 'is-blank', 'No match'], ['15', 'is-double', 'BBB (A), CCC (H)']]);
    assert.match(P.text('#lv-caveat'), /about a point high/);
  });

  test('Evidence has the replay and this season', async () => {
    await P.go('#/evidence?model=combined');
    await waitFor(() => P.$('#ev-combined'), { what: 'card' });
    assert.match(P.text('#combined-take'), /63\.0 points a week against 58\.0/);
    assert.equal(P.$$('#combined-table tbody tr').length, 2);
    assert.equal(P.$$('#combined-season tbody tr').length, 3);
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
    await P.go('#/ladder?model=combined');
    await waitFor(() => P.window.Ladder.store.model === 'v5', { what: 'fallback' });
    await sleep(40);
    assert.match(P.text('#toasts'), /no combined score/);
    assert.equal(P.$('#ladder-model button[data-model="combined"]').disabled, true);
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
});

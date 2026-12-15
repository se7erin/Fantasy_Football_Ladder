// The "–" split and the weakest-first "What to do" rules, on their own: the app's split of N against the helper's
// rule (the stub writes it out independently), and the ranking, label context and swap suggestions on hand-built
// squads (ties, ruled out, the club limit, affordability). Expected values are worked out here by hand.
import { test, describe, before, after } from 'node:test';
import assert from 'node:assert/strict';
import { open, facts, DASH } from './helpers.mjs';
import { livePayload, dashSplit } from '../fixtures/stub-server.mjs';

const F = facts();
const js = (v) => JSON.parse(JSON.stringify(v));      // values from the page's realm, compared as plain data

describe('"–": the same split in saved and live mode', () => {
  let P;
  before(async () => { P = await open({ hash: '#/ladder' }); });
  after(() => P && P.close());

  test('the app splits the saved snapshot exactly as the helper splits live data (stub, latest week GW11)', () => {
    const S = P.window.Ladder.store;
    const app = new Map(S.players.map((p) => [p.id, p]));
    const live = livePayload({ phase: 'partly' }).datasets.players.rows;        // results through GW11, like the snapshot
    const changed = new Set([1]);                                                 // the stub rewrites Raya to Sell
    let compared = 0;
    for (const r of live) {
      if (changed.has(r.id)) continue;
      const a = app.get(r.id);
      assert.equal(a.lab.key, r.group, a.player + ': saved ' + a.lab.key + ', helper ' + r.group);
      assert.equal(a.group_original || a.group, r.group_original, a.player + ': label before the split');
      if (r.group === DASH && !/^No label this week/.test(r.reason)) assert.equal(a.reason, r.reason, a.player + ': reason');
      compared++;
    }
    assert.ok(compared > 400);
    assert.equal(S.counts[DASH], F.counts[DASH]);
    assert.equal(S.counts.N, F.counts.N);
  });

  test('the shared rule: N with 0 or 1 boxes in the latest week, or no row for it', () => {
    const split = P.window.Ladder.store.splitN;
    for (const [group, boxes, want] of [['N', 0, DASH], ['N', 1, DASH], ['N', 2, 'N'], ['N', 6, 'N'], ['N', null, DASH], ['Sell', 0, 'Sell'], ['Buy', 1, 'Buy']]) {
      assert.equal(split(group, boxes), want, group + ' with ' + boxes);
      assert.equal(dashSplit(group, boxes == null ? null : { boxes }), want, 'the stub\'s copy of the helper rule agrees');
    }
  });

  test('"–" is defined plainly where the labels are explained, and the study\'s N is said to include it', () => {
    P.$('details.rules').open = true;
    assert.match(P.text('#dash-definition'), /display split of N, not a separate ladder state/);
    assert.match(P.text('#dash-definition'), /saved study’s N figures include both/);
  });

  test('no console errors', () => assert.deepEqual(P.errors, []));
});

describe('What to do: the ranking, the label context and the swaps (hand-built squads)', () => {
  let P, A, S;
  before(async () => { P = await open({ hash: '#/ladder' }); A = P.window.Ladder.advice; S = P.window.Ladder.store; });
  after(() => P && P.close());
  const lab = (k) => S.label(k);
  const pl = (id, o) => Object.assign({ id, player: 'P' + id, pos: 'MID', team: 'AAA', price: 6, boxes_3wk: 9, pts_3: 3, boxes: 3, avail: '', lab: lab('Watch'), isBacked: false }, o);
  const item = (p) => ({ t: { id: p.id, team: p.team, pos: p.pos, price: p.price }, p });

  test('ruled out (Out, or 25% or less) first; then fewest boxes over 3 weeks, fewest points a game, fewest boxes this week; ties keep squad order', () => {
    const squad = [
      pl(1, { boxes_3wk: 14 }), pl(2, { boxes_3wk: 6, pts_3: 2.0 }), pl(3, { boxes_3wk: 6, pts_3: 1.0 }), pl(4, { avail: 'Out', boxes_3wk: 18 }),
      pl(5, { avail: '25%', boxes_3wk: 17 }), pl(6, { avail: '50%', boxes_3wk: 3 }), pl(7, { boxes_3wk: 6, pts_3: 1.0, boxes: 0 }), pl(8, { boxes_3wk: 6, pts_3: 1.0, boxes: 0 }),
    ];
    const ranked = A.rank(squad.map(item));
    assert.deepEqual(js(ranked.map((x) => x.t.id)), [5, 4, 6, 7, 8, 3, 2, 1], 'both ruled out: then fewer boxes first');
    assert.deepEqual(js(ranked.map((x) => x.rank)), [1, 2, 3, 4, 5, 6, 7, 8]);
    assert.deepEqual(js(ranked.filter((x) => x.ruledOut).map((x) => x.t.id)), [5, 4]);
    // a player not in the data counts as 0 everywhere (after the ruled out)
    const withUnknown = A.rank(squad.slice(0, 3).map(item).concat([{ t: { id: 99, pos: 'DEF', team: 'BBB', price: 4.5 }, p: null }]));
    assert.equal(withUnknown[0].t.id, 99);
  });

  test('flagged: the weakest three, plus any further Sell or ruled-out player', () => {
    const squad = [pl(1, { boxes_3wk: 1 }), pl(2, { boxes_3wk: 2 }), pl(3, { boxes_3wk: 3 }), pl(4, { boxes_3wk: 15, lab: lab('Sell') }), pl(5, { boxes_3wk: 16 }), pl(6, { boxes_3wk: 17, avail: '0%' })];
    assert.deepEqual(js(A.flagged(A.rank(squad.map(item))).map((x) => x.t.id)), [6, 1, 2, 4]);
  });

  test('label context from the label rows: "N for 5 weeks", "was Sell last week", "Must have until GW9", as of a gameweek', () => {
    const rows = (pairs) => pairs.map(([gw, label]) => ({ gw, label }));
    assert.equal(A.context(rows([[5, 'N'], [6, 'N'], [7, 'N'], [8, 'N'], [9, 'N']])), 'N for 5 weeks');
    assert.equal(A.context(rows([[9, 'Sell'], [10, 'N']])), 'was Sell last week');
    assert.equal(A.context(rows([[8, 'Must have'], [9, 'Must have'], [10, 'Watch'], [11, 'N']])), 'was Watch last week · Must have until GW9');
    assert.equal(A.context(rows([[7, 'Must have'], [8, 'N'], [9, 'N'], [10, 'N'], [11, 'N']])), 'N for 4 weeks · Must have until GW7');
    assert.equal(A.context(rows([[9, 'Must have'], [10, 'Hold']])), 'was Must have last week');
    assert.equal(A.context(rows([[5, 'Buy'], [6, 'Buy'], [7, 'Sell']]), 6), 'Buy for 2 weeks', 'only the rows up to the gameweek viewed');
    assert.equal(A.context(rows([[5, DASH], [6, DASH], [7, 'N']])), 'was – last week');
    assert.equal(A.context([]), null);
  });

  test('swaps: same position, Buy or Must have, not in the squad; Must have first, then boxes, then backing; at most 3 a club; affordability from the bank', () => {
    const out = pl(1, { pos: 'MID', team: 'AAA', price: 6.0, lab: lab('Sell') });
    const squadRows = [out, pl(2, { team: 'ARS' }), pl(3, { team: 'ARS' }), pl(4, { team: 'ARS' }), pl(5, { team: 'CHE' })].map((p) => ({ id: p.id, team: p.team, pos: p.pos }));
    const pool = [
      pl(10, { team: 'ARS', lab: lab('Must have'), boxes_3wk: 18, price: 6.4 }),          // fourth Arsenal player: left out
      pl(11, { team: 'LIV', lab: lab('Must have'), boxes_3wk: 15, price: 6.5 }),
      pl(12, { team: 'MCI', lab: lab('Buy'), boxes_3wk: 17, price: 6.7 }),
      pl(13, { team: 'TOT', lab: lab('Buy'), boxes_3wk: 17, price: 5.5, isBacked: true }),
      pl(14, { team: 'TOT', lab: lab('Watch'), boxes_3wk: 18, price: 4.5 }),                // not Buy or Must have
      pl(15, { team: 'NEW', pos: 'DEF', lab: lab('Must have'), boxes_3wk: 18, price: 5 }),  // other position
      pl(5, { team: 'CHE', lab: lab('Must have'), boxes_3wk: 18 }),                          // already in the squad
    ];
    const r = A.swaps({ out: item(out), squadRows, pool, bank: 0.5 });
    assert.deepEqual(js(r.list.map((s) => s.p.id)), [11, 13, 12]);
    assert.deepEqual(js(r.filtered.map((q) => q.id)), [10]);
    assert.deepEqual(js(r.list.map((s) => s.diff)), [0.5, -0.5, 0.7]);
    assert.deepEqual(js(r.list.map((s) => s.affordable)), [true, true, false]);
    assert.deepEqual(js(A.swaps({ out: item(out), squadRows, pool, bank: null }).list.map((s) => s.affordable)), [null, null, null], 'no bank: the difference only');
  });

  test('no console errors', () => assert.deepEqual(P.errors, []));
});

describe('transfer optimizer: exact exhaustive oracle on a small squad', () => {
  let P, A;
  before(async () => { P = await open({ hash: '#/ladder' }); A = P.window.Ladder.advice; });
  after(() => P && P.close());
  const player = (id, pos, team, level, price, extra = {}) => ({ id, player: 'P' + id, pos, team, level, price, ...extra });
  const squad = [
    player(1, 'GKP', 'A', 8, 4), player(2, 'GKP', 'B', 2, 4),
    player(3, 'DEF', 'C', 7, 4), player(4, 'DEF', 'D', 6, 4), player(5, 'DEF', 'E', 5, 4), player(6, 'DEF', 'F', 1, 4), player(7, 'DEF', 'G', 0, 4),
    player(8, 'MID', 'H', 10, 5), player(9, 'MID', 'I', 9, 5), player(10, 'MID', 'J', 4, 5), player(11, 'MID', 'K', 3, 5), player(12, 'MID', 'L', 1, 5),
    player(13, 'FWD', 'M', 8, 5), player(14, 'FWD', 'N', 5, 5), player(15, 'FWD', 'O', 2, 5),
  ];
  const pool = [
    player(21, 'GKP', 'X', 9, 5), player(22, 'DEF', 'X', 8, 5), player(23, 'DEF', 'Y', 4, 3),
    player(24, 'MID', 'X', 12, 7), player(25, 'MID', 'Y', 6, 4), player(26, 'MID', 'Z', 0, 4, { avail: 'Out' }),
    player(27, 'FWD', 'X', 10, 6), player(28, 'FWD', 'Y', 4, 3), player(29, 'MID', 'Z', 20, 1, { v5_ruled_out: true }),
  ];
  const allPlayers = [...squad, ...pool];
  const squadRows = squad.map(p => ({ id: p.id }));
  // Enumerate legal XI index sets once. Every simulated squad is sorted by position.
  const positionOrder = (a, b) => a.pos.localeCompare(b.pos);
  const sorted = [...squad].sort(positionOrder);
  const xiIndices = [];
  const bestXI = players => {
    const ordered = [...players].sort(positionOrder);
    let best = -Infinity, choice;
    for (const indices of xiIndices) {
      let score = 0;
      for (const i of indices) {
        const p = ordered[i];
        if (p.avail !== 'Out' && !p.v5_ruled_out) score += p.level;
      }
      if (score > best) { best = score; choice = indices; }
    }
    return choice.map(i => ordered[i]);
  };
  const combinations = (arr, n, start = 0, acc = [], result = []) => {
    if (n === 0) { result.push(acc); return result; }
    for (let i = start; i <= arr.length - n; i++) combinations(arr, n - 1, i + 1, [...acc, arr[i]], result);
    return result;
  };
  for (const indices of combinations(sorted.map((_, i) => i), 11)) {
    const count = pos => indices.filter(i => sorted[i].pos === pos).length;
    if (count('GKP') === 1 && count('DEF') >= 3 && count('MID') >= 2 && count('FWD') >= 1) xiIndices.push(indices);
  }
  const oracle = (opts) => {
    const projection = p => p.avail === 'Out' || p.v5_ruled_out ? 0 : p.level;
    const baselineXI = bestXI(squad);
    const baseline = baselineXI.reduce((sum, p) => sum + projection(p), 0);
    const plans = [];
    for (let count = 1; count <= opts.maxTransfers; count++) {
      let best = null;
      for (const outs of combinations(squad, count)) {
        const ownedIds = new Set(squad.map(p => String(p.id)));
        const eligible = opts.pool.filter(p => !ownedIds.has(String(p.id)) && p.avail !== 'Out' && !p.v5_ruled_out && outs.some(o => o.pos === p.pos));
        for (const ins of combinations(eligible, count)) {
          const incomingPositions = ins.map(p => p.pos).sort();
          const outgoingPositions = outs.map(p => p.pos).sort();
          if (incomingPositions.some((p, i) => p !== outgoingPositions[i])) continue;
          const remaining = squad.filter(p => !outs.includes(p));
          const clubs = new Map();
          for (const p of [...remaining, ...ins]) clubs.set(p.team, (clubs.get(p.team) || 0) + 1);
          if ([...clubs.values()].some(n => n > 3)) continue;
          const cost = ins.reduce((sum, p) => sum + p.price, 0) - outs.reduce((sum, p) => sum + (opts.sellPrices[p.id] ?? p.price), 0);
          if (cost > opts.bank + 1e-9) continue;
          const xi = bestXI([...remaining, ...ins]);
          if (!xi) continue;
          const gross = xi.reduce((sum, p) => sum + projection(p), 0) - baseline;
          const hit = Math.max(0, count - opts.freeTransfers) * 4;
          const plan = { gross, hit, net: gross - hit, cost };
          if (!best || plan.net > best.net || (plan.net === best.net && plan.cost < best.cost)) best = plan;
        }
      }
      if (best) plans.push({ count, ...best });
    }
    return { baseline, plans: plans.sort((a, b) => b.net - a.net || a.count - b.count) };
  };
  test('matches an independent legal-XI and transfer enumeration, including hits and selling prices', () => {
    const opts = { squadRows, pool: allPlayers, bank: 3, maxTransfers: 3, freeTransfers: 1, sellPrices: { 1: 3.5, 4: 3.5, 8: 4.5 } };
    const got = A.optimize(opts), want = oracle(opts);
    assert.equal(got.baseline,want.baseline);
    assert.deepEqual(js(got.plans.map(p => p.moves.length)), want.plans.map(p => p.count));
    for (const expected of want.plans) {
      const actual = got.plans.find(p => p.moves.length === expected.count);
      assert.ok(actual, `one plan for ${expected.count} transfers`);
      for (const key of ['gross', 'hit', 'net']) assert.equal(actual[key], expected[key], `${expected.count} transfers: ${key}`);
    }
    assert.deepEqual(js(got.plans.map(p => p.net)), js(got.plans.map(p => p.net)).sort((a, b) => b - a));
    assert.equal(got.plans.find(p => p.moves.length === 1).hit, 0);
    assert.equal(got.plans.find(p => p.moves.length === 2).hit, 4);
    assert.equal(got.plans.find(p => p.moves.length === 3).hit, 8);
  });
  test('bench projections do not count; unavailable owned players score zero; ruled-out candidates are excluded', () => {
    const changed = allPlayers.map(p => ({ ...p }));
    changed.find(p => p.id === 1).level = 1000; // unavailable keeper
    changed.find(p => p.id === 1).avail = 'Out';
    changed.find(p => p.id === 26).level = 1000;
    changed.find(p => p.id === 29).level = 2000;
    const got = A.optimize({ squadRows, pool: changed, bank: 0, maxTransfers: 1 });
    assert.equal(got.baseline, 61, 'unavailable owned keeper scores zero; the reserve keeper scores 2');
    assert.ok(got.plans.every(x => !x.moves.some(m => [26, 29].includes(m.incoming.id))));
  });
  test('individual swap suggestions also exclude major doubts and unavailable players', () => {
    const out = { p: squad[7], t: squadRows[7] };
    const options = [player(31, 'MID', 'X', 30, 5, { avail: '25%' }), ...allPlayers];
    const result = A.swapsByLevel({ out, squadRows, pool: options, bank: 3 });
    assert.deepEqual(js(result.list.map(s => s.p.id)), [24]);
  });
  test('returns null when squad, bank, or projections are missing', () => {
    for (const x of [
      { squadRows: null, pool: allPlayers, bank: 2 },
      { squadRows, pool: allPlayers, bank: null },
      { squadRows, pool: null, bank: 2 },
      { squadRows, pool: allPlayers.filter(p => p.id !== 1), bank: 2 },
      { squadRows, pool: allPlayers.map(({ level, ...p }) => p), bank: 2 },
    ]) assert.equal(A.optimize(x), null);
  });
  test('pairs mixed-position transfers by position even when pool order is reversed', () => {
    const reversed = [...allPlayers].reverse();
    const result = A.optimize({ squadRows, pool: reversed, bank: 3, maxTransfers: 3, freeTransfers: 1 });
    assert.ok(result.plans.some(p => p.moves.length === 2));
    for (const plan of result.plans) for (const move of plan.moves) assert.equal(move.out.pos, move.incoming.pos);
  });
});

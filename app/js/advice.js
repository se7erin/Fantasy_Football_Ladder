/* "What to do" for a squad: one ranking of all its players, weakest first, the label context of each player, and
   swap suggestions. This ranking is the app's own rule; the saved study tested the labels, not this ranking.
   The functions take plain inputs (players as the store builds them) so they can be tested on hand-built squads. */
(function () {
  'use strict';
  const L = window.Ladder;
  const pct = (avail) => { const m = /^(\d+)\s*%$/.exec(String(avail || '').trim()); return m ? Number(m[1]) : null; };
  const num = (v, d = 0) => (L.isNum(v) ? v : d);
  const round1 = (v) => Math.round(v * 10) / 10;

  const advice = {
    RULE: 'Ranking by boxes and recent points is this app’s own rule; the saved study tested the labels, not this ranking.',
    // the claim of the squad card, no stronger than the study: better than the labels, slightly better than season
    // points per game alone (with the two rank correlations when the helper sends them)
    ruleLevel() {
      const c = L.store.isCombined && L.store.isCombined() ? L.store.modelInfo('combined') : null;
      if (c) {
        const w = c.replay && c.replay.points_a_week;
        return 'Ranked by the combined score over the next three gameweeks' + (w && w.combined && w.v5 ? ' — over four past seasons, teams picked by it scored ' + w.combined.mean.toFixed(1)
          + ' points a week against ' + w.v5.mean.toFixed(1) + ' for expected points' : '') + '.';
      }
      const m = L.store.modelInfo('v5'), P1 = m && m.study && m.study.P1 ? m.study.P1 : {};
      const O = m && m.study_old && m.study_old.P1 ? m.study_old.P1 : null;
      const nums = L.isNum(P1.level_rho) && L.isNum(P1.season_ppg_rho) ? ' (' + P1.level_rho.toFixed(2) + ' against ' + P1.season_ppg_rho.toFixed(2) + ')' : '';
      const above = (c) => c && L.isNum(c.lo) && c.lo > 0, level = (c) => c && L.isNum(c.lo) && L.isNum(c.hi) && c.lo <= 0 && c.hi >= 0;
      return 'Ranked by expected points — in the study this ranked regular starters better than the ladder labels on two untouched seasons' + (O && above(O.vs_v1) ? ' and on three older ones' : '')
        + ', and slightly better than season points per game alone' + nums + (O && level(O.vs_season_ppg) ? ', though only level with it on the older seasons' : '') + '.';
    },
    HIT: 'A gain under about 4 points over three games does not pay for a −4 hit.',

    // rank by the level when it is known for the squad (live data), else by boxes and recent points
    useLevel(items) { return items.some((x) => x.p && L.isNum(x.p.level)); },
    // Weakest expected points first: ruled out first; then the lowest level over the next three gameweeks (a player
    // without one counts as 0); ties by fewer points a game over the last three, then squad order.
    rankByLevel(items) {
      const k = (x) => [advice.ruledOut(x.p) ? 0 : 1, x.p && L.isNum(x.p.level) ? x.p.level : 0, x.p ? num(x.p.pts_3) : 0];
      return items.map((x, i) => ({ x, i, k: k(x) }))
        .sort((a, b) => a.k[0] - b.k[0] || a.k[1] - b.k[1] || a.k[2] - b.k[2] || a.i - b.i)
        .map((o, n) => Object.assign({}, o.x, { rank: n + 1, ruledOut: o.k[0] === 0 }));
    },
    // Up to n players of the same position with the highest level who are not in the squad and would score more:
    // the ones the bank covers first (when it is known), then the highest level. A club already at 3 in the squad
    // (counting without the player going out) is skipped and reported. gain = their level minus his, over three games.
    swapsByLevel({ out, squadRows, pool, bank, n = 3 }) {
      const pos = out.p ? out.p.pos : out.t.pos, price = out.p ? out.p.price : out.t.price;
      const outId = out.t ? out.t.id : out.p.id, base = out.p && L.isNum(out.p.level) ? out.p.level : 0;
      const inSquad = new Set(squadRows.map((r) => r.id));
      const clubs = {};
      for (const r of squadRows) if (r.id !== outId && r.team) clubs[r.team] = (clubs[r.team] || 0) + 1;
      const diffOf = (q) => (L.isNum(q.price) && L.isNum(price) ? round1(q.price - price) : null);
      const fits = (q) => (L.isNum(bank) && diffOf(q) != null ? diffOf(q) <= bank + 1e-9 : null);
      const cands = pool.filter((q) => q && !advice.unavailable(q) && !inSquad.has(q.id) && q.pos === pos && L.isNum(q.level) && q.level > base)
        .sort((a, b) => (fits(a) === false ? 1 : 0) - (fits(b) === false ? 1 : 0) || b.level - a.level || a.id - b.id);
      const list = [], filtered = [];
      for (const q of cands) {
        if (list.length >= n) break;
        if ((clubs[q.team] || 0) >= 3) { filtered.push(q); continue; }
        list.push({ p: q, diff: diffOf(q), affordable: fits(q), gain: round1(q.level - base) });
      }
      return { list, filtered };
    },

    // ruled out or a major doubt: "Out", or a chance of playing of 25% or less
    unavailable(p) {
      return advice.ruledOut(p) || L.store.unavailableForTransfer(p);
    },
    ruledOut(p) {
      if (!p) return false;
      if (!p.avail) return false;
      if (/^out$/i.test(String(p.avail).trim())) return true;
      const v = pct(p.avail);
      return v != null && v <= 25;
    },
    // boxes ticked in the latest week (the last of "6, 4, 2"), or 0
    latestBoxes(p) {
      if (!p) return 0;
      if (L.isNum(p.boxes)) return p.boxes;
      const parts = String(p.last3 || '').split(',').map((s) => Number(s.trim())).filter(Number.isFinite);
      return parts.length ? parts[parts.length - 1] : 0;
    },
    // items: [{t: squad row, p: player or null when he is not in the data}] -> the same items, weakest first, with rank.
    // Ruled out first; then fewest boxes over the last three weeks; then fewest points a game over the last three;
    // then fewest boxes in the latest week. A player not in the data counts as 0 everywhere.
    rank(items) {
      const k = (x) => [advice.ruledOut(x.p) ? 0 : 1, x.p ? num(x.p.boxes_3wk) : 0, x.p ? num(x.p.pts_3) : 0, advice.latestBoxes(x.p)];
      return items.map((x, i) => ({ x, i, k: k(x) }))
        .sort((a, b) => a.k[0] - b.k[0] || a.k[1] - b.k[1] || a.k[2] - b.k[2] || a.k[3] - b.k[3] || a.i - b.i)
        .map((o, n) => Object.assign({}, o.x, { rank: n + 1, ruledOut: o.k[0] === 0 }));
    },
    // the players who get swap suggestions: the weakest three, and any further player labelled Sell or ruled out
    flagged(ranked) { return ranked.filter((x, i) => i < 3 || x.ruledOut || (x.p && x.p.lab && x.p.lab.key === 'Sell')); },

    // Label context from a player's label rows ({gw, label}), as of a gameweek: "N for 5 weeks", "was Sell last week",
    // "Must have until GW10". Consecutive gameweeks only; null without rows.
    context(rows, asOf) {
      const seq = (rows || []).filter((r) => r && L.isNum(r.gw) && typeof r.label === 'string' && (asOf == null || r.gw <= asOf)).slice().sort((a, b) => a.gw - b.gw);
      if (!seq.length) return null;
      const last = seq.length - 1, cur = seq[last].label;
      let i = last;
      while (i > 0 && seq[i - 1].label === cur && seq[i - 1].gw === seq[i].gw - 1) i--;
      const streak = last - i + 1, parts = [];
      const prevAdjacent = last > 0 && seq[last - 1].gw === seq[last].gw - 1;
      if (streak >= 2) parts.push(cur + ' for ' + streak + ' weeks');
      else if (prevAdjacent) parts.push('was ' + seq[last - 1].label + ' last week');
      if (cur !== 'Buy' && cur !== 'Must have') {
        for (let j = i - 1; j >= 0; j--) {
          if (seq[j].label !== 'Must have' && seq[j].label !== 'Buy') continue;
          if (!(streak < 2 && prevAdjacent && j === last - 1)) parts.push(seq[j].label + ' until GW' + seq[j].gw);
          break;
        }
      }
      return parts.length ? parts.join(' · ') : cur + ' in GW' + seq[last].gw;
    },

    // Up to n Buy or Must have players in the same position who are not in the squad: Must have first, then more
    // boxes over the last three weeks, then backed by proven managers. A club already at 3 in the squad (counting
    // without the player going out) is skipped and reported in `filtered`. diff = price in minus price out;
    // affordable needs the bank (null when it is not known).
    swaps({ out, squadRows, pool, bank, n = 3 }) {
      const pos = out.p ? out.p.pos : out.t.pos, price = out.p ? out.p.price : out.t.price;
      const outId = out.t ? out.t.id : out.p.id;
      const inSquad = new Set(squadRows.map((r) => r.id));
      const clubs = {};
      for (const r of squadRows) if (r.id !== outId && r.team) clubs[r.team] = (clubs[r.team] || 0) + 1;
      const cands = pool.filter((q) => q && !advice.unavailable(q) && !inSquad.has(q.id) && q.pos === pos && q.lab && (q.lab.key === 'Must have' || q.lab.key === 'Buy'))
        .sort((a, b) => (a.lab.key === 'Must have' ? 0 : 1) - (b.lab.key === 'Must have' ? 0 : 1) || num(b.boxes_3wk) - num(a.boxes_3wk)
          || (b.isBacked ? 1 : 0) - (a.isBacked ? 1 : 0) || num(b.pts_3) - num(a.pts_3) || a.id - b.id);
      const list = [], filtered = [];
      for (const q of cands) {
        if (list.length >= n) break;
        if ((clubs[q.team] || 0) >= 3) { filtered.push(q); continue; }
        const diff = L.isNum(q.price) && L.isNum(price) ? round1(q.price - price) : null;
        list.push({ p: q, diff, affordable: diff == null || !L.isNum(bank) ? null : diff <= bank + 1e-9 });
      }
      return { list, filtered };
    },

    // Exact-count transfer plans. Projections are three-game expected points (level); an owned player
    // explicitly ruled out is retained at zero. The returned XI obeys the standard FPL formation rules.
    optimize({ squadRows, pool, bank, freeTransfers = 1, maxTransfers = 3, sellPrices = {} } = {}) {
      if (!Array.isArray(squadRows) || squadRows.length !== 15 || !Array.isArray(pool) || !L.isNum(bank)) return null;
      const idKey = (id) => String(id);
      const byId = new Map(pool.filter((p) => p && p.id != null).map((p) => [idKey(p.id), p]));
      const owned = squadRows.map((r) => {
        if (!r || r.id == null) return null;
        const p = byId.get(idKey(r.id));
        if (!p) return null;
        const projection = advice.unavailable(p) ? 0 : p.level;
        const sell = L.isNum(sellPrices[r.id]) ? sellPrices[r.id] : p.price;
        if (!L.isNum(sell) || !L.isNum(p.price) || !L.isNum(projection)) return null;
        return { p, price: sell, score: projection };
      });
      if (owned.some((x) => !x)) return null;
      const ownedIds = new Set(owned.map((x) => idKey(x.p.id)));
      const slots = { GKP: 2, DEF: 5, MID: 5, FWD: 3 };
      if (ownedIds.size !== 15 || bank < 0 || !Number.isInteger(maxTransfers) || maxTransfers < 1 || maxTransfers > 3
          || !Number.isInteger(freeTransfers) || freeTransfers < 0 || freeTransfers > 5) return null;
      const candidates = {};
      for (const [pos, size] of Object.entries(slots)) {
        if (owned.filter(x => x.p.pos === pos).length !== size) return null;
        candidates[pos] = [...byId.values()].filter(p => p.pos === pos && !ownedIds.has(idKey(p.id))
          && !advice.unavailable(p) && L.isNum(p.level) && L.isNum(p.price))
          .sort((a, b) => b.level - a.level || a.price - b.price || a.id - b.id);
      }

      // For each subset of new starters, precompute the best retained players who complete
      // the XI. Fill position minima first, then take the strongest remaining outfielders.
      function lineups(kept, positions) {
        const options = [];
        for (let mask = 0; mask < 2 ** positions.length; mask++) {
          const starts = positions.map((_, i) => i).filter(i => mask & (1 << i));
          const minimum = { GKP: 1, DEF: 3, MID: 2, FWD: 1 };
          for (const i of starts) minimum[positions[i]]--;
          if (minimum.GKP < 0) continue;
          const xi = [], extras = [];
          for (const x of kept) {
            if (minimum[x.p.pos] > 0) {
              minimum[x.p.pos]--;
              xi.push(x);
            } else if (x.p.pos !== 'GKP') extras.push(x);
          }
          if (Object.values(minimum).some(n => n > 0) || xi.length + starts.length > 11) continue;
          xi.push(...extras.slice(0, 11 - starts.length - xi.length));
          if (xi.length + starts.length === 11) {
            options.push({ starts, xi: xi.map(x => x.p), score: xi.reduce((sum, x) => sum + x.score, 0) });
          }
        }
        return options;
      }
      owned.sort((a, b) => b.score - a.score);
      const base = lineups(owned, [])[0];
      const baseline = round1(base.score);
      const plans = [];
      for (let count = 1; count <= maxTransfers; count++) {
        const hit = 4 * Math.max(0, count - freeTransfers);
        let best = null;
        const outs = [];
        function evaluate() {
          const kept = owned.filter(x => !outs.includes(x));
          const clubs = new Map();
          for (const x of kept) clubs.set(x.p.team, (clubs.get(x.p.team) || 0) + 1);
          if ([...clubs.values()].some(n => n > 3)) return;
          const sold = outs.reduce((sum, x) => sum + x.price, 0);
          const positions = outs.map(x => x.p.pos);
          const lists = positions.map(pos => candidates[pos]);
          if (lists.some(list => !list.length)) return;
          const options = lineups(kept, positions);
          const incoming = [];
          function search(depth, spend) {
            const list = lists[depth];
            for (const p of list) {
              const total = spend + p.price;
              if (total > bank + sold + 1e-9 || incoming.includes(p) || clubs.get(p.team) >= 3) continue;
              // Lists descend by projection. Ignoring budget and club constraints for the
              // remaining slots gives an upper bound for this player and every later one.
              let score = -Infinity, lineup;
              for (const option of options) {
                let value = option.score;
                for (const i of option.starts) {
                  if (i < depth) value += incoming[i].level;
                  else if (i === depth) value += p.level;
                  else value += lists[i][0].level;
                }
                if (value > score) { score = value; lineup = option; }
              }
              const gross = round1(score - baseline);
              if (best && gross <= best.gross) break;
              incoming.push(p);
              if (depth + 1 === count) {
                best = {
                  moves: outs.map((x, i) => ({ out: x.p, incoming: incoming[i] })),
                  gross, hit, net: round1(gross - hit), cost: round1(total - sold),
                  xi: lineup.xi.concat(lineup.starts.map(i => incoming[i])),
                };
              } else {
                const held = clubs.get(p.team) || 0;
                clubs.set(p.team, held + 1);
                search(depth + 1, total);
                clubs.set(p.team, held);
              }
              incoming.pop();
            }
          }
          search(0, 0);
        }
        function chooseOut(start) {
          if (outs.length === count) return evaluate();
          for (let i = start; i <= owned.length - (count - outs.length); i++) {
            outs.push(owned[i]);
            chooseOut(i + 1);
            outs.pop();
          }
        }
        chooseOut(0);
        if (best) plans.push(best);
      }
      plans.sort((a, b) => b.net - a.net || a.moves.length - b.moves.length);
      return { baseline, baselineXI: base.xi, plans };
    },
  };
  // ---- the combined score's planner: six gameweeks, a fresh XI and captain each week, and the patience rule the past
  // seasons were replayed with (research/combined/replay.py): a transfer has to gain 3+ over the six weeks, a -4 hit 6+,
  // otherwise save it (up to five). Gains count each week 75% of the one before.
  const POSN = ['GKP', 'DEF', 'MID', 'FWD'], SIZE = { GKP: 2, DEF: 5, MID: 5, FWD: 3 }, NEED = { GKP: 1, DEF: 3, MID: 2, FWD: 1 };
  const BENCH = [1.3, 0.6, 0.25], BENCH_GK = 0.35;
  const desc = (a, b) => b - a;
  const NOBODY = Object.fromEntries(POSN.map((k) => [k, { p: { id: null }, pos: k, team: null, price: 0, w: [] }]));   // an empty place in the squad
  function planRules() {
    const m = L.store.modelInfo && L.store.modelInfo('combined'), p = (m && m.planner) || {};
    return { horizon: num(p.horizon, 6), weight: num(p.week_weight, 0.75), minGain: num(p.min_gain, 3), hitGain: num(p.hit_min_gain, 6), maxSaved: num(p.max_saved, 5), bench: num(p.bench_weight, 0.12) };
  }
  // the value of 15 players in one gameweek: best legal XI, captain doubled, a little for the bench
  function weekValue(xs, w, bench) {
    const q = { GKP: [], DEF: [], MID: [], FWD: [] };
    for (const x of xs) q[x.pos].push(x.w[w] || 0);
    for (const k of POSN) q[k].sort(desc);
    const rest = [q.DEF[3], q.DEF[4], q.MID[2], q.MID[3], q.MID[4], q.FWD[1], q.FWD[2]].sort(desc);
    return q.GKP[0] + q.DEF[0] + q.DEF[1] + q.DEF[2] + q.MID[0] + q.MID[1] + q.FWD[0] + rest[0] + rest[1] + rest[2] + rest[3]
      + Math.max(q.DEF[0], q.MID[0], q.FWD[0]) + bench * (BENCH[0] * rest[4] + BENCH[1] * rest[5] + BENCH[2] * rest[6] + BENCH_GK * q.GKP[1]);
  }
  function squadValue(xs, r) {
    let v = 0, g = 1;
    for (let w = 0; w < r.horizon; w++) { v += g * weekValue(xs, w, r.bench); g *= r.weight; }
    return v;
  }
  const sixTotal = (w, r) => { let v = 0, g = 1; for (let k = 0; k < r.horizon; k++) { v += g * num(w[k]); g *= r.weight; } return v; };
  // The search both the transfer planner and the chips use. total(w): how a player ranks among his position; value(xs): what
  // a squad is worth. Moves keep the budget, three a club and the squad's shape.
  function searcher(pool, total, value) {
    const cands = {};
    for (const k of POSN) {
      const all = pool.filter((p) => p && p.pos === k && L.isNum(p.price) && Array.isArray(p.xp_weeks) && p.xp_weeks.length && !advice.unavailable(p))
        .map((p) => ({ p, pos: k, team: p.team, price: p.price, w: p.xp_weeks.map((x) => num(x.points)) })).map((x) => Object.assign(x, { t: total(x.w) })).filter((x) => x.t > 0);
      // worth looking at: fewer than four in his position are at least as cheap and better
      cands[k] = all.filter((x) => { let d = 0; for (const y of all) if (y !== x && y.price <= x.price && y.t > x.t && ++d > 3) return false; return true; }).sort((a, b) => b.t - a.t);
    }
    const clubsOk = (xs) => { const c = {}; for (const x of xs) if ((c[x.team] = (c[x.team] || 0) + 1) > 3) return false; return true; };
    const swap = (xs, i, x) => { const o = xs.slice(); o[i] = x; return o; };
    const has = (xs, x) => xs.some((y) => y.p.id === x.p.id);
    const singles = (xs, cash, v0) => {
      const out = [];
      xs.forEach((o, i) => { for (const x of cands[o.pos]) {
        if (x.price > cash + o.price + 1e-9 || has(xs, x)) continue;
        const n = swap(xs, i, x);
        if (clubsOk(n)) out.push({ gain: value(n) - v0, xs: n, cash: cash + o.price - x.price, moves: [{ out: o.p, incoming: x.p }] });
      } });
      return out.sort((a, b) => b.gain - a.gain);
    };
    // Two at once. With both men out, what x and y add together is never more than what each adds alone (a squad's value has
    // diminishing returns), so a pair whose two sums cannot beat the best so far is skipped without being valued.
    const pair = (xs, cash, v0) => {
      let best = null;
      for (let i = 0; i < 15; i++) for (let j = i + 1; j < 15; j++) {
        const a = xs[i], b = xs[j], money = cash + a.price + b.price, n = xs.slice();
        n[i] = NOBODY[a.pos]; n[j] = NOBODY[b.pos];
        const v = value(n);
        const alone = (k, o) => cands[o.pos].filter((x) => x.price <= money && !has(xs, x)).map((x) => { const m = n.slice(); m[k] = x; return { x, add: value(m) - v }; }).sort((p, q) => q.add - p.add);
        const A = alone(i, a), B = alone(j, b), floor = () => (best ? best.gain : -Infinity) + v0 - v + 1e-9;
        for (const p of A) {
          if (!B.length || p.add + B[0].add <= floor()) break;
          for (const q of B) {
            if (p.add + q.add <= floor()) break;
            if (p.x === q.x || p.x.price + q.x.price > money + 1e-9) continue;
            const m = xs.slice(); m[i] = p.x; m[j] = q.x;
            const gain = value(m) - v0;
            if ((!best || gain > best.gain + 1e-9) && clubsOk(m)) best = { gain, xs: m, cash: money - p.x.price - q.x.price, moves: [{ out: a.p, incoming: p.x.p }, { out: b.p, incoming: q.x.p }] };
          }
        }
      }
      return best;
    };
    // a new squad for the same money: the best single swap until none helps, then the best pair, and so on
    const rebuild = (xs, cash) => {
      let v = value(xs);
      for (let k = 0; k < 60; k++) {
        const one = singles(xs, cash, v)[0], best = one && one.gain > 1e-9 ? one : pair(xs, cash, v);
        if (!best || best.gain <= 1e-9) break;
        xs = best.xs; cash = best.cash; v = value(xs);
      }
      return { xs, cash };
    };
    return { singles, pair, rebuild };
  }
  Object.assign(advice, {
    planRules,
    // the XI, captain, vice-captain and bench order of one gameweek (w weeks from the next one)
    lineup(xs, w = 0) {
      const s = xs.slice().sort((a, b) => (b.w[w] || 0) - (a.w[w] || 0) || a.p.id - b.p.id), on = [], cnt = { GKP: 0, DEF: 0, MID: 0, FWD: 0 };
      for (const x of s) if (cnt[x.pos] < NEED[x.pos]) { on.push(x); cnt[x.pos]++; }
      for (const x of s) if (on.length < 11 && !on.includes(x) && x.pos !== 'GKP') on.push(x);
      const out = on.filter((x) => x.pos !== 'GKP').sort((a, b) => (b.w[w] || 0) - (a.w[w] || 0));
      const bench = s.filter((x) => !on.includes(x));
      return { xi: on.sort((a, b) => POSN.indexOf(a.pos) - POSN.indexOf(b.pos) || (b.w[w] || 0) - (a.w[w] || 0)), captain: out[0], vice: out[1],
        bench: bench.filter((x) => x.pos === 'GKP').concat(bench.filter((x) => x.pos !== 'GKP')) };
    },
    // the 15 with their weekly expected points; a player without figures counts as 0. null when it is not a full squad
    planSquad(squadRows, pool, sellPrices = {}) {
      if (!Array.isArray(squadRows) || squadRows.length !== 15) return null;
      const byId = new Map(pool.filter((p) => p && p.id != null).map((p) => [String(p.id), p])), n = { GKP: 0, DEF: 0, MID: 0, FWD: 0 };
      const xs = squadRows.map((t) => {
        const p = byId.get(String(t.id)) || t, price = L.isNum(sellPrices[t.id]) ? sellPrices[t.id] : p.price;
        if (!SIZE[p.pos] || !L.isNum(price)) return null;
        n[p.pos]++;
        return { p, pos: p.pos, team: p.team, price, w: (Array.isArray(p.xp_weeks) ? p.xp_weeks : []).map((x) => num(x.points)) };
      });
      return xs.some((x) => !x) || POSN.some((k) => n[k] !== SIZE[k]) ? null : xs;
    },
    // {base, action: {moves, gain, hit, saved}, plans: [{moves, gain, hit, bar, clears}], swaps: [[the best for one player
    // going out, its runners-up]], into: Map(player -> the best swap bringing him in), after: the squad after the action}
    planSix({ squadRows, pool, bank, freeTransfers = 1, maxTransfers = 3, sellPrices = {} } = {}) {
      const r = planRules(), start = advice.planSquad(squadRows, pool, sellPrices);
      if (!start || !L.isNum(bank) || bank < 0 || !Number.isInteger(freeTransfers) || freeTransfers < 0 || freeTransfers > 5
          || !Number.isInteger(maxTransfers) || maxTransfers < 1 || maxTransfers > 3) return null;
      const { singles, pair } = searcher(pool, (w) => sixTotal(w, r), (xs) => squadValue(xs, r));
      const base = squadValue(start, r), one = singles(start, bank, base), plans = [];
      const hitOf = (n) => 4 * Math.max(0, n - freeTransfers);
      // the bar a plan has to clear: 3 for each free transfer (nothing when five are saved: the next one would be lost), 6 for a hit
      const bar = (n) => { let b = 0; for (let k = 0; k < n; k++) b += k < freeTransfers ? (k === 0 && freeTransfers >= r.maxSaved ? 0 : r.minGain) : r.hitGain; return b; };
      const add = (best) => { if (best) { const n = best.moves.length; plans.push(Object.assign(best, { hit: hitOf(n), bar: bar(n), clears: n - freeTransfers <= 1 && best.gain > bar(n) + 1e-9 })); } };
      add(one[0]);
      const two = maxTransfers > 1 ? pair(start, bank, base) : null;
      add(two);
      if (maxTransfers > 2 && two) {                          // the third on top of the best pair or of the best singles
        let best = null;
        for (const p of [two].concat(one.slice(0, 5).map((s) => { const q = pair(s.xs, s.cash, squadValue(s.xs, r)); return q ? { xs: q.xs, cash: q.cash, gain: s.gain + q.gain, moves: s.moves.concat(q.moves), done: true } : null; }).filter(Boolean))) {
          const c = p.done ? p : (() => { const s = singles(p.xs, p.cash, base + p.gain)[0]; return s ? { xs: s.xs, cash: s.cash, gain: p.gain + s.gain, moves: p.moves.concat(s.moves) } : null; })();
          if (c && new Set(c.moves.flatMap((m) => [m.out.id, m.incoming.id])).size === 6 && (!best || c.gain > best.gain)) best = c;
        }
        add(best);
      }
      // the best single swap for each player who could go out, with two more to come in; the most useful first
      const swaps = new Map(), into = new Map();                // into: the best swap that brings a given player in
      for (const s of one) { if (!into.has(s.moves[0].incoming.id)) into.set(s.moves[0].incoming.id, s); }
      for (const s of one) { const k = s.moves[0].out.id, a = swaps.get(k) || []; if (a.length < 3 && s.gain > 1e-9) { a.push(s); swaps.set(k, a); } }
      const pick = plans.filter((p) => p.clears).sort((a, b) => (b.gain - b.bar) - (a.gain - a.bar))[0] || null;
      return { rules: r, base, plans, swaps: Array.from(swaps.values()), into, action: pick, freeTransfers, start, after: pick ? pick.xs : start };
    },
    // ---- chips, by the rule the past seasons were replayed with (research/combined/chips.py). One a gameweek, in this order:
    // the Wildcard from a set gameweek on; the Free Hit when the best 15 for one gameweek beat the squad by more than its bar;
    // the Triple Captain when the captain, then the Bench Boost when the bench, is expected to score more than theirs (the
    // Bench Boost from a set gameweek on). The bars come down over the last four gameweeks of a set, and with as many chips
    // left as gameweeks the best one goes.
    // start: the 15 as they are; after: with this week's transfers. {chips, weeks, play, forced: played below its bar rather
    // than lost}, or null without the chip list
    chipPlan({ start, after = start, pool, bank = 0, used = [], gw } = {}) {
      const m = L.store.modelInfo && L.store.modelInfo('combined'), c = m && m.chips, R = c && c.rules, r = planRules();
      if (!R || !Array.isArray(c.windows) || !start || !Number.isInteger(gw)) return null;
      const cash = L.isNum(bank) && bank > 0 ? bank : 0, bars = { freehit: R.free_hit, '3xc': R.triple_captain, bboost: R.bench_boost };
      const since = { wildcard: R.wildcard_from, bboost: R.bench_boost_from };
      const chips = ['wildcard', 'freehit', '3xc', 'bboost'].map((name) => {
        const mine = used.filter((u) => u && u.name === name && L.isNum(u.gw)), sets = c.windows.filter((w) => w && w.name === name).sort((a, b) => a.from - b.from);
        const i = sets.findIndex((w) => w.to >= gw && !mine.some((u) => u.gw >= w.from && u.gw <= w.to)), w = sets[i] || null;
        return { name, from: w && w.from, to: w && w.to, open: !!w && w.from <= gw, usedGw: mine.length ? Math.max(...mine.map((u) => u.gw)) : null,
          since: w && Math.max(num((since[name] || [])[i]), w.from), until: name === 'wildcard' && w ? num((R.wildcard_to || [])[i], w.to) : null, bar: bars[name] || null, best: null };
      });
      const at = Object.fromEntries(chips.map((x) => [x.name, x])), barAt = (x, g) => x.bar * (x.to - g < 4 ? 0.5 + 0.125 * (x.to - g) : 1);
      const afterFreeHit = (g) => used.some((u) => u && u.name === 'freehit' && u.gw === g - 1);      // never two gameweeks in a row
      const weeks = [], end = Math.max(...c.windows.map((w) => w.to));
      for (let k = 0; k < r.horizon && gw + k <= end; k++) {
        const g = gw + k, l = advice.lineup(after, k), w = { gw: g, captain: l.captain, bench: l.bench, '3xc': l.captain.w[k] || 0, bboost: L.sum(l.bench, (x) => x.w[k] || 0), freehit: null };
        if (at.freehit.to != null && g >= at.freehit.from && g <= at.freehit.to && !afterFreeHit(g)) {
          const s = searcher(pool, (v) => num(v[k]), (xs) => weekValue(xs, k, r.bench)).rebuild(start, cash);
          Object.assign(w, { freehit: weekValue(s.xs, k, 0) - weekValue(start, k, 0), team: s.xs });
        }
        weeks.push(w);
        for (const x of chips) if (x.bar && x.to != null && g >= x.since && g <= x.to && L.isNum(w[x.name]) && (!x.best || w[x.name] > x.best.value)) x.best = { gw: g, value: w[x.name], bar: barAt(x, g), week: w };
      }
      const open = chips.filter((x) => x.open), must = open.length > 0 && open.length > open[0].to - gw, w0 = weeks[0];
      const v = (n) => (at[n].open && L.isNum(w0[n]) ? w0[n] : -1), clears = (n) => v(n) > barAt(at[n], gw);
      const play = at.wildcard.open && gw >= at.wildcard.since ? 'wildcard'
        : v('freehit') >= 0 && (clears('freehit') || (must && v('freehit') >= Math.max(v('3xc'), v('bboost')))) ? 'freehit'
          : at['3xc'].open && (clears('3xc') || (must && v('3xc') >= v('bboost'))) ? '3xc'
            : at.bboost.open && gw >= at.bboost.since && (clears('bboost') || must) ? 'bboost' : null;
      return { chips, weeks, play, forced: !!play && play !== 'wildcard' && !clears(play) };
    },
    // the 15 a Wildcard would buy: the best squad over the six gameweeks for the money in the squad and the bank
    wildcardTeam({ start, pool, bank = 0 } = {}) {
      if (!start) return null;
      const r = planRules(), s = searcher(pool, (w) => sixTotal(w, r), (xs) => squadValue(xs, r)).rebuild(start, L.isNum(bank) && bank > 0 ? bank : 0);
      return Object.assign(s, { gain: squadValue(s.xs, r) - squadValue(start, r) });
    },
  });
  L.advice = advice;
})();

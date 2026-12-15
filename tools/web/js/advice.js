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
  L.advice = advice;
})();

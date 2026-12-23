/* This week: what to do before the deadline, from the combined score's next six gameweeks (L.advice). One headline that is
   the answer, four decisions with the figures behind them, the eleven on the pitch, and the squad's next six gameweeks.
   views/squad.js draws it when the data has all that (ready()); with other rules or a past gameweek it draws its own page.
   Imported squads are other people's teams: their names only go into text nodes, and nothing calls them yours. */
(function () {
  'use strict';
  const L = window.Ladder;
  const { h, icon, fmt, ui } = L;
  const POS = ['GKP', 'DEF', 'MID', 'FWD'];
  const state = { key: null, ft: 1, bank: 0, sell: {}, edited: false, show: 'plan', open: {}, sums: null };
  let host = null, busy = null, clock = null;
  const waiting = [];                        // what else to repaint once the transfer search is done (a player's card)

  const name = (x) => ui.nameOf(x.p);
  const names = (xs) => fmt.list(xs.map(name));
  const at = (x, w = 0) => x.w[w] || 0;
  const gain = (v) => fmt.signed(Math.round(v * 10) / 10);
  const chipName = (n) => L.squads.CHIP_NAME[n] || n;
  const link = (p, cls) => h('a' + (cls || ''), { href: '#/player/' + p.id }, ui.nameOf(p));
  const wide = () => (window.innerWidth || 1024) > 1080;
  // "away to Newcastle", "at home to Hull and away to Leeds"
  const against = (ms) => fmt.list(ms.map((m) => { const k = /^(\S+) \((\w)\)$/.exec(m); return k ? (k[2] === 'H' ? 'at home to ' : 'away to ') + L.clubName(k[1]) : m; }));
  const oppOf = (x, w = 0) => { const k = Array.isArray(x.p.xp_weeks) ? x.p.xp_weeks[w] : null; return k && Array.isArray(k.matches) ? k.matches : []; };

  function ready(team) {
    const S = L.store;
    if (!S.isCombined() || !S.isLive() || S.isPast() || S.decisionGw() == null || !L.isNum(team.bank)) return false;
    const xs = L.advice.planSquad(team.rows, S.players);
    return !!xs && xs.some((x) => x.w.length);
  }

  // ------------------------------------------------------------------ the figures
  // What the plan starts from: free transfers and bank as FPL has them, and what FPL pays for each player when his buying
  // price is known (else today's price). All three can be changed on the page until newer data arrives.
  function reset(team) {
    const S = L.store, key = [team.kind, team.id, S.meta.fetched_at, S.decisionGw(), team.bank, ...team.rows.map((r) => r.id)].join('|');
    if (state.key === key) return;
    Object.assign(state, { key, ft: L.isNum(team.free_transfers) ? Math.max(0, Math.min(5, team.free_transfers)) : 1, bank: team.bank, edited: false, show: 'plan', sums: null,
      sell: Object.fromEntries(team.rows.filter((r) => L.isNum(r.sell_price)).map((r) => [r.id, r.sell_price])) });
  }
  const sumsKey = () => [state.key, state.ft, state.bank, JSON.stringify(state.sell)].join('|');

  // The line-up is known at once; the transfer search and then the chips follow, each after a repaint.
  function sums(team) {
    const S = L.store, key = sumsKey();
    if (state.sums && state.sums.key === key) return state.sums;
    const squad = L.advice.planSquad(team.rows, S.players, state.sell), s = { key, squad, res: null, chips: null, chipsDone: false };
    state.sums = s;
    clearTimeout(busy);
    const live = () => state.sums === s && host && host.isConnected;
    busy = setTimeout(() => {
      if (state.sums !== s) return;
      s.res = L.advice.planSix({ squadRows: team.rows, pool: S.players, bank: state.bank, freeTransfers: state.ft, maxTransfers: Math.min(3, state.ft + 1), sellPrices: state.sell });
      if (live()) paint();
      for (const f of waiting.splice(0)) f();
      busy = setTimeout(() => {
        if (state.sums !== s) return;
        const q = { start: squad, pool: S.players, bank: state.bank }, plan = L.advice.chipPlan({ ...q, after: s.res ? s.res.after : squad, used: team.chips, gw: S.decisionGw() });
        const buys = plan && (plan.play === 'wildcard' ? L.advice.wildcardTeam(q).xs : plan.play === 'freehit' ? plan.weeks[0].team : null);
        Object.assign(s, { chips: plan, chipsDone: true, buys });
        if (live()) paint();
      }, 0);
    }, 0);
    return s;
  }

  // The eleven to play: with this week's transfers, or the team a Free Hit or Wildcard would buy.
  function lineupOf(team, s) {
    const had = new Set(team.rows.map((r) => r.id)), picks = team.rows.some((r) => typeof r.on_bench === 'boolean');
    const xs = s.buys || (s.res ? s.res.after : s.squad), l = L.advice.lineup(xs), started = new Set(team.rows.filter((r) => !r.on_bench).map((r) => r.id));
    const fresh = l.xi.filter((x) => !had.has(x.p.id)), on = new Set(l.xi.map((x) => x.p.id));
    const total = (xi, cap) => L.sum(xi, (x) => at(x)) + (cap ? at(cap) : 0);
    // last week's eleven and captain, played again
    const last = picks ? s.squad.filter((x) => started.has(x.p.id)) : null, lastCap = picks ? (team.rows.find((r) => r.is_captain) || {}).id : null;
    return Object.assign(l, { fresh, up: picks ? l.xi.filter((x) => had.has(x.p.id) && !started.has(x.p.id)) : [], down: picks ? s.squad.filter((x) => started.has(x.p.id) && !on.has(x.p.id) && xs.some((y) => y.p.id === x.p.id)) : [],
      points: total(l.xi, l.captain), before: last && last.length === 11 ? total(last, last.find((x) => x.p.id === lastCap)) : null, lastCap,
      shape: POS.slice(1).map((k) => l.xi.filter((x) => x.pos === k).length).join('-') });
  }

  // ------------------------------------------------------------------ words
  const swapWords = (moves) => fmt.list(moves.map((m) => ui.nameOf(m.out) + ' for ' + ui.nameOf(m.incoming)));
  function headline(s, l) {
    const r = s.res, chip = s.chips && s.chips.play, parts = [];
    if (chip === 'wildcard' || chip === 'freehit') parts.push('play your ' + chipName(chip));
    else if (r && r.action) parts.push((r.action.moves.length > 2 ? 'make ' + r.action.moves.length + ' transfers' : 'swap ' + swapWords(r.action.moves)) + (r.action.hit ? ' for a −4 hit' : ''));
    else if (r) parts.push(r.freeTransfers > 0 && r.freeTransfers < r.rules.maxSaved ? 'save your transfer' : 'keep your squad');
    if (chip === '3xc') parts.push('triple-captain ' + name(l.captain)); else parts.push('captain ' + name(l.captain));
    if (chip === 'bboost') parts.push('play your Bench Boost');
    else if (l.up.length && !s.buys) parts.push(l.up.length > 3 ? 'change ' + l.up.length + ' starters' : 'start ' + names(l.up));
    const t = parts.length > 1 ? parts.slice(0, -1).join(', ') + ' and ' + parts[parts.length - 1] : parts[0];
    return t.charAt(0).toUpperCase() + t.slice(1) + '.';
  }
  function deadline() {
    const t = Date.parse((L.store.meta.schedule || {}).next_deadline || '');
    if (!isFinite(t)) return null;
    const d = new Date(t), left = t - Date.now(), n = (ms) => Math.floor(left / ms);
    const day = d.toLocaleDateString('en-GB', { weekday: 'long' }) + ' ' + d.getDate() + ' ' + d.toLocaleString('en-GB', { month: 'long' }) + ' at ' + String(d.getHours()).padStart(2, '0') + ':' + String(d.getMinutes()).padStart(2, '0');
    if (left <= 0) return { day, left: 'passed', over: true };
    return { day, left: left < 36e5 ? fmt.plural(Math.max(1, n(6e4)), 'minute') + ' left' : left < 1728e5 ? fmt.plural(n(36e5), 'hour') + ' left' : fmt.plural(n(864e5), 'day') + ' left', soon: left < 864e5 };
  }

  // ------------------------------------------------------------------ pieces
  // A bar against what it has to reach: the tick is the bar to clear, drawn on the scale all bars of the list share.
  function gauge(value, bar, max, opts = {}) {
    const w = (v) => Math.max(0, Math.min(100, 100 * v / max)) + '%', over = bar != null && value > bar + 1e-9;
    return h('span.gauge' + (over ? '.is-over' : ''), { 'aria-hidden': 'true', title: opts.title || null }, h('i', { style: { width: w(value) } }), bar != null ? h('u', { style: { left: w(bar) } }) : null);
  }
  function decision(id, label, answer, why, extra, more) {
    const open = state.open[id] != null ? state.open[id] : id === 'transfer' && wide();
    return h('details.dec', { id: 'dec-' + id, open, on: { toggle: (ev) => { state.open[id] = ev.currentTarget.open; } } },
      h('summary', h('span.dec-k', label), h('span.dec-body', h('b.dec-a', answer), why ? h('span.dec-why', why) : null, extra || null), icon('chev', 'dec-chev')),
      h('div.dec-more', more));
  }
  const thinking = (label, id, text) => h('div.dec.is-busy', { id: 'dec-' + id }, h('div.dec-row', h('span.dec-k', label), h('span.dec-body', h('b.dec-a', 'Working it out…'), h('span.dec-why', text))));

  // ---- 1. the transfer
  function transfer(team, s) {
    const r = s.res, mine = team.kind === 'mine';
    if (!r) return thinking('Transfer', 'transfer', 'Trying every swap the budget allows.');
    const a = r.action, best = r.plans.find((p) => p.moves.length === 1) || null, six = 'over the next six gameweeks', ft = r.freeTransfers;
    const free = s.chips && (s.chips.play === 'wildcard' || s.chips.play === 'freehit');
    let answer, why;
    if (free) { answer = 'None, with the ' + chipName(s.chips.play); why = 'The chip changes the squad by itself. Saved transfers are kept.'; }
    else if (a) {
      answer = a.moves.length > 1 ? 'Make ' + a.moves.length + (a.hit ? ', for a −4 hit' : '') : 'Swap ' + swapWords(a.moves) + (a.hit ? ', for a −4 hit' : '');
      why = (a.moves.length > 1 ? swapWords(a.moves) + ': ' : '') + gain(a.gain) + ' points ' + six + '. ' + (a.bar ? 'It needed more than ' + a.bar + '.' : 'With five saved, the next one would be lost, so any gain will do.');
    } else {
      answer = ft === 0 ? 'None: no free one left' : ft >= r.rules.maxSaved ? 'Nothing improves the team' : ft === 1 ? 'Save it' : 'Save them';
      why = best && best.gain > 0.05 ? 'The best swap, ' + swapWords(best.moves) + ', adds ' + fmt.num(best.gain) + ' points ' + six + '. ' + (ft === 0 ? 'A −4 hit has to add more than ' : 'A transfer should add more than ') + (ft === 0 ? r.rules.hitGain : best.bar) + '.'
        : 'No player ' + (mine ? 'you' : 'this team') + ' can afford is expected to add anything ' + six + '.';
    }
    const single = ft === 0 ? r.rules.hitGain : ft >= r.rules.maxSaved ? 0 : r.rules.minGain;
    const list = r.swaps.slice(0, 5), max = Math.max(single * 1.6, ...list.map((g) => g[0].gain * 1.05), 1);
    const two = r.plans.find((p) => p.moves.length === 2);
    const pairNote = two && !(a && a.moves.length === 2) && two.gain > 0.05 ? h('p.dec-note', 'The best two together, ' + swapWords(two.moves) + ', add ' + fmt.num(two.gain) + '. ' + (two.hit ? 'The second costs 4 points, so they need more than ' : 'They need more than ') + two.bar + '.') : null;
    // a Sell label says better players exist at his price; the plan asks whether one swap is worth a transfer
    const out = new Set(a ? a.moves.map((m) => m.out.id) : []), sells = s.squad.map((x) => L.store.byId.get(x.p.id)).filter((p) => p && p.lab.key === 'Sell' && !out.has(p.id) && !p.avail);
    const bestOf = (p) => { const g = r.swaps.find((q) => q[0].moves[0].out.id === p.id); return g ? g[0].gain : 0; };
    const sellNote = sells.length && !free ? h('p.dec-note#week-sells', fmt.list(sells.map((p) => p.player)) + (sells.length > 1 ? ' are' : ' is') + ' marked Sell on the Players page: out of form, with better players at the price. The best swap'
      + (sells.length > 1 ? 's for them add ' : ' for him adds ') + fmt.list(sells.map((p) => fmt.num(bestOf(p)))) + ', so ' + (sells.length > 1 ? 'they stay' : 'he stays') + ' for now.') : null;
    const more = [list.length ? h('div.swaps', h('p.dec-lead', 'What each swap adds ' + six, single ? h('span.gauge-key', 'worth it from ' + single) : null),
      h('ol.swap-list', list.map((g) => h('li', { dataset: { out: String(g[0].moves[0].out.id), in: String(g[0].moves[0].incoming.id), gain: g[0].gain.toFixed(2) } },
        h('span.swap-names', link(g[0].moves[0].out, '.swap-out'), icon('arrow'), h('span.sr-only', ' out, in '), link(g[0].moves[0].incoming, '.swap-in'), h('small', fmt.price(g[0].moves[0].incoming.price))),
        gauge(g[0].gain, single, max), h('b.swap-gain', gain(g[0].gain)))))) : null, pairNote, sellNote, settings(team)];
    return decision('transfer', 'Transfer', answer, why, null, more);
  }
  // free transfers, the bank and the selling prices: from FPL, open to change
  function settings(team) {
    const known = team.rows.every((r) => L.isNum(r.sell_price)), set = (fn) => (ev) => { fn(ev.target); state.edited = true; paint(); };
    const price = (r) => { const p = L.store.byId.get(r.id); return L.isNum(state.sell[r.id]) ? state.sell[r.id] : p && L.isNum(p.price) ? p.price : r.price; };
    const num = (el, max) => (Number.isFinite(el.valueAsNumber) ? Math.max(0, Math.min(max, Math.round(el.valueAsNumber * 10) / 10)) : null);
    return h('div.dec-set', h('div.set-row',
      h('label', 'Free transfers', h('select.select#week-ft', { on: { change: set((el) => { state.ft = Number(el.value); }) } }, [0, 1, 2, 3, 4, 5].map((n) => h('option', { value: String(n), selected: n === state.ft }, String(n))))),
      h('label', 'In the bank, £m', h('input.input#week-bank', { type: 'number', min: '0', step: '0.1', inputmode: 'decimal', value: String(state.bank), on: { change: set((el) => { const v = num(el, 100); if (v != null) state.bank = v; }) } }))),
    h('details.set-sell', { open: !!state.open.sell, on: { toggle: (ev) => { state.open.sell = ev.currentTarget.open; ev.stopPropagation(); } } }, h('summary', 'Selling prices'),
      h('p.dec-note', known ? 'What FPL pays for each player: his price when you bought him plus half of the rise since.' : 'Today’s prices. FPL pays a little less for a player who has risen since he was bought.'),
      h('div.sell-grid', team.rows.map((r) => { const p = L.store.byId.get(r.id);
        return h('label', p ? p.player : r.player || 'Player ' + r.id, h('input.input', { type: 'number', min: '3', step: '0.1', inputmode: 'decimal', value: price(r).toFixed(1), dataset: { sell: String(r.id) }, 'aria-label': 'Selling price of ' + (p ? p.player : r.player || r.id) + ', £m',
          on: { change: set((el) => { const v = num(el, 30); if (v) state.sell[r.id] = v; }) } })); }))),
    state.edited ? h('button.btn.btn-sm#week-reset', { type: 'button', on: { click: () => { state.key = null; reset(L.store.activeTeam()); paint(); } } }, 'Back to FPL’s figures') : null);
  }

  // ---- 2. the captain
  function captain(s, l) {
    const five = l.xi.filter((x) => x.pos !== 'GKP').sort((a, b) => at(b) - at(a)).slice(0, 5), c = l.captain, v = l.vice, max = Math.max(...five.map((x) => at(x)), 1);
    const lead = at(c) - at(v), triple = s.chips && s.chips.play === '3xc', was = l.lastCap != null && l.lastCap !== c.p.id ? s.squad.find((x) => x.p.id === l.lastCap) : null;
    return decision('captain', 'Captain', name(c) + (triple ? ', three times' : ''), fmt.num(at(c)) + ' points expected' + (oppOf(c).length ? ', ' + against(oppOf(c)) : '') + '. '
      + name(v) + (was && was.p.id === v.p.id ? ', captain last week,' : '') + (lead < 0.35 ? ' is as good a choice with ' : ' is next with ') + fmt.num(at(v)) + '.'
      + (was && was.p.id !== v.p.id ? ' ' + name(was) + ', captain last week, has ' + fmt.num(at(was)) + '.' : ''), null,
    h('ol.pick-list', five.map((x) => h('li', { dataset: { id: String(x.p.id) } }, link(x.p, '.pick-name'), h('span.pick-opp', oppOf(x).join(', ') || 'No match'), gauge(at(x), null, max), h('b', fmt.num(at(x)))))));
  }

  // ---- 3. the line-up
  function lineupRow(team, s, l) {
    const n = l.up.length + l.fresh.length, more = L.sum(l.up, (x) => at(x)) - L.sum(l.down, (x) => at(x));
    const answer = s.buys ? 'A new eleven' : !n ? 'Keep the same eleven' : l.up.length ? (l.up.length > 3 ? 'Change ' + l.up.length + ' starters' : 'Start ' + names(l.up)) : 'Start ' + names(l.fresh);
    const why = s.buys ? 'The chip buys it for ' + (s.chips.play === 'freehit' ? 'this gameweek only.' : 'the weeks ahead.')
      : l.up.length && l.up.length === l.down.length ? 'In for ' + names(l.down) + (more >= 0.05 ? ', for ' + fmt.num(more) + (more >= 0.95 && more < 1.05 ? ' point' : ' points') + ' more.' : '.')
        : l.down.length ? 'Bench ' + names(l.down) + '.' : 'Nobody on the bench is expected to score more.';
    const order = l.bench.filter((x) => x.pos !== 'GKP'), gk = l.bench.find((x) => x.pos === 'GKP');
    return decision('lineup', 'Line-up', answer, why, null, [h('p.dec-lead', 'The bench, in order'),
      h('ol.pick-list.is-plain', order.map((x) => h('li', { dataset: { id: String(x.p.id) } }, link(x.p, '.pick-name'), h('span.pick-opp', oppOf(x).join(', ') || 'No match'), h('b', fmt.num(at(x)))))),
      gk ? h('p.dec-note', 'Second keeper: ' + name(gk) + ', ' + fmt.num(at(gk)) + '.') : null, h('p.dec-note', 'Formation ' + l.shape + '. If a starter does not play, the first on the bench who fits comes on.')]);
  }

  // ---- 4. the chip (L.advice.chipPlan)
  function chip(team, s) {
    const S = L.store, plan = s.chips, gw = S.decisionGw(), mine = team.kind === 'mine';
    if (!plan && s.chipsDone) return null;
    if (!plan) return thinking('Chip', 'chip', 'Weighing each chip over the next six gameweeks.');
    const w0 = plan.weeks[0], open = plan.chips.filter((x) => x.open), later = plan.chips.filter((x) => x.from > gw).map((x) => x.from), rule = S.modelInfo('combined').chips, rp = rule.replay;
    const wc = plan.chips[0], bar = (v) => fmt.num(v, Number.isInteger(v) ? 0 : 1);
    const reason = {
      wildcard: () => (gw > wc.until ? 'Gameweeks ' + wc.since + ' to ' + wc.until + ' were its best time, so the sooner the better.' : 'Any gameweek up to ' + wc.until + ' will do.') + ' Make no other transfer: saved ones are kept.',
      freehit: () => 'The best 15 for this gameweek alone are expected to beat this squad by ' + fmt.num(w0.freehit) + ' points. The squad comes back next week.',
      '3xc': () => name(w0.captain) + ' is expected to score ' + fmt.num(w0['3xc']) + ', and the chip counts that once more.',
      bboost: () => 'The four on the bench are expected to score ' + fmt.num(w0.bboost) + '.',
    };
    // the open chip nearest to its bar, as the one line on why to wait
    const near = open.filter((x) => x.best && x.bar).sort((a, b) => b.best.value / b.best.bar - a.best.value / a.best.bar)[0];
    const why = plan.play ? reason[plan.play]() + (plan.forced ? ' There are as many chips left as gameweeks to play them in, so the best one goes now.' : '')
      : open.length ? (near ? 'The closest is the ' + chipName(near.name) + ' in Gameweek ' + near.best.gw + ': ' + fmt.num(near.best.value) + ' points expected, worth it from ' + bar(near.best.bar) + '.' : 'None of the open ones is worth it yet.')
        : later.length ? (mine ? 'You have' : 'This team has') + ' none open. The next set opens in Gameweek ' + Math.min(...later) + '.' : 'All of them have been played.';
    const four = (w) => w.bench.map((x) => name(x) + ' ' + fmt.num(x.w[w.gw - gw])).join(', ');
    const FROM = { freehit: (b) => 'Worth it when the best 15 for one gameweek beat this squad by more than ' + b + '.', '3xc': (b) => 'Worth it when the captain is expected to score more than ' + b + '.',
      bboost: (b, x) => 'Worth it ' + (x.since > x.from ? 'from Gameweek ' + x.since + ', ' : '') + 'when the bench is expected to score more than ' + b + '.' };
    const row = (x) => {
      const b = x.best, when = x.to == null ? 'played' + (x.usedGw ? ' in GW' + x.usedGw : '') : x.open ? 'open until GW' + x.to : 'opens in GW' + x.from;
      return h('li', { dataset: { chip: x.name, state: x.to == null ? 'used' : x.open ? 'open' : 'later', over: String(!!b && b.value > b.bar) } }, h('p.chip-head', h('b', chipName(x.name)), h('span', when)),
        x.to == null ? null : x.name === 'wildcard' ? h('p', 'Best around Gameweeks ' + x.since + ' to ' + x.until + ', near the double gameweeks.')
          : [b ? h('p.chip-sight', gauge(b.value, b.bar, b.bar * 1.25), h('span', 'Best in sight: ', h('b', fmt.num(b.value)), ' in Gameweek ' + b.gw + (x.name === '3xc' ? ' (' + name(b.week.captain) + ')' : x.name === 'bboost' ? ' (' + four(b.week) + ')' : '') + '.')) : null,
            h('p', FROM[x.name](bar(b ? b.bar : x.bar), x) + (b ? '' : ' Those gameweeks are not in sight yet.'))]);
    };
    const had = new Set(s.squad.map((x) => x.p.id));
    return decision('chip', 'Chip', plan.play ? 'Play the ' + chipName(plan.play) + (plan.play === '3xc' ? ' on ' + name(w0.captain) : '') : 'None this week', why, null,
      h('div#chip-plan', { dataset: { play: plan.play || 'none' } },
        s.buys ? h('p.chip-buys', plan.play === 'wildcard' ? 'It would buy: ' : 'For this gameweek: ', POS.flatMap((k) => s.buys.filter((x) => x.pos === k)).map((x, i) => [i ? ', ' : '', had.has(x.p.id) ? name(x) : h('b', name(x))]), '. New players in bold.') : null,
        h('ul.chip-list', plan.chips.map(row)),
        h('p.dec-note', 'Suggestions, not rules. Blank and double gameweeks count once FPL has announced them.' + (rp && rp.held_out ? ' In ' + rp.seasons.length + ' past seasons this way of playing them added ' + fmt.num(rp.held_out.mean, 0) + ' points from Gameweek ' + rp.gameweeks[0] + ' on (' + fmt.num(Math.min(...rp.held_out.by_season), 0) + ' to ' + fmt.num(Math.max(...rp.held_out.by_season), 0) + ').' : ''))));
  }

  // ------------------------------------------------------------------ the pitch
  function tile(x, o) {
    const p = L.store.byId.get(x.p.id) || x.p, ms = oppOf(x), avail = p.avail;
    const mark = o.cap ? h('span.pl-mark', { title: 'Captain' }, 'C') : o.vice ? h('span.pl-mark.is-vice', { title: 'Vice-captain' }, 'V') : null;
    const a = h('a.pl' + (o.tag ? '.is-new' : ''), { href: '#/player/' + p.id, dataset: { id: String(p.id), l: p.lab ? p.lab.id : 'n' },
      'aria-label': [p.player, o.cap ? 'captain' : o.vice ? 'vice-captain' : null, o.bench ? 'on the bench' : null, o.tag || null, ms.length ? ms.join(' and ') : 'no match', fmt.num(at(x)) + ' points expected', avail ? ui.availText(avail) : null].filter(Boolean).join(', ') },
    h('span.pl-kit', L.kit(p.team), mark, avail ? h('span.pl-alert', { title: ui.availText(avail) }, icon('alert')) : null, o.tag ? h('span.pl-tag', o.tag) : null),
    h('span.pl-plate', h('span.pl-name', p.player), h('span.pl-line', h('span.pl-opp', ms.length ? ms.join(', ') : 'No match'), h('b', fmt.num(at(x))))));
    a.addEventListener('click', () => L.nav.setList(o.order));
    return a;
  }
  function pitch(team, s, l) {
    const picks = team.rows.some((r) => typeof r.on_bench === 'boolean'), last = state.show === 'last' && picks;
    let xi = l.xi, bench = l.bench, cap = l.captain.p.id, vice = l.vice.p.id;
    if (last) {
      const by = new Map(s.squad.map((x) => [x.p.id, x]));
      xi = team.rows.filter((r) => !r.on_bench).map((r) => by.get(r.id)); bench = team.rows.filter((r) => r.on_bench).map((r) => by.get(r.id));
      cap = (team.rows.find((r) => r.is_captain) || {}).id; vice = (team.rows.find((r) => r.is_vice) || {}).id;
    }
    const order = xi.concat(bench).map((x) => x.p.id), up = new Set(l.up.map((x) => x.p.id)), fresh = new Set((s.buys ? s.buys.filter((x) => !team.rows.some((r) => r.id === x.p.id)) : l.fresh).map((x) => x.p.id));
    const t = (x, b) => tile(x, { order, cap: x.p.id === cap, vice: x.p.id === vice, bench: b, tag: last ? null : fresh.has(x.p.id) ? 'New' : up.has(x.p.id) && !s.buys ? 'In' : null });
    const btn = (id, text) => h('button', { type: 'button', 'aria-pressed': String(state.show === id), dataset: { show: id }, on: { click: () => { state.show = id; paint(); } } }, text);
    const total = last ? l.before : l.points;
    return h('section.week-pitch', { 'aria-label': last ? 'Last week’s line-up' : 'The line-up for this week' },
      h('div.pitch-top', picks ? h('div.seg', { role: 'group', 'aria-label': 'Line-up to show' }, btn('plan', 'This week'), btn('last', 'As last week')) : null,
        L.isNum(total) ? h('p.pitch-sum', h('b#week-points', fmt.num(total)), ' points expected' + (last ? ' with the same eleven and captain' : '')) : null),
      h('div.grass', { id: 'pitch' }, L.pitchLines(), POS.map((k) => h('div.pl-row', xi.filter((x) => x.pos === k).map((x) => t(x, false))))),
      h('div.dugout', h('h3', 'Bench'), h('div.pl-row', bench.map((x) => t(x, true)))));
  }

  // ------------------------------------------------------------------ the next six gameweeks
  // Every player's match and expected points, week by week. Shaded = in the best eleven of that week.
  function sixWeeks(team, s) {
    const S = L.store, xs = s.res ? s.res.after : s.squad, n = Math.max(...xs.map((x) => x.w.length)), r = L.advice.planRules(), k = Math.min(n, r.horizon);
    if (!k) return null;
    const gw0 = S.decisionGw(), weeks = Array.from({ length: k }, (_, w) => L.advice.lineup(xs, w)), on = weeks.map((l) => new Set(l.xi.map((x) => x.p.id)));
    const had = new Set(team.rows.map((x) => x.id)), sum = (x) => L.sum(x.w.slice(0, k), (v) => v);
    const v = (p) => Math.max(0, Math.min(1, (p - 3) / 4)).toFixed(2);
    const cell = (x, w) => { const ms = oppOf(x, w), start = on[w].has(x.p.id), c = weeks[w].captain.p.id === x.p.id;
      return h('td', { class: [start ? 'is-on' : '', ms.length > 1 ? 'is-double' : '', ms.length ? '' : 'is-blank'].join(' ').trim() || null, style: start ? { '--v': v(at(x, w)) } : null, dataset: { gw: String(gw0 + w), on: start ? '1' : '0' },
        title: x.p.player + ', Gameweek ' + (gw0 + w) + ': ' + (ms.length ? ms.join(' and ') : 'no match') + ', ' + fmt.num(at(x, w)) + ' points expected' + (c ? ', captain' : start ? '' : ', on the bench') },
      h('b', ms.length ? fmt.num(at(x, w)) : fmt.dash, c ? h('span.six-c', 'C') : null), h('small', ms.length ? ms.map((m) => m.replace(/ \((\w)\)/, ' $1')).join(', ') : 'none')); };
    const rows = POS.flatMap((q) => xs.filter((x) => x.pos === q).sort((a, b) => sum(b) - sum(a))), order = rows.map((x) => x.p.id);
    const labs = S.LABELS.filter((q) => xs.some((x) => (S.byId.get(x.p.id) || {}).labelKey === q.key));
    return h('section.six', { 'aria-labelledby': 'six-title' }, h('div.sec-head', h('h2#six-title', 'The next ' + (k === 6 ? 'six' : k) + ' gameweeks'),
      h('p', 'Expected points for each match. Shaded players make the best eleven that week, brighter for more points; C is the captain.')),
    h('div.six-wrap', h('table.six-table', h('caption.sr-only', 'Expected points of each player in the next ' + k + ' gameweeks'),
      h('thead', h('tr', h('th', { scope: 'col' }, 'Player'), weeks.map((_, w) => h('th', { scope: 'col' }, h('span.six-gw', 'GW'), String(gw0 + w))), h('th.six-sum', { scope: 'col' }, 'Total'))),
      POS.map((q) => h('tbody', rows.filter((x) => x.pos === q).map((x) => { const p = S.byId.get(x.p.id) || x.p;
        return h('tr', { dataset: { id: String(p.id) } }, h('th', { scope: 'row' }, h('a', { href: '#/player/' + p.id, on: { click: () => L.nav.setList(order) } }, h('span.six-name', p.player), h('span.six-meta', p.lab ? ui.badge(p.lab, { short: true }) : null, p.team, had.has(p.id) ? null : h('em', 'new'), p.avail ? h('span.six-alert', { title: ui.availText(p.avail) }, icon('alert')) : null))),
          weeks.map((_, w) => cell(x, w)), h('td.six-sum', h('b', fmt.num(sum(x)))));
      }))),
      h('tfoot', h('tr', h('th', { scope: 'row' }, 'Best eleven', h('small', 'captain twice')), weeks.map((l, w) => h('td', h('b', fmt.num(L.sum(l.xi, (x) => at(x, w)) + at(l.captain, w), 0)))), h('td.six-sum'))))),
    h('p.six-labels', h('span', 'Labels from ', h('a', { href: '#/ladder' }, 'Players'), ':'), labs.map((q) => h('span', ui.badge(q, { short: true }), ' ' + (q.lane === 'none' ? (q.key === 'N' ? 'nothing to act on' : 'hardly plays') : q.name.toLowerCase())))));
  }

  // ------------------------------------------------------------------ the page
  function paint() {
    if (!host) return;
    const S = L.store, team = S.activeTeam();
    if (!ready(team)) return;
    reset(team);
    const s = sums(team), l = lineupOf(team, s), d = deadline(), mine = team.kind === 'mine', gw = S.decisionGw(), done = !!s.res && s.chipsDone;
    const active = document.activeElement && host.contains(document.activeElement) ? document.activeElement.id : null;
    const better = L.isNum(l.before) ? l.points - l.before : null;
    L.clear(host).append(
      h('header.week-head',
        h('p.week-when', h('b', 'Gameweek ' + gw), d ? h('span', d.over ? 'The deadline has passed. Update the data for the next one.' : 'Deadline ' + d.day) : null, d && !d.over ? h('span.week-left' + (d.soon ? '.is-soon' : ''), { id: 'week-left' }, d.left) : null),
        h('h2.week-line#week-headline', { dataset: { ready: String(done) } }, headline(s, l)),
        h('p.week-sum', (mine ? 'Your' : 'Their') + ' best line-up is expected to score ', h('b', fmt.num(l.points)), ' points' + (better != null && better >= 0.1 ? ', ' + fmt.num(better) + ' more than last week’s eleven and captain would.' : '.')), ui.dataNotes(), ui.eliteHeadline('squad-elite')),
      h('div.week-main', h('section.decs', { 'aria-label': 'What to do before the deadline' }, transfer(team, s), captain(s, l), lineupRow(team, s, l), chip(team, s)), pitch(team, s, l)),
      sixWeeks(team, s) || document.createComment(''),
      h('p.week-note', 'The app sees ' + (mine ? 'your' : 'the') + ' squad as it was at the last deadline. Transfers made since then are not in it yet. ', h('a', { href: '#/evidence' }, 'How these points are worked out')));
    if (active) { const el = document.getElementById(active); if (el) el.focus({ preventScroll: true }); }
  }
  function render(root) {
    host = h('div.week');
    root.append(host);
    paint();
    clearInterval(clock);
    clock = setInterval(() => {                   // the time left keeps counting while the page is open
      const el = host && host.isConnected ? document.getElementById('week-left') : null, d = el && deadline();
      if (!host || !host.isConnected) { clearInterval(clock); return; }
      if (d && !d.over) { el.textContent = d.left; el.classList.toggle('is-soon', !!d.soon); } else if (d) paint();
    }, 30000);
    if (clock && clock.unref) clock.unref();
  }

  // What the plan makes of one player, for his card: {head, text}, or null without a plan. again: called once the transfer
  // search is done, when it was still running.
  function about(p, again) {
    const S = L.store, team = S.activeTeam();
    if (!ready(team)) return null;
    reset(team);
    const s = sums(team), r = s.res, l = lineupOf(team, s), mine = team.kind === 'mine', six = ' points over the next six gameweeks';
    const own = s.squad.find((x) => x.p.id === p.id), head = !own ? (mine ? 'Not in your team' : 'Not in this team') : l.captain.p.id === p.id ? 'Captain this week' : l.xi.some((x) => x.p.id === p.id) ? 'Starts this week' : r && r.action && r.action.moves.some((m) => m.out.id === p.id) ? 'Goes out this week' : 'On the bench this week';
    if (!r) { if (again) waiting.push(again); return { head, text: 'Working out what a swap would do…', busy: true }; }
    const single = r.freeTransfers === 0 ? r.rules.hitGain : r.freeTransfers >= r.rules.maxSaved ? 0 : r.rules.minGain, bar = single ? ' A ' + (r.freeTransfers === 0 ? '−4 hit' : 'transfer') + ' should add more than ' + single + '.' : '';
    if (own) {
      const g = r.swaps.find((q) => q[0].moves[0].out.id === p.id), move = r.action && r.action.moves.find((m) => m.out.id === p.id);
      return { head, text: move ? 'The plan swaps him for ' + ui.nameOf(move.incoming) + '.' : g && g[0].gain > 0.05 ? 'The best swap for him, ' + ui.nameOf(g[0].moves[0].incoming) + ', adds ' + fmt.num(g[0].gain) + six + '.' + bar : 'No affordable swap for him adds anything ' + six.trim().replace('points ', '') + '.' };
    }
    const b = r.into.get(p.id), most = Math.max(...s.squad.filter((x) => x.pos === p.pos).map((x) => x.price)) + state.bank, club = s.squad.filter((x) => x.team === p.team).length;
    if (r.action && r.action.moves.some((m) => m.incoming.id === p.id)) return { head: mine ? 'Comes into your team this week' : 'Comes in this week', text: 'The plan brings him in for ' + ui.nameOf(r.action.moves.find((m) => m.incoming.id === p.id).out) + '.' };
    if (b && b.gain > 0.05) return { head, text: 'Bringing him in for ' + ui.nameOf(b.moves[0].out) + ' adds ' + fmt.num(b.gain) + six + '.' + bar };
    if (b) return { head, text: 'Bringing him in would not add points over the next six gameweeks.' };
    return { head, text: L.advice.unavailable(p) ? 'He is not expected to play.' : p.price > most + 1e-9 ? 'One swap cannot pay for him: he costs ' + fmt.price(Math.round((p.price - most) * 10) / 10) + ' too much.'
      : club >= 3 ? (mine ? 'You already have' : 'This team already has') + ' three players from ' + L.clubName(p.team) + '.' : 'Others in his position cost no more and are expected to score more.' };
  }

  L.week = { ready, render, about, state };
})();

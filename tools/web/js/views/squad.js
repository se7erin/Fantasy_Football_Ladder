/* Squad: the active squad (My team or an imported one) on a pitch coloured by label, what to do about it, the
   season so far, how it compares with My team, and the template it lacks. Imported squads are other people's
   teams: their names only go into text nodes, and no wording calls them "your squad". */
(function () {
  'use strict';
  const L = window.Ladder;
  const { h, icon, fmt, ui } = L;
  const C = () => L.charts;
  const state = { allTemplate: false, plannerOpen: false, plannerCalculated: false, plannerBank: null, plannerFT: 1, plannerMax: 3, plannerSales: {}, plannerKey: null };
  const POSITIONS = ['GKP', 'DEF', 'MID', 'FWD'];
  const SHIRT = 'M15 2 4.5 7.5 0 18l8 4 2.4-4.6V40h25.2V17.4L38 22l8-4-4.5-10.5L31 2c-1.6 3.6-4.6 5.6-8 5.6S16.6 5.6 15 2Z';

  const rowsOf = (team) => team.rows.map((t) => ({ t, p: L.store.byId.get(t.id) || null }));
  const labOf = (x) => (x.p ? x.p.lab : L.store.label('N'));
  const nameOf = (x) => (x.p ? x.p.player : String(x.t.player || 'Player ' + x.t.id));
  const noGames = () => (L.store.isPast() ? 'no games by then' : 'no games this season');

  // How starters, bench and captain are known: the manager's real picks (is_captain/is_vice/on_bench), the
  // expected-points model's suggestion (saved role), the live pick order, or not at all.
  function lineup(team, rows) {
    const S = L.store;
    if (rows.some((r) => typeof r.t.on_bench === 'boolean')) {
      return { mode: 'picks', starters: rows.filter((r) => !r.t.on_bench), bench: rows.filter((r) => r.t.on_bench), cap: (t) => !!t.is_captain, vice: (t) => !!t.is_vice };
    }
    if (rows.some((r) => r.t.role) && S.teamHas(team, 'role')) {
      return { mode: 'model', starters: rows.filter((r) => r.t.role !== 'Bench'), bench: rows.filter((r) => r.t.role === 'Bench'), cap: (t) => t.role === 'Captain', vice: () => false };
    }
    if (team.kind === 'mine' && S.sourceOf('myteam') === 'live' && rows.length === 15) {
      return { mode: 'order', starters: rows.slice(0, 11), bench: rows.slice(11), cap: () => false, vice: () => false };
    }
    return { mode: 'none', starters: rows, bench: [], cap: () => false, vice: () => false };
  }

  function shirt(x, team, lu, list) {
    const S = L.store, t = x.t, p = x.p, lab = labOf(x), name = nameOf(x);
    const xpOk = S.teamHas(team, 'xp_next') && L.isNum(t.xp_next);
    const cap = lu.cap(t), vice = lu.vice(t), bench = lu.bench.includes(x);
    const svg = document.createElementNS(L.SVGNS, 'svg');
    svg.setAttribute('viewBox', '0 0 46 42'); svg.setAttribute('aria-hidden', 'true');
    const path = document.createElementNS(L.SVGNS, 'path'); path.setAttribute('d', SHIRT); path.setAttribute('class', 'body'); svg.appendChild(path);
    const fx = p && p.fx ? p.fx.opp + (p.fx.venue ? ' ' + p.fx.venue : '') : (t.next ? String(t.next) : '');
    const a = h('a.shirt', { href: '#/player/' + t.id, dataset: { l: lab.id, id: String(t.id), known: p ? '1' : '0' },
      'aria-label': [name, p ? lab.sr : noGames(), cap ? 'captain' : null, vice ? 'vice-captain' : null, bench ? 'on the bench' : null, p && p.avail ? ui.availText(p.avail) : null].filter(Boolean).join(', ') },
    h('span.shirt-ico', svg, h('b', lab.letter), cap ? h('span.shirt-cap', { title: 'Captain' }, 'C') : vice ? h('span.shirt-cap.is-vice', { title: 'Vice-captain' }, 'V') : null,
      p && p.avail ? h('span.flag.flag-avail.shirt-flag', { title: ui.availText(p.avail) }, icon('alert')) : null),
    h('span.shirt-name', name),
    h('span.shirt-sub', h('span', p ? fx || fmt.dash : noGames()), xpOk ? h('span', fmt.num(t.xp_next) + ' xP next') : null,
      !xpOk && p && L.isNum(p.level) ? h('span.shirt-xp', { title: 'About ' + fmt.num(p.level) + ' expected points over the next three gameweeks (approximate)' }, 'xP ≈' + fmt.num(p.level)) : null,
      p && ui.coldTag(p) ? h('span.shirt-cold', ui.coldTag(p)) : null));
    if (p) a.addEventListener('click', () => L.nav.setList(list()));
    else a.addEventListener('click', (ev) => { ev.preventDefault(); L.app.toast(name + (S.isPast() ? ' had no games by then, so there is no player card for that gameweek.' : ' has no games this season, so there is no player card yet.')); });
    return a;
  }

  function pitchLines() {
    const lines = document.createElementNS(L.SVGNS, 'svg');
    lines.setAttribute('class', 'pitch-lines'); lines.setAttribute('viewBox', '0 0 100 100'); lines.setAttribute('preserveAspectRatio', 'none'); lines.setAttribute('aria-hidden', 'true');
    for (const [tag, attrs] of [['rect', { x: 3, y: 3, width: 94, height: 94 }], ['line', { x1: 3, y1: 50, x2: 97, y2: 50 }], ['ellipse', { cx: 50, cy: 50, rx: 11, ry: 8 }],
      ['rect', { x: 28, y: 3, width: 44, height: 13 }], ['rect', { x: 28, y: 84, width: 44, height: 13 }], ['rect', { x: 40, y: 3, width: 20, height: 5 }], ['rect', { x: 40, y: 92, width: 20, height: 5 }]]) {
      const el = document.createElementNS(L.SVGNS, tag);
      for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, v);
      el.setAttribute('fill', 'none'); el.setAttribute('stroke', 'currentColor'); el.setAttribute('stroke-width', '1.2'); el.setAttribute('vector-effect', 'non-scaling-stroke');
      lines.appendChild(el);
    }
    return lines;
  }

  function pitch(team, sq) {
    const S = L.store, rows = rowsOf(team), lu = lineup(team, rows);
    const order = () => lu.starters.concat(lu.bench).filter((x) => x.p).map((x) => x.t.id);
    const posOf = (x) => (x.p ? x.p.pos : x.t.pos);
    const posRows = S.POS.map((pos) => lu.starters.filter((x) => posOf(x) === pos)).filter((r) => r.length);
    const formation = lu.mode === 'none' ? null : S.POS.slice(1).map((pos) => lu.starters.filter((x) => posOf(x) === pos).length).join('-');
    const f = formation ? ' (' + formation + ')' : '';
    let cap;
    if (lu.mode === 'picks' && team.asOf != null) {
      const chip = team.past && team.past.squad && team.past.squad.chip;
      cap = (team.note ? team.note + ' ' : 'The squad as held in gameweek ' + team.asOf + '. ') + 'Starting eleven' + f + ', captain and bench are ' + (team.kind === 'mine' ? 'your own picks.' : (team.manager || 'the manager') + '’s own picks.')
        + (chip ? ' Chip that week: ' + (L.squads.CHIP_NAME[chip] || chip) + '.' : '');
    } else if (lu.mode === 'picks') {
      cap = team.kind === 'imported'
        ? (team.note ? team.note + ' ' : '') + 'Starting eleven' + f + ', captain and bench are ' + (team.manager || 'the manager') + '’s own picks' + (team.gw != null ? ' for gameweek ' + team.gw : '') + '.'
        : 'Your squad from your last gameweek played without a Free Hit. Starting eleven' + f + ', captain and bench are your own picks.';
    } else if (lu.mode === 'model') {
      cap = 'Your squad from your last gameweek played without a Free Hit. Starting eleven' + f + ', captain and xP (expected points) are the expected-points model’s suggestion' + (S.decisionGw() != null ? ' for gameweek ' + S.decisionGw() : '') + '.';
    } else if (lu.mode === 'order') {
      cap = 'Your squad from your last gameweek played without a Free Hit. Starting eleven' + f + ' and bench in your own pick order; the model’s suggested line-up, captain and expected points are not in live data.';
    } else {
      cap = 'Starters and bench are not in the data shown now, so all ' + rows.length + ' players are shown by position.';
    }
    const unknown = rows.filter((x) => !x.p).length;
    return h('section.card.pitch-card', { 'aria-labelledby': 'pitch-title' },
      h('div.card-head', h('div', h('h2.card-title#pitch-title', sq.pitch), h('p.card-sub#pitch-caption', cap + ' Shirts take the colour and letter of each label.' + (unknown ? ' ' + fmt.plural(unknown, 'player has', 'players have') + (S.isPast() ? ' no games by then' : ' no games this season') + ' and ' + (unknown === 1 ? 'shows' : 'show') + ' as N.' : ''))),
        team.kind === 'mine' ? ui.savedNote(['myteam']) : null),
      h('div.pitch', { id: 'pitch' }, pitchLines(), posRows.map((r) => h('div.pitch-row', r.map((x) => shirt(x, team, lu, order))))),
      lu.bench.length ? h('div.bench', h('p.eyebrow', 'Bench'), h('div.pitch-row', lu.bench.map((x) => shirt(x, team, lu, order)))) : null);
  }

  function mixBar(team, id) {
    const S = L.store, labs = rowsOf(team).map(labOf);
    const counts = S.LABELS.map((l) => ({ l, n: labs.filter((x) => x.key === l.key).length })).filter((c) => c.n);
    const words = counts.map((c) => c.n + ' ' + c.l.key);
    return h('div', { id }, h('div.mix', { role: 'img', 'aria-label': team.name + ' by label: ' + words.join(', ') },
      counts.map((c) => h('span', { dataset: { l: c.l.id, n: String(c.n) }, style: { flex: String(c.n) }, title: c.n + ' ' + (c.l.lane === 'none' ? c.l.key + ': ' + c.l.long : c.l.name) }, c.n + ' ' + c.l.letter))),
    h('p.card-sub', words.join(' · ')));
  }

  // "What to do": every player of the squad, weakest first (L.advice), with swap suggestions for the weakest three
  // and any further Sell or ruled-out player; the strongest end (Buy and Must have) stays collapsed at the bottom.
  function swapList(x, sw, bank, sq, byLevel) {
    const pos = x.p ? x.p.pos : x.t.pos;
    const over = (s) => (L.isNum(bank) && s.diff != null ? s.diff - bank : null);
    const posName = (L.store.POS_NAME[pos] || pos).toLowerCase() + 's';
    return h('div.todo-swaps',
      h('span.field-label', byLevel ? 'Highest expected points among ' + posName + ' not in this squad' : sq.alts(pos)),
      sw.list.length ? sw.list.map((s) => h('a.alt', { href: '#/player/' + s.p.id, dataset: { l: s.p.lab.id, id: String(s.p.id), gain: s.gain != null ? String(s.gain) : null } },
        ui.badge(s.p.lab, { short: true }), h('span.alt-name', s.p.player), h('span.alt-meta', s.p.team), byLevel ? ui.xp(s.p, { noRank: true }) : ui.pips(s.p.pips),
        byLevel && s.gain != null ? h('span.alt-gain', { title: 'His expected points over the next three minus those of the player going out: ' + fmt.signed(s.gain) + ' (approximate)' },
          s.gain >= 1 ? 'about +' + Math.round(s.gain) + ' expected' : 'under +1 expected') : null,
        h('span.alt-price', fmt.price(s.p.price) + (s.diff != null ? ' (' + fmt.priceDiff(s.diff) + ')' : '')),
        s.affordable == null ? null : h('span.alt-afford' + (s.affordable ? '' : '.is-over'), { dataset: { afford: s.affordable ? 'yes' : 'no' } },
          s.affordable ? icon('check') : icon('alert'), s.affordable ? 'in budget' : fmt.price(over(s)).replace(/^£/, '£') + ' over the bank'),
        ui.hind(s.p))) : h('p.todo-none', byLevel ? 'No ' + posName.replace(/s$/, '') + ' outside this squad is expected to score more.' : 'No labelled ' + pos + ' outside this squad fits.'),
      sw.filtered.length ? h('p.todo-club', fmt.plural(sw.filtered.length, 'player') + ' left out because this squad already has 3 from his club: '
        + sw.filtered.map((q) => q.player + ' (' + q.team + ')').join(', ') + '.') : null);
  }

  function whatToDo(team, sq) {
    const S = L.store, past = S.isPast(), gwNow = S.resultsGw();
    // by the level (expected points over the next three) when the live data has it, else by boxes and recent points
    const byLevel = L.advice.useLevel(rowsOf(team));
    const ranked = byLevel ? L.advice.rankByLevel(rowsOf(team)) : L.advice.rank(rowsOf(team));
    const flaggedIds = new Set(L.advice.flagged(ranked).map((x) => x.t.id));
    // the strongest end stays collapsed: the 7 highest levels (with the level) or Buy and Must have (without)
    const keepIds = new Set(byLevel ? ranked.filter((x) => !flaggedIds.has(x.t.id) && x.p).slice(-7).map((x) => x.t.id) : []);
    const isKeep = (x) => !flaggedIds.has(x.t.id) && x.p && (byLevel ? keepIds.has(x.t.id) : (x.p.lab.key === 'Buy' || x.p.lab.key === 'Must have'));
    const row = (x) => {
      const p = x.p, lab = labOf(x), flag = flaggedIds.has(x.t.id);
      const ctx = p ? L.advice.context(S.labelRows(p.id), gwNow) : null;
      const sw = flag ? (byLevel ? L.advice.swapsByLevel({ out: x, squadRows: team.rows, pool: S.players, bank: team.bank }) : L.advice.swaps({ out: x, squadRows: team.rows, pool: S.players, bank: team.bank })) : null;
      return h('li.todo' + (flag ? '.is-flag' : ''), { dataset: { id: String(x.t.id), rank: String(x.rank), l: lab.id } },
        h('div.todo-head',
          h('span.todo-rank', { 'aria-label': 'rank ' + x.rank }, String(x.rank)),
          ui.badge(lab, { short: true }), ui.holdSell(p) && ui.holdSell(p).byDefault ? h('span.badge-suffix', 'by default') : null,
          p ? h('a.todo-name', { href: '#/player/' + p.id }, p.player) : h('span.todo-name', nameOf(x)),
          h('span.todo-meta', [p ? p.team : x.t.team, p ? p.pos : x.t.pos, fmt.price(p ? p.price : x.t.price)].filter(Boolean).join(' · ')),
          x.ruledOut ? h('span.tag.tag-avail', icon('alert'), ui.availText(p.avail)) : null),
        h('div.todo-facts',
          byLevel ? ui.xp(p) : null,
          p && p.pips ? ui.pips(p.pips) : null,
          h('span.todo-boxes', { title: 'Boxes in each of his last three weeks' }, p && p.last3 ? 'boxes ' + p.last3 : noGames()),
          h('span', { title: 'Points a game over his last three games' }, fmt.num(p ? p.pts_3 : null) + ' pts a game'),
          p && p.fx ? ui.fx(p.fx) : null,
          ctx ? h('span.todo-ctx', ctx) : null,
          ui.holdSell(p) ? h('span.todo-gap', ui.holdSell(p).long) : null,
          ui.isColdPremium(p) ? h('span.todo-cold', ui.coldTag(p), ' On the list on price despite a cold run — ', h('a', { href: '#/player/' + p.id }, 'see why'), '.') : null,
          ui.hind(p, { long: true })),
        sw ? swapList(x, sw, team.bank, sq, byLevel) : null);
    };
    const shown = ranked.filter((x) => !isKeep(x)), keep = ranked.filter(isKeep);
    const pn = team.past ? team.past.points_next : null, tn = team.past ? team.past.transfers_next : null;
    const nameWithLabel = (id) => { const p = S.byId.get(id); return p ? p.player + ' (' + p.lab.key + ')' : 'player ' + id; };
    const hind = past ? h('div.hindsight#todo-hindsight', { role: 'note' }, h('p.eyebrow', icon('clock'), 'What happened next'),
      h('p', L.isNum(pn) ? (team.kind === 'mine' ? 'You' : 'They') + ' scored ' + fmt.plural(pn, 'point') + ' in GW' + S.decisionGw() + (S.provisionalGw(S.decisionGw()) ? ' (provisional)' : '') + '.' : 'The points for GW' + S.decisionGw() + ' do not count yet.'),
      tn && tn.chip === 'freehit'       // a Free Hit team lasts one week: not ordinary transfers
        ? h('p#todo-transfers', 'Free Hit in GW' + S.decisionGw() + ': a one-week team (in ', (tn.in || []).map(nameWithLabel).join(', ') || 'none', '; out ', (tn.out || []).map(nameWithLabel).join(', ') || 'none',
          '), not lasting transfers; the squad went back afterwards.')
        : tn && ((tn.in || []).length || (tn.out || []).length)
          ? h('p#todo-transfers', 'Transfers made for GW' + S.decisionGw() + ': in ', (tn.in || []).map(nameWithLabel).join(', ') || 'none', '; out ', (tn.out || []).map(nameWithLabel).join(', ') || 'none',
            L.isNum(tn.cost) && tn.cost > 0 ? '; cost ' + fmt.plural(tn.cost, 'point') : '', tn.chip ? ' (' + (L.squads.CHIP_NAME[tn.chip] || tn.chip) + ' that week)' : '', '.')
          : h('p#todo-transfers', tn ? 'No transfers made for GW' + S.decisionGw() + (tn.chip ? ' (' + (L.squads.CHIP_NAME[tn.chip] || tn.chip) + ' that week)' : '') + '.'
            : 'The transfers made for GW' + S.decisionGw() + ' are not known yet.')) : null;
    return h('section.card.card-pad#todo', { 'aria-labelledby': 'todo-title' },
      h('div.card-head', h('div', h('h2.card-title#todo-title', 'What to do'),
        h('p.card-sub', 'All ' + ranked.length + ', weakest first: ruled out or a major doubt, then ' + (byLevel ? 'the fewest expected points over the next three gameweeks. ' : 'fewest boxes over the last three weeks, then fewest points a game. ')
          + (S.decisionGw() != null ? 'Labels for gameweek ' + S.decisionGw() : 'Final labels of the season') + (past ? ', as they stood then' : '')
          + '. Prices are ' + (past ? 'those of that week' : 'current prices') + '; the game’s selling price can be a little lower. Individual swaps show the difference between two players. The starting XI gain can be smaller.'
          + (L.isNum(team.bank) ? ' In the bank: ' + fmt.price(team.bank) + '.' : '')))),
      h('p.todo-rule', icon('alert'), h('span', byLevel ? L.advice.ruleLevel() : L.advice.RULE, byLevel ? h('span.todo-hit', ' ' + L.advice.HIT) : null,
        !byLevel && L.live.enabled === false ? null : !byLevel ? h('span', ' Expected points are not in this data, so boxes and recent points rank the squad.') : null)),
      hind,
      shown.length ? h('ol.todo-list#todo-list', shown.map(row)) : ui.empty(sq.nothing, null),
      keep.length ? h('details.todo-keep#todo-keep', h('summary', byLevel ? 'Keep: the ' + keep.length + ' with the highest expected points' : 'Keep: ' + fmt.plural(keep.length, 'player') + ' on Buy or Must have'),
        h('ol.todo-list', keep.map(row))) : null);
  }

  function blendedPool(data) {
    const { meta, players } = L.store;
    if (!data || !Array.isArray(data.players) || !meta.fetched_at || !meta.season ||
        data.season !== meta.season || data.decision_gw !== meta.decision_gw ||
        data.fetched_at !== meta.fetched_at || data.provisional !== meta.results_provisional) return null;
    const forecasts = new Map(data.players.map(row => [row.id, row]));
    if (forecasts.size !== data.players.length) return null;
    // Both optimizations must be able to choose from exactly the same projected players.
    const pool = [];
    for (const p of players) {
      if (!L.isNum(p.level)) continue;
      const row = forecasts.get(p.id);
      if (!row || row.v5 !== p.level || !L.isNum(row.blend)) return null;
      pool.push({ ...p, level: Math.round(row.blend * 10) / 10, forecast: row });
    }
    return pool;
  }

  function modelComparison(results, comparison, refresh) {
    if (comparison.loading) return h('p.planner-caveat', { role: 'status' }, comparison.loading);
    if (!comparison.blend) return h('div.planner-unavailable',
      h('p', comparison.error || 'The rotation forecast is unavailable for this snapshot.'),
      h('button.btn.btn-sm', { type: 'button', on: { click: refresh } }, 'Update rotation forecast'));
    const models = [results, comparison.blend];
    const picks = models.map(result => result.plans.find(plan => plan.net > 0));
    const ids = (plan, side) => (plan?.moves || []).map(move => move[side].id).sort().join(',');
    const sameSales = ids(picks[0], 'out') === ids(picks[1], 'out');
    const sameBuys = ids(picks[0], 'incoming') === ids(picks[1], 'incoming');
    let verdict = 'The models recommend different transfers.';
    if (!picks[0] && !picks[1]) verdict = 'Both models favor rolling.';
    else if (!picks[0] || !picks[1]) verdict = 'The models disagree on whether to make a transfer.';
    else if (sameSales && sameBuys) verdict = 'Both models recommend the same transfers.';
    else if (sameSales) verdict = 'The models agree on who to sell but suggest different replacements.';
    else if (sameBuys) verdict = 'Same targets, different players to sell.';
    const percent = value => L.isNum(value) ? Math.round(value * 100) + '%' : '—';
    const cards = models.map((result, i) => {
      const plan = picks[i];
      return h('article.planner-model', { dataset: { model: i ? 'blend' : 'v5' } },
        h('h4', i ? 'Rotation blend' : 'Current model · v5'),
        h('strong', plan ? fmt.signed(plan.net) + ' pts after hits' : 'Roll the transfer'),
        plan ? h('ul', plan.moves.map(m => h('li', m.out.player + ' → ' + m.incoming.player))) : null,
        plan ? h('p', 'Bank after moves ', fmt.price(state.plannerBank - plan.cost), ' · Hit ', fmt.signed(-plan.hit, 0)) : null,
        h('details', h('summary', 'Starting XI and alternatives'),
          h('p', (plan ? plan.xi : result.baselineXI).map(p => p.player).join(', ')),
          result.plans.map(option => h('p', fmt.plural(option.moves.length, 'transfer'), ' · ',
            fmt.signed(option.net), ' pts · ', option.moves.map(m => m.out.player + ' → ' + m.incoming.player).join(', ')))));
    });
    return h('section.planner-comparison',
      h('h3.planner-verdict', verdict),
      h('p.planner-caveat', 'The blend gives equal weight to v5 and the experimental rotation model. Both use the same budget and hit costs.'),
      h('div.planner-models', cards),
      h('details.planner-risk', h('summary', 'Next-match probabilities for this squad and suggested buys'),
        h('p.planner-caveat', 'Based on past minutes and starts. Check injury news separately.'),
        h('table', h('thead', h('tr', ['Player', 'Starts', '60+ min'].map(label => h('th', label)))),
          h('tbody', comparison.risks.map(p => h('tr', h('td', p.player),
            h('td', percent(p.forecast.start_prob)), h('td', percent(p.forecast.play60_prob))))))));
  }

  // ---- the combined score's planner (L.advice.planSix): the verdict first, then what it compared
  const planCaveat = () => {
    const r = L.advice.planRules();
    return 'The best XI and captain of each of the next ' + r.horizon + ' gameweeks, each counting ' + Math.round(r.weight * 100) + '% of the one before. A transfer has to gain more than ' + r.minGain + ' points over that stretch, a −4 hit more than ' + r.hitGain
      + '; otherwise it is saved, up to ' + r.maxSaved + '. Chips have their own card. Decide close to the deadline: the week’s transfers and injury news sharpen the figures.';
  };
  const movesText = (moves) => moves.map((m) => m.out.player + ' → ' + m.incoming.player).join(', ');
  function lineupNote(xs, id = 'plan-lineup', title = null) {
    const S = L.store, gw = S.decisionGw();
    if (!xs || gw == null) return null;
    const l = L.advice.lineup(xs), pts = (x) => fmt.num(x.w[0] || 0);
    if (!l.captain) return null;
    return h('div.plan-lineup', { id }, h('p', h('b', (title || 'Gameweek ' + gw) + ': '), 'captain ', h('b', l.captain.p.player), ' (' + pts(l.captain) + ' expected), vice ' + l.vice.p.player + '.'),
      h('p', 'Bench, in order: ' + l.bench.map((x) => x.p.player + ' ' + pts(x)).join(', ') + '.'));
  }
  function sixResults(res) {
    const a = res.action, gain = (x) => fmt.signed(Math.round(x * 10) / 10), top = res.plans[0];
    const verdict = a ? (a.moves.length === 1 ? 'Make this transfer' : 'Make these ' + a.moves.length + ' transfers') + (a.hit ? ', for a −4 hit' : '')
      : res.freeTransfers >= res.rules.maxSaved ? 'Nothing improves your squad this week' : res.freeTransfers > 0 ? 'Save your transfer' : 'No transfer is worth a hit';
    return h('div.planner-results#six-results', { dataset: { action: a ? 'transfer' : 'save' } },
      h('h3.planner-verdict', verdict),
      h('p.planner-baseline', a ? movesText(a.moves) + ': ' + gain(a.gain) + ' points over the next ' + res.rules.horizon + ' gameweeks' + (a.hit ? ', before the hit' : '') + '.'
        : top ? 'The best single transfer, ' + movesText(top.moves) + ', gains ' + gain(top.gain) + ' over the next ' + res.rules.horizon + ' gameweeks; it needs more than ' + top.bar + '.' : 'No affordable player is expected to score more.'),
      a ? lineupNote(res.after, 'plan-after', 'With ' + (a.moves.length === 1 ? 'that transfer' : 'those transfers')) : null,
      res.plans.map((p) => h('article.planner-plan', { dataset: { transfers: String(p.moves.length), clears: String(p.clears) } },
        h('h3', fmt.plural(p.moves.length, 'transfer')),
        h('ul', p.moves.map((m) => h('li', m.out.player + ' → ' + m.incoming.player + ' (' + fmt.price(m.incoming.price) + ')'))),
        h('p', 'Gain ' + gain(p.gain) + ', needs more than ' + p.bar + (p.hit ? ' (includes a −' + p.hit + ' hit)' : '') + ' · ' + fmt.price(Math.max(0, p.cash)) + ' left in the bank'))));
  }

  // ---- chips: when to play each one (L.advice.chipPlan), counted with this week's transfers once they are calculated
  function chipCard(team) {
    const S = L.store, gw = S.decisionGw();
    if (!S.isCombined() || gw == null) return null;
    const res = state.plannerCalculated && state.plannerResults && state.plannerResults.after ? state.plannerResults : null, bank = L.isNum(state.plannerBank) ? state.plannerBank : 0;
    const key = [state.plannerKey, gw, bank, JSON.stringify(state.plannerSales), res && res.action ? movesText(res.action.moves) : ''].join('|');
    if (state.chipKey !== key) {
      const q = { start: res ? res.start : L.advice.planSquad(team.rows, S.players), pool: S.players, bank };
      const plan = L.advice.chipPlan({ ...q, after: res ? res.after : q.start, used: team.chips, gw });
      const buys = plan && (plan.play === 'wildcard' ? L.advice.wildcardTeam(q).xs : plan.play === 'freehit' ? plan.weeks[0].team : null);
      Object.assign(state, { chipKey: key, chipPlan: plan, chipBuys: buys && { xs: buys, had: new Set(q.start.map((x) => x.p.id)) } });
    }
    const plan = state.chipPlan, name = (n) => L.squads.CHIP_NAME[n] || n;
    if (!plan) return null;
    const w0 = plan.weeks[0], open = plan.chips.filter((x) => x.open), next = Math.min(...plan.chips.filter((x) => x.from > gw).map((x) => x.from)), rule = S.modelInfo('combined').chips, rp = rule.replay;
    const why = {
      wildcard: () => (gw > plan.chips[0].until ? 'Gameweeks ' + plan.chips[0].since + ' to ' + plan.chips[0].until + ' were its best time, so the sooner the better.' : 'Any gameweek up to ' + plan.chips[0].until + ' will do: past seasons do not say which is best.') + ' Make no other transfer: saved ones are kept.',
      freehit: () => 'The best 15 for this gameweek alone are expected to beat this squad by ' + fmt.num(w0.freehit) + ' points. Make no other transfer: the squad comes back next week and saved transfers are kept.',
      '3xc': () => w0.captain.p.player + ' is expected to score ' + fmt.num(w0['3xc']) + ', and the chip counts that once more.',
      bboost: () => 'The four on the bench are expected to score ' + fmt.num(w0.bboost) + '.',
    };
    const verdict = plan.play ? 'Suggestion for Gameweek ' + gw + ': the ' + name(plan.play) + (plan.play === '3xc' ? ' on ' + w0.captain.p.player : '') : 'No chip in Gameweek ' + gw;
    const reason = plan.play ? why[plan.play]() + (plan.forced ? ' There are as many chips left as gameweeks to play them in, so the best one goes now.' : '')
      : open.length ? (open.length === 1 ? 'The ' + name(open[0].name) + ' is not worth it yet.' : 'None of the ' + open.length + ' open chips is worth it yet.')
        : Number.isFinite(next) ? 'None is open now. The next set opens in Gameweek ' + next + '.' : 'All of them have been played.';
    const RULE = { freehit: () => 'When the best 15 for one gameweek are expected to beat this squad by more than ', '3xc': () => 'When the captain is expected to score more than ',
      bboost: (x) => (x.since > x.from ? 'From Gameweek ' + x.since + ' (the double gameweeks are clearer by then), when' : 'When') + ' the bench is expected to score more than ' };
    const four = (w) => w.bench.map((x) => x.p.player + ' ' + fmt.num(x.w[w.gw - gw])).join(', ');
    const bar = (v) => fmt.num(v, Number.isInteger(v) ? 0 : 1);
    const row = (x) => {
      const b = x.best, over = b && b.value > b.bar;
      const when = x.to == null ? 'played' + (x.usedGw ? ' in GW' + x.usedGw : '') : x.open ? 'open until GW' + x.to : 'opens in GW' + x.from;
      return h('li', { dataset: { chip: x.name, state: x.to == null ? 'used' : x.open ? 'open' : 'later', over: String(!!over) } }, h('p.chip-head', h('b', name(x.name)), h('span', when)),
        x.to == null ? null : h('p', x.name === 'wildcard' ? 'About Gameweeks ' + x.since + ' to ' + x.until + '. A rough guide: look at the announced double gameweeks too.' : RULE[x.name](x) + bar(b ? b.bar : x.bar) + '.',
          x.bar ? h('span.chip-sight', b ? ' Best in sight: ' + fmt.num(b.value) + ' in Gameweek ' + b.gw + (x.name === '3xc' ? ' (' + b.week.captain.p.player + ')' : x.name === 'bboost' ? ' (' + four(b.week) + ')' : '') + (over ? ', over the bar.' : '.') : ' Its gameweeks are not in sight yet.') : null));
    };
    const buys = plan.play && state.chipBuys;
    return h('section.card.card-pad#chip-plan', { 'aria-labelledby': 'chips-title', dataset: { play: plan.play || 'none' } },
      h('div.card-head', h('div', h('h2.card-title#chips-title', 'Chips'), h('p.card-sub', 'Suggestions, not rules, from the same six gameweeks. One a gameweek.'))),
      h('h3.planner-verdict', verdict), h('p.planner-baseline', reason),
      buys ? h('p.chip-buys', plan.play === 'wildcard' ? 'It would buy: ' : 'For this gameweek: ', POSITIONS.map((k) => buys.xs.filter((x) => x.pos === k)).flat().map((x, i) => [i ? ', ' : '', buys.had.has(x.p.id) ? x.p.player : h('b', x.p.player)]), '. New players in bold.') : null,
      h('ul.chip-list', plan.chips.map(row)),
      h('p.caption', 'Blank and double gameweeks count once FPL has announced them. The bars come down over the last four gameweeks of a set, so none is left unused.'
        + (rp && rp.held_out ? ' In Gameweeks ' + rp.gameweeks[0] + '–' + rp.gameweeks[1] + ' of ' + rp.seasons.length + ' past seasons, each played with settings found on the others, a plan like this added ' + fmt.num(rp.held_out.mean, 0) + ' points (' + fmt.num(Math.min(...rp.held_out.by_season), 0) + ' to ' + fmt.num(Math.max(...rp.held_out.by_season), 0) + ').' : '')));
  }

  // An opt-in exact-count transfer comparison, kept separate from the individual raw swap hints above.
  function transferPlanner(team) {
    const S = L.store;
    if (!S.isLive() || S.isPast() || team.rows.length !== 15 || !L.advice.useLevel(rowsOf(team))) return null;
    const six = S.isCombined(), key = [S.model, team.kind, team.id, S.meta.fetched_at, team.bank, ...team.rows.map(r => r.id)].join('|');
    if (state.plannerKey !== key) {
      Object.assign(state, { plannerKey: key, plannerOpen: false, plannerCalculated: false, plannerResults: null,
        plannerBank: team.bank, plannerFT: 1, plannerMax: 3, plannerSales: {} });
    }
    const results = state.plannerResults;
    const best = six ? null : results?.plans[0];
    const options = () => ({ squadRows: team.rows, bank: state.plannerBank,
      freeTransfers: state.plannerFT, maxTransfers: state.plannerMax, sellPrices: state.plannerSales });
    async function compare(refresh = false) {
      const pending = { loading: refresh ? 'Updating the rotation forecast locally…' : 'Checking the rotation forecast…' };
      state.comparison = pending;
      L.app.rerender();
      try {
        const response = await L.api('/api/rotation', refresh ? { method: 'POST', body: {}, timeout: 155000 } : {});
        if (state.comparison !== pending || state.plannerKey !== key) return;
        const pool = response.ok && blendedPool(response.data);
        if (pool) {
          pending.blend = L.advice.optimize({ ...options(), pool });
          const ids = new Set(team.rows.map(row => row.id));
          for (const result of [state.plannerResults, pending.blend]) {
            const pick = result?.plans.find(plan => plan.net > 0);
            for (const move of pick?.moves || []) ids.add(move.incoming.id);
          }
          pending.risks = pool.filter(p => ids.has(p.id)).sort((a, b) => a.forecast.start_prob - b.forecast.start_prob);
        }
        if (refresh && !pending.blend) pending.error = 'No matching forecast. Check the live refresh and the research environment.';
      } catch {
        pending.error = 'The rotation forecast is unavailable. Check the local helper.';
      }
      if (state.comparison !== pending || state.plannerKey !== key) return;
      pending.loading = null;
      L.app.rerender();
    }
    const select = (label, value, choices, selector) => h('label.planner-field', label,
      h('select.select', { id: selector }, choices.map(n => h('option', { value: String(n), selected: n === value }, String(n)))));
    const priceInput = (r) => {
      const p = S.byId.get(r.id), fallback = L.isNum(p && p.price) ? p.price : (L.isNum(r.price) ? r.price : 0);
      const val = state.plannerSales[r.id] ?? fallback;
      return h('label.planner-sale', p ? p.player : (r.player || 'Player ' + r.id), h('span', '£m'),
        h('input', { type: 'number', required: true, min: '0.1', max: String(fallback), step: '0.1', value: String(val), 'aria-label': 'Sell price for ' + (p ? p.player : r.player || r.id), dataset: { sellId: String(r.id) } }));
    };
    const calculate = (event) => {
      event.preventDefault();
      state.plannerBank = card.querySelector('#planner-bank').valueAsNumber;
      state.plannerFT = Number(card.querySelector('#planner-ft').value);
      state.plannerMax = Number(card.querySelector('#planner-max').value);
      for (const input of card.querySelectorAll('[data-sell-id]')) {
        state.plannerSales[input.dataset.sellId] = input.valueAsNumber;
      }
      state.plannerResults = six ? L.advice.planSix({ ...options(), pool: S.players }) : L.advice.optimize({ ...options(), pool: S.players });
      state.plannerCalculated = true;
      if (state.plannerResults && !six) compare();
      else L.app.rerender();
    };
    const clearResults = () => {
      state.comparison = null;
      state.plannerResults = null;
      state.plannerCalculated = false;
      card.querySelector('.planner-results, .todo-none')?.remove();
    };
    const card = h('form.card.card-pad#transfer-planner', {
      'aria-labelledby': 'planner-title', on: { submit: calculate, input: clearResults }
    },
      h('div.card-head', h('div', h('h2.card-title#planner-title', 'Transfer planner'), h('p.card-sub', six ? 'Six gameweeks ahead with the combined score, blanks and doubles counted. It also says when to save the transfer.'
        : 'Compare rolling with exactly 1, 2 or 3 transfers using live expected points for the next three gameweeks.'))),
      six ? lineupNote(L.advice.planSquad(team.rows, S.players)) : null,
      !state.plannerOpen
        ? h('button.btn.btn-primary#planner-open', { type: 'button', on: { click: () => { state.plannerOpen = true; L.app.rerender(); } } }, 'Plan transfers')
        : h('div', h('div.planner-controls',
            h('label.planner-field', 'Bank (£m)', h('input#planner-bank', { type: 'number', min: '0', step: '0.1', required: true, value: String(state.plannerBank ?? ''), 'aria-label': 'Bank (£m)' })),
            select('Free transfers', state.plannerFT, [0, 1, 2, 3, 4, 5], 'planner-ft'),
            select('Maximum transfers', state.plannerMax, [1, 2, 3], 'planner-max')),
          h('details.planner-prices', h('summary', 'Edit estimated sell prices'), h('p.card-sub', 'Replace market estimates with the selling prices in FPL.'), h('div.planner-sales', team.rows.map(priceInput))),
          six ? h('p.planner-caveat', planCaveat()) : h('p.planner-caveat', 'One starting XI for three gameweeks. Players marked Out or at 25% or lower count as zero. Excludes captain bonuses, substitutions, chips and the future value of saved transfers.'),
          h('button.btn.btn-primary#planner-calculate', { type: 'submit' }, 'Calculate plans'),
          results && six ? sixResults(results) : results ? h('div.planner-results',
            modelComparison(results, state.comparison, () => compare(true)),
            h('h3', 'Current model · v5'),
            h('p.planner-baseline', 'Roll: ', fmt.num(results.baseline), ' expected points over three gameweeks.'),
            h('p.planner-baseline', best?.net > 0
              ? 'Best projected gain with ' + fmt.plural(best.moves.length, 'transfer') + ' (' + fmt.signed(best.net) + ' points after hits).'
              : 'Roll your transfer. No plan improves the starting XI after hits.'),
            h('p', 'Current best XI — ', results.baselineXI.map(p => p.player).join(', ')),
            results.plans.map((plan) => h('article.planner-plan', { dataset: { transfers: String(plan.moves.length) } },
              h('h3', plan.moves.length + ' transfer' + (plan.moves.length === 1 ? '' : 's')),
              h('p', 'Gross gain ', fmt.signed(plan.gross), ' · hit ' + fmt.signed(-plan.hit, 0) + ' · net ', fmt.signed(plan.net), ' · cost ', fmt.signed(plan.cost) + 'm'),
              h('ul', plan.moves.map((m) => h('li', (m.out.player || m.out.web_name) + ' → ' + (m.incoming.player || m.incoming.web_name)))),
              h('p', 'Recommended XI: ', plan.xi.map((p) => p.player || p.web_name).join(', '))))
          ) : state.plannerCalculated ? h('p.todo-none', 'Check the squad and prices. Each available player in the squad needs a projection.') : null));
    return card;
  }

  // Points vs the game average, cumulative, rank, bench points and chips, for any squad. The median-active and
  // top-tenth marks are not team-specific: they come from the saved study and only cover the weeks it covers.
  function season(team, sq) {
    const S = L.store, rows = team.mygw;
    if (!rows.length) return h('section.card.card-pad#season', h('h2.card-title#season-title', sq.season), ui.empty('No finished gameweeks in the data.', null));
    const study = new Map((S.saved.mygw || []).map((r) => [r.gw, r]));
    const data = rows.map((r) => {
      const s = study.get(r.gw);
      return Object.assign({}, r, { bm_median: s && L.isNum(s.active_median) ? s.active_median : null, bm_top10: s && L.isNum(s.active_top10) ? s.active_top10 : null });
    });
    const covered = data.filter((r) => L.isNum(r.bm_median)).map((r) => r.gw);
    const a = rows[0], z = rows[rows.length - 1];
    // FPL's average for a provisional gameweek only means something once it is finished, so the helper leaves it null:
    // the average figures stop at the last gameweek that has one
    const za = rows.slice().reverse().find((r) => L.isNum(r.cum_average)) || z;
    const bench = L.sum(rows, (r) => (L.isNum(r.bench) ? r.bench : 0));
    const chips = team.chips.filter((c) => rows.some((r) => r.gw === c.gw))
      .map((c) => ({ gw: c.gw, label: L.squads.CHIP[c.name] || String(c.name || '?').slice(0, 2).toUpperCase(), name: L.squads.CHIP_NAME[c.name] || String(c.name || 'Chip') }));
    const rank = L.isNum(z.overall_rank) ? z.overall_rank : team.rank;
    const forWho = team.kind === 'mine' ? 'for you' : 'for this team';
    const span = covered.length ? 'gameweeks ' + covered[0] + '–' + covered[covered.length - 1] : '';
    const notes = S.text.notes || {};
    const provGws = new Set(rows.filter((r) => r.provisional === true).map((r) => r.gw));      // gameweeks FPL has not confirmed yet
    const prov = (gw) => provGws.has(gw), pz = prov(z.gw) ? ' (provisional)' : '';
    const legend = [{ c: 'var(--series-2)', label: sq.points }, { c: 'var(--ink-3)', kind: 'dot hollow', label: 'Game average' }];
    if (covered.length) legend.push({ c: 'var(--ink)', kind: 'line', label: 'Median active manager (saved study, ' + span + ')' }, { c: 'var(--ink-2)', kind: 'dot', label: 'Top tenth starts (saved study)' });
    if (provGws.size) legend.push({ c: 'var(--series-2)', kind: 'hatch', label: 'Provisional, not final yet' });
    return h('section.card.card-pad#season', { 'aria-labelledby': 'season-title' },
      h('div.card-head', h('div', h('h2.card-title#season-title', sq.season), h('p.card-sub', 'Gameweeks ' + a.gw + ' to ' + z.gw + '.'
        + (provGws.size ? ' Gameweek ' + Array.from(provGws).join(', ') + ' is provisional: FPL has not confirmed it yet.' : ''))), team.kind === 'mine' ? ui.savedNote(['mygw']) : null),
      h('div.stats', { style: { 'margin-bottom': '14px' } },
        ui.stat(sq.points, fmt.int(z.cum_points), 'GW' + a.gw + '–' + z.gw + pz),
        ui.stat('Game average', fmt.int(za.cum_average), (L.isNum(za.cum_points) && L.isNum(za.cum_average) ? fmt.signed(za.cum_points - za.cum_average, 0) + ' ' + forWho : '')
          + (za.gw !== z.gw ? (L.isNum(za.cum_average) ? ', ' : '') + 'to GW' + za.gw : '') || null),
        ui.stat('Overall rank', fmt.compact(rank), 'after GW' + z.gw + pz + (L.isNum(a.overall_rank) ? ', from ' + fmt.compact(a.overall_rank) : '')),
        ui.stat('Points on the bench', fmt.int(bench), 'GW' + a.gw + '–' + z.gw + pz)),
      C().legend(legend),
      chips.length ? h('p.legend.chip-legend', 'Chips: ', chips.map((c) => c.label + ' ' + c.name + ' (GW' + c.gw + ')').join(', ')) : null,
      C().chart('chart-mygw', (el, w) => C().gwBars(el, w, { rows: data, value: 'points', valueName: 'points', chips,
        refs: [{ key: 'average', name: 'game average', color: 'var(--ink-3)', dotOnly: true, hollow: true }, { key: 'bm_median', name: 'median active manager (saved study)', color: 'var(--ink)' }, { key: 'bm_top10', name: 'top tenth starts (saved study)', color: 'var(--ink-2)', dotOnly: true }],
        extra: [{ key: 'bench', name: 'on the bench' }], aria: team.name + ': points each gameweek against the game average' + (covered.length ? ', with the saved study’s benchmarks for ' + span : '') }), 560),
      h('p.caption', 'Cumulative points'),
      C().chart('chart-cum', (el, w) => C().lines(el, w, { xs: rows.map((r) => r.gw), height: 170, left: 46, endLabels: true, provisional: prov,
        series: [{ key: 'cum', name: sq.points, short: team.kind === 'mine' ? 'you' : 'team', color: 'var(--series-you)', points: rows.map((r) => ({ x: r.gw, y: r.cum_points })) },
          { key: 'avg', name: 'Game average', short: 'avg', color: 'var(--ink-3)', dash: '5 4', dots: false, points: rows.map((r) => ({ x: r.gw, y: r.cum_average })) }],
        yFormat: (v) => String(Math.round(v)), xFormat: (d) => 'GW' + d, aria: team.name + ': cumulative points against the game average' }), 560),
      h('p.caption', 'Overall rank by gameweek (lower is better)'),
      C().chart('chart-rank', (el, w) => C().lines(el, w, { xs: rows.map((r) => r.gw), height: 150, left: 46, invert: true, provisional: prov, series: [{ key: 'rank', name: 'Overall rank', color: 'var(--ink-2)', points: rows.map((r) => ({ x: r.gw, y: r.overall_rank })) }], yFormat: fmt.compact, tipFormat: fmt.int, xFormat: (d) => 'GW' + d, aria: team.name + ': overall rank by gameweek' }), 560),
      h('p.caption', { id: 'mygw-caption' }, (covered.length && notes.mygw ? notes.mygw.split('. ')[0].replace(/\.?$/, '. ') : '')
        + 'From gameweek ' + a.gw + ' to ' + za.gw + ' the game’s own average added up to ' + fmt.int(za.cum_average)
        + (L.isNum(za.cum_active_median) ? ' and the median active manager to ' + fmt.int(za.cum_active_median) : '') + '.'
        + (za.gw !== z.gw ? ' FPL’s average for gameweek ' + rows.filter((r) => r.gw > za.gw).map((r) => r.gw).join(', ') + ' only counts once the gameweek is finished.' : '')
        + (covered.length ? ' The median and top-tenth marks come from the saved study (' + span + ') and are not specific to this team.' : '')),
      ui.twin([{ label: 'Gameweek', value: (r) => String(r.gw) + (prov(r.gw) ? ' (provisional)' : '') }, { label: 'Points', value: (r) => fmt.int(r.points) }, { label: 'Game average', value: (r) => fmt.int(r.average) }, { label: 'On the bench', value: (r) => fmt.int(r.bench) },
        { label: 'Overall rank', value: (r) => fmt.int(r.overall_rank) }, { label: 'Median active (saved study)', value: (r) => fmt.int(r.bm_median) }, { label: 'Top tenth from (saved study)', value: (r) => fmt.int(r.bm_top10) }], data));
  }

  function follow() {
    const S = L.store, rows = (S.ds.follow || []).slice().sort((a, b) => a.gw - b.gw);
    if (!rows.length) return null;
    const a = rows[0], z = rows[rows.length - 1], best = rows.slice().sort((x, y) => y.follow - x.follow)[0];
    const series = [
      { key: 'you', name: 'You', short: 'you', color: 'var(--series-you)', points: rows.map((r) => ({ x: r.gw, y: r.cum_you })) },
      { key: 'follow', name: 'Copy proven managers', short: 'copy', color: 'var(--series-2)', points: rows.map((r) => ({ x: r.gw, y: r.cum_follow })) },
      { key: 'avg', name: 'Average manager', short: 'avg', color: 'var(--ink-3)', dash: '5 4', dots: false, points: rows.map((r) => ({ x: r.gw, y: r.cum_average })) },
    ];
    return h('section.card.card-pad', { 'aria-labelledby': 'follow-title' },
      h('div.card-head', h('div', h('h2.card-title#follow-title', 'Copying the proven managers'), h('p.card-sub', 'A team that each week simply held their most-owned players, with no chips.')), ui.savedNote(['follow'])),
      h('p.takeaway', 'From gameweek ' + a.gw + ' to ' + z.gw + ', the copy team scored ', h('b', fmt.int(z.cum_follow)), ' points; you scored ', h('b', fmt.int(z.cum_you)), ' and the average manager ', h('b', fmt.int(z.cum_average)),
        '. Its best week was ', h('b', best.follow + ' points in gameweek ' + best.gw), best.gw === a.gw ? ', its first week.' : '.'),
      C().legend(series.map((s) => ({ c: s.color, kind: s.dash ? 'line dashed' : 'line', label: s.name }))),
      C().chart('chart-follow', (el, w) => C().lines(el, w, { xs: rows.map((r) => r.gw), series, height: 220, endLabels: true, yFormat: (v) => String(Math.round(v)), xFormat: (d) => 'GW' + d, aria: 'Cumulative points: you, the copy team and the average manager' }), 560),
      h('div.follow-table', h('div.table-wrap', h('table.table', h('caption.sr-only', 'Copy team week by week'),
        h('thead', h('tr', ['Gameweek', 'You', 'Copy team', 'Average', 'Copy captain', 'Copy transfer'].map((t, i) => h('th', { class: i >= 4 ? 'l' : null, scope: 'col' }, t)))),
        h('tbody', rows.map((r) => h('tr', h('td', 'GW' + r.gw), h('td', String(r.you)), h('td', String(r.follow)), h('td', String(r.average)), h('td.l', r.follow_captain || fmt.dash), h('td.l.wrap', r.follow_move || fmt.dash))))))));
  }

  // Shared players, players only in one squad, the label mix of each, and the points and rank difference.
  function compare(team) {
    const S = L.store, me = S.mineTeam();
    const a = new Set(team.rows.map((r) => r.id)), b = new Set(me.rows.map((r) => r.id));
    const shared = team.rows.filter((r) => b.has(r.id)), theirs = team.rows.filter((r) => !b.has(r.id)), mine = me.rows.filter((r) => !a.has(r.id));
    const names = (id, list) => h('div.cmp-names', { id }, list.length ? list.map((r) => {
      const p = S.byId.get(r.id);
      return h('a.cmp-name', { href: '#/player/' + r.id, dataset: { id: String(r.id), l: p ? p.lab.id : 'n' } }, ui.badge(p ? p.lab : 'N', { short: true }), h('span', p ? p.player : String(r.player || 'Player ' + r.id)));
    }) : h('span.faint', 'None'));
    // points and rank after the latest gameweek both season tracks have, so a live gameweek counts for neither
    const theirGws = new Set(team.mygw.map((r) => r.gw));
    const common = me.mygw.map((r) => r.gw).filter((g) => theirGws.has(g));
    const gw = common.length ? Math.max(...common) : null;
    const at = (t) => (gw == null ? {} : t.mygw.find((r) => r.gw === gw) || {});
    const tr = at(team), mr = at(me);
    const num = (v) => (L.isNum(v) ? v : null);
    const d = num(tr.cum_points) != null && num(mr.cum_points) != null ? tr.cum_points - mr.cum_points : null;
    const places = num(tr.overall_rank) != null && num(mr.overall_rank) != null ? mr.overall_rank - tr.overall_rank : null;
    const pts = d == null ? null : d === 0 ? 'the same points as My team' : fmt.int(Math.abs(d)) + ' ' + (d > 0 ? 'more' : 'fewer') + ' points than My team';
    const rk = places == null ? null : places === 0 ? 'the same overall rank' : 'an overall rank ' + fmt.int(Math.abs(places)) + ' places ' + (places > 0 ? 'ahead' : 'behind');
    const sum = gw == null || d == null
      ? h('p.takeaway#cmp-summary', 'Points and rank cannot be compared: the two season tracks have no finished gameweek in common.')
      : h('p.takeaway#cmp-summary', 'After gameweek ' + gw + (tr.provisional === true || mr.provisional === true ? ' (provisional)' : '') + ', ', h('b', team.name), ' has ' + fmt.int(tr.cum_points) + ' points' + (num(tr.overall_rank) != null ? ' (rank ' + fmt.int(tr.overall_rank) + ')' : '') + ' and ',
        h('b', 'My team'), ' ' + fmt.int(mr.cum_points) + (num(mr.overall_rank) != null ? ' (rank ' + fmt.int(mr.overall_rank) + ')' : '') + ': ',
        h('span#cmp-diff', [pts, rk].filter(Boolean).join(', and ')), '.');
    return h('section.card.card-pad#compare-mine', { 'aria-labelledby': 'cmp-mine-title' },
      h('div.card-head', h('div', h('h2.card-title#cmp-mine-title', 'Compare with my team'), h('p.card-sub', 'Players in both squads, players in only one of them, and the label mix of each.'))),
      sum,
      h('div.cmp-cols',
        h('div', h('p.eyebrow', 'In both · ' + shared.length), names('cmp-shared', shared)),
        h('div', h('p.eyebrow', 'Only in ' + team.name + ' · ' + theirs.length), names('cmp-theirs', theirs)),
        h('div', h('p.eyebrow', 'Only in my team · ' + mine.length), names('cmp-mine', mine))),
      h('div.cmp-mix', h('div', h('p.field-label', team.name), mixBar(team, 'mix-theirs')), h('div', h('p.field-label', 'My team'), mixBar(me, 'mix-mine'))));
  }

  function template(team, sq) {
    const S = L.store, rows = (S.ds.template || []).slice();
    if (!rows.length) return null;
    const ids = S.squadIds;
    const lack = rows.filter((r) => !ids.has(r.id)).sort((a, b) => b.good_pct - a.good_pct);
    const own = rows.filter((r) => ids.has(r.id)).sort((a, b) => b.good_pct - a.good_pct);
    const row = (r) => {
      const p = S.byId.get(r.id);
      return h('a.tpl-row', { href: '#/player/' + r.id, dataset: { id: String(r.id) }, title: 'Proven managers ' + fmt.pct(r.good_pct, 1) + ' · top 200 ' + fmt.pct(r.top200_pct, 1) + ' · everyone ' + fmt.pct(r.everyone_pct, 1),
        on: { click: () => L.nav.setList(lack.concat(own).map((x) => x.id)) } },
      h('span.pcell', p ? ui.badge(p.lab, { short: true }) : null, h('span', h('span.pcell-name', r.player), h('span.pcell-meta', r.team + ' · ' + r.pos + ' · ' + fmt.price(p ? p.price : r.price)))),
      h('span.tpl-bar', { 'aria-hidden': 'true' }, h('i', { style: { width: r.good_pct + '%' } }), h('u', { style: { left: 'calc(' + r.everyone_pct + '% - 1px)' } })),
      h('span.tpl-pct', fmt.pct(r.good_pct)));
    };
    const shown = state.allTemplate ? lack : lack.slice(0, 10);
    return h('section.card.card-pad', { 'aria-labelledby': 'tpl-title' },
      h('div.card-head', h('div', h('h2.card-title#tpl-title', sq.lack), h('p.card-sub', 'Share of proven managers who own each player, for gameweek ' + S.snapshot.squads_gw + ' squads. The bar is proven managers; the tick is everyone.')), ui.savedNote(['template'])),
      h('div.grid-2',
        h('div', h('p.eyebrow', { style: { 'margin-bottom': '6px' } }, sq.notIn + ' · ' + lack.length), h('div', { id: 'tpl-lack' }, shown.map(row)),
          lack.length > 10 ? h('button.btn.btn-sm', { type: 'button', style: { 'margin-top': '10px' }, on: { click: () => { state.allTemplate = !state.allTemplate; L.app.rerender(); } } }, state.allTemplate ? 'Show the top 10' : 'Show all ' + lack.length) : null),
        h('div', h('p.eyebrow', { style: { 'margin-bottom': '6px' } }, sq.inIt + ' · ' + own.length), h('div', { id: 'tpl-own' }, own.map(row)))),
      h('p.caption', 'Template rows are the players proven managers own most. Tap a player for his full card.'));
  }

  // A deep link to a squad that is not (yet) here.
  function unresolved(v, st) {
    const id = st.entry_id;
    const body = st.status === 'loading' ? ui.empty('Loading squad ' + id + '…', 'Asking the local helper.')
      : st.status === 'missing' ? ui.empty('Squad ' + id + ' is not imported.', st.error || 'Import it to see its analysis here.', h('button.btn.btn-sm.btn-primary#import-missing', { type: 'button', on: { click: (ev) => L.squads.openImport(ev.currentTarget, id) } }, icon('plus'), 'Import team ' + id))
        : st.status === 'offline' ? ui.empty('Squad ' + id + ' needs the live app.', 'Importing needs the live app — launch it from the menu or run.sh.', h('button.btn.btn-sm#import-open', { type: 'button', on: { click: (ev) => L.squads.openImport(ev.currentTarget) } }, 'Why?'))
          : ui.empty('Squad ' + id + ' could not be loaded.', st.error || null, h('a.btn.btn-sm', { href: '#/squad' }, 'Back to my team'));
    v.append(h('section.card.card-pad#squad-unresolved', h('div.card-head', h('div', h('p.eyebrow', 'Imported squad'), h('h2.card-title', 'Team ' + id))), body));
  }

  function render(root, route) {
    const S = L.store, team = S.activeTeam(), sq = ui.sq(), past = S.isPast(), gwNow = S.resultsGw();
    const v = h('div.view');
    root.append(v);
    if (S.squadState && (route && route.entry === S.squadState.entry_id)) { unresolved(v, S.squadState); return; }
    const hasSquad = team.rows.length > 0, pastSt = team.past;
    const empty = pastSt && pastSt.status === 'loading' ? ui.empty('Loading the squad as held in gameweek ' + gwNow + '…', 'Asking the local helper.')
      : pastSt && pastSt.status !== 'ok' ? ui.empty('No squad for gameweek ' + gwNow + '.', pastSt.error || null)
        : ui.empty(sq.missing, team.kind === 'mine' ? (S.unavailableReasons || {}).myteam || 'The live data has no squad.' : team.note);
    v.append(h('section.card.card-pad.squad-head', { style: { 'margin-bottom': '18px' } },
      h('div.card-head', h('div', h('p.eyebrow', past ? 'As held in gameweek ' + gwNow + ' · decisions for gameweek ' + S.decisionGw() : S.decisionGw() != null ? 'Gameweek ' + S.decisionGw() : 'Season finished'), h('h2.card-title#squad-heading', sq.heading)), h('a.btn.btn-sm.hide-phone', { href: '#/ladder' }, 'Back to the ladder')),
      L.squads.switcher(),
      hasSquad ? mixBar(team, 'mix-active') : h('div', { id: 'no-squad', dataset: { state: pastSt ? pastSt.status : 'none' } }, empty), hasSquad ? ui.eliteHeadline('squad-elite') : null));
    if (hasSquad) {
      const planner = transferPlanner(team);
      const chips = planner && chipCard(team);
      if (planner) v.append(planner);
      if (chips) v.append(chips);
      v.append(h('div.squad-top', pitch(team, sq), whatToDo(team, sq)));
    }
    if (team.kind === 'imported' && hasSquad && !past) v.append(h('div', { style: { 'margin-top': '18px' } }, compare(team)));
    else if (team.kind === 'imported' && hasSquad) v.append(h('p.caption#compare-hidden', 'The comparison with My team is shown for the latest gameweek only.'));
    v.append(h('div.section-title', h('h2', past ? 'The season up to gameweek ' + gwNow : 'The season so far')));
    if (past) {
      v.append(season(team, sq));
      v.append(h('p.caption#past-hidden', 'Copying the proven managers and the template are saved-study views of the latest squads, so they are not shown for a past gameweek.'));
    } else if (team.kind === 'mine') v.append(h('div.grid-2', season(team, sq), follow()));
    else {
      v.append(season(team, sq));
      v.append(h('p.caption#follow-hidden', 'Copying the proven managers is simulated for My team only (it replays that team’s weeks), so it is not shown for an imported squad.'));
    }
    if (!past && (hasSquad || team.kind === 'mine')) v.append(h('div', { style: { 'margin-top': '18px' } }, template(team, sq)));
    if (route && route.query && route.query.switch) setTimeout(() => { const a = document.querySelector('#squad-switcher .sw-main'); if (a) a.focus(); }, 30);
    if (route && route.query && route.query.focus === 'todo') setTimeout(() => { const t = document.getElementById('todo'); if (t && t.scrollIntoView) t.scrollIntoView({ block: 'start' }); }, 30);
  }

  L.views = L.views || {};
  L.views.squad = {
    title: () => (L.store.isImported() ? L.store.activeTeam().name : 'My squad'),
    sub: () => (L.store.isPast() ? 'As held in gameweek ' + L.store.resultsGw() + (L.store.isImported() ? ' · imported squad' : '')
      : L.store.isImported() ? 'Imported squad: the 15, what to do, and how the season has gone' : 'Your 15, what to do, and how the season has gone'),
    render,
  };
})();

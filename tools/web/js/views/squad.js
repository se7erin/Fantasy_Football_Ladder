/* This week, the page of the active squad (My team or an imported one). With the combined score it is the plan before the
   deadline (views/week.js); with other rules, in a past gameweek or in the saved snapshot it is the squad on a pitch and
   what to do about it, weakest first. Imported squads are other people's teams: their names only go into text nodes,
   and no wording calls them "your squad". */
(function () {
  'use strict';
  const L = window.Ladder;
  const { h, icon, fmt, ui } = L;
  const state = { plannerOpen: false, plannerCalculated: false, plannerBank: null, plannerFT: 1, plannerMax: 3, plannerSales: {}, plannerKey: null };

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
    const fx = p && p.fx ? p.fx.opp + (p.fx.venue ? ' ' + p.fx.venue : '') : (t.next ? String(t.next) : '');
    const a = h('a.shirt.pl', { href: '#/player/' + t.id, dataset: { l: lab.id, id: String(t.id), known: p ? '1' : '0' },
      'aria-label': [name, p ? lab.sr : noGames(), cap ? 'captain' : null, vice ? 'vice-captain' : null, bench ? 'on the bench' : null, p && p.avail ? ui.availText(p.avail) : null].filter(Boolean).join(', ') },
    h('span.shirt-ico.pl-kit', L.kit(p ? p.team : t.team), h('b.shirt-l', { title: lab.name }, lab.letter), cap ? h('span.shirt-cap.pl-mark', { title: 'Captain' }, 'C') : vice ? h('span.shirt-cap.pl-mark.is-vice', { title: 'Vice-captain' }, 'V') : null,
      p && p.avail ? h('span.shirt-flag.pl-alert', { title: ui.availText(p.avail) }, icon('alert')) : null),
    h('span.pl-plate', h('span.shirt-name.pl-name', name),
      h('span.shirt-sub.pl-line', h('span.pl-opp', p ? fx || fmt.dash : noGames()), xpOk ? h('b', { title: 'Expected points in the next match' }, fmt.num(t.xp_next)) : p && L.isNum(p.level) ? h('b.shirt-xp', { title: 'About ' + fmt.num(p.level) + ' expected points over the next three gameweeks' }, fmt.num(p.level)) : null),
      p && ui.coldTag(p) ? h('span.shirt-cold', ui.coldTag(p)) : null));
    if (p) a.addEventListener('click', () => L.nav.setList(list()));
    else a.addEventListener('click', (ev) => { ev.preventDefault(); L.app.toast(name + (S.isPast() ? ' had no games by then, so there is no player card for that gameweek.' : ' has no games this season, so there is no player card yet.')); });
    return a;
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
      cap = 'Your squad from your last gameweek played without a Free Hit. Starting eleven' + f + ', captain and expected points are the expected-points model’s suggestion' + (S.decisionGw() != null ? ' for gameweek ' + S.decisionGw() : '') + '.';
    } else if (lu.mode === 'order') {
      cap = 'Your squad from your last gameweek played without a Free Hit. Starting eleven' + f + ' and bench in your own pick order; the model’s suggested line-up, captain and expected points are not in live data.';
    } else {
      cap = 'Starters and bench are not in the data shown now, so all ' + rows.length + ' players are shown by position.';
    }
    const unknown = rows.filter((x) => !x.p).length;
    return h('section.card.pitch-card', { 'aria-labelledby': 'pitch-title' },
      h('div.card-head', h('div', h('h2.card-title#pitch-title', sq.pitch), h('p.card-sub#pitch-caption', cap + ' The letter on each shirt is his label.' + (lu.mode !== 'model' && rows.some((x) => x.p && L.isNum(x.p.level)) ? ' The number is his expected points over the next three gameweeks.' : '') + (unknown ? ' ' + fmt.plural(unknown, 'player has', 'players have') + (S.isPast() ? ' no games by then' : ' no games this season') + ' and ' + (unknown === 1 ? 'shows' : 'show') + ' as N.' : ''))),
        team.kind === 'mine' ? ui.savedNote(['myteam']) : null),
      h('div.grass', { id: 'pitch' }, L.pitchLines(), posRows.map((r) => h('div.pitch-row.pl-row', r.map((x) => shirt(x, team, lu, order))))),
      lu.bench.length ? h('div.dugout.bench', h('h3', 'Bench'), h('div.pitch-row.pl-row', lu.bench.map((x) => shirt(x, team, lu, order)))) : null);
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

  // An opt-in exact-count transfer comparison, kept separate from the individual raw swap hints above.
  function transferPlanner(team) {
    const S = L.store;
    if (!S.isLive() || S.isPast() || S.isCombined() || team.rows.length !== 15 || !L.advice.useLevel(rowsOf(team))) return null;
    const key = [S.model, team.kind, team.id, S.meta.fetched_at, team.bank, ...team.rows.map(r => r.id)].join('|');
    if (state.plannerKey !== key) {
      Object.assign(state, { plannerKey: key, plannerOpen: false, plannerCalculated: false, plannerResults: null,
        plannerBank: team.bank, plannerFT: 1, plannerMax: 3, plannerSales: {} });
    }
    const results = state.plannerResults;
    const best = results?.plans[0];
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
      state.plannerResults = L.advice.optimize({ ...options(), pool: S.players });
      state.plannerCalculated = true;
      if (state.plannerResults) compare();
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
      h('div.card-head', h('div', h('h2.card-title#planner-title', 'Transfer planner'), h('p.card-sub', 'Compare saving the transfer with making exactly 1, 2 or 3, on expected points over the next three gameweeks.'))),
      !state.plannerOpen
        ? h('button.btn.btn-primary#planner-open', { type: 'button', on: { click: () => { state.plannerOpen = true; L.app.rerender(); } } }, 'Plan transfers')
        : h('div', h('div.planner-controls',
            h('label.planner-field', 'Bank (£m)', h('input#planner-bank', { type: 'number', min: '0', step: '0.1', required: true, value: String(state.plannerBank ?? ''), 'aria-label': 'Bank (£m)' })),
            select('Free transfers', state.plannerFT, [0, 1, 2, 3, 4, 5], 'planner-ft'),
            select('Maximum transfers', state.plannerMax, [1, 2, 3], 'planner-max')),
          h('details.planner-prices', h('summary', 'Edit estimated sell prices'), h('p.card-sub', 'Replace market estimates with the selling prices in FPL.'), h('div.planner-sales', team.rows.map(priceInput))),
          h('p.planner-caveat', 'One starting XI for three gameweeks. Players marked Out or at 25% or lower count as zero. Excludes captain bonuses, substitutions, chips and the future value of saved transfers.'),
          h('button.btn.btn-primary#planner-calculate', { type: 'submit' }, 'Calculate plans'),
          results ? h('div.planner-results',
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

  // A deep link to a squad that is not (yet) here.
  function unresolved(v, st) {
    const id = st.entry_id;
    const body = st.status === 'loading' ? ui.empty('Loading squad ' + id + '…', 'Asking the local helper.')
      : st.status === 'missing' ? ui.empty('Squad ' + id + ' is not imported.', st.error || 'Import it to see its analysis here.', h('button.btn.btn-sm.btn-primary#import-missing', { type: 'button', on: { click: (ev) => L.squads.openImport(ev.currentTarget, id) } }, icon('plus'), 'Import team ' + id))
        : st.status === 'offline' ? ui.empty('Squad ' + id + ' needs the live app.', 'Importing needs the live app — launch it from the menu or run.sh.', h('button.btn.btn-sm#import-open', { type: 'button', on: { click: (ev) => L.squads.openImport(ev.currentTarget) } }, 'Why?'))
          : ui.empty('Squad ' + id + ' could not be loaded.', st.error || null, h('a.btn.btn-sm', { href: '#/squad' }, 'Back to my team'));
    v.append(h('section.card.card-pad#squad-unresolved', h('div.card-head', h('div', h('p.eyebrow', 'Imported squad'), h('h2.card-title', 'Team ' + id))), body));
  }

  // the page with other rules, for a past gameweek or from the saved snapshot
  function classic(v, team, sq) {
    const S = L.store, past = S.isPast(), gwNow = S.resultsGw(), hasSquad = team.rows.length > 0, pastSt = team.past, gw = S.decisionGw();
    const empty = pastSt && pastSt.status === 'loading' ? ui.empty('Loading the squad as held in gameweek ' + gwNow + '…', 'Asking the local helper.')
      : pastSt && pastSt.status !== 'ok' ? ui.empty('No squad for gameweek ' + gwNow + '.', pastSt.error || null)
        : ui.empty(sq.missing, team.kind === 'mine' ? (S.unavailableReasons || {}).myteam || 'The live data has no squad.' : team.note);
    // the plan needs the combined score's week-by-week figures: one line on how to get it
    const how = past ? null : S.isLive() ? (S.hasCombined() && !S.isCombined() ? h('p.week-sum#week-how', 'The plan for the week (transfer, captain, line-up and chip) comes with the combined score. ', h('button.link', { type: 'button', on: { click: () => L.app.setModel('combined') } }, 'Show it')) : null)
      : h('p.week-sum#week-how', 'This is the saved snapshot of ' + S.meta.pulled + '. Start the app with run.sh for live data and a plan for the week.');
    v.append(h('header.week-head.squad-head', h('p.week-when', h('b', gw != null ? 'Gameweek ' + gw : 'Season finished'), past ? h('span', 'As held after gameweek ' + gwNow) : null),
      h('h2.week-line#squad-heading', sq.heading), how, ui.dataNotes(), hasSquad ? mixBar(team, 'mix-active') : h('div', { id: 'no-squad', dataset: { state: pastSt ? pastSt.status : 'none' } }, empty), hasSquad ? ui.eliteHeadline('squad-elite') : null));
    if (!hasSquad) return;
    v.append(transferPlanner(team) || document.createComment(''), h('div.squad-top', pitch(team, sq), whatToDo(team, sq)));
  }

  function render(root, route) {
    const S = L.store, team = S.activeTeam(), sq = ui.sq(), past = S.isPast();
    const v = h('div.view'), many = S.squadList.length > 0;
    root.append(v);
    if (S.squadState && (route && route.entry === S.squadState.entry_id)) { unresolved(v, S.squadState); return; }
    if (many) v.append(L.squads.switcher());          // with other teams imported, the choice comes first
    if (L.week.ready(team)) L.week.render(v); else classic(v, team, sq);
    if (team.kind === 'imported' && team.rows.length && !past) v.append(compare(team));
    else if (team.kind === 'imported' && team.rows.length) v.append(h('p.caption#compare-hidden', 'The comparison with My team is shown for the latest gameweek only.'));
    if (!many) v.append(h('div.other-teams', h('p', 'You can look at any other FPL team the same way.'), L.squads.switcher()));
    if (route && route.query && route.query.switch) setTimeout(() => { const a = document.querySelector('#squad-switcher .sw-main'); if (a) a.focus(); }, 30);
    if (route && route.query && route.query.focus === 'todo') setTimeout(() => { const t = document.getElementById('todo'); if (t && t.scrollIntoView) t.scrollIntoView({ block: 'start' }); }, 30);
  }

  L.views = L.views || {};
  L.views.squad = {
    title: () => (L.store.isPast() && L.store.decisionGw() != null ? 'Gameweek ' + L.store.decisionGw() : 'This week'),
    sub: () => (L.store.isImported() ? L.store.activeTeam().name + (L.store.isPast() ? ', as held after gameweek ' + L.store.resultsGw() : ', an imported team')
      : L.store.isPast() ? 'Your squad as held after gameweek ' + L.store.resultsGw() : 'What to do before the deadline'),
    render,
  };
})();

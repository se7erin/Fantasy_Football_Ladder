/* Players, the board: every labelled player under his label. Climbing side: Must have, Buy, Trending, Watch; the other side:
   Hold and Sell; N and "–" are two quiet lines that link to the table (views/explore.js, the other half of this page). In a
   past gameweek everything reads the players as they stood then, and "What happened next" shows what they went on to score. */
(function () {
  'use strict';
  const L = window.Ladder;
  const { h, icon, fmt, ui } = L;
  const state = { pos: 'all', team: 'all', q: '', own: 'all', open: new Set() };
  const PHONE_MAX = 8;

  function filtered(list) {
    const q = L.norm(state.q);
    return list.filter((p) => (state.pos === 'all' || p.pos === state.pos) && (state.team === 'all' || p.team === state.team)
      && (state.own === 'all' || (state.own === 'yes') === p.inSquad) && (!q || p.key.includes(q) || p.teamKey === q));
  }
  const isPhone = () => (window.innerWidth || 1024) <= 760;
  const boardList = () => L.store.BOARD.flatMap((l) => filtered(L.store.byLabel.get(l.key))).map((p) => p.id);

  // "In GW10 these went on to score: Must have 5.2 · Buy 4.1 · … · – 0.9 a game" (past gameweeks only)
  function hindsightStrip() {
    const S = L.store;
    if (!S.isPast()) return null;
    const parts = S.LABELS.map((l) => {
      const v = S.byLabel.get(l.key).map((p) => p.pts_next).filter(L.isNum);
      return v.length ? { l, avg: L.sum(v, (x) => x) / v.length, n: v.length } : null;
    }).filter(Boolean);
    if (!parts.length) return null;
    const g = S.decisionGw(), prov = S.provisionalGw(g);          // the next gameweek itself is provisional
    // expected then (the level) against what they scored over the next three, where both are known
    const mean = (v) => L.sum(v, (x) => x) / v.length;
    const exp = S.LABELS.map((l) => {
      const rows = S.byLabel.get(l.key).filter((p) => L.isNum(p.level) && L.isNum(p.pts_next3));
      return rows.length ? { l, xp: mean(rows.map((p) => p.level)), got: mean(rows.map((p) => p.pts_next3)), n: rows.length } : null;
    }).filter(Boolean);
    const p3 = [g, g + 1, g + 2].find((k) => S.provisionalGw(k));
    return h('div.hindsight#hindsight', { role: 'note' },
      h('p.eyebrow', icon('clock'), 'What happened next'),
      h('p', 'In GW' + g + ' these went on to score: ', parts.map((x, i) => [i ? ' · ' : null,
        h('span.hind-l', { dataset: { l: x.l.id, avg: x.avg.toFixed(1), n: String(x.n) }, title: x.n + ' players' }, ui.badge(x.l, { short: true }), ' ' + fmt.num(x.avg))]), ' a game',
        prov ? ' (provisional: FPL has not confirmed GW' + g + ' yet).' : '.'),
      exp.length ? h('p#hindsight-level', 'Over GW' + g + '–' + (g + 2) + ', expected then against scored: ', exp.map((x, i) => [i ? ' · ' : null,
        h('span.hind-l', { dataset: { l: x.l.id, xp: x.xp.toFixed(1), got: x.got.toFixed(1), n: String(x.n) }, title: x.n + ' players with both figures' }, ui.badge(x.l, { short: true }), ' ' + fmt.num(x.xp) + ' → ' + fmt.num(x.got))]),
        p3 != null ? ' (GW' + p3 + ' provisional).' : '.') : null);
  }

  // ------------------------------------------------------------------ the head: what this is, and a jump to each label
  function head() {
    const S = L.store, c = S.counts, past = S.isPast(), gw = S.decisionGw();
    const jump = (l) => h('a', { role: 'listitem', href: '#/ladder', dataset: { l: l.id }, title: 'Go to ' + l.name,
      on: { click: (ev) => { ev.preventDefault(); const r = document.getElementById('rung-' + l.id); if (r && r.scrollIntoView) r.scrollIntoView({ behavior: 'smooth', block: 'start' }); } } },
    ui.badge(l, { short: true }), h('span', l.name), h('b', String(c[l.key])));
    const cold = S.players.filter((p) => ui.isColdPremium(p) && (p.inSquad || ['Must have', 'Buy'].includes(p.lab.key)));
    return h('header.page-head#board-head',
      h('div.page-row', h('p.page-lede', h('b', String(S.players.length)), ' players, sorted by what to do with them ' + (gw == null ? 'at the end of the season' : 'before gameweek ' + gw) + (past ? ', as they stood then' : '')
        + '. The labels do not depend on who ' + (ui.sq().mine ? 'you own.' : 'this squad owns.')), ui.playersSwitch('board')),
      h('div.tally', { role: 'list' }, S.LABELS.filter((l) => l.lane !== 'none').map(jump)),
      ui.dataNotes(),
      cold.length ? h('p.page-note#board-cold', h('span', h('span.cold-word', 'cold'), ' On the list on price despite a cold run: ', cold.map((p, i) => [i ? ', ' : '', h('a', { href: '#/player/' + p.id }, p.player)]), '. The reason is on ' + (cold.length > 1 ? 'their cards' : 'his card') + '.')) : null,
      hindsightStrip());
  }

  // ------------------------------------------------------------------ board
  function filterBar(rerender) {
    const S = L.store;
    const seg = h('div.seg', { role: 'group', 'aria-label': 'Position' }, [['all', 'All'], ['GKP', 'GK'], ['DEF', 'DEF'], ['MID', 'MID'], ['FWD', 'FWD']].map(([v, t]) =>
      h('button', { type: 'button', 'aria-pressed': String(state.pos === v), dataset: { pos: v }, on: { click: () => { state.pos = v; rerender(); } } }, t)));
    const team = h('select.select', { 'aria-label': 'Club', id: 'board-team', on: { change: (e) => { state.team = e.target.value; rerender(); } } },
      h('option', { value: 'all' }, 'All clubs'), S.teams.map((t) => h('option', { value: t }, t)));
    team.value = state.team;
    const q = h('input.input', { type: 'search', id: 'board-q', placeholder: 'Filter by name', 'aria-label': 'Filter the board by player name', value: state.q,
      on: { input: L.debounce((e) => { state.q = e.target.value; rerender(true); }, 120) } });
    const sq = ui.sq(), own = h('div.seg', { role: 'group', 'aria-label': 'Whose players' }, [['all', 'Everyone'], ['yes', sq.mine ? 'Yours' : 'Theirs'], ['no', sq.mine ? 'Not yours' : 'Not theirs']].map(([v, t]) =>
      h('button', { type: 'button', 'aria-pressed': String(state.own === v), id: 'board-own-' + v, on: { click: () => { state.own = v; rerender(); } } }, t)));
    const shown = S.BOARD.reduce((n, l) => n + filtered(S.byLabel.get(l.key)).length, 0);
    const total = S.BOARD.reduce((n, l) => n + S.byLabel.get(l.key).length, 0);
    return h('div.board-bar', seg, own, team, q, h('span.grow'), h('span.count', { id: 'board-count', 'aria-live': 'polite' }, shown === total ? total + ' players with a label' : shown + ' of ' + total + ' match'));
  }

  function rung(l) {
    const S = L.store, all = S.byLabel.get(l.key), list = filtered(all);
    const rule = ruleFor(l.key);
    const limit = isPhone() && !state.open.has(l.key) && list.length > PHONE_MAX + 2 ? PHONE_MAX : list.length;
    return h('div.rung', { id: 'rung-' + l.id, dataset: { l: l.id, label: l.key } },
      h('div.rung-head',
        h('h3.rung-name', ui.badge(l, { short: true }), l.name),
        h('span.rung-count', { dataset: { count: String(list.length) } }, list.length === all.length ? String(all.length) : list.length + ' of ' + all.length),
        rule ? h('p.rung-rule', { title: l.name + ': ' + rule }, ui.plainRule(l.key) || rule) : null),
      list.length ? h('div.rung-chips', list.slice(0, limit).map((p) => ui.chip(p, { list: boardList })))
        : h('p.rung-empty', all.length ? 'No ' + l.name + ' player matches these filters.' : 'No one is ' + l.name + (S.isPast() ? ' that week.' : ' this week.')),
      limit < list.length ? h('button.btn.btn-sm.rung-more', { type: 'button', on: { click: () => { state.open.add(l.key); L.app.rerender(); } } }, 'Show all ' + list.length) : null);
  }

  // the two quiet lines at the bottom: N ("nothing to act on") and "–", the app's split of N
  function quietRung(l) {
    const S = L.store, n = S.counts[l.key], text = ui.plainRule(l.key) || (l.key === 'N' ? 'Nothing to act on.' : 'No or one box this week, or no recent games.');
    return h('a.rung-n', { href: '#/explore?labels=' + l.id, dataset: { l: l.id }, id: 'rung-' + l.id, title: ruleFor(l.key) || null },
      ui.badge(l, { short: true }), h('b.n-count', String(n)), h('span.rung-rule', text), h('span.go', 'See them', icon('right')));
  }

  function board() {
    const S = L.store, climb = S.LABELS.filter((l) => l.lane === 'climb'), slide = S.LABELS.filter((l) => l.lane === 'slide');
    return h('section.board', { 'aria-label': 'The ladder' },
      h('div.card.lane.climb',
        h('div.rails', { 'aria-hidden': 'true' }),
        climb.map(rung)),
      h('div.card.lane.slide',
        slide.map(rung)),
      h('div.quiet-rungs', S.LABELS.filter((l) => l.lane === 'none').map(quietRung)));
  }

  function legendRow() {
    const S = L.store, comb = S.isCombined(), sample = S.players.find((p) => Array.isArray(p.xp_weeks) && p.xp_weeks.length > 3 && p.lab.key === 'Must have');
    return h('div.board-legend', { 'aria-label': 'How to read a player' },
      sample ? h('span', ui.weekBars(sample), 'Expected points in each of the next six gameweeks. A gap is a week without a match') : null,
      comb ? h('span', h('span.chip-xp', h('b', '14.2'), h('small', 'next 3')), 'Expected points over the next three gameweeks') : h('span', ui.pips([true, true, true, true, false, false]), 'Six boxes, latest week (filled = ticked)'),
      h('span', h('span.move.move-rose', icon('up'), 'Up'), h('span.move.move-fell', icon('down'), 'Down'), h('span.move.move-new', icon('dot'), 'New'), 'since last week'),
      h('span', ui.mineTag(), ui.sq().flag),
      S.has('players', 'backed') ? h('span', h('span.flag.flag-backed', icon('shield')), 'Backed by proven managers') : null,
      h('span', h('span.flag.flag-avail', icon('alert')), 'May miss the match'),
      comb ? null : h('span', h('span.fx', 'OPP (H)', h('span.fx-meter', h('i.on'), h('i.on'), h('i'))), 'Next opponent: more bars = harder'),
      S.isPast() ? h('span', h('span.hind', '→ 7'), 'What happened next: points in GW' + S.decisionGw()) : null);
  }

  function rules() {
    const t = L.store.text, S = L.store;
    if (S.isXp()) {
      const comb = S.isCombined(), m = S.xpInfo() || {}, lf = ui.labelFigures(), figs = lf ? lf.figs : {}, from = lf ? lf.from : '';
      const rules = ui.v5Rules() || {}, card = m.card && typeof m.card === 'object' ? m.card : null;
      return h('details.rules#rules-v5', h('summary', 'The exact rules behind each label (' + ui.modelName(S.model).toLowerCase() + ')'),
        !comb && ui.adoptionLine() ? h('p.v5-adopted#v5-adopted', ui.adoptionLine()) : null,
        m.summary ? h('p', m.summary) : null,
        Object.keys(rules).length ? h('div.rule-list#v5-rule-list', S.LABELS.filter((l) => rules[l.key]).map((l) => h('div.rule-item', { dataset: { l: l.id } }, ui.badge(l), h('span', rules[l.key])))) : null,
        card ? h('div#v5-card', h('p.field-label', 'The level, position by position'), m.card_formula ? h('p.caption', m.card_formula.charAt(0).toUpperCase() + m.card_formula.slice(1) + '.') : null,
          h('ul.card-list', S.POS.filter((q) => card[q]).map((q) => h('li', h('b', S.POS_NAME[q] + 's: '), 'start ' + fmt.num(card[q].base) + '; ',
            (Array.isArray(card[q].parts) ? card[q].parts : []).map((x) => x.label + (x.typical ? ' (typical ' + x.typical + ')' : '')).join('; '), '.')))) : null,
        Object.keys(figs).length ? h('div', h('p.field-label', 'What each label went on to score' + (from ? ', ' + from : '')),
          // in the 5.3 set Hold comes as Hold and Hold (by default)
          h('ul.label-figures', S.LABELS.flatMap((l) => (l.key === 'Hold' ? ['Hold', 'Hold (by default)'] : [l.key]).filter((k) => figs[k]).map((k) => ({ l, k }))).map(({ l, k }) => {
            return h('li', { dataset: { l: l.id, key: k } }, ui.badge(l, { short: true }), h('span', ui.figureText(k, figs[k]) + '.')); }))) : null,
        h('p#dash-definition', ui.dashDefinition()));
    }
    return h('details.rules', h('summary', 'The exact rules behind each label'),
      t.definitions ? h('p', t.definitions) : null, t.rules ? h('p', t.rules) : null,
      h('p#dash-definition', ui.dashDefinition()),
      h('p', 'The six boxes, over his last three games: ', (t.boxes || []).map((b) => b.box + ' (' + b.needs.replace(/^./, (c) => c.toLowerCase()) + ')').join('; '), '.'));
  }

  // the one-line rule of a label under the rules being shown; for the expected-points rules, when the helper sends no
  // rule text, what players with that label went on to score in the study
  function ruleFor(key) {
    const S = L.store;
    if (S.isXp()) {
      const r = ui.v5Rules();
      if (r && r[key]) return r[key];
      const lf = ui.labelFigures(), t = lf ? ui.figureText(key, lf.figs[key]) : null;
      return t ? t.replace(/^[^:]+:\s*/, 'In the study: ') : null;
    }
    return S.text.rule_by_label && S.text.rule_by_label[key] ? S.text.rule_by_label[key] : null;
  }

  function render(root) {
    const wrap = h('div.view');
    const boardHost = h('div');
    const paint = (keepFocus) => {
      const active = document.activeElement && document.activeElement.id;
      L.clear(boardHost).append(filterBar(paint), board(), legendRow(), rules());
      if (keepFocus && active) { const el = document.getElementById(active); if (el) { el.focus(); if (el.setSelectionRange && el.value) el.setSelectionRange(el.value.length, el.value.length); } }
    };
    wrap.append(head(), boardHost);
    root.append(wrap);
    paint();
  }

  L.views = L.views || {};
  L.views.ladder = {
    title: 'Players',
    sub: () => {
      const S = L.store, gw = S.decisionGw();
      return gw == null ? 'Season finished, results through gameweek ' + S.meta.results_through : 'Labels ' + (S.isPast() ? 'as they stood before' : 'for') + ' gameweek ' + gw;
    },
    render, state, boardList,
  };
})();

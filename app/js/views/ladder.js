/* Ladder (home): the gameweek briefing, then the board. Climbing side: Must have, Buy, Trending, Watch;
   sliding lane: Hold, Sell; N and "–" are two quiet rungs that link to Explore. In a past gameweek everything
   reads the players as they stood then, and "What happened next" shows what they went on to score. */
(function () {
  'use strict';
  const L = window.Ladder;
  const { h, icon, fmt, ui } = L;
  const state = { pos: 'all', team: 'all', q: '', mine: false, open: new Set() };
  const PHONE_MAX = 6;

  function filtered(list) {
    const q = L.norm(state.q);
    return list.filter((p) => (state.pos === 'all' || p.pos === state.pos) && (state.team === 'all' || p.team === state.team)
      && (!state.mine || p.inSquad) && (!q || p.key.includes(q) || p.teamKey === q));
  }
  const isPhone = () => (window.innerWidth || 1024) <= 760;
  const boardList = () => L.store.BOARD.flatMap((l) => filtered(L.store.byLabel.get(l.key))).map((p) => p.id);
  const squadItems = (team) => team.rows.map((t) => ({ t, p: L.store.byId.get(t.id) || null }));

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

  // ------------------------------------------------------------------ briefing
  function briefing() {
    const S = L.store, m = S.meta, c = S.counts, live = S.isLive(), past = S.isPast();
    const team = S.activeTeam(), squad = S.squad;
    const byLevel = L.advice.useLevel(squadItems(team));
    const weakest = (byLevel ? L.advice.rankByLevel(squadItems(team)) : L.advice.rank(squadItems(team))).slice(0, 3);
    const doubts = squad.filter((p) => p.avail);
    const hasPB = S.has('players', 'p_buy'), hasBacked = S.has('players', 'backed');
    // under the expected-points rules: by label, then the highest expected points; the original ladder keeps its own order
    const buys = S.players.filter((p) => (p.lab.key === 'Must have' || p.lab.key === 'Buy') && !p.inSquad)
      .sort(S.isXp() ? (a, b) => a.lab.order - b.lab.order || (L.isNum(b.level) ? b.level : -1) - (L.isNum(a.level) ? a.level : -1)
        : (a, b) => (hasPB ? (b.p_buy ?? -1) - (a.p_buy ?? -1) : 0) || (hasBacked ? b.isBacked - a.isBacked : 0) || a.lab.order - b.lab.order || (b.boxes_3wk || 0) - (a.boxes_3wk || 0) || (b.pts_3 || 0) - (a.pts_3 || 0));
    const trending = S.byLabel.get('Trending');
    const nHold = squad.filter((p) => p.lab.key === 'Hold').length, nSell = squad.filter((p) => p.lab.key === 'Sell').length;
    const when = live ? (fmt.when(m.fetched_at) ? 'updated ' + fmt.when(m.fetched_at) : 'live') : 'pulled on ' + m.pulled;
    const dGw = S.decisionGw(), rGw = S.resultsGw(), fresh = L.live.describe(), sq = ui.sq();

    const lede = past
      ? h('p.brief-lede', 'After gameweek ', h('b', String(rGw)), S.provisionalGw(rGw) ? ' (provisional)' : '', ', with decisions for gameweek ', h('b', String(dGw)), ': ',
        h('b', String(c['Must have'])), ' players were Must have, ', h('b', String(c.Buy)), ' Buy, ', h('b', String(c.Trending)), ' Trending and ', h('b', String(c.Watch)),
        ' on Watch, out of ', h('b', String(S.players.length)), ' who had played by then.', squad.length ? [' ' + sq.had + ' ', h('b', String(nHold)), ' on Hold and ', h('b', String(nSell)), ' marked Sell.'] : null)
      : h('p.brief-lede',
        dGw != null ? ['Before gameweek ', h('b', String(dGw)), ', '] : 'At the end of the season, ', h('b', String(c['Must have'])), ' players are Must have, ', h('b', String(c.Buy)), ' are Buy, ',
        h('b', String(c.Trending)), ' are Trending and ', h('b', String(c.Watch)), ' are on Watch, out of ', h('b', String(S.players.length)),
        ' who have played this season.', squad.length ? [' ' + sq.has + ' ', h('b', String(nHold)), ' on Hold and ', h('b', String(nSell)), ' marked Sell.'] : null, ' Results through gameweek ',
        h('b', String(m.results_through)),
        // the helper's note is a full sentence of its own ("Gameweek 12 results are provisional: …"), shown word for word
        m.results_provisional ? [' (provisional). ', m.results_note ? m.results_note + (/[.!?]$/.test(m.results_note) ? ' ' : '. ') : '', when.charAt(0).toUpperCase() + when.slice(1) + '.'] : [', ', when, '.']);
    const inPlay = ui.inPlayText();

    const tally = h('div.tally', { role: 'list' }, S.LABELS.map((l) =>
      h('a', { role: 'listitem', href: '#/ladder', class: l.lane === 'none' ? 'is-quiet' : null, dataset: { l: l.id }, title: l.lane === 'none' ? l.key + ': ' + l.long : 'Go to the ' + l.name + ' rung',
        on: { click: (ev) => { ev.preventDefault(); const r = document.getElementById('rung-' + l.id); if (r && r.scrollIntoView) r.scrollIntoView({ behavior: 'smooth', block: 'start' }); } } },
      h('b', String(c[l.key])), h('span', l.lane === 'none' ? (l.key === 'N' ? 'N' : l.key + ' ' + l.word) : l.name))));

    const listOf = (arr) => () => arr.map((p) => p.id);
    const pastSt = team.past;
    const squadBody = pastSt && pastSt.status === 'loading' ? ui.empty('Loading the squad for gameweek ' + rGw + '…', null)
      : pastSt && pastSt.status !== 'ok' ? ui.empty('No squad for gameweek ' + rGw + '.', pastSt.error || null)
        : weakest.length ? h('div.brief-list', { id: 'brief-weakest' }, weakest.map((x) => (x.p
          ? ui.chip(x.p, { showLabel: true, list: () => weakest.filter((y) => y.p).map((y) => y.p.id), stat: byLevel ? null : { value: x.p.last3 || fmt.dash, label: 'boxes', title: 'Boxes in each of his last three weeks' } })
          : h('div.chip.is-unknown', { dataset: { l: 'n', id: String(x.t.id) } }, h('div.chip-top', h('span.chip-name', String(x.t.player || 'Player ' + x.t.id))), h('div.chip-meta', h('span', past ? 'no games by then' : 'no games this season'))))))
          : ui.empty(sq.missing, sq.mine ? (S.unavailableReasons || {}).myteam || null : sq.team.note);
    const colSquad = h('div.brief-col',
      h('h3', h('span.brief-squad-name', sq.col), h('small', weakest.length ? 'weakest three' : 'not available')),
      squadBody,
      weakest.length ? h('p.brief-note', byLevel ? 'Weakest first: ruled out, then the fewest expected points over the next three gameweeks. ' : 'Weakest first: ruled out, then fewest boxes and points over the last three weeks. ',
        h('a', { href: L.squads.route() + '?focus=todo' }, 'See all 15')) : null,
      doubts.length ? h('p.brief-note', 'Availability: ', doubts.map((p) => p.player + ' (' + (p.avail === 'Out' ? 'out' : p.avail) + ')').join(', '), '.') : null,
      h('div.brief-actions', h('a.btn.btn-sm', { href: L.squads.route(), id: 'brief-open-squad' }, sq.open, icon('arrow')),
        h('a.btn.btn-sm.btn-quiet', { href: L.squads.route() + '?switch=1', id: 'brief-switch' }, 'Switch squad'),
        h('button.btn.btn-sm.btn-quiet', { type: 'button', id: 'brief-import', on: { click: (ev) => L.squads.openImport(ev.currentTarget) } }, icon('plus'), 'Import')));

    const top = buys.slice(0, 6);
    const colBuys = h('div.brief-col',
      h('h3', sq.buys, h('small', S.isXp() ? 'by label and expected points' : hasPB ? 'by chance of staying Buy or better' : 'by label and boxes')),
      top.length ? h('div.brief-list.two', top.map((p) => ui.chip(p, {
        showLabel: true, list: listOf(buys),
        stat: hasPB && L.isNum(p.p_buy) ? { value: fmt.pct(p.p_buy), label: 'Buy+', title: 'Chance of Buy or Must have next week' } : L.isNum(p.level) ? null : { value: fmt.num(p.pts_3), label: 'pts/g', title: 'Points a game, last 3' },
      }))) : ui.empty(sq.allOwned, null),
      buys.length > top.length ? h('a.brief-more', { href: '#/explore?labels=must,buy&own=no' },'+ ' + (buys.length - top.length) + ' more in Explore') : null,
      !hasPB ? h('p.na-hint', 'Chances of Buy and Sell: ' + ui.liveGap.toLowerCase() + '.') : null);

    const rule = ruleFor('Trending');
    const colTrend = h('div.brief-col',
      h('h3', 'Trending', h('small', fmt.plural(trending.length, 'player'))),
      trending.length ? h('div.brief-list', trending.map((p) => ui.chip(p, { list: listOf(trending) }))) : ui.empty(past ? 'No one was Trending that week.' : 'No one is Trending this week.', null),
      rule ? h('p.brief-note', 'Trending: ' + (S.isXp() ? rule.replace(/^Rising: /, '') : rule)) : null);

    // a suggested buy or an owned player who is on the list on price despite a cold run: one line, linking to why
    const coldOnes = Array.from(new Map(squad.concat(buys.slice(0, 6)).filter((p) => ui.isColdPremium(p)).map((p) => [p.id, p])).values());
    const coldLine = coldOnes.length ? h('p.brief-note#brief-cold', h('span.cold-word', 'cold'), ' On the list on price despite a cold run: ',
      coldOnes.map((p, i) => [i ? ', ' : '', h('a', { href: '#/player/' + p.id }, p.player)]), ' — see why on ' + (coldOnes.length > 1 ? 'their cards' : 'his card') + '.') : null;
    const eyebrow = past ? 'As it stood after GW' + rGw : fresh.eyebrow;
    return h('section.card.briefing', { 'aria-labelledby': 'brief-title', class: past ? 'is-past' : null },
      h('div.brief-head', h('div', h('p.eyebrow#brief-eyebrow', { class: !past && fresh.tone === 'warn' ? 'is-warn' : null }, eyebrow),
        h('h2#brief-title', dGw != null ? 'Gameweek ' + dGw + ' briefing' : 'Final ladder of the season'), lede, ui.eliteHeadline('brief-elite'), ui.modelSwitch('ladder-model'),
        inPlay ? h('p.brief-inplay#brief-inplay', icon('clock'), h('span', inPlay)) : null), tally),
      hindsightStrip(),
      h('div.brief-grid', colSquad, colBuys, colTrend), coldLine);
  }

  // ------------------------------------------------------------------ board
  function filterBar(rerender) {
    const S = L.store;
    const seg = h('div.seg', { role: 'group', 'aria-label': 'Position' }, [['all', 'All'], ['GKP', 'GK'], ['DEF', 'DEF'], ['MID', 'MID'], ['FWD', 'FWD']].map(([v, t]) =>
      h('button', { type: 'button', 'aria-pressed': String(state.pos === v), dataset: { pos: v }, on: { click: () => { state.pos = v; rerender(); } } }, t)));
    const team = h('select.select', { 'aria-label': 'Club', id: 'board-team', on: { change: (e) => { state.team = e.target.value; rerender(); } } },
      h('option', { value: 'all' }, 'All clubs'), S.teams.map((t) => h('option', { value: t }, t)));
    team.value = state.team;
    const q = h('input.input', { type: 'search', id: 'board-q', placeholder: 'Filter the board by name', 'aria-label': 'Filter the board by player name', value: state.q,
      on: { input: L.debounce((e) => { state.q = e.target.value; rerender(true); }, 120) } });
    const mine = h('button.toggle', { type: 'button', 'aria-pressed': String(state.mine), id: 'board-mine', on: { click: () => { state.mine = !state.mine; rerender(); } } }, icon('shirt'), ui.sq().toggle);
    const shown = S.BOARD.reduce((n, l) => n + filtered(S.byLabel.get(l.key)).length, 0);
    const total = S.BOARD.reduce((n, l) => n + S.byLabel.get(l.key).length, 0);
    return h('div.board-bar', seg, team, q, mine, h('span.grow'), h('span.count', { id: 'board-count', 'aria-live': 'polite' }, shown === total ? total + ' players on the board' : shown + ' of ' + total + ' players match'));
  }

  function rung(l) {
    const S = L.store, all = S.byLabel.get(l.key), list = filtered(all);
    const rule = ruleFor(l.key);
    const limit = isPhone() && !state.open.has(l.key) && list.length > PHONE_MAX + 2 ? PHONE_MAX : list.length;
    return h('div.rung', { id: 'rung-' + l.id, dataset: { l: l.id, label: l.key } },
      h('div.rung-head',
        h('h3.rung-name', ui.badge(l, { short: true }), l.name),
        h('span.rung-count', { dataset: { count: String(list.length) } }, list.length === all.length ? String(all.length) : list.length + ' of ' + all.length),
        rule ? h('p.rung-rule', { title: l.name + ': ' + rule }, rule) : null),
      list.length ? h('div.rung-chips', list.slice(0, limit).map((p) => ui.chip(p, { list: boardList })))
        : h('p.rung-empty', all.length ? 'No ' + l.name + ' player matches these filters.' : 'No one is ' + l.name + (S.isPast() ? ' that week.' : ' this week.')),
      limit < list.length ? h('button.btn.btn-sm.rung-more', { type: 'button', on: { click: () => { state.open.add(l.key); L.app.rerender(); } } }, 'Show all ' + list.length) : null);
  }

  // the two quiet rungs at the bottom: N ("nothing to act on") and "–", the app's split of N
  function quietRung(l) {
    const S = L.store, n = S.counts[l.key];
    const text = S.isXp() ? (ruleFor(l.key) ? l.key + ': ' + ruleFor(l.key) : '')
      : l.key === 'N' ? (ruleFor('N') ? 'N: ' + ruleFor('N') : '') : '0 or 1 boxes this week, or no recent games. The app’s split of N, not a ladder state.';
    return h('a.rung-n', { href: '#/explore?labels=' + l.id, dataset: { l: l.id }, id: 'rung-' + l.id },
      ui.badge(l, { short: true }), h('b', l.key === 'N' ? 'Nothing to act on' : l.key), h('span.n-count', '· ' + n),
      h('span.faint', { class: 'rung-rule' }, text),
      h('span.go', 'Browse in Explore', icon('arrow')));
  }

  function board() {
    const S = L.store, climb = S.LABELS.filter((l) => l.lane === 'climb'), slide = S.LABELS.filter((l) => l.lane === 'slide');
    return h('section.board', { 'aria-label': 'The ladder' },
      h('div.card.lane.climb',
        h('div.lane-title', icon('up', 'top'), h('span', 'Climbing')), h('div.rails', { 'aria-hidden': 'true' }),
        climb.map(rung)),
      h('div.card.lane.slide',
        h('div.lane-title', h('span', 'Sliding'), icon('down', 'bot')), h('div.slide-art', { 'aria-hidden': 'true' }),
        slide.map(rung)),
      h('div.quiet-rungs', S.LABELS.filter((l) => l.lane === 'none').map(quietRung)));
  }

  function legendRow() {
    return h('div.board-legend', { 'aria-label': 'How to read a player card' },
      h('span', ui.pips([true, true, true, true, false, false]), 'Six boxes, latest week (filled = ticked)'),
      h('span', h('span.move.move-rose', icon('up'), 'Up'), h('span.move.move-fell', icon('down'), 'Down'), h('span.move.move-new', icon('dot'), 'New'), 'vs last week'),
      h('span', h('span.flag.flag-yours', icon('shirt')), ui.sq().flag),
      h('span', h('span.flag.flag-backed', icon('shield')), 'Backed by proven managers'),
      h('span', h('span.flag.flag-avail', icon('alert')), 'Availability doubt'),
      h('span', h('span.fx', 'OPP (H)', h('span.fx-meter', h('i.on'), h('i.on'), h('i'))), 'Next opponent: more bars = harder'),
      L.store.isPast() ? h('span', h('span.hind', '→ 7'), 'What happened next: points in GW' + L.store.decisionGw()) : null);
  }

  function rules() {
    const t = L.store.text, S = L.store;
    if (S.isXp()) {
      const comb = S.isCombined(), m = S.xpInfo() || {}, lf = ui.labelFigures(), figs = lf ? lf.figs : {}, from = lf ? lf.from : '';
      const rules = ui.v5Rules() || {}, card = m.card && typeof m.card === 'object' ? m.card : null;
      return h('details.rules#rules-v5', h('summary', 'How a player gets his label (' + ui.modelName(S.model).toLowerCase() + ')'),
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
    return h('details.rules', h('summary', 'How a player gets his label'),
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
    wrap.append(briefing(), boardHost);
    root.append(wrap);
    paint();
  }

  L.views = L.views || {};
  L.views.ladder = {
    title: 'Ladder',
    sub: () => {
      const S = L.store;
      if (S.isPast()) return 'As it stood after gameweek ' + S.resultsGw() + ', with decisions for gameweek ' + S.decisionGw();
      return S.decisionGw() != null ? 'Labels for gameweek ' + S.decisionGw() + ', every labelled player by rung' : 'Season finished · results through GW' + S.meta.results_through;
    },
    render, state, boardList,
  };
})();

/* Players, the table (the other half is the board, views/ladder.js): every player in one table. Search, label/club/position/price filters, sortable columns,
   sticky header, row opens the player. A compare tray holds up to three players side by side. */
(function () {
  'use strict';
  const L = window.Ladder;
  const { h, icon, fmt, ui } = L;
  const ALL = () => L.store.LABELS.map((l) => l.id);
  const PRICES = [3.5, 4, 4.5, 5, 5.5, 6, 6.5, 7, 7.5, 8, 8.5, 9, 10, 11, 12, 13, 14, 16];
  const state = { q: '', labels: new Set(), pos: 'all', team: 'all', pmin: 0, pmax: 99, own: 'all', cold: false, elite: 'all', all: false, sort: { key: 'label', dir: 1 } };
  // the top managers' figures: latest deadline only (not for a past gameweek)
  const ELITE_F = ['core', 'rising', 'dropping', 'watch'];
  const hasEliteCols = () => L.store.hasElite() && !L.store.isPast();
  const ELITE_RANK = { Core: 0, 'Core, falling': 1, Rising: 2, Dropping: 3 };
  function eliteMatch(p) {
    if (state.elite === 'all' || !hasEliteCols()) return true;
    const S = L.store, lab = S.eliteLabelOf(p, 'all');
    if (state.elite === 'core') return S.eliteIsCore(p, 'all');
    if (state.elite === 'rising') return lab === 'Rising' || (S.eliteIsCore(p, 'all') && (S.eliteOf(p, 'all') || {}).weeks_core === 1);
    if (state.elite === 'dropping') return lab === 'Dropping' || lab === 'Core, falling';
    return ui.isEliteWatch(S.eliteWatch(p));
  }
  function eliteCell(p) {
    const S = L.store, lab = S.eliteLabelOf(p, 'all'), w = S.eliteWatch(p);
    return h('span.elite-cell', lab ? ui.eliteBadge(lab) : null, ui.isEliteWatch(w) ? ui.eliteWatchBadge('watch') : null, !lab && !ui.isEliteWatch(w) ? h('span.faint', fmt.dash) : null);
  }
  const hasCold = () => L.store.players.some((p) => p.cold_premium === true);
  const PHONE_ROWS = 40;
  const isPhone = () => (window.innerWidth || 1024) <= 760;
  const week = (p, n) => (Array.isArray(p.xp_weeks) && p.xp_weeks.length ? L.sum(p.xp_weeks.slice(0, n), (w) => (w && L.isNum(w.points) ? w.points : 0)) : null);
  const num = (v) => (L.isNum(v) ? fmt.num(v) : h('span.faint', fmt.dash));
  const MOVE_RANK = { rose: 0, new: 1, steady: 2, fell: 3 };

  const compare = {
    ids: (L.storage.get('ladder-compare', []) || []).filter((x) => typeof x === 'number').slice(0, 3),
    has(id) { return this.ids.includes(id); },
    toggle(id) {
      if (this.has(id)) this.ids = this.ids.filter((x) => x !== id);
      else { if (this.ids.length >= 3) { L.app.toast('The compare tray holds three players. Remove one first.'); return false; } this.ids = this.ids.concat(id); }
      L.storage.set('ladder-compare', this.ids);
      return true;
    },
    clear() { this.ids = []; L.storage.set('ladder-compare', this.ids); },
  };

  function rungIndex() { const m = new Map(); for (const list of L.store.byLabel.values()) list.forEach((p, i) => m.set(p.id, i)); return m; }
  function columns() {
    const S = L.store, ri = rungIndex();
    const cols = [
      { key: 'player', label: 'Player', l: true, sort: (p) => p.key, cell: (p) => playerCell(p) },
      { key: 'label', label: 'Label', l: true, sort: (p) => p.lab.order * 10000 + (ri.get(p.id) || 0), cell: (p) => ui.badge(p.lab, { short: isPhone() }) },
      // the combined score, week by week: this gameweek, the next three (what the labels go by) and six (what the plan goes by)
      { key: 'xp1', comb: true, label: 'GW' + S.decisionGw(), title: 'Expected points in gameweek ' + S.decisionGw(), sort: (p) => week(p, 1), cell: (p) => num(week(p, 1)) },
      { key: 'xp3', comb: true, label: 'Next 3', title: 'Expected points over the next three gameweeks', sort: (p) => p.level, cell: (p) => (L.isNum(p.level) ? h('b', fmt.num(p.level)) : num(null)) },
      { key: 'xp6', comb: true, label: 'Next 6', title: 'Expected points over the next six gameweeks', sort: (p) => week(p, 6), cell: (p) => num(week(p, 6)) },
      { key: 'xpw', comb: true, l: true, label: 'Week by week', title: 'Expected points in each of the next six gameweeks', sort: (p) => week(p, 6), cell: (p) => ui.weekBars(p) || num(null) },
      { key: 'move', label: 'Move', l: true, title: 'Label change since last week', sort: (p) => (p.move ? MOVE_RANK[p.move] : 9), cell: (p) => ui.move(p) || h('span.faint', fmt.dash) },
      { key: 'elite_own', elite: true, label: 'Top ' + S.eliteGroupName().replace(/^the top /, '').replace(/ managers$/, ''), title: 'Owned ' + S.eliteOfWhom().replace(/^of /, 'by ') + ' at the latest deadline (one deadline old)', sort: (p) => { const e = S.eliteOf(p, 'all'); return e && L.isNum(e.own) ? e.own : null; },
        cell: (p) => { const e = S.eliteOf(p, 'all'); return e && L.isNum(e.own) ? ui.elitePct(e.own) : h('span.faint', fmt.dash); } },
      { key: 'elite_change', elite: true, label: 'Top Δ', title: 'Change in their ownership at the latest deadline, in percentage points', sort: (p) => { const e = S.eliteOf(p, 'all'); return e && L.isNum(e.change) ? e.change : null; },
        cell: (p) => { const e = S.eliteOf(p, 'all'); return (e && ui.eliteChange(e.change)) || h('span.faint', fmt.dash); } },
      { key: 'elite_label', elite: true, l: true, label: 'Top managers', title: 'Observed at the latest deadline (solid): Core, Rising, Dropping. Prediction (dashed): Watch',
        sort: (p) => { const lab = S.eliteLabelOf(p, 'all'); return lab ? ELITE_RANK[lab] : ui.isEliteWatch(S.eliteWatch(p)) ? 4 : null; }, cell: (p) => eliteCell(p) },
      { key: 'boxes', old: true, label: 'Boxes', l: true, title: 'The six boxes after the latest week', sort: (p) => (p.pips ? p.boxes : -1), cell: (p) => ui.pips(p.pips) },
      { key: 'last3', old: true, label: 'Last 3 weeks', title: 'Boxes in each of the last three weeks', sort: (p) => (p.last3 ? p.boxes_3wk : -1), cell: (p) => p.last3 || fmt.dash },
      { key: 'price', label: '£m', sort: (p) => p.price, cell: (p) => fmt.num(p.price) },
      { key: 'total_points', label: 'Points', title: 'Points this season', sort: (p) => p.total_points, cell: (p) => fmt.int(p.total_points) },
      { key: 'pts_3', label: 'Pts/g, last 3', sort: (p) => p.pts_3, cell: (p) => fmt.num(p.pts_3) },
      { key: 'last6', last6: true, label: 'Pts/g, last 6', title: 'Points a game over his last six games', sort: (p) => p.last6_ppg, cell: (p) => (L.isNum(p.last6_ppg) ? fmt.num(p.last6_ppg) : h('span.faint', fmt.dash)) },
      // the level (both rule sets): expected points over the next three, with the rank in his position; value; form
      { key: 'level', old: true, level: true, label: 'xP ≈ next 3', title: 'Expected points over the next three gameweeks, approximate (rank in his position): it ranks players well; the figure itself can be about a point off', sort: (p) => p.level,
        cell: (p) => (L.isNum(p.level) ? h('span.xp-cell', fmt.num(p.level), L.isNum(p.level_rank_pos) ? h('small', '#' + p.level_rank_pos) : null) : h('span.faint', fmt.dash)) },
      { key: 'value', level: true, label: 'Value', title: 'Expected points over the next three against other secure starters of his position and price', sort: (p) => p.value,
        cell: (p) => (L.isNum(p.value) ? fmt.signed(p.value) : h('span.faint', { title: p.secure_starter === false ? 'Not a secure starter' : null }, fmt.dash)) },
      { key: 'form', old: true, level: true, label: 'Form', title: 'Points over his last three gameweeks against his level three gameweeks earlier (display only: in the study it added almost nothing detectable once the level is known)',
        sort: (p) => (p.form && L.isNum(p.form.delta) ? p.form.delta : null),
        cell: (p) => (p.form && p.form.category ? h('span.form-tag', { dataset: { form: p.form.category }, title: L.isNum(p.form.delta) ? fmt.signed(p.form.delta) + ' points against his level three gameweeks earlier' : null }, p.form.category,
          L.isNum(p.form.delta) ? h('span.sr-only', ', ' + fmt.signed(p.form.delta) + ' points') : null) : h('span.faint', fmt.dash)) },
      { key: 'p_buy', field: 'p_buy', label: 'Buy+ next wk', title: 'Chance of Buy or Must have next week', sort: (p) => p.p_buy, cell: (p) => fmt.pct(p.p_buy) },
      { key: 'p_sell', field: 'p_sell', label: 'Sell next wk', title: 'Chance of Sell next week (Buy, Must have and Hold only)', sort: (p) => (['Buy', 'Must have', 'Hold'].includes(p.lab.key) ? p.p_sell : null), cell: (p) => (['Buy', 'Must have', 'Hold'].includes(p.lab.key) ? fmt.pct(p.p_sell) : fmt.dash) },
      { key: 'own_all', field: 'own_all', label: 'Owned', title: 'Owned by all managers', sort: (p) => p.own_all, cell: (p) => fmt.pct(p.own_all, 1) },
      { key: 'proven_now', field: 'proven_now', label: 'Proven', title: 'Owned by proven managers', sort: (p) => p.proven_now, cell: (p) => fmt.pct(p.proven_now, 1) },
      { key: 'gap', field: 'gap', label: 'Gap', title: 'Proven managers minus everyone, in points', sort: (p) => p.gap, cell: (p) => fmt.signed(p.gap) },
      { key: 'next', label: 'Next', l: true, title: 'Next opponent and how hard', sort: (p) => (p.fx ? (S.EASE_RANK[p.fx.ease] || 2) : 9), cell: (p) => ui.fx(p.fx, { empty: true }) },
    ];
    // past gameweeks: what happened next, set apart in its own column
    if (S.isPast()) cols.push({ key: 'pts_next', label: 'Then: GW' + S.decisionGw(), hind: true, title: 'What happened next: points scored in GW' + S.decisionGw(), sort: (p) => p.pts_next, cell: (p) => (L.isNum(p.pts_next) ? ui.hind(p) : h('span.faint', fmt.dash)) });
    const lv = S.hasLevel(), l6 = S.players.some((p) => L.isNum(p.last6_ppg)), comb = S.isCombined(), weeks = comb && S.players.some((p) => week(p, 1) != null);
    return cols.filter((c) => (!c.comb || (weeks && c.comb)) && (!c.old || !weeks) && (!c.field || S.has('players', c.field)) && (!c.level || lv) && (!c.last6 || l6) && (!c.elite || hasEliteCols()));
  }
  // the columns not shown and why: [data gaps], plus the original ladder's chances while the expected-points rules are on
  function hiddenColumns() {
    const S = L.store, names = { p_buy: 'chance of Buy', p_sell: 'chance of Sell', own_all: 'owned by everyone', proven_now: 'proven-manager ownership', gap: 'proven minus everyone' };
    const v1only = (f) => S.isXp() && S.V1_ONLY.includes(f) && !S.unavailable.has('players.' + f) && !(S.isPast() && f !== 'backed');
    const out = Object.keys(names).filter((f) => !S.has('players', f) && !v1only(f)).map((f) => names[f]);
    if (S.isPast()) out.push('availability');
    return out;
  }
  function v1OnlyHidden() {
    const S = L.store;
    if (!S.isXp() || S.isPast()) return [];
    return ['p_buy', 'p_sell'].filter((f) => !S.unavailable.has('players.' + f)).map((f) => (f === 'p_buy' ? 'chance of Buy' : 'chance of Sell'));
  }

  function playerCell(p) {
    const box = h('input.cmp-box', { type: 'checkbox', 'aria-label': 'Compare ' + p.player, checked: compare.has(p.id), dataset: { id: String(p.id) } });
    box.addEventListener('click', (ev) => { ev.stopPropagation(); if (!compare.toggle(p.id)) box.checked = false; paintTray(); });
    return h('div.pcell', box, h('span.chip-kit', L.kit(p.team)), h('span', h('a.pcell-name', { href: '#/player/' + p.id, title: p.player, on: { click: (ev) => { ev.stopPropagation(); L.nav.setList(current().map((x) => x.id)); } } }, p.player),
      h('span.pcell-meta', p.team + ' · ' + p.pos, ui.coldTag(p) ? [' ', ui.coldTag(p)] : null)), ui.flags(p));
  }

  function current() {
    const S = L.store, q = L.norm(state.q), labels = state.labels.size ? state.labels : new Set(ALL());
    const col = columns().find((c) => c.key === state.sort.key) || columns()[1];
    return S.players.filter((p) => labels.has(p.lab.id) && (state.pos === 'all' || p.pos === state.pos) && (state.team === 'all' || p.team === state.team)
      && p.price >= state.pmin && p.price <= state.pmax && (state.own === 'all' || (state.own === 'yes') === p.inSquad) && (!state.cold || p.cold_premium === true) && eliteMatch(p)
      && (!q || p.key.includes(q) || p.teamKey === q))
      .sort((a, b) => {
        const x = col.sort(a), y = col.sort(b);
        if (x == null && y == null) return 0;
        if (x == null) return 1;
        if (y == null) return -1;
        return (x < y ? -1 : x > y ? 1 : 0) * state.sort.dir || a.lab.order - b.lab.order;
      });
  }

  // query from the route (#/explore?labels=must,buy&own=no) replaces the filters
  function applyQuery(query) {
    if (!query || !Object.keys(query).length) return;
    state.q = query.q || ''; state.pos = query.pos || 'all'; state.team = query.team || 'all'; state.own = ['yes', 'no'].includes(query.own) ? query.own : 'all';
    state.labels = new Set((query.labels || '').split(',').filter((x) => ALL().includes(x)));
    state.cold = query.cold === '1';
    state.elite = ELITE_F.includes(query.elite) ? query.elite : 'all';
    state.pmin = 0; state.pmax = 99;
  }

  let refs = {};
  function paintTable() {
    const cols = columns(), rows = current();
    const thead = h('thead', h('tr', cols.map((c, i) => {
      const sorted = state.sort.key === c.key;
      return h('th', { class: [c.l || i === 0 ? 'l' : '', c.hind ? 'is-hind' : ''].join(' ').trim() || null, scope: 'col', title: c.title || null, 'aria-sort': sorted ? (state.sort.dir > 0 ? 'ascending' : 'descending') : null },
        h('button.sort-btn', { type: 'button', dataset: { sort: c.key }, on: { click: () => { state.sort = { key: c.key, dir: sorted ? -state.sort.dir : (['player', 'label', 'move', 'next'].includes(c.key) ? 1 : -1) }; paintTable(); } } },
          c.label, icon('sort')));
    })));
    const tbody = h('tbody'), limit = isPhone() && !state.all && rows.length > PHONE_ROWS + 10 ? PHONE_ROWS : rows.length;
    const frag = document.createDocumentFragment();
    for (const p of rows.slice(0, limit)) {
      const tr = h('tr', { class: p.inSquad ? 'is-yours' : null, dataset: { id: String(p.id), l: p.lab.id }, tabindex: '0' }, cols.map((c, i) => h('td', { class: [c.l || i === 0 ? 'l' : '', c.hind ? 'is-hind' : ''].join(' ').trim() || null }, c.cell(p))));
      frag.appendChild(tr);
    }
    tbody.appendChild(frag);
    const open = (tr) => { L.nav.setList(rows.map((p) => p.id)); L.nav.openPlayer(Number(tr.dataset.id)); };
    tbody.addEventListener('click', (ev) => { const tr = ev.target.closest('tr[data-id]'); if (tr && !ev.target.closest('a,input,button')) open(tr); });
    tbody.addEventListener('keydown', (ev) => { if (ev.key === 'Enter' && ev.target.matches('tr[data-id]')) open(ev.target); });
    L.clear(refs.table).append(rows.length ? h('table.table.xtable', { id: 'xtable' }, thead, tbody) : h('div', { style: { padding: '18px' } }, ui.empty('No players match these filters.', 'Clear a filter or widen the price range.', h('button.btn.btn-sm', { type: 'button', on: { click: reset } }, 'Reset filters'))),
      limit < rows.length ? h('button.btn.xtable-all', { type: 'button', on: { click: () => { state.all = true; paintTable(); } } }, 'Show all ' + rows.length) : document.createComment(''));
    const hidden = hiddenColumns();
    const gap = ui.levelGap(), v1 = v1OnlyHidden();
    L.append(L.clear(refs.count), [h('span', 'Showing ', h('b', { id: 'x-count' }, String(rows.length)), ' of ' + L.store.players.length + ' players'),
      hidden.length && !L.store.isCombined() ? h('span.na-hint', (L.store.isPast() ? 'Not known for past gameweeks: ' : 'Hidden in live data: ') + hidden.join(', ')) : null,
      v1.length ? h('span.na-hint#x-v1-hidden', 'Original ladder only, not shown with the expected-points rules: ' + v1.join(', ')) : null,
      gap ? h('span.na-hint#x-level-hidden', gap) : null]);
  }
  function reset() { state.q = ''; state.labels = new Set(); state.pos = 'all'; state.team = 'all'; state.pmin = 0; state.pmax = 99; state.own = 'all'; state.cold = false; state.elite = 'all'; L.app.rerender(); }

  function paintTray() {
    if (!refs.tray) return;
    const S = L.store, ids = compare.ids;
    L.clear(refs.tray);
    refs.tray.hidden = !ids.length;
    if (!ids.length) return;
    L.append(refs.tray, [h('span.field-label', 'Compare'), [0, 1, 2].map((i) => {
      const p = S.byId.get(ids[i]);
      if (!ids[i]) return h('span.tray-slot.is-empty', 'Empty slot');
      return h('span.tray-slot', { dataset: { l: p ? p.lab.id : 'n' } }, p ? ui.badge(p.lab, { short: true }) : null, p ? p.player : 'Unknown player',
        h('button', { type: 'button', 'aria-label': 'Remove ' + (p ? p.player : 'player') + ' from compare', on: { click: () => { compare.toggle(ids[i]); paintTray(); paintTable(); } } }, '×'));
    }), h('span', { style: { flex: '1 1 auto' } }),
    h('button.btn.btn-quiet.btn-sm', { type: 'button', on: { click: () => { compare.clear(); paintTray(); paintTable(); } } }, 'Clear'),
    h('button.btn.btn-primary', { type: 'button', id: 'open-compare', disabled: ids.length < 2, on: { click: openCompare } }, icon('compare'), 'Compare ' + ids.length)]);
  }

  function openCompare() {
    const S = L.store, ps = compare.ids.map((id) => S.byId.get(id)).filter(Boolean);
    if (ps.length < 2) return;
    const yMax = Math.max(10, ...ps.flatMap((p) => (S.gwById.get(p.id) || []).map((r) => r.pts)));
    const close = () => { root.remove(); document.removeEventListener('keydown', onKey, true); if (opener && opener.focus) opener.focus(); };
    const onKey = (ev) => { if (ev.key === 'Escape') { ev.stopPropagation(); close(); } };
    const opener = document.activeElement;
    const hasPB = S.has('players', 'p_buy'), hasPS = S.has('players', 'p_sell'), hasPro = S.has('players', 'proven_now'), lv = ps.some((p) => L.isNum(p.level));
    const kv = (p) => h('dl.cmp-kv',
      [lv ? ['Expected points, next 3', L.isNum(p.level) ? fmt.num(p.level) + (L.isNum(p.level_rank_pos) ? ' (' + ui.ordinal(p.level_rank_pos) + ' ' + p.pos + ')' : '') : fmt.dash] : null,
        lv ? ['Value', L.isNum(p.value) ? fmt.signed(p.value) : fmt.dash] : null,
        lv ? ['Form', p.form && p.form.category ? p.form.category + (L.isNum(p.form.delta) ? ' (' + fmt.signed(p.form.delta) + ')' : '') : fmt.dash] : null,
        S.isXp() ? null : ['Chance of Buy+ next week', hasPB ? fmt.pct(p.p_buy) : fmt.dash], S.isXp() ? null : ['Chance of Sell next week', hasPS && ['Buy', 'Must have', 'Hold'].includes(p.lab.key) ? fmt.pct(p.p_sell) : fmt.dash],
        ['Points this season', fmt.int(p.total_points)], ['Points a game, last 3', fmt.num(p.pts_3)], ['Boxes, last 3 weeks', p.last3 || fmt.dash],
        ['Owned by everyone', fmt.pct(p.own_all, 1)], ['Owned by proven managers', hasPro ? fmt.pct(p.proven_now, 1) : fmt.dash], ['Next', p.fx ? (p.fx.ease ? p.fx.ease + ': ' : '') + p.fx.text : fmt.dash]]
        .filter(Boolean).map(([k, v]) => [h('dt', k), h('dd', v)]));
    const grid = h('div.compare-grid', { style: { 'grid-template-columns': 'repeat(' + ps.length + ', minmax(0, 1fr))' } });
    const sheet = h('div.sheet', { role: 'dialog', 'aria-modal': 'true', 'aria-labelledby': 'cmp-title' },
      h('div.card-head', h('div', h('h2.card-title#cmp-title', 'Compare'), h('p.card-sub', 'Points charts share one scale.')), h('button.btn.btn-icon.btn-quiet', { type: 'button', 'aria-label': 'Close compare', id: 'cmp-close', on: { click: close } }, icon('close'))),
      grid);
    const root = h('div.sheet-root', { id: 'compare' }, h('div.drawer-backdrop', { on: { click: close } }), sheet);
    document.body.append(root);
    if (window.innerWidth <= 760) grid.style.gridTemplateColumns = 'minmax(0, 1fr)';
    for (const p of ps) {
      grid.append(h('div.cmp-col', { dataset: { l: p.lab.id, id: String(p.id) } },
        h('div', h('h3', h('a', { href: '#/player/' + p.id, on: { click: close } }, p.player)), h('p.card-sub', p.team + ' · ' + p.pos + ' · ' + fmt.price(p.price))),
        h('div', { style: { display: 'flex', gap: '10px', 'align-items': 'center', 'flex-wrap': 'wrap' } }, ui.badge(p.lab), ui.pips(p.pips, { lg: true }), ui.move(p)),
        h('div', h('p.field-label', 'Label after each of the last five weeks'), ui.labelPath(p)),
        kv(p),
        lv ? h('div.cmp-level', h('p.field-label', 'Why this level'), ui.levelCard(p, { compact: true }) || h('p.caption', 'No expected points for him.')) : null,
        L.charts.chart('chart-cmp', (el, w) => L.charts.points(el, w, { rows: S.gwById.get(p.id) || [], yMax, aria: 'Points by gameweek for ' + p.player }), 320)));
    }
    L.charts.resize();
    document.addEventListener('keydown', onKey, true);
    const btn = document.getElementById('cmp-close'); if (btn) btn.focus();
  }

  function render(root, route) {
    const S = L.store;
    applyQuery(route && route.query);
    const v = h('div.view');
    root.append(v);
    const q = h('input.input', { type: 'search', id: 'x-q', placeholder: 'Search players or clubs', 'aria-label': 'Search players', value: state.q,
      on: { input: L.debounce((e) => { state.q = e.target.value; paintTable(); }, 100) } });
    const seg = h('div.seg', { role: 'group', 'aria-label': 'Position' }, [['all', 'All'], ['GKP', 'GK'], ['DEF', 'DEF'], ['MID', 'MID'], ['FWD', 'FWD']].map(([val, t]) =>
      h('button', { type: 'button', 'aria-pressed': String(state.pos === val), dataset: { pos: val }, on: { click: (e) => { state.pos = val; seg.querySelectorAll('button').forEach((b) => b.setAttribute('aria-pressed', String(b === e.currentTarget))); paintTable(); } } }, t)));
    const team = h('select.select', { id: 'x-team', 'aria-label': 'Club', on: { change: (e) => { state.team = e.target.value; paintTable(); } } }, h('option', { value: 'all' }, 'All clubs'), S.teams.map((t) => h('option', { value: t }, t)));
    team.value = state.team;
    const priceSel = (id, val, label, opts) => { const s = h('select.select', { id, 'aria-label': label, on: { change: (e) => { state[id === 'x-pmin' ? 'pmin' : 'pmax'] = Number(e.target.value); paintTable(); } } }, opts); s.value = String(val); return s; };
    const pmin = priceSel('x-pmin', state.pmin, 'Lowest price', [h('option', { value: '0' }, 'Any')].concat(PRICES.slice(0, -1).map((v2) => h('option', { value: String(v2) }, '£' + v2.toFixed(1)))));
    const pmax = priceSel('x-pmax', state.pmax, 'Highest price', [h('option', { value: '99' }, 'Any')].concat(PRICES.slice(1).map((v2) => h('option', { value: String(v2) }, '£' + v2.toFixed(1)))));
    const own = h('select.select', { id: 'x-own', 'aria-label': 'Squad', on: { change: (e) => { state.own = e.target.value; paintTable(); } } },
      h('option', { value: 'all' }, 'Everyone'), h('option', { value: 'yes' }, ui.sq().yes), h('option', { value: 'no' }, ui.sq().no));
    own.value = state.own;
    const toggles = h('div.label-toggles', { role: 'group', 'aria-label': 'Labels' }, S.LABELS.map((l) => h('button.ltog', { type: 'button', dataset: { l: l.id }, 'aria-pressed': String(state.labels.has(l.id)),
      title: l.lane === 'none' ? l.key + ': ' + l.long : state.labels.size ? null : 'Show only ' + l.name,
      on: { click: (e) => { if (state.labels.has(l.id)) state.labels.delete(l.id); else state.labels.add(l.id); e.currentTarget.setAttribute('aria-pressed', String(state.labels.has(l.id))); paintTable(); } } },
    h('span.badge-k', l.letter), l.lane === 'none' ? (l.key === 'N' ? 'N' : h('span.sr-only', l.sr)) : l.name, h('small', String(S.counts[l.key])))));
    refs = { table: h('div.table-wrap.xtable-wrap'), count: h('div.result-line', { 'aria-live': 'polite' }), tray: h('div.tray', { id: 'tray', hidden: true }) };
    // expensive players on a bad run: only when the data flags any
    const cold = hasCold() ? h('button.btn.btn-sm#x-cold', { type: 'button', 'aria-pressed': String(state.cold), title: 'Show only expensive players on a cold run who stay on the list on price',
      on: { click: (e) => { state.cold = !state.cold; e.currentTarget.setAttribute('aria-pressed', String(state.cold)); paintTable(); } } }, 'Cold premium') : null;
    // the top managers' labels (observed) and Watch (a prediction): only with their data, latest deadline
    const elite = hasEliteCols() ? h('select.select', { id: 'x-elite', 'aria-label': 'Top managers', on: { change: (e) => { state.elite = e.target.value; paintTable(); } } },
      h('option', { value: 'all' }, 'Top managers: any'), h('option', { value: 'core' }, 'Core'), h('option', { value: 'rising' }, 'Rising'), h('option', { value: 'dropping' }, 'Dropping'), h('option', { value: 'watch' }, 'Watch (prediction)')) : null;
    if (elite) elite.value = state.elite;
    const extra = h('div.filters-extra', seg, team, h('span.price-range', '£', pmin, 'to', pmax), own, elite, cold, h('button.btn.btn-quiet.btn-sm', { type: 'button', on: { click: reset } }, 'Reset'));
    const more = h('button.btn.filters-toggle', { type: 'button', 'aria-expanded': 'false', 'aria-controls': 'x-extra', on: { click: () => { const open = !extra.classList.contains('is-open'); extra.classList.toggle('is-open', open); more.setAttribute('aria-expanded', String(open)); } } }, 'Filters');
    extra.id = 'x-extra';
    v.append(h('header.page-head', h('div.page-row', h('p.page-lede', isPhone() ? 'Every player who has played this season. Tap a column to sort by it, or a player for the whole story.' : 'Every player who has played this season. Sort by any column, tick up to three to compare, open one for the whole story.'), ui.playersSwitch('table'))),
      h('div.filters', q, more, extra), toggles, refs.count, refs.table, refs.tray);
    paintTable();
    paintTray();
  }

  L.views = L.views || {};
  L.views.explore = { title: 'Players', sub: () => 'All ' + L.store.players.length + ' who have played this season', render, state, compare, current };
})();

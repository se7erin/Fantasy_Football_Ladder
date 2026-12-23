/* App shell: hash router (#/squad This week, #/ladder and #/explore Players, #/season, #/top, #/evidence How it works,
   #/player/<id>), the player drawer, status pill, global search (/), theme toggle, keyboard shortcuts and toasts. */
(function () {
  'use strict';
  const L = window.Ladder;
  const { h, icon, fmt } = L;
  const VIEWS = ['squad', 'ladder', 'season', 'top', 'evidence', 'explore'];        // the first five have the keys 1 to 5
  const homeView = () => 'squad';
  const NAV_OF = { explore: 'ladder' };                 // the table is the other half of Players
  const cur = { base: null, baseQuery: '', baseEntry: null, player: null, enteredFromBase: false, lastView: null };
  const $ = (id) => document.getElementById(id);

  // ------------------------------------------------------------------ routing
  function parse(hash) {
    const raw = String(hash || '').replace(/^#\/?/, '');
    const [path, qs = ''] = raw.split('?');
    const parts = path.split('/').filter(Boolean);
    const query = {};
    for (const kv of qs.split('&')) { if (!kv) continue; const i = kv.indexOf('='); const k = decodeURIComponent(i < 0 ? kv : kv.slice(0, i)); query[k] = i < 0 ? '' : decodeURIComponent(kv.slice(i + 1)); }
    if (parts[0] === 'player' && /^\d+$/.test(parts[1] || '')) return { view: 'player', id: Number(parts[1]), query, qs };
    if (parts[0] === 'squad' && /^\d+$/.test(parts[1] || '')) return { view: 'squad', entry: Number(parts[1]), query, qs };
    if (!parts.length) return { view: homeView(), query, qs, home: true };
    if (VIEWS.includes(parts[0])) return { view: parts[0], query, qs };
    return { view: homeView(), query: {}, qs: '', unknown: raw };
  }

  // An app hash with the gameweek parameter set (gw) or dropped (null): every view takes ?gw=<n>, absent = latest.
  // An app hash with the app-wide state in it: the gameweek being viewed (gw) and an explicit choice of rules
  // (model=v1, model=v5 or model=combined). Absent means the latest gameweek and the default rules (or the ones remembered).
  const curGw = () => (L.store.gw != null ? L.store.gw : L.store.pendingGw);
  const curModel = () => { const m = parse(window.location.hash).query.model; return L.store.MODELS.includes(m) ? m : null; };
  function withState(hash, { gw = curGw(), model = curModel() } = {}) {
    const [path, qs = ''] = String(hash || '#/' + homeView()).replace(/^#/, '').split('?');
    const params = qs.split('&').filter((kv) => kv && !/^(gw|model)=/.test(kv));
    if (gw != null) params.push('gw=' + gw);
    if (L.store.MODELS.includes(model)) params.push('model=' + model);
    return '#' + path + (params.length ? '?' + params.join('&') : '');
  }
  function withGw(hash, gw = curGw()) { return withState(hash, { gw }); }
  L.withGw = withGw; L.withState = withState;
  // The remembered choice. The key is versioned: a choice stored before the default last changed (to expected points, then
  // to the combined score) is not read, so the new default applies once; a choice made since is kept.
  const MODEL_KEY = 'ladder-model-3', OLD_MODEL_KEYS = ['ladder-model', 'ladder-model-2'];
  const rememberedModel = () => { try { const v = window.localStorage.getItem(MODEL_KEY); return L.store.MODELS.includes(v) ? v : null; } catch (e) { return null; } };
  const RULES_TEXT = { v5: 'expected-points rules', combined: 'combined score' };
  const noRulesText = () => 'The live data has no ' + RULES_TEXT[L.store.pendingModel] + '. Showing ' + (L.store.isXp() ? 'expected points.' : 'the original ladder.');
  // the switch: remembered for the next launch, and put in the URL so links and Back keep it
  function setModel(m) {
    const id = L.store.MODELS.includes(m) ? m : L.store.defaultModel;
    try { window.localStorage.setItem(MODEL_KEY, id); } catch (e) { /* not remembered: fine */ }
    window.location.hash = withState(window.location.hash || '#/' + homeView(), { model: id });
  }

  function route() {
    const r = parse(window.location.hash);
    if (r.unknown) toast('There is no page at #/' + r.unknown + '. Showing this week.');
    // the gameweek being viewed is app-wide and lives in the URL
    const wantGw = r.query.gw != null && r.query.gw !== '' ? r.query.gw : null;
    if (wantGw != null && !L.live.enabled) {
      toast('Past gameweeks need the live app: launch it from the menu or run.sh.');
      window.location.replace(withGw(window.location.hash, null));
      return;
    }
    // the rules shown are app-wide: the URL's choice, else the remembered one, else the helper's default
    const urlModel = L.store.MODELS.includes(r.query.model) ? r.query.model : null;
    if (urlModel && urlModel !== 'v1' && !L.live.enabled) {
      toast('The ' + RULES_TEXT[urlModel] + ' need' + (urlModel === 'v5' ? '' : 's') + ' the live app: launch it from the menu or run.sh.');
      window.location.replace(withState(window.location.hash, { model: null }));
      return;
    }
    const modelChanged = L.store.setChoice(urlModel || rememberedModel(), { silent: true, explicit: !!urlModel });
    if (L.store.pendingModel && L.store.isLive()) {               // the live data is here and has no v5 labels
      toast(noRulesText());
      L.store.pendingModel = null;
      window.location.replace(withState(window.location.hash, { model: null }));
      return;
    }
    let gwChanged = L.store.setGw(wantGw, { silent: true });
    gwChanged = gwChanged || modelChanged;
    if (L.store.pendingGw != null && L.store.isLive()) {          // the live data is here and does not have that gameweek
      toast('There is no past gameweek ' + L.store.pendingGw + ' in the live data. Showing the latest.');
      L.store.pendingGw = null;
      window.location.replace(withGw(window.location.hash, null));
      return;
    }
    if (gwChanged && cur.base) cur.baseQuery = withGw('#?' + cur.baseQuery).replace(/^#\??/, '');   // the view behind the drawer follows
    L.squads.ensurePast();
    if (r.view === 'player') {
      cur.enteredFromBase = cur.enteredFromBase || cur.lastView === 'base';
      if (!cur.base) renderBase(homeView(), withGw('#/' + homeView()).split('?')[1] || '');
      else if (gwChanged) renderBase(cur.base, cur.baseQuery, null, cur.baseEntry);
      openDrawer(r.id);
      cur.lastView = 'player';
    } else {
      const entry = r.entry ?? null;
      if (r.view === 'squad') L.squads.prepare(entry);       // #/squad is My team, #/squad/<id> an imported squad
      const changed = r.view !== cur.base || r.qs !== cur.baseQuery || entry !== cur.baseEntry || r.view === 'squad' || gwChanged;
      closeDrawerUI();
      if (changed) { renderBase(r.view, r.qs, r.query, entry); window.scrollTo(0, 0); }
      cur.enteredFromBase = false;
      cur.lastView = 'base';
    }
    paintNav();
    paintStepper();
    paintPast();
    paintModelTag();
  }

  function renderBase(view, qs, query, entry) {
    cur.base = view; cur.baseQuery = qs || ''; cur.baseEntry = entry ?? null;
    const def = L.views[view];
    const host = $('view');
    L.clear(host);
    L.charts.tip.hide();
    def.render(host, { query: query || parse('#/' + view + (qs ? '?' + qs : '')).query, entry: cur.baseEntry });
    const title = typeof def.title === 'function' ? def.title() : def.title;
    $('view-title').textContent = title;
    $('view-sub').textContent = def.sub ? def.sub() : '';
    document.documentElement.dataset.view = view;
    if (!cur.player) document.title = title + (L.store.isPast() && !/^Gameweek/.test(title) ? ', gameweek ' + L.store.decisionGw() : '') + ' | The Ladder';
    L.squads.paintIndicator();
    paintNav();
    paintFoot();
    paintStepper();
    paintPast();
    paintModelTag();
    requestAnimationFrame(() => L.charts.resize());
  }

  function rerender() {
    if (!cur.base) return;
    const y = window.scrollY;
    const active = document.activeElement && document.activeElement.id;
    renderBase(cur.base, cur.baseQuery, {}, cur.baseEntry);
    window.scrollTo(0, y);
    if (cur.player != null) renderDrawer(cur.player);
    if (active) { const el = $(active); if (el && el.focus) el.focus({ preventScroll: true }); }
    paintStatus();
  }

  // the pages in the navigation: Top managers only when the app has their data (or is getting it), or while it is open
  const navViews = () => VIEWS.slice(0, 5).filter((v) => v !== 'top' || L.store.hasTopManagers() || cur.base === 'top');
  // which data the pages show: with live data the pill at the top says it, so the footer only speaks up for the saved snapshot
  function paintFoot() {
    const s = L.store.snapshot, el = $('foot-snapshot');
    el.hidden = L.store.isLive();
    el.textContent = 'Saved snapshot: labels for gameweek ' + s.decision_gw + ', results through gameweek ' + s.results_through + ', pulled ' + s.pulled + '.';
  }
  function paintNav() {
    const views = navViews();
    for (const a of document.querySelectorAll('[data-nav]')) {
      if (a.dataset.nav === (NAV_OF[cur.base] || cur.base)) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current');
      if (a.dataset.nav === 'squad') a.setAttribute('href', L.squads.route());     // the squad link keeps the active squad
      a.hidden = !views.includes(a.dataset.nav);
      const kbd = a.querySelector('kbd');
      if (kbd) kbd.textContent = String(views.indexOf(a.dataset.nav) + 1);
    }
  }

  // ------------------------------------------------------------------ player drawer
  let lastFocus = null;
  function openDrawer(id) {
    const root = $('drawer');
    if (root.hidden) { lastFocus = document.activeElement; root.hidden = false; document.documentElement.classList.add('has-drawer'); }
    cur.player = id;
    renderDrawer(id);
    const p = L.store.byId.get(id);
    document.title = (p ? p.player : 'Player') + ' | The Ladder';
    const panel = $('drawer-panel');
    panel.focus({ preventScroll: true });
  }
  function renderDrawer(id) {
    const panel = $('drawer-panel');
    const body = panel.querySelector('.drawer-body');
    const keep = body && cur.player === id && body.dataset.id === String(id) ? body.scrollTop : 0;
    L.views.player.render(panel, id, closeDrawer);
    const nb = panel.querySelector('.drawer-body');
    if (nb) { nb.dataset.id = String(id); nb.scrollTop = keep; }
    requestAnimationFrame(() => L.charts.resize());
  }
  function closeDrawer() {
    if (cur.enteredFromBase && window.history.length > 1) window.history.back();
    else window.location.hash = '#/' + (cur.base || 'ladder') + (cur.baseQuery ? '?' + cur.baseQuery : '');
  }
  function closeDrawerUI() {
    const root = $('drawer');
    if (root.hidden) return;
    root.hidden = true; cur.player = null;
    L.clear($('drawer-panel'));            // nothing stale stays behind (it is redrawn on the next open)
    document.documentElement.classList.remove('has-drawer');
    L.charts.tip.hide();
    if (cur.base) { const t = L.views[cur.base].title; document.title = (typeof t === 'function' ? t() : t) + ' | The Ladder'; }
    if (lastFocus && lastFocus.isConnected && lastFocus.focus) lastFocus.focus({ preventScroll: true });
  }

  L.nav = {
    list: null,
    setList(ids) { this.list = Array.isArray(ids) ? ids.slice() : null; },
    around(id) {
      const S = L.store;
      let list = this.list && this.list.includes(id) ? this.list : S.boardOrder().map((p) => p.id);
      if (!list.includes(id)) list = S.players.slice().sort((a, b) => a.lab.order - b.lab.order).map((p) => p.id);
      const idx = list.indexOf(id);
      return { idx, total: list.length, prev: idx > 0 ? list[idx - 1] : null, next: idx >= 0 && idx < list.length - 1 ? list[idx + 1] : null };
    },
    openPlayer(id, o = {}) { const hash = withGw('#/player/' + id); if (o.replace) window.location.replace(hash); else window.location.hash = hash; },
  };

  // ------------------------------------------------------------------ gameweek time travel
  // The gameweeks that can be viewed: the past ones with history rows, then the latest (null).
  function gwList() {
    const S = L.store;
    if (!S.hasHistory()) return [];
    return S.hist.gws.filter((g) => g !== S.meta.results_through).map((g) => ({ gw: g, latest: false })).concat([{ gw: null, latest: true }]);
  }
  // A view is named after the gameweek it decides: the one after the results it knows. Past the last deadline: "after GW38".
  const gwName = (g, short) => {
    const S = L.store, r = g == null ? S.meta.results_through : g, i = S.gameweekInfo(r), over = g == null && (S.meta.season_over || !L.isNum(S.meta.decision_gw));
    const n = over ? null : g == null ? S.meta.decision_gw : i && i.decision_gw != null ? i.decision_gw : r + 1;
    return n == null ? (short ? 'Season over' : 'After gameweek ' + r) : short ? 'GW' + n : 'Gameweek ' + n;
  };
  function goGw(g) { closeGwMenu(); window.location.hash = withGw(window.location.hash || '#/' + homeView(), g); }
  function stepGw(dir) {
    const list = gwList();
    if (!list.length) { toast(L.live.enabled ? 'There are no past gameweeks in the live data yet.' : 'Past gameweeks need the live app: launch it from the menu or run.sh.'); return; }
    // step from the gameweek in the URL (a key pressed before the last step was routed still counts from there)
    const q = parse(window.location.hash).query.gw, from = q != null && q !== '' && list.some((x) => x.gw === Number(q)) ? Number(q) : L.store.gw;
    const i = list.findIndex((x) => x.gw === from);
    const j = Math.max(0, Math.min(list.length - 1, (i < 0 ? list.length - 1 : i) + dir));
    if (j !== i) goGw(list[j].gw);
  }
  function paintStepper() {
    const S = L.store, list = gwList(), box = $('gw-step');
    if (!box) return;
    const enabled = list.length > 1, i = list.findIndex((x) => x.gw === S.gw);
    box.classList.toggle('is-past', S.isPast());
    box.classList.toggle('is-off', !enabled);
    const why = L.live.enabled ? 'There are no past gameweeks in the live data yet' : 'Past gameweeks need the live app';
    $('gw-long').textContent = gwName(S.gw);
    $('gw-short').textContent = gwName(S.gw, true);
    const btn = $('gw-menu-btn');
    btn.disabled = !enabled;
    btn.title = enabled ? 'Choose a gameweek (keys [ and ])' : why;
    btn.setAttribute('aria-label', (enabled ? gwName(S.gw) + (S.isPast() ? ', a past gameweek' : '') + '. Choose another' : why));
    $('gw-prev').disabled = !enabled || i === 0;
    $('gw-next').disabled = !enabled || i === list.length - 1 || i < 0;
    if (!$('gw-menu').hidden) paintGwMenu();
  }
  function paintGwMenu() {
    const S = L.store, menu = $('gw-menu');
    L.append(L.clear(menu), gwList().slice().reverse().map((x) => {
      const r = x.gw == null ? S.meta.results_through : x.gw, sel = x.gw === S.gw;
      return h('button.gw-opt', { type: 'button', role: 'option', 'aria-selected': String(sel), dataset: { gw: x.gw == null ? 'latest' : String(x.gw) }, on: { click: () => goGw(x.gw) } },
        h('b', gwName(x.gw)), h('small', (x.gw == null ? 'now, ' : '') + 'results to GW' + r + (S.provisionalGw(r) ? ' (provisional)' : '')));
    }));
  }
  function closeGwMenu() { const m = $('gw-menu'); if (m && !m.hidden) { m.hidden = true; $('gw-menu-btn').setAttribute('aria-expanded', 'false'); } }
  function toggleGwMenu() {
    const m = $('gw-menu'), open = m.hidden;
    if (!open) { closeGwMenu(); return; }
    paintGwMenu();
    m.hidden = false;
    $('gw-menu-btn').setAttribute('aria-expanded', 'true');
    const sel = m.querySelector('[aria-selected="true"]') || m.querySelector('.gw-opt');
    if (sel) sel.focus();
  }
  function paintPast() {
    const S = L.store, el = $('past-banner');
    if (!el) return;
    document.documentElement.classList.toggle('is-past', S.isPast());
    if (!S.isPast()) {
      if (S.pendingGw != null && L.live.enabled && !S.isLive()) { el.hidden = false; L.append(L.clear(el), [icon('clock'), h('span', 'Loading gameweek ' + (S.pendingGw + 1) + '…')]); return; }
      el.hidden = true; L.clear(el); return;
    }
    el.hidden = false;
    const back = h('a.btn.btn-sm#past-back', { href: withGw(window.location.hash || '#/' + homeView(), null), dataset: { gw: 'latest' } }, 'Back to now');
    L.append(L.clear(el), [icon('clock'),
      h('span.past-text', h('b', 'Gameweek ' + S.decisionGw() + ' as it looked before its deadline'), ', with results to gameweek ' + S.resultsGw() + '.',
        cur.base === 'evidence' && cur.player == null ? h('span.past-note', ' This page does not go back in time.') : null),
      back]);
  }

  // Links inside the app keep the gameweek being viewed and the rules shown (data-gw="latest" leaves the gameweek).
  function keepGwOnLinks(ev) {
    const a = ev.target && ev.target.closest ? ev.target.closest('a[href^="#/"]') : null;
    if (!a || (curGw() == null && curModel() == null)) return;
    // data-gw="latest" leaves the gameweek
    const want = withState(a.getAttribute('href'), a.dataset.gw === 'latest' ? { gw: null } : {});
    if (want !== a.getAttribute('href')) a.setAttribute('href', want);
  }
  // A small tag on every page while other rules than the default are shown, with a switch back. The default needs no tag.
  const RULES_NAME = { v5: 'Expected points', combined: 'Combined score', v1: 'Original ladder' };
  const RULES_LINE = { v5: ' is on: a three-week forecast, without the plan for the week.', combined: ' is on: forecast and season average, match by match.', v1: ' is on: the labels of the six boxes.' };
  function paintModelTag() {
    const el = $('model-tag'), S = L.store;
    if (!el) return;
    const show = S.model !== S.defaultModel && S.hasModel(S.defaultModel);
    document.documentElement.classList.toggle('is-original', show && S.model === 'v1');
    if (!show) { el.hidden = true; L.clear(el); return; }
    el.hidden = false;
    L.append(L.clear(el), [icon('ladder'), h('span', h('b', RULES_NAME[S.model]), RULES_LINE[S.model]),
      h('button.btn.btn-sm#model-back', { type: 'button', on: { click: () => setModel(S.defaultModel) } }, 'Switch to ' + (S.defaultModel === 'combined' ? 'the combined score' : RULES_NAME[S.defaultModel].toLowerCase()))]);
  }

  // ------------------------------------------------------------------ status pill
  const DS_NAMES = { players: 'player labels', boxes: 'box history', checklist: 'six-box checklists', gw: 'points by gameweek', myteam: 'my team', mygw: 'my season',
    follow: 'copy-team comparison', template: 'template', signals: 'good-manager signals', habits: 'top-200 habits', trend: 'proven-manager ownership history',
    ladder_test: 'evidence study', record: 'evidence study', splits: 'evidence study', next_steps: 'evidence study', chance_check: 'evidence study' };
  const FIELD_NAMES = { p_buy: 'chances of Buy and Sell', p_sell: 'chances of Buy and Sell', proven_now: 'proven-manager figures', proven_change: 'proven-manager figures', backed: 'proven-manager figures',
    gap: 'proven-manager figures', managers_label: 'proven-manager figures', xp_next: 'expected points', xp_3: 'expected points', xp_5: 'expected points', xp_rank: 'expected points', xp_pos_rank: 'expected points' };
  const TONE = { ok: 'is-live', busy: 'is-busy', warn: 'is-warn', neutral: 'is-saved' };
  function paintStatus() {
    const pill = $('status-pill'), d = L.live.describe();
    pill.className = 'pill ' + TONE[d.tone];
    pill.dataset.kind = d.kind;
    L.clear(pill).append(h('span.pill-dot', { 'aria-hidden': 'true' }), h('span.pill-long', d.long), h('span.pill-short', d.short));
    pill.setAttribute('aria-label', 'Data status: ' + d.long + '. Show details.');
    paintBanner(d);
    if (!$('status-pop').hidden) paintPopover();
  }
  // A persistent line under the top bar while data is out of date, an update failed or the helper has stopped.
  function paintBanner(d) {
    const el = $('live-banner');
    if (!el) return;
    if (!d.banner) { el.hidden = true; L.clear(el); return; }
    el.hidden = false;
    el.dataset.kind = d.kind;
    L.append(L.clear(el), [icon('alert'), h('span.banner-text', d.banner.text),
      d.banner.action ? h('button.btn.btn-sm', { type: 'button', id: 'banner-action', on: { click: () => L.live.refresh(false) } }, d.banner.action === 'retry' ? 'Try again' : 'Update now') : null]);
  }
  function paintPopover() {
    const S = L.store, m = S.meta, lv = L.live, pop = $('status-pop'), d = lv.describe();
    const savedDs = S.isLive() ? Array.from(new Set(Object.keys(S.src).filter((k) => S.src[k] !== 'live' && DS_NAMES[k]).map((k) => DS_NAMES[k]))) : [];
    const gaps = S.isLive() ? Array.from(new Set(Array.from(S.unavailable).filter((k) => k.startsWith('players.') || (k.startsWith('myteam.') && !S.isXp())).map((k) => FIELD_NAMES[k.split('.')[1]]).filter(Boolean))) : [];
    const dGw = S.decisionGw();
    const latestDgw = m.season_over || !L.isNum(m.decision_gw) ? null : m.decision_gw;       // the data's own gameweeks, not the one viewed
    const rows = [['Showing', S.isLive() ? 'Live data' : 'Saved snapshot'], latestDgw != null ? ['Labels for', 'Gameweek ' + latestDgw] : ['Season', 'Finished'],
      ['Results through', 'Gameweek ' + m.results_through + (m.results_provisional ? ', provisional' : '')], S.isLive() ? ['Updated', fmt.when(m.fetched_at) || fmt.dash] : ['Pulled', m.pulled]];
    if (S.isPast()) rows.unshift(['On screen', 'Gameweek ' + S.decisionGw() + ', in the past']);
    if (S.isLive() && m.schedule && m.schedule.next_deadline && fmt.when(m.schedule.next_deadline)) rows.push(['Next deadline', fmt.when(m.schedule.next_deadline)]);
    // the small print, folded: what still comes from the saved study, what live data lacks, and the slow update that fills some of it
    const more = [];
    if (savedDs.length) more.push(['From the saved snapshot', savedDs.join(', ')]);
    if (gaps.length) more.push(['Not in live data', gaps.join(', ')]);
    const table = (list) => h('dl', list.map(([k, v]) => [h('dt', k), h('dd', { title: k === 'Not in live data' && reasons ? reasons : null }, v)]));
    const info = lv.info || {};
    const plan = info.deep_plan && L.isNum(info.deep_plan.total_known) ? info.deep_plan.total_known : null;
    const reasons = Object.entries(S.unavailableReasons || {}).map(([k, v]) => k + ': ' + v).join('\n');
    const busy = d.kind === 'busy', p = lv.progress || {};
    const inPlay = L.ui.inPlayText();
    const deep = lv.enabled && !busy ? [h('button.btn.btn-sm', { type: 'button', id: 'live-deep', title: 'Also fetches the proven managers’ squads for the proven-manager figures; much slower', on: { click: () => lv.refresh(true) } }, 'Deep update'),
      plan != null || info.proven_available === false ? h('p.note', [info.proven_available === false ? 'Proven-manager figures need a deep update. ' : null, plan != null ? 'A deep update would make about ' + fmt.int(plan) + ' requests to the FPL website.' : null]) : null] : [];
    const wasOpen = (pop.querySelector('#pop-more') || {}).open === true;
    L.append(L.clear(pop), [h('h3', 'What you are looking at'), table(rows),
      m.results_provisional ? h('p.note#pop-provisional', m.results_note || 'Gameweek ' + m.results_through + ' is provisional: FPL has not confirmed it yet.') : null,
      inPlay ? h('p.note#pop-inplay', inPlay) : null,
      busy ? h('div', h('div.progress', h('i', { style: { width: (p.total ? Math.round(100 * (p.done || 0) / p.total) : 8) + '%' } })), h('p.note', (p.step || 'Working') + (p.total ? ' · ' + (p.done || 0) + ' of ' + p.total : ''))) : null,
      !lv.enabled ? h('p.note', 'Opened as a file, so this is the saved snapshot. Start the app with run.sh to fetch live data from the FPL website.') : null,
      d.banner ? h('p.note', d.banner.text) : null,
      lv.enabled ? h('div.row',
        busy ? h('button.btn', { type: 'button', id: 'live-cancel', on: { click: () => lv.cancel() } }, icon('close'), 'Cancel update')
          : h('button.btn.btn-primary', { type: 'button', id: 'live-refresh', on: { click: () => lv.refresh(false) } }, icon('refresh'), 'Update now')) : null,
      L.ui.modelSwitch('pop-model'),
      more.length || deep.length ? h('details.pop-more#pop-more', { open: wasOpen }, h('summary', 'More about the data'), more.length ? table(more) : null, deep) : null]);
  }
  function togglePopover(force) {
    const pop = $('status-pop'), open = force != null ? force : pop.hidden;
    pop.hidden = !open;
    $('status-pill').setAttribute('aria-expanded', String(open));
    if (open) paintPopover();
  }

  // ------------------------------------------------------------------ search
  let results = [], active = -1;
  function searchMatches(q) {
    const n = L.norm(q);
    if (!n) return [];
    return L.store.players.filter((p) => p.key.includes(n) || p.teamKey === n)
      .sort((a, b) => (b.key.startsWith(n) - a.key.startsWith(n)) || a.lab.order - b.lab.order || (b.total_points || 0) - (a.total_points || 0)).slice(0, 8);
  }
  function paintResults() {
    const input = $('search'), box = $('search-results');
    results = searchMatches(input.value);
    active = results.length ? Math.max(0, Math.min(active, results.length - 1)) : -1;
    L.clear(box);
    box.hidden = !input.value.trim();
    if (!input.value.trim()) { input.removeAttribute('aria-activedescendant'); input.setAttribute('aria-expanded', 'false'); return; }
    input.setAttribute('aria-expanded', 'true');
    if (!results.length) { box.append(h('div.sr-empty', 'No player matches “' + input.value.trim() + '”.')); return; }
    results.forEach((p, i) => box.append(h('div.sr-item' + (i === active ? '.is-active' : ''), { role: 'option', id: 'sr-' + p.id, 'aria-selected': String(i === active), dataset: { id: String(p.id) },
      on: { mousedown: (ev) => { ev.preventDefault(); pick(p.id); } } },
    L.ui.badge(p.lab, { short: true }), h('span.sr-name', p.player), h('span.sr-meta', p.team + ' · ' + p.pos + ' · ' + fmt.price(p.price)))));
    if (active >= 0) input.setAttribute('aria-activedescendant', 'sr-' + results[active].id);
  }
  function pick(id) {
    const input = $('search');
    L.nav.setList(results.map((p) => p.id));
    input.value = ''; paintResults(); input.blur(); $('search-wrap').classList.remove('is-open');
    L.nav.openPlayer(id);
  }
  function wireSearch() {
    const input = $('search'), wrap = $('search-wrap');
    input.addEventListener('input', () => { active = 0; paintResults(); });
    input.addEventListener('focus', () => { wrap.classList.add('is-open'); paintResults(); });
    input.addEventListener('blur', () => setTimeout(() => { $('search-results').hidden = true; if (!input.value) wrap.classList.remove('is-open'); }, 120));
    input.addEventListener('keydown', (ev) => {
      if (ev.key === 'ArrowDown') { ev.preventDefault(); active = Math.min(results.length - 1, active + 1); paintResults(); }
      else if (ev.key === 'ArrowUp') { ev.preventDefault(); active = Math.max(0, active - 1); paintResults(); }
      else if (ev.key === 'Enter') { ev.preventDefault(); if (results[active]) pick(results[active].id); }
      else if (ev.key === 'Escape') { ev.stopPropagation(); input.value = ''; paintResults(); input.blur(); wrap.classList.remove('is-open'); }
    });
  }

  // ------------------------------------------------------------------ theme
  function setTheme(t, save) {
    document.documentElement.setAttribute('data-theme', t);
    if (save) { try { window.localStorage.setItem('ladder-theme', t); } catch (e) { /* not saved: fine */ } }
    for (const b of document.querySelectorAll('[data-theme-toggle]')) {
      b.setAttribute('aria-label', t === 'dark' ? 'Switch to the light theme' : 'Switch to the dark theme');
      b.setAttribute('title', t === 'dark' ? 'Light theme' : 'Dark theme');
      const u = b.querySelector('use'); if (u) u.setAttribute('href', t === 'dark' ? '#i-sun' : '#i-moon');
    }
  }
  function wireTheme() {
    for (const b of document.querySelectorAll('[data-theme-toggle]')) b.addEventListener('click', () => setTheme(document.documentElement.getAttribute('data-theme') === 'dark' ? 'light' : 'dark', true));
    setTheme(document.documentElement.getAttribute('data-theme') || 'dark', false);
    try {
      const mq = window.matchMedia && window.matchMedia('(prefers-color-scheme: light)');
      if (mq && mq.addEventListener) mq.addEventListener('change', (e) => { let saved = null; try { saved = window.localStorage.getItem('ladder-theme'); } catch (x) { saved = null; } if (!saved) setTheme(e.matches ? 'light' : 'dark', false); });
    } catch (e) { /* no matchMedia */ }
  }

  // ------------------------------------------------------------------ toasts
  function toast(msg, kind) {
    const host = $('toasts');
    if (!host) return;
    const el = h('div.toast' + (kind === 'error' ? '.is-error' : ''), { role: kind === 'error' ? 'alert' : 'status' }, h('span', msg),
      h('button.btn.btn-icon.btn-quiet.btn-sm', { type: 'button', 'aria-label': 'Dismiss', on: { click: () => el.remove() } }, icon('close')));
    host.append(el);
    while (host.children.length > 3) host.firstChild.remove();
    setTimeout(() => el.remove(), kind === 'error' ? 12000 : 6000);
  }

  // ------------------------------------------------------------------ keyboard
  function wireKeys() {
    document.addEventListener('keydown', (ev) => {
      if (document.getElementById('import-dialog')) return;     // the import dialog is modal: no shortcuts behind it
      const t = ev.target, typing = t && (t.tagName === 'INPUT' || t.tagName === 'TEXTAREA' || t.tagName === 'SELECT' || t.isContentEditable);
      const mod = ev.ctrlKey || ev.metaKey || ev.altKey;
      const drawerOpen = !$('drawer').hidden;
      if (ev.key === '/' && !typing && !mod) { ev.preventDefault(); $('search-wrap').classList.add('is-open'); $('search').focus(); return; }
      if (ev.key === 'Escape') {
        if (!$('status-pop').hidden) { togglePopover(false); $('status-pill').focus(); return; }
        if (drawerOpen && !document.getElementById('compare')) { ev.preventDefault(); closeDrawer(); }
        return;
      }
      if (drawerOpen && !typing && !mod && (ev.key === 'ArrowLeft' || ev.key === 'ArrowRight')) {
        const n = L.nav.around(cur.player), id = ev.key === 'ArrowLeft' ? n.prev : n.next;
        if (id != null) { ev.preventDefault(); L.nav.openPlayer(id, { replace: true }); }
        return;
      }
      if (drawerOpen && ev.key === 'Tab') {             // keep focus inside the drawer
        const panel = $('drawer-panel');
        const f = Array.from(panel.querySelectorAll('a[href], button:not([disabled]), input, select, summary, [tabindex="0"]')).filter((e) => e.offsetParent !== null || e === document.activeElement);
        if (!f.length) return;
        if (ev.shiftKey && (document.activeElement === f[0] || document.activeElement === panel)) { ev.preventDefault(); f[f.length - 1].focus(); }
        else if (!ev.shiftKey && document.activeElement === f[f.length - 1]) { ev.preventDefault(); f[0].focus(); }
        return;
      }
      if (!typing && !mod && !drawerOpen && /^[1-5]$/.test(ev.key) && navViews()[Number(ev.key) - 1]) { const v = navViews()[Number(ev.key) - 1]; window.location.hash = withGw(v === 'squad' ? L.squads.route() : '#/' + v); }
      if (!typing && !mod && (ev.key === '[' || ev.key === ']')) { ev.preventDefault(); stepGw(ev.key === '[' ? -1 : 1); }
    });
  }

  // ------------------------------------------------------------------ start
  function start() {
    wireTheme(); wireSearch(); wireKeys();
    $('status-pill').addEventListener('click', (ev) => { ev.stopPropagation(); togglePopover(); });
    $('gw-prev').addEventListener('click', () => stepGw(-1));
    $('gw-next').addEventListener('click', () => stepGw(1));
    $('gw-menu-btn').addEventListener('click', (ev) => { ev.stopPropagation(); toggleGwMenu(); });
    $('gw-menu').addEventListener('keydown', (ev) => {
      const opts = Array.from($('gw-menu').querySelectorAll('.gw-opt')), i = opts.indexOf(document.activeElement);
      if (ev.key === 'Escape') { ev.preventDefault(); ev.stopPropagation(); closeGwMenu(); $('gw-menu-btn').focus(); }
      else if (ev.key === 'ArrowDown' || ev.key === 'ArrowUp') { ev.preventDefault(); const j = Math.max(0, Math.min(opts.length - 1, i + (ev.key === 'ArrowDown' ? 1 : -1))); if (opts[j]) opts[j].focus(); }
    });
    document.addEventListener('click', (ev) => { const m = $('gw-menu'); if (!m.hidden && !$('gw-step').contains(ev.target)) closeGwMenu(); });
    document.addEventListener('click', keepGwOnLinks, true);
    document.addEventListener('click', (ev) => { const pop = $('status-pop'); if (!pop.hidden && !pop.contains(ev.target) && ev.target !== $('status-pill')) togglePopover(false); });
    $('drawer-backdrop').addEventListener('click', closeDrawer);
    window.addEventListener('hashchange', route);
    let phone = (window.innerWidth || 1024) <= 760;
    window.addEventListener('resize', L.debounce(() => {
      const now = (window.innerWidth || 1024) <= 760;
      if (now !== phone) { phone = now; rerender(); } else L.charts.resize();
    }, 120));
    // what the URL asked for that the live data turns out not to have
    const settle = () => {
      if (L.store.pendingGw != null && !L.store.isPast()) {     // a gameweek from the URL that the live data does not have
        toast('There is no past gameweek ' + L.store.pendingGw + ' in the live data. Showing the latest.');
        L.store.pendingGw = null;
        window.location.replace(withGw(window.location.hash, null));
      }
      if (L.store.pendingModel) {              // rules asked for that the live data does not have
        toast(noRulesText());
        L.store.pendingModel = null;
        window.location.replace(withState(window.location.hash, { model: null }));
      }
    };
    L.store.on((reason) => {
      if (reason === 'live') { settle(); L.squads.ensurePast(); }
      rerender();
    });
    L.live.on(() => paintStatus());
    paintStatus();
    try { for (const k of OLD_MODEL_KEYS) window.localStorage.removeItem(k); } catch (e) { /* fine */ }
    let shown = false, timer = null;
    const show = () => {
      if (shown) return;
      shown = true; clearTimeout(timer);
      route();
      if (L.store.isLive()) settle();
      if (L.live.enabled) L.squads.restore(parse(window.location.hash).view === 'squad');   // the last active squad, unless a squad route says otherwise
      document.documentElement.dataset.ready = '1';
    };
    if (!L.live.enabled) { show(); return; }
    // The saved snapshot (another squad, another gameweek) would only flash by before the live data is in, so the first
    // page waits for the helper's first answer: at most a few seconds, longer only while live data is on its way.
    $('view').append(h('p.starting#starting', 'Loading your team…'));
    timer = setTimeout(() => { if (L.live.server && L.live.server.source === 'live') timer = setTimeout(show, 20000); else show(); }, 2500);
    L.live.start().then(show, show);
  }

  L.app = { setModel, toast, rerender, route, parse, start, closeDrawer };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start); else start();
})();

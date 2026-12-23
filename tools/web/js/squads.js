/* Squads: "My team" and squads imported from other FPL teams through the local helper.
     POST   /api/squads/import  {link}  -> 200 {squad} | 400 no team id / 404 no such team / 409 30 teams already /
                                           502 FPL unreachable / 500 helper fault, each {error: "<a sentence>"}
     GET    /api/squads                 -> {squads: [{entry_id, team_name, manager_name, squad_gw, fetched_at, is_mine}]}
     GET    /api/squads/<id>            -> {squad} | 404      POST /api/squads/<id>/refresh -> {squad} | 404
     DELETE /api/squads/<id>            -> 204 (also when it was not imported)
   is_mine marks your own team id: it is shown as My team, never as an imported squad. The active squad lives in
   the store (store.setActive); this module talks to the helper, keeps the choice across launches (localStorage),
   and draws the switcher, the import dialog and the "viewing" indicator. Team and manager names come from other
   people's FPL accounts: they only ever go into text nodes. */
(function () {
  'use strict';
  const L = window.Ladder;
  const { h, icon, fmt } = L;
  const KEY = 'ladder-active-squad';
  const S = () => L.store;
  const CHIP = { wildcard: 'WC', bboost: 'BB', freehit: 'FH', '3xc': 'TC', manager: 'AM' };
  const CHIP_NAME = { wildcard: 'Wildcard', bboost: 'Bench boost', freehit: 'Free hit', '3xc': 'Triple captain', manager: 'Assistant manager' };
  let closeOpen = null;           // closes the import dialog that is open, if any

  // The helper accepts exactly a bare team number or an FPL entry link (its pattern, mirrored here), and refuses any
  // text around it. So send just that part of what was pasted: an FPL entry link found inside a sentence (without
  // trailing punctuation); any other web link as it is, so the helper can say it is not an FPL team link; a host-less
  // entry/<id> path; or a number standing in other text (the longest, if there are several).
  const ENTRY = '(?:entry\\/[0-9]{1,10})(?:\\/[A-Za-z0-9_\\/-]*)?(?:\\?[^\\s#]*)?(?:#\\S*)?';
  const FPL_LINK = new RegExp('(?:https?:\\/\\/)?(?:www\\.)?fantasy\\.premierleague\\.com\\/' + ENTRY, 'i');
  const WHOLE = new RegExp('^(?:[0-9]{1,10}|(?:(?:https?:\\/\\/)?(?:www\\.)?fantasy\\.premierleague\\.com\\/|\\/)?' + ENTRY + ')$', 'i');
  const OTHER_LINK = /(?:https?:\/\/|www\.)\S+|\b[\w-]+(?:\.[\w-]+)+\/\S*/i;
  const PATH = new RegExp('(?:^|[\\s(\\[<"\'])(\\/?' + ENTRY + ')', 'i');
  function cleanLink(raw) {
    const t = String(raw || '').trim();
    if (WHOLE.test(t)) return t;
    const fpl = FPL_LINK.exec(t);
    if (fpl) return fpl[0];
    const other = OTHER_LINK.exec(t);
    if (other) return other[0];
    const path = PATH.exec(t);
    if (path) return path[1];
    const nums = t.match(/[0-9]+/g);
    return nums ? nums.reduce((a, b) => (b.length > a.length ? b : a)) : t;
  }

  async function call(method, path, body) {
    if (!L.live.enabled) return { ok: false, status: 0, error: 'Importing needs the live app.' };
    let r;
    try { r = await L.api(path, { method, body, timeout: 60000 }); } catch (e) { r = null; }
    if (!r) return { ok: false, status: 0, error: 'The local helper did not answer. If the app was closed and reopened from a file, launch it from the menu or run.sh.' };
    const err = r.data && typeof r.data.error === 'string' && r.data.error.trim() ? r.data.error.trim() : null;
    if (!r.ok) return { ok: false, status: r.status, error: err || 'The helper answered ' + r.status + '.' };
    return { ok: true, status: r.status, data: r.data };
  }

  const squads = {
    CHIP, CHIP_NAME,
    route(id) { const a = id === undefined ? S().active : id; return a === 'mine' || a == null ? '#/squad' : '#/squad/' + a; },

    async list() {
      const r = await call('GET', '/api/squads');
      if (r.ok && r.data && Array.isArray(r.data.squads)) S().setSquadList(r.data.squads);
      return r;
    },
    async load(id) {
      const r = await call('GET', '/api/squads/' + id);
      const sq = r.ok && r.data ? r.data.squad : null;
      if (sq && (sq.is_mine || sq.entry_id === S().myEntryId)) return { ok: true, mine: true };
      if (sq && S().upsertSquad(sq)) return { ok: true };
      return { ok: false, status: r.status, error: r.ok ? 'The helper sent a squad this app cannot read.' : r.error };
    },
    cleanLink,
    async importLink(link) {
      const r = await call('POST', '/api/squads/import', { link: cleanLink(link) });
      const sq = r.ok && r.data ? r.data.squad : null;
      if (!sq || !S().validSquad(sq)) return { ok: false, status: r.status, error: r.ok ? 'The helper sent a squad this app cannot read.' : r.error };
      // your own team id comes back marked is_mine on the answer itself (the helper then stores nothing); older
      // helpers stored a copy and marked it only in the list, so that is still accepted
      let mine = sq.is_mine === true;
      if (!mine) { await this.list(); mine = sq.entry_id === S().myEntryId; }
      if (mine) { S().myEntryId = sq.entry_id; return { ok: true, mine: true, squad: sq }; }
      S().upsertSquad(sq);
      return { ok: true, squad: sq };
    },
    async refresh(id) {
      const r = await call('POST', '/api/squads/' + id + '/refresh');
      const sq = r.ok && r.data ? r.data.squad : null;
      if (sq && S().upsertSquad(sq)) { L.app.toast('Updated ' + String(sq.team_name || 'the squad') + '.'); L.app.rerender(); return true; }
      if (r.status === 404) {          // removed elsewhere (another window): drop it here too
        const wasActive = S().active === id;
        S().removeSquad(id);
        L.app.toast(r.error || 'That team is no longer imported.', 'error');
        if (wasActive && document.documentElement.dataset.view === 'squad') window.location.hash = '#/squad';
        return false;
      }
      L.app.toast('Could not update the squad: ' + (r.ok ? 'the answer could not be read.' : r.error), 'error');
      return false;
    },
    // The squad as held in the past gameweek being viewed, fetched once per (squad, gameweek):
    //   GET /api/squads/mine/gw/<g> or /api/squads/<entry_id>/gw/<g> -> {squad, transfers_next, points_next} | 404 {error}
    async ensurePast() {
      const st = S();
      if (st.gw == null || !L.live.enabled) return;
      const key = st.pastKey(), g = st.gw;
      if (st.pastSquads.has(key)) return;
      st.pastSquads.set(key, { status: 'loading' });
      const r = await call('GET', st.isImported() ? '/api/squads/' + st.active + '/gw/' + g : '/api/squads/mine/gw/' + g);
      const d = r.ok && r.data ? r.data : null, sq = d && d.squad;
      const ok = sq && sq.myteam && Array.isArray(sq.myteam.rows);
      st.setPastSquad(key, ok ? { status: 'ok', squad: sq, transfers_next: d.transfers_next ?? sq.transfers_next ?? null, points_next: L.isNum(d.points_next) ? d.points_next : L.isNum(sq.points_next) ? sq.points_next : null }
        : { status: r.status === 404 ? 'missing' : 'error', error: ok ? null : r.ok ? 'The helper sent a squad this app cannot read.' : r.error });
    },
    // New live data can mean the helper rebuilt the imported squads (fresh prices, fixtures, or a new squad
    // gameweek): fetch the list and the active one again. Only local requests; the helper makes any FPL calls.
    async sync() {
      if (!L.live.enabled || (!S().squadList.length && !S().isImported())) return;
      await this.list();
      if (S().isImported()) await this.load(S().active);
    },
    async remove(id) {
      const name = (S().squadList.find((x) => x.entry_id === id) || {}).team_name || 'the squad';
      const r = await call('DELETE', '/api/squads/' + id);
      if (!r.ok && r.status !== 404) { L.app.toast('Could not remove ' + name + ': ' + r.error, 'error'); return false; }
      const wasActive = S().active === id;
      S().removeSquad(id);
      L.app.toast('Removed ' + name + '.');
      if (wasActive && document.documentElement.dataset.view === 'squad') window.location.hash = '#/squad';
      return true;
    },
    backToMine() {
      S().setActive('mine');
      if (document.documentElement.dataset.view === 'squad') window.location.hash = '#/squad';
    },

    // Called by the router before the squad view renders: #/squad is My team, #/squad/<id> an imported squad.
    prepare(entry) {
      const st = S();
      if (entry == null) { if (st.active !== 'mine') st.setActive('mine', { silent: true }); st.squadState = null; return; }
      if (entry === st.myEntryId) {                      // your own team id, known from an earlier import answer
        if (st.active !== 'mine') st.setActive('mine', { silent: true });
        st.squadState = null;
        setTimeout(() => { L.app.toast('Team ' + entry + ' is My team.'); window.location.replace('#/squad'); }, 0);
        return;
      }
      if (st.squads.has(entry)) { if (st.active !== entry) st.setActive(entry, { silent: true }); return; }
      if (!L.live.enabled) { st.squadState = { entry_id: entry, status: 'offline' }; return; }
      st.squadState = { entry_id: entry, status: 'loading' };
      this.load(entry).then((r) => {
        if (!st.squadState || st.squadState.entry_id !== entry) return;           // the user moved on
        if (r.ok && r.mine) { st.setActive('mine'); L.app.toast('Team ' + entry + ' is My team.'); window.location.replace('#/squad'); }
        else if (r.ok) st.setActive(entry);
        else { st.squadState = { entry_id: entry, status: r.status === 404 ? 'missing' : 'error', error: r.error }; L.app.rerender(); }
      });
    },

    // On launch: bring back the squad that was active last time, if the helper still has it.
    async restore(skip) {
      if (!L.live.enabled) return;
      let saved = null;
      try { saved = window.localStorage.getItem(KEY); } catch (e) { saved = null; }
      await this.list();
      const id = saved && /^\d+$/.test(saved) ? Number(saved) : null;
      if (skip || id == null) return;
      if (S().squadList.some((x) => x.entry_id === id)) {
        const r = await this.load(id);
        if (r.ok && S().active === 'mine') S().setActive(id);
      } else {
        try { window.localStorage.setItem(KEY, 'mine'); } catch (e) { /* fine */ }
      }
    },

    // ---------------------------------------------------------------- import dialog
    openImport(opener, prefill) {
      if (closeOpen) closeOpen(false);                      // one dialog at a time, with its key handler
      let root = null;
      const close = (refocus = true) => {
        if (root) root.remove();
        document.removeEventListener('keydown', onKey, true);
        if (closeOpen === close) closeOpen = null;
        if (!refocus) return;
        const back = opener && opener.isConnected ? opener : document.getElementById('import-open') || document.getElementById('brief-import');
        if (back && back.focus) back.focus();
      };
      const onKey = (ev) => {
        if (ev.key === 'Escape') { ev.preventDefault(); ev.stopPropagation(); close(); return; }
        if (ev.key !== 'Tab' || !root || !root.isConnected) return;     // keep focus inside the dialog
        const f = Array.from(root.querySelectorAll('input, button, a[href]')).filter((e) => !e.disabled && !e.closest('.drawer-backdrop'));
        if (!f.length) return;
        const first = f[0], last = f[f.length - 1], at = document.activeElement;
        if (!root.contains(at) || (ev.shiftKey && at === first) || (!ev.shiftKey && at === last)) { ev.preventDefault(); (ev.shiftKey ? last : first).focus(); }
      };
      const sheet = (kids, props) => {
        root = h('div.dialog-root#import-dialog', h('div.drawer-backdrop', { on: { click: () => close() } }), h(props.tag || 'div', Object.assign({ class: 'dialog', role: 'dialog', 'aria-modal': 'true', 'aria-labelledby': 'import-title' }, props.attrs || {}), kids));
        document.body.append(root);
        document.addEventListener('keydown', onKey, true);
        closeOpen = close;
      };
      if (!L.live.enabled) {
        sheet([h('h2#import-title', 'Import a squad'),
          h('p#import-explain', 'Importing needs the live app — launch it from the menu or run.sh.'),
          h('p.dialog-help', 'Opened as a file, the app shows the saved snapshot only and cannot reach the FPL website.'),
          h('div.dialog-row', h('button.btn.btn-primary#import-close', { type: 'button', on: { click: () => close() } }, 'Close'))], {});
        document.getElementById('import-close').focus();
        return;
      }
      const input = h('input.input#import-link', { type: 'text', inputmode: 'url', autocomplete: 'off', spellcheck: 'false', 'aria-describedby': 'import-help import-error', value: prefill ? String(prefill) : '' });
      const err = h('p.dialog-error#import-error', { role: 'alert' });
      const submit = h('button.btn.btn-primary#import-submit', { type: 'submit' }, 'Import');
      const cancel = h('button.btn#import-cancel', { type: 'button', on: { click: () => close() } }, 'Cancel');
      const busy = (on) => { submit.disabled = on; cancel.disabled = on; input.disabled = on; submit.textContent = on ? 'Importing…' : 'Import'; form.setAttribute('aria-busy', String(on)); };
      const go = async () => {
        const v = input.value.trim();
        if (!/\d/.test(v)) { err.textContent = 'Paste a link that contains the team ID (a number), or the ID itself.'; input.focus(); return; }
        err.textContent = '';
        busy(true);
        const r = await squads.importLink(v);
        if (!root || !root.isConnected) return;
        busy(false);
        if (!r.ok) { err.textContent = r.error; input.focus(); return; }
        close(false);
        if (r.mine) {
          S().setActive('mine');
          L.app.toast('That team ID is My team, so the app shows My team.');
          window.location.hash = '#/squad';
        } else {
          S().setActive(r.squad.entry_id);
          L.app.toast('Imported ' + String(r.squad.team_name || 'the squad') + '.');
          window.location.hash = '#/squad/' + r.squad.entry_id;
        }
        setTimeout(() => { const b = document.getElementById('import-open'); if (b) b.focus({ preventScroll: true }); }, 60);
      };
      const form = h('form.dialog-form', { novalidate: true, on: { submit: (ev) => { ev.preventDefault(); go(); } } },
        h('h2#import-title', 'Import a squad'),
        h('label.field-label', { for: 'import-link' }, 'Paste a link to an FPL team, or its team ID'),
        input,
        h('p.dialog-help#import-help', 'For example: fantasy.premierleague.com/entry/1234567/event/12'),
        err,
        h('div.dialog-row', cancel, submit),
        h('p.dialog-note', 'The team ID goes to the FPL website through the local helper; the team and manager names are stored on this computer only.'));
      sheet([form], {});
      input.focus();
    },

    // ---------------------------------------------------------------- switcher (squad view header)
    // on: the page it stands on; anywhere but This week the choice changes the squad and stays there
    switcher(on = 'squad') {
      const st = S(), stay = (id) => (ev) => { ev.preventDefault(); if (id === 'mine' || st.squads.has(id)) st.setActive(id); else squads.load(id).then((r) => { if (r.ok) st.setActive(id); else L.app.toast(r.error || 'That squad could not be loaded.', 'error'); }); };
      const items = [{ id: 'mine', name: 'My team', sub: 'the one the app is set up for' }]
        .concat(st.squadList.map((x) => ({ id: x.entry_id, name: String(x.team_name || 'Team ' + x.entry_id), manager: x.manager_name ? String(x.manager_name) : null, fetched: x.fetched_at })));
      return h('div.switcher#squad-switcher', { role: 'group', 'aria-label': 'Squad to show' },
        items.map((it) => h('div.sw-item' + (st.active === it.id ? '.is-active' : ''), { dataset: { id: String(it.id) } },
          h('a.sw-main', { href: squads.route(it.id), 'aria-current': st.active === it.id ? 'true' : null, on: on === 'squad' ? null : { click: stay(it.id) } },
            h('b', it.name), it.manager ? h('span', it.manager) : null,
            h('small', it.id === 'mine' ? it.sub : it.fetched ? 'fetched ' + (fmt.when(it.fetched) || '') : '')),
          it.id === 'mine' ? null : [
            h('button.btn.btn-icon.btn-quiet.btn-sm', { type: 'button', title: 'Refresh ' + it.name, 'aria-label': 'Refresh ' + it.name, dataset: { action: 'refresh' }, on: { click: () => squads.refresh(it.id) } }, icon('refresh')),
            h('button.btn.btn-icon.btn-quiet.btn-sm', { type: 'button', title: 'Remove ' + it.name, 'aria-label': 'Remove ' + it.name, dataset: { action: 'remove' }, on: { click: () => squads.remove(it.id) } }, icon('close'))])),
        h('button.btn.btn-sm.sw-import#import-open', { type: 'button', on: { click: (ev) => squads.openImport(ev.currentTarget) } }, icon('plus'), 'Import a squad'));
    },

    // ---------------------------------------------------------------- the persistent "viewing" line
    paintIndicator() {
      const el = document.getElementById('squad-banner');
      if (!el) return;
      const st = S();
      if (!st.isImported()) { el.hidden = true; L.clear(el); return; }
      const t = st.activeTeam();
      el.hidden = false;
      // compact here; the full squad_note (which squad, anything unusual, a failed update) is on the squad view
      const bits = [t.manager, t.gw != null ? 'GW' + t.gw + ' squad' : 'no squad yet', t.rank != null ? 'rank ' + fmt.int(t.rank) : null].filter(Boolean);
      el.title = t.note || '';
      L.append(L.clear(el), [icon('shirt'),
        h('span.viewing-text', h('span.viewing-label', 'Viewing'), h('b#viewing-team', t.name), h('span.viewing-bits', ' · ' + bits.join(' · '))),
        h('button.btn.btn-sm#back-to-mine', { type: 'button', on: { click: () => squads.backToMine() } }, 'Back to my team')]);
    },
  };
  L.squads = squads;
  L.store.on((reason) => {
    if (reason === 'live') { S().pastSquads.clear(); squads.sync(); }      // newer data: past squads are fetched again when needed
    if (reason === 'squad') squads.ensurePast();
  });
})();

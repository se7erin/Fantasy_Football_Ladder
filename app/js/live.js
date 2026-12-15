/* Live mode. Only active when the app is served over http(s) by the local helper (server/app_server.py);
   opened as a file it stays on the bundled saved snapshot. Contract (same origin):
     GET  /api/status   {state: idle|refreshing|error, progress:{step,done,total}, error, data:{source, decision_gw, results_through, pulled, fetched_at,
                         results_provisional, results_note, in_play}, info:{...}}
     GET  /api/data     {source:"live", datasets:{id:{rows}}, saved:[ids], unavailable_fields:[...], schedule:{...}, fetched_at, chips,
                         results_provisional, results_note, in_play:{gw, matches_played, matches_total}|null} or 404 {source:"saved"}
                        (gw and mygw rows of a provisionally finished gameweek carry provisional: true)
     POST /api/refresh  {deep:bool} -> 202     POST /api/cancel     POST /api/heartbeat
   The page renders from the snapshot at once and swaps in live data when the status says there is a live result.
   Status is read every second while a refresh runs and every few minutes otherwise (so refreshes started elsewhere
   are picked up); failures back off, and after several in a row the helper is reported as stopped. What is on screen
   is never thrown away. describe() turns all of this into the words the pill, briefing and banner show. */
(function () {
  'use strict';
  const L = window.Ladder;
  const opts = window.LADDER_OPTIONS || {};
  const enabled = /^https?:$/.test(window.location.protocol) && !opts.disableLive;
  const HEARTBEAT_MS = opts.heartbeatMs || 20000;        // the helper exits about 3 minutes after the last request
  const POLL_MS = opts.pollMs || 1000;                   // while a refresh runs
  const RECHECK_MS = opts.recheckMs || 180000;           // while idle
  const MAX_BACKOFF_MS = opts.maxBackoffMs || 60000;
  const OFFLINE_AFTER = opts.offlineAfter || 3;          // failed status checks in a row before the helper counts as stopped
  const STALE_MS = opts.staleMs || 3 * 60 * 60 * 1000;   // live data older than this is shown as out of date
  const listeners = [];

  async function api(path, { method = 'GET', body, timeout = 10000 } = {}) {
    const ctrl = typeof AbortController !== 'undefined' ? new AbortController() : null;
    const timer = ctrl ? setTimeout(() => ctrl.abort(), timeout) : null;
    try {
      const res = await window.fetch(path, { method, cache: 'no-store', headers: body ? { 'Content-Type': 'application/json' } : undefined, body: body ? JSON.stringify(body) : undefined, signal: ctrl ? ctrl.signal : undefined });
      const text = await res.text();
      let data = null;
      try { data = text ? JSON.parse(text) : null; } catch (e) { data = null; }
      return { ok: res.ok, status: res.status, data };
    } finally { if (timer) clearTimeout(timer); }
  }

  const live = {
    enabled, HEARTBEAT_MS, RECHECK_MS, STALE_MS, OFFLINE_AFTER,
    state: enabled ? 'connecting' : 'off',    // off | connecting | idle | refreshing | error | offline
    progress: null, error: null, server: null, info: null, failures: 0, dataError: null,
    on(fn) { listeners.push(fn); },
    emit() { for (const fn of listeners) { try { fn(); } catch (e) { console.error(e); } } },
    set(state, progress, error) { this.state = state; this.progress = progress || null; this.error = error || null; this.emit(); },
    notify(msg) { if (L.app && L.app.toast) L.app.toast(msg, 'error'); },

    async start() {
      if (!enabled) return;
      this.heartbeat();
      this._hb = setInterval(() => this.heartbeat(), HEARTBEAT_MS);
      await this.tick();
    },

    // One status check; schedules the next.
    async tick() {
      clearTimeout(this._timer);
      const s = await this.readStatus();
      let next;
      if (s) {
        this.failures = 0;
        if (s.state === 'refreshing') { this.set('refreshing', s.progress, null); next = POLL_MS; }
        else {
          await this.loadData();                 // also picks up a refresh that finished or was started elsewhere
          if (s.state === 'error') this.set('error', null, s.error || 'the last update failed');
          else this.set('idle', null, null);
          next = RECHECK_MS;
        }
      } else {
        this.failures += 1;
        if (this.failures >= OFFLINE_AFTER) this.set('offline', null, 'The local helper has stopped.');
        else this.emit();
        next = Math.min(MAX_BACKOFF_MS, POLL_MS * Math.pow(2, this.failures));
      }
      this._timer = setTimeout(() => this.tick(), next);
    },
    tickSoon() { clearTimeout(this._timer); this._timer = setTimeout(() => this.tick(), POLL_MS); },

    async readStatus() {
      let r;
      try { r = await api('/api/status'); } catch (e) { r = null; }
      if (!r || !r.ok || !r.data || typeof r.data !== 'object') return null;
      this.server = r.data.data && typeof r.data.data === 'object' ? r.data.data : null;
      this.info = r.data.info && typeof r.data.info === 'object' ? r.data.info : null;
      return r.data;
    },

    // Loads /api/data only when the status reports a live result newer than the one shown.
    async loadData() {
      const sv = this.server;
      if (!sv || sv.source !== 'live') return false;
      if (L.store.isLive() && sv.fetched_at && sv.fetched_at === L.store.meta.fetched_at && !this.dataError) return true;
      let r;
      try { r = await api('/api/data', { timeout: 30000 }); } catch (e) { r = null; }
      if (!r || !r.ok || !r.data || r.data.source !== 'live') { this.dataError = 'the live data could not be loaded'; return false; }
      const res = L.store.applyLive(r.data);
      if (!res.ok) { this.dataError = 'the live data could not be used (' + res.reason + ')'; return false; }
      this.dataError = null;
      return true;
    },

    async refresh(deep) {
      if (!enabled) return;
      let r;
      try { r = await api('/api/refresh', { method: 'POST', body: { deep: !!deep } }); } catch (e) { r = null; }
      if (!r) { this.notify('Could not reach the local helper to start an update.'); this.tickSoon(); return; }
      if (r.status === 202 || r.status === 409 || r.ok) { this.dataError = null; this.set('refreshing', { step: 'Starting', done: 0, total: 0 }, null); this.tickSoon(); }
      else this.notify('The update could not start (' + r.status + (r.data && r.data.error ? ': ' + r.data.error : '') + ').');
    },

    async cancel() {
      if (!enabled) return;
      try { await api('/api/cancel', { method: 'POST' }); } catch (e) { /* the next status check tells */ }
      this.tickSoon();
    },

    heartbeat() { api('/api/heartbeat', { method: 'POST', timeout: 5000 }).catch(() => {}); },

    // Why live data counts as out of date, or false: too old, or a deadline / the estimated end of the gameweek
    // being played has passed since it was fetched (the same rule the helper uses at launch).
    staleReason(now = Date.now()) {
      const m = L.store.meta, t = Date.parse(m.fetched_at || '');
      if (!L.store.isLive() || !isFinite(t)) return false;
      const sch = m.schedule || {};
      for (const [k, why] of [['next_deadline', 'a deadline has passed since'], ['squads_gw_end_estimate', 'the gameweek being played has probably finished since']]) {
        const v = Date.parse(sch[k] || '');
        if (isFinite(v) && t < v && v <= now) return why;
      }
      if (now - t > STALE_MS) return 'it is more than ' + Math.round(STALE_MS / 3600000) + ' hours old';
      return false;
    },

    // The words for the status pill, the briefing eyebrow and the banner. kind: file | saved | live | busy | stale | failed | offline
    describe() {
      const S = L.store, m = S.meta, f = L.fmt, isLive = S.isLive();
      const dGw = m.season_over || !L.isNum(m.decision_gw) ? null : m.decision_gw;     // the data's own gameweek, never the past one being viewed
      const at = f.when(m.fetched_at), atShort = f.when(m.fetched_at, true);
      const pulledShort = f.dateShort(m.pulled);
      const rt = 'results through GW' + m.results_through + (m.results_provisional ? ' (provisional)' : '');
      const gwLong = dGw != null ? 'GW' + dGw + ' decisions · ' + rt : 'season finished · ' + rt;
      const gwShort = dGw != null ? 'GW' + dGw : 'season over';
      const savedLong = 'Saved snapshot · ' + (dGw != null ? 'GW' + dGw + ' · ' : 'season finished · ') + m.pulled;
      const savedShort = 'Saved · ' + (dGw != null ? 'GW' + dGw + ' · ' : '') + pulledShort;
      const showing = isLive ? 'data last updated ' + (at || 'earlier') : 'the saved snapshot (' + m.pulled + ')';
      let kind;
      if (!enabled) kind = 'file';
      else if (this.state === 'refreshing') kind = 'busy';
      else if (this.state === 'offline') kind = 'offline';
      else if (this.state === 'error' || this.dataError) kind = 'failed';
      else if (this.staleReason()) kind = 'stale';
      else kind = isLive ? 'live' : 'saved';
      const lastLong = isLive ? 'Last updated ' + (at || 'earlier') : savedLong;
      const lastShort = isLive ? 'Updated ' + (atShort || 'earlier') : savedShort;
      switch (kind) {
        case 'busy': {
          const p = this.progress || {};
          const prog = L.isNum(p.total) && p.total > 0 ? ' ' + (p.done || 0) + '/' + p.total : '';
          return { kind, tone: 'busy', long: 'Updating…' + prog, short: 'Updating…' + prog, eyebrow: (isLive ? 'Live data' : 'Saved snapshot') + ' · updating', banner: null };
        }
        case 'live':
          return { kind, tone: 'ok', long: 'Live · ' + gwLong + (at ? ' · updated ' + at : ''), short: 'Live · ' + gwShort + (atShort ? ' · ' + atShort : ''), eyebrow: 'Live data' + (at ? ' · updated ' + at : ''), banner: null };
        case 'stale': {
          const why = this.staleReason();
          return { kind, tone: 'warn', long: lastLong + ' · out of date', short: lastShort + ' · out of date', eyebrow: lastLong + ' · out of date',
            banner: { text: 'This data was last updated ' + at + ' and may be out of date: ' + why + '.', action: 'update' } };
        }
        case 'failed':
          return { kind, tone: 'warn', long: lastLong + ' · could not update', short: lastShort + ' · failed', eyebrow: lastLong + ' · could not update',
            banner: { text: 'Could not update: ' + (this.error || this.dataError || 'unknown error') + '. Showing ' + showing + '.', action: 'retry' } };
        case 'offline':
          return { kind, tone: 'warn', long: lastLong + ' · offline', short: lastShort + ' · offline', eyebrow: lastLong + ' · offline',
            banner: { text: 'The local helper has stopped — relaunch the app to update. Showing ' + showing + '.', action: null } };
        default:
          return { kind, tone: 'neutral', long: savedLong, short: savedShort, eyebrow: 'Saved snapshot', banner: null };
      }
    },
  };
  L.live = live;
  L.api = api;            // shared with squads.js
})();

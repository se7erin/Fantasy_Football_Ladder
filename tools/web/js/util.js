/* Shared helpers. Everything hangs off window.Ladder; no other globals. All text goes in with textContent. */
(function () {
  'use strict';
  const L = (window.Ladder = window.Ladder || {});

  // h('div#id.card.card-pad', {attrs}, ...children). Strings become text nodes; never parsed as HTML.
  function h(tag, props, ...kids) {
    const m = /^([a-z][a-z0-9-]*)?((?:[#.][\w-]+)*)$/i.exec(tag);
    if (!m) throw new Error('bad tag ' + tag);
    const el = document.createElement(m[1] || 'div');
    const cls = [];
    for (const t of m[2].match(/[#.][\w-]+/g) || []) { if (t[0] === '#') el.id = t.slice(1); else cls.push(t.slice(1)); }
    if (cls.length) el.className = cls.join(' ');
    if (props && (typeof props !== 'object' || props instanceof Node || Array.isArray(props))) { kids.unshift(props); props = null; }
    if (props) {
      for (const [k, v] of Object.entries(props)) {
        if (v == null || v === false) continue;
        if (k === 'class') el.className = (el.className ? el.className + ' ' : '') + v;
        else if (k === 'text') el.textContent = v;
        else if (k === 'on') for (const [ev, fn] of Object.entries(v)) el.addEventListener(ev, fn);
        else if (k === 'dataset') for (const [dk, dv] of Object.entries(v)) { if (dv != null) el.dataset[dk] = dv; }
        else if (k === 'style') for (const [sk, sv] of Object.entries(v)) { if (sv != null) el.style.setProperty(sk, sv); }
        else if (k in el && typeof v !== 'string' && k !== 'list') el[k] = v;
        else el.setAttribute(k, v === true ? '' : v);
      }
    }
    append(el, kids);
    return el;
  }
  function append(el, kids) {
    for (const k of kids) {
      if (k == null || k === false || k === true) continue;
      if (Array.isArray(k)) append(el, k);
      else el.appendChild(k instanceof Node ? k : document.createTextNode(String(k)));
    }
    return el;
  }
  const SVGNS = 'http://www.w3.org/2000/svg';
  function icon(name, cls) {
    const svg = document.createElementNS(SVGNS, 'svg');
    svg.setAttribute('aria-hidden', 'true');
    svg.setAttribute('focusable', 'false');
    svg.setAttribute('class', 'ico' + (cls ? ' ' + cls : ''));
    const use = document.createElementNS(SVGNS, 'use');
    use.setAttribute('href', '#i-' + name);
    svg.appendChild(use);
    return svg;
  }
  function clear(el) { while (el.firstChild) el.removeChild(el.firstChild); return el; }

  const MINUS = '−', DASH = '—';
  const isNum = (v) => typeof v === 'number' && isFinite(v);
  const fmt = {
    dash: DASH,
    price: (v) => (isNum(v) ? '£' + v.toFixed(1) + 'm' : DASH),
    priceDiff: (v) => (isNum(v) ? (v > 0.04 ? '+' : v < -0.04 ? MINUS : '±') + '£' + Math.abs(v).toFixed(1) + 'm' : DASH),
    pct: (v, d = 0) => (isNum(v) ? (d ? v.toFixed(d) : String(Math.round(v))) + '%' : DASH),
    num: (v, d = 1) => (isNum(v) ? v.toFixed(d) : DASH),
    int: (v) => (isNum(v) ? Math.round(v).toLocaleString('en-GB') : DASH),
    signed: (v, d = 1) => (isNum(v) ? (v > 0 ? '+' : v < 0 ? MINUS : '') + Math.abs(v).toFixed(d) : DASH),
    compact: (v) => (!isNum(v) ? DASH : Math.abs(v) >= 1e6 ? (v / 1e6).toFixed(Math.abs(v) >= 1e7 ? 1 : 2).replace(/\.?0+$/, '') + 'M' : Math.abs(v) >= 1e4 ? Math.round(v / 1e3) + 'K' : Math.round(v).toLocaleString('en-GB')),
    gw: (n) => (isNum(n) ? 'GW' + n : DASH),
    // A fetch time in local time: "21:58" today, otherwise "5 Dec 21:58" (short: "5 Dec"); the year only when it differs.
    when: (iso, short) => {
      const d = iso ? new Date(iso) : null;
      if (!d || isNaN(d)) return null;
      const now = new Date(), same = d.toDateString() === now.toDateString();
      const hm = String(d.getHours()).padStart(2, '0') + ':' + String(d.getMinutes()).padStart(2, '0');
      const date = d.getDate() + ' ' + d.toLocaleString('en-GB', { month: 'short' }) + (d.getFullYear() !== now.getFullYear() ? ' ' + d.getFullYear() : '');
      if (short) return same ? hm : date;
      return same ? hm : date + ' ' + hm;
    },
    time: (iso) => fmt.when(iso),
    // "28 Nov 2026" -> "28 Nov" when it is this year
    dateShort: (s) => { const m = /^(.*\S)\s+(\d{4})$/.exec(String(s || '')); return m && Number(m[2]) === new Date().getFullYear() ? m[1] : String(s || ''); },
    plural: (n, one, many) => n + ' ' + (n === 1 ? one : many || one + 's'),
    list: (items) => (items.length <= 1 ? items.join('') : items.slice(0, -1).join(', ') + ' and ' + items[items.length - 1]),
  };

  // Accent-insensitive search key (NFD drops most marks; a few letters need mapping).
  const EXTRA = { 'ø': 'o', 'Ø': 'o', 'ß': 'ss', 'ı': 'i', 'ł': 'l', 'Ł': 'l', 'đ': 'd', 'Đ': 'd', 'æ': 'ae', 'œ': 'oe' };
  function norm(s) {
    return String(s || '').replace(/[øØßıłŁđĐæœ]/g, (c) => EXTRA[c]).normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase().trim();
  }

  const storage = {
    get(k, fallback) { try { const v = window.localStorage.getItem(k); return v == null ? fallback : JSON.parse(v); } catch (e) { return fallback; } },
    set(k, v) { try { window.localStorage.setItem(k, JSON.stringify(v)); } catch (e) { /* private mode or blocked: fine */ } },
  };
  function debounce(fn, ms) { let t; return function (...a) { clearTimeout(t); t = setTimeout(() => fn.apply(this, a), ms); }; }
  const by = (f, dir = 1) => (a, b) => { const x = f(a), y = f(b); return (x == null) - (y == null) || (x < y ? -dir : x > y ? dir : 0); };
  const sum = (arr, f) => arr.reduce((s, x) => s + (f ? f(x) : x), 0);

  L.h = h; L.append = append; L.icon = icon; L.clear = clear; L.fmt = fmt; L.norm = norm; L.storage = storage;
  L.debounce = debounce; L.by = by; L.sum = sum; L.isNum = isNum; L.SVGNS = SVGNS;
})();

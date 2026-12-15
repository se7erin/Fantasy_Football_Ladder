/* Host runtime for the two original dashboard fragments (source/page3, source/page2), kept as they were.
   It provides the globals the fragments expect: dash.data(id), dash.draw(name, fn), dash.colors.
   Semantics mirror source/test/t3.mjs: dash.data returns {status, data} with fresh row copies;
   dash.draw(name, fn) registers a renderer for every [data-draw="name"] element; dash.draw(name) re-runs it.
   Data is bundled, so every dataset is 'ok' straight away (the fragments need no loading -> ok step:
   each renderer handles 'ok' fully and clears its own skeleton). Draws run once after the page has parsed,
   again for charts when the width changes. A dataset id that is not bundled shows a visible error. */
(function () {
  'use strict';
  var map = window.CLASSIC_MAP || {};
  var bundles = [window.LADDER_DATA && window.LADDER_DATA.datasets, window.LADDER_CLASSIC_P2].filter(Boolean);
  var draws = Object.create(null), started = false, shown = Object.create(null);

  function rowsFor(id) {
    var key = map[id];
    if (!key) return null;
    for (var i = 0; i < bundles.length; i++) if (bundles[i][key]) return bundles[i][key];
    return null;
  }
  function banner(msg) {
    if (shown[msg]) return;
    shown[msg] = true;
    var show = function () {
      var host = document.getElementById('dash-root') || document.body;
      var box = document.getElementById('classic-errors');
      if (!box) { box = document.createElement('div'); box.id = 'classic-errors'; box.className = 'classic-error'; box.setAttribute('role', 'alert'); host.insertBefore(box, host.firstChild); }
      var p = document.createElement('p'); p.textContent = msg; box.appendChild(p);
    };
    if (document.body) show(); else document.addEventListener('DOMContentLoaded', show);
    if (window.console) console.error('[classic] ' + msg);
  }
  function run(name) {
    var fn = draws[name];
    if (!fn) { banner('This page asked for a drawing called "' + name + '" that has no code.'); return; }
    var els = document.querySelectorAll('[data-draw="' + name + '"]');
    for (var i = 0; i < els.length; i++) {
      try { fn(els[i]); } catch (e) { banner('Drawing "' + name + '" failed: ' + (e && e.message)); }
    }
  }
  window.dash = {
    colors: ['var(--dash-c1)', 'var(--dash-c2)', 'var(--dash-c3)', 'var(--dash-c4)', 'var(--dash-c5)'],
    data: function (id) {
      var rows = rowsFor(id);
      if (!rows) { banner('Dataset "' + id + '" is not bundled with this page.'); return { status: 'error', data: [] }; }
      return { status: 'ok', data: rows.map(function (r) { return Object.assign({}, r); }) };
    },
    draw: function (name, fn) {
      if (typeof fn === 'function') { draws[name] = fn; if (started) run(name); } else run(name);
    },
    registered: function () { return Object.keys(draws); },   // for the tests: names that have code
  };
  function start() {
    started = true;
    Object.keys(draws).forEach(run);
    var seen = Object.create(null), els = document.querySelectorAll('[data-draw]');
    for (var i = 0; i < els.length; i++) {
      var n = els[i].getAttribute('data-draw');
      if (!seen[n] && !draws[n]) banner('Element asks for drawing "' + n + '" but the page has no code for it.');
      seen[n] = true;
    }
    document.documentElement.setAttribute('data-ready', '1');
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start); else setTimeout(start, 0);
  var lastW = 0, t = null;
  window.addEventListener('resize', function () {
    clearTimeout(t);
    t = setTimeout(function () {
      var w = document.documentElement.clientWidth;
      if (w === lastW) return;
      lastW = w;
      Object.keys(draws).forEach(function (n) {
        var els = document.querySelectorAll('[data-draw="' + n + '"]');
        for (var i = 0; i < els.length; i++) if (els[i].querySelector('svg')) { try { draws[n](els[i]); } catch (e) { banner('Drawing "' + n + '" failed: ' + (e && e.message)); } }
      });
    }, 150);
  });
})();

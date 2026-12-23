/* Charts drawn with d3 v7. Each chart sizes itself to its container and is redrawn when the width changes.
   Marks follow the dataviz rules used for this app: thin bars with a rounded data end, 2px lines,
   8px+ markers with a surface ring, hairline grid, text in text colours, a legend for 2+ series. */
(function () {
  'use strict';
  const L = window.Ladder;
  const { h, fmt } = L;
  const C = {};
  const mounted = new Set();

  function widthOf(el, fallback) {
    const w = el.clientWidth || (el.getBoundingClientRect ? el.getBoundingClientRect().width : 0);
    return Math.max(260, Math.floor(w || fallback || 640));
  }
  function draw(rec) {
    rec.w = widthOf(rec.el, rec.fallback);
    L.clear(rec.el);
    try { rec.fn(rec.el, rec.w); } catch (e) { console.error(e); L.clear(rec.el).append(h('p.faint', 'This chart could not be drawn.')); }
  }
  // Mounts a chart: fn(el, width) draws into el now and again whenever its width changes.
  C.mount = function (el, fn, fallback) { const rec = { el, fn, fallback, w: 0 }; mounted.add(rec); draw(rec); return el; };
  C.resize = function () {
    for (const rec of Array.from(mounted)) {
      if (!rec.el.isConnected) { mounted.delete(rec); continue; }
      if (widthOf(rec.el, rec.fallback) !== rec.w) draw(rec);
    }
  };
  C.chart = function (cls, fn, fallback) { const el = h('div.chart' + (cls ? '.' + cls : '')); C.mount(el, fn, fallback); return el; };

  // ---- tooltip (one element for the whole app)
  C.tip = {
    show(ev, title, rows) {
      const el = document.getElementById('tip');
      if (!el) return;
      L.clear(el);
      if (title) el.appendChild(h('div.tip-title', title));
      for (const r of rows || []) {
        el.appendChild(h('div.tip-row', r.c ? h('span.tip-key', { style: { '--c': r.c } }) : null, h('b', r.value), r.label ? h('span', r.label) : null));
      }
      el.hidden = false;
      const x = ev && ev.clientX != null ? ev.clientX : 0, y = ev && ev.clientY != null ? ev.clientY : 0;
      const w = el.offsetWidth || 160, ht = el.offsetHeight || 60, vw = window.innerWidth || 1024;
      el.style.left = Math.max(8, Math.min(vw - w - 8, x + 14)) + 'px';
      el.style.top = Math.max(8, y - ht - 12) + 'px';
    },
    hide() { const el = document.getElementById('tip'); if (el) el.hidden = true; },
  };

  // ---- helpers
  function svgIn(el, W, H, aria) {
    return d3.select(el).append('svg').attr('viewBox', `0 0 ${W} ${H}`).attr('width', W).attr('height', H)
      .attr('role', 'img').attr('aria-label', aria || '').attr('preserveAspectRatio', 'xMinYMin meet');
  }
  function textWidth(svg, text, cls) {
    const t = svg.append('text').attr('class', cls || null).text(text);
    const n = t.node();
    const w = n.getComputedTextLength ? n.getComputedTextLength() : 0;
    t.remove();
    return w || String(text).length * 6.4;
  }
  function vbar(x, y0, y1, w, r) {
    const top = Math.min(y0, y1), bot = Math.max(y0, y1), rr = Math.max(0, Math.min(r, w / 2, bot - top));
    if (y1 <= y0) return `M${x},${bot}V${top + rr}Q${x},${top} ${x + rr},${top}H${x + w - rr}Q${x + w},${top} ${x + w},${top + rr}V${bot}Z`;
    return `M${x},${top}V${bot - rr}Q${x},${bot} ${x + rr},${bot}H${x + w - rr}Q${x + w},${bot} ${x + w},${bot - rr}V${top}Z`;
  }
  function hbar(x0, x1, y, ht, r) {
    const w = Math.max(0, x1 - x0), rr = Math.max(0, Math.min(r, ht / 2, w));
    return `M${x0},${y}H${x0 + w - rr}Q${x0 + w},${y} ${x0 + w},${y + rr}V${y + ht - rr}Q${x0 + w},${y + ht} ${x0 + w - rr},${y + ht}H${x0}Z`;
  }
  function yGrid(g, y, ticks, x0, x1, format) {
    g.append('g').attr('class', 'grid').selectAll('line').data(ticks).join('line')
      .attr('x1', x0).attr('x2', x1).attr('y1', (d) => Math.round(y(d)) + 0.5).attr('y2', (d) => Math.round(y(d)) + 0.5);
    g.append('g').selectAll('text').data(ticks).join('text').attr('x', x0 - 8).attr('y', (d) => y(d)).attr('dy', '0.32em')
      .attr('text-anchor', 'end').text((d) => (format ? format(d) : d));
  }
  function legend(items) {
    return h('div.legend', items.map((it) => h('span', h('i', { class: it.kind || null, style: { '--c': it.c } }), it.label)));
  }
  C.legend = legend;
  const hover = (sel, enter, leave) => sel.on('pointerenter pointermove', enter).on('pointerleave', leave || (() => C.tip.hide()));

  // Provisional values (a gameweek FPL has not confirmed yet) are hatched with a dashed outline, never told by colour alone.
  let hatchN = 0;
  function hatch(svg, color) {
    const id = 'ladder-hatch-' + (++hatchN);
    const p = svg.append('defs').append('pattern').attr('id', id).attr('patternUnits', 'userSpaceOnUse').attr('width', 6).attr('height', 6).attr('patternTransform', 'rotate(45)');
    p.append('rect').attr('width', 6).attr('height', 6).style('fill', color).style('opacity', 0.16);
    p.append('line').attr('x1', 1.5).attr('y1', 0).attr('x2', 1.5).attr('y2', 6).style('stroke', color).style('stroke-width', 2.4);
    return 'url(#' + id + ')';
  }
  function provisional(bars, svg, color, isProv) {
    const sel = bars.filter(isProv);
    if (sel.empty()) return;
    const fill = hatch(svg, color);
    sel.classed('is-prov', true).style('fill', fill).style('stroke', color).style('stroke-width', 1.4).style('stroke-dasharray', '3 2');
  }

  // ---- vertical bars, one value per category. data: [{key, label, value, color, sub, tip:{title, rows}}]
  C.columns = function (el, W, cfg) {
    const data = cfg.data, H = cfg.height || 220;
    const m = { t: 22, r: 6, b: cfg.sub ? 40 : 26, l: 34 };
    const vals = data.map((d) => d.value).filter(L.isNum);
    const hi = cfg.yMax || Math.max(1, d3.max(vals) || 1), lo = Math.min(0, d3.min(vals) || 0);
    const x = d3.scaleBand().domain(data.map((d) => d.key)).range([m.l, W - m.r]).paddingInner(0.28).paddingOuter(0.14);
    const y = d3.scaleLinear().domain([lo, hi]).nice().range([H - m.b, m.t]);
    const svg = svgIn(el, W, H, cfg.aria);
    yGrid(svg, y, y.ticks(4), m.l, W - m.r, cfg.yFormat);
    const bw = Math.min(cfg.barMax || 34, x.bandwidth()), off = (x.bandwidth() - bw) / 2;
    const g = svg.append('g');
    g.selectAll('path').data(data.filter((d) => L.isNum(d.value))).join('path').attr('class', 'bar').attr('data-key', (d) => d.key)
      .attr('d', (d) => vbar(x(d.key) + off, y(0), y(d.value), bw, 4))
      .style('fill', (d) => (d.outline ? 'var(--surface)' : d.color || 'var(--ink-2)')).style('stroke', (d) => (d.outline ? d.color || 'var(--ink-2)' : null))
      .style('stroke-width', (d) => (d.outline ? 2 : null)).style('stroke-dasharray', (d) => (d.outline ? '4 2' : null))
      .style('opacity', (d) => (cfg.emphasis && d.key !== cfg.emphasis ? 0.38 : 1));
    if (data.length <= 14) {
      svg.append('g').selectAll('text').data(data).join('text').attr('class', (d) => (cfg.emphasis === d.key ? 't-strong' : 't-ink2'))
        .attr('x', (d) => x(d.key) + x.bandwidth() / 2).attr('y', (d) => (L.isNum(d.value) ? y(Math.max(0, d.value)) - 6 : y(0) - 6))
        .attr('text-anchor', 'middle').text((d) => (L.isNum(d.value) ? (cfg.valueFormat || fmt.num)(d.value) : fmt.dash));
    }
    svg.append('line').attr('class', 'axis-line').attr('x1', m.l).attr('x2', W - m.r).attr('y1', Math.round(y(0)) + 0.5).attr('y2', Math.round(y(0)) + 0.5);
    const labs = svg.append('g').selectAll('g').data(data).join('g').attr('transform', (d) => `translate(${x(d.key) + x.bandwidth() / 2},${H - m.b + 15})`);
    labs.append('text').attr('text-anchor', 'middle').attr('class', (d) => (cfg.emphasis === d.key ? 't-strong' : 't-ink2')).text((d) => d.label);
    if (cfg.sub) labs.append('text').attr('y', 14).attr('text-anchor', 'middle').text((d) => d.sub || '');
    hover(svg.append('g').selectAll('rect').data(data).join('rect').attr('class', 'hit')
      .attr('x', (d) => x(d.key)).attr('width', x.bandwidth()).attr('y', m.t).attr('height', H - m.t - m.b + 16),
    (ev, d) => d.tip && C.tip.show(ev, d.tip.title, d.tip.rows));
  };

  // ---- grouped bars: categories x series. cfg: {cats:[{key,label,color}], series:[{key,name,value(cat), opacity}]}
  C.grouped = function (el, W, cfg) {
    const H = cfg.height || 250, m = { t: 22, r: 6, b: 30, l: 34 };
    const all = cfg.cats.flatMap((c) => cfg.series.map((s) => s.value(c))).filter(L.isNum);
    const x = d3.scaleBand().domain(cfg.cats.map((c) => c.key)).range([m.l, W - m.r]).paddingInner(0.3).paddingOuter(0.12);
    const xs = d3.scaleBand().domain(cfg.series.map((s) => s.key)).range([0, x.bandwidth()]).paddingInner(0.08);
    const y = d3.scaleLinear().domain([0, Math.max(1, d3.max(all) || 1)]).nice().range([H - m.b, m.t]);
    const svg = svgIn(el, W, H, cfg.aria);
    yGrid(svg, y, y.ticks(4), m.l, W - m.r, cfg.yFormat);
    const bw = Math.min(26, xs.bandwidth()), inner = (xs.bandwidth() - bw) / 2;
    for (const s of cfg.series) {
      const pts = cfg.cats.map((c) => ({ c, v: s.value(c) })).filter((d) => L.isNum(d.v));
      svg.append('g').selectAll('path').data(pts).join('path').attr('class', 'bar').attr('data-series', s.key)
        .attr('d', (d) => vbar(x(d.c.key) + xs(s.key) + inner, y(0), y(d.v), bw, 4)).style('fill', (d) => d.c.color).style('opacity', s.opacity || 1);
      if (cfg.labels !== false && xs.bandwidth() >= 18) svg.append('g').selectAll('text').data(pts).join('text').attr('class', 't-ink2')
        .attr('x', (d) => x(d.c.key) + xs(s.key) + xs.bandwidth() / 2).attr('y', (d) => y(d.v) - 5).attr('text-anchor', 'middle').style('font-size', '10px')
        .text((d) => (cfg.valueFormat || fmt.num)(d.v));
    }
    svg.append('line').attr('class', 'axis-line').attr('x1', m.l).attr('x2', W - m.r).attr('y1', Math.round(y(0)) + 0.5).attr('y2', Math.round(y(0)) + 0.5);
    svg.append('g').selectAll('text').data(cfg.cats).join('text').attr('class', 't-ink2').attr('x', (c) => x(c.key) + x.bandwidth() / 2).attr('y', H - m.b + 16)
      .attr('text-anchor', 'middle').text((c) => c.label);
    hover(svg.append('g').selectAll('rect').data(cfg.cats).join('rect').attr('class', 'hit').attr('x', (c) => x(c.key)).attr('width', x.bandwidth())
      .attr('y', m.t).attr('height', H - m.t - m.b + 18),
    (ev, c) => C.tip.show(ev, c.tipTitle || c.label, cfg.series.map((s) => ({ c: c.color, value: (cfg.valueFormat || fmt.num)(s.value(c)), label: s.name }))));
  };

  // ---- horizontal bars in groups. cfg: {groups:[{name, rows:[{label, value, tip}]}], format, color}
  C.hbars = function (el, W, cfg) {
    const rowH = 28, gapH = 26, m = { t: 6, r: 44, b: 22, l: Math.min(W * 0.48, cfg.labelWidth || 230) };
    let H = m.t + m.b; for (const g of cfg.groups) H += gapH + g.rows.length * rowH;
    const all = cfg.groups.flatMap((g) => g.rows.map((r) => r.value)).filter(L.isNum);
    const x = d3.scaleLinear().domain([0, Math.max(1, d3.max(all) || 1)]).nice().range([m.l, W - m.r]);
    const svg = svgIn(el, W, H, cfg.aria);
    svg.append('g').attr('class', 'grid').selectAll('line').data(x.ticks(4)).join('line').attr('x1', (d) => Math.round(x(d)) + 0.5).attr('x2', (d) => Math.round(x(d)) + 0.5).attr('y1', m.t).attr('y2', H - m.b);
    svg.append('g').selectAll('text').data(x.ticks(4)).join('text').attr('x', (d) => x(d)).attr('y', H - 6).attr('text-anchor', 'middle').text((d) => d);
    let yy = m.t;
    for (const g of cfg.groups) {
      svg.append('text').attr('class', 't-ink').attr('x', 0).attr('y', yy + 17).style('font-weight', 650).text(g.name);
      yy += gapH;
      const best = d3.max(g.rows, (r) => r.value);
      for (const r of g.rows) {
        const row = svg.append('g').attr('transform', `translate(0,${yy})`);
        const lab = row.append('text').attr('class', 't-ink2').attr('x', 10).attr('y', rowH / 2).attr('dy', '0.32em').text(r.label);
        const maxw = m.l - 18;
        if (textWidth(svg, r.label) > maxw) { let s = r.label; while (s.length > 4 && textWidth(svg, s + '…') > maxw) s = s.slice(0, -1); lab.text(s + '…'); lab.append('title').text(r.label); }
        if (L.isNum(r.value)) row.append('path').attr('class', 'bar').attr('d', hbar(x(0), x(r.value), (rowH - 12) / 2, 12, 4)).style('fill', cfg.color || 'var(--ink-2)').style('opacity', r.value === best ? 1 : 0.55);
        row.append('text').attr('class', r.value === best ? 't-strong' : 't-ink2').attr('x', x(r.value || 0) + 6).attr('y', rowH / 2).attr('dy', '0.32em').text(cfg.format ? cfg.format(r.value) : fmt.num(r.value));
        hover(row.append('rect').attr('class', 'hit').attr('x', 0).attr('width', W).attr('height', rowH), (ev) => r.tip && C.tip.show(ev, r.tip.title, r.tip.rows));
        yy += rowH;
      }
    }
  };

  // ---- multi-series lines with a crosshair. cfg: {xs, series:[{key,name,color,points:[{x,y}]}], yFormat, xFormat, invert, height, yDomain, zero}
  C.lines = function (el, W, cfg) {
    const H = cfg.height || 240, m = { t: 14, r: cfg.endLabels ? 70 : 14, b: 26, l: cfg.left || 44 };
    const xs = cfg.xs;
    const x = d3.scalePoint().domain(xs).range([m.l, W - m.r]).padding(0.25);
    const ys = cfg.series.flatMap((s) => s.points.map((p) => p.y)).filter(L.isNum);
    let dom = cfg.yDomain || [cfg.zero ? Math.min(0, d3.min(ys)) : d3.min(ys), d3.max(ys)];
    if (dom[0] === dom[1]) dom = [dom[0] - 1, dom[1] + 1];
    const y = d3.scaleLinear().domain(dom).nice().range(cfg.invert ? [m.t, H - m.b] : [H - m.b, m.t]);
    const svg = svgIn(el, W, H, cfg.aria);
    yGrid(svg, y, y.ticks(cfg.ticks || 4), m.l, W - m.r, cfg.yFormat);
    // every k-th x label (counted back from the last) when the labels would otherwise run into each other
    const xl = (d) => String((cfg.xLabel || cfg.xFormat || ((v) => v))(d));       // xLabel: shorter on the axis than in the tooltip
    const stepX = xs.length > 1 ? Math.abs(x(xs[1]) - x(xs[0])) : Infinity;
    const every = Math.max(1, Math.ceil((Math.max(...xs.map((d) => xl(d).length)) * 6.6 + 8) / stepX));
    svg.append('g').selectAll('text').data(xs.filter((_, i) => (xs.length - 1 - i) % every === 0)).join('text').attr('x', (d) => x(d)).attr('y', H - 8).attr('text-anchor', 'middle').text(xl);
    const line = d3.line().defined((p) => L.isNum(p.y)).x((p) => x(p.x)).y((p) => y(p.y)).curve(cfg.straight ? d3.curveLinear : d3.curveMonotoneX);
    const prov = cfg.provisional || (() => false);
    for (const s of cfg.series) {
      svg.append('path').attr('class', 'series').attr('data-key', s.key).attr('d', line(s.points)).style('fill', 'none').style('stroke', s.color).style('stroke-width', s.width || 2)
        .style('stroke-linejoin', 'round').style('stroke-linecap', 'round').style('opacity', s.opacity || 1).style('stroke-dasharray', s.dash || null);
      if (s.dots !== false) svg.append('g').selectAll('circle').data(s.points.filter((p) => L.isNum(p.y))).join('circle')
        .attr('class', (p) => (prov(p.x) ? 'is-prov' : null)).attr('cx', (p) => x(p.x)).attr('cy', (p) => y(p.y)).attr('r', s.r || 3.5)
        .style('fill', (p) => (prov(p.x) ? 'var(--surface)' : s.color)).style('stroke', (p) => (prov(p.x) ? s.color : 'var(--surface)')).style('stroke-width', 2);   // hollow: provisional
    }
    if (cfg.endLabels) {
      const ends = cfg.series.map((s) => { const p = s.points.filter((q) => L.isNum(q.y)).slice(-1)[0]; return p ? { s, y: y(p.y), v: p.y } : null; }).filter(Boolean).sort((a, b) => a.y - b.y);
      for (let i = 1; i < ends.length; i++) if (ends[i].y - ends[i - 1].y < 13) ends[i].skip = true;
      svg.append('g').selectAll('text').data(ends.filter((e) => !e.skip)).join('text').attr('class', 't-ink2').attr('x', W - m.r + 8).attr('y', (e) => e.y).attr('dy', '0.32em')
        .text((e) => (cfg.yFormat ? cfg.yFormat(e.v) : e.v) + ' ' + (e.s.short || ''));
    }
    const cross = svg.append('line').attr('class', 'axis-line').attr('y1', m.t).attr('y2', H - m.b).style('opacity', 0);
    const step = x.step();
    hover(svg.append('g').selectAll('rect').data(xs).join('rect').attr('class', 'hit').attr('x', (d) => x(d) - step / 2).attr('width', step).attr('y', m.t).attr('height', H - m.t - m.b),
      (ev, d) => {
        cross.attr('x1', x(d)).attr('x2', x(d)).style('opacity', 1);
        C.tip.show(ev, (cfg.xFormat ? cfg.xFormat(d) : String(d)) + (prov(d) ? ' (provisional)' : ''), cfg.series.map((s) => { const p = s.points.find((q) => q.x === d); return { c: s.color, value: p && L.isNum(p.y) ? (cfg.tipFormat || cfg.yFormat || fmt.num)(p.y) : fmt.dash, label: s.name }; }));
      }, () => { cross.style('opacity', 0); C.tip.hide(); });
  };

  // ---- a player's climb: label after each gameweek on the ladder rungs (step chart). rows: [{gw, label, boxes, ticked}]
  C.climb = function (el, W, cfg) {
    const S = L.store, rungs = S.LABELS;
    const H = 236, m = { t: 12, r: 16, b: 26, l: 100 };
    const gws = cfg.gws;
    const x = d3.scalePoint().domain(gws).range([m.l + 10, W - m.r - 6]);
    const y = d3.scalePoint().domain(rungs.map((l) => l.key)).range([m.t + 8, H - m.b - 8]);
    const svg = svgIn(el, W, H, cfg.aria);
    const rg = svg.append('g');
    rg.selectAll('line').data(rungs).join('line').attr('class', 'grid').attr('x1', m.l).attr('x2', W - m.r).attr('y1', (l) => Math.round(y(l.key)) + 0.5).attr('y2', (l) => Math.round(y(l.key)) + 0.5);
    const lab = rg.selectAll('g').data(rungs).join('g').attr('transform', (l) => `translate(0,${y(l.key)})`);
    lab.append('rect').attr('x', 0).attr('y', -8).attr('width', 16).attr('height', 16).attr('rx', 4).style('fill', (l) => `var(--l-${l.id})`);
    lab.append('text').attr('x', 8).attr('dy', '0.34em').attr('text-anchor', 'middle').style('font-weight', 700).style('font-size', '10px').style('fill', (l) => `var(--l-${l.id}-on)`).text((l) => l.letter);
    lab.append('text').attr('class', 't-ink2').attr('x', 24).attr('dy', '0.32em').text((l) => (l.key === 'N' ? 'N (nothing)' : l.lane === 'none' ? l.key + ' (0–1 boxes)' : l.name));
    const later = (g) => cfg.asOf != null && g > cfg.asOf;             // after the past gameweek being viewed: greyed
    svg.append('g').selectAll('text').data(gws).join('text').attr('class', (d) => (later(d) ? 'is-later' : null)).attr('x', (d) => x(d)).attr('y', H - 6).attr('text-anchor', 'middle')
      .style('opacity', (d) => (later(d) ? 0.45 : null)).text((d) => 'GW' + d);
    const pts = cfg.rows.filter((r) => S.BY_KEY[r.label] && gws.includes(r.gw));
    const line = d3.line().x((r) => x(r.gw)).y((r) => y(r.label)).curve(d3.curveStepAfter);
    const known = pts.filter((r) => !later(r.gw)), after = pts.filter((r, i) => later(r.gw) || (i + 1 < pts.length && later(pts[i + 1].gw)));
    svg.append('path').attr('d', line(known)).style('fill', 'none').style('stroke', 'var(--ink-2)').style('stroke-width', 2).style('stroke-linejoin', 'round');
    if (after.length > 1) svg.append('path').attr('class', 'is-later').attr('d', line(after)).style('fill', 'none').style('stroke', 'var(--ink-3)').style('stroke-width', 1.5).style('stroke-dasharray', '3 3').style('opacity', 0.6);
    if (cfg.asOf != null && gws.includes(cfg.asOf) && gws.some(later)) {
      const xa = x(cfg.asOf) + x.step() / 2;
      svg.append('line').attr('class', 'asof-line').attr('x1', xa).attr('x2', xa).attr('y1', m.t).attr('y2', H - m.b).style('stroke', 'var(--ink-3)').style('stroke-dasharray', '2 3');
    }
    const prov = cfg.isProv || (() => false);
    // hollow: after a provisional gameweek, and always for "–" (the split of N, outlined like its badge)
    const hollow = (r) => prov(r) || S.BY_KEY[r.label].lane === 'none' && S.BY_KEY[r.label].key !== 'N';
    const dots = svg.append('g').selectAll('g').data(pts).join('g').attr('class', (r) => 'pt' + (prov(r) ? ' is-prov' : '') + (later(r.gw) ? ' is-later' : '')).attr('data-gw', (r) => r.gw).attr('data-label', (r) => r.label)
      .attr('transform', (r) => `translate(${x(r.gw)},${y(r.label)})`).style('opacity', (r) => (later(r.gw) ? 0.35 : null));
    const lc = (r) => (S.BY_KEY[r.label].key === S.DASH ? 'var(--l-n)' : `var(--l-${S.BY_KEY[r.label].id})`);
    dots.append('circle').attr('r', 7).style('fill', (r) => (hollow(r) ? 'var(--surface)' : later(r.gw) ? 'var(--ink-3)' : lc(r)))
      .style('stroke', (r) => (hollow(r) ? (later(r.gw) ? 'var(--ink-3)' : lc(r)) : 'var(--surface)')).style('stroke-width', (r) => (hollow(r) ? 3 : 2.5)).style('stroke-dasharray', (r) => (prov(r) ? '3 2' : null));
    const val = cfg.value || ((r) => r.boxes);          // the figure above each dot: boxes (original ladder) or the level (v5)
    dots.append('text').attr('x', 9).attr('y', -9).attr('text-anchor', 'start').attr('class', 't-ink').style('font-size', '10.5px').text(val);
    hover(svg.append('g').selectAll('rect').data(pts).join('rect').attr('class', 'hit').attr('x', (r) => x(r.gw) - x.step() / 2).attr('width', x.step()).attr('y', m.t).attr('height', H - m.t - m.b),
      (ev, r) => C.tip.show(ev, 'After gameweek ' + r.gw + (prov(r) ? ' (provisional)' : '') + (later(r.gw) ? ' · after the week viewed' : ''), [{ c: `var(--l-${S.BY_KEY[r.label].id})`, value: r.label, label: '' }].concat(cfg.tipRows ? cfg.tipRows(r) : [{ value: r.boxes + ' of 6', label: 'boxes' }, { value: r.ticked === 'None' ? 'none' : r.ticked, label: '' }])));
  };

  // ---- points per gameweek with the 4-game average. rows: gw.json rows for one player
  C.points = function (el, W, cfg) {
    const rows = cfg.rows, H = 230, m = { t: 20, r: 8, b: 42, l: 30 };
    const played = (d) => d.mins > 0;
    const lo = Math.min(0, d3.min(rows, (d) => d.pts) || 0), hi = Math.max(10, cfg.yMax || 0, d3.max(rows, (d) => d.pts) || 0);
    const x = d3.scaleBand().domain(rows.map((d) => d.fixture)).range([m.l, W - m.r]).paddingInner(0.24).paddingOuter(0.1);
    const y = d3.scaleLinear().domain([lo, hi]).nice().range([H - m.b, m.t]);
    const svg = svgIn(el, W, H, cfg.aria);
    yGrid(svg, y, y.ticks(4), m.l, W - m.r);
    const bw = Math.min(24, x.bandwidth()), off = (x.bandwidth() - bw) / 2;
    const prov = (d) => d.provisional === true;
    const after = (d) => cfg.asOf != null && d.round > cfg.asOf;          // came after the past gameweek being viewed
    const bars = svg.append('g').selectAll('path').data(rows.filter(played)).join('path').attr('class', (d) => 'bar' + (after(d) ? ' is-after' : '')).attr('data-gw', (d) => d.round)
      .attr('d', (d) => vbar(x(d.fixture) + off, y(0), y(d.pts), bw, 4)).style('fill', (d) => (after(d) ? 'var(--ink-3)' : 'var(--series-2)')).style('opacity', (d) => (after(d) ? 0.4 : null));
    provisional(bars, svg, 'var(--series-2)', prov);
    const firstAfter = rows.find(after);
    if (firstAfter) {
      const xa = x(firstAfter.fixture) - (x.step() - x.bandwidth()) / 2;
      svg.append('line').attr('class', 'after-line').attr('x1', xa).attr('x2', xa).attr('y1', m.t - 12).attr('y2', H - m.b).style('stroke', 'var(--ink-2)').style('stroke-width', 1.5).style('stroke-dasharray', '4 3');
      svg.append('text').attr('class', 'after-label t-ink2').attr('x', xa + 5).attr('y', m.t - 4).style('font-size', '10.5px').text('after this point');
    }
    svg.append('line').attr('class', 'axis-line').attr('x1', m.l).attr('x2', W - m.r).attr('y1', Math.round(y(0)) + 0.5).attr('y2', Math.round(y(0)) + 0.5);
    svg.append('g').selectAll('text').data(rows).join('text').attr('class', (d) => (played(d) ? 't-ink2' : null)).attr('x', (d) => x(d.fixture) + x.bandwidth() / 2)
      .attr('y', (d) => (played(d) ? y(Math.max(0, d.pts)) - 5 : y(0) - 5)).attr('text-anchor', 'middle').style('font-size', '10px').text((d) => (played(d) ? d.pts : '–'));
    const ma = rows.filter((d) => L.isNum(d.ma4));
    svg.append('path').attr('d', d3.line().x((d) => x(d.fixture) + x.bandwidth() / 2).y((d) => y(d.ma4)).curve(d3.curveMonotoneX)(ma))
      .style('fill', 'none').style('stroke', 'var(--ink)').style('stroke-width', 2).style('stroke-linecap', 'round');
    svg.append('g').selectAll('circle').data(ma).join('circle').attr('cx', (d) => x(d.fixture) + x.bandwidth() / 2).attr('cy', (d) => y(d.ma4)).attr('r', 3)
      .style('fill', 'var(--ink)').style('stroke', 'var(--surface)').style('stroke-width', 1.5);
    const narrow = x.step() < 30;
    const lab = svg.append('g').selectAll('g').data(rows).join('g').attr('transform', (d) => `translate(${x(d.fixture) + x.bandwidth() / 2},${H - m.b + 14})`);
    lab.append('text').attr('text-anchor', 'middle').attr('class', 't-ink2').text((d) => d.round);
    if (!narrow) lab.append('text').attr('y', 13).attr('text-anchor', 'middle').style('font-size', '9.5px').text((d) => d.opp + (d.venue === 'H' ? ' H' : ' A'));
    hover(svg.append('g').selectAll('rect').data(rows).join('rect').attr('class', 'hit').attr('x', (d) => x(d.fixture)).attr('width', x.step()).attr('y', m.t).attr('height', H - m.t - m.b + 30),
      (ev, d) => C.tip.show(ev, 'Gameweek ' + d.round + (prov(d) ? ' (provisional)' : '') + (after(d) ? ' · after this point' : '') + ' · ' + (d.venue === 'H' ? 'home to ' : 'away at ') + d.opp,
        (played(d) ? [{ c: 'var(--series-2)', value: String(d.pts), label: 'points' }, { value: String(d.mins), label: 'minutes' }, { c: 'var(--ink)', value: fmt.num(d.ma4), label: '4-game average' }] : [{ value: 'Did not play', label: '' }])
          .concat(prov(d) ? [{ value: 'Provisional', label: 'FPL has not confirmed this gameweek yet' }] : [])));
  };

  // ---- a player's points: the last gameweeks as scored (filled) and the next ones as expected (outlined), one bar a
  // gameweek. past: [{gw, pts, mins, opps}], next: [{gw, pts, opps}]
  C.timeline = function (el, W, cfg) {
    const rows = cfg.past.map((d) => ({ ...d, k: 'p' + d.gw, next: false })).concat(cfg.next.map((d) => ({ ...d, k: 'n' + d.gw, next: true }))), H = 208, m = { t: 36, r: 4, b: 44, l: 4 };
    const x = d3.scaleBand().domain(rows.map((d) => d.k)).range([m.l, W - m.r]).paddingInner(0.22).paddingOuter(0.05);
    const y = d3.scaleLinear().domain([Math.min(0, d3.min(rows, (d) => d.pts)), Math.max(10, d3.max(rows, (d) => d.pts))]).range([H - m.b, m.t]);
    const svg = svgIn(el, W, H, cfg.aria), bw = Math.min(26, x.bandwidth()), off = (x.bandwidth() - bw) / 2, mid = (d) => x(d.k) + x.bandwidth() / 2, narrow = x.step() < 34;
    const none = (d) => (d.next ? !d.opps.length : d.mins === 0 || !d.opps.length);
    svg.append('g').selectAll('path').data(rows.filter((d) => !none(d))).join('path').attr('class', (d) => 'bar' + (d.next ? ' is-next' : '')).attr('data-gw', (d) => d.gw).attr('d', (d) => vbar(x(d.k) + off, y(0), y(d.pts), bw, 3));
    svg.append('line').attr('class', 'axis-line').attr('x1', m.l).attr('x2', W - m.r).attr('y1', Math.round(y(0)) + 0.5).attr('y2', Math.round(y(0)) + 0.5);
    const first = rows.find((d) => d.next);
    if (first && cfg.past.length) {
      const xa = x(first.k) - (x.step() - x.bandwidth()) / 2;
      svg.append('line').attr('class', 'now-line').attr('x1', xa).attr('x2', xa).attr('y1', 0).attr('y2', H - 2);
      svg.append('text').attr('class', 't-ink2').attr('x', xa - 6).attr('y', 9).attr('text-anchor', 'end').style('font-size', '11.5px').text('scored');
      svg.append('text').attr('class', 't-ink2').attr('x', xa + 6).attr('y', 9).style('font-size', '11.5px').text('expected');
    }
    svg.append('g').selectAll('text').data(rows).join('text').attr('class', (d) => (none(d) ? null : 't-ink')).attr('x', mid).attr('y', (d) => (none(d) ? y(0) : y(Math.max(0, d.pts))) - 5).attr('text-anchor', 'middle').style('font-size', '12px').style('font-weight', 600)
      .text((d) => (none(d) ? '–' : d.next ? d.pts.toFixed(1) : d.pts));
    const lab = svg.append('g').selectAll('g').data(rows).join('g').attr('transform', (d) => `translate(${mid(d)},${H - m.b + 16})`);
    lab.append('text').attr('text-anchor', 'middle').attr('class', 't-ink2').style('font-size', '12px').text((d) => d.gw);
    lab.append('text').attr('y', 15).attr('text-anchor', 'middle').style('font-size', narrow ? '9.5px' : x.step() < 43 ? '10.3px' : '11px').text((d) => (d.opps.length ? d.opps.map((o) => (narrow ? o.replace(/ \(\w\)$/, '') : o.replace(/ \((\w)\)$/, ' $1'))).join('+') : 'none'));
    hover(svg.append('g').selectAll('rect').data(rows).join('rect').attr('class', 'hit').attr('x', (d) => x(d.k)).attr('width', x.step()).attr('y', 0).attr('height', H),
      (ev, d) => C.tip.show(ev, 'Gameweek ' + d.gw + ': ' + (d.opps.join(', ') || 'no match'), none(d) ? [{ value: d.next || !d.opps.length ? 'No match' : 'Did not play', label: '' }]
        : [{ value: d.next ? d.pts.toFixed(1) : String(d.pts), label: d.next ? 'points expected' : 'points' }].concat(d.next ? [] : [{ value: String(d.mins), label: 'minutes' }])));
  };

  // ---- calibration: stated chance band vs how often it happened. panels: [{title, rows:[{band, lo, hi, happened, cases}]}]
  C.calibration = function (el, W, cfg) {
    const panels = cfg.panels, cols = W < 620 ? 1 : panels.length, pw = (W - (cols - 1) * 24) / cols, H = 230;
    const svg = svgIn(el, W, Math.ceil(panels.length / cols) * (H + 10), cfg.aria);
    panels.forEach((p, i) => {
      const g = svg.append('g').attr('transform', `translate(${(i % cols) * (pw + 24)},${Math.floor(i / cols) * (H + 10)})`);
      const m = { t: 26, r: 8, b: 40, l: 38 };
      const x = d3.scaleBand().domain(p.rows.map((r) => r.band)).range([m.l, pw - m.r]).paddingInner(0.2);
      const y = d3.scaleLinear().domain([0, 100]).range([H - m.b, m.t]);
      g.append('text').attr('class', 't-ink').attr('x', 0).attr('y', 12).style('font-weight', 650).text(p.title);
      yGrid(g, y, [0, 25, 50, 75, 100], m.l, pw - m.r, (d) => d + '%');
      const col = g.selectAll('g.band').data(p.rows).join('g').attr('class', 'band').attr('transform', (r) => `translate(${x(r.band)},0)`);
      col.append('rect').attr('x', 0).attr('width', x.bandwidth()).attr('y', (r) => y(r.hi)).attr('height', (r) => Math.max(2, y(r.lo) - y(r.hi))).attr('rx', 3)
        .style('fill', 'var(--ink-3)').style('opacity', 0.18);
      col.append('circle').attr('class', 'pt').attr('cx', x.bandwidth() / 2).attr('cy', (r) => y(r.happened)).attr('r', 5.5)
        .style('fill', (r) => (r.happened >= r.lo && r.happened <= r.hi ? 'var(--ink)' : 'var(--surface)')).style('stroke', (r) => (r.happened >= r.lo && r.happened <= r.hi ? 'var(--surface)' : 'var(--ink)')).style('stroke-width', 2);
      col.append('text').attr('x', x.bandwidth() / 2 + 9).attr('y', (r) => y(r.happened)).attr('dy', '0.32em').attr('class', 't-ink').style('font-size', '10.5px').text((r) => r.happened + '%');
      col.append('text').attr('x', x.bandwidth() / 2).attr('y', H - m.b + 14).attr('text-anchor', 'middle').attr('class', 't-ink2').style('font-size', '10px').text((r) => r.short);
      col.append('text').attr('x', x.bandwidth() / 2).attr('y', H - m.b + 27).attr('text-anchor', 'middle').style('font-size', '9.5px').text((r) => fmt.compact(r.cases));
      hover(col.append('rect').attr('class', 'hit').attr('width', x.bandwidth()).attr('y', m.t).attr('height', H - m.t - m.b + 30),
        (ev, r) => C.tip.show(ev, p.title + ': chance given ' + r.band, [{ value: r.happened + '%', label: 'happened' }, { value: fmt.int(r.cases), label: 'cases' }, { value: r.happened >= r.lo && r.happened <= r.hi ? 'inside' : 'outside', label: 'the stated range' }]));
    });
  };

  // ---- small multiples sharing scales. cfg: {xs, yDomain, panels:[{key,title,color,points,ref,refName,summary}], yFormat}
  C.multiples = function (el, W, cfg) {
    const n = cfg.panels.length, cols = W < 520 ? 2 : n % 3 === 0 || W < 900 ? 3 : 4, gap = 14, pw = (W - (cols - 1) * gap) / cols, ph = 150;
    const rowsN = Math.ceil(cfg.panels.length / cols);
    const svg = svgIn(el, W, rowsN * (ph + gap), cfg.aria);
    cfg.panels.forEach((p, i) => {
      const g = svg.append('g').attr('class', 'panel').attr('data-key', p.key).attr('transform', `translate(${(i % cols) * (pw + gap)},${Math.floor(i / cols) * (ph + gap)})`);
      const m = { t: 30, r: 10, b: 22, l: 28 };
      g.append('rect').attr('width', pw).attr('height', ph).attr('rx', 10).style('fill', 'var(--surface-2)').style('stroke', 'var(--line)');
      g.append('rect').attr('x', 10).attr('y', 9).attr('width', 15).attr('height', 15).attr('rx', 4).style('fill', p.color);
      g.append('text').attr('x', 17.5).attr('y', 16.5).attr('dy', '0.34em').attr('text-anchor', 'middle').style('font-weight', 700).style('font-size', '10px').style('fill', p.colorOn).text(p.letter);
      g.append('text').attr('class', 't-ink').attr('x', 31).attr('y', 17).attr('dy', '0.32em').style('font-weight', 650).text(p.title);
      if (p.summary) g.append('text').attr('class', 't-ink2').attr('x', pw - 10).attr('y', 17).attr('dy', '0.32em').attr('text-anchor', 'end').style('font-size', '10.5px').text(p.summary);
      const x = d3.scalePoint().domain(cfg.xs).range([m.l + 4, pw - m.r - 4]);
      const y = d3.scaleLinear().domain(cfg.yDomain).nice().range([ph - m.b, m.t + 4]);
      g.append('g').attr('class', 'grid').selectAll('line').data(y.ticks(3)).join('line').attr('x1', m.l).attr('x2', pw - m.r).attr('y1', (d) => Math.round(y(d)) + 0.5).attr('y2', (d) => Math.round(y(d)) + 0.5);
      g.append('g').selectAll('text').data(y.ticks(3)).join('text').attr('x', m.l - 5).attr('y', (d) => y(d)).attr('dy', '0.32em').attr('text-anchor', 'end').style('font-size', '9.5px').text((d) => d);
      g.append('g').selectAll('text').data(cfg.xs).join('text').attr('x', (d) => x(d)).attr('y', ph - 7).attr('text-anchor', 'middle').style('font-size', '9.5px').text((d) => d);
      const line = d3.line().defined((q) => L.isNum(q.y)).x((q) => x(q.x)).y((q) => y(q.y));
      if (p.ref) g.append('path').attr('d', line(p.ref)).style('fill', 'none').style('stroke', 'var(--ink-3)').style('stroke-width', 1.5).style('opacity', 0.7);
      g.append('path').attr('d', line(p.points)).style('fill', 'none').style('stroke', p.color).style('stroke-width', 2.2).style('stroke-linejoin', 'round');
      g.append('g').selectAll('circle').data(p.points.filter((q) => L.isNum(q.y))).join('circle').attr('cx', (q) => x(q.x)).attr('cy', (q) => y(q.y)).attr('r', 4)
        .style('fill', p.color).style('stroke', 'var(--surface-2)').style('stroke-width', 2);
      if (!p.points.some((q) => L.isNum(q.y))) g.append('text').attr('x', pw / 2).attr('y', ph / 2 + 8).attr('text-anchor', 'middle').text('No players with this label');
      const step = x.step();
      hover(g.append('g').selectAll('rect').data(cfg.xs).join('rect').attr('class', 'hit').attr('x', (d) => x(d) - step / 2).attr('width', step).attr('y', m.t).attr('height', ph - m.t),
        (ev, d) => {
          const a = p.points.find((q) => q.x === d), b = p.ref && p.ref.find((q) => q.x === d);
          C.tip.show(ev, (cfg.xFormat ? cfg.xFormat(d) : d), [{ c: p.color, value: a && L.isNum(a.y) ? fmt.num(a.y) : fmt.dash, label: p.title }].concat(p.ref ? [{ c: 'var(--ink-3)', value: b && L.isNum(b.y) ? fmt.num(b.y) : fmt.dash, label: p.refName }] : []));
        });
    });
  };

  // ---- your points each gameweek against reference ticks. cfg: {rows, value, refs:[{key,name,color,dash}]}
  C.gwBars = function (el, W, cfg) {
    const rows = cfg.rows, chips = cfg.chips || [], H = 220 + (chips.length ? 8 : 0), m = { t: chips.length ? 34 : 22, r: 8, b: 26, l: 32 };
    const top = (r) => Math.max(L.isNum(r[cfg.value]) ? r[cfg.value] : 0, ...cfg.refs.map((f) => (L.isNum(r[f.key]) ? r[f.key] : 0)));
    const hi = d3.max(rows, top);
    const x = d3.scaleBand().domain(rows.map((r) => r.gw)).range([m.l, W - m.r]).paddingInner(0.3).paddingOuter(0.12);
    const y = d3.scaleLinear().domain([0, hi || 1]).nice().range([H - m.b, m.t]);
    const svg = svgIn(el, W, H, cfg.aria);
    yGrid(svg, y, y.ticks(4), m.l, W - m.r);
    const bw = Math.min(24, x.bandwidth()), off = (x.bandwidth() - bw) / 2;
    const gwBarsSel = svg.append('g').selectAll('path').data(rows.filter((r) => L.isNum(r[cfg.value]))).join('path').attr('class', 'bar').attr('data-gw', (r) => r.gw).attr('d', (r) => vbar(x(r.gw) + off, y(0), y(r[cfg.value]), bw, 4)).style('fill', 'var(--series-2)');
    provisional(gwBarsSel, svg, 'var(--series-2)', (r) => r.provisional === true);
    for (const f of cfg.refs) {
      const g = svg.append('g').selectAll('g').data(rows.filter((r) => L.isNum(r[f.key]))).join('g').attr('class', 'ref ref-' + f.key).attr('transform', (r) => `translate(${x(r.gw) + x.bandwidth() / 2},${y(r[f.key])})`);
      if (!f.dotOnly) g.append('line').attr('x1', -bw / 2 - 5).attr('x2', bw / 2 + 5).style('stroke', f.color).style('stroke-width', 2.5).style('stroke-linecap', 'round');
      if (f.dot || f.dotOnly) g.append('circle').attr('r', 3.5).style('fill', f.hollow ? 'var(--surface)' : f.color).style('stroke', f.hollow ? f.color : 'var(--surface)').style('stroke-width', f.hollow ? 1.8 : 1.5);
    }
    svg.append('line').attr('class', 'axis-line').attr('x1', m.l).attr('x2', W - m.r).attr('y1', Math.round(y(0)) + 0.5).attr('y2', Math.round(y(0)) + 0.5);
    svg.append('g').selectAll('text').data(rows).join('text').attr('x', (r) => x(r.gw) + x.bandwidth() / 2).attr('y', H - 8).attr('text-anchor', 'middle').text((r) => r.gw);
    // chips played, marked above the week they were played in
    const marks = chips.map((c) => ({ c, r: rows.find((r) => r.gw === c.gw) })).filter((d) => d.r);
    const cg = svg.append('g').selectAll('g').data(marks).join('g').attr('class', 'chip-mark').attr('data-gw', (d) => d.c.gw)
      .attr('transform', (d) => `translate(${x(d.c.gw) + x.bandwidth() / 2},${Math.max(10, y(top(d.r)) - 14)})`);
    cg.append('rect').attr('x', -13).attr('y', -8).attr('width', 26).attr('height', 15).attr('rx', 4).style('fill', 'var(--ink)');
    cg.append('text').attr('text-anchor', 'middle').attr('dy', '0.32em').style('fill', 'var(--bg)').style('font-size', '9.5px').style('font-weight', 700).text((d) => d.c.label);
    cg.append('title').text((d) => d.c.name + ', gameweek ' + d.c.gw);
    hover(svg.append('g').selectAll('rect').data(rows).join('rect').attr('class', 'hit').attr('x', (r) => x(r.gw)).attr('width', x.step()).attr('y', m.t).attr('height', H - m.t - m.b),
      (ev, r) => C.tip.show(ev, 'Gameweek ' + r.gw + (r.provisional === true ? ' (provisional)' : ''), [{ c: 'var(--series-2)', value: L.isNum(r[cfg.value]) ? String(r[cfg.value]) : fmt.dash, label: cfg.valueName }]
        .concat(cfg.refs.filter((f) => L.isNum(r[f.key])).map((f) => ({ c: f.color, value: String(r[f.key]), label: f.name })))
        .concat((cfg.extra || []).map((f) => ({ value: L.isNum(r[f.key]) ? String(r[f.key]) : fmt.dash, label: f.name })))
        .concat(marks.filter((d) => d.c.gw === r.gw).map((d) => ({ value: d.c.label, label: d.c.name })))
        .concat(r.provisional === true ? [{ value: 'Provisional', label: 'FPL has not confirmed this gameweek yet' }] : [])));
  };

  L.charts = C;
})();

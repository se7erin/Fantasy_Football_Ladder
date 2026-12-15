import sys,re
p=sys.argv[1];s=open(p).read()
def rep(a,b):
    global s
    assert s.count(a)==1,(s.count(a),a[:60]);s=s.replace(a,b)
D='—'
sk=lambda n:'<b data-draw="%s" class="dash-skeleton">%s</b>'%(n,D)
HTML='''  <section class="fpl-card" id="my-team">
    <h2 class="fpl-h">Your team</h2>
    <p class="fpl-lede">Best single transfer for the next 5 gameweeks: '''+sk('my-out')+''' out, '''+sk('my-in')+''' in, worth '''+sk('my-gain')+''' predicted points. Your total against the game's average since gameweek '''+sk('my-from')+''': '''+sk('my-diff')+''' points.</p>
    <div class="fpl-wrap">
      <table class="fpl-table" id="mt" data-source="myteam" data-row-key="id">
        <thead><tr>
          <th data-field="player">Player</th>
          <th data-field="team">Team</th>
          <th data-field="pos">Pos</th>
          <th data-field="role">Role</th>
          <th data-field="price">£m</th>
          <th data-field="next">Next</th>
          <th data-field="xp_next">Next GW</th>
          <th data-field="xp_3">Next 3</th>
          <th data-field="xp_5">Next 5</th>
          <th data-field="xp_rank">Rank</th>
        </tr></thead>
        <tbody data-draw="mt-rows"></tbody>
      </table>
    </div>
    <div class="fpl-row" style="margin-top:var(--cds-gap-lg)">
      <h3 class="fpl-h" id="my-transfers">Best transfers</h3>
      <select class="dash-select" id="f-thz" aria-label="Gameweeks to plan transfers for">
        <option value="1">For the next gameweek</option>
        <option value="3">For the next 3 gameweeks</option>
        <option value="5" selected>For the next 5 gameweeks</option>
      </select>
    </div>
    <div class="fpl-wrap">
      <table class="fpl-table" id="tr" data-source="transfers" data-row-key="horizon,transfers,rank">
        <thead><tr>
          <th data-field="out">Out</th>
          <th data-field="in">In</th>
          <th data-field="transfers">Transfers</th>
          <th data-field="gain">Gain</th>
          <th data-field="bank_after">Bank after</th>
        </tr></thead>
        <tbody data-draw="tr-rows"></tbody>
      </table>
    </div>
    <h3 class="fpl-h" id="my-scores" style="margin-top:var(--cds-gap-lg)">Your points against the average</h3>
    <p class="fpl-legend">
      <span><i class="fpl-sw" data-pos="0"></i>Your points</span>
      <span><i class="fpl-ln"></i>Average of all managers</span>
    </p>
    <div class="fpl-chart fpl-short dash-skeleton" id="mygw" data-draw="mygw" data-source="mygw"></div>
    <p class="fpl-note">Roles are the model's best 11 from your squad for the next gameweek. Gain is the extra predicted points for your best 11, captain included, over the gameweeks picked. Prices are current prices: the game's selling price can be a little lower for players who have risen since you bought them. Tap a player to chart him.</p>
  </section>

  <section class="fpl-card" id="squad">'''
rep('  <section class="fpl-card" id="squad">',HTML)
JS=r"""function rowsInto(tb, g, span, rows, cells, key, mark) {
  if (g.status !== 'ok') {
    const tr = document.createElement('tr'); tr.className = 'is-msg'; const td = document.createElement('td'); td.colSpan = span;
    td.textContent = g.status === 'error' ? 'This table could not load.' : g.status === 'loading' ? 'Loading…' : '—'; tr.append(td); tb.replaceChildren(tr); return;
  }
  tb.replaceChildren(...rows.map((r) => {
    const tr = document.createElement('tr'); tr.setAttribute('data-key', key(r)); if (mark(r)) tr.className = 'is-sel';
    for (const v of cells(r)) { const td = document.createElement('td'); td.textContent = v; tr.append(td); }
    return tr;
  }));
}
dash.draw('mt-rows', (tb) => {
  const g = dash.data('myteam');
  rowsInto(tb, g, 10, (g.data || []).slice().sort((a, b) => a.order - b.order), (p) => [p.player, p.team, p.pos, p.role, f1(p.price), p.next, f1(p.xp_next), f1(p.xp_3), f1(p.xp_5), whole(p.xp_rank)], (p) => p.id, (p) => p.role === 'Captain');
  tb.onclick = (ev) => { const tr = ev.target.closest('tr[data-key]'); if (tr) pick(+tr.getAttribute('data-key')); };
});
dash.draw('tr-rows', (tb) => {
  const g = dash.data('transfers');
  rowsInto(tb, g, 5, (g.data || []).filter((r) => r.horizon === S.thz).sort((a, b) => a.transfers - b.transfers || a.rank - b.rank), (r) => [r.out, r.in, whole(r.transfers), (r.gain > 0 ? '+' : '') + f1(r.gain), f1(r.bank_after)], (r) => [r.horizon, r.transfers, r.rank].join(','), (r) => r.rank === 1);
});
for (const [name, field, fmt] of [['my-out', 'out'], ['my-in', 'in'], ['my-gain', 'gain', f1]]) {
  dash.draw(name, (el) => {
    const g = dash.data('transfers');
    el.classList.toggle('dash-skeleton', g.status === 'loading');
    const r = g.status === 'ok' ? g.data.find((x) => x.horizon === 5 && x.transfers === 1 && x.rank === 1) : null;
    if (!r) { el.textContent = '—'; return; }
    el.setAttribute('data-source', 'transfers'); el.setAttribute('data-field', field); el.setAttribute('data-where', 'horizon=5&transfers=1&rank=1');
    el.textContent = fmt ? fmt(r[field]) : r[field];
  });
}
for (const [name, field] of [['my-diff', 'cum_diff'], ['my-from', 'gw']]) {
  dash.draw(name, (el) => {
    const g = dash.data('mygw');
    el.classList.toggle('dash-skeleton', g.status === 'loading');
    const rows = g.status === 'ok' ? g.data.slice().sort((a, b) => a.gw - b.gw) : [];
    const r = field === 'gw' ? rows[0] : rows[rows.length - 1];
    if (!r) { el.textContent = '—'; return; }
    el.setAttribute('data-source', 'mygw'); el.setAttribute('data-field', field); el.setAttribute('data-where', 'gw=' + r.gw);
    el.textContent = field === 'gw' ? r.gw : (r.cum_diff > 0 ? '+' : '') + r.cum_diff;
  });
}
dash.draw('mygw', (el) => {
  const g = dash.data('mygw');
  if (g.status !== 'ok') return message(el, g.status, '');
  const rows = g.data.slice().sort((a, b) => a.gw - b.gw);
  if (!rows.length) return message(el, 'ok', 'No finished gameweeks yet.');
  el.classList.remove('dash-skeleton');
  el.replaceChildren();
  const W = el.clientWidth || 320, H = 220, m = {t: 20, r: 8, b: 26, l: 30};
  const x = d3.scaleBand().domain(rows.map((d) => d.gw)).range([m.l, W - m.r]).padding(0.25);
  const y = d3.scaleLinear().domain([0, d3.max(rows, (d) => Math.max(d.points, d.average))]).nice().range([H - m.b, m.t]);
  const svg = d3.select(el).append('svg').attr('viewBox', `0 0 ${W} ${H}`).attr('height', H).attr('role', 'img').attr('aria-label', 'Your points in each gameweek against the average of all managers');
  const ticks = y.ticks(4);
  svg.append('g').selectAll('line').data(ticks).join('line').attr('x1', m.l).attr('x2', W - m.r).attr('y1', (d) => y(d)).attr('y2', (d) => y(d)).style('stroke', 'var(--cds-chart-grid)');
  svg.append('g').selectAll('text').data(ticks).join('text').attr('x', m.l - 6).attr('y', (d) => y(d)).attr('dy', '0.32em').attr('text-anchor', 'end').style('fill', 'var(--cds-text-secondary)').text((d) => d);
  svg.append('g').selectAll('rect').data(rows).join('rect').attr('x', (d) => x(d.gw)).attr('width', x.bandwidth()).attr('y', (d) => y(d.points)).attr('height', (d) => Math.max(1, y(0) - y(d.points))).attr('rx', 2).style('fill', dash.colors[0]);
  svg.append('g').selectAll('line').data(rows).join('line').attr('x1', (d) => x(d.gw) - 3).attr('x2', (d) => x(d.gw) + x.bandwidth() + 3).attr('y1', (d) => y(d.average)).attr('y2', (d) => y(d.average)).style('stroke', 'var(--color-fg)').style('stroke-width', 2);
  svg.append('g').selectAll('text').data(rows).join('text').attr('x', (d) => x(d.gw) + x.bandwidth() / 2).attr('y', (d) => y(Math.max(d.points, d.average)) - 5).attr('text-anchor', 'middle').style('fill', 'var(--color-fg)').text((d) => d.points);
  svg.append('g').selectAll('text').data(rows).join('text').attr('x', (d) => x(d.gw) + x.bandwidth() / 2).attr('y', H - 8).attr('text-anchor', 'middle').style('fill', 'var(--cds-text-secondary)').text((d) => d.gw);
  const tip = document.createElement('div'); tip.className = 'fpl-tip'; tip.hidden = true; el.append(tip);
  const show = (ev) => {
    const [px] = d3.pointer(ev, el); const d = rows[Math.floor((px - m.l) / x.step())];
    if (!d) { tip.hidden = true; return; }
    tipAt(el, tip, x(d.gw), y(d.points), [`Gameweek ${d.gw}`, `You ${d.points} · average ${d.average}`, `${d.diff > 0 ? '+' : ''}${d.diff} against the average`]);
  };
  svg.on('pointermove', show).on('click', show).on('pointerleave', () => { tip.hidden = true; });
});

const COLS = ["""
rep("const COLS = [",JS)
rep("span: 'both', hz: 5};","span: 'both', hz: 5, thz: 5};")
rep("document.querySelectorAll('#f-hz').forEach((el) => el.addEventListener('change',","document.querySelectorAll('#f-thz').forEach((el) => el.addEventListener('change', () => { S.thz = Number(el.value); redraw(['tr-rows']); }));\ndocument.querySelectorAll('#f-hz').forEach((el) => el.addEventListener('change',")
rep("  document.querySelectorAll('#f-hz').forEach((el) => { el.value = '5'; });\n","  document.querySelectorAll('#f-hz, #f-thz').forEach((el) => { el.value = '5'; });\n")
rep("redraw(); redraw(['sq-rows', 'sq-cost', 'sq-next', 'sq-five', 'sq-form']);","redraw(); redraw(['sq-rows', 'sq-cost', 'sq-next', 'sq-five', 'sq-form', 'tr-rows']);")
open(p,'w').write(s)
open(p.replace('index.html','check.js'),'w').write(re.search(r'<script>(.*)</script>',s,re.S).group(1))
open('/tmp/p6_html.txt','w').write(HTML);open('/tmp/p6_js.txt','w').write(JS)

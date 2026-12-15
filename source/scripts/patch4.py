import sys,re
p=sys.argv[1];s=open(p).read()
def rep(a,b):
    global s
    assert s.count(a)==1,(s.count(a),a[:60]);s=s.replace(a,b)
D='—'
rep('  <div class="fpl-controls" id="filters">','''  <section class="fpl-card" id="squad">
    <h2 class="fpl-h">Best 15-man squad for gameweeks <span data-draw="fc-from" class="dash-skeleton">'''+D+'''</span> to <span data-draw="fc-to" class="dash-skeleton">'''+D+'''</span></h2>
    <p class="fpl-legend">
      <span>Cost <b data-draw="sq-cost" class="dash-skeleton" data-source="squad_totals" data-field="cost" data-row="0">'''+D+'''</b> of £100.0m</span>
      <span>Formation <b data-draw="sq-form" class="dash-skeleton" data-source="squad_totals" data-field="formation" data-row="0">'''+D+'''</b></span>
      <span>Starting 11, next gameweek <b data-draw="sq-next" class="dash-skeleton" data-source="squad_totals" data-field="xi_next" data-row="0">'''+D+'''</b> points with captain</span>
      <span>Starting 11, 5 gameweeks <b data-draw="sq-five" class="dash-skeleton" data-source="squad_totals" data-field="xi_5" data-row="0">'''+D+'''</b> points before captain</span>
    </p>
    <div class="fpl-wrap">
      <table class="fpl-table" id="sq" data-source="squad" data-row-key="id">
        <thead><tr>
          <th data-field="player">Player</th>
          <th data-field="team">Team</th>
          <th data-field="pos">Pos</th>
          <th data-field="role">Role</th>
          <th data-field="price">£m</th>
          <th data-field="next">Next</th>
          <th data-field="xp_next">Next GW</th>
          <th data-field="xp_5">Next 5</th>
        </tr></thead>
        <tbody data-draw="sq-rows"></tbody>
      </table>
    </div>
    <p class="fpl-note" style="margin-top:var(--cds-gap-sm)">Chosen to give the starting 11 the most predicted points over 5 gameweeks, within £100.0m, with 2 goalkeepers, 5 defenders, 5 midfielders, 3 forwards and at most 3 players from one club. Bench players count for little in the choice, so the bench is cheaper. Roles and formation are for the next gameweek. Tap a row to chart that player.</p>
  </section>

  <div class="fpl-controls" id="filters">''')
rep("const COLS = [",r"""dash.calc('squad_totals', {
  inputs: ['squad'], title: 'Suggested squad totals',
  description: 'Cost of the 15 players, and predicted points of the starting 11, with the captain counted twice for the next gameweek.',
  fn: (squad) => {
    const xi = squad.filter((r) => r.starts), cap = squad.find((r) => r.role === 'Captain');
    const r1 = (v) => Math.round(v * 10) / 10;
    return [{cost: r1(d3.sum(squad, (r) => r.price)), xi_next: r1(d3.sum(xi, (r) => r.xp_next) + (cap ? cap.xp_next : 0)), xi_5: r1(d3.sum(xi, (r) => r.xp_5)), formation: squad.length ? squad[0].formation : ''}];
  },
});
for (const [name, field] of [['sq-cost', 'cost'], ['sq-next', 'xi_next'], ['sq-five', 'xi_5'], ['sq-form', 'formation']]) {
  dash.draw(name, (el) => {
    const g = dash.data('squad_totals');
    el.classList.toggle('dash-skeleton', g.status === 'loading');
    const r = g.status === 'ok' && g.data && g.data[0];
    el.textContent = !r ? '—' : field === 'formation' ? r[field] : f1(r[field]);
  });
}
dash.draw('sq-rows', (tb) => {
  const g = dash.data('squad');
  if (g.status !== 'ok') {
    const tr = document.createElement('tr'); tr.className = 'is-msg'; const td = document.createElement('td'); td.colSpan = 8;
    td.textContent = g.status === 'error' ? 'The squad could not load.' : g.status === 'loading' ? 'Loading…' : '—'; tr.append(td); tb.replaceChildren(tr); return;
  }
  tb.replaceChildren(...g.data.slice().sort((a, b) => a.order - b.order).map((p) => {
    const tr = document.createElement('tr');
    tr.setAttribute('data-key', p.id);
    if (p.role === 'Captain') tr.className = 'is-sel';
    for (const v of [p.player, p.team, p.pos, p.role, f1(p.price), p.next, f1(p.xp_next), f1(p.xp_5)]) { const td = document.createElement('td'); td.textContent = v; tr.append(td); }
    return tr;
  }));
  tb.onclick = (ev) => { const tr = ev.target.closest('tr[data-key]'); if (tr) pick(+tr.getAttribute('data-key')); };
});

const COLS = [""")
open(p,'w').write(s)
open(p.replace('index.html','check.js'),'w').write(re.search(r'<script>(.*)</script>',s,re.S).group(1))

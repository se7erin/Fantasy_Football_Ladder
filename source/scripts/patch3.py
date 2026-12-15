import sys,re
p=sys.argv[1];s=open(p).read()
def rep(a,b,n=1):
    global s
    assert s.count(a)==n,(s.count(a),a[:60]);s=s.replace(a,b)
def cut(start,end,new):
    global s
    i=s.index(start);j=s.index(end,i)+len(end);assert s.count(start)==1
    print('--- OLD ---');print(s[i:j]);s=s[:i]+new+s[j:]
D='—'
sk=lambda n:'<b data-draw="%s" class="dash-skeleton">%s</b>'%(n,D)
cut('  <p class="fpl-lede" id="top-pick">','</p>','  <p class="fpl-lede" id="top-pick">Predicted top scorer over gameweeks '+sk('fc-from')+' to '+sk('fc-to')+': '+sk('best-name')+' with '+sk('best-xp5')+' points. For gameweek '+sk('fc-next')+' alone: '+sk('best1-name')+' with '+sk('best1-xp')+'. These come from a model trained on every player match since 2023-24.</p>')
cut('    <section class="fpl-card" id="player-score">','    </section>','''    <section class="fpl-card" id="player-forecast">
      <h2 class="fpl-h"><span data-draw="sel-name" class="dash-skeleton">'''+D+'''</span>: predicted points</h2>
      <p class="fpl-score">
        <b class="fpl-big dash-skeleton" data-draw="sel-xp5">'''+D+'''</b>
        <span class="fpl-note">over the next 5 gameweeks. Rank '''+sk('sel-xprank')+''' overall, '''+sk('sel-xpposrank')+''' in his position</span>
      </p>
      <p class="fpl-legend">
        <span>Next gameweek '''+sk('sel-xp1')+'''</span>
        <span>Next 3 '''+sk('sel-xp3')+'''</span>
        <span>Availability '''+sk('sel-avail')+'''</span>
      </p>
      <div class="fpl-chart fpl-short dash-skeleton" id="forecast" data-draw="forecast" data-source="forecast players"></div>
      <p class="fpl-note">Bars are the model's expected points for each coming gameweek, with the opponent underneath. They are averages: a prediction of 5 is often a 2 or a 9 on the day. A flagged player's bars are scaled by the game's chance-to-play figure, recovering by 25 points a week.</p>
    </section>''')
B='<button class="fpl-sort" type="button" data-sort="%s">%s</button>'
th=lambda f,t:'          <th data-field="%s">%s</th>\n'%(f,B%(f,t))
rep(th('score','Score')+th('rank','Rank'),th('xp_next','Next GW')+th('xp_3','Next 3')+th('xp_5','Next 5')+th('xp_rank','Rank'))
rep("['score', f2], ['rank', whole],","['xp_next', f1], ['xp_3', f1], ['xp_5', f1], ['xp_rank', whole],")
cut("function topScore(rows)","figure('sel-sbase', selected, 'score_base', f2);","""function topXp(rows) { return rows.find((p) => p.xp_rank === 1) || null; }
function topNext(rows) { return rows.slice().sort((a, b) => (b.xp_next ?? -1) - (a.xp_next ?? -1) || b.total - a.total)[0] || null; }
figure('fc-from', topXp, 'fc_from', whole);
figure('fc-to', topXp, 'fc_to', whole);
figure('fc-next', topNext, 'fc_from', whole);
figure('best-name', topXp, 'player');
figure('best-xp5', topXp, 'xp_5', f1);
figure('best1-name', topNext, 'player');
figure('best1-xp', topNext, 'xp_next', f1);
figure('sel-xp5', selected, 'xp_5', f1);
figure('sel-xprank', selected, 'xp_rank', whole);
figure('sel-xpposrank', selected, 'xp_pos_rank', whole);
figure('sel-xp1', selected, 'xp_next', f1);
figure('sel-xp3', selected, 'xp_3', f1);
figure('sel-avail', selected, 'avail', (v) => v || 'Available');""")
rep("'sel-score', 'sel-rank', 'sel-posrank', 'sel-sform', 'sel-shist', 'sel-sbase', 'adjust',","'sel-xp5', 'sel-xprank', 'sel-xpposrank', 'sel-xp1', 'sel-xp3', 'sel-avail', 'forecast',")
rep("sort: 'rank', dir: 1","sort: 'xp_rank', dir: 1")
rep("|| k === 'next' || k === 'rank';","|| k === 'next' || k === 'xp_rank';")
rep("dash.draw('adjust', (el) => {",r"""dash.draw('forecast', (el) => {
  const g = dash.data('forecast'), gp = dash.data('players');
  const status = g.status !== 'ok' ? g.status : gp.status;
  if (status !== 'ok') return message(el, status, '');
  const p = selected(gp.data);
  const rows = p ? g.data.filter((d) => d.id === p.id).sort((a, b) => a.gw - b.gw) : [];
  if (!rows.length) return message(el, 'ok', 'Pick a player to see their forecast.');
  el.classList.remove('dash-skeleton');
  el.replaceChildren();
  const W = el.clientWidth || 320, H = 200, m = {t: 20, r: 8, b: 42, l: 28};
  const x = d3.scaleBand().domain(rows.map((d, i) => i)).range([m.l, W - m.r]).padding(0.25);
  const y = d3.scaleLinear().domain([0, Math.max(8, d3.max(rows, (d) => d.xp))]).nice().range([H - m.b, m.t]);
  const svg = d3.select(el).append('svg').attr('viewBox', `0 0 ${W} ${H}`).attr('height', H).attr('role', 'img')
    .attr('aria-label', `Predicted points for ${p.player} in each of the next gameweeks`);
  const ticks = y.ticks(4);
  svg.append('g').selectAll('line').data(ticks).join('line').attr('x1', m.l).attr('x2', W - m.r).attr('y1', (d) => y(d)).attr('y2', (d) => y(d)).style('stroke', 'var(--cds-chart-grid)');
  svg.append('g').selectAll('text').data(ticks).join('text').attr('x', m.l - 6).attr('y', (d) => y(d)).attr('dy', '0.32em').attr('text-anchor', 'end').style('fill', 'var(--cds-text-secondary)').text((d) => d);
  svg.append('g').selectAll('rect').data(rows).join('rect').attr('x', (d, i) => x(i)).attr('width', x.bandwidth()).attr('y', (d) => y(d.xp)).attr('height', (d) => Math.max(1, y(0) - y(d.xp))).attr('rx', 2).style('fill', dash.colors[0]);
  svg.append('g').selectAll('text').data(rows).join('text').attr('x', (d, i) => x(i) + x.bandwidth() / 2).attr('y', (d) => y(d.xp) - 5).attr('text-anchor', 'middle').style('fill', 'var(--color-fg)').text((d) => f1(d.xp));
  const lab = svg.append('g').selectAll('g').data(rows).join('g').attr('transform', (d, i) => `translate(${x(i) + x.bandwidth() / 2},${H - m.b})`);
  lab.append('text').attr('y', 15).attr('text-anchor', 'middle').style('fill', 'var(--cds-text-secondary)').text((d) => 'GW' + d.gw);
  lab.append('text').attr('y', 31).attr('text-anchor', 'middle').style('fill', 'var(--cds-text-secondary)').text((d) => (x.step() < 56 ? d.opp : `${d.opp} (${d.venue})`));
  const tip = document.createElement('div'); tip.className = 'fpl-tip'; tip.hidden = true; el.append(tip);
  const show = (ev) => {
    const [px] = d3.pointer(ev, el); const i = Math.floor((px - m.l) / x.step()); const d = rows[i];
    if (!d) { tip.hidden = true; return; }
    tipAt(el, tip, x(i), y(d.xp), [`Gameweek ${d.gw}`, `${d.venue === 'H' ? 'Home to' : 'Away at'} ${d.opp}`, `${f1(d.xp)} expected points`].concat(d.play < 1 ? [`Chance to play ${Math.round(d.play * 100)}%`] : []));
  };
  svg.on('pointermove', show).on('click', show).on('pointerleave', () => { tip.hidden = true; });
});

dash.draw('bt-rows', (tb) => {
  const g = dash.data('backtest');
  if (g.status !== 'ok') {
    const tr = document.createElement('tr'); tr.className = 'is-msg'; const td = document.createElement('td'); td.colSpan = 5;
    td.textContent = g.status === 'error' ? 'The test results could not load.' : g.status === 'loading' ? 'Loading…' : '—'; tr.append(td); tb.replaceChildren(tr); return;
  }
  tb.replaceChildren(...g.data.map((r) => {
    const tr = document.createElement('tr');
    tr.setAttribute('data-key', encodeURIComponent(r.test) + ',' + encodeURIComponent(r.method));
    if (r.method === 'Model') tr.className = 'is-sel';
    for (const v of [r.test, r.method, r.rank_corr.toFixed(2), r.top11_points.toFixed(1), r.mae.toFixed(2)]) { const td = document.createElement('td'); td.textContent = v; tr.append(td); }
    return tr;
  }));
});

dash.draw('adjust', (el) => {""")
cut("      <li>Score: half last-6 median","with 4 or more games this season.</li>","""      <li>Next GW, Next 3, Next 5: the model's expected points for the coming gameweeks, starting with the first one a transfer can still affect.</li>
      <li>Rank: order by Next 5.</li>
      <li>The model uses only what was known before each match: the player's recent points, minutes and starts, his expected goals and assists, his team's and the opponent's recent goals and expected goals, venue and position.</li>""")
rep('  <details class="fpl-details" id="notes">','''  <section id="backtest">
    <h2 class="fpl-h">How the model did on past gameweeks</h2>
    <p class="fpl-note" style="margin-bottom:var(--cds-gap-sm)">Each test trains only on earlier matches, then predicts. Rank match runs from 0 for a random order to 1 for a perfect one. Best-11 points is what the 11 highest-predicted players went on to score. Average miss is in points per player.</p>
    <div class="fpl-wrap">
      <table class="fpl-table" id="bt" data-source="backtest" data-row-key="test,method">
        <thead><tr>
          <th data-field="test">Test</th>
          <th data-field="method">Method</th>
          <th data-field="rank_corr">Rank match</th>
          <th data-field="top11_points">Best-11 points</th>
          <th data-field="mae">Average miss</th>
        </tr></thead>
        <tbody data-draw="bt-rows"></tbody>
      </table>
    </div>
  </section>

  <details class="fpl-details" id="notes">''')
open(p,'w').write(s)
open(p.replace('index.html','check.js'),'w').write(re.search(r'<script>(.*)</script>',s,re.S).group(1))
print(len(s))

import sys
p=sys.argv[1];s=open(p).read()
def rep(a,b,n=1):
    global s
    assert s.count(a)==n,(s.count(a),a[:60]);s=s.replace(a,b)
B='<button class="fpl-sort" type="button" data-sort="%s">%s</button>'
th=lambda f,t:'          <th data-field="%s">%s</th>\n'%(f,B%(f,t))
rep('</style>','''.fpl-week{margin:0 0 var(--cds-gap-sm);font-size:var(--cds-font-size-body);line-height:1.5}
.fpl-row{display:flex;flex-wrap:wrap;gap:var(--cds-gap-sm);align-items:center;justify-content:space-between;margin-bottom:var(--cds-gap-xs)}
.fpl-row .fpl-h{margin:0}
.fpl-row .dash-select{flex:0 1 200px;min-width:0}
</style>''')
rep('    <button class="fpl-btn" type="button" id="f-reset">','''    <select class="dash-select" id="f-venue" aria-label="Venue this week">
      <option value="">Home or away this week</option>
      <option value="Home">At home this week</option>
      <option value="Away">Away this week</option>
    </select>
    <select class="dash-select" id="f-odds" aria-label="Match-up this week">
      <option value="">Any match-up this week</option>
      <option value="Favourite">Favourites this week</option>
      <option value="Even">Even match this week</option>
      <option value="Underdog">Underdogs this week</option>
    </select>
    <button class="fpl-btn" type="button" id="f-reset">''')
rep('  <section id="players">','''  <div class="fpl-grid">
    <section class="fpl-card" id="player-splits">
      <div class="fpl-row">
        <h2 class="fpl-h"><span data-draw="sel-name" class="dash-skeleton">—</span>: typical score by situation</h2>
        <select class="dash-select" id="f-span" aria-label="Seasons counted">
          <option value="both" selected>This season and last</option>
          <option value="season">This season only</option>
        </select>
      </div>
      <p class="fpl-week" id="this-week">Next: <b data-draw="sel-next" class="dash-skeleton">—</b>. Match-up: <b data-draw="sel-odds" class="dash-skeleton">—</b>. Opponent: <b data-draw="sel-tier" class="dash-skeleton">—</b>. Team form: <b data-draw="sel-form" class="dash-skeleton">—</b>.</p>
      <div class="fpl-chart dash-skeleton" id="splits" data-draw="splits" data-source="splits players"></div>
      <p class="fpl-note">Bars show the median score in each kind of game, with the number of games beside it. Outlined bars match this week's game. Faded bars rest on fewer than 4 games. The dashed line is the player's median over the same games. Favourite or underdog means the two teams are 3 or more league places apart. Team form is the team's points from its previous 4 league games: 8 or more is good, 3 or fewer is poor.</p>
    </section>

    <section class="fpl-card" id="player-running">
      <h2 class="fpl-h"><span data-draw="sel-name" class="dash-skeleton">—</span>: accumulated points</h2>
      <p class="fpl-legend">
        <span><i class="fpl-ln" data-series="0"></i>Accumulated points (left axis)</span>
        <span><i class="fpl-ln dashed" data-series="1"></i>4-game moving average (right axis)</span>
      </p>
      <div class="fpl-chart dash-skeleton" id="running" data-draw="running" data-source="gw"></div>
      <p class="fpl-note">A steady climb means regular returns. A jump followed by a flat stretch is a haul. The moving average is the mean of the last 4 games played.</p>
    </section>
  </div>

  <section id="players">''')
g=th('games','Games')
rep(g,th('next','Next')+th('wk_venue_median','At this venue')+th('wk_opp_median','Vs this tier')+g)
g=th('returns_pct','Games with 5+')
rep(g,th('home_median','Home')+th('away_median','Away')+g)
rep('      <li>Last 6 median:','''      <li>Next: this week's opponent and venue.</li>
      <li>At this venue: median in games at the same venue as this week's match, home or away, this season and last. Blank with fewer than 4 games.</li>
      <li>Vs this tier: median against opponents in the same part of the table as this week's: top 6, mid-table or bottom 6. Blank with fewer than 4 games.</li>
      <li>Home, Away: median at home and away, this season and last. Blank with fewer than 3 games.</li>
      <li>League places come from points per game in the season the match was played, so last season's matches use last season's final table.</li>
      <li>Last 6 median:''')
rep("sort: 'last6_median', dir: -1, sel: null};","sort: 'last6_median', dir: -1, sel: null, venue: '', odds: '', span: 'both'};")
rep("p.games >= S.games && (!q","p.games >= S.games && (!S.venue || p.next_venue === S.venue) && (!S.odds || p.next_odds === S.odds) && (!q")
rep("k === 'pos' || k === 'avail';","k === 'pos' || k === 'avail' || k === 'next';")
rep("text = k === 'player' || k === 'team' || k === 'pos';","text = k === 'player' || k === 'team' || k === 'pos' || k === 'next';")
rep("const VIEWS = ['teams', 'count', 'scatter', 'rows', 'sel-name', 'sel-med', 'sel-ppg', 'sel-steady', 'sel-top2', 'games'];",
"const SEL = ['sel-name', 'sel-med', 'sel-ppg', 'sel-steady', 'sel-top2', 'sel-next', 'sel-odds', 'sel-tier', 'sel-form', 'games', 'splits', 'running'];\nconst VIEWS = ['teams', 'count', 'scatter', 'rows', ...SEL];")
rep("redraw(['rows', 'sel-name', 'sel-med', 'sel-ppg', 'sel-steady', 'sel-top2', 'games', 'scatter']);","redraw(['rows', 'scatter', ...SEL]);")
rep("redraw(['rows', 'sel-name', 'sel-med', 'sel-ppg', 'sel-steady', 'sel-top2', 'games']);","redraw(['rows', ...SEL]);")
rep("redraw(['count', 'scatter', 'rows']);","redraw(['count', 'scatter', 'rows', ...SEL]);",2)
rep("figure('sel-top2', selected, 'top2_share', pct);\n","""figure('sel-top2', selected, 'top2_share', pct);
const word = (v) => v || '–';
figure('sel-next', selected, 'next', word);
figure('sel-odds', selected, 'next_odds', word);
figure('sel-tier', selected, 'next_opp_tier', word);
figure('sel-form', selected, 'team_form_now', word);
""")
rep("const COLS = [['player'], ['team'], ['pos'], ['price', f1], ['games'], ['last6_median', f1], ['median', f1], ['steady', f1], ['ppg', f1], ['returns_pct', pct],",
r"""const GROUPS = [['venue', 'Home or away'], ['opp', 'Opponent'], ['odds', 'Favourite or underdog'], ['teamform', 'Team form going in']];
dash.draw('splits', (el) => {
  const g = dash.data('splits'), gp = dash.data('players');
  const status = g.status !== 'ok' ? g.status : gp.status;
  if (status !== 'ok') return message(el, status, '');
  const p = selected(gp.data);
  const rows = p ? g.data.filter((d) => d.id === p.id && d.span === S.span) : [];
  if (!rows.length) return message(el, 'ok', 'Pick a player to see their splits.');
  el.classList.remove('dash-skeleton');
  el.replaceChildren();
  const W = el.clientWidth || 320, bar = 20, step = 26, head = 24;
  const m = {t: 2, r: 98, b: 22, l: 78};
  const items = [], titles = [];
  let yy = m.t;
  for (const [key, title] of GROUPS) {
    titles.push({title, y: yy}); yy += head;
    rows.filter((d) => d.group === key).sort((a, b) => a.order - b.order).forEach((d) => { items.push({d, y: yy}); yy += step; });
    yy += 6;
  }
  const H = yy + m.b;
  const ref = S.span === 'season' ? p.median : p.career_median;
  const x = d3.scaleLinear().domain([Math.min(0, d3.min(rows, (d) => d.median ?? 0)), Math.max(6, ref ?? 0, d3.max(rows, (d) => d.median ?? 0))]).nice().range([m.l, W - m.r]);
  const svg = d3.select(el).append('svg').attr('viewBox', `0 0 ${W} ${H}`).attr('height', H).attr('role', 'img')
    .attr('aria-label', `Median points for ${p.player} by venue, opponent strength, favourite or underdog, and team form`);
  const ticks = x.ticks(4);
  svg.append('g').selectAll('line').data(ticks).join('line').attr('x1', (d) => x(d)).attr('x2', (d) => x(d)).attr('y1', m.t).attr('y2', H - m.b).style('stroke', 'var(--cds-chart-grid)');
  svg.append('g').selectAll('text').data(ticks).join('text').attr('x', (d) => x(d)).attr('y', H - 6).attr('text-anchor', 'middle').style('fill', 'var(--cds-text-secondary)').text((d) => d);
  svg.append('g').selectAll('text').data(titles).join('text').attr('x', 0).attr('y', (t) => t.y + 16).style('fill', 'var(--color-fg)').style('font-weight', 'var(--cds-font-weight-medium)').text((t) => t.title);
  svg.append('g').selectAll('text').data(items).join('text').attr('x', m.l - 8).attr('y', (i) => i.y + bar / 2).attr('dy', '0.32em').attr('text-anchor', 'end')
    .style('fill', (i) => (i.d.this_week ? 'var(--color-fg)' : 'var(--cds-text-secondary)')).style('font-weight', (i) => (i.d.this_week ? 'var(--cds-font-weight-medium)' : null)).text((i) => i.d.label);
  svg.append('g').selectAll('rect').data(items.filter((i) => i.d.median != null)).join('rect')
    .attr('x', (i) => Math.min(x(0), x(i.d.median))).attr('width', (i) => Math.max(2, Math.abs(x(i.d.median) - x(0)))).attr('y', (i) => i.y).attr('height', bar).attr('rx', 2)
    .style('fill', dash.colors[0]).style('fill-opacity', (i) => (i.d.games < 4 ? 0.35 : 1))
    .style('stroke', (i) => (i.d.this_week ? 'var(--color-fg)' : 'none')).style('stroke-width', 2);
  svg.append('g').selectAll('text').data(items).join('text').attr('x', (i) => (i.d.median == null ? x(0) : Math.max(x(0), x(i.d.median))) + 6).attr('y', (i) => i.y + bar / 2).attr('dy', '0.32em')
    .style('fill', (i) => (i.d.median == null ? 'var(--cds-text-secondary)' : 'var(--color-fg)'))
    .text((i) => (i.d.median == null ? 'no games' : `${f1(i.d.median)} · ${i.d.games} ${i.d.games === 1 ? 'game' : 'games'}`));
  if (ref != null) svg.append('line').attr('x1', x(ref)).attr('x2', x(ref)).attr('y1', m.t).attr('y2', H - m.b).style('stroke', 'var(--color-fg)').style('stroke-dasharray', '4 4');
  const tip = document.createElement('div'); tip.className = 'fpl-tip'; tip.hidden = true; el.append(tip);
  const show = (ev) => {
    const [, py] = d3.pointer(ev, el); const i = items.find((it) => py >= it.y - 3 && py < it.y + step - 3);
    if (!i || i.d.median == null) { tip.hidden = true; return; }
    tipAt(el, tip, x(Math.max(0, i.d.median)) - 60, i.y, [i.d.label + (i.d.this_week ? ' (like this week)' : ''), `Median ${f1(i.d.median)} · Average ${f1(i.d.avg)}`, `${i.d.games} ${i.d.games === 1 ? 'game' : 'games'}`]);
  };
  svg.on('pointermove', show).on('click', show).on('pointerleave', () => { tip.hidden = true; });
});

dash.draw('running', (el) => {
  const g = dash.data('gw'), gp = dash.data('players');
  const status = g.status !== 'ok' ? g.status : gp.status;
  if (status !== 'ok') return message(el, status, '');
  const p = selected(gp.data);
  const rows = p ? g.data.filter((d) => d.id === p.id).sort((a, b) => a.round - b.round || a.fixture - b.fixture) : [];
  if (!rows.length) return message(el, 'ok', 'Pick a player to see their running total.');
  el.classList.remove('dash-skeleton');
  el.replaceChildren();
  const W = el.clientWidth || 320, H = Math.max(280, Math.min(400, W * 0.8));
  const m = {t: 18, r: 36, b: 30, l: 34};
  const ma = rows.filter((d) => d.ma4 != null);
  const x = d3.scalePoint().domain(rows.map((d) => d.fixture)).range([m.l, W - m.r]).padding(0.4);
  const y = d3.scaleLinear().domain([Math.min(0, d3.min(rows, (d) => d.cum)), Math.max(10, d3.max(rows, (d) => d.cum))]).nice().range([H - m.b, m.t]);
  const y2 = d3.scaleLinear().domain([Math.min(0, d3.min(ma, (d) => d.ma4) ?? 0), Math.max(8, d3.max(ma, (d) => d.ma4) ?? 0)]).nice().range([H - m.b, m.t]);
  const svg = d3.select(el).append('svg').attr('viewBox', `0 0 ${W} ${H}`).attr('height', H).attr('role', 'img')
    .attr('aria-label', `Accumulated points for ${p.player} by gameweek, with a 4-game moving average`);
  const ticks = y.ticks(5);
  svg.append('g').selectAll('line').data(ticks).join('line').attr('x1', m.l).attr('x2', W - m.r).attr('y1', (d) => y(d)).attr('y2', (d) => y(d)).style('stroke', 'var(--cds-chart-grid)');
  svg.append('g').selectAll('text').data(ticks).join('text').attr('x', m.l - 6).attr('y', (d) => y(d)).attr('dy', '0.32em').attr('text-anchor', 'end').style('fill', 'var(--cds-text-secondary)').text((d) => d);
  svg.append('g').selectAll('text').data(y2.ticks(5)).join('text').attr('x', W - m.r + 6).attr('y', (d) => y2(d)).attr('dy', '0.32em').style('fill', 'var(--cds-text-secondary)').text((d) => d);
  svg.append('g').selectAll('text').data(rows).join('text').attr('x', (d) => x(d.fixture)).attr('y', H - m.b + 16).attr('text-anchor', 'middle').style('fill', 'var(--cds-text-secondary)').text((d) => d.round);
  const series = [[rows, (d) => y(d.cum), dash.colors[0], null], [ma, (d) => y2(d.ma4), dash.colors[1 % dash.colors.length], '5 4']];
  for (const [pts, fy, color, dashes] of series) {
    svg.append('path').attr('d', d3.line().x((d) => x(d.fixture)).y(fy)(pts)).style('fill', 'none').style('stroke', color).style('stroke-width', 2).style('stroke-dasharray', dashes);
    svg.append('g').selectAll('circle').data(pts).join('circle').attr('cx', (d) => x(d.fixture)).attr('cy', fy).attr('r', 2.5).style('fill', color);
  }
  const last = rows[rows.length - 1], lastMa = ma[ma.length - 1];
  svg.append('text').attr('x', x(last.fixture)).attr('y', y(last.cum) - 8).attr('text-anchor', 'end').style('fill', 'var(--color-fg)').text(last.cum);
  if (lastMa) svg.append('text').attr('x', x(lastMa.fixture)).attr('y', y2(lastMa.ma4) + 16).attr('text-anchor', 'end').style('fill', 'var(--color-fg)').text(f1(lastMa.ma4));
  const tip = document.createElement('div'); tip.className = 'fpl-tip'; tip.hidden = true; el.append(tip);
  const show = (ev) => {
    const [px] = d3.pointer(ev, el); const d = d3.least(rows, (r) => Math.abs(x(r.fixture) - px));
    tipAt(el, tip, x(d.fixture), y(d.cum), [`Gameweek ${d.round}`, `${d.cum} points so far`, d.ma4 == null ? 'Did not play' : `${d.pts} this game · 4-game average ${f1(d.ma4)}`]);
  };
  svg.on('pointermove', show).on('click', show).on('pointerleave', () => { tip.hidden = true; });
});

const COLS = [['player'], ['team'], ['pos'], ['price', f1], ['next'], ['wk_venue_median', f1], ['wk_opp_median', f1], ['games'], ['last6_median', f1], ['median', f1], ['steady', f1], ['ppg', f1], ['home_median', f1], ['away_median', f1], ['returns_pct', pct],""")
rep("bind('#f-games', 'change', (el) => { S.games = Number(el.value); });\n","""bind('#f-games', 'change', (el) => { S.games = Number(el.value); });
bind('#f-venue', 'change', (el) => { S.venue = el.value; });
bind('#f-odds', 'change', (el) => { S.odds = el.value; });
document.querySelectorAll('#f-span').forEach((el) => el.addEventListener('change', () => { S.span = el.value; redraw(['splits']); }));
""")
rep("  document.querySelectorAll('#f-games').forEach((el) => { el.value = '5'; });\n","""  document.querySelectorAll('#f-games').forEach((el) => { el.value = '5'; });
  document.querySelectorAll('#f-venue, #f-odds').forEach((el) => { el.value = ''; });
  document.querySelectorAll('#f-span').forEach((el) => { el.value = 'both'; });
""")
rep("sortMarks();\n</script>","document.querySelectorAll('.fpl-ln[data-series]').forEach((el) => { el.style.borderTopColor = dash.colors[Number(el.dataset.series) % dash.colors.length]; });\nsortMarks();\n</script>")
open(p,'w').write(s)
import re;open(p.replace('index.html','check.js'),'w').write(re.search(r'<script>(.*)</script>',s,re.S).group(1))
print(len(s))

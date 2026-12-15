import sys,re
p=sys.argv[1];s=open(p).read()
def rep(a,b,n=1):
    global s
    assert s.count(a)==n,(s.count(a),a[:60]);s=s.replace(a,b)
rep('</style>','''.fpl-score{display:flex;flex-wrap:wrap;gap:var(--cds-gap-sm) var(--cds-gap-lg);align-items:baseline;margin:0 0 var(--cds-gap-sm)}
.fpl-big{font-family:var(--font-anthropic-serif);font-weight:400;font-size:var(--cds-font-size-title);font-variant-numeric:tabular-nums}
.fpl-short{min-height:150px}
</style>''')
rep('  <p class="fpl-lede" id="takeaway">','''  <p class="fpl-lede" id="top-pick">Highest next-game score: <b data-draw="best-name" class="dash-skeleton">—</b> at <b data-draw="best-score" class="dash-skeleton">—</b>, playing <b data-draw="best-next" class="dash-skeleton">—</b>. The score blends recent form with the past 36 months, moved by how the player does in games like this week's.</p>

  <p class="fpl-lede" id="takeaway">''')
rep('    <section class="fpl-card" id="player-splits">','''    <section class="fpl-card" id="player-score">
      <h2 class="fpl-h"><span data-draw="sel-name" class="dash-skeleton">—</span>: next-game score</h2>
      <p class="fpl-score">
        <b class="fpl-big dash-skeleton" data-draw="sel-score">—</b>
        <span class="fpl-note">Rank <b data-draw="sel-rank" class="dash-skeleton">—</b> overall, <b data-draw="sel-posrank" class="dash-skeleton">—</b> in his position</span>
      </p>
      <p class="fpl-legend">
        <span>Last 6 median <b data-draw="sel-sform" class="dash-skeleton">—</b></span>
        <span>36-month median <b data-draw="sel-shist" class="dash-skeleton">—</b></span>
        <span>Starting point <b data-draw="sel-sbase" class="dash-skeleton">—</b></span>
      </p>
      <div class="fpl-chart fpl-short dash-skeleton" id="adjust" data-draw="adjust" data-source="players"></div>
      <p class="fpl-note">The starting point is halfway between the two medians. Each bar then moves it by how far the player's median in that kind of game sits from his 36-month median, scaled down when there are few such games. Opponent strength averages the opponent's place in the table and favourite or underdog. Team form counts half. Players ruled out, or with fewer than 4 games this season, get no rank.</p>
    </section>

    <section class="fpl-card" id="player-splits">''')
rep('>This season and last</option>','>Past 36 months</option>')
rep('          <th data-field="next">','''          <th data-field="score"><button class="fpl-sort" type="button" data-sort="score">Score</button></th>
          <th data-field="rank"><button class="fpl-sort" type="button" data-sort="rank">Rank</button></th>
          <th data-field="next">''')
rep('this season and last','over the past 36 months',2)
rep("      <li>Next: this week's",'''      <li>Score: half last-6 median and half 36-month median, plus the adjustments for this week's venue, opponent strength and team form. It ranks players for the next game; it is not a points forecast.</li>
      <li>Rank: order by score among players not ruled out, with 4 or more games this season.</li>
      <li>In 36-month figures a game from last season counts 0.7 of one from this season, the season before 0.5, and the one before that 0.35.</li>
      <li>Next: this week's''')
rep("so last season's matches use last season's final table","so each earlier season's matches use that season's final table")
rep("sort: 'last6_median', dir: -1","sort: 'score', dir: -1")
rep("'sel-form', 'games', 'splits', 'running'];","'sel-form', 'sel-score', 'sel-rank', 'sel-posrank', 'sel-sform', 'sel-shist', 'sel-sbase', 'adjust', 'games', 'splits', 'running'];")
rep("figure('sel-form', selected, 'team_form_now', word);\n","""figure('sel-form', selected, 'team_form_now', word);
const f2 = (v) => (v == null ? '–' : (+v).toFixed(2));
const whole = (v) => (v == null ? '–' : String(v));
function topScore(rows) { return rows.find((p) => p.rank === 1) || null; }
figure('best-name', topScore, 'player');
figure('best-score', topScore, 'score', f2);
figure('best-next', topScore, 'next', word);
figure('sel-score', selected, 'score', f2);
figure('sel-rank', selected, 'rank', whole);
figure('sel-posrank', selected, 'pos_rank', whole);
figure('sel-sform', selected, 'score_form', f1);
figure('sel-shist', selected, 'score_history', f1);
figure('sel-sbase', selected, 'score_base', f2);
""")
rep("const COLS = [['player'], ['team'], ['pos'], ['price', f1], ['next'],",r"""dash.draw('adjust', (el) => {
  const g = dash.data('players');
  if (g.status !== 'ok') return message(el, g.status, '');
  const p = selected(g.data);
  if (!p || p.score == null) return message(el, 'ok', p ? 'No score: fewer than 4 games this season.' : 'Pick a player to see their score.');
  el.classList.remove('dash-skeleton');
  el.replaceChildren();
  const rows = [['Venue: ' + word(p.next_venue).toLowerCase(), p.adj_venue], ['Opponent: ' + word(p.next_opp_tier).toLowerCase() + ', ' + word(p.next_odds).toLowerCase(), p.adj_strength], ['Team form: ' + word(p.team_form_now).toLowerCase(), p.adj_teamform]];
  const W = el.clientWidth || 320, step = 42, m = {t: 4, r: 46, b: 22, l: 46};
  const H = m.t + rows.length * step + m.b;
  const lim = Math.max(1, d3.max(rows, (r) => Math.abs(r[1])));
  const x = d3.scaleLinear().domain([-lim, lim]).nice().range([m.l, W - m.r]);
  const signed = (v) => (v > 0 ? '+' : '') + v.toFixed(2);
  const svg = d3.select(el).append('svg').attr('viewBox', `0 0 ${W} ${H}`).attr('height', H).attr('role', 'img')
    .attr('aria-label', `How this week's venue, opponent strength and team form move the next-game score for ${p.player}`);
  const ticks = x.ticks(4);
  svg.append('g').selectAll('line').data(ticks).join('line').attr('x1', (d) => x(d)).attr('x2', (d) => x(d)).attr('y1', m.t).attr('y2', H - m.b).style('stroke', (d) => (d === 0 ? 'var(--cds-chart-axis)' : 'var(--cds-chart-grid)'));
  svg.append('g').selectAll('text').data(ticks).join('text').attr('x', (d) => x(d)).attr('y', H - 6).attr('text-anchor', 'middle').style('fill', 'var(--cds-text-secondary)').text((d) => (d > 0 ? '+' : '') + d);
  svg.append('g').selectAll('text').data(rows).join('text').attr('x', 0).attr('y', (r, i) => m.t + i * step + 13).style('fill', 'var(--cds-text-secondary)').text((r) => r[0]);
  svg.append('g').selectAll('rect').data(rows).join('rect').attr('x', (r) => Math.min(x(0), x(r[1]))).attr('width', (r) => Math.max(2, Math.abs(x(r[1]) - x(0))))
    .attr('y', (r, i) => m.t + i * step + 20).attr('height', 16).attr('rx', 2).style('fill', (r) => (r[1] < 0 ? 'var(--color-bad)' : 'var(--color-ok)'));
  svg.append('g').selectAll('text').data(rows).join('text').attr('x', (r) => x(r[1]) + (r[1] < 0 ? -6 : 6)).attr('y', (r, i) => m.t + i * step + 28).attr('dy', '0.32em')
    .attr('text-anchor', (r) => (r[1] < 0 ? 'end' : 'start')).style('fill', 'var(--color-fg)').text((r) => signed(r[1]));
  const tip = document.createElement('div'); tip.className = 'fpl-tip'; tip.hidden = true; el.append(tip);
  const show = (ev) => {
    const [, py] = d3.pointer(ev, el); const i = Math.floor((py - m.t) / step); const r = rows[i];
    if (!r) { tip.hidden = true; return; }
    tipAt(el, tip, x(Math.max(0, r[1])) - 70, m.t + i * step + 20, [r[0], `${signed(r[1])} points on the starting point of ${f2(p.score_base)}`]);
  };
  svg.on('pointermove', show).on('click', show).on('pointerleave', () => { tip.hidden = true; });
});

const COLS = [['player'], ['team'], ['pos'], ['price', f1], ['score', f2], ['rank', whole], ['next'],""")
rep("const k = b.dataset.sort, text = k === 'player' || k === 'team' || k === 'pos' || k === 'next';","const k = b.dataset.sort, text = k === 'player' || k === 'team' || k === 'pos' || k === 'next' || k === 'rank';")
open(p,'w').write(s)
open(p.replace('index.html','check.js'),'w').write(re.search(r'<script>(.*)</script>',s,re.S).group(1))
print(len(s))

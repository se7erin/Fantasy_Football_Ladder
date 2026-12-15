import sys,re
p=sys.argv[1];s=open(p).read()
def rep(a,b):
    global s
    assert s.count(a)==1,(s.count(a),a[:60]);s=s.replace(a,b)
D='—'
sk=lambda n:'<b data-draw="%s" class="dash-skeleton">%s</b>'%(n,D)
rep('</style>','.fpl-text td:first-child,.fpl-text th:first-child{white-space:normal;min-width:170px}\n.fpl-text tbody tr{cursor:default}\n</style>')
HTML='''  <section class="fpl-card" id="model-vs-you">
    <h2 class="fpl-h">The model against you</h2>
    <p class="fpl-lede">Over gameweeks '''+sk('dl-from')+''' to '''+sk('dl-to')+''' you scored '''+sk('dl-you')+''' points. The model, managing its own team with the same two chips, scored '''+sk('dl-model')+''', and '''+sk('dl-nochips')+''' with no chips. The average manager scored '''+sk('dl-avg')+'''. <span id="dl-lost">The model did not beat you.</span><span id="dl-won" hidden>The model beat you.</span><span data-draw="dl-verdict"></span></p>
    <p class="fpl-note">The model's team was replayed under the game's rules: £100.0m, one transfer a week at most, automatic substitutions, captain doubled. It was trained only on earlier seasons, and its settings were chosen on the 2024-25 and 2025-26 seasons before this single run. Its week-by-week scores are the dots in the chart above.</p>
    <h3 class="fpl-h" id="skill" style="margin-top:var(--cds-gap-lg)">Where its skill is</h3>
    <div class="fpl-wrap">
      <table class="fpl-table fpl-text" id="sk" data-source="skill" data-row-key="players">
        <thead><tr>
          <th data-field="players">Players ranked</th>
          <th data-field="model">Model</th>
          <th data-field="last6_average">Last 6 average</th>
        </tr></thead>
        <tbody data-draw="sk-rows"></tbody>
      </table>
    </div>
    <p class="fpl-note" style="margin-top:var(--cds-gap-sm)">Rank match for the next match on the 2025-26 test: 0 is a random order, 1 a perfect one. Most of the model's score comes from knowing who will play. Among players who start every week, which is the choice a manager actually faces, it is far weaker.</p>
    <h3 class="fpl-h" id="relies-on" style="margin-top:var(--cds-gap-lg)">What the model relies on</h3>
    <div class="fpl-wrap">
      <table class="fpl-table fpl-text" id="im" data-source="importance" data-row-key="input">
        <thead><tr>
          <th data-field="input">Input</th>
          <th data-field="rank_match_lost">Rank match lost without it</th>
          <th data-field="extra_miss">Extra miss, points</th>
        </tr></thead>
        <tbody data-draw="im-rows"></tbody>
      </table>
    </div>
    <p class="fpl-note" style="margin-top:var(--cds-gap-sm)">Each row scrambles one group of inputs on the 2025-26 test and shows how much worse the model gets.</p>
    <h3 class="fpl-h" id="tried" style="margin-top:var(--cds-gap-lg)">What was tried</h3>
    <div class="fpl-wrap">
      <table class="fpl-table fpl-text" id="lv" data-source="levers" data-row-key="change">
        <thead><tr>
          <th data-field="change">Change</th>
          <th data-field="measure">Measured by</th>
          <th data-field="before">Before</th>
          <th data-field="after">After</th>
          <th data-field="kept">Kept</th>
        </tr></thead>
        <tbody data-draw="lv-rows"></tbody>
      </table>
    </div>
  </section>

  <section class="fpl-card" id="squad">'''
rep('  <section class="fpl-card" id="squad">',HTML)
rep('      <span><i class="fpl-ln"></i>Average of all managers</span>','      <span><i class="fpl-sw" data-pos="1"></i>Model, same chips</span>\n      <span><i class="fpl-ln"></i>Average of all managers</span>')
rep('>Your points against the average</h3>','>Your points against the model and the average</h3>')
rep("d3.max(rows, (d) => Math.max(d.points, d.average))]).nice()","d3.max(rows, (d) => Math.max(d.points, d.average, d.model_same_chips ?? 0))]).nice()")
rep(".attr('y', H - 8).attr('text-anchor', 'middle').style('fill', 'var(--cds-text-secondary)').text((d) => d.gw);",".attr('y', H - 8).attr('text-anchor', 'middle').style('fill', 'var(--cds-text-secondary)').text((d) => d.gw);\n  svg.append('g').selectAll('circle').data(rows.filter((d) => d.model_same_chips != null)).join('circle').attr('cx', (d) => x(d.gw) + x.bandwidth() / 2).attr('cy', (d) => y(d.model_same_chips)).attr('r', 5).style('fill', dash.colors[1 % dash.colors.length]).style('stroke', 'var(--color-panel)').style('stroke-width', 2);")
rep("`You ${d.points} · average ${d.average}`","`You ${d.points} · model ${d.model_same_chips ?? '–'} · average ${d.average}`")
JS=r"""for (const [name, field, first] of [['dl-from', 'gw', true], ['dl-to', 'gw'], ['dl-you', 'cum_points'], ['dl-model', 'cum_model_same_chips'], ['dl-nochips', 'cum_model'], ['dl-avg', 'cum_average']]) {
  dash.draw(name, (el) => {
    const g = dash.data('mygw');
    el.classList.toggle('dash-skeleton', g.status === 'loading');
    const rows = g.status === 'ok' ? g.data.slice().sort((a, b) => a.gw - b.gw) : [];
    const r = first ? rows[0] : rows[rows.length - 1];
    if (!r || r[field] == null) { el.textContent = '—'; return; }
    el.setAttribute('data-source', 'mygw'); el.setAttribute('data-field', field); el.setAttribute('data-where', 'gw=' + r.gw);
    el.textContent = r[field];
  });
}
dash.draw('dl-verdict', () => {
  const g = dash.data('mygw');
  const rows = g.status === 'ok' ? g.data.slice().sort((a, b) => a.gw - b.gw) : [];
  const r = rows[rows.length - 1], known = !!r && r.cum_model_same_chips != null, won = known && r.cum_model_same_chips > r.cum_points;
  document.querySelectorAll('#dl-won').forEach((e) => { e.hidden = !known || !won; });
  document.querySelectorAll('#dl-lost').forEach((e) => { e.hidden = !known || won; });
});
const enc = (v) => encodeURIComponent(v), none = () => false;
dash.draw('sk-rows', (tb) => { const g = dash.data('skill'); rowsInto(tb, g, 3, g.data || [], (r) => [r.players, r.model.toFixed(2), r.last6_average.toFixed(2)], (r) => enc(r.players), none); });
dash.draw('im-rows', (tb) => { const g = dash.data('importance'); rowsInto(tb, g, 3, g.data || [], (r) => [r.input, r.rank_match_lost.toFixed(3), r.extra_miss.toFixed(2)], (r) => enc(r.input), none); });
dash.draw('lv-rows', (tb) => {
  const g = dash.data('levers'), fmt = (v) => (Math.abs(v) < 10 ? v.toFixed(3) : String(v));
  rowsInto(tb, g, 5, (g.data || []).slice().sort((a, b) => a.order - b.order), (r) => [r.change, r.measure, fmt(r.before), fmt(r.after), r.kept], (r) => enc(r.change), (r) => r.kept === 'Yes');
});

const COLS = ["""
rep("const COLS = [",JS)
open(p,'w').write(s)
open(p.replace('index.html','check.js'),'w').write(re.search(r'<script>(.*)</script>',s,re.S).group(1))

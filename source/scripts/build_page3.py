import re, json
p = open('page2/index.html').read()
css = p[p.index('<style>'):p.index('</style>') + 8]
js = p[p.index('<script>') + 8:p.index('</script>')]
def cut(a, b):
    global js
    i = js.index(a); j = js.index(b, i); js = js[:i] + js[j:]
def rep(a, b, n=1):
    global js
    assert js.count(a) == n, (js.count(a), a[:70]); js = js.replace(a, b)
asof = js[js.index("for (const [name, field] of [['as-res'"):]; asof = asof[:asof.index("\n}\n") + 3]
cut("dash.draw('trend', (el) => {", "dash.draw('games', (el) => {")
cut("dash.draw('gt-rows'", "document.querySelectorAll('#f-model')")
cut("document.querySelectorAll('#f-model')", "document.querySelectorAll('#f-bview')")
cut("dash.draw('md-name'", "dash.draw('gr-gw'")
cut("const B = () =>", "const RANK")
cut("function shown() {", "function selected()")
rep("const S = {grp: 'Buy', sel: null, model: 'boxes', pos: 'all', bview: 'grid'};", "const S = {grp: 'Must have', sel: null, pos: 'all', team: 'all', bview: 'grid'};")
js = re.sub(r"const RANK = \{[^\n]*\n", """const ORDER = ['Must have', 'Buy', 'Trending', 'Watch', 'Hold', 'Warning', 'Sell', 'N'];
const RANK = Object.fromEntries(ORDER.map((g, i) => [g, i]));
// Nearest the next step up first; in Warning and Sell, the weakest first.
function shown() {
  const rows = ok('players').filter((r) => (S.pos === 'all' || r.pos === S.pos) && (S.team === 'all' || r.team === S.team) && (S.grp === 'all' ? true : S.grp === 'yours' ? r.yours === 'Yes' : r.group === S.grp));
  const near = (a, b) => b.boxes_3wk - a.boxes_3wk || b.boxes - a.boxes || (b.pts_3 || 0) - (a.pts_3 || 0) || b.total_points - a.total_points;
  return rows.sort((a, b) => ((S.grp === 'all' || S.grp === 'yours') ? RANK[a.group] - RANK[b.group] || near(a, b) : (S.grp === 'Warning' || S.grp === 'Sell') ? near(b, a) : near(a, b)));
}
""", js)
js = re.sub(r"const VIEWS = \[[^\n]*\n", "const VIEWS = ['gp-rows', 'gp-count', 'boxes', 'chk-name', 'ck-rows', 'sel-name', 'games'];\n", js)
js = js.replace("'groups'", "'players'")
i = js.index("dash.draw('gp-rows'"); j = js.index("const selName")
js = js[:i] + """for (const [name, test] of [['gr-must', (r) => r.group === 'Must have'], ['gr-buy', (r) => r.group === 'Buy'], ['gr-trend', (r) => r.group === 'Trending'], ['gr-watch', (r) => r.group === 'Watch'], ['gr-all', () => true],
  ['gr-mywarn', (r) => r.group === 'Warning' && r.yours === 'Yes'], ['gr-mysell', (r) => r.group === 'Sell' && r.yours === 'Yes']]) {
  dash.draw(name, (el) => {
    const g = dash.data('players');
    el.classList.toggle('dash-skeleton', g.status === 'loading');
    el.textContent = g.status === 'ok' ? g.data.filter(test).length : '—';
  });
}
dash.draw('gp-count', (el) => { const g = dash.data('players'); el.textContent = g.status === 'ok' ? shown().length : '—'; });

dash.draw('gp-rows', (tb) => {
  const g = dash.data('players'), cur = selected();
  const ch = (r) => (r.last3 ? (r.boxes_change > 0 ? '+' : '') + r.boxes_change : '–');
  rowsInto(tb, g, 16, shown(), (r) => [r.player, r.team, r.pos, r.group, r.path, r.boxes_text, ch(r), r.last3 || '–', r.reason, r.managers_label || '–', r.next, f1(r.price), whole(r.total_points), f1(r.pts_3), share(r.own_all), share(r.proven_now)], (r) => r.id, (r) => cur && r.id === cur.id, 'No players match these filters.');
  tb.querySelectorAll('tr[data-key] td:nth-child(5)').forEach((td) => { td.className = 'fpl-path'; });
  tb.onclick = (ev) => { const tr = ev.target.closest('tr[data-key]'); if (tr) pick(+tr.getAttribute('data-key')); };
});

""" + js[j:]
# old counts loop (gr-trend ... listed) is gone with the md-name cut? make sure no stale references remain
i = js.find("for (const [name, test] of [['gr-trend'")
if i >= 0: j = js.index("\n}\n", i) + 3; js = js[:i] + js[j:]
# the box chart: only the first 40 shown players, and no model switch
rep("  const rows = shown().map((r) => ({r, cells: g.data.filter((d) => d.id === r.id).sort((a, b) => a.gw - b.gw)})).filter((s) => s.cells.length);", "  const rows = shown().slice(0, 40).map((r) => ({r, cells: g.data.filter((d) => d.id === r.id).sort((a, b) => a.gw - b.gw)})).filter((s) => s.cells.length);")
i = js.index("  // biggest risers first"); j = js.index("  if (!rows.length)", i); js = js[:i] + js[j:]
rep(".concat((B() ? b.d.label_b : b.d.label) ? [`Label that followed: ${B() ? b.d.label_b : b.d.label}`] : [])", ".concat(b.d.label ? [`Label after that week: ${b.d.label}`] : [])")
rep("document.querySelectorAll('#f-pos').forEach(", """dash.draw('gt-rows', (tb) => { const g = dash.data('ladder_test'); rowsInto(tb, g, 5, ok('ladder_test').sort((a, b) => a.order - b.order), (r) => [r.group, String(r.players), String(r.player_weeks), f1(r.points_next_game), f1(r.points_next_3)], (r) => r.order, none); });
dash.draw('rc-rows', (tb) => { const g = dash.data('record'); rowsInto(tb, g, 10, ok('record').sort((a, b) => a.gw - b.gw), (r) => [String(r.gw), r.kind, f1(r.must), f1(r.buy), f1(r.trending), f1(r.watch), f1(r.hold), f1(r.warning), f1(r.sell), f1(r.n)], (r) => r.gw, (r) => r.kind !== 'Replayed'); });
""" + asof.replace("'groups'", "'players'").replace("['as-sq', 'squads_gw'], ", '') + """
document.querySelectorAll('#f-team').forEach((el) => el.addEventListener('change', () => { S.team = el.value; S.sel = null; redraw(); }));
document.querySelectorAll('#f-pos').forEach(""")
assert 'B()' not in js and 'grp(' not in js and "'groups'" not in js and 'listed(' not in js, [k for k in ('B()', 'grp(', 'listed(') if k in js]
css = css.replace(".fpl-pick td:nth-child(n+2):nth-child(-n+11),.fpl-pick th:nth-child(n+2):nth-child(-n+11){text-align:left}", ".fpl-pick td:nth-child(n+2):nth-child(-n+11),.fpl-pick th:nth-child(n+2):nth-child(-n+11){text-align:left}\n.fpl-filters{display:flex;flex-wrap:wrap;gap:var(--cds-gap-sm);margin-bottom:var(--cds-gap-sm)}\n.fpl-filters .dash-select{flex:1 1 140px;min-width:0}")
teams = ['ARS', 'AVL', 'BHA', 'BOU', 'BRE', 'CHE', 'COV', 'CRY', 'EVE', 'FUL', 'HUL', 'IPS', 'LEE', 'LIV', 'MCI', 'MUN', 'NEW', 'NFO', 'SUN', 'TOT']
opt = lambda v, t, s=False: f'        <option value="{v}"{" selected" if s else ""}>{t}</option>'
B_ = lambda n: f'<b data-draw="{n}" class="dash-skeleton">—</b>'
html = f'''<meta name="dash-one-writer">
<meta name="dash-form" content="dashboard">
{css}

<div class="fpl">
  <header>
    <h1 class="fpl-title" id="title">FPL player ladder</h1>
  </header>

  <p class="fpl-lede" id="summary">Before gameweek {B_('gr-gw')}, {B_('gr-must')} players are Must have, {B_('gr-buy')} are Buy, {B_('gr-trend')} are Trending and {B_('gr-watch')} are on Watch, out of {B_('gr-all')} who have played this season. Your squad has {B_('gr-mywarn')} on Warning and {B_('gr-mysell')} marked Sell. This uses results through gameweek {B_('as-res')}, pulled on {B_('as-date')}; it does not update by itself.</p>

  <p class="fpl-note" id="definitions">Every player gets one label from six boxes he can tick over his last three games. The labels form a ladder: N, Watch, Trending, Buy and Must have on the way up; Hold, Warning and Sell on the way down. N means nothing to act on. Only a player who has been Buy, Must have or Hold can become Sell, and he goes back to N after that.</p>

  <section class="fpl-card" id="players">
    <h2 class="fpl-h">Players</h2>
    <div class="fpl-filters">
      <select class="dash-select" id="f-grp" aria-label="Label to show">
{opt('Must have', 'Must have', True)}
{opt('Buy', 'Buy')}
{opt('Trending', 'Trending')}
{opt('Watch', 'Watch')}
{opt('Hold', 'Hold')}
{opt('Warning', 'Warning')}
{opt('Sell', 'Sell')}
{opt('N', 'N')}
{opt('all', 'All labels')}
{opt('yours', 'Your squad')}
      </select>
      <select class="dash-select" id="f-team" aria-label="Team to show">
{opt('all', 'All teams', True)}
{chr(10).join(opt(t, t) for t in teams)}
      </select>
      <select class="dash-select" id="f-pos" aria-label="Position to show">
{opt('all', 'All positions', True)}
{opt('GKP', 'Goalkeepers')}
{opt('DEF', 'Defenders')}
{opt('MID', 'Midfielders')}
{opt('FWD', 'Forwards')}
      </select>
    </div>
    <p class="fpl-note"><span data-draw="gp-count">—</span> players match.</p>
    <div class="fpl-wrap fpl-gap">
      <table class="fpl-table fpl-pick" id="gp" data-source="players" data-row-key="id">
        <thead><tr>
          <th data-field="player">Player</th>
          <th data-field="team">Team</th>
          <th data-field="pos">Pos</th>
          <th data-field="group">Label</th>
          <th data-field="path">Last 5 weeks</th>
          <th data-field="boxes_text">Boxes ticked</th>
          <th data-field="boxes_change">Boxes, change this week</th>
          <th data-field="last3">Boxes, last 3 weeks</th>
          <th data-field="reason">Why</th>
          <th data-field="managers_label">Managers model says</th>
          <th data-field="next">Next</th>
          <th data-field="price">£m</th>
          <th data-field="total_points">Points this season</th>
          <th data-field="pts_3">Points a game, last 3</th>
          <th data-field="own_all">Owned by everyone</th>
          <th data-field="proven_now">Owned by proven managers</th>
        </tr></thead>
        <tbody data-draw="gp-rows"></tbody>
      </table>
    </div>
    <p class="fpl-note fpl-gap">Rows are ordered by boxes over the last three weeks, so the players nearest the next step up come first; in Warning and Sell the weakest come first. Last 5 weeks is the label after each of the last five gameweeks: M must have, B buy, T trending, O on watch, H hold, W warning, S sell, N nothing. Managers model says is the label from the other model, which also counts how many proven managers own him; a player both models rate has done best. Tap a row to follow that player below.</p>

    <div class="fpl-row fpl-sub">
      <h3 class="fpl-h" id="group-boxes">Boxes ticked, week by week</h3>
      <select class="dash-select" id="f-bview" aria-label="How to show the boxes">
{opt('grid', 'Grid', True)}
{opt('lines', 'Lines')}
      </select>
    </div>
    <div class="fpl-chart dash-skeleton" id="boxes" data-draw="boxes" data-source="boxes"></div>
    <p class="fpl-note">The first 40 players in the table above, in the same order: how many of the six boxes each ticked after that week's games. Lines shows the same counts as one line per player, with the selected player picked out.</p>

    <h3 class="fpl-h fpl-sub" id="checklist"><span data-draw="chk-name" class="dash-skeleton">—</span>: the six boxes</h3>
    <div class="fpl-wrap">
      <table class="fpl-table fpl-chk" id="ck" data-source="checklist" data-row-key="key">
        <thead><tr>
          <th data-field="box">Box</th>
          <th data-field="needs">Needs, over his last 3 games</th>
          <th data-field="value">His figure</th>
          <th data-field="ticked">Ticked</th>
        </tr></thead>
        <tbody data-draw="ck-rows"></tbody>
      </table>
    </div>

    <details class="fpl-gap" id="rules">
      <summary class="fpl-note">How a player gets his label</summary>
      <p class="fpl-note fpl-gap">A player's label depends on last week's label and on his boxes in the last three weeks. Buy: this week and last week both on 5 or 6 boxes and 16 or more over three weeks (6, 6, 5 or 4, 6, 6 or 5, 5, 6); he stays Buy while each week is on 5 or more. Must have: a Buy whose last three weeks were all on 6. Hold: a Buy whose latest week fell to 4 or fewer. Warning: a Hold with a week on 3 or fewer, or 11 or fewer over three weeks; a week on 5 or more takes him back to Hold. Sell: a Warning with another week on 3 or fewer, or 8 or fewer over three weeks. N: everyone else, and a Sell the week after. Watch: an N or Sell with a week on 5 or more. Trending: a player on Watch who then ticks all 6; a week on 5 keeps him on Watch, and a Trending player who slips to 5 or 4 goes back to Watch. A player ruled out is Sell if he was Buy, Must have, Hold or Warning, and N otherwise.</p>
    </details>
  </section>

  <section class="fpl-card" id="player-games">
    <h2 class="fpl-h"><span data-draw="sel-name" class="dash-skeleton">—</span>: points by gameweek</h2>
    <p class="fpl-legend">
      <span><i class="fpl-ln"></i>Median</span>
      <span><i class="fpl-ln dashed"></i>Average</span>
    </p>
    <div class="fpl-chart dash-skeleton" id="games" data-draw="games" data-source="gw"></div>
    <p class="fpl-note">The label under each bar is the opponent. A dash means the player did not play.</p>
  </section>

  <section class="fpl-card" id="ladder-test">
    <h2 class="fpl-h">What each label went on to score</h2>
    <div class="fpl-wrap">
      <table class="fpl-table" id="gt" data-source="ladder_test" data-row-key="order">
        <thead><tr>
          <th data-field="group">Label</th>
          <th data-field="players">Different players</th>
          <th data-field="player_weeks">Player-weeks</th>
          <th data-field="points_next_game">Points, next game</th>
          <th data-field="points_next_3">Points, next 3 games</th>
        </tr></thead>
        <tbody data-draw="gt-rows"></tbody>
      </table>
    </div>
    <p class="fpl-note fpl-gap">Replayed on gameweeks 7 to 11 for every player. The rules were chosen on 28 Nov 2026 after looking at these same weeks, so this table flatters them. Must have is the only label that clearly stands apart; Watch, Trending, Buy and Hold are close together.</p>

    <h3 class="fpl-h fpl-sub" id="record">Record by gameweek, points in the next game</h3>
    <div class="fpl-wrap">
      <table class="fpl-table fpl-text" id="rc" data-source="record" data-row-key="gw">
        <thead><tr>
          <th data-field="gw">Gameweek</th>
          <th data-field="kind">How it was scored</th>
          <th data-field="must">Must have</th>
          <th data-field="buy">Buy</th>
          <th data-field="trending">Trending</th>
          <th data-field="watch">Watch</th>
          <th data-field="hold">Hold</th>
          <th data-field="warning">Warning</th>
          <th data-field="sell">Sell</th>
          <th data-field="n">N</th>
        </tr></thead>
        <tbody data-draw="rc-rows"></tbody>
      </table>
    </div>
    <p class="fpl-note fpl-gap">Replayed weeks were scored after the fact. Live weeks are labels saved before the games; they are the real test and fill in when the data is refreshed.</p>
  </section>
</div>

<script>{js}</script>
'''
open('page3/index.html', 'w').write(html); print(len(html))

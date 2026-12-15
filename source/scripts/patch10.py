import sys,re
p=sys.argv[1];s=open(p).read()
def rep(a,b):
    global s
    assert s.count(a)==1,(s.count(a),a[:60]);s=s.replace(a,b)
def table(i,src,key,cols,draw,cls=''):
    return '    <div class="fpl-wrap">\n      <table class="fpl-table%s" id="%s" data-source="%s" data-row-key="%s">\n        <thead><tr>\n%s        </tr></thead>\n        <tbody data-draw="%s"></tbody>\n      </table>\n    </div>\n'%(cls,i,src,key,''.join('          <th data-field="%s">%s</th>\n'%c for c in cols),draw)
D='—'
sk=lambda n:'<b data-draw="%s" class="dash-skeleton">%s</b>'%(n,D)
HTML='''  <section class="fpl-card" id="groups">
    <div class="fpl-row">
      <h2 class="fpl-h">Buy, hold or sell</h2>
      <select class="dash-select" id="f-grp" aria-label="Group to show">
        <option value="yours" selected>Your squad</option>
        <option value="Buy">Buy</option>
        <option value="Potential buy">Potential buy</option>
        <option value="Hold">Hold</option>
        <option value="Sell">Sell</option>
      </select>
    </div>
    <p class="fpl-lede">Right now the signals put '''+sk('gr-buy')+''' players in Buy, '''+sk('gr-pot')+''' in Potential buy and '''+sk('gr-sell')+''' in Sell. In your squad, '''+sk('gr-mysell')+''' are marked Sell.</p>
'''+table('gp','groups','id',[('player','Player'),('team','Team'),('pos','Pos'),('price','£m'),('group','Group'),('reason','Why'),('buy_signal','Buy signal'),('sell_signal','Sell signal'),('proven_now','Proven managers'),('proven_change','Change this week'),('own_all','Everyone'),('pts_3','Points a game, last 3'),('next','Next')],'gp-rows')+'''    <p class="fpl-note" style="margin-top:var(--cds-gap-sm)">Sell: ruled out, a sell signal of 50 or more, proven managers' ownership down 8 or more points in a week, or proven managers have left him while others still hold. Buy: 40% or more of proven managers own him, or their ownership rose 8 or more points in a week. Potential buy: a buy signal of 20 or more before they have moved. Hold: everything else. A player you already own shows as Hold when the rules say Buy. Tap a row to chart that player.</p>
    <h3 class="fpl-h" id="groups-test" style="margin-top:var(--cds-gap-lg)">What each group went on to score</h3>
'''+table('gt','groups_test','group',[('group','Group'),('player_weeks','Player-weeks'),('points_next_game','Points, next game'),('points_next_3','Points, next 3 games'),('points_last_3','Points, 3 games before')],'gt-rows',' fpl-text')+'''    <p class="fpl-note" style="margin-top:var(--cds-gap-sm)">Tested on gameweeks 7 to 11 with the signals trained only on earlier weeks and ownership as it stood at the time. Buy, Hold and Sell came out in the right order. Potential buy rests on very few cases and did not hold up, so treat it as a watchlist.</p>
  </section>

  <section class="fpl-card" id="my-team">'''
rep('  <section class="fpl-card" id="my-team">',HTML)
JS=r"""for (const [name, test] of [['gr-buy', (r) => r.group === 'Buy'], ['gr-pot', (r) => r.group === 'Potential buy'], ['gr-sell', (r) => r.group === 'Sell'], ['gr-mysell', (r) => r.group === 'Sell' && r.yours === 'Yes']]) {
  dash.draw(name, (el) => {
    const g = dash.data('groups');
    el.classList.toggle('dash-skeleton', g.status === 'loading');
    el.textContent = g.status === 'ok' ? g.data.filter(test).length : '—';
  });
}
dash.draw('gp-rows', (tb) => {
  const g = dash.data('groups'), share = (v) => f1(v) + '%', signed = (v) => (v > 0 ? '+' : '') + f1(v), rank = {Sell: 0, Buy: 1, 'Potential buy': 2, Hold: 3};
  const rows = (g.data || []).filter((r) => (S.grp === 'yours' ? r.yours === 'Yes' : r.group === S.grp && r.yours !== 'Yes' || (r.group === S.grp && S.grp !== 'Buy' && S.grp !== 'Potential buy')))
    .sort((a, b) => (S.grp === 'yours' ? rank[a.group] - rank[b.group] || a.proven_now - b.proven_now : S.grp === 'Potential buy' ? b.buy_signal - a.buy_signal : b.proven_now - a.proven_now));
  rowsInto(tb, g, 13, rows, (r) => [r.player, r.team, r.pos, f1(r.price), r.group, r.reason, whole(Math.round(r.buy_signal)), whole(Math.round(r.sell_signal)), share(r.proven_now), signed(r.proven_change), share(r.own_all), f1(r.pts_3), r.next], (r) => r.id, (r) => r.group === 'Sell');
  tb.onclick = (ev) => { const tr = ev.target.closest('tr[data-key]'); if (tr) pick(+tr.getAttribute('data-key')); };
});
dash.draw('gt-rows', (tb) => { const g = dash.data('groups_test'); rowsInto(tb, g, 5, g.data || [], (r) => [r.group, String(r.player_weeks), r.points_next_game.toFixed(1), r.points_next_3.toFixed(1), r.points_last_3.toFixed(1)], (r) => enc(r.group), none); });

const COLS = ["""
rep("const COLS = [",JS)
rep("hz: 5, thz: 5};","hz: 5, thz: 5, grp: 'yours'};")
rep("document.querySelectorAll('#f-thz').forEach((el) => el.addEventListener('change',","document.querySelectorAll('#f-grp').forEach((el) => el.addEventListener('change', () => { S.grp = el.value; redraw(['gp-rows']); }));\ndocument.querySelectorAll('#f-thz').forEach((el) => el.addEventListener('change',")
rep("'sq-form', 'tr-rows']);","'sq-form', 'tr-rows', 'gp-rows']);\n  document.querySelectorAll('#f-grp').forEach((el) => { el.value = 'yours'; });")
open(p,'w').write(s)
open(p.replace('index.html','check.js'),'w').write(re.search(r'<script>(.*)</script>',s,re.S).group(1))
open('/tmp/p10_html.txt','w').write(HTML)

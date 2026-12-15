import sys,re
p=sys.argv[1];s=open(p).read()
def rep(a,b):
    global s
    assert s.count(a)==1,(s.count(a),a[:60]);s=s.replace(a,b)
D='—'
sk=lambda n:'<b data-draw="%s" class="dash-skeleton">%s</b>'%(n,D)
def table(i,src,key,cols,draw,cls=''):
    return '    <div class="fpl-wrap">\n      <table class="fpl-table%s" id="%s" data-source="%s" data-row-key="%s">\n        <thead><tr>\n%s        </tr></thead>\n        <tbody data-draw="%s"></tbody>\n      </table>\n    </div>\n'%(cls,i,src,key,''.join('          <th data-field="%s">%s</th>\n'%c for c in cols),draw)
H3=lambda i,t:'    <h3 class="fpl-h" id="%s" style="margin-top:var(--cds-gap-lg)">%s</h3>\n'%(i,t)
HTML='''  <section class="fpl-card" id="best-managers">
    <h2 class="fpl-h">What the best managers do</h2>
    <p class="fpl-lede">From gameweek '''+sk('fo-from')+''' to '''+sk('fo-to')+''', a team that simply copied the most-owned players of proven managers scored '''+sk('fo-follow')+''' points with no chips. You scored '''+sk('fo-you')+''', the model '''+sk('fo-model')+''' and the average manager '''+sk('fo-avg')+'''.</p>
    <p class="fpl-note">Proven managers are the top tenth of a random sample of 4,776 active managers, ranked by points up to the gameweek before, so nothing here uses hindsight. The copying team starts with £100.0m at gameweek 4, makes one transfer a week toward their most-owned players, and captains their most-captained player.</p>
'''+H3('their-picks','Their current picks beside yours')+table('tp','template','id',[('player','Player'),('team','Team'),('pos','Pos'),('price','£m'),('good_pct','Proven managers'),('top200_pct','Top 200'),('everyone_pct','Everyone'),('yours','Yours')],'tp-rows')+'''    <p class="fpl-note" style="margin-top:var(--cds-gap-sm)">Share of each group that owns the player. Your players are highlighted. Tap a row to chart that player.</p>
'''+H3('their-habits','How they play')+table('hb','habits','habit',[('habit','Habit, gameweeks 1 to 11'),('top_200','Top 200'),('rank_100k_to_1m','Rank 100k to 1M'),('rank_5m','Rank about 5M')],'hb-rows',' fpl-text')+H3('their-signal','Does their ownership predict points?')+table('sm','smart','test,method',[('test','Test'),('method','Ranked by'),('rank_match','Rank match'),('best11_points','Best-11 points')],'sm-rows',' fpl-text')+'''    <p class="fpl-note" style="margin-top:var(--cds-gap-sm)">Tested on this season's gameweeks 4 to 11 only. The model orders the whole list of players better, but the 11 players proven managers own most outscored the model's 11 highest predictions.</p>
  </section>

  <section class="fpl-card" id="model-vs-you">'''
rep('  <section class="fpl-card" id="model-vs-you">',HTML)
JS=r"""for (const [name, field, first] of [['fo-from', 'gw', true], ['fo-to', 'gw'], ['fo-follow', 'cum_follow'], ['fo-you', 'cum_you'], ['fo-model', 'cum_model'], ['fo-avg', 'cum_average']]) {
  dash.draw(name, (el) => {
    const g = dash.data('follow');
    el.classList.toggle('dash-skeleton', g.status === 'loading');
    const rows = g.status === 'ok' ? g.data.slice().sort((a, b) => a.gw - b.gw) : [];
    const r = first ? rows[0] : rows[rows.length - 1];
    if (!r) { el.textContent = '—'; return; }
    el.setAttribute('data-source', 'follow'); el.setAttribute('data-field', field); el.setAttribute('data-where', 'gw=' + r.gw);
    el.textContent = r[field];
  });
}
dash.draw('tp-rows', (tb) => {
  const g = dash.data('template'), share = (v) => f1(v) + '%';
  rowsInto(tb, g, 8, (g.data || []).slice().sort((a, b) => b.good_pct - a.good_pct), (r) => [r.player, r.team, r.pos, f1(r.price), share(r.good_pct), share(r.top200_pct), share(r.everyone_pct), r.yours], (r) => r.id, (r) => r.yours === 'Yes');
  tb.onclick = (ev) => { const tr = ev.target.closest('tr[data-key]'); if (tr) pick(+tr.getAttribute('data-key')); };
});
dash.draw('hb-rows', (tb) => { const g = dash.data('habits'); rowsInto(tb, g, 4, (g.data || []).slice().sort((a, b) => a.order - b.order), (r) => [r.habit, String(r.top_200), String(r.rank_100k_to_1m), String(r.rank_5m)], (r) => enc(r.habit), none); });
dash.draw('sm-rows', (tb) => { const g = dash.data('smart'); rowsInto(tb, g, 4, g.data || [], (r) => [r.test, r.method, r.rank_match.toFixed(2), r.best11_points.toFixed(1)], (r) => enc(r.test) + ',' + enc(r.method), (r) => r.method.startsWith('Good managers')); });

const COLS = ["""
rep("const COLS = [",JS)
open(p,'w').write(s)
open(p.replace('index.html','check.js'),'w').write(re.search(r'<script>(.*)</script>',s,re.S).group(1))
open('/tmp/p8_html.txt','w').write(HTML)

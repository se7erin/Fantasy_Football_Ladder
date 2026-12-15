import sys,re
p=sys.argv[1];s=open(p).read()
def rep(a,b):
    global s
    assert s.count(a)==1,(s.count(a),a[:60]);s=s.replace(a,b)
def table(i,src,key,cols,draw,cls=''):
    return '    <div class="fpl-wrap">\n      <table class="fpl-table%s" id="%s" data-source="%s" data-row-key="%s">\n        <thead><tr>\n%s        </tr></thead>\n        <tbody data-draw="%s"></tbody>\n      </table>\n    </div>\n'%(cls,i,src,key,''.join('          <th data-field="%s">%s</th>\n'%c for c in cols),draw)
H3=lambda i,t:'    <h3 class="fpl-h" id="%s" style="margin-top:var(--cds-gap-lg)">%s</h3>\n'%(i,t)
HTML=H3('next-buys','Who they are likely to buy next')+table('wl','watch','id',[('player','Player'),('team','Team'),('pos','Pos'),('price','£m'),('score','Buy signal'),('proven_now','Proven managers'),('proven_change','Change this week'),('own_all','Everyone'),('pts_3','Points a game, last 3'),('xgi_3','Expected goals and assists, last 3'),('mins_rise','Rise in minutes'),('yours','Yours')],'wl-rows')+'''    <p class="fpl-note" style="margin-top:var(--cds-gap-sm)">Players fewer than 35% of proven managers own yet, ranked by how closely their last three games match what players looked like just before good managers bought them. Buy signal runs from 0 to 100. Change this week is the move in proven managers' ownership since the last gameweek.</p>
'''+H3('before-buying','What a player looks like before they buy him')+table('sg','signals','signal',[('signal','Before the purchase'),('good_managers','Bought by good managers'),('crowd','Bought mainly by the crowd'),('others','Others who played')],'sg-rows',' fpl-text')+'''    <p class="fpl-note" style="margin-top:var(--cds-gap-sm)">Good managers and the crowd buy the same kind of in-form player. The difference is timing: good managers buy while few others own him and as his minutes are rising, and lean less on a single big score.</p>
'''
rep('    <h3 class="fpl-h" id="their-habits" style="margin-top:var(--cds-gap-lg)">How they play</h3>\n',HTML+'    <h3 class="fpl-h" id="their-habits" style="margin-top:var(--cds-gap-lg)">How they play</h3>\n')
JS=r"""dash.draw('wl-rows', (tb) => {
  const g = dash.data('watch'), share = (v) => f1(v) + '%', signed = (v) => (v > 0 ? '+' : '') + f1(v);
  rowsInto(tb, g, 12, (g.data || []).slice().sort((a, b) => b.score - a.score), (r) => [r.player, r.team, r.pos, f1(r.price), whole(r.score), share(r.proven_now), signed(r.proven_change), share(r.own_all), f1(r.pts_3), f1(r.xgi_3), signed(r.mins_rise), r.yours], (r) => r.id, (r) => r.yours === 'Yes');
  tb.onclick = (ev) => { const tr = ev.target.closest('tr[data-key]'); if (tr) pick(+tr.getAttribute('data-key')); };
});
dash.draw('sg-rows', (tb) => { const g = dash.data('signals'); rowsInto(tb, g, 4, (g.data || []).slice().sort((a, b) => a.order - b.order), (r) => [r.signal, String(r.good_managers), String(r.crowd), String(r.others)], (r) => enc(r.signal), none); });

const COLS = ["""
rep("const COLS = [",JS)
open(p,'w').write(s)
open(p.replace('index.html','check.js'),'w').write(re.search(r'<script>(.*)</script>',s,re.S).group(1))
open('/tmp/p9_html.txt','w').write(HTML)

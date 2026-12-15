import sys,re,json
p=sys.argv[1];s=open(p).read();PATCHES=[]
def rep(a,b,n=1):
    global s
    assert s.count(a)==n,(s.count(a),a[:70]);s=s.replace(a,b);PATCHES.append((a,b,n))
D='—'
sk=lambda n:'<b data-draw="%s" class="dash-skeleton">%s</b>'%(n,D)
# 1 as-of line and sample description
rep(''' are marked Sell.</p>''',''' are marked Sell. This uses results through gameweek '''+sk('as-res')+''' and squads for gameweek '''+sk('as-sq')+''', pulled on '''+sk('as-date')+'''; it does not update by itself.</p>''')
rep('Proven managers are the top tenth of a random sample of active managers, ranked by points up to the week before, so nothing here uses hindsight.','Proven managers are the top tenth of a random sample of about 14,000 active managers, ranked by points up to the week before, so nothing here uses hindsight. Week-to-week change follows the same managers in both weeks.')
# 2 group table: swap column, signals as bands
rep('.fpl-pick td:nth-child(n+2):nth-child(-n+7),.fpl-pick th:nth-child(n+2):nth-child(-n+7){text-align:left}','.fpl-pick td:nth-child(n+2):nth-child(-n+8),.fpl-pick th:nth-child(n+2):nth-child(-n+8){text-align:left}')
rep('''          <th data-field="reason">Why</th>
          <th data-field="next">Next</th>
          <th data-field="price">''','''          <th data-field="reason">Why</th>
          <th data-field="could_replace">Could replace</th>
          <th data-field="next">Next</th>
          <th data-field="price">''')
rep('''          <th data-field="buy_signal">Buy signal</th>
          <th data-field="sell_signal">Sell signal</th>''','''          <th data-field="buy_band">Buy signal</th>
          <th data-field="sell_band">Sell signal</th>''')
rep("rowsInto(tb, g, 14, shown(), (r) => [r.player, r.team, r.pos, r.group, r.path, r.reason, r.next, f1(r.price), share(r.proven_now), signed(r.proven_change), share(r.own_all), f1(r.pts_3), whole(Math.round(r.buy_signal)), whole(Math.round(r.sell_signal))],",
    "rowsInto(tb, g, 15, shown(), (r) => [r.player, r.team, r.pos, r.group, r.path, r.reason, r.could_replace, r.next, f1(r.price), share(r.proven_now), signed(r.proven_change), share(r.own_all), f1(r.pts_3), r.buy_band, r.sell_band],")
rep('A player you already own shows as Hold when the rules say Buy or Trending. Tap a row','A player you already own shows as Hold when the rules say Buy or Trending. Could replace names the least-owned player in your squad in the same position that makes the swap affordable with your money in the bank, at current prices. Tap a row')
rep('(a buy signal of 20 or more), but proven managers have not moved yet.','(a medium or high buy signal), but proven managers have not moved yet.')
rep('Sell: ruled out, a sell signal of 50 or more, their ownership down','Sell: ruled out, a high sell signal, their ownership down')
rep('Hold: everything else. The buy and sell signals run from 0 to 100.</p>','Hold: everything else. The buy and sell signals are shown as low, medium or high because they are rough: they were learned from only 59 buying events.</p>')
# 3 test table: distinct players, edge over similar holds, record by gameweek
rep('''          <th data-field="group">Group</th>
          <th data-field="player_weeks">Player-weeks</th>''','''          <th data-field="group">Group</th>
          <th data-field="players">Different players</th>
          <th data-field="player_weeks">Player-weeks</th>''')
rep('''          <th data-field="points_last_3">Points, 3 games before</th>
        </tr></thead>''','''          <th data-field="points_last_3">Points, 3 games before</th>
          <th data-field="vs_similar_holds">Against similar Holds, next game</th>
        </tr></thead>''')
rep("rowsInto(tb, g, 5, ok('groups_test'), (r) => [r.group, String(r.player_weeks), r.points_next_game.toFixed(1), r.points_next_3.toFixed(1), r.points_last_3.toFixed(1)],",
    "rowsInto(tb, g, 7, ok('groups_test'), (r) => [r.group, String(r.players), String(r.player_weeks), r.points_next_game.toFixed(1), r.points_next_3.toFixed(1), r.points_last_3.toFixed(1), r.vs_similar_holds == null ? '–' : signed(r.vs_similar_holds)],")
rep('''Tested on gameweeks 7 to 11 with the signals trained only on earlier weeks and ownership as it stood at the time. Buy, Hold and Sell came out in the right order. Trending rests on very few cases and did not hold up as a buy on its own, so treat it as a watchlist of who may become a Buy.</p>''',
'''Tested on gameweeks 7 to 11 with the signals trained only on earlier weeks and ownership as it stood at the time. The same players recur from week to week, so count the different players, not the player-weeks. Buy players had also scored far more beforehand, so the fairer figure is the last column: points in the next game against Hold players in the same position within £1.0m. Trending rests on very few cases and did not hold up as a buy on its own, so treat it as a watchlist of who may become a Buy.</p>
    <h3 class="fpl-h fpl-sub" id="record">Record by gameweek</h3>
    <div class="fpl-wrap">
      <table class="fpl-table fpl-text" id="rc" data-source="record" data-row-key="gw">
        <thead><tr>
          <th data-field="gw">Gameweek</th>
          <th data-field="kind">How it was scored</th>
          <th data-field="buy_players">Buy players</th>
          <th data-field="buy_points">Buy, points a game</th>
          <th data-field="hold_points">Hold</th>
          <th data-field="sell_points">Sell</th>
          <th data-field="buy_beat_hold">Buy beat Hold</th>
        </tr></thead>
        <tbody data-draw="rc-rows"></tbody>
      </table>
    </div>
    <p class="fpl-note fpl-gap">Replayed weeks were scored after the fact, with the labels a manager would have seen at the time. Live weeks are labels published before the games; they are the real test and fill in when the data is refreshed.</p>''')
rep("dash.draw('tp-rows', (tb) => {","dash.draw('rc-rows', (tb) => { const g = dash.data('record'), pt = (v) => (v == null ? '–' : v.toFixed(1)); rowsInto(tb, g, 7, ok('record').sort((a, b) => a.gw - b.gw), (r) => [String(r.gw), r.kind, String(r.buy_players), pt(r.buy_points), pt(r.hold_points), pt(r.sell_points), r.buy_beat_hold], (r) => r.gw, (r) => r.kind !== 'Replayed'); });\ndash.draw('tp-rows', (tb) => {")
# 4 copy-team line
rep(''' and the average manager <b data-draw="fo-avg" class="dash-skeleton">'''+D+'''</b>.</p>''',''' and the average manager <b data-draw="fo-avg" class="dash-skeleton">'''+D+'''</b>. Its lead rests on one week: it scored '''+sk('fo-best')+''' in gameweek '''+sk('fo-bestgw')+''', straight after starting with a fresh squad, while your total includes two chips.</p>''')
rep("edge('my-from', 'mygw', 'gw', true); edge('my-diff', 'mygw', 'cum_diff', false, (v) => (v > 0 ? '+' : '') + v);",
"""edge('my-from', 'mygw', 'gw', true); edge('my-total', 'mygw', 'cum_points'); edge('my-med', 'mygw', 'cum_active_median'); edge('my-top', 'mygw', 'cum_active_top10');
for (const [name, field] of [['fo-best', 'follow'], ['fo-bestgw', 'gw']]) {
  dash.draw(name, (el) => {
    const g = dash.data('follow');
    el.classList.toggle('dash-skeleton', g.status === 'loading');
    const r = ok('follow').sort((a, b) => b.follow - a.follow)[0];
    if (!r) { el.textContent = '—'; return; }
    el.setAttribute('data-source', 'follow'); el.setAttribute('data-field', field); el.setAttribute('data-where', 'gw=' + r.gw);
    el.textContent = r[field];
  });
}
for (const [name, field] of [['as-res', 'results_through'], ['as-sq', 'squads_gw'], ['as-date', 'pulled']]) {
  dash.draw(name, (el) => {
    const g = dash.data('groups');
    el.classList.toggle('dash-skeleton', g.status === 'loading');
    const r = g.status === 'ok' && g.data[0];
    if (!r) { el.textContent = '—'; return; }
    el.setAttribute('data-source', 'groups'); el.setAttribute('data-field', field); el.setAttribute('data-where', 'id=' + r.id);
    el.textContent = r[field];
  });
}""")
# 5 top-200 caveat
rep('''        <tbody data-draw="hb-rows"></tbody>
      </table>
    </div>
  </section>''','''        <tbody data-draw="hb-rows"></tbody>
      </table>
    </div>
    <p class="fpl-note fpl-gap">Read this as a description, not a recipe. After 11 gameweeks the top 200 are the luckiest of several million, so habits that paid off this season look wiser than they may be. The group near rank 5 million is only 50 managers.</p>
  </section>''')
# 6 benchmark against active managers
rep('<h2 class="fpl-h">Your points against the average</h2>','<h2 class="fpl-h">Your points against active managers</h2>')
rep('''Since gameweek <b data-draw="my-from" class="dash-skeleton">'''+D+'''</b> your total against the game's average is <b data-draw="my-diff" class="dash-skeleton">'''+D+'''</b> points.</p>''',
    '''Since gameweek <b data-draw="my-from" class="dash-skeleton">'''+D+'''</b> you have scored <b data-draw="my-total" class="dash-skeleton">'''+D+'''</b> points. Over the same weeks the median active manager scored <b data-draw="my-med" class="dash-skeleton">'''+D+'''</b>, and the top tenth starts at <b data-draw="my-top" class="dash-skeleton">'''+D+'''</b>.</p>''')
rep('''      <span><i class="fpl-ln"></i>Average of all managers</span>
    </p>
    <div class="fpl-chart dash-skeleton" id="mygw"''','''      <span><i class="fpl-ln"></i>Median active manager</span>
      <span><i class="fpl-ln dashed"></i>Top tenth starts here</span>
    </p>
    <div class="fpl-chart dash-skeleton" id="mygw"''')
rep('''    <div class="fpl-chart dash-skeleton" id="mygw" data-draw="mygw" data-source="mygw"></div>
  </section>''','''    <div class="fpl-chart dash-skeleton" id="mygw" data-draw="mygw" data-source="mygw"></div>
    <p class="fpl-note">Active managers are those in the random sample who played every gameweek. The game's own average is lower because it includes abandoned teams.</p>
  </section>''')
rep("const y = d3.scaleLinear().domain([0, d3.max(rows, (d) => Math.max(d.points, d.average))]).nice().range([H - m.b, m.t]);\n  const svg = d3.select(el).append('svg').attr('viewBox', `0 0 ${W} ${H}`).attr('height', H).attr('role', 'img').attr('aria-label', 'Your points in each gameweek against the average of all managers');",
    "const y = d3.scaleLinear().domain([0, d3.max(rows, (d) => Math.max(d.points, d.active_top10))]).nice().range([H - m.b, m.t]);\n  const svg = d3.select(el).append('svg').attr('viewBox', `0 0 ${W} ${H}`).attr('height', H).attr('role', 'img').attr('aria-label', 'Your points in each gameweek against the median active manager and the top tenth');")
rep(".attr('y1', (d) => y(d.average)).attr('y2', (d) => y(d.average)).style('stroke', 'var(--color-fg)').style('stroke-width', 2);",
    ".attr('y1', (d) => y(d.active_median)).attr('y2', (d) => y(d.active_median)).style('stroke', 'var(--color-fg)').style('stroke-width', 2);\n  svg.append('g').selectAll('line').data(rows).join('line').attr('x1', (d) => x(d.gw) - 3).attr('x2', (d) => x(d.gw) + x.bandwidth() + 3).attr('y1', (d) => y(d.active_top10)).attr('y2', (d) => y(d.active_top10)).style('stroke', 'var(--color-fg)').style('stroke-width', 2).style('stroke-dasharray', '4 3');")
rep(".attr('y', (d) => y(Math.max(d.points, d.average)) - 5).attr('text-anchor', 'middle').style('fill', 'var(--color-fg)').text((d) => d.points);",".attr('y', (d) => y(Math.max(d.points, d.active_top10)) - 5).attr('text-anchor', 'middle').style('fill', 'var(--color-fg)').text((d) => d.points);")
rep("[`Gameweek ${d.gw}`, `You ${d.points} · average ${d.average}`, `${d.diff > 0 ? '+' : ''}${d.diff} against the average`]","[`Gameweek ${d.gw}`, `You ${d.points}`, `Median active manager ${d.active_median} · top tenth from ${d.active_top10}`]")
open(p,'w').write(s)
json.dump(PATCHES,open('/tmp/p11.json','w'),ensure_ascii=False)
print(len(PATCHES),'patches',len(s))

import sys,re
p=sys.argv[1];s=open(p).read()
def rep(a,b,n=1):
    global s
    assert s.count(a)==n,(s.count(a),a[:60]);s=s.replace(a,b)
D='—'
rep('    <h2 class="fpl-h">Best 15-man squad for gameweeks <span data-draw="fc-from" class="dash-skeleton">'+D+'</span> to <span data-draw="fc-to" class="dash-skeleton">'+D+'</span></h2>',
'''    <div class="fpl-row">
      <h2 class="fpl-h">Best 15-man squad from gameweek <span data-draw="fc-from" class="dash-skeleton">'''+D+'''</span></h2>
      <select class="dash-select" id="f-hz" aria-label="Gameweeks to plan for">
        <option value="1">Best for the next gameweek</option>
        <option value="3">Best for the next 3 gameweeks</option>
        <option value="5" selected>Best for the next 5 gameweeks</option>
      </select>
    </div>''')
rep('Starting 11, 5 gameweeks <b data-draw="sq-five" class="dash-skeleton" data-source="squad_totals" data-field="xi_5"','Starting 11, chosen gameweeks <b data-draw="sq-five" class="dash-skeleton" data-source="squad_totals" data-field="xi_window"')
rep(' data-row="0">'+D+'</b>','>'+D+'</b>',4)
rep('id="sq" data-source="squad" data-row-key="id"','id="sq" data-source="squad" data-row-key="horizon,id"')
rep('          <th data-field="xp_next">Next GW</th>\n          <th data-field="xp_5">Next 5</th>','          <th data-field="xp_next">Next GW</th>\n          <th data-field="xp_3">Next 3</th>\n          <th data-field="xp_5">Next 5</th>')
rep('Chosen to give the starting 11 the most predicted points over 5 gameweeks, within','Each squad is chosen to give its starting 11 the most predicted points over the gameweeks you pick, within')
rep("""    const xi = squad.filter((r) => r.starts), cap = squad.find((r) => r.role === 'Captain');
    const r1 = (v) => Math.round(v * 10) / 10;
    return [{cost: r1(d3.sum(squad, (r) => r.price)), xi_next: r1(d3.sum(xi, (r) => r.xp_next) + (cap ? cap.xp_next : 0)), xi_5: r1(d3.sum(xi, (r) => r.xp_5)), formation: squad.length ? squad[0].formation : ''}];
""","""    const r1 = (v) => Math.round(v * 10) / 10;
    return [1, 3, 5].map((h) => {
      const sq = squad.filter((r) => r.horizon === h), xi = sq.filter((r) => r.starts), cap = sq.find((r) => r.role === 'Captain');
      return {horizon: h, cost: r1(d3.sum(sq, (r) => r.price)), xi_next: r1(d3.sum(xi, (r) => r.xp_next) + (cap ? cap.xp_next : 0)), xi_window: r1(d3.sum(xi, (r) => r.xp_window)), formation: sq.length ? sq[0].formation : ''};
    });
""")
rep("['sq-five', 'xi_5']","['sq-five', 'xi_window']")
rep("    const r = g.status === 'ok' && g.data && g.data[0];\n","    const r = g.status === 'ok' && g.data && g.data.find((x) => x.horizon === S.hz);\n    el.setAttribute('data-where', 'horizon=' + S.hz);\n")
rep("td.colSpan = 8;\n    td.textContent = g.status === 'error' ? 'The squad could not load.'","td.colSpan = 9;\n    td.textContent = g.status === 'error' ? 'The squad could not load.'")
rep("g.data.slice().sort((a, b) => a.order - b.order).map((p) => {\n    const tr = document.createElement('tr');\n    tr.setAttribute('data-key', p.id);\n    if (p.role === 'Captain')","g.data.filter((p) => p.horizon === S.hz).sort((a, b) => a.order - b.order).map((p) => {\n    const tr = document.createElement('tr');\n    tr.setAttribute('data-key', p.horizon + ',' + p.id);\n    if (p.role === 'Captain')")
rep("f1(p.xp_next), f1(p.xp_5)]) { const td","f1(p.xp_next), f1(p.xp_3), f1(p.xp_5)]) { const td")
rep("if (tr) pick(+tr.getAttribute('data-key')); };\n});\n\nconst COLS","if (tr) pick(+tr.getAttribute('data-key').split(',')[1]); };\n});\n\nconst COLS")
rep("span: 'both'};","span: 'both', hz: 5};")
SQ="['sq-rows', 'sq-cost', 'sq-next', 'sq-five', 'sq-form']"
rep("document.querySelectorAll('#f-span').forEach((el) => el.addEventListener('change', () => { S.span = el.value; redraw(['splits']); }));","document.querySelectorAll('#f-span').forEach((el) => el.addEventListener('change', () => { S.span = el.value; redraw(['splits']); }));\ndocument.querySelectorAll('#f-hz').forEach((el) => el.addEventListener('change', () => { S.hz = Number(el.value); redraw("+SQ+"); }));")
rep("  document.querySelectorAll('#f-span').forEach((el) => { el.value = 'both'; });\n  sortMarks(); redraw();","  document.querySelectorAll('#f-span').forEach((el) => { el.value = 'both'; });\n  document.querySelectorAll('#f-hz').forEach((el) => { el.value = '5'; });\n  sortMarks(); redraw(); redraw("+SQ+");")
open(p,'w').write(s)
open(p.replace('index.html','check.js'),'w').write(re.search(r'<script>(.*)</script>',s,re.S).group(1))
i=s.index('  <section class="fpl-card" id="squad">');print(s[i:s.index('</section>',i)][:900])

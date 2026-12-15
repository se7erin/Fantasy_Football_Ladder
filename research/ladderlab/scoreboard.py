"""Render the local, self-contained policy comparison from a replay summary."""
from pathlib import Path

import pandas as pd


def render(totals):
    path = Path(__file__).resolve().parents[1] / 'dashboard.html'
    source = path.parent / 'outputs' / 'tables' / 'component_squads.csv'
    if source.exists():
        components = pd.read_csv(source)
        totals = pd.concat([totals, components[components.policy != 'rotation']], ignore_index=True)
    path.write_text(HTML.replace('__ROWS__', totals.to_json(orient='records')), encoding='utf8')


HTML = """<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>The Ladder · Offline replay</title>
<style>
*{box-sizing:border-box}body{max-width:960px;margin:0 auto;font:16px/1.5 system-ui,sans-serif;background:#f5f6f1;color:#142f2b;padding:24px}
h1{font-size:clamp(28px,6vw,56px);letter-spacing:-.05em;margin:12px 0;line-height:1.1}
h2{font-size:21px;letter-spacing:-.025em}p{max-width:75ch}a{color:#115c52}
small,label,summary,th{font-weight:650;font-size:13px}small{letter-spacing:.12em}
nav{display:flex;gap:12px;flex-wrap:wrap;margin:26px 0}label{flex:1;min-width:130px}
select{display:block;font:inherit;font-size:15px;width:100%;border-radius:6px;background:white;color:inherit;border:1px solid #abbdb5;padding:10px;margin-top:4px}
section{overflow:auto;border-radius:10px;background:#fff;padding:10px 18px}
table{font-size:15px;width:100%;font-variant-numeric:tabular-nums;border-collapse:collapse;white-space:nowrap}
th,td{padding:10px 8px;text-align:right;border-bottom:1px solid #e7ebe8}
td:first-child,th:first-child{text-align:left}tr:last-child td{border:none}
.pos{color:#006454}.neg{color:#9c3e1e}tr.active{background:#e3f6e7}
#bars{margin:0 auto;display:grid;grid-template-columns:40px 1fr 60px;gap:5px 8px;align-items:center;font:14px ui-monospace,monospace}
#bars div{background:linear-gradient(90deg,transparent 49.85%,#a1b6af 50%,transparent 50.15%);position:relative;height:18px}
#bars i{position:absolute;top:2px;height:14px;border-radius:2px}#bars b{text-align:right}
details,footer{padding:14px 0;color:#475e55;font-size:14px}summary{cursor:pointer}
@media(max-width:540px){body{padding:15px}section{padding:8px}th,td{padding:8px 5px}}
</style>
<small>THE LADDER &nbsp; / &nbsp; RESEARCH &nbsp; / &nbsp; 15 DEC 2026</small>
<h1>Which strategy beats the baseline?</h1>
<p>Compare actual FPL points from the same 15 starting squads. Each total includes the captain bonus, vice-captain cover and eligible bench points. Chips and hits are excluded.</p>
<nav>
<label>Season<select id="season"><option>2025-26</option><option>2024-25</option></select></label>
<label>Window<select id="period"><option value="07-33">GW7–33</option><option value="34-38">GW34–38 reset</option></select></label>
<label>Compare against<select id="control"></select></label>
<label>Inspect<select id="pick"></select></label>
</nav>
<section><table><thead><tr><th>Strategy</th><th>Mean pts</th><th>Gap</th><th>Wins / 15</th><th>Rolls¹</th></tr></thead><tbody id="scores"></tbody></table></section>
<p>¹ Average rolls per squad. A win means scoring more than the comparison strategy on the same start.</p>
<h2 id="heading"></h2>
<p id="breakdown"></p>
<section><div id="bars"></div></section>
<details open><summary>How to read the replay</summary>
<p>Seeds 217–219 are the original squads. All seeds share fixtures and many players. A big win in one gameweek can move most of the bars at once. GW34 restarts every strategy from the original planner's end-of-GW33 squad, budget and free transfers.</p>
<p>Fixed ranks moves with one projected XI for three weeks. Weekly picks a projected XI for each week. Both reselect the real XI at every deadline. +2 credits two points for each free transfer carried into the next week, up to five. Blend averages rotation projections with a forecast based on chances, minutes and season scoring.</p>
<p>Components averages the rotation model with a separate forecast of minutes, attacking points and clean sheets. Standalone uses only that separate forecast. The remaining variants change one component at a time. Average of both gives equal weight to Components with and without price. Each uses fixed transfer selection.</p></details>
<footer><a href="COMPONENTS.md">Forecast comparisons</a> · <a href="outputs/tables/component_squads.csv">Forecast totals</a> · Offline study · <a href="CHALLENGER.md">Methods and findings</a> · <a href="outputs/tables/challenger_squads.csv">Squad totals</a> · <a href="outputs/tables/challenger_weeks.csv">Gameweeks</a></footer>
<script>
const data=__ROWS__;
const names={short:"Fixed",weekly3:"Weekly",credit2:"Weekly +2",blend_fixed:"Blend fixed",blend_weekly:"Blend weekly",blend_credit:"Blend weekly +2"};
if(data.some(r=>r.policy==='consensus'))Object.assign(names,{consensus:'Average of both',components_unpriced:'Components without price'});
if(data.some(r=>r.policy==='components'))Object.assign(names,{components:'Components',standalone:'Standalone',season_minutes:'Season minutes',returns:'Goals and assists',scoreline:'Scoreline fixtures',penalty_proxy:'Penalty proxy'});
const el=id=>document.getElementById(id), mean=a=>a.reduce((s,x)=>s+x,0)/a.length;
const signed=(n,d=1)=>(n>0?'+':'')+n.toFixed(d);
for(const id of ['pick','control'])for(const [k,n] of Object.entries(names))el(id).add(new Option(n,k));
el('pick').value=names.components?'components':'credit2';
function update(){
 const subset=data.filter(r=>r.season===el('season').value&&r.window===el('period').value);
 const rows=k=>subset.filter(r=>r.policy===k).sort((a,b)=>a.seed-b.seed);
 const base=rows(el('control').value), pick=el('pick').value;
 const diff=(k,col)=>rows(k).map((r,i)=>r[col]-base[i][col]);
 const ranked=Object.keys(names).sort((a,b)=>mean(diff(b,'total'))-mean(diff(a,'total')));
 el('scores').innerHTML=ranked.map(k=>{
 const pts=diff(k,'total'),gap=mean(pts);
 return '<tr class="'+(k===pick?'active':'')+'"><td>'+names[k]+'</td><td>'+mean(rows(k).map(r=>r.total)).toFixed(1)+'</td><td class="'+(gap<0?'neg':'pos')+'">'+signed(gap)+'</td><td>'+(k===el('control').value?'—':pts.filter(x=>x>0).length)+'</td><td>'+mean(rows(k).map(r=>r.rolls)).toFixed(1)+'</td></tr>';
 }).join('');
 el('heading').textContent=names[pick]+' vs '+names[el('control').value]+' by squad';
 el('breakdown').textContent='Average points difference from starters '+signed(mean(diff(pick,'starter')))+', captain bonus '+signed(mean(diff(pick,'captain')))+' and substitutes '+signed(mean(diff(pick,'subs')))+'.';
 const points=diff(pick,'total'),max=Math.max(1,...points.map(Math.abs));
 el('bars').innerHTML=points.map((v,i)=>'<span>'+base[i].seed+'</span><div><i style="background:'+(v<0?'#c15e3e':'#14836a')+';width:'+Math.abs(v)*50/max+'%;left:'+(50+Math.min(v,0)*50/max)+'%"></i></div><b>'+signed(v,0)+'</b>').join('');
}
document.querySelectorAll('select').forEach(s=>s.onchange=update);
update();
</script></html>"""

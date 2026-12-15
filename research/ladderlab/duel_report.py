"""Render an offline, private week-by-week comparison from the ignored outputs."""
import pandas as pd

from .duel_data import ROOT


def render():
    data = pd.read_csv(ROOT / 'comparison3.csv')
    columns = ['gw', 'model', 'chip', 'actual', 'bonus', 'points', 'captain', 'same', 'moves', 'free']
    encoded = data[columns].to_json(orient='records')
    (ROOT / 'dashboard.html').write_text(HTML.replace('__ROWS__', encoded))


HTML = """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Second Chance · Private replay</title>
<style>
body{margin:2rem auto;padding:0 16px;max-width:850px;background:#f2f5ee;color:#12332d;font:16px/1.45 system-ui}
h1{font-size:clamp(24px,5vw,42px);margin:5px 0;letter-spacing:-.04em}
small{letter-spacing:.1em}select{padding:.55rem;font:inherit;background:white;border-radius:5px}
section{overflow:auto;background:white;padding:10px;border-radius:10px}
table{border-collapse:collapse;text-align:right;width:100%;font-variant-numeric:tabular-nums;white-space:nowrap}
td,th{padding:7px;border-bottom:1px solid #eee}td:first-child,th:first-child{text-align:left}
.pos{color:#006752}.neg{color:#a83618}#stats{font-size:20px;font-weight:600}
</style><small>PRIVATE RESEARCH · 15 DEC 2026</small>
<h1>Can the model beat you?</h1>
<p>GW6–15 · Same starting squad and chip dates. Scores include captaincy and substitutions.</p>
<label>Compare <select id="model"></select></label>
<p id="stats"></p><section><table><thead><tr><th>GW</th><th>You</th><th>Model</th><th>Gap</th>
<th>Running gap</th><th>Your 15</th><th>Moves</th></tr></thead><tbody id="rows"></tbody></table></section>
<p id="split"></p>
<p>Your 15 uses the model's selections from your actual squad each week. Moves include temporary Free Hit changes. Purchase prices for the opening squad use GW3 values. Results are retrospective and can depend on one big week.</p>
<script>
const data=__ROWS__,pick=document.getElementById('model');
const signed=x=>x>0?'+'+x:String(x);
const names={standalone:'Standalone',components:'Components',rotation:'Rotation',returns:'Goals and assists',
components_unpriced:'Components without price',consensus:'Average of both',bank:'Bank',takers:'Penalty takers',official:'FPL next match'};
for(const [key,name] of Object.entries(names))pick.add(new Option(name,key));
function draw(){
 const selected=data.filter(x=>x.model===pick.value);
 const sum=k=>selected.reduce((s,x)=>s+x[k],0);
 let running=0;
 document.getElementById('rows').innerHTML=selected.map(row=>{
 const gap=row.points-row.actual; running+=gap;
 return '<tr><td>'+row.gw+' '+(row.chip||'')+'</td><td>'+row.actual+'</td><td>'+row.points+
 '</td><td class="'+(gap<0?'neg':'pos')+'">'+signed(gap)+'</td><td>'+signed(running)+'</td><td>'+row.same+'</td><td>'+row.moves+'</td></tr>'
 }).join('');
 document.getElementById('stats').textContent='You '+sum('actual')+' · Model '+sum('points')+' · Gap '+signed(running);
 const bonus=sum('captain')-sum('bonus');
 document.getElementById('split').textContent='Captain bonus difference '+signed(bonus)+' · Other points '+signed(running-bonus)+' · Model with your 15 scored '+sum('same')+'.';
}
pick.value='standalone';pick.onchange=draw;draw();
</script></html>"""


if __name__ == '__main__':
    render()

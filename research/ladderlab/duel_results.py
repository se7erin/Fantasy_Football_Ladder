"""Replay the selected £100m path, verify the account ledgers and write a private report."""
from collections import Counter
import json

import pandas as pd

from .duel import Account, ROOT, read
from .duel_audit import check, market
from .duel_forecasts import history
from .duel_full import replay, starts, weeks
from .duel_timing import candidates, plan
from .duel_windows import window


def verify_shared(paths):
    # Replay all possible opening costs independently from the optimization cache.
    accounts = list(starts())
    played = set()
    for gw, frame in paths.groupby('gw'):
        d, _, _ = market(gw)
        prices = d.now_cost.to_dict()
        if len(frame) != len(accounts) or not frame.scenario.is_unique:
            raise ValueError('Missing scenario')
        for row in frame.itertuples():
            state = accounts[row.scenario]
            ids = set(map(int, (row.xi+' '+row.bench).split()))
            sold, bought = set(state.paid)-ids, ids-set(state.paid)
            assert row.moves == len(bought) and len(ids)==15
            if gw == 3:
                assert not sold and state.bank+sum(state.paid.values()) == 1000
            else:
                assert row.free == state.free
                if row.chip != 'wildcard':
                    assert row.moves <= state.free
                    state.free = min(5,state.free+1-row.moves)
            for i in sold:
                state.bank += min(prices[i], (prices[i]+state.paid.pop(i))//2)
            for i in bought:
                state.paid[i] = prices[i]
                state.bank -= prices[i]
            assert state.bank == row.bank and state.bank >= 0
            key = (gw,row.xi,row.bench,row.points,row.bonus)
            if key not in played:
                from .duel import evaluate
                _, stats, target = market(gw)
                xi = list(map(int,row.xi.split()))
                bench = list(map(int,row.bench.split()))
                order = [(i,d.at[i,'pos'],i in xi) for i in xi+bench]
                assert evaluate(order,stats,row.chip)==(row.points,row.bonus)
                assert target==row.actual and Counter(d.loc[xi+bench,'pos'])==dict(GKP=2,DEF=5,MID=5,FWD=3)
                assert d.loc[xi+bench,'team'].value_counts().max()<=3
                played.add(key)


def main():
    frames = window(candidates(weeks(), history()[0], .25),3,.66)
    scores = replay(frames,[Account({},1000,1)],independent=True,chips=plan(8),credit=2.)
    check(scores)
    depth = pd.read_csv(ROOT/'full_depth.csv')
    expected = depth[(depth.weight==.66)&(depth.credit==2.)][scores.columns].reset_index(drop=True)
    pd.testing.assert_frame_equal(scores.fillna(''),expected.fillna(''))
    shared = pd.read_csv(ROOT/'full_shared.csv')
    verify_shared(shared)
    totals = shared.groupby('scenario').points.sum()
    representative = totals[totals==totals.median()].index[0]
    mid = shared[shared.scenario==representative]
    trials = pd.read_csv(ROOT/'full_audit.csv')
    b = read('bootstrap-static16')
    names = {e['id']:e['web_name'] for e in b['elements']}
    scores['shared'] = mid.points.to_numpy()
    scores['running'] = scores.delta.cumsum()
    scores['moves_text'] = ''
    previous = set()
    for i,r in scores.iterrows():
        ids = set(map(int,(r.xi+' '+r.bench).split()))
        def show(group):
            return ', '.join(names.get(p,str(p)) for p in sorted(group))
        scores.at[i,'moves_text'] = (show(previous-ids)+' → '+show(ids-previous) if r.moves else
                                     ('Opening squad' if not previous else 'Roll'))
        previous = ids
        for field in ('xi','bench'):
            scores.at[i,field] = ', '.join(names.get(int(p),p) for p in r[field].split())
    scores.to_csv(ROOT/'full_winner.csv',index=False)
    summary = dict(weeks=json.loads(scores.to_json(orient='records')), paths=len(totals),
                   low=int(totals.min()), high=int(totals.max()), trials=json.loads(trials.to_json(orient='records')))
    (ROOT/'challenge.html').write_text(HTML.replace('__DATA__',json.dumps(summary).replace('<','\\u003c')))
    print('Verified',len(totals),'starting costs and the winning £100m path.')


HTML = """<!doctype html><html lang="en"><meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>From GW3 · Private replay</title>
<style>
*{box-sizing:border-box}body{margin:auto;padding:28px 16px;max-width:900px;background:#f3f6ef;color:#112d2b;font:16px/1.45 system-ui}
header{padding:24px;background:#143a36;color:white;border-radius:16px}
small{font-weight:600;letter-spacing:.1em;color:#ade2b7}h1{font-size:clamp(24px,4.9vw,44px);letter-spacing:-.035em;margin:10px 0}
h2{font-size:21px;margin-top:24px}p{max-width:78ch}section{background:white;overflow:auto;border-radius:12px}
table{font-size:14px;width:100%;white-space:nowrap;text-align:right;border-collapse:collapse;font-variant-numeric:tabular-nums}
th,td{padding:8px;border-bottom:1px solid #e6efe9}th:first-child,td:first-child{text-align:left}
tr.hot{background:#e1f1d0}.plus{color:#057250}.minus{color:#a13b21}select{padding:7px;font:inherit}
summary{cursor:pointer;font-weight:600;margin:18px 0}header p{margin:0}article{padding:6px 16px;white-space:normal;overflow-wrap:anywhere}
</style>
<header><small>PRIVATE REPLAY · GW3–15 · 15 DEC 2026</small><h1 id="title"></h1><p id="intro"></p></header>
<h2>How the lead changed</h2><p>Fresh starts with £100m. Shared starts with your 15 and shows one full path with the median final score. The gap compares Fresh with you.</p>
<section><table><thead><tr><th>GW</th><th>You</th><th>Fresh</th><th>Shared</th><th>Gap</th><th>Running</th><th>Chip</th></tr></thead><tbody id="body"></tbody></table></section>
<h2>Inspect a week</h2><section><article><p><label>Gameweek <select id="gw"></select></label></p><div id="info"></div></article></section>
<details><summary id="summary"></summary><p>These are retrospective settings. Several lead to identical decisions. Removing the best week leaves every later decision unchanged.</p>
<section><table><thead><tr><th>Configuration</th><th>Points</th><th>Gap</th><th>Gap without best GW</th><th>Rolls</th></tr></thead><tbody id="trials"></tbody></table></section></details>
<script>
const D=__DATA__, el=k=>document.getElementById(k), sum=k=>D.weeks.reduce((s,x)=>s+x[k],0), signed=x=>x>0?'+'+x:x;
el('title').textContent='£100m model '+sum('points')+' · You '+sum('actual');
el('intro').textContent='Shared start '+sum('shared')+' points, range '+D.low+'–'+D.high+' across '+D.paths+' opening price scenarios.';
const best=Math.max(...D.weeks.map(w=>w.delta));
const row=(parent,data,hot)=>{const tr=el(parent).insertRow();if(hot)tr.className='hot';for(const v of data)tr.insertCell().textContent=v;return tr};
for(const w of D.weeks){
const tr=row('body',[w.gw,w.actual,w.points,w.shared,signed(w.delta),signed(w.running),w.chip||'—'],w.delta===best);
tr.cells[4].className=w.delta>0?'plus':'minus';el('gw').add(new Option(String(w.gw),w.gw))}
function show(){const w=D.weeks.find(r=>r.gw===Number(el('gw').value));el('info').textContent='';
for(const s of [w.moves_text,'Captain '+w.captain+' · Bonus '+w.bonus+' · Bank £'+(w.bank/10).toFixed(1)+'m','XI · '+w.xi,'Bench · '+w.bench]){
const p=document.createElement('p');p.textContent=s;el('info').append(p)}}
el('gw').value=D.weeks.find(w=>w.delta===best).gw;el('gw').onchange=show;show();
el('summary').textContent=D.trials.filter(t=>t.gap>0).length+' of '+D.trials.length+' fresh-start configurations won. Show all results';
for(const t of D.trials)row('trials',[t.trial,t.points,signed(t.gap),signed(t.without_best),t.rolls],t.gap>0);
</script></html>"""


if __name__ == '__main__':
    main()

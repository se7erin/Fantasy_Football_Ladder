# Builds players.json, gw.json and splits.json.
# This season: official Fantasy Premier League API (bootstrap-static, element-summary, fixtures).
# Earlier seasons (2023-24 to 2025-26): match-by-match archive of the same API at github.com/vaastav/Fantasy-Premier-League.
# History is limited to matches kicked off in the past 36 months, and older seasons count less (WEIGHT).
# Only finished gameweeks count. A "game" is a match where the player was on the pitch (minutes > 0).
import json,sys,csv,statistics as st
from collections import defaultdict
D=sys.argv[1]
b=json.load(open(f'{D}/bootstrap.json'))
done={e['id'] for e in b['events'] if e['finished']}
last6=set(sorted(done)[-6:])
team={t['id']:t['short_name'] for t in b['teams']}
pos={t['id']:t['singular_name_short'] for t in b['element_types']}
r1=lambda x: None if x is None else round(x+1e-9,1)
med=lambda v,n=1: r1(st.median(v)) if len(v)>=n else None
CUTOFF='2023-11-28'                                            # 36 months before the data was pulled
WEIGHT={'now':1.0,'2025-26':0.7,'2024-25':0.5,'2023-24':0.35}  # how much one game from each season counts
SHRINK=12                                                      # a split needs about this much weight before it counts for half
def wmed(g):
    """Weighted median of games g (each has pts and w)."""
    if not g: return None
    g=sorted(g,key=lambda x:x['pts']);half=sum(x['w'] for x in g)/2;c=0
    for i,x in enumerate(g):
        c+=x['w']
        if abs(c-half)<1e-9 and i+1<len(g): return (x['pts']+g[i+1]['pts'])/2
        if c>half: return x['pts']
wm=lambda g,n=1: r1(wmed(g)) if len(g)>=n else None

def season(fixt):
    """fixt: finished matches (id,kickoff,h,a,hs,as). Returns rank by points per game, and team form before each match."""
    pts=defaultdict(int);gd=defaultdict(int);pl=defaultdict(int);log=defaultdict(list)
    for f in sorted(fixt,key=lambda f:f[1]):
        i,k,h,a,hs,as_=f
        ph,pa=(3,0) if hs>as_ else (0,3) if hs<as_ else (1,1)
        for t,p,g in((h,ph,hs-as_),(a,pa,as_-hs)):
            pts[t]+=p;gd[t]+=g;pl[t]+=1;log[t].append((i,p))
    order=sorted(pl,key=lambda t:(-pts[t]/pl[t],-gd[t]))
    rank={t:n+1 for n,t in enumerate(order)}
    before={}
    for t,l in log.items():
        for n,(i,p) in enumerate(l):
            before[(i,t)]=sum(q for _,q in l[n-4:n]) if n>=4 else None   # points from the 4 league games before this one
    return rank,before,{t:sum(q for _,q in l[-4:]) for t,l in log.items()}
tier=lambda r:'Top 6' if r<=6 else 'Bottom 6' if r>=15 else 'Mid-table'
def odds(own,opp): return 'Underdog' if opp<=own-3 else 'Favourite' if opp>=own+3 else 'Even'
formb=lambda p:None if p is None else 'Good' if p>=8 else 'Poor' if p<=3 else 'Mixed'

# this season
fx=json.load(open(f'{D}/fixtures.json'))
F={f['id']:f for f in fx}
rank,before,_=season([(f['id'],f['kickoff_time'],f['team_h'],f['team_a'],f['team_h_score'],f['team_a_score']) for f in fx if f['event'] in done and f['finished']])
_,_,formnow=season([(f['id'],f['kickoff_time'],f['team_h'],f['team_a'],f['team_h_score'],f['team_a_score']) for f in fx if f['finished'] or f['finished_provisional']])
nxt={}
NEXT=next(e['id'] for e in b['events'] if e['is_next'])   # first gameweek a transfer can still affect
for f in sorted((f for f in fx if f['event'] and f['event']>=NEXT and not f['started']),key=lambda f:f['kickoff_time']):
    nxt.setdefault(f['team_h'],(f['team_a'],'H',f['event']));nxt.setdefault(f['team_a'],(f['team_h'],'A',f['event']))
def ctx(fid,home,Fx,rk,bf):
    f=Fx[fid];own,opp=(f['team_h'],f['team_a']) if home else (f['team_a'],f['team_h'])
    return {'venue':'Home' if home else 'Away','opp':tier(rk[opp]),'odds':odds(rk[own],rk[opp]),'teamform':formb(bf.get((fid,own)))}

# earlier seasons, keyed by the player's permanent code
old=defaultdict(list)
for P in ('2025-26','2024-25','2023-24'):
    rd=lambda n:list(csv.DictReader(open(f'{D}/v_{P}_{n}',encoding='utf-8')))
    code={int(r['id']):int(r['code']) for r in rd('players_raw.csv')}
    fin=[r for r in rd('fixtures.csv') if r['finished']=='True' and r['team_h_score'] not in('','None')]
    LF={int(float(r['id'])):{'team_h':int(float(r['team_h'])),'team_a':int(float(r['team_a']))} for r in fin}
    lrank,lbefore,_=season([(int(float(r['id'])),r['kickoff_time'],int(float(r['team_h'])),int(float(r['team_a'])),int(float(r['team_h_score'])),int(float(r['team_a_score']))) for r in fin])
    for r in rd('merged_gw.csv'):
        if int(r['minutes'])>0 and int(r['fixture']) in LF and r['kickoff_time'][:10]>=CUTOFF:
            c=ctx(int(r['fixture']),r['was_home']=='True',LF,lrank,lbefore);c['pts']=int(r['total_points']);c['w']=WEIGHT[P]
            old[code.get(int(r['element']))].append(c)

GROUPS=[('venue','Home or away',['Home','Away']),('opp','Opponent',['Top 6','Mid-table','Bottom 6']),
        ('odds','Favourite or underdog',['Favourite','Even','Underdog']),('teamform','Team form going in',['Good','Mixed','Poor'])]
players=[];gw=[];splits=[]
for e in b['elements']:
    if e['minutes']<=0: continue
    h=[m for m in json.load(open(f"{D}/hist/{e['id']}.json")) if m['round'] in done]
    h.sort(key=lambda m:(m['round'],m['kickoff_time']))
    cur=[];cum=0;recent=[]
    for m in h:
        c=ctx(m['fixture'],m['was_home'],F,rank,before);on=m['minutes']>0
        cum+=m['total_points']
        if on: recent.append(m['total_points']);cur.append(dict(c,pts=m['total_points'],w=WEIGHT['now']))
        gw.append({'id':e['id'],'fixture':m['fixture'],'round':m['round'],'opp':team[m['opponent_team']],
                   'venue':'H' if m['was_home'] else 'A','pts':m['total_points'],'mins':m['minutes'],
                   'cum':cum,'ma4':r1(sum(recent[-4:])/len(recent[-4:])) if on else None,   # average of the last 4 games played
                   'opp_tier':c['opp'],'odds':c['odds'],'team_form':c['teamform'] or ''})
    played=[m for m in h if m['minutes']>0]
    if not played: continue
    pts=[m['total_points'] for m in played]; tot=sum(pts); n=len(pts)
    top2=sum(sorted(pts)[-2:]) if n>=2 else tot
    l6=[m['total_points'] for m in played if m['round'] in last6]
    both=cur+old.get(e['code'],[])
    no,nv,ng=nxt.get(e['team'],(None,None,None))
    now={'venue':{'H':'Home','A':'Away'}.get(nv),'opp':tier(rank[no]) if no else None,
         'odds':odds(rank[e['team']],rank[no]) if no else None,'teamform':formb(formnow.get(e['team']))}
    for span,games in(('season',cur),('both',both)):
        for g,title,labels in GROUPS:
            for o,l in enumerate(labels):
                v=[x for x in games if x[g]==l];tw=sum(x['w'] for x in v)
                splits.append({'id':e['id'],'span':span,'group':g,'label':l,'order':o,'games':len(v),
                               'median':wm(v),'avg':r1(sum(x['pts']*x['w'] for x in v)/tw) if v else None,'this_week':now[g]==l})
    wv=[x for x in both if x['venue']==now['venue']];wo=[x for x in both if x['opp']==now['opp']]
    # next-game score: half recent form, half long-run typical game, moved by how the player does in games like this week's
    hist=wmed(both);l6m=st.median(l6) if len(l6)>=3 else st.median(pts)
    adj={}
    for g,_,_ in GROUPS:
        v=[x for x in both if x[g]==now[g]];tw=sum(x['w'] for x in v)
        adj[g]=(wmed(v)-hist)*tw/(tw+SHRINK) if v else 0.0
    # opponent tier and favourite/underdog both measure opponent strength, so they are averaged, not added; team form counts half
    a_venue,a_strength,a_form=round(adj['venue'],2),round((adj['opp']+adj['odds'])/2,2),round(adj['teamform']/2,2)
    base=round(0.5*l6m+0.5*hist,2)
    score=base+a_venue+a_strength+a_form if n>=4 else None
    players.append({'id':e['id'],'player':e['web_name'],'team':team[e['team']],'pos':pos[e['element_type']],
      'price':e['now_cost']/10,'games':n,'minutes':sum(m['minutes'] for m in played),'total':tot,
      'ppg':r1(tot/n),'median':r1(st.median(pts)),
      'steady':r1((tot-top2)/(n-2)) if n>=5 else None,          # average with the best 2 games removed
      'last6_games':len(l6),'last6_median':med(l6,3),'last6_avg':r1(sum(l6)/len(l6)) if len(l6)>=3 else None,
      'returns_pct':round(100*sum(p>=5 for p in pts)/n),        # share of games with 5+ points
      'top2_share':round(100*top2/tot) if tot>=10 and n>=5 else None,  # share of all points from best 2 games (needs 10+ points)
      'best':max(pts),'gap':r1(tot/n-st.median(pts)),
      'owned_pct':float(e['selected_by_percent']),
      'avail':'' if e['status']=='a' else ('Out' if not e['chance_of_playing_next_round'] else f"{e['chance_of_playing_next_round']}%"),
      # this week's match, and how the player has scored in matches like it (this season + last)
      'next':f"{team[no]} ({nv})" if no else '','next_gw':ng,'next_venue':now['venue'] or '','next_odds':now['odds'] or '',
      'next_opp_tier':now['opp'] or '','team_form_now':now['teamform'] or '',
      'career_games':len(both),'career_median':wm(both),   # past 36 months, older seasons counting less
      'home_median':wm([x for x in both if x['venue']=='Home'],3),'away_median':wm([x for x in both if x['venue']=='Away'],3),
      'wk_venue_games':len(wv),'wk_venue_median':wm(wv,4),     # games at the same venue as this week's match
      'wk_opp_games':len(wo),'wk_opp_median':wm(wo,4),
      'score':None if score is None else round(score,2),'score_form':r1(l6m),'score_history':r1(hist),'score_base':base,
      'adj_venue':a_venue,'adj_strength':a_strength,'adj_teamform':a_form,
      'rank':None,'pos_rank':None})       # games against the same tier of opponent as this week's
# model forecast (scripts/model.py): expected points for the next gameweek, next 3 and next 5
FC=defaultdict(list)
for r in json.load(open(f'{D}/forecast.json'))['rows']: FC[r['id']].append(r)
for p in players:
    f=FC.get(p['id'],[]);gws=sorted({r['gw'] for r in f})
    tot=lambda n: round(sum(r['xp'] for r in f if r['gw'] in gws[:n])+1e-9,1) if gws else None
    p.update({'xp_next':tot(1),'xp_3':tot(3),'xp_5':tot(5),'fc_from':NEXT,'fc_to':NEXT+4,'xp_rank':None,'xp_pos_rank':None})
seen=defaultdict(int)
for i,p in enumerate(sorted((p for p in players if p['xp_5'] is not None),key=lambda p:(-p['xp_5'],-p['total']))): seen[p['pos']]+=1;p['xp_rank']=i+1;p['xp_pos_rank']=seen[p['pos']]
# rank players who have a score and are not ruled out of the next round
ok=sorted((p for p in players if p['score'] is not None and p['avail']!='Out'),key=lambda p:(-p['score'],-p['total']))
seen=defaultdict(int)
for i,p in enumerate(ok): seen[p['pos']]+=1;p['rank']=i+1;p['pos_rank']=seen[p['pos']]
code_=open(sys.argv[0]).read()
meta=[{'label':'build.py','value':code_,'type':'code','lang':'python'},
      {'label':'Input','value':'fantasy.premierleague.com/api (bootstrap-static, element-summary, fixtures); github.com/vaastav/Fantasy-Premier-League data/2023-24 to 2025-26'},
      {'label':'Gameweeks counted','value':f'{min(done)}-{max(done)} of 2026-27, plus earlier matches since '+CUTOFF+' for the splits and score'}]
for n,rows in(('players',players),('gw',gw),('splits',splits)):
    json.dump({'rows':rows,'meta':meta},open(f'{D}/{n}.json','w'),ensure_ascii=False,allow_nan=False,separators=(',',':'))
print(len(players),len(gw),len(splits),'| with earlier games:',sum(p['career_games']>p['games'] for p in players),'| ranked:',len(ok))
print('table:',[team[t] for t in sorted(rank,key=rank.get)])

"""Build a private, self-contained transfer scout from public FPL endpoints."""
import argparse
import json
import os
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from . import components, download, panel, paths
from .duel_data import OFFICIAL
from .stochastic import SLOTS

HOME = Path(paths.DATA) / 'scout'
HTML = HOME / 'index.html'
SOURCE = HOME / 'snapshot.json'
ROLE = {1:'GKP',2:'DEF',3:'MID',4:'FWD'}


def fetch(url):
    return json.loads(download._get(OFFICIAL+'/'+url))


def manager():
    if os.getenv('FPL_ENTRY'):
        return int(os.environ['FPL_ENTRY'])
    for source in (HOME / 'entry.txt', Path(paths.DATA)/'duel'/'transfers.json'):
        if source.exists():
            if source.suffix == '.txt':
                return int(source.read_text())
            transfers = json.loads(source.read_text())
            if transfers:
                return int(transfers[0]['entry'])
    raise ValueError('Set FPL_ENTRY to the public entry number for the first refresh')


def fetch_snapshot(entry):
    b = fetch('bootstrap-static/')
    nxt = next(e for e in b['events'] if e['is_next'])
    last = nxt['id']-1
    if last < 1 or not all(e['finished'] and e['data_checked'] for e in b['events'][:last]):
        raise ValueError('The last gameweek is still being scored. Previous report kept.')
    history = fetch(f'entry/{entry}/history/')
    chips = {c['event']: c['name'] for c in history['chips']}
    week = last - int(chips.get(last)=='freehit')
    picks = fetch(f'entry/{entry}/event/{week}/picks/')
    fixtures = fetch('fixtures/')
    transfers = fetch(f'entry/{entry}/transfers/')
    if not history['current'] or history['current'][-1]['event'] != last:
        raise ValueError('Manager history is incomplete')
    events = {}
    for gw in range(1, last+1):
        cache = HOME/f"event-{b['events'][0]['deadline_time'][:4]}-{gw}.json"
        if cache.exists() and gw < last:
            data = json.loads(cache.read_text())
        else:
            data = fetch(f'event/{gw}/live/')['elements']
            if not data:
                raise ValueError('Missing player statistics')
            atomic_write(cache,json.dumps(data))
        events[str(gw)] = data
    if datetime.now(timezone.utc) >= datetime.fromisoformat(nxt['deadline_time']):
        raise ValueError('Deadline passed during refresh. Previous report kept.')
    return dict(bootstrap=b, fixtures=fixtures, transfers=transfers, picks=picks, history=history,
                events=events, timestamp=datetime.now(timezone.utc).isoformat(timespec='minutes'))


def account(snapshot, players):
    history = snapshot['history']
    chips = {c['event']:c['name'] for c in history['chips']}
    free = 1
    for h in history['current'][1:]:
        if chips.get(h['event']) not in ('wildcard', 'freehit'):
            free = min(5, max(0,free-h['event_transfers'])+1)
    paid = {}
    last = history['current'][-1]['event']
    for t in sorted(snapshot['transfers'], key=lambda t:t['time']):
        if t['event']<=last and chips.get(t['event'])!='freehit':
            paid[t['element_in']] = t['element_in_cost']
    ids = [p['element'] for p in snapshot['picks']['picks']]
    if len(set(ids))!=15 or any(sum(players[i]['pos']==p for i in ids)!=n for p,n in SLOTS.items()):
        raise ValueError('Incomplete squad')
    for i in ids:
        p = players[i]
        cost = paid.get(i, p['price']-p['startChange'])
        p['sell'] = min(p['price'], (cost+p['price'])//2)
        p['estimated'] = i not in paid
    return dict(squad=ids, bank=snapshot['picks']['entry_history']['bank'], free=free)


def history_rows(s, elements):
    # Event stats are totals per gameweek. For doubles share them across the club's matches.
    by_club = {}
    for f in s['fixtures']:
        if f['finished'] and f['event']:
            for club in (f['team_h'],f['team_a']):
                by_club.setdefault((f['event'],club),[]).append(f)
    rows = []
    for gw, records in s['events'].items():
        for rec in records:
            i = rec['id']
            if i not in elements:
                continue
            e = elements[i]
            games = by_club.get((int(gw),e['team']),[])
            stats = rec['stats']
            for f in games:
                home = f['team_h']==e['team']
                n = len(games)
                row = dict(element=i,pos=ROLE[e['element_type']],team=e['team'],round=int(gw),
                           fixture=f['id'],home=home,opp=f['team_a'] if home else f['team_h'],
                           kickoff=f['kickoff_time'])
                for key in ('minutes','starts','total_points','expected_goals','expected_assists','assists',
                            'goals_scored','clean_sheets','penalties_missed','defensive_contribution'):
                    row[panel.RENAME.get(key,key)] = float(stats.get(key) or 0)/n
                rows.append(row)
    return pd.DataFrame(rows).sort_values(['element','round','kickoff'])


def build(s):
    b = s['bootstrap']
    nxt = next(e for e in b['events'] if e['is_next'])
    gw = nxt['id']
    horizon = min(6,39-gw)
    elements = {e['id']:e for e in b['elements'] if e['element_type'] in ROLE}
    p = pd.DataFrame([dict(element=i,team=e['team'],pos=ROLE[e['element_type']]) for i,e in elements.items()])
    raw = history_rows(s,elements)
    avg,attack,defence = components.rates(raw)
    clubs = {t['id']:dict(id=t['id'],name=t['name'],abbr=t['short_name'],
             gf=round(avg*attack.get(t['id'],1),2),ga=round(avg*defence.get(t['id'],1),2),
             fixtures=[[] for _ in range(horizon)]) for t in b['teams']}
    schedule = []
    for f in sorted(s['fixtures'],key=lambda x:x.get('kickoff_time') or ''):
        if not f['event'] or not gw<=f['event']<gw+horizon:
            continue
        for home,team,opp in [(1,f['team_h'],f['team_a']),(0,f['team_a'],f['team_h'])]:
            factor = 1.1 if home else .9
            gf = avg * attack.get(team,1) * defence.get(opp,1) * factor
            ga = avg * attack.get(opp,1) * defence.get(team,1) * (2-factor)
            cs = float(np.exp(-ga))
            difficulty = f['team_h_difficulty' if home else 'team_a_difficulty']
            clubs[team]['fixtures'][f['event']-gw].append(dict(opp=opp,home=home,diff=difficulty,
                                                      gf=round(gf,2),cs=round(cs*100)))
            schedule.append(dict(fixture=f['id'],g=gw-1,lead=f['event']-gw+1,fx_home=home,
                                 team_g=team,fx_xg_for=gf,fx_clean_sheet_prob=cs))
    if not schedule:
        raise ValueError('No announced fixtures')
    base,minutes = components.project(gw-1,p,raw,pd.DataFrame(schedule),np.zeros((horizon,len(p))))
    recent = raw[raw['round']>=gw-3].groupby('element')[['minutes','xg','xa']].sum()
    last = {i:g.tail(6) for i,g in raw.groupby('element')}
    players = {}
    for j,(i,e) in enumerate(elements.items()):
        club = clubs[e['team']]
        status = e['status']
        chance = e['chance_of_playing_next_round']
        availability = (100 if chance is None else chance)/100 if status in ('a','d') else 0.
        m,g,a = recent.loc[i] if i in recent.index else (0.,0.,0.)
        alt = (4*(g+a)+3*m/90)/min(3,gw-1)
        stand = base['standalone'][:,j].copy()
        form = np.array([.75*x+.25*alt*len(f) if x>0 else 0. for x,f in zip(stand,club['fixtures'])])
        stand[0] *= availability
        form[0] *= availability
        if status=='u' or e.get('removed'):
            stand[:] = form[:] = 0
        matches = [] if i not in last else [
            [int(r.round),int(r.minutes),int(r.pts),round(r.xg+r.xa,2),int(r.starts),int(r.dc)]
            for r in last[i].itertuples()]
        players[i] = dict(id=i,name=e['web_name'],long=e['first_name']+' '+e['second_name'],
            pos=ROLE[e['element_type']],team=e['team'],price=e['now_cost'],startChange=e['cost_change_start'],
            status=status,news=e['news'],chance=chance,ok=status=='a' and e.get('can_transact',True),
            own=float(e['selected_by_percent']),points=e['total_points'],avg=round(m/min(3,gw-1),1),
            mins=round(minutes['recent'][0,j]),recent=matches,form=float(e['form'] or 0),
            xgi=round(g+a,2),pens=e.get('penalties_order'),corners=e.get('corners_and_indirect_freekicks_order'),
            kicks=e.get('direct_freekicks_order'),priceMove=e.get('price_change_percent'),
            match=round(float(e.get('ep_next') or 0),1),xp=form.round(3).tolist(),base=stand.round(3).tolist())
    return dict(gw=gw,deadline=nxt['deadline_time'],asof=s['timestamp'],h=horizon,clubs=clubs,players=players,
                **account(s,players))


def atomic_write(file, text):
    temp = file.with_suffix('.tmp')
    temp.write_text(text,encoding='utf8')
    temp.replace(file)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--refresh',action='store_true',help='Fetch public FPL inputs and rebuild')
    args = parser.parse_args()
    HOME.mkdir(parents=True,exist_ok=True)
    if args.refresh:
        entry = manager()
        s = fetch_snapshot(entry)
    else:
        s = json.loads(SOURCE.read_text())
    data = build(s)
    payload = json.dumps(data,allow_nan=False,separators=(',',':')).replace('<','\\u003c')
    html = Path(__file__).with_name('scout.html').read_text().replace('__SCOUT_DATA__',payload)
    if args.refresh:
        atomic_write(SOURCE,json.dumps(s))
        atomic_write(HOME/'entry.txt',str(entry))
    atomic_write(HTML,html)
    print(f"GW{data['gw']} · {len(data['players'])} players · {len(data['clubs'])} clubs · {HTML}")


if __name__=='__main__':
    main()

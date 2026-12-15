"""Matched squad challenge with a separate rule for Triple Captain."""
import pandas as pd

from .duel import ROOT, read
from .duel_candidates import chip_plan
from .duel_full import replay, save, starts, weeks
from .duel_timing import plan


def timing():
    chips = {e['event']:e['name'] for e in read('history')['chips']
             if e['event'] <= 15 and e['name'] != '3xc'}
    triple = next(k for k,v in chip_plan().items() if v == '3xc')
    if triple in chips:
        raise ValueError('Another chip overlaps the proposed date')
    return {**chips, triple:'3xc'}


def captain_check():
    """Diagnostic on the manager's real decisions, retaining all non-captain points."""
    data = []
    for gw in range(3,16):
        rec = read(f'picks{gw}')
        picks = rec['picks']
        captain = next(p for p in picks if p['multiplier']>1)
        outcomes = {e['id']:e['stats'] for e in read(f'gw{gw}')['elements']}
        lead = next((p for p in picks if p['element']==411 and p['position']<=11), captain)
        if not outcomes[lead['element']]['played']:
            raise ValueError('Captain missed the match. Rebuild vice order.')
        delta = (outcomes[lead['element']]['total_points'] - outcomes[captain['element']]['total_points'])
        delta *= captain['multiplier']-1
        actual = rec['entry_history']['points']-rec['entry_history']['event_transfers_cost']
        data.append(dict(gw=gw,actual=actual,points=actual+delta,delta=delta))
    return pd.DataFrame(data)


if __name__ == '__main__':
    captain_check().to_csv(ROOT/'full_captain.csv',index=False)
    data = weeks()
    save('triple',replay(data,starts(),chips=timing()))
    save('own',replay(data,starts(),chips=chip_plan()))
    save('shared',replay(data,starts(),chips=plan(8)))

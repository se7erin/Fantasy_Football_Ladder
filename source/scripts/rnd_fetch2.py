# Larger random sample of managers, and for each gameweek's proven managers their squads in that week AND the week before,
# so week-to-week change is measured on the same people.
import json, sys, os, ssl, time, random, urllib.request
from concurrent.futures import ThreadPoolExecutor
D = 'data/rnd'; ctx = ssl.create_default_context(cafile=os.environ.get('SSL_CERT_FILE') or os.path.expanduser('~/.ccr/ca-bundle.crt'))
def get(url, path):
    if os.path.exists(path): return 1
    for a in range(4):
        try:
            r = urllib.request.urlopen(urllib.request.Request('https://fantasy.premierleague.com/api/' + url, headers={'User-Agent': 'Mozilla/5.0'}), timeout=30, context=ctx)
            open(path, 'wb').write(r.read()); return 1
        except urllib.error.HTTPError as ex:
            if ex.code == 404: open(path, 'w').write('{}'); return 1
            time.sleep(1.5 * (a + 1))
        except Exception: time.sleep(1.5 * (a + 1))
    return 0
LAST = int(sys.argv[2])
if sys.argv[1] == 'hist':
    random.seed(11); ids = random.sample(range(1, 11340412), 12000); t = time.time()
    with ThreadPoolExecutor(12) as ex: ok = sum(ex.map(lambda e: get(f'entry/{e}/history/', f'{D}/h_{e}.json'), ids))
    print(ok, 'of', len(ids), round(time.time() - t), 's')
else:
    H = {}
    for f in os.listdir(D):
        if f.startswith('h_'):
            d = json.load(open(f'{D}/{f}')); cur = {x['event']: x for x in d.get('current', [])}
            if all(g in cur for g in range(1, LAST + 1)): H[int(f[2:-5])] = {g: (v['points'] - v['event_transfers_cost'], v['total_points']) for g, v in cur.items()}
    jobs = set(); proven = {}
    for g in range(4, LAST + 2):                 # proven managers for gameweek g: top tenth by total through g-1
        rank = sorted(H, key=lambda e: -H[e][g - 1][1]); top = rank[:len(rank) // 10]; proven[g] = top
        for e in top: jobs.add((e, g)); jobs.add((e, g - 1))
    json.dump(proven, open(f'{D}/proven.json', 'w')); t = time.time()
    with ThreadPoolExecutor(12) as ex: ok = sum(ex.map(lambda j: get(f'entry/{j[0]}/event/{j[1]}/picks/', f'{D}/p_{j[0]}_{j[1]}.json'), sorted(jobs)))
    # weekly score of the median active manager and of the top-tenth cutoff, for benchmarking
    import statistics as st
    bench = {g: {'median': st.median(H[e][g][0] for e in H), 'top10': sorted(H[e][g][0] for e in H)[-len(H) // 10], 'n': len(H)} for g in range(1, LAST + 1)}
    json.dump(bench, open(f'{D}/bench.json', 'w'))
    print('active all season', len(H), 'proven per gw', len(proven[4]), 'squads', ok, 'of', len(jobs), round(time.time() - t), 's')

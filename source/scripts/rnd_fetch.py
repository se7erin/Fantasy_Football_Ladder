# A random sample of managers (random entry numbers), so "good managers" can be defined each week from past points only.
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
if sys.argv[1] == 'hist':
    random.seed(7); ids = random.sample(range(1, 11340412), 6000); t = time.time()
    with ThreadPoolExecutor(10) as ex: ok = sum(ex.map(lambda e: get(f'entry/{e}/history/', f'{D}/h_{e}.json'), ids))
    print(ok, 'of', len(ids), round(time.time() - t), 's')
else:
    H = {}
    for f in os.listdir(D):
        if f.startswith('h_'):
            d = json.load(open(f'{D}/{f}')); cur = {x['event']: x for x in d.get('current', [])}
            if all(g in cur for g in range(1, 12)): H[int(f[2:-5])] = cur
    jobs = []; elite = {}
    for g in range(4, 12):
        rank = sorted(H, key=lambda e: -H[e][g - 1]['total_points']); top = rank[:len(rank) // 10]; elite[g] = top
        jobs += [(f'entry/{e}/event/{g}/picks/', f'{D}/p_{e}_{g}.json') for e in top]
    json.dump(elite, open(f'{D}/elite.json', 'w')); t = time.time()
    with ThreadPoolExecutor(10) as ex: ok = sum(ex.map(lambda j: get(*j), jobs))
    print('active all season', len(H), 'elite per gw', len(elite[4]), 'picks', ok, 'of', len(jobs), round(time.time() - t), 's')
    tot = sorted(H[e][11]['total_points'] for e in H); print('active sample total after GW11: median', tot[len(tot) // 2], 'top 10% cutoff', tot[-len(tot) // 10], 'max', tot[-1])

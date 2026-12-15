import json, sys, os, ssl, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
D = 'data/mgr'; ctx = ssl.create_default_context(cafile=os.environ.get('SSL_CERT_FILE') or os.path.expanduser('~/.ccr/ca-bundle.crt'))
def get(url, path):
    if os.path.exists(path): return 1
    for a in range(5):
        try:
            r = urllib.request.urlopen(urllib.request.Request('https://fantasy.premierleague.com/api/' + url, headers={'User-Agent': 'Mozilla/5.0'}), timeout=30, context=ctx)
            open(path, 'wb').write(r.read()); return 1
        except Exception as ex:
            err = ex; time.sleep(1.5 * (a + 1))
    print('fail', url, str(err)[:80], flush=True); return 0
step = sys.argv[1]
if step == 'standings':
    pages = [1, 2, 3, 4] + [2000 * i for i in range(1, 11)] + [100000]       # top 200; ten pages spread over the top million; one near rank 5 million
    with ThreadPoolExecutor(4) as ex: print(sum(ex.map(lambda p: get(f'leagues-classic/314/standings/?page_standings={p}', f'{D}/st_{p}.json'), pages)), 'pages')
    for p in pages[:1] + pages[4:6] + pages[-1:]:
        r = json.load(open(f'{D}/st_{p}.json'))['standings']['results']; print(p, len(r), r[0]['rank'], r[0]['total'], r[-1]['rank'], r[-1]['total'])
else:
    ids = []
    for f in sorted(os.listdir(D)):
        if f.startswith('st_'): ids += [(r['entry'], int(f[3:-5])) for r in json.load(open(f'{D}/{f}'))['standings']['results']]
    last = int(sys.argv[2]); jobs = []
    for e, _ in ids:
        jobs.append((f'entry/{e}/history/', f'{D}/h_{e}.json'))
        if step == 'picks': jobs += [(f'entry/{e}/event/{g}/picks/', f'{D}/p_{e}_{g}.json') for g in range(1, last + 1)]
    t = time.time()
    with ThreadPoolExecutor(8) as ex: ok = sum(ex.map(lambda j: get(*j), jobs))
    print(ok, 'of', len(jobs), 'in', round(time.time() - t), 's')

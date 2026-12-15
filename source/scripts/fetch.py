import json,sys,os,urllib.request,ssl,time
from concurrent.futures import ThreadPoolExecutor
D=sys.argv[1]
b=json.load(open(f'{D}/bootstrap.json'))
ids=[e['id'] for e in b['elements'] if e['minutes']>0]
os.makedirs(f'{D}/hist',exist_ok=True)
ctx=ssl.create_default_context(cafile=os.environ.get('SSL_CERT_FILE') or os.environ.get('REQUESTS_CA_BUNDLE') or os.path.expanduser('~/.ccr/ca-bundle.crt'))
def get(i):
    p=f'{D}/hist/{i}.json'
    if os.path.exists(p): return 1
    for a in range(4):
        try:
            r=urllib.request.urlopen(urllib.request.Request(f'https://fantasy.premierleague.com/api/element-summary/{i}/',headers={'User-Agent':'Mozilla/5.0'}),timeout=30,context=ctx)
            h=json.load(r)['history']; json.dump(h,open(p,'w')); return 1
        except Exception as ex:
            err=ex; time.sleep(1+a)
    print('fail',i,err); return 0
with ThreadPoolExecutor(6) as ex: print(sum(ex.map(get,ids)),'of',len(ids))

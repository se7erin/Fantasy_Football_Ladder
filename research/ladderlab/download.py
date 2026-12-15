"""Download the public vaastav/Fantasy-Premier-League files for the two past seasons into data/raw/vaastav/.

The files are pinned to one commit of the repository so a re-run fetches byte-identical data.  Each file's URL,
sha256, size and retrieval time are recorded in data/raw/vaastav/MANIFEST.json.  Files already present with the
recorded sha256 are not downloaded again.  The downloaded CSVs are treated as data only (read with pandas).
"""
import datetime as dt
import hashlib
import json
import os
import urllib.request

from . import paths

REPO = 'vaastav/Fantasy-Premier-League'
PINNED_COMMIT = '7ca01d3821a68ced454cd1f2195be40ed697629b'     # master on 2026-11-29 (commit dated 2026-11-24)
FILES = ('gws/merged_gw.csv', 'fixtures.csv', 'players_raw.csv', 'teams.csv')
USER_AGENT = 'research-script/1.0 (python-urllib)'


def _get(url):
    req = urllib.request.Request(url, headers={'User-Agent': USER_AGENT})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def main(commit=PINNED_COMMIT):
    paths.ensure(paths.VAASTAV)
    man_path = os.path.join(paths.VAASTAV, 'MANIFEST.json')
    manifest = {}
    if os.path.exists(man_path):
        with open(man_path) as fh:
            manifest = json.load(fh)
    files = manifest.get('files', {})
    requests = 0
    for season in paths.PAST_SEASONS + paths.FRESH_SEASONS:
        for f in FILES:
            rel = f'{season}/{f}'
            dest = os.path.join(paths.VAASTAV, season, f.replace('/', '__'))
            url = f'https://raw.githubusercontent.com/{REPO}/{commit}/data/{season}/{f}'
            rec = files.get(rel)
            if rec and rec.get('url') == url and os.path.exists(dest) and sha256(dest) == rec['sha256']:
                continue
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            body = _get(url)
            requests += 1
            with open(dest, 'wb') as fh:
                fh.write(body)
            files[rel] = {'url': url, 'path': os.path.relpath(dest, paths.RESEARCH), 'bytes': len(body),
                          'sha256': hashlib.sha256(body).hexdigest(),
                          'retrieved_utc': dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}
            print(f'downloaded {rel}: {len(body):,} bytes')
    manifest = {'source': f'https://github.com/{REPO}', 'commit': commit,
                'note': 'Public dataset; files pinned to this commit. Read as data only (pandas).',
                'files': files, 'requests_last_run': requests}
    with open(man_path, 'w') as fh:
        json.dump(manifest, fh, indent=1, sort_keys=True)
    print(f'vaastav files ready ({requests} downloaded this run)')
    return manifest


if __name__ == '__main__':
    main()

"""Prepare the ignored local files for the offline 2026–27 Second Chance comparison."""
import argparse
import gzip
import json
from pathlib import Path

from . import download, paths

ROOT = Path(paths.DATA) / 'duel'
ARCHIVE = 'https://raw.githubusercontent.com/eicyer/fpl-snapshots/3418cd1be3bcc05db5823ab95186b38f61772377/raw'
OFFICIAL = 'https://fantasy.premierleague.com/api'
DATES = dict(enumerate((
    '2026-10-10T023833Z', '2026-10-17T001623Z', '2026-10-23T001210Z',
    '2026-10-31T005010Z', '2026-11-06T005805Z', '2026-11-21T014145Z',
    '2026-11-27T000431Z', '2026-12-01T040731Z', '2026-12-05T014206Z',
    '2026-12-12T043428Z'), 6))


def prepare(entry, include_result=False):
    ROOT.mkdir(exist_ok=True, parents=True)
    if entry and (ROOT / 'transfers.json').exists():
        if any(t['entry'] != entry for t in json.loads((ROOT / 'transfers.json').read_text())):
            raise ValueError('This local folder already contains a different manager')
    def save(name, url):
        target = ROOT / name
        if target.exists():
            return
        body = download._get(url)
        if url.endswith('.gz'):
            body = gzip.decompress(body)
        json.loads(body)
        target.write_bytes(body)
        print(name, flush=True)
    early = ROOT / 'merged.csv'
    if not early.exists():
        early.write_bytes(download._get(f'https://raw.githubusercontent.com/{download.REPO}/'
                                        f'{download.PINNED_COMMIT}/data/2026-27/gws/merged_gw.csv'))
    for gw, date in DATES.items():
        for stem in ('bootstrap-static', 'fixtures'):
            save(f'{stem}{gw}.json', f'{ARCHIVE}/{date}/{stem}.json.gz')
    save('bootstrap-static16.json', f'{ARCHIVE}/2026-12-15T113915Z/bootstrap-static.json.gz')
    if entry:
        for gw in range(3, 17 if include_result else 16):
            save(f'picks{gw}.json', f'{OFFICIAL}/entry/{entry}/event/{gw}/picks/')
        save('transfers.json', f'{OFFICIAL}/entry/{entry}/transfers/')
        save('history.json', f'{OFFICIAL}/entry/{entry}/history/')
        for gw in range(1, 17 if include_result else 16):
            save(f'gw{gw}.json', f'{OFFICIAL}/event/{gw}/live/')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--entry', type=int)
    parser.add_argument('--finished16', action='store_true')
    args = parser.parse_args()
    prepare(args.entry, args.finished16)

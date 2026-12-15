"""Local squad switcher for the saved Touchline forecasts."""
import html
import json
import re
import sqlite3
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlsplit

from . import scout

PORT = 8794
ADDRESS = f'127.0.0.1:{PORT}'
MARKER = '<!-- saved-team-controls -->'


def entry_id(value):
    match = re.fullmatch(r'(?:https?://fantasy\.premierleague\.com/entry/)?([1-9][0-9]{0,8})(?:/(?:event/[0-9]+/?|history/?)?)?', value.strip(), re.I)
    if not match:
        raise ValueError('Enter a numerical FPL team ID or its public FPL team link.')
    return int(match[1])


def get_account(entry, gw, players):
    profile = scout.fetch(f'entry/{entry}/')
    history = scout.fetch(f'entry/{entry}/history/')
    last = gw - 1
    current = [row for row in history['current'] if row['event'] <= last]
    if not current or current[-1]['event'] != last:
        raise ValueError('This team has no published picks for the scout gameweek.')
    history['current'] = current
    week = last - int(any(c['event'] == last and c['name'] == 'freehit' for c in history['chips']))
    picks = scout.fetch(f'entry/{entry}/event/{week}/picks/')
    snapshot = dict(history=history, picks=picks, transfers=scout.fetch(f'entry/{entry}/transfers/'))
    account = scout.account(snapshot, players)
    account['bank'] = current[-1]['bank']
    prices = {i: [players[i]['sell'], players[i]['estimated']] for i in account['squad']}
    return profile['name'], dict(account=account, prices=prices)


def page(entry):
    source = scout.HTML.read_text()
    raw = source.split('const DATA=', 1)[1].split(';\n</script>', 1)[0]
    data = json.loads(raw)
    owner = int((scout.HOME / 'entry.txt').read_text())
    with sqlite3.connect(scout.HOME / 'teams.sqlite') as db:
        db.execute('CREATE TABLE IF NOT EXISTS teams (id INTEGER PRIMARY KEY, name TEXT, stamp TEXT, payload TEXT)')
        if entry and entry != owner:
            row = db.execute('SELECT name,payload FROM teams WHERE id=? AND stamp=?', (entry,data['asof'])).fetchone()
            if row:
                name, stored = row
                info = json.loads(stored)
            else:
                name, info = get_account(entry, data['gw'], {int(k):v for k,v in data['players'].items()})
                db.execute('INSERT OR REPLACE INTO teams VALUES (?,?,?,?)',
                           (entry, name, data['asof'], json.dumps(info)))
            data.update(info['account'])
            for i, (price, estimated) in info['prices'].items():
                data['players'][str(i)].update(sell=price, estimated=estimated)
        choices = [(owner,'My team'), *db.execute('SELECT id,name FROM teams WHERE id != ? ORDER BY name,id',(owner,))]
    selected = entry or owner
    options = ''.join(f'<option value="{i}" {"selected" if i == selected else ""}>{html.escape(n)} · {i}</option>' for i,n in choices)
    controls = f'<form action="/team"><label>Saved teams <select name="entry" onchange="this.form.submit()">{options}</select></label><button>Open</button></form>'
    data['entry'] = selected
    encoded = json.dumps(data,separators=(',',':'),allow_nan=False).replace('<',r'\u003c')
    return source.replace(raw,encoded,1).replace(MARKER,controls)


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.headers.get('Host') != ADDRESS:
            return self.send_error(403)
        url = urlsplit(self.path)
        if url.path not in ('/', '/team'):
            return self.send_error(404)
        try:
            value = parse_qs(url.query).get('entry',[''])[0]
            entry = entry_id(value) if url.path == '/team' else None
            body = page(entry)
            status = 200
        except (ValueError, HTTPError, URLError, TimeoutError, KeyError, OSError) as exc:
            message = str(exc) if isinstance(exc,ValueError) else 'Could not load this squad. Check the entry number and try again.'
            body = f'<p>{html.escape(message)}</p><a href="/">Back to saved teams</a>'
            status = 400
        payload = body.encode()
        self.send_response(status)
        self.send_header('Content-Type','text/html; charset=utf-8')
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Length',str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


if __name__ == '__main__':
    ThreadingHTTPServer(('127.0.0.1', PORT), Handler).serve_forever()

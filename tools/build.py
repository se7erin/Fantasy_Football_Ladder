#!/usr/bin/env python3
"""Build the offline app (app/) from source/ and tools/. Python 3 standard library only.

    python3 tools/build.py            build app/ (replaces the previous build)
    python3 tools/build.py --check    build into a temporary folder and compare with app/ (exit 1 if different)

All paths are relative to this file, so it can be run from any working directory.
The output is deterministic: the same inputs always give byte-identical files.

What it does
  * copies the hand-written app (tools/web/), vendored d3 and fonts (tools/vendor/) into app/
  * reads the saved research data in source/data/, checks each file's shape ({"rows": [...], "meta": ...}),
    and writes app/data.js (one global, window.LADDER_DATA) with the rows only (meta holds script source
    code and is not needed by the app)
  * extracts the original explanatory wording (definitions, label rules, table notes) from
    source/page3 and source/page2, the rules comment block from source/scripts/all_players.py and the
    six box definitions from source/scripts/boxes.py (read with ast; nothing from source/ is executed)
  * builds the two original dashboards as a secondary, read-only view in app/classic/ by wrapping the
    untouched fragments with a small runtime (see wrap_classic below)
  * writes app/build-manifest.json: dataset row counts, sha256 of every input, snapshot facts, checks
"""
import ast
import hashlib
import html
import html.parser
import json
import re
import shutil
import sys
import tempfile
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
ROOT = TOOLS.parent
SOURCE = ROOT / 'source'
WEB = TOOLS / 'web'
VENDOR = TOOLS / 'vendor'
APP = ROOT / 'app'

# Dataset id -> file under source/. The ladder (page3) and the app share these ids.
LADDER = {
    'players': 'data/all/players.json', 'boxes': 'data/all/boxes.json', 'checklist': 'data/all/checklist.json',
    'gw': 'data/gw.json', 'ladder_test': 'data/all/ladder_test.json', 'record': 'data/all/record.json',
    'splits': 'data/all/splits.json', 'next_steps': 'data/all/next_steps.json', 'chance_check': 'data/all/chance_check.json',
}
SQUAD = {
    'myteam': 'data/myteam.json', 'mygw': 'data/mygw.json', 'follow': 'data/follow.json', 'template': 'data/template.json',
    'signals': 'data/signals.json', 'habits': 'data/habits.json', 'trend': 'data/trend.json',
}
# Used only by the original two-model dashboard (page2); page2 reads ids boxes/checklist/record from these files.
CLASSIC_P2_ONLY = {
    'p2_boxes': 'data/boxes.json', 'p2_checklist': 'data/checklist.json', 'p2_record': 'data/record.json',
    'groups': 'data/groups.json', 'groups_test': 'data/groups_test.json', 'boxes_test': 'data/boxes_test.json',
}
CLASSIC_MAPS = {   # page dataset id -> bundled dataset key
    'ladder': {k: k for k in LADDER},
    'squad': {'boxes': 'p2_boxes', 'checklist': 'p2_checklist', 'record': 'p2_record', 'groups': 'groups',
              'groups_test': 'groups_test', 'boxes_test': 'boxes_test', 'gw': 'gw', 'trend': 'trend', 'template': 'template',
              'signals': 'signals', 'habits': 'habits', 'follow': 'follow', 'mygw': 'mygw'},
}
LABELS = ['Must have', 'Buy', 'Trending', 'Watch', 'Hold', 'Sell', 'N']
PATH_LETTER = {'M': 'Must have', 'B': 'Buy', 'T': 'Trending', 'O': 'Watch', 'H': 'Hold', 'S': 'Sell', 'N': 'N'}


class BuildError(Exception):
    pass


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load_dataset(rel):
    p = SOURCE / rel
    try:
        d = json.loads(p.read_text(encoding='utf-8'), parse_constant=lambda c: (_ for _ in ()).throw(BuildError(f'{rel}: non-finite number {c}')))
    except json.JSONDecodeError as e:
        raise BuildError(f'{rel}: not valid JSON ({e})')
    if not isinstance(d, dict) or not isinstance(d.get('rows'), list):
        raise BuildError(f'{rel}: expected an object with a "rows" list, got {type(d).__name__} with keys {list(d)[:5] if isinstance(d, dict) else "-"}')
    bad = [i for i, r in enumerate(d['rows']) if not isinstance(r, dict)]
    if bad:
        raise BuildError(f'{rel}: rows {bad[:5]} are not objects')
    return d['rows'], d.get('meta') or []


def meta_notes(meta):
    """The prose provenance notes of a dataset (skips entries that hold script source code)."""
    return [{'label': m.get('label'), 'value': m.get('value')} for m in meta
            if isinstance(m, dict) and isinstance(m.get('value'), str) and not str(m.get('label', '')).endswith('.py')]


# ---------------------------------------------------------------- text from the original pages

class Paragraphs(html.parser.HTMLParser):
    """Collects the text of each <p> (and <summary>) with the id of the nearest preceding table/chart anchor."""
    ANCHORS = {'table', 'div', 'section', 'details', 'h2', 'h3'}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.items, self.anchor, self.stack, self.buf, self.pid = [], None, [], None, None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in self.ANCHORS and a.get('id'):
            self.anchor = a['id']
        if tag == 'p' and self.buf is None:
            self.buf, self.pid = [], a.get('id')
        self.stack.append(tag)

    def handle_endtag(self, tag):
        if tag == 'p' and self.buf is not None:
            text = re.sub(r'\s+', ' ', ''.join(self.buf)).strip()
            self.items.append({'anchor': self.anchor, 'id': self.pid, 'text': text})
            self.buf = self.pid = None
        if self.stack:
            self.stack.pop()

    def handle_data(self, data):
        if self.buf is not None:
            self.buf.append(data)


def page_text(rel):
    parser = Paragraphs()
    parser.feed((SOURCE / rel).read_text(encoding='utf-8'))
    by_id = {it['id']: it['text'] for it in parser.items if it['id']}
    notes = {}
    for it in parser.items:            # first plain paragraph after each anchor
        if it['anchor'] and not it['id'] and it['anchor'] not in notes:
            notes[it['anchor']] = it['text']
    return by_id, notes, parser.items


def rules_by_label(rules):
    pat = re.compile(r'(?:^|(?<=\. ))(Buy|Must have|Hold|Sell|N|Watch|Trending): (.+?)(?=\s(?:Buy|Must have|Hold|Sell|N|Watch|Trending): |\sA player ruled out|\sThese rules|$)')
    out = {m.group(1): m.group(2).strip() for m in pat.finditer(rules)}
    missing = [k for k in LABELS if k not in out]
    if missing:
        raise BuildError(f'page3 rules text: could not find the rule for {missing}')
    return out


def script_header_comment(rel):
    lines = []
    for line in (SOURCE / rel).read_text(encoding='utf-8').splitlines():
        if not line.startswith('#'):
            break
        lines.append(line[1:].rstrip()[1:] if line[1:2] == ' ' else line[1:].rstrip())
    return '\n'.join(lines)


def box_definitions():
    tree = ast.parse((SOURCE / 'scripts/boxes.py').read_text(encoding='utf-8'))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'BOX' for t in node.targets):
            return [{'box': n, 'needs': d[0].upper() + d[1:]} for n, d in ast.literal_eval(node.value)]
    raise BuildError('scripts/boxes.py: BOX list not found')


def collect_text(meta_by_id):
    p3_ids, p3_notes, _ = page_text('page3/index.html')
    p2_ids, p2_notes, p2_items = page_text('page2/index.html')
    for need in ('definitions', 'rules'):
        if need not in p3_ids and need != 'rules':
            raise BuildError(f'page3: paragraph #{need} not found')
    rules = p3_notes.get('rules')
    if not rules:
        raise BuildError('page3: rules paragraph not found')
    boxes_comment = script_header_comment('scripts/boxes.py')
    seasons = re.search(r'on the (\d{4}/\d{2}) and (\d{4}/\d{2}) seasons', (SOURCE / 'README.md').read_text(encoding='utf-8'))
    return {
        'past_seasons': [seasons.group(1), seasons.group(2)] if seasons else None,   # the two seasons the ladder was replayed on
        'definitions': p3_ids['definitions'],
        'rules': rules,
        'rule_by_label': rules_by_label(rules),
        'notes': {   # captions that sat under each table or chart on the original pages
            'players': p3_notes.get('gp'), 'boxes_chart': p3_notes.get('boxes'), 'games_chart': p3_notes.get('games'),
            'ladder_test': p3_notes.get('gt'), 'next_steps': p3_notes.get('ns'), 'chance_check': p3_notes.get('cc'),
            'splits': p3_notes.get('sp'), 'record': p3_notes.get('rc'),
            'signals': p2_notes.get('sg'), 'habits': p2_notes.get('hb'), 'template': p2_notes.get('tp'),
            'mygw': p2_notes.get('mygw'),
        },
        'proven_definition': p2_ids.get('definitions'),
        'boxes': box_definitions(),
        'boxes_intro': boxes_comment,
        'pipeline_rules': script_header_comment('scripts/all_players.py'),
        'provenance': {k: meta_notes(m) for k, m in sorted(meta_by_id.items()) if meta_notes(m)},
    }


# ---------------------------------------------------------------- checks on the data

def snapshot_facts(players):
    facts = {}
    for f in ('decision_gw', 'results_through', 'squads_gw', 'pulled'):
        vals = sorted({json.dumps(r.get(f)) for r in players})
        if len(vals) != 1:
            raise BuildError(f'players.json: field {f} is not the same on every row: {vals[:5]}')
        facts[f] = json.loads(vals[0])
    return facts


def data_checks(ds, facts):
    out = []

    def check(name, ok, detail=''):
        out.append({'check': name, 'ok': bool(ok), 'detail': detail})

    players = ds['players']
    pid = {r['id'] for r in players}
    counts = {k: sum(r['group'] == k for r in players) for k in LABELS}
    check('every player label is one of the seven ladder labels', sum(counts.values()) == len(players), json.dumps(counts))
    yours = {r['id'] for r in players if r.get('yours') == 'Yes'}
    team = {r['id'] for r in ds['myteam']}
    check('myteam ids equal the players marked yours', yours == team, f'{len(yours)} yours, {len(team)} in myteam')
    per = {}
    for r in ds['checklist']:
        per.setdefault(r['id'], []).append(r)
    check('checklist has six boxes for each player it covers', all(len(v) == 6 for v in per.values()) and set(per) <= pid, f'{len(per)} players')
    last = facts['results_through']
    ticks_ok, n = True, 0
    for r in ds['boxes']:
        if r['gw'] == last and r['id'] in per:
            n += 1
            a = set() if r['ticked'] == 'None' else {t.strip() for t in r['ticked'].split(',')}
            b = {c['box'] for c in per[r['id']] if c['ticked'] == 'Yes'}
            ticks_ok &= a == b
    check(f'boxes ticked after gameweek {last} match the checklist', ticks_ok and n > 0, f'{n} players compared')
    odd = []
    for r in players:
        path = (r.get('path') or '').split()
        if path and PATH_LETTER.get(path[-1]) != r['group']:
            odd.append(f"{r['player']} ({r['group']}, path {r['path']}, avail {r.get('avail') or '-'})")
    ruled_out = all(r.get('avail') in ('Out', '25%') for r in players if (r.get('path') or '').split() and PATH_LETTER.get(r['path'].split()[-1]) != r['group'])
    check('the last letter of path equals the label, except for players ruled out', ruled_out, '; '.join(odd[:8]) + (f' (+{len(odd) - 8})' if len(odd) > 8 else ''))
    trend_last = {}
    for r in ds['trend']:
        if r['gw'] == facts['squads_gw']:
            trend_last[r['id']] = r['proven']
    prov = {r['id']: r.get('proven_now') for r in players}
    diffs = [i for i, v in trend_last.items() if i in prov and prov[i] is not None and abs(prov[i] - v) > 0.11]
    check(f'trend.json at gameweek {facts["squads_gw"]} matches proven_now', not diffs, f'{len(trend_last)} compared, {len(diffs)} differ')
    gw_ids = {r['id'] for r in ds['gw']}
    check('every player has gameweek rows', pid <= gw_ids, f'{len(pid - gw_ids)} without')
    return out, counts


# ---------------------------------------------------------------- output

def js_data(name, obj):
    body = json.dumps(obj, ensure_ascii=False, separators=(',', ':'), sort_keys=False)
    return f'/* Generated by tools/build.py from source/. Do not edit. */\nwindow.{name} = {body};\n'


def copy_tree(src, dst):
    for p in sorted(src.rglob('*')):
        if p.is_file() and not p.name.startswith('.'):
            t = dst / p.relative_to(src)
            t.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(p, t)


CLASSIC_SHELL = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="dark light">
<title>{title} · original dashboard</title>
<link rel="icon" href="../icon.svg" type="image/svg+xml">
<link rel="stylesheet" href="classic.css">
<script src="../js/boot.js"></script>
<script src="../vendor/d3.min.js"></script>
<script src="../data.js"></script>
<script src="data-p2.js"></script>
<script>window.CLASSIC_MAP = {map};</script>
<script src="runtime.js"></script>
</head>
<body>
<header class="classic-bar">
  <a class="classic-back" href="../index.html#/ladder">&larr; The Ladder</a>
  <nav aria-label="Original dashboards"><a href="ladder.html"{a1}>Player ladder</a><a href="squad.html"{a2}>Two-model view</a></nav>
  <span class="classic-note">Original research dashboard, kept as it was · saved snapshot</span>
</header>
<main class="classic-main"><div id="dash-root">
<!-- ===== original fragment: source/{src} (unchanged) ===== -->
{fragment}
<!-- ===== end of original fragment ===== -->
</div></main>
</body>
</html>
"""


def wrap_classic(name, src, title, out_dir):
    """Wraps an untouched page fragment. The fragment's markup, styles and script are inserted verbatim;
    the shell only adds the host CSS variables (classic.css), d3, the data and the dash runtime before it."""
    fragment = (SOURCE / src).read_text(encoding='utf-8').rstrip('\n')
    page = CLASSIC_SHELL.format(title=html.escape(title), map=json.dumps(CLASSIC_MAPS[name], sort_keys=True), src=src,
                                fragment=fragment, a1=' aria-current="page"' if name == 'ladder' else '',
                                a2=' aria-current="page"' if name == 'squad' else '')
    if fragment not in page:
        raise BuildError(f'{src}: fragment not embedded verbatim')
    (out_dir / f'{name}.html').write_text(page, encoding='utf-8')


def build(out):
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    inputs, meta_by_id, ds, rows_count = {}, {}, {}, {}
    for key, rel in {**LADDER, **SQUAD, **CLASSIC_P2_ONLY}.items():
        rows, meta = load_dataset(rel)
        ds[key] = rows
        meta_by_id[key] = meta
        rows_count[key] = len(rows)
        inputs[f'source/{rel}'] = sha256(SOURCE / rel)
    for rel in ('page3/index.html', 'page2/index.html', 'scripts/all_players.py', 'scripts/boxes.py', 'README.md'):
        inputs[f'source/{rel}'] = sha256(SOURCE / rel)
    inputs['icon.svg'] = sha256(ROOT / 'icon.svg')
    facts = snapshot_facts(ds['players'])
    checks, counts = data_checks(ds, facts)
    text = collect_text(meta_by_id)

    replayed = sorted(r['gw'] for r in ds['record'] if r.get('kind') == 'Replayed')
    snapshot = dict(facts, source='saved', fetched_at=None, label_counts=counts, players=len(ds['players']),
                    study_gws=[replayed[0], replayed[-1]] if replayed else None,
                    season_gws=[min(r['gw'] for r in ds['mygw']), max(r['gw'] for r in ds['mygw'])])
    app_ds = {k: ds[k] for k in list(LADDER) + list(SQUAD)}
    (out / 'data.js').write_text(js_data('LADDER_DATA', {'snapshot': snapshot, 'text': text, 'datasets': app_ds}), encoding='utf-8')

    copy_tree(WEB, out)
    shutil.copyfile(ROOT / 'icon.svg', out / 'icon.svg')
    copy_tree(VENDOR / 'fonts', out / 'fonts')
    (out / 'vendor').mkdir(exist_ok=True)
    shutil.copyfile(VENDOR / 'd3.min.js', out / 'vendor' / 'd3.min.js')
    shutil.copyfile(VENDOR / 'd3.LICENSE.txt', out / 'vendor' / 'd3.LICENSE.txt')
    data_version = hashlib.sha256((out / 'data.js').read_bytes()).hexdigest()[:12]
    index = out / 'index.html'
    index.write_text(index.read_text(encoding='utf-8').replace('{{DATA_VERSION}}', data_version), encoding='utf-8')

    classic = out / 'classic'
    classic.mkdir(exist_ok=True)
    (classic / 'data-p2.js').write_text(js_data('LADDER_CLASSIC_P2', {k: ds[k] for k in CLASSIC_P2_ONLY}), encoding='utf-8')
    wrap_classic('ladder', 'page3/index.html', 'FPL player ladder', classic)
    wrap_classic('squad', 'page2/index.html', 'FPL: trending, buy, hold or sell', classic)

    files = {str(p.relative_to(out)): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(out.rglob('*')) if p.is_file()}
    manifest = {
        'built_by': 'tools/build.py', 'snapshot': snapshot, 'datasets': {k: {'rows': rows_count[k], 'file': f'source/{rel}'} for k, rel in {**LADDER, **SQUAD, **CLASSIC_P2_ONLY}.items()},
        'inputs_sha256': inputs, 'checks': checks, 'data_version': data_version, 'files_sha256': files,
    }
    (out / 'build-manifest.json').write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    return manifest


def main(argv):
    check_only = '--check' in argv
    tmp = Path(tempfile.mkdtemp(prefix='ladder-build-'))
    try:
        manifest = build(tmp / 'app')
        for c in manifest['checks']:
            print(('  ok    ' if c['ok'] else '  WARN  ') + c['check'] + (f"  [{c['detail']}]" if c['detail'] else ''))
        if check_only:
            a = {str(p.relative_to(tmp / 'app')): p.read_bytes() for p in (tmp / 'app').rglob('*') if p.is_file()}
            b = {str(p.relative_to(APP)): p.read_bytes() for p in APP.rglob('*') if p.is_file()} if APP.exists() else {}
            diff = sorted(k for k in set(a) | set(b) if a.get(k) != b.get(k))
            print('app/ is up to date' if not diff else 'app/ differs from a fresh build: ' + ', '.join(diff[:20]))
            return 1 if diff else 0
        if APP.exists() and not (APP / 'build-manifest.json').exists() and any(APP.iterdir()):
            raise BuildError(f'{APP} exists but was not made by this tool (no build-manifest.json); not replacing it')
        if APP.exists():
            shutil.rmtree(APP)
        shutil.move(str(tmp / 'app'), str(APP))
        s = manifest['snapshot']
        print(f"built app/: {len(manifest['files_sha256'])} files; labels for GW{s['decision_gw']}, results through GW{s['results_through']}, pulled {s['pulled']}")
        return 0
    except BuildError as e:
        print('build failed:', e, file=sys.stderr)
        return 2
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))

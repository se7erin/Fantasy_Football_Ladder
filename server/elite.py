"""The elite panel in the app: what the top 0.1% of FPL managers hold, buy and drop.

Source: the panel collector on the always-on machine (collector/panel.py) writes data/panel/agg/elite.json: per
gameweek and tier, counts with their denominators (no entry ids, no names).  sync() copies it here over ssh (fixed
options, 20 s timeouts, atomic replace; when the machine is unreachable the last copy stays and its age is reported)
together with the collector's status text.  compute() turns it into:
  * on every players row: elite = {tier: {own, own_prev, change, change_basis, start, capt, in, out, weeks_core,
    first_core_gw, peak_own}} (percent of the tier's squads; change in percentage points), elite_label and elite_reason
    (OBSERVED, as of the latest gameweek with 95%+ of the panel's squads: one deadline old), elite_watch (PREDICTED before
    the deadline: the phase-1 precursor);
  * datasets.elite_history: the same per gameweek;  elite_meta;  elite_squad_template.
Squads are public only after each deadline, so the observed labels always describe the last deadline.
"""
import datetime as dt
import functools
import json
import os
import re
import shlex
import subprocess
import tempfile
import threading

import config
import v5 as V5

HUB_DEFAULTS = {'host': 'collector@example.invalid', 'identity': '/home/example/.ssh/id_ed25519_fpl',
                'known_hosts': '/home/example/.ssh/known_hosts', 'remote_dir': 'Workspace/Projects/fpl-market-collector',
                'enabled': False}
REMOTE_AGG = 'data/panel/agg/elite.json'
SYNC_TIMEOUT = 20                         # seconds per ssh/scp call
UNREACHABLE = re.compile(r'timed out|No route to host|Could not resolve|Connection refused|Network is unreachable|'
                         r'Host key verification failed|Permission denied|Connection closed|Connection reset', re.I)
REFERENCE_SHA256 = {'elite_phase1_definitions.json': '71cac84d16e8918d0d301da21046737b27eb6599443ef1ed12bcc094e1c041fd',
                    'elite_phase1.json': '96d462a817081199f6c47a08eb4069719dc9048a973c2c95c9c31562b155d7f4'}
# One block, with its source.  provisional: derived on this season's small phase-1 panels (200 / 500 managers).
THRESHOLDS = {
    'core_min': 0.30,                     # Core: owned by 30%+ of the tier's squads (phase 1: 93% still 30%+ a week later)
    'rise_min': 0.05,                     # Rising / Dropping: ownership up / down 5+ percentage points at the last deadline
    'drop_min': 0.05,
    'crossings': [5, 10, 20, 30],         # ... or crossing one of these ownership levels (percent) at the last deadline
    'min_coverage': 0.95,                 # labels only from gameweeks with 95%+ of the panel's squads
    'free_hit_week': 0.05,                # 5%+ of the tier on a Free Hit: change measured on moves without chips
    'watch_buy_share': 0.5,               # R1a: transfers in during the last window >= 0.5% of all managers
    'watch_form': 5.0,                    # R6: FPL form at the coming deadline >= 5.0
    'watch_max_own': 40.0,                # rises were studied from under 40% elite ownership
    'drop_net_owners': -5.0,              # D1 (weak): net transfers in the last window <= -5% of owners
    'drop_min_own': 10.0,                 # drops were studied from 10%+ elite ownership (x + 5 points)
    'owner_floor': 0.1,                   # % of managers: floor of the "owners" base (phase 1 OWNER_FLOOR)
    'provisional': True,
    'source': ('research/elite_phase1 (2026-27, GW3-12; fixed top-200 and rank-100k-1M panels): Core = 30%+ (D_labels, '
               'B3 persistence), rise/drop = 5 points (thresholds_points.primary); elite_watch = precursor "R1a and R6", '
               'drop signal D1, both from research/outputs/elite_phase1_definitions.json'),
}
DEFAULT_TIER = 'all'
TIER_ORDER = ('all', 'top1000', 'top100', 'proven_top1k_x1', 'proven_top10k_x2', 'proven_top100k_x3', 'top1000_prev',
              'top100_prev')
COLS = ('hold', 'start', 'capt', 'in', 'out', 'in_x', 'out_x')
POSITIONS = (('GKP', 2), ('DEF', 5), ('MID', 5), ('FWD', 3))
_SYNC_LOCK = threading.Lock()             # one copy at a time (launch sync and a refresh may overlap)


def _utcnow():
    return dt.datetime.now(dt.timezone.utc)


def _iso(t):
    return t.astimezone(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def _parse(s):
    if not isinstance(s, str):
        return None
    try:
        t = dt.datetime.fromisoformat(s.replace('Z', '+00:00'))
    except ValueError:
        return None
    return t if t.tzinfo else t.replace(tzinfo=dt.timezone.utc)


# ------------------------------------------------------------------ configuration
def hub_config(cfg):
    h = dict(HUB_DEFAULTS)
    user = (cfg or {}).get('hub')
    if isinstance(user, dict):
        for k, v in user.items():
            if k == 'enabled' and isinstance(v, bool):
                h[k] = v
            elif k in HUB_DEFAULTS and k != 'enabled' and isinstance(v, str) and v:
                h[k] = v
    return h


def thresholds(cfg=None):
    """THRESHOLDS, with numeric overrides from var/config.json "elite" (listed in 'overridden')."""
    t = dict(THRESHOLDS)
    user = (cfg or {}).get('elite')
    changed = []
    if isinstance(user, dict):
        for k, v in user.items():
            if k in t and isinstance(t[k], (int, float)) and not isinstance(t[k], bool) and isinstance(v, (int, float)) \
                    and not isinstance(v, bool) and float(v) != t[k]:
                t[k] = float(v)
                changed.append(k)
    t['overridden'] = sorted(changed)
    return t


# ------------------------------------------------------------------ files and the sync
def elite_dir(vdir, season):
    return os.path.join(config.paths(vdir, season)['season_dir'], 'elite')


def _ssh_options(hub):
    return ['-F', '/dev/null', '-i', hub['identity'], '-o', 'IdentitiesOnly=yes', '-o', 'BatchMode=yes',
            '-o', 'StrictHostKeyChecking=yes', '-o', f'UserKnownHostsFile={hub["known_hosts"]}', '-o', 'ConnectTimeout=8']


def scp_command(hub, dest):
    return ['scp', *_ssh_options(hub), f'{hub["host"]}:{hub["remote_dir"]}/{REMOTE_AGG}', dest]


def status_command(hub):
    remote = f'cd {shlex.quote(hub["remote_dir"])} && python3 panel.py status'
    return ['ssh', *_ssh_options(hub), hub['host'], remote]


def _text(b):
    return b.decode('utf-8', 'replace') if isinstance(b, bytes) else str(b or '')


def _short(err):
    return ' '.join(_text(err).split())[:300]


def valid_aggregate(d):
    return (isinstance(d, dict) and isinstance(d.get('gameweeks'), dict) and isinstance(d.get('panel'), dict)
            and isinstance(d.get('tiers'), dict) and isinstance(d['panel'].get('size'), int))


def _write_text_atomic(path, text):
    fd, tmp = tempfile.mkstemp(prefix='.tmp-', dir=os.path.dirname(path))
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as fh:
            fh.write(text)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def sync(cfg, vdir, season, run=subprocess.run, now=_utcnow):
    """Copy elite.json and the collector's status text from the always-on machine (read only there).  Never raises;
    returns (and stores in sync.json) what happened.  A failed copy leaves the last good one in place."""
    with _SYNC_LOCK:
        try:
            return _sync(cfg, vdir, season, run, now)
        except Exception as ex:                          # a full disk or the like: report, never raise
            return {'enabled': True, 'error': f'sync failed: {type(ex).__name__}: {ex}'}


def _sync(cfg, vdir, season, run, now):
    hub = hub_config(cfg)
    d = elite_dir(vdir, season)
    os.makedirs(d, exist_ok=True)
    rec_path = os.path.join(d, 'sync.json')
    rec = _read_json(rec_path) or {}
    rec['source'] = f'{hub["host"]}:{hub["remote_dir"]}/{REMOTE_AGG}'
    if not hub['enabled']:
        rec.update(enabled=False)
        config.write_json_atomic(rec_path, rec, indent=1)
        return rec
    rec.update(enabled=True, last_attempt_utc=_iso(now()))
    reachable = True
    fd, tmp = tempfile.mkstemp(prefix='.tmp-elite-', dir=d)
    os.close(fd)
    try:
        try:
            r = run(scp_command(hub, tmp), capture_output=True, timeout=SYNC_TIMEOUT)
            if r.returncode == 0:
                ok, err = True, None
            elif 'No such file' in _text(r.stderr):
                ok, err = False, 'the collector has not written elite.json yet'
            else:
                ok, err = False, f'scp exit {r.returncode}: {_short(r.stderr)}'
                reachable = not UNREACHABLE.search(_text(r.stderr))
        except subprocess.TimeoutExpired:
            ok, err, reachable = False, f'scp: no answer within {SYNC_TIMEOUT} s', False
        except OSError as e:
            ok, err, reachable = False, f'scp could not run: {e}', False
        if ok:
            try:
                with open(tmp, encoding='utf-8') as fh:
                    data = json.load(fh)
            except (OSError, ValueError):
                data = None
            if valid_aggregate(data):
                os.replace(tmp, os.path.join(d, 'elite.json'))
                rec.update(last_success_utc=rec['last_attempt_utc'], generated_utc=data.get('generated_utc'),
                           bytes=os.path.getsize(os.path.join(d, 'elite.json')))
            else:
                err = 'the copied elite.json is not a panel aggregate; the last copy is kept'
        rec['error'] = err
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    if not reachable:
        rec['status_error'] = 'not asked: the machine did not answer'
    else:
        try:
            r = run(status_command(hub), capture_output=True, timeout=SYNC_TIMEOUT)
            if r.returncode == 0:
                _write_text_atomic(os.path.join(d, 'status.txt'), _text(r.stdout))
                rec.update(status_utc=rec['last_attempt_utc'], status_error=None)
            else:
                rec['status_error'] = f'ssh exit {r.returncode}: {_short(r.stderr)}'
        except subprocess.TimeoutExpired:
            rec['status_error'] = f'ssh: no answer within {SYNC_TIMEOUT} s'
        except OSError as e:
            rec['status_error'] = f'ssh could not run: {e}'
    config.write_json_atomic(rec_path, rec, indent=1)
    return rec


def _read_json(path):
    try:
        with open(path, encoding='utf-8') as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def load_local(vdir, season, cfg=None):
    """What compute() needs from disk: the aggregate (or None), the sync record, the collector's status text and the
    thresholds in force."""
    d = elite_dir(vdir, season)
    agg = _read_json(os.path.join(d, 'elite.json'))
    try:
        with open(os.path.join(d, 'status.txt'), encoding='utf-8') as fh:
            status = fh.read()
    except OSError:
        status = None
    return {'aggregate': agg if valid_aggregate(agg) else None, 'sync': _read_json(os.path.join(d, 'sync.json')) or {},
            'status_text': status, 'thresholds': thresholds(cfg)}


def parse_status(text):
    """The collector's status lines that matter here (its first line, with the remote path, is left out)."""
    if not text:
        return None
    out = {}
    for line in text.splitlines():
        m = re.match(r'^(panel|histories|picks|requests|lock|last_\w+_utc): (.*)$', line.strip())
        if m:
            out[m.group(1)] = m.group(2)
    out['running'] = 'lock' in out
    m = re.match(r'(\d+) of (\d+)', out.get('histories', ''))
    out['histories_progress'] = ({'done': int(m.group(1)), 'total': int(m.group(2)),
                                  'complete': 'complete' in out['histories']} if m else None)
    picks = []
    for part in out.get('picks', '').split(', '):
        m = re.match(r'GW(\d+) complete$', part.strip())
        if m:
            picks.append({'gw': int(m.group(1)), 'complete': True, 'done': None, 'total': None})
            continue
        m = re.match(r'GW(\d+) (\d+)/(\d+)$', part.strip())
        if m:
            picks.append({'gw': int(m.group(1)), 'complete': False, 'done': int(m.group(2)), 'total': int(m.group(3))})
    out['picks_by_gw'] = picks
    return out


# ------------------------------------------------------------------ the research
def _ref(name):
    with open(os.path.join(config.REFERENCE_DIR, name), encoding='utf-8') as fh:
        return json.load(fh)


@functools.lru_cache(maxsize=1)
def _evidence_json():
    return json.dumps(_evidence())


def evidence():
    """The phase-1 figures behind the labels and the watch signal (research/outputs/tables/elite_phase1.json)."""
    return json.loads(_evidence_json())


def _evidence():
    try:
        d = _ref('elite_phase1.json')
        defs = _ref('elite_phase1_definitions.json')
    except (OSError, ValueError):
        return None
    names = {'T200': 'top 200', 'R500': 'ranked 100k-1M', 'PROVEN_TREND': 'proven-manager trend panel'}

    def row(panel, kind, name):
        r = next((x for x in d['E'][panel][kind]['precursors']['table'] if x['precursor'] == name), None)
        if not r:
            return None
        return {'panel': names[panel], 'panel_definition': defs['panels'][panel],
                'role': 'check only' if panel == 'PROVEN_TREND' else 'primary',
                'events': r['events'], 'flagged_events': r['fired_events'],
                'hit_rate': round(r['hit_rate'], 3), 'false_alarm_rate': round(r['false_alarm_rate'], 3),
                'precision': round(r['precision'], 3), 'base_rate': round(d['E'][panel][kind]['precursors']['base_rate'], 4),
                'lift': round(r['lift'], 1), 'source': f'elite_phase1.json E.{panel}.{kind}: precursor "{name}"'}
    rise = [x for x in (row(p, 'rise_x5', 'R1a and R6') for p in ('T200', 'R500', 'PROVEN_TREND')) if x]
    drop = [x for x in (row(p, 'drop_x5', 'D1_crowd_selling') for p in ('T200', 'R500', 'PROVEN_TREND')) if x]
    pers = {p: {f"{x['level']}%+, {x['weeks_ahead']} week{'s' if x['weeks_ahead'] > 1 else ''} later": round(x['stay_rate'], 3)
                for x in d['B3'][p]['persistence']} for p in ('T200', 'R500')}
    punt = {p: {f"3-10% -> 30%+ within {x['weeks_ahead']} week{'s' if x['weeks_ahead'] > 1 else ''}": round(x['rate'], 3)
                for x in d['B3'][p]['punt_to_core']} for p in ('T200', 'R500')}

    def figures(x, what):
        return (f"{x['panel']}{' (a check only)' if x['role'] != 'primary' else ''}: it preceded {x['flagged_events']} of "
                f"{x['events']} {what} (hit rate {100 * x['hit_rate']:.0f}%), fired for {100 * x['false_alarm_rate']:.1f}% "
                f"of the player-weeks without one (false alarms), and {100 * x['precision']:.1f}% of its flags were followed "
                f"by one (precision; base rate {100 * x['base_rate']:.2f}%)")
    watch_rule = ('crowd bought 0.5%+ of all managers in the last transfer window AND FPL form 5.0+ (phase-1 precursor '
                  'pair "R1a and R6"), for players under 40% elite ownership')
    summary = ('The flag is the phase-1 precursor pair "R1a and R6" (crowd bought 0.5%+ of all managers in the last '
               'transfer window and FPL form 5.0+), measured against elite rises of 5+ points at the next deadline. '
               + '; '.join(figures(x, 'rises') for x in rise) + '.') if rise else None
    combined = {p: d['B4'][p]['next week']['adds']['Combined model']['hits_per_week'] for p in ('T200', 'R500')}
    not_this = ('The research\'s "about 2-3 of 10 added within a week" (label "Watch" in D_labels; '
                f"{combined['T200']:.1f} of 10 on the top-200 panel, {combined['R500']:.1f} of 10 on the wider one) "
                "is its combined model's weekly top 10 (B4), which the app does not compute; the flag above is a different, "
                'simpler rule, and these figures are not its figures.')
    return {'implements': 'R1a and R6', 'watch_rule': watch_rule,
            'watch_rule_parts': {k: defs['precursors_rise'][k] for k in ('R1a_crowd_buying', 'R6_form_high')},
            'watch_event': defs['rise_event'], 'watch': rise, 'watch_summary': summary, 'not_this_rule': not_this,
            'drop_implements': 'D1_crowd_selling',
            'drop_rule': 'net transfers in the last window of -5% of owners or worse (phase-1 D1), a weak signal',
            'drop_event': defs['drop_event'], 'drop': drop,
            'drop_summary': ('A weak signal: heavy crowd selling (phase-1 D1) measured against elite drops of 5+ points. '
                             + '; '.join(figures(x, 'drops') for x in drop) + '.'
                             + (' Lift below 1 on the primary panels: no better than chance.'
                                if all(x['lift'] < 1 for x in drop if x['role'] == 'primary') else '')) if drop else None,
            'core_persistence': pers, 'punt_to_core': punt,
            'source': ('research/outputs/tables/elite_phase1.json and elite_phase1_definitions.json (exploratory, 2026-27 '
                       'GW3-12, small panels selected with hindsight)')}


# ------------------------------------------------------------------ the numbers per gameweek
def _pct(n, d):
    return round(100.0 * n / d, 1) if d else None


def coverage(agg, g):
    c = (agg.get('panel', {}).get('coverage') or {}).get(str(g)) or {}
    size = agg['panel'].get('size') or 0
    have = size - (c.get('missing') or 0) if size else 0
    return round(have / size, 4) if size else 0.0


def group_name(panel):
    """'the top 0.1% (11,403 managers)' from the panel's cutoff rank and the number of managers at selection."""
    size, cut, tot = panel.get('size') or 0, panel.get('cutoff'), panel.get('total_players_at_selection')
    if isinstance(cut, int) and isinstance(tot, int) and tot > 0 and 100 * cut / tot >= 0.01:
        return f'the top {100 * cut / tot:.2g}% ({size:,} managers)'
    return f'the top {size:,} managers'


def visible(s):
    """Anything that does not round to 0.0% (a tier or a row of the history is left out otherwise)."""
    return bool(s) and any((s.get(k) or 0) > 0 for k in ('own', 'own_prev', 'in', 'out'))


class Series:
    """Per tier and element: the counts of each gameweek (from the aggregate) and the shares derived from them."""

    def __init__(self, agg, th):
        self.agg, self.th = agg, th
        self.gws = sorted(int(g) for g in agg['gameweeks'])
        self.cov = {g: coverage(agg, g) for g in self.gws}
        self.ok = [g for g in self.gws if self.cov[g] >= th['min_coverage']]
        self._ok = set(self.ok)
        self._own = {}

    def tier(self, g, t):
        return (self.agg['gameweeks'].get(str(g)) or {}).get(t)

    def counts(self, g, t, el):
        tt = self.tier(g, t)
        if not tt:
            return None
        v = tt['el'].get(str(el))
        return dict(zip(COLS, v)) if v else dict.fromkeys(COLS, 0)

    def own(self, g, t, el):
        k = (g, t, el)
        if k not in self._own:
            tt = self.tier(g, t)
            v = tt['el'].get(str(el)) if tt else None
            self._own[k] = _pct(v[0] if v else 0, tt['squads']) if tt and tt.get('squads') else None
        return self._own[k]

    def fh_share(self, g, t):
        tt = self.tier(g, t)
        return ((tt.get('chips') or {}).get('freehit', 0) / tt['squads']) if tt and tt.get('squads') else 0.0

    def stats(self, g, t, el):
        """{own, own_prev, change, change_basis, start, capt, in, out, weeks_core, first_core_gw, peak_own} as of g."""
        tt = self.tier(g, t)
        if not tt or not tt.get('squads'):
            return None
        c = self.counts(g, t, el)
        own = _pct(c['hold'], tt['squads'])
        prev = self.tier(g - 1, t)
        prev_ok = g in self._ok and (g - 1) in self._ok and prev is not None and prev.get('squads')
        own_prev = self.own(g - 1, t, el) if prev_ok else None
        basis = change = None
        if own_prev is not None:
            if max(self.fh_share(g, t), self.fh_share(g - 1, t)) >= self.th['free_hit_week'] and tt.get('compared_x'):
                change, basis = round(100.0 * (c['in_x'] - c['out_x']) / tt['compared_x'], 1), 'moves without chips'
            else:
                change, basis = round(own - own_prev, 1), 'ownership'
        core = 100 * self.th['core_min']
        run, first, peak = 0, None, own
        for h in self.ok:
            if h > g:
                break
            o = self.own(h, t, el)
            if o is None:
                continue
            peak = max(peak, o)
            if first is None and o >= core:
                first = h
        h = g
        while h in self._ok:
            o = self.own(h, t, el)
            if o is None or o < core:
                break
            run += 1
            h -= 1
        moves = bool(prev_ok)               # moves compare with g-1 squads: only when both gameweeks are complete
        return {'own': own, 'own_prev': own_prev, 'change': change, 'change_basis': basis,
                'start': _pct(c['start'], tt['squads']), 'capt': _pct(c['capt'], tt['squads']),
                'in': _pct(c['in_x'], tt['compared_x']) if moves else None,
                'out': _pct(c['out_x'], tt['compared_x']) if moves else None,
                'weeks_core': run, 'first_core_gw': first, 'peak_own': peak}


def label(s, th):
    """elite_label from the default tier's stats (observed, one deadline old)."""
    if not s or s['own'] is None:
        return None
    core = 100 * th['core_min']
    own, prev, ch = s['own'], s['own_prev'], s['change']
    crossed = prev is not None and any(prev < x <= own for x in th['crossings'])
    if ch is not None and ch <= -100 * th['drop_min']:
        return 'Core, falling' if own >= core else 'Dropping'
    if (own < core or (prev is not None and prev < core)) and ch is not None and (ch >= 100 * th['rise_min'] or crossed):
        return 'Rising'
    if own >= core:
        return 'Core'
    return None


def _points(v):
    """'1 point', '7 points' (half up: 0.5 -> 1, 1.5 -> 2)."""
    n = int(abs(v) + 0.5)
    return f"{n} point{'' if n == 1 else 's'}"


def reason(lab, s, g, who, th=THRESHOLDS):
    """One plain sentence: ownership at the deadline, the change, how long he has been core, that week's moves."""
    if not s or s['own'] is None:
        return None
    text = f"Owned by {s['own']:.0f}% of {who} at the GW{g} deadline"
    prev, d = s['own_prev'], s['change']
    if d is not None and prev is not None:
        text += (f', up {_points(d)} since GW{g - 1}' if d >= 0.5 else f', down {_points(d)} since GW{g - 1}' if d <= -0.5
                 else f', unchanged since GW{g - 1}')
        if s['change_basis'] == 'moves without chips':
            text += ' (managers without a chip; a Free Hit week)'
        crossed = [x for x in th['crossings'] if prev < x <= s['own']]
        if lab == 'Rising' and crossed and d < 100 * th['rise_min']:
            text += f', past {crossed[-1]}%'
    if s['weeks_core']:
        text += f"; core for {s['weeks_core']} gameweek{'s' if s['weeks_core'] != 1 else ''}"
    elif s['peak_own'] is not None and s['peak_own'] >= s['own'] + 5:
        text += f"; down from a peak of {s['peak_own']:.0f}%"
    bought = s['in'] if s['in'] is not None and s['in'] >= 0.5 else None
    sold = s['out'] if s['out'] is not None and s['out'] >= 0.5 else None
    if bought and sold:
        text += f'; {bought:.0f}% bought him and {sold:.0f}% sold him that week'
    elif bought:
        text += f'; {bought:.0f}% bought him that week'
    elif sold:
        text += f'; {sold:.0f}% sold him that week'
    return text + '.'


# ------------------------------------------------------------------ the watch signal (before the deadline)
def _round_rows(hl):
    """{round: first match by kickoff} of a player's history, duplicates (same fixture) dropped."""
    seen, out = set(), {}
    for m in sorted(hl or [], key=lambda m: (m.get('round') or 0, m.get('kickoff_time') or '')):
        if m.get('fixture') in seen:
            continue
        seen.add(m.get('fixture'))
        out.setdefault(m.get('round'), m)
    return out


def watch_window(gs):
    """The transfer window the signal reads: the one that closed at the last deadline (its history row), known before
    the coming deadline (phase 1: 'decision row g-1, i.e. known before deadline g; FPL form at deadline g')."""
    return gs.get('squads_gw') or gs.get('results_through')


def watch(b, hist, gs, own_now, th, who='the top 0.1%'):
    """{element: elite_watch}: the phase-1 precursor of an elite buy (R1a and R6) and the weak drop signal (D1).
    own_now = {element: elite ownership (percent) at the latest complete gameweek}, absent = 0; None (no complete
    gameweek yet) or a finished season gives {}: the signal is defined for players under 40% elite ownership."""
    last = watch_window(gs)
    if own_now is None or not gs.get('decision_gw') or not isinstance(last, int):
        return {}
    denom = V5.own_denom(gs.get('season'), b)
    floor = th['owner_floor'] / 100 * denom
    total = b.get('total_players') or denom
    out = {}
    for e in b['elements']:
        i = e['id']
        rr = _round_rows(hist.get(i))
        m, p = rr.get(last), rr.get(last - 1)
        try:
            form = float(e.get('form'))
        except (TypeError, ValueError):
            form = None
        buy = round(100.0 * m['transfers_in'] / denom, 3) if m and isinstance(m.get('transfers_in'), int) else None
        net = None
        if m and p and isinstance(m.get('transfers_balance'), int) and isinstance(p.get('selected'), int):
            net = round(100.0 * m['transfers_balance'] / max(p['selected'], floor), 1)
        own = own_now.get(i, 0.0)
        eligible = own < th['watch_max_own']
        both = buy is not None and form is not None and buy >= th['watch_buy_share'] and form >= th['watch_form']
        flag = both and eligible
        drop = bool(net is not None and net <= th['drop_net_owners'] and own >= th['drop_min_own'])
        if flag:
            note = (f'{buy:.1f}% of all managers bought him in the last window and his FPL form is {form:.1f}: the phase-1 '
                    'precursor of an elite buy (an early hint, often wrong)')
        elif both:
            note = (f'Crowd buying ({buy:.1f}% of all managers) and form {form:.1f}, but {own:.0f}% of {who} already own him '
                    f'(the signal was studied under {th["watch_max_own"]:.0f}%)')
        else:
            note = None
        live_in, live_out = e.get('transfers_in_event'), e.get('transfers_out_event')
        out[i] = {'flag': flag, 'crowd_buy_share': buy, 'form': form, 'eligible': eligible, 'note': note,
                  'drop_flag': drop, 'drop_weak': True, 'crowd_net_owners': net,
                  'drop_note': (f'Net selling of {-net:.0f}% of his owners in the last window while {own:.0f}% of {who} hold '
                                'him: a weak signal (drops were hard to foresee)') if drop else None,
                  'live_buy_share': round(100.0 * live_in / total, 3) if isinstance(live_in, int) and total else None,
                  'live_sell_share': round(100.0 * live_out / total, 3) if isinstance(live_out, int) and total else None,
                  'price_change_event': (e['cost_change_event'] / 10) if isinstance(e.get('cost_change_event'), int) else None}
    return out


# ------------------------------------------------------------------ everything for the result
def compute(elite_in, b, hist, gs, rows, now=_utcnow):
    """Adds elite, elite_label, elite_reason and elite_watch to the players rows; returns {'history': rows of
    datasets.elite_history, 'meta': elite_meta, 'template': elite_squad_template}."""
    elite_in = elite_in or {}
    th = elite_in.get('thresholds') or thresholds()
    agg = elite_in.get('aggregate')
    els = {e['id']: e for e in b['elements']}
    pos = {t['id']: t['singular_name_short'] for t in b.get('element_types') or []}
    teams = {t['id']: t['short_name'] for t in b.get('teams') or []}
    meta = {'available': False, 'default_tier': DEFAULT_TIER, 'thresholds': th,
            'sync': _sync_meta(elite_in.get('sync') or {}, now), 'hub_status': parse_status(elite_in.get('status_text')),
            'watch_evidence': evidence(),
            'squads_note': 'Squads are public only after each deadline: the observed labels describe the last deadline.'}
    S = Series(agg, th) if agg else None
    latest = max(S.ok) if S and S.ok else None
    if latest is None:
        for r in rows:
            r.update(elite=None, elite_label=None, elite_reason=None, elite_watch=None)
        if not agg:
            meta['note'] = 'No panel aggregate yet (elite.json has not been copied from the collector).'
            return {'history': [], 'meta': meta, 'template': None}
    panel = agg['panel']
    size = panel.get('size') or 0
    who = group_name(panel)
    newest = max(S.gws) if S.gws else None
    present = set()
    if latest is not None:
        for g in (latest, latest - 1):
            tt = S.tier(g, DEFAULT_TIER)
            if tt:
                present |= {int(k) for k in tt['el']}
        own_now = {i: S.own(latest, DEFAULT_TIER, i) for i in present}
        w = watch(b, hist, gs, own_now, th, who.split(' (')[0])
        tiers_here = [t for t in TIER_ORDER if S.tier(latest, t) and S.tier(latest, t).get('squads')]
        for r in rows:
            i = r['id']
            el = {t: S.stats(latest, t, i) for t in tiers_here} if i in present else {}
            if not any(visible(s) for s in el.values()):
                r.update(elite=None, elite_label=None, elite_reason=None, elite_watch=w.get(i))
                continue
            s = el.get(DEFAULT_TIER)
            lab = label(s, th)
            r.update(elite=el, elite_label=lab, elite_reason=reason(lab, s, latest, who, th), elite_watch=w.get(i))
    hist_rows = []
    for g in S.gws:
        tt = S.tier(g, DEFAULT_TIER)
        if not tt or not tt.get('squads'):
            continue
        ok = g in S.ok
        pt = S.tier(g - 1, DEFAULT_TIER)
        ids = {int(k) for k in tt['el']} | ({int(k) for k in pt['el']} if pt else set())
        for i in sorted(ids):
            el = {}
            for t in TIER_ORDER:
                tg, tp = S.tier(g, t), S.tier(g - 1, t)
                if tg and tg.get('squads') and (str(i) in tg['el'] or (tp and str(i) in tp['el'])):
                    s = S.stats(g, t, i)
                    if visible(s):
                        el[t] = s
            if not el:
                continue
            e = els.get(i)
            s = el.get(DEFAULT_TIER)
            lab = label(s, th) if ok else None
            hist_rows.append({'id': i, 'player': e['web_name'] if e else None, 'team': teams.get(e['team']) if e else None,
                              'pos': pos.get(e['element_type']) if e else None, 'gw': g, 'coverage': S.cov[g],
                              'labelled': ok, 'elite': el, 'elite_label': lab,
                              'elite_reason': reason(lab, s, g, who, th) if ok else
                              f"Partial gameweek: {100 * S.cov[g]:.0f}% of the panel's squads collected so far."})
    template = None
    if latest is not None:
        tt = S.tier(latest, DEFAULT_TIER)
        template = {'gw': latest, 'squads': tt['squads'], 'players': []}
        for p, n in POSITIONS:
            cand = [(S.own(latest, DEFAULT_TIER, i), i) for i in present if els.get(i) and pos.get(els[i]['element_type']) == p]
            for o, i in sorted(cand, key=lambda x: (-(x[0] or 0), x[1]))[:n]:
                template['players'].append({'pos': p, 'id': i, 'player': els[i]['web_name'], 'team': teams.get(els[i]['team']),
                                            'own': o})

    def squads_at(t):
        tt = S.tier(latest, t) if latest is not None else None
        return (tt or {}).get('squads')
    tiers_meta = {t: {'members': (agg['tiers'].get(t) or {}).get('members'), 'squads': squads_at(t),
                      'definition': (agg['tiers'].get(t) or {}).get('definition')}
                  for t in TIER_ORDER if t in agg.get('tiers', {})}
    for t, d in (agg.get('prev_tiers') or {}).items():
        tiers_meta[t] = {'members': (S.tier(latest, t) or {}).get('members') if latest is not None else None,
                         'squads': squads_at(t), 'definition': d.get('definition')}
    pcov = panel.get('coverage') or {}
    meta.update({
        'available': latest is not None,
        'group': who,
        'panel': {'size': size, 'cutoff': panel.get('cutoff'), 'total_players_at_selection': panel.get('total_players_at_selection'),
                  'selected_utc': panel.get('selected_utc'), 'selection_gameweek': panel.get('selection_gameweek'),
                  'rule': (f"{who.split(' (')[0]} by overall rank ({size:,} managers, rank {panel.get('cutoff') or 0:,} or better of "
                           f"{panel.get('total_players_at_selection') or 0:,}) on {str(panel.get('selected_utc'))[:10]}; fixed "
                           'from then on, so earlier gameweeks carry hindsight')},
        'tiers': tiers_meta,
        'latest_gw': latest, 'newest_gw': newest,
        'latest_coverage': S.cov.get(latest), 'newest_coverage': S.cov.get(newest),
        'as_of': (f'as of the GW{latest} deadline; squads are public only after each deadline' if latest is not None else
                  "no gameweek with 95%+ of the panel's squads yet"),
        'coverage': [{'gw': g, 'coverage': S.cov[g], 'labelled': g in S.ok, 'squads': pcov.get(str(g), {}).get('squads'),
                      'complete': pcov.get(str(g), {}).get('complete')} for g in S.gws],
        'watch': ({'for_deadline_gw': gs.get('decision_gw'), 'transfer_window_gw': watch_window(gs), 'ownership_gw': latest,
                   'note': (f"Crowd transfers in the window that closed at the GW{watch_window(gs)} deadline, FPL form now, and "
                            f"elite ownership at GW{latest} (the signal is defined under {th['watch_max_own']:.0f}%). During a "
                            "live gameweek a player's window figures appear once his match has started.")}
                  if latest is not None and gs.get('decision_gw') else None),
        'aggregate_generated_utc': agg.get('generated_utc'),
        'aggregate_age_hours': (round((now() - _parse(agg['generated_utc'])).total_seconds() / 3600, 2)
                                if _parse(agg.get('generated_utc')) else None),
        'aggregate_note': agg.get('note'),
        'free_hit_note': ('Ownership counts every squad, Free Hit squads included (as the collector aggregates it); in a week '
                          f"where {100 * th['free_hit_week']:.0f}%+ of a tier played Free Hit, the change is measured on the moves "
                          'of the managers without a chip instead.'),
        'labels': {'Core': f"owned by {100 * th['core_min']:.0f}%+ of the tier's squads",
                   'Rising': (f"not Core, or newly Core, and up {100 * th['rise_min']:.0f}+ points or crossing "
                              f"{'/'.join(str(x) for x in th['crossings'])}% at the last deadline"),
                   'Dropping': f"down {100 * th['drop_min']:.0f}+ points at the last deadline",
                   'Core, falling': f"down {100 * th['drop_min']:.0f}+ points but still {100 * th['core_min']:.0f}%+",
                   'research_core_rule': 'phase 1 proposed Core as 30%+ at each of the last 3 deadlines (see weeks_core)'},
    })
    if latest is None:
        meta['note'] = ("The collector's aggregate has no gameweek with 95%+ of the panel's squads yet; partial gameweeks are "
                        'in elite_history with their coverage.')
    return {'history': hist_rows, 'meta': meta, 'template': template}


def _sync_meta(rec, now):
    t = _parse(rec.get('last_success_utc'))
    age = (now() - t).total_seconds() / 3600 if t else None
    return {'enabled': rec.get('enabled', True), 'source': rec.get('source'), 'last_success_utc': rec.get('last_success_utc'),
            'last_attempt_utc': rec.get('last_attempt_utc'), 'age_hours': round(age, 2) if age is not None else None,
            'error': rec.get('error'), 'aggregate_generated_utc': rec.get('generated_utc'), 'status_utc': rec.get('status_utc'),
            'status_error': rec.get('status_error')}


# ------------------------------------------------------------------ a text summary (engine.py --elite)
def summary_text(rows, meta, n=15):
    """Top n by ownership, the biggest risers and fallers of the latest complete gameweek, tiers, coverage, the watch."""
    out = []
    s = meta.get('sync') or {}
    out.append(f"sync: last copy {s.get('last_success_utc')} (age {s.get('age_hours')} h), aggregate generated "
               f"{s.get('aggregate_generated_utc')}; last error: {s.get('error')}")
    hs = meta.get('hub_status') or {}
    for k in ('panel', 'histories', 'picks'):
        if k in hs:
            out.append(f'collector {k}: {hs[k]}')
    if 'coverage' in meta:
        out.append('coverage: ' + ', '.join(f"GW{c['gw']} {100 * c['coverage']:.1f}%{' (labelled)' if c['labelled'] else ''}"
                                             for c in meta['coverage']))
    if not meta.get('available'):
        out.append(meta.get('note') or 'no elite data')
        return '\n'.join(out)
    g = meta['latest_gw']
    out.append(f"{meta['group']}; {meta['as_of']}")
    out.append('tiers: ' + ', '.join(f"{t} {v['members']}" for t, v in meta['tiers'].items()))
    have = [r for r in rows if r.get('elite') and r['elite'].get(DEFAULT_TIER)]

    def line(r):
        a = r['elite'][DEFAULT_TIER]
        ch = '' if a['change'] is None else f"{a['change']:+.1f}"
        return (f"  {r.get('player') or r['id']:<16} {r.get('team') or '':<4} {r.get('pos') or '':<4} own {a['own']:5.1f}%  "
                f"change {ch:>6}  start {a['start']:5.1f}%  capt {a['capt']:5.1f}%  {r.get('elite_label') or ''}")
    out.append(f'top {n} by ownership at GW{g}:')
    out += [line(r) for r in sorted(have, key=lambda r: -r['elite'][DEFAULT_TIER]['own'])[:n]]
    moved = [r for r in have if r['elite'][DEFAULT_TIER]['change'] is not None]
    if moved:
        out.append(f'biggest risers at GW{g}:')
        out += [line(r) for r in sorted(moved, key=lambda r: -r['elite'][DEFAULT_TIER]['change'])[:10]]
        out.append(f'biggest fallers at GW{g}:')
        out += [line(r) for r in sorted(moved, key=lambda r: r['elite'][DEFAULT_TIER]['change'])[:10]]
    else:
        out.append(f'no risers / fallers: GW{g - 1} is not complete yet, so there is no change to measure')
    flagged = [r for r in rows if r.get('elite_watch') and r['elite_watch']['flag']]
    if meta.get('watch'):
        out.append(f"watch for the GW{meta['watch']['for_deadline_gw']} deadline ({len(flagged)} flagged):")
        for r in sorted(flagged, key=lambda r: -r['elite_watch']['crowd_buy_share']):
            w = r['elite_watch']
            out.append(f"  {r.get('player') or r['id']:<16} {r.get('team') or '':<4} crowd bought {w['crowd_buy_share']:.2f}%  "
                       f"form {w['form']:.1f}")
    return '\n'.join(out)

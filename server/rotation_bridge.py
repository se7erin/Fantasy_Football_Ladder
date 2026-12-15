"""Read the offline rotation forecast snapshot for the local app API.

GET reads the cached CSV. Explicit updates run separately in the research environment.
"""

import csv
import io
import math
import os
import re
import subprocess
import threading


PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
SNAPSHOT_REL = os.path.join('research', 'outputs', 'tables', 'rotation_players.csv')
MAX_BYTES = 10_000_000
SEASON_RE = re.compile(r'^\d{4}-\d{2}$', re.ASCII)
REQUIRED = ('element', 'v5', 'blend', 'start_prob', 'play60_prob',
            'decision_gw', 'fetched_at', 'provisional', 'season')
EMPTY = {'players': []}


def _safe_project_read(relative, limit=MAX_BYTES):
    """Read one project-relative file, refusing traversal and symlink escapes."""
    if os.path.isabs(relative) or any(part in ('', '.', '..') for part in relative.split(os.sep)):
        raise OSError('invalid project path')
    root = os.path.realpath(PROJECT_ROOT)
    path = os.path.realpath(os.path.join(root, relative))
    if os.path.commonpath((root, path)) != root:
        raise OSError('project path escaped root')
    with open(path, 'rb') as fh:
        data = fh.read(limit + 1)
    if len(data) > limit:
        raise OSError('snapshot too large')
    return data


def _number(value):
    number = float(value)
    if not math.isfinite(number):
        raise ValueError('non-finite number')
    return number


def _integer(value):
    number = _number(value)
    if number != int(number):
        raise ValueError('not an integer')
    return int(number)


def _bool(value):
    value = value.strip().lower()
    if value == 'true':
        return True
    if value == 'false':
        return False
    raise ValueError('not a boolean')


def load_snapshot():
    """Return the single validated snapshot, or ``{'players': []}`` if unusable."""
    try:
        raw = _safe_project_read(SNAPSHOT_REL)
        text = raw.decode('utf-8-sig')
        reader = csv.DictReader(io.StringIO(text, newline=''), strict=True)
        fields = reader.fieldnames
        if (not fields or len(fields) != len(set(fields))
                or any(field not in fields for field in REQUIRED)):
            return dict(EMPTY)

        players, seen = [], set()
        snapshot = None
        for row in reader:
            if None in row or any(row.get(k) is None for k in fields):
                return dict(EMPTY)
            element = _integer(row['element'])
            v5, blend = _number(row['v5']), _number(row['blend'])
            start_prob, play60_prob = _number(row['start_prob']), _number(row['play60_prob'])
            decision_gw = _integer(row['decision_gw'])
            season = row['season'].strip()
            fetched_at = row['fetched_at'].strip()
            provisional = _bool(row['provisional'])
            if (element <= 0 or decision_gw <= 0 or not SEASON_RE.fullmatch(season)
                    or not fetched_at or not 0 <= start_prob <= 1 or not 0 <= play60_prob <= 1
                    or element in seen):
                return dict(EMPTY)
            this_snapshot = (season, decision_gw, fetched_at, provisional)
            if snapshot is None:
                snapshot = this_snapshot
            elif snapshot != this_snapshot:
                return dict(EMPTY)
            seen.add(element)
            players.append({'id': element, 'v5': v5, 'blend': blend,
                            'start_prob': start_prob, 'play60_prob': play60_prob})
        if not players or snapshot is None:
            return dict(EMPTY)
        season, decision_gw, fetched_at, provisional = snapshot
        return {'season': season, 'decision_gw': decision_gw, 'fetched_at': fetched_at,
                'provisional': provisional, 'players': players}
    except (OSError, UnicodeError, csv.Error, ValueError, TypeError):
        return dict(EMPTY)


_update_lock = threading.Lock()


def update_snapshot():
    """Only one local fit at a time. A failed fit leaves the previous snapshot available."""
    if not _update_lock.acquire(blocking=False):
        return 409, {'error': 'A rotation forecast is already running.'}
    try:
        research = os.path.join(PROJECT_ROOT, 'research')
        python = os.path.join(research, '.venv', 'bin', 'python')
        subprocess.run([python, '-m', 'ladderlab.rotation_study', '--current-only'],
                       cwd=research, timeout=135, check=True, stdin=subprocess.DEVNULL,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return 200, load_snapshot()
    except (OSError, subprocess.SubprocessError):
        return 503, {'error': 'Could not update the local rotation forecast.'}
    finally:
        _update_lock.release()

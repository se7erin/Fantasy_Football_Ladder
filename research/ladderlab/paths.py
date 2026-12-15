"""Paths used by the research pipeline. Everything is relative to this research/ folder, except the app's
server/ modules (imported read-only) and the app's var/ cache (read-only source of the 2026-27 snapshot)."""
import os
import sys

RESEARCH = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJECT = os.path.dirname(RESEARCH)
SERVER = os.path.join(PROJECT, 'server')
APP_VAR = os.path.join(PROJECT, 'var')
ORIGINAL_DATA = os.path.join(PROJECT, 'source', 'data', 'all')

DATA = os.path.join(RESEARCH, 'data')
RAW = os.path.join(DATA, 'raw')
VAASTAV = os.path.join(RAW, 'vaastav')
CURRENT = os.path.join(RAW, '2026-27')
PROCESSED = os.path.join(DATA, 'processed')
OUT = os.path.join(RESEARCH, 'outputs')
TABLES = os.path.join(OUT, 'tables')
FIGS = os.path.join(OUT, 'figures')
REPORT = os.path.join(RESEARCH, 'report.html')

PAST_SEASONS = ('2024-25', '2025-26')
FRESH_SEASONS = ('2022-23', '2023-24')     # fresh holdouts for v3: no label/outcome statistic before v3 is frozen
VAASTAV_SEASONS = FRESH_SEASONS + PAST_SEASONS
OLD_SEASONS = ('2019-20', '2020-21', '2021-22')   # old-season test of frozen v5: FEATURES ONLY until the evaluation guard passes
CURRENT_SEASON = '2026-27'
DEV, HOLD1, HOLD2 = '2024-25', '2025-26', '2026-27'
SEASONS = (DEV, HOLD1, HOLD2)


def use_server_modules():
    """Make the app's server/ package importable (read-only use: ladder.py rules, engine.py compute)."""
    if SERVER not in sys.path:
        sys.path.insert(0, SERVER)


def ensure(*dirs):
    for d in dirs:
        os.makedirs(d, exist_ok=True)

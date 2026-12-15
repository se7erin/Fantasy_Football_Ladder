"""The elite panel in the app (server/elite.py): the research references and thresholds, the label rules on a synthetic
aggregate (Core, Rising incl. newly Core and threshold crossings, Dropping, Core falling, Free Hit weeks), partial
coverage, the watch signal, the sync (exact ssh options, failures keep the last copy, timeouts, bad copies, disabled),
the launch-time sync, the engine integration, and the real 50-manager sample from the collector (no names anywhere)."""
import copy
import datetime as dt
import gzip
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, 'server'))
sys.path.insert(0, HERE)

import config                      # noqa: E402
import elite as E                  # noqa: E402
import engine                      # noqa: E402
import test_engine_offline as T    # noqa: E402
import test_history as TH          # noqa: E402

UTC = dt.timezone.utc
NOW = dt.datetime(2026, 12, 1, 12, 0, tzinfo=UTC)
SAMPLE = os.path.join(HERE, 'fixtures', 'elite_sample_top50.json')
RESEARCH = os.path.join(ROOT, 'research')
TH_ = E.thresholds()


def tier(squads, el, compared=None, compared_x=None, chips=None, members=None):
    return {'members': members or squads, 'squads': squads, 'compared': compared if compared is not None else squads,
            'compared_x': compared_x if compared_x is not None else squads, 'chips': chips or {},
            'el': {str(k): v for k, v in el.items()}}


def agg_of(weeks, size=1000, coverage=None, tiers=None):
    """weeks = {g: {tier: tier(...)}}"""
    cov = coverage or {}
    return {'version': 1, 'generated_utc': '2026-12-01T10:50:00Z', 'note': 'fixed at selection; not re-ranked',
            'columns': list(E.COLS),
            'panel': {'size': size, 'cutoff': size, 'total_players_at_selection': size * 1000, 'selected_utc': '2026-11-30T17:06:17Z',
                      'selection_gameweek': 12, 'coverage': {str(g): {'squads': size, 'no_squad': 0, 'missing': int(size * (1 - cov.get(g, 1.0))),
                                                                       'complete': cov.get(g, 1.0) >= 1.0} for g in weeks}},
            'tiers': tiers or {'all': {'definition': 'every panel entry', 'members': size}},
            'prev_tiers': {}, 'gameweeks': {str(g): w for g, w in weeks.items()}}


def counts(hold, start=None, capt=0, i=0, o=0, ix=None, ox=None):
    return [hold, hold if start is None else start, capt, i, o, i if ix is None else ix, o if ox is None else ox]


# ------------------------------------------------------------------ references
class References(unittest.TestCase):
    def test_vendored_files_and_thresholds_match_the_research(self):
        for name, want in E.REFERENCE_SHA256.items():
            with open(os.path.join(ROOT, 'server', 'reference', name), 'rb') as fh:
                self.assertEqual(hashlib.sha256(fh.read()).hexdigest(), want, name)
        res = E._ref('elite_phase1.json')
        self.assertEqual(res['E']['definitions_sha256'], E.REFERENCE_SHA256['elite_phase1_definitions.json'])   # same definitions
        d = E._ref('elite_phase1_definitions.json')
        self.assertIn('>= 0.5% of all managers', d['precursors_rise']['R1a_crowd_buying'])
        self.assertIn('>= 5.0', d['precursors_rise']['R6_form_high'])
        self.assertIn('<= -5% of owners', d['precursors_drop']['D1_crowd_selling'])
        self.assertIn('ownership(g-1) < 40', d['rise_event'])
        self.assertIn('ownership(g-1) >= x + 5', d['drop_event'])
        self.assertEqual(d['thresholds_points']['primary'], 5)
        self.assertIn('R1a and R6', d['combinations']['rise'])
        self.assertIn('30%+', next(x['rule'] for x in res['D_labels'] if x['label'] == 'Core'))
        self.assertEqual((TH_['watch_buy_share'], TH_['watch_form'], TH_['drop_net_owners'], TH_['watch_max_own'],
                          TH_['drop_min_own'], TH_['core_min'], TH_['rise_min'], TH_['drop_min']),
                         (0.5, 5.0, -5.0, 40.0, 10.0, 0.30, 0.05, 0.05))
        src = os.path.join(RESEARCH, 'ladderlab', 'elite_phase1.py')
        if os.path.exists(src):
            with open(src, encoding='utf-8') as fh:
                code = fh.read()
            for frag in ("'R1a_crowd_buying': lambda r: r.tin_pct >= 0.5", "'R6_form_high': lambda r: r.form >= 5.0",
                         "'D1_crowd_selling': lambda r: r.net_owner_pct <= -5", 'OWNER_FLOOR = 0.1', 'OWN_DENOM = 11.3e6'):
                self.assertIn(frag, code)
        self.assertTrue(TH_['provisional'])

    def test_evidence(self):
        ev = E.evidence()
        t200 = next(x for x in ev['watch'] if x['panel'].startswith('top 200'))
        self.assertEqual((t200['events'], t200['flagged_events'], t200['hit_rate'], t200['false_alarm_rate'], t200['precision']),
                         (13, 4, 0.308, 0.04, 0.033))
        self.assertEqual(ev['implements'], 'R1a and R6')
        self.assertIn('top 200: it preceded 4 of 13 rises (hit rate 31%), fired for 4.0% of the player-weeks without one '
                      '(false alarms), and 3.3% of its flags were followed by one (precision; base rate 0.45%)', ev['watch_summary'])
        self.assertIn('ranked 100k-1M: it preceded 14 of 21 rises (hit rate 67%), fired for 3.9% of the player-weeks without '
                      'one (false alarms), and 10.9% of its flags were followed by one (precision; base rate 0.72%)', ev['watch_summary'])
        self.assertIn('2.1 of 10 on the top-200 panel, 3.2 of 10 on the wider one', ev['not_this_rule'])
        self.assertIn('which the app does not compute', ev['not_this_rule'])
        self.assertNotIn('of 10', ev['watch_summary'])                      # the combined model's figures stay apart
        self.assertIn('top 200: it preceded 1 of 14 drops (hit rate 7%)', ev['drop_summary'])
        self.assertIn('Lift below 1 on the primary panels: no better than chance.', ev['drop_summary'])
        self.assertEqual([x['role'] for x in ev['watch']], ['primary', 'primary', 'check only'])
        self.assertEqual(ev['watch_rule_parts']['R1a_crowd_buying'], 'transfers in during window g-1 >= 0.5% of all managers')
        self.assertEqual(ev['core_persistence']['T200']['30%+, 1 week later'], 0.926)


# ------------------------------------------------------------------ labels
class Labels(unittest.TestCase):
    def setUp(self):
        self.weeks = {
            10: {'all': tier(1000, {1: counts(380), 2: counts(80), 3: counts(240), 4: counts(400), 5: counts(150), 6: counts(30),
                                    7: counts(10), 8: counts(350), 9: counts(300)})},
            11: {'all': tier(1000, {1: counts(400), 2: counts(100), 3: counts(250), 4: counts(500), 5: counts(200), 6: counts(40),
                                    7: counts(20), 8: counts(350), 9: counts(310)})},
            12: {'all': tier(1000, {1: counts(420, capt=300, i=25, o=5), 2: counts(180, i=80), 3: counts(330, i=80),
                                    4: counts(440, o=60), 5: counts(120, o=80), 6: counts(60, i=20), 7: counts(30, i=10),
                                    8: counts(380, i=30), 9: counts(360, i=50)})},
        }
        self.S = E.Series(agg_of(self.weeks), TH_)

    def lab(self, el, g=12):
        return E.label(self.S.stats(g, 'all', el), TH_)

    def test_rules(self):
        self.assertEqual(self.lab(1), 'Core')                     # 40 -> 42
        self.assertEqual(self.lab(2), 'Rising')                   # 10 -> 18
        self.assertEqual(self.lab(3), 'Rising')                   # 25 -> 33: newly Core and up 8
        self.assertEqual(self.lab(4), 'Core, falling')            # 50 -> 44
        self.assertEqual(self.lab(5), 'Dropping')                 # 20 -> 12
        self.assertEqual(self.lab(6), 'Rising')                   # 4 -> 6: crossed 5%
        self.assertIsNone(self.lab(7))                            # 2 -> 3
        self.assertEqual(self.lab(8), 'Core')                     # 35 -> 38: established Core, +3
        self.assertEqual(self.lab(9), 'Core')                     # 31 -> 36: +5 but already Core

    def test_stats(self):
        s = self.S.stats(12, 'all', 1)
        self.assertEqual({k: s[k] for k in ('own', 'own_prev', 'change', 'change_basis', 'start', 'capt', 'in', 'out',
                                           'weeks_core', 'first_core_gw', 'peak_own')},
                         {'own': 42.0, 'own_prev': 40.0, 'change': 2.0, 'change_basis': 'ownership', 'start': 42.0, 'capt': 30.0,
                          'in': 2.5, 'out': 0.5, 'weeks_core': 3, 'first_core_gw': 10, 'peak_own': 42.0})
        s4 = self.S.stats(12, 'all', 4)
        self.assertEqual((s4['weeks_core'], s4['peak_own'], s4['change']), (3, 50.0, -6.0))
        s3 = self.S.stats(12, 'all', 3)
        self.assertEqual((s3['weeks_core'], s3['first_core_gw']), (1, 12))
        self.assertIsNone(self.S.stats(10, 'all', 1)['own_prev'])          # no GW9 in the aggregate

    def test_reason(self):
        who = E.group_name({'size': 11403, 'cutoff': 11353, 'total_players_at_selection': 11352407})
        self.assertEqual(who, 'the top 0.1% (11,403 managers)')
        self.assertEqual(E.group_name({'size': 50, 'cutoff': 50, 'total_players_at_selection': 11352698}), 'the top 50 managers')
        r = E.reason('Rising', self.S.stats(12, 'all', 2), 12, who, TH_)
        self.assertEqual(r, 'Owned by 18% of the top 0.1% (11,403 managers) at the GW12 deadline, up 8 points since GW11; '
                            '8% bought him that week.')
        r = E.reason('Rising', self.S.stats(12, 'all', 6), 12, who, TH_)
        self.assertIn('up 2 points since GW11, past 5%', r)
        r = E.reason('Core, falling', self.S.stats(12, 'all', 4), 12, who, TH_)
        self.assertIn('down 6 points since GW11; core for 3 gameweeks; 6% sold him that week.', r)
        s1 = dict(self.S.stats(12, 'all', 1), change=1.0)                 # singular, and half up
        self.assertIn('up 1 point since GW11', E.reason('Core', s1, 12, who, TH_))
        self.assertIn('down 1 point since GW11', E.reason('Core', dict(s1, change=-0.5), 12, who, TH_))
        self.assertIn('unchanged since GW11', E.reason('Core', dict(s1, change=0.4), 12, who, TH_))

    def test_free_hit_week_uses_moves_without_chips(self):
        w = copy.deepcopy(self.weeks)
        w[12]['all'] = tier(1000, {2: counts(180, i=80, ix=50, ox=10)}, compared_x=900, chips={'freehit': 60})
        S = E.Series(agg_of(w), TH_)
        s = S.stats(12, 'all', 2)
        self.assertEqual((s['change'], s['change_basis']), (round(100 * 40 / 900, 1), 'moves without chips'))

    def test_rounding_to_zero_is_left_out(self):
        weeks = {11: {'all': tier(11403, {1: counts(1), 2: counts(1)}), 'top100': tier(100, {2: counts(1)})},
                 12: {'all': tier(11403, {1: counts(1), 2: counts(1)}), 'top100': tier(100, {2: counts(1)})}}
        b, fx, hist = TH.season_world()
        rows = [{'id': e['id']} for e in b['elements']]
        out = E.compute({'aggregate': agg_of(weeks, size=11403)}, b, hist, engine.gameweek_state(b), rows)
        r = {x['id']: x for x in rows}
        self.assertIsNone(r[1]['elite'])                                  # 1 of 11,403 everywhere: 0.0%
        self.assertEqual((r[2]['elite']['all']['own'], r[2]['elite']['top100']['own']), (0.0, 1.0))
        self.assertEqual(sorted((h['gw'], h['id'], sorted(h['elite'])) for h in out['history']),
                         [(11, 2, ['top100']), (12, 2, ['top100'])])

    def test_partial_coverage_is_not_labelled(self):
        S = E.Series(agg_of(self.weeks, coverage={12: 0.5}), TH_)
        self.assertEqual((S.ok, max(S.ok)), ([10, 11], 11))
        self.assertIsNone(S.stats(12, 'all', 1)['change'])       # no change from a partial week
        self.assertEqual(S.stats(12, 'all', 1)['weeks_core'], 0)
        S = E.Series(agg_of(self.weeks, coverage={11: 0.6}), TH_)  # the newest week complete, the one before partial
        s = S.stats(12, 'all', 1)
        self.assertEqual((s['own'], s['own_prev'], s['change'], s['in'], s['out'], s['weeks_core']), (42.0, None, None, None, None, 1))
        self.assertEqual(E.label(s, TH_), 'Core')
        self.assertEqual(E.reason('Core', s, 12, 'the top 0.1% (1,000 managers)', TH_),
                         'Owned by 42% of the top 0.1% (1,000 managers) at the GW12 deadline; core for 1 gameweek.')


# ------------------------------------------------------------------ the watch signal
class Watch(unittest.TestCase):
    def world(self, tin, form, bal=0, prev_sel=1_000_000, own=None, whole=False):
        b, fx, hist = TH.season_world()
        for e in b['elements']:
            e['form'] = '0.0'
        b['elements'][0]['form'] = form
        b['total_players'] = 11_300_000
        gs = engine.gameweek_state(b)
        last = E.watch_window(gs)
        self.assertEqual(last, gs['squads_gw'])
        for m in hist[1]:
            if m['round'] == last:
                m.update(transfers_in=tin, transfers_balance=bal)
            if m['round'] == last - 1:
                m.update(selected=prev_sel)
        w = E.watch(b, hist, gs, {1: own} if own is not None else {}, TH_)
        return w if whole else w[1]

    def test_buy_precursor(self):
        w = self.world(tin=int(0.006 * 11_300_000), form='5.5')
        self.assertEqual((w['flag'], w['crowd_buy_share'], w['form'], w['eligible']), (True, 0.6, 5.5, True))
        self.assertIn('phase-1 precursor', w['note'])
        self.assertFalse(self.world(tin=int(0.004 * 11_300_000), form='9.0')['flag'])     # under 0.5%
        self.assertFalse(self.world(tin=int(0.006 * 11_300_000), form='4.9')['flag'])     # form under 5
        w = self.world(tin=int(0.006 * 11_300_000), form='5.5', own=45.0)                  # already 45% owned
        self.assertEqual((w['flag'], w['eligible']), (False, False))
        self.assertIn('but 45% of the top 0.1% already own him', w['note'])

    def test_weak_drop_signal(self):
        w = self.world(tin=0, form='1.0', bal=-60_000, prev_sel=1_000_000, own=20.0)
        self.assertEqual((w['drop_flag'], w['drop_weak'], w['crowd_net_owners']), (True, True, -6.0))
        self.assertIn('a weak signal', w['drop_note'])
        self.assertFalse(self.world(tin=0, form='1.0', bal=-60_000, prev_sel=1_000_000, own=8.0)['drop_flag'])  # under 10%
        self.assertFalse(self.world(tin=0, form='1.0', bal=-60_000, prev_sel=1_000_000)['drop_flag'])  # not held by the panel
        w = self.world(tin=0, form='1.0', bal=-600, prev_sel=100, own=20.0)            # owners floored at 0.1% of managers
        self.assertEqual(w['crowd_net_owners'], round(-100 * 600 / 11_300, 1))

    def test_absent_without_elite_ownership_or_after_the_season(self):
        b, fx, hist = TH.season_world()
        gs = engine.gameweek_state(b)
        self.assertEqual(E.watch(b, hist, gs, None, TH_), {})
        self.assertEqual(E.watch(b, hist, dict(gs, decision_gw=None), {}, TH_), {})
        self.assertEqual(len(E.watch(b, hist, gs, {}, TH_)), len(b['elements']))


# ------------------------------------------------------------------ the sync
class FakeRun:
    def __init__(self, answers):
        self.answers, self.calls = list(answers), []

    def __call__(self, cmd, capture_output=True, timeout=None):
        self.calls.append((cmd, timeout))
        a = self.answers.pop(0)
        if isinstance(a, Exception):
            raise a
        if callable(a):
            return a(cmd)
        return a


def ok_copy(data):
    def run(cmd):
        with open(cmd[-1], 'w', encoding='utf-8') as fh:
            fh.write(data if isinstance(data, str) else json.dumps(data))
        return subprocess.CompletedProcess(cmd, 0, b'', b'')
    return run


STATUS = (b'FPL elite panel, data in /home/someone/Workspace/Projects/fpl-market-collector/data/panel\n'
          b'panel: 11403 entries (rank <= 11353 of 11352407 managers), selected 2026-11-30T17:06:17Z, GW12 current then\n'
          b'histories: 11403 of 11403 (complete)\npicks: GW12 complete, GW11 5000/11403\n'
          b'requests: 30000 today, 30000 in total\nlock: held by pid 9 since 2026-11-30T17:06:29Z\n')


class Sync(unittest.TestCase):
    def setUp(self):
        self.v = tempfile.mkdtemp(prefix='fpl-elite-')
        self.addCleanup(shutil.rmtree, self.v, True)
        self.d = E.elite_dir(self.v, '2026-27')
        self.agg = agg_of({12: {'all': tier(1000, {1: counts(400)})}})

    def test_success_and_exact_commands(self):
        run = FakeRun([ok_copy(self.agg), subprocess.CompletedProcess([], 0, STATUS, b'')])
        rec = E.sync({'hub': {'enabled': True}}, self.v, '2026-27', run=run, now=lambda: NOW)
        self.assertEqual((rec['error'], rec['generated_utc'], rec['last_success_utc']), (None, '2026-12-01T10:50:00Z', '2026-12-01T12:00:00Z'))
        opts = ['-F', '/dev/null', '-i', '/home/example/.ssh/id_ed25519_fpl', '-o', 'IdentitiesOnly=yes', '-o', 'BatchMode=yes',
                '-o', 'StrictHostKeyChecking=yes', '-o', 'UserKnownHostsFile=/home/example/.ssh/known_hosts', '-o', 'ConnectTimeout=8']
        (scp, t1), (ssh, t2) = run.calls
        self.assertEqual(scp[:-1], ['scp', *opts, 'collector@example.invalid:Workspace/Projects/fpl-market-collector/data/panel/agg/elite.json'])
        self.assertEqual(ssh, ['ssh', *opts, 'collector@example.invalid', 'cd Workspace/Projects/fpl-market-collector && python3 panel.py status'])
        self.assertEqual((t1, t2), (20, 20))
        local = E.load_local(self.v, '2026-27')
        self.assertEqual(local['aggregate']['generated_utc'], '2026-12-01T10:50:00Z')
        st = E.parse_status(local['status_text'])
        self.assertEqual((st['picks'], st['running']), ('GW12 complete, GW11 5000/11403', True))
        self.assertEqual(st['histories_progress'], {'done': 11403, 'total': 11403, 'complete': True})
        self.assertEqual(st['picks_by_gw'], [{'gw': 12, 'complete': True, 'done': None, 'total': None},
                                             {'gw': 11, 'complete': False, 'done': 5000, 'total': 11403}])
        self.assertEqual(E.parse_status('picks: none yet\nhistories: 4402 of 11403')['picks_by_gw'], [])
        self.assertNotIn('someone', json.dumps(st))                       # the remote path line is left out
        self.assertEqual([f for f in os.listdir(self.d) if f.startswith('.tmp')], [])

    def test_failures_keep_the_last_copy(self):
        E.sync({'hub': {'enabled': True}}, self.v, '2026-27', run=FakeRun([ok_copy(self.agg), subprocess.CompletedProcess([], 0, STATUS, b'')]), now=lambda: NOW)
        later = NOW + dt.timedelta(hours=5)
        for answers, want in (([subprocess.CompletedProcess([], 255, b'', b'ssh: connect to host 192.0.2.1 port 22: No route to host'),
                                subprocess.CompletedProcess([], 255, b'', b'no route')], 'scp exit 255: ssh: connect to host'),
                              ([subprocess.TimeoutExpired('scp', 20), subprocess.TimeoutExpired('ssh', 20)], 'no answer within 20 s'),
                              ([ok_copy('<html>not json'), subprocess.CompletedProcess([], 0, STATUS, b'')], 'not a panel aggregate'),
                              ([ok_copy({'gameweeks': {}}), subprocess.CompletedProcess([], 0, STATUS, b'')], 'not a panel aggregate'),
                              ([FileNotFoundError('scp'), FileNotFoundError('ssh')], 'scp could not run')):
            rec = E.sync({'hub': {'enabled': True}}, self.v, '2026-27', run=FakeRun(answers), now=lambda: later)
            self.assertIn(want, rec['error'])
            self.assertEqual(rec['last_success_utc'], '2026-12-01T12:00:00Z')       # the last good copy stays
            self.assertEqual(E.load_local(self.v, '2026-27')['aggregate']['generated_utc'], '2026-12-01T10:50:00Z')
            self.assertEqual(E._sync_meta(rec, lambda: later)['age_hours'], 5.0)

    def test_unreachable_host_is_asked_once_and_a_missing_file_is_named(self):
        run = FakeRun([subprocess.CompletedProcess([], 255, b'', b'ssh: connect to host 192.0.2.1 port 22: Connection timed out')])
        rec = E.sync({'hub': {'enabled': True}}, self.v, '2026-27', run=run, now=lambda: NOW)
        self.assertEqual((len(run.calls), rec['status_error']), (1, 'not asked: the machine did not answer'))
        run = FakeRun([subprocess.TimeoutExpired('scp', 20)])
        self.assertIn('no answer within 20 s', E.sync({'hub': {'enabled': True}}, self.v, '2026-27', run=run, now=lambda: NOW)['error'])
        self.assertEqual(len(run.calls), 1)
        run = FakeRun([subprocess.CompletedProcess([], 1, b'', b'scp: x/data/panel/agg/elite.json: No such file or directory'),
                       subprocess.CompletedProcess([], 0, STATUS, b'')])
        rec = E.sync({'hub': {'enabled': True}}, self.v, '2026-27', run=run, now=lambda: NOW)
        self.assertEqual((rec['error'], rec['status_error'], len(run.calls)), ('the collector has not written elite.json yet', None, 2))
        self.assertIsNone(E.load_local(self.v, '2026-27')['aggregate'])

    def test_never_raises(self):
        def boom(cmd, capture_output=True, timeout=None):
            raise RuntimeError('unexpected')
        rec = E.sync({'hub': {'enabled': True}}, self.v, '2026-27', run=boom, now=lambda: NOW)
        self.assertIn('sync failed: RuntimeError', rec['error'])

    def test_disabled(self):
        run = FakeRun([])
        rec = E.sync({'hub': {'enabled': False}}, self.v, '2026-27', run=run)
        self.assertEqual((rec['enabled'], run.calls), (False, []))
        self.assertEqual(E.hub_config({'hub': {'host': 'x@y', 'enabled': 'yes'}})['host'], 'x@y')   # bad types ignored
        self.assertFalse(E.hub_config({'hub': {'enabled': 'yes'}})['enabled'])

    def test_config_file_keys(self):
        with open(os.path.join(self.v, 'config.json'), 'w', encoding='utf-8') as fh:
            json.dump({'hub': {'enabled': False, 'remote_dir': 'other'}, 'elite': {'core_min': 0.4}}, fh)
        cfg = config.load_config(self.v)
        self.assertEqual((E.hub_config(cfg)['enabled'], E.hub_config(cfg)['remote_dir'], E.thresholds(cfg)['core_min']), (False, 'other', 0.4))
        self.assertEqual((E.thresholds(cfg)['overridden'], E.thresholds()['overridden']), (['core_min'], []))
        self.assertEqual(E.load_local(self.v, '2026-27', cfg)['thresholds']['core_min'], 0.4)


# ------------------------------------------------------------------ the app server's launch sync
class LaunchSync(unittest.TestCase):
    def test_refresh_only_for_a_new_aggregate(self):
        import app_server

        class App:
            vdir, live = None, {'season': '2026-27', 'elite_meta': {'aggregate_generated_utc': 'A'}}

            def __init__(self):
                self.started = []

            def start_refresh(self, deep=False, reason=''):
                self.started.append(reason)
        real = E.sync
        try:
            for gen, want in (('B', ['new elite data from the collector']), ('A', []), (None, [])):
                E.sync = lambda cfg, vdir, season, gen=gen: {'generated_utc': gen, 'error': None if gen else 'no route'}
                app = App()
                app_server.startup_elite_sync(app, {})
                self.assertEqual(app.started, want)
            E.sync = lambda *a: (_ for _ in ()).throw(RuntimeError('boom'))
            app_server.startup_elite_sync(App(), {})                       # never raises
        finally:
            E.sync = real


# ------------------------------------------------------------------ the engine and the real sample
class Engine(unittest.TestCase):
    def test_compute_with_a_synthetic_aggregate_and_without(self):
        b, fx, hist = TH.season_world()
        inp = T.inputs(b, fx, hist)
        out = engine.compute(inp)                                          # no aggregate: nothing invented
        p = next(r for r in out['datasets']['players']['rows'] if r['id'] == 1)
        self.assertEqual((p['elite'], p['elite_label'], p['elite_reason'], p['elite_watch']), (None, None, None, None))
        self.assertEqual((out['elite_meta']['available'], out['datasets']['elite_history']['rows'], out['elite_squad_template']),
                         (False, [], None))
        self.assertEqual(out['result_version'], engine.RESULT_VERSION)
        agg = agg_of({5: {'all': tier(100, {1: counts(20), 2: counts(50)})}, 6: {'all': tier(100, {1: counts(30), 2: counts(40)})}},
                     size=100)
        inp['elite'] = {'aggregate': agg, 'sync': {'last_success_utc': '2026-12-01T11:00:00Z'}, 'status_text': None}
        out = engine.compute(inp)
        rows = {r['id']: r for r in out['datasets']['players']['rows']}
        self.assertEqual((rows[1]['elite_label'], rows[1]['elite']['all']['own'], rows[2]['elite_label']), ('Rising', 30.0, 'Core, falling'))
        self.assertEqual(rows[3]['elite'], None)
        self.assertIn('flag', rows[3]['elite_watch'])                     # the watch needs elite ownership: now known (0%)
        self.assertEqual(out['elite_meta']['watch']['ownership_gw'], 6)
        hist_rows = out['datasets']['elite_history']['rows']
        self.assertEqual(sorted((r['gw'], r['id']) for r in hist_rows), [(5, 1), (5, 2), (6, 1), (6, 2)])
        self.assertEqual(out['elite_meta']['latest_gw'], 6)
        json.dumps(out['elite_meta'], allow_nan=False)
        json.dumps(out['datasets']['elite_history'], allow_nan=False)
        inp['elite']['aggregate'] = agg_of({6: {'all': tier(100, {1: counts(30)})}}, size=100, coverage={6: 0.5})
        out = engine.compute(inp)                                          # only a partial gameweek: no labels, no watch
        p = next(r for r in out['datasets']['players']['rows'] if r['id'] == 1)
        self.assertEqual((p['elite'], p['elite_watch'], out['elite_meta']['available']), (None, None, False))
        h = out['datasets']['elite_history']['rows']
        self.assertEqual([(r['gw'], r['labelled'], r['elite_label'], r['coverage']) for r in h], [(6, False, None, 0.5)])
        self.assertIn('Partial gameweek: 50%', h[0]['elite_reason'])

    def test_fetch_inputs_waits_for_the_sync_and_reads_the_copy(self):
        v = tempfile.mkdtemp(prefix='fpl-elite-fi-')
        self.addCleanup(shutil.rmtree, v, True)
        b, fx, hist = TH.season_world()
        ans = {'bootstrap-static/': b, 'fixtures/': fx}
        ans.update({f'element-summary/{i}/': {'history': h} for i, h in hist.items()})
        seen = []

        def sync(season):
            import threading
            seen.append(season)
            d = E.elite_dir(v, season)
            os.makedirs(d, exist_ok=True)
            with open(os.path.join(d, 'elite.json'), 'w', encoding='utf-8') as fh:
                json.dump(agg_of({6: {'all': tier(10, {1: counts(5)})}}, size=10), fh)
            t = threading.Thread(target=lambda: None)
            t.start()
            return t
        inp = engine.fetch_inputs(T.FakeClient(ans), dict(config.DEFAULTS, entry_id=1), vdir=v, elite_sync=sync)
        self.assertEqual(seen, [inp['gs']['season']])
        self.assertEqual(inp['elite']['aggregate']['panel']['size'], 10)


class RealSample(unittest.TestCase):
    """The collector's real aggregate of the top 50 managers (GW1-12, measured 30 Nov 2026) on the saved bootstrap."""

    @classmethod
    def setUpClass(cls):
        with open(SAMPLE, encoding='utf-8') as fh:
            cls.agg = json.load(fh)
        with open(os.path.join(HERE, 'snapshot', 'data', 'bootstrap.json'), encoding='utf-8') as fh:
            cls.b = json.load(fh)
        rows = [{'id': e['id']} for e in cls.b['elements']]
        cls.rows = rows
        cls.out = E.compute({'aggregate': cls.agg, 'sync': {}, 'status_text': None}, cls.b, {},
                            {'results_through': 12, 'squads_gw': 12, 'decision_gw': 13, 'season': '2026-27'}, rows, now=lambda: NOW)

    def test_summary_text(self):
        text = E.summary_text(self.rows, self.out['meta'])
        self.assertIn('top 15 by ownership at GW12:', text)
        self.assertIn('biggest risers at GW12:', text)
        self.assertIn('watch for the GW13 deadline (0 flagged)', text)
        self.assertIn('the top 50 managers; as of the GW12 deadline', text)

    def test_shapes_labels_and_template(self):
        m = self.out['meta']
        self.assertEqual((m['available'], m['latest_gw'], m['latest_coverage'], m['panel']['size']), (True, 12, 1.0, 50))
        self.assertEqual({t: v['members'] for t, v in m['tiers'].items() if not t.endswith('_prev')},
                         {'all': 50, 'top1000': 50, 'top100': 50, 'proven_top1k_x1': 1, 'proven_top10k_x2': 2, 'proven_top100k_x3': 8})
        labs = [r['elite_label'] for r in self.rows if r.get('elite_label')]
        self.assertTrue({'Core', 'Rising'} <= set(labs))
        t = self.out['template']
        self.assertEqual([p['pos'] for p in t['players']], ['GKP'] * 2 + ['DEF'] * 5 + ['MID'] * 5 + ['FWD'] * 3)
        self.assertTrue(all(t['players'][i]['own'] >= t['players'][i + 1]['own'] for i in (0, 2, 3, 4, 5)))
        core = [r for r in self.rows if r.get('elite_label') == 'Core']
        self.assertTrue(all(r['elite']['all']['own'] >= 30 for r in core))
        self.assertEqual(set(self.out['history'][0]), {'id', 'player', 'team', 'pos', 'gw', 'coverage', 'labelled', 'elite',
                                                       'elite_label', 'elite_reason'})
        self.assertEqual(sorted({r['gw'] for r in self.out['history']}), list(range(1, 13)))

    def test_no_names_anywhere(self):
        text = json.dumps({'meta': self.out['meta'], 'history': self.out['history'], 'template': self.out['template']})
        for k in ('player_name', 'entry_name', 'manager_name', 'team_name'):
            self.assertNotIn(k, text)
        with open(SAMPLE, encoding='utf-8') as fh:
            raw = fh.read()
        self.assertNotIn('player_name', raw)
        self.assertNotIn('entry_name', raw)


if __name__ == '__main__':
    unittest.main()

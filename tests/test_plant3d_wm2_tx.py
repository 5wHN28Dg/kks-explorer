"""Milestone WM2 (docs/plant3d/REALISM.md §2.23–§2.24): replacing condenser pressure transmitter 2 (HW3's leftover).
The sixth hidden cause, the failed sensor module (the output at NAMUR NE 43's low alarm current, HART reporting a
sensor failure), weighed by a value at 0 in every earlier scenario; put right only by a new transmitter whose range is
set from the data sheet; the job that finds it, has the storekeeper issue the spare against the work order, replaces
it and makes the loop check; the service file's diagnosis data; the day's forks (plant3d-v2.json) with the spare on
the shelf and without it (the look-alike refused, the spare ordered and delivered across jumps)."""
import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, 'tools', 'plant3d'))

from ref import plant3d as P  # noqa: E402
from ref import plant3d_hands as H  # noqa: E402
from ref import plant3d_service as SV  # noqa: E402
import train_hands  # noqa: E402

DATA = os.path.join(ROOT, 'data', 'plant3d')
CP2 = '30MAG10CP002'
SWAP_ACTS = ('disconnect_dmm', 'disconnect_hart', 'lift_wires', 'shut_root', 'shut_block', 'crack_vent', 'remove_tx',
             'fit_tx')
CAUSES = ('drift', 'loose', 'blocked', 'passing', 'wet', 'failed')
NEW = {'cpt2_sensor_module_fail': 0, 'cpt2_flange_bolts_off': 0, 'cpt2_electronics_urv': 120}


def files():
    return P.load_dir(DATA)


class Failed(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.F = files()
        cls.b = P.check_files(cls.F)
        cls.ix = cls.b.model.index

    def val(self, e, name):
        return e.cur[self.ix[name]]

    def put(self, e, **states):
        for k, v in states.items():
            e.cur[self.ix[k]] = v

    def made(self, **more):
        """The cold plant with the condenser at 40 kPa(a), the communicator and the multimeter on, the cover off, the
        sensor failed (and `more`), after three steps."""
        e = P.Engine(self.b, 'cold_iron')
        e.step(2)
        e.cur[self.ix['cond_p']] = 40
        st = dict(cpt2_terminal_block_dmm=1, cpt2_terminal_block_hart=1, cpt2_cover_back_off=1,
                  cpt2_sensor_module_fail=1)
        st.update(more)
        self.put(e, **st)
        e.step(3)
        return e

    def test_the_low_alarm_current_and_the_status(self):
        """The output at 3.6 mA (NE 43: at most 3.6), the AO and the multimeter read it, the screen shows what it
        stands for (far below range), HART's status says the sensor failed; the job's decision sees it."""
        e = self.made()
        self.assertEqual(self.val(e, 'cpt2_ma_tx'), 3.6)
        self.assertEqual(H.shown(e, 'cpt2_ao', e.cur), 3.6)
        self.assertEqual(H.shown(e, 'cpt2_dmm', e.cur), 3.6)
        self.assertEqual(H.shown(e, 'cpt2_status', e.cur), 1)
        self.assertAlmostEqual(self.val(e, 'cond_p2'), -3.0, places=9)
        self.assertEqual((self.val(e, 'cpt2_failed_seen'), self.val(e, 'cpt2_alive')), (1, 0))
        # a sound transmitter: status 0, alive
        e = self.made(cpt2_sensor_module_fail=0)
        self.assertEqual(H.shown(e, 'cpt2_status', e.cur), 0)
        self.assertEqual(self.val(e, 'cpt2_alive'), 1)

    def test_only_a_new_transmitter_with_its_range_cures_it(self):
        fixes = {'trim': {'cond_p2_trim': 1.5}, 'tighten': {'cpt2_terminal_block_loose': 0},
                 'blow': {'cpt2_manifold_block': 0}, 'shut_test': {'cpt2_manifold_pass': 0},
                 'dry': {'cpt2_terminal_block_wet': 0, 'cpt2_cable_gland_worn': 0}}
        for name, fix in fixes.items():
            e = self.made(cpt2_cover_back_off=0, cpt2_terminal_block_dmm=0, cpt2_terminal_block_hart=0, **fix)
            e.step(2)
            self.assertEqual(self.val(e, 'cpt2_sound'), 0, name)
        e = self.made(cpt2_cover_back_off=0, cpt2_terminal_block_dmm=0, cpt2_terminal_block_hart=0, **NEW)
        e.step(2)
        self.assertEqual(self.val(e, 'cpt2_sound'), 1)
        # the new one as the factory ships it (its range the sensor's limit, 248 kPa): not sound, and the screen
        # reads the condenser low by the ratio of the spans
        e = self.made(cpt2_cover_back_off=0, cpt2_terminal_block_dmm=0, cpt2_terminal_block_hart=0,
                      **dict(NEW, cpt2_electronics_urv=248))
        e.step(2)
        self.assertEqual(self.val(e, 'cpt2_sound'), 0)
        self.assertAlmostEqual(self.val(e, 'cond_p2'), self.val(e, 'cond_p2_tx') * 120 / 248, places=6)
        # unbolted: not sound
        e = self.made(cpt2_cover_back_off=0, cpt2_terminal_block_dmm=0, cpt2_terminal_block_hart=0,
                      **dict(NEW, cpt2_flange_bolts_off=1))
        e.step(2)
        self.assertEqual(self.val(e, 'cpt2_sound'), 0)

    def test_the_root_valve_cuts_the_transmitter_off(self):
        """(2026-11-29, the review of the trainee video) The readings follow the valves actually shut: with the
        root valve shut the transmitter holds what it saw (the condenser moving on), vented it reads the air's, and
        it goes back to the process only once the root valve is open again (the manifold's block valve open
        throughout); a transmitter left with its root valve shut is not sound."""
        e = self.made(cpt2_sensor_module_fail=0)
        self.put(e, cpt2_manifold_root=1)
        e.step(2)           # (a hold reads its `when` as the step before left it: held from the next step)
        held = self.val(e, 'cond_p2_tx')
        e.cur[self.ix['cond_p']] = 20
        e.step(2)
        self.assertAlmostEqual(self.val(e, 'cond_p2_tx'), held, places=6)
        self.put(e, cpt2_drain_vents_open=1)
        e.step(2)
        self.put(e, cpt2_drain_vents_open=0)
        e.step(2)
        self.assertAlmostEqual(self.val(e, 'cond_p2_tx'), 101.3, places=6)     # the vent's air kept
        e.cur[self.ix['cond_p']] = 20
        self.put(e, cpt2_manifold_root=0)
        e.step(3)
        self.assertAlmostEqual(self.val(e, 'cond_p2_tx'), self.val(e, 'cond_p') + 0.1, places=1)
        self.put(e, cpt2_cover_back_off=0, cpt2_terminal_block_dmm=0, cpt2_terminal_block_hart=0, cpt2_manifold_root=1)
        e.step(2)
        self.assertEqual(self.val(e, 'cpt2_sound'), 0)
        self.assertEqual(self.val(e, 'cpt2_flow'), 0)      # (and no air in through a passing test valve: cut off)

    def test_the_range_set_reads_true(self):
        """A new transmitter with the data sheet's range (120 kPa) shows the condenser's pressure as the
        commissioned one does (to rounding); the old one's 0 is the data sheet's (every earlier value: that node)."""
        e = self.made(**NEW)
        self.assertAlmostEqual(self.val(e, 'cond_p2'), self.val(e, 'cond_p2_tx'), places=6)
        self.assertEqual(self.val(e, 'cpt2_rng_ok'), 1)
        vals = {x[0]: x[1] for x in self.b.model.values}
        self.assertEqual(vals['cpt2_ma_s2'], {'select': 'cpt2_rng_on', 'cases': ['cpt2_ma_s', 'cpt2_ma_sf']})

    def test_the_hand_actions(self):
        """The removal's needs in order, the fitting's part, the range's input."""
        hands = {(h['kks'], h['action']): h for h in self.b.model.hands}
        rm, fit, rng = hands[(CP2, 'remove_tx')], hands[(CP2, 'fit_tx')], hands[(CP2, 'set_range')]
        self.assertEqual([n for n, _ in rm['needs']], ['cpt2_terminal_block_lift', 'cpt2_no_leads',
                                                       'cpt2_manifold_root', 'cpt2_manifold_shut',
                                                       'cpt2_drain_vents_open'])
        # (2026-11-29) the root valve: shut by hand, opened again only with the vent shut and the transmitter on
        self.assertEqual(hands[(CP2, 'shut_root')]['set'], {'cpt2_manifold_root': 1})
        self.assertEqual([n for n, _ in hands[(CP2, 'open_root')]['needs']], ['cpt2_shut', 'cpt2_bolted'])
        self.assertEqual(fit['part'], train_hands.SPARE)
        self.assertEqual(fit['set']['cpt2_electronics_urv'], 248)
        self.assertEqual((rng['input'], rng['range']), ('cpt2_electronics_urv', [1, 248]))
        stores = json.loads(self.F['stores.json'].decode())
        a3 = next(p for p in stores['parts'] if p['id'] == train_hands.SPARE)
        self.assertEqual([x['part'] for x in a3['looks_like']], [train_hands.LOOKALIKE])


class MeterWords(unittest.TestCase):
    """(2026-11-29, REALISM.md §2.25) The service file's meters' `flag` (the device status as words) and `invalid`
    (the PV with the sensor failed) as the app shows them, and the validator's rules for both."""

    def test_the_file_and_its_rules(self):
        import copy
        rd = lambda rel: json.load(open(os.path.join(DATA, rel), encoding='utf-8'))
        s, w = rd('service/pressure_transmitter.json'), rd('workshop/pressure_transmitter.json')
        tools = {t['id'] for t in rd('tools.json')['tools']}
        mt = {m['id']: m for m in s['meters']}
        self.assertEqual(mt['$_status']['flag'], ['No fault reported', 'Sensor failure'])
        self.assertEqual(mt['$_status']['title'], 'HART: device status')
        self.assertEqual(mt['$_pv']['invalid'][0], '$_sensor_module_fail')
        rel = 'service/pressure_transmitter.json'
        for bad, code in ((('$_status', 'flag', ['only one']), 'bad_type'),
                          (('$_status', 'flag', ['', 'x']), 'bad_value'),
                          (('$_pv', 'invalid', ['$_nothing', 'words']), 'bad_ref'),
                          (('$_pv', 'invalid', '$_sensor_module_fail'), 'bad_type'),
                          (('$_pv', 'shown_as', 1), 'unknown_key')):
            s2 = copy.deepcopy(s)
            next(m for m in s2['meters'] if m['id'] == bad[0])[bad[1]] = bad[2]
            with self.assertRaises(P.FormatError) as cm:
                SV.check(s2, w, tools, rel)
            self.assertEqual(cm.exception.code, code, (bad, str(cm.exception)))
        # the debrief's words for the two tests of the failed sensor (they ruled it out, or showed it)
        titles = {t.get('meter'): t['title'] for t in s['tests']}
        self.assertEqual(titles['$_ao'], 'The output the transmitter reports, compared with the low alarm current')
        self.assertEqual(titles['$_status'], 'The HART device status, checked for a sensor failure')
        self.assertEqual(next(c for c in s['causes'] if c['id'] == 'failed')['bench'], 'sensor_failed')


class Weights(unittest.TestCase):
    def test_draws(self):
        F = files()
        b = P.check_files(F)
        from ref.plant3d_world import draw, stream, TAGS, world_seed
        for rel in sorted(F):
            if not rel.startswith('scenarios/') or 'cond_p2_low' not in F[rel].decode():
                continue
            sid = rel.split('/')[1][:-5]
            e = P.Engine(b, sid)
            w = e.cur[b.model.index[train_hands.W_FAIL]]
            self.assertEqual(w, 1 if sid in ('shift_fail', 'shift_nospare', 'shift_fail_absent') else 0, sid)
        for sid in ('shift_fail', 'shift_nospare', 'shift_fail_absent'):
            sc = json.loads(F[f'scenarios/{sid}.json'].decode())
            _, r = draw(stream(world_seed(sc), TAGS['causes'], 'cond_p2_low'))
            self.assertEqual(CAUSES[(r * 6) >> 24], 'failed', sid)
        self.assertEqual(json.loads(F['scenarios/shift_nospare.json'].decode())['stock'], {train_hands.SPARE: 0})
        self.assertEqual(json.loads(F['scenarios/shift_fail_absent.json'].decode())['staff']['absent'], ['store1'])


class Diagnosis(unittest.TestCase):
    def test_cause_test_fix_part(self):
        F = files()
        s = json.loads(F['service/pressure_transmitter.json'].decode())
        ws = json.loads(F['workshop/pressure_transmitter.json'].decode())
        tools = {t['id'] for t in json.loads(F['tools.json'].decode())['tools']}
        SV.check(s, ws, tools, 'service/pressure_transmitter.json')     # every cause shown and fixed
        self.assertEqual([c['id'] for c in s['causes']], list(CAUSES))
        self.assertEqual([x[1] for x in s['fixes'] if 'failed' in x[1]], [['failed']])
        self.assertEqual([x[0] for x in s['fixes'] if 'failed' in x[1]], ['fit_tx'])
        self.assertIn(['fit_tx', train_hands.SPARE, 'A complete pressure transmitter, range 3 (WDP-PT-UNIT-A3)'],
                      s['parts'])
        self.assertEqual(sorted(t['meter'] for t in s['tests'] if 'failed' in t['shows']), ['$_ao', '$_status'])


class Job(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tasks = {t['id']: t for t in json.loads(files()['staff.json'].decode())['tasks']}

    def test_lengths_and_the_way_to_the_replacement(self):
        main = self.tasks['job_cond_p2_fix']['steps']
        self.assertEqual(len(main), 64)
        # the decision after the readings: alive goes on at once, else to the last step, the replacement's choice
        i = next(k for k, s in enumerate(main) if s.get('wait', {}).get('until') == 'cpt2_alive')
        self.assertEqual(main[i]['wait']['else'], len(main) - 1)
        self.assertEqual(main[-1], {'choose': [[1, train_hands.TX]]})
        self.assertEqual(main[-2], {'choose': [[1, train_hands.END]]})       # the job's end, never into the last
        for t in (train_hands.TX, train_hands.FIT, train_hands.END, train_hands.ISSUE, train_hands.SWAP,
                  train_hands.SEEN):
            self.assertLessEqual(len(self.tasks[t]['steps']), 64, t)
            self.assertEqual(self.tasks[t]['work'], 'wo_cond_p2_fix', t)

    def test_order(self):
        tx = self.tasks[train_hands.TX]['steps']
        spare = [train_hands.SPARE, '$']
        # (part 4, REALISM.md §2.24) the replacement touches nothing of the plant: every hand action is the swap's,
        # and every way to the swap is a wait for the spare issued against the order, right before its choice
        self.assertFalse([s for s in tx if 'hand' in s])
        to_swap = [k for k, s in enumerate(tx) if s.get('choose') == [[1, train_hands.SWAP]]]
        self.assertEqual(len(to_swap), 3)
        for k in to_swap:
            self.assertEqual(tx[k - 1]['wait']['issued'], spare, k)
        # the first hour's wait, then held for parts: another hour for a slow issue (no second call before it), then
        # a spare on the shelf, the second call, and the counter until it is issued (no minutes)
        order = [next(iter(s)) for s in tx]
        first_call = order.index('call')
        self.assertEqual(tx[to_swap[0] - 1]['wait']['minutes'], 60)
        held = tx[to_swap[0] - 1]['wait']['else']
        self.assertEqual(tx[held], {'say': 'held_for_parts', 'to': 'maint_sup'})
        self.assertEqual(tx[held + 1]['wait']['issued'], spare)
        second_call = order.index('call', first_call + 1)
        self.assertLess(to_swap[1], second_call)
        self.assertIn({'wait': {'until': 'cpt2_spare_shelf'}}, tx[to_swap[1]:second_call])
        self.assertEqual(tx[second_call - 1], {'wait': {'until': 'cpt2_wo_open'}})    # (issued only against an open one)
        self.assertEqual(tx[to_swap[2] - 1], {'wait': {'issued': spare}})
        sw = self.tasks[train_hands.SWAP]['steps']
        order = [s.get('hand') or next(iter(s)) for s in sw]
        first = order.index
        for a, b in (('disconnect_dmm', 'lift_wires'), ('lift_wires', 'shut_root'), ('shut_root', 'shut_block'),
                     ('shut_block', 'crack_vent'),
                     ('crack_vent', 'remove_tx'), ('remove_tx', 'fit_tx')):
            self.assertLess(first(a), first(b), (a, b))
        self.assertEqual(sw[-1], {'choose': [[1, train_hands.FIT]]})
        self.assertEqual(sw[0], {'go': train_hands.STORE_FRONT})       # (the spare collected, after a night's hold too)
        fs = self.tasks[train_hands.FIT]['steps']
        hands = [s.get('hand') for s in fs]
        self.assertLess(hands.index('set_range'), hands.index('loop_test'))
        self.assertLess(hands.index('open_root'), hands.index('open_block'))     # (the process back before the PV)
        self.assertLess(hands.index('open_block'), hands.index('set_range'))
        self.assertEqual(next(s for s in fs if s.get('hand') == 'set_range')['value'], 120)
        self.assertEqual([s['value'] for s in fs if s.get('hand') == 'loop_test'], list(train_hands.LOOP_CHECK))
        iss = self.tasks[train_hands.ISSUE]['steps']
        # the ledger first: a spare issued against the order already goes to the note, never a second issue
        self.assertEqual(iss[1], {'wait': {'issued': spare, 'fitting': True, 'minutes': 1, 'else': 3}})
        # the technician's own waits count the issued parts alone: somebody else's fitting never sends them to the swap
        self.assertFalse([s for s in tx if 'wait' in s and 'fitting' in s['wait']])
        self.assertEqual(len([s for s in tx if 'wait' in s and s['wait'].get('issued') == spare]), 3)
        self.assertEqual(iss[2], {'choose': [[1, train_hands.SEEN]]})
        # an order never opened goes through the checks too (it may open on the way to the counter)
        self.assertEqual(iss[0], {'wait': {'until': 'cpt2_wo_open', 'minutes': 120, 'else': 1}})
        self.assertEqual(iss[3], {'wait': {'until': 'cpt2_sensor_module_fail', 'minutes': 1, 'else': 5}})
        self.assertEqual(iss[4], {'choose': [[1, train_hands.ISSUE_DO]]})
        self.assertEqual(iss[5], {'choose': [[1, train_hands.SEEN]]})
        do = self.tasks[train_hands.ISSUE_DO]['steps']
        self.assertEqual(do[0], {'issue': train_hands.SPARE, 'qty': 1, 'for': '$', 'else': 1})
        self.assertEqual(do[-1], {'order': train_hands.SPARE})
        self.assertEqual(self.tasks[train_hands.SWAP]['steps'][3]['hand'], 'open_cover')
        # only the storekeeper issues (the validator's authority rule): the issue task is called for the store role
        self.assertTrue(all(s['call']['role'] == 'store' for s in tx if 'call' in s))


class Forks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(ROOT, 'ref', 'vectors', 'plant3d-v2.json'), encoding='utf-8') as f:
            cls.forks = {x['id']: x for x in json.load(f)['day']['forks']}

    def hands(self, fork, how='done'):
        return [x[3] for x in self.forks[fork]['events'] if x[1] == 'hand' and x[2] == CP2 and x[6] == how]

    def test_failed(self):
        ev = self.forks['npc_hands_failed']['events']
        self.assertIn(['cause', 'cond_p2_low', 'failed'], [x[1:] for x in ev])
        h = self.hands('npc_hands_failed')
        for a in ('remove_tx', 'fit_tx', 'land_wires', 'open_block', 'set_range'):
            self.assertIn(a, h)
        self.assertLess(h.index('remove_tx'), h.index('fit_tx'))
        self.assertLess(h.index('set_range'), h.index('loop_test'))
        issues = [x[1:] for x in ev if x[1] == 'issue']
        self.assertEqual(issues, [['issue', 'pt_unit_a3', 1, 'wo_cond_p2_fix', 'store1', 'done', []]])
        self.assertEqual(len([x for x in ev if x[1] == 'repair' and x[2] == 'cond_p2_low']), 1)
        first = next(i for i, x in enumerate(ev) if x[1] == 'hand' and x[3] == 'loop_test')
        loop = [x[4] for x in ev[first:] if x[1] == 'read' and x[3] == CP2 and x[4] in (0, 30, 60, 90, 120)]
        self.assertEqual(loop, [0, 30, 60, 90, 120])

    def test_nospare(self):
        ev = self.forks['npc_hands_nospare']['events']
        # (part 4) the look-alike the trainer hands over is never offered: the job waits for the spare it needs, and
        # the plant is touched only after the delivery and the issue
        self.assertFalse([x for x in ev if x[1] == 'hand' and x[3] == 'fit_tx' and x[6] == 'refused'])
        k_del = next(k for k, x in enumerate(ev) if x[1] == 'delivery' and x[3] == 'pt_unit_a3')
        k_iss = next(k for k, x in enumerate(ev) if x[1] == 'issue' and x[2] == 'pt_unit_a3' and x[6] == 'done')
        k_off = next(k for k, x in enumerate(ev) if x[1] == 'hand' and x[2] == CP2 and x[3] in SWAP_ACTS)
        self.assertLess(k_del, k_iss)
        self.assertLess(k_iss, k_off)
        self.assertEqual(self.hands('npc_hands_nospare').count('fit_tx'), 1)
        self.assertEqual(len([x for x in ev if x[1] == 'repair' and x[2] == 'cond_p2_low']), 1)

    def test_absent(self):
        """(part 4) The storekeeper absent: nobody issues the spare; the job is held for parts, the old transmitter not
        taken off (none of the swap's actions: only the readings' before it), its permit accepted with the lock on as a
        held job's."""
        f = self.forks['npc_hands_absent']
        ev = f['events']
        self.assertFalse([x for x in ev if x[1] == 'hand' and x[2] == CP2 and x[3] in SWAP_ACTS])
        self.assertTrue([x for x in ev if x[1] == 'hand' and x[2] == CP2 and x[3] == 'open_cover'])   # (the readings')
        self.assertFalse([x for x in ev if x[1] == 'issue'])
        self.assertIn(['ic1', 'job_cond_p2_fix_tx', 'held'], [x[2:5] for x in ev if x[1] == 'task'])
        self.assertNotIn(['ic1', 'job_cond_p2_fix_tx', 'abandoned'], [x[2:5] for x in ev if x[1] == 'task'])
        self.assertEqual(f['end']['permits'].get('wo_cond_p2_fix'), 5)


class SlowStorekeeper(unittest.TestCase):
    """(part 4) A storekeeper slow to the first call gets the second one too (the held job's): however many issue
    tasks wait in their queue, one spare is issued against the order; the others find it in the ledger."""

    def test_two_calls_one_spare(self):
        self.assertEqual(self.spares(P.check_dir(DATA)), 1)

    def test_a_call_after_the_fitting_issues_none(self):
        """A call kept until the storekeeper's duty (or held up) that comes after the fitting: the ledger is empty
        then, the failed sensor gone; no second spare."""
        b = P.check_dir(DATA)
        e = P.Engine(b, 'shift_fail')
        while e.step_no < 40000 and not any(x[1] == 'hand' and x[3] == 'fit_tx' and x[6] == 'done' for x in e.events):
            e.step()
        self.assertTrue(e.staff.assign(['store'], train_hands.ISSUE, 2, None, 'wo_cond_p2_fix', None, None))
        for _ in range(3000):
            e.step()
        done = [x for x in e.events if x[1] == 'issue' and x[2] == train_hands.SPARE and x[6] == 'done']
        self.assertEqual(len(done), 1, done)
        self.assertTrue(any(x[1] == 'task' and x[3] == train_hands.SEEN and x[4] == 'done' for x in e.events))

    def test_a_call_during_the_fitting_issues_none(self):
        """A call taken while the new transmitter is being fitted (ten minutes: the fitting takes the spare from the
        work's issued parts when it starts, the failed sensor is gone only when it ends): the storekeeper's wait
        counts the part the fitting holds ("fitting"), so no second spare. A wait without the key counts the issued
        parts alone (as the technician's own do): with the issue task's wait so, a second one is issued."""
        self.assertEqual(self.during(P.check_dir(DATA)), 1)
        F = P.load_dir(DATA)
        st = json.loads(F['staff.json'])
        t = next(x for x in st['tasks'] if x['id'] == train_hands.ISSUE)
        self.assertIs(t['steps'][1]['wait'].pop('fitting'), True)
        F['staff.json'] = json.dumps(st).encode()
        self.assertEqual(self.during(P.check_files(F)), 2)

    def during(self, b):
        e = P.Engine(b, 'shift_fail')
        seen = False
        while e.step_no < 40000:          # to the fitting's start: the spare issued, then gone from the ledger
            e.step()
            seen = seen or any(x[1] == 'issue' and x[6] == 'done' for x in e.events)
            if seen and not e.issued.get('wo_cond_p2_fix'):
                break
        self.assertTrue(seen and e.step_no < 40000)
        self.assertEqual(e.cur[b.model.index['cpt2_sensor_module_fail']], 1)
        self.assertEqual([v[6] for v in e.busy.values() if v[1] == 'fit_tx'], ['wo_cond_p2_fix'])
        for _ in range(100):
            e.step()
        self.assertTrue(e.staff.assign(['store'], train_hands.ISSUE, 2, None, 'wo_cond_p2_fix', None, None))
        for _ in range(6000):
            e.step()
        self.assertEqual(e.cur[b.model.index['cpt2_sensor_module_fail']], 0)      # (the fitting went through)
        return len([x for x in e.events if x[1] == 'issue' and x[2] == train_hands.SPARE and x[6] == 'done'])

    def test_the_old_issue_task_issued_two(self):
        """The same with the issue task as it was before part 4 (no ledger check): the test sees the double issue."""
        F = P.load_dir(DATA)
        st = json.loads(F['staff.json'])
        t = next(x for x in st['tasks'] if x['id'] == train_hands.ISSUE)
        t['steps'] = [{'wait': {'until': 'cpt2_wo_open', 'minutes': 120, 'else': 2}},
                      {'issue': train_hands.SPARE, 'qty': 1, 'for': '$', 'else': 2}, {'work': 1, 'anim': 'write'},
                      {'order': train_hands.SPARE}]
        F['staff.json'] = json.dumps(st).encode()
        self.assertGreaterEqual(self.spares(P.check_files(F)), 2)

    def spares(self, b):
        e = P.Engine(b, 'shift_fail')
        while e.step_no < 30000 and not any(x[1] == 'call' and x[4] == train_hands.ISSUE for x in e.events):
            e.step()
        for _ in range(2):          # (two more calls while the first may still be pending)
            self.assertTrue(e.staff.assign(['store'], train_hands.ISSUE, 2, None, 'wo_cond_p2_fix', None, None))
        while e.step_no < 40000 and not any(x[1] == 'hand' and x[3] == 'fit_tx' and x[6] == 'done'
                                            for x in e.events):
            e.step()
        self.assertTrue(any(x[1] == 'hand' and x[3] == 'fit_tx' and x[6] == 'done' for x in e.events))
        return len([x for x in e.events if x[1] == 'issue' and x[2] == train_hands.SPARE and x[6] == 'done'])


if __name__ == '__main__':
    unittest.main()

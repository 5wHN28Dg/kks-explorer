"""The game's fixes after the trainee video's review (docs/plant3d/REALISM.md §2.26, 2026-11-29), in the reference:
- the long wait for parts (the user's decision, "Hand back, ops keep it isolated"): the technician's lock off, the
  shift supervisor's on, the channel kept inhibited, the permit handed back; a jump passes; the spare's delivery asks
  for a new permit, which is accepted, and the job is put right;
- work orders before permits: no NPC asks for a permit before the work's order is planned;
- an I&C work's JSA is the I&C maintenance supervisor's, with the live-loop hazard and not the voltage tester's;
- a part drawn by mistake returned over the counter (the input `return_part`).
Each test fails on main before these fixes (the hand-back, the person discipline, the notify steps, the input)."""
import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from ref import plant3d as P  # noqa: E402

DATA = os.path.join(ROOT, 'data', 'plant3d')
WORK = 'wo_cond_p2_fix'
ISO = 'iso_cond_p2'
VECTORS = os.path.join(ROOT, 'ref', 'vectors', 'plant3d-v2.json')


def bundle():
    if not hasattr(bundle, 'b'):
        bundle.b = P.check_dir(DATA)
    return bundle.b


def v2():
    """The first train's day and its forks (ref/make_plant3d_vectors.py, replayed bit for bit by the app's engine)."""
    if not hasattr(v2, 'day'):
        with open(VECTORS, encoding='utf-8') as f:
            v2.day = json.load(f)['day']
    return v2.day


def fork(fid):
    return next(f for f in v2()['forks'] if f['id'] == fid)


def first(ev, pred, after=0):
    return next((i for i, x in enumerate(ev) if i >= after and pred(x)), None)


def is_sup(p):
    return isinstance(p, str) and p.endswith('_sup')


class HoldForParts(unittest.TestCase):
    """The fork npc_hands_nospare (shift_nospare: the sensor failed, no spare on the shelf, ordered for 42 days)."""

    @classmethod
    def setUpClass(cls):
        cls.ev = fork('npc_hands_nospare')['events']

    def permit(self, action, after=0, person=None):
        return first(self.ev, lambda x: x[1] == 'permit' and x[2] == WORK and x[3] == action and x[5] == 'done'
                     and (person is None or x[4] == person), after)

    def test_handed_back_with_operations_lock_on(self):
        ev = self.ev
        hb = self.permit('handback')
        self.assertIsNotNone(hb, 'the job was never handed back for parts')
        self.assertEqual(ev[hb][4], 'ic1')
        # the supervisor's lock went on first, then the technician's came off (a handover's order), both before it
        sup = first(ev, lambda x: x[1] == 'lock' and x[2] == WORK and x[5] == 'done' and is_sup(x[4]))
        tech = first(ev, lambda x: x[1] == 'unlock' and x[2] == WORK and x[4] == 'ic1' and x[5] == 'done')
        self.assertIsNotNone(sup)
        self.assertIsNotNone(tech)
        self.assertLess(sup, tech)
        self.assertLess(tech, hb)
        # from the hand-back to the new permit's request the point holds operations' locks only, and always one (the
        # isolation complete: the channel stays voting tripped, inhibited); a shift change hands them over
        rq = self.permit('request', hb)
        self.assertIsNotNone(rq)
        held = {ev[sup][4]}
        for x in ev[sup + 1:rq]:
            if x[1] in ('lock', 'unlock', 'remove_lock') and x[2] == WORK and x[5] == 'done':
                if x[1] == 'lock':
                    held.add(x[4])
                else:
                    held.discard(x[4] if x[1] == 'unlock' else x[7])
                if ev.index(x) > hb:
                    self.assertTrue(held, f'{x}: the transmitter left unisolated while it waits for parts')
                    self.assertTrue(all(is_sup(h) for h in held), (x, held))
        self.assertFalse([x for x in ev[hb:rq] if x[1] == 'remove_lock'], 'no lock removed by authority')

    def test_a_jump_passes_and_the_delivery_asks_for_a_new_permit(self):
        ev = self.ev
        hb = self.permit('handback')
        self.assertIsNotNone(first(ev, lambda x: x[1] == 'jump' and 'done' in x, hb), 'no jump while handed back')
        dl = first(ev, lambda x: x[1] == 'delivery' and x[3] == 'pt_unit_a3', hb)
        self.assertIsNotNone(dl)
        rq = self.permit('request', dl)
        self.assertIsNotNone(rq, 'no new permit asked for once the spare came')
        self.assertEqual(ev[rq][4], 'ms_ic')
        self.assertIsNotNone(self.permit('accept', rq), 'the new permit was never accepted')
        # the technician's lock back on, then operations' off, under the new permit
        relock = first(ev, lambda x: x[1] == 'lock' and x[2] == WORK and x[4] == 'ic1' and x[5] == 'done', rq)
        free = first(ev, lambda x: x[1] == 'unlock' and x[2] == WORK and is_sup(x[4]) and x[5] == 'done', rq)
        self.assertIsNotNone(relock)
        self.assertIsNotNone(free)
        self.assertLess(relock, free)
        self.assertIsNotNone(first(ev, lambda x: x[1] == 'hand' and x[3] == 'fit_tx' and x[6] == 'done', rq))
        self.assertIsNotNone(self.permit('close', rq))


class WorkOrdersFirst(unittest.TestCase):
    """The first train's day without a trainee, and every fork: no NPC asks for a permit before its work order is
    planned; an I&C work's JSA is the I&C maintenance supervisor's."""

    def runs(self):
        yield 'day', v2()['events']
        for f in v2()['forks']:
            yield f['id'], f['events']

    def test_no_permit_before_its_work_order_is_planned(self):
        asked = 0
        for rid, ev in self.runs():
            planned = set()
            for x in ev:
                if x[1] == 'wo' and x[3] == 'plan' and x[5] == 'done':
                    planned.add(x[2])
                elif x[1] == 'wo' and x[3] in ('close', 'cancel') and x[5] == 'done':
                    planned.discard(x[2])
                elif x[1] == 'permit' and x[3] == 'request' and x[5] == 'done' and isinstance(x[4], str):
                    asked += 1
                    self.assertIn(x[2], planned, f'{rid}: {x} requested before its work order was planned')
        self.assertGreater(asked, 10)

    def test_the_i_and_c_supervisors_jsa(self):
        with open(os.path.join(DATA, 'model', 'st.json'), encoding='utf-8') as f:
            inst = {w['id'] for w in json.load(f)['works'] if w['discipline'] == 'inst'}
        seen = 0
        for rid, ev in self.runs():
            for x in ev:
                if x[1] == 'jsa' and x[2] in inst and x[6] == 'done' and isinstance(x[5], str) \
                        and x[5].startswith('ms_'):
                    seen += 1
                    self.assertEqual(x[5], 'ms_ic', f'{rid}: {x}')
        self.assertGreater(seen, 0)


class LiveLoopHazards(unittest.TestCase):
    def test_instrument_loop_jobs(self):
        with open(os.path.join(DATA, 'hse.json'), encoding='utf-8') as f:
            hse = json.load(f)
        jobs = {j['id']: j['hazards'] for j in hse['jobs']}
        for j in ('transmitter', 'vib_transmitter', 'probe_check'):
            self.assertIn('live_loop', jobs[j], j)
            self.assertNotIn('elec_shock', jobs[j], j)
        hz = {h['id']: h for h in hse['hazards']}
        self.assertNotIn('test_dead', hz['live_loop']['controls'])
        self.assertNotIn('insulated_tools', hz['live_loop']['controls'])


class ReturnPart(unittest.TestCase):
    def test_the_look_alike_returned(self):
        e = P.Engine(bundle(), 'shift_nospare')
        e.step(1)
        e.work_order(WORK, 'notify', None, [None])
        e.step(1)
        e.work_order(WORK, 'plan', None, [3])
        e.step(1)
        k = e.stores['ix']['pt_unit_a4']
        stock = e.stock[k]
        e.issue('pt_unit_a4', 1, WORK)
        e.step(1)
        self.assertEqual(e.issued.get(WORK), {'pt_unit_a4': 1})
        e.return_part('pt_unit_a4', 2, WORK)       # more than it holds
        e.return_part('pt_unit_a4', 0, WORK)       # not a quantity
        e.return_part('pt_unit_a3', 1, WORK)       # not held
        e.return_part('pt_unit_a4', 1, 'nope')     # no such work
        e.step(1)
        e.return_part('pt_unit_a4', 1, WORK)
        e.step(1)
        got = [x[1:] for x in e.events if x[1] == 'return_part']
        self.assertEqual(got, [
            ['return_part', 'pt_unit_a4', 2, WORK, None, 'refused', ['issued']],
            ['return_part', 'pt_unit_a4', 0, WORK, None, 'refused', ['qty']],
            ['return_part', 'pt_unit_a3', 1, WORK, None, 'refused', ['issued']],
            ['return_part', 'pt_unit_a4', 1, 'nope', None, 'unknown', []],
            ['return_part', 'pt_unit_a4', 1, WORK, None, 'done', []]])
        self.assertNotIn(WORK, e.issued)
        self.assertEqual(e.stock[k], stock)
        self.assertEqual(e.cur[e.ix['pt_unit_a4_stock']], float(stock))


if __name__ == '__main__':
    unittest.main()

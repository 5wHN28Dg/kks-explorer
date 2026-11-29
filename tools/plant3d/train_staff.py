"""The first train's staff (docs/PLANT3D.md §16–§17, docs/plant3d/STAFF.md; milestone S1: the operators' crews and the
technicians who take their permits): staff.json, the plant's clock and the scenario `shift_cold`, for
make_content.py.

Places and ways come from the layout (§16.2): the walking network's points are set along the plant's walkways by
hand (POINTS, EDGES); the desks, seats and doors of the control building likewise (ANCHORS); every other place is a
work place in front of a piece of equipment, where the app's walking directions end a route to it. Where each work
place stands and how long each walk is are measured on the built plant's navigation mesh by
apps/plant3d/tests/staff_layout.gd and kept in staff_layout.json beside this file; the build's test
(apps/plant3d/tests/test_staff_ways.gd) checks every way against the mesh again. After the layout changes:

    python3 tools/plant3d/train_staff.py --requests /tmp/req.json
    godot --headless --path apps/plant3d --script res://tests/staff_layout.gd -- --in=/tmp/req.json \\
        --out=$PWD/tools/plant3d/staff_layout.json
    python3 tools/plant3d/make_content.py --write

Nothing here is a real plant's organisation: roles as most combined-cycle plants have them, people by call sign."""
import json, math, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
LAYOUT = os.path.join(HERE, 'staff_layout.json')
sys.path.insert(0, HERE)
import wtp_staff  # noqa: E402  (the water treatment plant's people, milestone S3)
import camp_staff  # noqa: E402  (the camp, the bus and the full day's roles, milestone S4)

CLOCK = {'day_scale': 6, 'start': {'day': 1, 'time': '06:00'},
         'week': ['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun']}
# a lift way's nominal speed (PLANT3D §20.4, §20.12): three quarters of the cab's 0.6 m/s, for the gates and the
# dwell (at half, 0.3, the ride to the roof took 100 s against the tower's stair's 91 s: nobody would ride)
SPEEDS = {'walk': 1.3, 'stair': 0.5, 'ladder': 0.3, 'lift': 0.45, 'drive': camp_staff.DRIVE}
K = 8                       # nearest points measured for each place's way into the network
STAIR_RISE = 2.0            # a way that climbs and comes down more than this (m) is walked at stair speed

# The walking network (plant coordinates: x east, y north, z up), along the walkways the frames walk and the walking
# test use: the control building, the road round the turbine hall, the corridor between the turbine hall and the
# gas turbine hall, the auxiliaries, the CW pump house and the cooling tower's west side.
POINTS = {
    'p_cr': (-20, 0, 0), 'p_cr_e': (-13, 0, 0), 'p_cr_n': (-20, 9, 0), 'p_cr_s': (-20, -9, 0),
    'p_door': (-7, 0, 0), 'p_w20': (-5, 20, 0), 'p_w36': (-5, 36, 0), 'p_gate': (-5, -12, 0),
    'p_st_w': (3, 20, 0), 'p_st_20': (20, 20, 0), 'p_st_50': (50, 21, 0), 'p_st_e': (74, 5, 0),
    'p_st_s': (30, -20, 0), 'p_st_pit': (57, 14, 0),
    'p_e5': (87, 5, 0), 'p_e12': (87, 13, 0), 'p_e36': (87, 36, 0),
    'p_c40': (40, 36, 0), 'p_c113': (113, 40, 0), 'p_c140': (140, 36, 0), 'p_c165': (165, 36, 0),
    'p_gt_s': (40, 47, 0), 'p_gt_in': (40, 54, 0), 'p_gt_w': (12, 56, 0), 'p_gt_e': (68, 56, 0),
    'p_gt_nw': (30, 76, 0), 'p_gt_n': (24, 81, 0),
    'p_b1': (106, 12, 0), 'p_b2': (106, 0, 0), 'p_b3': (120, 0, 0), 'p_b4': (113, -11, 0), 'p_b5': (130, 0, 0),
    'p_cw_x': (137, 11, 0), 'p_cw_o': (152, 11, 0), 'p_cw_i': (152, 2, 0),
    'p_ct_n': (167, 12, 0), 'p_ct_s': (167, -18, 0),
    # up the stairs: the turbine hall's operating floor, its condenser pit, HRSG 1's drum platform, the cooling
    # tower's fan deck
    'p_st_12': (12, 16, 12), 'p_st_12e': (60, 12, 12), 'p_st_pit6': (57, 2.5, -6), 'p_h_foot': (93.5, 44.5, 0), 'p_h_30': (101.4, 52.5, 30),
    'p_ct_14': (176, -12, 14),
}
EDGES = [
    ('p_cr', 'p_cr_e'), ('p_cr', 'p_cr_n'), ('p_cr', 'p_cr_s'), ('p_cr_e', 'p_door'), ('p_door', 'p_w20'),
    ('p_door', 'p_gate'), ('p_w20', 'p_w36'), ('p_w20', 'p_st_w'), ('p_st_w', 'p_st_20'), ('p_st_20', 'p_st_50'),
    ('p_st_20', 'p_st_s'), ('p_st_50', 'p_st_pit'), ('p_st_50', 'p_st_e'), ('p_st_e', 'p_e5'), ('p_e5', 'p_e12'),
    ('p_e12', 'p_e36'), ('p_e12', 'p_b1'), ('p_w36', 'p_c40'), ('p_c40', 'p_e36'), ('p_c40', 'p_gt_s'),
    ('p_gt_s', 'p_gt_in'), ('p_gt_in', 'p_gt_w'), ('p_gt_in', 'p_gt_e'), ('p_gt_w', 'p_gt_nw'),
    ('p_gt_nw', 'p_gt_n'), ('p_e36', 'p_c113'), ('p_c113', 'p_c140'), ('p_c140', 'p_c165'),
    ('p_b1', 'p_b2'), ('p_b2', 'p_b3'), ('p_b3', 'p_b4'), ('p_b3', 'p_b5'), ('p_b5', 'p_cw_x'),
    ('p_cw_x', 'p_cw_o'), ('p_cw_o', 'p_cw_i'), ('p_cw_o', 'p_c140'), ('p_c165', 'p_ct_n'), ('p_ct_n', 'p_ct_s'),
    ('p_st_w', 'p_st_12'), ('p_st_12', 'p_st_12e'), ('p_st_pit', 'p_st_pit6'), ('p_e36', 'p_h_foot'), ('p_h_foot', 'p_c113'),
    ('p_h_foot', 'p_h_30'), ('p_ct_s', 'p_ct_14'),
]
# milestone S3: the walk to the water treatment plant and through it (wtp_staff.py), after the train's points (their
# indexes, and so the train's routes, unchanged)
POINTS.update(wtp_staff.POINTS)
EDGES += wtp_staff.EDGES
# milestone LIFTS L3: HRSG 1's service lift (train_lift.py), a point 1 m in front of each landing gate (where a waiting
# person stands: room round them clear of the gate's leaf, which the app makes solid while shut), joined to the tower's foot and its top on
# foot, the landing between by the tower's stair; a lift way between every two landings (PLANT3D §20.4)
import train_lift  # noqa: E402
import train_hands  # noqa: E402  (the hand actions, milestone HW2)
import train_ageing  # noqa: E402  (the wear items' failures, milestone AG2)
import train_wx  # noqa: E402  (the weather's faults, milestone WX2)
import train_hse  # noqa: E402  (the hazard library and each work's job kind, milestone HS1)
import train_discussions  # noqa: E402  (the discussions' tasks, works and findings, milestone DC3)
import train_stores  # noqa: E402  (the storekeeper's reorders, milestone WM2)
LIFT_POINTS = [f'p_lift{i}' for i in range(len(train_lift.ZS))]
for _i, _z in enumerate(train_lift.ZS):
    POINTS[LIFT_POINTS[_i]] = (round(train_lift.GATE_X - 1.0, 6), train_lift.AT[1], _z)
EDGES += [('p_h_foot', 'p_lift0'), ('p_lift2', 'p_h_30'), ('p_h_foot', 'p_lift1'), ('p_lift1', 'p_h_30')]
# The control building's rooms (its ground floor: the control room, the field office, the maintenance workshop)
# and the gate where people come on site (until the camp and its buses, milestone S4).
ANCHORS = {
    'cr_door': dict(at=(-11.5, 0, 0), kind='door', room='control_room'),
    'cr_desk_a': dict(at=(-26.6, -2.2, 0), kind='desk', room='control_room', yaw=90, pose='sit'),
    'cr_desk_b': dict(at=(-26.6, 2.2, 0), kind='desk', room='control_room', yaw=90, pose='sit'),
    'cr_sup': dict(at=(-30, 6, 0), kind='table', room='control_room', yaw=90, pose='sit'),
    'cr_seat_1': dict(at=(-30, -6, 0), kind='seat', room='control_room', yaw=90, pose='sit'),
    'cr_seat_2': dict(at=(-28, -8, 0), kind='seat', room='control_room', yaw=90, pose='sit'),
    'fo_door': dict(at=(-15, 8, 0), kind='door', room='field_office'),
    'fo_table': dict(at=(-17, 12, 0), kind='table', room='field_office', yaw=0, pose='sit'),
    'fo_seat_1': dict(at=(-20, 12, 0), kind='seat', room='field_office', yaw=0, pose='sit'),
    'fo_seat_2': dict(at=(-23, 12, 0), kind='seat', room='field_office', yaw=0, pose='sit'),
    'fo_seat_3': dict(at=(-26, 12, 0), kind='seat', room='field_office', yaw=0, pose='sit'),
    'fo_seat_4': dict(at=(-29, 12, 0), kind='seat', room='field_office', yaw=0, pose='sit'),
    'ws_door': dict(at=(-15, -8, 0), kind='door', room='workshop'),
    'ws_bench_1': dict(at=(-18, -12, 0), kind='table', room='workshop', yaw=180),
    'ws_bench_2': dict(at=(-22, -12, 0), kind='table', room='workshop', yaw=180),
    'ws_bench_3': dict(at=(-26, -12, 0), kind='table', room='workshop', yaw=180),
    'ws_bench_4': dict(at=(-30, -12, 0), kind='table', room='workshop', yaw=180),
    'gate': dict(at=(-5, -14, 0), kind='door'),
    # milestone S2: the locker room along the west wall (PPE on and off), more benches in the workshop, the HSE
    # officers' and the maintenance supervisors' tables, and the contractors' muster point by the gate
    **{f'locker_{k}': dict(at=(-38.5, -5 + k, 0), kind='locker', room='lockers', yaw=270) for k in range(10)},
    'lk_door': dict(at=(-36, -6.5, 0), kind='door', room='lockers'),
    **{f'ws_bench_{k + 5}': dict(at=(-14 - 3 * (k % 3), -9 + 3 * (k // 3), 0), kind='table', room='workshop', yaw=180)
       for k in range(6)},
    'hse_desk_1': dict(at=(-33, 13, 0), kind='table', room='hse_office', yaw=0, pose='sit'),
    'hse_desk_2': dict(at=(-36, 13, 0), kind='table', room='hse_office', yaw=0, pose='sit'),
    'ms_desk_1': dict(at=(-33, 9.5, 0), kind='table', room='maint_office', yaw=180, pose='sit'),
    'ms_desk_2': dict(at=(-36, 9.5, 0), kind='table', room='maint_office', yaw=180, pose='sit'),
    'ms_desk_3': dict(at=(-38.5, 9.5, 0), kind='table', room='maint_office', yaw=180, pose='sit'),
    'con_muster': dict(at=(-3, -17, 0), kind='muster'),
    # milestone HW2 (REALISM.md §2.3): the I&C toolbox in the workshop, where the tools of tools.json are kept
    'ic_toolbox': dict(at=(-26, -8, 0), kind='toolbox', room='workshop', yaw=180),
    **wtp_staff.ANCHORS,
    **camp_staff.ANCHORS,           # (milestone S4: the camp, the site's offices, the bus; `gate` at the plant gate)
}
POINTS.update(camp_staff.POINTS)
EDGES += camp_staff.EDGES
# Zones (PLANT3D §16.2, STAFF.md §4; milestone S2): the process areas, where helmet, boots and glasses are worn; the
# halls with machines of 85 dB(A) and over add hearing protection. Roads, the control building and the space between
# the areas are no zone (A1's hat carried there). [x0, y0, x1, y1] in plan (the areas' bounds), heights -10 to 60 m.
ZONES = [
    ('gt_hall', 'Gas turbine 1 hall and auxiliaries', (0, 50, 80, 92), ['helmet', 'boots', 'glasses', 'ear']),
    ('st_hall', 'Turbine hall', (0, -25, 80, 25), ['helmet', 'boots', 'glasses', 'ear']),
    ('hrsg', 'HRSG 1 and its stack', (80, 45, 175, 85), ['helmet', 'boots', 'glasses']),
    ('rack', 'Pipe rack', (80, -25, 85, 45), ['helmet', 'boots', 'glasses']),
    ('bop', 'Auxiliaries', (85, -25, 135, 25), ['helmet', 'boots', 'glasses']),
    ('cw_house', 'Circulating water pump house', (140, -20, 165, 20), ['helmet', 'boots', 'glasses', 'ear']),
    ('ct', 'Cooling tower', (170, -35, 260, 35), ['helmet', 'boots', 'glasses', 'ear']),
    ('trafo', 'Transformer yard', (-30, 40, 0, 60), ['helmet', 'boots', 'glasses']),
] + wtp_staff.ZONES
ZONE_Z = [-10, 60]

# Rounds (STAFF.md §3): each field operator's area, its readings: (code, expect [lo, hi], tol). The ranges hold for
# the plant at rest and running normally (checked by tests/test_plant3d_staff_content.py on the cold start's base
# load), so a reading outside one is a finding.
ROUNDS = {
    'round_gt': ('Field round: gas turbine 1 and HRSG 1', [
        ('10MBV10CP001', [0, 3.0], 0.1), ('10MBV10CT001', [15, 60], 1), ('10MBD10CY001', [0, 7.1], 0.2),
        ('10MKA10CT001', [15, 100], 1), ('10MBR10CT006', [0, 650], 5), ('10LAC10CF001', [0, 1.1], 0.02),
        ('10LAC10CF002', [0, 1.1], 0.02)]),
    'round_st': ('Field round: steam turbine and auxiliaries', [
        ('30MAV10CP001', [0, 3.0], 0.1), ('30MAV10CT001', [15, 60], 1), ('30MAG10CL001', [-50, 400], 5),
        ('00QFB10CP001', [0, 8.5], 0.1), ('00PGB10CT001', [15, 45], 1), ('00QHA10CP001', [0, 14], 0.2)]),
    'round_cw': ('Field round: circulating water and cooling tower', [
        ('30PAC10CP501', [0, 3.2], 0.1), ('30PAC10CP502', [0, 3.2], 0.1), ('30PAC10CP503', [0, 3.2], 0.1),
        ('30PAD10CL001', [-0.5, 0.5], 0.02)]),
}
FIELD = {'round_gt': 'field_gt', 'round_st': 'field_st', 'round_cw': 'field_cw'}

# Faults of the scenario that make a corrective work (P1's works): the supervisor asks for its permit.
FAULT_WORK = {'cw_a_motor': 'wo_cw_a_motor', 'cw_b_motor': 'wo_cw_b_motor', 'cw_c_motor': 'wo_cw_c_motor',
              'ccw_a_motor': 'wo_ccw_a_motor', 'ccw_b_motor': 'wo_ccw_b_motor', 'ct_fan3_vib': 'wo_ct_fan3',
              'cw_a_ls': 'wo_cw_a_ls', 'cw_b_ls': 'wo_cw_b_ls', 'cw_c_ls': 'wo_cw_c_ls',
              train_hands.FAULT['id']: train_hands.WORK[0],      # (milestone HW2: the job with a hidden cause)
              **train_ageing.fault_work(),       # (milestone AG2: the failures of the wear items)
              **train_wx.fault_work()}           # (milestone WX2: the weather's faults)
# The maintenance supervisors' week (milestone S2): the preventive and calibration works each asks a permit for in
# the morning (07:40), by weekday (day 1 of the clock is a Monday). A work whose isolation another work holds that day
# is left for its next day.
WEEK_LIST = {
    'ms_mech': [('wo_ct_fan4_pm', ['mon', 'wed', 'fri'])],
    'ms_elec': [('wo_ccw_b_ir', ['mon', 'thu'])],
    'ms_ic': [('wo_cond_p2_cal', ['mon', 'wed', 'fri']), ('wo_cond_p3_cal', ['tue', 'thu', 'sat'])] + wtp_staff.WEEK,
}
# The contractors' works (civil: their supervisor accepts the permit), hosted by the mechanical maintenance supervisor
# who asks for them each working morning; four contractors on each, the shortcut each may take (STAFF.md §4: 1 in 12)
CONTRACT = {'wo_scaffold_hrsg': ('Scaffolding on the drum platform', 'lift', 'working at height with the harness '
                                 'unclipped'),
            'wo_paint_cw': ('Painting the pipework', 'use', 'painting without the face shield over the running pumps')}
TEAM = 4
CONTRACTORS = 8
SHORTCUT = 12               # 1 in 12
# HSE's safety walks (STAFF.md §2, §4): the places walked to, each looked at for a few minutes
WALKS = {
    'walk_west': ('Safety walk: gas turbine, turbine hall and HRSG', [
        '10LAC10CF001', '10HAD10BB001', '10MBV10CP001', '10MKA10CT001', '30MAV10CP001', '30MAG10CL001']),
    'walk_east': ('Safety walk: circulating water, cooling tower and auxiliaries', [
        '30PAC10AP003', '30PAC10CP501', '30PAD10AN004', '30PAD10CL001', '00QHA10CP001', '00PGB10CT001']),
}
# who locks each kind of point; who takes a work of each discipline
LOCKER = {'electrical': 'elec_ap', 'mechanical': 'field_op', 'process': 'field_op', 'instrument': 'ic_tech'}
TECH = {'mech': 'mech_tech', 'elec': 'elec_tech', 'inst': 'ic_tech'}
# what a point's locker does first to make it safe (a local op), when the point's safe value needs it
MAKE_SAFE = {'mechanical': 'close'}

# The control room's instructions to a field operator (the radio panel's requests): local ops on the plant.
INSTRUCTIONS = [
    ('ccw_cooler_in', 'Put the closed cooling water cooler in service', [('00PGB10AC001', 'open')],
     'ccw_cooler_done'),
    ('ccw_cooler_out', 'Take the closed cooling water cooler out of service', [('00PGB10AC001', 'close')],
     'ccw_cooler_done'),
    ('cw_vents_open', 'Open the condenser water box vents', [('30PAB10AA401', 'open'), ('30PAB10AA402', 'open'),
                                                             ('30PAB10AA403', 'open'), ('30PAB10AA404', 'open')],
     'vents_done'),
    ('cw_vents_close', 'Close the condenser water box vents', [('30PAB10AA401', 'close'), ('30PAB10AA402', 'close'),
                                                               ('30PAB10AA403', 'close'), ('30PAB10AA404', 'close')],
     'vents_done'),
]

MESSAGES = {
    'handover': 'Handover taken: running equipment, open permits and alarms noted',
    'round_done': 'Round done: readings in the log',
    'finding': 'Round finding: a reading out of its range, see the log',
    'check_alarm': 'Please check the alarm locally and report',
    'alarm_checked': 'Alarm checked locally: reported in the log',
    'trip': 'Trip: all stations stand by',
    'isolated': 'Isolation points locked and tagged',
    'deisolated': 'Isolation points removed',
    'permit_issued': 'Your permit is issued: you may accept it',
    'job_done': 'Job done: permit handed back',
    'permit_closed': 'Permit closed: equipment back in service',
    'instruction': 'Instruction for you over the radio',
    'ccw_cooler_done': 'CCW cooler valves set as asked',
    'vents_done': 'Water box vents set as asked',
    'request': 'Permit requested: please approve',
    'all_well': 'All stations: all well',
    'lock_left': 'Removed by authority: its holder went off shift with the work unfinished and nobody took it over',
    'locks_removed': 'A lock left by someone gone off shift removed by authority: see the permit',
    # milestone S2
    'job_assigned': 'A job for you: its permit is issued, accept it at the equipment',
    'cal_done': 'Calibration done: the transmitter reads true, permit handed back',
    'team_on': 'Contractors at work under their permit',
    'handed_back': 'Contractors\' permits handed back: the work areas are clear',
    'stopped': 'Work stopped by HSE: an unsafe act',
    'need_permit': 'Reporting for a permit before I start',
    'shortcut_left': 'Shortcut left: working safely again',
    'walk_done': 'Safety walk done: findings in the log',
    # milestone HS7 (REALISM.md §8.5)
    'music_off': 'Music off, earbuds out: my phone is with the supervisor until the end of my shift',
    'phone_out': 'Phone out of the Ex zone: left with the supervisor',
    **wtp_staff.MESSAGES,
    **train_discussions.MESSAGES,      # milestone DC3 (REALISM.md §6.3.1)
    # milestone WM2 (REALISM.md §2.24): the transmitter's replacement waiting for its spare
    'held_for_parts': 'Job held for parts: no spare transmitter issued against the work order yet, the old one stays in '
                      'until it is',
    # (2026-11-29: the long wait for parts handed back, the user's decision)
    'handed_back': 'Job handed back for parts: your lock keeps the transmitter isolated and its channel inhibited '
                   'until the spare comes',
}


def round_codes():
    return [c for _, (t, rs) in ROUNDS.items() for c, _, _ in rs]


def model_parts(models):
    """(alarms, isolations, works, ops) of the joined model files."""
    al, isos, works, ops = [], [], [], []
    for m in models:
        f = m.file() if hasattr(m, 'file') else m
        al += f.get('alarms', [])
        isos += f.get('isolations', [])
        works += f.get('works', [])
        ops += f.get('ops', [])
    return al, isos, works, ops


def work_codes(models):
    """Every code a person works at: the rounds' readings, the alarms' local checks (priority 1 and 2: their
    `where`), the works and their isolation points, the instructions' valves."""
    al, isos, works, _ = model_parts(models)
    out = round_codes()
    out += [a['where'] for a in al if a['priority'] <= 2]
    out += [w['kks'] for w in works]
    out += [pt['kks'] for x in isos for pt in x['points']]
    out += [c for _, _, ops, _ in INSTRUCTIONS for c, _ in ops]
    out += [c for _, codes in WALKS.values() for c in codes]
    out += wtp_staff.work_codes()
    seen, res = set(), []
    for c in out:
        if c not in seen:
            seen.add(c)
            res.append(c)
    return res


def requests(models):
    places = {k: list(v) for k, v in POINTS.items()}
    places.update({k: list(a['at']) for k, a in ANCHORS.items()})
    return {'codes': work_codes(models), 'places': places, 'points': list(POINTS), 'edges': [list(e) for e in EDGES],
            'k': K}


def _metres(length, a, b):
    """A way's length: the mesh's, up 2 % and to the next 5 cm (never under the straight line)."""
    m = math.ceil(length * 1.02 * 20) / 20
    return max(m, math.ceil(math.dist(a, b) * 20 + 1e-9) / 20)


def network(models, layout):
    """(places, ways, next) from the layout measured on the mesh."""
    from ref.plant3d_staff import way_steps, next_table
    places, ways = [], []
    at = {}
    for pid, p in POINTS.items():
        places.append({'id': pid, 'at': list(p), 'kind': 'point'})
        at[pid] = p
    for pid, a in ANCHORS.items():
        pl = {'id': pid, 'at': list(a['at']), 'kind': a['kind']}
        if pid in camp_staff.ANCHORS and pid in camp_staff.SNAP and pid in layout.get('snap', {}):
            pl['at'] = list(layout['snap'][pid])    # (a seat behind its chair: the walkable point beside it, §21.6)
        for k in ('room', 'yaw', 'pose', 'hidden'):
            if k in a:
                pl[k] = a[k]
        places.append(pl)
        at[pid] = tuple(pl['at'])
    missing = []
    for code in work_codes(models):
        if code not in layout['stand']:
            missing.append(code)
            continue
        pid = 'w_' + code.lower()
        places.append({'id': pid, 'at': layout['stand'][code], 'kind': 'work', 'kks': code})
        at[pid] = tuple(layout['stand'][code])
    if missing:
        print(f'train_staff: no stand point measured for {missing} (run staff_layout.gd)', file=sys.stderr)
    for p in places:                # outside the plant's fence (PLANT3D §21.1)
        if camp_staff.off_site(p['id'], p['at']):
            p['off_site'] = True
    for a, b in EDGES:
        m, rise, reached = layout['edges'][f'{a}|{b}']
        if not reached:
            raise SystemExit(f'train_staff: the way {a}–{b} is not walkable on the mesh')
        ways.append([a, b, _metres(m, at[a], at[b]), 'stair' if rise > STAIR_RISE else 'walk'])
    for p in places:
        if p['kind'] == 'point':
            continue
        key = ('kks:' + p['kks']) if p['kind'] == 'work' else p['id']
        stubs = layout['stubs'].get(key, [])
        if not stubs:
            raise SystemExit(f'train_staff: {p["id"]} reaches no point on the mesh')
        q, m, rise = min(stubs, key=lambda s: (s[1], s[0]))
        ways.append([p['id'], q, _metres(m, at[p['id']], at[q]), 'stair' if rise > STAIR_RISE else 'walk'])
    # the lift's ways: their metres the height between their landings (§20.4)
    for i in range(len(LIFT_POINTS)):
        for j in range(i + 1, len(LIFT_POINTS)):
            ways.append([LIFT_POINTS[i], LIFT_POINTS[j], math.ceil(abs(train_lift.ZS[j] - train_lift.ZS[i]) * 20 - 1e-9) / 20,
                         'lift'])      # (to the next 5 cm up from the height: never under the straight line)
    ways += [[a, b, m, 'drive'] for a, b, m in camp_staff.ROADS]      # the bus's roads (PLANT3D §21.4)
    pts = list(POINTS)
    adj = [[] for _ in pts]
    for a, b, metres, mode in ways:
        if a in POINTS and b in POINTS and mode != 'drive':
            st = way_steps(metres, SPEEDS[mode])
            adj[pts.index(a)].append((pts.index(b), st))
            adj[pts.index(b)].append((pts.index(a), st))
    return places, ways, next_table(len(pts), adj)


def roles():
    field_ppe = ['helmet', 'boots', 'glasses', 'gloves', 'ear']

    def role(rid, title, disc, auth, routine, play, look, ppe=None):
        return {'id': rid, 'title': title, 'discipline': disc, 'look': look, 'authority': auth,
                'ppe': field_ppe if ppe is None else ppe, 'routine': routine, 'play': play}
    return [
        role('shift_sup', 'Shift supervisor', 'ops', ['operate_screen', 'request', 'approve', 'issue', 'lock_process',
                                                       'remove_lock', 'stop_work', 'plan_work', 'close_work',
                                                       'lock_instrument'],     # (2026-11-29: a job handed back)
             'sup_shift', True, 'coverall_ops_white'),
        dict(role('ccr_op', 'Control room operator', 'ops', ['operate_screen', 'request', 'lock_process'],
                  'ccr_shift', True, 'coverall_ops', ['helmet', 'boots']),
             requests=['ask_' + i[0] for i in INSTRUCTIONS] + ['ask_wtp_demin']),
        role('field_op', 'Field operator', 'ops', ['operate_local', 'request', 'lock_mechanical', 'lock_process'],
             'field_st', True, 'coverall_ops'),
        role('elec_ap', 'Electrical authorised person', 'ops', ['operate_local', 'request', 'lock_electrical'],
             'elec_shift', True, 'coverall_ops'),
        # the maintenance disciplines (milestone S2): their own jobs from the faults and the week's list
        role('mech_tech', 'Mechanical technician', 'mech', ['accept', 'sample'], 'tech_days', True, 'coverall_mech'),
        role('elec_tech', 'Electrical technician', 'elec', ['accept', 'lock_electrical'], 'tech_days', True,
             'coverall_elec'),
        role('ic_tech', 'I&C technician', 'inst', ['operate_local', 'accept', 'lock_instrument', 'operate_hart'], 'tech_days', True,
             'coverall_inst'),
        role('maint_sup', 'Maintenance supervisor', 'mech', ['request', 'accept', 'stop_work', 'jsa', 'plan_work',
                                                           'close_work', 'order_parts'], 'ms_mech', True,
             'supervisor'),
        role('hse_officer', 'HSE officer', 'hse', ['stop_work', 'jsa'], 'hse_days1', True, 'hse',
             ['helmet', 'boots', 'glasses', 'ear', 'vest']),
        role('contractor_sup', 'Contractors\' supervisor', 'civil', ['request', 'accept', 'jsa'], 'con_sup_days', True,
             'contractor', field_ppe + ['harness']),
        role('contractor', 'Contractor', 'civil', [], 'con_days', True, 'contractor', field_ppe + ['harness']),
    ] + wtp_staff.roles()


def rosters():
    return [{'id': 'shift', 'kind': 'rotation', 'cycle': ['D', 'D', 'N', 'N', 'O', 'O', 'O', 'O'],
             'crews': {'a': 0, 'b': 2, 'c': 4, 'd': 6},
             'hours': {'D': ['06:00', '18:00'], 'N': ['18:00', '06:00']}},
            {'id': 'day', 'kind': 'days', 'days': ['mon', 'tue', 'wed', 'thu', 'fri', 'sat'],
             'hours': ['07:00', '16:00']}]


def people():
    out = []
    for crew in 'abcd':
        C = crew.upper()
        out.append({'id': f'{crew}_sup', 'role': 'shift_sup', 'roster': 'shift', 'crew': crew,
                    'call': f'Supervisor, crew {C}'})
        for i in (1, 2):
            out.append({'id': f'{crew}_ccr{i}', 'role': 'ccr_op', 'roster': 'shift', 'crew': crew,
                        'call': f'Control {i}, crew {C}'})
        for rt, name in (('field_gt', 'GT'), ('field_st', 'ST'), ('field_cw', 'CW')):
            out.append({'id': f'{crew}_fo_{name.lower()}', 'role': 'field_op', 'roster': 'shift', 'crew': crew,
                        'call': f'Field {name}, crew {C}', 'routine': rt})
        out.append({'id': f'{crew}_eap', 'role': 'elec_ap', 'roster': 'shift', 'crew': crew,
                    'call': f'Electrical, crew {C}'})
    for i in (1, 2):
        out.append({'id': f'mech{i}', 'role': 'mech_tech', 'roster': 'day', 'call': f'Mechanical {i}'})
    out.append({'id': 'elec1', 'role': 'elec_tech', 'roster': 'day', 'call': 'Electrical technician'})
    out.append({'id': 'ic1', 'role': 'ic_tech', 'roster': 'day', 'call': 'I&C technician'})
    # milestone S2, after S1's people (so no one's random draws change): the disciplines at STAFF.md §1's numbers,
    # their supervisors, HSE and the contractors
    for i in range(3, 7):
        out.append({'id': f'mech{i}', 'role': 'mech_tech', 'roster': 'day', 'call': f'Mechanical {i}'})
    for i in range(2, 5):
        out.append({'id': f'elec{i}', 'role': 'elec_tech', 'roster': 'day', 'call': f'Electrical technician {i}'})
    for i in range(2, 5):
        out.append({'id': f'ic{i}', 'role': 'ic_tech', 'roster': 'day', 'call': f'I&C technician {i}'})
    for k, name in (('mech', 'mechanical'), ('elec', 'electrical'), ('ic', 'I&C')):
        out.append({'id': f'ms_{k}', 'role': 'maint_sup', 'roster': 'day', 'call': f'Maintenance super, {name}',
                    'routine': f'ms_{k}', 'discipline': {'ic': 'inst'}.get(k, k)})
    for i in (1, 2):
        out.append({'id': f'hse{i}', 'role': 'hse_officer', 'roster': 'day', 'call': f'Safety {i}',
                    'routine': f'hse_days{i}'})
    out.append({'id': 'csup', 'role': 'contractor_sup', 'roster': 'day', 'call': 'Contractors\' supervisor'})
    for i in range(1, CONTRACTORS + 1):
        out.append({'id': f'con{i}', 'role': 'contractor', 'roster': 'day', 'call': f'Contractor {i}'})
    return out + wtp_staff.people()


def slot(at, task, **kw):
    return dict({'at': at, 'task': task}, **kw)


def routines():
    field = lambda rid, rnd: {'id': rid, 'idle': 'idle_field', 'slots': [  # noqa: E731
        slot('start-0:15', 'handover_take_f'), slot('start+1:00', rnd, every='2:00', until='end-1:00'),
        slot('end-0:15', 'handover_give_f')]}
    ms = lambda k, extra: {'id': f'ms_{k}', 'idle': 'idle_ms', 'slots': [  # noqa: E731
        slot('07:00', 'toolbox_lead')] + [slot('07:40', f'plan_{w[3:]}', days=days) for w, days in WEEK_LIST['ms_' + k]]
        + extra}
    return [
        {'id': 'sup_shift', 'idle': 'idle_sup', 'slots': [slot('start-0:15', 'handover_take_sup'),
                                                          slot('start+0:30', 'sup_walk'),
                                                          slot('end-0:15', 'handover_give_sup')]},
        {'id': 'ccr_shift', 'idle': 'idle_ccr', 'slots': [slot('start-0:15', 'handover_take'),
                                                          slot('end-0:15', 'handover_give')]},
        field('field_gt', 'round_gt'), field('field_st', 'round_st'), field('field_cw', 'round_cw'),
        {'id': 'elec_shift', 'idle': 'idle_elec', 'slots': [slot('start-0:15', 'handover_take_f'),
                                                            slot('end-0:15', 'handover_give_f')]},
        {'id': 'tech_days', 'idle': 'idle_tech', 'slots': [slot('07:00', 'toolbox')]},
        # the mechanical supervisor hosts the contractors: their permits asked for each working morning, a look at
        # their work sites at 10:00
        ms('mech', [slot('07:30', 'host_contractors'), slot('10:00', 'permit_check')]),
        ms('elec', []), ms('ic', []),
        {'id': 'hse_days1', 'idle': 'idle_hse', 'slots': [slot('07:00', 'toolbox_visit'), slot('10:00', 'walk_west'),
                                                          slot('14:00', 'walk_east')]},
        {'id': 'hse_days2', 'idle': 'idle_hse', 'slots': [slot('07:05', 'gear_up'), slot('10:00', 'walk_east'),
                                                          slot('14:00', 'walk_west')]},
        {'id': 'con_sup_days', 'idle': 'idle_con', 'slots': [slot('07:05', 'gear_up'), slot('15:00', 'hand_back')]},
        {'id': 'con_days', 'idle': 'idle_con', 'slots': [slot('07:05', 'gear_up')]},
    ] + wtp_staff.routines(slot)


def tasks(models):
    al, isos, works, ops = model_parts(models)
    iso = {x['id']: x for x in isos}
    T = []
    wtp_works = {w['id'] for m in models for f in [m.file() if hasattr(m, 'file') else m]
                 if f.get('area') in wtp_staff.WTP_AREAS for w in f.get('works', [])}

    def task(tid, title, steps, **kw):
        T.append(dict({'id': tid, 'title': title, 'steps': steps}, **kw))
    desk = {'go': {'kind': 'desk', 'room': 'control_room'}}
    locker = {'go': {'kind': 'locker', 'room': 'lockers'}}
    gear = [locker, {'ppe': 'role'}]
    task('idle_ccr', 'At the control desk: watching the screens', [desk, {'work': 30, 'anim': 'type'}])
    task('idle_sup', 'At the supervisor\'s table: the shift log', [{'go': 'cr_sup'}, {'work': 30, 'anim': 'write'}])
    task('idle_field', 'In the field office', [{'go': {'kind': 'seat', 'room': 'field_office'}}, {'work': 20}])
    task('idle_elec', 'In the field office: switching orders', [{'go': 'fo_table'}, {'work': 30, 'anim': 'write'}])
    # more technicians than benches: one who finds none free waits by the workshop's door
    task('idle_tech', 'In the workshop', [{'go': {'kind': 'table', 'room': 'workshop'}, 'else': 2}, {'work': 30},
                                         {'work': 30}])
    task('idle_ms', 'At the maintenance office: the work list', [{'go': {'kind': 'table', 'room': 'maint_office'}},
                                                                 {'work': 30, 'anim': 'write'}])
    task('idle_hse', 'At the HSE office: reports', [{'go': {'kind': 'table', 'room': 'hse_office'}},
                                                    {'work': 30, 'anim': 'write'}])
    task('idle_con', 'At the contractors\' muster point', [{'go': 'con_muster'}, {'work': 30}])
    task('gear_up', 'PPE on at the locker', gear, priority=2)
    meet = lambda room, role, minutes=15: {'meet': {'room': room, 'with': [role], 'minutes': minutes}}  # noqa: E731
    # a shift's handover: the locks of a work left unfinished are handed over too, the incoming person's lock first
    # (PLANT3D §15.1, §17.9; the user, 2026-10-24); the field's people put their PPE on first (S2)
    take, give = {'handover': 'take'}, {'handover': 'give'}
    task('handover_take', 'Take the control room handover', [meet('control_room', 'ccr_op'),
                                                             {'say': 'handover', 'to': 'shift_sup'}, take])
    task('handover_give', 'Give the control room handover', [meet('control_room', 'ccr_op'), give])
    # (the supervisor too: their removals by authority are made at the points, in the process areas)
    task('handover_take_sup', 'Take the shift handover', gear + [meet('control_room', 'shift_sup'), take])
    task('handover_give_sup', 'Give the shift handover', [meet('control_room', 'shift_sup'), give])
    task('handover_take_f', 'Take the field handover', gear + [meet('field_office', 'field_op'), take])
    task('handover_give_f', 'Give the field handover', [meet('field_office', 'field_op'), give])
    # a lock left on by someone gone off shift (nobody of their post took it over): the supervisor removes it
    task('remove_left_locks', 'Remove a lock left by someone gone off shift', [
        {'remove_locks': 'lock_left'}, {'say': 'locks_removed', 'to': 'channel'}], priority=2)
    task('sup_walk', 'The supervisor\'s look round the control room', [{'go': 'cr_sup'}, {'work': 10},
                                                                       {'say': 'all_well', 'to': 'channel'}])
    # the day's start in the maintenance workshop: PPE on, the toolbox talk led by the maintenance supervisors (an HSE
    # officer joins it); before a job held overnight is taken up again (priority 2: the held job comes back at 07:00
    # too, and nobody walks into the process areas without their PPE)
    task('toolbox', 'Toolbox talk in the workshop', gear + [meet('workshop', 'maint_sup', 10)], priority=2)
    task('toolbox_lead', 'Lead the toolbox talk', gear + [meet('workshop', 'mech_tech', 10)])
    task('toolbox_visit', 'Join the toolbox talk', gear + [meet('workshop', 'maint_sup', 10)])
    for rid, (title, reads) in ROUNDS.items():
        steps = []
        for code, ex, tol in reads:
            steps += [{'go': {'kks': code}}, {'read': code, 'expect': ex, 'tol': tol}, {'work': [1, 2],
                                                                                      'anim': 'inspect'}]
        steps += [{'say': 'round_done', 'to': 'ccr_op'}, {'choose': [[3, 'back_office'], [1, 'tea_break']]}]
        task(rid, title, steps)
    task('back_office', 'Back to the field office', [{'go': {'kind': 'seat', 'room': 'field_office'}},
                                                     {'work': [5, 10]}], priority=4)
    task('tea_break', 'A tea in the field office', [{'go': {'kind': 'seat', 'room': 'field_office'}},
                                                    {'work': [10, 20], 'anim': 'eat'}], priority=4)
    # alarms: the control room acknowledges and sends a field operator to look (STAFF.md §3)
    task('answer_alarm', 'Answer the alarm', [desk, {'ack': '$'}, {'call': {'role': 'field_op', 'task': 'check_alarm'}},
                                              {'say': 'check_alarm', 'to': 'field_op'}], priority=1,
         interruptible=False)
    task('check_alarm', 'Check the alarm locally', [{'go': {'kks': '$'}}, {'work': [2, 4], 'anim': 'inspect'},
                                                    {'say': 'alarm_checked', 'to': 'ccr_op'}], priority=1)
    task('trip_call', 'A trip: to the control room', [{'go': 'cr_sup'}, {'say': 'trip', 'to': 'channel'},
                                                      {'work': 10}], priority=1)
    # instructions over the radio
    for tid, title, steps_ops, msg in INSTRUCTIONS:
        steps = []
        for code, do in steps_ops:
            steps += [{'go': {'kks': code}}, {'op': {'kks': code, 'do': do, 'where': 'local'}}]
        steps.append({'say': msg, 'to': 'ccr_op'})
        task(tid, title, steps, priority=2)
        # the control room's side: the call itself (what makes it one of the radio panel's requests, §17.8)
        task('ask_' + tid, f'Ask a field operator: {title[0].lower() + title[1:]}', [
            desk, {'call': {'role': 'field_op', 'task': tid}}, {'work': 1}], priority=2)
    # permits (§15, STAFF.md §3): asked for by the supervisor when a fault makes a work (or by a maintenance supervisor
    # from the week's list), approved and issued by the shift supervisor, isolated by the people whose kind of point
    # it is, given to a technician of the work's discipline by a maintenance supervisor, accepted, worked and handed
    # back, de-isolated (each lock removed by its owner), closed
    # (the fault's work order raised: the maintenance supervisor plans it and asks for its permit, plan_wo below, so a
    # permit is never asked for before its work order is planned: REALISM.md §2.21's fix of 2026-11-29)
    task('notify_fault', 'Raise the work order for the fault\'s work', [
        {'go': 'cr_sup'}, {'wo': {'work': '$', 'action': 'notify'}}], priority=2)
    task('approve_permit', 'Approve the permit', [{'go': 'cr_sup'}, {'permit': {'work': '$', 'action': 'approve'}}],
         priority=2)
    task('issue_permit', 'Issue the permit', [{'go': 'cr_sup'}, {'permit': {'work': '$', 'action': 'issue'}},
                                              {'say': 'permit_issued', 'to': 'channel'}], priority=2)
    task('close_permit', 'Close the permit', [{'go': 'cr_sup'}, {'permit': {'work': '$', 'action': 'close'}},
                                              {'say': 'permit_closed', 'to': 'channel'}], priority=2)
    ms_desk = {'go': {'kind': 'table', 'room': 'maint_office'}}
    # HS1 (REALISM.md §8.6): the JSA, made at the maintenance office when the permit is isolated, then the issue asked
    # for; the toolbox talk in the workshop, called by the technician given the job (a meet with their trade)
    task('jsa_permit', 'Make the JSA and ask for the permit to be issued', [
        ms_desk, {'work': [10, 20], 'anim': 'write'}, {'jsa': '$'},
        {'call': {'role': 'shift_sup', 'task': 'issue_permit'}}], priority=2)
    for disc, tech in TECH.items():
        task(f'talk_{disc}', 'Give the job\'s toolbox talk', [meet('workshop', tech, 1), {'talk': '$'}], priority=2)
    for k, items in WEEK_LIST.items():
        for w, _ in items:
            title = next(x['title'] for x in works if x['id'] == w)
            task(f'plan_{w[3:]}', f'The week\'s list: raise the work order for "{title}"', [
                ms_desk, {'wo': {'work': w, 'action': 'notify'}, 'else': 2}, {'work': 1}])
    # each work names its isolate, deisolate and assign tasks (works_tasks): one reaction per permit state gives them
    # for every work (PLANT3D §16.7, milestone AG2)
    ageing_works = set(train_ageing.fault_work().values())
    handwheels = {o['kks'] for m in models for o in m.ops if o['do'] == 'hand_close'}
    reacts = [{'on': {'permit': 'approved'}, 'roles': ['shift_sup'], 'task': '$isolate'},
              {'on': {'permit': 'issued'}, 'roles': ['maint_sup'], 'task': '$assign'},
              {'on': {'permit': 'returned'}, 'roles': ['shift_sup'], 'task': '$deisolate'}]
    for w in works:
        wid = w['id']
        x = iso.get(w.get('isolation'))
        if w['discipline'] == 'civil':
            continue
        lock_s, unlock_s = [], []
        by_role = {}
        wtp = wid in wtp_works
        prep = wtp_staff.prep(x['id']) if wtp and x else None
        if prep:                # the WTP operator takes the equipment out of service first (S3)
            by_role['wtp_op'] = []
        for i, pt in enumerate(x['points'] if x else []):     # (DC3: a work on live plant has no isolation)
            by_role.setdefault((wtp_staff.LOCKER if wtp else LOCKER)[pt['kind']], []).append((i, pt))
        for role, pts in by_role.items():
            steps, usteps = list(prep) if prep and role == 'wtp_op' else [], []
            for i, pt in pts:
                steps.append({'go': {'kks': pt['kks']}})
                if pt['kind'] in MAKE_SAFE and not wtp:
                    steps.append({'op': {'kks': pt['kks'], 'do': MAKE_SAFE[pt['kind']], 'where': 'local'}})
                    if wid in ageing_works and pt['kks'] in handwheels and 'safe' in pt:
                        # (AG2: a valve whose actuator has failed on its own is closed by its handwheel, refused
                        # while the actuator works; then the valve waited for, half an hour of the clock at most)
                        steps.append({'op': {'kks': pt['kks'], 'do': 'hand_close', 'where': 'local'},
                                      'else': len(steps) + 1})
                        steps.append({'wait': {'until': pt['safe'], 'minutes': 40}})
                if wtp and 'safe' in pt:    # (another's steps make it safe: wait for them)
                    steps.append({'wait': {'until': pt['safe'], 'minutes': 60}})
                steps.append({'lock': {'work': '$', 'point': i}})
                usteps += [{'go': {'kks': pt['kks']}}, {'unlock': {'work': '$', 'point': i}}]
            steps.append({'say': 'isolated' if pts else 'prepared', 'to': 'shift_sup'})
            usteps.append({'say': 'deisolated', 'to': 'shift_sup'})
            lt, ut = f'lock_{wid[3:]}_{role}', f'unlock_{wid[3:]}_{role}'
            task(lt, f'Isolate for "{w["title"]}"' if pts else f'Take "{w["title"]}" out of service', steps,
                 priority=2)
            lock_s.append({'call': {'role': role, 'task': lt}})
            if pts:
                task(ut, f'Remove the isolation of "{w["title"]}"', usteps, priority=2)
                unlock_s.append({'call': {'role': role, 'task': ut}})
        if x is not None:
            task(f'isolate_{wid[3:]}', f'Have "{w["title"]}" isolated', lock_s, priority=2)
            task(f'deisolate_{wid[3:]}', f'Have the isolation of "{w["title"]}" removed', unlock_s, priority=2)
        job = f'job_{wid[3:]}'
        cal = wid.endswith('_cal')
        gas = wtp_staff.gas_test(wid) + [{'go': {'kks': w['kks']}}] if w['permit'] in ('hot', 'confined') else []
        steps = [
            {'go': {'kks': w['kks']}}, {'permit': {'work': '$', 'action': 'accept'}}] + gas + [
            {'work': [20, 40], 'anim': 'calibrate', 'tool': 'calibrator'} if cal else
            {'work': [30, 60], 'anim': 'wrench', 'tool': 'spanner'}, {'permit': {'work': '$', 'action': 'done'}},
            {'permit': {'work': '$', 'action': 'return'}}, {'say': 'cal_done' if cal else 'job_done', 'to': 'shift_sup'}]
        if wid == train_hands.WORK[0]:      # the job done by hand (REALISM.md §3.1, milestone HW2)
            steps = train_hands.job_steps()
        elif train_discussions.job_steps(wid) is not None:     # a discussion's outcome: its own method and tools
            steps = train_discussions.job_steps(wid)
        steps = talk_first(steps, w['discipline'])
        task(job, w['title'], steps,
             work=wid, resume='next_duty')        # left unfinished at the duty's end: held overnight, lock on (§17.10)
        # the maintenance supervisor gives the issued permit's job to a technician of its discipline (S2)
        task(f'assign_{wid[3:]}', f'Give "{w["title"]}" to a technician', [
            ms_desk, {'call': {'role': TECH[w['discipline']], 'task': job}},
            {'say': 'job_assigned', 'to': TECH[w['discipline']]}], priority=2)
    # the contractors (S2, STAFF.md §1, §4): their permits hosted by the mechanical maintenance supervisor, accepted
    # by their own supervisor, who sets a team of four on; each contractor may take the work's shortcut, 1 in 12, an
    # unsafe act until the safety walk finds it; handed back at 15:00
    task('host_contractors', 'Host the contractors: raise their work orders',
         [ms_desk] + [{'wo': {'work': w, 'action': 'notify'}, 'else': 2 + k} for k, w in enumerate(CONTRACT)]
         + [{'work': 1}])
    task('permit_check', 'A look at the contractors\' work sites', [
        s for w in CONTRACT for s in ({'go': {'kks': next(x['kks'] for x in works if x['id'] == w)}},
                                      {'work': 5, 'anim': 'inspect'})])
    for w, (title, anim, short) in CONTRACT.items():
        kks = next(x['kks'] for x in works if x['id'] == w)
        # HS1: the team's toolbox talk at their muster point (a place of no room: those standing there attend)
        steps = [{'go': 'con_muster'}, {'talk': '$'}, {'go': {'kks': kks}}, {'permit': {'work': '$', 'action': 'accept'}}]
        for k in range(TEAM):
            steps += [{'call': {'role': 'contractor', 'task': f'con_{w[3:]}'}}, {'work': 1}]
        steps.append({'say': 'team_on', 'to': 'shift_sup'})
        task(f'job_{w[3:]}', f'{title}: take the permit and set the team on', steps, work=w, priority=2,
             resume='next_duty')
        task(f'con_{w[3:]}', title, [{'go': {'kks': kks}}, {'choose': [[SHORTCUT - 1, f'con_{w[3:]}_safe'],
                                                                      [1, f'con_{w[3:]}_short']]}], work=w)
        task(f'con_{w[3:]}_safe', title, [{'go': {'kks': kks}}, {'work': [150, 210], 'anim': anim}], work=w)
        task(f'con_{w[3:]}_short', f'{title}, {short}', [{'go': {'kks': kks}},
                                                         {'work': [150, 210], 'anim': anim, 'unsafe': True}], work=w)
        reacts.append({'on': {'permit': 'issued'}, 'roles': ['contractor_sup'], 'task': f'job_{w[3:]}', 'work': w})
    hb = []
    for w in CONTRACT:
        kks = next(x['kks'] for x in works if x['id'] == w)
        n = len(hb)
        hb += [{'go': {'kks': kks}}, {'permit': {'work': w, 'action': 'done'}, 'else': n + 3},
               {'permit': {'work': w, 'action': 'return'}}]
    task('hand_back', 'Hand the contractors\' permits back', hb + [{'say': 'handed_back', 'to': 'shift_sup'}])
    # HSE (STAFF.md §4): the safety walks; an unsafe act seen is stopped; the put-right tasks of the acting person
    for wid_, (title, codes) in WALKS.items():
        steps = []
        for c in codes:
            steps += [{'go': {'kks': c}}, {'work': [3, 5], 'anim': 'inspect'}]
        task(wid_, title, steps + [{'say': 'walk_done', 'to': 'channel'}])
    task('stop_unsafe', 'Stop the unsafe act', [{'stop': 'act'}, {'say': 'stopped', 'to': 'channel'}], priority=1)
    task('put_on_ppe', 'Put the PPE on at the locker', gear, priority=1)
    task('ask_permit', 'Report to the supervisor for a permit', [{'go': 'cr_door'},
                                                                 {'say': 'need_permit', 'to': 'shift_sup'}],
         priority=1)
    task('leave_shortcut', 'Leave the shortcut: work safely', [{'say': 'shortcut_left', 'to': 'channel'},
                                                               {'work': 2}], priority=1)
    return T, reacts


def talk_first(steps, discipline):
    """A job's steps with its toolbox talk first (REALISM.md §8.6): a maintenance supervisor called to the workshop,
    met there for the talk; every `else` moved with the steps."""
    first = [{'call': {'role': 'maint_sup', 'task': f'talk_{discipline}'}},
             {'meet': {'room': 'workshop', 'with': ['maint_sup'], 'minutes': 5}}]
    out = []
    for s in steps:
        s = dict(s)
        if 'else' in s:
            s['else'] += len(first)
        if 'wait' in s and 'else' in s['wait']:
            s['wait'] = dict(s['wait'], **{'else': s['wait']['else'] + len(first)})
        out.append(s)
    return first + out
# Work orders (REALISM.md §7.1, §2.20, milestone WM1), after everything before them (no earlier task's or reaction's
# index moves): a notified order is planned (normal), scheduled for the day and its permit asked for by the
# maintenance supervisor (the shift supervisor when they are off), the generic permit reactions doing the rest; a
# completed order is closed once its permit is closed. None of it acts unless someone notifies an order.
WO_TASKS = [
    {'id': 'plan_wo', 'title': 'Plan the notified work order', 'priority': 3,
     'steps': [{'work': 5, 'anim': 'write'}, {'wo': {'work': '$', 'action': 'plan'}},
               {'wo': {'work': '$', 'action': 'schedule'}},
               {'permit': {'work': '$', 'action': 'request'}, 'else': 4}, {'work': 1, 'anim': 'write'}]},
    {'id': 'close_wo', 'title': 'Close the work order', 'priority': 4,
     'steps': [{'wait': {'permit': ['$', 'closed'], 'minutes': 720}}, {'work': 2, 'anim': 'write'},
               {'wo': {'work': '$', 'action': 'close'}}]}]
WO_REACTIONS = [{'on': {'wo': 'notified'}, 'roles': ['maint_sup', 'shift_sup'], 'task': 'plan_wo'},
                {'on': {'wo': 'complete'}, 'roles': ['maint_sup', 'shift_sup'], 'task': 'close_wo'}]


def reactions(model_reacts):
    # the train's alarms and trips are the main control room's; the WTP's are its own operator's (S3, §17.12)
    out = [{'on': {'alarm': 2}, 'areas': wtp_staff.TRAIN_AREAS, 'roles': ['ccr_op'], 'task': 'answer_alarm'},
           {'on': {'trip': '*'}, 'areas': wtp_staff.TRAIN_AREAS, 'roles': ['shift_sup'], 'task': 'trip_call'},
           {'on': {'permit': 'requested'}, 'roles': ['shift_sup'], 'task': 'approve_permit'},
           # HS1 (REALISM.md §8.6): an isolated permit's JSA made by a maintenance supervisor, who then asks the shift
           # supervisor to issue it (an issue before the JSA is refused)
           {'on': {'permit': 'isolated'}, 'roles': ['maint_sup'], 'task': 'jsa_permit'},
           {'on': {'permit': 'deisolated'}, 'roles': ['shift_sup'], 'task': 'close_permit'},
           {'on': {'lock_left': '*'}, 'roles': ['shift_sup'], 'task': 'remove_left_locks'},
           {'on': {'unsafe': '*'}, 'roles': ['hse_officer'], 'task': 'stop_unsafe', 'seen': True}]
    # a fault that makes a corrective work: the supervisor asks for the permit of the work that repairs it (one
    # reaction for every such fault, PLANT3D §16.7, milestone AG2)
    out.append({'on': {'fault': list(FAULT_WORK)}, 'roles': ['shift_sup'], 'task': 'notify_fault', 'work': '$'})
    return out + model_reacts


def zone_lists(places):
    """The zones (§16.2) and each place's list, the outlines widened by 2 cm until no place lies within 1 cm of an
    edge (the validator's bad_zone)."""
    from ref.plant3d_staff import seg_dist, in_outline, ZONE_EDGE
    zones = []
    for zid, title, (x0, y0, x1, y1), ppe in ZONES:
        while True:
            ol = [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]
            near = any(min(seg_dist(p['at'][0], p['at'][1], ol[j], ol[(j + 1) % 4]) for j in range(4)) < ZONE_EDGE
                       for p in places)
            if not near:
                break
            x0, y0, x1, y1 = round(x0 - 0.02, 2), round(y0 - 0.02, 2), round(x1 + 0.02, 2), round(y1 + 0.02, 2)
        zones.append({'id': zid, 'title': title, 'outline': ol, 'z': ZONE_Z, 'ppe': ppe})
    for p in places:
        inside = [z['id'] for z in zones if in_outline(p['at'][0], p['at'][1], z['outline'])
                  and ZONE_Z[0] < p['at'][2] < ZONE_Z[1]]
        if inside:
            p['zones'] = inside
    return zones


def staff(models, layout):
    places, ways, nxt = network(models, layout)
    zones = zone_lists(places)
    T, model_reacts = tasks(models)
    wt, wr = wtp_staff.tasks(models)
    T += wt
    model_reacts = model_reacts + wr
    # milestone S4 (PLANT3D §21): the full day's roles, people after everyone before them (no one's draws change),
    # a home each, every role's off-duty routine, the commutes
    rl = roles() + camp_staff.roles()
    for r in rl:
        r['off'] = camp_staff.off_routine(r['id'])
    everyone = people() + camp_staff.people()
    camp_staff.homes(everyone)
    rts = routines() + camp_staff.routines()
    for r in rts:
        r['slots'] = camp_staff.commute(r['id'], r) + r['slots']
    return {'format': 'walkdown-plant-staff', 'version': 1, 'origin': 'cr_desk_a', 'gate': 'gate', 'speeds': SPEEDS,
            'lifts': [{'lift': train_lift.LIFT, 'landings': list(LIFT_POINTS)}],
            'places': places, 'ways': ways, 'next': nxt, 'zones': zones, 'roles': rl,
            'rosters': rosters() + camp_staff.rosters(),
            'people': everyone, 'routines': rts,
            # (DC3's, then WM2's stores: the storekeeper's reorders, REALISM.md §2.23, appended last so that no earlier
            # task's or reaction's index moves)
            'tasks': T + camp_staff.tasks() + AUDIO_TASKS + WO_TASKS + train_discussions.tasks() + train_stores.tasks()
            + train_hands.tasks(),      # (WM2: the transmitter's replacement, REALISM.md §2.24)
            'reactions': reactions(model_reacts) + AUDIO_REACTIONS + WO_REACTIONS + train_discussions.reactions()
            + train_stores.reactions() + train_hands.reactions(),
            'vehicles': camp_staff.vehicles(),
            'messages': MESSAGES, 'put_right': {'ppe': 'put_on_ppe', 'permit': 'ask_permit',
                                                'unsafe': 'leave_shortcut', 'audio': 'music_off',
                                                'phone': 'phone_out'},
            'audio': audio()}


# milestone HS7 (REALISM.md §8.5): personal audio is banned in every zone (they are the process and operating areas:
# the camp, offices, canteen, roads and the control room are in none); no Ex zone yet (the fuel gas station comes
# with OP4, the hydrogen areas with HS6); a supervisor in the same zone takes 2–10 clock minutes to notice earbuds; a
# call is missed from volume 50. The supervisors notice as the HSE officer does (their stop-work authority); a
# colleague gives it away by reporting a call not answered. Appended after everything else, so no index moves.
AUDIO_TASKS = [
    {'id': 'music_off', 'title': 'Music off: hand the phone to the supervisor', 'priority': 1,
     'steps': [{'say': 'music_off', 'to': 'channel'}, {'work': 2}]},
    {'id': 'phone_out', 'title': 'Take the phone out of the Ex zone', 'priority': 1,
     'steps': [{'say': 'phone_out', 'to': 'channel'}, {'work': 2}]}]
AUDIO_REACTIONS = [{'on': {'unsafe': 'audio'}, 'roles': ['shift_sup', 'maint_sup'], 'task': 'stop_unsafe',
                    'seen': True}]


def audio():
    """Personal audio (REALISM.md §8.5): banned in every zone, in the central control room (the user, 2026-11-03: its
    operators answer alarms) and in the WTP control room beside it (the user, 2026-11-07: its operators answer the
    WTP's alarms)."""
    return {'banned': [z[0] for z in ZONES], 'ex': [], 'notice': [2, 10], 'mask': 50,
            'rooms': ['control_room', 'wtp_control']}


def scenario(cold):
    """`shift_cold`: the plant cold (as cold_iron), from 05:00, before the day shift's handover at 06:00 (time enough
    for the WTP's people, about 40 minutes' walk from the gate, to reach theirs: wtp_staff.routines)."""
    s = dict(cold)
    s['version'] = 2
    s['id'] = 'shift_cold'
    s['title'] = 'Day shift, the plant cold: the operators\' crews at work (choose a role)'
    s['start'] = {'day': 1, 'time': '05:00'}
    s['staff'] = {'seed': 2}        # (a day whose draws give two contractors' shortcuts, both found by HSE: S2; seed 8
                                    # until S4's full day changed everyone's timings)
    return s


def scenario_wtp(cold):
    """`shift_wtp` (S3): as shift_cold, with the WTP's day work coming in the shift's first hours (wtp_staff.SHIFT_WTP)."""
    s = scenario(cold)
    s['id'] = 'shift_wtp'
    s['title'] = 'Day shift at the WTP: a filter due, a mixed bed near exhaustion (choose a role)'
    s['init'] = dict(s['init'], **wtp_staff.SHIFT_WTP)
    s['staff'] = {'seed': 3}
    return s


def load_layout():
    with open(LAYOUT, encoding='utf-8') as f:
        return json.load(f)


def works_tasks(models):
    """{work id: {key: task}} for the model's works: its job task (§15.2: a plant with staff names each work's task)
    and, but for the contractors', the tasks the generic permit reactions give for it (§16.7, milestone AG2)."""
    out = {}
    for w in model_parts(models)[2]:
        x = w['id'][3:]
        out[w['id']] = {'task': f'job_{x}', 'jsa': train_hse.job_of(w)}    # (its job kind, REALISM.md §8.6)
        if w['discipline'] != 'civil':
            out[w['id']].update(isolate=f'isolate_{x}', assign=f'assign_{x}', deisolate=f'deisolate_{x}')
            if 'isolation' not in w:    # (DC3: a work on live plant has none to make or remove)
                del out[w['id']]['isolate'], out[w['id']]['deisolate']
    return out


if __name__ == '__main__':
    sys.path.insert(0, HERE)
    sys.path.insert(0, ROOT)
    import train_model, wtp_model, train_hoists  # noqa: E402
    models = train_model.models() + wtp_model.models()
    for m in models:                # as make_content.py adds them: the hoists and the lift (PLANT3D §20)
        {'hrsg1': train_hoists.roof_hoist, 'st': train_hoists.crane}.get(m.area, lambda _m: None)(m)
        if m.area == 'hrsg1':
            train_lift.model(m)
        train_discussions.model(m)
    if '--requests' in sys.argv:
        path = sys.argv[sys.argv.index('--requests') + 1]
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(requests(models), f, indent=1)
        print(f'wrote {path}: {len(requests(models)["codes"])} codes')

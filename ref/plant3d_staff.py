"""Walkdown Plant format 2's staff (docs/PLANT3D.md §16–§17, milestone S1): the reference validator of staff.json
and the reference staff step (step 9).

Test-only reference, like ref/plant3d.py, whose Engine runs it: the app's engine (apps/plant3d/sim/staff.gd) must
agree with it bit for bit on ref/vectors/plant3d-v2.json.

What milestone S1 builds (PLANT3D.md §17.8 "As built for S1"): the clock, rosters and duties, duty routines, the
walking network and its `next` table, place reservations, queues and pre-emption, reactions to alarms, trips, faults,
values and permits, the task steps go, work, read, op, permit, lock, unlock, say, wait, call, meet, choose and ack,
the trainee's person and inputs, jumps, fast-forward and the random streams. Zones, PPE, unsafe acts and `stop`
come with S2; vehicles, `ride`, `sleep`, homes and off-duty routines with S4 (PLANT3D.md §21).
"""
import copy, heapq, json, math, re
from ref.courses import need, keys, is_num, num, ident, lst

# the tasks a work names for the generic permit reactions (§16.7, milestone AG2: "$isolate" and the others)
WORK_TASKS = ('isolate', 'deisolate', 'assign')

STAFF_FORMAT = 'walkdown-plant-staff'
MAX = {'people': 200, 'roles': 48, 'places': 2000, 'points': 500, 'ways': 6000, 'tasks': 800, 'task_steps': 64,
       'reactions': 128, 'reactions_made': 1024, 'faults_listed': 256, 'rosters': 16, 'routines': 64, 'queue': 32, 'zones': 64, 'vehicles': 16, 'runs': 32,
       'drive_places': 64}
PLACE_KINDS = ('desk', 'seat', 'bed', 'table', 'work', 'door', 'stop', 'locker', 'store', 'counter', 'point', 'muster',
               'depot', 'toolbox')     # (toolbox: where tools are kept, REALISM.md §2.3)
OPEN_KINDS = ('point', 'door', 'stop', 'muster', 'counter', 'depot', 'work')    # hold anyone (§16.2)
POSES = ('stand', 'sit', 'lie', 'kneel')
WALK_MODES = ('walk', 'stair', 'ladder')
ROLE_DISCIPLINES = ('ops', 'inst', 'mech', 'elec', 'chem', 'civil', 'hse', 'mgmt', 'security', 'transport', 'camp')
AUTHORITIES = ('operate_screen', 'operate_local', 'request', 'approve', 'issue', 'accept', 'lock_electrical',
               'lock_mechanical', 'lock_process', 'lock_instrument', 'remove_lock', 'stop_work', 'sample', 'drive',
               'operate_hart', 'jsa', 'plan_work', 'close_work', 'issue_parts', 'order_parts')
# (operate_hart: an op through a HART communicator, REALISM.md §2.13; jsa: JSAs and toolbox talks, §8.6; plan_work,
# close_work: work orders, §2.20; issue_parts, order_parts: the stores, §2.23)
PPE = ('helmet', 'boots', 'glasses', 'gloves', 'ear', 'harness', 'face_shield', 'apron', 'vest')
WEEK = ('mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun')
# who may make each permit action (§15.3): done and return are the acceptor's (or another with accept and the
# work's discipline while the acceptor is off duty or absent)
PERMIT_AUTH = {'request': 'request', 'approve': 'approve', 'issue': 'issue', 'accept': 'accept', 'done': 'accept',
               'return': 'accept', 'close': 'issue', 'cancel': 'approve', 'handback': 'accept'}
PERMIT_TO = {'request': 1, 'approve': 2, 'issue': 4, 'accept': 5, 'done': 6, 'return': 7, 'close': 9, 'cancel': 10,
             'handback': 11}
STATE_NAMES = ('none', 'requested', 'approved', 'isolated', 'issued', 'accepted', 'done', 'returned', 'deisolated',
               'closed', 'cancelled', 'handed_back')
STEP_KINDS = ('go', 'work', 'read', 'op', 'permit', 'lock', 'unlock', 'say', 'wait', 'call', 'meet', 'choose', 'ack',
              'handover', 'remove_locks', 'ppe', 'stop', 'ride', 'sleep', 'tool', 'hand',   # (tool, hand: §2.13)
              'jsa', 'talk',    # (REALISM.md §8.6)
              'wo',     # (a work order's action, REALISM.md §2.20)
              'discuss',    # (a discussion, REALISM.md §6.3.1)
              'issue', 'order')     # (the stores, REALISM.md §2.23)
LATER = {}
VEHICLE_KINDS = ('bus', 'pickup', 'suv')
DRIVE_KINDS = ('stop', 'depot')     # the places drive ways join (§21.4)
DRIVE_ACTIONS = ('wheel', 'stop', 'go', 'auto')     # a driver's drive input (§21.16)


def drive_place(item):
    """A drive input's place for its event: a stop's place as given when it is text, else None."""
    return item[3] if len(item) > 3 and item[2] == 'stop' and isinstance(item[3], str) else None
RIDE_WAIT_MIN = 30      # clock minutes a person waits at a stop before they walk instead (§16.8, §21.4)
ACT_KINDS = ('ppe', 'permit', 'unsafe')     # an unsafe act's kinds, in the order checked (§16.7, §17.11)
AUDIO_KINDS = ('audio', 'phone')   # and with staff.json's `audio` (REALISM.md §8.5): music on in a banned zone, the
                                   # phone carried in an Ex zone, checked after those
NOTICE_MAX = 600       # clock minutes: the longest `audio.notice` delay (§8.5)
HELD_NEXT = 1 << 62     # a device taken off duty: held until the end of the next duty its person works (§8.5)
ZONE_EDGE = 0.01        # a place this near a zone's edge or height limits is bad_zone (§16.2)
HHMM = re.compile(r'([01][0-9]|2[0-3]):([0-5][0-9])')
OFFSET = re.compile(r'(start|end|prev|next)([+-])([0-9]|1[0-2]):([0-5][0-9])')
NEXT_OFF = re.compile(r'next-([0-9]|1[0-2]):([0-5][0-9])')     # a sleep's `until` from the next duty (§21.3)
DUR = re.compile(r'([0-9]|1[0-9]|2[0-4]):([0-5][0-9])')
DAY = 864000            # tenths of a clock second in a day
MINUTE = 600
EARLY_KEPT = 32         # the trainee's actions kept for a later step (§17.8)
SLOTS = 8               # a session run's slots, 0 to 7 (§17.13; docs/plant3d/MULTIPLAYER.md)
MAX_POINTS = 64 * 16    # every point of a model's isolations (§14's limits): a lock round's bound in a turn
HANDOVER_WAIT = 60      # clock minutes an outgoing person waits at a lock for the incoming one's (§17.9)
WAIT_PLACE = 15         # clock minutes a person waits for a taken place, or for a meeting's people (§16.2, §16.6)
RIDE_WAIT = 1800        # steps a person waits for a lift before they take the stairs (§20.4)
RIDE_QUIET = 50         # steps since the last board or alight before a rider closes a gate at another landing



def same(a, b):
    """The same person (or both null), whatever the types (§17.9)."""
    return type(a) is type(b) and a == b


# ---------------------------------------------------------------- random numbers (§17.5)

def mul32(a, b):
    return (a * b) & 0xFFFFFFFF


def mix32(x):
    x ^= x >> 16
    x = mul32(x, 0x7feb352d)
    x ^= x >> 15
    x = mul32(x, 0x846ca68b)
    x ^= x >> 16
    return x


def seed_of(seed, i):
    s = mix32(seed ^ mul32(i + 1, 0x9e3779b9))
    return s or 1


def draw(s):
    """One draw: (new state, r of 24 bits)."""
    s ^= (s << 13) & 0xFFFFFFFF
    s ^= s >> 17
    s ^= (s << 5) & 0xFFFFFFFF
    return s, s >> 8


# ---------------------------------------------------------------- the clock (§16.1)

def hhmm(x, where):
    m = HHMM.fullmatch(x) if isinstance(x, str) else None
    need(m is not None, 'bad_clock', f'{where}: a clock time HH:MM')
    return int(m.group(1)) * 60 + int(m.group(2))


def check_clock(c, where):
    """plant.json's `clock`: {day_scale, start: {day, time}, week}."""
    keys(c, ('day_scale', 'start', 'week'), (), where)
    ds = c['day_scale']
    need(isinstance(ds, int) and not isinstance(ds, bool) and 1 <= ds <= 60 and 60 % ds == 0, 'bad_clock',
         f'{where}.day_scale: a whole number that divides 60')
    check_start(c['start'], f'{where}.start')
    w = lst(c['week'], f'{where}.week', 7, 7)
    need(sorted(w) == sorted(WEEK), 'bad_value', f'{where}.week: the seven days {WEEK}, day 1\'s first')
    return c


def check_start(s, where):
    keys(s, ('day', 'time'), (), where)
    need(isinstance(s['day'], int) and not isinstance(s['day'], bool) and 1 <= s['day'] <= 100000, 'bad_number',
         f'{where}.day: a whole number from 1')
    hhmm(s['time'], f'{where}.time')
    return s


def start_tenths(s):
    return (s['day'] * 1440 + hhmm(s['time'], '')) * MINUTE


def show_clock(t):
    """Tenths of a clock second as (day, 'HH:MM:SS')."""
    d, r = divmod(t, DAY)
    s = r // 10
    return d, f'{s // 3600:02d}:{s // 60 % 60:02d}:{s % 60:02d}'


# ---------------------------------------------------------------- the walking network (§16.2)

def way_steps(metres, speed):
    """A way's time in steps: ⌈metres × 10 / speed − 1e-9⌉, at least 1."""
    return max(1, math.ceil(metres * 10 / speed - 1e-9))


def next_table(npts, adj):
    """For each point i and destination j, the point after i on the quickest route (by steps) from i to j; of equal
    ones, the one whose list of point indices from i is lowest (§16.2). adj[i]: [(j, steps)]. -1 for i = j and for
    a destination not reached."""
    table = []
    for src in range(npts):
        best = {}
        heap = [(0, (src,))]
        while heap:
            cost, path = heapq.heappop(heap)
            u = path[-1]
            if u in best:
                continue
            best[u] = path
            for v, w in adj[u]:
                if v not in best:
                    heapq.heappush(heap, (cost + w, path + (v,)))
        table.append([best[j][1] if j in best and j != src else -1 for j in range(npts)])
    return table


def route(npts, adj, src, dst):
    """The points of the quickest route from src to dst by §16.2's rule (next_table's), or None when there is none."""
    best = {}
    heap = [(0, (src,))]
    while heap:
        cost, path = heapq.heappop(heap)
        u = path[-1]
        if u in best:
            continue
        best[u] = path
        if u == dst:
            return list(path)
        for v, w in adj[u]:
            if v not in best:
                heapq.heappush(heap, (cost + w, path + (v,)))
    return None


# ---------------------------------------------------------------- zones' geometry (the validator only, §16.2)

def seg_dist(x, y, a, b):
    """The distance in plan from (x, y) to the segment a–b."""
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    ll = dx * dx + dy * dy
    t = 0.0 if ll == 0 else max(0.0, min(1.0, ((x - ax) * dx + (y - ay) * dy) / ll))
    return math.hypot(x - (ax + t * dx), y - (ay + t * dy))


def in_outline(x, y, poly):
    """Whether (x, y) lies inside the outline (even-odd rule)."""
    inside = False
    n = len(poly)
    for i in range(n):
        (x1, y1), (x2, y2) = poly[i], poly[(i + 1) % n]
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            inside = not inside
    return inside


# ---------------------------------------------------------------- the validator


def expand_reactions(rs, works):
    """The reactions as the step reads them (§16.7, milestone AG2): a permit reaction giving a work's task
    ("$isolate", "$deisolate", "$assign") stands for one reaction per work that names that task, in the works' order
    (the model files', each file's in order), with that work and its task; a reaction on a list of faults with
    `"work": "$"` stands for one reaction per fault, in the list's order, with the work that repairs it. Every other
    reaction stands for itself. Each in the file's order, at its place."""
    out = []
    for r in rs:
        k, v = next(iter(r['on'].items()))
        t = r['task']
        if k == 'permit' and isinstance(t, str) and t.startswith('$'):
            for w in works:
                if t[1:] in w:
                    out.append(dict(r, task=w[t[1:]], work=w['id']))
        elif k == 'fault' and r.get('work') == '$':
            for f in v:
                out.append(dict(r, on={'fault': f}, work=next(w['id'] for w in works if w.get('repairs') == f)))
        else:
            out.append(r)
    return out

class Staff:
    """A checked staff.json with everything the step needs, built once (the engine's state is in StaffRun)."""

    def __init__(self, d, b, m):
        self.d, self.b, self.m = d, b, m
        w = 'staff.json'
        keys(d, ('format', 'version', 'origin', 'gate', 'speeds', 'places', 'ways', 'next', 'roles', 'rosters',
                 'people', 'routines', 'tasks', 'messages'), ('reactions', 'zones', 'put_right', 'lifts', 'vehicles',
                                                             'audio'),
             w)
        need(d['format'] == STAFF_FORMAT, 'bad_format', f'{w}: format must be "{STAFF_FORMAT}"')
        need(d['version'] == 1 and not isinstance(d['version'], bool), 'bad_version', f'{w}: version must be 1')
        clock = b.plant.get('clock')
        need(clock is not None, 'missing_key', 'plant.json.clock: a plant with staff.json has a clock (§16.1)')
        self.ds = clock['day_scale']
        self.tpm = MINUTE // self.ds              # steps in a clock minute
        self.week = clock['week']
        self.check_speeds(d['speeds'])
        self.check_places(d['places'])
        if b.tools_doc is not None:     # the tools carried (REALISM.md §2.3): kept at the places just checked
            from ref.plant3d_hands import check_tools
            b.tools = check_tools(b.tools_doc, self)
        if m.hands or m.meters:         # their tools and modes name tools.json's, before the tasks name them
            from ref.plant3d_hands import check_tool_refs
            check_tool_refs(b, m)
        self.check_zones(d.get('zones', []))
        self.check_audio(d.get('audio'))
        self.check_lifts(d.get('lifts', []))
        self.check_ways(d['ways'])
        self.check_next(d['next'])
        self.origin = self.place_ref(d['origin'], f'{w}.origin')
        self.gate = self.place_ref(d['gate'], f'{w}.gate')
        need(self.places[self.gate]['kind'] in ('door', 'point', 'muster'), 'bad_value',
             f'{w}.gate: a door, point or muster place')
        self.check_reach()
        self.messages = d['messages']
        need(isinstance(self.messages, dict), 'bad_type', f'{w}.messages')
        for k, v in self.messages.items():
            ident(k, f'{w}.messages')
            need(isinstance(v, str) and 1 <= len(v) <= 200, 'bad_type', f'{w}.messages.{k}: text of 1–200 characters')
        self.check_roles(d['roles'])
        self.check_rosters(d['rosters'])
        self.check_people(d['people'])
        self.check_vehicles(d.get('vehicles', []))
        # (the drive network matters only with vehicles: a file without them keeps S1's rules, §21)
        need(self.vehicles or not any(x[3] == 'drive' for x in d['ways']), 'bad_ref',
             f'{w}.ways: drive ways only with vehicles (§21.4)')
        need(not self.vehicles or len(self.drive_places) <= MAX['drive_places'], 'limit',
             f'{w}: over {MAX["drive_places"]} stops and depots')
        need(self.homes or not any('off' in r for r in self.role_list), 'bad_ref',
             f'{w}.roles: an off-duty routine (`off`) only in a file with homes (§21.2)')
        need(self.homes or not any(self.off_site), 'bad_ref', f'{w}.places: off_site only in a file with homes (§21.1)')
        self.tasks = {}
        self.task_ix = {}
        tl = lst(d['tasks'], f'{w}.tasks')
        need(len(tl) <= MAX['tasks'], 'limit', f'{w}.tasks: over {MAX["tasks"]}')
        for i, t in enumerate(tl):
            need(isinstance(t, dict), 'bad_type', f'{w}.tasks[{i}]')
            ident(t.get('id'), f'{w}.tasks[{i}].id')
            need(t['id'] not in self.tasks, 'dup_id', f'{w}: task {t["id"]} twice')
            self.task_ix[t['id']] = i
            self.tasks[t['id']] = t
        self.task_list = tl
        self.discuss = None             # discussions.json, checked (REALISM.md §6.3.1), before the steps name them
        if b.discuss_doc is not None:
            from ref import plant3d_discuss as DC
            self.discuss = DC.check(b.discuss_doc, self, m)
            m.finish()
        self.check_routines(d['routines'])
        for t in tl:
            self.check_task(t)
        for x in m.works:
            for k in WORK_TASKS:        # the tasks the generic permit reactions give for it (§16.7, AG2): before
                if k in x:              # the reactions are made from them
                    need(x[k] in self.tasks, 'bad_ref', f'work {x["id"]}.{k}: no task {x[k]!r} in staff.json')
        self.check_reactions(d.get('reactions', []))
        self.check_put_right(d.get('put_right', {}))
        self.check_task_refs()
        self.check_authority()
        for x in m.works:
            if 'task' in x:
                need(x['task'] in self.tasks, 'bad_ref', f'work {x["id"]}.task: no task {x["task"]!r} in staff.json')
            else:
                need(False, 'missing_key', f'work {x["id"]}.task: works of a plant with staff.json name their task '
                                           f'(§15.2)')
        # the reactions as the step reads them, worked out once: (index, reaction, its `on` kind, its value, priority)
        self.react_on = [(ri, r) + next(iter(r['on'].items())) +
                         (r.get('priority', self.tasks[r['task']].get('priority', 3)),)
                         for ri, r in enumerate(self.reactions)]
        self.has_left = any(k == 'lock_left' for _, _, k, _, _ in self.react_on)
        self.handovers = {t['id'] for t in tl if any('handover' in x for x in t['steps'])}   # (§21.2)

    # --- speeds, places, ways, next
    def check_speeds(self, s):
        w = 'staff.json.speeds'
        keys(s, ('walk', 'stair', 'ladder'), ('drive', 'lift'), w)
        for k, v in s.items():
            num(v, f'{w}.{k}', 0.01, 100)
        self.speeds = s

    def check_places(self, pl):
        w = 'staff.json.places'
        lst(pl, w)
        need(len(pl) <= MAX['places'], 'limit', f'{w}: over {MAX["places"]}')
        self.places, self.pix = [], {}
        self.points = []            # place indices of the points, in place order
        self.point_no = {}          # place index -> point number
        self.rooms = {}             # room -> [place indices]
        self.work_at = {}           # code -> its work place (the first)
        self.work_places = {}       # code -> every work place of it (a hand action's place, REALISM.md §2.15)
        for i, p in enumerate(pl):
            wp = f'{w}[{i}]'
            keys(p, ('id', 'at', 'kind'), ('room', 'yaw', 'pose', 'kks', 'zones', 'off_site', 'hidden'), wp)
            for k in ('off_site', 'hidden'):        # §21.1: outside the fence; drawn by nobody (the app's)
                need(p.get(k, True) is True, 'bad_value', f'{wp}.{k}: true')
            ident(p['id'], f'{wp}.id')
            need(p['id'] not in self.pix, 'dup_id', f'{wp}: place {p["id"]} twice')
            lst(p['at'], f'{wp}.at', 3, 3)
            for c in p['at']:
                num(c, f'{wp}.at')
            need(p['kind'] in PLACE_KINDS, 'bad_value', f'{wp}.kind: one of {PLACE_KINDS}')
            if 'room' in p:
                ident(p['room'], f'{wp}.room')
                self.rooms.setdefault(p['room'], []).append(i)
            num(p.get('yaw', 0), f'{wp}.yaw', 0, 360)
            need(p.get('pose', 'stand') in POSES, 'bad_value', f'{wp}.pose: one of {POSES}')
            if p['kind'] == 'work':
                need('kks' in p, 'missing_key', f'{wp}.kks: a work place names its equipment')
                self.m.kks_ref(p['kks'], f'{wp}.kks')
                self.work_at.setdefault(p['kks'], i)
                self.work_places.setdefault(p['kks'], set()).add(i)
            else:
                need('kks' not in p, 'unknown_key', f'{wp}.kks: only on a work place')
            if p['kind'] == 'point':
                self.point_no[i] = len(self.points)
                self.points.append(i)
            self.pix[p['id']] = i
            self.places.append(p)
        need(len(self.points) <= MAX['points'], 'limit', f'{w}: over {MAX["points"]} points')
        need(self.points, 'bad_ref', f'{w}: the walking network has no point')
        self.door = {r: next((i for i in ix if self.places[i]['kind'] == 'door'), None) for r, ix in self.rooms.items()}
        self.off_site = [p.get('off_site', False) for p in self.places]
        # the drive network's places (stops and depots, §21.4), numbered in place order
        self.drive_no = {i: k for k, i in enumerate(i for i, p in enumerate(self.places) if p['kind'] in DRIVE_KINDS)}
        self.drive_places = sorted(self.drive_no, key=self.drive_no.get)

    def check_audio(self, a):
        """`audio` (REALISM.md §8.5): the zones where personal audio is banned, the Ex zones where the phone itself is,
        the clock minutes [min, max] an observer sharing a zone takes to notice, and the volume from which calls are
        missed; `rooms` (the user, 2026-11-03), the rooms beyond the zones where music is banned too (the control room:
        its operators answer alarms). Without it nobody's music or phone is an act (the kinds are ACT_KINDS alone)."""
        self.audio = None
        self.kinds = ACT_KINDS
        if a is None:
            return
        w = 'staff.json.audio'
        need(isinstance(a, dict), 'bad_type', w)
        keys(a, ('banned', 'notice', 'mask'), ('ex', 'rooms'), w)
        sets = {}
        for k in ('banned', 'ex'):
            zl = lst(a.get(k, []), f'{w}.{k}', 1 if k == 'banned' else 0, MAX['zones'])
            for z in zl:
                need(isinstance(z, str) and z in self.zone_ix, 'bad_ref', f'{w}.{k}: no zone {z!r}')
            need(len(set(zl)) == len(zl), 'dup_id', f'{w}.{k}')
            sets[k] = {self.zone_ix[z] for z in zl}
        nt = lst(a['notice'], f'{w}.notice', 2, 2)
        for x in nt:
            need(type(x) is int and 0 <= x <= NOTICE_MAX, 'bad_number',
                 f'{w}.notice: whole clock minutes from 0 to {NOTICE_MAX}')
        need(nt[0] <= nt[1], 'bad_number', f'{w}.notice: [min, max], min not above max')
        need(type(a['mask']) is int and 1 <= a['mask'] <= 100, 'bad_number', f'{w}.mask: a whole volume from 1 to 100')
        need(sets['ex'] <= sets['banned'], 'bad_ref', f'{w}.ex: an Ex zone bans music too: list it in banned')
        rl = lst(a.get('rooms', []), f'{w}.rooms', 0, MAX['places'])
        for r in rl:
            need(isinstance(r, str) and r in self.rooms, 'bad_ref', f'{w}.rooms: no room {r!r}')
        need(len(set(rl)) == len(rl), 'dup_id', f'{w}.rooms')
        self.audio = {'banned': sets['banned'], 'ex': sets['ex'], 'notice': list(nt), 'mask': a['mask'],
                      'rooms': set(rl)}
        self.kinds = ACT_KINDS + AUDIO_KINDS

    def check_zones(self, zones):
        """Zones (§16.2): plan outlines with a height range and the PPE needed there; each place's `zones` must list,
        in file order, exactly the zones it lies in, and no place lies within 1 cm of a zone's edge or height limits
        (`bad_zone`), so the engines never test geometry."""
        w = 'staff.json.zones'
        lst(zones, w)
        need(len(zones) <= MAX['zones'], 'limit', f'{w}: over {MAX["zones"]}')
        self.zones, self.zone_ix = zones, {}
        for i, z in enumerate(zones):
            wz = f'{w}[{i}]'
            keys(z, ('id', 'outline', 'z', 'ppe'), ('title',), wz)
            ident(z['id'], f'{wz}.id')
            need(z['id'] not in self.zone_ix, 'dup_id', f'{wz}: zone {z["id"]} twice')
            if 'title' in z:
                need(isinstance(z['title'], str) and 1 <= len(z['title']) <= 60, 'bad_type', f'{wz}.title')
            for q in lst(z['outline'], f'{wz}.outline', 3, 64):
                lst(q, f'{wz}.outline', 2, 2)
                num(q[0], f'{wz}.outline')
                num(q[1], f'{wz}.outline')
            lst(z['z'], f'{wz}.z', 2, 2)
            num(z['z'][0], f'{wz}.z')
            num(z['z'][1], f'{wz}.z', z['z'][0])
            need(z['z'][1] > z['z'][0], 'bad_number', f'{wz}.z: [low, high], high above low')
            for a in lst(z['ppe'], f'{wz}.ppe', 1, len(PPE)):
                need(a in PPE, 'bad_value', f'{wz}.ppe: one of {PPE}')
            need(len(set(z['ppe'])) == len(z['ppe']), 'dup_id', f'{wz}.ppe')
            self.zone_ix[z['id']] = i
        self.place_zones = []       # per place: its zone indexes, in file order
        for i, p in enumerate(self.places):
            wp = f'staff.json.places[{i}]'
            listed = lst(p.get('zones', []), f'{wp}.zones', 0, MAX['zones'])
            for x in listed:
                need(isinstance(x, str) and x in self.zone_ix, 'bad_ref', f'{wp}.zones: no zone {x!r}')
            inside = []
            for k, z in enumerate(zones):
                x, y, h = p['at']
                lo, hi = z['z']
                edge = min(seg_dist(x, y, z['outline'][j], z['outline'][(j + 1) % len(z['outline'])])
                           for j in range(len(z['outline'])))
                ins = in_outline(x, y, z['outline'])
                need(not (edge < ZONE_EDGE and lo - ZONE_EDGE <= h <= hi + ZONE_EDGE)
                     and not (ins and (abs(h - lo) < ZONE_EDGE or abs(h - hi) < ZONE_EDGE)), 'bad_zone',
                     f'{wp}: {p["id"]} lies within 1 cm of the edge or height limits of zone {z["id"]}')
                if ins and lo < h < hi:
                    inside.append(z['id'])
            need(listed == inside, 'bad_zone', f'{wp}.zones: {listed}, its place lies in {inside} (in file order)')
            self.place_zones.append([self.zone_ix[x] for x in inside])

    def check_lifts(self, lifts):
        """staff.json's lifts (§20.4): a `point` place per landing of a model lift, in order; a point is a landing of one
        lift at most."""
        w = 'staff.json.lifts'
        lst(lifts, w)
        model = {x['id']: x for x in self.m.lifts}
        self.lifts = []             # [(lift id, [landing places])], in file order
        self.landing = {}           # place index -> (staff lift index, landing index)
        for i, x in enumerate(lifts):
            wl = f'{w}[{i}]'
            keys(x, ('lift', 'landings'), (), wl)
            need(isinstance(x['lift'], str) and x['lift'] in model, 'bad_ref', f'{wl}.lift: no lift {x["lift"]!r} in '
                                                                             f'the model')
            need(x['lift'] not in [y for y, _ in self.lifts], 'dup_id', f'{wl}.lift: {x["lift"]} twice')
            n = len(model[x['lift']]['landings'])
            lst(x['landings'], f'{wl}.landings', n, n)
            pts = []
            for k, pid in enumerate(x['landings']):
                q = self.place_ref(pid, f'{wl}.landings[{k}]')
                need(self.places[q]['kind'] == 'point', 'bad_value', f'{wl}.landings[{k}]: a point place')
                need(q not in self.landing, 'dup_id', f'{wl}.landings[{k}]: {pid} is a landing already')
                self.landing[q] = (i, k)
                pts.append(q)
            self.lifts.append((x['lift'], pts))

    def place_ref(self, x, where):
        need(isinstance(x, str) and x in self.pix, 'bad_ref', f'{where}: no place {x!r}')
        return self.pix[x]

    def check_ways(self, ways):
        w = 'staff.json.ways'
        lst(ways, w)
        need(len(ways) <= MAX['ways'], 'limit', f'{w}: over {MAX["ways"]}')
        self.ways = {}                              # (a, b) -> steps, both directions
        self.adj = [[] for _ in self.points]        # point number -> [(point number, steps)]
        self.stub = {}                              # non-point place -> (its point, steps)
        self.lift_way = {}                          # (a, b) -> the staff lift index of a lift way (§20.4)
        walking = [[] for _ in self.points]         # adj without the lift ways: the stairs routes' network
        self.drive_adj = [[] for _ in self.drive_places]    # drive number -> [(drive number, steps)] (§21.4)
        for i, x in enumerate(ways):
            wi = f'{w}[{i}]'
            lst(x, wi, 4, 4)
            a, b = self.place_ref(x[0], f'{wi}[0]'), self.place_ref(x[1], f'{wi}[1]')
            need(a != b, 'bad_ref', f'{wi}: a way joins two places')
            metres = num(x[2], f'{wi}[2]', 0, 1e5)
            need(metres > 0, 'bad_number', f'{wi}[2]: metres > 0')
            need(x[3] in WALK_MODES or x[3] == 'lift' and self.lifts or x[3] == 'drive', 'bad_value',
                 f'{wi}[3]: one of {WALK_MODES}, or drive' + (", or 'lift'" if self.lifts else ''))
            if x[3] == 'drive':     # a vehicles' way between stops and depots (§21.4)
                need('drive' in self.speeds, 'missing_key', 'staff.json.speeds.drive: a plant with drive ways has a '
                                                            'driving speed (§16.8)')
                need(self.places[a]['kind'] in DRIVE_KINDS and self.places[b]['kind'] in DRIVE_KINDS, 'bad_way',
                     f'{wi}: a drive way joins two stop or depot places')
            if x[3] == 'lift':
                need('lift' in self.speeds, 'missing_key', 'staff.json.speeds.lift: a plant with lift ways has a '
                                                           'nominal lift speed (§20.4)')
                la, lb = self.landing.get(a), self.landing.get(b)
                need(la is not None and lb is not None and la[0] == lb[0], 'bad_ref',
                     f'{wi}: a lift way joins two landings of one lift')
            pa, pb = self.places[a]['at'], self.places[b]['at']
            need(metres + 1e-9 >= math.dist(pa, pb), 'bad_way',
                 f'{wi}: {metres} m is shorter than the straight line between its places ({math.dist(pa, pb):.3f} m)')
            key = (min(a, b), max(a, b))
            need(key not in self.ways, 'dup_id', f'{wi}: a second way between {x[0]} and {x[1]}')
            st = way_steps(metres, self.speeds[x[3]])
            self.ways[key] = st
            if x[3] == 'drive':
                self.drive_adj[self.drive_no[a]].append((self.drive_no[b], st))
                self.drive_adj[self.drive_no[b]].append((self.drive_no[a], st))
                continue
            ia, ib = a in self.point_no, b in self.point_no
            if x[3] == 'lift':
                self.lift_way[key] = self.landing[a][0]
            if ia and ib:
                self.adj[self.point_no[a]].append((self.point_no[b], st))
                self.adj[self.point_no[b]].append((self.point_no[a], st))
                if x[3] != 'lift':
                    walking[self.point_no[a]].append((self.point_no[b], st))
                    walking[self.point_no[b]].append((self.point_no[a], st))
            else:
                need(ia or ib, 'bad_ref', f'{wi}: a way joins a point to a point or a place to its point')
                p, q = (b, a) if ia else (a, b)
                need(p not in self.stub, 'bad_ref', f'{wi}: {self.places[p]["id"]} has a second way (a place other '
                                                    f'than a point has exactly one, to a point)')
                self.stub[p] = (q, st)
        for i, p in enumerate(self.places):
            need(i in self.point_no or i in self.stub, 'bad_ref', f'staff.json: place {p["id"]} has no way to a point')
        # the stairs beside each lift way (§20.4): the quickest route from each end to the other over the walking ways
        # alone, by §16.2's rule from its start (place indexes, both ends included)
        self.stairs = {}
        for a, b in self.lift_way:
            for u, v in ((a, b), (b, a)):
                r = route(len(self.points), walking, self.point_no[u], self.point_no[v])
                need(r is not None, 'unreachable', f'staff.json: no stairs beside the lift way {self.places[u]["id"]}–'
                                                   f'{self.places[v]["id"]} (a route over walking ways alone, §20.4)')
                self.stairs[(u, v)] = [self.points[k] for k in r]
        # a vehicle's routes (§21.4): the quickest over drive ways, §16.2's tie rule, searched once here
        self.drive_next = next_table(len(self.drive_places), self.drive_adj)

    def check_next(self, nx):
        w = 'staff.json.next'
        n = len(self.points)
        lst(nx, w, n, n)
        for i, row in enumerate(nx):
            lst(row, f'{w}[{i}]', n, n)
            for x in row:
                need(isinstance(x, int) and not isinstance(x, bool), 'bad_number', f'{w}[{i}]: point indexes')
        want = next_table(n, self.adj)
        for i in range(n):
            for j in range(n):
                need(nx[i][j] == want[i][j], 'bad_ref', f'{w}[{i}][{j}]: {nx[i][j]}, the route\'s rule gives '
                                                        f'{want[i][j]} (§16.2)')
        self.next = nx

    def check_reach(self):
        o = self.origin
        start = self.point_no[o] if o in self.point_no else self.point_no[self.stub[o][0]]
        for j, pi in enumerate(self.points):
            need(j == start or self.next[start][j] >= 0, 'unreachable',
                 f'staff.json: place {self.places[pi]["id"]} is not reached on foot from {self.places[o]["id"]}')

    # --- roles, rosters, people
    def check_roles(self, roles):
        w = 'staff.json.roles'
        lst(roles, w, 1)
        need(len(roles) <= MAX['roles'], 'limit', f'{w}: over {MAX["roles"]}')
        self.roles, self.role_ix = {}, {}
        for i, r in enumerate(roles):
            wr = f'{w}[{i}]'
            keys(r, ('id', 'title', 'discipline', 'authority', 'routine', 'play'), ('look', 'ppe', 'requests', 'off'),
                 wr)
            ident(r['id'], f'{wr}.id')
            need(r['id'] not in self.roles, 'dup_id', f'{wr}: role {r["id"]} twice')
            need(isinstance(r['title'], str) and 1 <= len(r['title']) <= 60, 'bad_type', f'{wr}.title')
            need(r['discipline'] in ROLE_DISCIPLINES, 'bad_value', f'{wr}.discipline: one of {ROLE_DISCIPLINES}')
            for a in lst(r['authority'], f'{wr}.authority', 0, len(AUTHORITIES)):
                need(a in AUTHORITIES, 'bad_value', f'{wr}.authority: {a!r} is not one of {AUTHORITIES}')
            need(len(set(r['authority'])) == len(r['authority']), 'dup_id', f'{wr}.authority')
            for a in lst(r.get('ppe', []), f'{wr}.ppe', 0, len(PPE)):
                need(a in PPE, 'bad_value', f'{wr}.ppe: one of {PPE}')
            if 'look' in r:
                ident(r['look'], f'{wr}.look')
            ident(r['routine'], f'{wr}.routine')
            if 'off' in r:
                ident(r['off'], f'{wr}.off')
            need(isinstance(r['play'], bool), 'bad_type', f'{wr}.play: true or false')
            for x in lst(r.get('requests', []), f'{wr}.requests', 0, 32):
                ident(x, f'{wr}.requests')
            self.role_ix[r['id']] = i
            self.roles[r['id']] = r
        self.role_list = roles

    def check_rosters(self, rosters):
        w = 'staff.json.rosters'
        lst(rosters, w, 1)
        need(len(rosters) <= MAX['rosters'], 'limit', f'{w}: over {MAX["rosters"]}')
        self.rosters = {}
        for i, r in enumerate(rosters):
            wr = f'{w}[{i}]'
            need(isinstance(r, dict), 'bad_type', wr)
            if r.get('kind') == 'rotation':
                keys(r, ('id', 'kind', 'cycle', 'crews', 'hours'), (), wr)
                lst(r['cycle'], f'{wr}.cycle', 1, 64)
                need(isinstance(r['crews'], dict) and r['crews'], 'bad_type', f'{wr}.crews')
                for c, off in r['crews'].items():
                    ident(c, f'{wr}.crews')
                    need(isinstance(off, int) and not isinstance(off, bool) and 0 <= off < len(r['cycle']),
                         'bad_number', f'{wr}.crews.{c}: a position in the cycle')
                need(isinstance(r['hours'], dict), 'bad_type', f'{wr}.hours')
                for code, h in r['hours'].items():
                    lst(h, f'{wr}.hours.{code}', 2, 2)
                    hhmm(h[0], f'{wr}.hours.{code}')
                    hhmm(h[1], f'{wr}.hours.{code}')
                for code in r['cycle']:
                    need(isinstance(code, str) and 1 <= len(code) <= 8, 'bad_type', f'{wr}.cycle')
            else:
                keys(r, ('id', 'kind', 'days', 'hours'), (), wr)
                need(r['kind'] == 'days', 'bad_value', f'{wr}.kind: rotation or days')
                for x in lst(r['days'], f'{wr}.days', 1, 7):
                    need(x in WEEK, 'bad_value', f'{wr}.days: of {WEEK}')
                need(len(set(r['days'])) == len(r['days']), 'dup_id', f'{wr}.days')
                lst(r['hours'], f'{wr}.hours', 2, 2)
                hhmm(r['hours'][0], f'{wr}.hours')
                hhmm(r['hours'][1], f'{wr}.hours')
            ident(r['id'], f'{wr}.id')
            need(r['id'] not in self.rosters, 'dup_id', f'{wr}: roster {r["id"]} twice')
            self.rosters[r['id']] = r

    def check_people(self, people):
        w = 'staff.json.people'
        lst(people, w, 1)
        need(len(people) <= MAX['people'], 'limit', f'{w}: over {MAX["people"]}')
        self.people, self.person_ix = people, {}
        for i, p in enumerate(people):
            wp = f'{w}[{i}]'
            keys(p, ('id', 'role', 'roster', 'call'), ('crew', 'routine', 'home', 'discipline'), wp)
            ident(p['id'], f'{wp}.id')
            need(p['id'] not in self.person_ix and p['id'] not in self.roles, 'dup_id',
                 f'{wp}: {p["id"]} is already a person or a role')
            need(p['role'] in self.roles, 'bad_ref', f'{wp}.role: no role {p["role"]!r}')
            need(p['roster'] in self.rosters, 'bad_ref', f'{wp}.roster: no roster {p["roster"]!r}')
            ro = self.rosters[p['roster']]
            if ro['kind'] == 'rotation':
                need(p.get('crew') in ro['crews'], 'bad_ref', f'{wp}.crew: one of {list(ro["crews"])}')
            else:
                need('crew' not in p, 'unknown_key', f'{wp}.crew: only in a rotation')
            need(isinstance(p['call'], str) and 1 <= len(p['call']) <= 32, 'bad_type', f'{wp}.call: 1–32 characters')
            # the post's own discipline (§16.4: a maintenance supervisor of I&C), which a task for a work of that
            # discipline goes to first (§17.3)
            need('discipline' not in p or p['discipline'] in ROLE_DISCIPLINES, 'bad_value',
                 f'{wp}.discipline: one of {ROLE_DISCIPLINES}')
            self.person_ix[p['id']] = i
        # homes (§21.1): a room with a bed, one person's at most; every person has one or none does
        self.home = []
        for i, p in enumerate(people):
            wp = f'{w}[{i}]'
            need(('home' in p) == ('home' in people[0]), 'bad_ref', f'{wp}.home: every person has a home or none does '
                                                                   f'(§21.1)')
            if 'home' not in p:
                self.home.append(None)
                continue
            need(isinstance(p['home'], str), 'bad_ref', f'{wp}.home: a room')
            beds = [j for j in self.rooms.get(p['home'], []) if self.places[j]['kind'] == 'bed']
            need(beds, 'bad_ref', f'{wp}.home: no room {p["home"]!r} with a bed')
            need(beds[0] not in self.home, 'bad_ref', f'{wp}.home: room {p["home"]} is another person\'s home')
            self.home.append(beds[0])
            need(self.off_site[beds[0]], 'bad_ref', f'{wp}.home: its bed is not off site (§21.1: off duty, people go '
                                                    f'home outside the fence)')
            need('off' in self.roles[p['role']], 'bad_ref', f'{wp}: role {p["role"]} has no off-duty routine (`off`), '
                                                           f'and a person with a home needs one (§21.2)')
        self.homes = bool(people) and 'home' in people[0]

    def check_vehicles(self, vehicles):
        """staff.json's vehicles (§16.8, §21.4): their driver's role, home depot and runs; each run's places reached
        from home over drive ways."""
        w = 'staff.json.vehicles'
        lst(vehicles, w, 0, MAX['vehicles'])
        need(self.homes or not vehicles, 'bad_ref', f'{w}: only in a file with homes (§21.4)')
        self.vehicles, self.vehicle_ix = [], {}
        lift_ids = {x for x, _ in self.lifts}
        for i, v in enumerate(vehicles):
            wv = f'{w}[{i}]'
            keys(v, ('id', 'kind', 'seats', 'driver', 'home', 'runs'), (), wv)
            ident(v['id'], f'{wv}.id')
            need(v['id'] not in self.vehicle_ix and v['id'] not in lift_ids, 'dup_id',
                 f'{wv}: {v["id"]} is already a vehicle or a lift')
            need(v['kind'] in VEHICLE_KINDS, 'bad_value', f'{wv}.kind: one of {VEHICLE_KINDS}')
            need(isinstance(v['seats'], int) and not isinstance(v['seats'], bool) and 1 <= v['seats'] <= 60,
                 'bad_number', f'{wv}.seats: 1–60')
            need(v['driver'] in self.roles, 'bad_ref', f'{wv}.driver: no role {v["driver"]!r}')
            need('drive' in self.roles[v['driver']]['authority'], 'authority', f'{wv}.driver: role {v["driver"]} '
                                                                              f'lacks drive')
            home = self.place_ref(v['home'], f'{wv}.home')
            need(self.places[home]['kind'] == 'depot', 'bad_value', f'{wv}.home: a depot place')
            runs = []
            for k, r in enumerate(lst(v['runs'], f'{wv}.runs', 1, MAX['runs'])):
                wr = f'{wv}.runs[{k}]'
                keys(r, ('at', 'stops', 'dwell'), ('days',), wr)
                at = hhmm(r['at'], f'{wr}.at')
                stops = []
                for j, x in enumerate(lst(r['stops'], f'{wr}.stops', 2, 16)):
                    q = self.place_ref(x, f'{wr}.stops[{j}]')
                    need(self.places[q]['kind'] in DRIVE_KINDS, 'bad_value', f'{wr}.stops[{j}]: a stop or depot place')
                    need(not stops or stops[-1] != q, 'bad_ref', f'{wr}.stops[{j}]: the same place twice in a row')
                    hn, qn = self.drive_no[home], self.drive_no[q]
                    need(hn == qn or self.drive_next[hn][qn] >= 0, 'unreachable',
                         f'{wr}.stops[{j}]: {x} is not reached from {v["home"]} over drive ways')
                    stops.append(q)
                need(isinstance(r['dwell'], int) and not isinstance(r['dwell'], bool) and 0 <= r['dwell'] <= 30,
                     'bad_number', f'{wr}.dwell: 0–30 clock minutes')
                days = None
                if 'days' in r:
                    days = lst(r['days'], f'{wr}.days', 1, 7)
                    for x in days:
                        need(x in WEEK, 'bad_value', f'{wr}.days: of {WEEK}')
                    need(len(set(days)) == len(days), 'dup_id', f'{wr}.days')
                # its leaving time: `at` less the drive from home to its first stop, in clock minutes rounded up
                lead = -(-self.drive_steps(home, stops[0]) // self.tpm)
                need(lead <= 720, 'bad_number', f'{wr}: its drive from {v["home"]} to its first stop takes over 12 clock '
                                                f'hours (§21.4)')
                runs.append({'at': at, 'stops': stops, 'dwell': r['dwell'], 'days': days, 'lead': lead})
            self.vehicle_ix[v['id']] = i
            self.vehicles.append({'id': v['id'], 'kind': v['kind'], 'seats': v['seats'], 'driver': v['driver'],
                                  'home': home, 'runs': runs})

    def drive_hop(self, a, b):
        """The next place on a vehicle's route from a to b (§21.4), or None at b."""
        if a == b:
            return None
        return self.drive_places[self.drive_next[self.drive_no[a]][self.drive_no[b]]]

    def drive_reaches(self, a, b):
        """Place b is a stop or depot a vehicle at a reaches over drive ways."""
        if self.drive_no.get(b) is None:
            return False
        return a == b or self.drive_next[self.drive_no[a]][self.drive_no[b]] >= 0

    def drive_steps(self, a, b):
        """The steps of a vehicle's route from a to b."""
        t = 0
        while a != b:
            c = self.drive_hop(a, b)
            t += self.ways[(min(a, c), max(a, c))]
            a = c
        return t

    # --- routines and tasks
    def at_ref(self, x, where, until=False):
        """A slot's `at` (or `until`): ('start' | 'end', signed minutes) or ('clock', minutes)."""
        m = OFFSET.fullmatch(x) if isinstance(x, str) else None
        if m:
            mins = int(m.group(3)) * 60 + int(m.group(4))
            need(mins <= 720, 'bad_clock', f'{where}: at most ±12:00')
            return (m.group(1), mins if m.group(2) == '+' else -mins)
        return ('clock', hhmm(x, where))

    def check_routines(self, routines):
        w = 'staff.json.routines'
        lst(routines, w, 1)
        need(len(routines) <= MAX['routines'], 'limit', f'{w}: over {MAX["routines"]}')
        self.routines = {}
        for i, r in enumerate(routines):
            wr = f'{w}[{i}]'
            keys(r, ('id', 'slots', 'idle'), (), wr)
            ident(r['id'], f'{wr}.id')
            need(r['id'] not in self.routines, 'dup_id', f'{wr}: routine {r["id"]} twice')
            need(r['idle'] in self.tasks, 'bad_ref', f'{wr}.idle: no task {r["idle"]!r}')
            # (an idle task isn't paused when a player takes the person: a hand action can't wait in one, §2.13)
            need(not any('hand' in s for s in self.tasks[r['idle']]['steps']), 'bad_ref',
                 f'{wr}.idle: an idle task has no hand step (REALISM.md §2.13)')
            slots = []
            for k, s in enumerate(lst(r['slots'], f'{wr}.slots', 0, 64)):
                ws = f'{wr}.slots[{k}]'
                keys(s, ('at', 'task'), ('every', 'until', 'days'), ws)
                need(s['task'] in self.tasks, 'bad_ref', f'{ws}.task: no task {s["task"]!r}')
                days = None
                if 'days' in s:         # the weekdays of the duties it is made in (§17.11: a week's list)
                    days = lst(s['days'], f'{ws}.days', 1, 7)
                    for x in days:
                        need(x in WEEK, 'bad_value', f'{ws}.days: of {WEEK}')
                    need(len(set(days)) == len(days), 'dup_id', f'{ws}.days')
                at = self.at_ref(s['at'], f'{ws}.at')
                every = until = None
                if 'every' in s or 'until' in s:
                    need('every' in s and 'until' in s, 'missing_key', f'{ws}: every and until go together')
                    mm = DUR.fullmatch(s['every']) if isinstance(s['every'], str) else None
                    need(mm is not None, 'bad_clock', f'{ws}.every: H:MM')
                    every = int(mm.group(1)) * 60 + int(mm.group(2))
                    need(0 < every <= 1440, 'bad_clock', f'{ws}.every: more than 0:00, at most 24:00')
                    until = self.at_ref(s['until'], f'{ws}.until')
                slots.append((at, every, until, s['task'], days))
            # at most 256 slots in a duty (a day's 1440 minutes and the ±12:00 around it bound every span)
            bound = 0
            for at, every, until, _, _ in slots:
                if every is None:
                    bound += 1
                else:
                    pos = lambda a: a[1] + (1440 if a[0] == 'end' else 0) + (1440 if a[0] == 'clock' else 0)  # noqa: E731
                    span = min(max(pos(until) - pos(at) + (1440 if at[0] != until[0] else 0), 0), 3 * 1440)
                    bound += span // every + 1
            need(bound <= 256, 'limit', f'{wr}: up to {bound} slots in a duty (at most 256)')
            self.routines[r['id']] = {'slots': slots, 'idle': r['idle']}
        for rid, r in self.roles.items():
            need(r['routine'] in self.routines, 'bad_ref', f'staff.json: role {rid}.routine: no routine '
                                                         f'{r["routine"]!r}')
        for p in self.people:
            if 'routine' in p:
                need(p['routine'] in self.routines, 'bad_ref', f'staff.json: person {p["id"]}.routine: no routine '
                                                              f'{p["routine"]!r}')
        # off-duty routines (§21.2): slots from the duty before (prev), the duty after (next) or a clock time, none
        # repeated; never a duty routine, whose slots are from the duty's start or end
        duty = {r['routine'] for r in self.roles.values()} | {p['routine'] for p in self.people if 'routine' in p}
        self.off_routines = set()
        for rid, r in self.roles.items():
            if 'off' in r:
                need(r['off'] in self.routines, 'bad_ref', f'staff.json: role {rid}.off: no routine {r["off"]!r}')
                need(r['off'] not in duty, 'bad_ref', f'staff.json: role {rid}.off: {r["off"]} is a duty routine')
                self.off_routines.add(r['off'])
        for rid, r in self.routines.items():
            for k, (at, every, until, task, _) in enumerate(r['slots']):
                ws = f'staff.json.routines.{rid}.slots[{k}]'
                if rid in self.off_routines:
                    need(task not in self.tasks or 'resume' not in self.tasks[task], 'bad_ref',
                         f'{ws}: an off-duty task is no job held for the next duty (`resume`, §21.2)')
                    need(every is None, 'bad_ref', f'{ws}: an off-duty slot is not repeated (§21.2)')
                    need(at[0] in ('prev', 'next', 'clock'), 'bad_clock', f'{ws}.at: prev±H:MM, next±H:MM or HH:MM in '
                                                                           f'an off-duty routine')
                else:
                    need(at[0] in ('start', 'end', 'clock') and (until is None or until[0] in ('start', 'end', 'clock')),
                         'bad_clock', f'{ws}: start±H:MM, end±H:MM or HH:MM in a duty routine')

    def routine_of(self, i):
        """A person's routine: their own `routine` (§17.8), else their role's."""
        p = self.people[i]
        return self.routines[p.get('routine', self.roles[p['role']]['routine'])]

    def work_ref(self, x, where, dollar=True):
        need(isinstance(x, str) and (x == '$' and dollar or x in {w['id'] for w in self.m.works}), 'bad_ref',
             f'{where}: no work {x!r}')
        return x

    def check_task(self, t):
        w = f'staff.json: task {t["id"]}'
        keys(t, ('id', 'title', 'steps'), ('priority', 'interruptible', 'work', 'resume'), w)
        locker = False          # a go to a locker before (a ppe step that puts on comes after one, §17.11)
        need(t.get('resume', 'next_duty') == 'next_duty', 'bad_value', f'{w}.resume: "next_duty" (§17.10)')
        need(isinstance(t['title'], str) and 1 <= len(t['title']) <= 120, 'bad_type', f'{w}.title')
        pr = t.get('priority', 3)
        need(isinstance(pr, int) and not isinstance(pr, bool) and 1 <= pr <= 5, 'bad_number', f'{w}.priority: 1–5')
        need(isinstance(t.get('interruptible', True), bool), 'bad_type', f'{w}.interruptible')
        if 'work' in t:
            self.work_ref(t['work'], f'{w}.work', False)
        steps = lst(t['steps'], f'{w}.steps', 1, MAX['task_steps'])
        desk = False
        for i, s in enumerate(steps):
            ws = f'{w}.steps[{i}]'
            need(isinstance(s, dict), 'bad_type', ws)
            for k, ms in LATER.items():
                need(k not in s, 'unknown_key', f'{ws}.{k}: not before milestone {ms} (PLANT3D.md §17.8)')
            if 'unsafe' in s:           # a shortcut: an unsafe act while the step is current (§16.7)
                need(s['unsafe'] is True, 'bad_value', f'{ws}.unsafe: true')
                s = {k2: v for k2, v in s.items() if k2 != 'unsafe'}
            kinds = [k for k in STEP_KINDS if k in s and not (k == 'tool' and ('work' in s or 'hand' in s))]
            need(len(kinds) == 1, 'bad_kind', f'{ws}: exactly one of {STEP_KINDS}')
            k = kinds[0]
            x = s[k]
            if k == 'go':
                keys(s, ('go',), ('else',), ws)
                p = self.go_target(x, ws)
                if p is not None:
                    desk = desk or self.places[p]['kind'] == 'desk'
                    locker = locker or self.places[p]['kind'] == 'locker'
                elif isinstance(x, dict) and x.get('kind') == 'desk':
                    desk = True
                elif isinstance(x, dict) and x.get('kind') == 'locker':
                    locker = True
            elif k == 'ppe':
                keys(s, ('ppe',), (), ws)
                if x != 'off':
                    if x != 'role':
                        for a in lst(x, f'{ws}.ppe', 1, len(PPE)):
                            need(a in PPE, 'bad_value', f'{ws}.ppe: "role", "off" or items of {PPE}')
                        need(len(set(x)) == len(x), 'dup_id', f'{ws}.ppe')
                    need(locker, 'bad_ref', f'{ws}.ppe: PPE is put on at a locker (a go to one first)')
            elif k == 'tool':           # REALISM.md §2.3, §2.13
                keys(s, ('tool',), ('else',), ws)
                tools = self.b.tools
                need(tools is not None, 'bad_ref', f'{ws}.tool: the plant has no tools.json')
                if x != 'off':
                    for a in lst(x, f'{ws}.tool', 1, 12):
                        need(a in tools['ix'], 'bad_ref', f'{ws}.tool: no tool {a!r} (or "off")')
                    need(len(set(x)) == len(x), 'dup_id', f'{ws}.tool')
            elif k == 'hand':           # REALISM.md §2.4, §2.13
                keys(s, ('hand', 'kks'), ('tool', 'value', 'else', 'slip'), ws)
                h = self.m.hand_keys.get((s['kks'], x)) if isinstance(s['kks'], str) and isinstance(x, str) else None
                need(h is not None, 'bad_ref', f'{ws}: no hand action {x!r} on {s["kks"]!r}')
                need(s['kks'] in self.work_at, 'bad_ref', f'{ws}: {s["kks"]!r} has no work place (a hand action is '
                                                          f'done there)')
                need(('tool' in s) == ('tools' in h), 'missing_key' if 'tools' in h else 'unknown_key',
                     f'{ws}.tool: the tool it is done with (none for a bare-hand action)')
                need('tool' not in s or s['tool'] in h['tools'], 'bad_value', f'{ws}.tool: one of {h.get("tools")}')
                need(('value' in s) == ('input' in h), 'missing_key' if 'input' in h else 'unknown_key',
                     f'{ws}.value: the quantity given, for an action with an input')
                if 'value' in s:
                    num(s['value'], f'{ws}.value', h['range'][0], h['range'][1])
                if 'slip' in s:
                    sl = s['slip']
                    keys(sl, ('per_mille', 'set', 'text'), (), f'{ws}.slip')
                    need(type(sl['per_mille']) is int and 1 <= sl['per_mille'] <= 1000, 'bad_number',
                         f'{ws}.slip.per_mille: 1–1000')
                    need(isinstance(sl['set'], dict) and sl['set'], 'bad_type', f'{ws}.slip.set')
                    comp = {k2 for y in self.m.hands for k2 in list(y.get('set', {})) +
                            ([y['input']] if 'input' in y else [])}
                    for k2, v2 in sl['set'].items():
                        need(k2 in comp, 'bad_ref', f'{ws}.slip.set.{k2}: not a component state (one a hand action '
                                                    f'writes)')
                        num(v2, f'{ws}.slip.set.{k2}')
                    need(isinstance(sl['text'], str) and 1 <= len(sl['text']) <= 200, 'bad_type', f'{ws}.slip.text')
            elif k == 'stop':
                keys(s, ('stop',), (), ws)
                need(x == 'act', 'bad_value', f'{ws}.stop: "act" (the act the task was given for)')
            elif k == 'work':
                keys(s, ('work',), ('anim', 'tool'), ws)
                self.minutes(x, f'{ws}.work')
                for a in ('anim', 'tool'):
                    if a in s:
                        ident(s[a], f'{ws}.{a}')
            elif k == 'read':
                keys(s, ('read',), ('expect', 'tol', 'test', 'via', 'else'), ws)
                need('else' not in s or 'via' in s, 'unknown_key', f'{ws}.else: only a read through a meter fails '
                                                                   f'(REALISM.md §2.13)')
                if 'via' in s:          # through a meter (REALISM.md §2.5): a meter of its code
                    mt = self.m.meter_ix.get(s['via']) if isinstance(s['via'], str) else None
                    need(mt is not None and mt['kks'] == x, 'bad_ref', f'{ws}.via: no meter {s["via"]!r} of {x!r}')
                else:
                    need(isinstance(x, str) and x in self.m_show(), 'bad_ref', f'{ws}.read: {x!r} has no show binding')
                if 'expect' in s:
                    lst(s['expect'], f'{ws}.expect', 2, 2)
                    num(s['expect'][0], f'{ws}.expect')
                    num(s['expect'][1], f'{ws}.expect', s['expect'][0])
                num(s.get('tol', 0), f'{ws}.tol', 0)
                need(s.get('test', 'gas') == 'gas', 'bad_value', f'{ws}.test: gas')
                need('test' not in s or 'expect' in s, 'missing_key', f'{ws}.expect: a gas test has its safe range '
                                                                       f'(§17.12)')
            elif k == 'op':
                keys(s, ('op',), ('else',), ws)
                keys(x, ('kks', 'do', 'where'), ('value', 'trip'), f'{ws}.op')
                o = self.m.op_keys.get((x['kks'], x['do'], x.get('trip')))
                need(o is not None, 'bad_ref', f'{ws}.op: no op {x["do"]!r} on {x["kks"]!r}')
                need(x['where'] in o['where'], 'bad_value', f'{ws}.op.where: one of the op\'s own {o["where"]}')
                need(x['where'] != 'screen' or desk, 'bad_ref', f'{ws}.op: a screen op comes after a go to a desk')
                if 'value' in x:
                    num(x['value'], f'{ws}.op.value')
            elif k == 'permit':
                keys(s, ('permit',), ('else',), ws)
                keys(x, ('work', 'action'), (), f'{ws}.permit')
                self.work_ref(x['work'], f'{ws}.permit.work')
                need(x['action'] in PERMIT_AUTH, 'bad_value', f'{ws}.permit.action: one of {list(PERMIT_AUTH)}')
            elif k in ('jsa', 'talk'):     # REALISM.md §8.6: a JSA made, a toolbox talk given
                keys(s, (k,), ('else',), ws)
                self.work_ref(x, f'{ws}.{k}')
            elif k == 'wo':
                from ref import plant3d_wo as WO      # REALISM.md §2.20
                need(self.b.wo_ids is not None, 'bad_ref', f'{ws}.wo: the plant has no workorders.json')
                keys(s, ('wo',), ('else',), ws)
                keys(x, ('work', 'action'), ('data',), f'{ws}.wo')
                self.work_ref(x['work'], f'{ws}.wo.work')
                need(x['action'] in WO.ACTIONS, 'bad_value', f'{ws}.wo.action: one of {list(WO.ACTIONS)}')
                if 'data' in x:
                    lst(x['data'], f'{ws}.wo.data', 0, 4)
            elif k in ('issue', 'order'):
                # REALISM.md §2.23: {"issue": part, "qty": n, "for": "$" | work} (settled in the code: its work under
                # "for", since "work" is a step kind of its own), {"order": part, "qty"?: n}
                st_ = self.b.stores
                need(st_ is not None, 'bad_ref', f'{ws}.{k}: the plant has no stores.json')
                keys(s, (k, 'qty', 'for') if k == 'issue' else (k,), ('else',) if k == 'issue' else ('qty', 'else'), ws)
                need(isinstance(x, str) and x in st_['ix'], 'bad_ref', f'{ws}.{k}: no part {x!r} in stores.json')
                if 'qty' in s:
                    need(type(s['qty']) is int and 1 <= s['qty'] <= 9999, 'bad_number', f'{ws}.qty: 1 to 9,999')
                if k == 'issue':
                    self.work_ref(s['for'], f'{ws}.for')
            elif k in ('lock', 'unlock'):
                keys(s, (k,), ('else',), ws)
                keys(x, ('work', 'point'), (), f'{ws}.{k}')
                self.work_ref(x['work'], f'{ws}.{k}.work')
                pt = x['point']
                need(pt == 'all' or isinstance(pt, int) and not isinstance(pt, bool) and 0 <= pt < 16, 'bad_value',
                     f'{ws}.{k}.point: a point index or "all"')
            elif k == 'say':
                keys(s, ('say', 'to'), (), ws)
                need(x in self.messages, 'bad_ref', f'{ws}.say: no message {x!r}')
                to = s['to']
                need(to == 'channel' or to in self.roles or to in self.person_ix, 'bad_ref',
                     f'{ws}.to: a role, a person or "channel"')
            elif k == 'wait':
                keys(s, ('wait',), (), ws)
                need(isinstance(x, dict), 'bad_type', f'{ws}.wait')
                if 'until' in x:
                    keys(x, ('until',), ('minutes', 'else'), f'{ws}.wait')
                    self.m.cond(x['until'], f'{ws}.wait.until')
                elif 'issued' in x:     # REALISM.md §2.24: a part issued against the work
                    keys(x, ('issued',), ('minutes', 'else', 'fitting'), f'{ws}.wait')
                    need(x.get('fitting', True) is True, 'bad_type', f'{ws}.wait.fitting: true, or left out')
                    lst(x['issued'], f'{ws}.wait.issued', 2, 2)
                    from ref import plant3d_stores as SR
                    SR.check_service_part(self.b, x['issued'][0], f'{ws}.wait.issued')
                    self.work_ref(x['issued'][1], f'{ws}.wait.issued')
                else:
                    keys(x, ('permit',), ('minutes', 'else'), f'{ws}.wait')
                    lst(x['permit'], f'{ws}.wait.permit', 2, 2)
                    self.work_ref(x['permit'][0], f'{ws}.wait.permit')
                    need(x['permit'][1] in STATE_NAMES[1:10], 'bad_value', f'{ws}.wait.permit: a state requested '
                                                                           f'to closed')
                if 'minutes' in x:
                    self.minutes(x['minutes'], f'{ws}.wait.minutes', 1)
                if 'else' in x:
                    self.else_ref(x['else'], i, len(steps), f'{ws}.wait.else')
            elif k == 'call':
                keys(s, ('call',), (), ws)
                keys(x, ('role', 'task'), ('work',), f'{ws}.call')
                need(x['role'] in self.roles, 'bad_ref', f'{ws}.call.role: no role {x["role"]!r}')
                need(x['task'] in self.tasks, 'bad_ref', f'{ws}.call.task: no task {x["task"]!r}')
                if 'work' in x:
                    self.work_ref(x['work'], f'{ws}.call.work')
            elif k == 'meet':
                keys(s, ('meet',), (), ws)
                keys(x, ('room', 'with', 'minutes'), (), f'{ws}.meet')
                need(x['room'] in self.rooms, 'bad_ref', f'{ws}.meet.room: no room {x["room"]!r}')
                need(self.door.get(x['room']) is not None, 'bad_ref', f'{ws}.meet.room: room {x["room"]!r} has no door')
                for r in lst(x['with'], f'{ws}.meet.with', 0, 8):
                    need(r in self.roles, 'bad_ref', f'{ws}.meet.with: no role {r!r}')
                self.minutes(x['minutes'], f'{ws}.meet.minutes')
            elif k == 'choose':
                keys(s, ('choose',), (), ws)
                tot = 0
                for c in lst(x, f'{ws}.choose', 1, 16):
                    lst(c, f'{ws}.choose', 2, 2)
                    need(isinstance(c[0], int) and not isinstance(c[0], bool) and c[0] >= 1, 'bad_number',
                         f'{ws}.choose: weights are whole numbers ≥ 1')
                    need(c[1] in self.tasks, 'bad_ref', f'{ws}.choose: no task {c[1]!r}')
                    tot += c[0]
                need(tot <= 65536, 'bad_number', f'{ws}.choose: weights total at most 65536')
            elif k == 'discuss':       # REALISM.md §6.3.1
                keys(s, ('discuss',), (), ws)
                need(self.discuss is not None, 'unknown_key', f'{ws}.discuss: the plant has no discussions.json')
                need(isinstance(x, str) and x in self.discuss['ix'], 'bad_ref', f'{ws}.discuss: no discussion {x!r}')
            elif k == 'ack':
                keys(s, ('ack',), (), ws)
                need(x == '$', 'bad_value', f'{ws}.ack: "$" (the alarm the task was given for)')
            elif k == 'handover':
                keys(s, ('handover',), (), ws)
                need(x in ('take', 'give'), 'bad_value', f'{ws}.handover: "take" or "give" (§17.9)')
            elif k == 'ride':          # §21.4: from a stop to a stop, by a vehicle whose run goes there
                keys(s, ('ride',), (), ws)
                keys(x, ('from', 'to'), (), f'{ws}.ride')
                a, b = self.place_ref(x['from'], f'{ws}.ride.from'), self.place_ref(x['to'], f'{ws}.ride.to')
                need(self.places[a]['kind'] == 'stop' and self.places[b]['kind'] == 'stop' and a != b, 'bad_value',
                     f'{ws}.ride: from a stop to another stop')
                need(any(a in r['stops'] and b in r['stops'][r['stops'].index(a) + 1:]
                         for v in self.vehicles for r in v['runs']), 'bad_ref',
                     f'{ws}.ride: no vehicle\'s run goes from {x["from"]} to {x["to"]}')
            elif k == 'sleep':         # §21.3: at home until a clock time, or before the next duty
                keys(s, ('sleep',), (), ws)
                keys(x, ('until',), (), f'{ws}.sleep')
                mm = NEXT_OFF.fullmatch(x['until']) if isinstance(x['until'], str) else None
                need(isinstance(x['until'], str) and (HHMM.fullmatch(x['until']) or mm and
                                                      int(mm.group(1)) * 60 + int(mm.group(2)) <= 720),
                     'bad_clock', f'{ws}.sleep.until: HH:MM or next-H:MM (at most 12:00)')
                need(self.homes, 'bad_ref', f'{ws}.sleep: only in a file with homes (§21.3)')
            elif k == 'remove_locks':
                keys(s, ('remove_locks',), (), ws)
                need(isinstance(x, str) and x in self.messages, 'bad_ref', f'{ws}.remove_locks: no message {x!r} '
                                                                           f'(the reason)')
            if 'else' in s:
                self.else_ref(s['else'], i, len(steps), f'{ws}.else')
        self.m.finish()

    def m_show(self):
        if not hasattr(self, '_show'):
            self._show = {}
            for x in self.m.bind:
                if 'show' in x:
                    self._show.setdefault(x['kks'], x['show'])
        return self._show

    def minutes(self, x, where, lo=0):
        if isinstance(x, list):
            lst(x, where, 2, 2)
            for v in x:
                need(isinstance(v, int) and not isinstance(v, bool) and lo <= v <= 1440, 'bad_number', where)
            need(x[0] <= x[1], 'bad_number', f'{where}: [min, max]')
        else:
            need(isinstance(x, int) and not isinstance(x, bool) and lo <= x <= 1440, 'bad_number',
                 f'{where}: whole clock minutes')

    def else_ref(self, x, i, n, where):
        need(isinstance(x, int) and not isinstance(x, bool) and i < x < n, 'bad_ref',
             f'{where}: a later step of the task (an index)')

    def go_target(self, x, where):
        """A go's target: a place index, or None for {"kks": "$"} and {"kind", "room"}."""
        if isinstance(x, str):
            if x == 'home':         # the person's home (§21.3)
                need(self.homes, 'bad_ref', f'{where}.go: "home" only in a file with homes')
                return None
            return self.place_ref(x, f'{where}.go')
        need(isinstance(x, dict), 'bad_type', f'{where}.go')
        if 'kks' in x:
            keys(x, ('kks',), (), f'{where}.go')
            if x['kks'] == '$':
                return None
            need(x['kks'] in self.work_at, 'bad_ref', f'{where}.go: {x["kks"]!r} has no work place')
            return self.work_at[x['kks']]
        keys(x, ('kind', 'room'), (), f'{where}.go')
        need(x['kind'] in PLACE_KINDS, 'bad_value', f'{where}.go.kind')
        need(any(self.places[i]['kind'] == x['kind'] for i in self.rooms.get(x['room'], [])), 'bad_ref',
             f'{where}.go: no {x["kind"]} in room {x["room"]!r}')
        return None

    def meet_place(self, room, taken):
        """A meeting's place: the room's first free seat, desk or table in place order, else its door."""
        for i in self.rooms.get(room, []):
            if self.places[i]['kind'] in ('seat', 'desk', 'table') and i not in taken:
                return i
        return self.door.get(room)

    def check_reactions(self, rs):
        w = 'staff.json.reactions'
        lst(rs, w)
        need(len(rs) <= MAX['reactions'], 'limit', f'{w}: over {MAX["reactions"]}')
        self.reactions = rs
        values = self.m.known()
        trips = {t['id'] for t in self.m.trips}
        for i, r in enumerate(rs):
            wr = f'{w}[{i}]'
            keys(r, ('on', 'roles', 'task'), ('priority', 'work', 'seen', 'areas'), wr)
            on = r['on']
            need(isinstance(on, dict) and len(on) == 1, 'bad_kind', f'{wr}.on: one of alarm, trip, fault, value, '
                                                                   f'permit, lock_left, unsafe, finding')
            k, v = next(iter(on.items()))
            if 'areas' in r:        # §17.12: the alarms or trips of these areas' model files only
                need(k in ('alarm', 'trip'), 'unknown_key', f'{wr}.areas: on an alarm or a trip only')
                al = lst(r['areas'], f'{wr}.areas', 1, 64)
                need(len(set(map(str, al))) == len(al), 'dup_id', f'{wr}.areas')
                for a in al:
                    need(isinstance(a, str) and a in self.b.plant['areas'], 'bad_ref', f'{wr}.areas: no area {a!r}')
            if 'seen' in r:
                need(r['seen'] is True and k == 'unsafe', 'bad_value', f'{wr}.seen: true, on an unsafe act')
            if k == 'unsafe':
                need(v == '*' or v in self.kinds, 'bad_value', f'{wr}.on.unsafe: "*" or one of {self.kinds}')
                need('work' not in r, 'unknown_key', f'{wr}.work: not on an unsafe act')
            elif k == 'alarm':
                need(v in (1, 2, 3) and not isinstance(v, bool), 'bad_value', f'{wr}.on.alarm: 1, 2 or 3')
            elif k == 'trip':
                need(v == '*' or v in trips, 'bad_ref', f'{wr}.on.trip: "*" or a trip')
            elif k == 'fault' and r.get('work') == '$':
                # §16.7 (AG2): a list of faults, each given with the work that repairs it
                fl = lst(v, f'{wr}.on.fault', 1, MAX['faults_listed'])
                for j, f in enumerate(fl):
                    ident(f, f'{wr}.on.fault[{j}]')
                    need(f not in fl[:j], 'dup_id', f'{wr}.on.fault: {f} twice')
                    need(sum(1 for x in self.m.works if x.get('repairs') == f) == 1, 'bad_ref',
                         f'{wr}.on.fault[{j}]: {f} is repaired by no work, or by more than one')
            elif k == 'fault':
                need(not isinstance(v, list), 'bad_type', f'{wr}.on.fault: a list of faults goes with "work": "$"')
                ident(v, f'{wr}.on.fault')
            elif k == 'value':
                need(v in values, 'bad_ref', f'{wr}.on.value: no value {v!r}')
            elif k == 'permit':
                need(v in STATE_NAMES[1:], 'bad_value', f'{wr}.on.permit: a permit state from requested')
            elif k == 'wo':         # a work order reaching a state (REALISM.md §2.20)
                from ref import plant3d_wo as WO
                need(self.b.wo_ids is not None, 'bad_ref', f'{wr}.on.wo: the plant has no workorders.json')
                need(v in WO.STATES[1:], 'bad_value', f'{wr}.on.wo: a work order state from notified')
            elif k == 'lock_left':
                need(v == '*', 'bad_value', f'{wr}.on.lock_left: "*"')
            elif k == 'finding':    # §17.12: a reading out of its range
                need(v == '*' or isinstance(v, str) and v in self.m_show(), 'bad_ref',
                     f'{wr}.on.finding: "*" or a code with a show binding')
            elif k != 'unsafe':
                need(False, 'bad_kind', f'{wr}.on: one of alarm, trip, fault, value, permit, lock_left, unsafe, '
                                        f'finding, wo')
            for ro in lst(r['roles'], f'{wr}.roles', 1, 16):
                need(ro in self.roles, 'bad_ref', f'{wr}.roles: no role {ro!r}')
            if isinstance(r['task'], str) and r['task'].startswith('$'):
                # §16.7 (AG2): the task the permit's work names for it
                need(r['task'][1:] in WORK_TASKS, 'bad_ref', f'{wr}.task: one of "$isolate", "$deisolate", "$assign" '
                                                           f'or a task')
                need(k == 'permit', 'bad_ref', f'{wr}.task: a work\'s task on a permit\'s state only')
                need('work' not in r, 'unknown_key', f'{wr}.work: not with a work\'s task (every work naming it)')
            else:
                need(r['task'] in self.tasks, 'bad_ref', f'{wr}.task: no task {r["task"]!r}')
            if 'priority' in r:
                need(r['priority'] in (1, 2, 3, 4, 5) and not isinstance(r['priority'], bool), 'bad_number',
                     f'{wr}.priority: 1–5')
            if r.get('work') == '$':
                need(k == 'fault', 'bad_ref', f'{wr}.work: "$" (the work that repairs it) on a fault only')
            elif 'work' in r:
                self.work_ref(r['work'], f'{wr}.work', False)
        self.reactions = made = expand_reactions(rs, self.m.works)
        need(len(made) <= MAX['reactions_made'], 'limit', f'{w}: over {MAX["reactions_made"]} once made for each work '
                                                          f'and fault')

    def check_put_right(self, pr):
        """`put_right` (§16.7): the task an HSE stop gives the acting person, per kind of act."""
        w = 'staff.json.put_right'
        keys(pr, (), self.kinds, w)
        for k, t in pr.items():
            need(t in self.tasks, 'bad_ref', f'{w}.{k}: no task {t!r}')
        self.put_right = pr

    def check_task_refs(self):
        """No task reaches itself through choose or call; idle tasks take time (so no one loops within a step)."""
        def edges(t):
            for s in t['steps']:
                if 'choose' in s:
                    for _, x in s['choose']:
                        yield x
                if 'call' in s:
                    yield s['call']['task']
                if 'discuss' in s:      # an outcome runs in place of the rest, as choose's (REALISM.md §6.3.1)
                    from ref import plant3d_discuss as DC
                    yield from DC.outcomes(self, s)
        state = {}

        def visit(tid, path):
            if state.get(tid) == 2:
                return
            need(state.get(tid) != 1, 'bad_ref', f'staff.json: task {tid} reaches itself ({" → ".join(path)})')
            state[tid] = 1
            for x in edges(self.tasks[tid]):
                visit(x, path + [x])
            state[tid] = 2
        for tid in self.tasks:
            visit(tid, [tid])
        for rid, r in self.routines.items():
            t = self.tasks[r['idle']]
            # a work of at least a minute: a wait already true or an empty meeting would end in the step it begins
            need(any('work' in s and (s['work'][0] if isinstance(s['work'], list) else s['work']) >= 1
                     for s in t['steps']), 'bad_ref',
                 f'staff.json: routine {rid}\'s idle task {r["idle"]} has no work of a minute or more')

    def check_authority(self):
        """Each step of a task can be done by every role that may run it (`authority`): the roles whose routine
        names it, the reactions' roles and the calls' roles, and through `choose` the same roles."""
        runs = {t: set() for t in self.tasks}
        works = {t: set() for t in self.tasks}       # the works "$" can be in a task
        for rid, r in self.roles.items():
            for ro in [self.routines[r['routine']]] + ([self.routines[r['off']]] if 'off' in r else []):
                for s in ro['slots']:
                    runs[s[3]].add(rid)
                runs[ro['idle']].add(rid)
        for i, p in enumerate(self.people):
            ro = self.routine_of(i)
            for s in ro['slots']:
                runs[s[3]].add(p['role'])
            runs[ro['idle']].add(p['role'])
        for r in self.reactions:
            for ro in r['roles']:
                runs[r['task']].add(ro)
            if 'work' in r:
                works[r['task']].add(r['work'])
            elif 'permit' in r['on'] or 'wo' in r['on']:
                works[r['task']].update(w['id'] for w in self.m.works)
        for rid, r in self.roles.items():
            for x in r.get('requests', []):
                if x in runs:
                    runs[x].add(rid)
        for t in self.put_right.values():      # given to whoever an HSE stop finds acting: any role
            runs[t].update(self.roles)
        for t in self.tasks.values():
            if 'work' in t:
                works[t['id']].add(t['work'])
        for w in self.m.works:
            if w.get('task') in works:
                works[w['task']].add(w['id'])
        changed = True
        while changed:
            changed = False
            for t in self.tasks.values():
                for s in t['steps']:
                    targets = []
                    if 'choose' in s:
                        targets = [(x, runs[t['id']], works[t['id']]) for _, x in s['choose']]
                    if 'discuss' in s:      # (an outcome: the lead's task goes on as it, REALISM.md §6.3.1)
                        from ref import plant3d_discuss as DC     # (the lead's role alone: a joiner's step has none)
                        lead = {DC.lead_role(self, s)} & runs[t['id']]
                        targets = [(x, lead, works[t['id']]) for x in DC.outcomes(self, s)]
                    if 'call' in s:
                        c = s['call']
                        wk = works[t['id']] if c.get('work', '$') == '$' else {c['work']}
                        if 'work' not in c:
                            wk = works[t['id']]
                        targets = [(c['task'], {c['role']}, wk)]
                    for x, rs, wk in targets:
                        if not rs <= runs[x] or not wk <= works[x]:
                            runs[x] |= rs
                            works[x] |= wk
                            changed = True
        wmap = {w['id']: w for w in self.m.works}
        isos = {x['id']: x for x in self.m.isolations}
        # the radio panel's requests (§17.8): (the caller's role, the role called, the task) of the call steps of the
        # tasks a role lists in `requests`; a task called so is given no work or code, so it may not use "$"
        self.callable = set()
        for rid, r in self.roles.items():
            for x in r.get('requests', []):
                need(x in self.tasks, 'bad_ref', f'staff.json: role {rid}.requests: no task {x!r}')
                calls = [s['call'] for s in self.tasks[x]['steps'] if 'call' in s]
                need(calls, 'bad_ref', f'staff.json: role {rid}.requests: task {x} calls nobody')
                for c in calls:
                    need('"$"' not in json.dumps(self.tasks[c['task']]) and 'work' not in c, 'bad_ref',
                         f'staff.json: role {rid}.requests: task {c["task"]} needs a "$" the radio can\'t give')
                    self.callable.add((rid, c['role'], c['task']))
        self.unlocks = {}           # task -> the works its unlock steps name ("$" for the instance's), §17.11
        for tid, t in self.tasks.items():
            ws = {s['unlock']['work'] for s in t['steps'] if 'unlock' in s}
            if ws:
                self.unlocks[tid] = ws
        left_tasks = {r['task'] for r in self.reactions if 'lock_left' in r['on']}
        act_tasks = {r['task'] for r in self.reactions if 'unsafe' in r['on']}
        for tid, t in self.tasks.items():
            for i, s in enumerate(t['steps']):
                ws = f'staff.json: task {tid}.steps[{i}]'
                for rid in sorted(runs[tid]):
                    auth = self.roles[rid]['authority']
                    if 'op' in s:
                        a = {'screen': 'operate_screen', 'hart': 'operate_hart'}.get(s['op']['where'], 'operate_local')
                        need(a in auth, 'authority', f'{ws}: role {rid} lacks {a}')
                    if 'hand' in s:     # REALISM.md §2.13: a job's under its permit (accept), else operate_local
                        h = self.m.hand_keys[(s['kks'], s['hand'])]     # (§2.19: a sample's taking, sample)
                        a = 'accept' if h.get('work', True) else 'sample' if 'samples' in h else 'operate_local'
                        need(a in auth, 'authority', f'{ws}: role {rid} lacks {a}')
                    if 'permit' in s:
                        a = PERMIT_AUTH[s['permit']['action']]
                        need(a in auth, 'authority', f'{ws}: role {rid} lacks {a}')
                        if a == 'accept':
                            for wid in self.step_works(s['permit']['work'], works[tid]):
                                need(wmap[wid]['discipline'] == self.roles[rid]['discipline'], 'authority',
                                     f'{ws}: role {rid} is not of work {wid}\'s discipline')
                    for k in ('jsa', 'talk'):     # REALISM.md §8.6
                        if k in s:
                            need('jsa' in auth, 'authority', f'{ws}: role {rid} lacks jsa')
                            for wid in self.step_works(s[k], works[tid]):
                                need('jsa' in wmap[wid], 'bad_ref', f'{ws}: work {wid} has no jsa')
                    if 'wo' in s:       # REALISM.md §2.20
                        from ref import plant3d_wo as WO
                        a = WO.AUTH[s['wo']['action']]
                        need(a is None or a in auth, 'authority', f'{ws}: role {rid} lacks {a}')
                        for wid in self.step_works(s['wo']['work'], works[tid]):
                            need(a != 'accept' or wmap[wid]['discipline'] == self.roles[rid]['discipline'],
                                 'authority', f'{ws}: role {rid} is not of work {wid}\'s discipline')
                            need(s['wo']['action'] != 'complete' or 'data' in s['wo'] or 'codes' in wmap[wid],
                                 'bad_ref', f'{ws}: a complete without data on work {wid}, which has no codes')
                    for k in ('issue', 'order'):      # REALISM.md §2.23
                        if k in s:
                            a = k + '_parts'
                            need(a in auth, 'authority', f'{ws}: role {rid} lacks {a}')
                    for k in ('lock', 'unlock'):
                        if k in s:
                            for wid in self.step_works(s[k]['work'], works[tid]):
                                iso = wmap[wid].get('isolation')
                                need(iso is not None, 'bad_ref', f'{ws}: work {wid} has no isolation')
                                pts = isos[iso]['points']
                                pt = s[k]['point']
                                need(pt == 'all' or pt < len(pts), 'bad_ref', f'{ws}: no point {pt} in {iso}')
                                for p in (pts if pt == 'all' else [pts[pt]]):
                                    need(f'lock_{p["kind"]}' in auth, 'authority',
                                         f'{ws}: role {rid} lacks lock_{p["kind"]}')
                if 'discuss' in s:      # a lead's or a joiner's for everyone who runs it (REALISM.md §6.3.1)
                    roles = self.discuss['list'][self.discuss['ix'][s['discuss']]]['roles']
                    for rid in sorted(runs[tid]):
                        need(rid in roles, 'authority', f'{ws}: role {rid} is not a role of discussion '
                                                        f'{s["discuss"]}')
                if 'stop' in s:
                    need(tid in act_tasks, 'bad_ref', f'{ws}: stop only in the task of a reaction to an unsafe act')
                    for rid in sorted(runs[tid]):
                        need('stop_work' in self.roles[rid]['authority'], 'authority',
                             f'{ws}: role {rid} lacks stop_work')
                if 'remove_locks' in s:
                    need(tid in left_tasks, 'bad_ref', f'{ws}: remove_locks only in the task of a lock_left reaction')
                    for rid in sorted(runs[tid]):
                        need('remove_lock' in self.roles[rid]['authority'], 'authority',
                             f'{ws}: role {rid} lacks remove_lock')
                for k in ('permit', 'lock', 'unlock', 'wo'):
                    if k in s and s[k]['work'] == '$':
                        need(works[tid], 'bad_ref', f'{ws}: "$" but no work is ever given to task {tid}')
                for k in ('jsa', 'talk'):
                    if k in s and s[k] == '$':
                        need(works[tid], 'bad_ref', f'{ws}: "$" but no work is ever given to task {tid}')
                if 'issue' in s and s['for'] == '$':
                    need(works[tid], 'bad_ref', f'{ws}: "$" but no work is ever given to task {tid}')
                if 'wait' in s and 'permit' in s['wait'] and s['wait']['permit'][0] == '$':
                    need(works[tid], 'bad_ref', f'{ws}: "$" but no work is ever given to task {tid}')
                if 'wait' in s and 'issued' in s['wait'] and s['wait']['issued'][1] == '$':
                    need(works[tid], 'bad_ref', f'{ws}: "$" but no work is ever given to task {tid}')
        # a hot or confined work's task tests the air first: a read with "test": "gas" before its first work step
        # (§15.2; checked from milestone S3, whose confined-space jobs are the first with staff)
        for wid, x in wmap.items():
            if x['permit'] in ('hot', 'confined') and x.get('task') in self.tasks:
                steps = self.tasks[x['task']]['steps']
                first = next((i for i, st_ in enumerate(steps) if 'work' in st_), len(steps))
                need(any(st_.get('test') == 'gas' for st_ in steps[:first]), 'bad_ref',
                     f'staff.json: task {x["task"]}: work {wid} is a {x["permit"]} work: a gas test (a read with '
                     f'"test": "gas") before its first work step')
        self.runs = runs

    def step_works(self, w, given):
        return sorted(given) if w == '$' else [w]


def check_scenario_staff(s, b, rel):
    """A scenario's `staff` and `start` (§14)."""
    st = b.staff
    if 'start' in s:
        check_start(s['start'], f'{rel}.start')
    if 'staff' not in s:
        return
    need(st is not None, 'bad_ref', f'{rel}.staff: the plant has no staff.json')
    x = s['staff']
    keys(x, ('seed',), ('trainee', 'absent'), f'{rel}.staff')
    need(isinstance(x['seed'], int) and not isinstance(x['seed'], bool) and 0 <= x['seed'] < 2 ** 32, 'bad_number',
         f'{rel}.staff.seed: a whole number from 0 to 2^32 − 1')
    absent = lst(x.get('absent', []), f'{rel}.staff.absent')
    drivers = {v['driver'] for v in st.vehicles}
    for a in absent:
        need(a in st.person_ix, 'bad_ref', f'{rel}.staff.absent: no person {a!r}')
        need(st.people[st.person_ix[a]]['role'] not in drivers, 'bad_ref', f'{rel}.staff.absent: {a} drives a '
                                                                         f'vehicle (§17.4)')
    need(len(set(absent)) == len(absent), 'dup_id', f'{rel}.staff.absent')
    t = x.get('trainee')
    if t is not None:
        need(t in st.person_ix, 'bad_ref', f'{rel}.staff.trainee: no person {t!r}')
        need(st.roles[st.people[st.person_ix[t]]['role']]['play'], 'bad_ref', f'{rel}.staff.trainee: a role that '
                                                                            f'is not played')
        need(t not in absent, 'bad_ref', f'{rel}.staff.trainee: absent')


# ---------------------------------------------------------------- the staff step (§17)

class Person:
    __slots__ = ('i', 'id', 'role', 'auth', 'rng', 'on', 'duty', 'duties', 'planned', 'slots', 'pos', 'leg',
                 'cur', 'queue', 'res', 'occ', 'pending', 'result', 'post', 'held', 'worn', 'acts', 'zin',
                 'ride', 'stairs', 'lin', 'home', 'aboard', 'spans', 'offday', 'music', 'phone', 'told', 'watch',
                 'held_to', 'locker')



class StaffRun:
    """The staff's state in a run, stepped by the engine's step 9 (§17). The engine calls `place(clock)` at step 0,
    `inputs(...)` in step 1 and `step()` as step 9; NPCs' inputs go to engine.npc_queue for the next step."""

    def __init__(self, e, st, scen, session=False):
        self.e, self.st = e, st
        x = scen['staff']
        self.seed = x['seed']
        self.absent = set(x.get('absent', []))
        # the players (§17.13): slot -> person index. A single-player run has slot 0 alone, the trainee's; a session
        # run up to SLOTS, the scenario's trainee (when it names one) being slot 0's, the host's
        self.session = session
        self.players = {}
        if x.get('trainee') is not None:
            self.players[0] = st.person_ix[x['trainee']]
        self.fixed_trainee = bool(self.players)
        self.people = []
        for i, p in enumerate(st.people):
            q = Person()
            q.i, q.id, q.role = i, p['id'], p['role']
            q.auth = st.roles[p['role']]['authority']
            q.rng = seed_of(self.seed, i)
            q.on, q.duty, q.duties, q.planned, q.slots = False, None, [], None, []
            q.pos, q.leg, q.cur, q.queue, q.res, q.occ, q.pending, q.result = None, None, None, [], None, None, \
                None, None
            q.held = []                # jobs held overnight (§17.10), in the order held
            q.worn = set()             # the PPE items worn (§16.3, §17.11)
            q.acts = {}                # unsafe acts going on: kind -> [zone or work, start step, stopped] (§16.7)
            q.zin = set()              # the trainee's zones, from their zone inputs (zone indexes)
            # personal audio (REALISM.md §8.5): the music's volume (0 off), the phone (1 carried, 0 left at a locker,
            # 2 held by whoever stopped its act until their duty ends), the act kinds reported by a missed call, and
            # per (reaction, kind) the observers sharing a zone with the act: person index -> the step they notice
            q.music, q.phone, q.told, q.watch = 0, 1, set(), {}
            q.held_to = -1             # while held: the clock its duty ends (HELD_NEXT: taken off duty, until the
                                       # next duty they work begins)
            q.locker = -1              # the locker (place index) holding the phone left, else -1
            # a ride (§20.4): [staff lift index, a, b, 0 waiting / 1 aboard, the step the wait began, the destination
            # of the walk]; the stairs walked instead: [destination, place, …, b]; the step of the last lift input
            q.ride, q.stairs, q.lin = None, None, -3
            q.home = st.home[i]         # their home's bed (§21.1), or None
            q.aboard = None             # the vehicle they are aboard (§21.4), or None
            q.spans = []                # their planned duties' spans: (span start, span end, start, end) (§21.2)
            q.offday = None             # the last day whose off-duty slots are made
            q.post = (p['role'], p.get('routine', st.roles[p['role']]['routine']))     # role, routine (§17.9)
            self.people.append(q)
        self.order = 0                  # instances made, for the queue's order
        self.aud_s = None               # with `audio`: each person's noticing stream (REALISM.md §2.1, §8.5)
        if st.audio is not None:
            from ref.plant3d_world import TAGS, stream, world_seed
            seed = world_seed(scen)
            self.aud_s = [stream(seed, TAGS['audio'], p['id']) for p in st.people]
        self.acks = {}                  # slot -> tasks given to its person since their last task_ack (§17.6)
        self.t_from = {}                # slot -> the place its person last left (arrive/leave; §17.13's release)
        self.t_in = []                  # the players' inputs for step 9: (slot, (kind, …)), in the order made
        self.jumped = None              # (old clock, new clock) of a jump in this step
        self.holder = {}                # reserved or occupied place -> person index
        self.given = {}                 # (reaction index, source) -> instance count still queued or current
        self.vprev = [e.truth(r['on']['value']) if 'value' in r['on'] else None for r in st.reactions]
        self.kept = {}                  # slot -> its person's done actions no step took yet (§17.8): [kind, step, …]
        self.left = set()               # people off site with a lock at the last phase 2 (§17.9)
        self.pending = []               # offers for a permit nobody was on duty to take (§17.10)
        self.made = set()               # (reaction, act) of `seen` reactions made (once per act, §16.7)
        self.veh = [self.vehicle_home(v) for v in st.vehicles]   # the vehicles' state (§21.4)
        self.disc = {}                  # discussion index -> its live or last instance (REALISM.md §6.3.1)

    def copy(self, e):
        """An independent copy for a clone of the engine (the content is shared)."""
        return copy.deepcopy(self, {id(self.e): e, id(self.st): self.st})

    # --- the players (§17.13): a single-player run's trainee is slot 0's person
    @property
    def trainee(self):
        """Slot 0's person (the single-player run's trainee), or None."""
        return self.players.get(0)

    @property
    def unacked(self):
        """The tasks given to the players' persons since their last task_ack, all slots together (§17.6)."""
        return sum(self.acks.get(k, 0) for k in self.players)

    @property
    def t_at(self):
        """The place slot 0's person is at (None between places or without one)."""
        return self.at(0)

    def at(self, slot):
        p = self.players.get(slot)
        return self.people[p].pos if p is not None else None

    def slot_of(self, pi):
        """The slot playing person pi, or None (an NPC)."""
        if not self.players:
            return None
        for k, v in self.players.items():
            if v == pi:
                return k
        return None

    def early_of(self, slot):
        return self.kept.setdefault(slot, [])

    # --- the clock and duties
    def clock(self):
        return self.e.clock()

    def duty_on_day(self, p, d):
        """The person's duty that belongs to day d: (start, end) in tenths, or None."""
        st = self.st
        pp = st.people[p.i]
        ro = st.rosters[pp['roster']]
        if ro['kind'] == 'rotation':
            code = ro['cycle'][(d - 1 + ro['crews'][pp['crew']]) % len(ro['cycle'])]
            h = ro['hours'].get(code)
        else:
            h = ro['hours'] if st.week[(d - 1) % 7] in ro['days'] else None
        if h is None:
            return None
        a, b = hhmm(h[0], ''), hhmm(h[1], '')
        s = (d * 1440 + a) * MINUTE
        e = (d * 1440 + b) * MINUTE
        if e <= s:
            e += DAY
        return (s, e)

    def duty_worked(self, p):
        """A duty begun (in step 1, or a jump landing inside it): a device taken off duty is held until it ends
        (REALISM.md §8.5; the user, 2026-11-07: the next duty the person actually works, so not one of their roster that
        passed while they were absent or inside a jump's gap)."""
        if p.phone == 2 and p.held_to == HELD_NEXT:
            p.held_to = p.duty[1]

    def slot_times(self, p, duty):
        """The slots of a duty: [(time, slot index, repetition, task)] in time order, then slot order."""
        r = self.st.routine_of(p.i)
        out = []

        def resolve(at):
            if at[0] == 'start':
                return duty[0] + at[1] * MINUTE
            if at[0] == 'end':
                return duty[1] + at[1] * MINUTE
            t = (duty[0] // DAY) * DAY + at[1] * MINUTE
            return t if t >= duty[0] else t + DAY
        wd = self.st.week[(duty[0] // DAY - 1) % 7]
        for k, (at, every, until, task, days) in enumerate(r['slots']):
            if days is not None and wd not in days:
                continue                # a slot of other weekdays (§17.11)
            t = resolve(at)
            if every is None:
                out.append((t, k, 0, task))
            else:
                u = resolve(until)
                n = 0
                while t <= u:
                    out.append((t, k, n, task))
                    t += every * MINUTE
                    n += 1
        out.sort(key=lambda x: (x[0], x[1], x[2]))
        return out

    def plan(self, p, upto):
        """Plans the duties of days up to `upto` (and their slots); with homes, the off-duty slots of the days before
        `upto` whose neighbouring duties are known (§21.2)."""
        d0 = p.planned + 1
        for d in range(d0, upto + 1):
            du = self.duty_on_day(p, d)
            if du is not None:
                p.duties.append(du)
                ts = self.slot_times(p, du)
                for t, k, n, task in ts:
                    p.slots.append((t, du[0], k, n, task, du))
                if p.home is not None:      # (spans are only read with homes, §21.2)
                    p.spans.append((min([du[0]] + [x[0] for x in ts]), max([du[1]] + [x[0] for x in ts]), du[0],
                                    du[1]))
        if p.offday is not None:
            for d in range(p.offday + 1, upto):
                self.off_slots(p, d)
            p.offday = max(p.offday, upto - 1)
            p.spans = [x for x in p.spans if x[1] >= (upto - 4) * DAY]     # (older ones reach no later day)
        p.slots.sort(key=lambda x: x[:4])
        p.planned = upto

    def off_slots(self, p, d):
        """The off-duty slots of day d (§21.2): each candidate time on d within no duty's span."""
        st = self.st
        ro = st.routines[st.roles[p.role]['off']]
        lo, hi = d * DAY, (d + 1) * DAY
        wd = st.week[(d - 1) % 7]
        for k, (at, _, _, task, days) in enumerate(ro['slots']):
            if days is not None and wd not in days:
                continue
            if at[0] == 'clock':
                ts = [lo + at[1] * MINUTE]
            elif at[0] == 'prev':
                ts = [x[3] + at[1] * MINUTE for x in p.spans]
            else:
                ts = [x[2] + at[1] * MINUTE for x in p.spans]
            for t in ts:
                if lo <= t < hi and not any(x[0] <= t <= x[1] for x in p.spans):
                    p.slots.append((t, lo, k, 0, task, None))

    @staticmethod
    def vehicle_home(v):
        """A vehicle standing at home, on no run (§21.4)."""
        return {'at': v['home'], 'leg': None, 'run': None, 'dep': 0, 'k': 0, 'to': v['home'], 'until': 0,
                'until_c': 0, 'driver': None, 'riders': [], 'floor': 0, 'done': None}

    def place_all(self, c, old=None, keep_held=False):
        """Placement (§17.2): at step 0 and after a jump, at clock c. keep_held (a jump in a scenario with `world`,
        REALISM.md §2.23): each person's held jobs stay held, and come back into their queue (event `resumed` each, in
        the order held) when the placement puts them on duty."""
        st = self.st
        day = c // DAY
        e = self.e
        for x in e.m.lifts:             # the NPCs aboard leave the ride: their alights for the next step (§20.3)
            for r in e.riders[x['id']]:
                if isinstance(r, str) and self.slot_of(st.person_ix[r]) is None:
                    self.queue_alight(x['id'], r)
        self.holder = {}
        self.given = {}
        if keep_held:       # (the held jobs' reaction sources stay given, REALISM.md §2.23)
            for p in self.people:
                for q in p.held:
                    if q['src'] is not None:
                        self.given[q['src']] = self.given.get(q['src'], 0) + 1
        self.pending = []
        self.made = set()
        self.veh = [self.vehicle_home(v) for v in st.vehicles]    # every vehicle home, nobody aboard (§21.4)
        for V in self.veh:
            V['floor'] = c              # (a run whose leaving time is before the placement is not made)
        for p in self.people:
            p.duties, p.slots, p.planned = [], [], day - 3
            p.spans, p.aboard = [], None
            if p.home is not None:      # planned from a day earlier: their off slots of days C − 1 and C (§21.2)
                p.planned, p.offday = day - 4, day - 2
            p.cur, p.queue, p.leg, p.res, p.occ, p.pending, p.result = None, [], None, None, None, None, None
            if not keep_held:
                p.held = []
            p.pos = None
            p.on, p.duty = False, None
            p.worn, p.acts, p.zin = set(), {}, set()
            p.told, p.watch = set(), {}
            p.ride, p.stairs, p.lin = None, None, -3
            if p.id in self.absent:
                continue
            self.plan(p, day + 1)
            for du in p.duties:
                if du[0] <= c < du[1]:
                    p.on, p.duty = True, du
                    p.worn = set(st.roles[p.role].get('ppe', []))     # at work already: in their PPE (§17.11)
                    self.duty_worked(p)
            p.duties = [du for du in p.duties if du[1] > c and du is not p.duty]
            pick = None
            for s in p.slots:
                if s[0] <= c and p.duty is not None and s[5] == p.duty and s[0] >= p.duty[0]:
                    pick = s
            if p.duty is None and p.home is not None:
                # off duty with a home (§21.2): in a duty's span, its latest slot at or before C; else the latest off
                # slot at or before C after the last span's end
                span = next((x for x in p.spans if x[0] <= c <= x[1]), None)
                if span is not None:    # (after the duty's end, only its slots after the end: §21.2)
                    for s in p.slots:
                        if s[0] <= c and s[5] is not None and s[5][0] == span[2] and (c < span[3] or s[0] >= span[3]):
                            pick = s
                else:
                    last = max([x[1] for x in p.spans if x[1] < c], default=-1)
                    for s in p.slots:
                        if last < s[0] <= c and s[5] is None:
                            pick = s
            if old is not None:
                for s in p.slots:
                    if old < s[0] < c:
                        self.e.ev('task', p.id, s[4], 'skipped')
            p.slots = [s for s in p.slots if s[0] > c]
            if not p.on and p.home is None:
                continue
            if pick is not None:
                task = pick[4]
            else:
                task = None
            place = self.first_place(task, p) if task is not None else None
            idle = st.routine_of(p.i)['idle'] if p.on else st.routines[st.roles[p.role]['off']]['idle']
            if place is None:
                place = self.first_place(idle, p)
            if place is None:
                place = st.origin if p.on else p.home
            p.pos = place
            if st.places[place]['kind'] not in OPEN_KINDS and place not in self.holder:
                self.holder[place] = p.i
                p.occ = place
            if task is not None:
                self.give(p, task, st.tasks[task].get('priority', 3), None, None, None, None, count=False,
                          off=(1 if pick[5] is None else 2) if p.home is not None else 0,
                          dend=pick[5][1] if pick[5] is not None else None)
            if p.on and p.held:         # (a jump into their duty: the duty has begun, §17.10)
                held, p.held = p.held, []
                for h in held:
                    p.queue.append(h)
                    p.queue.sort(key=lambda q: (q['prio'], q['made'], q['order']))
                    self.e.ev('task', p.id, h['task'], 'resumed')
        self.t_from = {}

    def first_place(self, tid, p):
        """A task's first place (§17.8): its first go's or meeting's (a sleep's: home; a ride's: its stop, §21)."""
        st = self.st
        for s in st.tasks[tid]['steps']:
            if 'sleep' in s:
                return p.home
            if 'ride' in s:
                return st.pix[s['ride']['from']]
            if 'go' in s:
                x = s['go']
                if x == 'home':
                    return p.home
                if isinstance(x, str):
                    return st.pix[x]
                if 'kks' in x:
                    if x['kks'] == '$':
                        continue
                    return st.work_at[x['kks']]
                return self.free_of(x['kind'], x['room'], None)
            if 'meet' in s:
                return st.meet_place(s['meet']['room'], self.holder)
        return None

    def free_of(self, kind, room, who):
        st = self.st
        first = None
        for i in st.rooms.get(room, []):
            if st.places[i]['kind'] == kind:
                if first is None:
                    first = i
                if kind in OPEN_KINDS or self.holder.get(i, who) == who:
                    return i
        return None

    # --- giving tasks (§17.3)
    def give(self, p, tid, prio, made_by, work, code, alarm, count=True, owner=None, act=None, orig=None, off=0, dend=None):
        """Queues an instance of task tid for person p; returns False (event unassigned) when the queue is full."""
        if len(p.queue) + (1 if p.cur is not None and not p.cur['idle'] else 0) >= MAX['queue']:
            self.e.ev('task', None, tid, 'unassigned')
            return False
        t = self.st.tasks[tid]
        if work is None and t.get('work') is not None:
            work = t['work']
        inst = {'task': tid, 'prio': prio, 'made': self.e.step_no, 'order': self.order, 'step': 0, 'st': {},
                'work': work, 'code': code, 'alarm': alarm, 'src': made_by, 'idle': False, 'started': False,
                'int': t.get('interruptible', True), 'owner': owner, 'act': act, 'orig': orig}
        if off == 1:
            inst['offr'] = True         # an off-duty slot's: ended when a duty starts (§21.2)
        elif off == 2:
            inst['dslot'] = dend        # a duty's slot's: its duty's end (dropped once home after it, §21.2)
        self.order += 1
        p.queue.append(inst)
        p.queue.sort(key=lambda q: (q['prio'], q['made'], q['order']))
        if made_by is not None:
            self.given[made_by] = self.given.get(made_by, 0) + 1
        k = self.slot_of(p.i)
        if count and k is not None:
            self.acks[k] = self.acks.get(k, 0) + 1
        return True

    def assign(self, roles, tid, prio, made_by, work, code, alarm, owner=None, act=None, orig=None):
        """Who gets a task (§17.3): the first free on-duty person of its roles (roles in order, then index), else the
        first on-duty one, else nobody."""
        cands = []
        for r in roles:
            for p in self.people:
                if p.role == r and p.on and p.id not in self.absent:
                    cands.append(p)
        if not cands:
            self.e.ev('task', None, tid, 'unassigned')
            return False
        # a task that unlocks its work's isolation goes first to someone holding a lock on it: only a lock's owner
        # removes it (§15.1, §17.11)
        w = work if work is not None else self.st.tasks[tid].get('work')
        un = self.st.unlocks.get(tid, ())
        iso = self.e.works[w].get('isolation') if w is not None and w in self.e.works and (w in un or '$' in un) \
            else None
        if iso is not None:
            for p in cands:
                if any(same(h, p.id) for (i, j), held in self.e.locks.items() if i == iso for h in held):
                    return self.give(p, tid, prio, made_by, work, code, alarm, owner=owner, act=act, orig=orig)
        # a task for a work goes to the people of its roles whose post has the work's discipline when one of them is
        # on duty (§16.4, §17.3: an I&C job's JSA is the I&C maintenance supervisor's)
        d = self.e.works[w].get('discipline') if isinstance(w, str) and w in self.e.works else None
        own = [p for p in cands if d is not None and self.st.people[p.i].get('discipline') == d]
        if own:
            cands = own
        for p in cands:
            c = p.cur
            if p.aboard is None and (c is None or c['idle'] or (c['prio'] > prio and c['int'])):
                return self.give(p, tid, prio, made_by, work, code, alarm, owner=owner, act=act, orig=orig)
        return self.give(cands[0], tid, prio, made_by, work, code, alarm, owner=owner, act=act, orig=orig)


    def offer(self, roles, tid, prio, src, w, code, alarm, pw, owner=None, orig=None):
        """assign(), and an offer for a permit's work (pw) that found nobody of its roles on duty is kept, to be made
        again when one comes on (§17.10)."""
        nobody = not any(p.role in roles and p.on and p.id not in self.absent for p in self.people)
        if not self.assign(roles, tid, prio, src, w, code, alarm, owner, orig=orig) and nobody \
                and isinstance(pw, str) and pw in self.e.pstate and self.kept_state(src, pw) is not None:
            ident = src if src is not None else ('call', tuple(roles), tid, w)
            if all(x[0] != ident for x in self.pending):
                self.pending.append([ident, src, list(roles), tid, prio, w, code, pw, self.kept_state(src, pw)])

    def kept_state(self, src, pw):
        """The state an offer nobody could take is kept at (§17.10): the permit's (1 to 8), or for a reaction on a work
        order (REALISM.md §2.21) the work order's (notified to complete); None when it isn't kept."""
        if isinstance(src, tuple) and len(src) == 3 and src[1] == 'wo':
            s = self.e.wo.get(pw, 0)
            return s if 1 <= s <= 5 else None
        s = self.e.pstate[pw]
        return s if 1 <= s <= 8 else None

    @staticmethod
    def vkey(inst):
        """The reaction on a value a job comes from (§17.12): its own source, or the one whose task called it."""
        s = inst['src']
        if isinstance(s, tuple) and len(s) == 3 and s[1] == 'value':
            return s
        return inst.get('orig')

    def value_again(self, inst):
        """A job of a reaction on a value abandoned while the value is still true: the reaction's offer is kept, to be
        made again when someone of its roles comes on duty (§17.12, as §17.10's offers nobody could take)."""
        k = self.vkey(inst)
        if k is None or not self.e.truth(k[2]) or any(x[0] == k for x in self.pending):
            return
        r = self.st.reactions[k[0]]
        w = r.get('work')
        self.pending.append([k, k, list(r['roles']), r['task'],
                             r.get('priority', self.st.tasks[r['task']].get('priority', 3)), w,
                             self.e.works[w]['kks'] if w is not None else None, None, k[2]])

    def value_busy(self, k):
        """Someone has a job of that reaction on a value (current, queued or held)."""
        return any(self.vkey(q) == k for p in self.people
                   for q in ([p.cur] if p.cur is not None else []) + p.queue + p.held)

    def release(self, inst):
        if inst['src'] is not None:
            self.given[inst['src']] -= 1
            if not self.given[inst['src']]:
                del self.given[inst['src']]

    # --- step 1: the players' inputs for step 9 (and role, release, task_ack and jump, handled here)
    def t_input(self, item, slot=0):
        """A player's input in step 1 (§17.6, §17.13): slot is the input's (0 in a single-player run)."""
        kind = item[0]
        e = self.e
        st = self.st
        tail = (slot,) if self.session else ()
        if kind == 'role':
            pid = item[1]
            ok = isinstance(pid, str) and pid in st.person_ix and pid not in self.absent \
                and st.roles[st.people[st.person_ix[pid]]['role']]['play']
            if self.session:
                # at any step: a person nobody plays, for a slot that plays nobody
                ok = ok and slot not in self.players and st.person_ix[pid] not in self.players.values()
            else:
                ok = ok and e.step_no == 1 and not self.fixed_trainee and self.trainee is None
            e.ev('role', pid, 'done' if ok else 'refused', *tail)
            if ok:
                self.claim(slot, st.person_ix[pid])
            return
        if kind == 'release':
            pi = self.players.get(slot)
            e.ev('release', self.people[pi].id if pi is not None else None, 'done' if pi is not None else 'refused',
                 slot)
            if pi is not None:
                self.let_go(slot)
            return
        if kind == 'task_ack':
            self.acks[slot] = 0
            e.ev('task_ack', *tail)
            return
        if kind == 'jump':
            self.jump(item[1], item[2] if len(item) > 2 else 0)
            return
        self.t_in.append((slot, item))

    def t_get_on(self, tp, vid):
        """A player's get_on (§21.4): the first reason refusing it, else they are aboard."""
        st = self.st
        e = self.e
        vi = st.vehicle_ix.get(vid) if isinstance(vid, str) else None
        s = st.tasks[tp.cur['task']]['steps'][tp.cur['step']] if tp.cur is not None else {}
        why = None
        if vi is None:
            why = 'unknown'
        elif tp.aboard is not None or any(same(tp.id, r) for x in e.riders.values() for r in x):
            why = 'aboard'                  # (on a vehicle or in a lift's cab)
        elif 'ride' not in s:
            why = 'no_ride'
        elif tp.pos != st.pix[s['ride']['from']] or not self.stands_for(vi, tp.pos, st.pix[s['ride']['to']]):
            why = 'not_at_stop'
        elif len(self.veh[vi]['riders']) >= st.vehicles[vi]['seats']:
            why = 'full'
        if why is not None:
            e.ev('aboard', tp.id, vid, st.places[tp.pos]['id'] if tp.pos is not None else None, 'refused', [why],
                 *self.tail(tp))
            return
        self.get_on(tp, vi, st.pix[s['ride']['to']])

    def t_drive(self, tp, slot, item):
        """A player's drive (§21.16): ('drive', vehicle, action) or ('drive', vehicle, 'stop', place). The first reason
        refusing it, else done and its effect."""
        st = self.st
        e = self.e
        vid, action = item[1], item[2]
        pl = item[3] if len(item) > 3 else None
        vi = st.vehicle_ix.get(vid) if isinstance(vid, str) else None
        pi = st.pix.get(pl) if isinstance(pl, str) else None
        V = self.veh[vi] if vi is not None else None
        why = None
        if vi is None or not isinstance(action, str) or action not in DRIVE_ACTIONS \
                or action == 'stop' and (pi is None or not st.drive_reaches(st.vehicles[vi]['home'], pi)):
            why = 'unknown'
        elif V['run'] is None or V['driver'] != tp.i:
            why = 'not_driver'
        elif action == 'wheel' and 'wheel' in V:
            why = 'steering'
        elif action != 'wheel' and 'wheel' not in V:
            why = 'no_wheel'
        elif action == 'stop' and V['at'] is not None:
            why = 'standing'
        elif action == 'go' and V['at'] is None:
            why = 'moving'
        e.ev('drive', tp.id, vid, action, drive_place(item), 'refused' if why else 'done', [why] if why else [],
             *self.tail(tp))
        if why is not None:
            return
        if action == 'wheel':
            V['wheel'] = slot
            if V['leg'] is not None:            # off its way where it is: on the road, from the way's start
                V['from'] = V['leg'][0]
                V['leg'] = None
            else:
                V['from'] = V['at']
        elif action == 'stop':
            self.steer_stop(vi, pi)
        elif action == 'go':
            self.steer_go(vi)
        else:
            self.steer_auto(vi)

    def steer_stop(self, vi, at):
        """The steered vehicle stands at place at: it arrives at its next target, passes the run's stops before a later
        one it stops at, or stands anywhere else (§21.16)."""
        st = self.st
        e = self.e
        V = self.veh[vi]
        v = st.vehicles[vi]
        stops = v['runs'][V['run']]['stops']
        V['at'] = at
        V['from'] = at
        if at == V['to']:
            self.arrived(vi)
            return
        ahead = [j for j in range(V['k'], len(stops)) if stops[j] == at]
        if not ahead:
            e.ev('vehicle', v['id'], st.places[at]['id'], 'stand')
            return
        for j in range(V['k'], ahead[0]):
            e.ev('vehicle', v['id'], st.places[stops[j]]['id'], 'passed')
        V['k'] = ahead[0]
        V['to'] = at
        self.arrived(vi)

    def steer_go(self, vi):
        """The steered vehicle sets off from where it stands: on to its run's next stop from one it arrived at (§21.16)."""
        st = self.st
        V = self.veh[vi]
        v = st.vehicles[vi]
        self.e.ev('vehicle', v['id'], st.places[V['at']]['id'], 'depart')
        if V['at'] == V['to']:
            stops = v['runs'][V['run']]['stops']
            V['k'] += 1
            V['to'] = stops[V['k']] if V['k'] < len(stops) else v['home']
        V['from'] = V['at']
        V['at'] = None

    def steer_auto(self, vi):
        """The engine drives the vehicle again (§21.16): on the road from the place it came from, now; standing at a
        stop it arrived at, by §21.4's departure rule; standing elsewhere, on to its target now."""
        V = self.veh[vi]
        del V['wheel']
        fr = V.pop('from')
        if V['at'] is None:
            V['at'] = fr
            self.drive_on(vi)
        elif V['at'] != V['to']:
            self.drive_on(vi)

    def claim(self, slot, pi):
        """A person becomes slot's (§17.13): an NPC's current task (not the idle task) paused as a pre-emption pauses
        it, to be taken up again at their turn; one on a way is between places from now on (the place they left kept
        for a release); their zones those their place or way gives them now; nothing counted or kept for the slot."""
        p = self.people[pi]
        self.e.slot_rides_as(slot, p.id)
        if not self.session:             # a single-player run's role at step 1 (§17.4): the person just becomes theirs
            self.players[slot] = pi
            self.acks[slot] = 0
            self.kept[slot] = []
            return
        zs = self.zones_of(p)            # (as an NPC's, before they become the slot's)
        self.t_from[slot] = None
        if p.leg is not None:
            self.t_from[slot] = p.leg[0]
            p.leg = None
            p.pos = None
        if p.ride is not None:           # a ride given up: one aboard stays aboard, the landing kept as the place left
            if p.pos is None:
                self.t_from[slot] = p.ride[1]
            p.ride = None
        p.stairs = None
        if p.cur is not None and not p.cur['idle']:
            p.cur['st'].pop('busy', None)
            self.pause(p)
        p.result = None
        p.zin = set(zs)
        self.players[slot] = pi
        self.acks[slot] = 0
        self.kept[slot] = []

    def let_go(self, slot):
        """Slot's person becomes an NPC at once (§17.13): their current task (not the idle task) paused, to be taken up
        at their next turn; one between places put back at the place they last left."""
        pi = self.players.pop(slot)
        p = self.people[pi]
        p.music = 0                      # (an NPC plays no music, REALISM.md §8.5)
        for vi, V in enumerate(self.veh):   # a driver's wheel back to the engine (§21.16)
            if V['driver'] == pi and 'wheel' in V:
                self.steer_auto(vi)
        for x in self.e.m.lifts:         # a person aboard leaves the ride: their alight for the next step (§20.3)
            if p.id in self.e.riders[x['id']]:
                self.queue_alight(x['id'], p.id)
        if p.cur is not None and not p.cur['idle']:
            self.pause(p)
        if p.pos is None and p.aboard is None and self.t_from.get(slot) is not None:
            p.pos = self.t_from[slot]
        self.t_from.pop(slot, None)
        self.acks.pop(slot, None)
        self.kept.pop(slot, None)

    def queue_alight(self, lid, pid):
        """An alight for the next step, unless one is queued already (a release and a jump in one step)."""
        if ('alight', lid, pid) not in self.e.npc_queue:
            self.e.npc_queue.append(('alight', lid, pid))

    def jump(self, to, days=0):
        """[n, "jump", "HH:MM", days] (§17.6; REALISM.md §2.23): to the next occurrence of HH:MM strictly after the
        clock, then `days` (a whole number 0 to 30; absent 0) clock days on; other days are refused as a bad time."""
        e = self.e
        old = e.clock()
        m = HHMM.fullmatch(to) if isinstance(to, str) else None
        if m is None or not (is_num(days) and float(days).is_integer() and 0 <= days <= 30):
            e.ev('jump', old, None, 'refused')
            return
        t = (old // DAY) * DAY + (int(m.group(1)) * 60 + int(m.group(2))) * MINUTE
        while t <= old:
            t += DAY
        t += int(days) * DAY
        ok = self.unacked == 0
        if e.world is None:     # §17.6: no permit between requested and returned
            open_ = any(1 <= s <= 7 for s in e.pstate.values())
        else:
            # in a scenario with `world`, §7.4's amendment of §17.6 (REALISM.md §2.23, its first use): a permit issued
            # or accepted blocks unless its job is held for the next duty (§17.10); anyone in a hand action blocks;
            # permits requested, approved, isolated, done or returned, and held jobs, don't
            held = {q['work'] for x in self.people for q in x.held}
            open_ = any(s in (4, 5) and w not in held for w, s in e.pstate.items()) or bool(e.busy)
        ok = ok and e.ff_model() and not open_ and self.jumped is None \
            and not e.npc_pending
        if ok:
            e.J += t - old
            self.jumped = (old, t)
        e.ev('jump', old, t, 'done' if ok else 'refused')

    # --- step 9
    def step(self):
        e = self.e
        n = e.step_no
        c = e.clock()
        st = self.st
        tin, self.t_in = self.t_in, []
        if self.jumped is not None:
            old, new = self.jumped
            self.jumped = None
            # in a scenario with `world` (REALISM.md §2.23, §7.4) held jobs stay held through the gap, their locks on
            # (§17.10); otherwise a jump skips them as every other instance (§17.10)
            keep = e.world is not None
            for p in self.people:
                for inst in ([p.cur] if p.cur is not None else []) + p.queue + ([] if keep else p.held):
                    e.ev('task', p.id, inst['task'], 'skipped')
            self.place_all(new, old, keep)
            jump_step = True
        else:
            jump_step = False
        # the players' arrive, leave, ppe, zone and stop inputs, in the order made, each for its slot's person now
        # (a slot playing nobody is in free mode: its stop refused, the others nothing)
        for slot, item in tin:
            ti = self.players.get(slot)
            if ti is None:
                if item[0] == 'stop':       # free mode: no person to stop work with
                    e.ev('stop', None, item[1], None, None, 'refused', ['authority'])
                elif item[0] == 'get_on':   # (nobody to get on, §21.4)
                    e.ev('aboard', None, item[1], None, 'refused', ['authority'], *((slot,) if self.session else ()))
                elif item[0] == 'drive':    # (nobody to drive, §21.16)
                    e.ev('drive', None, item[1], item[2], drive_place(item), 'refused', ['authority'],
                         *((slot,) if self.session else ()))
                elif item[0] == 'discuss':  # (nobody to take part, REALISM.md §6.3.1)
                    from ref import plant3d_discuss as DC
                    DC.t_discuss(self, None, item)
                continue
            tp = self.people[ti]
            if item[0] in ('arrive', 'leave') and tp.aboard is not None:
                continue                    # (ignored aboard a vehicle, §21.4)
            if item[0] == 'get_on':
                self.t_get_on(tp, item[1])
            elif item[0] == 'drive':
                self.t_drive(tp, slot, item)
            elif item[0] == 'arrive' and isinstance(item[1], str) and item[1] in st.pix:
                tp.pos = st.pix[item[1]]
                if tp.occ != tp.pos:
                    self.leave_place(tp)        # a place held is let go when the trainee is elsewhere
                if tp.res == tp.pos:
                    tp.occ, tp.res = tp.res, None
            elif item[0] == 'leave' and isinstance(item[1], str) and item[1] in st.pix and tp.pos is not None \
                    and st.pix[item[1]] == tp.pos:
                self.t_from[slot] = tp.pos
                tp.pos = None
                self.leave_place(tp)
            elif item[0] == 'ppe' and isinstance(item[1], str) and item[1] in PPE and type(item[2]) is int \
                    and item[2] in (0, 1):
                if item[2]:
                    tp.worn.add(item[1])
                else:
                    tp.worn.discard(item[1])
            elif item[0] == 'zone' and isinstance(item[1], str) and item[1] in st.zone_ix \
                    and item[2] in ('in', 'out'):
                if item[2] == 'in':
                    tp.zin.add(st.zone_ix[item[1]])
                else:
                    tp.zin.discard(st.zone_ix[item[1]])
            elif item[0] == 'stop':
                self.t_stop(tp, item[1])
            elif item[0] == 'audio':
                self.t_audio(tp, item[1], slot)
            elif item[0] == 'phone':
                self.t_phone(tp, item[1], slot)
            elif item[0] == 'discuss':      # a pick at a discussion's point (REALISM.md §6.3.1)
                from ref import plant3d_discuss as DC
                DC.t_discuss(self, tp, item)

        # 1. duties, then slots
        day = c // DAY
        for p in self.people:
            if p.id in self.absent:
                continue
            if p.planned < day + 1:
                self.plan(p, day + 1)
            if p.on and c >= p.duty[1]:
                p.on, p.duty = False, None
                e.ev('duty', p.id, 'off')
            if not p.on:
                while p.duties and p.duties[0][1] <= c:
                    p.duties.pop(0)
                if p.duties and p.duties[0][0] <= c:
                    p.on, p.duty = True, p.duties.pop(0)
                    e.ev('duty', p.id, 'on')
                    self.duty_worked(p)
                    if p.home is not None:      # the off-duty slots' tasks end: the duty comes first (§21.2)
                        self.end_off(p)
                    held, p.held = p.held, []   # the jobs held overnight come back (§17.10)
                    for h in held:
                        p.queue.append(h)
                        p.queue.sort(key=lambda q: (q['prio'], q['made'], q['order']))
                        e.ev('task', p.id, h['task'], 'resumed')
            if p.phone == 2 and c >= p.held_to:     # a device held is given back when the duty it was taken in
                p.phone, p.held_to = 1, -1          # (or, taken off duty, the next one worked) ends (§8.5): by the
                                                    # clock, so a jump or the next duty can't keep it
                e.ev('returned', p.id)
        for p in self.people:
            if p.id in self.absent:
                continue
            while p.slots and p.slots[0][0] <= c:
                s = p.slots.pop(0)
                if p.home is not None and s[5] is not None:
                    self.end_off(p)             # (a duty's slot: its span has begun, §21.2)
                self.give(p, s[4], st.tasks[s[4]].get('priority', 3), None, None, None, None,
                          off=(1 if s[5] is None else 2) if p.home is not None else 0,
                          dend=s[5][1] if s[5] is not None else None)
        # 2. reactions
        self.react(n)
        # 3. vehicles (§21.4), not in a jump's step (as phase 4)
        if not jump_step:
            for vi in range(len(self.veh)):
                self.vehicle_turn(vi)
        # 4. people
        if jump_step:
            for slot in sorted(self.players):   # their actions of this step are kept all the same (§17.8)
                mine = self.mine(n)
                self.drop_kept(mine, self.people[self.players[slot]].id, slot)
                self.keep(self.people[self.players[slot]], mine, set(), slot)
        else:
            for p in self.people:
                if p.id in self.absent:
                    continue
                k = self.slot_of(p.i)
                if k is not None:
                    self.trainee_turn(p, [x for j, x in tin if j == k], k)
                else:
                    self.turn(p)
        # 5. unsafe acts, then the reactions to them
        self.act_phase(n)
        for i, r, k, v, _ in st.react_on:
            if k == 'value':
                self.vprev[i] = e.truth(v)

    # --- unsafe acts (§16.7, phase 5) and stopping work
    def zones_of(self, p):
        """The zones a person is in, in file order (§16.2): their place's; on a way, those both its ends list; the
        trainee's from their zone inputs; none off site."""
        st = self.st
        if p.aboard is not None:        # aboard a vehicle: in no zone, a player too (§21.4)
            return []
        if self.slot_of(p.i) is not None:
            return sorted(p.zin)
        if p.leg is not None:
            b = st.place_zones[p.leg[1]]
            return [k for k in st.place_zones[p.leg[0]] if k in b]
        if p.ride is not None and p.pos is None:        # aboard: as on a way between the landings
            b = st.place_zones[p.ride[2]]
            return [k for k in st.place_zones[p.ride[1]] if k in b]
        return st.place_zones[p.pos] if p.pos is not None else []

    def audio_room(self, p):
        """The room of `audio.rooms` a person is in (REALISM.md §8.5: music banned there beyond the zones), or None: at
        a place of it; on a way, when both its ends are in it; a player at the place they arrived at; aboard or off site
        in none."""
        st = self.st
        a = st.audio
        if a is None or not a['rooms'] or p.aboard is not None:
            return None
        if self.slot_of(p.i) is None and p.leg is not None:
            r = st.places[p.leg[0]].get('room')
            return r if r in a['rooms'] and st.places[p.leg[1]].get('room') == r else None
        if p.pos is None:
            return None
        r = st.places[p.pos].get('room')
        return r if r in a['rooms'] else None

    def shares(self, p, zs, room, q):
        """Whether person q is where p's music or phone can be seen (§8.5): a zone of zs (p's), or p's banned room."""
        return bool(zs.intersection(self.zones_of(q))) or room is not None and self.audio_room(q) == room

    def act_now(self, p, kind):
        """(True, zone or work) while the act's condition holds, else (False, None)."""
        st = self.st
        e = self.e
        if kind == 'ppe':
            for k in self.zones_of(p):
                if any(x not in p.worn for x in st.zones[k]['ppe']):
                    return True, st.zones[k]['id']
            return False, None
        if kind in AUDIO_KINDS:         # a player's music in a banned zone, their phone in an Ex zone (§8.5)
            a = st.audio
            on = p.music > 0 if kind == 'audio' else p.phone == 1
            if on and self.slot_of(p.i) is not None:
                for k in self.zones_of(p):
                    if k in a['banned' if kind == 'audio' else 'ex']:
                        return True, st.zones[k]['id']
                if kind == 'audio':     # beyond the zones: a banned room (the control room), the room its detail
                    r = self.audio_room(p)
                    if r is not None:
                        return True, r
            return False, None
        cur = p.cur
        if cur is None or cur['idle']:
            return False, None
        s = st.tasks[cur['task']]['steps'][cur['step']]
        if kind == 'unsafe':
            return (True, cur['work']) if s.get('unsafe') is True else (False, None)
        w = cur['work']
        if 'work' in s and w is not None and w in e.works and e.pstate[w] != 5 and p.leg is None \
                and p.pos is not None and st.places[p.pos].get('kks') == e.works[w]['kks'] \
                and st.places[p.pos]['kind'] == 'work':
            return True, w
        return False, None

    def act_phase(self, n):
        e = self.e
        st = self.st
        started = []
        for p in self.people:
            if p.id in self.absent:
                continue
            if p.watch:
                self.prune_watch(p)
            if not p.acts and (p.cur is None or p.cur['idle']) and not self.zones_of(p) and self.audio_room(p) is None:
                continue        # (no act going on, and none can start: no task step, no zone, no banned room)
            for kind in st.kinds:
                ok, det = self.act_now(p, kind)
                a = p.acts.get(kind)
                if a is not None and not ok:
                    del p.acts[kind]
                    e.ev('safe', p.id, kind, a[0])
                    if kind in AUDIO_KINDS:     # a missed call reported this act only; the observers' times
                        p.told.discard(kind)    # stand (music off and on again in their sight is no escape)
                elif a is None and ok:
                    p.acts[kind] = [det, n, False]
                    e.ev('unsafe', p.id, kind, det)
                    started.append((p, kind))
        for ri, r, k, v, prio in st.react_on:
            if k != 'unsafe':
                continue
            if r.get('seen'):
                # the safety walk finds it: the first of its roles (role order, then index) in a zone of the act,
                # in the step it starts or any later one while it lasts; once per act
                for p in self.people:
                    for kind in st.kinds:
                        a = p.acts.get(kind)
                        if a is None or v not in ('*', kind):
                            continue
                        key = (ri, 'unsafe', p.id, kind, a[1])
                        if key in self.made:
                            continue
                        if kind in AUDIO_KINDS:
                            obs = self.notice(ri, r['roles'], p, kind, n)
                        else:
                            obs = self.observer(r['roles'], p)
                        if obs is None:
                            continue
                        self.made.add(key)
                        p.watch.pop((ri, kind), None)
                        if key not in self.given:
                            self.give(obs, r['task'], prio, key, None, None, None, act=(p.i, kind, a[1]))
            else:
                for p, kind in started:
                    if v in ('*', kind) and (ri, 'unsafe', p.id, kind, n) not in self.given:
                        key = (ri, 'unsafe', p.id, kind, n)
                        self.assign(r['roles'], r['task'], prio, key, None, None, None, act=(p.i, kind, n))
        # then the findings: readings of this step out of their range (§17.12), in reaction order, each reading in
        # the order made; the task's "$" code is the code read
        found = [x for x in e.events[e.ev_mark:] if x[0] == n and x[1] == 'read' and x[5] == 'out_of_range']
        if found:
            for ri, r, k, v, prio in st.react_on:
                if k != 'finding':
                    continue
                for x in found:
                    key = (ri, 'finding', x[3])
                    if v in ('*', x[3]) and key not in self.given:
                        self.assign(r['roles'], r['task'], prio, key, r.get('work'), x[3], None)

    def observer(self, roles, actor):
        """Who of the roles sees an act: on duty, in a zone the acting person is in now (§16.7)."""
        zs = set(self.zones_of(actor))
        if not zs:
            return None
        for r in roles:
            for q in self.people:
                if q.role == r and q.on and q.id not in self.absent and q.i != actor.i \
                        and zs.intersection(self.zones_of(q)):
                    return q
        return None

    def prune_watch(self, p):
        """An observer's time to notice stands while the act is off (music off and on again in their sight is no
        escape, REALISM.md §8.5) but only while they still share a zone with the person, on duty; for an act going on,
        notice() keeps the list. Before the person's acts are updated, in phase 5."""
        zs = set(self.zones_of(p))
        room = self.audio_room(p)
        for wk in list(p.watch):
            if wk[1] in p.acts:
                continue
            w = p.watch[wk]
            for qi in list(w):
                q = self.people[qi]
                if not (q.on and q.id not in self.absent and self.shares(p, zs, room, q)):
                    del w[qi]
            if not w:
                del p.watch[wk]

    def notice(self, ri, roles, actor, kind, n):
        """Who of the roles notices a player's music or phone (REALISM.md §8.5). After a missed call while the act goes
        on (the caller reports them not answering): the first of the roles on duty (role order, then index), wherever
        they are. Otherwise each of the roles on duty sharing a zone with the actor draws, when they first do, the clock
        minutes they take to notice (a whole number in `notice`, from their own stream), forgotten when they part; the
        first (role order, then index) whose time has come notices."""
        st = self.st
        if kind in actor.told:
            for r in roles:
                for q in self.people:
                    if q.role == r and q.on and q.id not in self.absent and q.i != actor.i:
                        return q
            return None
        zs = set(self.zones_of(actor))
        room = self.audio_room(actor)
        w = actor.watch.get((ri, kind))
        if w is None:
            w = actor.watch[(ri, kind)] = {}
        near = []
        for r in roles:
            for q in self.people:
                if q.role == r and q.on and q.id not in self.absent and q.i != actor.i \
                        and self.shares(actor, zs, room, q):
                    near.append(q)
        for qi in [qi for qi in w if all(q.i != qi for q in near)]:
            del w[qi]
        found = None
        lo, hi = st.audio['notice']
        for q in near:
            if q.i not in w:
                self.aud_s[q.i], r24 = draw(self.aud_s[q.i])
                w[q.i] = n + (lo + ((r24 * (hi - lo + 1)) >> 24)) * st.tpm
            if found is None and w[q.i] <= n:
                found = q
        if not w:
            del actor.watch[(ri, kind)]
        return found

    def ongoing(self, act):
        """Whether the act (person index, kind, start step) still goes on and nobody has stopped it."""
        a = self.people[act[0]].acts.get(act[1])
        return a is not None and a[1] == act[2] and not a[2]

    def stop_act(self, p, act):
        """p stops the act: its person's current task abandoned (or to its else), the put_right task for its kind
        given to them at priority 1 (§16.7)."""
        e = self.e
        q = self.people[act[0]]
        a = q.acts[act[1]]
        a[2] = True
        e.ev('stop', p.id, q.id, act[1], a[0], 'done', [])
        if q.cur is not None:
            if q.cur['idle']:
                self.finish(q, 'abandoned')
            else:
                q.cur['st'].pop('busy', None)
                self.advance(q, 'fail')
        if act[1] in AUDIO_KINDS and q.phone == 1:     # the device taken until their duty ends (§8.5; one left
                                                       # at a locker in this very step stays there)
            q.music, q.phone = 0, 2
            # taken off duty: until the end of the next duty they work (the user, 2026-11-03 and 2026-11-07), set
            # when it begins (duty_worked)
            q.held_to = q.duty[1] if q.on and q.duty is not None else HELD_NEXT
            e.ev('held', q.id, p.id)
        t = self.st.put_right.get(act[1])
        if t is not None:
            self.give(q, t, 1, None, None, None, None)

    def t_audio(self, tp, level, slot):
        """The player's music (REALISM.md §8.5): a whole volume from 0 (off) to 100; refused without `audio`
        (`no_audio`), while the phone is held (`held`) or left at a locker (`left`), and any but 0 while they drive a
        vehicle's run (`driving`: headsets never worn driving, [GEH-C25], [IOGP459])."""
        if type(level) is not int or not 0 <= level <= 100:
            return
        why = []
        if self.st.audio is None:
            why.append('no_audio')
        elif tp.phone == 2:
            why.append('held')
        elif tp.phone == 0:
            why.append('left')
        elif level > 0 and any(V['driver'] == tp.i for V in self.veh):
            why.append('driving')
        if not why:
            tp.music = level
        self.e.ev('audio', tp.id, level, 'refused' if why else 'done', why, *((slot,) if self.session else ()))

    def t_phone(self, tp, what, slot):
        """The player leaves the phone at a locker or takes it again (§8.5). Leaving it turns the music off. Refused
        without `audio`, while held, leaving it while it is in a locker already (`left`), or away from a locker
        (`locker`: the place they arrived at is not one, or for `take` not the locker holding it: the user,
        2026-11-07)."""
        if what not in ('leave', 'take'):
            return
        why = []
        if self.st.audio is None:
            why.append('no_audio')
        elif tp.phone == 2:
            why.append('held')
        elif what == 'leave' and tp.phone == 0:
            why.append('left')
        elif tp.pos is None or self.st.places[tp.pos]['kind'] != 'locker' or \
                what == 'take' and tp.phone == 0 and tp.pos != tp.locker:
            why.append('locker')
        if not why:
            tp.phone = 0 if what == 'leave' else 1
            tp.locker = tp.pos if what == 'leave' else -1
            if what == 'leave':
                tp.music = 0
        self.e.ev('phone', tp.id, what, 'refused' if why else 'done', why, *((slot,) if self.session else ()))

    def t_stop(self, tp, who):
        """The trainee's stop input (§17.11): an act of that person's, the first kind not yet stopped."""
        why = []
        if 'stop_work' not in tp.auth:
            why.append('authority')
        st = self.st
        act = None
        if isinstance(who, str) and who in st.person_ix and who not in self.absent and st.person_ix[who] != tp.i:
            q = self.people[st.person_ix[who]]
            for kind in st.kinds:
                a = q.acts.get(kind)
                if a is not None and not a[2]:
                    act = (q.i, kind, a[1])
                    break
        if act is None:
            why.append('no_act')
        if why:
            self.e.ev('stop', tp.id, who, None, None, 'refused', why)
            return
        self.stop_act(tp, act)


    def react(self, n):
        e = self.e
        st = self.st
        evs = [x for x in e.events[e.ev_mark:] if x[0] == n]
        # people who left the site with a lock on since the last phase 2 (§17.9)
        now = set()
        gone = []
        has_left = st.has_left
        if has_left and any(x[1] == 'duty' and x[3] == 'on' for x in evs):
            self.left = set()           # someone came on duty: a lock still left is given again (§17.9)
        # a permit back to approved by itself (a suspension): its jobs (tasks with resume, given for that work) are
        # abandoned at once, held or not, so nobody works on equipment no longer isolated and the reaction to its
        # next issue offers the job again (§17.10)
        back = {x[2] for x in evs if x[1] == 'permit' and (x[3] == 'auto' and x[6] == [2] or x[3] == 'handback'
                                                             and x[5] == 'done')}   # (handed back: §15.3)
        if back:
            for p in self.people:
                def job(inst):
                    return inst['work'] in back and st.tasks[inst['task']].get('resume') == 'next_duty'
                if p.cur is not None and job(p.cur):
                    self.finish(p, 'abandoned')
                for inst in [q for q in p.queue if job(q)] + [q for q in p.held if job(q)]:
                    e.ev('task', p.id, inst['task'], 'abandoned')
                    self.release(inst)
                    self.value_again(inst)
                p.queue = [q for q in p.queue if not job(q)]
                p.held = [q for q in p.held if not job(q)]
        kept = self.kept_works() if has_left and e.locks else None     # (the same for everyone in this loop)
        for p in self.people if has_left else ():     # (looked at only when a reaction is on it, as the app does)
            if self.slot_of(p.i) is None and p.id not in self.absent and not p.on and self.off_site_now(p) \
                    and self.left_locks(p, kept):
                now.add(p.i)
                if p.i not in self.left:
                    gone.append(p)
        if has_left:
            self.left = now
        # permit offers that found nobody on duty: offered again when someone of their roles comes on, at each later
        # shift until taken, while the permit is still at its state then (§17.10); a work order's the same, while the
        # work order is (REALISM.md §2.21)
        if self.pending:
            came = {self.people[st.person_ix[x[2]]].role for x in evs if x[1] == 'duty' and x[3] == 'on'}
            keep = []
            for ident, src, roles, tid, prio, w, code, pw, state in self.pending:
                if pw is None:
                    # a job of a reaction on a value, abandoned: kept while the value is true, offered again when
                    # someone of its roles comes on and nobody has a job of it (§17.12)
                    if not e.truth(state):
                        continue
                    if self.value_busy(src) or not came.intersection(roles) \
                            or not self.assign(roles, tid, prio, src, w, code, None):
                        keep.append([ident, src, roles, tid, prio, w, code, pw, state])
                    continue
                if (e.wo.get(pw) if isinstance(src, tuple) and len(src) == 3 and src[1] == 'wo'
                        else e.pstate.get(pw)) != state or (src is not None and src in self.given) or (src is None and any(
                        q['task'] == tid and q['work'] == w for p in self.people
                        for q in ([p.cur] if p.cur is not None else []) + p.queue)):
                    continue            # moved on, or given meanwhile (a call: the same task and work given again)
                if not came.intersection(roles) or not self.assign(roles, tid, prio, src, w, code, None):
                    keep.append([ident, src, roles, tid, prio, w, code, pw, state])
            self.pending = keep
        for ri, r, k, v, prio in st.react_on:
            if not evs and k != 'value' and k != 'lock_left':
                continue        # (no event of this step: nothing to react to)
            hits = []
            if k == 'value':
                now = e.truth(v)
                if now and self.vprev[ri] is False:
                    hits.append((('value', v), None, None, None))
            else:
                for x in evs:
                    if k == 'alarm' and x[1] == 'alarm' and x[3] == 'active_unack':
                        a = e.alarm_of[x[2]]
                        if a['priority'] <= v and ('areas' not in r or e.area_of[('alarm', x[2])] in r['areas']):
                            hits.append((('alarm', x[2]), None, a['where'], x[2]))
                    elif k == 'trip' and x[1] == 'trip' and (v == '*' or v == x[2]) and \
                            ('areas' not in r or e.area_of[('trip', x[2])] in r['areas']):
                        hits.append((('trip', x[2]), None, None, None))
                    elif k == 'fault' and x[1] == 'fault' and x[2] == v:
                        hits.append((('fault', v), None, e.faults[v].get('kks'), None))
                    elif k == 'permit' and x[1] == 'permit' and x[5] == 'done':
                        new = x[6][0] if x[3] == 'auto' else PERMIT_TO[x[3]]
                        if STATE_NAMES[new] == v and ('work' not in r or r['work'] == x[2]):
                            hits.append((('permit', x[2]), x[2], e.works[x[2]]['kks'], None))
                    elif k == 'wo' and x[1] == 'wo' and x[5] == 'done':      # REALISM.md §2.20
                        from ref.plant3d_wo import ACTIONS, STATES
                        new = x[6][0] if x[3] == 'auto' else ACTIONS[x[3]][1]
                        if STATES[new] == v and ('work' not in r or r['work'] == x[2]):
                            hits.append((('wo', x[2]), x[2], e.works[x[2]]['kks'], None))
            if k == 'lock_left':
                hits = [(('lock_left', p.id), None, None, None) for p in gone]
            for src, work, code, alarm in hits:
                key = (ri,) + src
                if key in self.given:
                    continue
                w = r.get('work', work)
                if code is None and w is not None:
                    code = e.works[w]['kks']
                self.offer(r['roles'], r['task'], prio, key, w, code, alarm, src[1] if k in ('permit', 'wo') else None,
                           src[1] if k == 'lock_left' else None)

    # --- a person's turn (phase 4)
    def select(self, p):
        """Starts, resumes or pre-empts the current task; ends the idle task when anything is queued. Returns the
        current instance, or None."""
        e = self.e
        cur = p.cur
        npc = self.slot_of(p.i) is None
        if cur is not None and not p.on and npc and not cur['idle'] and not cur['st'].get('busy') \
                and self.st.tasks[cur['task']].get('resume') == 'next_duty':
            self.pause(p)               # a job left unfinished at the duty's end: held for the next (§17.10)
            p.held.append(p.queue.pop(next(k for k, q in enumerate(p.queue) if q is cur)))
            e.ev('task', p.id, cur['task'], 'held')
            cur = None
        if cur is None and not p.on and npc:
            for q in [q for q in p.queue if self.st.tasks[q['task']].get('resume') == 'next_duty']:
                p.queue.remove(q)       # queued jobs off duty: held as they are, no walk to them first
                p.held.append(q)
                e.ev('task', p.id, q['task'], 'held')
        work = p.on or p.home is not None and self.in_span(p)     # (a duty's idle task within its span, §21.2)
        if cur is not None and cur['idle'] and (p.queue or (work if cur.get('off') else not work)):
            e.ev('task', p.id, cur['task'], 'done')     # (a duty's idle task at the duty's end, an off one at its
            p.cur = cur = None                           # start, §21.2)
        if cur is not None and p.queue and cur['int'] and p.queue[0]['prio'] < cur['prio'] \
                and not cur['st'].get('busy'):
            self.pause(p)
            cur = None
        if cur is None and p.queue:
            cur = p.cur = p.queue.pop(0)
            if not cur['started']:
                cur['started'] = True
                e.ev('task', p.id, cur['task'], 'start')
            if p.pos is None and npc and p.home is None:
                p.pos = self.st.gate
                e.ev('move', p.id, None, self.st.places[p.pos]['id'], e.step_no)
        if cur is None and (p.on or p.home is not None):
            # the idle task: the duty's on duty, the off-duty routine's off duty with a home (§21.2)
            idle = self.st.routine_of(p.i)['idle'] if work else self.st.routines[self.st.roles[p.role]['off']]['idle']
            cur = p.cur = {'task': idle, 'prio': 6, 'made': e.step_no, 'order': self.order, 'step': 0, 'st': {},
                           'work': None, 'code': None, 'alarm': None, 'src': None, 'idle': True, 'started': True,
                           'int': True, 'owner': None, 'act': None}
            if not work:
                cur['off'] = True
            self.order += 1
            e.ev('task', p.id, idle, 'start')
            if p.pos is None and npc and p.home is None:
                p.pos = self.st.gate
                e.ev('move', p.id, None, self.st.places[p.pos]['id'], e.step_no)
        if cur is None and not p.on and p.pos is not None and npc and p.home is None:
            self.leave_place(p)
            e.ev('move', p.id, self.st.places[p.pos]['id'], None, e.step_no)
            p.pos = None
            p.worn = set()      # PPE left in the locker when leaving the site (§17.11)
        return cur

    def pause(self, p):
        cur = p.cur
        st = cur['st']
        for k in ('dest', 'waiting', 'wait_since', 'target', 'meet_since', 'seat', 'seen', 'pt', 'since', 'pz'):
            st.pop(k, None)     # (seen: a resumed step is current again, §17.8)
        if st.pop('hw', False):
            from ref import plant3d_hands as H      # pre-empted: their hand action abandoned (REALISM.md §2.13)
            H.abandon(self.e, p)
        self.unreserve(p)
        p.queue.append(cur)
        p.queue.sort(key=lambda q: (q['prio'], q['made'], q['order']))
        p.cur = None

    def finish(self, p, how):
        cur = p.cur
        self.drop_hand(p)
        self.e.ev('task', p.id, cur['task'], how)
        self.release(cur)
        self.unreserve(p)
        p.cur = None
        if how == 'abandoned':
            self.value_again(cur)

    def unreserve(self, p):
        if p.res is not None:
            if self.holder.get(p.res) == p.i:
                del self.holder[p.res]
            p.res = None

    def leave_place(self, p):
        if p.occ is not None:
            if self.holder.get(p.occ) == p.i:
                del self.holder[p.occ]
            p.occ = None

    def turn(self, p):
        e = self.e
        n = e.step_no
        if p.aboard is not None:        # aboard a vehicle: no turn (§21.4)
            return
        if p.leg is not None:
            if p.leg[3] > n:
                return
            p.pos = p.leg[1]
            p.leg = None
            if p.pos == p.res:
                p.occ, p.res = p.pos, None
            self.came(p)
        if p.ride is not None and not self.ride_turn(p):
            return
        for _ in range(64):
            cur = self.select(p)
            if cur is None:
                return
            r = self.run(p, cur)
            if r == 'wait':
                return
            self.advance(p, r)

    def drop_hand(self, p):
        """A task step left while its hand action is under way (a stop, a failure, a task ended): the action is
        abandoned (REALISM.md §2.13)."""
        if p.cur is not None and p.cur['st'].pop('hw', False):
            from ref import plant3d_hands as H
            H.abandon(self.e, p)

    def advance(self, p, r):
        cur = p.cur
        self.drop_hand(p)
        steps = self.st.tasks[cur['task']]['steps']
        if r == 'next':
            nxt = cur['step'] + 1
        elif r == 'fail':
            s = steps[cur['step']]
            el = s.get('else', s['wait'].get('else') if 'wait' in s else None)
            if el is None:
                self.finish(p, 'abandoned')
                return
            nxt = el
        else:               # ('task', tid): choose
            self.e.ev('task', p.id, cur['task'], 'done')
            self.release(cur)
            cur['task'] = r[1]
            cur['src'] = None
            cur['step'] = 0
            cur['st'] = {}
            self.unreserve(p)
            self.e.ev('task', p.id, r[1], 'start')
            return
        self.unreserve(p)
        if nxt >= len(steps):
            self.finish(p, 'done')
            return
        cur['step'] = nxt
        cur['st'] = {}

    def resolve(self, p, cur, x):
        """A go's target place: (place, taken) or (None, False) when there is none."""
        st = self.st
        if x == 'home':
            i = p.home
        elif isinstance(x, str):
            i = st.pix[x]
        elif 'kks' in x:
            code = cur['code'] if x['kks'] == '$' else x['kks']
            i = st.work_at.get(code) if code is not None else None
            if i is None:
                return None, False
        else:
            i = self.free_of(x['kind'], x['room'], p.i)
            if i is None:
                first = next(j for j in st.rooms[x['room']] if st.places[j]['kind'] == x['kind'])
                return first, True
            return i, False
        return i, st.places[i]['kind'] not in OPEN_KINDS and self.holder.get(i, p.i) != p.i

    def hop(self, a, b):
        """The next place on the route from a to b (§16.2), or None at b."""
        st = self.st
        if a == b:
            return None
        if a not in st.point_no:
            return st.stub[a][0]
        pb = b if b in st.point_no else st.stub[b][0]
        if a == pb:
            return b
        return st.points[st.next[st.point_no[a]][st.point_no[pb]]]

    def walk(self, p, dest):
        """Moves p one way towards dest; True when there."""
        if p.pos == dest:
            if p.res == dest:               # already standing there: the place reserved is now held
                p.occ, p.res = dest, None
            p.stairs = None
            return True
        e = self.e
        st = self.st
        sr = p.stairs
        if sr is not None and (sr[0] != dest or sr[1] != p.pos):
            sr = p.stairs = None        # (another walk: the stairs were this one's)
        if sr is not None:
            nx = sr[2]
            p.stairs = [dest] + sr[2:] if len(sr) > 3 else None
        else:
            nx = self.hop(p.pos, dest)
            li = st.lift_way.get((min(p.pos, nx), max(p.pos, nx))) if st.lift_way else None
            if li is not None:          # a lift way: they ride instead of walking it (§20.4)
                p.ride = [li, p.pos, nx, 0, e.step_no, dest]
                e.ev('ride', p.id, st.lifts[li][0], st.places[p.pos]['id'], st.places[nx]['id'], 'wait')
                return False
        steps = st.ways[(min(p.pos, nx), max(p.pos, nx))]
        self.leave_place(p)
        p.leg = (p.pos, nx, e.step_no, e.step_no + steps)
        e.ev('move', p.id, st.places[p.pos]['id'], st.places[nx]['id'], e.step_no + steps)
        p.pos = None
        return False

    def ride_turn(self, p):
        """A person's turn on a ride (§20.4), with the values as steps 2–8 left them: True when it is over and they go
        on (off at a landing, or up the stairs), False while it lasts. At most one lift input at a turn (an alight
        with its gate's close is one) and none at the two turns after one; an op another person made in this step is
        not made again (nor one done in this step's step 1), and someone who can't board doesn't open the gate (§20.4, as
        built)."""
        e = self.e
        st = self.st
        n = e.step_no
        li, a, b, phase, since, dest = p.ride
        lid, pts = st.lifts[li]
        x = e.lift_of[lid]
        lds = x['landings']
        cur, ix, q = e.cur, e.ix, e.npc_queue

        def T(name):
            return cur[ix[name]] >= 0.5

        def made(code, do, value=None):
            # an op of the same code and do done in this step's step 1, or made in this phase 4
            return any(y[0] == 'op' and y[1] == code and y[2] == do and same(y[3], value) for y in q) or \
                any(y[1] == 'op' and y[2] == code and y[3] == do and y[4] == 'done' for y in e.events[e.ev_mark:])

        def op(code, do, value=None):
            if not made(code, do, value) and not e.locking(code):     # (not again; not on a locked code)
                q.append(('op', code, do, value, None, 'local', p.id))
                p.lin = n

        rs = e.riders[lid]
        aboard = p.id in rs
        if aboard and not phase:        # aboard now: their 3 minutes count again from here
            p.ride[3], p.ride[4] = 1, n
            since = n
        elif not aboard:
            p.ride[3] = 0
        can = n > p.lin + 2
        ia, ib = pts.index(a), pts.index(b)
        calls = e.lift_calls[e.lift_k[lid]]
        load = cur[ix[lid + '_load']]
        over = load > x['rated_kg']
        ready = T(x['ready'])
        if not aboard:
            p.pos = a
            if not ready or n - since >= RIDE_WAIT:
                e.ev('ride', p.id, lid, st.places[a]['id'], st.places[b]['id'], 'stairs')
                p.ride = None
                p.stairs = [dest] + st.stairs[(a, b)]
                return True
            if not can:
                return False
            at = T(lds[ia]['at'])
            boards = sum(1 for y in q if y[0] == 'board' and y[1] == lid)
            room = load + x['person_kg'] * (1 + boards) <= x['rated_kg']
            if at and T(lds[ia]['open']):
                if room and not made(lds[ia]['gate'], 'close'):     # (not into a gate that is shutting)
                    q.append(('board', lid, p.id))
                    p.lin = n
            elif at and T(lds[ia]['shut']):
                if room:
                    op(lds[ia]['gate'], 'open')
            elif not at and not calls >> ia & 1 and not over:
                op(lds[ia]['call'], 'start')
            return False
        p.pos = None
        if not can:
            return False
        c = next((i for i, ld in enumerate(lds) if T(ld['at'])), None)
        timeout = n - since >= RIDE_WAIT
        bumped = over and self.last_npc(rs) == p.id
        if c is not None and (c == ib or not ready or bumped or timeout):
            # out here: where they are going; the lift not ready; the last NPC in when the cab is over its rated load;
            # or after 3 minutes aboard (then up or down the stairs)
            ld = lds[c]
            if T(ld['open']):
                alights = sum(1 for y in q if y[0] == 'alight' and y[1] == lid)
                boards = sum(1 for y in q if y[0] == 'board' and y[1] == lid)
                q.append(('alight', lid, p.id))
                p.lin = n
                if len(rs) - alights + boards == 1 and (c == ib or ready):
                    op(ld['gate'], 'close')     # the last one out shuts the gate behind them
                e.ev('ride', p.id, lid, st.places[a]['id'], st.places[b]['id'], 'off')
                p.ride = None
                p.pos = pts[c]
                if c != ib and ready and not bumped and pts[c] != dest:
                    sr = st.stairs.get((pts[c], self.hop(pts[c], dest)))
                    if sr is not None:
                        e.ev('ride', p.id, lid, st.places[a]['id'], st.places[b]['id'], 'stairs')
                        p.stairs = [dest] + sr
                return True
            if T(ld['shut']) or timeout and n - p.lin >= RIDE_QUIET:
                op(ld['gate'], 'open')  # (after 3 minutes, a gate neither open nor shut too: every 5 s)
            return False
        if ready and not over and not calls >> ib & 1:
            op(x['panel'], 'set', ib)   # where they are going, from the cab's panel
        elif c is not None and not over and T(lds[c]['open']) and n - e.quiet[lid] >= RIDE_QUIET \
                and n >= e.lift_dwell[e.lift_k[lid]] and not any(y[0] == 'board' and y[1] == lid for y in q):
            # (not on someone boarding, nor while the cab stands for those it came for)
            op(lds[c]['gate'], 'close')
        return False

    def last_npc(self, rs):
        """The NPC who boarded last of a lift's riders, or None."""
        return next((r for r in reversed(rs) if isinstance(r, str) and self.slot_of(self.st.person_ix[r]) is None),
                    None)

    def go(self, p, cur, x, tsec='go'):
        """A go (also a lock's and a meeting's walk): 'next' on arrival, 'wait' on the way, 'fail' without a place
        or after waiting 15 clock minutes for a taken one."""
        e = self.e
        st = self.st
        s = cur['st']
        if 'dest' not in s:
            i, taken = (x, self.taken(x, p)) if isinstance(x, int) else self.resolve(p, cur, x)
            if i is None:
                return 'fail'
            s['target'] = i
            if taken:
                room = st.places[i].get('room')
                w = st.door.get(room) if room is not None else None
                if w is None or w == i:
                    w = self.before(p.pos, i)
                s['dest'] = w
                s['waiting'] = True
            else:
                s['dest'] = i
                self.reserve(p, i)
        if s.get('waiting') and p.pos == s['dest']:
            if 'wait_since' not in s:
                s['wait_since'] = e.step_no         # the 15 minutes count from the arrival where they wait
            i = s['target']
            if not isinstance(x, int) and not isinstance(x, str) and 'kind' in x:
                j = self.free_of(x['kind'], x['room'], p.i)
                if j is not None:
                    i = s['target'] = j
            if not self.taken(i, p):
                s['dest'] = i
                s['waiting'] = False
                self.reserve(p, i)
            elif e.step_no - s['wait_since'] >= WAIT_PLACE * st.tpm:
                return 'fail'
            else:
                return 'wait'
        if self.walk(p, s['dest']):
            return 'wait' if s.get('waiting') else 'next'
        return 'wait'

    def before(self, a, b):
        """The last place before b on the route from a to b (a itself when b is next)."""
        x = a
        while True:
            nx = self.hop(x, b)
            if nx == b or nx is None:
                return x
            x = nx

    def taken(self, i, p):
        return self.st.places[i]['kind'] not in OPEN_KINDS and self.holder.get(i, p.i) != p.i

    def reserve(self, p, i):
        if self.st.places[i]['kind'] in OPEN_KINDS or p.occ == i:
            return
        self.unreserve(p)
        p.res = i
        self.holder[i] = p.i

    def mins(self, p, cur, x):
        if isinstance(x, list):
            p.rng, r = draw(p.rng)
            return x[0] + ((r * (x[1] - x[0] + 1)) >> 24)
        return x

    def run(self, p, cur):
        """Runs the current step for an NPC: 'next', 'wait', 'fail' or ('task', id)."""
        e = self.e
        st = self.st
        n = e.step_no
        s = st.tasks[cur['task']]['steps'][cur['step']]
        x = cur['st']
        if 'go' in s:
            return self.go(p, cur, s['go'])
        if 'sleep' in s:                # home, lying there until T (§21.3)
            if 'T' not in x:
                x['T'] = self.sleep_until(p, s['sleep']['until'])
            r = self.go(p, cur, p.home)
            if r != 'next':
                return r
            return 'next' if e.clock() >= x['T'] else 'wait'
        if 'ride' in s:                 # to the stop, on a vehicle or on foot after 30 minutes (§21.4)
            fr, to = st.pix[s['ride']['from']], st.pix[s['ride']['to']]
            if x.get('walk'):
                return self.go(p, cur, to)
            if p.pos == to:
                return 'next'
            if 'since' not in x:
                r = self.go(p, cur, fr)
                if r != 'next':
                    return r
                for k in ('dest', 'target', 'waiting', 'wait_since'):
                    x.pop(k, None)
                x['since'] = n
            for vi in range(len(self.veh)):
                if self.stands_for(vi, fr, to) and len(self.veh[vi]['riders']) < st.vehicles[vi]['seats']:
                    self.get_on(p, vi, to)
                    return 'wait'
            if n - x['since'] >= RIDE_WAIT_MIN * st.tpm:
                x['walk'] = True
                return self.go(p, cur, to)
            return 'wait'
        if 'work' in s:
            if 'left' not in x:
                x['left'] = self.mins(p, cur, s['work']) * st.tpm
                x['last'] = n
                x['place'] = p.pos
            elif x['place'] is not None and (p.pos != x['place'] or 'back' in x):
                # resumed elsewhere (called away, or held overnight): back to where it was being done first, as a go;
                # its time runs again from the arrival (§17.3)
                x['back'] = True
                r = self.go(p, cur, x['place'])
                if r != 'next':
                    return r
                for k in ('back', 'dest', 'target', 'waiting', 'wait_since'):
                    x.pop(k, None)
                x['last'] = n
                return 'next' if x['left'] <= 0 else 'wait'
            elif x['last'] < n:
                x['left'] -= 1
                x['last'] = n
            return 'next' if x['left'] <= 0 else 'wait'
        if 'read' in s and 'via' in s:
            from ref import plant3d_hands as H      # REALISM.md §2.5, §2.13: without the tool, to `else`
            code = s['read']
            if not H.can_read(e, p.id, s['via']):
                e.ev('read', p.id, code, None, 'tool')
                return 'fail'
            v = H.shown(e, s['via'], e.prev)
            ex = s.get('expect')
            ok = ex is None or ex[0] <= v <= ex[1]
            e.ev('read', p.id, code, v, 'ok' if ok else 'out_of_range')
            return 'next'
        if 'read' in s:
            code = s['read']
            v = e.shown(code, e.prev)
            ex = s.get('expect')
            ok = ex is None or ex[0] <= v <= ex[1]
            e.ev('read', p.id, code, v, 'ok' if ok else 'out_of_range')
            return 'next'
        if 'meet' in s:
            return self.meet(p, cur, s['meet'], False)
        if 'discuss' in s:              # REALISM.md §6.3.1
            from ref import plant3d_discuss as DC
            return DC.step(self, p, cur, s['discuss'], False)
        if 'say' in s:
            self.say(p, s['say'], s['to'])
            return 'next'
        if 'wait' in s:
            return self.wait(p, cur, s['wait'])
        if 'call' in s:
            c = s['call']
            w = c.get('work', '$')
            w = cur['work'] if w == '$' else w
            e.ev('call', p.id, c['role'], c['task'], w, 'done')
            self.miss_call(p, c['task'], c['role'])
            self.offer([c['role']], c['task'], st.tasks[c['task']].get('priority', 3), None, w, cur['code'],
                       cur['alarm'], w, orig=self.vkey(cur))
            return 'next'
        if 'choose' in s:
            tot = sum(w for w, _ in s['choose'])
            p.rng, r = draw(p.rng)
            y = (r * tot) >> 24
            acc = 0
            for w, t in s['choose']:
                acc += w
                if acc > y:
                    return ('task', t)
        if 'ack' in s:
            a = cur['alarm']
            if a is not None and e.astate.get(a) in ('active_unack', 'cleared_unack'):
                e.npc_queue.append(('ack', a))
            return 'next'
        if 'op' in s or 'permit' in s or 'jsa' in s or 'talk' in s or 'wo' in s:
            if not x.get('busy'):
                if 'op' in s:
                    o = s['op']
                    e.npc_queue.append(('op', o['kks'], o['do'], o.get('value'), o.get('trip'), o['where'], p.id))
                elif 'jsa' in s or 'talk' in s:
                    # REALISM.md §8.6: an NPC's JSA is the work's own list, its talk's points the job's hazards
                    from ref import plant3d_hse as HS
                    k = 'jsa' if 'jsa' in s else 'talk'
                    w = cur['work'] if s[k] == '$' else s[k]
                    hz, cs = HS.own(e, w)
                    e.npc_queue.append(('jsa', w, hz, cs, p.id) if k == 'jsa' else ('talk', w, hz, p.id))
                elif 'wo' in s:     # a work order's action (REALISM.md §2.20): without data, the defaults in step 1
                    w = cur['work'] if s['wo']['work'] == '$' else s['wo']['work']
                    d = s['wo'].get('data')
                    e.npc_queue.append(('wo', w, s['wo']['action'], p.id, list(d) if d is not None else None))
                else:
                    w = cur['work'] if s['permit']['work'] == '$' else s['permit']['work']
                    e.npc_queue.append(('permit', w, s['permit']['action'], p.id))
                x['busy'] = True
                p.result = None
                return 'wait'
            if p.result is None:
                return 'wait'
            r, p.result = p.result, None
            x['busy'] = False
            return 'next' if r == 'done' else 'fail'
        if 'issue' in s or 'order' in s:
            # REALISM.md §2.23: an issue made at the counter (a walk to the part's store's place first), an order where
            # they stand; an order without qty orders up to the part's max (worked out in step 1)
            if not x.get('busy'):
                if 'issue' in s:
                    stv = e.stores
                    store = stv['stores'][stv['store_ix'][stv['parts'][stv['ix'][s['issue']]]['store']]]
                    r = self.go(p, cur, st.pix[store['place']])
                    if r != 'next':
                        return r
                    x.pop('dest', None)
                    w = cur['work'] if s['for'] == '$' else s['for']
                    e.npc_queue.append(('issue', s['issue'], s['qty'], w, p.id))
                else:
                    e.npc_queue.append(('order', s['order'], s.get('qty'), p.id))
                x['busy'] = True
                p.result = None
                return 'wait'
            if p.result is None:
                return 'wait'
            r, p.result = p.result, None
            x['busy'] = False
            return 'next' if r == 'done' else 'fail'
        if 'lock' in s or 'unlock' in s:
            k = 'lock' if 'lock' in s else 'unlock'
            w = cur['work'] if s[k]['work'] == '$' else s[k]['work']
            iso = e.isos[e.works[w]['isolation']] if w in e.works and e.works[w].get('isolation') else None
            if iso is None:
                return 'fail'
            pts = list(range(len(iso['points']))) if s[k]['point'] == 'all' else [s[k]['point']]
            i = x.get('i', 0)
            if i >= len(pts):
                return 'next'
            if not x.get('busy'):
                wp = st.work_at.get(iso['points'][pts[i]]['kks'])
                if wp is not None:
                    r = self.go(p, cur, wp)
                    if r != 'next':
                        return r
                x.pop('dest', None)
                e.npc_queue.append((k, w, pts[i], p.id))
                x['busy'] = True
                p.result = None
                return 'wait'
            if p.result is None:
                return 'wait'
            r, p.result = p.result, None
            x['busy'] = False
            if r != 'done':
                return 'fail'
            x['i'] = i + 1
            return 'next' if i + 1 >= len(pts) else self.run(p, cur)
        if 'handover' in s or 'remove_locks' in s:
            return self.lock_round(p, cur, s)
        if 'ppe' in s:
            self.put_on(p, s['ppe'])
            return 'next'
        if 'stop' in s:
            return self.stop_step(p, cur)
        if 'hand' in s:                 # REALISM.md §2.13: the input for step 1, then its end
            if x.get('hw'):
                if p.result is None:
                    return 'wait'
                r, p.result = p.result, None
                x['hw'] = False
            else:
                if not x.get('busy'):
                    # at the code's work place, as a lock step at its point's (REALISM.md §2.15)
                    r = self.go(p, cur, st.work_at[s['kks']])
                    if r != 'next':
                        return r
                    x.pop('dest', None)
                    e.npc_queue.append(('hand', s['kks'], s['hand'], s.get('tool'), s.get('value'), p.id))
                    x['busy'] = True
                    p.result = None
                    return 'wait'
                if p.result is None:
                    return 'wait'
                r, p.result = p.result, None
                x['busy'] = False
                if r == 'start':
                    x['hw'] = True
                    return 'wait'
            if r != 'done':
                return 'fail'
            if 'slip' in s:
                from ref import plant3d_hands as H
                H.slip_draw(e, p, cur, s)
            return 'next'
        if 'tool' in s:                 # REALISM.md §2.13: in step 9, as ppe; the first refusal to `else`
            from ref import plant3d_hands as H
            items = list(e.carried.get(p.id, [])) if s['tool'] == 'off' else \
                [t for t in s['tool'] if t not in e.carried.get(p.id, [])]
            for t in items:
                if H.tool(e, t, p.id, 0 if s['tool'] == 'off' else 1, True) != 'done':
                    return 'fail'
            return 'next'
        raise AssertionError(s)

    def sleep_until(self, p, u):
        """A sleep's time T (§21.3): HH:MM's first occurrence at or after the clock; next-H:MM from the next duty
        not yet begun (the clock when none is planned)."""
        c = self.e.clock()
        m = HHMM.fullmatch(u)
        if m:
            t = (c // DAY) * DAY + (int(m.group(1)) * 60 + int(m.group(2))) * MINUTE
            return t if t >= c else t + DAY
        m = NEXT_OFF.fullmatch(u)
        if not p.duties:
            return c
        return p.duties[0][0] - (int(m.group(1)) * 60 + int(m.group(2))) * MINUTE

    def in_span(self, p):
        """The clock lies within one of the person's duties' spans (§21.2)."""
        c = self.e.clock()
        return any(x[0] <= c <= x[1] for x in p.spans)

    def end_off(self, p):
        """The tasks off-duty slots made end `skipped`, the current one first, then the queue's in order (§21.2)."""
        e = self.e
        if p.cur is not None and p.cur.get('offr'):
            self.finish(p, 'skipped')
        for q in [q for q in p.queue if q.get('offr')]:
            e.ev('task', p.id, q['task'], 'skipped')
            self.release(q)
        p.queue = [q for q in p.queue if not q.get('offr')]

    def came(self, p):
        """An NPC with a home off duty who comes to an off-site place leaves their PPE behind (§21.1)."""
        if p.home is not None and not p.on and p.pos is not None and self.st.off_site[p.pos] \
                and self.slot_of(p.i) is None:
            p.worn = set()
            # the duty's slots' tasks still queued end there: nobody walks back for them (§21.2); a handover's and a
            # job held for the next duty stay
            st = self.st
            c = self.e.clock()
            gone = [q for q in p.queue if q.get('dslot') is not None and q['dslot'] <= c
                    and st.tasks[q['task']].get('resume') != 'next_duty' and q['task'] not in st.handovers]
            for q in gone:
                self.e.ev('task', p.id, q['task'], 'skipped')
                self.release(q)
            if gone:
                p.queue = [q for q in p.queue if all(q is not g for g in gone)]

    def off_site_now(self, p):
        """Off site (§17.9): without homes, no place and no way; with them, §21.1's rule."""
        st = self.st
        if p.home is None:
            return p.pos is None and p.leg is None
        if p.aboard is not None:
            V = self.veh[p.aboard]
            if V['leg'] is not None:
                return st.off_site[V['leg'][0]] and st.off_site[V['leg'][1]]
            if V['at'] is None:             # steered, on the road (§21.16): as on a way from where it came to its target
                return st.off_site[V['from']] and st.off_site[V['to']]
            return st.off_site[V['at']]
        if p.leg is not None:
            return st.off_site[p.leg[0]] and st.off_site[p.leg[1]]
        return p.ride is None and p.pos is not None and st.off_site[p.pos]

    # --- vehicles (§21.4)
    def stands_for(self, vi, fr, to):
        """Vehicle vi stands at fr (arrived, not departed) on a run whose later stops include to."""
        V = self.veh[vi]
        if V['run'] is None or V['leg'] is not None or V['at'] != fr:
            return False
        stops = self.st.vehicles[vi]['runs'][V['run']]['stops']
        return V['k'] < len(stops) and stops[V['k']] == fr and to in stops[V['k'] + 1:]

    def get_on(self, p, vi, to):
        st = self.st
        e = self.e
        e.ev('aboard', p.id, st.vehicles[vi]['id'], st.places[p.pos]['id'], 'on', [], *self.tail(p))
        self.leave_place(p)
        p.pos = None
        p.aboard = vi
        self.veh[vi]['riders'].append([p.i, to])

    def tail(self, p):
        """A session run's events of a player's person carry the slot (§21.4, as §20.3's)."""
        if not self.session:
            return ()
        k = self.slot_of(p.i)
        return (k,) if k is not None else ()

    def get_off(self, p, vi, at):
        e = self.e
        e.ev('aboard', p.id, self.st.vehicles[vi]['id'], self.st.places[at]['id'], 'off', [], *self.tail(p))
        p.aboard = None
        p.pos = at
        self.came(p)

    def runs_due(self, vi, c):
        """The vehicle's next run to look at, (L, run index, D), or None: the runs in the order (L, index) over the
        days, after the last one looked at and not before the placement."""
        st = self.st
        v = st.vehicles[vi]
        V = self.veh[vi]
        best = None
        day = c // DAY
        for d in (day - 1, day, day + 1):
            wd = st.week[(d - 1) % 7]
            for k, r in enumerate(v['runs']):
                if r['days'] is not None and wd not in r['days']:
                    continue
                D = (d * 1440 + r['at']) * MINUTE
                L = D - r['lead'] * MINUTE
                if L < V['floor'] or V['done'] is not None and (L, k) <= tuple(V['done']):
                    continue
                if best is None or (L, k) < best[:2]:
                    best = (L, k, D)
        return best

    def drive_on(self, vi):
        """The vehicle drives on towards its target: the next way of its route, or there."""
        st = self.st
        e = self.e
        V = self.veh[vi]
        while True:
            if V['at'] == V['to']:
                self.arrived(vi)
                return
            nx = st.drive_hop(V['at'], V['to'])
            n = e.step_no
            V['leg'] = (V['at'], nx, n, n + st.ways[(min(V['at'], nx), max(V['at'], nx))])
            V['at'] = None
            return

    def arrived(self, vi):
        """The vehicle is at its target: a stop of its run (event, people off, its stand) or home (the driver off)."""
        st = self.st
        e = self.e
        n = e.step_no
        V = self.veh[vi]
        v = st.vehicles[vi]
        stops = v['runs'][V['run']]['stops']
        e.ev('vehicle', v['id'], st.places[V['at']]['id'], 'arrive')
        if V['k'] >= len(stops):            # home: the driver gets off at the depot (the wheel the engine's, §21.16)
            q = self.people[V['driver']]
            self.get_off(q, vi, V['at'])
            V.update(run=None, driver=None, dep=0, k=0, until=0, riders=[])
            V.pop('wheel', None)
            V.pop('from', None)
            return
        last = V['k'] == len(stops) - 1
        stay = []
        for pi, to in V['riders']:
            if last or to == V['at']:
                self.get_off(self.people[pi], vi, V['at'])
            else:
                stay.append([pi, to])
        V['riders'] = stay
        if V['k'] == 0:
            V['until'] = n + 1          # (and the clock at D)
        elif last:
            V['until'] = n + 1
        else:
            V['until'] = n + max(1, v['runs'][V['run']]['dwell'] * st.tpm)

    def vehicle_turn(self, vi):
        """Phase 3 for one vehicle: an arrival, a departure, then the runs due (§21.4)."""
        st = self.st
        e = self.e
        n = e.step_no
        c = e.clock()
        V = self.veh[vi]
        v = st.vehicles[vi]
        if V['leg'] is not None and V['leg'][3] <= n:
            V['at'] = V['leg'][1]
            V['leg'] = None
            self.drive_on(vi)
        if 'wheel' not in V and V['run'] is not None and V['leg'] is None and V['at'] == V['to'] and n >= V['until'] \
                and (V['k'] != 0 or c >= V['dep']) and V['k'] < len(v['runs'][V['run']]['stops']):
            e.ev('vehicle', v['id'], st.places[V['at']]['id'], 'depart')
            stops = v['runs'][V['run']]['stops']
            V['k'] += 1
            V['to'] = stops[V['k']] if V['k'] < len(stops) else v['home']
            self.drive_on(vi)
        while True:
            due = self.runs_due(vi, c)
            if due is None or due[0] > c:
                break
            L, k, D = due
            V['done'] = [L, k]
            stops = v['runs'][k]['stops']
            q = None
            if V['run'] is None:
                riding = {r for x in e.riders.values() for r in x}
                ok = [p for p in self.people if p.role == v['driver'] and p.on and p.id not in self.absent
                      and p.aboard is None and p.ride is None and p.id not in riding]
                q = next((p for p in ok if self.slot_of(p.i) is None), ok[0] if ok else None)   # (NPCs first)
            if q is None:
                e.ev('vehicle', v['id'], st.places[stops[0]]['id'], 'skipped')
                continue
            V.update(run=k, dep=D, k=0, to=stops[0], driver=q.i, riders=[])
            self.take_driver(q, vi)
            e.ev('vehicle', v['id'], st.places[V['at']]['id'], 'depart')
            self.drive_on(vi)

    def take_driver(self, p, vi):
        """The driver gets on at the vehicle's home, taken from where they are (§21.4)."""
        e = self.e
        st = self.st
        at = p.pos
        e.ev('aboard', p.id, st.vehicles[vi]['id'], st.places[at]['id'] if at is not None else None, 'on', [],
             *self.tail(p))
        if p.music > 0:         # a player's music off at the wheel (REALISM.md §8.5: no headsets driving)
            p.music = 0
            e.ev('audio', p.id, 0, 'done', ['driving'], *self.tail(p))
        p.leg = None
        p.stairs = None
        self.leave_place(p)
        self.unreserve(p)
        p.pos = None
        p.aboard = vi
        if p.cur is not None:
            if p.cur['idle']:
                e.ev('task', p.id, p.cur['task'], 'done')
                p.cur = None
            else:
                p.cur['st'].pop('busy', None)
                p.result = None
                self.pause(p)

    def ppe_items(self, p, x):
        return self.st.roles[p.role].get('ppe', []) if x == 'role' else x

    def put_on(self, p, x):
        """An NPC's ppe step: the items on (at the locker the task went to), or everything off."""
        if x == 'off':
            p.worn = set()
        else:
            p.worn.update(self.ppe_items(p, x))

    def stop_step(self, p, cur):
        """An NPC's stop step: to the place the acting person is at when the step starts (a place held by someone:
        its room's door, else its point; the trainee between places: once they are at one), then the act stopped if
        it still goes on and nobody has stopped it."""
        st = self.st
        act = cur['act']
        x = cur['st']
        if act is None or act[0] == p.i:
            return 'next'               # (no act, or their own: nobody stops their own act)
        if 'dest' not in x:
            q = self.people[act[0]]
            t = q.pos if q.pos is not None else (q.leg[1] if q.leg is not None else None)
            if not self.ongoing(act):
                return 'next'
            if t is None:
                return 'wait'           # (the trainee between places: until they are at one, or the act is over)
            if st.places[t]['kind'] not in OPEN_KINDS:
                d = st.door.get(st.places[t].get('room'))
                t = d if d is not None and d != t else (t if t in st.point_no else st.stub[t][0])
            x['dest'] = t
        if not self.walk(p, x['dest']):
            return 'wait'
        if self.ongoing(act):
            self.stop_act(p, act)
        return 'next'

    # --- locks at a shift change (§17.9)
    def mate(self, p, who):
        """Whether `who` (a lock's person) is a post-mate of p: another person of p's role and routine."""
        st = self.st
        if not (isinstance(who, str) and who != p.id and who in st.person_ix):
            return False
        q = st.people[st.person_ix[who]]
        mine = st.people[p.i]
        # a crew-mate hands nothing over at a shift change: they come and go together
        return self.people[st.person_ix[who]].post == p.post and \
            not ('crew' in q and q.get('crew') == mine.get('crew'))

    def chosen(self, p, key):
        """Whether another person's take step has chosen the point and is still taking it."""
        st = self.st
        for q in self.people:
            c = q.cur
            if q.i != p.i and c is not None and c['st'].get('pt') == key \
                    and st.tasks[c['task']]['steps'][c['step']].get('handover') == 'take':
                return True
        return False

    def lock_target(self, p, cur, s, x):
        """The next point of a take, give or remove_locks step (model order), or None."""
        e = self.e
        tried = x.get('tried', []) if x is not None else []
        owner = cur['owner']
        for iso in e.m.isolations:
            for j in range(len(iso['points'])):
                key = (iso['id'], j)
                held = e.locks.get(key)
                if not held or key in tried:
                    continue
                if s.get('handover') == 'take':
                    if not self.to_take(p, key, held) or (x is not None and self.chosen(p, key)):
                        continue
                elif s.get('handover') == 'give':
                    if p.id not in held:
                        continue
                elif not self.removable(cur, key, held):
                    continue
                return key
        return None

    def lock_round(self, p, cur, s):
        """An NPC's take, give or remove_locks step: one point at a time."""
        e = self.e
        st = self.st
        x = cur['st']
        tried = x.setdefault('tried', [])
        kind = s.get('handover', 'remove')
        if x.get('busy'):
            if p.result is None:
                return 'wait'
            p.result = None
            x['busy'] = False
            tried.append(x.pop('pt'))
            x.pop('since', None)
        for _ in range(MAX_POINTS):
            if 'pt' not in x:
                key = self.lock_target(p, cur, s, x)
                if key is None:
                    return 'next'
                x['pt'] = key
            key = x['pt']
            if not self.still(p, cur, s, key):
                tried.append(x.pop('pt'))       # no longer to do (taken, given or removed meanwhile)
                x.pop('since', None)
                continue
            wp = st.work_at.get(e.isos[key[0]]['points'][key[1]]['kks'])
            if wp is not None:
                r = self.go(p, cur, wp)
                if r != 'next':
                    return r
                x.pop('dest', None)
            if kind == 'give' and e.pstate[e.holder[key[0]]] not in (7, 10) \
                    and not any(not same(h, p.id) for h in e.locks[key]):
                if 'since' not in x:
                    x['since'] = e.step_no
                if e.step_no - x['since'] < HANDOVER_WAIT * st.tpm:
                    return 'wait'
                tried.append(x.pop('pt'))       # nobody took it over: the lock stays on
                x.pop('since')
                continue
            w = e.holder[key[0]]
            if kind == 'take':
                e.npc_queue.append(('lock', w, key[1], p.id))
            elif kind == 'give':
                e.npc_queue.append(('unlock', w, key[1], p.id))
            else:
                e.npc_queue.append(('remove_lock', w, key[1], p.id, st.messages[s['remove_locks']], cur['owner']))
            x['busy'] = True
            p.result = None
            return 'wait'
        return 'wait'

    def still(self, p, cur, s, key):
        """Whether the chosen point is still to do."""
        held = self.e.locks.get(key)
        if not held:
            return False
        if s.get('handover') == 'take':
            return self.to_take(p, key, held)
        if s.get('handover') == 'give':
            return p.id in held
        return self.removable(cur, key, held)

    def removable(self, cur, key, held):
        """A lock of the remove_locks step's owner, not kept for a held job (§17.10)."""
        o = cur['owner']
        if o is None or not any(same(h, o) for h in held):
            return False
        q = self.people[self.st.person_ix[o]] if isinstance(o, str) and o in self.st.person_ix else None
        return q is None or self.e.holder[key[0]] not in self.kept_works()

    def kept_works(self):
        """The works of anyone's jobs (tasks with resume, given for a work), held, queued or current: every lock on
        those stays on, whoever placed it, until the job ends (§17.10; the user, 2026-10-25)."""
        tasks = self.st.tasks
        out = set()
        for x in self.people:
            for q in ([x.cur] if x.cur is not None else []) + x.queue + x.held:
                if q['work'] is not None and tasks[q['task']].get('resume') == 'next_duty':
                    out.add(q['work'])
        return out

    def left_locks(self, p, kept=None):
        """Whether p holds a lock that is not kept for a held job (§17.10). kept: kept_works(), when the caller has it."""
        if not self.e.locks:
            return False
        if kept is None:
            kept = self.kept_works()
        return any(p.id in held and self.e.holder[key[0]] not in kept for key, held in self.e.locks.items())

    def to_take(self, p, key, held):
        """A point to take over: a post-mate's lock on it, none of theirs nor of a crew-mate of their post (already
        taken over), and its work still open (returned or cancelled: the isolation is coming off, §17.9)."""
        st = self.st
        if p.id in held or self.e.pstate[self.e.holder[key[0]]] in (7, 10):
            return False
        mine = st.people[p.i]
        for h in held:
            if isinstance(h, str) and h in st.person_ix and h != p.id:
                q = st.people[st.person_ix[h]]
                if self.people[st.person_ix[h]].post == p.post and 'crew' in q and q['crew'] == mine.get('crew'):
                    return False
        return any(self.mate(p, h) for h in held)

    def say(self, p, msg, to):
        e = self.e
        e.ev('say', p.id, msg, to)
        for k in sorted(self.players):
            t = self.players[k]
            if t != p.i and (to == self.people[t].id or to == self.people[t].role):
                self.acks[k] = self.acks.get(k, 0) + 1
                q = self.people[t]
                if self.st.audio is not None and q.music >= self.st.audio['mask']:
                    # a call not heard over the music (REALISM.md §8.5): the caller reports it unanswered
                    if not self.missed_now(q.id, p.id):
                        e.ev('missed', q.id, msg, p.id)
                    if 'audio' in q.acts:
                        q.told.add('audio')

    def miss_call(self, p, task, role):
        """A radio call (a task called to a role) is missed as a message is (say, REALISM.md §8.5): by each player of the
        role but the caller, in slot order, whose music is at the mask or louder; event missed with the task."""
        if self.st.audio is None:
            return
        for k in sorted(self.players):
            t = self.players[k]
            q = self.people[t]
            if t != p.i and q.role == role and q.music >= self.st.audio['mask']:
                if not self.missed_now(q.id, p.id):
                    self.e.ev('missed', q.id, task, p.id, 'call')
                if 'audio' in q.acts:
                    q.told.add('audio')

    def missed_now(self, qid, pid):
        """Whether person qid has missed a call from pid in this step already (§8.5): a call and its message together
        (an alarm's call of a role and its say) are one exchange on the radio, missed once."""
        e = self.e
        for x in reversed(e.events):
            if x[0] != e.step_no:
                return False
            if x[1] == 'missed' and x[2] == qid and x[4] == pid:
                return True
        return False

    def wait(self, p, cur, w):
        e = self.e
        x = cur['st']
        if 'from' not in x:
            x['from'] = e.step_no
        if 'until' in w:
            ok = e.truth(w['until'])
            gone = False
        elif 'issued' in w:         # REALISM.md §2.24: the part issued against the work and not yet fitted
            wid = cur['work'] if w['issued'][1] == '$' else w['issued'][1]
            ok = e.stores is not None and int(e.issued.get(wid, {}).get(w['issued'][0], 0)) >= 1
            if not ok and w.get('fitting') and e.stores is not None and wid is not None:
                # ("fitting": a fitting under way counts too: it has taken the part from the work's issued parts
                # and has not fitted it yet; its busy record names the work, §2.23)
                ok = any(len(b) > 6 and b[6] == wid and e.hands[(b[0], b[1])].get('part') == w['issued'][0]
                         for b in e.busy.values())
            gone = False
        else:
            wid = cur['work'] if w['permit'][0] == '$' else w['permit'][0]
            sv = e.pstate.get(wid, 0)
            want = STATE_NAMES.index(w['permit'][1])
            gone = sv in (10, 11)       # (cancelled or handed back: ended as a timeout)
            ok = not gone and want <= sv <= 9
        if ok:
            return 'next'
        if gone or ('minutes' in w and e.step_no - x['from'] >= w['minutes'] * self.st.tpm):
            return 'fail'
        return 'wait'

    def meet(self, p, cur, m, trainee):
        e = self.e
        st = self.st
        x = cur['st']
        if 'place' not in x:
            x['place'] = st.meet_place(m['room'], {k: v for k, v in self.holder.items() if v != p.i})
        if trainee and 'seat' not in x:         # the trainee's seat at the meeting is theirs, as an NPC's (again
            x['seat'] = True                    # after a pause, which lets a reservation go)
            if x['place'] is not None and not self.taken(x['place'], p):
                self.reserve(p, x['place'])
        if not trainee:
            r = self.go(p, cur, x['place'])
            if r != 'next':
                return r
            x.pop('dest', None)
        elif p.pos != x['place']:
            return 'wait'
        if 'meet_since' not in x and not x.get('met'):
            x['meet_since'] = e.step_no
        if not x.get('met'):
            room = set(st.rooms[m['room']])
            here = [q for q in self.people if q.i != p.i and q.on and q.pos in room]
            if all(any(q.role == r for q in here) for r in m['with']) or \
                    e.step_no - x['meet_since'] >= WAIT_PLACE * st.tpm:
                x['met'] = True
                x['left'] = m['minutes'] * st.tpm
                x['last'] = e.step_no
            else:
                return 'wait'
        elif x['last'] < e.step_no:
            if not trainee or p.pos == x['place']:
                x['left'] -= 1
            x['last'] = e.step_no
        return 'next' if x['left'] <= 0 else 'wait'

    # --- the trainee's person (§17.4): every step waits for its input
    def mine(self, n):
        """This step's events a player's step or kept action may match: not those of an NPC's input applied after a
        slot took its person (§17.13)."""
        e = self.e
        return [x for k, x in enumerate(e.events[e.ev_mark:], e.ev_mark) if x[0] == n and k not in e.npc_evs]

    def trainee_turn(self, p, tin, slot):
        """A player's person's turn (§17.4): tin, their slot's inputs of this step in the order made."""
        e = self.e
        st = self.st
        n = e.step_no
        used = [False] * len(tin)
        mine = self.mine(n)
        self.drop_kept(mine, p.id, slot)
        took = set()
        if p.aboard is None:            # (aboard a vehicle: no task progress, §21.4)
            self.trainee_steps(p, tin, used, mine, took, slot)
        self.keep(p, mine, took, slot)
        # then the radio inputs no step of theirs took: free messages and calls (requests, §18.7)
        for k, item in enumerate(tin):
            if used[k]:
                continue
            if item[0] == 'say' and isinstance(item[1], str) and item[1] in st.messages and isinstance(item[2], str) and \
                    (item[2] == 'channel' or item[2] in st.roles or item[2] in st.person_ix):
                self.say(p, item[1], item[2])
            elif item[0] == 'call':
                ok = isinstance(item[1], str) and isinstance(item[2], str) \
                    and (p.role, item[1], item[2]) in st.callable \
                    and item[3] is None       # a request names no work: the called task's own, if any
                e.ev('call', p.id, item[1], item[2], item[3], 'done' if ok else 'refused')
                if ok:
                    self.miss_call(p, item[2], item[1])
                    self.assign([item[1]], item[2], st.tasks[item[2]].get('priority', 3), None, None, None, None)

    def trainee_steps(self, p, tin, used, mine, took, slot):
        e = self.e
        st = self.st
        n = e.step_no
        for _ in range(64):
            cur = self.select(p)
            if cur is None:
                return
            s = st.tasks[cur['task']]['steps'][cur['step']]
            x = cur['st']
            r = 'wait'
            if 'go' in s:
                if 'dest' not in x:
                    i, taken = self.resolve(p, cur, s['go'])
                    if i is None:
                        r = 'fail'
                    else:
                        x['dest'] = i
                        if not taken:
                            self.reserve(p, i)
                if r != 'fail' and p.pos is not None and p.pos == x['dest']:
                    r = 'next'
                    if p.res == p.pos:
                        p.occ, p.res = p.res, None
            elif 'work' in s:
                if 'left' not in x:
                    x['left'] = self.mins(p, cur, s['work']) * st.tpm
                    x['last'] = n
                    x['place'] = p.pos
                elif x['last'] < n:
                    if p.pos == x['place']:
                        x['left'] -= 1
                    x['last'] = n
                r = 'next' if x['left'] <= 0 else 'wait'
            elif 'read' in s and 'via' in s:
                # through a meter (REALISM.md §2.5, §2.13): the input names it; without the tool the step waits
                from ref import plant3d_hands as H
                for k, item in enumerate(tin):
                    if not used[k] and item[0] == 'read' and item[1] == s['read'] and is_num(item[2]) \
                            and len(item) > 3 and item[3] == s['via']:
                        used[k] = True
                        if not H.can_read(e, p.id, s['via']):
                            e.ev('read', p.id, s['read'], item[2], 'tool')
                            continue
                        v = H.shown(e, s['via'], e.prev)
                        ex = s.get('expect')
                        if abs(item[2] - v) > s.get('tol', 0):
                            how = 'misread'
                        else:
                            how = 'ok' if ex is None or ex[0] <= v <= ex[1] else 'out_of_range'
                        e.ev('read', p.id, s['read'], item[2], how)
                        r = 'next'
                        break
            elif 'read' in s:
                for k, item in enumerate(tin):
                    if not used[k] and item[0] == 'read' and item[1] == s['read'] and is_num(item[2]) \
                            and len(item) == 3:
                        used[k] = True
                        v = e.shown(s['read'], e.prev)
                        ex = s.get('expect')
                        if abs(item[2] - v) > s.get('tol', 0):
                            how = 'misread'
                        else:
                            how = 'ok' if ex is None or ex[0] <= v <= ex[1] else 'out_of_range'
                        e.ev('read', p.id, s['read'], item[2], how)
                        r = 'next'
                        break
            elif 'meet' in s:
                r = self.meet(p, cur, s['meet'], True)
            elif 'discuss' in s:        # REALISM.md §6.3.1: as an NPC's; their picks are inputs (step 1)
                from ref import plant3d_discuss as DC
                r = DC.step(self, p, cur, s['discuss'], True)
            elif 'sleep' in s:          # §21.3: done once the clock reaches T, wherever they are
                if 'T' not in x:
                    x['T'] = self.sleep_until(p, s['sleep']['until'])
                if e.clock() >= x['T']:
                    r = 'next'
            elif 'ride' in s:           # §21.4: done standing at `to`, by the bus or on foot
                if p.pos == st.pix[s['ride']['to']]:
                    r = 'next'
            elif 'say' in s:
                for k, item in enumerate(tin):
                    if not used[k] and item[0] == 'say' and item[1] == s['say'] and item[2] == s['to']:
                        used[k] = True
                        self.say(p, s['say'], s['to'])
                        r = 'next'
                        break
            elif 'wait' in s:
                r = self.wait(p, cur, s['wait'])
            elif 'call' in s:
                c = s['call']
                for k, item in enumerate(tin):
                    if not used[k] and item[0] == 'call' and item[1] == c['role'] and item[2] == c['task']:
                        used[k] = True
                        w = c.get('work', '$')
                        w = cur['work'] if w == '$' else w
                        e.ev('call', p.id, c['role'], c['task'], w, 'done')
                        self.miss_call(p, c['task'], c['role'])
                        self.offer([c['role']], c['task'], st.tasks[c['task']].get('priority', 3), None, w,
                                   cur['code'], cur['alarm'], w, orig=self.vkey(cur))
                        r = 'next'
                        break
            elif 'choose' in s:
                for k, item in enumerate(tin):
                    if not used[k] and item[0] == 'pick':
                        used[k] = True
                        if isinstance(item[1], int) and not isinstance(item[1], bool) and \
                                0 <= item[1] < len(s['choose']):
                            r = ('task', s['choose'][item[1]][1])
                            break
            elif 'ack' in s:
                a = cur['alarm']
                if a is None or e.astate.get(a) not in ('active_unack', 'cleared_unack'):
                    r = 'next'
            elif 'op' in s:
                o = s['op']
                j = next((j for j, y in enumerate(mine) if j not in took and y[1] == 'op' and y[2] == o['kks']
                          and y[3] == o['do'] and y[4] == 'done' and len(y) > 7 and y[6] == o['where']
                          and y[7] == p.id), None)
                if j is not None:
                    took.add(j)
                    r = 'next'
                elif self.early_done(p, cur, x, slot, lambda q: q[0] == 'op' and q[2] == o['kks']
                                     and q[3] == o['do'] and q[4] == o['where'] and self.op_holds(o)):
                    r = 'next'
            elif 'permit' in s:
                w = cur['work'] if s['permit']['work'] == '$' else s['permit']['work']
                a = s['permit']['action']
                j = next((j for j, y in enumerate(mine) if j not in took and y[1] == 'permit' and y[2] == w
                          and y[3] == a and y[4] == p.id and y[5] == 'done'), None)
                if j is not None:
                    took.add(j)
                    r = 'next'
                elif self.early_done(p, cur, x, slot, lambda q: q[0] == 'permit' and q[2] == w and q[3] == a
                                     and self.permit_holds(w, a, q[4])):
                    r = 'next'
            elif 'jsa' in s or 'talk' in s:
                # REALISM.md §8.6: their own JSA of the work (made now or before: the work's JSA is theirs), or their
                # own talk for it done in this step
                k = 'jsa' if 'jsa' in s else 'talk'
                w = cur['work'] if s[k] == '$' else s[k]
                if k == 'jsa':
                    if w in e.jsa_of and e.jsa_of[w][2] == p.id:
                        r = 'next'
                else:
                    j = next((j for j, y in enumerate(mine) if j not in took and y[1] == 'talk' and y[2] == w
                              and y[4] == p.id and y[5] == 'done'), None)
                    if j is not None:
                        took.add(j)
                        r = 'next'
            elif 'wo' in s:     # REALISM.md §2.20: that action on that work, from the panel (any data)
                w = cur['work'] if s['wo']['work'] == '$' else s['wo']['work']
                a = s['wo']['action']
                j = next((j for j, y in enumerate(mine) if j not in took and y[1] == 'wo' and y[2] == w
                          and y[3] == a and y[4] == p.id and y[5] == 'done'), None)
                if j is not None:
                    took.add(j)
                    r = 'next'
                elif self.early_done(p, cur, x, slot, lambda q: q[0] == 'wo' and q[2] == w and q[3] == a
                                     and self.wo_holds(w, a, q[4])):
                    r = 'next'
            elif 'issue' in s or 'order' in s:
                # REALISM.md §2.23: their own issue of that part against that work (any qty), or order of that part,
                # done in this step or kept from before (an issue or order made stays made)
                if 'issue' in s:
                    w = cur['work'] if s['for'] == '$' else s['for']
                    hit = lambda y: y[1] == 'issue' and y[2] == s['issue'] and y[4] == w and y[5] == p.id \
                        and y[6] == 'done'      # noqa: E731
                    kept = lambda q: q[0] == 'issue' and q[2] == s['issue'] and q[3] == w    # noqa: E731
                else:
                    hit = lambda y: y[1] == 'order' and y[2] == s['order'] and y[4] == p.id and y[5] == 'done'  # noqa
                    kept = lambda q: q[0] == 'order' and q[2] == s['order']     # noqa: E731
                j = next((j for j, y in enumerate(mine) if j not in took and hit(y)), None)
                if j is not None:
                    took.add(j)
                    r = 'next'
                elif self.early_done(p, cur, x, slot, kept):
                    r = 'next'
            elif 'handover' in s and s['handover'] == 'take':
                if self.lock_target(p, cur, s, None) is None:
                    r = 'next'
            elif 'handover' in s:
                if 'from' not in x:
                    x['from'] = n
                held = [h for h in e.locks.values() if p.id in h]
                if not any(any(not same(y, p.id) for y in h) for h in held) and \
                        (not held or n - x['from'] >= HANDOVER_WAIT * st.tpm):
                    r = 'next'
            elif 'remove_locks' in s:
                if self.lock_target(p, cur, s, None) is None:
                    r = 'next'
            elif 'ppe' in s:
                if (not p.worn) if s['ppe'] == 'off' else set(self.ppe_items(p, s['ppe'])) <= p.worn:
                    r = 'next'
            elif 'tool' in s and 'hand' not in s:      # REALISM.md §2.13: done once they carry them (off: none)
                have = e.carried.get(p.id, [])
                if (not have) if s['tool'] == 'off' else all(t in have for t in s['tool']):
                    r = 'next'
            elif 'hand' in s:           # their done hand action (REALISM.md §2.13), or one done earlier that holds
                from ref import plant3d_hands as H
                j = next((j for j, y in enumerate(mine) if j not in took and y[1] == 'hand' and y[2] == s['kks']
                          and y[3] == s['hand'] and y[5] == p.id and y[6] == 'done'), None)
                if j is not None:
                    took.add(j)
                    r = 'next'
                elif self.early_done(p, cur, x, slot, lambda q: q[0] == 'hand' and q[2] == s['kks']
                                     and q[3] == s['hand'] and H.hand_holds(e, s['kks'], s['hand'], s.get('value'))):
                    r = 'next'
            elif 'stop' in s:
                if cur['act'] is None or not self.ongoing(cur['act']):
                    r = 'next'
            elif 'lock' in s or 'unlock' in s:
                k = 'lock' if 'lock' in s else 'unlock'
                w = cur['work'] if s[k]['work'] == '$' else s[k]['work']
                iso = e.works[w].get('isolation') if w in e.works else None
                if iso is None:
                    r = 'fail'
                else:
                    npts = len(e.isos[iso]['points'])
                    pts = list(range(npts)) if s[k]['point'] == 'all' else [s[k]['point']]
                    got = x.setdefault('got', [])
                    for j, y in enumerate(mine):
                        if j not in took and y[1] == k and y[2] == w and y[4] == p.id and y[5] == 'done' \
                                and y[3] in pts and y[3] not in got:
                            took.add(j)
                            got.append(y[3])
                    if 'seen' not in x:
                        for pt in pts:
                            if pt not in got and self.early_done(p, cur, None, slot,
                                                                 lambda q: q[0] == k and q[2] == w and q[3] == pt
                                                                 and self.lock_holds(k, w, pt, p)):
                                got.append(pt)
                        x['seen'] = True
                    if len(got) == len(pts):
                        r = 'next'
            if r == 'wait':
                return
            self.advance(p, r)

    # --- the trainee's actions made before their step was current (§17.8)
    def drop_kept(self, mine, me, slot):
        """A machine entered by a command or an action in this step: an earlier command of it no longer holds."""
        moved = {x[2] for x in mine if x[1] == 'machine' and x[5] != 'next'}
        if moved:
            self.kept[slot] = [r for r in self.early_of(slot) if not (r[0] == 'op' and r[5] in moved)]
        # a point they locked again: an earlier unlock of theirs no longer holds
        relocked = [(x[2], x[3]) for x in mine if x[1] == 'lock' and x[5] == 'done' and same(x[4], me)]
        if relocked:
            self.kept[slot] = [r for r in self.early_of(slot) if not (r[0] == 'unlock' and (r[2], r[3]) in relocked)]

    def keep(self, p, mine, took, slot):
        """Their actions done in this step that no step of theirs took: kept for a step that becomes current later."""
        e = self.e
        early = self.early_of(slot)
        for j, y in enumerate(mine):
            if j in took or y[1] not in ('op', 'permit', 'lock', 'unlock', 'hand', 'wo', 'issue', 'order'):
                continue
            if y[1] == 'hand':          # (REALISM.md §2.13)
                if y[6] == 'done' and y[5] == p.id:
                    early.append(['hand', y[0], y[2], y[3]])
            elif y[1] == 'issue':       # (REALISM.md §2.23: the part and the work)
                if y[6] == 'done' and y[5] == p.id:
                    early.append(['issue', y[0], y[2], y[4]])
            elif y[1] == 'order':       # (the part)
                if y[5] == 'done' and y[4] == p.id:
                    early.append(['order', y[0], y[2]])
            elif y[1] == 'op':
                if len(y) > 7 and y[4] == 'done' and y[7] == p.id:
                    o = e.m.op_keys.get((y[2], y[3], None))
                    early.append(['op', y[0], y[2], y[3], y[6], o.get('machine') if o else None])
            elif y[5] == 'done' and y[4] == p.id:
                if y[1] == 'permit':
                    early.append(['permit', y[0], y[2], y[3], e.ptw.get(y[2])])
                elif y[1] == 'wo':      # (its work order's number, REALISM.md §2.20)
                    early.append(['wo', y[0], y[2], y[3], e.wo_no.get(y[2])])
                else:
                    early.append([y[1], y[0], y[2], y[3]])
        del early[:-EARLY_KEPT]

    def early_done(self, p, cur, x, slot, match):
        """When the step becomes current (x without 'seen'; x None: the caller keeps it): the trainee's earliest kept
        action that matches and whose effect still holds is taken for the step, with the event `early`."""
        if x is not None:
            if 'seen' in x:
                return False
            x['seen'] = True
        early = self.early_of(slot)
        for k, q in enumerate(early):
            if match(q):
                del early[k]
                self.e.ev('early', p.id, cur['task'], cur['step'], q[0], q[1])
                return True
        return False

    def op_holds(self, o):
        """An op's effect still holds: every state its `set` writes has that value, a `set` op's input the step's
        `value` (when the step names one), a reset's trip is not latched (a machine command: kept records only)."""
        e = self.e
        op = e.m.op_keys.get((o['kks'], o['do'], o.get('trip')))
        if op is None:
            return False
        if any(e.cur[e.ix[k]] != float(v) for k, v in op.get('set', {}).items()):
            return False
        if 'input' in op and 'value' in o and e.cur[e.ix[op['input']]] != float(o['value']):
            return False
        if op['do'] == 'reset' and 'machine' not in op and e.latched[op['trip']]:
            return False
        return True

    def permit_holds(self, w, action, ptw):
        """A permit action still holds: the same permit (its number) at the action's state or past it (1 to 9), or
        still cancelled."""
        e = self.e
        st = e.pstate.get(w)
        if st is None or e.ptw.get(w) != ptw:
            return False
        to = PERMIT_TO[action]
        return st == to if to in (10, 11) else to <= st <= 9

    def wo_holds(self, w, action, no):
        """A work order's action still holds (REALISM.md §2.20): the same work order (its number) at the action's state
        or past it (1 to 6), or still cancelled."""
        from ref.plant3d_wo import ACTIONS
        e = self.e
        st = e.wo.get(w)
        if st is None or e.wo_no.get(w) != no:
            return False
        to = ACTIONS[action][1]
        return st == 7 if to == 7 else to <= st <= 6

    def lock_holds(self, kind, w, point, p):
        """A lock still in place by them under that work; an unlocked point still unlocked."""
        e = self.e
        iso = e.works[w].get('isolation')
        key = (iso, point)
        if kind == 'unlock':
            return p.id not in e.locks.get(key, [])
        return p.id in e.locks.get(key, []) and e.holder[iso] == w

    # --- the state digest's part (§17.14), as the app's engine keeps it (apps/plant3d/sim/engine.gd _digest_staff)
    def digest_tree(self):
        from ref.godot_variant import Packed, PACKED_BYTE, PACKED_INT32, PACKED_INT64

        def key(k):         # a reaction source as the app keeps it: its parts joined by |
            return None if k is None else '|'.join(str(x) for x in k)

        def inst(pi, where, x):
            act = x['act']
            if act is not None:
                act = [act[0], self.st.kinds.index(act[1]), act[2]]
            return [pi, where, x['task'], x['prio'], x['made'], x['order'], x['step'], x['work'], x['code'], x['alarm'],
                    key(x['src']), 2 if x.get('off') else x['idle'], x['started'], x['int'], x['owner'], act,
                    key(x.get('orig'))] + ([1 if x.get('offr') else 2 if x.get('dslot') is not None else 0] if self.st.homes else [])

        def i64(v):         # (a 64-bit field's two's complement)
            return v - (1 << 64) if v >= 1 << 63 else v

        def ident(x):
            if isinstance(x, tuple) and x and x[0] == 'call':
                return 'call|%s|%s|%s' % ('/'.join(x[1]), x[2], '<null>' if x[3] is None else x[3])
            return key(x)
        st = self.st
        pending = [[ident(x[0]), key(x[1]), list(x[2]), x[3], x[4], x[5], x[6], x[7], x[8]] for x in self.pending]
        made = sorted((k[0], self.st.person_ix[k[2]], self.st.kinds.index(k[3]), k[4]) for k in self.made)
        people = self.people
        return [self.e.J, self.order, self.session,
                Packed(PACKED_INT32, [self.players.get(k, -1) for k in range(SLOTS)]),
                Packed(PACKED_INT32, [self.acks.get(k, 0) if k in self.players else 0 for k in range(SLOTS)]),
                Packed(PACKED_INT32, [self.t_from.get(k) if self.t_from.get(k) is not None else -1
                                      for k in range(SLOTS)]),
                [list(self.kept.get(k, [])) for k in range(SLOTS)],
                [[k, v] for k, v in sorted(self.holder.items())],
                [[k, v] for k, v in sorted((key(k), v) for k, v in self.given.items())],
                list(self.vprev), pending, Packed(PACKED_INT32, sorted(self.left)), [list(k) for k in made],
                [list(x) for x in self.e.npc_queue],
                Packed(PACKED_BYTE, [1 if p.on else 0 for p in people]),
                [list(p.duty) if p.duty is not None else [] for p in people],
                [[list(d) for d in p.duties] for p in people],
                Packed(PACKED_INT64, [p.planned for p in people]),
                Packed(PACKED_INT32, [len(p.slots) for p in people]),
                Packed(PACKED_INT32, [p.pos if p.pos is not None else -1 for p in people]),
                [list(p.leg) if p.leg is not None else
                 ['lift', st.lifts[p.ride[0]][0], p.ride[1], p.ride[2], p.ride[3], p.ride[4], p.ride[5]]
                 if p.ride is not None else [] for p in people],
                [inst(p.i, w, x) for p in people
                 for w, xs in ((0, [p.cur] if p.cur is not None else []), (1, p.queue), (2, p.held)) for x in xs],
                Packed(PACKED_INT32, [p.res if p.res is not None else -1 for p in people]),
                Packed(PACKED_INT32, [p.occ if p.occ is not None else -1 for p in people]),
                [p.result for p in people],
                Packed(PACKED_INT64, [i64(p.rng) for p in people]),
                Packed(PACKED_INT32, [sum(1 << k for k, x in enumerate(PPE) if x in p.worn) for p in people]),
                [[list(p.acts[k]) if k in p.acts else None for k in st.kinds] for p in people],
                Packed(PACKED_INT64, [i64(sum(1 << k for k in p.zin)) for p in people])] + \
            ([[Packed(PACKED_INT32, p.stairs or []) for p in people],
              Packed(PACKED_INT64, [p.lin for p in people])] if st.lifts else []) + \
            ([[[V['at'] if V['at'] is not None else -1, list(V['leg']) if V['leg'] is not None else [],
                V['run'] if V['run'] is not None else -1, V['dep'], V['k'], V['until'],
                V['driver'] if V['driver'] is not None else -1,
                Packed(PACKED_INT32, [x[0] for x in V['riders']]), Packed(PACKED_INT32, [x[1] for x in V['riders']]),
                V['floor'], list(V['done']) if V['done'] is not None else []] +
               ([[V['wheel'], V['from'] if V['from'] is not None else -1]] if 'wheel' in V else [])
               for V in self.veh],
              Packed(PACKED_INT32, [p.aboard if p.aboard is not None else -1 for p in people]),
              Packed(PACKED_INT64, [p.offday if p.offday is not None else -1 for p in people])]
             if st.homes else []) + \
            ([[Packed(PACKED_INT32, [p.music for p in people]),
               # (the phone's state; one left at a locker: 3 + the locker's place index, the user 2026-11-07)
               Packed(PACKED_INT32, [p.phone if p.phone != 0 else 3 + p.locker for p in people]),
               Packed(PACKED_INT32, [sum(1 << k for k, x in enumerate(AUDIO_KINDS) if x in p.told) for p in people]),
               [[[wk[0], AUDIO_KINDS.index(wk[1]), Packed(PACKED_INT32, sorted(p.watch[wk])),
                  Packed(PACKED_INT64, [p.watch[wk][qi] for qi in sorted(p.watch[wk])])]
                 for wk in sorted(p.watch, key=lambda x: (x[0], AUDIO_KINDS.index(x[1])))] for p in people],
               Packed(PACKED_INT64, list(self.aud_s)), Packed(PACKED_INT64, [p.held_to for p in people])]]
             if st.audio is not None else []) + \
            ([self._discuss_digest()] if st.discuss is not None else [])

    def _discuss_digest(self):
        from ref import plant3d_discuss as DC      # REALISM.md §6.3.1
        return DC.digest_part(self)

    def snap_vehicles(self):
        """`vehicles` (§21.4): {id: [place or [from, to, depart, arrive], [the driver, then the riders]]}."""
        st = self.st
        out = {}
        for vi, V in enumerate(self.veh):
            if V['leg'] is not None:
                where = [st.places[V['leg'][0]]['id'], st.places[V['leg'][1]]['id'], V['leg'][2], V['leg'][3]]
            elif V['at'] is None:           # steered, on the road (§21.16)
                where = ['road', st.places[V['from']]['id']]
            else:
                where = st.places[V['at']]['id']
            ab = ([self.people[V['driver']].id] if V['driver'] is not None else []) + \
                [self.people[pi].id for pi, _ in V['riders']]
            out[st.vehicles[vi]['id']] = [where, ab]
        return out

    # --- the snapshot's part (§17.7)
    def snap_audio(self):
        """`audio` (REALISM.md §8.5): {person: [music, phone]} for those whose music is on or whose phone is not
        carried."""
        return {p.id: [p.music, p.phone] for p in self.people if p.music or p.phone != 1}

    def snap_acts(self):
        """`worn`: {person: their PPE items, in the list's order} for those wearing any; `acts`: [[person, kind, zone or
        work, start step, stopped], …] in person order, then kind (§17.11)."""
        worn = {p.id: [x for x in PPE if x in p.worn] for p in self.people if p.worn}
        acts = [[p.id, k, p.acts[k][0], p.acts[k][1], p.acts[k][2]] for p in self.people for k in self.st.kinds
                if k in p.acts]
        return worn, acts


    def snap(self):
        st = self.st
        out = {}
        for p in self.people:
            if p.leg is not None:
                where = ['way', st.places[p.leg[0]]['id'], st.places[p.leg[1]]['id'], p.leg[2], p.leg[3]]
            elif p.ride is not None and p.pos is None:
                where = ['lift', st.lifts[p.ride[0]][0], st.places[p.ride[1]]['id'], st.places[p.ride[2]]['id']]
            elif p.aboard is not None:
                where = ['vehicle', st.vehicles[p.aboard]['id']]
            else:
                where = st.places[p.pos]['id'] if p.pos is not None else None
            out[p.id] = [where, p.cur['task'] if p.cur is not None else None,
                         p.cur['step'] if p.cur is not None else None]
        return out


PERMIT_TO = {'request': 1, 'approve': 2, 'issue': 4, 'accept': 5, 'done': 6, 'return': 7, 'close': 9, 'cancel': 10}

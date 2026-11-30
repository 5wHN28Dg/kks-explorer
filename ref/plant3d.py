"""Walkdown Plant content format 1 (docs/PLANT3D.md): the reference validator and the reference behaviour-model engine.

Test-only reference, like ref/courses.py: the product is the Godot app (apps/plant3d, decision 0054), whose content build
and model evaluator must agree with this on ref/vectors/plant3d-v1.json.

    check_dir(path)            -> Bundle      (raises FormatError(code, where) on the first broken rule)
    check_files({rel: bytes})  -> Bundle
    Engine(bundle, scenario)   -> the model at step 0; queue operations, then .step()
"""
import hashlib, math, os, re
from operator import itemgetter
from ref import sjson
from ref.courses import FormatError, need, keys, is_num, num, ident, text, lst, check_table, table_at, Course

STEP = 0.1
ID_RE = re.compile(r'[a-z_][a-z0-9_]{0,31}')
L = '[A-HJ-NP-Z]'
KKS_RE = re.compile(rf'([0-9])([0-9])({L}{{3}})([0-9]{{2}})(?:({L}{{2}})([0-9]{{3}})({L})?)?')
LINK_CODE = re.compile(r'[0-9A-Z]{4,24}')
HEX = re.compile(r'#[0-9a-f]{6}')
MAX = {'bytes': 16 << 20, 'equipment': 4000, 'pipes': 2000, 'structures': 2000, 'points': 256, 'values': 4000,
       'alarms': 500, 'machines': 64, 'steps': 200, 'table': 1024,
       'isolations': 64, 'iso_points': 16, 'works': 128,     # these three: format 2 (§14)
       'lifts': 16}                                          # format 2's lifts (§20.1)
ISO_KINDS = ('electrical', 'mechanical', 'process', 'instrument')                 # §15.1
from ref.plant3d_staff import WORK_TASKS  # noqa: E402  (the tasks a work names for the generic permit reactions)
DISCIPLINES = ('mech', 'elec', 'inst', 'chem', 'civil')                          # §15.2
PERMIT_KINDS = ('general', 'electrical', 'hot', 'confined')
# a permit's states (§15.3) and the actions that move it: the states each is taken in, and where it goes
PERMIT_STATES = ('none', 'requested', 'approved', 'isolated', 'issued', 'accepted', 'done', 'returned', 'deisolated',
                 'closed', 'cancelled', 'handed_back')      # (handed_back: §15.3, the user's decision of 2026-11-29)
LIFT_DWELL = 50     # steps a lift's cab stands at a landing it has served before it leaves for another call (§20.1)
LIFT_AHEAD = 1.0    # metres: a call made while the cab travels is served on the way when its landing lies this far ahead
NO_OWNER = object()      # a removal by authority that names no owner: the point's earliest lock (§15.1)


def same_person(a, b):
    """The same person (or both null): what an input names is compared with a person id so, whatever its type."""
    return type(a) is type(b) and a == b


PERMIT_ACTIONS = {'request': ((0, 9, 10, 11), 1), 'approve': ((1,), 2), 'issue': ((3,), 4), 'accept': ((4,), 5),
                  'done': ((5,), 6), 'return': ((6,), 7), 'close': ((8,), 9), 'cancel': ((1, 2, 3), 10),
                  'handback': ((4, 5), 11)}
GROUPS = ('water', 'steam', 'air', 'gas', 'oil', 'chemicals', 'flue_gas')
OP_DO = ('open', 'close', 'stop_travel', 'start', 'stop', 'close_breaker', 'open_breaker', 'set', 'reset',
         'acknowledge')
DIRS = {'n': (0, 1, 0), 's': (0, -1, 0), 'e': (1, 0, 0), 'w': (-1, 0, 0), 'up': (0, 0, 1), 'down': (0, 0, -1)}
WALKABLE = ('platform', 'floor', 'grating', 'road', 'stair', 'ladder')
SURFACES = ('platform', 'floor', 'grating', 'road')     # an outline at the part's height
# structure parts the content build draws itself (apps/plant3d/builder/plant_builder.gd STRUCTURES, less `door`)
BUILDER_STRUCTURES = ('building', 'floor', 'platform', 'grating', 'road', 'stair', 'ladder', 'pit', 'slab', 'fence',
                      'pipe_rack', 'wall', 'handrail', 'column', 'beam', 'trench')
STAIR = {'rise': (0.15, 0.20), 'going': 0.25, 'step_rule': (0.60, 0.66), 'flight': 3.6}
TOL = 0.05          # metres: a stair's or ladder's end meets a surface within this height and plan distance
BLOCKS = ('h', 'p', 'ul', 'ol', 'table', 'callout', 'cards', 'chain')
SIGN_SYMBOLS = ('M003',)   # safety signs' symbols the app draws (ISO 7010; PLANT3D.md §5)
FORMATS = {'plant': 'walkdown-plant', 'area': 'walkdown-plant-area', 'model': 'walkdown-plant-model',
           'scenario': 'walkdown-plant-scenario', 'procedure': 'walkdown-plant-procedure',
           'sounds': 'walkdown-plant-sounds', 'kit': 'walkdown-plant-kit', 'screens': 'walkdown-plant-screens',
           'weather': 'walkdown-plant-weather'}
# the beginning of a code (§7.11): unit, F0 and the system letters at least, then as far as the grammar of §6 goes
PREFIX_RE = re.compile(rf'[0-9]{{2}}{L}{{3}}(?:[0-9](?:[0-9](?:{L}(?:{L}(?:[0-9](?:[0-9](?:[0-9]{L}?)?)?)?)?)?)?)?')


# ---------------------------------------------------------------- small checks

def fmt(d, kind, where, top=1):
    """The format name and version: 1, or up to `top` (2: plant.json, and the area, model, scenario and procedure
    files of a version 2 plant, §14)."""
    need(d.get('format') == FORMATS[kind], 'bad_format', f'{where}: format must be "{FORMATS[kind]}"')
    v = d.get('version')
    # a whole number (1.0 is 1, as format 1 always took it), not a boolean
    need(isinstance(v, (int, float)) and not isinstance(v, bool) and v in range(1, top + 1), 'bad_version',
         f'{where}: version must be {" or ".join(str(x) for x in range(1, top + 1))}')
    return int(v)


def time(x, where, lo=0.0, positive=False):
    """A time in content: a multiple of the model step (§1)."""
    num(x, where, lo)
    need(not positive or x > 0, 'bad_number', f'{where}: must be > 0')
    need(abs(x * 10 - round(x * 10)) < 1e-6, 'bad_time', f'{where}: {x} s is not a multiple of 0.1 s')
    return x


def xyz(p, where, n=3):
    lst(p, where, n, n)
    for c in p:
        num(c, where)
    return p


def capped(x, where, key):
    """A list under one of the format's limits (§1): over it is `limit`."""
    lst(x, where)
    need(len(x) <= MAX[key], 'limit', f'{where}: over {MAX[key]} ({len(x)})')
    return x


def name_text(x, where, hi=80):
    need(isinstance(x, str) and 1 <= len(x) <= hi, 'bad_type', f'{where}: text of 1–{hi} characters')
    return x


def flag(x, where):
    need(isinstance(x, bool), 'bad_type', f'{where}: true or false')
    return x


def steps(t):
    """A time in seconds as a count of 0.1 s steps (§7.1): rounded half up, never truncated."""
    return math.floor(t / STEP + 0.5)


def kks_parts(code):
    m = KKS_RE.fullmatch(code) if isinstance(code, str) else None
    return m.groups() if m else None


def in_rect(p, b, tol=1e-9):
    (x0, y0), (x1, y1) = b
    return x0 - tol <= p[0] <= x1 + tol and y0 - tol <= p[1] <= y1 + tol


def in_poly(p, poly, tol=0.0):
    """Point in polygon, or within `tol` of its boundary."""
    x, y = p[0], p[1]
    inside = False
    n = len(poly)
    for i in range(n):
        (ax, ay), (bx, by) = poly[i], poly[(i + 1) % n]
        if (ay > y) != (by > y):
            if x < ax + (y - ay) * (bx - ax) / (by - ay):
                inside = not inside
        if tol and seg_dist((x, y), (ax, ay), (bx, by)) <= tol:
            return True
    return inside


def seg_dist(p, a, b):
    """Distance from p to segment ab (2D or 3D)."""
    d = [bb - aa for aa, bb in zip(a, b)]
    w = [pp - aa for aa, pp in zip(a, p)]
    dd = sum(c * c for c in d)
    t = 0.0 if dd == 0 else max(0.0, min(1.0, sum(x * y for x, y in zip(w, d)) / dd))
    return math.dist(p, [aa + t * c for aa, c in zip(a, d)])


def rot(v, yaw):
    """Part frame (x right, y forward, z up) to plant frame, yaw degrees clockwise from north."""
    r = math.radians(yaw)
    c, s = math.cos(r), math.sin(r)
    return (v[0] * c + v[1] * s, -v[0] * s + v[1] * c, v[2])


# ---------------------------------------------------------------- the kit (data/plant3d/kit.json, PLANT3D §9)

PARAM_TYPES = ('num', 'int', 'enum', 'bool', 'text', 'pair', 'xy', 'xyz', 'polygon', 'polygons', 'path', 'records')


def check_param_spec(s, where):
    need(isinstance(s, dict) and s.get('type') in PARAM_TYPES, 'bad_kind', f'{where}: type is one of {PARAM_TYPES}')
    t = s['type']
    opt = {'num': ('min', 'max', 'default'), 'int': ('min', 'max', 'default'), 'enum': ('values', 'default'),
           'bool': ('default',), 'text': ('max', 'default'), 'records': ('fields', 'max')}.get(t, ('default',))
    keys(s, ('type',), opt, where)
    if t in ('num', 'int'):
        need('min' in s and 'max' in s, 'missing_key', f'{where}: min and max')
        num(s['min'], where, integer=t == 'int')
        num(s['max'], where, s['min'], integer=t == 'int')
    if t == 'enum':
        need('values' in s, 'missing_key', f'{where}.values')
        for v in lst(s['values'], where, 1):
            ident(v, where)
    if t == 'records':
        need('fields' in s and 'max' in s, 'missing_key', f'{where}: fields and max')
        need(isinstance(s['fields'], dict) and s['fields'], 'bad_type', f'{where}.fields')
        for k, f in s['fields'].items():
            ident(k, where)
            check_param_spec(f, f'{where}.{k}')
            need(f['type'] != 'records', 'bad_kind', f'{where}.{k}: records one level deep')
        num(s['max'], where, 1, integer=True)
    if t == 'text':
        num(s.get('max', 80), where, 1, integer=True)
    if 'default' in s:
        param_value(s, s['default'], f'{where}.default')


def param_value(s, v, where):
    t = s['type']
    if t == 'num':
        num(v, where, s['min'], s['max'])
    elif t == 'int':
        num(v, where, s['min'], s['max'], integer=True)
    elif t == 'enum':
        need(v in s['values'], 'bad_value', f'{where}: one of {s["values"]}')
    elif t == 'bool':
        flag(v, where)
    elif t == 'text':
        name_text(v, where, s.get('max', 80))
    elif t == 'pair':
        xyz(v, where, 2)
        need(v[0] <= v[1], 'bad_value', f'{where}: [low, high]')
    elif t == 'xy':
        xyz(v, where, 2)
    elif t == 'xyz':
        xyz(v, where)
    elif t == 'polygon':
        for p in lst(v, where, 3, 256):
            xyz(p, where, 2)
    elif t == 'polygons':
        for poly in lst(v, where, 0, 64):
            param_value({'type': 'polygon'}, poly, where)
    elif t == 'path':
        for p in lst(v, where, 2, 256):
            xyz(p, where)
    elif t == 'records':
        for i, r in enumerate(lst(v, where, 1, s['max'])):
            w = f'{where}[{i}]'
            need(isinstance(r, dict), 'bad_type', w)
            for k in r:
                need(k in s['fields'], 'unknown_key', f'{w}.{k}')
            for k, f in s['fields'].items():
                if k in r:
                    param_value(f, r[k], f'{w}.{k}')
                else:
                    need('default' in f, 'missing_key', f'{w}.{k}')


def check_kit(kit, where='kit.json'):
    keys(kit, ('format', 'version', 'dn_od_mm', 'parts'), (), where)
    fmt(kit, 'kit', where)
    prev = 0
    for row in lst(kit['dn_od_mm'], f'{where}.dn_od_mm', 1, 200):
        xyz(row, f'{where}.dn_od_mm', 2)
        need(row[0] > prev and row[1] > row[0] * 0.9, 'bad_table', f'{where}.dn_od_mm: DN rising, OD near DN')
        prev = row[0]
    need(isinstance(kit['parts'], dict) and kit['parts'], 'bad_type', f'{where}.parts')
    for pid, p in kit['parts'].items():
        w = f'{where}: part {pid}'
        ident(pid, w)
        keys(p, ('group', 'params'), ('nozzles', 'anim', 'plates', 'inline', 'walkable'), w)
        ident(p['group'], w)
        need(isinstance(p['params'], dict), 'bad_type', f'{w}.params')
        for k, s in p['params'].items():
            ident(k, w)
            check_param_spec(s, f'{w}.params.{k}')
        need(isinstance(p.get('nozzles', {}), dict), 'bad_type', f'{w}.nozzles')
        for nid, nz in p.get('nozzles', {}).items():
            ident(nid, w)
            keys(nz, ('at', 'dir'), (), f'{w}.nozzles.{nid}')
            need(nz['dir'] in DIRS, 'bad_value', f'{w}.nozzles.{nid}.dir: one of {list(DIRS)}')
            for c in lst(nz['at'], f'{w}.nozzles.{nid}.at', 3, 3):
                if not is_num(c):
                    lst(c, f'{w}.nozzles.{nid}.at', 3, 3)
                    need(c[0] in p['params'] and p['params'][c[0]]['type'] in ('num', 'int'), 'bad_ref',
                         f'{w}.nozzles.{nid}.at: {c[0]!r} is not a number parameter of the part')
                    num(c[1], w)
                    num(c[2], w)
        for a in lst(p.get('anim', []), f'{w}.anim'):
            ident(a, w)
        for a in lst(p.get('plates', []), f'{w}.plates'):
            ident(a, w)
        flag(p.get('inline', False), w)
        flag(p.get('walkable', False), w)
        need(p.get('walkable', False) == (pid in WALKABLE), 'bad_value', f'{w}: walkable parts are {WALKABLE}')
    return kit


def params_of(kit, part, given, where):
    """The part's parameters with defaults filled in; unknown or out-of-range parameters are invalid."""
    need(isinstance(part, str) and part in kit['parts'], 'bad_ref', f'{where}: no kit part {part!r}')
    spec = kit['parts'][part]['params']
    given = {} if given is None else given
    need(isinstance(given, dict), 'bad_type', f'{where}.params')
    out = {}
    for k, v in given.items():
        need(k in spec, 'unknown_key', f'{where}.params.{k}: not a parameter of {part}')
        param_value(spec[k], v, f'{where}.params.{k}')
        out[k] = v
    for k, s in spec.items():
        if k not in out:
            need('default' in s, 'missing_key', f'{where}.params.{k}: {part} needs it')
            out[k] = s['default']
    return out


def nozzle_at(kit, eq, nozzle, where):
    """A nozzle's position and outward direction in plant coordinates."""
    part = kit['parts'][eq['part']]
    need(nozzle in part.get('nozzles', {}), 'bad_ref', f'{where}: {eq["kks"]} ({eq["part"]}) has no nozzle {nozzle!r}')
    need(not eq.get('tilt'), 'unsupported', f'{where}: a pipe can\'t end on a tilted part ({eq["kks"]})')
    nz = part['nozzles'][nozzle]
    local = [c if is_num(c) else eq['params'][c[0]] * c[1] + c[2] for c in nz['at']]
    off = rot(local, eq['yaw'])
    return [eq['at'][i] + off[i] for i in range(3)], rot(DIRS[nz['dir']], eq['yaw'])


# ---------------------------------------------------------------- the whole plant

class Bundle:
    """A checked plant: everything the engine and the tests need, with the counts."""

    def __init__(self):
        self.plant = self.kit = self.sounds = self.screens = None
        self.version = 1                           # plant.json's (§14)
        self.staff = None                          # staff.json, checked (ref/plant3d_staff.py), or None
        self.weather = None                        # weather.json, checked (ref/plant3d_world.py), or None
        self.tools = None                          # tools.json, checked (ref/plant3d_hands.py, REALISM.md §2.3)
        self.tools_doc = None                      # (its text, read before staff.json's tasks are checked)
        self.hse = None                            # hse.json, checked (ref/plant3d_hse.py, REALISM.md §8.6)
        self.discuss_doc = None                    # discussions.json (REALISM.md §6.3.1), checked with staff.json's
                                                   # tasks (ref/plant3d_discuss.py: staff.discuss)
        self.wo_ids = None                         # workorders.json's code lists (REALISM.md §2.20), or None
        self.wo_doc = None                         # workorders.json, checked (ref/plant3d_wo.py), or None
        self.stores = None                         # stores.json, checked (ref/plant3d_stores.py, REALISM.md §2.23)
        self.screen_of = {}                        # code shown on the screens -> (screen id, group id) (§7.11)
        self.areas, self.models = [], []          # in plant.json order
        self.scenarios, self.procedures = {}, {}
        self.equipment = {}                        # code -> {kks, part, params, at, yaw, area, ...}
        self.pipes = {}                            # code -> {route, ...}
        self.structures = {}                       # id -> structure
        self.surfaces = []                         # (kind, z, polygon) walkable outlines; pits: ('pit', z, poly)
        self.counts = {}
        self.workshop = {}                         # part -> the Workshop data file's summary (WORKSHOP.md §4)
        self.workshop_tree = {}                    # part -> its component ids (REALISM.md §2.4: a hand action's)
        self.bench = {}                            # part -> its checked bench model (WORKSHOP.md §6)


def load_dir(path):
    """{relative path: bytes} for every file under a plant directory."""
    out = {}
    for root, _, names in os.walk(path):
        for n in names:
            full = os.path.join(root, n)
            with open(full, 'rb') as f:
                out[os.path.relpath(full, path).replace(os.sep, '/')] = f.read()
    return out


def check_dir(path):
    return check_files(load_dir(path))


def parse(files, rel):
    data = files[rel]
    need(len(data) <= MAX['bytes'], 'limit', f'{rel}: over 16 MiB')
    try:
        return sjson.loads(data)
    except sjson.StrictError as e:
        raise FormatError('bad_json', f'{rel}: {e}')


def check_files(files):
    """Check a plant given as {relative path: bytes} (the layout of PLANT3D's file table)."""
    b = Bundle()
    for rel in files:
        need(rel in ('plant.json', 'kit.json', 'sounds.json', 'screens.json', 'staff.json', 'weather.json',
                     'tools.json', 'monitoring.json', 'hse.json', 'workorders.json', 'discussions.json',
                     'stores.json') or re.fullmatch(
            r'(areas|model|procedures|scenarios|workshop|workshop/bench|service)/[a-z_][a-z0-9_]{0,31}\.json|'
            r'sounds/[a-z0-9][a-z0-9._-]{0,63}\.ogg',
            rel), 'unknown_key', f'{rel}: not a file of the format')
    for rel in ('plant.json', 'kit.json', 'sounds.json'):
        need(rel in files, 'missing_key', f'{rel} is missing')
    b.kit = check_kit(parse(files, 'kit.json'))
    Plant(b, files).check()
    # the Workshop's data per part kind (docs/plant3d/WORKSHOP.md §4, ref/plant3d_workshop.py): not part of the
    # plant's model, checked here so that the content build reads only checked files
    from ref import plant3d_workshop as W
    for rel in sorted(files):
        if rel.startswith('workshop/') and not rel.startswith('workshop/bench/'):
            w = W.check(parse(files, rel), b.kit, rel)
            need(rel == f'workshop/{w["part"]}.json', 'bad_ref', f'{rel}: named by its part ({w["part"]})')
            b.workshop[w['part']] = w
            b.workshop_tree[w['part']] = set(parse(files, rel)['components'])   # (its component ids, REALISM §2.4)
    # each kind's bench model (WORKSHOP.md §6, ref/plant3d_bench.py), against its Workshop data file's components
    from ref import plant3d_bench as BM
    for rel in sorted(files):
        if rel.startswith('workshop/bench/'):
            part = rel[len('workshop/bench/'):-len('.json')]
            need(part in b.workshop, 'bad_ref', f'{rel}: no Workshop data file workshop/{part}.json')
            comps = list(parse(files, f'workshop/{part}.json')['components'])
            b.bench[part] = BM.check(parse(files, rel), comps, rel, b.sounds['sounds'], part)
    # each kind's service file (REALISM.md §2.4, milestone HW2: ref/plant3d_service.py), against its Workshop data
    from ref import plant3d_service as SV
    tool_ids = None
    if 'tools.json' in files:
        tool_ids = {t['id'] for t in parse(files, 'tools.json').get('tools', [])}
    for rel in sorted(files):
        if rel.startswith('service/'):
            part = rel[len('service/'):-len('.json')]
            need(part in b.workshop, 'bad_ref', f'{rel}: no Workshop data file workshop/{part}.json')
            sv = SV.check(parse(files, rel), parse(files, f'workshop/{part}.json'), tool_ids, rel)
            from ref import plant3d_stores as SR    # an action's part is a part of stores.json (REALISM.md §2.23)
            for a in sv['actions']:
                if 'part' in a:
                    SR.check_service_part(b, a['part'], f'{rel}: action {a["action"]}')
    if b.model.hands:
        from ref import plant3d_hands as H      # a hand action's component is in its part kind's tree (REALISM.md §2.4)
        H.check_components(b)
    if 'monitoring.json' in files:          # condition monitoring's points (REALISM.md §2.19, milestone AG3)
        from ref import plant3d_monitoring as MO
        MO.check(parse(files, 'monitoring.json'), b)
    return b


class Plant:
    def __init__(self, b, files):
        self.b, self.files = b, files
        self.codes = {}                  # code -> where it is defined
        self.equipment = b.equipment
        self.ladders, self.stairs = [], []
        self.junctions = []              # (pipe code, other pipe code, point, where)
        self.sound_refs = []             # (value name, where) read by synth sounds

    def check(self):
        b, files = self.b, self.files
        self.check_plant(parse(files, 'plant.json'))
        self.check_sounds(parse(files, 'sounds.json'))
        p = b.plant
        rects = []
        for aid in p['areas']:
            rel = f'areas/{aid}.json'
            need(rel in files, 'missing_key', f'{rel} is missing (plant.json lists area {aid!r})')
            a = parse(files, rel)
            self.check_area(a, aid, rel)
            for other, r, other_inside in rects:
                (ax0, ay0), (ax1, ay1) = a['bounds']
                (bx0, by0), (bx1, by1) = r
                apart = ax1 <= bx0 or bx1 <= ax0 or ay1 <= by0 or by1 <= ay0
                # an interior lies inside the area holding its building (§18.5), and overlaps nothing else
                inside = 'load' in a and not other_inside and bx0 <= ax0 and ax1 <= bx1 and by0 <= ay0 and ay1 <= by1
                held = other_inside and 'load' not in a and ax0 <= bx0 and bx1 <= ax1 and ay0 <= by0 and by1 <= ay1
                need(apart or inside or held, 'area_overlap', f'{rel}: bounds overlap area {other!r}')
            rects.append((aid, a['bounds'], 'load' in a))
            b.areas.append(a)
        # an interior lies inside one area (its building's), not out on ground of no area (§18.5)
        for aid, r, ins in rects:
            if ins:
                (ax0, ay0), (ax1, ay1) = r
                need(any(not o_ins and bx0 <= ax0 and ax1 <= bx1 and by0 <= ay0 and ay1 <= by1
                         for _, ((bx0, by0), (bx1, by1)), o_ins in rects), 'area_overlap',
                     f'areas/{aid}.json: an interior lies inside the area holding its building')
        for rel in files:
            if rel.startswith('areas/'):
                need(rel[6:-5] in p['areas'], 'bad_ref', f'{rel}: area not listed in plant.json')
        self.check_routes()
        self.check_access()
        m = Model(b, self)
        for aid in p['areas']:
            rel = f'model/{aid}.json'
            if rel in files:
                m.add(parse(files, rel), aid, rel)
        for rel in files:
            if rel.startswith('model/'):
                need(rel[6:-5] in p['areas'], 'bad_ref', f'{rel}: area not listed in plant.json')
        m.finish()
        from ref import plant3d_wo as WO    # work orders (REALISM.md §2.20, milestone WM1): before staff.json's steps
        if 'workorders.json' in files:
            b.wo_doc = parse(files, 'workorders.json')
            b.wo_ids = WO.check(b.wo_doc, b, m)
        else:
            WO.no_file(m)
        b.staff = None
        if 'tools.json' in files:
            # the tools carried (REALISM.md §2.3, milestone HW1): checked with staff.json's places, before its tasks
            need(b.version == 2, 'unknown_key', 'tools.json: only in a version 2 plant (REALISM.md §2.3)')
            need('staff.json' in files, 'bad_ref', 'tools.json: only in a plant with staff.json (its places keep the '
                                                   'tools, REALISM.md §2.3)')
            b.tools_doc = parse(files, 'tools.json')
        from ref import plant3d_hse as HS
        if 'hse.json' in files:
            # the hazard library of JSAs and toolbox talks (REALISM.md §8.6, milestone HS1)
            need(b.version == 2, 'unknown_key', 'hse.json: only in a version 2 plant (REALISM.md §8.6)')
            need('staff.json' in files, 'bad_ref', 'hse.json: only in a plant with staff.json (REALISM.md §8.6)')
            b.hse = HS.check(parse(files, 'hse.json'))
        HS.check_works(b, m, 'hse.json' in files)
        if 'discussions.json' in files:
            # the discussions (REALISM.md §6.3.1, milestone DC3): checked with staff.json's rooms, roles and tasks
            need(b.version == 2, 'unknown_key', 'discussions.json: only in a version 2 plant (REALISM.md §6.3.1)')
            need('staff.json' in files, 'bad_ref', 'discussions.json: only in a plant with staff.json (REALISM.md '
                                                   '§6.3.1)')
            b.discuss_doc = parse(files, 'discussions.json')
        if 'staff.json' in files:
            from ref.plant3d_staff import Staff
            need(b.version == 2, 'unknown_key', 'staff.json: only in a version 2 plant (§14)')
            b.staff = Staff(parse(files, 'staff.json'), b, m)
            from ref import plant3d_stores as SR      # the stores' places are staff places (REALISM.md §2.23)
            SR.check_places(b)
        elif b.version == 2:
            for x in m.works:
                for k in ('task',) + WORK_TASKS:
                    if k in x:
                        ident(x[k], f'work {x["id"]}.{k}')
        if (m.hands or m.meters) and b.staff is None:
            from ref import plant3d_hands as H      # (with staff.json, checked before its tasks)
            H.check_tool_refs(b, m)
        if 'weather.json' in files:
            # the weather's kinds, driven values and seasons (REALISM.md §5.1, milestone WX1)
            from ref.plant3d_world import check_weather
            need(b.version == 2, 'unknown_key', 'weather.json: only in a version 2 plant (REALISM.md §5.1)')
            b.weather = check_weather(parse(files, 'weather.json'), b, m)
        for rel in sorted(files):
            if rel.startswith('scenarios/'):
                s = parse(files, rel)
                check_scenario(s, m, rel)
                need(s['id'] == rel[10:-5], 'bad_id', f'{rel}: id must be the file name')
                b.scenarios[s['id']] = s
        for rel in sorted(files):
            if rel.startswith('procedures/'):
                pr = parse(files, rel)
                check_procedure(pr, m, b, rel)
                need(pr['id'] == rel[11:-5], 'bad_id', f'{rel}: id must be the file name')
                b.procedures[pr['id']] = pr
        b.model = m
        if 'screens.json' in files:
            check_screens(parse(files, 'screens.json'), m, b)
        if b.version == 2:
            # the clock values (REALISM.md §2.1) have slots only in a scenario with `world`: content that names one
            # (the model, the staff, a procedure, the screens, a scenario's faults) runs only in scenarios with it
            from ref.plant3d_world import names_in, NAMES, WX_NAME
            content = [parse(files, rel) for rel in sorted(files)
                       if rel.startswith(('model/', 'procedures/')) or rel in ('staff.json', 'screens.json')]
            reads = any(names_in(x) for x in content)
            for sid, s in b.scenarios.items():
                need('world' in s or not (reads or names_in(s.get('faults', []))), 'bad_ref',
                     f'scenarios/{sid}.json: the content reads {" or ".join(NAMES)}, which only a scenario with '
                     f'`world` has (REALISM.md §2.1)')
            # likewise the weather's kind (§5.1): its slot only in a scenario with world.weather
            reads = any(names_in(x, (WX_NAME,)) for x in content)
            for sid, s in b.scenarios.items():
                need('weather' in s.get('world', {}) or not (reads or names_in(s.get('faults', []), (WX_NAME,))),
                     'bad_ref', f'scenarios/{sid}.json: the content reads {WX_NAME}, which only a scenario with '
                                f'`world.weather` has (REALISM.md §5.1)')
        c = b.counts
        c.update(areas=len(b.areas), codes=len(self.codes), equipment=len(self.equipment), pipes=len(b.pipes),
                 structures=len(b.structures), stairs=len(self.stairs), ladders=len(self.ladders),
                 signs=sum(len(a['signs']) for a in b.areas), values=len(m.values), ops=len(m.ops),
                 interlocks=len(m.interlocks), machines=len(m.machines), alarms=len(m.alarms), trips=len(m.trips),
                 bindings=len(m.bind), scenarios=len(b.scenarios),
                 procedures=sum(1 for x in b.procedures.values() if x['kind'] == 'procedure'),
                 tours=sum(1 for x in b.procedures.values() if x['kind'] == 'tour'),
                 sounds=len(b.sounds['sounds']), screens=len(b.screens['screens']) if b.screens else 0)
        if b.version == 2:
            c.update(isolations=len(m.isolations), works=len(m.works))
        if b.staff is not None:
            st = b.staff
            c.update(people=len(st.people), roles=len(st.roles), places=len(st.places), points=len(st.points),
                     ways=len(st.ways), tasks=len(st.tasks), reactions=len(st.reactions))

    # --- plant.json
    def check_plant(self, p):
        w = 'plant.json'
        keys(p, ('format', 'version', 'id', 'title', 'frequency_hz', 'kks', 'media', 'areas', 'ext', 'start'),
             ('clock',), w)
        self.b.version = fmt(p, 'plant', w, 2)
        if 'clock' in p:
            from ref.plant3d_staff import check_clock
            need(self.b.version == 2, 'unknown_key', f'{w}.clock: only in a version 2 plant (§16.1)')
            check_clock(p['clock'], f'{w}.clock')
        ident(p['id'], f'{w}.id')
        name_text(p['title'], f'{w}.title')
        need(p['frequency_hz'] in (50, 60) and not isinstance(p['frequency_hz'], bool), 'bad_value',
             f'{w}.frequency_hz: 50 or 60')
        k = p['kks']
        keys(k, ('units', 'systems', 'equipment', 'measurements', 'source'), (), f'{w}.kks')
        for t, pat in (('units', r'[0-9]'), ('systems', rf'{L}{{3}}'), ('equipment', rf'{L}{{2}}'),
                       ('measurements', rf'C{L}')):
            need(isinstance(k[t], dict), 'bad_type', f'{w}.kks.{t}')
            for code, meaning in k[t].items():
                need(re.fullmatch(pat, code) is not None, 'bad_kks', f'{w}.kks.{t}: {code!r} is not a key of this level')
                name_text(meaning, f'{w}.kks.{t}.{code}')
        for code in k['equipment']:
            need(not code.startswith('C'), 'bad_kks', f'{w}.kks.equipment: {code} is a measurement (C…) code')
        name_text(k['source'], f'{w}.kks.source', 400)
        need(isinstance(p['media'], dict) and p['media'], 'bad_type', f'{w}.media')
        for mid, m in p['media'].items():
            ident(mid, f'{w}.media')
            keys(m, ('group', 'band'), ('name',), f'{w}.media.{mid}')
            if 'name' in m:
                name_text(m['name'], f'{w}.media.{mid}.name', 40)
            need(m['group'] in GROUPS, 'bad_value', f'{w}.media.{mid}.group: one of {GROUPS}')
            need(isinstance(m['band'], str) and HEX.fullmatch(m['band']), 'bad_value', f'{w}.media.{mid}.band: #rrggbb')
        seen = set()
        for a in lst(p['areas'], f'{w}.areas', 1, 64):
            ident(a, f'{w}.areas')
            need(a not in seen, 'dup_id', f'{w}.areas: {a} twice')
            seen.add(a)
        for e in lst(p['ext'], f'{w}.ext', 0, 64):
            ident(e, f'{w}.ext')
        need(len(set(p['ext'])) == len(p['ext']), 'dup_id', f'{w}.ext')
        keys(p['start'], ('at', 'yaw'), (), f'{w}.start')
        xyz(p['start']['at'], f'{w}.start.at')
        num(p['start']['yaw'], f'{w}.start.yaw', 0, 360)
        self.b.plant = p

    def code(self, c, where, unique=True):
        """A plant code: valid grammar (§6), letters in the plant's tables, unique."""
        g = kks_parts(c)
        need(g is not None, 'bad_kks', f'{where}: {c!r} is not a KKS code of format 1 (§6 grammar)')
        unit, f0, sys_, fn, a12, an, a3 = g
        t = self.b.plant['kks']
        need(unit in t['units'], 'bad_kks', f'{where}: {c}: unit {unit} not in the plant\'s key')
        need(sys_ in t['systems'], 'bad_kks', f'{where}: {c}: system {sys_} not in the plant\'s key')
        if a12:
            table = t['measurements'] if a12.startswith('C') else t['equipment']
            need(a12 in table, 'bad_kks', f'{where}: {c}: {a12} not in the plant\'s key')
        if unique:
            need(c not in self.codes, 'dup_id', f'{where}: {c} is already used at {self.codes.get(c)}')
            self.codes[c] = where
        return c

    # --- sounds.json
    def check_sounds(self, s):
        w = 'sounds.json'
        keys(s, ('format', 'version', 'sounds'), (), w)
        fmt(s, 'sounds', w)
        seen = set()
        for i, x in enumerate(lst(s['sounds'], f'{w}.sounds', 0, 256)):
            wi = f'{w}: sound {x.get("id", i) if isinstance(x, dict) else i}'
            need(isinstance(x, dict) and x.get('kind') in ('loop', 'once', 'synth', 'music'), 'bad_kind', f'{wi}: kind')
            if x['kind'] == 'music':
                # the phone's music (REALISM.md §8.5): our own, synthesised at build time from fixed rules and its
                # seed (tools/plant3d/sounds), never a recording: no licence of anyone else's
                keys(x, ('id', 'kind', 'title', 'seed', 'made'), (), wi)
                name_text(x['title'], f'{wi}.title')
                need(type(x['seed']) is int and 0 <= x['seed'] < 2 ** 31, 'bad_number', f'{wi}.seed: a whole number '
                     'from 0 to 2^31 - 1')
                name_text(x['made'], f'{wi}.made', 300)
            elif x['kind'] == 'synth':
                keys(x, ('id', 'kind'), ('tones', 'noise', 'made'), wi)
                need('tones' in x or 'noise' in x, 'missing_key', f'{wi}: tones or noise')
                for t in lst(x.get('tones', []), wi, 0, 8):
                    keys(t, ('hz',), ('gain',), wi)
                    if is_num(t['hz']):
                        num(t['hz'], wi, 1, 20000)
                    else:
                        keys(t['hz'], ('of', 'table'), (), wi)
                        self.sound_refs.append((t['hz']['of'], wi))
                        check_table(t['hz']['table'], wi)
                    num(t.get('gain', 1), wi, 0, 1)
                if 'noise' in x:
                    keys(x['noise'], ('colour', 'band'), ('gain',), wi)
                    need(x['noise']['colour'] in ('white', 'pink', 'brown'), 'bad_value', f'{wi}: noise colour')
                    param_value({'type': 'pair'}, x['noise']['band'], f'{wi}.noise.band')
                    num(x['noise'].get('gain', 1), wi, 0, 1)
            else:
                keys(x, ('id', 'kind', 'file', 'licence', 'source', 'made'), ('uploader', 'date'), wi)
                need(x['licence'] == 'CC0-1.0', 'bad_value', f'{wi}: recorded clips are CC0-1.0 only (0054)')
                need(isinstance(x['source'], str) and re.fullmatch(r'https://\S+', x['source']), 'bad_link', wi)
                need(f'sounds/{x["file"]}' in self.files, 'bad_ref', f'{wi}: sounds/{x["file"]} is missing')
                text(x['made'], wi)
            ident(x['id'], wi)
            need(x['id'] not in seen, 'dup_id', wi)
            seen.add(x['id'])
        self.b.sounds = s

    # --- areas
    def check_area(self, a, aid, rel):
        # the version first: a version 2 key in an area a version 1 plant lists is a version error (§14)
        av = fmt(a, 'area', rel, self.b.version)
        keys(a, ('format', 'version', 'id', 'title', 'bounds', 'pack', 'equipment', 'pipes', 'structures', 'signs'),
             ('load',) if av == 2 else (), rel)
        if 'load' in a:
            # an interior (§18.5): a scene of its own, loaded near its building's doors; its shell is in the area
            # holding it, and it holds no equipment or pipes (nothing with a code to find while it is not loaded)
            need(a['load'] == 'inside', 'bad_value', f'{rel}.load: "inside"')
            need(not a['equipment'] and not a['pipes'], 'bad_kind', f'{rel}: an interior holds no equipment or pipes')
            # and only what the app shows unbaked in the instanced pieces' format (§18.6): the kit's site parts and
            # doors, none of the builder's own structures (a floor, a wall, a stair… would be a pipeline of its own)
            for s in a['structures'] if isinstance(a['structures'], list) else []:
                need(not isinstance(s, dict) or s.get('part') not in BUILDER_STRUCTURES, 'bad_kind',
                     f'{rel}: structure {s.get("id") if isinstance(s, dict) else s}: an interior holds the kit\'s site '
                     f'parts and doors only, not a {s.get("part") if isinstance(s, dict) else s}')
        need(a['id'] == aid, 'bad_id', f'{rel}: id must be {aid!r}')
        name_text(a['title'], f'{rel}.title')
        lst(a['bounds'], f'{rel}.bounds', 2, 2)
        for p in a['bounds']:
            xyz(p, f'{rel}.bounds', 2)
        (x0, y0), (x1, y1) = a['bounds']
        need(x0 < x1 and y0 < y1, 'bad_value', f'{rel}.bounds: [[x0, y0], [x1, y1]] with x0 < x1, y0 < y1')
        ident(a['pack'], f'{rel}.pack')
        bounds = a['bounds']
        for i, e in enumerate(capped(a['equipment'], f'{rel}.equipment', 'equipment')):
            self.check_equipment(e, aid, bounds, f'{rel}: equipment {e.get("kks", i) if isinstance(e, dict) else i}')
        for i, p in enumerate(capped(a['pipes'], f'{rel}.pipes', 'pipes')):
            self.check_pipe(p, aid, bounds, f'{rel}: pipe {p.get("kks", i) if isinstance(p, dict) else i}')
        for i, s in enumerate(capped(a['structures'], f'{rel}.structures', 'structures')):
            self.check_structure(s, aid, bounds, f'{rel}: structure {s.get("id", i) if isinstance(s, dict) else i}')
        for i, s in enumerate(lst(a['signs'], f'{rel}.signs', 0, 2000)):
            w = f'{rel}: sign {i}'
            keys(s, ('text', 'at', 'yaw'), ('size', 'symbol'), w)
            need(s.get('symbol', 'M003') in SIGN_SYMBOLS, 'bad_value', f'{w}: the symbol {s.get("symbol")!r} is none of {SIGN_SYMBOLS}')
            name_text(s['text'], w)
            xyz(s['at'], w)
            num(s['yaw'], w, 0, 360)
            num(s.get('size', 0.3), w, 0.05, 2)
            need(in_rect(s['at'], bounds), 'outside_area', f'{w}: {s["at"][:2]} is outside the area {bounds}')

    def check_equipment(self, e, aid, bounds, w, parent=None):
        keys(e, ('kks', 'name', 'part', 'at'), ('yaw', 'tilt', 'params', 'plate', 'parts'), w)
        self.code(e['kks'], w)
        name_text(e['name'], f'{w}.name')
        params = params_of(self.b.kit, e['part'], e.get('params'), w)
        part = self.b.kit['parts'][e['part']]
        need(not part.get('walkable'), 'bad_kind', f'{w}: {e["part"]} is a structure part (§5)')
        xyz(e['at'], f'{w}.at')
        yaw = num(e.get('yaw', 0), f'{w}.yaw', 0, 360)
        if 'tilt' in e:
            xyz(e['tilt'], f'{w}.tilt', 2)
        plate = e.get('plate', 'none')
        need(plate == 'none' or plate in part.get('plates', []), 'bad_ref',
             f'{w}.plate: {plate!r} is not a plate point of {e["part"]} ({part.get("plates", [])})')
        if parent is None:
            at, yaw_abs = list(e['at']), yaw
        else:
            off = rot(e['at'], parent['yaw'])
            at = [parent['at'][i] + off[i] for i in range(3)]
            yaw_abs = (parent['yaw'] + yaw) % 360
        need(in_rect(at, bounds), 'outside_area', f'{w}: at {[round(c, 2) for c in at[:2]]} is outside the area '
                                                     f'{bounds}')
        self.equipment[e['kks']] = {'kks': e['kks'], 'part': e['part'], 'params': params, 'at': at, 'yaw': yaw_abs,
                                    'tilt': e.get('tilt'), 'area': aid, 'name': e['name']}
        if 'parts' in e:
            need(parent is None, 'bad_kind', f'{w}.parts: one level only')
            for i, c in enumerate(lst(e['parts'], f'{w}.parts', 0, 64)):
                self.check_equipment(c, aid, bounds, f'{w}: part {c.get("kks", i) if isinstance(c, dict) else i}',
                                     parent=self.equipment[e['kks']])

    def check_pipe(self, p, aid, bounds, w):
        keys(p, ('kks', 'name', 'medium', 'dn', 'from', 'points', 'to'),
             ('od_mm', 'insulation_mm', 'buried', 'valves', 'parts', 'arrows', 'bend'), w)
        self.code(p['kks'], w)
        name_text(p['name'], f'{w}.name')
        need(p['medium'] in self.b.plant['media'], 'bad_ref', f'{w}.medium: {p["medium"]!r} is not in plant.json media')
        num(p['dn'], f'{w}.dn', 6, 4000, integer=True)
        if 'od_mm' in p:
            od = num(p['od_mm'], f'{w}.od_mm', p['dn'] * 0.9, p['dn'] * 1.5)
        else:
            table = dict((int(r[0]), r[1]) for r in self.b.kit['dn_od_mm'])
            need(p['dn'] in table, 'bad_value', f'{w}.dn: DN {p["dn"]} is not in the kit\'s DN table; give od_mm')
            od = table[p['dn']]
        num(p.get('insulation_mm', 0), f'{w}.insulation_mm', 0, 1000)
        num(p.get('arrows', 0), f'{w}.arrows', 0, 1000)
        bend = p.get('bend', '1.5d')
        need(bend in ('1.5d', '3d', '5d'), 'bad_value', f'{w}.bend: 1.5d, 3d or 5d')
        lst(p['points'], f'{w}.points')
        need(len(p['points']) + 2 <= MAX['points'], 'limit', f'{w}: over {MAX["points"]} route points')
        pts = [xyz(q, f'{w}.points') for q in p['points']]
        ends = []
        for side in ('from', 'to'):
            e = p[side]
            ws = f'{w}.{side}'
            need(isinstance(e, dict), 'bad_type', ws)
            if 'nozzle' in e:
                keys(e, ('kks', 'nozzle'), (), ws)
                ends.append(('nozzle', e, ws))
            elif 'pipe' in e:
                keys(e, ('pipe', 'at'), (), ws)
                xyz(e['at'], ws)
                ends.append(('pipe', e, ws))
            else:
                keys(e, ('at',), (), ws)
                xyz(e['at'], ws)
                need(e['at'][2] <= 0, 'bad_route', f'{ws}: a free pipe end lies at or below ground (z ≤ 0); above '
                                                   f'ground a pipe ends on a nozzle or on another pipe')
                ends.append(('free', e, ws))
        nseg = len(pts) + 1
        buried = p.get('buried', [])
        for r in lst(buried, f'{w}.buried', 0, 64):
            lst(r, f'{w}.buried', 2, 2)
            num(r[0], f'{w}.buried', 0, nseg - 1, integer=True)
            num(r[1], f'{w}.buried', r[0], nseg - 1, integer=True)
        entry = {'kks': p['kks'], 'area': aid, 'bounds': bounds, 'od': od, 'bend': float(bend[:-1]), 'points': pts,
                 'ends': ends, 'where': w}
        self.b.pipes[p['kks']] = entry
        for kind in ('valves', 'parts'):
            for i, v in enumerate(lst(p.get(kind, []), f'{w}.{kind}', 0, 64)):
                wv = f'{w}: {kind[:-1]} {v.get("kks", i) if isinstance(v, dict) else i}'
                keys(v, ('kks', 'part', 'at'), ('params', 'name', 'side', 'plate'), wv)
                self.code(v['kks'], wv)
                params = params_of(self.b.kit, v['part'], v.get('params'), wv)
                kp = self.b.kit['parts'][v['part']]
                need(kp.get('inline'), 'bad_kind', f'{wv}: {v["part"]} is not an inline part')
                num(v['at'], f'{wv}.at', 0, 1)
                if 'name' in v:
                    name_text(v['name'], wv)
                if kind == 'parts':
                    need(v.get('side') in ('top', 'bottom', 'left', 'right'), 'bad_value',
                         f'{wv}.side: top, bottom, left or right')
                else:
                    need('side' not in v, 'unknown_key', f'{wv}.side')
                plate = v.get('plate', 'none')
                need(plate == 'none' or plate in kp.get('plates', []), 'bad_ref', f'{wv}.plate')
                self.equipment[v['kks']] = {'kks': v['kks'], 'part': v['part'], 'params': params, 'at': None,
                                            'yaw': 0, 'area': aid, 'pipe': p['kks'], 'name': v.get('name', p['name'])}

    def check_routes(self):
        """Pipe ends on nozzles or other pipes, bends that fit, the from end inside its area (§4)."""
        for code, e in self.b.pipes.items():
            w = e['where']
            route, dirs = [], [None, None]
            for i, (kind, end, ws) in enumerate(e['ends']):
                if kind == 'nozzle':
                    need(end['kks'] in self.equipment and self.equipment[end['kks']]['at'] is not None, 'bad_ref',
                         f'{ws}: no equipment {end["kks"]!r} to end on')
                    pos, d = nozzle_at(self.b.kit, self.equipment[end['kks']], end['nozzle'], ws)
                    dirs[i] = d
                else:
                    pos = list(end['at'])
                    if kind == 'pipe':
                        self.junctions.append((code, end['pipe'], pos, ws))
                route.append(pos)
            full = [route[0]] + e['points'] + [route[1]]
            e['route'] = full
            need(in_rect(full[0], e['bounds']), 'outside_area', f'{w}: its from end {[round(c, 2) for c in full[0]]} '
                                                                f'is outside its area (pipes belong to their from end)')
            for i in range(len(full) - 1):
                need(math.dist(full[i], full[i + 1]) > 1e-6, 'bad_route', f'{w}: points {i} and {i + 1} coincide')
            # a pipe leaves and enters a nozzle along the nozzle's direction
            for i, d in enumerate(dirs):
                if d is None:
                    continue
                a, bpt = (full[0], full[1]) if i == 0 else (full[-1], full[-2])
                seg = [bpt[k] - a[k] for k in range(3)]
                ln = math.sqrt(sum(c * c for c in seg))
                need(sum(seg[k] * d[k] for k in range(3)) / ln > math.cos(math.radians(1)), 'bad_route',
                     f'{w}: the route {"leaves" if i == 0 else "enters"} nozzle '
                     f'{e["ends"][i][1]["nozzle"]!r} of {e["ends"][i][1]["kks"]} at an angle; it must run along '
                     f'the nozzle\'s direction {tuple(round(c, 3) for c in d)}')
            # bends: tangent length R·tan(θ/2) at every corner, R = factor × outside diameter
            r = e['bend'] * e['od'] / 1000
            tan = [0.0] * len(full)
            for i in range(1, len(full) - 1):
                u = [full[i][k] - full[i - 1][k] for k in range(3)]
                v = [full[i + 1][k] - full[i][k] for k in range(3)]
                c = sum(x * y for x, y in zip(u, v)) / (math.hypot(*u) * math.hypot(*v))
                theta = math.acos(max(-1.0, min(1.0, c)))
                need(theta < math.radians(179), 'bad_route', f'{w}: the route turns back on itself at point {i}')
                tan[i] = r * math.tan(theta / 2)
            for i in range(len(full) - 1):
                need_len = tan[i] + tan[i + 1]
                have = math.dist(full[i], full[i + 1])
                need(have + 1e-9 >= need_len, 'bad_route',
                     f'{w}: segment {i} is {have:.2f} m, its bends need {need_len:.2f} m (bend radius {r:.2f} m)')
        for code, other, pos, ws in self.junctions:
            need(other in self.b.pipes and other != code, 'bad_ref', f'{ws}: no other pipe {other!r} to join')
            ro = self.b.pipes[other]['route']
            d = min(seg_dist(pos, ro[i], ro[i + 1]) for i in range(len(ro) - 1))
            need(d <= 0.01, 'bad_route', f'{ws}: the junction point is {d:.2f} m off pipe {other}\'s route')

    # --- structures (§5)
    def check_structure(self, s, aid, bounds, w):
        keys(s, ('id', 'part'), ('at', 'yaw', 'params', 'kks'), w)
        ident(s['id'], f'{w}.id')
        need(s['id'] not in self.b.structures, 'dup_id', f'{w}: id {s["id"]} is already used')
        if 'kks' in s:
            self.code(s['kks'], w)
        need(isinstance(s['part'], str) and s['part'] in self.b.kit['parts'], 'bad_ref', f'{w}: no kit part {s["part"]!r}')
        kp = self.b.kit['parts'][s['part']]
        need(kp['group'] == 'structures', 'bad_kind', f'{w}: {s["part"]} is not a structure part')
        params = params_of(self.b.kit, s['part'], s.get('params'), w)
        num(s.get('yaw', 0), f'{w}.yaw', 0, 360)
        part = s['part']
        if part in ('stair', 'ladder'):
            need('at' not in s, 'unknown_key', f'{w}.at: a {part} is placed by foot and top')
            foot = params['foot']
            need(in_rect(foot, bounds), 'outside_area', f'{w}: foot {foot[:2]} is outside the area {bounds}')
            if part == 'stair':
                need(in_rect(params['top'], bounds), 'outside_area', f'{w}: top {params["top"][:2]} is outside the '
                                                                     f'area {bounds}')
                self.stairs.append((s['id'], params, w))
            else:
                self.ladders.append((s['id'], params, w))
        else:
            need('at' in s, 'missing_key', f'{w}.at')
            at = xyz(s['at'], f'{w}.at')
            yaw = s.get('yaw', 0)
            pts = [at]
            if 'outline' in params:
                poly = [rot([q[0], q[1], 0], yaw)[:2] for q in params['outline']]
                poly = [(at[0] + q[0], at[1] + q[1]) for q in poly]
                pts = poly
                if part in SURFACES:
                    holes = [[(at[0] + rq[0], at[1] + rq[1]) for rq in (rot([q[0], q[1], 0], yaw)[:2] for q in o)]
                             for o in params.get('openings', [])]
                    self.b.surfaces.append((part, at[2], poly, holes))
                elif part == 'pit':
                    self.b.surfaces.append(('pit', at[2], poly, []))
                    self.b.surfaces.append(('floor', at[2] - params['depth'], poly, []))
            # a route (a fence, a wall, a row of plants, a kerb) and partitions lie in the area too
            for q in params.get('route', []) if isinstance(params.get('route'), list) else []:
                r = rot([q[0], q[1], 0], yaw)
                pts.append((at[0] + r[0], at[1] + r[1]))
            for wall in params.get('walls', []) if part == 'room' else []:
                for end in ('a', 'b'):
                    r = rot([wall[end][0], wall[end][1], 0], yaw)
                    pts.append((at[0] + r[0], at[1] + r[1]))
            for q in pts:
                need(in_rect(q, bounds), 'outside_area', f'{w}: {[round(c, 2) for c in q[:2]]} is outside the area '
                                                         f'{bounds}')
        if part == 'building' and params.get('crane', 0):
            # an overhead crane (§5) runs in a rectangular metal-clad hall (its sides along the plant's axes once
            # turned), its rail 6 m up or more, the trolley's top (2.65 m over the rail) 5 cm under the roof steel: the
            # trusses' bottom (spans of 18 m and more, a sixteenth of the span, 1.2 to 3 m) or the rafters' (a fortieth,
            # 0.4 to 1 m), under the liner (3 cm) and the purlins (0.2 m), as apps/plant3d/builder/plant_builder.gd
            o = [rot([q[0], q[1], 0], s.get('yaw', 0))[:2] for q in params['outline']]
            rect = len(o) == 4 and all(abs(o[i][0] - o[(i + 1) % 4][0]) < 1e-6 or abs(o[i][1] - o[(i + 1) % 4][1]) < 1e-6
                                       for i in range(4))
            span = min(max(q[0] for q in o) - min(q[0] for q in o), max(q[1] for q in o) - min(q[1] for q in o))
            steel = min(max(span / 16, 1.2), 3.0) if span >= 18 else min(max(span / 40, 0.4), 1.0)
            need(params['cladding'] == 'metal' and rect and params['crane'] >= 6 and
                 params['crane'] + 0.15 + 1.6 + 0.9 <= params['height'] - 0.03 - 0.2 - steel - 0.05,
                 'bad_value', f'{w}.params.crane: a rectangular metal-clad hall, the rail 6 m up or more, the trolley '
                              f'clear of the roof steel')
        self.b.structures[s['id']] = {'id': s['id'], 'part': part, 'params': params, 'area': aid}

    def walkable(self, p):
        """Is there a walkable surface at point p (within TOL)? The ground (z = 0) is, except over a pit."""
        for kind, z, poly, holes in self.b.surfaces:
            if kind != 'pit' and abs(p[2] - z) <= TOL and in_poly(p, poly, TOL) and \
                    not any(in_poly(p, h) for h in holes):
                return True
        if abs(p[2]) <= TOL:
            return not any(k == 'pit' and in_poly(p, poly) for k, z, poly, h in self.b.surfaces)
        return False

    def check_access(self):
        """Stairs and ladders (§5): their ends meet walkable surfaces; stair flights fit the step rules."""
        for sid, prm, w in self.stairs:
            foot, top = prm['foot'], prm['top']
            h = top[2] - foot[2]
            need(h > 0, 'bad_stair', f'{w}: the top must be above the foot')
            need(self.walkable(foot), 'not_walkable', f'{w}: the foot {foot} meets no walkable surface')
            need(self.walkable(top), 'not_walkable', f'{w}: the top {top} meets no walkable surface')
            dx, dy = abs(top[0] - foot[0]), abs(top[1] - foot[1])
            width = prm['width']
            flights = math.ceil(h / STAIR['flight'] - 1e-9)
            ok, tried = False, []
            for n in range(math.ceil(h / STAIR['rise'][1] - 1e-9), math.floor(h / STAIR['rise'][0] + 1e-9) + 1):
                rise = h / n
                per = math.ceil(n / flights - 1e-9)
                if prm['layout'] == 'straight':
                    run = math.hypot(dx, dy)
                    treads = n - flights
                    going = (run - (flights - 1) * width) / treads if treads else 1.0
                else:
                    if min(dx, dy) < 2 * width - 1e-9:
                        break
                    going = (max(dx, dy) - 2 * width) / (per - 1) if per > 1 else 1.0
                g2 = going + 2 * rise
                tried.append((n, round(rise, 3), round(going, 3)))
                if going >= STAIR['going'] - 1e-9 and STAIR['step_rule'][0] - 1e-9 <= g2 <= STAIR['step_rule'][1] + 1e-9:
                    ok = True
                    break
            need(ok, 'bad_stair',
                 f'{w}: no step count fits a rise of {h:.2f} m in {dx:.2f} × {dy:.2f} m ({prm["layout"]}, width '
                 f'{width} m): rise 0.15–0.20 m, going ≥ 0.25 m, going + 2 × rise 0.60–0.66 m, flights ≤ 3.6 m '
                 f'(EN ISO 14122-3); tried (steps, rise, going) {tried[:4]}')
        for sid, prm, w in self.ladders:
            foot = prm['foot']
            need(prm['top'] > foot[2] + 0.5, 'bad_stair', f'{w}: the top must be above the foot')
            need(self.walkable(foot), 'not_walkable', f'{w}: the foot {foot} meets no walkable surface')
            r = math.radians(prm['facing'])
            exit_ = (foot[0] + 0.4 * math.sin(r), foot[1] + 0.4 * math.cos(r), prm['top'])
            need(self.walkable(exit_), 'not_walkable',
                 f'{w}: stepping off the top at {[round(c, 2) for c in exit_]} meets no walkable surface')


# ---------------------------------------------------------------- the behaviour model (§7)

STATELESS = ('const', 'state', 'of', 'sum', 'product', 'min', 'max', 'diff', 'select', 'cmp', 'and', 'or', 'not')
STATEFUL = ('lag', 'ramp', 'integrate', 'latch', 'delay', 'timer', 'wrap', 'hold', 'draw', 'wear', 'count', 'sample')
FORMAT2_NODES = ('hold', 'draw', 'wear', 'count', 'sample')     # §15.4; REALISM.md §2.2 and J0 (milestone AG1),
# §2.19's sample (milestone AG3)
NODE = {
    'const': (('const',), ()), 'state': (('state',), ()), 'of': (('of', 'table'), ('step',)),
    'sum': (('sum',), ()), 'product': (('product',), ()), 'min': (('min',), ()), 'max': (('max',), ()),
    'diff': (('diff',), ()), 'select': (('select', 'cases'), ()), 'cmp': (('cmp',), ()),
    'and': (('and',), ()), 'or': (('or',), ()), 'not': (('not',), ()),
    'lag': (('lag', 'tau'), ('tau_down', 'init')), 'ramp': (('ramp', 'rate'), ('rate_down', 'init')),
    'integrate': (('integrate', 'gain', 'min', 'max'), ('init',)), 'latch': (('latch', 'reset'), ('init',)),
    'delay': (('delay', 'on'), ('off', 'init')), 'timer': (('timer',), ()), 'wrap': (('wrap', 'period'), ('init',)),
    'hold': (('hold', 'when'), ('init',)),         # format 2 (§15.4)
    # format 2, the realism programme's wear engine (REALISM.md §2.2, J0; milestone AG1)
    'draw': (('draw',), ('init',)), 'wear': (('wear', 'max'), ('reset', 'init')),
    'count': (('count',), ('by', 'reset', 'init')),
    # format 2, condition monitoring's lab (REALISM.md §2.19; milestone AG3)
    'sample': (('sample', 'spread', 'hours'), ('init',)),
}
CMP = ('>=', '>', '<=', '<')


def v1_hold(n, where):
    """A format 2 node's key where format 1 is read (§15.4's `hold`; REALISM.md §2.2's `draw` and `wear`, J0's
    `count`): refused with format 1's code, which had none of them: beside another node kind it is that kind's unknown
    key, alone it is no node kind."""
    if isinstance(n, dict) and any(k in n for k in FORMAT2_NODES):
        other = any(k in n for k in STATEFUL + STATELESS if k not in FORMAT2_NODES)
        what = 'the hold node is format 2 (a version 2 model file, §15.4)' if 'hold' in n else \
            'the sample node is format 2 (a version 2 model file, REALISM.md §2.19)' if 'sample' in n else \
            'the draw, wear and count nodes are format 2 (a version 2 model file, REALISM.md §2.2)'
        need(False, 'unknown_key' if other else 'bad_kind', f'{where}: {what}')


def node_kind(n, where):
    need(isinstance(n, dict), 'bad_type', where)
    st = [k for k in STATEFUL if k in n]
    if len(st) == 1:
        return st[0]
    found = [k for k in STATELESS if k in n]
    need(len(found) == 1 and not st, 'bad_kind', f'{where}: exactly one node kind')
    return found[0]


def node_refs(n, kind):
    """The refs a node reads, in order."""
    if kind in ('const', 'state'):
        return []
    if kind in ('sum', 'product', 'min', 'max', 'and', 'or', 'diff'):
        return list(n[kind])
    if kind == 'select':
        return [n['select']] + list(n['cases'])
    if kind == 'cmp':
        return [n['cmp'][0], n['cmp'][2]]
    if kind == 'latch':
        return [n['latch'], n['reset']]
    if kind == 'hold':
        return [n['hold'], n['when']]
    if kind == 'draw':
        return []
    if kind in ('wear', 'count'):
        return [n[kind]] + [n[k] for k in ('by', 'reset') if k in n]
    return [n[kind]]


class Model:
    """The joined model of all areas, checked (§7)."""

    def __init__(self, b, plant):
        self.b, self.p = b, plant
        self.values = []            # [(name, node, kind)]
        self.index = {}             # name -> position in values
        self.ext = list(b.plant['ext'])
        self.ops, self.interlocks, self.machines, self.alarms, self.trips, self.bind = [], [], [], [], [], []
        self.op_keys = {}
        self.pending = []           # (ref, where) read by conditions: resolved in finish()
        self.pending_set = []
        self.states = set()
        self.machine_targets, self.machine_cmds, self.trip_refs = [], [], []
        self.isolations, self.works = [], []     # format 2 (§15)
        self.lifts = []                          # format 2's lifts (§20.1), joined in area order
        self.area_of = {}                        # ('alarm' or 'trip', id) -> its model file's area (§17.12)
        self.iso_codes, self.work_isos = [], []  # (code, where), (isolation id, where): resolved in finish()
        self.renews = []                         # (wear value, where) of works' `renews`: resolved in finish()
        self.hands, self.meters = [], []         # REALISM.md §2.4, §2.5 (milestone HW1)
        self.hand_keys, self.meter_ix = {}, {}   # (code, action) -> hand action; meter id -> meter
        self.version = 1                         # of the model file being added
        self.has_wo = 'workorders.json' in getattr(plant, 'files', ())     # work orders (REALISM.md §2.20)
        if 'stores.json' in getattr(plant, 'files', ()):
            # the stores (REALISM.md §2.23): checked first, so that their parts' values are known to every node
            from ref import plant3d_stores as SR
            b.stores = SR.check(parse(plant.files, 'stores.json'), b)

    def kept(self):
        """The values the engine keeps for permits and isolations (§15.1, §15.3) and each lift's load (§20.1), in slot
        order."""
        return [x['id'] + s for x in self.isolations for s in ('_locked', '_complete')] + \
            [w['id'] + '_permit' for w in self.works] + [x['id'] + '_load' for x in self.lifts] + \
            ([w['id'] + '_wo' for w in self.works] if self.has_wo else []) + \
            self.stores_kept()      # (work orders, REALISM.md §2.20; then the stores' values, §2.23)

    def stores_kept(self):
        from ref import plant3d_stores as SR
        return SR.kept(getattr(self.b, 'stores', None))

    def known(self):
        """Names any condition may read: values, ext, machine states, trip latches, and the permits' and isolations'
        values (format 2)."""
        return set(self.index) | set(self.ext) | {m['id'] + '_state' for m in self.machines} | \
            {t['id'] + '_latched' for t in self.trips} | set(self.kept()) | set(self.world_names())

    def world_names(self):
        """The clock values (REALISM.md §2.1) and the weather's kind (§5.1): readable in a version 2 plant, kept only in
        a scenario with `world` (with `world.weather`)."""
        if self.b.version != 2:
            return ()
        from ref.plant3d_world import NAMES, WX_NAME
        return NAMES + (WX_NAME,)

    def add(self, d, aid, rel):
        v2 = ('isolations', 'works', 'lifts', 'hands', 'meters')
        keys(d, ('format', 'version', 'area'), ('values', 'ops', 'interlocks', 'machines', 'alarms', 'trips', 'bind')
             + v2, rel)                  # first, so a format 1 file keeps format 1's error codes
        self.version = fmt(d, 'model', rel, self.b.version)
        for k in v2:
            need(self.version == 2 or k not in d, 'unknown_key', f'{rel}.{k}: only in a version 2 model file')
        need(d['area'] == aid, 'bad_id', f'{rel}: area must be {aid!r}')
        self.rel = rel
        for i, pair in enumerate(capped(d.get('values', []), f'{rel}.values', 'values')):
            lst(pair, f'{rel}.values[{i}]', 2, 2)
            name = ident(pair[0], f'{rel}.values[{i}]')
            w = f'{rel}: value {name}'
            need(name not in self.known(), 'dup_id', f'{w}: name already used (a value, an ext value, a machine\'s '
                 f'state or a trip\'s latch, §7.1)')
            kind = self.check_node(pair[1], w)
            self.index[name] = len(self.values)
            self.values.append((name, pair[1], kind))
            if kind == 'state':
                self.states.add(name)
        need(len(self.values) <= MAX['values'], 'limit', f'{rel}: the joined model has over {MAX["values"]} values')
        need(len(self.machines) + len(d.get('machines', [])) <= MAX['machines'], 'limit', f'{rel}: over '
             f'{MAX["machines"]} machines')
        for i, m in enumerate(capped(d.get('machines', []), f'{rel}.machines', 'machines')):
            self.check_machine(m, f'{rel}: machine {m.get("id", i) if isinstance(m, dict) else i}')
        for i, t in enumerate(lst(d.get('trips', []), f'{rel}.trips', 0, 500)):
            self.check_trip(t, f'{rel}: trip {t.get("id", i) if isinstance(t, dict) else i}')
            self.area_of[('trip', t['id'])] = aid
        for i, o in enumerate(lst(d.get('ops', []), f'{rel}.ops', 0, 4000)):
            self.check_op(o, f'{rel}: op {i} ({o.get("kks", "?")} {o.get("do", "?")})' if isinstance(o, dict) else rel)
        for i, x in enumerate(lst(d.get('interlocks', []), f'{rel}.interlocks', 0, 1000)):
            w = f'{rel}: interlock {x.get("id", i) if isinstance(x, dict) else i}'
            keys(x, ('id', 'when', 'do'), ('kks', 'text'), w)
            ident(x['id'], w)
            need(x['id'] not in {y['id'] for y in self.interlocks}, 'dup_id', w)
            if 'kks' in x:
                self.kks_ref(x['kks'], w)
            if 'text' in x:
                name_text(x['text'], w, 200)
            self.cond(x['when'], f'{w}.when')
            self.actions(x['do'], f'{w}.do')
            self.interlocks.append(x)
        for i, a in enumerate(capped(d.get('alarms', []), f'{rel}.alarms', 'alarms')):
            self.check_alarm(a, f'{rel}: alarm {a.get("id", i) if isinstance(a, dict) else i}')
            self.area_of[('alarm', a['id'])] = aid
        need(len(self.alarms) <= MAX['alarms'], 'limit', f'{rel}: the joined model has over {MAX["alarms"]} alarms')
        for i, x in enumerate(lst(d.get('bind', []), f'{rel}.bind', 0, 8000)):
            self.check_bind(x, f'{rel}: binding {i}')
        for i, x in enumerate(lst(d.get('isolations', []), f'{rel}.isolations')):
            self.check_isolation(x, f'{rel}: isolation {x.get("id", i) if isinstance(x, dict) else i}')
        need(len(self.isolations) <= MAX['isolations'], 'limit', f'{rel}: the joined model has over '
             f'{MAX["isolations"]} isolations')
        for i, x in enumerate(lst(d.get('works', []), f'{rel}.works')):
            self.check_work(x, f'{rel}: work {x.get("id", i) if isinstance(x, dict) else i}')
        top = 512 if self.has_wo else MAX['works']      # (512 with work orders, REALISM.md §2.20)
        need(len(self.works) <= top, 'limit', f'{rel}: the joined model has over {top} works')
        need(len(self.lifts) + len(lst(d.get('lifts', []), f'{rel}.lifts')) <= MAX['lifts'], 'limit',
             f'{rel}: the joined model has over {MAX["lifts"]} lifts')
        for i, x in enumerate(d.get('lifts', [])):
            self.check_lift(x, f'{rel}: lift {x.get("id", i) if isinstance(x, dict) else i}')
        if 'hands' in d or 'meters' in d:
            from ref import plant3d_hands as H      # REALISM.md §2.4, §2.5 (milestone HW1)
            for i, x in enumerate(lst(d.get('hands', []), f'{rel}.hands')):
                H.check_hand(self, x, f'{rel}: hand action {i}')
            need(len(self.hands) <= H.LIMITS['hands'], 'limit', f'{rel}: over {H.LIMITS["hands"]} hand actions')
            for i, x in enumerate(lst(d.get('meters', []), f'{rel}.meters')):
                H.check_meter(self, x, f'{rel}: meter {i}')
            need(len(self.meters) <= H.LIMITS['meters'], 'limit', f'{rel}: over {H.LIMITS["meters"]} meters')

    def check_lift(self, x, w):
        """§20.1: the handles of a lift that is model content (its values and ops are checked in finish())."""
        keys(x, ('id', 'kks', 'rated_kg', 'person_kg', 'ready', 'idle', 'z', 'panel', 'target', 'landings'), (), w)
        need(isinstance(x['id'], str) and ID_RE.fullmatch(x['id']) and len(x['id']) <= 26, 'bad_id',
             f'{w}: id of at most 26 characters')
        need(x['id'] not in {y['id'] for y in self.lifts}, 'dup_id', w)
        self.p.code(x['kks'], f'{w}.kks', unique=False)
        num(x['person_kg'], f'{w}.person_kg', 0, 1e4)
        need(x['person_kg'] > 0, 'bad_number', f'{w}.person_kg: above 0')
        num(x['rated_kg'], f'{w}.rated_kg', x['person_kg'], 1e6)
        for k in ('ready', 'idle', 'z'):
            self.cond(x[k], f'{w}.{k}')
        self.kks_ref(x['panel'], f'{w}.panel')
        need(isinstance(x['target'], str), 'bad_ref', f'{w}.target: a state value')
        self.pending_set.append((x['target'], f'{w}.target'))
        lst(x['landings'], f'{w}.landings', 2, 8)
        for i, ld in enumerate(x['landings']):
            wl = f'{w}.landings[{i}]'
            keys(ld, ('z', 'at', 'open', 'shut', 'call', 'gate'), (), wl)
            num(ld['z'], f'{wl}.z', -1e4, 1e4)
            need(i == 0 or ld['z'] > x['landings'][i - 1]['z'], 'bad_number', f'{wl}.z: above the landing below')
            for k in ('at', 'open', 'shut'):
                self.cond(ld[k], f'{wl}.{k}')
            self.kks_ref(ld['call'], f'{wl}.call')
            self.kks_ref(ld['gate'], f'{wl}.gate')
        # the panel, the calls and the gates are each a code of their own, of this lift alone
        codes = [x['panel']] + [ld[k] for ld in x['landings'] for k in ('call', 'gate')]
        taken = {c for y in self.lifts for c in [y['panel']] + [ld[k] for ld in y['landings'] for k in ('call', 'gate')]}
        for i, c in enumerate(codes):
            need(c not in codes[:i] and c not in taken, 'dup_id', f'{w}: {c} is two of the lifts\' controls')
        self.lifts.append(x)

    def check_isolation(self, x, w):
        """§15.1: the points made safe and locked for a work."""
        keys(x, ('id', 'text', 'points'), (), w)
        need(isinstance(x['id'], str) and ID_RE.fullmatch(x['id']) and len(x['id']) <= 22, 'bad_id',
             f'{w}: id of at most 22 characters')
        need(x['id'] not in {y['id'] for y in self.isolations}, 'dup_id', w)
        name_text(x['text'], f'{w}.text', 200)
        lst(x['points'], f'{w}.points', 1)
        need(len(x['points']) <= MAX['iso_points'], 'limit', f'{w}: over {MAX["iso_points"]} points')
        seen = set()
        for i, pt in enumerate(x['points']):
            wp = f'{w}.points[{i}]'
            keys(pt, ('kks', 'kind', 'how'), ('safe',), wp)
            self.kks_ref(pt['kks'], wp)
            need(pt['kks'] not in seen, 'dup_id', f'{wp}: {pt["kks"]} twice in one isolation')
            seen.add(pt['kks'])
            need(pt['kind'] in ISO_KINDS, 'bad_value', f'{wp}.kind: one of {ISO_KINDS}')
            name_text(pt['how'], f'{wp}.how', 200)
            if 'safe' in pt:
                self.cond(pt['safe'], f'{wp}.safe')
            self.iso_codes.append((pt['kks'], wp))
        self.isolations.append(x)

    def check_work(self, x, w):
        """§15.2: a job on equipment that needs a permit."""
        keys(x, ('id', 'kks', 'title', 'discipline', 'permit'), ('isolation', 'repairs', 'set', 'task', 'renews', 'cures',
                                                              'jsa', 'finds', 'codes', 'hours') + WORK_TASKS, w)
        need(isinstance(x['id'], str) and ID_RE.fullmatch(x['id']) and len(x['id']) <= 22, 'bad_id',
             f'{w}: id of at most 22 characters')
        need(x['id'] not in {y['id'] for y in self.works}, 'dup_id', w)
        self.kks_ref(x['kks'], w)
        name_text(x['title'], f'{w}.title', 120)
        need(x['discipline'] in DISCIPLINES, 'bad_value', f'{w}.discipline: one of {DISCIPLINES}')
        need(x['permit'] in PERMIT_KINDS, 'bad_value', f'{w}.permit: one of {PERMIT_KINDS}')
        if 'isolation' in x:
            self.work_isos.append((ident(x['isolation'], f'{w}.isolation'), f'{w}.isolation'))
        if 'repairs' in x:
            ident(x['repairs'], f'{w}.repairs')
            need('isolation' in x, 'missing_key', f'{w}.isolation: a work that repairs equipment isolates it '
                                                  f'(PLANT3D §15.2)')
            # one work per fault, or with hidden causes one per fault and cause (REALISM.md §2.6)
            for y in self.works:
                need(y.get('repairs') != x['repairs'] or 'cures' in x and 'cures' in y and
                     isinstance(x['cures'], list) and not set(map(str, x['cures'])) & set(y['cures']), 'dup_id',
                     f'{w}.repairs: another work already repairs {x["repairs"]} (one work per fault, or per fault '
                     f'and cause)')
        if 'cures' in x:
            from ref import plant3d_hands as H
            H.check_cures(self, x, w)
        if 'set' in x:
            need(isinstance(x['set'], dict), 'bad_type', f'{w}.set: an object of state names and numbers')
            for k, v in x['set'].items():
                self.pending_set.append((k, f'{w}.set'))
                num(v, f'{w}.set.{k}')
        if 'renews' in x:
            # REALISM.md §2.2: the wear values its done sets to 0 (a renewal repairs: it isolates, as `repairs` does)
            for i, name in enumerate(lst(x['renews'], f'{w}.renews', 1, 32)):
                ident(name, f'{w}.renews[{i}]')
                need(name not in x['renews'][:i], 'dup_id', f'{w}.renews: {name} twice')
                self.renews.append((name, f'{w}.renews[{i}]'))
            need('isolation' in x, 'missing_key', f'{w}.isolation: a work that renews equipment isolates it '
                                                  f'(PLANT3D §15.2, REALISM.md §2.2)')
        for k in ('task',) + WORK_TASKS:    # tasks of staff.json once the plant has one (§16, S1; §16.7, AG2)
            if k in x:
                ident(x[k], f'{w}.{k}')
        from ref import plant3d_wo as WO    # work orders' keys (REALISM.md §2.20)
        WO.check_work_keys(x, w)
        self.works.append(x)

    def kks_ref(self, c, where):
        need(isinstance(c, str) and c in self.p.codes, 'bad_ref', f'{where}: no equipment {c!r} in the plant')

    def ref(self, r, where, stateless):
        """A ref: a number, or a value name (earlier only for stateless nodes, §7.1)."""
        if is_num(r):
            return
        need(isinstance(r, str) and ID_RE.fullmatch(r), 'bad_ref', f'{where}: {r!r} is not a number or value name')
        if stateless:
            ok = r in self.index or r in self.ext
            if not ok:
                self.pending.append((r, where, True))
        else:
            self.pending.append((r, where, False))

    def cond(self, r, where):
        need(isinstance(r, str), 'bad_ref', f'{where}: a value name')
        self.pending.append((r, where, False))

    def check_node(self, n, w):
        if self.version == 1:
            v1_hold(n, w)
        kind = node_kind(n, w)
        req, opt = NODE[kind]
        keys(n, req, opt + ('unit', 'kks'), w)
        if 'unit' in n:
            name_text(n['unit'], f'{w}.unit', 16)
        if 'kks' in n:
            self.kks_ref(n['kks'], f'{w}.kks')
        stateless = kind in STATELESS
        if kind in ('const', 'state'):
            num(n[kind], w)
        elif kind == 'of':
            check_table(n['table'], f'{w}.table')
            if 'step' in n:
                flag(n['step'], w)
        elif kind in ('sum', 'product', 'min', 'max', 'and', 'or'):
            lst(n[kind], w, 1, 64)
        elif kind == 'diff':
            lst(n[kind], w, 2, 2)
        elif kind == 'select':
            lst(n['cases'], w, 1, 64)
        elif kind == 'cmp':
            lst(n['cmp'], w, 3, 3)
            need(n['cmp'][1] in CMP, 'bad_value', f'{w}: comparison is one of {CMP}')
        elif kind == 'lag':
            time(n['tau'], f'{w}.tau', positive=True)
            if 'tau_down' in n:
                time(n['tau_down'], f'{w}.tau_down', positive=True)
        elif kind == 'ramp':
            num(n['rate'], w, 0)
            need(n['rate'] > 0, 'bad_number', f'{w}.rate > 0')
            if 'rate_down' in n:
                num(n['rate_down'], w, 0)
                need(n['rate_down'] > 0, 'bad_number', f'{w}.rate_down > 0')
        elif kind == 'integrate':
            num(n['gain'], w)
            num(n['min'], w)
            num(n['max'], w, n['min'])
        elif kind == 'delay':
            time(n['on'], f'{w}.on')
            time(n.get('off', 0), f'{w}.off')
        elif kind == 'wrap':
            num(n['period'], w, 0)
            need(n['period'] > 0, 'bad_number', f'{w}.period > 0')
        elif kind == 'draw':
            # REALISM.md §2.2: an inverse distribution over u in [0, 1), read at step 0 from the value's own stream
            check_table(n['draw'], f'{w}.draw')
        elif kind == 'wear':
            # REALISM.md §2.2: a clock-rate accumulator (rate per clock second × 0.1 × day_scale a step), up to max
            num(n['max'], f'{w}.max', 0)
            need(self.b.plant.get('clock') is not None, 'bad_ref', f'{w}: a wear node counts clock time; the plant '
                                                                   f'has no clock (REALISM.md §2.2)')
        elif kind == 'sample':
            # REALISM.md §2.19: a lab's result of a sample a hand action takes, after `hours` clock hours, with the
            # spread an inverse distribution over u in [0, 1) drawn from the node's own lab stream
            check_table(n['spread'], f'{w}.spread')
            num(n['hours'], f'{w}.hours', 0, 8760)
            need(n['hours'] > 0, 'bad_number', f'{w}.hours: above 0')
            need(self.b.plant.get('clock') is not None, 'bad_ref', f'{w}: a sample node waits for clock hours; the '
                                                                   f'plant has no clock (REALISM.md §2.19)')
        if 'init' in n:
            num(n['init'], f'{w}.init')
            if kind in ('latch', 'delay'):
                need(n['init'] in (0, 1), 'bad_value', f'{w}.init: 0 or 1')
            if kind == 'integrate':
                need(n['min'] <= n['init'] <= n['max'], 'bad_value', f'{w}.init within min and max')
            if kind == 'wrap':
                need(0 <= n['init'] < n['period'], 'bad_value', f'{w}.init within [0, period)')
            if kind == 'wear':
                need(0 <= n['init'] <= n['max'], 'bad_value', f'{w}.init within 0 and max')
        if kind == 'hold':
            # §15.4: the input as this step computed it (an earlier value), `when` as the previous step left it
            self.ref(n['hold'], w, True)
            self.ref(n['when'], w, False)
            return kind
        for r in node_refs(n, kind):
            self.ref(r, w, stateless)
        return kind

    def sets(self, s, where):
        need(isinstance(s, dict) and s, 'bad_type', f'{where}: an object of state names and numbers')
        for k, v in s.items():
            self.pending_set.append((k, where))
            num(v, f'{where}.{k}')

    def actions(self, acts, where):
        for i, a in enumerate(lst(acts, where, 1, 32)):
            w = f'{where}[{i}]'
            need(isinstance(a, dict), 'bad_type', w)
            if 'machine' in a:
                keys(a, ('machine', 'to'), (), w)
                self.machine_targets.append((a['machine'], a['to'], w))
            else:
                keys(a, ('set',), (), w)
                self.sets(a['set'], w)

    def check_machine(self, m, w):
        keys(m, ('id', 'kks', 'init', 'commands', 'states'), (), w)
        need(isinstance(m['id'], str) and ID_RE.fullmatch(m['id']) and len(m['id']) <= 26, 'bad_id',
             f'{w}: id of at most 26 characters')
        need(m['id'] not in {x['id'] for x in self.machines}, 'dup_id', w)
        need(m['id'] + '_state' not in self.index and m['id'] + '_state' not in self.ext, 'dup_id', f'{w}: a value or ext value is named {m["id"]}_state')
        self.kks_ref(m['kks'], w)
        ids = []
        for i, s in enumerate(lst(m['states'], f'{w}.states', 1, 64)):
            ws = f'{w}: state {s.get("id", i) if isinstance(s, dict) else i}'
            keys(s, ('id',), ('set', 'next', 'watch', 'say'), ws)
            ident(s['id'], ws)
            need(s['id'] not in ids, 'dup_id', ws)
            ids.append(s['id'])
            if 'set' in s:
                self.sets(s['set'], ws)
            for nx in lst(s.get('next', []), f'{ws}.next', 0, 16):
                lst(nx, f'{ws}.next', 2, 2)
                self.cond(nx[0], f'{ws}.next')
            flag(s.get('watch', True), ws)
            if 'say' in s:
                name_text(s['say'], ws, 200)
        for s in m['states']:
            for nx in s.get('next', []):
                need(nx[1] in ids, 'bad_ref', f'{w}: next state {nx[1]!r} is not a state')
        need(m['init'] in ids, 'bad_ref', f'{w}.init: {m["init"]!r} is not a state')
        need(isinstance(m['commands'], dict), 'bad_type', f'{w}.commands')
        for c, spec in m['commands'].items():
            wc = f'{w}.commands.{c}'
            ident(c, wc)
            keys(spec, ('from', 'to'), (), wc)
            need(spec['to'] in ids, 'bad_ref', f'{wc}.to: not a state')
            if spec['from'] != '*':
                for f in lst(spec['from'], f'{wc}.from', 1):
                    need(f in ids, 'bad_ref', f'{wc}.from: {f!r} is not a state')
        m['_ids'] = ids
        self.machines.append(m)

    def check_trip(self, t, w):
        keys(t, ('id', 'kks', 'text', 'when', 'do'), ('isa', 'delay', 'first_out'), w)
        need(isinstance(t['id'], str) and ID_RE.fullmatch(t['id']) and len(t['id']) <= 24, 'bad_id',
             f'{w}: id of at most 24 characters')
        need(t['id'] not in {x['id'] for x in self.trips}, 'dup_id', w)
        need(t['id'] + '_latched' not in self.index and t['id'] + '_latched' not in self.ext, 'dup_id', f'{w}: a value or ext value is named {t["id"]}_latched')
        self.kks_ref(t['kks'], w)
        name_text(t['text'], w, 120)
        if 'isa' in t:
            need(isinstance(t['isa'], str) and re.fullmatch(r'[A-Z]{1,6}', t['isa']), 'bad_value', f'{w}.isa')
        self.cond(t['when'], f'{w}.when')
        time(t.get('delay', 0), f'{w}.delay')
        self.actions(t['do'], f'{w}.do')
        if 'first_out' in t:
            ident(t['first_out'], f'{w}.first_out')
        self.trips.append(t)

    def check_op(self, o, w):
        keys(o, ('kks', 'do', 'where'), ('set', 'needs', 'machine', 'input', 'range', 'trip', 'hart'), w)
        self.kks_ref(o['kks'], w)
        do = o['do']
        if 'machine' in o:
            self.machine_cmds.append((o['machine'], do, w))
            need('input' not in o and 'trip' not in o, 'unknown_key', f'{w}: a machine command takes no input or trip')
        else:
            need(do in OP_DO, 'bad_value', f'{w}.do: one of {OP_DO}, or a machine command with "machine"')
            if do == 'set':
                need('input' in o and 'range' in o, 'missing_key', f'{w}: a set op names its input state and range')
                self.pending_set.append((o['input'], f'{w}.input'))
                param_value({'type': 'pair'}, o['range'], f'{w}.range')
            else:
                need('input' not in o and 'range' not in o, 'unknown_key', f'{w}: input/range only on set ops')
            if do == 'reset':
                need('trip' in o, 'missing_key', f'{w}.trip')
                self.trip_refs.append((o['trip'], w))
            else:
                need('trip' not in o, 'unknown_key', f'{w}.trip')
            if do not in ('set', 'reset'):
                need('set' in o, 'missing_key', f'{w}.set')
        if 'set' in o:
            self.sets(o['set'], f'{w}.set')
        for i, nd in enumerate(lst(o.get('needs', []), f'{w}.needs', 0, 16)):
            lst(nd, f'{w}.needs[{i}]', 2, 2)
            self.cond(nd[0], f'{w}.needs[{i}]')
            name_text(nd[1], f'{w}.needs[{i}]', 200)
        hart = self.version == 2 and isinstance(o['where'], list) and 'hart' in o['where']   # REALISM.md §2.5
        for x in lst(o['where'], f'{w}.where', 1, 3 if hart else 2):
            need(x in ('local', 'screen') or hart and x == 'hart', 'bad_value', f'{w}.where: local or screen')
        need(len(set(o['where'])) == len(o['where']), 'dup_id', f'{w}.where')
        need(hart == ('hart' in o), 'missing_key' if hart else 'unknown_key',
             f'{w}.hart: an op made through a HART communicator names the state that says one is connected')
        if hart:
            ident(o['hart'], f'{w}.hart')
        key = (o['kks'], do, o.get('trip'))
        need(key not in self.op_keys, 'dup_id', f'{w}: {o["kks"]} already has a {do!r} op')
        self.op_keys[key] = o
        self.ops.append(o)

    def check_alarm(self, a, w):
        keys(a, ('id', 'kks', 'text', 'when', 'priority', 'where'), ('isa', 'clear', 'delay', 'suppress'), w)
        ident(a['id'], w)
        need(a['id'] not in {x['id'] for x in self.alarms}, 'dup_id', w)
        self.kks_ref(a['kks'], w)
        self.kks_ref(a['where'], f'{w}.where')
        name_text(a['text'], w, 120)
        if 'isa' in a:
            need(isinstance(a['isa'], str) and re.fullmatch(r'[A-Z]{1,6}', a['isa']), 'bad_value', f'{w}.isa')
        for k in ('when', 'clear', 'suppress'):
            if k in a:
                self.cond(a[k], f'{w}.{k}')
        time(a.get('delay', 0), f'{w}.delay')
        need(a['priority'] in (1, 2, 3) and not isinstance(a['priority'], bool), 'bad_value', f'{w}.priority: 1, 2 or 3')
        self.alarms.append(a)

    def check_bind(self, x, w):
        need(isinstance(x, dict) and 'kks' in x, 'missing_key', f'{w}.kks')
        kinds = [k for k in ('anim', 'show', 'sound', 'lamp', 'shake') if k in x]
        need(len(kinds) == 1, 'bad_kind', f'{w}: exactly one of anim, show, sound, lamp, shake')
        k = kinds[0]
        self.kks_ref(x['kks'], w)
        eq = self.p.equipment.get(x['kks'])
        if k == 'anim':
            keys(x, ('kks', 'anim', 'of'), ('scale',), w)
            chans = self.b.kit['parts'][eq['part']].get('anim', []) if eq else []
            need(x['anim'] in chans, 'bad_ref', f'{w}: {x["kks"]} ({eq and eq["part"]}) has no anim channel '
                                                f'{x["anim"]!r} ({chans})')
            self.cond(x['of'], f'{w}.of')
            num(x.get('scale', 1), w)
        elif k == 'show':
            keys(x, ('kks', 'show'), (), w)
            self.cond(x['show'], f'{w}.show')
        elif k == 'sound':
            keys(x, ('kks', 'sound'), ('gain', 'pitch'), w)
            need(x['sound'] in {s['id'] for s in self.b.sounds['sounds']}, 'bad_ref',
                 f'{w}: no sound {x["sound"]!r} in sounds.json')
            for g in ('gain', 'pitch'):
                if g in x:
                    keys(x[g], ('of', 'table'), (), f'{w}.{g}')
                    self.cond(x[g]['of'], f'{w}.{g}.of')
                    check_table(x[g]['table'], f'{w}.{g}.table')
        elif k == 'lamp':
            keys(x, ('kks', 'lamp', 'of'), (), w)
            need(x['lamp'] in ('running', 'stopped', 'open', 'closed', 'fault', 'beacon'), 'bad_value', f'{w}.lamp')
            self.cond(x['of'], f'{w}.of')
        else:
            keys(x, ('kks', 'shake'), ('scale',), w)
            self.cond(x['shake'], f'{w}.shake')
            num(x.get('scale', 1), w, 0)
        self.bind.append(x)

    def finish(self):
        known = self.known()
        for r, where, stateless in self.pending:
            if stateless:
                need(r in known, 'bad_ref', f'{where}: no value {r!r}')
                need(r not in self.index, 'forward_ref',
                     f'{where}: {r!r} is read before it is computed (a stateless node reads earlier values only)')
            else:
                need(r in known, 'bad_ref', f'{where}: no value {r!r}')
        for k, where in self.pending_set:
            need(k in self.states, 'bad_ref', f'{where}: {k!r} is not a state value (only states are set)')
        machines = {m['id']: m for m in self.machines}
        for mid, to, w in self.machine_targets:
            need(mid in machines, 'bad_ref', f'{w}: no machine {mid!r}')
            need(to in machines[mid]['_ids'], 'bad_ref', f'{w}: machine {mid} has no state {to!r}')
        for mid, cmd, w in self.machine_cmds:
            need(mid in machines, 'bad_ref', f'{w}: no machine {mid!r}')
            need(cmd in machines[mid]['commands'], 'bad_ref', f'{w}: machine {mid} has no command {cmd!r}')
        trips = {t['id'] for t in self.trips}
        for t, w in self.trip_refs:
            need(t in trips, 'bad_ref', f'{w}: no trip {t!r}')
        for name, sw in self.p.sound_refs:
            need(name in known, 'bad_ref', f'{sw}: no value {name!r}')
        # format 2 (§15): an isolation's point locks something; a work's isolation exists; the kept values' names
        locks = {n.get('kks') for _, n, kind in self.values if kind == 'state'} | {a['kks'] for a in self.alarms}
        for c, where in self.iso_codes:
            need(c in locks, 'bad_ref', f'{where}: {c} is the code of no state or alarm of the model (a lock must do '
                                        f'something)')
        for name, where in self.renews:
            need(name in self.index and self.values[self.index[name]][2] == 'wear', 'bad_ref',
                 f'{where}: {name} is not a wear value (REALISM.md §2.2)')
        if self.hands or any('hart' in o for o in self.ops):
            from ref import plant3d_hands as H
            H.finish_model(self)
        isos = {x['id'] for x in self.isolations}
        for i, where in self.work_isos:
            need(i in isos, 'bad_ref', f'{where}: no isolation {i!r}')
        # no restarts under lock (§15.2): a work's set writes no state of a code of its own isolation
        state_kks = {name: n.get('kks') for name, n, kind in self.values if kind == 'state'}
        for w in self.works:
            if 'isolation' not in w:
                continue
            own = {pt['kks'] for x in self.isolations if x['id'] == w['isolation'] for pt in x['points']}
            for k in w.get('set', {}):
                need(state_kks.get(k) not in own, 'locked_write',
                     f'work {w["id"]}.set: {k} is a state of {state_kks.get(k)}, which its own isolation locks '
                     f'(a work never restarts its own locked-out equipment; what it puts right is a fault it repairs)')
        for name in self.kept():
            need(name not in self.index and name not in self.ext, 'dup_id',
                 f'{name}: a value or ext value has the name of a permit\'s, isolation\'s or lift\'s value (§15, §20.1)')
        for name in self.world_names():
            need(name not in self.ext, 'dup_id', f'{name}: an ext value has the name of a clock value (REALISM.md §2.1)')
        # the lifts' ops (§20.1): a landing's call `start`, its gate's `open` and `close`, the panel's `set` (of the
        # target, over the landings' indexes), `stop` (the emergency stop) and `start` (its release)
        for x in self.lifts:
            w = f'lift {x["id"]}'
            n = len(x['landings'])
            for ld in x['landings']:
                for code, do in ((ld['call'], 'start'), (ld['gate'], 'open'), (ld['gate'], 'close')):
                    need((code, do, None) in self.op_keys, 'bad_ref', f'{w}: {code} has no {do!r} op')
            for do in ('set', 'stop', 'start'):
                need((x['panel'], do, None) in self.op_keys, 'bad_ref', f'{w}: its panel {x["panel"]} has no {do!r} op')
            for code, do in [(x['panel'], d) for d in ('set', 'stop', 'start')] + \
                    [(ld[c], d) for ld in x['landings'] for c, d in (('call', 'start'), ('gate', 'open'),
                                                                      ('gate', 'close'))]:
                need('local' in self.op_keys[(code, do, None)].get('where', []), 'bad_ref',
                     f'{w}: {code}\'s {do} is made where the cab or the landing is (local)')
            o = self.op_keys[(x['panel'], 'set', None)]
            need('machine' not in o and o.get('input') == x['target'] and list(o.get('range', ())) == [0, n - 1],
                 'bad_ref', f'{w}: the panel\'s set op writes {x["target"]} over [0, {n - 1}] (the landings)')
            for i, ld in enumerate(x['landings']):
                o = self.op_keys[(ld['call'], 'start', None)]
                t = o.get('set', {}).get(x['target'])
                need('machine' not in o and is_num(t) and t == i, 'bad_ref',
                     f'{w}: the call {ld["call"]}\'s start sets {x["target"]} to {i} (its landing)')
                o = self.op_keys[(ld['gate'], 'open', None)]
                need(any(nd[0] == ld['at'] for nd in o.get('needs', [])), 'bad_ref',
                     f'{w}: the gate {ld["gate"]}\'s open needs {ld["at"]} (the cab standing at its landing)')
            t = self.values[self.index[x['target']]][1]['state']
            need(t in range(n) and not isinstance(t, bool), 'bad_value',
                 f'{w}: {x["target"]} starts at a landing\'s index, 0 to {n - 1}')


# ---------------------------------------------------------------- the control room screens (screens.json, §7.11)

def screen_items(m):
    """{code: [what the model has for it]}: every code the screens show (§7.11), in the model's order."""
    out = {}

    def add(code, why):
        if isinstance(code, str):
            out.setdefault(code, [])
            if why not in out[code]:
                out[code].append(why)
    for name, node, _ in m.values:
        if 'unit' in node and 'kks' in node:
            add(node['kks'], 'value')
    for x in m.bind:
        if 'show' in x:
            add(x['kks'], 'value')
        elif 'lamp' in x:
            add(x['kks'], 'lamp')
        elif x.get('anim') in ('stem', 'disc', 'blades'):
            add(x['kks'], 'position')
    for o in m.ops:
        add(o['kks'], 'op')
    for mc in m.machines:
        if 'kks' in mc:
            add(mc['kks'], 'machine')
    for a in m.alarms:
        add(a.get('kks', a.get('where')), 'alarm')
    for t in m.trips:
        if 'kks' in t:
            add(t['kks'], 'trip')
    return out


def owner(code, prefixes):
    """The longest of the prefixes the code begins with, or None."""
    best = None
    for p in prefixes:
        if code.startswith(p) and (best is None or len(p) > len(best)):
            best = p
    return best


def check_screens(s, m, b):
    w = 'screens.json'
    keys(s, ('format', 'version', 'overview', 'screens'), ('left_out',), w)
    version = fmt(s, 'screens', w, b.version)
    units = {name: node for name, node, _ in m.values if 'unit' in node}
    desk_codes = {c for c, e in b.equipment.items() if e['part'] == 'operator_desk'}

    def desks(x, where):
        """Format 2 (§14): the operator desks a screen is reached from (default: every desk)."""
        if 'desks' not in x:
            return
        need(version == 2, 'unknown_key', f'{where}.desks: only in a version 2 screens.json')
        ds = lst(x['desks'], f'{where}.desks', 1, 16)
        for c in ds:
            need(isinstance(c, str) and c in desk_codes, 'bad_ref', f'{where}.desks: {c!r} is no operator desk of '
                 f'the plant')
        need(len(set(ds)) == len(ds), 'dup_id', f'{where}.desks: a desk twice')

    def shown_value(v, where):
        need(isinstance(v, str) and v in units, 'bad_ref', f'{where}: {v!r} is no value with a unit')

    ov = s['overview']
    keys(ov, ('title', 'short', 'key'), ('desks',), f'{w}.overview')
    desks(ov, f'{w}.overview')
    name_text(ov['title'], f'{w}.overview.title')
    name_text(ov['short'], f'{w}.overview.short', 16)
    for v in lst(ov['key'], f'{w}.overview.key', 1, 12):
        shown_value(v, f'{w}.overview.key')
    need(len(set(ov['key'])) == len(ov['key']), 'dup_id', f'{w}.overview.key: a value twice')
    prefixes = {}                         # prefix -> (screen id, group id), or (None, index) for left_out
    extras = set()
    seen_screens = set()
    for i, sc in enumerate(lst(s['screens'], f'{w}.screens', 1, 16)):
        ws = f'{w}: screen {sc.get("id", i) if isinstance(sc, dict) else i}'
        keys(sc, ('id', 'short', 'title', 'groups'), ('lines', 'trend', 'desks'), ws)
        desks(sc, ws)
        ident(sc['id'], ws)
        need(sc['id'] not in seen_screens and sc['id'] != 'overview', 'dup_id', f'{ws}: id used twice (or "overview")')
        seen_screens.add(sc['id'])
        name_text(sc['title'], f'{ws}.title')
        name_text(sc['short'], f'{ws}.short', 16)
        gids, cells = set(), set()
        for j, gr in enumerate(lst(sc['groups'], f'{ws}.groups', 1, 16)):
            wg = f'{ws}: group {gr.get("id", j) if isinstance(gr, dict) else j}'
            keys(gr, ('id', 'title', 'at', 'codes'), ('extra',), wg)
            ident(gr['id'], wg)
            need(gr['id'] not in gids, 'dup_id', f'{wg}: id used twice on the screen')
            gids.add(gr['id'])
            name_text(gr['title'], f'{wg}.title')
            lst(gr['at'], f'{wg}.at', 2, 2)
            for c in gr['at']:
                num(c, f'{wg}.at', 0, 7)
                need(isinstance(c, int) and not isinstance(c, bool), 'bad_type', f'{wg}.at: whole numbers')
            need(tuple(gr['at']) not in cells, 'dup_id', f'{wg}.at: another group of the screen stands there')
            cells.add(tuple(gr['at']))
            for p in lst(gr['codes'], f'{wg}.codes', 1, 16):
                need(isinstance(p, str) and PREFIX_RE.fullmatch(p), 'bad_kks', f'{wg}.codes: {p!r} is not the '
                     f'beginning of a code (unit, F0 and the system letters at least)')
                need(p not in prefixes, 'dup_id', f'{wg}.codes: {p} is already placed')
                prefixes[p] = (sc['id'], gr['id'])
            for v in lst(gr.get('extra', []), f'{wg}.extra', 0, 16):
                shown_value(v, f'{wg}.extra')
                need('kks' not in units[v], 'bad_ref', f'{wg}.extra: {v} has a code: it is shown by its code')
                need(v not in extras, 'dup_id', f'{wg}.extra: {v} is shown twice')
                extras.add(v)
        for j, x in enumerate(lst(sc.get('lines', []), f'{ws}.lines', 0, 32)):
            wl = f'{ws}: line {j}'
            keys(x, ('from', 'to'), ('medium',), wl)
            need(x['from'] in gids and x['to'] in gids and x['from'] != x['to'], 'bad_ref',
                 f'{wl}: from and to are two groups of the screen')
            if 'medium' in x:
                need(x['medium'] in b.plant['media'], 'bad_ref', f'{wl}: no medium {x["medium"]!r} in plant.json')
        tr = lst(sc.get('trend', []), f'{ws}.trend', 0, 6)
        for v in tr:
            shown_value(v, f'{ws}.trend')
        need(len(set(tr)) == len(tr), 'dup_id', f'{ws}.trend: a value twice')
    for j, x in enumerate(lst(s.get('left_out', []), f'{w}.left_out', 0, 64)):
        wl = f'{w}: left_out {j}'
        keys(x, ('codes', 'why'), (), wl)
        name_text(x['why'], f'{wl}.why', 200)
        for p in lst(x['codes'], f'{wl}.codes', 1, 16):
            need(isinstance(p, str) and PREFIX_RE.fullmatch(p), 'bad_kks', f'{wl}.codes: {p!r} is not the beginning '
                 f'of a code')
            need(p not in prefixes, 'dup_id', f'{wl}.codes: {p} is already placed')
            prefixes[p] = (None, j)
    used = set()
    on_screen_ops = {o['kks'] for o in m.ops if 'screen' in o['where']}
    for code, why in screen_items(m).items():
        p = owner(code, prefixes)
        need(p is not None, 'unplaced', f'{w}: {code} is on no screen and not left out (§7.11)')
        if prefixes[p][0] is None:
            # what only the screens work, or an alarm (counted on the screens' tabs, acknowledged there), needs a screen
            need(code not in on_screen_ops and 'alarm' not in why, 'bad_ref',
                 f'{w}: left_out {prefixes[p][1]} leaves out {code}, which has an alarm or an operation from the '
                 f'screens (§7.11)')
        used.add(prefixes[p])
        if prefixes[p][0] is not None:
            b.screen_of[code] = prefixes[p]
    for sc in s['screens']:
        for gr in sc['groups']:
            need((sc['id'], gr['id']) in used or gr.get('extra'), 'bad_ref',
                 f'{w}: screen {sc["id"]} group {gr["id"]} shows nothing (no code of the model begins with its codes)')
    for j, _ in enumerate(s.get('left_out', [])):
        need((None, j) in used, 'bad_ref', f'{w}: left_out {j} leaves out nothing')
    b.screens = s


def check_scenario(s, m, rel):
    keys(s, ('format', 'version', 'id', 'title', 'init'), ('latched', 'faults', 'staff', 'start', 'world', 'stock'),
         rel)
    v = fmt(s, 'scenario', rel, m.b.version)
    for k in ('staff', 'start', 'world', 'stock'):
        need(v == 2 or k not in s, 'unknown_key', f'{rel}.{k}: only in a version 2 scenario (§14)')
    if v == 2:
        from ref.plant3d_staff import check_scenario_staff
        need('start' not in s or m.b.plant.get('clock') is not None, 'bad_ref', f'{rel}.start: the plant has no clock')
        check_scenario_staff(s, m.b, rel)
        if 'world' in s:
            from ref.plant3d_world import check_world
            check_world(s, m.b, rel)
        from ref import plant3d_stores as SR        # the scenario's stock (REALISM.md §2.23)
        SR.check_scenario(s, m.b, rel)
    ident(s['id'], rel)
    name_text(s['title'], rel)
    need(isinstance(s['init'], dict), 'bad_type', f'{rel}.init')
    for k, v in s['init'].items():
        num(v, f'{rel}.init.{k}')
        kind = m.values[m.index[k]][2] if k in m.index else None
        ok = k in m.ext or kind in ('state',) + STATEFUL and kind != 'timer'
        need(ok, 'bad_ref', f'{rel}.init.{k}: not a state, stateful value (other than a timer) or ext value')
        n = m.values[m.index[k]][1] if k in m.index else None
        if kind in ('latch', 'delay'):
            need(v in (0, 1), 'bad_value', f'{rel}.init.{k}: 0 or 1')
        elif kind == 'integrate':
            need(n['min'] <= v <= n['max'], 'bad_value', f'{rel}.init.{k}: within min and max')
        elif kind == 'wrap':
            need(0 <= v < n['period'], 'bad_value', f'{rel}.init.{k}: within [0, period)')
        elif kind == 'wear':
            need(0 <= v <= n['max'], 'bad_value', f'{rel}.init.{k}: within 0 and max (REALISM.md §2.2)')
        for x in m.lifts:
            need(k != x['target'] or v in range(len(x['landings'])), 'bad_value',
                 f'{rel}.init.{k}: a landing\'s index of lift {x["id"]}, 0 to {len(x["landings"]) - 1}')
    for e in m.ext:
        need(e in s['init'], 'missing_key', f'{rel}.init: the scenario sets every ext value ({e})')
    trips = {t['id'] for t in m.trips}
    for i, t in enumerate(lst(s.get('latched', []), f'{rel}.latched')):
        need(t in trips, 'bad_ref', f'{rel}.latched: no trip {t!r}')
        need(t not in s['latched'][:i], 'dup_id', f'{rel}.latched: {t} twice')
    seen = set()
    for i, f in enumerate(lst(s.get('faults', []), f'{rel}.faults', 0, 256)):
        w = f'{rel}: fault {f.get("id", i) if isinstance(f, dict) else i}'
        keys(f, ('id', 'set', 'text'), ('when', 'repair', 'kks', 'causes'), w)
        ident(f['id'], w)
        need(f['id'] not in seen, 'dup_id', w)
        seen.add(f['id'])
        name_text(f['text'], w, 200)
        m.pending, m.pending_set = [], []
        m.sets(f['set'], f'{w}.set')
        if 'repair' in f:
            m.sets(f['repair'], f'{w}.repair')
            # no restarts under lock (§15.2): a repair made as a work's own write (its done, or the trainee's under its
            # permit, §15.5) writes no command (a state an op sets) of a code of that work's own isolation
            commands = {k for o in m.ops for k in o.get('set', {})} | {o['input'] for o in m.ops if 'input' in o}
            state_kks = {name: n.get('kks') for name, n, kind in m.values if kind == 'state'}
            for wk in m.works:
                if wk.get('repairs') != f['id'] or 'isolation' not in wk:
                    continue
                own = {pt['kks'] for x in m.isolations if x['id'] == wk['isolation'] for pt in x['points']}
                for k in f['repair']:
                    need(k not in commands or state_kks.get(k) not in own, 'locked_write',
                         f'{w}.repair: {k} is a command of {state_kks.get(k)}, which work {wk["id"]}\'s own isolation '
                         f'locks (a repair writes the fault\'s states, never a command)')
        if 'causes' in f:
            from ref import plant3d_hands as H      # hidden causes (REALISM.md §2.6, milestone HW1)
            need(s['version'] == 2, 'unknown_key', f'{w}.causes: only in a version 2 scenario')
            H.check_causes(f, m, w)
        if 'kks' in f:
            m.kks_ref(f['kks'], f'{w}.kks')
        if 'when' in f:
            if isinstance(f['when'], str):
                m.cond(f['when'], f'{w}.when')
            else:
                if m.b.version == 1:
                    v1_hold(f['when'], f'{w}.when')
                kind = node_kind(f['when'], f'{w}.when')
                need(kind in STATELESS and kind not in ('const', 'state'), 'bad_kind',
                     f'{w}.when: a value name or a stateless node')
                keys(f['when'], NODE[kind][0], NODE[kind][1], f'{w}.when')
                m.check_node(f['when'], f'{w}.when')
                m.pending = [(r, wh, False) for r, wh, _ in m.pending]
        m.finish()
    if any('cures' in wk for wk in m.works):
        from ref import plant3d_hands as H
        H.check_scenario_cures(s, m, rel)


class PlantText(Course):
    """Runs and blocks of COURSES.md §3–§4 inside procedures: only kks links (to this plant's codes), course links
    and https links; no glossary, no figures, images, questions or tools (PLANT3D §8)."""

    def __init__(self, codes):
        super().__init__({})
        self.codes = codes

    def target(self, t, where):
        need(isinstance(t, dict) and t, 'bad_link', where)
        ks = set(t)
        if ks == {'kks'}:
            need(t['kks'] in self.codes, 'bad_link', f'{where}: no equipment {t["kks"]!r} in the plant')
        elif ks in ({'course'}, {'course', 'page'}):
            for k in ks:
                ident(t[k], where)
        elif ks == {'url'}:
            need(isinstance(t['url'], str) and re.fullmatch(r'https://[^\s]+', t['url']), 'bad_link', where)
        else:
            raise FormatError('bad_link', f'{where}: a link goes to kks, course or url')

    def check_terms(self):
        need(not self.gloss_refs, 'bad_ref', 'procedures have no glossary')


def check_procedure(pr, m, b, rel):
    keys(pr, ('format', 'version', 'id', 'title', 'kind', 'steps'), ('scenario', 'intro'), rel)
    fmt(pr, 'procedure', rel, b.version)
    ident(pr['id'], rel)
    name_text(pr['title'], rel)
    need(pr['kind'] in ('procedure', 'tour'), 'bad_value', f'{rel}.kind: procedure or tour')
    tour = pr['kind'] == 'tour'
    if not tour:
        need('scenario' in pr, 'missing_key', f'{rel}.scenario: a procedure starts from a scenario')
    if 'scenario' in pr:
        need(pr['scenario'] in b.scenarios, 'bad_ref', f'{rel}.scenario: no scenario {pr["scenario"]!r}')
    tx = PlantText(m.p.codes)
    if 'intro' in pr:
        tx.blocks(pr['intro'], f'{rel}.intro', BLOCKS)
    ids = set()
    known = m.known()
    need(isinstance(pr['steps'], list) and pr['steps'], 'bad_length', f'{rel}.steps: at least one step')
    for i, s in enumerate(capped(pr['steps'], f'{rel}.steps', 'steps')):
        w = f'{rel}: step {s.get("id", i) if isinstance(s, dict) else i}'
        keys(s, ('id', 'text', 'at', 'go'), ('do', 'ordered', 'done', 'why'), w)
        ident(s['id'], w)
        need(s['id'] not in ids, 'dup_id', w)
        ids.add(s['id'])
        tx.run(s['text'], f'{w}.text')
        for c in lst(s['at'], f'{w}.at', 0 if not tour else 1, 32):
            need(c in m.p.codes, 'bad_ref', f'{w}.at: no equipment {c!r} in the plant')
        need(s['go'] in ('walk', 'fly', 'none'), 'bad_value', f'{w}.go: walk, fly or none')
        if tour:
            for k in ('do', 'done', 'ordered'):
                need(k not in s, 'unknown_key', f'{w}.{k}: a tour step has no {k}')
        for j, d in enumerate(lst(s.get('do', []), f'{w}.do', 0, 32)):
            wd = f'{w}.do[{j}]'
            keys(d, ('kks', 'do'), ('value', 'trip'), wd)
            op = m.op_keys.get((d['kks'], d['do'], d.get('trip')))
            need(op is not None, 'bad_ref', f'{wd}: the model has no op {d["do"]!r} on {d["kks"]}')
            if d['do'] == 'set' and 'machine' not in op:
                need('value' in d, 'missing_key', f'{wd}.value')
                num(d['value'], wd, op['range'][0], op['range'][1])
            else:
                need('value' not in d, 'unknown_key', f'{wd}.value')
        if 'ordered' in s:
            flag(s['ordered'], w)
        if 'done' in s:
            need(s['done'] in known, 'bad_ref', f'{w}.done: no value {s["done"]!r}')
        if 'why' in s:
            tx.blocks(s['why'], f'{w}.why', BLOCKS)
    tx.check_terms()


# ---------------------------------------------------------------- the engine (§7.10)

class Engine:
    """Steps the joined model of a checked bundle exactly as PLANT3D §7.10 says.

    Trainee inputs are queued and take effect in step 1 of the next step, in the order made:
        op(kks, do, value=None, trip=None), ack(alarm), shelve(alarm, seconds), unshelve(alarm), fault(id),
        repair(id)
    (fault: a scenario fault without `when`, pressed by the trainer; applied in step 3; repair: a fault's repair,
    applied in step 3 after the faults, §7.8; in a version 2 plant the trainer's). Format 2 (§15, free mode: person
    None):
        permit(work, action, person=None), lock(work, point, person=None), unlock(work, point, person=None),
        repair_under(fault, work, person=None)
    (permit actions handled in step 1; locks and unlocks noted in step 1 and made at the start of step 3, §17.1; the
    trainee's repair under a permit checked in step 1 and made in step 3, §15.5). lock_effects(work, point, horizon,
    person) answers what a lock would do (§15.6) without changing the run.
    """

    def __init__(self, b, scenario, session=False):
        m = b.model
        self.m = m
        # a session run (§17.13): several players, every input with its slot as its last element; else single-player
        self.session = session
        self.in_slot = 0                # the slot of the player's input being handled (step 1, and its locks in step 3)
        sc = b.scenarios[scenario] if isinstance(scenario, str) else scenario
        self.sc = sc
        names = [v[0] for v in m.values] + list(m.ext) + [x['id'] + '_state' for x in m.machines] + \
            [t['id'] + '_latched' for t in m.trips] + m.kept()
        # the realism base (REALISM.md §2.1): a scenario with `world` has its seed and the clock values' slots, last
        self.world = None
        if 'world' in sc:
            from ref.plant3d_world import NAMES, world_seed
            from ref.plant3d_staff import start_tenths
            clock = b.plant['clock']
            self.world = {'seed': world_seed(sc), 'year_day': sc['world'].get('year_day', 1),
                          'S': start_tenths(sc.get('start', clock['start']))}
            names = names + list(NAMES)
            if 'weather' in sc['world']:
                from ref.plant3d_world import WX_NAME
                names = names + [WX_NAME]       # the weather's kind (§5.1), after the clock values
        # format 2 (§15): permits and isolations
        self.v2 = b.version == 2
        self.isos = {x['id']: x for x in m.isolations}
        self.works = {w['id']: w for w in m.works}
        self.pstate = {w['id']: 0 for w in m.works}     # §15.3's states
        self.ptw = {}                                   # work -> its permit's number, from its last request
        self.ptw_count = 0
        self.acceptor = {}                              # work -> who accepted its permit (None in free mode)
        from ref import plant3d_wo as WO                # work orders (REALISM.md §2.20)
        WO.init(self, b, m)
        from ref import plant3d_stores as SR            # the stores (REALISM.md §2.23)
        SR.init(self, b, sc)
        self.holder = {x['id']: None for x in m.isolations}     # the work holding each isolation (§15.1)
        self.locks = {}                                 # (isolation id, point index) -> who locked it, in order
        self.code_locks = {}                            # code -> its locked points, of every isolation
        # format 2's lifts (§20.3): each lift's riders in boarding order (a person, or a slot for a null person) and
        # the step of its last board or alight done (its quiet step)
        self.lift_of = {x['id']: x for x in m.lifts}
        self.lift_k = {x['id']: k for k, x in enumerate(m.lifts)}
        self.riders = {x['id']: [] for x in m.lifts}
        self.quiet = {x['id']: 0 for x in m.lifts}
        # its collective control (§20.1): the landings called (a bit each, from the calls and the cab's panel), the
        # direction of travel (1 up, -1 down, 0 none) and the step before which the cab stands at a landing it served
        self.lift_calls = [0] * len(m.lifts)
        self.lift_dir = [0] * len(m.lifts)
        self.lift_dwell = [0] * len(m.lifts)
        self.lift_ctl = {}               # (code, do) -> (lift index, landing or None for the panel's set): a call
        self.lift_ops = set()            # every lift's ops of §20.1 (code, do): they need no role authority (§20.3)
        for k, x in enumerate(m.lifts):
            self.lift_ctl[(x['panel'], 'set')] = (k, None)
            self.lift_ops |= {(x['panel'], 'set'), (x['panel'], 'stop'), (x['panel'], 'start')}
            for i, ld in enumerate(x['landings']):
                self.lift_ctl[(ld['call'], 'start')] = (k, i)
                self.lift_ops |= {(ld['call'], 'start'), (ld['gate'], 'open'), (ld['gate'], 'close')}
        self.names = names
        self.ix = {n: i for i, n in enumerate(names)}
        self.n = len(names)
        # the weather (REALISM.md §5.1): built from the scenario's world.weather; its state the kind and the stream
        self.wx = None
        if self.world is not None and 'weather' in sc['world']:
            from ref.plant3d_world import build_weather
            self.wx = build_weather(sc, b, self.ix, self.world['seed'])
            self.wx_kind, self.wx_s = self.wx['k0'], self.wx['s0']
        self.machines = m.machines
        self.mstate = {}
        self.trips = m.trips
        self.latched = {t['id']: False for t in m.trips}
        self.trip_count = {t['id']: 0 for t in m.trips}
        self.first_out = {}
        self.alarms = m.alarms
        self.astate = {a['id']: 'normal' for a in m.alarms}
        self.acount = {a['id']: 0 for a in m.alarms}
        self.shelved = {}
        self.il_prev = {x['id']: False for x in m.interlocks}
        self.faults = {f['id']: f for f in sc.get('faults', [])}
        self.fault_cond = {}
        self.faults_done = set()
        self.faults_fixed = set()       # applied and repaired since (§7.8)
        self.queue = []
        self.events = []
        self.step_no = 0
        self.watch = {}
        # the Workshop's mirror (WORKSHOP.md §6.5): values and machine states written over step 2's, set by set_mirror
        self.mirror_vals = []           # [(slot, value)] in slot order
        self.mirror_mc = {}             # machine id -> the state index it mirrors
        self.state_kks = {self.ix[name]: n['kks'] for name, n, kind in m.values if kind == 'state' and 'kks' in n}
        # steps 4-7's reads of the model as value indexes and step counts, worked out once (the model doesn't change)
        ix = self.ix
        self.il_prog = [(x, ix[x['when']]) for x in m.interlocks]
        self.mc_prog = [(mc, [[(ix[c], to) for c, to in st.get('next', [])] for st in mc['states']])
                        for mc in self.machines]
        self.trip_prog = [(t, ix[t['when']], max(1, steps(t.get('delay', 0)))) for t in self.trips]
        # (alarm id, its code, the indexes of when, suppress and clear (None without), the delay in steps)
        self.alarm_prog = [(a['id'], a['kks'], ix[a['when']], ix[a['suppress']] if 'suppress' in a else None,
                            ix[a['clear']] if 'clear' in a else None, max(1, steps(a.get('delay', 0))))
                           for a in self.alarms]
        clock = b.plant.get('clock')
        self.ds = clock['day_scale'] if clock else 0       # (before _compile: a wear node's factor reads it)
        self._compile()
        for fid, f in self.faults.items():
            if isinstance(f.get('when'), dict):
                self.fault_cond[fid] = self._node(-1, f['when'], node_kind(f['when'], fid))
        self._step0()
        # format 2's staff (§16–§17): the clock, and the people when the plant has staff and the scenario says so
        self.alarm_of = {a['id']: a for a in m.alarms}
        self.area_of = m.area_of
        self.show = {}
        for x in m.bind:
            if 'show' in x:
                self.show.setdefault(x['kks'], x['show'])
        clock = b.plant.get('clock')
        self.ds = clock['day_scale'] if clock else 0
        self.S = 0
        if clock:
            from ref.plant3d_staff import start_tenths
            self.S = start_tenths(sc.get('start', clock['start']))
        self.J = 0
        self.gap = 0            # the clock tenths a jump added in this step's step 1 (REALISM.md §2.2's wear)
        self.npc_queue = []             # the NPCs' inputs made in step 9, for the next step's step 1
        self.npc_pending = 0
        self.npc_evs = set()            # this step's events of NPC inputs whose person a slot took in step 1 (§17.13)
        self.ev_mark = 0                # where this step's events begin
        self.staff = None
        if b.staff is not None and 'staff' in sc:
            from ref.plant3d_staff import StaffRun
            self.staff = StaffRun(self, b.staff, sc, session)
            self.staff.place_all(self.clock())
        # the hands-on engine (REALISM.md §2.3–§2.7, §2.13): tools carried, hand actions, causes, slips
        from ref import plant3d_hands as H
        H.init(self, b, sc)
        from ref import plant3d_hse as HS
        HS.init(self, b)

    def clone(self):
        """An independent copy at the same step (forks of a run: one cold start, many trip tests)."""
        c = type(self).__new__(type(self))
        c.__dict__.update(self.__dict__)
        c._compile()
        for k, v in self.mem.items():
            c.mem[k][:] = v
        c.fault_cond = {fid: c._node(-1, self.faults[fid]['when'], node_kind(self.faults[fid]['when'], fid))
                        for fid in self.fault_cond}
        for k in ('cur', 'events', 'queue', 'npc_queue'):
            setattr(c, k, list(getattr(self, k)))
        c.riders = {k: list(v) for k, v in self.riders.items()}
        c.quiet = dict(self.quiet)
        for k in ('lift_calls', 'lift_dir', 'lift_dwell'):
            setattr(c, k, list(getattr(self, k)))
        if self.staff is not None:
            c.staff = self.staff.copy(c)
        for k in ('mstate', 'latched', 'trip_count', 'first_out', 'astate', 'acount', 'shelved', 'il_prev',
                  'pstate', 'ptw', 'acceptor', 'holder', 'locks', 'code_locks'):
            setattr(c, k, dict(getattr(self, k)))
        c.locks = {k: list(v) for k, v in self.locks.items()}
        c.faults_done = set(self.faults_done)
        c.faults_fixed = set(self.faults_fixed)
        from ref import plant3d_hands as H
        H.copy_state(c, self)
        from ref import plant3d_hse as HS
        HS.copy_state(c, self)
        from ref import plant3d_wo as WO
        WO.copy_state(c, self)
        from ref import plant3d_stores as SR
        SR.copy_state(c, self)
        return c

    # --- compile nodes to closures over (cur, prev)
    def _r(self, r):
        """An input as a function of a list of values (the step's `cur`, or `prev` for a stateful node's input): a
        value's own (an itemgetter, read in C), or a constant's."""
        if is_num(r):
            c = float(r)
            return lambda vals: c
        return itemgetter(self.ix[r])

    def _rs(self, refs):
        """Several inputs at once: a function of a list of values giving theirs in order (a tuple or a list)."""
        if len(refs) > 1 and not any(is_num(r) for r in refs):
            return itemgetter(*[self.ix[r] for r in refs])
        fs = [self._r(r) for r in refs]
        return lambda vals: [f(vals) for f in fs]

    def _compile(self):
        self.prog = []          # (index, fn(cur, prev) -> value, stateful) for stateless and stateful nodes
        self.init = [0.0] * self.n
        self.mem = {}
        self.hold0 = {}         # holds without an init (their own or the scenario's): their input at step 0 (§15.4)
        self.draws = []         # draws without an init (their own or the scenario's): drawn at step 0 (REALISM.md §2.2)
        for i, (name, n, kind) in enumerate(self.m.values):
            fn = self._node(i, n, kind)
            if kind == 'state':
                self.init[i] = float(n['state'])
            elif kind in STATEFUL:
                self.init[i] = float(n.get('init', 0))
            if kind == 'hold' and 'init' not in n and name not in self.sc['init']:
                self.hold0[i] = self._r(n['hold'])
            if kind == 'draw' and 'init' not in n and name not in self.sc['init']:
                self.draws.append((i, name, [[float(x), float(y)] for x, y in n['draw']]))
            if fn is not None:
                self.prog.append((i, fn, kind in STATEFUL))
        self.prog2 = [(i, fn) for i, fn, _ in self.prog]       # (step 2's loop: the same, without the flag)

    def _node(self, i, n, kind):
        """A node as fn(cur, prev) -> its value this step. Stateless nodes read this step's values (cur), stateful
        ones their inputs' previous values (prev), except a hold's input (§15.4)."""
        R = self._r
        if kind == 'const':
            c = float(n['const'])
            return lambda cur, prev: c
        if kind == 'state':
            return None
        if kind == 'of':
            f, t, st = R(n['of']), [[float(a), float(b)] for a, b in n['table']], bool(n.get('step'))
            return lambda cur, prev: table_at(t, f(cur), st)
        if kind in ('sum', 'product', 'min', 'max', 'and', 'or'):
            get = self._rs(n[kind])
            if kind == 'sum':
                def g(cur, prev):
                    s = 0.0
                    for x in get(cur):
                        s = s + x
                    return s
            elif kind == 'product':
                def g(cur, prev):
                    s = 1.0
                    for x in get(cur):
                        s = s * x
                    return s
            elif kind == 'min':
                def g(cur, prev):
                    return min(get(cur))
            elif kind == 'max':
                def g(cur, prev):
                    return max(get(cur))
            elif kind == 'and':
                def g(cur, prev):
                    for x in get(cur):
                        if not x >= 0.5:        # (NaN is not true)
                            return 0.0
                    return 1.0
            else:
                def g(cur, prev):
                    for x in get(cur):
                        if x >= 0.5:
                            return 1.0
                    return 0.0
            return g
        if kind == 'diff':
            a, b = R(n['diff'][0]), R(n['diff'][1])
            return lambda cur, prev: a(cur) - b(cur)
        if kind == 'select':
            s, cs = R(n['select']), [R(r) for r in n['cases']]
            k = len(cs)
            return lambda cur, prev: cs[min(max(math.floor(s(cur)), 0), k - 1)](cur)
        if kind == 'cmp':
            a, op, b = R(n['cmp'][0]), n['cmp'][1], R(n['cmp'][2])
            if op == '>=':
                return lambda cur, prev: 1.0 if a(cur) >= b(cur) else 0.0
            if op == '>':
                return lambda cur, prev: 1.0 if a(cur) > b(cur) else 0.0
            if op == '<=':
                return lambda cur, prev: 1.0 if a(cur) <= b(cur) else 0.0
            return lambda cur, prev: 1.0 if a(cur) < b(cur) else 0.0
        if kind == 'not':
            a = R(n['not'])
            return lambda cur, prev: 0.0 if a(cur) >= 0.5 else 1.0
        if kind == 'lag':
            u = R(n['lag'])
            up = 1 - math.exp(-STEP / n['tau'])
            dn = 1 - math.exp(-STEP / n.get('tau_down', n['tau']))
            def g(cur, prev):
                x, y = u(prev), prev[i]
                return y + (x - y) * (up if x >= y else dn)
            return g
        if kind == 'ramp':
            u = R(n['ramp'])
            ru, rd = n['rate'] * STEP, n.get('rate_down', n['rate']) * STEP
            def g(cur, prev):
                x, y = u(prev), prev[i]
                if x >= y:
                    return min(x, y + ru)
                return max(x, y - rd)
            return g
        if kind == 'integrate':
            u, gain, lo, hi = R(n['integrate']), n['gain'], n['min'], n['max']
            return lambda cur, prev: min(max(prev[i] + gain * u(prev) * STEP, lo), hi)
        if kind == 'latch':
            s, r = R(n['latch']), R(n['reset'])
            return lambda cur, prev: 0.0 if r(prev) >= 0.5 else (1.0 if s(prev) >= 0.5 else prev[i])
        if kind == 'delay':
            u = R(n['delay'])
            n_on, n_off = steps(n['on']), steps(n.get('off', 0))
            self.mem[i] = [0, 0]
            mem = self.mem[i]
            def g(cur, prev):
                y = prev[i]
                if u(prev) >= 0.5:
                    mem[0] += 1
                    mem[1] = 0
                    if y < 0.5 and mem[0] >= n_on:
                        y = 1.0
                else:
                    mem[1] += 1
                    mem[0] = 0
                    if y >= 0.5 and mem[1] >= n_off:
                        y = 0.0
                return y
            return g
        if kind == 'timer':
            u = R(n['timer'])
            self.mem[i] = [0]
            mem = self.mem[i]
            def g(cur, prev):
                if u(prev) >= 0.5:
                    mem[0] += 1
                else:
                    mem[0] = 0
                return mem[0] / 10      # 0.1 × count, as count / 10 so every reader gets the same double
            return g
        if kind == 'hold':
            # §15.4: the input as this step computed it while `when` (as the previous step left it) is false
            u, wh = R(n['hold']), R(n['when'])
            return lambda cur, prev: prev[i] if wh(prev) >= 0.5 else u(cur)
        if kind in ('draw', 'sample'):
            return None         # REALISM.md §2.2: a stateful constant, drawn at step 0, never computed again; §2.19:
            # a sample's result written in step 3 only (plant3d_hands.lab_results)
        if kind == 'wear':
            # REALISM.md §2.2: y <- 0 when `reset` reads true, else min(max, y + max(0, rate) x k), k = 0.1 x day_scale
            # (computed once), the rate and reset as the previous step left them; in a jump's step (§17.6) the gap's
            # clock seconds are added first, at the same rate: y + rate x (gap / 10), then + rate x k, then the max
            u, rs, hi, k = R(n['wear']), R(n.get('reset', 0)), float(n['max']), STEP * self.ds
            eng = self
            def g(cur, prev):
                if rs(prev) >= 0.5:
                    return 0.0
                r = u(prev)
                if not r > 0:       # (NaN too: no wear)
                    r = 0.0
                y = prev[i]
                if eng.gap > 0:
                    y = y + r * (eng.gap / 10.0)
                y = y + r * k
                return y if y < hi else hi
            return g
        if kind == 'count':
            # REALISM.md J0: adds `by` on each step in which `ref` turns true (read true, and false the step before),
            # all three as the previous step left them; `reset` true gives 0. Its memory: 1 when the last read was
            # false (0 at the start, so a ref already true at step 0 is not counted)
            u, by, rs = R(n['count']), R(n.get('by', 1)), R(n.get('reset', 0))
            self.mem[i] = [0]
            mem = self.mem[i]
            def g(cur, prev):
                on = u(prev) >= 0.5
                edge = on and mem[0] == 1
                mem[0] = 0 if on else 1
                if rs(prev) >= 0.5:
                    return 0.0
                if edge:
                    return prev[i] + by(prev)
                return prev[i]
            return g
        if kind == 'wrap':
            u, per = R(n['wrap']), float(n['period'])
            def g(cur, prev):
                x = prev[i] + u(prev) * STEP
                return x - per * math.floor(x / per)
            return g
        raise AssertionError(kind)

    # --- step 0
    def _step0(self):
        cur = list(self.init)
        sc = self.sc
        self.cur = cur
        for mc in self.machines:
            self.mstate[mc['id']] = mc['_ids'].index(mc['init'])
            cur[self.ix[mc['id'] + '_state']] = float(self.mstate[mc['id']])
            st = mc['states'][self.mstate[mc['id']]]
            for k, v in st.get('set', {}).items():
                cur[self.ix[k]] = float(v)
        for k, v in sc['init'].items():
            cur[self.ix[k]] = float(v)
        if self.stores is not None:
            from ref import plant3d_stores as SR    # the shelf and on order (REALISM.md §2.23)
            SR.step0(self)
        for t in sc.get('latched', []):
            self.latched[t] = True
            cur[self.ix[t + '_latched']] = 1.0
        if self.world is not None:
            self._world_clock(self.world['S'])        # step 0's clock (§16.1: C(0) = S)
        if self.wx is not None:
            cur[self.wx['slot']] = float(self.wx_kind)    # the weather's kind at step 0; its values the scenario's
        if self.draws:
            # REALISM.md §2.2: each draw without an init takes table(u), u = r / 2^24 of one draw from its own stream
            # (the world's seed, purpose `draw`, the value's name), so no other item moves it
            from ref.plant3d_world import TAGS, world_seed, stream, draw
            seed = world_seed(sc)
            for i, name, t in self.draws:
                _, r = draw(stream(seed, TAGS['draw'], name))
                cur[i] = float(table_at(t, r / 16777216.0))
        prev = list(cur)
        for i, fn, stateful in self.prog:
            if not stateful:
                cur[i] = fn(cur, prev)
            elif i in self.hold0:
                cur[i] = self.hold0[i](cur)

    # --- trainee inputs (a session run's each with the player's slot, §17.13)
    def _q(self, item, slot=None):
        if self.session:
            assert slot is not None, 'a session run\'s input names its slot'
            item = item + (slot,)
        else:
            assert slot is None, 'a single-player run\'s inputs have no slot'
        self.queue.append(item)

    def op(self, kks, do, value=None, trip=None, where=None, person=None, slot=None):
        """An op; with `where` it is a version 2 op (§17.1), made at `where` by `person`."""
        if where is None and person is None:
            self._q(('op', kks, do, value, trip), slot)
        else:
            self._q(('op', kks, do, value, trip, where, person), slot)

    def ack(self, alarm, slot=None):
        self._q(('ack', alarm), slot)

    def set_mirror(self, values, states):
        """The Workshop's mirror (WORKSHOP.md §6.5): from the next step on, after step 2, each machine of `states`
        ({machine id: state id}) is entered into that state when it stands in another (its `set` applied, the event's
        cause `mirror`), then each value of `values` ({name: number}) is written over what step 2 gave it; a mirrored
        machine moves by nothing else (its sequence's moves, commands, trips' and interlocks' actions on it are not
        taken: the plant moves it), and while any machine is mirrored the trips are held (not counted, not latched: the
        plant's protection trips the plant's machine, and the mirror brings its state). Not an input (no log, no event,
        not in the digest); kept until set again ({} and {}: no mirror). A name, machine or state the model doesn't have, or a value that isn't a finite number, is left
        out."""
        vals = []
        for name, v in values.items():
            if name in self.ix and is_num(v) and math.isfinite(v):
                vals.append((self.ix[name], float(v)))
        self.mirror_vals = sorted(vals)
        mc = {}
        for x in self.machines:
            to = states.get(x['id'])
            if isinstance(to, str) and to in x['_ids']:
                mc[x['id']] = x['_ids'].index(to)
        self.mirror_mc = mc

    def shelve(self, alarm, seconds, slot=None):
        self._q(('shelve', alarm, seconds), slot)

    def unshelve(self, alarm, slot=None):
        self._q(('unshelve', alarm), slot)

    def fault(self, fid, slot=None):
        self._q(('fault', fid), slot)

    def fault_cause(self, fid, cause, slot=None):
        """The instructor's fault with its hidden cause named (REALISM.md §2.6): no draw."""
        self._q(('fault', fid, cause), slot)

    def tool(self, item, take, person=None, slot=None):
        """A tool taken (1) or put back (0) at the person's place (REALISM.md §2.3)."""
        self._q(('tool', item, take, person), slot)

    def hand(self, kks, action, tool=None, value=None, person=None, slot=None):
        """A hand action (REALISM.md §2.4)."""
        self._q(('hand', kks, action, tool, value, person), slot)

    def repair(self, fid, slot=None):
        self._q(('repair', fid), slot)

    def jsa(self, work, hazards, controls, person=None, slot=None):
        self._q(('jsa', work, hazards, controls, person), slot)

    def talk(self, work, points, person=None, slot=None):
        self._q(('talk', work, points, person), slot)

    def weather(self, kind, slot=None):
        """The instructor's weather (REALISM.md §5.1)."""
        self._q(('weather', kind), slot)

    def repair_under(self, fid, work, person=None, slot=None):
        self._q(('repair', fid, work, person), slot)

    def issue(self, part, qty, work, person=None, slot=None):
        """Parts drawn from the stores against a work (REALISM.md §2.23)."""
        self._q(('issue', part, qty, work, person), slot)

    def return_part(self, part, qty, work, person=None, slot=None):
        """A part issued against a work and not fitted handed back to the stores (REALISM.md §2.26)."""
        self._q(('return_part', part, qty, work, person), slot)

    def order(self, part, qty, person=None, slot=None):
        """A purchase order for a part (REALISM.md §2.23)."""
        self._q(('order', part, qty, person), slot)

    def work_order(self, work, action, person, data, slot=None):
        self._q(('wo', work, action, person, data), slot)     # (data as given: null or not a list is unknown)

    def permit(self, work, action, person=None, slot=None):
        self._q(('permit', work, action, person), slot)

    def lock(self, work, point, person=None, slot=None):
        self._q(('lock', work, point, person), slot)

    def unlock(self, work, point, person=None, slot=None):
        self._q(('unlock', work, point, person), slot)

    def remove_lock(self, work, point, person, reason, owner=None, named=False, slot=None):
        self._q(('remove_lock', work, point, person, reason) + ((owner,) if named else ()), slot)

    # format 2's trainee inputs for the staff (§17.6)
    def board(self, lift, person=None, slot=None):
        """The person (None in free mode) has stepped into the lift's cab (§20.3)."""
        self._q(('board', lift, person), slot)

    def alight(self, lift, person=None, slot=None):
        """The person has stepped out of the lift's cab (§20.3)."""
        self._q(('alight', lift, person), slot)

    def role(self, person, slot=None):
        self._q(('role', person), slot)

    def release(self, slot):
        """A session run's player's person handed to the NPCs (§17.13)."""
        self._q(('release',), slot)

    def task_ack(self, slot=None):
        self._q(('task_ack',), slot)

    def arrive(self, place, slot=None):
        self._q(('arrive', place), slot)

    def leave(self, place, slot=None):
        self._q(('leave', place), slot)

    def read(self, code, value, slot=None, meter=None):
        """A reading; with a meter, read through it (REALISM.md §2.5)."""
        self._q(('read', code, value) if meter is None else ('read', code, value, meter), slot)

    def say(self, message, to, slot=None):
        self._q(('say', message, to), slot)

    def pick(self, index, slot=None):
        self._q(('pick', index), slot)

    def call(self, role, task, work=None, slot=None):
        self._q(('call', role, task, work), slot)

    def jump(self, hhmm, days=None, slot=None):
        """A jump to the next HH:MM, then `days` days on (REALISM.md §2.23; without days, §17.6's input)."""
        self._q(('jump', hhmm) if days is None else ('jump', hhmm, days), slot)

    def ppe(self, item, on, slot=None):
        self._q(('ppe', item, on), slot)

    def audio(self, level, slot=None):
        self._q(('audio', level), slot)     # the player's music volume, 0 off (REALISM.md §8.5)

    def phone(self, what, slot=None):
        self._q(('phone', what), slot)      # "leave" at a locker or "take" (§8.5)

    def zone(self, zone, how, slot=None):
        self._q(('zone', zone, how), slot)

    def stop(self, person, slot=None):
        self._q(('stop', person), slot)

    def discuss(self, discussion, point, option, slot=None):
        """The player's pick at a discussion's point (REALISM.md §6.3.1)."""
        self._q(('discuss', discussion, point, option), slot)

    def get_on(self, vehicle, slot=None):
        """The player's person gets on a vehicle standing at their stop (§21.4)."""
        self._q(('get_on', vehicle), slot)

    def drive(self, vehicle, action, place=None, slot=None):
        """The player's person, a vehicle's driver, drives it (§21.16): `wheel`, `stop` at a place, `go` or `auto`."""
        self._q(('drive', vehicle, action, place) if action == 'stop' else ('drive', vehicle, action), slot)

    def clock(self):
        """The plant clock in tenths of a clock second (§16.1): C(n) = S + n × day_scale + J."""
        return self.S + self.step_no * self.ds + self.J

    def _world_clock(self, c):
        """The clock values' slots at the clock c (REALISM.md §2.1): after every other value (and before the weather's
        kind, §5.1)."""
        from ref.plant3d_world import clock_values
        k = self.ix['world_hour']
        self.cur[k], self.cur[k + 1] = clock_values(c)

    def shown(self, code, vals):
        """The value a code's `show` binding shows, in the given values."""
        r = self.show[code]
        return float(r) if is_num(r) else vals[self.ix[r]]

    def v(self, name):
        return self.cur[self.ix[name]]

    def truth(self, name, vals=None):
        return (vals or self.cur)[self.ix[name]] >= 0.5

    def ev(self, *e):
        self.events.append([self.step_no] + list(e))

    def _set(self, s, work=None):
        for k, v in s.items():
            self._write(self.ix[k], float(v), work)

    def _skips(self, i, work=None):
        """Whether a write to a state is skipped: its code is locked (§15.1), and not by isolations all held by the
        work whose own `done` writes it."""
        c = self.state_kks.get(i)
        return c is not None and bool(self.code_locks.get(c)) and (
            work is None or any(self.holder[iso] != work for iso, p in self.locks
                                if self.isos[iso]['points'][p]['kks'] == c))

    def _blocked(self, s, work=None):
        """Whether any write of a fault's `set` or `repair` would be skipped: such a fault or repair is not made at all
        (§15.1), so it is neither applied nor repaired without acting."""
        return bool(self.code_locks) and any(self._skips(self.ix[k], work) for k in s)

    def _write(self, i, x, work=None):
        """A write to a state, skipped while its code is locked (§15.1); a work's own `done` writes (work) are made
        when every isolation locking the code is held by that work."""
        if not self._skips(i, work):
            self.cur[i] = x

    def locking(self, code):
        """The isolations (in model order) with a locked point on this code."""
        if not self.code_locks.get(code):
            return []
        return [x['id'] for x in self.m.isolations
                if any((x['id'], p) in self.locks for p, pt in enumerate(x['points']) if pt['kks'] == code)]

    def n_locked(self, iso):
        return sum(1 for p in range(len(self.isos[iso]['points'])) if (iso, p) in self.locks)

    def slot_rides_as(self, slot, pid):
        """A slot that rode as nobody (its rider the slot) takes person pid (§20.10): the rider becomes pid, or leaves
        the cab when pid is aboard already."""
        for x in self.m.lifts:
            rs = self.riders[x['id']]
            k = next((k for k, r in enumerate(rs) if same_person(r, slot)), None)
            if k is None:
                continue
            if any(same_person(r, pid) for y in self.riders.values() for r in y):
                del rs[k]
                self.cur[self.ix[x['id'] + '_load']] = float(x['person_kg']) * len(rs)
            else:
                rs[k] = pid

    def _on_vehicle(self, who):
        """Whether a person (an id) is aboard a staff vehicle (§21.4)."""
        sr = self.staff
        return sr is not None and isinstance(who, str) and who in sr.st.person_ix and \
            sr.people[sr.st.person_ix[who]].aboard is not None

    def _ride(self, kind, lift, person, npc):
        """A board or alight input (§20.3), in step 1: done, refused or unknown, with its event at once."""
        tail = (None if npc else self.in_slot,) if self.session else ()
        if not (isinstance(lift, str) and lift in self.riders):
            self.ev(kind, lift, person, 'unknown', [], *tail)
            return 'unknown'
        why = ['authority'] if self._authority(person, npc, None) else []
        who = self.in_slot if person is None else person
        rs = self.riders[lift]
        aboard = any(same_person(who, r) for r in rs)
        if kind == 'board' and (any(same_person(who, r) for x in self.riders.values() for r in x) or
                                self._on_vehicle(who)):
            why.append('aboard')        # (in a cab already, or on a vehicle, §21.4)
        elif kind == 'alight' and not aboard:
            why.append('not_aboard')
        if kind == 'board' and not any(self.prev[self.ix[ld['at']]] >= 0.5 for ld in self.lift_of[lift]['landings']):
            why.append('not_at_landing')        # the cab between landings: its gates are shut (§20.10)
        if why:
            self.ev(kind, lift, person, 'refused', why, *tail)
            return 'refused'
        if kind == 'board':
            rs.append(who)
        else:
            del rs[next(k for k, r in enumerate(rs) if same_person(who, r))]
        self.quiet[lift] = self.step_no
        x = self.lift_of[lift]
        self.cur[self.ix[lift + '_load']] = float(x['person_kg']) * len(rs)
        self.ev(kind, lift, person, 'done', [], *tail)
        return 'done'

    def _authority(self, person, npc, need_auth, discipline=None, acceptor=False, work=None):
        """Whether an input by `person` lacks authority (§17.1): without staff any person is refused (free mode,
        person null); with staff, a trainee playing a person must name themself, free mode (no trainee person)
        skips the checks for inputs naming no person, and a person's role must have the authority (and for
        `accept`, the work's discipline; `done` and `return` are the acceptor's, or another's with `accept` and the
        discipline while the acceptor is off duty or absent)."""
        sr = self.staff
        if sr is None:
            return person is not None
        st = sr.st
        tr = sr.players.get(self.in_slot)      # the input's player's person (§17.13)
        if person is None:
            return not npc and tr is not None
        if not (isinstance(person, str) and person in st.person_ix):
            return True
        p = sr.people[st.person_ix[person]]
        if not npc and (tr is None or p.i != tr):
            return True
        role = st.roles[p.role]
        if need_auth is not None and need_auth not in role['authority']:     # (None: a rider's, §20.3)
            return True
        if discipline is not None and role['discipline'] != discipline:
            return True
        if acceptor:
            acc = self.acceptor.get(work)
            if acc is not None and acc != person:
                q = sr.people[st.person_ix[acc]]
                if q.on and acc not in sr.absent:
                    return True
        return False

    def _permit(self, work, action, person, dones, npc=False):
        """A permit action (§15.3), in step 1."""
        if not (isinstance(work, str) and work in self.works and isinstance(action, str)
                and action in PERMIT_ACTIONS):
            self.ev('permit', work, action, person, 'unknown', [])
            return 'unknown'
        w = self.works[work]
        iso = w.get('isolation')
        frm, to = PERMIT_ACTIONS[action]
        why = []
        from ref.plant3d_staff import PERMIT_AUTH
        if self._authority(person, npc, PERMIT_AUTH[action],
                           w['discipline'] if action in ('accept', 'done', 'return', 'handback') else None,
                           action in ('done', 'return', 'handback'), work):
            why.append('authority')
        if self.pstate[work] not in frm:
            why.append('state')
        # (a work handed back keeps its isolation, held under operations' locks, for its next permit: §15.3)
        if action == 'request' and iso is not None and self.holder[iso] is not None \
                and not (self.holder[iso] == work and self.pstate[work] == 11):
            why.append('iso_busy')
        if action == 'issue':
            from ref import plant3d_hse as HS      # REALISM.md §8.6: no issue without the work's JSA
            if HS.issue_refused(self, work):
                why.append('jsa')
        if why:
            self.ev('permit', work, action, person, 'refused', why)
            return 'refused'
        self.pstate[work] = to
        self.cur[self.ix[work + '_permit']] = float(to)
        if action == 'request':
            self.ptw_count += 1
            self.ptw[work] = f'PTW-{self.ptw_count:04d}'
            self.acceptor.pop(work, None)
            if iso is not None:
                self.holder[iso] = work
        elif action == 'accept':
            self.acceptor[work] = person
        elif action == 'done':
            dones.append(work)
            from ref import plant3d_wo as WO      # an NPC's write-up in step 3 (REALISM.md §2.20)
            WO.note_done(self, work, person, npc)
        elif action in ('cancel', 'close', 'handback') and iso is not None and self.n_locked(iso) == 0:
            self.holder[iso] = None
        if action in ('cancel', 'close', 'handback'):
            from ref import plant3d_hse as HS      # the JSA and the talk's attendance end with the permit (§8.6)
            HS.cleared(self, work)
        self.ev('permit', work, action, person, 'done', [])
        return 'done'

    def _lock(self, kind, work, point, person, vals, npc=False, reason=None, owner=NO_OWNER):
        """A lock, unlock or removal by authority (§15.1), at the start of step 3. A point holds the personal locks
        of one or more people, in the order placed (a handover's, §15.1)."""
        w = self.works.get(work) if isinstance(work, str) else None
        iso = w.get('isolation') if w else None
        valid = iso is not None and isinstance(point, int) and not isinstance(point, bool) \
            and 0 <= point < len(self.isos[iso]['points'])
        key = (iso, point) if valid else None
        held = self.locks.get(key, [])
        tail = []
        if kind == 'remove_lock':       # whose lock it was, and why it was removed
            tail = [owner if owner is not NO_OWNER else (held[0] if held else None), reason]
        if not valid or (kind == 'remove_lock' and not (isinstance(reason, str) and 1 <= len(reason) <= 200)):
            self.ev(kind, work, point, person, 'unknown', [], *tail)
            return 'unknown'
        pt = self.isos[iso]['points'][point]
        st = self.pstate[work]
        mine = any(same_person(x, person) for x in held)
        why = []
        if self._authority(person, npc, 'remove_lock' if kind == 'remove_lock' else 'lock_' + pt['kind']):
            why.append('authority')
        if kind == 'lock':
            ok = st in (2, 3) or bool(held)     # an added lock (a handover's) at any state that holds the isolation
        elif kind == 'unlock':
            ok = st in (2, 3, 7, 10, 11) or st in (4, 5, 6) and any(not same_person(x, person) for x in held)
        else:
            ok = st in (2, 3, 4, 5, 6, 7, 10, 11)
        if not ok or self.holder[iso] != work:
            why.append('state')
        if kind == 'lock':
            if mine:
                why.append('locked')
            if not held and 'safe' in pt and vals[self.ix[pt['safe']]] < 0.5:
                why.append(pt['safe'])
        elif not held:
            why.append('unlocked')
        elif kind == 'unlock' and not mine:
            why.append('owner')         # a personal lock is removed only by whoever placed it
        elif kind == 'remove_lock' and owner is not NO_OWNER and not any(same_person(x, owner) for x in held):
            why.append('unlocked')      # the person named holds no lock here
        if why:
            self.ev(kind, work, point, person, 'refused', why, *tail)
            return 'refused'
        if kind == 'lock':
            if not held:
                self.code_locks[pt['kks']] = self.code_locks.get(pt['kks'], 0) + 1
            self.locks[key] = held + [person]
        else:
            who = person if kind == 'unlock' else (owner if owner is not NO_OWNER else held[0])
            j = next(i for i, x in enumerate(held) if same_person(x, who))
            rest = held[:j] + held[j + 1:]
            if rest:
                self.locks[key] = rest
            else:
                del self.locks[key]
                self.code_locks[pt['kks']] -= 1
        k = self.n_locked(iso)
        self.cur[self.ix[iso + '_locked']] = float(k)
        self.cur[self.ix[iso + '_complete']] = 1.0 if k == len(self.isos[iso]['points']) else 0.0
        if kind != 'lock' and st in (10, 11) and k == 0:
            self.holder[iso] = None     # a cancelled or handed-back work lets its isolation go with its last lock
        self.ev(kind, work, point, person, 'done', [], *tail)
        return 'done'

    def _repair_under(self, fid, work, person):
        """The trainee's repair under a permit (§15.5), in step 1: True when it is noted for step 3."""
        w = self.works.get(work) if isinstance(work, str) else None
        f = self.faults.get(fid) if isinstance(fid, str) else None
        if w is None or f is None or 'repair' not in f or w.get('repairs') != fid:
            self.ev('repair', fid, work, person, 'unknown', [])
            return False
        why = []
        # who may: as the permit's `done` (§15.3, §17.1): the acceptor, or another with `accept` and the work's
        # discipline while they are off duty; without staff, free mode only (person null)
        if self._authority(person, False, 'accept', w['discipline'], True, work):
            why.append('authority')
        if self.pstate[work] != 5:
            why.append('state')
        iso = w.get('isolation')
        if iso is None or self.n_locked(iso) < len(self.isos[iso]['points']):
            why.append('isolation')     # a repair needs the isolation in place (2026-10-24)
        if why:
            self.ev('repair', fid, work, person, 'refused', why)
            return False
        return True

    def lock_effects(self, work, point, horizon=100, person=None, slot=0):
        """What a lock would do (§15.6): the trips and priority 1 alarms that come within `horizon` steps with the lock
        made after the inputs already queued, and not without it."""
        a, b = self.clone(), self.clone()
        a.queue.append(('lock', work, point, person) + ((slot,) if self.session else ()))
        na, nb = len(a.events), len(b.events)
        a.step(horizon)
        b.step(horizon)
        ea, eb = a.events[na:], b.events[nb:]
        lock = ([None] + [e[5] for e in ea if e[0] == self.step_no + 1 and e[1] in ('lock', 'unlock')])[-1]

        def tripped(evs):
            return {e[2] for e in evs if e[1] == 'trip'}

        def raised(evs):
            return {e[2] for e in evs if e[1] == 'alarm' and e[3] == 'active_unack'}
        ta, tb, ra, rb = tripped(ea), tripped(eb), raised(ea), raised(eb)
        return {'lock': lock, 'trips': [t['id'] for t in self.trips if t['id'] in ta and t['id'] not in tb],
                'alarms': [x['id'] for x in self.alarms if x['priority'] == 1 and x['id'] in ra and x['id'] not in rb]}

    def _enter(self, mc, to, cause):
        if cause != 'mirror' and mc['id'] in self.mirror_mc:
            return      # a mirrored machine moves with the plant's only (set_mirror)
        old = self.mstate[mc['id']]
        new = mc['_ids'].index(to)
        self.mstate[mc['id']] = new
        self.cur[self.ix[mc['id'] + '_state']] = float(new)
        self.ev('machine', mc['id'], mc['_ids'][old], to, cause)
        self._set(mc['states'][new].get('set', {}))

    def _actions(self, acts, moved):
        for a in acts:
            if 'set' in a:
                self._set(a['set'])
            else:
                mc = next(x for x in self.machines if x['id'] == a['machine'])
                self._enter(mc, a['to'], 'action')
                moved.add(mc['id'])

    def _npc_result(self, pid, r, k0):
        """An NPC's input applied: its result is the NPC's, unless a slot took the person in this step's step 1
        (§17.13): then the input is applied all the same, but nobody waits on it and its events are no step of the
        player's."""
        sr = self.staff
        pi = sr.st.person_ix[pid]
        if self.session and pi in sr.players.values():
            self.npc_evs.update(range(k0, len(self.events)))
        else:
            sr.people[pi].result = r

    def step(self, n=1):
        for _ in range(n):
            self._step()

    def _step(self):
        m = self.m
        self.step_no += 1
        self.ev_mark = len(self.events)
        prev = list(self.cur)
        self.prev = prev
        cur = self.cur
        moved = set()
        pressed = []
        asked = []
        under = {}          # fault -> the work under whose permit the trainee repairs it (§15.5)
        noted = []          # locks and unlocks, made in step 3 (§17.1)
        dones = []          # works whose permit went to done: their repairs and set in step 3
        named = {}          # fault -> the cause the instructor named for it (REALISM.md §2.6)
        j0 = self.J         # the jumps before this step's inputs (a jump's gap: wear, REALISM.md §2.2; the weather)
        wx0 = self.wx_kind if self.wx is not None else None     # the weather's kind before them (its event, §5.1)
        # 1. the trainee's inputs, in the order made, then the NPCs' made in the previous step's step 9 (§17.1)
        q, self.queue = self.queue, []
        nq, self.npc_queue = self.npc_queue, []
        self.npc_pending = len(nq)      # a jump waits for the NPCs' inputs of the step before (§17.8)
        self.npc_evs = set()
        sr = self.staff
        for npc, item in [(False, x) for x in q] + [(True, x) for x in nq]:
            slot = 0
            if self.session and not npc:
                # a session run's input: its slot last (§17.13); one without a slot does nothing, with no event
                slot, item = item[-1], item[:-1]
                if not (type(slot) is int and 0 <= slot < 8) or not item:
                    continue
            self.in_slot = slot
            kind = item[0]
            if kind == 'op':
                k0 = len(self.events)
                r = self._op(item[1:], prev, moved, npc)
                if npc:
                    self._npc_result(item[6], r, k0)
            elif kind == 'permit':
                k0 = len(self.events)
                r = self._permit(item[1], item[2], item[3], dones, npc)
                if npc:
                    self._npc_result(item[3], r, k0)
            elif kind == 'wo':
                from ref import plant3d_wo as WO      # a work order's action (REALISM.md §2.20)
                k0 = len(self.events)
                r = WO.wo_input(self, item, npc)
                if npc:
                    self._npc_result(item[3], r, k0)
            elif kind in ('issue', 'order', 'return_part'):
                from ref import plant3d_stores as SR    # the stores (REALISM.md §2.23, §2.24)
                k0 = len(self.events)
                r = {'issue': SR.issue, 'order': SR.order, 'return_part': SR.return_part}[kind](self, item, npc)
                if npc:
                    self._npc_result(item[-1], r, k0)
            elif kind in ('board', 'alight') and npc and self.session and isinstance(item[2], str) \
                    and sr.st.person_ix[item[2]] in sr.players.values():
                continue        # an NPC's board or alight made before a slot took the person: dropped (§20.10)
            elif kind in ('board', 'alight'):
                self._ride(kind, item[1], item[2], npc)
            elif kind in ('lock', 'unlock'):
                noted.append((item + (None, NO_OWNER), npc, slot))
            elif kind == 'remove_lock':
                noted.append((item[:5] + (item[5] if len(item) > 5 else NO_OWNER,), npc, slot))
            elif kind == 'release' and not self.session:
                continue        # (a session run's input: a single-player run has no slots)
            elif kind in ('role', 'release', 'task_ack', 'arrive', 'leave', 'read', 'say', 'pick', 'call', 'jump',
                          'ppe', 'zone', 'stop', 'get_on', 'drive', 'audio', 'phone', 'discuss'):
                tail = (slot,) if self.session else ()
                if sr is not None:
                    sr.t_input(item, slot)
                elif kind == 'role':
                    self.ev('role', item[1], 'refused', *tail)
                elif kind == 'release':
                    self.ev('release', None, 'refused', slot)
                elif kind == 'jump':
                    self.ev('jump', self.clock(), None, 'refused')
            elif kind in ('ack', 'shelve', 'unshelve') and item[1] not in self.astate:
                continue        # an alarm the model doesn't have: nothing happens, no event (§7.10)
            elif kind == 'ack':
                a = item[1]
                if self.astate[a] == 'active_unack':
                    self.astate[a] = 'active_ack'
                    self.ev('alarm', a, 'active_ack')
                elif self.astate[a] == 'cleared_unack':
                    self.astate[a] = 'normal'
                    self.ev('alarm', a, 'normal')
            elif kind == 'shelve':
                if not (is_num(item[2]) and 0 < item[2] < 1e6):
                    continue    # a shelving time outside (0, 10⁶) s does nothing (§7.6)
                self.shelved[item[1]] = self.step_no + steps(item[2])
                self.ev('shelve', item[1], item[2])
            elif kind == 'unshelve':
                if self.shelved.pop(item[1], None) is not None:
                    self.ev('unshelve', item[1])
            elif kind == 'fault' and len(item) > 2:
                # the instructor's fault with its hidden cause (REALISM.md §2.6): a cause the fault lacks does nothing
                f = self.faults.get(item[1]) if isinstance(item[1], str) else None
                if f is not None and any(c['id'] == item[2] for c in f.get('causes', ())):
                    self.ev('instructor', 'fault', item[1], item[2])
                    pressed.append(item[1])
                    named[item[1]] = item[2]
            elif kind == 'fault':
                if self.v2:
                    self.ev('instructor', 'fault', item[1])
                pressed.append(item[1])
            elif kind == 'tool':
                # REALISM.md §2.3: a tool taken or put back at the person's place
                from ref import plant3d_hands as H
                k0 = len(self.events)
                r = H.tool(self, item[1], item[3], item[2], npc)
                if npc:
                    self._npc_result(item[3], r, k0)
            elif kind == 'hand':
                from ref import plant3d_hands as H      # REALISM.md §2.4
                k0 = len(self.events)
                r = H.hand(self, item[1:6], npc, prev)
                if npc:
                    self._npc_result(item[5], r, k0)
            elif kind == 'slip':
                from ref import plant3d_hands as H      # an NPC's slip (REALISM.md §3.1, §2.13)
                H.slip(self, item)
            elif kind in ('jsa', 'talk'):
                from ref import plant3d_hse as HS       # REALISM.md §8.6
                k0 = len(self.events)
                r = (HS.jsa if kind == 'jsa' else HS.talk)(self, item, npc)
                if npc:
                    self._npc_result(item[-1], r, k0)
            elif kind == 'repair' and len(item) > 2:
                if self._repair_under(item[1], item[2], item[3]):
                    under[item[1]] = item[2]
            elif kind == 'repair':
                if self.v2:
                    self.ev('instructor', 'repair', item[1])
                asked.append(item[1])
            elif kind == 'weather':
                # the instructor's weather (REALISM.md §5.1): a kind of weather.json, in a scenario with weather; the
                # seeded chain goes on from it at the next hour, a script at its next entry; else nothing, no event
                if self.wx is not None and item[1] in self.wx['kinds']:
                    self.ev('instructor', 'weather', item[1])
                    self.wx_kind = self.wx['kinds'].index(item[1])
        if self.m.lifts:
            self._lift_control(prev)
        # first-out records clear when no trip of the group is latched
        for g in list(self.first_out):
            if not any(self.latched[t['id']] for t in self.trips if t.get('first_out') == g):
                del self.first_out[g]
        # 1w. the realism base (REALISM.md §2.7): the clock values at this step's clock, a jump of step 1 included;
        # then the weather (§5.1)
        self.gap = self.J - j0
        if self.world is not None:
            self._world_clock(self.clock())
            if self.wx is not None:
                from ref.plant3d_world import weather_step
                weather_step(self, self.gap, wx0)
        # 2. values, in order
        for i, fn in self.prog2:
            cur[i] = fn(cur, prev)
        # 2m. the Workshop's mirror (WORKSHOP.md §6.5, set_mirror): the plant's machine states, then its values
        if self.mirror_mc:
            for mc in self.machines:
                to = self.mirror_mc.get(mc['id'])
                if to is not None and self.mstate[mc['id']] != to:
                    self._enter(mc, mc['_ids'][to], 'mirror')
        for i, v in self.mirror_vals:
            cur[i] = v
        vals = list(cur)          # conditions in steps 3–7 read the values as step 2 left them
        # 3. the locks and unlocks noted in step 1, in the order made; the permits' automatic moves (§15.3)
        for (kind, work, point, person, reason, owner), npc, slot in noted:
            self.in_slot = slot
            k0 = len(self.events)
            r = self._lock(kind, work, point, person, vals, npc, reason, owner)
            if npc:
                self._npc_result(person, r, k0)
        for w in self.m.works:
            wid, iso = w['id'], w.get('isolation')
            k = self.n_locked(iso) if iso is not None and self.locks else 0      # (none locked: 0)
            done = iso is None or k == len(self.isos[iso]['points'])
            st, new = self.pstate[wid], None
            if st == 2 and done:
                new = 3
            elif st in (3, 4, 5) and not done:
                new = 2         # (4, 5: a lock removed by authority suspends the work, §15.3)
            elif st == 7 and k == 0:
                new = 8
            if new is not None:
                self.pstate[wid] = new
                cur[self.ix[wid + '_permit']] = float(new)
                self.ev('permit', wid, 'auto', None, 'done', [new])
        if self.wo_ids is not None:     # work orders in progress by themselves, NPCs' write-ups (REALISM.md §2.20)
            from ref import plant3d_wo as WO
            WO.step3(self)
        # then the faults
        for fid, f in self.faults.items():
            # applied once; a repaired trainer's fault can be pressed again (§7.8)
            if fid in self.faults_done and not (fid in self.faults_fixed and 'when' not in f):
                continue
            if 'when' in f:
                w = f['when']
                hit = vals[self.ix[w]] >= 0.5 if isinstance(w, str) else self.fault_cond[fid](vals, vals) >= 0.5
            else:
                hit = fid in pressed
            if hit and not self._blocked(f['set']):
                self.faults_done.add(fid)
                self.faults_fixed.discard(fid)
                self._set(f['set'])
                self.ev('fault', fid)
                if 'causes' in f:
                    from ref import plant3d_hands as H      # its hidden cause (REALISM.md §2.6)
                    H.draw_cause(self, fid, f, vals, named.get(fid) if 'when' not in f else None)
        # then the repairs asked, in the scenario's order: a fault applied and not repaired since, with a `repair`; one
        # under a permit (§15.5) writes as its work
        for fid, f in self.faults.items():
            wid = under.get(fid)
            if wid is not None and self.pstate[wid] != 5:
                wid = None      # suspended in this step's step 3 (§15.5): not made under the permit
                if fid not in asked:
                    continue
            if (fid in asked or wid is not None) and 'repair' in f and fid in self.faults_done \
                    and fid not in self.faults_fixed and not self._blocked(f['repair'], wid):
                if 'causes' in f:
                    # REALISM.md §2.6: the cause's repair too; under a permit only when the work cures that cause
                    from ref import plant3d_hands as H
                    if fid not in asked and not H.cures(self, wid, fid, vals) or H.blocked(self, fid, f, wid):
                        continue
                    self.faults_fixed.add(fid)
                    H.do_repair(self, fid, f, wid)
                    self.ev('repair', fid)
                    continue
                self.faults_fixed.add(fid)
                self._set(f['repair'], wid)
                self.ev('repair', fid)
        # then the works whose permit went to done, in the order of their `done`: the fault they repair, their set
        for wid in dones:
            w = self.works[wid]
            fid = w.get('repairs')
            f = self.faults.get(fid)
            iso = w.get('isolation')
            whole = iso is None or self.n_locked(iso) == len(self.isos[iso]['points'])
            if f is not None and 'repair' in f and fid in self.faults_done and fid not in self.faults_fixed \
                    and whole and not self._blocked(f['repair'], wid):
                if 'causes' in f:
                    from ref import plant3d_hands as H      # REALISM.md §2.6: cured only when it cures the cause
                    if H.cures(self, wid, fid, vals) and not H.blocked(self, fid, f, wid):
                        self.faults_fixed.add(fid)
                        H.do_repair(self, fid, f, wid)
                        self.ev('repair', fid)
                else:
                    self.faults_fixed.add(fid)
                    self._set(f['repair'], wid)
                    self.ev('repair', fid)
            self._set(w.get('set', {}), wid)
        # then the renewals (REALISM.md §2.2, §2.7) of the works whose permit went to done, in the order of their
        # `done`: each wear value set to 0, under the rule of their repairs (the isolation complete after this step's
        # locks); no state is written, so no lock skips a part of it
        for wid in dones:
            w = self.works[wid]
            if 'renews' in w and self.n_locked(w['isolation']) == len(self.isos[w['isolation']]['points']):
                for name in w['renews']:
                    cur[self.ix[name]] = 0.0
        # then the hand actions whose minutes end (REALISM.md §2.4, §2.13)
        if self.busy:
            from ref import plant3d_hands as H
            H.end_hands(self, self.gap > 0)
        # then the deliveries whose clock time is reached (REALISM.md §2.7, §2.23)
        if self.stores is not None:
            from ref import plant3d_stores as SR
            SR.deliveries(self)
        # then the lab's results whose clock time is reached (REALISM.md §2.19)
        if self.lab_nodes:
            from ref import plant3d_hands as H
            H.lab_results(self)
        # 4. interlocks on a rising edge
        for x, wi in self.il_prog:
            now = vals[wi] >= 0.5
            if now and not self.il_prev[x['id']]:
                self.ev('interlock', x['id'])
                self._actions(x['do'], moved)
            self.il_prev[x['id']] = now
        # 5. machines: at most one move each, by the first true next
        for mc, nexts in self.mc_prog:
            if mc['id'] in moved:
                continue
            for c, to in nexts[self.mstate[mc['id']]]:
                if vals[c] >= 0.5:
                    self._enter(mc, to, 'next')
                    moved.add(mc['id'])
                    break
        # 6. trips (none while the Workshop's mirror holds a machine: the plant's protection moves it, set_mirror)
        for t, wi, nd in (() if self.mirror_mc else self.trip_prog):
            tid = t['id']
            if self.latched[tid]:
                continue
            if vals[wi] >= 0.5:
                self.trip_count[tid] += 1
            else:
                self.trip_count[tid] = 0
            if self.trip_count[tid] >= nd:
                self.latched[tid] = True
                cur[self.ix[tid + '_latched']] = 1.0
                g = t.get('first_out')
                # first out: no other trip of its group is latched (also one a scenario started latched, §7.5)
                first = bool(g) and not any(self.latched[x['id']] for x in self.trips
                                            if x.get('first_out') == g and x['id'] != tid)
                if first:
                    self.first_out[g] = tid
                self.ev('trip', tid, first)
                self._actions(t['do'], set())
        # 7. alarms
        code_locks, shelved, acount = self.code_locks, self.shelved, self.acount
        for aid, kks, wi, si, ci, nd in self.alarm_prog:
            sup = si is not None and vals[si] >= 0.5 or bool(code_locks) and bool(code_locks.get(kks))
            if aid in shelved and shelved[aid] <= self.step_no:
                del shelved[aid]
                self.ev('unshelve', aid)
            if sup or aid in shelved:
                acount[aid] = 0
                continue
            on = vals[wi] >= 0.5
            acount[aid] = acount[aid] + 1 if on else 0
            active = acount[aid] >= nd
            clear = vals[ci] >= 0.5 if ci is not None else not on
            s = self.astate[aid]
            new = s
            if s == 'normal' and active:
                new = 'active_unack'
            elif s == 'active_unack' and clear:
                new = 'cleared_unack'
            elif s == 'active_ack' and clear:
                new = 'normal'
            elif s == 'cleared_unack' and active:
                new = 'active_unack'
            if new != s:
                self.astate[aid] = new
                self.ev('alarm', aid, new)
        # 9. the staff (§17): they read this step's values and events and write nothing but next step's inputs
        if sr is not None:
            sr.step()

    def _op(self, item, prev, moved, npc=False):
        kks, do, value, trip = item[:4]
        v2 = len(item) == 6         # a version 2 op: where it is made and by whom (§17.1)
        tail = list(item[4:]) if v2 else []
        o = self.m.op_keys.get((kks, do, trip)) if isinstance(kks, str) and isinstance(do, str) and \
            (trip is None or isinstance(trip, str)) else None
        if o is None:
            self.ev('op', kks, do, 'unknown', [], *tail)
            return 'unknown'
        failed = []
        if v2:
            where, person = item[4], item[5]
            if where not in o['where']:
                failed.append('where')
            elif self._authority(person, npc, None if (kks, do) in self.lift_ops else 'operate_' + where):
                # (a lift's controls need no role authority: anyone on site may ride, §20.3)
                failed.append('authority')
            if where == 'hart' and 'hart' in o:
                # REALISM.md §2.5: a communicator carried and connected (its state as the step before left it)
                from ref import plant3d_hands as H
                if not (isinstance(person, str) and H.carries_kind(self, person, 'communicator')) \
                        or prev[self.ix[o['hart']]] < 0.5:
                    failed.append('hart')
        elif self.staff is not None and self.staff.players.get(self.in_slot) is not None and not npc:
            failed.append('authority')      # a trainee playing a person names where and who (§17.1)
        failed += [nd[0] for nd in o.get('needs', []) if prev[self.ix[nd[0]]] < 0.5]
        if 'machine' in o:
            mc = next(x for x in self.machines if x['id'] == o['machine'])
            spec = mc['commands'][do]
            here = mc['_ids'][self.mstate[mc['id']]]
            if spec['from'] != '*' and here not in spec['from']:
                failed.append(f'{mc["id"]}_state')
        if do == 'reset' and 'machine' not in o:
            t = next(x for x in self.trips if x['id'] == trip)
            if not self.latched[trip]:
                failed.append(f'{trip}_latched')
            elif prev[self.ix[t['when']]] >= 0.5:
                failed.append(t['when'])
        if do == 'set' and 'machine' not in o:
            if value is None or not (o['range'][0] <= value <= o['range'][1]):
                failed.append(o['input'])
        locks = self.locking(kks)
        under = None            # REALISM.md §2.15: a HART op under the work's own accepted permit
        if locks and v2 and item[4] == 'hart' and 'hart' in o and do != 'reset':     # (a reset waits for the unlock)
            from ref import plant3d_hands as H
            under = H.hart_permit(self, kks, locks, item[5], npc)
            if under is not None:
                locks = []
        failed += [x + '_locked' for x in locks]       # a locked code refuses every op (§15.1)
        if failed:
            self.ev('op', kks, do, 'refused', failed, *tail)
            return 'refused'
        self.ev('op', kks, do, 'done', [], *tail)
        if do == 'set' and 'machine' not in o:
            self._write(self.ix[o['input']], float(value), under)
        if do == 'reset' and 'machine' not in o:
            self.latched[trip] = False
            self.trip_count[trip] = 0
            self.cur[self.ix[trip + '_latched']] = 0.0
        self._set(o.get('set', {}), under)
        if 'machine' in o:
            mc = next(x for x in self.machines if x['id'] == o['machine'])
            self._enter(mc, mc['commands'][do]['to'], 'command')
            moved.add(mc['id'])
        lc = self.lift_ctl.get((kks, do))
        if lc is not None:              # a landing's call or the cab's send: the lift remembers it (§20.1)
            k, i = lc
            if i is None:
                i = min(max(math.floor(value), 0), len(self.m.lifts[k]['landings']) - 1)
            self.lift_calls[k] |= 1 << i
        return 'done'

    def _lift_control(self, prev):
        """Each lift's collective control (§20.1), at the end of step 1: the cab's target from the calls remembered,
        read against the values as the step before left them; the target written as the lift's ops write it."""
        for k, x in enumerate(self.m.lifts):
            lds = x['landings']
            n = len(lds)
            ti = self.ix[x['target']]
            goal = min(max(math.floor(prev[ti]), 0), n - 1)
            calls, d = self.lift_calls[k], self.lift_dir[k]
            if prev[self.ix[x['ready']]] < 0.5:
                calls = 0               # a lift not ready forgets its calls (it goes on to its target when ready)
            else:
                c = next((i for i, ld in enumerate(lds) if prev[self.ix[ld['at']]] >= 0.5), None)
                if c is not None:       # standing at a landing
                    if calls >> c & 1:  # called here: served (it stays, for the gate)
                        calls &= ~(1 << c)
                        goal = c
                        self.lift_dwell[k] = self.step_no + LIFT_DWELL
                    elif self.step_no < self.lift_dwell[k]:
                        goal = c
                    elif not calls:
                        goal, d = c, 0
                    else:
                        up = [i for i in range(c + 1, n) if calls >> i & 1]
                        down = [i for i in range(c - 1, -1, -1) if calls >> i & 1]
                        if not (d == 1 and up or d == -1 and down):     # nothing ahead: the nearest way, up on a tie
                            d = 1 if up and (not down or lds[up[0]]['z'] - lds[c]['z']
                                             <= lds[c]['z'] - lds[down[0]]['z']) else -1
                        goal = up[0] if d == 1 else down[0]
                elif d != 0:            # travelling: a call far enough ahead and short of the target is taken on the way
                    z = prev[self.ix[x['z']]]
                    for i in (range(n) if d == 1 else range(n - 1, -1, -1)):
                        if calls >> i & 1 and (lds[i]['z'] - z) * d >= LIFT_AHEAD \
                                and (lds[goal]['z'] - lds[i]['z']) * d > 0:
                            goal = i
                            break
            self.lift_calls[k], self.lift_dir[k] = calls, d
            self._write(ti, float(goal))

    # --- what the vectors compare (§12)
    def fast_forward(self):
        """§7.9, and with a trainee's person no task given to them since their last task_ack (§17.6); in a session run, none
        given to any player's person since their own (§17.13)."""
        sr = self.staff
        return self.ff_model() and (sr is None or sr.unacked == 0)

    def ff_model(self):
        """§7.9: no unacknowledged alarm, no active priority 1 alarm, no machine in a watched state."""
        for a in self.alarms:
            s = self.astate[a['id']]
            if a['id'] in self.shelved:
                continue
            if s in ('active_unack', 'cleared_unack'):
                return False
            if a['priority'] == 1 and s in ('active_unack', 'active_ack'):
                return False
        for mc in self.machines:
            if mc['states'][self.mstate[mc['id']]].get('watch', True):
                return False
        return True

    def digest(self):
        """The state digest (§17.14): SHA-256 over the tag, the values' doubles and the Godot Variant encoding of
        digest_tree(), as the app's engine makes it (apps/plant3d/sim/engine.gd digest)."""
        import hashlib, struct
        from ref.godot_variant import encode
        h = hashlib.sha256(b'wdp-digest-1\n')
        h.update(struct.pack('<%dd' % self.n, *self.cur[:self.n]))
        h.update(encode(self.digest_tree()))
        return h.hexdigest()

    def digest_tree(self):
        from ref.godot_variant import Packed, PACKED_BYTE, PACKED_INT32, PACKED_INT64
        from ref import plant3d_hands as H
        from ref import plant3d_hse as HS
        from ref import plant3d_wo as WO
        from ref import plant3d_stores as SR
        m = self.m
        work_ix = {w['id']: k for k, w in enumerate(m.works)}
        locks = [[k, p, list(self.locks[(x['id'], p)])] for k, x in enumerate(m.isolations)
                 for p in range(len(x['points'])) if (x['id'], p) in self.locks]
        mem = [c for v in self.mem.values() for c in v]
        return [self.step_no, Packed(PACKED_INT64, mem),
                Packed(PACKED_INT32, [self.mstate[mc['id']] for mc in self.machines]),
                Packed(PACKED_BYTE, [1 if self.latched[t['id']] else 0 for t in self.trips]),
                Packed(PACKED_INT64, [self.trip_count[t['id']] for t in self.trips]),
                [[g, t] for g, t in sorted(self.first_out.items())],
                '|'.join(self.astate[a['id']] for a in self.alarms),
                Packed(PACKED_INT64, [self.acount[a['id']] for a in self.alarms]),
                Packed(PACKED_INT64, [self.shelved.get(a['id'], -1) for a in self.alarms]),
                Packed(PACKED_BYTE, [1 if self.il_prev[x['id']] else 0 for x in m.interlocks]),
                sorted(self.faults_done), sorted(self.faults_fixed),
                Packed(PACKED_INT32, [self.pstate[w['id']] for w in m.works]),
                [[k, v] for k, v in sorted(self.ptw.items())], self.ptw_count,
                [[k, v] for k, v in sorted(self.acceptor.items())],
                Packed(PACKED_INT32, [work_ix[self.holder[x['id']]] if self.holder[x['id']] is not None else -1
                                      for x in m.isolations]),
                locks, self.staff.digest_tree() if self.staff is not None else None] + \
            ([[list(self.riders[x['id']]) for x in m.lifts],
              Packed(PACKED_INT64, [self.quiet[x['id']] for x in m.lifts]),
              Packed(PACKED_INT64, self.lift_calls), Packed(PACKED_INT32, self.lift_dir),
              Packed(PACKED_INT64, self.lift_dwell)] if m.lifts else []) + \
            ([Packed(PACKED_INT64, [self.wx_kind, self.wx_s])] if self.wx is not None else []) + \
            ([H.digest_part(self)] if self.hw else []) + \
            ([H.lab_digest(self)] if self.lab_nodes else []) + \
            ([HS.digest_part(self)] if self.hse is not None else []) + \
            ([WO.digest_part(self)] if self.wo_ids is not None else []) + \
            ([SR.digest_part(self)] if self.stores is not None else [])

    def snapshot(self, values=True):
        s = {'step': self.step_no,
             'machines': {mc['id']: mc['_ids'][self.mstate[mc['id']]] for mc in self.machines},
             'tripped': sorted(t for t, v in self.latched.items() if v),
             'first_out': dict(sorted(self.first_out.items())),
             'alarms': {a: s for a, s in self.astate.items() if s != 'normal'},
             'shelved': sorted(self.shelved),
             'fast_forward': self.fast_forward()}
        if self.v2:
            s['permits'] = {w['id']: self.pstate[w['id']] for w in self.m.works if self.pstate[w['id']]}
            s['ptw'] = {w['id']: self.ptw[w['id']] for w in self.m.works if w['id'] in self.ptw}
            s['locked'] = [[x['id'], p] for x in self.m.isolations for p in range(len(x['points']))
                           if (x['id'], p) in self.locks]
            if self.m.lifts:
                s['riders'] = {x['id']: list(self.riders[x['id']]) for x in self.m.lifts}
                s['calls'] = {x['id']: [i for i in range(len(x['landings'])) if self.lift_calls[k] >> i & 1]
                              for k, x in enumerate(self.m.lifts)}
        if self.staff is not None:
            s['clock'] = self.clock()
            s['people'] = self.staff.snap()
            s['worn'], s['acts'] = self.staff.snap_acts()
            s['vehicles'] = self.staff.snap_vehicles()
            if self.staff.st.audio is not None:     # REALISM.md §8.5
                s['audio'] = self.staff.snap_audio()
            if self.staff.st.discuss is not None:   # REALISM.md §6.3.1
                from ref import plant3d_discuss as DC
                s['discussions'] = DC.snapshot_part(self.staff)
            s['unacked'] = self.staff.unacked
            if self.session:
                sr = self.staff
                s['players'] = [[k, sr.people[sr.players[k]].id, sr.acks.get(k, 0)] for k in sorted(sr.players)]
        if self.hw:
            from ref import plant3d_hands as H      # REALISM.md §2.13
            H.snapshot_part(self, s)
        if self.lab_nodes:
            from ref import plant3d_hands as H      # REALISM.md §2.19
            H.lab_snapshot(self, s)
        if self.hse is not None:
            from ref import plant3d_hse as HS       # REALISM.md §8.6
            HS.snapshot_part(self, s)
        if self.wo_ids is not None:
            from ref import plant3d_wo as WO        # REALISM.md §2.20
            WO.snapshot_part(self, s)
        if self.stores is not None:
            from ref import plant3d_stores as SR    # REALISM.md §2.23
            SR.snapshot_part(self, s)
        if values:
            s['values'] = {n: self.cur[i] for i, n in enumerate(self.names)}
        return s


# ---------------------------------------------------------------- procedures in the model alone (0054 §10)

class Recorder(Engine):
    """An engine that records every trainee input with the step it takes effect in (the vectors' `input`)."""

    def __init__(self, b, scenario, session=False):
        super().__init__(b, scenario, session)
        self.inputs = []

    def _q(self, item, slot=None):
        super()._q(item, slot)
        self.inputs.append([self.step_no + 1] + list(self.queue[-1]))

    def clone(self):
        c = super().clone()
        c.inputs = list(self.inputs)
        return c


def run_procedure(b, pid, limit_s=3600, eng=None, until_step=None, on_step=None):
    """Runs a procedure as a trainee who does exactly what each step says: its ops at once (in order), then model
    steps until the step's `done` value is true (or one step when it has none). Returns (engine, log) where log
    lists (step id, model step at which it ended). Raises AssertionError when a step's op is refused or its `done`
    doesn't come within limit_s seconds of model time."""
    pr = b.procedures[pid]
    e = eng or Recorder(b, pr['scenario'])
    log = []
    for s in pr['steps']:
        if until_step is not None and s['id'] == until_step:
            break
        start = e.step_no
        n_ev = len(e.events)
        for d in s.get('do', []):
            e.op(d['kks'], d['do'], d.get('value'), d.get('trip'))
        e.step()
        refused = [ev for ev in e.events[n_ev:] if ev[1] == 'op' and ev[4] != 'done']
        assert not refused, f'step {s["id"]}: refused {refused}'
        if 'done' in s:
            while not e.truth(s['done']):
                assert e.step_no - start < limit_s * 10, f'step {s["id"]}: {s["done"]} not true after {limit_s} s'
                e.step()
        log.append((s['id'], e.step_no))
        if on_step:
            on_step(s['id'], e)
    return e, log


# ---------------------------------------------------------------- links into the plant (§6)

def decode(code, kks):
    """A code's decoding from the plant's tables (§6): each level's name, or None when its letters are not in the
    plant's key ("not in this plant's key")."""
    g = kks_parts(code)
    eq = None
    if g[4]:
        eq = kks['equipment'].get(g[4], kks['measurements'].get(g[4]))
    return {'unit': kks['units'].get(g[0]), 'system': kks['systems'].get(g[2]),
            'equipment': eq if g[4] else None}


CODE_ALPHABET = '0123456789ABCDEFGHJKMNPQRSTVWXYZ'   # Crockford's base32 (docs/plant3d/MULTIPLAYER.md §1.1)


def join_code(text):
    """A session's invite code as typed or linked (docs/plant3d/MULTIPLAYER.md §1.1): read as Crockford's decoding
    reads (upper and lower case alike, I and L as 1, O as 0, dashes ignored), 16 characters whose last is the first 5
    bits of SHA-256("wdp-code-v1\n" + the first 15); the code without dashes, or None."""
    s = ''
    for ch in text.upper():
        if ch == '-':
            continue
        ch = {'I': '1', 'L': '1', 'O': '0'}.get(ch, ch)
        if ch not in CODE_ALPHABET:
            return None
        s += ch
    if len(s) != 16 or CODE_ALPHABET[hashlib.sha256(('wdp-code-v1\n' + s[:15]).encode()).digest()[0] >> 3] != s[15]:
        return None
    return s


def read_link(url, b):
    """What a link opens in Walkdown Plant (§6). Returns one of
        {'open': 'kks', 'code', 'match', 'decode'}   match: 'exact', 'without_a3' (the A3 letter dropped),
                                                       'same_kind' (same system and equipment letters),
                                                       'same_equipment' (same equipment letters), or
                                                       'decode' (no equipment of that kind: code is the one asked)
        {'open': 'procedure', 'id', 'step'}             step None for the first step
        {'open': 'join', 'code'}                        a multiplayer session's invite (join_code)
        {'open': 'start'}                               anything else: the app's start, with a short message
    `decode` is always the decoding of the code asked (after cutting it to the grammar)."""
    start = {'open': 'start'}
    if not isinstance(url, str) or not url.startswith('walkdown-plant://'):
        return start
    path = url[len('walkdown-plant://'):].split('/')
    if len(path) == 2 and path[0] == 'kks' and LINK_CODE.fullmatch(path[1]):
        raw = path[1]
        asked = next((raw[:n] for n in range(len(raw), 0, -1) if KKS_RE.fullmatch(raw[:n])), None)
        if asked is None:
            return start
        codes = b.model.p.codes
        out = {'open': 'kks', 'code': asked, 'match': 'exact', 'decode': decode(asked, b.plant['kks'])}
        if asked in codes:
            return out
        g = kks_parts(asked)
        if g[6] and asked[:-1] in codes:
            return dict(out, code=asked[:-1], match='without_a3')
        # a code the plant doesn't have: the lowest code (in code order) of the same kind
        same = sorted(c for c in codes if kks_parts(c)[2] == g[2] and kks_parts(c)[4] == g[4])
        if same:
            return dict(out, code=same[0], match='same_kind')
        if g[4]:
            same = sorted(c for c in codes if kks_parts(c)[4] == g[4])
            if same:
                return dict(out, code=same[0], match='same_equipment')
        return dict(out, match='decode')
    if len(path) == 2 and path[0] == 'join' and len(path[1]) <= 24:
        code = join_code(path[1])
        if code is not None:
            return {'open': 'join', 'code': code}
    if len(path) in (2, 3) and path[0] == 'procedure' and path[1] in b.procedures:
        steps = [s['id'] for s in b.procedures[path[1]]['steps']]
        if len(path) == 2:
            return {'open': 'procedure', 'id': path[1], 'step': None}
        if path[2] in steps:
            return {'open': 'procedure', 'id': path[1], 'step': path[2]}
    return start

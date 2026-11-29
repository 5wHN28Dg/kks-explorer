"""End-to-end: the Android app (v2, Nim core) on an emulator, against the Nim server on this machine. No plant data:
the drawing is importer/tests/vectors/kkp-sample.pdf. Driven through the accessibility tree (adbui.py).
  python3 android/app2/e2e/test_app2.py APK SERVER IMPORTER [-v] [Phone.test_…]     (the three paths first, if any)
KKS_E2E_PART=1|2|3|4 runs one of the four parts (PARTS, at the end); KKS_E2E_DIAG=folder records what happened.
Needs a running emulator (adb devices); the app's data is cleared first. The emulator reaches this machine as
10.0.2.2."""
import json, os, re, shutil, signal, subprocess, sys, tempfile, time, unittest, urllib.error, urllib.request, http.cookiejar
sys.path.insert(0, os.path.dirname(__file__))
import adbui as ui  # noqa: E402

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))
APK = sys.argv[1] if len(sys.argv) > 1 else os.path.join(REPO, 'android/app2/build/outputs/apk/debug/app2-debug.apk')
SERVER = sys.argv[2] if len(sys.argv) > 2 else '/tmp/kkslinux/kks_server'
IMPORTER = sys.argv[3] if len(sys.argv) > 3 else '/tmp/kksimp/kks_import'
del sys.argv[1:4]     # what follows goes to unittest (e.g. Phone.test_flow)
PKG = 'io.github.walkdown'
# the emulator reaches this machine at 10.0.2.2; a real phone over USB uses `adb reverse` and 127.0.0.1
# (choose the phone with ANDROID_SERIAL; KKS_PHONE_HOST=127.0.0.1)
PHONE_HOST = os.environ.get('KKS_PHONE_HOST', '10.0.2.2')
# a second device of the same person, without a window (apps/gnome/e2e/progress_peer.nim, run on this machine)
PEER = os.environ.get('KKS_PEER', '/tmp/kksgnome/progress_peer')
SHOTS = os.environ.get('KKS_SHOTS', os.path.expanduser('~/kks-work/shots-android'))


sys.path.append(os.path.join(REPO, 'tests'))
from e2e_server import start_listener, start_server  # noqa: E402  (the ports and the server start of every e2e suite, #155)


class Client:
    def __init__(self, base):
        self.base = base
        self.op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def req(self, m, p, body=None, raw=None, ctype='application/json'):
        data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
        r = urllib.request.Request(self.base + p, data=data, method=m, headers={'Content-Type': ctype} if data is not None else {})
        try:
            with self.op.open(r) as resp:
                return json.loads(resp.read())
        except urllib.error.HTTPError as e:
            return {'status': e.code, 'error': e.read().decode()}


DIAG = os.environ.get('KKS_E2E_DIAG', '')      # a folder: per-test timing, the emulator's memory, the screen at a failure


def emulator_memory():
    """the emulator's cgroup (its capped scope): (bytes now, peak), or None"""
    try:
        pid = subprocess.run(['pgrep', '-f', '^/.*/qemu-system-[^ ]* -avd'], capture_output=True, text=True).stdout.split()[0]
        with open(f'/proc/{pid}/cgroup') as f:
            cg = '/sys/fs/cgroup' + f.read().strip().split('::', 1)[1]
        out = []
        for k in ('current', 'peak'):
            with open(f'{cg}/memory.{k}') as f:
                out.append(int(f.read()))
        return tuple(out)
    except (IndexError, OSError, ValueError):
        return None


def diag(line):
    if DIAG:
        os.makedirs(DIAG, exist_ok=True)
        with open(os.path.join(DIAG, 'diag.log'), 'a') as f:
            f.write(time.strftime('%H:%M:%S ') + line + '\n')


def diag_fail(text, ns):
    if not DIAG:
        return
    stamp = time.strftime('%H%M%S')
    mem = emulator_memory()
    diag(f'FAIL find {text!r} emulator={mem} -> {stamp}.png/.txt')
    with open(os.path.join(DIAG, stamp + '.txt'), 'w') as f:
        for at, screen in ui.recent:
            f.write(f'---- screen read at {at}\n' + '\n'.join(f'{n.get("bounds")} {ui.label(n)!r}' for n in screen if ui.label(n)) + '\n')
    with open(os.path.join(DIAG, stamp + '.png'), 'wb') as f:
        f.write(subprocess.run(ui.ADB + ['exec-out', 'screencap', '-p'], capture_output=True).stdout)


ui.on_fail = diag_fail


# UI/UX audit evidence (docs/UI-UX-POLICY.md §3.3): with KKS_EVIDENCE=folder, the tests that call evidence() save a
# screenshot and the screen's accessibility tree there (synthetic data only)
EVIDENCE = os.environ.get('KKS_EVIDENCE', '')


def evidence(name):
    if not EVIDENCE: return
    os.makedirs(EVIDENCE, exist_ok=True)
    land = os.environ.get('KKS_EVIDENCE_LAND')       # (the screen turned on its side for the shot, then back)
    if land:
        ui.sh('settings', 'put', 'system', 'accelerometer_rotation', '0')
        ui.sh('settings', 'put', 'system', 'user_rotation', '1')
        time.sleep(3)
    with open(os.path.join(EVIDENCE, name + '.png'), 'wb') as f:
        f.write(subprocess.run(ui.ADB + ['exec-out', 'screencap', '-p'], capture_output=True).stdout)
    ui.sh('uiautomator', 'dump', '/sdcard/ev.xml')
    with open(os.path.join(EVIDENCE, name + '.xml'), 'wb') as f:
        f.write(subprocess.run(ui.ADB + ['exec-out', 'cat', '/sdcard/ev.xml'], capture_output=True).stdout)
    if land:
        ui.sh('settings', 'put', 'system', 'user_rotation', '0')
        time.sleep(3)


class Phone(unittest.TestCase):
    def run(self, result=None):
        if not DIAG:
            return super().run(result)
        t0 = time.time()
        ui.nodes()
        dump = time.time() - t0
        before = (len(result.failures) + len(result.errors), len(result.skipped)) if result else (0, 0)
        r = super().run(result)
        how = 'ok'
        if result and len(result.skipped) > before[1]:      # the test itself, or subtests of one that went on
            how = f'ok or skipped ({len(result.skipped) - before[1]} skips)'
        if result and len(result.failures) + len(result.errors) > before[0]:
            how = 'FAILED'
        mem = emulator_memory()
        diag(f'{self._testMethodName} {how} {time.time() - t0:.0f}s dump_before={dump:.2f}s fields_emptied_again={ui.retries} ' +
             (f'emulator_now={mem[0] / 2**30:.2f}G peak={mem[1] / 2**30:.2f}G' if mem else '(no emulator cgroup found)'))
        return r

    @classmethod
    def setUpClass(cls):
        subprocess.run(ui.ADB + ['uninstall', PKG], capture_output=True)   # a newer test build (test_update's 9.9.9) blocks -r
        r = subprocess.run(ui.ADB + ['install', '-t', APK], capture_output=True, text=True)
        assert 'Success' in r.stdout, 'install failed: ' + r.stdout + r.stderr

    def setUp(self):
        """every test gets a server of its own (a new plant: the manager, the sample sheet with one marked tag) and
        the app with its data cleared. Until #150 the tests shared one server, and what a test saw depended on the
        tests before it: test_coverage counted the tags test_multi had marked, and in test_hide_removed the button
        was pushed off the screen by the devices of the earlier tests' members. A server takes about a second."""
        self.dir = tempfile.mkdtemp(prefix='kks-app2-e2e-')
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)
        cfg = {'address': '127.0.0.1', 'plant_name': 'Test plant',
               'web_dir': REPO, 'data_dir': os.path.join(REPO, 'data'), 'store': os.path.join(self.dir, 'server.db'),
               'storage_key_file': os.path.join(self.dir, 'storage.key'), 'plant_dir': os.path.join(self.dir, 'plant-data'),
               'backup_dir': os.path.join(self.dir, 'backups'), 'importer': IMPORTER,
               'glyphs': os.path.join(REPO, 'importer', 'fontlib.kgl')}
        self.server, setup = start_server(SERVER, self.dir, cfg, sync=True)
        self.addCleanup(self.stop_server)
        self.port, self.sport = cfg['port'], cfg['sync_port']
        self.base = f'http://127.0.0.1:{self.port}'
        self.boss = Client(self.base)
        assert self.boss.req('POST', '/api/setup', {'token': setup, 'username': 'boss', 'password': 'a long password',
                                                    'full_name': 'The Manager', 'position': 'Plant manager'}).get('ok')
        self.import_sheet('sample', 'Sample sheet')
        r = self.boss.req('POST', '/api/submit', {'kind': 'tag_add', 'payload': {'sheet': 'sample', 'bbox': [400, 300, 520, 360],
                                                  'kks': '11LAB70AA500', 'isa': '', 'note': ''}})
        assert r.get('status') == 'approved', r
        if PHONE_HOST == '127.0.0.1':
            ui.adb('reverse', f'tcp:{self.sport}', f'tcp:{self.sport}')
            self.addCleanup(ui.adb, 'reverse', '--remove', f'tcp:{self.sport}')
        self.addCleanup(ui.sh, 'am', 'force-stop', PKG)      # before the server goes (cleanups run last first)
        ui.fresh_app(PKG)
        time.sleep(3)

    def import_sheet(self, sid, name):
        """the sample drawing as a sheet of the test plant"""
        with open(os.path.join(REPO, 'importer', 'tests', 'vectors', 'kkp-sample.pdf'), 'rb') as f:
            pdf = f.read()
        assert self.boss.req('POST', f'/api/sheets/import?id={sid}&name={name.replace(" ", "%20")}', raw=pdf, ctype='application/pdf').get('ok')
        for _ in range(300):
            job = self.boss.req('GET', '/api/sheets/job')['job']
            if job['state'] != 'running':
                break
            time.sleep(0.2)
        assert job['state'] == 'done', job['log']

    def stop_server(self):
        self.server.terminate()
        try:
            self.server.wait(5)
        except subprocess.TimeoutExpired:
            self.server.kill()
            self.server.wait(5)
        self.server.stdout.close()

    def wait_server(self, cond, what, tries=40):
        for _ in range(tries):
            v = cond()
            if v:
                return v
            time.sleep(0.5)
        self.fail(what)

    # ---- helpers for the 2026-10-08 requests' tests
    def join(self, user='boss', pw='a long password'):
        ui.tap('Join through a server', exact=True)
        ui.find("Forgot your password? Ask your plant's manager for a password link")   # the way back in (#449)
        ui.type_into('Server address', f'{PHONE_HOST}:{self.sport}')
        ui.type_into('Username', user)
        ui.type_into('Password', pw)
        ui.tap('Join', exact=True)
        ui.find('Sample sheet', timeout=40)

    def leave(self, user='boss'):
        """remove this phone's device on the server and start the app fresh (to join again, or as someone else). The
        manager's password goes with it: the server asks for it when the device is the manager's own."""
        model = ui.sh('getprop', 'ro.product.model').strip()
        for d in self.boss.req('GET', '/api/devices?show_hidden=1')['all']:
            if d['username'] == user and d['label'] == model and not d['revoked']:
                r = self.boss.req('POST', '/api/devices/revoke', {'device': d['device'], 'password': 'a long password'})
                assert r.get('ok'), r      # (a refusal would show later, as a join that finds the old device)
        ui.fresh_app(PKG)
        time.sleep(3)

    def member(self, username, full_name, pw):
        """a member with a password on the server"""
        r = self.boss.req('POST', '/api/users', {'username': username, 'full_name': full_name, 'position': 'Technician', 'role': 'user'})
        Client(self.base).req('POST', '/api/password-reset', {'token': r['link'].split('#reset=')[1], 'password': pw})
        c = Client(self.base)
        c.req('POST', '/api/login', {'username': username, 'password': pw})
        return c

    @staticmethod
    def jxl(tag):
        """a stand-in photo: the JPEG XL signature (the server stores JXL only) and some bytes, a different blob per tag"""
        import base64
        return 'data:image/jxl;base64,' + base64.b64encode(b'\xff\x0a' + tag.encode() * 8).decode()

    @staticmethod
    def allow_camera():
        """the camera permission's question, when it comes: it can take a moment after the tap (a look straight after
        it missed it, and the camera never opened: test_multi_across, 2026-10-14)"""
        for _ in range(8):           # (no question once granted: the camera app is then up, and the callers wait for it)
            if ui.present('WHILE USING THE APP', exact=True):
                ui.tap('WHILE USING THE APP', exact=True)
                return
            time.sleep(0.5)

    def open_tag(self, code='11LAB70AA500'):
        ui.type_into('Search KKS or description', code[2:])
        ui.tap(code, exact=True)
        ui.find('Feed water piping system', timeout=10)

    def test_course_figures(self):
        """A figure in a course is as wide as the phone and can be enlarged (the user, 2026-10-13): a double tap
        enlarges it where it is, the button opens it over the whole screen, where it goes on playing and Back closes
        it; at fit a drag over it still scrolls the page. And what else changed in the course pages that day: a
        question's heading as written ("mA", not "MA"), a number on one line with its unit, and the test's result
        line before anything is answered. (The Contents sheet's last row above the navigation bar is only guarded:
        it was reported under it, and stands above it on the emulator before and after.)"""
        import collections, io
        from PIL import Image
        os.makedirs(SHOTS, exist_ok=True)
        ui.sh('wm', 'size', 'reset')         # (a run that was killed with its low window on, or turned)
        ui.sh('settings', 'put', 'system', 'user_rotation', '0')
        ui.tap('Join through a server', exact=True)
        ui.type_into('Server address', f'{PHONE_HOST}:{self.sport}')
        ui.type_into('Username', 'boss')
        ui.type_into('Password', 'a long password')
        ui.tap('Join', exact=True)
        ui.find('Sample sheet', timeout=40)
        ui.tap('Learning', exact=True)
        size = re.findall(r'(\d+)x(\d+)', ui.sh('wm', 'size'))[-1]
        w, h = int(size[0]), int(size[1])

        def box(n):
            return [int(v) for v in re.findall(r'\d+', n.get('bounds'))]

        def shot(name):
            im = Image.open(io.BytesIO(subprocess.run(ui.ADB + ['exec-out', 'screencap', '-p'], capture_output=True).stdout)).convert('RGB')
            im.save(os.path.join(SHOTS, name))
            return im

        def stroke(im, b):
            """How thick the figure's lines and letters are drawn inside `b`: the median length of the runs of
            pixels that are not the background, along the rows and the columns. Enlarged k times, it is k times
            that."""
            crop = im.crop((b[0] + 4, b[1] + 4, b[2] - 4, b[3] - 4))
            cw, ch = crop.size
            px = list(crop.get_flattened_data()) if hasattr(Image.Image, 'get_flattened_data') else list(crop.getdata())
            back = collections.Counter(px[::7]).most_common(1)[0][0]
            ink = [sum(abs(c - d) for c, d in zip(p, back)) > 90 for p in px]
            runs = []
            for line in ([ink[y * cw:(y + 1) * cw] for y in range(0, ch, 2)] + [ink[x::cw] for x in range(0, cw, 2)]):
                n = 0
                for v in line + [False]:
                    if v:
                        n += 1
                    elif n:
                        runs.append(n)
                        n = 0
            self.assertGreater(len(runs), 200, 'nothing is drawn in the figure')
            runs.sort()
            return runs[len(runs) // 2]

        def twinned(im, b):
            """The share of the figure's pixel rows in `b` that are the same as the row above or below them, of
            those with something drawn in them. In a bitmap made for a lower box and stretched into this one every
            row has a twin (0.6 and more); in a picture drawn for this box only where nothing slants or curves (0.15)."""
            crop = im.crop((b[0] + 4, b[1] + 4, b[2] - 4, b[3] - 4))
            cw, ch = crop.size
            data = crop.tobytes()
            rows = [data[y * cw * 3:(y + 1) * cw * 3] for y in range(ch)]
            drawn = [y for y in range(1, ch - 1) if rows[y] != rows[y][:3] * cw]
            self.assertGreater(len(drawn), 100, 'nothing is drawn in the figure')
            return sum(rows[y] == rows[y - 1] or rows[y] == rows[y + 1] for y in drawn) / len(drawn)

        def double_tap(x, y, name, b, done):
            """two taps, until the figure in `b` is drawn as `done` says (each tap is a process of its own on the
            phone, and how far apart the two land varies); the screenshot and its stroke"""
            for _ in range(3):
                ui.sh('sh', '-c', f'"input tap {x} {y} & sleep 0.12; input tap {x} {y}; wait"')
                for _ in range(2):           # (looked at twice before tapping again: a pair that did land, but
                    time.sleep(1.5)          # was not drawn yet, would be undone by the next pair)
                    got = stroke(shot(name), b)
                    if done(got):
                        return got
            return got

        def press(b):
            ui.sh('input', 'tap', str((b[0] + b[2]) // 2), str((b[1] + b[3]) // 2))

        def hold_figures(on):
            return ui.adb('shell', 'am', 'broadcast', '-a', 'kks.explorer.DEBUG_FIGURE', '-p', PKG, '--ez', 'hold', 'true' if on else 'false')
        self.addCleanup(ui.sh, 'wm', 'size', 'reset')
        with self.subTest('a figure can be enlarged'):      # (the checks after it are run whatever this one finds)
            # --- a figure (the gate valve: animated, with a slider that moves by itself)
            ui.tap('Rumaila Plant Foundations', exact=True, timeout=15)
            ui.tap('Contents', exact=True, timeout=15)
            ui.scroll_to('6 · Valves & pumps', exact=True)
            # The figure opened over the whole screen before the core has made it (the core takes a few ms: the
            # debug build's hook holds it back): it is drawn there once it is made. It stayed empty, with no
            # controls: its row had asked for it and no longer showed it.
            hook = hold_figures(True)
            self.addCleanup(hold_figures, False)
            ui.tap('6 · Valves & pumps', exact=True)
            ui.scroll_to('Gate valve cutaway. ', tries=30)
            with self.subTest('a figure enlarged before the core has made it'):
                self.assertIn('figures held: true', hook, 'this build has no DEBUG_FIGURE hook')
                press(box(ui.find('Enlarge figure: Gate valve cutaway', exact=True)))
                ui.find('Close figure', exact=True, timeout=10)
                self.assertFalse(ui.present('Play', exact=True) or ui.present('Pause', exact=True), 'the figure was made while held back')
                hold_figures(False)
                for _ in range(8):
                    if ui.present('Play', exact=True) or ui.present('Pause', exact=True):
                        break
                    time.sleep(1)
                else:
                    shot('figure-0-early.png')
                    self.fail('the figure enlarged before it was made stayed empty')
                time.sleep(1)
                stroke(shot('figure-0-early.png'), box(ui.find('Gate valve cutaway. ')))      # (something is drawn)
            hold_figures(False)
            if ui.present('Close figure', exact=True):
                ui.sh('input', 'keyevent', '4')
                time.sleep(1.5)
            with open(os.path.join(REPO, 'data', 'courses', 'fnd.json'), encoding='utf-8') as f:
                gate = json.load(f)['figures']['gate']
            def control(name, below):
                """the figure's own button of this name: the first one under its picture (the page has more figures)"""
                under = sorted((box(n) for n in ui.nodes() if ui.label(n) == name and box(n)[1] >= below - 4), key=lambda b: b[1])
                return under[0] if under else None

            for _ in range(12):                  # all of it on screen, with its controls
                fb = [box(n) for n in ui.nodes() if ui.label(n).startswith('Gate valve cutaway. ')]
                if fb and (fb[0][3] - fb[0][1]) >= (fb[0][2] - fb[0][0]) * gate['h'] / gate['w'] - 4 and \
                   (control('Pause', fb[0][3]) or control('Play', fb[0][3])):
                    break
                ui.sh('input', 'swipe', str(w // 2), str(int(h * 0.7)), str(w // 2), str(int(h * 0.6)), '1500')
                time.sleep(0.5)
            fig = box(ui.find('Gate valve cutaway. '))
            if control('Pause', fig[3]):         # a still picture to measure (with animations off it starts paused)
                press(control('Pause', fig[3]))
            for _ in range(20):
                if control('Play', fig[3]):
                    break
                time.sleep(0.5)
            self.assertTrue(control('Play', fig[3]), 'the figure did not pause')
            time.sleep(1)
            fig = box(ui.find('Gate valve cutaway. '))
            self.assertLess(fig[2] - fig[0], w, 'the figure is wider than the screen')
            self.assertGreater(fig[2] - fig[0], w * 0.7)
            fit = stroke(shot('figure-1-fit.png'), fig)
            cx, cy = (fig[0] + fig[2]) // 2, (fig[1] + fig[3]) // 2
            # at fit, a drag that starts on the figure scrolls the page
            ui.sh('input', 'swipe', str(cx), str(cy), str(cx), str(cy - int(h * 0.1)), '1200')
            time.sleep(1)
            moved = box(ui.find('Gate valve cutaway. '))
            with self.subTest('a drag over a fitted figure scrolls the page'):
                self.assertLess(moved[1], fig[1] - h * 0.04, f'the figure stayed at {moved[1]} (it was at {fig[1]})')
            for _ in range(4):               # (all of it still on screen: under the top bar its box is cut)
                if moved[3] - moved[1] >= fig[3] - fig[1] - 2:
                    break
                ui.sh('input', 'swipe', str(w // 2), str(int(h * 0.80)), str(w // 2), str(int(h * 0.84)), '1500')
                time.sleep(1)
                moved = box(ui.find('Gate valve cutaway. '))
            self.assertGreaterEqual(moved[3] - moved[1], fig[3] - fig[1] - 2, 'the figure is not whole on screen')
            fig = moved
            cx, cy = (fig[0] + fig[2]) // 2, (fig[1] + fig[3]) // 2
            # a double tap enlarges it in its box, another puts it back
            zoomed = double_tap(cx, cy, 'figure-2-double-tap.png', fig, lambda v: v >= fit * 1.6)
            with self.subTest('a double tap enlarges the figure where it is'):
                self.assertGreaterEqual(zoomed, fit * 1.6, f'lines and letters are {zoomed} px thick, {fit} px before')
                self.assertEqual(box(ui.find('Gate valve cutaway. ')), fig, 'the figure\'s box changed')
            # enlarged, a drag moves the figure in its box; once it is at its edge, the next drag that way is the
            # page's again (a figure as high as the screen would otherwise hold the page)
            ui.sh('input', 'swipe', str(cx), str(fig[1] + 60), str(cx), str(fig[1] + 60 + int(h * 0.3)), '1200')
            time.sleep(1)
            with self.subTest('a drag moves the enlarged figure, not the page'):
                self.assertEqual(box(ui.find('Gate valve cutaway. ')), fig, 'the page moved')
            shot('figure-2b-dragged.png')
            ui.sh('input', 'swipe', str(cx), str(cy), str(cx), str(cy + int(h * 0.06)), '1200')
            time.sleep(1)
            at_edge = box(ui.find('Gate valve cutaway. '))
            with self.subTest('at its edge, a drag over the enlarged figure scrolls the page'):
                self.assertGreater(at_edge[1], fig[1] + h * 0.02, f'the figure stayed at {at_edge[1]} (it was at {fig[1]})')
            self.assertGreaterEqual(at_edge[3] - at_edge[1], fig[3] - fig[1] - 2, 'the figure is not whole on screen')
            fig = at_edge
            cx, cy = (fig[0] + fig[2]) // 2, (fig[1] + fig[3]) // 2
            again = double_tap(cx, cy, 'figure-3-fit-again.png', fig, lambda v: abs(v - fit) <= 1)
            with self.subTest('a second double tap fits it again'):
                self.assertLessEqual(abs(again - fit), 1)
            # the button opens it over the whole screen
            ui.tap('Enlarge figure: Gate valve cutaway', exact=True)
            ui.find('Close figure', exact=True, timeout=10)
            time.sleep(1)
            full = box(ui.find('Gate valve cutaway. '))
            self.assertGreater(full[2] - full[0], fig[2] - fig[0], 'over the whole screen the figure is no wider than in the page')
            # its box is all the room there is, not the figure's shape: enlarged, it fills the screen
            self.assertGreater(full[3] - full[1], h * 0.5, 'the enlarged figure\'s box is a strip of the screen')
            whole = stroke(shot('figure-4-full.png'), full)
            self.assertGreaterEqual(whole, fit)
            large = double_tap((full[0] + full[2]) // 2, (full[1] + full[3]) // 2, 'figure-5-full-zoomed.png', full, lambda v: v >= fit * 1.6)
            with self.subTest('enlarged over the whole screen, its letters are larger'):
                self.assertGreaterEqual(large, fit * 1.6, f'lines and letters are {large} px thick, {fit} px in the page')
            # it is the same figure, and it works while enlarged: Play, and its slider moves by itself
            ui.tap('Play', exact=True)
            ui.find('Pause', exact=True, timeout=10)

            def opening():
                return next(ui.label(n) for n in ui.nodes() if ui.label(n).startswith('Opening: '))
            a = opening()
            time.sleep(1.5)
            b = opening()
            with self.subTest('the figure plays while enlarged'):
                self.assertNotEqual(a, b, 'the slider did not move while playing')
            shot('figure-6-full-playing.png')
            ui.tap('Pause', exact=True)
            ui.find('Play', exact=True, timeout=10)
            # turned on its side it stays, larger (its row leaves the page's list then: the enlarged figure went with it)
            self.addCleanup(ui.sh, 'settings', 'put', 'system', 'user_rotation', '0')
            auto = ui.sh('settings', 'get', 'system', 'accelerometer_rotation').strip()
            if auto in ('0', '1'):
                self.addCleanup(ui.sh, 'settings', 'put', 'system', 'accelerometer_rotation', auto)
            ui.sh('settings', 'put', 'system', 'accelerometer_rotation', '0')
            ui.sh('settings', 'put', 'system', 'user_rotation', '1')
            time.sleep(3)
            with self.subTest('the enlarged figure stays when the phone is turned'):
                ui.find('Close figure', exact=True, timeout=10)
                side = box(ui.find('Gate valve cutaway. '))
                shot('figure-7-full-landscape.png')
                self.assertGreater(side[2] - side[0], full[2] - full[0], 'on its side the figure is no wider than upright')
                self.assertGreaterEqual(box(ui.find('Play', exact=True))[0], side[2] - 4, 'its controls are not beside it')
            ui.sh('settings', 'put', 'system', 'user_rotation', '0')
            time.sleep(3)
            ui.find('Close figure', exact=True, timeout=10)
            # in a window wider than high (the bars taken off) but no wider than the phone (half of a split screen), the
            # picture keeps the width: the controls stood beside it and left it a quarter
            ui.sh('wm', 'size', f'{w}x{w}')
            time.sleep(3)
            with self.subTest('a low window: the picture keeps the width'):
                ui.find('Close figure', exact=True, timeout=10)
                low = box(ui.find('Gate valve cutaway. '))
                shot('figure-8-low-window.png')
                play = box(ui.find('Play', exact=True))
                self.assertGreaterEqual(play[1], low[3] - 4, 'the controls are not under the picture')
                self.assertGreater(low[2] - low[0], w * 0.4, 'the picture is a strip')
            ui.sh('wm', 'size', 'reset')
            time.sleep(3)
            ui.find('Close figure', exact=True, timeout=10)
            # Back closes it; the page is as it was
            ui.sh('input', 'keyevent', '4')
            time.sleep(1.5)
            self.assertFalse(ui.present('Close figure', exact=True), 'Back did not close the enlarged figure')
            ui.find('Contents', exact=True, timeout=10)
            ui.find('Gate valve cutaway. ')
            # The page's figure, at fit, when the phone is turned: its box grows, and it is drawn for that box. It
            # showed the bitmap made for the upright page, stretched. (Its card is first put at the top of the
            # page: the list keeps its first row where it is, and a figure further down leaves the screen.)
            with self.subTest('turned, the figure in the page is drawn for its new box'):
                top = min(box(n)[1] for n in ui.nodes() if ui.label(n) in ('Contents', 'Back')) + 130      # under the top bar
                for _ in range(5):
                    was = box(ui.find('Gate valve cutaway. '))
                    if was[1] <= top + 110:
                        break
                    ui.sh('input', 'swipe', str(w // 2), str(int(h * 0.8)), str(w // 2), str(int(h * 0.8) - min(was[1] - top - 60, int(h * 0.4))), '3000')
                    time.sleep(1)
                was = box(ui.find('Gate valve cutaway. '))
                self.assertLessEqual(was[1], top + 110, 'the figure is not at the top of the page')
                # (playing, it is drawn from its shapes, not from a bitmap, and nothing would be seen)
                self.assertTrue(control('Play', was[3]), 'the figure is not paused')
                time.sleep(2)
                shot('figure-10-page-upright.png')
                ui.sh('settings', 'put', 'system', 'user_rotation', '1')
                time.sleep(3)
                grown = box(ui.find('Gate valve cutaway. '))
                self.assertGreater(grown[2] - grown[0], (was[2] - was[0]) * 1.3, 'the figure\'s box did not grow')
                twins = twinned(shot('figure-11-page-turned.png'), grown)
                self.assertLess(twins, 0.4, f'{twins:.2f} of the picture\'s rows are the same as a row next to them')
            ui.sh('settings', 'put', 'system', 'user_rotation', '0')
            time.sleep(3)
        if ui.present('Close figure', exact=True):
            ui.sh('input', 'keyevent', '4')
            time.sleep(1.5)
        # --- the Instrumentation and control course
        ui.tap('Back', exact=True)
        ui.tap('Instrumentation and control', exact=True, timeout=15)
        # the Contents sheet's last row stands above the navigation bar
        ui.tap('Contents', exact=True, timeout=15)
        ui.find('0 · Start here', exact=True, timeout=10)
        for _ in range(6):
            ui.sh('input', 'swipe', str(w // 2), str(int(h * 0.8)), str(w // 2), str(int(h * 0.3)), '150')
        time.sleep(1.5)
        with self.subTest('the Contents sheet ends above the navigation bar'):
            last = box(ui.find('Source notes', exact=True))
            bars = re.findall(r'type=navigationBars[^\n]*?frame=\[(\d+),(\d+)\]\[(\d+),(\d+)\]', ui.sh('dumpsys', 'window'))
            self.assertTrue(bars, 'no navigation bar in dumpsys window: this check proves nothing')
            nav = [int(v) for v in bars[0]]
            shot('contents-end.png')
            self.assertGreater(nav[3] - nav[1], 0, 'no navigation bar: this check proves nothing')
            self.assertLessEqual(last[3], nav[1], f'the last row ends at {last[3]}, the navigation bar starts at {nav[1]}')
        # a question's heading is shown as written
        ui.tap('Placement test', exact=True)
        with self.subTest('a question heading as written'):
            ui.scroll_to(' · 4 · 4–20 mA', tries=40)
            shot('placement-heading.png')
            self.assertFalse(ui.present('4–20 MA'), 'a question heading in capitals')
        # a number stays on one line with its unit: no-break spaces in what the paragraph lays out
        ui.tap('Contents', exact=True)
        ui.tap('5 · Strain gauges & RTDs', exact=True)
        ui.scroll_to('a platinum element with', tries=40)
        para = ui.label(ui.find('a platinum element with'))
        shot('num-run.png')
        with self.subTest('a number with its unit'):
            self.assertIn('0.385\u00a0Ω\u00a0per\u00a0°C', para)
        # the final check before anything is answered: how many questions there are, not "0 / 0 right"
        ui.tap('Contents', exact=True)
        ui.scroll_to('Final check', exact=True)
        ui.tap('Final check', exact=True)
        ui.find('Question 1 of 20', timeout=10)
        for _ in range(6):                   # (twenty questions down, fast)
            if ui.present('Result', exact=True):
                break
            for _ in range(10):
                ui.sh('input', 'swipe', str(w // 2), str(int(h * 0.8)), str(w // 2), str(int(h * 0.2)), '120')
            time.sleep(1)
        ui.scroll_to('Result', exact=True, tries=6)
        ui.sh('input', 'swipe', str(w // 2), str(int(h * 0.7)), str(w // 2), str(int(h * 0.5)), '1500')
        time.sleep(1)
        shot('final-result.png')
        ui.find('0 / 20 answered', exact=True, timeout=5)

    def test_courses(self):
        """the JSON courses (decision 0036): Learning lists them; a course page; a figure as an image for TalkBack;
        a question answered (progress shown); an animated figure on screen"""
        ui.tap('Join through a server', exact=True)
        ui.type_into('Server address', f'{PHONE_HOST}:{self.sport}')
        ui.type_into('Username', 'boss')
        ui.type_into('Password', 'a long password')
        ui.tap('Join', exact=True)
        ui.find('Sample sheet', timeout=40)
        ui.tap('Learning', exact=True)
        ui.find('0 of 76 questions solved', timeout=15)
        ui.tap('Rumaila Plant Foundations', exact=True)
        ui.tap('Contents', exact=True, timeout=15)
        ui.tap('1 · Combined cycle', exact=True)
        ui.scroll_to('The combined cycle. Combined cycle:', tries=20)
        ui.scroll_to('Once the gas cools below HP boiling temperature')
        ui.tap('Once the gas cools below HP boiling temperature')
        ui.find('Right.', exact=True, timeout=10)
        ui.find('1 of 76 solved', exact=True, timeout=10)
        ui.tap('Contents', exact=True)
        ui.scroll_to('6 · Valves & pumps', exact=True)
        ui.tap('6 · Valves & pumps', exact=True)
        ui.scroll_to('Gate valve cutaway. ', tries=30)
        time.sleep(1.5)
        with open('/tmp/kks-android-course.png', 'wb') as f:
            f.write(subprocess.run(ui.ADB + ['exec-out', 'screencap', '-p'], capture_output=True).stdout)
        # the fourth course (Instrumentation and control) opens, and a page of it shows its figure
        ui.tap('Back', exact=True)
        ui.tap('Instrumentation and control', exact=True, timeout=15)
        ui.tap('Contents', exact=True, timeout=15)
        ui.tap('6 · Capacitive, LVDT, proximity', exact=True)
        ui.scroll_to('LVDT: core position and output. ', tries=30)

        def box(n):
            return [int(v) for v in re.findall(r'\d+', n.get('bounds'))]
        # a table column is as wide as its longest word: "Photoelectric" stays on one line, like "Capacitive" above it
        # (it was broken as "Photoelectri" / "c", 2026-10-13)
        ui.scroll_to('Photoelectric', exact=True, tries=30)
        size = re.findall(r'(\d+)x(\d+)', ui.sh('wm', 'size'))[-1]
        w, h = int(size[0]), int(size[1])
        ui.sh('input', 'swipe', str(w // 2), str(int(h * 0.7)), str(w // 2), str(int(h * 0.5)), '1500')   # clear of the bottom bar
        time.sleep(0.5)
        one, word = box(ui.find('Capacitive', exact=True)), box(ui.find('Photoelectric', exact=True))
        with self.subTest('a table column holds its longest word'):
            self.assertEqual(word[3] - word[1], one[3] - one[1], '"Photoelectric" takes more lines than "Capacitive"')
        # the previous and next buttons at the end of the page stand apart, also with two long titles
        for _ in range(12):
            ui.sh('input', 'swipe', str(w // 2), str(int(h * 0.8)), str(w // 2), str(int(h * 0.2)), '120')
        time.sleep(1.5)

        def button(text):      # the button around a label: the smallest clickable node that holds it
            t = box(ui.find(text, timeout=10))
            around = [b for b in (box(n) for n in ui.nodes() if n.get('clickable') == 'true')
                      if b[0] <= t[0] and b[1] <= t[1] and b[2] >= t[2] and b[3] >= t[3]]
            self.assertTrue(around, f'no button around {text!r}')
            return min(around, key=lambda b: (b[2] - b[0]) * (b[3] - b[1]))
        prv, nxt = button('5 · Strain gauges'), button('7 · The four')
        with self.subTest('previous and next stand apart'):
            self.assertGreaterEqual(nxt[0] - prv[2], 20, f'the previous button ends at {prv[2]}, the next one starts at {nxt[0]}')
        # The phone changes between light and dark while the app is open: the course's link takes the other palette's
        # accent (docs/COURSES.md 9.3), and the status bar's icons stand out from the new background. (The light
        # colours were used in both themes, and the bars kept the icons of the theme the app was started in.)
        import io
        from PIL import Image
        was = 'yes' if 'yes' in ui.sh('cmd', 'uimode', 'night') else 'no'
        now = 'no' if was == 'yes' else 'yes'
        self.addCleanup(ui.sh, 'cmd', 'uimode', 'night', was)
        ui.sh('cmd', 'uimode', 'night', now)
        time.sleep(2)
        ui.tap('Contents', exact=True, timeout=15)
        ui.tap('0 · Start here', exact=True)
        ui.scroll_to('Plant Foundations', tries=12)
        ui.sh('input', 'swipe', str(w // 2), str(int(h * 0.7)), str(w // 2), str(int(h * 0.5)), '1500')
        time.sleep(1)
        im = Image.open(io.BytesIO(subprocess.run(ui.ADB + ['exec-out', 'screencap', '-p'], capture_output=True).stdout)).convert('RGB')
        accents = {'yes': (0x6D, 0xAF, 0xDC), 'no': (0x1F, 0x5F, 0x8B)}
        body = list(im.crop((0, int(h * 0.12), w, int(h * 0.88))).getdata())

        def near(c):
            return sum(1 for p in body if abs(p[0] - c[0]) < 9 and abs(p[1] - c[1]) < 9 and abs(p[2] - c[2]) < 9)
        right, wrong = near(accents[now]), near(accents[was])
        with self.subTest('the link has the theme\'s accent'):
            self.assertGreater(right, 30, f'night {now}: no link in this theme\'s accent on the page ({wrong} pixels of the other theme\'s)')
            self.assertLess(wrong, right // 5, f'night {now}: {wrong} pixels of the other theme\'s accent')
        grey = im.convert('L')
        lo, hi = grey.crop((int(w * 0.02), int(h * 0.008), int(w * 0.3), int(h * 0.035))).getextrema()      # the clock, clear of the camera in the middle
        ground = grey.getpixel((int(w * 0.15), int(h * 0.045)))
        with self.subTest('the status bar follows the theme'):
            self.assertGreater(max(hi - ground, ground - lo), 100, f'night {now}: the status bar\'s icons (greys {lo} to {hi}) do not stand out from the background ({ground})')

    def peer(self, *args):
        """progress_peer: the person's other device (on this machine, next to the server)"""
        d = os.path.join(self.dir, 'peer')
        os.makedirs(d, exist_ok=True)
        r = subprocess.run([PEER, *args], env=dict(os.environ, KKS_DATA_DIR=d, KKS_STORAGE_KEY_FILE=os.path.join(d, 'key')),
                           capture_output=True, text=True, timeout=120)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return r.stdout.strip().splitlines()[-1]

    def phone_sync(self):
        ui.tap('Drawings', exact=True)
        ui.tap('Sync', exact=True, timeout=15)
        time.sleep(3)
        ui.tap('Learning', exact=True)

    def test_course_pairing(self):
        """course progress follows the person between their own devices (decision 0062): the other device saved
        progress; Learning lists it with the code both show; once both paired, the phone shows that progress, and a
        question answered on the phone reaches the other device"""
        self.member('pia', 'Pia Learner', 'pia password 1')
        qs = next(c for c in self.boss.req('GET', '/api/courses')['courses'] if c['id'] == 'fnd')['questions']
        self.assertEqual(self.peer('join', f'127.0.0.1:{self.sport}', 'pia', 'pia password 1'), 'joined')
        self.peer('save', 'fnd', 'solved', json.dumps({qs[-1]: True}))
        self.join('pia', 'pia password 1')
        ui.tap('Learning', exact=True)
        ui.find('0 of 76 questions solved', timeout=15)
        phone = None
        for _ in range(40):
            ds = json.loads(self.peer('pairing'))['devices']
            if ds:
                phone = ds[0]['device']
                break
            time.sleep(1)
        self.assertIsNotNone(phone, 'the phone never showed up on the other device')
        self.peer('pair', phone)

        def until(text, act=None, tries=12):
            """sync, Check again (and press `act` when it is there) until `text` is on the Learning page"""
            for _ in range(tries):
                if ui.present(text):
                    return
                if act and ui.present(act):
                    ui.tap(act)
                    time.sleep(2)
                    continue
                self.phone_sync()
                ui.scroll_to('Check again', exact=True, tries=12)
                ui.tap('Check again', exact=True)
                time.sleep(1)
            ui.scroll_to(text, tries=12)
        until('Waiting for the other device', act='Pair with ')   # (the button's description: "Pair with <label>")
        code = None
        for _ in range(20):
            row = json.loads(self.peer('pairing'))['devices'][0]
            if row['state'] == 'compare':
                code = row['code']
                break
            time.sleep(1)
        self.assertIsNotNone(code, 'the other device never showed a code')
        until(f'Code {code}: confirm only if')
        ui.tap('Codes match', exact=True)
        until('Paired')
        self.peer('confirm', phone, code)
        for _ in range(6):
            self.phone_sync()
            if ui.present('1 of 76 questions solved'):
                break
        ui.find('1 of 76 questions solved', timeout=10)
        # a question answered on the phone reaches the other device
        ui.tap('Rumaila Plant Foundations', exact=True)
        ui.tap('Contents', exact=True, timeout=15)
        ui.tap('1 · Combined cycle', exact=True)
        ui.scroll_to('The combined cycle. Combined cycle:', tries=20)
        ui.scroll_to('Once the gas cools below HP boiling temperature')
        ui.tap('Once the gas cools below HP boiling temperature')
        ui.find('2 of 76 solved', exact=True, timeout=10)
        ui.tap('Back', exact=True)
        solved = {}
        for _ in range(6):
            self.phone_sync()
            solved = json.loads(json.loads(self.peer('progress', 'fnd')).get('solved', '{}'))
            if len(solved) == 2:
                break
        self.assertEqual(len(solved), 2, solved)
        self.assertIn(qs[-1], solved)

    def test_multi(self):
        """one place and one note for several codes (/api/submit-many): Select tags from the ⋮ menu, two tags tapped
        and one taken by a box (hold, then drag), one unticked in the List; Place for all with a floor warns about the
        code that already has one, and the server gets a submission for exactly the codes left; Note for all appends"""
        for code, bb in (('11LAB70AA502', [1000, 300, 1120, 360]), ('11LAB70AA503', [400, 800, 520, 860]),
                         ('11LAB70AA504', [1000, 800, 1120, 860])):
            r = self.boss.req('POST', '/api/submit', {'kind': 'tag_add', 'payload': {'sheet': 'sample', 'bbox': bb, 'kks': code, 'isa': '', 'note': ''}})
            assert r.get('status') == 'approved', r
        self.boss.req('POST', '/api/submit', {'kind': 'equipment', 'payload': {'kks': '11LAB70AA500', 'changes': {'floor': '2'},
                                                                              'base': {'floor': self.boss.req('GET', '/api/state')['equipment'].get('11LAB70AA500', {}).get('floor', '')}}})

        # a note 500 already has: Note for all must add to it, not replace it
        r = self.boss.req('POST', '/api/submit', {'kind': 'equipment', 'payload': {'kks': '11LAB70AA500', 'changes': {'notes': 'Seat lapped'},
                                                                                  'base': {'notes': ''}}})
        assert r.get('status') == 'approved', r

        def tag(code):
            for n in ui.nodes():
                if ui.label(n).startswith(code + ','):
                    return n
            self.fail(f'{code} is not on screen')

        def tap_tag(code):
            x, y = ui.center(tag(code))
            ui.sh('input', 'tap', str(x), str(y))
            time.sleep(1)

        ui.tap('Join through a server', exact=True)
        ui.type_into('Server address', f'{PHONE_HOST}:{self.sport}')
        ui.type_into('Username', 'boss')
        ui.type_into('Password', 'a long password')
        ui.tap('Join', exact=True)
        ui.find('Sample sheet', timeout=40)
        ui.find('11LAB70AA504, ', timeout=30)
        ui.tap('More', exact=True)
        ui.tap('Select tags', exact=True)
        ui.find('0 selected', exact=True)
        tap_tag('11LAB70AA500')
        tap_tag('11LAB70AA502')
        ui.find('2 selected', exact=True)
        self.assertTrue(ui.label(tag('11LAB70AA500')).endswith(', selected'), ui.label(tag('11LAB70AA500')))
        # a box around 503: hold on the paper above-left of it, then drag past its lower-right corner
        a, b, c, d = map(int, re.findall(r'\d+', tag('11LAB70AA503').get('bounds')))
        x0, y0, x1, y1 = a - 25, b - 25, c + 25, d + 25
        ui.sh('input', 'motionevent', 'DOWN', str(x0), str(y0))
        time.sleep(1.2)                                         # longer than the long-press timeout
        for k in range(1, 6):
            ui.sh('input', 'motionevent', 'MOVE', str(x0 + (x1 - x0) * k // 5), str(y0 + (y1 - y0) * k // 5))
        ui.sh('input', 'motionevent', 'UP', str(x1), str(y1))
        ui.find('3 selected', exact=True, timeout=10)
        self.assertTrue(ui.label(tag('11LAB70AA504')).endswith('not selected'))
        os.makedirs(SHOTS, exist_ok=True)
        with open(os.path.join(SHOTS, 'android-multi-selected.png'), 'wb') as f:
            f.write(subprocess.run(ui.ADB + ['exec-out', 'screencap', '-p'], capture_output=True).stdout)
        # the List: untick 502
        ui.tap('List', exact=True)
        ui.tap('11LAB70AA502', exact=True)
        time.sleep(0.5)
        self.assertFalse(ui.present('11LAB70AA502', exact=True), '502 is still in the list')
        ui.tap('Close', exact=True)
        ui.find('2 selected', exact=True)
        # Place for all: a floor; 500 already has floor 2, so the dialog warns about one code
        ui.tap('Place for all', exact=True)
        ui.find('Place for 2 codes', exact=True)
        ui.type_into('Floor', '3')
        ui.find('1 of 2 codes already have another value here: it will be replaced.', exact=True)
        ui.tap('Send', exact=True)
        ui.find('Sent for 2 codes', timeout=10)

        # the phone's entries reach the server by sync (approved at once: the manager's phone); exactly the two codes
        def placed():
            e = self.boss.req('GET', '/api/state')['equipment']
            floor3 = sorted(k for k, v in e.items() if v.get('floor') == '3')
            return floor3 if len(floor3) >= 2 else None
        self.assertEqual(self.wait_server(placed, 'the place never reached the server', tries=80), ['11LAB70AA500', '11LAB70AA503'])
        time.sleep(3)
        st = self.boss.req('GET', '/api/state')['equipment']
        self.assertEqual(sorted(k for k, v in st.items() if v.get('floor') == '3'), ['11LAB70AA500', '11LAB70AA503'])
        # Note for all: appended under each code's own notes
        old = st['11LAB70AA500'].get('notes', '')
        self.assertEqual(old, 'Seat lapped')
        ui.tap('More', exact=True)
        ui.tap('Select tags', exact=True)
        tap_tag('11LAB70AA500')
        tap_tag('11LAB70AA504')
        ui.find('2 selected', exact=True)
        ui.tap('Note for all', exact=True)
        ui.type_into('Note to add', 'Lagging checked')
        ui.tap('Send', exact=True)
        ui.find('Sent for 2 codes', timeout=10)

        def noted():
            e = self.boss.req('GET', '/api/state')['equipment']
            return e if e.get('11LAB70AA504', {}).get('notes') and 'Lagging' in e.get('11LAB70AA500', {}).get('notes', '') else None
        e = self.wait_server(noted, 'the note never reached the server', tries=80)
        self.assertEqual(e['11LAB70AA500']['notes'], (old + '\n' if old.strip() else '') + 'Lagging checked')
        self.assertEqual(e['11LAB70AA504']['notes'], 'Lagging checked')
        # Photo for all: a photo needs each code's floor; 504 has none, so it is asked for first, for that code
        # (before 2026-10-10 the app refused here and sent the person to Place for all); Cancel opens nothing
        ui.tap('More', exact=True)
        ui.tap('Select tags', exact=True)
        tap_tag('11LAB70AA500')
        tap_tag('11LAB70AA504')
        ui.find('2 selected', exact=True)
        ui.tap('Photo for all', exact=True)
        ui.find('Which floor is it on?', exact=True, timeout=10)
        ui.find('11LAB70AA504 has no floor yet.')
        ui.find('The other codes keep the floor they have.')
        ui.tap('Cancel', exact=True)
        time.sleep(1)
        self.assertFalse(ui.present('Photo for 2 codes', exact=True), 'Photo for all opened without the floor')
        ui.find('2 selected', exact=True)
        # with the floor chosen it goes on to the photo; all codes with a floor: no question
        ui.tap('Photo for all', exact=True)
        ui.tap('Floor 6', timeout=10)
        ui.tap('Continue', exact=True)
        ui.find('Photo for 2 codes', exact=True, timeout=10)
        ui.tap('Cancel', exact=True)
        tap_tag('11LAB70AA504')
        ui.find('1 selected', exact=True)
        ui.tap('Photo for all', exact=True)
        ui.find('Photo for 1 code', exact=True, timeout=10)
        self.assertFalse(ui.present('Which floor', exact=False), 'the floor was asked for a code that has one')
        ui.tap('Cancel', exact=True)

    @unittest.skipUnless(PHONE_HOST == '10.0.2.2', 'drives the emulator\'s camera app')
    def test_multi_across(self):
        """the user, 2026-10-10. Tags in the same place live on different drawings: in Select mode a search result (any
        drawing) adds its code without leaving the mode or the drawing, the selection survives opening another sheet,
        and the List takes typed codes (one that is on no drawing is named and left out) and shows each code's sheet.
        Then a MEMBER's Photo for all on codes without a floor: the floor is asked first, for those codes; the photo
        goes through the disk queue (it survives the app being stopped) and reaches the server for every code, with a
        floor proposal for exactly the codes that had none."""
        self.import_sheet('second', 'Second sheet')
        codes = ['11LAB70AA711', '11LAB70AA712', '11LAB70AA713', '11LAB70AA714']
        # 711 and 714 on the sample sheet, 712 and 713 on the second; only 714 has a floor
        for code, sheet, bb in ((codes[0], 'sample', [700, 300, 820, 360]), (codes[1], 'second', [400, 300, 520, 360]),
                                (codes[2], 'second', [1000, 300, 1120, 360]), (codes[3], 'sample', [700, 800, 820, 860])):
            r = self.boss.req('POST', '/api/submit', {'kind': 'tag_add', 'payload': {'sheet': sheet, 'bbox': bb, 'kks': code, 'isa': '', 'note': ''}})
            assert r.get('status') == 'approved', r
        r = self.boss.req('POST', '/api/submit', {'kind': 'equipment', 'payload': {'kks': codes[3], 'changes': {'floor': '2'}, 'base': {'floor': ''}}})
        assert r.get('status') == 'approved', r
        # one more code without a floor, on the second sheet: never in a photo here (picked with 713 below, while 713's floor is only in the queue)
        extra = '11LAB70AA715'
        r = self.boss.req('POST', '/api/submit', {'kind': 'tag_add', 'payload': {'sheet': 'second', 'bbox': [700, 600, 820, 660], 'kks': extra, 'isa': '', 'note': ''}})
        assert r.get('status') == 'approved', r
        self.member('mira', 'Mira Member', 'mira password 1')
        w, h = map(int, re.findall(r'(\d+)x(\d+)', ui.sh('wm', 'size'))[-1])

        def tag(code):
            for n in ui.nodes():
                if ui.label(n).startswith(code + ','):
                    return n
            self.fail(f'{code} is not on screen')

        def mine(kind):
            return [x for x in self.boss.req('GET', '/api/submissions?status=open')['submissions'] if x['by'] == 'mira' and x['kind'] == kind]

        def again(what):
            """712 and 713 picked by search, Photo for all: no floor question (`what` says why); then out of the mode"""
            ui.tap('More', exact=True)
            ui.tap('Select tags', exact=True)
            for c in codes[1:3]:
                ui.type_into('Search KKS or description', c[2:])
                ui.tap(c, exact=True)
                ui.tap('Clear the search', exact=True)
            ui.find('2 selected', exact=True)
            ui.tap('Photo for all', exact=True)
            ui.find('Photo for 2 codes', exact=True, timeout=10)
            self.assertFalse(ui.present('Which floor'), what)
            ui.tap('Cancel', exact=True)
            ui.tap('Done', exact=True)
        self.join('mira', 'mira password 1')
        ui.find(codes[0] + ', ', timeout=30)
        ui.tap('More', exact=True)
        ui.tap('Select tags', exact=True)
        ui.find('0 selected', exact=True)
        x, y = ui.center(tag(codes[0]))
        ui.sh('input', 'tap', str(x), str(y))
        ui.find('1 selected', exact=True)
        # a search result on the other drawing: added; the mode and the drawing stay
        ui.type_into('Search KKS or description', codes[1][2:])
        ui.tap(codes[1], exact=True)
        ui.find('2 selected', exact=True)
        self.assertTrue(ui.present('Sample sheet', exact=True), 'the search result opened its drawing')
        self.assertFalse(ui.present('Feed water piping system'), 'the search result opened its panel')
        ui.tap('Clear the search', exact=True)
        # the selection survives opening the other drawing, where the code picked by search shows as selected
        ui.tap('Sheets', exact=True)
        ui.tap('Second sheet', exact=True)
        ui.find(codes[1] + ', ', timeout=30)
        ui.find('2 selected', exact=True)
        self.assertTrue(ui.label(tag(codes[1])).endswith(', selected'), ui.label(tag(codes[1])))
        self.assertTrue(ui.label(tag(codes[2])).endswith(', not selected'), ui.label(tag(codes[2])))
        # the List: each code with its drawing; typed codes (any case; one that is on no drawing is named, not added)
        ui.tap('List', exact=True)
        ui.find(codes[0], exact=True)
        self.assertEqual(sorted(ui.label(n) for n in ui.nodes() if ui.label(n) in ('Sample sheet', 'Second sheet')),
                         ['Sample sheet', 'Second sheet'], 'the list does not say which drawing each code is on')
        ui.type_into('Add codes', f'{codes[2].lower()},{codes[3]},11XYZ99AA999')
        ui.tap('Add', exact=True)
        ui.find('Not on any drawing, not added: 11XYZ99AA999', timeout=10)
        ui.find(codes[2], exact=True)
        ui.find(codes[3], exact=True)
        os.makedirs(SHOTS, exist_ok=True)
        with open(os.path.join(SHOTS, 'android-multi-list.png'), 'wb') as f:
            f.write(subprocess.run(ui.ADB + ['exec-out', 'screencap', '-p'], capture_output=True).stdout)
        ui.tap('Close', exact=True)
        # (the code that was not added stays in the field, typed: Close asks before it goes, #426)
        ui.find('Discard what you typed?', exact=True, timeout=10)
        ui.tap('Discard', exact=True)
        ui.find('4 selected', exact=True)
        # Photo for all: three codes have no floor, so it is asked first, naming them; 714 keeps its own
        ui.tap('Photo for all', exact=True)
        ui.find('Which floor are they on?', exact=True, timeout=10)
        ui.find(f'No floor yet: {codes[0]}, {codes[1]}, {codes[2]}.')
        ui.find('The other codes keep the floor they have.')
        with open(os.path.join(SHOTS, 'android-multi-floor.png'), 'wb') as f:
            f.write(subprocess.run(ui.ADB + ['exec-out', 'screencap', '-p'], capture_output=True).stdout)
        ui.tap('Floor 4')
        ui.tap('Continue', exact=True)
        ui.find('Photo for 4 codes', exact=True, timeout=10)
        # held (debug builds): the job waits, so the app can be stopped with it queued
        ui.adb('shell', 'am', 'broadcast', '-f', '32', '-a', 'kks.explorer.DEBUG_PHOTO', '-p', PKG, '--ez', 'hold', 'true')
        ui.tap('Take photo', exact=True)
        self.allow_camera()
        time.sleep(5)                                     # the emulator's camera app: shutter, then confirm
        ui.sh('input', 'tap', str(w // 2), str(int(h * 0.94)))
        time.sleep(4)
        ui.sh('input', 'tap', str(w // 2), str(int(h * 0.94)))
        ui.find('Send', exact=True, timeout=30)
        ui.tap('Send', exact=True)
        ui.find('1 photo being prepared', timeout=30)
        self.assertFalse(ui.present('4 selected', exact=True), 'still selecting after the photo was queued')
        # the floor waiting in the queue for both codes is used again without asking
        again('the floor was asked again for codes whose floor is queued with a photo')
        # … but a floor that only rides on a queued photo is not a known floor (#144): picked with a code that has
        # none anywhere, that code is asked for again, with the other (one photo carries one floor for its codes).
        # Asked for 715 alone, the title would read "Which floor is it on?"; the queued floor used again, no question
        ui.tap('More', exact=True)
        ui.tap('Select tags', exact=True)
        for c in (codes[2], extra):
            ui.type_into('Search KKS or description', c[2:])
            ui.tap(c, exact=True)
            ui.tap('Clear the search', exact=True)
        ui.find('2 selected', exact=True)
        ui.tap('Photo for all', exact=True)
        ui.find('Which floor are they on?', exact=True, timeout=10)
        ui.find(f'No floor yet: {codes[2]}, {extra}.')
        ui.tap('Cancel', exact=True)
        ui.tap('Done', exact=True)
        # the job is on disk once its .json is there (a full camera frame takes a moment to seal)
        if ui.debuggable(PKG):
            self.wait_server(lambda: any(n.endswith('.json') for n in ui.adb('exec-out', 'run-as', PKG, 'ls', 'files/photo-queue').split()),
                             'the photo for all was never written to the queue', tries=60)
        else:
            time.sleep(5)
        # held, so not sent, and on disk sealed: read before the stop (#479). The hold is a flag in the process, and
        # Android may start the app again within milliseconds of `am force-stop` for its pending photo job; that new
        # process has no hold, sends the job and empties the queue before anything here could list it.
        self.assertEqual(mine('photo'), [], 'the held photo was sent')
        with self.subTest('one sealed job for all four codes'):
            if not ui.debuggable(PKG):
                self.skipTest('not a debuggable build (rehearsal/release): run-as cannot reach the queue\'s files')
            names = ui.adb('exec-out', 'run-as', PKG, 'ls', 'files/photo-queue').split()
            self.assertEqual(sorted(n.rsplit('.', 1)[1] for n in names), ['json', 'px'], f'the queued files: {names}')
            for n in names:
                raw = subprocess.run(ui.ADB + ['exec-out', 'run-as', PKG, 'cat', 'files/photo-queue/' + n], capture_output=True).stdout
                self.assertTrue(raw.startswith(b'KSL1'), f'{n} is not sealed')
                for k in codes:
                    self.assertNotIn(k.encode(), raw, f'{n} holds a code in clear text')
        # the app ends with the job queued; whichever process sends it next (Android's restart for the job, or the
        # start below) has only the queue on disk to send it from
        ui.sh('am', 'force-stop', PKG)
        # the app starts again: the queue sends it, one photo for every code
        ui.sh('am', 'start', '-n', f'{PKG}/kks.explorer.MainActivity')
        ph = self.wait_server(lambda: (lambda p: p if len(p) >= 4 else None)(mine('photo')),
                              'the photo for all never reached the server for every code', tries=360)
        time.sleep(3)      # anything sent twice would have arrived with it
        ph = mine('photo')
        self.assertEqual(sorted(x['payload']['kks'] for x in ph), codes)
        self.assertEqual(len({x['payload']['file'] for x in ph}), 1, 'the codes did not get the same image')
        # a floor proposal for exactly the codes that had none, with the floor chosen
        fl = [x for x in mine('equipment') if 'floor' in x['payload'].get('changes', {})]
        self.assertEqual(sorted((x['payload']['kks'], x['payload']['changes']['floor']) for x in fl),
                         [(codes[0], '4'), (codes[1], '4'), (codes[2], '4')])
        ui.find('Sample sheet', timeout=20)
        self.assertFalse(ui.present('photo being prepared'), 'the queue count stayed after the photo was sent')
        self.assertFalse(ui.present('A photo was not sent'), 'the photo for all was reported as not sent')
        # the member's floor proposals are still open: the core keeps them, so the floor is not asked again
        again('the floor was asked again for codes this member has an open floor proposal for')

    @unittest.skipUnless(PHONE_HOST == '10.0.2.2', 'drives the emulator\'s camera app')
    def test_photos(self):
        """the photo editor (the user's Honor 600, 2026-10-04): every button on screen above the navigation bar, undo,
        retake; then the tag plate: offered after an equipment photo, sent with a caption that starts with Tag plate"""
        w, h = map(int, re.findall(r'(\d+)x(\d+)', ui.sh('wm', 'size'))[-1])
        nav = int(48 * int(re.findall(r'(\d+)', ui.sh('wm', 'density'))[-1]) / 160)     # the 3-button navigation bar

        def orange_pixels():   # the loupe's ring (#FF7A1A) in a screenshot
            from PIL import Image
            import io
            im = Image.open(io.BytesIO(subprocess.run(ui.ADB + ['exec-out', 'screencap', '-p'], capture_output=True).stdout)).convert('RGB')
            return sum(1 for r, g, b in im.getdata() if r > 230 and 100 < g < 145 and b < 60)

        def snap():          # the emulator's camera app: shutter, then confirm, both at the bottom centre
            self.allow_camera()
            time.sleep(5)
            ui.sh('input', 'tap', str(w // 2), str(int(h * 0.94)))
            time.sleep(4)
            ui.sh('input', 'tap', str(w // 2), str(int(h * 0.94)))
            ui.find('Send', exact=True, timeout=30)
        ui.tap('Join through a server', exact=True)
        ui.type_into('Server address', f'{PHONE_HOST}:{self.sport}')
        ui.type_into('Username', 'boss')
        ui.type_into('Password', 'a long password')
        ui.tap('Join', exact=True)
        ui.find('Sample sheet', timeout=40)
        ui.type_into('Search KKS or description', 'LAB70AA500')
        ui.tap('11LAB70AA500', exact=True)
        ui.scroll_to('Equipment: take photo', exact=True)
        # every way to add a photo says which kind it adds (the user, 2026-11-16): the equipment or its tag plate,
        # from the camera or the gallery
        ui.scroll_to('Tag plate: from gallery', exact=True)
        for b in ('Equipment: take photo', 'Equipment: from gallery', 'Tag plate: take photo', 'Tag plate: from gallery'):
            self.assertTrue(ui.present(b, exact=True), b)
        self.assertFalse(ui.present('From the gallery'))
        ui.tap('Equipment: take photo', exact=True)
        # the code has no floor: it is asked first, and goes with the photo (request 4, 2026-10-08)
        ui.find('Which floor is it on?', exact=True)
        ui.tap('Floor 5')
        ui.tap('Continue', exact=True)
        snap()
        ui.find('Add an equipment photo', exact=True)      # the editor says which kind too
        for b in ('Undo', 'Retake', 'Cancel', 'Send', 'Arrow', 'Circle', 'White'):
            bottom = int(re.findall(r'\d+', ui.find(b, exact=b != 'White').get('bounds'))[3])
            self.assertLessEqual(bottom, h - nav, f'{b} is under the navigation bar or off the screen')
        def undo_enabled():      # the clickable button around the label (the label itself always says enabled)
            box = [int(v) for v in re.findall(r'\d+', ui.find('Undo', exact=True).get('bounds'))]
            for n in ui.nodes():
                b = [int(v) for v in re.findall(r'\d+', n.get('bounds', '[0,0][0,0]'))]
                if n.get('clickable') == 'true' and b[0] <= box[0] and b[1] <= box[1] and b[2] >= box[2] and b[3] >= box[3]:
                    return n.get('enabled') == 'true'
            self.fail('no button around Undo')
        self.assertFalse(undo_enabled(), 'Undo before anything was drawn')
        ui.sh('input', 'swipe', str(w // 3), str(h // 2), str(w * 2 // 3), str(h * 3 // 5), '400')    # an arrow
        self.assertTrue(undo_enabled(), 'Undo after an arrow')
        ui.tap('Undo', exact=True)
        self.assertFalse(undo_enabled(), 'Undo after undoing the only arrow')
        # thick lines, zoomed in; a finger held mid-stroke shows the loupe (its orange ring), gone once lifted
        ui.tap('Thick lines', exact=True)
        ui.tap('Zoom in', exact=True)
        ui.sh('input', 'motionevent', 'DOWN', str(w // 3), str(h // 2))
        ui.sh('input', 'motionevent', 'MOVE', str(w // 2), str(h * 11 // 20))
        time.sleep(1)
        held = orange_pixels()
        ui.sh('input', 'motionevent', 'UP', str(w // 2), str(h * 11 // 20))
        time.sleep(1)
        self.assertGreater(held, 2000, 'no loupe while the finger draws')
        self.assertLess(orange_pixels(), 200, 'the loupe stayed after the finger left')
        # #365: with something drawn, Back and Cancel ask before the photo is dropped; Keep editing keeps it
        self.assertTrue(undo_enabled(), 'the held stroke drew no mark')
        ui.sh('input', 'keyevent', '4')
        ui.find('Discard the photo?', exact=True, timeout=10)
        ui.tap('Keep editing', exact=True)
        ui.find('Add an equipment photo', exact=True)
        ui.tap('Cancel', exact=True)
        ui.find('Discard the photo?', exact=True, timeout=10)
        ui.find('Discard photo', exact=True)
        evidence('discard-photo')
        ui.tap('Keep editing', exact=True)
        self.assertTrue(undo_enabled(), 'the marks went with Keep editing')
        ui.tap('Retake', exact=True)
        snap()
        ui.tap('Send', exact=True)
        ui.find('And its tag plate?', exact=True, timeout=60)
        ui.tap('Take it', exact=True)
        snap()
        ui.find('Add a tag plate photo', exact=True)
        ui.tap('Send', exact=True)
        def caps():
            c = sorted(p['caption'] for p in self.boss.req('GET', '/api/state')['photos'] if p['kks'] == '11LAB70AA500')
            return c if len(c) == 2 else None
        self.assertEqual(self.wait_server(caps, 'the two photos never reached the server', tries=120), ['', 'Tag plate'])
        self.assertEqual(self.boss.req('GET', '/api/state')['equipment']['11LAB70AA500'].get('floor'), '5', 'the floor sent with the photo')
        # the drawing coloured by photos: this tag has both now (the drawing's tags carry it in their names)
        ui.sh('input', 'keyevent', '4')
        ui.tap('More', exact=True)
        ui.tap('Colour tags by photos', exact=True)
        ui.find('11LAB70AA500, equipment and tag plate photos', timeout=20)
        # the search result's mark says the same (the core's searchView, through the JNI)
        ui.type_into('Search KKS or description', 'LAB70AA500')
        ui.find('11LAB70AA500', exact=True)
        marks = [n.get('content-desc') for n in ui.nodes() if n.get('content-desc') in ('no photos', 'equipment photo only', 'tag plate photo only', 'equipment and tag plate photos')]
        self.assertEqual(marks[:1], ['equipment and tag plate photos'])
        ui.tap('11LAB70AA500', exact=True)                 # the result opens its panel and empties the search
        ui.find('Feed water piping system', timeout=10)
        ui.sh('input', 'keyevent', '4')                    # Back closes the panel
        time.sleep(1)
        # delete one: the confirm dialog sent an empty photo id ("bad photo id") before the fix
        ui.tap('11LAB70AA500, equipment and tag plate photos')
        ui.scroll_to('Delete', exact=True)
        ui.tap('Delete', exact=True)
        ui.find('Delete this photo?', exact=True)
        ui.tap('Delete photo', exact=True)
        self.assertFalse(ui.present('bad photo id'), 'the delete sent no photo id')
        def left():
            c = [p for p in self.boss.req('GET', '/api/state')['photos'] if p['kks'] == '11LAB70AA500']
            return c if len(c) == 1 else None
        self.wait_server(left, 'the deleted photo is still on the server', tries=60)

    def test_dark(self):
        """dark drawings: DarkColor equals the Nim function (tests/web/dark-vectors.json, checked on the device by the
        debug-only DebugDarkReceiver) and the markers keep 3:1. The setting (⋮ → Dark drawings) has three choices: the
        drawings follow the system's theme until the person says otherwise; Always dark turns the paper dark and the
        lines light at once (a screenshot against the light one, pixel by pixel) and is still on after the app
        restarts; Always light holds against the system's dark theme, and Follow theme is dark with it"""
        from PIL import Image
        import io

        def shot(name):
            png = subprocess.run(ui.ADB + ['exec-out', 'screencap', '-p'], capture_output=True).stdout
            os.makedirs(SHOTS, exist_ok=True)
            with open(os.path.join(SHOTS, name), 'wb') as f:
                f.write(png)
            return Image.open(io.BytesIO(png)).convert('RGB')

        def checked(text):   # the checkable node around a label (the menu item; the label itself is not checkable)
            box = [int(v) for v in re.findall(r'\d+', ui.find(text, exact=True).get('bounds'))]
            for n in ui.nodes():
                b = [int(v) for v in re.findall(r'\d+', n.get('bounds', '[0,0][0,0]'))]
                if n.get('checkable') == 'true' and b[0] <= box[0] and b[1] <= box[1] and b[2] >= box[2] and b[3] >= box[3]:
                    return n.get('checked')
            self.fail(f'nothing checkable around {text!r}: ' + repr([(n.get('class'), label(n), n.get('checkable'), n.get('bounds')) for n in ui.nodes()][-12:]))

        def label(n):
            return ui.label(n)

        def region():        # the middle of the drawing: below the search field, clear of the buttons and the sides
            a, b, c, d = map(int, re.findall(r'\d+', ui.find('Drawing sample').get('bounds')))
            top = int(re.findall(r'\d+', ui.find('Search equipment by KKS code or description').get('bounds'))[3]) + 20
            return a + (c - a) // 5, top, c - (c - a) // 5, top + (d - top) * 2 // 3
        # the system's theme light to begin with (put back after): the drawings follow it until told otherwise
        was = 'yes' if 'yes' in ui.sh('cmd', 'uimode', 'night') else 'no'
        self.addCleanup(ui.sh, 'cmd', 'uimode', 'night', was)
        ui.sh('cmd', 'uimode', 'night', 'no')

        def choose(mode, was_mode):
            ui.tap('More', exact=True)
            ui.find(was_mode, exact=True)                   # the menu item says the choice in force
            ui.tap('Dark drawings', exact=True)
            for m in ('Follow theme', 'Always dark', 'Always light'):
                self.assertEqual(checked(m), 'true' if m == was_mode else 'false', m)
            ui.tap(mode, exact=True)
            self.assertEqual(checked(mode), 'true')
            ui.tap('Done', exact=True)
        ui.tap('Join through a server', exact=True)
        ui.type_into('Server address', f'{PHONE_HOST}:{self.sport}')
        ui.type_into('Username', 'boss')
        ui.type_into('Password', 'a long password')
        ui.tap('Join', exact=True)
        ui.find('Sample sheet', timeout=40)
        # the colour function on the device (its files are reached with run-as: debug builds only)
        with self.subTest('DarkColor against the Nim vectors'):
            if not ui.debuggable(PKG):
                self.skipTest('not a debuggable build (rehearsal/release): run-as cannot reach the app\'s files')
            with open(os.path.join(REPO, 'tests', 'web', 'dark-vectors.json'), 'rb') as f:
                subprocess.run(ui.ADB + ['shell', 'run-as', PKG, 'sh', '-c', '"cat > files/dark-vectors.json"'], input=f.read(), check=True)
            subprocess.run(ui.ADB + ['shell', 'run-as', PKG, 'rm', '-f', 'files/dark-check.txt'])
            ui.adb('shell', 'am', 'broadcast', '-a', 'kks.explorer.DEBUG_DARK', '-p', PKG)
            check = ''
            for _ in range(30):
                check = subprocess.run(ui.ADB + ['exec-out', 'run-as', PKG, 'cat', 'files/dark-check.txt'], capture_output=True, text=True).stdout
                if check:
                    break
                time.sleep(0.5)
            self.assertTrue(check.startswith('ok '), check)
        # the sheet in light mode: which pixels are paper (white) and which are lines (dark grey/black)
        time.sleep(3)
        box = region()
        light = shot('android-dark-before.png')
        paper, lines = [], []
        for y in range(box[1], box[3], 2):
            for x in range(box[0], box[2], 2):
                r, g, b = light.getpixel((x, y))
                if min(r, g, b) >= 250:
                    paper.append((x, y))
                elif max(r, g, b) <= 70 and max(r, g, b) - min(r, g, b) <= 10:
                    lines.append((x, y))
        self.assertGreater(len(paper), 1000, 'no paper in the light screenshot')
        self.assertGreater(len(lines), 20, 'no lines in the light screenshot')
        choose('Always dark', 'Follow theme')
        time.sleep(4)

        def judge(im):
            dark_paper = sum(1 for p in paper if max(im.getpixel(p)) <= 40)
            light_lines = sum(1 for p in lines if min(im.getpixel(p)) >= 150)
            return dark_paper / len(paper), light_lines / len(lines)
        pf, lf = judge(shot('android-dark-on.png'))
        self.assertGreater(pf, 0.95, f'only {pf:.0%} of the paper turned dark')
        self.assertGreater(lf, 0.8, f'only {lf:.0%} of the lines turned light')
        # remembered: the app restarted shows the sheet dark, the menu item checked
        ui.sh('am', 'force-stop', PKG)
        ui.sh('am', 'start', '-n', f'{PKG}/kks.explorer.MainActivity')
        ui.find('Sample sheet', timeout=40)
        time.sleep(4)
        pf, lf = judge(shot('android-dark-restarted.png'))
        self.assertGreater(pf, 0.95, f'after a restart only {pf:.0%} of the paper is dark')
        self.assertGreater(lf, 0.8, f'after a restart only {lf:.0%} of the lines are light')
        # always light holds when the system's theme turns dark; following it, the drawings are dark with it
        choose('Always light', 'Always dark')
        ui.sh('cmd', 'uimode', 'night', 'yes')
        time.sleep(5)
        ui.find('Sample sheet', timeout=20)
        im = shot('android-dark-light-in-night.png')
        white = sum(1 for p in paper if min(im.getpixel(p)) >= 250) / len(paper)
        self.assertGreater(white, 0.95, f'always light under the dark theme: only {white:.0%} of the paper is white')
        choose('Follow theme', 'Always light')
        time.sleep(4)
        pf, lf = judge(shot('android-dark-follow.png'))
        self.assertGreater(pf, 0.95, f'following the dark theme only {pf:.0%} of the paper is dark')
        self.assertGreater(lf, 0.8, f'following the dark theme only {lf:.0%} of the lines are light')
        ui.sh('cmd', 'uimode', 'night', 'no')
        time.sleep(5)
        im = shot('android-dark-follow-light.png')
        white = sum(1 for p in paper if min(im.getpixel(p)) >= 250) / len(paper)
        self.assertGreater(white, 0.95, f'following the light theme: only {white:.0%} of the paper is white')

    def test_diagnostics(self):
        """decision 0040: the manager's phone switches reports on; an event is sealed into a report the server stores
        but can't open; the phone (holding the report key) shows it under Manage → Diagnostics. Needs the debug build
        (DebugDiagReceiver records the event: a real report waits for a real error)."""
        ui.tap('Join through a server', exact=True)
        ui.type_into('Server address', f'{PHONE_HOST}:{self.sport}')
        ui.type_into('Username', 'boss')
        ui.type_into('Password', 'a long password')
        ui.tap('Join', exact=True)
        ui.find('Sample sheet', timeout=40)
        ui.tap('Manage', exact=True)
        ui.tap('Account', exact=True)
        ui.scroll_to('Switch reports on', exact=True, tries=12)
        ui.tap('Switch reports on', exact=True)
        self.wait_server(lambda: self.boss.req('GET', '/api/diagnostics')['on'], 'the setting never reached the server')
        ui.adb('shell', 'am', 'broadcast', '-a', 'kks.explorer.DEBUG_DIAG', '-p', PKG, '--es', 'text', 'e2e-diagnostics-event')
        reports = self.wait_server(lambda: self.boss.req('GET', '/api/diagnostics')['reports'], 'no report reached the server', tries=120)
        self.assertIsNone(reports[0]['report'], 'a server must not open reports (it holds no person secret)')
        self.assertFalse(self.boss.req('GET', '/api/diagnostics')['can_switch'])
        ui.sh('input', 'keyevent', '4')
        ui.tap('Diagnostics', exact=True)
        ui.find('e2e-diagnostics-event', timeout=15)

    def test_systems(self):
        """Equipment by system (core systemsView): the ⋮ menu opens it; systems start closed; a header opens on a tap
        and says whether it is open; a filter opens the whole path; a code opens its tag like a search result"""
        ui.tap('Join through a server', exact=True)
        ui.type_into('Server address', f'{PHONE_HOST}:{self.sport}')
        ui.type_into('Username', 'boss')
        ui.type_into('Password', 'a long password')
        ui.tap('Join', exact=True)
        ui.find('Sample sheet', timeout=40)
        ui.tap('More', exact=True)
        ui.tap('Equipment by system', exact=True)
        ui.find('LAB · Feed water piping system, ', timeout=15)
        self.assertFalse(ui.present('LAB70, '), 'systems start closed')
        ui.tap('LAB · Feed water piping system, ')
        ui.find('LAB70, ', timeout=10)
        time.sleep(1)
        self.assertFalse(ui.present('11LAB70AA500, '), 'the subsystem opened by itself')
        ui.type_into('Filter equipment by system', 'LAB70AA500')
        ui.find('AA · ', timeout=10)
        row = ui.find('11LAB70AA500, ', timeout=10)
        self.assertIn('Sample sheet', label := ui.label(row), label)
        with open('/tmp/kks-android-systems.png', 'wb') as f:
            f.write(subprocess.run(ui.ADB + ['exec-out', 'screencap', '-p'], capture_output=True).stdout)
        ui.tap('11LAB70AA500, ')
        # the screen closes; the tag's panel is open on its sheet
        ui.find('Feed water piping system', timeout=15)
        self.assertFalse(ui.present('Equipment by system', exact=True), 'the screen stayed open')

    def test_photo_marks(self):
        """#401's UI/UX audit: in the light theme the photo marks' amber half and green disc stand 3:1 from the results'
        surface (the drawings' amber and green were 2.04:1 and 2.86:1 there); in landscape the legend under four
        results is on screen (the list took 320 dp and cut it off); at the largest text size the ⋮ menu's "Dark
        drawings" is on one line (the choice in force beside it broke it mid-word)"""
        import io
        from PIL import Image
        for i, caps in enumerate(([], [''], ['Tag plate'], ['the pump', 'Tag plate · north'])):
            code = '11LCB50AA10%d' % (i + 1)
            r = self.boss.req('POST', '/api/submit', {'kind': 'tag_add', 'payload': {'sheet': 'sample', 'bbox': [600 + 130 * i, 900, 720 + 130 * i, 960], 'kks': code, 'isa': '', 'note': ''}})
            self.assertEqual(r.get('status'), 'approved', r)
            for c in caps:
                r = self.boss.req('POST', '/api/submit', {'kind': 'photo', 'payload': {'kks': code, 'caption': c, 'dataUrl': self.jxl(code + c)}})
                self.assertEqual(r.get('status'), 'approved', r)
        was = 'yes' if 'yes' in ui.sh('cmd', 'uimode', 'night') else 'no'
        self.addCleanup(ui.sh, 'cmd', 'uimode', 'night', was)
        self.addCleanup(ui.sh, 'settings', 'put', 'system', 'font_scale', '1.0')
        self.addCleanup(ui.sh, 'settings', 'put', 'system', 'user_rotation', '0')
        ui.sh('cmd', 'uimode', 'night', 'no')
        rot = ui.sh('settings', 'get', 'system', 'accelerometer_rotation').strip()
        self.addCleanup(ui.sh, 'settings', 'put', 'system', 'accelerometer_rotation', rot if rot in ('0', '1') else '0')
        ui.sh('settings', 'put', 'system', 'accelerometer_rotation', '0')
        ui.sh('settings', 'put', 'system', 'user_rotation', '0')   # upright: turning auto-rotate off keeps the turn
        time.sleep(2)                                              # in force (part 2 once began here on its side)
        self.join()
        dp =int(re.findall(r'(\d+)', ui.sh('wm', 'density'))[-1]) / 160
        ui.type_into('Search KKS or description', 'LCB50AA10')
        ui.find('11LCB50AA101', exact=True, timeout=30)       # (the marked tags arrive with a sync)
        ui.hide_keyboard()
        time.sleep(1)
        ui.find('11LCB50AA104', exact=True)                   # (with the keyboard up the list had less room)

        def lum(p):
            c = [v / 255 for v in p]
            c = [v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4 for v in c]
            return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]
        ns = ui.nodes()
        im = Image.open(io.BytesIO(subprocess.run(ui.ADB + ['exec-out', 'screencap', '-p'], capture_output=True).stdout)).convert('RGB')
        for words, dx in (('equipment photo only', -2.5), ('equipment and tag plate photos', 0)):
            n = next(n for n in ns if n.get('text') == words)          # the legend's words; its mark is before them
            a, b, c, d = map(int, re.findall(r'\d+', n.get('bounds')))
            cy = (b + d) // 2
            mx = a - (6 + 7) * dp                     # the mark's centre: 14 dp wide, 6 dp before its words
            fill = im.getpixel((int(mx + dx * dp), cy))
            bg = im.getpixel((int(a - 3 * dp), cy))
            hi, lo = sorted((lum(fill), lum(bg)), reverse=True)
            self.assertGreaterEqual((hi + 0.05) / (lo + 0.05), 3.0, (words, fill, bg))
        # with the keyboard up (upright, at text sizes 1.0 and 2.0, and on its side) the legend is above it: the list
        # gives up its room (#401's UI/UX audit, R3)
        def ime_top():
            ms = [(tuple(map(int, m.groups()[:4])), m.group(5) == 'true') for m in re.finditer(
                r'type=ime frame=\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\][^\n]*?visible=(true|false)', ui.sh('dumpsys', 'window'))]
            ms = [x for x in ms if x[1] and x[0][3] > x[0][1]]
            return ms[0][0][1] if ms else None

        def legend_above_keyboard(how, side=False):
            if not ui.present('11LCB50AA101', exact=True):     # (a new text size makes the screen again: the query is gone)
                ui.type_into('Search KKS or description', 'LCB50AA10')
                ui.find('11LCB50AA101', exact=True)
            field = next(n for n in ui.nodes() if n.get('class', '').endswith('EditText'))
            ui.sh('input', 'tap', *map(str, ui.center(field)))
            for _ in range(20):
                if ui.keyboard_shown() and ime_top():
                    break
                time.sleep(0.5)
            self.assertTrue(ui.keyboard_shown() and ime_top(), f'no keyboard for the search field ({how})')
            time.sleep(1.5)
            top = ime_top()
            os.makedirs(SHOTS, exist_ok=True)
            with open(os.path.join(SHOTS, 'search-keyboard-' + re.sub(r'\W+', '-', how) + '.png'), 'wb') as f:
                f.write(subprocess.run(ui.ADB + ['exec-out', 'screencap', '-p'], capture_output=True).stdout)
            ns = ui.nodes()
            # the first result's code is above the keyboard; on its side the legend gives way to it when both don't fit
            # (#401's UI/UX audit, pass 2: the legend took the room and the result was gone). On its side the room left
            # shows only the top of the code's line: #408
            n = [n for n in ns if n.get('text') == '11LCB50AA101']
            self.assertTrue(n, f'the first result is not on screen with the keyboard up ({how})')
            b = list(map(int, re.findall(r'\d+', n[0].get('bounds'))))
            self.assertLessEqual(b[3], top, f'the first result is under the keyboard ({how}): {b}, the keyboard starts at {top}')
            for words in ('no photos', 'equipment and tag plate photos'):
                n = [n for n in ns if n.get('text') == words]
                if side and not n:
                    continue
                self.assertTrue(n, f'{words!r} is not on screen with the keyboard up ({how})')
                b = list(map(int, re.findall(r'\d+', n[0].get('bounds'))))
                self.assertLessEqual(b[3], top, f'{words!r} is under the keyboard ({how}): {b}, the keyboard starts at {top}')
            ui.hide_keyboard()
            time.sleep(1)
        legend_above_keyboard('upright, text size 1.0')
        ui.sh('settings', 'put', 'system', 'font_scale', '2.0')
        time.sleep(3)
        legend_above_keyboard('upright, text size 2.0')
        ui.sh('settings', 'put', 'system', 'font_scale', '1.0')
        time.sleep(3)
        # on its side: the legend still under the results
        ui.sh('settings', 'put', 'system', 'user_rotation', '1')
        time.sleep(4)
        if not ui.present('11LCB50AA101', exact=True):
            ui.type_into('Search KKS or description', 'LCB50AA10')
        ui.find('11LCB50AA101', exact=True)
        ui.hide_keyboard()
        texts = [n.get('text') for n in ui.nodes()]
        for words in ('no photos', 'equipment photo only', 'tag plate photo only', 'equipment and tag plate photos'):
            self.assertIn(words, texts)
        with self.subTest('on its side, the keyboard up'):
            legend_above_keyboard('on its side', side=True)
        ui.hide_keyboard()
        ui.sh('settings', 'put', 'system', 'user_rotation', '0')
        time.sleep(4)
        # the largest text size: "Dark drawings" as tall as the one-line "Coverage"
        ui.sh('settings', 'put', 'system', 'font_scale', '2.0')
        time.sleep(3)
        ui.tap('More', exact=True)
        ui.find('Follow theme', exact=True)
        ns = ui.nodes()

        def height(t):
            a, b, c, d = map(int, re.findall(r'\d+', next(n for n in ns if n.get('text') == t).get('bounds')))
            return d - b
        self.assertLess(height('Dark drawings'), 1.5 * height('Coverage'), [(n.get('text'), n.get('bounds')) for n in ns if n.get('text')])
        ui.sh('input', 'keyevent', '4')
        # on its side at the largest text size the Dark drawings dialog is taller than the screen: it scrolls to its
        # last choice, which can be chosen (#401's UI/UX audit, pass 2: the text slot was cut off)
        ui.sh('settings', 'put', 'system', 'user_rotation', '1')
        time.sleep(4)
        ui.tap('More', exact=True)
        ui.tap('Dark drawings', exact=True)
        ui.find('Follow theme', exact=True)
        os.makedirs(SHOTS, exist_ok=True)
        with open(os.path.join(SHOTS, 'dark-dialog-on-its-side-2.0.png'), 'wb') as f:
            f.write(subprocess.run(ui.ADB + ['exec-out', 'screencap', '-p'], capture_output=True).stdout)
        x, y = ui.center(ui.find('Follow theme', exact=True))
        for _ in range(4):
            ui.sh('input', 'swipe', str(x), str(y), str(x), str(max(y - int(120 * dp), 0)), '1500')
            time.sleep(0.5)
        ui.tap('Always light', exact=True)
        ui.tap('Done', exact=True)
        ui.sh('settings', 'put', 'system', 'user_rotation', '0')
        ui.sh('settings', 'put', 'system', 'font_scale', '1.0')
        time.sleep(4)
        ui.tap('More', exact=True)
        ui.find('Always light', exact=True)                    # the menu says the choice in force
        ui.sh('input', 'keyevent', '4')
        # the old switch turned off (it stored false; never touched stored nothing) is Always light, not Follow theme
        # (adversarial review of #401). The app's preferences are reached with run-as: debug builds only.
        if ui.debuggable(PKG):
            ui.sh('am', 'force-stop', PKG)
            prefs = subprocess.run(ui.ADB + ['exec-out', 'run-as', PKG, 'cat', 'shared_prefs/app.xml'], capture_output=True, text=True).stdout
            self.assertIn('</map>', prefs)
            prefs = re.sub(r'\s*<(string|boolean) name="dark_drawings(_mode)?"[^>]*(/>|>[^<]*</string>)', '', prefs)
            prefs = prefs.replace('</map>', '    <boolean name="dark_drawings" value="false" />\n</map>')
            subprocess.run(ui.ADB + ['exec-in', 'run-as', PKG, 'sh', '-c', 'cat > shared_prefs/app.xml'], input=prefs.encode(), check=True)
            ui.sh('am', 'start', '-n', f'{PKG}/kks.explorer.MainActivity')
            ui.find('Sample sheet', timeout=30)
            ui.tap('More', exact=True)
            ui.find('Always light', exact=True)
            ui.sh('input', 'keyevent', '4')

    def test_coverage(self):
        """the coverage dashboard (core coverageView): totals on the test plant; a sheet row opens that sheet with the
        photo colours on; a system row opens Equipment by system showing that system only"""
        self.import_sheet('second', 'Second sheet')
        # a hand-marked tag whose sheet is not in the plant data (a tag can outlive its sheet): counted, nothing to open
        r = self.boss.req('POST', '/api/submit', {'kind': 'tag_add', 'payload': {'sheet': 'removed-sheet', 'bbox': [400, 300, 520, 360],
                                                 'kks': '11LAB70AA509', 'isa': '', 'note': ''}})
        assert r.get('status') == 'approved', r
        ui.tap('Join through a server', exact=True)
        ui.type_into('Server address', f'{PHONE_HOST}:{self.sport}')
        ui.type_into('Username', 'boss')
        ui.type_into('Password', 'a long password')
        ui.tap('Join', exact=True)
        ui.find('Sample sheet', timeout=40)
        ui.tap('More', exact=True)
        ui.tap('Coverage', exact=True)
        # the test plant: two codes marked by the manager (so checked), no place, no photos: 11LAB70AA500 on the
        # sample sheet, 11LAB70AA509 on a sheet that isn't there
        for t in ('Codes on the drawings: 2 (on 2 tags)', 'Checked by a person: 100 % (2 of 2 tags)',
                  'Known place: 0 % (0 of 2 codes)', 'To review: 0', 'Missed tags marked: 2'):
            ui.find(t, timeout=15)
        ui.find('Sample sheet: 1 code on 1 tag, 100 % of tags checked by a person, 0 % with a known place, photos: 0 both, '
                '0 equipment only, 0 tag plate only, 1 none, 0 to review, 1 missed tags marked')
        ui.find('LAB · Feed water piping system: 2 codes, 100 % of codes checked by a person')
        # the missing sheet's row: the message shows in the dashboard, which stays open (it is its own window, so
        # the app's snackbar behind it would never be seen)
        ui.tap('removed-sheet: 1 code on 1 tag')
        ui.find('That sheet is no longer in the plant data', exact=True, timeout=10)
        self.assertTrue(ui.present('Codes on the drawings'), 'the dashboard closed')
        os.makedirs(SHOTS, exist_ok=True)
        with open(os.path.join(SHOTS, 'android-coverage.png'), 'wb') as f:
            f.write(subprocess.run(ui.ADB + ['exec-out', 'screencap', '-p'], capture_output=True).stdout)
        # a sheet row: that sheet, coloured by photos (the legend shows)
        ui.tap('Second sheet: ')
        ui.find('Second sheet', exact=True, timeout=15)
        self.assertFalse(ui.present('Codes on the drawings'), 'the dashboard stayed open')
        ui.find('Tag plate', exact=True)
        # a system row: Equipment by system, that system only, open
        ui.tap('More', exact=True)
        ui.tap('Coverage', exact=True)
        ui.tap('LAB · Feed water piping system: ', timeout=15)
        ui.find('Only system LAB', exact=True, timeout=15)
        ui.find('LAB70, ', timeout=10)
        # a mark on a sheet that is gone can still be removed
        removed = [self.boss.req('POST', '/api/submit', {'kind': 'tag_remove', 'payload': {'id': a['id']}})
                   for a in self.boss.req('GET', '/api/state').get('added_tags', []) if a.get('sheet') == 'removed-sheet']
        self.assertEqual([r.get('status') for r in removed], ['approved'], removed)

    def test_flow(self):
        # join through the server (PROTOCOL-v2 §16 enroll over TLS)
        ui.tap('Join through a server', exact=True)
        ui.type_into('Server address', f'{PHONE_HOST}:{self.sport}')
        ui.type_into('Username', 'boss')
        ui.type_into('Password', 'a long password')
        ui.tap('Join', exact=True)
        ui.find('Sample sheet', timeout=40)
        # search → the panel decodes the tag
        ui.type_into('Search KKS or description', 'LAB70AA500')
        # each result's photo mark, in words for TalkBack, and under the results what the marks mean
        ui.find('11LAB70AA500', exact=True)
        row = [n for n in ui.nodes() if n.get('content-desc') in ('no photos', 'equipment photo only', 'tag plate photo only', 'equipment and tag plate photos')]
        self.assertGreaterEqual(len(row), 1, [(n.get('text'), n.get('content-desc')) for n in ui.nodes()])
        legend = [n.get('text') for n in ui.nodes()]          # (the legend's words are texts; a row's mark is a description)
        for words in ('no photos', 'equipment photo only', 'tag plate photo only', 'equipment and tag plate photos'):
            self.assertIn(words, legend)
        ui.tap('11LAB70AA500', exact=True)
        ui.find('Feed water piping system', timeout=10)
        # edit a field; the change reaches the server by the automatic sync
        ui.scroll_to('Edit', exact=True)
        ui.tap('Edit', exact=True)
        ui.scroll_to('Notes', exact=True)
        ui.type_into('Notes', 'Gland repacked')
        ui.scroll_to('Save', exact=True)
        ui.tap('Save', exact=True)
        eq = self.wait_server(lambda: self.boss.req('GET', '/api/state')['equipment'].get('11LAB70AA500', {}).get('notes'),
                              'the edit never reached the server')
        self.assertEqual(eq, 'Gland repacked')
        # a member proposes on the server; the manager approves on the phone
        r = self.boss.req('POST', '/api/users', {'username': 'ali', 'full_name': 'Ali Member', 'position': 'Technician', 'role': 'user'})
        ali = Client(self.base)
        ali.req('POST', '/api/password-reset', {'token': r['link'].split('#reset=')[1], 'password': 'ali password 1'})
        ali.req('POST', '/api/login', {'username': 'ali', 'password': 'ali password 1'})
        self.assertEqual(ali.req('POST', '/api/submit', {'kind': 'equipment', 'payload': {'kks': '11LAB70AA500',
                         'changes': {'floor': '2'}}})['status'], 'pending')
        ui.sh('input', 'keyevent', '4')                    # close the panel
        ui.tap('Sync', exact=True)
        time.sleep(3)
        ui.tap('Manage', exact=True)
        ui.tap('Approvals', exact=True)
        ui.tap('Approve', exact=True, timeout=20)
        subs = self.wait_server(lambda: [s for s in ali.req('GET', '/api/submissions?status=all')['submissions'] if s['status'] == 'approved'],
                                'the approval never reached the server')
        self.assertEqual(len(subs), 1)
        # the manager removes the phone on the server; at its next sync it wipes itself and starts over
        devs = self.boss.req('GET', '/api/devices')['all']
        model = ui.sh('getprop', 'ro.product.model').strip()
        phone = [d for d in devs if d['username'] == 'boss' and d['label'] == model and not d['revoked']]
        self.assertEqual(len(phone), 1, devs)
        self.assertTrue(self.boss.req('POST', '/api/devices/revoke', {'device': phone[0]['device'], 'password': 'a long password'}).get('ok'))
        ui.sh('input', 'keyevent', '4')
        ui.tap('Drawings', exact=True)
        ui.tap('Sync', exact=True)
        ui.find('removed from the plant by The Manager', timeout=30)
        with self.subTest('the store is wiped'):
            if not ui.debuggable(PKG):
                self.skipTest('not a debuggable build (rehearsal/release): run-as cannot read the store')
            # the store's size, 0 if the wipe removed it; anything but a number (run-as failed) fails, so an error
            # message can't pass for a small store
            size = ui.sh('run-as', PKG, 'sh', '-c', '"if [ -e files/core/kks.db ]; then stat -c %s files/core/kks.db; else echo 0; fi"').strip()
            self.assertRegex(size, r'^\d+$', 'run-as could not read the store')
            self.assertLess(int(size), 64 * 1024, 'the plant data is still on the phone')


    # ---------------------------------------------------------------- the user's requests of 2026-10-08

    @unittest.skipUnless(PHONE_HOST == '10.0.2.2', 'drives the emulator\'s camera app')
    def test_app_links(self):
        """walkdown:// links from other apps (decision 0058), sent as Walkdown Plant sends them (a VIEW Intent, no
        NEW_TASK): before joining a link does nothing, now or after; a code opens its tag with the panel, at a cold
        start and while the app runs, in the app's one MainActivity; a course link opens that course at that page; a
        code on no drawing says so; a malformed or other link does nothing"""
        def link(u):
            out = ui.sh('am', 'start', '-W', '-a', 'android.intent.action.VIEW', '-d', f"'{u}'", '-p', PKG)
            self.assertNotIn('Error', out, out)
            time.sleep(2)

        def main_activities():
            # MainActivity's records in the tasks' histories ("Hist #n" lines: dumpsys also lists earlier records in
            # logs, such as the orientation's sources); what dumpsys said goes with a failure
            d = ui.sh('dumpsys', 'activity', 'activities')
            ids = set(re.findall(r'Hist +#\d+: ActivityRecord\{(\w+) [^}]*' + re.escape(PKG) + r'/kks\.explorer\.MainActivity', d))
            return len(ids) if len(ids) == 1 else '%d: %s' % (len(ids), '\n'.join(l.strip() for l in d.splitlines() if 'MainActivity' in l or 'Task{' in l))
        link('walkdown://kks/11LAB70AA500')
        ui.find('Join through a server', exact=True)
        self.join()
        time.sleep(3)
        self.assertFalse(ui.present('Feed water piping system'), 'a link from before joining opened its tag')
        for bad in ('walkdown://kks/11LAB70AA500?x=1', 'walkdown://delete/11LAB70AA500', 'walkdown://kks/11lab70aa500',
                    'walkdown://course/../../etc'):
            link(bad)
        self.assertFalse(ui.present('Feed water piping system'), 'a malformed link opened a tag')
        # while the app runs: the tag, in the same activity
        link('walkdown://kks/11LAB70AA500')
        ui.find('Feed water piping system', timeout=15)
        n = main_activities(); self.assertTrue(n == 1, n)
        # a cold start
        ui.sh('am', 'force-stop', PKG)
        link('walkdown://kks/11LAB70AA500')
        ui.find('Feed water piping system', timeout=20)
        n = main_activities(); self.assertTrue(n == 1, n)
        # in the background (Home): the task comes to the front and opens the link: a course, at a page
        ui.sh('input', 'keyevent', '3')
        time.sleep(2)
        link('walkdown://course/inc/loop')
        ui.find('Instrumentation and control', exact=True, timeout=15)
        ui.scroll_to('A control loop: drum level', tries=30)
        n = main_activities(); self.assertTrue(n == 1, n)
        # with the camera open over Walkdown for a photo: the camera stays, the photo is kept, and the link waits until
        # the photo's editor is closed; a code on no drawing then says so
        link('walkdown://kks/11LAB70AA500')
        ui.find('Feed water piping system', timeout=15)
        ui.scroll_to('Equipment: take photo', exact=True)
        ui.tap('Equipment: take photo', exact=True)
        ui.find('Which floor is it on?', exact=True)
        ui.tap('Floor 5')
        ui.tap('Continue', exact=True)
        self.allow_camera()
        time.sleep(5)
        link('walkdown://kks/11LAB70AA599')
        self.assertFalse(any(n.get('package') == PKG for n in ui.nodes()), 'the link took the camera away')
        w, h = map(int, re.findall(r'(\d+)x(\d+)', ui.sh('wm', 'size'))[-1])
        ui.sh('input', 'tap', str(w // 2), str(int(h * 0.94)))      # the emulator's camera: shutter, then confirm
        time.sleep(4)
        ui.sh('input', 'tap', str(w // 2), str(int(h * 0.94)))
        ui.find('Send', exact=True, timeout=30)                       # the photo came back to its editor
        time.sleep(2)
        self.assertFalse(ui.present('is not on any drawing'), 'the link acted while the photo was being marked up')
        ui.tap('Cancel', exact=True)
        ui.find('11LAB70AA599 is not on any drawing', timeout=10)
        n = main_activities(); self.assertTrue(n == 1, n)

    def test_photo_size(self):
        """decision 0074: a picture larger than 2560 px is stored at 2560 on its longer side, a smaller one as it is;
        the reduction is Lanczos: 1-px black and white stripes become an even grey (bilinear scaling made bands)"""
        if not ui.debuggable(PKG):
            self.skipTest('not a debuggable build: the made-up picture comes from the debug build\'s receiver')
        self.join()
        ui.find('Sample sheet', timeout=40)
        for k, side in (('11LAB70AA506', 4000), ('11LAB70AA507', 2000)):
            ui.adb('shell', 'am', 'broadcast', '-f', '32', '-a', 'kks.explorer.DEBUG_PHOTO', '-p', PKG, '--es', 'kks', k,
                   '--es', 'caption', f'side_{side}', '--ei', 'side', str(side))

        def arrived():
            ph = [p for p in self.boss.req('GET', '/api/state')['photos'] if p['caption'].startswith('side_') and p.get('file')]
            return ph if len(ph) == 2 else None
        ph = {p['caption']: p for p in self.wait_server(arrived, 'the two photos never reached the server', tries=240)}
        from jxl_header import jxl_size
        blobs = {c: self.boss.op.open(self.boss.base + '/photos/' + p['file']).read() for c, p in ph.items()}
        self.assertEqual(jxl_size(blobs['side_4000']), (2560, 1920))
        self.assertEqual(jxl_size(blobs['side_2000']), (2000, 1500))
        if shutil.which('djxl'):
            from PIL import Image
            jxl, png = os.path.join(self.dir, 'big.jxl'), os.path.join(self.dir, 'big.png')
            with open(jxl, 'wb') as f: f.write(blobs['side_4000'])
            subprocess.run(['djxl', jxl, png], check=True, capture_output=True)
            im = Image.open(png).convert('L').crop((200, 200, 1000, 1700))     # inside the stripes (the left half)
            px = list(im.getdata())
            mean = sum(px) / len(px)
            sd = (sum((v - mean) ** 2 for v in px) / len(px)) ** 0.5
            self.assertTrue(110 < mean < 145 and sd < 16, f'the stripes scaled to mean {mean:.1f}, deviation {sd:.1f}: not an even grey')

    def test_photo_queue(self):
        """request 1: photos go through a background queue (WorkManager): sent in order with the panel closed, kept
        across the app being stopped, a floor sent with the first photo of a code without one, failures shown"""
        self.join()
        self.open_tag()
        ui.sh('input', 'keyevent', '4')                    # close the panel: the queue must not care
        codes = ['11LAB70AA502', '11LAB70AA503', '11LAB70AA504']
        # held (debug builds): the jobs wait, so their files can be checked and the app stopped with all three queued
        ui.adb('shell', 'am', 'broadcast', '-f', '32', '-a', 'kks.explorer.DEBUG_PHOTO', '-p', PKG, '--ez', 'hold', 'true')
        for i, k in enumerate(codes):
            extra = ['--es', 'floor', '3'] if i == 0 else []
            ui.adb('shell', 'am', 'broadcast', '-f', '32', '-a', 'kks.explorer.DEBUG_PHOTO', '-p', PKG, '--es', 'kks', k,
                   '--es', 'caption', f'queued_{i}', *extra)     # no spaces: adb shell joins the words
        ui.find('3 photos being prepared', timeout=20)
        time.sleep(1)
        # the process stops with photos still queued; WorkManager brings the work back when the app starts again
        ui.sh('am', 'force-stop', PKG)
        time.sleep(2)
        # queued photos are plant data: sealed at rest (Keys.seal, decision 0049), never the raw pixels or the code
        def jhash(t):           # Java's String.hashCode: the debug photo's background is (hash & 0xff, 120, 180)
            h = 0
            for ch in t:
                h = (31 * h + ord(ch)) & 0xFFFFFFFF
            return h
        with self.subTest('the queued files are sealed'):
            if not ui.debuggable(PKG):
                self.skipTest('not a debuggable build (rehearsal/release): run-as cannot reach the queue\'s files')
            names = ui.adb('exec-out', 'run-as', PKG, 'ls', 'files/photo-queue').split()
            self.assertEqual(len([n for n in names if n.endswith('.px')]), 3, f'the queued photos: {names}')
            self.assertEqual(len([n for n in names if n.endswith('.json')]), 3, f'the queued jobs: {names}')
            for n in names:
                raw = subprocess.run(ui.ADB + ['exec-out', 'run-as', PKG, 'cat', 'files/photo-queue/' + n], capture_output=True).stdout
                self.assertTrue(raw.startswith(b'KSL1'), f'{n} is not sealed')
                for k in codes:
                    self.assertNotIn(k.encode(), raw, f'{n} holds a code in clear text')
                    self.assertNotIn(bytes([jhash(k) & 0xff, 120, 180, 255]) * 8, raw, f'{n} holds raw pixels')
        ui.sh('am', 'start', '-n', f'{PKG}/kks.explorer.MainActivity')

        def arrived():
            ph = [p for p in self.boss.req('GET', '/api/state')['photos'] if p['kks'] in codes]
            return ph if len(ph) == 3 else None
        ph = self.wait_server(arrived, 'the queued photos never all reached the server', tries=360)
        by = {p['kks']: p for p in ph}
        self.assertEqual([by[k]['caption'] for k in codes], ['queued_0', 'queued_1', 'queued_2'])
        sent = [by[k].get('submitted') or by[k].get('created') or 0 for k in codes]
        self.assertEqual(sent, sorted(sent), 'the photos were not sent in the order taken')
        self.assertEqual(self.boss.req('GET', '/api/state')['equipment'].get('11LAB70AA502', {}).get('floor'), '3',
                         'the floor sent with the photo was not written')
        ui.find('Sample sheet', timeout=20)
        self.assertFalse(ui.present('photos being prepared'), 'the queue count stayed after the photos were sent')
        # an encode that fails (out of memory) keeps the photo and tries again: it arrives, and nothing is reported
        ui.adb('shell', 'am', 'broadcast', '-f', '32', '-a', 'kks.explorer.DEBUG_PHOTO', '-p', PKG, '--ei', 'fail_encodes', '2')
        ui.adb('shell', 'am', 'broadcast', '-f', '32', '-a', 'kks.explorer.DEBUG_PHOTO', '-p', PKG, '--es', 'kks', '11LAB70AA505',
               '--es', 'caption', 'retried')
        def retried():
            return [p for p in self.boss.req('GET', '/api/state')['photos'] if p['kks'] == '11LAB70AA505'] or None
        self.assertEqual(self.wait_server(retried, 'a photo whose encode failed was dropped', tries=600)[0]['caption'], 'retried')
        self.assertFalse(ui.present('A photo was not sent'), 'a retried photo was reported as not sent')
        # a photo the core refuses (a bad code) is reported, and the queue goes on
        ui.adb('shell', 'am', 'broadcast', '-f', '32', '-a', 'kks.explorer.DEBUG_PHOTO', '-p', PKG, '--es', 'kks', 'bad-code')
        ui.find('A photo was not sent', timeout=120)
        ui.find('bad-code: ', timeout=5)
        ui.tap('Dismiss', exact=True)
        time.sleep(1)
        self.assertFalse(ui.present('A photo was not sent'))

    def test_description_and_credit(self):
        """requests 2 and 3: the panel says who set a field and when; a draft description from the plant data is
        "Draft description (unchecked)" until Confirm, then "Confirmed by …" """
        plant = os.path.join(self.dir, 'plant-data')
        with open(os.path.join(plant, 'descriptions.json'), 'w') as f:
            json.dump({'11LAB70AA500': {'text': 'Feed water isolation valve', 'basis': 'e2e test'}}, f)
        with open(os.path.join(plant, 'locations.json'), 'w') as f:   # a location row and an instrument point: no conflict
            json.dump({'source': 'e2e list', 'entries': [
                {'kks': 'LAB70AA500', 'level': '14 m', 'desc': 'Feed platform'},
                {'kks': 'LAB70AA500', 'kind': 'point', 'level': '33 m', 'elev_m': 33, 'grid': 'K16 F08', 'desc': 'Feed tapping point',
                 'source': 'Maker list', 'page': 5}]}, f)
        r = subprocess.run([SERVER, 'publish-data', plant, '--config', os.path.join(self.dir, 'config.json')], cwd=self.dir,
                           capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        nura = self.member('nura', 'Nura Credit', 'nura password 1')
        r = nura.req('POST', '/api/submit', {'kind': 'equipment', 'payload': {'kks': '11LAB70AA500', 'changes': {'near': 'by the e2e stair'}}})
        self.assertEqual(r.get('status'), 'pending', r)
        sub = [x for x in self.boss.req('GET', '/api/submissions')['submissions'] if x['by'] == 'nura'][0]
        self.assertTrue(self.boss.req('POST', f'/api/submissions/{sub["id"]}/approve', {}).get('ok', True))
        self.join()
        self.open_tag()
        # the description comes before the location fields
        ui.scroll_to('Draft description (unchecked)', exact=True)
        ui.scroll_to('Feed water isolation valve', exact=True)
        # #436: the description's Cancel with something typed asks first; Keep editing keeps it, Discard drops it
        ui.scroll_to('Edit description', exact=True)
        ui.tap('Edit description', exact=True)
        ui.tap('Cancel', exact=True)                        # nothing typed: closes at once
        ui.find('Edit description', exact=True, timeout=10)
        self.assertFalse(ui.present('Discard your edits?', exact=True), 'asked about text nobody typed')
        ui.tap('Edit description', exact=True)
        ui.type_into('Feed water isolation valve', 'typed description', clear=True)
        ui.scroll_to('Cancel', exact=True)
        ui.tap('Cancel', exact=True)
        ui.find('Discard your edits?', exact=True, timeout=10)
        ui.find('The description you typed has not been saved.', exact=True)
        evidence('description-cancel-asks')
        ui.tap('Keep editing', exact=True)
        ui.find('typed description', exact=True, timeout=10)
        ui.scroll_to('Cancel', exact=True)
        ui.tap('Cancel', exact=True)
        ui.find('Discard your edits?', exact=True, timeout=10)
        ui.tap('Discard', exact=True)
        ui.find('Edit description', exact=True, timeout=10)
        self.assertFalse(ui.present('typed description', exact=True), 'Discard kept the typed text')
        ui.scroll_to('Confirm', exact=True)
        ui.tap('Confirm', exact=True)

        def confirmed():
            c = self.boss.req('GET', '/api/state')['equipment'].get('11LAB70AA500', {}).get('custom') or []
            return [x for x in c if x['k'] == 'Description']
        self.assertEqual(self.wait_server(confirmed, 'the confirmed description never reached the server')[0]['v'],
                         'Feed water isolation valve')
        # the line takes the place of "Draft description (unchecked)", above the description: with Confirm scrolled into
        # view under the pinned heading it can be just above the panel's visible top
        ui.find('Feed water isolation valve', exact=True, timeout=20)
        ui.scroll_to('Confirmed by The Manager', up=True, tries=12)
        # the instrument point beside the location row; the platform's 14 m stays the elevation (no conflict)
        ui.scroll_to('Instrument point', exact=True)
        ui.scroll_to('33 m · grid K16 F08', exact=True)
        ui.scroll_to('Source: Maker list, page 5', exact=True)
        ui.scroll_to('14 m (location list)', exact=True)
        ui.scroll_to('by the e2e stair')
        ui.find('by Nura Credit, ')                         # the author of the field, not the approver

    def test_admin_fields(self):
        """only an admin or the manager sets descriptions and valve types (switch admin-fields; the core's rule, handed
        on in the release; the server started first with KKS_UX=-admin-fields for the earlier proposal): a member's panel
        says so in one line in place
        of Confirm and Edit description, and of Confirm type and Correct type; the manager's Approvals marks a member's
        earlier proposal of a description as one to reject, with no Approve, and Approve selected leaves it and says why"""
        debuggable = ui.debuggable(PKG)
        why = ('Only an admin or the manager can change descriptions and valve types. '
               'To say how to find it, use the field How to find it; anything else, Notes.')
        approve_why = 'Members can no longer change descriptions and valve types: reject this proposal.'
        plant = os.path.join(self.dir, 'plant-data')
        cfg_path = os.path.join(self.dir, 'config.json')
        with open(os.path.join(plant, 'descriptions.json'), 'w') as f:
            json.dump({'11LAB70AA500': {'text': 'Feed water isolation valve', 'basis': 'e2e test'}}, f)
        with open(os.path.join(plant, 'tags.json')) as f:
            tags = json.load(f)
        tags.append({'id': 'sample:v1', 'sheet': 'sample', 'kks': '11LAB70AA601', 'suffix': '', 'isa': None, 'kind': 'equipment',
                     'status': 'auto', 'conf': 0.95, 'bbox': [700, 520, 820, 580], 'read': ['', ''],
                     'symbol': {'type': 'gate valve', 'actuator': 'motor', 'nc': False, 'conf': 0.9, 'bbox': [720, 590, 800, 640]}})
        with open(os.path.join(plant, 'tags.json'), 'w') as f:
            json.dump(tags, f)
        r = subprocess.run([SERVER, 'publish-data', plant, '--config', cfg_path], cwd=self.dir, capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        import functools
        with open(cfg_path) as f:
            cfg = json.load(f)
        # switched off (KKS_UX=-admin-fields, the earlier behaviour): a member's proposal of a description waits for
        # approval, as before (the same ports: the phone and the sign-ins stay)
        self.stop_server()
        self.server, _ = start_server(SERVER, self.dir, cfg, sync=True, fixed=True,
                                      popen=functools.partial(subprocess.Popen, env=dict(os.environ, KKS_UX='-admin-fields')))
        nura = self.member('nura', 'Nura Member', 'nura password 1')
        r = nura.req('POST', '/api/submit', {'kind': 'equipment', 'payload': {'kks': '11LAB70AA500', 'base': {'custom': []},
                     'changes': {'custom': [{'k': 'Description', 'v': 'Behind the pump, ask the shift'}]}}})
        self.assertEqual(r.get('status'), 'pending', r)
        proposal = [x for x in self.boss.req('GET', '/api/submissions')['submissions'] if x['by'] == 'nura'][0]['id']
        # the same server again, as released: switched on with no KKS_UX
        self.stop_server()
        self.server, _ = start_server(SERVER, self.dir, cfg, sync=True, fixed=True,
                                      popen=functools.partial(subprocess.Popen, env={k: v for k, v in os.environ.items() if k != 'KKS_UX'}))
        self.assertEqual(nura.req('GET', '/api/me')['locked_fields'], ['Description', 'Valve type'])

        def switch_on():
            if debuggable:     # (no switch named: as released; clears any left from before)
                ui.sh('am', 'broadcast', '-f', '32', '-a', 'kks.explorer.DEBUG_UX', '-p', PKG, '--es', 'on', '')
        switch_on()
        self.join('nura', 'nura password 1')
        # the member's panel: the line in place of Confirm and Edit description
        self.open_tag()
        ui.scroll_to('Draft description (unchecked)', exact=True)
        ui.scroll_to('Feed water isolation valve', exact=True)
        ui.scroll_to(why, exact=True)
        evidence('admin-fields-member-description')
        self.assertFalse(ui.present('Edit description', exact=True), 'a member is offered Edit description')
        self.assertFalse(ui.present('Confirm', exact=True), 'a member is offered Confirm')
        line = [n for n in ui.nodes() if ui.label(n) == why]
        self.assertTrue(line and line[0].get('clickable') != 'true', 'the line is a button')
        # the location fields stay a member's to change
        ui.scroll_to('Edit', exact=True)
        ui.sh('input', 'keyevent', '4')                    # close the panel
        # a valve tag: the line in place of Confirm type and Correct type
        self.open_tag('11LAB70AA601')
        ui.scroll_to('Valve type: gate valve, motor-operated (from the drawing, unchecked)', exact=True)
        ui.scroll_to(why, exact=True)
        evidence('admin-fields-member-valve')
        self.assertFalse(ui.present('Confirm type', exact=True), 'a member is offered Confirm type')
        self.assertFalse(ui.present('Correct type', exact=True), 'a member is offered Correct type')
        # the manager: Approvals marks the member's earlier proposal, Reject only
        self.leave('nura')
        switch_on()
        self.join()
        ui.tap('Manage', exact=True)
        ui.tap('Approvals', exact=True)
        ui.find(approve_why, exact=True, timeout=20)
        ui.find('Reject', exact=True)
        evidence('admin-fields-approvals')
        self.assertFalse(ui.present('Approve', exact=True), 'Approve offered on a proposal that can only be rejected')
        self.assertFalse(ui.present('Approve anyway', exact=True), 'Approve anyway offered on a proposal that can only be rejected')
        # several at once: Approve selected leaves it, and says why
        ui.tap('Select all (1)', exact=True)
        ui.tap('Approve selected (1)', exact=True)
        ui.find(f'Approved 0 of 1. Not approved: #{proposal}: members can no longer change descriptions and valve types; reject it.',
                exact=True, timeout=20)
        time.sleep(2)
        self.assertEqual([x['status'] for x in nura.req('GET', '/api/submissions?status=all')['submissions'] if x['id'] == proposal],
                         ['pending'], 'the batch approved it')
        # Reject stays and works
        ui.tap('Reject', exact=True)
        ui.find('Cancel', exact=True, timeout=10)
        ui.tap('Reject', exact=True)
        self.wait_server(lambda: [x for x in nura.req('GET', '/api/submissions?status=all')['submissions']
                                  if x['id'] == proposal and x['status'] == 'rejected'], 'the proposal was never rejected', tries=60)
        # the manager's own panel keeps Confirm and Edit description
        ui.sh('input', 'keyevent', '4')
        ui.tap('Drawings', exact=True)
        self.open_tag()
        ui.scroll_to('Edit description', exact=True)
        self.assertFalse(ui.present(why, exact=True), 'the manager is told only an admin may change it')

    def test_links_and_valve(self):
        """links between drawings (#106) and the valve type (#101, #108) on the phone, on plant data made for it: the
        sample sheet's connectors as circles (TalkBack names them) and in "Connectors on this sheet"; one target opens
        it, several ask, none says so. A valve tag's panel shows the type read from its symbol (outlined on the
        drawing), Correct type saves the person's value; a member's Confirm type waits for approval."""
        plant = os.path.join(self.dir, 'plant-data')
        cfg = os.path.join(self.dir, 'config.json')
        def plant_file(n):
            with open(os.path.join(plant, n)) as f:
                return json.load(f)

        def publish():
            r = subprocess.run([SERVER, 'publish-data', plant, '--config', cfg], cwd=self.dir, capture_output=True, text=True, timeout=60)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

        def conn(label, x, y):
            return {'label': label, 'bbox': [x, y, x + 40, y + 40], 'conf': 0.9}

        # a second sheet: the sample's drawing again; C16 continues there, D2 twice there, S3 nowhere
        sheets = plant_file('sheets.json')
        sample = next(s for s in sheets if s['id'] == 'sample')
        sample['links'] = [conn('C16', 1300, 900), conn('D2', 1400, 900), conn('S3', 1500, 900)]
        linked = dict(sample, id='linked', name='Linked sheet', links=[conn('C16', 200, 200), conn('D2', 300, 200), conn('D2', 1200, 700)])
        sheets.append(linked)
        for f in os.listdir(os.path.join(plant, 'sheets')):
            if f.startswith('sample.'):
                shutil.copy(os.path.join(plant, 'sheets', f), os.path.join(plant, 'sheets', 'linked.' + f[len('sample.'):]))
        tags = plant_file('tags.json')

        def valve(i, kks, x, typ, actuator):
            return {'id': i, 'sheet': 'sample', 'kks': kks, 'suffix': '', 'isa': None, 'kind': 'equipment', 'status': 'auto',
                    'conf': 0.95, 'bbox': [x, 520, x + 120, 580], 'read': ['', ''],
                    'symbol': {'type': typ, 'actuator': actuator, 'nc': False, 'conf': 0.9, 'bbox': [x + 20, 590, x + 100, 640]}}
        tags += [valve('sample:v1', '11LAB70AA601', 700, 'gate valve', 'motor'), valve('sample:v2', '11LAB70AA602', 1000, 'globe valve', 'none')]
        with open(os.path.join(plant, 'sheets.json'), 'w') as f: json.dump(sheets, f)
        with open(os.path.join(plant, 'tags.json'), 'w') as f: json.dump(tags, f)
        publish()
        self.join()
        # the list: every connector with where it continues
        ui.tap('More', exact=True)
        ui.tap('Connectors on this sheet (3)', exact=True)
        ui.find('continues on Linked sheet')
        ui.find("the other end isn't on any drawing in the app")
        ui.tap('Connector S3', exact=True)
        ui.find("Connector S3: the other end isn't on any drawing in the app", timeout=10)
        # on the drawing (named for TalkBack): one target opens it
        ui.tap('Fit the sheet to the screen', exact=True)     # every circle on screen
        ui.tap('Connector C16, continues on Linked sheet', exact=True)
        ui.find('Connector C16 on Linked sheet', timeout=10)
        ui.find('Linked sheet', exact=True)                  # the title
        ui.tap('Fit the sheet to the screen', exact=True)
        ui.tap('Connector C16, continues on Sample sheet', exact=True)
        ui.find('Connector C16 on Sample sheet', timeout=10)
        # several: asked which, numbered
        ui.tap('Fit the sheet to the screen', exact=True)
        ui.tap('Connector D2, continues on Linked sheet', exact=True)
        ui.find('Where does D2 continue?', exact=True)
        ui.find('Linked sheet (1 of 2)', exact=True)
        ui.tap('Linked sheet (2 of 2)', exact=True)
        ui.find('Connector D2 on Linked sheet', timeout=10)
        ui.find('Connector D2, continues on Sample sheet, elsewhere on this sheet', exact=True)
        # the valve type: read from the drawing, its symbol outlined while the panel is open
        self.open_tag('11LAB70AA601')
        ui.scroll_to('Valve type: gate valve, motor-operated (from the drawing, unchecked)', exact=True)
        ui.scroll_to('90 % sure')
        from PIL import Image
        import io
        im = Image.open(io.BytesIO(subprocess.run(ui.ADB + ['exec-out', 'screencap', '-p'], capture_output=True).stdout)).convert('RGB')
        os.makedirs(SHOTS, exist_ok=True)
        im.save(os.path.join(SHOTS, 'valve-type.png'))
        magenta = sum(1 for r, g, b in im.getdata() if 150 < r < 200 and g < 60 and 130 < b < 185)
        self.assertGreater(magenta, 50, 'the valve symbol is not outlined')
        ui.tap('Correct type', exact=True)
        ui.scroll_to('gate valve, motor-operated', exact=True)      # the field, holding the drawing's reading
        ui.type_into('gate valve, motor-operated', 'check valve', clear=True)
        # #436: Cancel with something typed asks first; Keep editing keeps it
        ui.scroll_to('Cancel', exact=True)
        ui.tap('Cancel', exact=True)
        ui.find('Discard your edits?', exact=True, timeout=10)
        ui.find('The valve type you typed has not been saved.', exact=True)
        evidence('valve-cancel-asks')
        ui.tap('Keep editing', exact=True)
        ui.find('check valve', exact=True, timeout=10)
        # a valve type being typed is the panel's: the bottom tabs say so (#465)
        ui.hide_keyboard()
        ui.tap('Manage', exact=True)
        ui.find('What you typed in the panel has not been saved.', exact=True, timeout=10)
        ui.tap('Keep editing', exact=True)
        ui.find('check valve', exact=True, timeout=10)
        # Location and notes' own Cancel, nothing typed there: closes that form only, at once; the valve type stays (#465)
        ui.scroll_to('Location and notes', exact=True)
        ui.tap('Edit', exact=True)
        ui.scroll_to('Save', exact=True)
        cancels = [n for n in ui.nodes() if ui.label(n) == 'Cancel']
        self.assertGreaterEqual(len(cancels), 1)
        x, y = ui.center(max(cancels, key=lambda n: ui.center(n)[1]))   # (the lowest: the valve form's is above)
        ui.sh('input', 'tap', str(x), str(y))
        time.sleep(1)
        self.assertFalse(ui.present('Discard your edits?', exact=True), 'asked about the other form')
        ui.scroll_to('check valve', exact=True, up=True)
        ui.scroll_to('Send', exact=True)
        ui.tap('Send', exact=True)

        def typed():
            c = self.boss.req('GET', '/api/state')['equipment'].get('11LAB70AA601', {}).get('custom') or []
            return [x for x in c if x['k'] == 'Valve type']
        self.assertEqual(self.wait_server(typed, 'the corrected valve type never reached the server'), [{'k': 'Valve type', 'v': 'check valve'}])
        ui.scroll_to('Valve type: check valve (confirmed)', exact=True, up=True)   # (the panel was scrolled down to Location)
        ui.find('Valve type: check valve (confirmed)', exact=True, timeout=20)
        ui.find("The drawing's symbol reads: gate valve, motor-operated", exact=True)
        self.assertFalse(ui.present('Confirm type', exact=True))
        self.leave()
        # a member, with the switch admin-fields turned off again (the earlier behaviour; test_admin_fields covers the
        # released one): Confirm type is a proposal; the panel says it waits and offers no second one
        if not ui.debuggable(PKG):
            return       # (the switch is set by a debug-only broadcast)
        self.member('vera', 'Vera Valve', 'vera password 1')
        ui.sh('am', 'broadcast', '-f', '32', '-a', 'kks.explorer.DEBUG_UX', '-p', PKG, '--es', 'on', '-admin-fields')
        self.join('vera', 'vera password 1')
        self.open_tag('11LAB70AA602')
        ui.scroll_to('Valve type: globe valve (from the drawing, unchecked)', exact=True)
        ui.scroll_to('Confirm type', exact=True)
        ui.tap('Confirm type', exact=True)
        ui.find('Your valve type “globe valve” is waiting for approval.', exact=True, timeout=20)
        self.assertFalse(ui.present('Confirm type', exact=True))
        subs = self.wait_server(lambda: [x for x in self.boss.req('GET', '/api/submissions?status=open')['submissions']
                                         if x['by'] == 'vera' and x['kind'] == 'equipment'], 'the proposal never reached the server')
        time.sleep(3)      # a second one would have arrived with it
        subs = [x for x in self.boss.req('GET', '/api/submissions?status=open')['submissions'] if x['by'] == 'vera' and x['kind'] == 'equipment']
        self.assertEqual(len(subs), 1, subs)
        self.assertEqual(subs[0]['payload']['changes']['custom'], [{'k': 'Valve type', 'v': 'globe valve'}])
        self.assertFalse(subs[0].get('note'), 'a note to the approver nobody wrote')

    @unittest.skipUnless(PHONE_HOST == '10.0.2.2', 'drives the emulator\'s camera app')
    def test_floor_kept_when_queued_goes(self):
        """#149: a photo of a code whose floor rides on a photo still in the queue is not asked for it, and takes that
        floor when the question is skipped. Before, the floor was read again when the photo was queued: if the queued
        photo had left the queue meanwhile (refused, lost) while the person was in the camera or the editor, this one
        went without a floor, and none was asked. (The queued photo is lost here: its picture file removed.)"""
        if not ui.debuggable(PKG):
            self.skipTest('not a debuggable build (rehearsal/release): the queued photo is lost through run-as')
        w, h = map(int, re.findall(r'(\d+)x(\d+)', ui.sh('wm', 'size'))[-1])
        code = '11LAB70AA500'

        def queue_files():
            return ui.adb('exec-out', 'run-as', PKG, 'ls', 'files/photo-queue').split()

        def hold(on):
            return ui.adb('shell', 'am', 'broadcast', '-f', '32', '-a', 'kks.explorer.DEBUG_PHOTO', '-p', PKG, '--ez', 'hold',
                          'true' if on else 'false')
        self.join()
        # a photo of the code with the floor asked for it, held in the queue (debug builds' hook)
        hold(True)
        self.addCleanup(hold, False)
        ui.adb('shell', 'am', 'broadcast', '-f', '32', '-a', 'kks.explorer.DEBUG_PHOTO', '-p', PKG, '--es', 'kks', code,
               '--es', 'caption', 'carries_the_floor', '--es', 'floor', '6')
        self.wait_server(lambda: [n for n in queue_files() if n.endswith('.json')], 'the held photo was never queued')
        self.open_tag()
        ui.scroll_to('1 photo of this tag is being prepared', exact=True)
        ui.scroll_to('Equipment: take photo', exact=True)
        ui.tap('Equipment: take photo', exact=True)
        time.sleep(2)
        self.assertFalse(ui.present('Which floor is it on?', exact=True), 'asked for a floor a queued photo of the code carries')
        self.allow_camera()
        time.sleep(5)
        ui.sh('input', 'tap', str(w // 2), str(int(h * 0.94)))      # the emulator's camera app: shutter, then confirm
        time.sleep(4)
        ui.sh('input', 'tap', str(w // 2), str(int(h * 0.94)))
        ui.find('Send', exact=True, timeout=30)
        # in the editor: the queued photo is lost (its picture gone), and the queue drops it
        ui.adb('exec-out', 'run-as', PKG, 'sh', '-c', 'rm files/photo-queue/*.px')
        hold(False)
        self.wait_server(lambda: not [n for n in queue_files() if n.endswith('.json')], 'the lost photo stayed in the queue', tries=120)
        time.sleep(2)            # (the queue's floors are brought up to date on the main thread)
        ui.tap('Send', exact=True)
        ui.find('And its tag plate?', exact=True, timeout=60)
        ui.tap('Not now', exact=True)

        def sent():
            return [p for p in self.boss.req('GET', '/api/state')['photos'] if p['kks'] == code] or None
        # (only the new photo: the held one was lost before it was sent, so the floor can only have come with this one)
        self.assertEqual([p['caption'] for p in self.wait_server(sent, 'the photo never reached the server', tries=240)], [''])
        self.assertEqual(self.boss.req('GET', '/api/state')['equipment'].get(code, {}).get('floor'), '6',
                         'the photo went without the floor it was not asked for because a queued photo carried it')

    @unittest.skipUnless(PHONE_HOST == '10.0.2.2', 'drives the emulator\'s camera app')
    def test_floor_first(self):
        """request 4: a code without a floor asks for it before the camera opens; Cancel opens no camera"""
        self.join()
        # a code with no tag on the drawing has no panel: the sample tag, which has no floor
        self.open_tag()
        ui.scroll_to('Equipment: take photo', exact=True)
        ui.tap('Equipment: take photo', exact=True)
        ui.find('Which floor is it on?', exact=True)
        ui.tap('Cancel', exact=True)
        time.sleep(2)
        self.assertTrue(ui.present('Equipment: take photo', exact=True), 'the camera opened without a floor')
        # the photo buttons wrap: "Equipment: from gallery" is on the row under "Equipment: take photo", below the screen's edge
        # when the swipes stopped with "Equipment: take photo" at the bottom (run 37899373392)
        ui.scroll_to('Equipment: from gallery', exact=True)
        ui.tap('Equipment: from gallery', exact=True)
        ui.find('Which floor is it on?', exact=True)
        ui.tap('Floor 4')
        ui.tap('Continue', exact=True)
        time.sleep(2)
        self.assertFalse(ui.present('Which floor is it on?', exact=True))
        ui.sh('input', 'keyevent', '4')                    # out of the system's photo picker

    def test_approvals_grouped(self):
        """request 5: one card per code with the equipment and tag plate photos together; Approve/Reject only, unless
        several photos of one kind compete (then "Use this one", which leaves the other kind alone); the full name; the
        code opens its tag on the drawing"""
        name = 'عمر الفني' if os.environ.get('KKS_EVIDENCE_ARABIC') else 'Omar Fullname'   # (the UI audit's L1 evidence)
        omar = self.member('omar', name, 'omar password 1')
        for cap, tag in (('', 'eq1'), ('Tag plate', 'plate1')):
            r = omar.req('POST', '/api/submit', {'kind': 'photo', 'payload': {'kks': '11LAB70AA500', 'caption': cap, 'dataUrl': self.jxl(tag)}})
            self.assertIn(r.get('status'), ('pending', 'conflict'), r)
        self.join()
        ui.tap('Manage', exact=True)
        ui.tap('Approvals', exact=True)
        if os.environ.get('KKS_EVIDENCE_QUESTIONS_ONLY'):
            # (the UI audit at the largest font size, where the cards need scrolling: only the two questions' shots)
            ui.scroll_to('Reject', exact=True)
            ui.tap('Reject', exact=True)
            ui.find('Cancel', exact=True, timeout=10)
            evidence('reject')
            ui.tap('Cancel', exact=True)
            omar.req('POST', '/api/submit', {'kind': 'photo', 'payload': {'kks': '11LAB70AA500', 'caption': 'second', 'dataUrl': self.jxl('eq2')}})
            ui.sh('input', 'keyevent', '4')
            ui.tap('Drawings', exact=True)
            ui.tap('Sync', exact=True)
            time.sleep(3)
            ui.tap('Manage', exact=True)
            ui.tap('Approvals', exact=True)
            ui.scroll_to('Use this one', exact=True)
            ui.tap('Use this one', exact=True)
            ui.find('Cancel', exact=True, timeout=10)
            evidence('use-this-one')
            return
        ui.find('Equipment photo', exact=True, timeout=20)
        ui.find('Tag plate photo', exact=True)
        self.assertTrue(ui.present('by ' + name), 'the full name of the sender')
        self.assertFalse(ui.present('by omar ·'), 'the username instead of the full name')
        self.assertFalse(ui.present('Use this one', exact=True), 'Pick offered with one photo per kind')
        self.assertEqual(sum(1 for n in ui.nodes() if ui.label(n) == '11LAB70AA500'), 1, 'one card for the code')
        # #365: Reject is final, so it asks first, naming whose proposal; Cancel leaves it waiting
        ui.tap('Reject', exact=True)
        ui.find(f'The proposal by \u2068{name}\u2069 is discarded; the submitter sees that it was rejected. This can\'t be undone.', exact=True, timeout=10)
        evidence('reject')
        ui.tap('Cancel', exact=True)
        time.sleep(1)
        self.assertEqual({x['status'] for x in omar.req('GET', '/api/submissions?status=all')['submissions']}, {'pending'})
        # a second equipment photo: now those two compete
        omar.req('POST', '/api/submit', {'kind': 'photo', 'payload': {'kks': '11LAB70AA500', 'caption': 'second', 'dataUrl': self.jxl('eq2')}})
        ui.sh('input', 'keyevent', '4')
        ui.tap('Drawings', exact=True)
        ui.tap('Sync', exact=True)
        time.sleep(3)
        ui.tap('Manage', exact=True)
        ui.tap('Approvals', exact=True)
        ui.find('Equipment photo (2)', exact=True, timeout=20)
        ui.tap('Use this one', exact=True)
        # #365: it rejects the rival for good: asked first, with how many (B2)
        ui.find('Reject the other photo?', exact=True, timeout=10)
        evidence('use-this-one')
        ui.tap('Use this one and reject the other', exact=True)

        def decided():
            subs = [x for x in omar.req('GET', '/api/submissions?status=all')['submissions'] if x['kind'] == 'photo']
            st = {x['payload'].get('caption', ''): x['status'] for x in subs}
            return st if 'approved' in st.values() else None
        st = self.wait_server(decided, 'the pick never reached the server')
        self.assertEqual(sorted(v for k, v in st.items() if not k.startswith('Tag plate')), ['approved', 'rejected'])
        self.assertEqual(st['Tag plate'], 'pending', 'Pick rejected the tag plate photo too')
        # the code opens its tag on the drawing
        ui.tap('Open on the drawing', exact=True)
        ui.find('Feed water piping system', timeout=15)
        # History: the approved photo in words, with who and when (before 2026-11-15 the rows read fields
        # /api/revisions never sent: "#" and "added_tag <id>")
        ui.tap('Manage', exact=True)
        if ui.present('Open on the drawing', exact=True):    # Manage reopened on Approvals: back to its list
            ui.sh('input', 'keyevent', '4')
        ui.scroll_to('History', exact=True)
        ui.tap('History', exact=True)
        ui.find('photo added 11LAB70AA500', timeout=20)
        self.assertTrue(ui.present(' · 20'), 'who and when under each change')
        self.assertFalse(ui.present('#', exact=True), 'a row with no number and no words')
        os.makedirs(SHOTS, exist_ok=True)        # for the UI audit: the rows at the normal and the largest font scale
        with open(os.path.join(SHOTS, 'history.png'), 'wb') as f:
            f.write(subprocess.run(ui.ADB + ['exec-out', 'screencap', '-p'], capture_output=True).stdout)
        ui.sh('settings', 'put', 'system', 'font_scale', '1.3')
        try:
            time.sleep(2)
            if not ui.present('photo added 11LAB70AA500'):    # the font change restarted the activity
                ui.tap('Manage', exact=True)
                ui.scroll_to('History', exact=True)
                ui.tap('History', exact=True)
                ui.find('photo added 11LAB70AA500', timeout=20)
            with open(os.path.join(SHOTS, 'history-font1.3.png'), 'wb') as f:
                f.write(subprocess.run(ui.ADB + ['exec-out', 'screencap', '-p'], capture_output=True).stdout)
        finally:
            ui.sh('settings', 'put', 'system', 'font_scale', '1.0')

    def test_copy_close_batch(self):
        """the user's requests of 2026-11-15: Copy beside the code in the tag panel (it says "Copied"); the panel's
        heading with Close stays in view while the panel scrolls (it scrolled away with the content before); in
        Approvals, Select all and Approve selected, and ticked ones rejected with one question"""
        # enough in the panel that it scrolls far
        r = self.boss.req('POST', '/api/submit', {'kind': 'equipment', 'payload': {'kks': '11LAB70AA500', 'base': {}, 'changes': {
            'custom': [{'k': 'Field %02d' % i, 'v': 'value %d' % i} for i in range(30)]}}})
        self.assertEqual(r.get('status'), 'approved', r)
        omar = self.member('omar', 'Omar Fullname', 'omar password 1')
        for f in ('near', 'area', 'loc'):
            r = omar.req('POST', '/api/submit', {'kind': 'equipment', 'payload': {'kks': '11LAB70AA500', 'changes': {f: 'by omar ' + f}, 'base': {}}})
            self.assertEqual(r.get('status'), 'pending', r)
        # a held one (its submitter saw notes "old", which the manager has changed since): the batch never approves it
        self.assertEqual(self.boss.req('POST', '/api/submit', {'kind': 'equipment', 'payload': {'kks': '11LAB70AA500', 'changes': {'notes': 'old'}, 'base': {}}})['status'], 'approved')
        held = omar.req('POST', '/api/submit', {'kind': 'equipment', 'payload': {'kks': '11LAB70AA500', 'changes': {'notes': 'theirs'}, 'base': {'notes': 'old'}}})['id']
        self.assertEqual(self.boss.req('POST', '/api/submit', {'kind': 'equipment', 'payload': {'kks': '11LAB70AA500', 'changes': {'notes': 'newer'}, 'base': {'notes': 'old'}}})['status'], 'approved')
        self.assertEqual({x['id']: x['status'] for x in omar.req('GET', '/api/submissions?status=all')['submissions']}[held], 'conflict')
        self.join()
        self.open_tag()
        ui.tap('Copy', exact=True)
        ui.find('Copied', exact=True, timeout=5)
        # (no snackbar of our own on Android 13 and later, which show their own preview of the clipboard)
        if int(ui.sh('getprop', 'ro.build.version.sdk').strip() or 0) < 33:
            ui.find('Copied 11LAB70AA500', exact=True, timeout=5)
        # scrolled to the last field, the heading is still there: the code, Copy and Close
        ui.scroll_to('Field 29', exact=True, tries=20)
        self.assertFalse(ui.present('Plant unit', exact=True), 'the panel did not scroll')
        for t in ('11LAB70AA500', 'Close'):
            self.assertTrue(ui.present(t, exact=True), t + ' scrolled out of view')
        ui.tap('Close', exact=True)
        time.sleep(1)
        self.assertFalse(ui.present('Field 29', exact=True), 'Close did not close the panel')
        # what was copied, pasted into the app's own search field: exactly the code
        ui.tap('Search KKS or description', exact=True)
        time.sleep(0.3)
        ui.sh('input', 'keycombination', '113', '29')     # Ctrl+A
        ui.sh('input', 'keyevent', '279')                 # Paste
        time.sleep(0.5)
        field = [n for n in ui.nodes() if n.get('focused') == 'true' and n.get('class', '').endswith('EditText')]
        self.assertEqual([n.get('text') for n in field], ['11LAB70AA500'])
        ui.hide_keyboard()
        # Approvals: all at once; the three plain ones are approved, the held one is not
        ui.tap('Manage', exact=True)
        ui.tap('Approvals', exact=True)
        ui.find('None selected', exact=True, timeout=20)
        ui.tap('Select all (4)', exact=True)
        ui.find('4 selected', exact=True)
        ui.tap('Approve selected (4)', exact=True)

        def all_approved():
            st = [x['status'] for x in omar.req('GET', '/api/submissions?status=all')['submissions'] if x['id'] != held]
            return st if st and all(x == 'approved' for x in st) else None
        self.assertEqual(len(self.wait_server(all_approved, 'Approve selected never reached the server')), 3)
        ui.find('Select all (1)', exact=True, timeout=20)
        ui.find('Approved 3 of 4.', timeout=20)
        time.sleep(3)       # (a sync round: had the batch approved the held one too, the server would know by now)
        self.assertEqual({x['id']: x['status'] for x in omar.req('GET', '/api/submissions?status=all')['submissions']}[held], 'conflict')
        self.boss.req('POST', f'/api/submissions/{held}/reject', {})
        # two more: tick one, Reject selected asks once, the other stays
        ids = []
        for f in ('near', 'area'):
            ids.append(omar.req('POST', '/api/submit', {'kind': 'equipment', 'payload': {'kks': '11LAB70AA500', 'changes': {f: 'again ' + f}, 'base': {}}})['id'])
        ui.sh('input', 'keyevent', '4')
        ui.tap('Drawings', exact=True)
        ui.tap('Sync', exact=True)
        time.sleep(3)
        ui.tap('Manage', exact=True)
        ui.tap('Approvals', exact=True)
        ui.find('Select all (2)', exact=True, timeout=20)
        # (named by the app's own number for each proposal, not the server's)
        tick = [n for n in ui.nodes() if (n.get('content-desc') or '').startswith('Select #')]
        self.assertEqual(len(tick), 2, 'one tick per proposal, named by it')
        x, y = ui.center(tick[0])
        ui.sh('input', 'tap', str(x), str(y))
        ui.find('1 selected', exact=True)
        ui.tap('Reject selected (1)', exact=True)
        ui.find('Reject 1 proposal?', exact=True)
        ui.tap('Reject 1 proposal', exact=True)
        st = self.wait_server(lambda: (lambda d: d if 'rejected' in (d[ids[0]], d[ids[1]]) else None)(
            {x['id']: x['status'] for x in omar.req('GET', '/api/submissions?status=all')['submissions']}), 'Reject selected never reached the server')
        self.assertEqual(sorted(('waiting' if x in ('pending', 'conflict') else x) for x in (st[ids[0]], st[ids[1]])), ['rejected', 'waiting'])
        ui.find('Select all (1)', exact=True, timeout=20)

    def test_panel_keyboard(self):
        """the UI/UX audit of #363 (R3): with the keyboard up in the tag panel's form, upright and on its side, the
        heading (the code, Copy, Close) stays whole between the status bar and the keyboard, and so does the field
        being typed in. Before, the window was panned up: on its side the heading went under the status bar."""
        def frame(kind):
            # dumpsys lists the insets of several windows: the visible, non-empty one of this kind
            ms = [(tuple(map(int, m.groups()[:4])), m.group(5) == 'true') for m in re.finditer(
                r'type=' + kind + r' frame=\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\][^\n]*?visible=(true|false)', ui.sh('dumpsys', 'window'))]
            ms = [x for x in ms if x[0][3] > x[0][1]]
            return next((x for x in ms if x[1]), ms[0] if ms else (None, False))

        def box(n):
            return tuple(map(int, re.findall(r'\d+', n.get('bounds'))))

        def reach(text):
            # upright: the usual slow swipes; on its side the panel's own strip is short: swipes inside it
            w, h = map(int, re.findall(r'(\d+)x(\d+)', ui.sh('wm', 'size'))[-1])
            if ui.sh('settings', 'get', 'system', 'user_rotation').strip() == '0':
                return ui.scroll_to(text, exact=True, tries=25)
            w, h = max(w, h), min(w, h)
            for _ in range(80):
                if ui.present(text, exact=True):
                    return
                ui.sh('input', 'swipe', str(w // 3), str(int(h * 0.80)), str(w // 3), str(int(h * 0.66)), '400')
            ui.find(text, exact=True, timeout=2)

        self.join()
        self.addCleanup(ui.sh, 'settings', 'put', 'system', 'user_rotation', '0')
        auto = ui.sh('settings', 'get', 'system', 'accelerometer_rotation').strip()
        if auto in ('0', '1'):
            self.addCleanup(ui.sh, 'settings', 'put', 'system', 'accelerometer_rotation', auto)
        ui.sh('settings', 'put', 'system', 'accelerometer_rotation', '0')
        for turn in ('0', '1'):
            with self.subTest('upright' if turn == '0' else 'on its side'):
                if ui.present('Close', exact=True):         # (a panel left open by the step before)
                    ui.hide_keyboard()
                    ui.tap('Close', exact=True)
                    time.sleep(1)
                ui.sh('settings', 'put', 'system', 'user_rotation', turn)
                time.sleep(3)
                # (open_tag's check reads a line far down the panel: on its side it may be below the panel's edge)
                ui.type_into('Search KKS or description', 'LAB70AA500')
                ui.tap('11LAB70AA500', exact=True)
                ui.find('Copy 11LAB70AA500', exact=True, timeout=10)
                head = {t: box(ui.find(t, exact=True)) for t in ('11LAB70AA500', 'Close')}
                title = box(ui.find('Sample sheet', exact=True))      # the app's bar: the window must not be panned
                # typing in the drawing's search leaves the panel where it is (it would cover the results). Upright only:
                # on its side the panel covers the search field (#376)
                grip = box(ui.find('Panel size: drag to resize', exact=True))
                q = sorted((x for x in ui.nodes() if x.get('class', '').endswith('EditText')), key=lambda x: box(x)[1])
                if turn == '0':
                    self.assertTrue(q, 'the search field')
                    ui.sh('input', 'tap', *map(str, ui.center(q[0])))
                    for _ in range(20):
                        if ui.keyboard_shown():
                            break
                        time.sleep(0.5)
                    self.assertTrue(ui.keyboard_shown(), 'no keyboard for the search field')
                    time.sleep(1.5)
                    g = [x for x in ui.nodes() if ui.label(x) == 'Panel size: drag to resize']
                    self.assertEqual([box(x) for x in g], [grip], 'the panel moved for the search field\'s keyboard')
                    ui.hide_keyboard()
                    time.sleep(0.5)
                reach('Edit')
                ui.tap('Edit', exact=True)
                reach('Notes')
                ui.tap('Notes', exact=True)
                for _ in range(20):
                    ime, shown = frame('ime')
                    if shown and ui.keyboard_shown():
                        break
                    time.sleep(0.5)
                self.assertTrue(shown, 'the keyboard did not come up')
                time.sleep(1.5)
                bar, _ = frame('statusBars')
                png = subprocess.run(ui.ADB + ['exec-out', 'screencap', '-p'], capture_output=True).stdout
                os.makedirs(SHOTS, exist_ok=True)
                with open(os.path.join(SHOTS, 'panel-keyboard-' + ('upright' if turn == '0' else 'side') + '.png'), 'wb') as f:
                    f.write(png)
                dp = int(re.findall(r'(\d+)', ui.sh('wm', 'density'))[-1]) / 160
                ns = ui.nodes()
                self.assertEqual([box(x) for x in ns if ui.label(x) == 'Sample sheet'], [title],
                                 'the window was panned: the app\'s bar went up under the status bar')
                for t in ('11LAB70AA500', 'Close'):
                    n = [x for x in ns if ui.label(x) == t]
                    self.assertTrue(n, f'{t} is not on screen with the keyboard up')
                    b = box(n[0])
                    self.assertGreaterEqual(b[1], bar[3], f'{t} is under the status bar: {b}, the bar ends at {bar[3]}')
                    self.assertLessEqual(b[3], ime[1], f'{t} is under the keyboard: {b}, the keyboard starts at {ime[1]}')
                    # (its text's box may lose a pixel or three as the row is laid out again: a cut one loses far more)
                    # (its box's height is not compared: uiautomator's boxes of the heading's texts come out shorter while the
                    # keyboard is up although the screenshot, saved above, shows them whole)
                    self.assertGreaterEqual(b[3] - b[1], 8 * dp, f'{t} is hidden: {b}')
                field = [x for x in ns if x.get('focused') == 'true' and x.get('class', '').endswith('EditText')]
                self.assertEqual(len(field), 1, 'no field being typed in')
                f = box(field[0])
                # the field starts under the heading, and its line being typed in is above the keyboard: on its side (448 dp
                # high, the keyboard 238 of them) the panel has about 100 dp, so a tall field may end under the keyboard
                code = box([x for x in ns if ui.label(x) == '11LAB70AA500'][0])
                self.assertGreaterEqual(f[1], code[3], f'the field is under the heading: {f}, the code ends at {code[3]}')
                self.assertGreaterEqual(min(f[3], ime[1]) - f[1], 32 * dp, f'too little of the field is above the keyboard: {f}, the keyboard starts at {ime[1]}')
                if turn == '0':
                    self.assertLessEqual(f[3], ime[1], f'the field is under the keyboard: {f}, the keyboard starts at {ime[1]}')
                ui.hide_keyboard()
                time.sleep(1)
                # the keyboard gone, the panel is back down with its grip
                self.assertTrue(ui.present('Panel size: drag to resize', exact=True), 'the grip did not come back')
                ui.tap('Close', exact=True)
                time.sleep(1)

    def test_position_required(self):
        """request 7: a new member's join forms need a position; an admin's Add a person too"""
        ui.tap('Join with a file', exact=True)
        ui.type_into('Your username', 'nopos')
        ui.type_into('Your full name', 'No Position')
        ui.tap('Save a join request…', exact=True)
        ui.find('your position (job title)', timeout=5)
        ui.type_into('Your position (job title)', 'Technician')
        ui.tap('Save a join request…', exact=True)
        time.sleep(2)
        self.assertFalse(ui.present('your position (job title).'), 'refused with a position')
        ui.sh('input', 'keyevent', '4')                    # the system's file picker
        time.sleep(1)
        ui.sh('am', 'force-stop', PKG)
        ui.sh('am', 'start', '-n', f'{PKG}/kks.explorer.MainActivity')
        self.join()
        ui.tap('Manage', exact=True)
        ui.tap('People', exact=True)
        ui.scroll_to('Position (job title)', exact=True)
        ui.type_into('Username', 'noposition')
        ui.type_into('Full name', 'No Position Either')
        ui.tap('Add', exact=True)
        ui.find('every new member needs one', timeout=10)
        self.assertFalse(any(u['username'] == 'noposition' for u in self.boss.req('GET', '/api/users?show_hidden=1')['users']))

    def test_hide_removed(self):
        """request 8: Devices → Clear removed hides removed devices (this phone's own list), Show hidden brings them back"""
        # a removed device of our own: join, be removed, join again
        self.join()
        model = ui.sh('getprop', 'ro.product.model').strip()
        for d in self.boss.req('GET', '/api/devices')['all']:
            if d['username'] == 'boss' and d['label'] == model and not d['revoked']:
                r = self.boss.req('POST', '/api/devices/revoke', {'device': d['device'], 'password': 'a long password'})
                assert r.get('ok'), r      # (a refusal would show later, as a join that finds the old device)
        ui.tap('Sync', exact=True)
        ui.find('removed from the plant', timeout=30)
        self.join()
        ui.tap('Manage', exact=True)
        ui.tap('Devices', exact=True)
        ui.scroll_to('Clear removed', exact=True)
        self.assertTrue(ui.present('· removed'), 'no removed device listed')
        ui.tap('Clear removed', exact=True)
        ui.find('Show hidden (', timeout=10)
        self.assertFalse(ui.present('· removed'), 'removed devices still listed')
        ui.tap('Show hidden (')
        ui.find('· removed', timeout=10)
        ui.find('Show', exact=True)

    def test_about(self):
        """About Walkdown (data/about.json, packed into the APK; the version and commit are the build's): before
        joining and under Manage; the version line names the commit the APK was built from, the licence and the link to
        that commit's source; a third-party part (libjxl) shows its copyright notice, a font the OFL's full text, the
        app's licence its full text, an Apache part its NOTICE file; a part's or a licence's page has one back button,
        "‹ About Walkdown" (not Manage's or the first screen's as well); a course photo's credit; light and dark (screenshots in KKS_SHOTS); a link opens
        in the browser; the accessibility statement (#440)"""
        import io
        from PIL import Image, ImageStat
        with open(os.path.join(REPO, 'data', 'about.json'), encoding='utf-8') as f:
            about = json.load(f)
        with open(os.path.join(REPO, 'VERSION'), encoding='utf-8') as f:
            version = f.read().strip()

        def paragraphs(t):      # the screen's reflow (About.kt paragraphs)
            out = []
            t = '\n'.join(x.strip().removeprefix('//').strip() for x in t.replace('\r\n', '\n').split('\n'))
            for p in re.split(r'\n[ \t]*\n', t):
                p = ' '.join(x for x in p.split('\n') if x and not re.fullmatch(r'[-=_*~]{3,}', x))
                if p:
                    out.append(p)
            return out

        def shot(name):
            png = subprocess.run(ui.ADB + ['exec-out', 'screencap', '-p'], capture_output=True).stdout
            os.makedirs(SHOTS, exist_ok=True)
            with open(os.path.join(SHOTS, name), 'wb') as f:
                f.write(png)
            return Image.open(io.BytesIO(png)).convert('L')

        def night(on):
            ui.sh('cmd', 'uimode', 'night', 'yes' if on else 'no')
            time.sleep(2)

        def back():
            ui.sh('input', 'keyevent', '4')
            time.sleep(1)

        was = 'yes' if 'yes' in ui.sh('cmd', 'uimode', 'night') else 'no'
        self.addCleanup(ui.sh, 'cmd', 'uimode', 'night', was)
        night(False)

        # before joining: the first screen's button
        ui.tap('About Walkdown', exact=True)
        line = ui.label(ui.find(f'Version {version} (commit', timeout=15))
        m = re.fullmatch(r'Version (\S+) \(commit ([0-9a-f]{12})(, with local changes)?\)', line)
        self.assertTrue(m, f'version line {line!r}')
        # the APK under test is built from this checkout's HEAD (a stale APK names another commit)
        commit = subprocess.run(['git', '-C', REPO, 'rev-parse', 'HEAD'], capture_output=True, text=True).stdout.strip()
        self.assertEqual(m.group(2), commit[:12], f'the APK names commit {m.group(2)}, this checkout is at {commit[:12]}')
        # the accessibility statement (#440): after the links, before the third-party parts; every gap, how to report one
        acc = about['accessibility']
        ui.scroll_to('Accessibility', exact=True, tries=12)
        ui.scroll_to('Known gaps:', exact=True, tries=8)
        self.assertFalse(ui.present('•', exact=True), 'the gaps\' bullets are read out (they are drawn only)')
        for t in acc['intro'] + acc['gaps'] + [acc['report']]:
            ui.scroll_to(t, exact=True, tries=6)
        ui.scroll_to('The accessibility statement in the README', exact=True, tries=4)
        ui.find(acc['url'], exact=True)
        shot('about-accessibility-light.png')
        # a part's page has one back button, the one to About; About's own page the one to the first screen
        lib = next(c for c in about['components'] if c['id'] == 'libjxl')
        row = f'{lib["name"]} · {lib["version"]}'
        ui.find('Back', exact=True)
        ui.scroll_to(row, exact=True, tries=20)
        ui.tap(row, exact=True)
        ui.find(paragraphs(lib['notice'])[0], exact=True, timeout=10)
        ui.find('‹ About Walkdown', exact=True)
        self.assertFalse(ui.present('Back', exact=True), 'a part\'s page shows the first screen\'s Back too')
        ui.tap('‹ About Walkdown', exact=True)
        ui.find(row, exact=True, timeout=10)
        ui.find('Back', exact=True)
        back()
        ui.find('Join through a server', exact=True)

        self.join()
        ui.tap('Manage', exact=True)
        ui.scroll_to('About Walkdown', exact=True, tries=12)
        ui.tap('About Walkdown', exact=True)
        ui.find(line, exact=True, timeout=15)
        ui.find(about['summary'], exact=True)
        ui.find('Licence: ' + about['license']['name'], exact=True)
        light = shot('about-light.png')
        night(True)       # the theme follows the phone's, while the screen is open
        ui.find(line, exact=True)
        dark = shot('about-dark.png')
        w, h = light.size
        mid = (0, int(h * 0.15), w, int(h * 0.85))
        lmean, dmean = (ImageStat.Stat(im.crop(mid)).mean[0] for im in (light, dark))
        self.assertGreater(lmean, 150, f'the light About is not light (mean grey {lmean:.0f})')
        self.assertLess(dmean, 100, f'the dark About is not dark (mean grey {dmean:.0f})')
        night(False)

        ui.tap('Full text of the licence', exact=True)
        ui.find(paragraphs(about['licenses'][about['license']['id']]['text'])[0], exact=True, timeout=10)
        ui.find('‹ About Walkdown', exact=True)
        self.assertFalse(ui.present('‹ Manage', exact=True), 'a licence\'s page under Manage shows "‹ Manage" too')
        ui.scroll_to(paragraphs(about['licenses'][about['license']['id']]['text'])[12], exact=True, tries=12)
        ui.find('‹ About Walkdown', exact=True)   # still there, far down the text
        back()
        ui.scroll_to(about['notice'], exact=True)
        source = about['source']['commit_url'].replace('{commit}', commit)
        ui.scroll_to(source, exact=True)
        ui.find('Source of the commit this build started from' if m.group(3) else 'Source of this version', exact=True)   # (its row's title)

        ui.find('‹ Manage', exact=True)
        ui.scroll_to(row, exact=True, tries=20)
        ui.tap(row, exact=True)
        ui.find(paragraphs(lib['notice'])[0], exact=True, timeout=10)
        ui.find('Licence: ' + lib['license_name'], exact=True)
        # one back button, the one that goes back one level (not Manage's as well)
        ui.find('‹ About Walkdown', exact=True)
        self.assertFalse(ui.present('‹ Manage', exact=True), 'a part\'s page under Manage shows "‹ Manage" too')
        shot('about-libjxl-light.png')
        ui.scroll_to(lib['license_name'], exact=True, tries=12)       # the licence's heading below the notice
        ui.scroll_to(about['licenses'][lib['license_ids'][0]]['url'], exact=True, tries=4)   # (no text in about.json: its link)
        back()
        font = next(c for c in about['components'] if 'OFL-1.1' in c['license_ids'] and c['platforms'].get('android'))
        ui.scroll_to(font['name'], exact=True, tries=20)
        ui.tap(font['name'], exact=True)
        ui.find(paragraphs(font['notice'])[0], exact=True, timeout=10)
        ui.scroll_to(paragraphs(about['licenses']['OFL-1.1']['text'])[1], exact=True)   # the OFL's own text
        ui.find('‹ About Walkdown', exact=True)   # the back button stays at the top while the text scrolls
        night(True)
        shot('about-ofl-dark.png')
        night(False)
        back()
        ui.find('‹ Manage', exact=True)          # About's main page again: Manage's back button is back
        # a part under the Apache licence with an upstream NOTICE file shows it (Apache License 2.0, 4(d))
        co = next(c for c in about['components'] if c['id'] == 'kotlinx-coroutines')
        ui.scroll_to(f'{co["name"]} · {co["version"]}', exact=True, tries=20)
        ui.tap(f'{co["name"]} · {co["version"]}', exact=True)
        ui.scroll_to(next(p for p in paragraphs(co['notice']) if 'Copyright 2016-2024 JetBrains' in p), exact=True, tries=4)
        back()

        photo = about['photos'][0]
        ui.scroll_to(photo['text'], exact=True, tries=40)
        for link in photo['links']:       # each named with its photo, for TalkBack
            ui.scroll_to(f'{link["text"]}, for: {photo["text"]}', exact=True, tries=3)
        night(True)
        shot('about-photos-dark.png')
        night(False)

        # a link goes to the browser, with the address from about.json
        url = photo['links'][-1]['url']
        # (the app that opens it is stopped first: one left from an earlier run would still hold the address)
        opener = ui.sh('cmd', 'package', 'resolve-activity', '--brief', '-a', 'android.intent.action.VIEW',
                       '-c', 'android.intent.category.BROWSABLE', '-d', url).strip().splitlines()[-1].split('/')[0]
        if opener and opener != 'No activity found':
            ui.sh('am', 'force-stop', opener)
        self.assertNotIn('dat=' + url, ui.sh('dumpsys', 'activity', 'activities'))
        ui.tap(f'{photo["links"][-1]["text"]}, for: {photo["text"]}', exact=True)
        for _ in range(20):
            if 'dat=' + url in ui.sh('dumpsys', 'activity', 'activities'):
                break
            time.sleep(0.5)
        else:
            self.fail(f'no activity was started for {url}: ' + ' | '.join(
                x.strip() for x in ui.sh('dumpsys', 'activity', 'activities').splitlines() if 'dat=' in x)[:2000])
        ui.sh('am', 'start', '-n', f'{PKG}/kks.explorer.MainActivity')

    def test_destructive(self):
        """#365 (D1, D2): "Not a tag" asks first (Cancel sends nothing; the named button does), and unlinking a
        procedure step's code asks nothing but offers Undo in its snackbar, which links it again"""
        plant = os.path.join(self.dir, 'plant-data')
        cfg = os.path.join(self.dir, 'config.json')
        with open(os.path.join(plant, 'tags.json')) as f: tags = json.load(f)
        tags.append({'id': 'sample:doubt', 'sheet': 'sample', 'kks': '11LAE31AP001', 'suffix': '', 'isa': None, 'kind': 'equipment',
                     'status': 'review', 'conf': 0.4, 'bbox': [800, 700, 920, 760], 'read': ['11LAE31', 'AP001']})
        with open(os.path.join(plant, 'tags.json'), 'w') as f: json.dump(tags, f)
        with open(os.path.join(plant, 'procedures.json'), 'w') as f:
            json.dump([{'id': 'P-1', 'title': 'Start the test pump', 'path': ['Tests'], 'page': 1,
                        'steps': [{'n': 1, 'text': 'Open the suction valve'}, {'n': 2, 'text': 'Start the pump'}]}], f)
        r = subprocess.run([SERVER, 'publish-data', plant, '--config', cfg], cwd=self.dir, capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        code = '11LAB70AA500'
        other = '11LAB70AA599'
        for k in (code, other):
            self.assertEqual(self.boss.req('POST', '/api/submit', {'kind': 'link', 'payload': {'proc': 'P-1', 'step': 1, 'kks': k, 'on': True}})['status'], 'approved')
        linked = lambda k=code: any(l['kks'] == k and l['proc'] == 'P-1' for l in self.boss.req('GET', '/api/state')['links'])
        reviewed = lambda: self.boss.req('GET', '/api/state')['reviews'].get('sample:doubt')
        self.join()
        # Not a tag: asked, and Cancel sends nothing
        ui.type_into('Search KKS or description', 'LAE31AP001')
        ui.tap('11LAE31AP001', exact=True)
        ui.scroll_to('Not a tag', exact=True)
        ui.tap('Not a tag', exact=True)
        ui.find('Mark this as not a tag?', exact=True, timeout=10)
        ui.find('It is no longer shown as a tag, on every device.', exact=True)
        evidence('not-a-tag')
        ui.tap('Cancel', exact=True)
        time.sleep(2)
        self.assertIsNone(reviewed(), 'Not a tag was sent before it was confirmed')
        ui.tap('Not a tag', exact=True)
        ui.find('Mark this as not a tag?', exact=True, timeout=10)
        ui.sh('input', 'keyevent', '4')                       # Back keeps too
        time.sleep(1)
        self.assertFalse(ui.present('Mark this as not a tag?', exact=True))
        ui.tap('Not a tag', exact=True)
        ui.find('Mark this as not a tag?', exact=True, timeout=10)
        ui.tap('Mark as not a tag', exact=True)          # (the question's button names the action)
        self.wait_server(lambda: (reviewed() or {}).get('status') == 'rejected', 'Not a tag sent nothing')
        time.sleep(2)
        if ui.present('Close', exact=True): ui.sh('input', 'keyevent', '4')     # (the panel closes itself once its tag is gone)
        # Unlink: no question, an Undo in the snackbar
        ui.tap('Procedures', exact=True)
        ui.tap('P-1  Start the test pump', exact=True, timeout=20)
        ui.tap(f'Unlink {code} from step 1', exact=True, timeout=20)
        ui.find(f'Unlinked {code} from step 1', exact=True, timeout=10)
        evidence('unlink-undo')
        self.wait_server(lambda: not linked(), 'Unlink unlinked nothing')
        ui.tap('Undo', exact=True)
        self.wait_server(linked, 'Undo did not link it again')
        ui.find(f'Unlink {code} from step 1', exact=True, timeout=20)
        # two unlinks in a row: the second joins the first in the snackbar, and Undo links both again
        ui.tap(f'Unlink {code} from step 1', exact=True)
        ui.find(f'Unlinked {code} from step 1', exact=True, timeout=10)
        ui.tap(f'Unlink {other} from step 1', exact=True, timeout=10)
        ui.find('Unlinked 2 codes', exact=True, timeout=10)
        self.wait_server(lambda: not linked() and not linked(other), 'the two unlinks never reached the server')
        ui.tap('Undo', exact=True)
        self.wait_server(lambda: linked() and linked(other), 'Undo did not link both again')

    def test_saved_place(self):
        """#366 (G2, D3, R2): turning the phone and Android stopping the app in the background bring back the open tag,
        the Edit form and what was typed in it; Back with typed text asks first (Keep editing keeps it, Discard drops
        it); Back leaves Mark a missing tag and full view before anything else"""
        PKG_ACT = f'{PKG}/kks.explorer.MainActivity'

        def typed_kept():
            # the typed text in the panel; at the largest font sizes the panel's kept scroll may leave it just out of view
            if ui.present('north door typed', exact=True): return
            try: ui.scroll_to('north door typed', exact=True, up=True, tries=6)
            except AssertionError: ui.scroll_to('north door typed', exact=True, tries=12)
        self.assertEqual(self.boss.req('POST', '/api/submit', {'kind': 'tag_add', 'payload': {'sheet': 'sample', 'bbox': [1000, 300, 1120, 360],
                                                                                           'kks': '11LAB70AA502', 'isa': '', 'note': ''}})['status'], 'approved')
        self.join()
        ui.type_into('Search KKS or description', 'LAB70AA500')
        ui.tap('11LAB70AA500', exact=True)
        ui.find('Feed water piping system', timeout=10)
        ui.scroll_to('Edit', exact=True)
        ui.tap('Edit', exact=True)
        ui.scroll_to('Near / landmark', exact=True)
        ui.type_into('Near / landmark', 'north door typed')
        # the activity made again (a font size change: turning the phone is handled in place, configChanges in the
        # manifest): the form and the text are still there
        scale = ui.sh('settings', 'get', 'system', 'font_scale').strip() or '1.0'    # (put back as it was: a run at 1.3 stays at 1.3)
        self.addCleanup(ui.sh, 'settings', 'put', 'system', 'font_scale', scale)
        pid0 = ui.sh('pidof', PKG).strip()
        ui.sh('settings', 'put', 'system', 'font_scale', '1.15' if scale != '1.15' else '1.2')
        time.sleep(3)
        typed_kept()
        ui.sh('settings', 'put', 'system', 'font_scale', scale)
        time.sleep(3)
        typed_kept()
        self.assertEqual(ui.sh('pidof', PKG).strip(), pid0, 'the font change restarted the process, not just the screen')
        # stopped by Android in the background (am kill: what the system does to a cached app), then opened again
        pid = ui.sh('pidof', PKG).strip()
        ui.sh('input', 'keyevent', '3')                       # Home
        time.sleep(2)
        ui.sh('am', 'kill', PKG)
        for _ in range(20):
            if ui.sh('pidof', PKG).strip() != pid: break
            time.sleep(0.5)
        self.assertNotEqual(ui.sh('pidof', PKG).strip(), pid, 'am kill did not stop the app')
        ui.sh('am', 'start', '-n', PKG_ACT)
        ui.find('Copy 11LAB70AA500', exact=True, timeout=30)
        typed_kept()                                          # the tag's panel, its Edit form and the typed text
        evidence('restored-after-kill')
        self.assertTrue(ui.present('11LAB70AA500', exact=True), 'not the same tag')
        # Back with typed text asks; Keep editing keeps it
        ui.sh('input', 'keyevent', '4')
        ui.find('Discard your edits?', exact=True, timeout=10)
        evidence('discard-edits')
        ui.tap('Keep editing', exact=True)
        ui.find('north door typed', exact=True, timeout=10)
        # another tag from the search, with text typed: asked first; Keep editing keeps this tag and the text
        ui.type_into('Search KKS or description', 'LAB70AA502')
        ui.tap('11LAB70AA502', exact=True, timeout=10)
        ui.find('Discard your edits?', exact=True, timeout=10)
        ui.tap('Keep editing', exact=True)
        ui.find('north door typed', exact=True, timeout=10)
        self.assertTrue(ui.present('11LAB70AA500', exact=True), 'the panel moved to the other tag')
                # Close asks too; Keep editing keeps the panel and the text
        ui.tap('Close', exact=True)
        ui.find('Discard your edits?', exact=True, timeout=10)
        ui.tap('Keep editing', exact=True)
        ui.find('north door typed', exact=True, timeout=10)
        # Back again, Discard: the form goes, the panel stays (Back closed the top layer only)
        ui.sh('input', 'keyevent', '4')
        ui.find('Discard your edits?', exact=True, timeout=10)
        ui.tap('Discard', exact=True)
        time.sleep(1)
        self.assertFalse(ui.present('north door typed', exact=True), 'Discard kept the text')
        self.assertTrue(ui.present('Copy 11LAB70AA500', exact=True), 'Discard closed the panel too')   # (its heading)
        # Back now closes the panel (nothing typed), and the app stays
        ui.sh('input', 'keyevent', '4')
        time.sleep(1)
        self.assertFalse(ui.present('Copy 11LAB70AA500', exact=True), 'Back did not close the panel')
        # full view: Back leaves it first, the app stays
        ui.tap('Full screen: the drawing only', exact=True)
        ui.find('Show the header and search', exact=True, timeout=10)
        ui.sh('input', 'keyevent', '4')
        ui.find('Full screen: the drawing only', exact=True, timeout=10)
        # Mark a missing tag: Back ends the mode, the app stays
        ui.tap('More', exact=True)
        ui.tap('Mark a missing tag', exact=True)
        ui.find('Drag a box around the tag the app missed (two fingers move the drawing)', timeout=10)
        ui.sh('input', 'keyevent', '4')
        time.sleep(1)
        self.assertFalse(ui.present('Drag a box around the tag the app missed (two fingers move the drawing)'), 'Back did not end marking')
        self.assertTrue(ui.present('Search equipment by KKS code or description'), 'Back left the app')

    def test_saved_place_more(self):
        """#426 audit pass 2: the on-screen Back buttons ask as system Back does (Setup's Back, Manage's "‹ Manage", the
        Selected list's Close); a description or tag that arrives by sync while text is typed leaves the typed text and
        the panel; Account's fields follow a change that arrives while nothing is typed in them; the reading drill's
        answer is not kept for another reading after the screen is made again; the bottom tabs' question names the
        panel when its forms hold the text"""
        PKG_ACT = f'{PKG}/kks.explorer.MainActivity'

        def kill():
            """Android stops the app in the background (am kill), then it is opened again"""
            pid = ui.sh('pidof', PKG).strip()
            ui.sh('input', 'keyevent', '3')                       # Home
            time.sleep(2)
            ui.sh('am', 'kill', PKG)
            for _ in range(20):
                if ui.sh('pidof', PKG).strip() != pid: break
                time.sleep(0.5)
            self.assertNotEqual(ui.sh('pidof', PKG).strip(), pid, 'am kill did not stop the app')
            ui.sh('am', 'start', '-n', PKG_ACT)
            time.sleep(3)

        def no_question():
            time.sleep(1.5)
            self.assertFalse(any(ui.present(q, exact=True) for q in ('Discard your edits?', 'Discard what you typed?')),
                             'asked about text nobody typed')
        # Setup: the page's own Back button asks before the typed address goes
        ui.tap('Join through a server', exact=True)
        ui.type_into('Server address', 'typed.example:1')
        ui.type_into('Username', 'typeduser')
        ui.type_into('Password', 'typed password')
        kill()                                                # the join page and what is typed come back
        ui.find('typed.example:1', exact=True, timeout=30)
        ui.find('typeduser', exact=True)
        evidence('setup-after-kill')
        self.assertFalse(ui.present('typed password'), 'the password is shown in clear')
        ui.tap('Back', exact=True)
        ui.find('Discard what you typed?', exact=True, timeout=10)
        ui.tap('Keep editing', exact=True)
        ui.find('typed.example:1', exact=True, timeout=10)
        ui.tap('Back', exact=True)
        ui.find('Discard what you typed?', exact=True, timeout=10)
        ui.tap('Discard', exact=True)
        ui.find('Join through a server', exact=True, timeout=10)
        added = self.boss.req('POST', '/api/submit', {'kind': 'tag_add', 'payload': {'sheet': 'sample', 'bbox': [1000, 300, 1120, 360],
                                                                                     'kks': '11LAB70AA502', 'isa': '', 'note': ''}})
        self.assertEqual(added['status'], 'approved', added)
        added_id = next(a['id'] for a in self.boss.req('GET', '/api/state').get('added_tags', []) if a.get('kks') == '11LAB70AA502')

        def describe(text):
            base = self.boss.req('GET', '/api/state')['equipment'].get('11LAB70AA500', {}).get('custom') or []
            nxt = [c for c in base if c['k'] != 'Description'] + [{'k': 'Description', 'v': text}]
            r = self.boss.req('POST', '/api/submit', {'kind': 'equipment', 'payload': {'kks': '11LAB70AA500', 'changes': {'custom': nxt},
                                                                                      'base': {'custom': base}}})
            self.assertEqual(r.get('status'), 'approved', r)
        describe('First description')
        self.join()

        def sync():          # (type_into has put the keyboard away: another Escape would be Back, which asks)
            ui.tap('Sync', exact=True)
            ui.find('Synced with', timeout=30)
            time.sleep(2)
        # a description that arrives while another is being typed: the typed text stays, and the bottom tabs ask in the
        # panel's words
        self.open_tag()
        ui.scroll_to('Edit description', exact=True)
        ui.tap('Edit description', exact=True)
        ui.type_into('First description', 'typed description', clear=True)   # (the field, by its text: the heading is "Description")
        describe('Second description')
        sync()
        ui.find('typed description', exact=True, timeout=10)
        ui.tap('typed description', exact=True)               # the keyboard up, then Close: the question over it (R3)
        time.sleep(1.5)
        ui.tap('Close', exact=True)
        ui.find('Discard your edits?', exact=True, timeout=10)
        evidence('discard-keyboard-up')
        ui.tap('Keep editing', exact=True)
        ui.hide_keyboard()
        ui.tap('Manage', exact=True)
        ui.find('What you typed in the panel has not been saved.', exact=True, timeout=10)
        ui.tap('Keep editing', exact=True)
        ui.find('typed description', exact=True, timeout=10)
        ui.sh('input', 'keyevent', '4')
        ui.find('Discard your edits?', exact=True, timeout=10)
        ui.tap('Discard', exact=True)
        ui.sh('input', 'keyevent', '4')                       # the panel closes
        time.sleep(1)
        # the open tag removed by a sync while its form holds text: the panel and the text stay
        ui.type_into('Search KKS or description', 'LAB70AA502')
        ui.tap('11LAB70AA502', exact=True)
        ui.find('Copy 11LAB70AA502', exact=True, timeout=10)
        try: ui.scroll_to('Edit', exact=True, up=True, tries=6)    # (the panel may open scrolled: at the largest font)
        except AssertionError: ui.scroll_to('Edit', exact=True, tries=12)
        ui.tap('Edit', exact=True)
        ui.scroll_to('Near / landmark', exact=True)
        ui.type_into('Near / landmark', 'kept near')
        r = self.boss.req('POST', '/api/submit', {'kind': 'tag_remove', 'payload': {'id': added_id}})
        self.assertEqual(r.get('status'), 'approved', r)
        sync()
        ui.find('kept near', exact=True, timeout=10)
        self.assertTrue(ui.present('Copy 11LAB70AA502', exact=True), 'the panel closed under the typed text')
        ui.scroll_to('This tag was removed from the drawing meanwhile.', up=True, tries=6)
        evidence('removed-tag-kept')
        kill()                                                # still there after Android stopped the app
        ui.find('Copy 11LAB70AA502', exact=True, timeout=30)
        ui.scroll_to('kept near', exact=True, tries=8)
        ui.sh('input', 'keyevent', '4')
        ui.find('Discard your edits?', exact=True, timeout=10)
        ui.tap('Discard', exact=True)
        time.sleep(2)                                         # nothing typed in a removed tag's panel: it closes
        self.assertFalse(ui.present('Copy 11LAB70AA502', exact=True), 'an empty panel of a removed tag stayed')
        self.assertTrue(ui.present('Search equipment by KKS code or description'), 'Discard left the app')
        # the Selected list: its Close asks before typed codes go
        ui.tap('More', exact=True)
        ui.tap('Select tags', exact=True)
        ui.tap('List', exact=True)
        ui.type_into('Add codes', '11LAB70AA500')
        kill()
        ui.find('11LAB70AA500', exact=True, timeout=30)       # the list and the typed codes come back
        evidence('selected-after-kill')
        ui.tap('Close', exact=True)
        ui.find('Discard what you typed?', exact=True, timeout=10)
        ui.tap('Discard', exact=True)
        ui.tap('Done', exact=True, timeout=10)
        # Manage: "‹ Manage" asks before typed Account text goes
        ui.tap('Manage', exact=True)
        ui.tap('Account', exact=True)
        ui.type_into('The Manager', 'Typed Name', clear=True)                  # (the Full name field, by its text)
        kill()
        ui.find('Typed Name', exact=True, timeout=30)          # Manage's Account and the typed name come back
        evidence('account-after-kill')
        ui.tap('‹ Manage', exact=True)
        ui.find('Discard your edits?', exact=True, timeout=10)
        ui.tap('Discard', exact=True)
        ui.find('Account', exact=True, timeout=10)
        # nothing typed: a new name that arrives by sync shows in the field, and leaving asks nothing
        ui.tap('Account', exact=True)
        ui.find('The Manager', exact=True, timeout=10)
        me = self.boss.req('GET', '/api/me')['user']
        self.boss.req('POST', '/api/profile', {'full_name': 'The Renamed Manager', 'position': me.get('position', '')})
        ui.find('The Renamed Manager', exact=True, timeout=200)       # (the phone syncs on its own every 2 min on screen)
        ui.tap('‹ Manage', exact=True)
        no_question()
        # the photo editor: Android stops the app while the camera app is in front; the photo comes back into the
        # editor, and the editor with its marks after another stop
        w, h = map(int, re.findall(r'(\d+)x(\d+)', ui.sh('wm', 'size'))[-1])
        ui.tap('Drawings', exact=True)
        self.open_tag()
        ui.scroll_to('Equipment: take photo', exact=True)
        ui.tap('Equipment: take photo', exact=True)
        if ui.present('Which floor is it on?', exact=True):
            ui.tap('Floor 5')
            ui.tap('Continue', exact=True)
        self.allow_camera()
        time.sleep(5)
        ui.sh('am', 'kill', PKG)                              # (Walkdown is in the background behind the camera)
        time.sleep(2)
        ui.sh('input', 'tap', str(w // 2), str(int(h * 0.94)))
        time.sleep(4)
        ui.sh('input', 'tap', str(w // 2), str(int(h * 0.94)))
        ui.find('Send', exact=True, timeout=40)
        ui.find('Add an equipment photo', exact=True)
        ui.sh('input', 'swipe', str(w // 3), str(h // 2), str(w * 2 // 3), str(h * 3 // 5), '400')    # an arrow
        time.sleep(1)
        kill()
        ui.find('Add an equipment photo', exact=True, timeout=30)
        evidence('photo-editor-after-kill')
        ui.tap('Cancel', exact=True)
        ui.find('Discard the photo?', exact=True, timeout=10)  # the arrow came back: there is something to discard
        ui.tap('Discard photo', exact=True)
        ui.sh('input', 'keyevent', '4')                        # the panel closes
        time.sleep(1)
        # the reading drill: an answer, then the screen made again (a font change): no verdict left over for whatever
        # reading shows now
        ui.tap('Learning', exact=True)
        ui.tap('HRSG Course', timeout=15)
        ui.tap('Contents', exact=True, timeout=15)
        ui.scroll_to('Reading drill', exact=True, tries=20)
        ui.tap('Reading drill', exact=True)
        ui.scroll_to('Within limits (no alarm)', tries=20)
        ui.tap('Within limits (no alarm)')
        time.sleep(1)
        self.assertTrue(any('\u2713' in ui.label(n) for n in ui.nodes()), 'the answer was not marked')
        scale = ui.sh('settings', 'get', 'system', 'font_scale').strip() or '1.0'
        self.addCleanup(ui.sh, 'settings', 'put', 'system', 'font_scale', scale)
        ui.sh('settings', 'put', 'system', 'font_scale', '1.15' if scale != '1.15' else '1.2')
        time.sleep(4)
        ui.scroll_to('Within limits (no alarm)', tries=20)
        self.assertFalse(any(('\u2713' in ui.label(n) or '\u2717' in ui.label(n)) for n in ui.nodes()),
                         'a verdict kept from before, over another reading')
        ui.sh('settings', 'put', 'system', 'font_scale', scale)
        time.sleep(3)

    def test_question_stays(self):
        """#365 review: a proposal that arrives (by sync) while Reject's question is open does not take the question
        over: the question and its button stay with the proposal it was opened for"""
        omar = self.member('omar', 'Omar Fullname', 'omar password 1')
        first = omar.req('POST', '/api/submit', {'kind': 'equipment', 'payload': {'kks': '11LAB70AA509', 'changes': {'notes': 'first one'}, 'base': {}}})
        self.join()
        ui.tap('Manage', exact=True)
        ui.tap('Approvals', exact=True)
        ui.find('11LAB70AA509', exact=True, timeout=20)
        ui.tap('Reject', exact=True)
        ui.find('The proposal by \u2068Omar Fullname\u2069 is discarded; the submitter sees that it was rejected. This can\'t be undone.', exact=True, timeout=10)
        title = [ui.label(n) for n in ui.nodes() if ui.label(n).startswith('Reject ') and ui.label(n).endswith('?')]
        self.assertEqual(len(title), 1, title)
        # a newer proposal for another code: the list puts it first once the phone has synced (every 2 min on screen)
        second = omar.req('POST', '/api/submit', {'kind': 'equipment', 'payload': {'kks': '11LAB70AA508', 'changes': {'notes': 'second one'}, 'base': {}}})
        time.sleep(130)
        self.assertTrue(ui.present(title[0], exact=True), 'the question changed under the person: ' + str([ui.label(n) for n in ui.nodes()][:20]))
        ui.tap('Reject', exact=True)
        def decided():
            st = {s['id']: s['status'] for s in omar.req('GET', '/api/submissions?status=all')['submissions']}
            return st if st.get(first['id']) != 'pending' else None
        st = self.wait_server(decided, 'the Reject never reached the server')
        self.assertEqual((st[first['id']], st[second['id']]), ('rejected', 'pending'), 'Reject decided the wrong proposal')

    def test_join_unreachable(self):
        """#371 (F2): joining a server that isn't there says so in plain words, with the address, not the socket's
        exception and errno"""
        ui.tap('Join through a server', exact=True)
        ui.type_into('Server address', '127.0.0.1:1')
        ui.type_into('Username', 'boss')
        ui.type_into('Password', 'a long password')
        ui.tap('Join', exact=True)
        ui.find("Couldn't reach the server at 127.0.0.1:1. Check the address and that this phone is on the plant's network.", exact=True, timeout=40)
        evidence('join-unreachable')
        self.assertFalse(ui.present('ECONNREFUSED'), 'the socket error is shown')

    def test_offline_state(self):
        """#372 (switch offline-state, the debug DEBUG_UX broadcast): a line under the top bar says Online; the
        server stops answering (SIGSTOP): Offline, and an edit made then adds one to the changes waiting to be sent;
        the server back and a sync: the edit reaches it, Online, nothing waiting"""
        if not ui.debuggable(PKG):
            self.skipTest('the switch is set by a debug-only broadcast')
        ui.sh('am', 'broadcast', '-f', '32', '-a', 'kks.explorer.DEBUG_UX', '-p', PKG, '--es', 'on', 'offline-state')
        self.join()
        ui.sh('am', 'broadcast', '-f', '32', '-a', 'kks.explorer.DEBUG_UX', '-p', PKG, '--el', 'offline_after', '6')
        ui.find('Online', exact=True, timeout=60)
        evidence('offline-state-online')
        self.server.send_signal(signal.SIGSTOP)
        self.addCleanup(self.server.send_signal, signal.SIGCONT)

        def state():
            for n in ui.nodes():
                t = n.get('text') or ''
                if t.startswith('Offline') or t.startswith('Online') or t.startswith('Looking for'):
                    return t
            return ''
        words = lambda n: '1 change waiting to be sent' if n == 1 else f'{n} changes waiting to be sent'
        for _ in range(60):
            t = state()
            if t.startswith('Offline'):
                break
            time.sleep(1)
        self.assertTrue(t.startswith('Offline'), t)
        # (the app may have written something of its own since its last sync: its course progress key, a report)
        m = re.match(r'Offline · (\d+) changes? waiting to be sent$', t)
        self.assertTrue(m or t == 'Offline', t)
        before = int(m.group(1)) if m else 0
        evidence('offline-state-offline')
        self.open_tag()
        ui.scroll_to('Edit', exact=True)
        ui.tap('Edit', exact=True)
        ui.scroll_to('Notes', exact=True)
        ui.type_into('Notes', 'written offline')
        ui.scroll_to('Save', exact=True)
        ui.tap('Save', exact=True)
        ui.sh('input', 'keyevent', '4')                    # close the panel
        ui.find('Offline · ' + words(before + 1), exact=True, timeout=20)
        evidence('offline-state-waiting')
        self.server.send_signal(signal.SIGCONT)
        ui.tap('Sync', exact=True)
        self.assertEqual(self.wait_server(lambda: self.boss.req('GET', '/api/state')['equipment'].get('11LAB70AA500', {}).get('notes'),
                                          'the edit made offline never arrived', tries=120), 'written offline')
        ui.find('Online', exact=True, timeout=60)
        evidence('offline-state-back')

    def test_member_pages(self):
        """requests 6, 9 and 10 as a member: the leaderboard; Updates on Manage's top level (not in Account); My
        proposals filtered by status and grouped by code"""
        tala = self.member('tala', 'Tala Member', 'tala password 1')
        now = self.boss.req('GET', '/api/state')['equipment'].get('11LAB70AA500', {}).get('notes', '')
        for note in ('first e2e note', 'second e2e note'):     # the second is held: it clashes with the first
            r = tala.req('POST', '/api/submit', {'kind': 'equipment', 'payload': {'kks': '11LAB70AA500', 'changes': {'notes': note},
                                                                                'base': {'notes': now}}})
            self.assertIn(r.get('status'), ('pending', 'conflict'), r)
        first = [x for x in self.boss.req('GET', '/api/submissions')['submissions']
                 if x['by'] == 'tala' and x['payload']['changes'].get('notes') == 'first e2e note']
        self.boss.req('POST', f'/api/submissions/{first[0]["id"]}/reject', {})
        self.join('tala', 'tala password 1')
        ui.tap('Manage', exact=True)
        ui.scroll_to('Check now', exact=True)              # Updates on the top level
        ui.scroll_to('Leaderboard', exact=True)
        ui.tap('Leaderboard', exact=True)
        ui.find('Tala Member', timeout=15)
        ui.find('The Manager')
        self.assertFalse(ui.present('tala', exact=True), 'a username on the leaderboard')
        ui.sh('input', 'keyevent', '4')
        ui.tap('Account', exact=True)
        time.sleep(1)
        for _ in range(4):
            ui.sh('input', 'swipe', '500', '1600', '500', '600', '300')
        self.assertFalse(ui.present('Check now', exact=True), 'Updates still in Account')
        ui.sh('input', 'keyevent', '4')
        ui.tap('My proposals', exact=True)
        ui.find('11LAB70AA500', exact=True, timeout=15)
        ui.find('second e2e note')
        ui.tap('Status: Rejected')
        ui.find('first e2e note', timeout=10)
        time.sleep(1)
        self.assertFalse(ui.present('second e2e note'), 'the status filter let a pending proposal through')
        ui.tap('Status: Waiting')
        ui.find('second e2e note', timeout=10)
        ui.tap('Kind: Tag plate photos')
        ui.find('Nothing matches these filters.', timeout=10)


# The suite in four parts for an emulator whose memory is capped (CLAUDE.md, Android): KKS_E2E_PART=1, 2, 3 or 4
# runs that part; each takes about ten minutes. Every test is in exactly one (checked below), so four parts are a whole
# run. (A fourth since #365: part 2 ended at 7.86 GiB with its two new tests.)
# test_courses moved from part 1 to part 2 (#190: part 1 had ended at 7.8 GiB). test_app_links is in part 3: at the
# end of part 1 it took the emulator to 7.25 GiB, of part 2 to 7.03 GiB (2026-10-16); part 3 had ended at 6.41.
# test_copy_close_batch (2026-11-16) is in part 1: at the end of part 2 it took the emulator from 7.14 to 7.67 GiB;
# part 1 had ended at 5.92 GiB. test_photo_size (a 12 MP picture through the app's own scaling) is in part 1 too: at
# the end of part 2 it took the emulator from 6.68 to 7.34 GiB (2026-11-17).
# 2026-11-18: part 3 ended at 7.90 GiB on one run (6.82 on another: the emulator's memory after booting differs by
# ~0.8 GiB) while part 2 ended at 5.79, so test_description_and_credit and test_app_links went to part 2.
# test_admin_fields (2026-11-29, switch admin-fields) is in part 4, the shortest.
PARTS = (('member_pages', 'coverage', 'multi_across', 'multi', 'floor_kept_when_queued_goes', 'course_pairing', 'copy_close_batch',
          'panel_keyboard', 'photo_size'),
         ('systems', 'diagnostics', 'dark', 'photo_queue', 'photos', 'courses', 'about', 'description_and_credit', 'app_links'),
         ('hide_removed', 'position_required', 'approvals_grouped', 'floor_first', 'links_and_valve',
          'flow', 'course_figures', 'photo_marks'),
         ('destructive', 'question_stays', 'saved_place', 'saved_place_more', 'join_unreachable', 'offline_state',
          'admin_fields'))

if __name__ == '__main__':
    tests = sorted(n[5:] for n in dir(Phone) if n.startswith('test_'))
    listed = sorted(sum(PARTS, ()))
    assert listed == tests, f'PARTS must hold every test once: it has {listed}, the tests are {tests}'
    part = os.environ.get('KKS_E2E_PART')
    if part:
        assert part in ('1', '2', '3', '4'), f'KKS_E2E_PART is 1, 2, 3 or 4, not {part!r}'
        sys.argv += [f'Phone.test_{n}' for n in PARTS[int(part) - 1]]
    unittest.main()

"""End-to-end: the Windows app in a Windows 10 or 11 VM (decision 0033), against the Nim server on this machine.
No plant data: the drawing is importer/tests/vectors/kkp-sample.pdf. The app is driven through the native UI
Automation core (uiadrive.exe, what Narrator uses) inside the VM's desktop session.
  python3 apps/windows/e2e/test_windows.py VM_IP [APP.exe] [uiadrive.exe] [SERVER] [IMPORTER]
KKS_TESTS=test_a,test_b runs only those; KKS_LAPTOP=1 and KKS_VM_KEY for a real laptop (below).
The VM: OpenSSH with the test key (~/.ssh/kks_vm), auto-logon user kks, reachable from here; the host is 192.168.122.1
from its side (libvirt's default network). See apps/windows/README.md."""
import base64, json, os, re, shutil, signal, subprocess, sys, tempfile, time, unittest, urllib.error, urllib.request, http.cookiejar

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
VM = sys.argv[1] if len(sys.argv) > 1 else '192.168.122.181'
APP = sys.argv[2] if len(sys.argv) > 2 else '/tmp/kkswin/Walkdown.exe'
DRIVER = sys.argv[3] if len(sys.argv) > 3 else '/tmp/kkswin/uiadrive.exe'
SERVER = sys.argv[4] if len(sys.argv) > 4 else '/tmp/kkslinux/kks_server'
# The switch admin-fields is on as released (only an admin or the manager sets descriptions and valve types, core
# fieldrules). The rest of this suite drives members through the earlier behaviour, so its server (here) runs with it
# turned off again (KKS_UX=-admin-fields); the admin-fields test turns it on in the app (no KKS_UX, as released).
os.environ.setdefault('KKS_UX', '-admin-fields')
IMPORTER = sys.argv[5] if len(sys.argv) > 5 else '/tmp/kksimp/kks_import'
# KKS_LAPTOP=1: a real Windows machine on the LAN (apps/windows/README.md, "A real (borrowed) Windows laptop"): this
# machine's ports stay closed to the LAN, so the server's sync port reaches it through an SSH reverse tunnel (the app
# joins 127.0.0.1), and screenshots come from its desktop session (e2e/shot.cpp), not from virsh
LAPTOP = os.environ.get('KKS_LAPTOP') == '1'
HOST = '127.0.0.1' if LAPTOP else os.environ.get('KKS_HOST_FROM_VM', '192.168.122.1')
PEER = os.environ.get('KKS_PEER', '/tmp/kksgnome/progress_peer')   # apps/gnome/e2e/progress_peer.nim: a second device
KEY = os.path.expanduser(os.environ.get('KKS_VM_KEY', '~/.ssh/kks_vm'))   # a laptop's own key (e2e/host)
del sys.argv[1:]
SSH = ['-i', KEY, '-o', 'StrictHostKeyChecking=no', '-o', 'UserKnownHostsFile=/dev/null', '-o', 'LogLevel=ERROR', '-o', 'BatchMode=yes']


def vm(cmd, check=False, stderr=False):
    r = subprocess.run(['ssh'] + SSH + ['kks@' + VM, cmd], capture_output=True, text=True, timeout=120, errors='replace')
    if check and r.returncode != 0: raise AssertionError(r.stdout + r.stderr)
    return r.stdout + r.stderr if stderr else r.stdout


def put(*files):
    subprocess.run(['scp', '-q'] + SSH + list(files) + ['kks@%s:C:/kks/' % VM], check=True, timeout=300)


# KKS_WIN_MSIX=signed.msix KKS_WIN_MSIX_CER=its.cer: test the installed MSIX instead of the plain exe (decision 0043):
# the certificate goes into LocalMachine\TrustedPeople (what IT does by policy), both are removed afterwards
MSIX, MSIX_CER = os.environ.get('KKS_WIN_MSIX'), os.environ.get('KKS_WIN_MSIX_CER')


def ui(name, lines, keep=True, sync_every=0, restart=False, env=None, during=(), app_args='', link='', burst=False):
    """run uiadrive with these script lines in the desktop session; -> (passed, log). sync_every (ms): a fresh app's
    automatic sync rounds (KKS_SYNC_EVERY); restart: a new app process on the same data (not wiped); env: more
    environment for a fresh app. during: (line, action) pairs: when the script reaches that line (a sleep with a
    number of its own, say), the action runs here while the script goes on: something changes on the server while
    the focus is where the script put it (a new script would take it away: its console window comes to the front
    first, #158). app_args: a fresh app's command line; link: a walkdown:// link opened before the script (run.ps1)"""
    during = list(during)
    # KKS_E2E_APP_ENV="NAME=value;…": more environment for every fresh app, under the test's own (the whole suite in
    # the app's dark colours: KKS_UX=win-dark-ui;KKS_TEST_SYSTEM_DARK=1)
    extra = dict(kv.split('=', 1) for kv in os.environ.get('KKS_E2E_APP_ENV', '').split(';') if '=' in kv)
    env = dict(extra, **(env or {})) or None
    path = os.path.join(tempfile.gettempdir(), name)
    with open(path, 'w') as f: f.write('\n'.join(lines) + '\n')
    put(path)
    vm('Remove-Item C:\\kks\\uia.log -ErrorAction SilentlyContinue')
    args = '-NoProfile -ExecutionPolicy Bypass -File C:\\kks\\run.ps1 -Script %s%s%s%s%s%s' % (
        name, ' -Keep' if keep and not restart else '', ' -Msix' if MSIX else '', ' -SyncEvery %d' % sync_every if sync_every else '',
        ' -Restart' if restart else '', ' -AppEnv "%s"' % ';'.join('%s=%s' % kv for kv in env.items()) if env else '')
    args += (' -AppArgs "%s"' % app_args if app_args else '') + (' -Link "%s"' % link if link else '') + (' -Burst' if burst else '')
    b64 = base64.b64encode(args.encode()).decode()
    vm('powershell -NoProfile -ExecutionPolicy Bypass -File C:\\kks\\runapp.ps1 -Exe powershell.exe -ArgB64 %s -Name kksuia' % b64)
    end = time.time() + 400
    while time.time() < end:
        time.sleep(0.5 if during else 2)
        log = vm('[Console]::OutputEncoding = [Text.Encoding]::UTF8; Get-Content C:\\kks\\uia.log -Encoding UTF8 -ErrorAction SilentlyContinue')
        while during and ('> ' + during[0][0]) in log:
            during.pop(0)[1]()
        if ' done' in log: return ('PASSED' in log and not during, log + ''.join('\n(never reached: %s)' % a for a, _ in during))
    return (False, log)


def screen_shot(path):
    """a real machine's screen (KKS_LAPTOP) into path, as a BMP: shot.exe (e2e/shot.cpp, built next to the driver)
    in the desktop session; it opens no window, so the app keeps the keyboard focus"""
    vm('Remove-Item C:\\kks\\shot.bmp -ErrorAction SilentlyContinue')
    vm('powershell -NoProfile -ExecutionPolicy Bypass -File C:\\kks\\runapp.ps1 -Exe C:\\kks\\shot.exe '
       '-ArgB64 %s -Name kksshot' % base64.b64encode(b'C:\\kks\\shot.bmp').decode())
    for _ in range(30):
        time.sleep(1)
        if vm('(Get-Item C:\\kks\\shot.bmp -ErrorAction SilentlyContinue).Length').strip() not in ('', '0'):
            time.sleep(1)       # (written at once, but let it close the file)
            subprocess.run(['scp', '-q'] + SSH + ['kks@%s:C:/kks/shot.bmp' % VM, path], check=True, timeout=120)
            return


def contrast(on, scheme='High Contrast White'):
    """a contrast theme on or off for the desktop user (e2e/contrast.ps1, in the desktop session); -> its log line"""
    vm('Remove-Item C:\\kks\\contrast.log -ErrorAction SilentlyContinue')
    args = '-NoProfile -ExecutionPolicy Bypass -File C:\\kks\\contrast.ps1 -On %d -Scheme "%s"' % (on, scheme)
    vm('powershell -NoProfile -ExecutionPolicy Bypass -File C:\\kks\\runapp.ps1 -Exe powershell.exe -ArgB64 %s -Name kkscontrast'
       % base64.b64encode(args.encode()).decode())
    for _ in range(60):
        time.sleep(1)
        out = vm('Get-Content C:\\kks\\contrast.log -ErrorAction SilentlyContinue').strip()
        if out:
            time.sleep(8)       # (Windows repaints every window in the new colours)
            return out
    return 'no answer from contrast.ps1'


def text_size(percent):
    """Windows' text size set in Settings as a person does it (e2e/textsize.ps1 drives its slider and Apply through
    UI Automation, in the desktop session); -> the driver's log"""
    now = vm('(Get-ItemProperty HKCU:\\Software\\Microsoft\\Accessibility -ErrorAction SilentlyContinue).TextScaleFactor').strip()
    if now == str(percent) or (percent == 100 and now in ('', '100')):
        return 'PASSED (already %d %%)' % percent      # (Settings' Apply is disabled when nothing changes)
    build = int(vm('[Environment]::OSVersion.Version.Build').strip() or 0)
    slider = 'Text size' if build >= 22000 else '~Drag the slider'      # (Windows 10: the slider is named by its hint)
    vm('Remove-Item C:\\kks\\textsize.log -ErrorAction SilentlyContinue')
    args = '-NoProfile -ExecutionPolicy Bypass -File C:\\kks\\textsize.ps1 -Percent %d -Slider "%s"' % (percent, slider)
    vm('powershell -NoProfile -ExecutionPolicy Bypass -File C:\\kks\\runapp.ps1 -Exe powershell.exe -ArgB64 %s -Name kkstextsize'
       % base64.b64encode(args.encode()).decode())
    for _ in range(90):
        time.sleep(1)
        out = vm('[Console]::OutputEncoding = [Text.Encoding]::UTF8; Get-Content C:\\kks\\textsize.log -Encoding UTF8 -ErrorAction SilentlyContinue')
        if 'PASSED' in out or 'ERROR' in out: return out
    return 'no answer from textsize.ps1'


def msix(args):
    """msix.ps1 in the desktop session (installs need one); -> its result line"""
    vm('Remove-Item C:\\kks\\msix.log -ErrorAction SilentlyContinue')
    b64 = base64.b64encode(('-NoProfile -ExecutionPolicy Bypass -File C:\\kks\\msix.ps1 ' + args).encode()).decode()
    vm('powershell -NoProfile -ExecutionPolicy Bypass -File C:\\kks\\runapp.ps1 -Exe powershell.exe -ArgB64 %s -Name kksmsix' % b64)
    for _ in range(60):
        time.sleep(2)
        out = vm('Get-Content C:\\kks\\msix.log -ErrorAction SilentlyContinue').strip()
        if out: return out
    return 'no answer from msix.ps1'


# Notifications ("toasts") off for the desktop user while the tests run, and the user's own setting back afterwards.
# A notification that stays until it is answered (OneDrive's "Turn On Windows Backup" with "Remind me again", any
# reminder) takes the foreground, and the keyboard focus with it, when the window in front closes (each script's
# console does): the app was no longer in front, its focus steps failed and a sync rebuilt what the keyboard had left
# (2026-10-21: test_flow, test_stale_click, test_systems_follows_sync and test_typed_text_kept on both VMs; uiadrive
# then logged the focus on "New notification from OneDrive"). The setting is read only by a new notification service
# (an administrator's restart; the VMs' user is one); ShellExperienceHost, which Windows starts again, takes the one
# already on screen with it.
TOAST_KEY = 'HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\PushNotifications'
# the user's own value, kept on the machine until it is back (a run that never got to put it back leaves it there, and
# the next run keeps that one instead of its own 0); 'unset' when the user never set it
TOAST_BEFORE = 'C:\\kks\\toasts-before.txt'
TOAST_RESTART = ("$s = @(Get-Service WpnUserService_*); if ($s.Count -eq 0) { throw 'no notification service' }; "
                 '$s | Restart-Service -Force; '
                 'Get-Process ShellExperienceHost -ErrorAction SilentlyContinue | Stop-Process -Force')


def toasts_off():
    """-> True when notifications are off now (toasts_back puts them back); False on an account that is not an
    administrator (a borrowed laptop's, e2e/host): nothing is changed there, and a notification may take the focus"""
    out = vm("$ErrorActionPreference = 'Stop'; "
             "$id = [Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent(); "
             "if (-not $id.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) { 'not an administrator' } else { "
             "if (-not (Test-Path '%(m)s')) { $v = (Get-ItemProperty '%(k)s').ToastEnabled; "
             "if ($null -eq $v) { Set-Content '%(m)s' 'unset' } else { Set-Content '%(m)s' ([string]$v) } }; "
             "Set-ItemProperty '%(k)s' ToastEnabled 0 -Type DWord; %(r)s; 'toasts off' }"
             % {'m': TOAST_BEFORE, 'k': TOAST_KEY, 'r': TOAST_RESTART}, stderr=True)
    if 'not an administrator' in out:
        print('\nnot an administrator on the test machine: notifications stay on, and one left on screen can take the '
              'keyboard focus from the app (see apps/windows/README.md)', file=sys.stderr)
        return False
    if 'toasts off' not in out:
        try: toasts_back()
        finally: raise AssertionError('notifications could not be turned off for the tests: ' + out)
    return True


def toasts_back():
    """the user's own notification setting back (kept in TOAST_BEFORE); an AssertionError when it could not be"""
    out = vm("$ErrorActionPreference = 'Stop'; "
             "if (-not (Test-Path '%(m)s')) { 'nothing to put back' } else { $v = [string](Get-Content '%(m)s' | Select-Object -First 1); "
             "if ($v.Trim() -notmatch '^[0-9]+$') { Remove-ItemProperty '%(k)s' ToastEnabled -ErrorAction SilentlyContinue } "
             "else { Set-ItemProperty '%(k)s' ToastEnabled ([int]$v.Trim()) -Type DWord }; %(r)s; Remove-Item '%(m)s'; 'toasts back' }"
             % {'m': TOAST_BEFORE, 'k': TOAST_KEY, 'r': TOAST_RESTART}, stderr=True)
    assert 'toasts back' in out or 'nothing to put back' in out, "the user's notification setting was not put back: " + out


sys.path.append(os.path.join(REPO, 'tests'))
from e2e_server import start_server  # noqa: E402  (the ports and the server start of every e2e suite, #155)


class Client:
    def __init__(self, base):
        self.base = base
        self.op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def req(self, m, p, body=None, raw=None, ctype='application/json'):
        data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
        r = urllib.request.Request(self.base + p, data=data, method=m, headers={'Content-Type': ctype} if data is not None else {})
        try:
            with self.op.open(r) as resp: return json.loads(resp.read())
        except urllib.error.HTTPError as e: return {'status': e.code, 'error': e.read().decode()}


class Windows(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.mkdtemp(prefix='kks-win-e2e-')
        cfg = {'address': '127.0.0.1', 'plant_name': 'Test plant',
               'web_dir': REPO, 'data_dir': os.path.join(REPO, 'data'), 'store': os.path.join(cls.dir, 'server.db'),
               'storage_key_file': os.path.join(cls.dir, 'storage.key'), 'plant_dir': os.path.join(cls.dir, 'plant-data'),
               'backup_dir': os.path.join(cls.dir, 'backups'), 'importer': IMPORTER,
               'glyphs': os.path.join(REPO, 'importer', 'fontlib.kgl')}
        cls.server, setup = start_server(SERVER, cls.dir, cfg, sync=True)
        cls.port, cls.sport = cfg['port'], cfg['sync_port']
        cls.boss = Client('http://127.0.0.1:%d' % cls.port)
        cls.tunnel = None
        if LAPTOP:
            cls.tunnel = subprocess.Popen(['ssh'] + SSH + ['-N', '-o', 'ExitOnForwardFailure=yes', '-o', 'ServerAliveInterval=15',
                                                           '-o', 'ServerAliveCountMax=3', '-R',
                                                           '%d:127.0.0.1:%d' % (cls.sport, cls.sport), 'kks@' + VM])
            time.sleep(3)
            assert cls.tunnel.poll() is None, 'the SSH reverse tunnel to the laptop did not open'
            # (ended even when the rest of setUpClass fails: tearDownClass then never runs)
            cls.addClassCleanup(lambda t=cls.tunnel: (t.terminate(), t.wait(5)) if t.poll() is None else None)
        assert cls.boss.req('POST', '/api/setup', {'token': setup, 'username': 'boss', 'password': 'a long password',
                                                   'full_name': 'The Manager', 'position': 'Plant manager'}).get('ok')
        with open(os.path.join(REPO, 'importer', 'tests', 'vectors', 'kkp-sample.pdf'), 'rb') as f: pdf = f.read()
        assert cls.boss.req('POST', '/api/sheets/import?id=sample&name=Sample%20sheet', raw=pdf, ctype='application/pdf').get('ok')
        for _ in range(300):
            job = cls.boss.req('GET', '/api/sheets/job')['job']
            if job['state'] != 'running': break
            time.sleep(0.2)
        assert job['state'] == 'done', job['log']
        r = cls.boss.req('POST', '/api/submit', {'kind': 'tag_add', 'payload': {'sheet': 'sample', 'bbox': [400, 300, 520, 360],
                                                 'kks': '11LAB70AA500', 'isa': '', 'note': ''}})
        assert r.get('status') == 'approved', r
        vm('New-Item -ItemType Directory -Force C:\\kks | Out-Null; Get-Process Walkdown,uiadrive -ErrorAction SilentlyContinue | Stop-Process -Force')
        time.sleep(1)
        # a synthetic picture for the photo step (blue with a white square), larger than a stored photo may be: it
        # arrives at 2560 px on its longer side (decision 0074)
        photo = os.path.join(cls.dir, 'photo.jpg')
        subprocess.run([sys.executable, '-c', 'from PIL import Image, ImageDraw; im = Image.new("RGB", (3200, 2400), (60, 90, 150)); '
                        'ImageDraw.Draw(im).rectangle([1067, 800, 2133, 1600], fill=(240, 240, 240)); im.save(%r, quality=92)' % photo], check=True)
        put(APP, DRIVER, os.path.join(HERE, 'run.ps1'), os.path.join(HERE, 'runapp.ps1'), photo)
        if LAPTOP: put(os.path.join(os.path.dirname(DRIVER), 'shot.exe'))
        if MSIX:
            put(MSIX, MSIX_CER, os.path.join(HERE, 'msix.ps1'))
            vm('Import-Certificate -FilePath C:\\kks\\%s -CertStoreLocation Cert:\\LocalMachine\\TrustedPeople | Out-Null'
               % os.path.basename(MSIX_CER))
            out = msix('-Add C:\\kks\\' + os.path.basename(MSIX))
            assert out.startswith('ok Walkdown_'), 'the MSIX did not install: ' + out
        # no notifications on screen while the tests run; put back after tearDownClass, or when a later step here fails
        if toasts_off(): cls.addClassCleanup(toasts_back)

    @classmethod
    def tearDownClass(cls):
        vm('Get-Process Walkdown,uiadrive -ErrorAction SilentlyContinue | Stop-Process -Force')
        if MSIX:      # leave the VM as it was: no package, no trusted test certificate
            msix('-Remove')
            vm('$t = (New-Object Security.Cryptography.X509Certificates.X509Certificate2 C:\\kks\\%s).Thumbprint; '
               'Remove-Item Cert:\\LocalMachine\\TrustedPeople\\$t' % os.path.basename(MSIX_CER))
        cls.server.terminate()
        cls.server.wait(5)
        shutil.rmtree(cls.dir, ignore_errors=True)

    def wait_server(self, cond, what, tries=40):
        for _ in range(tries):
            v = cond()
            if v: return v
            time.sleep(0.5)
        self.fail(what)

    def check(self, name, lines, keep=True, sync_every=0, restart=False, env=None, during=(), app_args='', link='', burst=False):
        ok, log = ui(name, lines, keep, sync_every, restart, env, during, app_args, link, burst)
        self.assertTrue(ok, log)
        return log

    JOIN = ['click\tJoin through a server', 'set\tServer address\t%s:%d', 'set\tUsername\tboss',
            'set\tPassword\ta long password', 'click\tJoin', 'wait\t~Sample sheet\t60']

    def join(self, name, **kw):
        self.check(name, [l % (HOST, self.sport) if '%' in l else l for l in self.JOIN], keep=False, **kw)

    def leave(self, user='boss'):
        """the manager removes this VM's device on the server: test_flow finds the one it joins by its label. The
        manager's password goes with it: the server asks for it when the device is the manager's own."""
        host = vm('$env:COMPUTERNAME').strip().lower()
        for d in self.boss.req('GET', '/api/devices')['all']:
            if d['username'] == user and d['label'].lower() == host and not d['revoked']:
                r = self.boss.req('POST', '/api/devices/revoke', {'device': d['device'], 'password': 'a long password'})
                assert r.get('ok'), r      # (a refusal would show later, as a join that finds the old device)

    def screenshot(self, name):
        """the VM's screen as KKS_SHOTS/<name>.png, when KKS_SHOTS names a folder (to look at by eye); else nothing"""
        out = os.environ.get('KKS_SHOTS')
        if not out: return
        os.makedirs(out, exist_ok=True)
        ppm = os.path.join(self.dir, name + '.ppm')
        if LAPTOP:
            screen_shot(ppm)
        else:
            dom = os.environ.get('KKS_VM_DOMAIN') or ('kks-win11' if VM.endswith('.20') else 'kks-win10')
            subprocess.run(['virsh', '-c', 'qemu:///system', 'screenshot', dom, ppm], capture_output=True)
        if os.path.exists(ppm):
            from PIL import Image
            im = Image.open(ppm)
            im.crop((0, 0, im.width, im.height - 48)).save(os.path.join(out, name + '.png'))   # (not the taskbar: clock, weather)

    def test_join_unreachable(self):
        """#371 (F2): joining a server that isn't there says so in plain words, with the address, not Windows' socket
        error text"""
        self.check('unreach.uia', ['click\tJoin through a server',
                                   "wait\t~Forgot your password? Ask your plant's manager for a password link\t10",   # the way back in (#449)
                                   'set\tServer address\t127.0.0.1:1', 'set\tUsername\tboss',
                                   'set\tPassword\ta long password', 'click\tJoin',
                                   "wait\t~Couldn't reach the server at 127.0.0.1:1.\t60", 'sleep\t2031', 'gone\t~refused the network connection'], keep=False,
                   during=[('sleep\t2031', lambda: self.screenshot('win-join-unreachable'))])

    def test_offline_state(self):
        """#372 (switch offline-state, KKS_UX): online, nothing waits; the server stops answering (SIGSTOP): the status
        line starts with "Offline"; an edit made then is counted as waiting to be sent; the server back: it arrives,
        nothing waits, no Offline"""
        env = {'KKS_UX': 'offline-state', 'KKS_OFFLINE_AFTER': '6'}
        self.join('off0.uia', sync_every=2000, env=env)
        self.check('off1.uia', ['resize\tDrawings\t1100\t700', 'wait\t~Last sync \t60', 'gone\t~Offline\t5', 'sleep\t1001'],
                   during=[('sleep\t1001', lambda: self.screenshot('win-offline-online'))])
        self.server.send_signal(signal.SIGSTOP)
        self.addCleanup(self.server.send_signal, signal.SIGCONT)
        note = 'written offline (Windows %s)' % time.strftime('%H:%M:%S')
        self.check('off2.uia', ['wait\t~Offline · \t90', 'resize\tDrawings\t1100\t700', 'sleep\t1003',
                                'set\tSearch equipment by KKS code or description\tLAB70AA500', 'select\t~11LAB70AA500',
                                'click\tShow on the drawing', 'click\tEdit', 'set\tNotes\t' + note, 'click\tSave',
                                'wait\t~waiting to be sent · \t30', 'resize\tDrawings\t1100\t700', 'sleep\t1002'],
                   during=[('sleep\t1003', lambda: self.screenshot('win-offline-offline')),
                           ('sleep\t1002', lambda: self.screenshot('win-offline-waiting'))])
        self.server.send_signal(signal.SIGCONT)
        self.wait_server(lambda: self.boss.req('GET', '/api/state')['equipment'].get('11LAB70AA500', {}).get('notes') == note,
                         'the edit made offline never arrived', tries=240)
        self.check('off3.uia', ['gone\t~waiting to be sent\t90', 'gone\t~Offline\t60', 'wait\t~Last sync \t30'])
        # (the shared server's notes back as they were: test_flow waits for its own)
        r = self.boss.req('POST', '/api/submit', {'kind': 'equipment', 'payload': {'kks': '11LAB70AA500', 'changes': {'notes': ''},
                                                                                    'base': {'notes': note}}})
        self.assertEqual(r.get('status'), 'approved', r)

    def test_status_wraps(self):
        """#371 (UI audit after fixes, N-1): a plain-words error in the main window's status line (Sync now to an address
        that isn't there) is a sentence or two; in a narrow window the bottom row grows so its second line shows, instead
        of being cut after the first"""
        self.join('wrap0.uia')
        self.check('wrap1.uia', ['click\tManage', 'resize\tManage\t640\t700', 'click\tAccount',
                                 'set\tSync with an address (host:port@device)\t127.0.0.1:1@abc', 'click\tSync now',
                                 "wait\t~Couldn't sync with 127.0.0.1:1. Check that the device is on\t60",
                                 "height\t~Couldn't sync with 127.0.0.1:1.\t30", 'sleep\t1500'],
                   during=[('sleep\t1500', lambda: self.screenshot('win-status-wraps'))])

    def test_about(self):
        """About Walkdown (about.nim, from the compiled-in data/about.json): from the setup screen's button and F1, and
        from Manage once joined. It says the version with the commit the exe was built from and links that commit's
        source; Walkdown's licence and its full text; the Windows app's parts, each with its notice and licence texts
        (libjxl's BSD notice, a font's OFL); the course photos' credits with their links; the accessibility statement
        (#440); Copy details; Esc closes"""
        with open(os.path.join(REPO, 'VERSION')) as f: version = f.read().strip()
        with open(APP, 'rb') as f:
            m = re.search(rb'kks-explorer/tree/([0-9a-f]{40})', f.read())
        self.assertIsNotNone(m, 'the exe names no commit (kksl/buildinfo: -d:kksCommit from build.sh, or git at compile time)')
        commit = m.group(1).decode()
        notice = 'Notice and licences of the selected part'
        with open(os.path.join(REPO, 'data', 'about.json'), encoding='utf-8') as f:
            acc = json.load(f)['accessibility']
        agpl = 'GNU Affero General Public License v3.0 or later'
        self.check('about0.uia', ['wait\tJoin through a server\t60', 'click\tAbout Walkdown…', 'wait\tAbout Walkdown\t20',
                                  # (UI Automation drops a static text's "&": "P&ID" is read as "PID")
                                  'wait\t~Find plant equipment on P\t5', 'wait\t~ drawings by KKS code\t5',
                                  'wait\t~Version %s (commit %s' % (version, commit[:12]),
                                  'wait\tBy Walkdown contributors. Licence: %s.' % agpl,
                                  'wait\t~It comes with ABSOLUTELY NO WARRANTY.',
                                  'value\tSource of this version\thttps://github.com/5wHN28Dg/kks-explorer/tree/' + commit,
                                  'wait\tOpen the source',
                                  # the accessibility statement (#440): in a read-only field, with the README's link
                                  'value\tAccessibility statement\t%s' % acc['intro'][0][:60],
                                  'value\tAccessibility statement\t• %s' % acc['gaps'][0][:50],
                                  'value\tAccessibility statement\t%s' % acc['report'][:50],
                                  'wait\tOpen the accessibility statement in the README', 'sleep\t2004',
                                  # the first part is shown at once: libjxl with its BSD notice
                                  'wait\tlibjxl 0.12.0 · BSD 3-Clause License', 'value\t%s\tJPEG XL photos' % notice,
                                  'value\t%s\tCopyright (c) the JPEG XL Project Authors.' % notice,
                                  'sleep\t2001',
                                  # a font: its copyright and the whole SIL Open Font License
                                  'pick\t~Atkinson Hyperlegible', 'value\t%s\tCopyright 2020 Braille Institute' % notice,
                                  'value\t%s\tSIL OPEN FONT LICENSE Version 1.1' % notice,
                                  'pick\tlibjxl 0.12.0 · BSD 3-Clause License', 'value\t%s\tJPEG XL photos' % notice,
                                  # a course photo's credit and its links
                                  'pick\tPhoto: Didier Duforest, CC BY-SA 4.0, via Wikimedia Commons',
                                  'wait\tCC BY-SA 4.0 · https://creativecommons.org/licenses/by-sa/4.0\t10',
                                  'wait\t~Wikimedia Commons · https://commons.wikimedia.org/wiki/File:Edna_reflex',
                                  'sleep\t2002',
                                  'click\tCopy details', 'wait\t~Copied the version\t10',
                                  # Walkdown's own licence, in full, in a window of its own
                                  'click\tLicence text…', 'value\t%s\tGNU AFFERO GENERAL PUBLIC LICENSE' % agpl,
                                  'value\t%s\tVersion 3, 19 November 2007' % agpl,
                                  # Esc from the focused text closes its window (a multi-line edit sends its parent
                                  # WM_CLOSE: the page went, an empty window stayed)
                                  'press\t%s\t0x1B' % agpl, 'gone\t' + agpl, 'wait\tAbout Walkdown',
                                  # Esc closes About, from the notice's text too; F1 opens it again
                                  'press\t%s\t0x1B' % notice, 'gone\tAbout Walkdown',
                                  'keys\tJoin through a server\t0x70', 'wait\tAbout Walkdown\t20',
                                  'wait\t~Version %s (commit %s' % (version, commit[:12]),
                                  'keys\t%s\t0x1B' % notice, 'gone\tAbout Walkdown'], keep=False,
                   during=[('sleep\t2001', lambda: self.screenshot('about-setup')),
                           ('sleep\t2004', lambda: self.screenshot('about-accessibility')),
                           ('sleep\t2002', lambda: self.screenshot('about-photo'))])
        # joined: Manage → About Walkdown…
        self.join('ajoin.uia')
        self.check('about1.uia', ['click\tManage', 'click\tAbout Walkdown…', 'wait\tAbout Walkdown\t20',
                                  'wait\t~Version %s (commit %s' % (version, commit[:12]), 'sleep\t2003',
                                  'keys\t%s\t0x1B' % notice, 'gone\tAbout Walkdown', 'wait\tManage'],
                   during=[('sleep\t2003', lambda: self.screenshot('about-manage'))])
        self.leave()

    def test_draw_timing(self):
        """KKS_DRAW_TIMING's draw lines (viewer.nim drawNote): the window's Direct2D target (GPU or
        software), each paint and each tile's render are timed while the drawing is zoomed in step by step and panned;
        the summary is printed (a real laptop's GPU against the VMs' WARP)"""
        self.join('djoin.uia', env={'KKS_DRAW_TIMING': '1'})
        zoom = ['keys\tDrawing\t0x6B', 'sleep\t700'] * 8
        pan = ['keys\tDrawing\t0x27,0x27,0x27,0x28,0x28', 'sleep\t700', 'keys\tDrawing\t0x25,0x25,0x26,0x26', 'sleep\t700'] * 3
        self.check('draw0.uia', ['wait\tDrawing\t10', 'sleep\t1000'] + zoom + pan + ['sleep\t1500'],
                   during=[('sleep\t1500', lambda: self.screenshot('draw-zoomed'))])
        # (the plain exe's data folder, or the MSIX package's: KKS_WIN_MSIX)
        log = vm('@(Get-Content "$env:LOCALAPPDATA\\Walkdown\\timing.log", '
                 '"$env:LOCALAPPDATA\\Packages\\Walkdown_*\\LocalCache\\Local\\Walkdown\\timing.log" '
                 '-ErrorAction SilentlyContinue) -join "`n"')
        lines = [l.strip() for l in log.splitlines() if l.startswith('draw: ')]
        target = [l for l in lines if l.startswith('draw: render target ')]
        self.assertTrue(target, 'no render target line in timing.log:\n' + log[-2000:])
        def times(prefix):
            return sorted(float(m.group(1)) for l in lines if l.startswith(prefix)
                          for m in [re.search(r' ([0-9.]+) ms$', l)] if m)
        paints, tiles = times('draw: paint '), times('draw: tile ')
        self.assertTrue(paints and tiles, 'no paint or tile times in timing.log:\n' + log[-2000:])
        def summary(t):
            return 'n=%d median %.2f p95 %.2f max %.2f ms' % (len(t), t[len(t) // 2], t[int(len(t) * 0.95)], t[-1])
        print('\n%s; paints %s; tiles %s' % (target[0][len('draw: '):], summary(paints), summary(tiles)), file=sys.stderr)
        self.leave()

    def test_dark_drawings(self):
        """Dark drawings: a setting with three choices in the sidebar. The drawings follow Windows' app mode until the
        person says otherwise (KKS_TEST_SYSTEM_DARK stands in for it); Always dark turns the sheet light-on-dark at
        once (dark paper, light lines, as drawn on the screen), Always light restores it, the choice survives a
        restart of the app (this device's store), and holds against the system's mode"""
        light, dark = {'KKS_TEST_SYSTEM_DARK': '0'}, {'KKS_TEST_SYSTEM_DARK': '1'}
        self.join('djoin.uia', env=light)
        self.check('dark0.uia', ['wait\tDark drawings\t10', 'chosen\tFollow theme', 'shade\tDrawing\tlight',
                                 'choose\tAlways dark', 'chosen\tAlways dark', 'shade\tDrawing\tdark',
                                 'choose\tAlways light', 'chosen\tAlways light', 'shade\tDrawing\tlight',
                                 'choose\tAlways dark', 'shade\tDrawing\tdark',
                                 # the choices are a group of their own: an arrow key on the check box after them
                                 # does not move into it and choose another
                                 'keys\tSelect tags\t0x26', 'sleep\t700', 'chosen\tAlways dark', 'shade\tDrawing\tdark',
                                 'state\tSelect tags\toff', 'sleep\t500'], env=light)
        # zoomed in: the vector tiles (Direct2D on the workers) are dark too
        self.check('dark1.uia', ['keys\tDrawing\t0x6B,0x6B,0x6B,0x6B,0x6B,0x6B', 'sleep\t1500', 'shade\tDrawing\tdark',
                                 'click\tFit the sheet (0)'], env=light)
        self.check('dark2.uia', ['wait\t~Sample sheet\t60', 'chosen\tAlways dark', 'shade\tDrawing\tdark',
                                 'choose\tAlways light', 'shade\tDrawing\tlight', 'sleep\t500'], restart=True, env=light)
        # the system in dark mode: always light holds; following it, the drawings are dark
        self.check('dark3.uia', ['wait\t~Sample sheet\t60', 'chosen\tAlways light', 'shade\tDrawing\tlight',
                                 'choose\tFollow theme', 'chosen\tFollow theme', 'shade\tDrawing\tdark', 'sleep\t500'],
                   restart=True, env=dark)
        self.check('dark4.uia', ['wait\t~Sample sheet\t60', 'chosen\tFollow theme', 'shade\tDrawing\tlight'],
                   restart=True, env=light)
        # Windows' own setting, read from the registry (no stand-in): "Choose your default app mode" dark, then as it was
        key = 'HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Themes\\Personalize'
        was = vm('(Get-ItemProperty -Path %s -Name AppsUseLightTheme -ErrorAction SilentlyContinue).AppsUseLightTheme' % key).strip()
        def app_mode(v):
            vm('if (-not (Test-Path %s)) { New-Item -Path %s | Out-Null }; Set-ItemProperty -Path %s -Name AppsUseLightTheme -Value %s -Type DWord' % (key, key, key, v), check=True)
        try:
            app_mode(0)
            self.check('dark5.uia', ['wait\t~Sample sheet\t60', 'chosen\tFollow theme', 'shade\tDrawing\tdark'], restart=True)
            app_mode(1)
            self.check('dark6.uia', ['wait\t~Sample sheet\t60', 'chosen\tFollow theme', 'shade\tDrawing\tlight'], restart=True)
        finally:
            if was in ('0', '1'): app_mode(was)
            else: vm('Remove-ItemProperty -Path %s -Name AppsUseLightTheme -ErrorAction SilentlyContinue' % key)
        self.leave()

    DARK_UI = {'KKS_UX': 'win-dark-ui'}

    def surfaces(self, shade, title=True):
        """the main window's controls and its title bar, each `shade` (dark or light) as drawn (`title`: a contrast
        theme colours the title bar its own way)"""
        # (the check box and the radio buttons are low in the sidebar: the keyboard on the check box scrolls them into
        # view, a Shift press changes nothing)
        return ['hover\tDrawing', 'sleep\t200', 'surface\tDrawings\t' + shade, 'surface\tEquipment by system…\t' + shade,
                'surface\tSearch equipment by KKS code or description\t' + shade] + \
               (['titlebar\tDrawings\t' + shade] if title else []) + [
                'press\tSelect tags\t0x10', 'sleep\t300', 'surface\tSelect tags\t' + shade,
                'surface\tFollow theme\t' + shade, 'press\tSearch equipment by KKS code or description\t0x10', 'sleep\t300']

    def test_dark_ui(self):
        """#377, switch win-dark-ui: in Windows' dark app mode the app's own controls are dark (the tabs, buttons, the
        search field, check boxes and radio buttons, the title bar, a window of its own with its tree), light in light
        mode, and they follow a change of the app mode while the app runs (Settings writes AppsUseLightTheme; the app
        reads it at WM_SETTINGCHANGE and once a second). Switched off, dark mode leaves them light (as before)."""
        dark = dict(self.DARK_UI, KKS_TEST_SYSTEM_DARK='1')
        self.course_files()
        self.join('dujoin.uia', env=dark)
        self.check('du0.uia', ['wait\t~Sample sheet\t60'] + self.surfaces('dark') +
                   ['click\tEquipment by system…', 'wait\tEquipment by system\t20',
                    'surface\tSearch codes, systems, descriptions\tdark',
                    'titlebar\tSearch codes, systems, descriptions\tdark'], env=dark)
        self.screenshot('win-dark-ui-systems')
        self.check('du0b.uia', ['keys\tSearch codes, systems, descriptions\t0x1B', 'gone\tEquipment by system',
                                'click\tManage', 'wait\tAccount\t20', 'surface\tAccount\tdark'])
        self.screenshot('win-dark-ui-manage')
        # a question (the task dialog is light whatever the mode): the app's own dialog, dark, the keyboard on the
        # safe answer; Escape keeps (nothing reverted)
        revs = len(self.boss.req('GET', '/api/revisions')['revisions'])
        self.check('du0q.uia', ['click\tHistory', 'wait\tRevert\t20', 'click\tRevert', 'wait\tRevert this change?\t20',
                                'surface\tRevert this change?\tdark', 'titlebar\tRevert this change?\tdark',
                                'dialog\tRevert this change?\tThis writes a new change that undoes it',
                                'sleep\t800', 'focused\tCancel', 'sleep\t300'])
        self.screenshot('win-dark-ui-question')
        self.check('du0r.uia', ['press\tCancel\t0x1B', 'gone\tRevert this change?', 'wait\tRestore'])
        time.sleep(3)      # (a revert would have reached the server by the next sync)
        self.assertEqual(len(self.boss.req('GET', '/api/revisions')['revisions']), revs)
        # a course (Instrumentation and control: no plant data): its window, its rail and its page's rich text dark
        self.check('du0s.uia', ['click\tLearning', 'select\t~Instrumentation and control', 'click\tOpen the course',
                                'wait\t~Instrumentation and control — 0 of 77 solved\t30', 'select\t4 · 4–20 mA',
                                'click\tOpen the selected page', 'wait\tOne value, four signals\t20',
                                'surface\tOpen the selected page\tdark',
                                'titlebar\tOpen the selected page\tdark', 'click\tPause', 'wait\tPlay\t10', 'sleep\t500'])
        self.screenshot('win-dark-ui-course')
        self.check('du0t.uia', ['close\tOpen the selected page', 'gone\tOpen the selected page', 'click\tDrawings',
                                'wait\t~Sample sheet\t20'])
        self.check('du0c.uia', ['click\tDrawings', 'wait\t~Sample sheet\t20', 'sleep\t500'])
        self.screenshot('win-dark-ui-drawings')
        # a ticked check box and a chosen radio button (a tick and a dot, not only a colour), the keyboard on the box
        self.check('du0d.uia', ['resize\tDrawings\t1240\t700', 'toggle\tSelect tags', 'state\tSelect tags\ton',
                                'press\tSelect tags\t0x10', 'sleep\t500'])
        self.screenshot('win-dark-ui-ticked')
        self.check('du0e.uia', ['toggle\tSelect tags', 'state\tSelect tags\toff', 'sleep\t300'])
        # a button under the mouse and one held down (their looks), and the keyboard in Equipment by system's tree (the
        # selected item's focus ring)
        self.check('du0f.uia', ['hover\tEquipment by system…', 'holddown\tCoverage…', 'sleep\t500'])
        self.screenshot('win-dark-ui-hover-pressed')
        self.check('du0g.uia', ['letgo\tCoverage…', 'click\tEquipment by system…', 'wait\tEquipment by system\t20',
                                'press\tSearch codes, systems, descriptions\t0x09,0x09', 'sleep\t700'])
        self.screenshot('win-dark-ui-tree-focus')
        self.check('du0h.uia', ['keys\tSearch codes, systems, descriptions\t0x1B', 'gone\tEquipment by system',
                                'hover\tDrawing'])     # (the mouse away from the buttons for the later steps)
        # light mode, the switch on: as before
        self.check('du1.uia', ['wait\t~Sample sheet\t60'] + self.surfaces('light'), restart=True,
                   env=dict(self.DARK_UI, KKS_TEST_SYSTEM_DARK='0'))
        self.screenshot('win-dark-ui-light')
        # switched off: light whatever the mode
        self.check('du2.uia', ['wait\t~Sample sheet\t60'] + self.surfaces('light'), restart=True,
                   env={'KKS_TEST_SYSTEM_DARK': '1'})
        # Windows' own setting (no stand-in), changed while the app runs
        key = 'HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Themes\\Personalize'
        was = vm('(Get-ItemProperty -Path %s -Name AppsUseLightTheme -ErrorAction SilentlyContinue).AppsUseLightTheme' % key).strip()
        def app_mode(v):
            vm('if (-not (Test-Path %s)) { New-Item -Path %s | Out-Null }; Set-ItemProperty -Path %s -Name AppsUseLightTheme -Value %s -Type DWord' % (key, key, key, v), check=True)
        try:
            app_mode(1)
            self.check('du3.uia', ['wait\t~Sample sheet\t60'] + self.surfaces('light') +
                       ['sleep\t1501'] + self.surfaces('dark') + ['sleep\t1502'] + self.surfaces('light'),
                       restart=True, env=self.DARK_UI, during=[('sleep\t1501', lambda: app_mode(0)),
                                                              ('sleep\t1502', lambda: app_mode(1))])
        finally:
            if was in ('0', '1'): app_mode(was)
            else: vm('Remove-ItemProperty -Path %s -Name AppsUseLightTheme -ErrorAction SilentlyContinue' % key)
        # a contrast theme (a light one) wins over the dark app mode: the system's colours, light; off again, while the
        # app runs, the dark colours come back
        put(os.path.join(HERE, 'contrast.ps1'))
        try:
            self.assertIn('contrast 1 True', contrast(1))
            self.check('du4.uia', ['wait\t~Sample sheet\t60', 'sleep\t1000'] + self.surfaces('light', title=False), restart=True, env=dark)
            self.screenshot('win-dark-ui-contrast')
        finally:
            self.assertIn('contrast 0 True', contrast(0))
        self.check('du5.uia', self.surfaces('dark'))
        self.leave()

    def test_text_size(self):
        """#377, switch win-text-size: at Windows' text size of 150 % (set in Settings, as a person does) the app's text
        is larger and nothing is cut off or overlaps (`fits`: every label, field, button, check box and list measured in
        its own font) on the Drawings tab, Manage, Account, a tag's panel and Equipment by system; the size changes
        while the app runs (back to 100 % and up again). Switched off, the text stays at its size (as before)."""
        env = {'KKS_UX': 'win-text-size', 'KKS_TIMING': '1'}
        put(os.path.join(HERE, 'textsize.ps1'))
        self.course_files()
        # the setup screen (the ways to join) at Windows' largest text, 225 %, then joining as usual
        try:
            self.assertIn('PASSED', text_size(225))
            self.check('tssetup.uia', ['wait\tJoin through a server\t60', 'sleep\t1000', 'fits\tJoin through a server'],
                       keep=False, env=env)
            self.screenshot('win-text-225-setup')
        finally:
            text_size(100)
        self.join('tsjoin.uia', env=env)
        whole = ['wait\t~Sample sheet\t60', 'fits\tDrawings', 'click\tManage', 'wait\tAccount\t20', 'fits\tAccount',
                 'click\tAccount', 'wait\t‹ Manage\t20', 'fits\t‹ Manage', 'click\tDrawings', 'wait\t~Sample sheet\t20',
                 'set\tSearch equipment by KKS code or description\tLAB70', 'select\t~11LAB70AA500',
                 'click\tShow on the drawing', 'wait\tCopy\t20', 'fits\tCopy',
                 'click\tEquipment by system…', 'wait\tEquipment by system\t20', 'fits\tSearch codes, systems, descriptions',
                 'keys\tSearch codes, systems, descriptions\t0x1B', 'gone\tEquipment by system']
        try:
            self.assertIn('PASSED', text_size(150))
            self.check('ts0.uia', whole + ['height\tEquipment by system…\t44'], restart=True, env=env)
            self.screenshot('win-text-150-drawings')
            self.check('ts0b.uia', ['click\tManage', 'click\tAccount', 'wait\t‹ Manage\t20', 'sleep\t500'])
            self.screenshot('win-text-150-account')
            # switched off: the text at its size whatever Windows says
            self.check('ts1.uia', ['wait\t~Sample sheet\t60', 'click\tDrawings', 'wait\tEquipment by system…\t20',
                                   'sleep\t500'], restart=True, env={})
            self.check('ts1b.uia', ['height\tEquipment by system…\t28\t32'])
            # while the app runs: back to 100 %, then 150 % again
            self.check('ts2.uia', ['wait\t~Sample sheet\t60', 'click\tDrawings', 'wait\tEquipment by system…\t20',
                                   'set\tSearch equipment by KKS code or description\tLAB70', 'select\t~11LAB70AA500',
                                   'click\tShow on the drawing', 'wait\tCopy\t20', 'height\tEquipment by system…\t44'],
                       restart=True, env=env)
            self.assertIn('PASSED', text_size(100))
            self.check('ts3.uia', ['sleep\t2000', 'fits\tDrawings', 'fits\tCopy', 'height\tEquipment by system…\t28\t32'])
            self.assertIn('PASSED', text_size(150))
            self.check('ts4.uia', ['sleep\t2000', 'fits\tDrawings', 'fits\tCopy', 'height\tEquipment by system…\t44'])
            # the largest sizes: 200 % and Windows' maximum, 225 %, while the app runs: the main screen with a tag,
            # Manage, an error in the status line (a sync to an address that can't be reached), Equipment by system,
            # and a course in a window at the profile's smallest width (360 px)
            for pct in (200, 225):
                self.assertIn('PASSED', text_size(pct))
                # (the window within the VM's 800 px screen, so the status line's last row is in the screenshots)
                self.check('ts5.uia', ['resize\tDrawings\t1240\t700', 'sleep\t2500', 'fits\tDrawings', 'fits\tCopy',
                                       'click\tManage', 'click\tAccount', 'wait\t‹ Manage\t20',
                                       'set\tSync with an address (host:port@device)\t192.0.2.1:9@nobody', 'click\tSync now',
                                       'sleep\t4000', 'fits\t‹ Manage'])
                self.screenshot('win-text-%d-sync-error' % pct)
                self.check('ts5b.uia', [
                                       'click\tDrawings', 'wait\tEquipment by system…\t20', 'click\tEquipment by system…',
                                       'wait\tEquipment by system\t20', 'fits\tSearch codes, systems, descriptions',
                                       'keys\tSearch codes, systems, descriptions\t0x1B', 'gone\tEquipment by system',
                                       # tabs with nothing or little in them (no procedures, an empty review queue)
                                       'click\tProcedures', 'sleep\t800', 'fits\tProcedures'])
                self.screenshot('win-text-%d-procedures' % pct)
                self.check('ts5c.uia', ['click\tReview', 'sleep\t800', 'fits\tReview'])
                self.screenshot('win-text-%d-review' % pct)
                self.check('ts5d.uia', [
                                       'click\tLearning', 'select\t~Instrumentation and control', 'click\tOpen the course',
                                       'wait\t~Instrumentation and control — \t30', 'resize\tOpen the selected page\t360\t640',
                                       'sleep\t1000', 'fits\tOpen the selected page'])
                self.screenshot('win-text-%d-course-360' % pct)
                self.check('ts6.uia', ['close\tOpen the selected page', 'gone\tOpen the selected page', 'click\tDrawings',
                                       'wait\tEquipment by system…\t20', 'click\tManage', 'click\tAccount',
                                       'wait\t‹ Manage\t20', 'sleep\t500'])
                self.screenshot('win-text-%d-account' % pct)
                self.check('ts7.uia', ['click\tDrawings', 'wait\tEquipment by system…\t20', 'sleep\t500', 'fits\tCopy'])
                self.screenshot('win-text-%d-drawings' % pct)
            # with the dark colours too (win-dark-ui, dark app mode): the course window's own rows, at 200 %
            self.assertIn('PASSED', text_size(200))
            both = dict(env, KKS_UX='win-text-size,win-dark-ui', KKS_TEST_SYSTEM_DARK='1')
            self.check('ts8.uia', ['wait\t~Sample sheet\t60', 'click\tLearning', 'select\t~Instrumentation and control',
                                   'click\tOpen the course', 'wait\t~Instrumentation and control — \t30', 'sleep\t1500',
                                   'surface\tOpen the selected page\tdark', 'fits\tOpen the selected page'],
                       restart=True, env=both)
            self.screenshot('win-text-200-dark-course')
            self.check('ts9.uia', ['close\tOpen the selected page', 'gone\tOpen the selected page'])
        finally:
            text_size(100)
        # how long each live change took (fonts and every page laid out again: the app holds still meanwhile, P1)
        print('\n' + vm('Get-Content $env:LOCALAPPDATA\\Walkdown\\timing.log -ErrorAction SilentlyContinue'), file=sys.stderr)
        self.leave()

    def test_multi(self):
        """Select tags, then one place, one note and one photo for all of them (core /api/submit-many). Selecting: a box
        dragged on the drawing (one tag in it has no code: refused, said), search results (the keyboard's way) and a
        tag button of the drawing (a screen reader's way); one is turned off in the List; a cap (KKS_MAX_PICK)"""
        b = self.boss
        tags = {'11LAC10AP001': [600, 300, 720, 360], '11LAC10AP002': [800, 300, 920, 360],
                '11LAC10AP003': [600, 500, 720, 560], '11LAC20AA101': [800, 500, 920, 560], '': [960, 500, 1060, 560]}
        for k, bb in tags.items():
            r = b.req('POST', '/api/submit', {'kind': 'tag_add', 'payload': {'sheet': 'sample', 'bbox': bb, 'kks': k,
                                                                             'isa': '', 'note': ''}})
            self.assertEqual(r.get('status'), 'approved', r)
        r = b.req('POST', '/api/submit', {'kind': 'equipment', 'payload': {'kks': '11LAC10AP002',
                                          'changes': {'floor': '1', 'notes': 'Old note'}}})
        self.assertEqual(r.get('status'), 'approved', r)
        self.join('mjoin.uia', env={'KKS_MAX_PICK': '3'})
        def pick(code, n):
            return ['set\tSearch equipment by KKS code or description\t' + code[2:], 'select\t~' + code,
                    'click\tSelect or unselect', 'wait\t%d selected\t10' % n]
        self.check('multi0.uia', [
            'toggle\tSelect tags', 'state\tSelect tags\ton', 'wait\t0 selected\t10',
            # a box from 11LAC20AA101 over the unread tag next to it: the code is added, the unread one refused
            # the panel opened beside the drawing: the whole sheet again, so the unread tag is in view too
            'click\tFit the sheet (0)', 'wait\t~Unread tag, \t20',
            'wait\t~11LAC20AA101, \t20', 'boxdrag\tDrawing\t~11LAC20AA101, \t2.3\t1.1',
            'wait\t1 selected\t10', "wait\t~Tags without a code can't be selected: review them first\t10",
            'wait\t~, in the selection\t10'] +
            pick('11LAC10AP001', 2) + pick('11LAC10AP002', 3) + [
            # a fourth over the cap: not added, and said
            'set\tSearch equipment by KKS code or description\tLAC10AP003', 'select\t~11LAC10AP003',
            'click\tSelect or unselect', 'wait\t~At most 3 tags at once: send these first\t10', 'wait\t3 selected\t5',
            # a tag button of the drawing toggles too (off, then on again)
            'click\t~11LAC10AP001, ', 'wait\t2 selected\t10', 'click\t~11LAC10AP001, ', 'wait\t3 selected\t10',
            # a tag opened from elsewhere (Equipment by system) would end the mode: asked first; Cancel keeps it all
            'click\tEquipment by system…', 'wait\tEquipment by system\t20',
            'set\tSearch codes, systems, descriptions\tLAC10AP003', 'wait\t~ found\t20',
            'select\t~11LAC10AP003 · ', 'click\tShow the selected code on its drawing',
            'wait\tLeave Select tags?\t10', 'wait\t~the 3 selected codes are dropped\t5', 'click\tCancel',
            'gone\tLeave Select tags?', 'state\tSelect tags\ton', 'wait\t3 selected\t5',
            'keys\tSearch codes, systems, descriptions\t0x1B', 'gone\tEquipment by system',
            # the List: turn the box-selected code off
            'click\tList', 'wait\tSelected codes\t10', 'state\t~11LAC20AA101\ton', 'toggle\t~11LAC20AA101',
            'wait\t2 selected\t10', 'state\t~11LAC20AA101\toff', 'click\tClose the list', 'gone\tSelected codes',
            # Place for all: a floor; one of the two has another floor already, so the app asks first
            'click\tPlace for all…', 'wait\tPlace for all\t10', 'set\tFloor (0–10)\t3', 'click\tSend',
            'wait\t~1 of 2 already have a floor; it will be replaced.\t10', 'click\tReplace',
            'wait\t~Sent for 2 codes · saved\t20', 'state\tSelect tags\toff'])
        want = {'11LAC10AP001': '3', '11LAC10AP002': '3', '11LAC10AP003': '', '11LAC20AA101': ''}
        def floors():
            eq = b.req('GET', '/api/state')['equipment']
            got = {k: eq.get(k, {}).get('floor', '') for k in want}
            return got if got == want else None
        self.wait_server(floors, 'the floors never reached the server: %s' % b.req('GET', '/api/state')['equipment'], tries=80)
        # Note for all: appended under each code's own note; Escape on the drawing ends the mode first, once
        self.check('multi1.uia', ['toggle\tSelect tags', 'wait\t0 selected\t10', 'keys\tDrawing\t0x1B',
                                  'state\tSelect tags\toff', 'toggle\tSelect tags', 'wait\t0 selected\t10',
                                  # Escape in the middle of a box being dragged: the mode ends and no box stays drawn
                                  # (the button still down: the box goes at Escape, not only at the button up;
                                  # the pre-fix app left 1252 px of it, 8C33BF once the mode was off)
                                  'escdrag\tDrawing\t0.15\t0.15\t0.85\t0.85\thold', 'state\tSelect tags\toff',
                                  'sleep\t500', 'pixels\tDrawing\t1A59D9\t40', 'pixels\tDrawing\t8C33BF\t40',
                                  'mouseup\tDrawing', 'sleep\t300', 'pixels\tDrawing\t8C33BF\t40',
                                  'toggle\tSelect tags', 'wait\t0 selected\t10'] +
                   pick('11LAC10AP002', 1) + pick('11LAC10AP003', 2) + [
                   'click\tNote for all…', 'wait\tNote for all\t10'] +
                   # a code picked while the form is open isn't in its send: it stays selected, the mode on
                   pick('11LAC10AP001', 3) + [
                   'set\tNote\tChecked on the walkdown', 'click\tSend',
                   'wait\t~Sent for 2 codes · saved\t20', 'gone\tNote for all', 'state\tSelect tags\ton',
                   'wait\t1 selected\t10', 'keys\tDrawing\t0x1B', 'state\tSelect tags\toff'])
        want2 = {'11LAC10AP002': 'Old note\nChecked on the walkdown', '11LAC10AP003': 'Checked on the walkdown',
                 '11LAC10AP001': ''}
        def notes():
            eq = b.req('GET', '/api/state')['equipment']
            got = {k: eq.get(k, {}).get('notes', '') for k in want2}
            return got if got == want2 else None
        self.wait_server(notes, 'the notes never reached the server', tries=80)
        # Photo for all: a photo needs each code's floor, and 11LAC10AP003 has none: asked first, for that code only
        # (11LAC10AP001 keeps its floor 3), and sent with the photo. The question belongs to the selection: it closes
        # when the mode ends, and a second click on Photo for all doesn't open a second one
        ask = 'Which floor is 11LAC10AP003 on?'
        self.check('multi2.uia', ['toggle\tSelect tags', 'wait\t0 selected\t10'] + pick('11LAC10AP001', 1) +
                   pick('11LAC10AP003', 2) + [
                   'click\tPhoto for all…', 'wait\t%s\t10' % ask,
                   'wait\t~1 of the 2 selected codes has none yet: 11LAC10AP003. Enter its floor\t5',
                   'wait\t~for this code only: the other code keeps its floor.\t5', 'gone\tPhoto to mark up',
                   'keys\tDrawing\t0x1B', 'state\tSelect tags\toff', 'gone\t' + ask,
                   'toggle\tSelect tags', 'wait\t0 selected\t10'] + pick('11LAC10AP001', 1) + pick('11LAC10AP003', 2) + [
                   'click\tPhoto for all…', 'wait\t%s\t10' % ask, 'click\tPhoto for all…', 'sleep\t500',
                   # not a floor: said, the question stays
                   'set\tFloor of the codes without one (0–10)\t12', 'click\tContinue',
                   'wait\tFloor: a whole number from 0 to 10 (the height goes in Elevation).\t10',
                   'set\tFloor of the codes without one (0–10)\t4', 'click\tContinue',
                   'wait\tPhoto to mark up\t30', 'gone\t' + ask,       # (one question: none is left behind)
                   'set\tCaption (optional)\tWith its floor', 'click\tSend', 'wait\t~Photo queued for 2 codes\t20',
                   'state\tSelect tags\toff', 'wait\t~Photo sent for 2 codes · saved · floor 4 saved for 1\t90'])
        want3 = {'11LAC10AP001': '3', '11LAC10AP003': '4'}
        def floors3():
            eq = b.req('GET', '/api/state')['equipment']
            got = {k: eq.get(k, {}).get('floor', '') for k in want3}
            return got if got == want3 else None
        self.wait_server(floors3, 'the floor never went with the photo: %s' % b.req('GET', '/api/state')['equipment'], tries=80)
        # a round's windows close with it: the List and a form left open are gone once the mode ends
        self.check('multi3.uia', ['toggle\tSelect tags', 'wait\t0 selected\t10'] + pick('11LAC10AP001', 1) + [
                   'click\tList', 'wait\tSelected codes\t10', 'click\tNote for all…', 'wait\tNote for all\t10',
                   'keys\tDrawing\t0x1B', 'state\tSelect tags\toff', 'gone\tSelected codes', 'gone\tNote for all'])
        # one picture through the mark-up editor, sent once for both codes (both have a floor now: nothing is asked);
        # the editor outlives its round (the mode ended, a new selection begun meanwhile): it sends for its own codes
        # and leaves the new selection alone
        self.check('multi4.uia', ['toggle\tSelect tags', 'wait\t0 selected\t10'] + pick('11LAC10AP001', 1) +
                   pick('11LAC10AP003', 2) + [
                   'click\tPhoto for all…', 'wait\tPhoto to mark up\t30', 'keys\tDrawing\t0x1B', 'state\tSelect tags\toff',
                   'toggle\tSelect tags', 'wait\t0 selected\t10'] + pick('11LAC10AP002', 1) + [
                   # queued at once (kept on disk, compressed on the queue's worker thread), then one submit-many
                   'set\tCaption (optional)\tBoth drains', 'click\tSend', 'wait\t~Photo queued for 2 codes\t20',
                   'state\tSelect tags\ton', 'wait\t1 selected\t10', 'wait\t~Photo sent for 2 codes · saved\t90',
                   'state\tSelect tags\ton', 'wait\t1 selected\t10',
                   # a tag opened from elsewhere with a selection: OK ends the mode and opens the tag
                   'click\tEquipment by system…', 'wait\tEquipment by system\t20',
                   'set\tSearch codes, systems, descriptions\tLAC10AP003', 'wait\t~ found\t20',
                   'select\t~11LAC10AP003 · ', 'click\tShow the selected code on its drawing',
                   'wait\t~the selected code is dropped\t10', 'click\tLeave Select tags', 'state\tSelect tags\toff',
                   'wait\t11LAC10AP003\t10', 'keys\tSearch codes, systems, descriptions\t0x1B', 'gone\tEquipment by system'])
        def photos():
            ph = [p for p in b.req('GET', '/api/state').get('photos', []) if p.get('caption') == 'Both drains']
            ok = sorted(p['kks'] for p in ph) == ['11LAC10AP001', '11LAC10AP003'] and all(p.get('file') for p in ph)
            return ph if ok else None
        ph = self.wait_server(photos, 'the photos never reached the server', tries=80)
        self.assertEqual(len({p['file'] for p in ph}), 1, 'one image for both codes: %s' % ph)
        self.leave()

    def test_multi_member(self):
        """A member's Photo for all on codes without a floor (the user, 2026-10-10: a member could not get past "set
        the floors first", a floor needs approval before it counts): the floor is asked first, for the codes that have
        none, and goes with the photo as the member's own floor proposals. The selection is of codes, not of one
        drawing's tags: a search result of another drawing joins it and the drawing stays, switching drawings keeps
        it, and the List takes typed codes (each must be on some drawing) and shows each code's drawings"""
        b = self.boss
        self.other_sheet()
        p1, p2, p3, p4 = '11LAD10AP001', '11LAD10AP002', '11LAD10AP003', '11LAD10AP004'
        for sheet, k, bb in (('sample', p1, [600, 800, 720, 860]), ('sample', p2, [800, 800, 920, 860]),
                             ('sample', p3, [1000, 800, 1120, 860]), ('other', p4, [600, 800, 720, 860]),
                             ('other', p3, [800, 800, 920, 860])):
            r = b.req('POST', '/api/submit', {'kind': 'tag_add', 'payload': {'sheet': sheet, 'bbox': bb, 'kks': k,
                                                                             'isa': '', 'note': ''}})
            self.assertEqual(r.get('status'), 'approved', r)
        r = b.req('POST', '/api/submit', {'kind': 'equipment', 'payload': {'kks': p2, 'changes': {'floor': '2'}}})
        self.assertEqual(r.get('status'), 'approved', r)
        if 'mona' not in [u['username'] for u in b.req('GET', '/api/users').get('users', [])]: self.member('mona', 'Mona Member')
        self.check('mmjoin.uia', ['click\tJoin through a server', 'set\tServer address\t%s:%d' % (HOST, self.sport),
                                  'set\tUsername\tmona', 'set\tPassword\tmona password 1', 'click\tJoin',
                                  'wait\t~Sample sheet\t60'], keep=False, sync_every=3000, env={'KKS_MAX_PICK': '4'})
        search = 'set\tSearch equipment by KKS code or description\t'
        codes_field = 'KKS codes to add (separated by spaces, commas or new lines)'
        self.check('mmember0.uia', [
            'wait\tSample sheet — Walkdown\t10', 'toggle\tSelect tags', 'wait\t0 selected\t10',
            search + p1[2:], 'select\t~' + p1, 'click\tSelect or unselect', 'wait\t1 selected\t10',
            # a result of the other drawing: its code joins the selection, this drawing and the mode stay
            search + p4[2:], 'select\t~' + p4, 'click\tSelect or unselect',
            'wait\t~%s (on Other drawing) selected, 2 selected\t10' % p4, 'wait\t2 selected\t10', 'sleep\t500',
            'wait\tSample sheet — Walkdown\t5', 'gone\tOther drawing — Walkdown', 'state\tSelect tags\ton',
            # the other drawing opened from the sheet list: the selection is kept, and its tag shows as selected there
            'pick\t~Other drawing  (', 'wait\tOther drawing — Walkdown\t20', 'wait\t2 selected\t5',
            'state\tSelect tags\ton', 'wait\t~%s, \t20' % p4, 'wait\t~, in the selection\t10',
            # the List: typed codes (lower case, commas, a line break), one unknown (named, left in the field), one
            # already there; each row names the code's drawings
            'click\tList', 'wait\tSelected codes\t10', 'state\t~%s  (\ton' % p4, 'state\t~Other drawing)\ton',
            # the open List follows the selection: a code unselected from the search is off there, and on again
            search + p1[2:], 'select\t~' + p1, 'click\tSelect or unselect', 'wait\t1 selected\t10',
            'state\t~%s  (\toff' % p1, 'state\t~%s  (\ton' % p4,
            'select\t~' + p1, 'click\tSelect or unselect', 'wait\t2 selected\t10', 'state\t~%s  (\ton' % p1,
            'settext\t%s\t%s, %s\\n11XXX99ZZ999 %s' % (codes_field, p2.lower(), p3, p1), 'click\tAdd codes',
            'wait\t~2 codes added · 1 already selected · not on any drawing, not added: 11XXX99ZZ999 · 4 selected\t10',
            'wait\t4 selected\t10', 'value\t%s\t11XXX99ZZ999' % codes_field,
            'state\t~%s  (\ton' % p2, 'state\t~Sample sheet, Other drawing)\ton',       # (p3 is on both)
            # the cap holds for typed codes too
            'settext\t%s\t11LAB70AA601' % codes_field, 'click\tAdd codes',
            'wait\t~0 codes added · 1 left out (at most 4 tags at once: send these first) · 4 selected\t10',
            'click\tClose the list', 'gone\tSelected codes',
            # Photo for all: three of the four have no floor: asked once, naming them; the other keeps its own
            'click\tPhoto for all…', 'wait\tWhich floor are these 3 codes on?\t10',
            'wait\t~3 of the 4 selected codes have none yet: %s, %s, %s. Enter their floor\t5' % (p4, p1, p3),       # (in the order picked)
            'wait\t~for these codes only: the other code keeps its floor.\t5',
            'click\tContinue', 'wait\tFloor: a whole number from 0 to 10 (the height goes in Elevation).\t10',
            'set\tFloor of the codes without one (0–10)\t5', 'click\tContinue', 'wait\tPhoto to mark up\t30',
            'gone\tWhich floor are these 3 codes on?', 'set\tCaption (optional)\tSame corner', 'click\tSend',
            'wait\t~Photo queued for 4 codes\t20', 'state\tSelect tags\toff',
            'wait\t~Photo sent for 4 codes · 4 await approval · floor 5 proposed for 3 (awaits approval)\t90'])
        def proposals():
            subs = [x for x in b.req('GET', '/api/submissions?status=open')['submissions'] if x.get('by') == 'mona' or
                    x.get('username') == 'mona' or x.get('by_name') == 'Mona Member']
            ph = sorted(x['payload'].get('kks') for x in subs if x['kind'] == 'photo')
            return subs if ph == [p1, p2, p3, p4] else None
        subs = self.wait_server(proposals, 'the photo never reached the server for all four codes: %s'
                                % b.req('GET', '/api/submissions?status=open'), tries=80)
        fl = {x['payload']['kks']: x['payload'].get('changes', {}).get('floor') for x in subs if x['kind'] == 'equipment'}
        self.assertEqual(fl, {p1: '5', p3: '5', p4: '5'}, 'a floor proposal for each code without a floor, none for the other')
        # the floors are on their way (the member's own open proposals): the next Photo for all asks nothing
        self.check('mmember1.uia', ['toggle\tSelect tags', 'wait\t0 selected\t10',
                                    search + p4[2:], 'select\t~' + p4, 'click\tSelect or unselect', 'wait\t1 selected\t10',
                                    search + p2[2:], 'select\t~' + p2, 'click\tSelect or unselect', 'wait\t2 selected\t10',
                                    'click\tPhoto for all…', 'wait\tPhoto to mark up\t30',
                                    'gone\tWhich floor is %s on?' % p4, 'click\tCancel', 'gone\tPhoto to mark up',
                                    'keys\tDrawing\t0x1B', 'state\tSelect tags\toff'])
        for x in sorted(subs, key=lambda x: x['id']):
            r = b.req('POST', '/api/submissions/%s/approve' % x['id'], {})
            self.assertFalse(r.get('error'), r)
        st = b.req('GET', '/api/state')
        self.assertEqual({k: st['equipment'].get(k, {}).get('floor') for k in (p1, p2, p3, p4)},
                         {p1: '5', p2: '2', p3: '5', p4: '5'})
        ph = [x for x in st.get('photos', []) if x.get('caption') == 'Same corner']
        self.assertEqual(sorted(x['kks'] for x in ph), [p1, p2, p3, p4])
        self.assertEqual(len({x['file'] for x in ph}), 1, 'one image for the four codes: %s' % ph)
        self.leave('mona')

    def test_multi_clash(self):
        """Place for all asks before replacing a floor. A floor changed on the server while that question is open (the
        app keeps syncing meanwhile) is a clash, held, not overwritten: what is sent as each code's base is what the
        app showed before it asked"""
        b = self.boss
        for k, bb in {'11LAC40AP001': [1100, 300, 1200, 360], '11LAC40AP002': [1100, 400, 1200, 460]}.items():
            r = b.req('POST', '/api/submit', {'kind': 'tag_add', 'payload': {'sheet': 'sample', 'bbox': bb, 'kks': k,
                                                                             'isa': '', 'note': ''}})
            self.assertEqual(r.get('status'), 'approved', r)
        r = b.req('POST', '/api/submit', {'kind': 'equipment', 'payload': {'kks': '11LAC40AP002', 'changes': {'floor': '1'}}})
        self.assertEqual(r.get('status'), 'approved', r)
        self.join('mcjoin.uia', sync_every=2000)
        def pick(code, n):
            return ['set\tSearch equipment by KKS code or description\t' + code[2:], 'select\t~' + code,
                    'click\tSelect or unselect', 'wait\t%d selected\t10' % n]
        # the question is left open while the floor changes on the server; one script throughout: a new script's
        # console window can come to the front, and a message box that is not active ignores its OK being pressed (#158)
        def floor5():
            r = b.req('POST', '/api/submit', {'kind': 'equipment', 'payload': {'kks': '11LAC40AP002', 'changes': {'floor': '5'},
                                                                                'base': {'floor': '1'}}})
            self.assertEqual(r.get('status'), 'approved', r)
        self.check('mclash0.uia', ['toggle\tSelect tags', 'wait\t0 selected\t10'] + pick('11LAC40AP001', 1) +
                   pick('11LAC40AP002', 2) + [
                   'click\tPlace for all…', 'wait\tPlace for all\t10', 'set\tFloor (0–10)\t3', 'click\tSend',
                   'wait\t~1 of 2 already have a floor; it will be replaced.\t10', 'sleep\t506',
                   'sleep\t12000',     # several sync rounds: the app has the new floor under the open question
                   'click\tReplace', 'wait\t~Sent for 2 codes · 1 held (they clash with pending changes)\t20'],
                   during=[('sleep\t506', floor5)])
        def floors():
            eq = b.req('GET', '/api/state')['equipment']
            got = (eq.get('11LAC40AP001', {}).get('floor'), eq.get('11LAC40AP002', {}).get('floor'))
            return got if got[0] == '3' else None
        self.assertEqual(self.wait_server(floors, 'the floor never reached the server', tries=80), ('3', '5'))
        self.leave()

    def test_sheet_switch(self):
        """switching sheets while the zoomed-in drawing's tiles render (Show on the drawing zooms in on the tag) closes
        the old sheet under a busy worker: it must stay until its tiles are done (kks_d2d.cpp). Back and forth many
        times; the app is still there and answering. A smoke test: the app built before that fix also passed it on the
        VM (reading freed memory rarely crashes here); tests/test_tiles.nim is the test that fails without the fix"""
        b = self.boss
        self.other_sheet()
        # a member's proposal for the other sheet's tag, for the Approvals card below
        if 'swmem' not in [u['username'] for u in b.req('GET', '/api/users').get('users', [])]:
            r = self.member('swmem', 'Switch Member').req('POST', '/api/submit', {
                'kind': 'equipment', 'payload': {'kks': '11LAB70AA601', 'changes': {'notes': 'Check the gland'}}})
            self.assertEqual(r.get('status'), 'pending', r)
        self.join('swjoin.uia')
        lines = []
        for _ in range(12):
            for code in ('11LAB70AA500', '11LAB70AA601'):
                lines += ['set\tSearch equipment by KKS code or description\t' + code[2:], 'select\t~' + code,
                          'click\tShow on the drawing', 'keys\tDrawing\t0x6B,0x6B']
        self.check('switch.uia', lines + ['sleep\t2000', 'value\tSystem\tFeed water piping system'])
        # a tag on another sheet opened from Equipment by system with a selection: Cancel keeps the selection and the
        # drawing (the sheet is switched only once the person agreed)
        self.check('switch2.uia', ['wait\tOther drawing — Walkdown\t10', 'toggle\tSelect tags', 'wait\t0 selected\t10',
                                   'set\tSearch equipment by KKS code or description\tLAB70AA601', 'select\t~11LAB70AA601',
                                   'click\tSelect or unselect', 'wait\t1 selected\t10',
                                   'click\tEquipment by system…', 'wait\tEquipment by system\t20',
                                   'set\tSearch codes, systems, descriptions\tLAB70AA500', 'wait\t~ found\t20',
                                   'select\t~11LAB70AA500 · ', 'click\tShow the selected code on its drawing',
                                   'wait\tLeave Select tags?\t10', 'click\tCancel', 'gone\tLeave Select tags?',
                                   'sleep\t500', 'wait\tOther drawing — Walkdown\t5', 'gone\tSample sheet — Walkdown',
                                   'wait\t1 selected\t5',
                                   'click\tShow the selected code on its drawing', 'wait\tLeave Select tags?\t10',
                                   'click\tLeave Select tags', 'wait\tSample sheet — Walkdown\t10', 'state\tSelect tags\toff',
                                   'keys\tSearch codes, systems, descriptions\t0x1B', 'gone\tEquipment by system'])
        # the same from an Approvals card (Open … on the drawing): the sheet stays until the person agreed
        self.check('switch3.uia', ['toggle\tSelect tags', 'wait\t0 selected\t10',
                                   'set\tSearch equipment by KKS code or description\tLAB70AA500', 'select\t~11LAB70AA500',
                                   'click\tSelect or unselect', 'wait\t1 selected\t10',
                                   'click\tManage', 'click\tApprovals', 'wait\tOpen 11LAB70AA601 on the drawing\t30',
                                   'click\tOpen 11LAB70AA601 on the drawing', 'wait\tLeave Select tags?\t10',
                                   'click\tCancel', 'gone\tLeave Select tags?', 'sleep\t500',
                                   'wait\tSample sheet — Walkdown\t5', 'gone\tOther drawing — Walkdown', 'wait\t1 selected\t5',
                                   'click\tOpen 11LAB70AA601 on the drawing', 'wait\tLeave Select tags?\t10', 'click\tLeave Select tags',
                                   'wait\tOther drawing — Walkdown\t10', 'gone\t1 selected', 'click\tDrawings',
                                   'state\tSelect tags\toff'])
        self.assertIn('Walkdown', vm('Get-Process Walkdown -ErrorAction SilentlyContinue | Select-Object -ExpandProperty ProcessName'))
        self.leave()

    def test_typed_text_kept(self):
        """#168. What is typed stays. The sidebar's search fields at a sync: under the keyboard the page is not made
        again (what can change does so in place: the results, the sheets' counts, the procedures' links; the rest once
        the keyboard has left), and a rebuild with the keyboard elsewhere puts the search back. And a button of the tag
        panel that makes the panel again (Edit, Confirm valve type, Confirm description, Cancel) keeps what was typed
        into its other parts"""
        fix = os.path.join(self.dir, 'typed-fixture')
        shutil.rmtree(fix, ignore_errors=True)
        shutil.copytree(os.path.join(self.dir, 'plant-data'), fix)
        tags = json.load(open(os.path.join(fix, 'tags.json')))
        tags.append({'id': 'sample:k1', 'sheet': 'sample', 'kks': '11LAB70AA791', 'suffix': '', 'isa': None,
                     'kind': 'equipment', 'status': 'auto', 'conf': 1, 'bbox': [1300, 700, 1420, 760],
                     'read': ['11LAB70', 'AA791'], 'symbol': {'type': 'globe valve', 'conf': 0.9, 'bbox': [1300, 640, 1420, 690]}})
        tags.append({'id': 'sample:k2', 'sheet': 'sample', 'kks': '11LAB70AA792', 'suffix': '', 'isa': None,
                     'kind': 'equipment', 'status': 'review', 'conf': 0.42, 'bbox': [1300, 800, 1420, 860],
                     'read': ['11LAB70', 'AA792']})
        with open(os.path.join(fix, 'tags.json'), 'w') as f: json.dump(tags, f)
        with open(os.path.join(fix, 'descriptions.json'), 'w') as f: json.dump({'11LAB70AA791': 'Feed water drain valve'}, f)
        with open(os.path.join(fix, 'procedures.json'), 'w') as f:
            json.dump([{'id': 'T-1', 'title': 'Start the feed water pump', 'path': ['Feed water'], 'page': 3,
                        'steps': [{'n': 1, 'text': 'Open the suction valve'}, {'n': 2, 'text': 'Start the pump'}]},
                       {'id': 'T-2', 'title': 'Drain the economiser', 'path': ['Boiler'], 'page': 9,
                        'steps': [{'n': 1, 'text': 'Open the drain valve'}, {'n': 2, 'text': 'Close it when empty'}]}], f)
        r = subprocess.run([SERVER, 'publish-data', fix, '--config', os.path.join(self.dir, 'config.json')], cwd=self.dir,
                           capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.join('kjoin.uia', sync_every=3000)
        search = 'Search equipment by KKS code or description'
        # the Procedures search, with the keyboard in it while a sync arrives: it was emptied (the list with it, and
        # the focus gone); now the list follows in place: the link made on the server shows in the found row
        def link():
            r = self.boss.req('POST', '/api/submit', {'kind': 'link', 'payload': {'proc': 'T-2', 'step': 1,
                                                      'kks': '11LAB70AA500', 'on': True}})
            self.assertEqual(r.get('status'), 'approved', r)
        self.check('kproc.uia', ['click\tProcedures', 'set\tSearch procedures\tdrain', 'focus\tSearch procedures',
                                 'wait\t~T-2  Drain the economiser   (2 steps)\t10', 'gone\t~T-1  ', 'sleep\t502',
                                 'wait\t~T-2  Drain the economiser   (2 steps, 1 linked)\t40', 'sleep\t2000',
                                 'value\tSearch procedures\tdrain', 'focused\tSearch procedures', 'gone\t~T-1  '],
                   during=[('sleep\t502', link)])
        # the Drawings search with the keyboard in it: a new tag joins the results and the sheet's count in place; a
        # new floor waits (the controls would change) until the keyboard has left, then comes with the search kept
        used = {str(e.get('floor', '')).strip() for e in self.boss.req('GET', '/api/state')['equipment'].values()}
        floor = [f for f in [str(i) for i in range(11)] if f not in used]
        self.assertTrue(floor, 'every floor 0–10 is in use already: %s' % used)
        floor = floor[0]
        ok, log = ui('kdraw0.uia', ['click\tDrawings', 'wait\t~Sample sheet  (\t10', 'dump'])
        self.assertTrue(ok, log)
        n_tags = int(re.search(r"ListItem 'Sample sheet  \((\d+) tags", log).group(1))
        def with_floor():
            # the floor first, then the tag: the floor is in use once the tag arrives, in the same round or later
            r = self.boss.req('POST', '/api/submit', {'kind': 'equipment', 'payload': {'kks': '11LAB70AA794', 'changes': {'floor': floor}}})
            self.assertEqual(r.get('status'), 'approved', r)
            self.add_tag('11LAB70AA794', [1300, 1000, 1420, 1060])
        self.check('kdraw.uia', ['click\tDrawings', 'set\t%s\tLAB70AA79' % search, 'focus\t' + search,
                                 'wait\t~11LAB70AA791   \t10', 'sleep\t503',
                                 'wait\t~11LAB70AA793   \t40', 'wait\t~Sample sheet  (%d tags\t5' % (n_tags + 1),
                                 'value\t%s\tLAB70AA79' % search, 'focused\t' + search, 'sleep\t504',
                                 'wait\t~11LAB70AA794   \t40', 'sleep\t2500', 'gone\tFloor %s' % floor,
                                 'value\t%s\tLAB70AA79' % search, 'focused\t' + search,
                                 # a result selected stays selected when the results are put in place
                                 'select\t~11LAB70AA791   ', 'sleep\t507', 'wait\t~11LAB70AA796   \t40',
                                 'click\tShow on the drawing',
                                 'wait\tValve type: globe valve (from the drawing, unchecked)\t10', 'focus\t' + search,
                                 'focus\tDrawings', 'wait\tFloor %s\t10' % floor, 'value\t%s\tLAB70AA79' % search,
                                 'wait\t~11LAB70AA794   \t5', 'wait\t~11LAB70AA791   \t5',
                                 # a button of the sidebar that makes it again keeps the search too
                                 'click\tMark a missing tag', 'wait\tStop marking\t10', 'value\t%s\tLAB70AA79' % search,
                                 'click\tStop marking', 'wait\tMark a missing tag\t10', 'value\t%s\tLAB70AA79' % search,
                                 'select\t~11LAB70AA791   ', 'focus\tDrawings'],
                   during=[('sleep\t503', lambda: self.add_tag('11LAB70AA793', [1300, 900, 1420, 960])),
                           ('sleep\t504', with_floor),
                           ('sleep\t507', lambda: self.add_tag('11LAB70AA796', [1300, 1200, 1420, 1260]))])
        # the Drawings search with the keyboard elsewhere when a sync arrives: made again, the search put back, and the
        # result that was selected still selected (Show on the drawing opens it: the race test_description met)
        self.add_tag('11LAB70AA795', [1300, 1100, 1420, 1160])
        self.check('kdraw2.uia', ['wait\t~11LAB70AA795, \t40', 'sleep\t1500', 'value\t%s\tLAB70AA79' % search,
                                  'wait\t~11LAB70AA795   \t5', 'click\tShow on the drawing',
                                  'wait\tValve type: globe valve (from the drawing, unchecked)\t10'])
        # the panel: text typed into the edit form stays through Confirm valve type and Confirm description, and is
        # then saved; the valve type and the description stay as confirmed
        code = '11LAB70AA791'
        self.check('kpanel.uia', ['select\t~11LAB70AA791   ', 'click\tShow on the drawing',
                                  'wait\tValve type: globe valve (from the drawing, unchecked)\t20', 'click\tEdit',
                                  'set\tNotes\ttyped before confirming',
                                  # the open tag opened again (its search result): nothing typed is lost
                                  'click\tShow on the drawing', 'sleep\t1500', 'value\tNotes\ttyped before confirming',
                                  'click\tConfirm valve type',
                                  'wait\tValve type: globe valve (confirmed)\t20', 'value\tNotes\ttyped before confirming',
                                  'click\tConfirm description', 'wait\t~Confirmed by The Manager\t20',
                                  'value\tNotes\ttyped before confirming', 'click\tSave', 'gone\tSave'])
        eq = lambda: self.boss.req('GET', '/api/state')['equipment'].get(code, {})
        self.wait_server(lambda: eq().get('notes') == 'typed before confirming', 'the typed notes never reached the server', tries=80)
        self.assertEqual(sorted((c['k'], c['v']) for c in eq().get('custom', [])),
                         [('Description', 'Feed water drain valve'), ('Valve type', 'globe valve')])
        # a reading being corrected: Edit under Location and notes, then that form's Cancel, keep the typed code
        self.check('kreview.uia', ['set\t%s\tLAB70AA792' % search, 'select\t~11LAB70AA792   ', 'click\tShow on the drawing',
                                   'wait\tCheck this tag\t20', 'set\tKKS (with suffix)\t11LAB70AA797', 'click\tEdit',
                                   'wait\tSave\t10', 'value\tKKS (with suffix)\t11LAB70AA797', 'set\tNotes\tdropped',
                                   # #436: Cancel with something typed asks first; Keep editing keeps it, Discard drops it
                                   'click\tCancel', 'wait\tDiscard your edits?\t10',
                                   'wait\t~What you typed in Location and notes has not been saved.\t5', 'click\tKeep editing',
                                   'gone\tDiscard your edits?', 'value\tNotes\tdropped',
                                   'click\tCancel', 'wait\tDiscard your edits?\t10', 'click\tDiscard',
                                   'gone\tSave', 'value\tKKS (with suffix)\t11LAB70AA797', 'click\tClose'])
        self.leave()

    def test_valve_type(self):
        """the valve type read from the drawing's symbol (tags.json "symbol", core valveTypeOf): shown as unchecked in
        the panel; Confirm sends the core's proposal as it is, and the panel then says confirmed"""
        fix = os.path.join(self.dir, 'valve-fixture')
        shutil.rmtree(fix, ignore_errors=True)
        shutil.copytree(os.path.join(self.dir, 'plant-data'), fix)
        tags = json.load(open(os.path.join(fix, 'tags.json')))
        tags.append({'id': 'sample:v1', 'sheet': 'sample', 'kks': '11LAB70AA777', 'suffix': '', 'isa': None,
                     'kind': 'equipment', 'status': 'auto', 'conf': 1, 'bbox': [800, 700, 920, 760],
                     'read': ['11LAB70', 'AA777'],
                     'symbol': {'type': 'gate valve', 'actuator': 'motor', 'nc': False, 'conf': 0.93,
                                'bbox': [800, 640, 920, 690]}})
        with open(os.path.join(fix, 'tags.json'), 'w') as f: json.dump(tags, f)
        r = subprocess.run([SERVER, 'publish-data', fix, '--config', os.path.join(self.dir, 'config.json')], cwd=self.dir,
                           capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.join('vjoin.uia')
        self.check('valve.uia', ['set\tSearch equipment by KKS code or description\tLAB70AA777', 'select\t~11LAB70AA777',
                                 'click\tShow on the drawing',
                                 'wait\tValve type: gate valve, motor-operated (from the drawing, unchecked)\t20',
                                 'click\tConfirm valve type', 'wait\t~Saved: valve type of 11LAB70AA777\t20',
                                 'wait\tValve type: gate valve, motor-operated (confirmed)\t20', 'gone\tConfirm valve type'])
        def custom():
            c = self.boss.req('GET', '/api/state')['equipment'].get('11LAB70AA777', {}).get('custom', [])
            return c if c else None
        self.assertEqual(self.wait_server(custom, 'the valve type never reached the server', tries=80),
                         [{'k': 'Valve type', 'v': 'gate valve, motor-operated'}])
        self.leave()
        # a member's proposal waits for approval: the panel says so and offers no second one (it would clash)
        tags = json.load(open(os.path.join(fix, 'tags.json')))
        tags.append({'id': 'sample:v2', 'sheet': 'sample', 'kks': '11LAB70AA778', 'suffix': '', 'isa': None,
                     'kind': 'equipment', 'status': 'auto', 'conf': 1, 'bbox': [1000, 700, 1120, 760],
                     'read': ['11LAB70', 'AA778'], 'symbol': {'type': 'globe valve', 'conf': 0.9, 'bbox': [1000, 640, 1120, 690]}})
        with open(os.path.join(fix, 'tags.json'), 'w') as f: json.dump(tags, f)
        r = subprocess.run([SERVER, 'publish-data', fix, '--config', os.path.join(self.dir, 'config.json')], cwd=self.dir,
                           capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        users = [u['username'] for u in self.boss.req('GET', '/api/users').get('users', [])]
        if 'vali' not in users:
            r = self.boss.req('POST', '/api/users', {'username': 'vali', 'full_name': 'Vali Member', 'position': 'Technician',
                                                     'role': 'user'})
            Client(self.boss.base).req('POST', '/api/password-reset', {'token': r['link'].split('#reset=')[1],
                                                                      'password': 'vali password 1'})
        self.check('vjoin2.uia', ['click\tJoin through a server', 'set\tServer address\t%s:%d' % (HOST, self.sport),
                                  'set\tUsername\tvali', 'set\tPassword\tvali password 1', 'click\tJoin',
                                  'wait\t~Sample sheet\t60'], keep=False, sync_every=3000)
        self.check('valve2.uia', ['set\tSearch equipment by KKS code or description\tLAB70AA778', 'select\t~11LAB70AA778',
                                  'click\tShow on the drawing',
                                  'wait\tValve type: globe valve (from the drawing, unchecked)\t20',
                                  'click\tConfirm valve type', 'wait\t~Sent for approval: valve type of 11LAB70AA778\t20',
                                  'wait\tYour valve type “globe valve” is waiting for approval.\t20',
                                  'gone\tConfirm valve type'])
        def sub():
            s = [x for x in self.boss.req('GET', '/api/submissions?status=open')['submissions']
                 if x['kind'] == 'equipment' and x['payload'].get('kks') == '11LAB70AA778']
            return s if s else None
        s = self.wait_server(sub, 'the proposal never reached the server', tries=80)
        self.assertEqual(len(s), 1, 'proposed twice: %s' % s)
        self.boss.req('POST', '/api/submissions/%s/approve' % s[0]['id'], {})
        # approved: confirmed once the app has synced (the focus out of the panel, which a sync never rebuilds under it)
        self.check('valve3.uia', ['focus\tSearch equipment by KKS code or description',
                                  'wait\tValve type: globe valve (confirmed)\t60',
                                  'gone\tYour valve type “globe valve” is waiting for approval.'])
        self.leave('vali')

    def add_tag(self, code, bb, floor=None):
        r = self.boss.req('POST', '/api/submit', {'kind': 'tag_add', 'payload': {'sheet': 'sample', 'bbox': bb, 'kks': code,
                                                                              'isa': '', 'note': ''}})
        self.assertEqual(r.get('status'), 'approved', r)
        if floor is not None:
            r = self.boss.req('POST', '/api/submit', {'kind': 'equipment', 'payload': {'kks': code, 'changes': {'floor': floor}}})
            self.assertEqual(r.get('status'), 'approved', r)

    def show(self, code):
        """script lines: find a code by the search and open its panel"""
        return ['click\tDrawings', 'set\tSearch equipment by KKS code or description\t' + code[2:], 'select\t~' + code,
                'click\tShow on the drawing']

    def other_sheet(self):
        """a second sheet, "Other drawing" (the sample PDF again, no tags of its own), with one tag marked by hand"""
        b = self.boss
        if 'other' not in [s['id'] for s in json.load(open(os.path.join(self.dir, 'plant-data', 'sheets.json')))]:
            with open(os.path.join(REPO, 'importer', 'tests', 'vectors', 'kkp-sample.pdf'), 'rb') as f: pdf = f.read()
            self.assertTrue(b.req('POST', '/api/sheets/import?id=other&name=Other%20drawing', raw=pdf,
                                  ctype='application/pdf').get('ok'))
            for _ in range(300):
                job = b.req('GET', '/api/sheets/job')['job']
                if job['state'] != 'running': break
                time.sleep(0.2)
            self.assertEqual(job['state'], 'done', job['log'])
            r = b.req('POST', '/api/submit', {'kind': 'tag_add', 'payload': {'sheet': 'other', 'bbox': [400, 300, 520, 360],
                                              'kks': '11LAB70AA601', 'isa': '', 'note': ''}})
            self.assertEqual(r.get('status'), 'approved', r)

    def test_coverage(self):
        """Coverage (core coverageView): the totals, a row per sheet and per system with its photo bar's numbers in
        words; a sync puts new numbers into the open window in place, even with the focus in its list; a sheet row opens
        that sheet coloured by photos; a system row opens Equipment by system filtered to it, and Show all systems
        undoes that"""
        self.other_sheet()
        r = self.boss.req('POST', '/api/submit', {'kind': 'tag_add', 'payload': {'sheet': 'other', 'bbox': [600, 300, 720, 360],
                                                  'kks': '11LAB70AA602', 'isa': '', 'note': ''}})
        self.assertEqual(r.get('status'), 'approved', r)
        def pct(a, b):       # core views.coveragePct: 100 only when all, 0 only when none
            return '–' if b == 0 else '%d %%' % (0 if a <= 0 else 100 if a >= b else min(99, max(1, (200 * a + b) // (2 * b))))
        def other_row():
            """the "Other drawing" row as the window shows it now: every tag on it was marked by hand (checked)"""
            st = self.boss.req('GET', '/api/state')
            codes = sorted({t['kks'] + (t.get('suffix') or '') for t in st.get('added_tags', []) if t.get('sheet') == 'other' and t.get('kks')})
            placed = sum(1 for k in codes if any(str((st['equipment'].get(k) or {}).get(f, '')).strip()
                                                 for f in ('area', 'floor', 'elev', 'near', 'loc')))
            ph = {'both': 0, 'equipment': 0, 'plate': 0, 'none': 0}
            for k in codes:
                caps = [p.get('caption') or '' for p in st.get('photos', []) if p['kks'] == k]
                plate, equip = any(c.startswith('Tag plate') for c in caps), any(not c.startswith('Tag plate') for c in caps)
                ph['both' if plate and equip else 'equipment' if equip else 'plate' if plate else 'none'] += 1
            n = len(codes)
            return ('Other drawing · %d code%s · %s of tags checked · %s placed · %d marked · photos: %d equipment and tag '
                    'plate, %d equipment only, %d tag plate only, %d none') % (n, '' if n == 1 else 's', pct(n, n),
                    pct(placed, n), n, ph['both'], ph['equipment'], ph['plate'], ph['none'])
        self.join('covjoin.uia', sync_every=2000)
        before = other_row()
        self.check('cov0.uia', ['click\tCoverage…', 'wait\tCoverage\t20', 'wait\t~ on the drawings, in \t10',
                                'wait\t~Checked by a person: \t5', 'wait\t~Known place: \t5', 'wait\t~Readings to review: \t5',
                                'wait\t~Missed tags marked: \t5', 'wait\t~photos: \t5',      # the totals' bar, named
                                'wait\t%s\t10' % before, 'focus\t%s' % before])
        # a place given on the server: the row shows it at the next sync, the focus still in the list
        r = self.boss.req('POST', '/api/submit', {'kind': 'equipment', 'payload': {'kks': '11LAB70AA602',
                                                  'changes': {'area': 'Test hall'}}})
        self.assertEqual(r.get('status'), 'approved', r)
        after = other_row()
        self.assertNotEqual(before, after)
        self.check('cov1.uia', ['wait\t%s\t30' % after,
                                # the sheet row: that sheet, coloured by photos
                                'select\t%s' % after, 'click\tOpen the selected sheet coloured by photos',
                                'wait\tOther drawing — Walkdown\t10', 'state\tColour tags by photos\ton',
                                'wait\t~11LAB70AA602, no photos\t20',
                                # a system row: Equipment by system with that system only
                                'select\t~LAB · Feed water piping system · ',
                                'click\tShow the selected system in Equipment by system', 'wait\tEquipment by system\t20',
                                'wait\t~ in system LAB\t10', 'wait\t~11LAB70AA602 · \t10',
                                'click\tShow all systems', 'gone\t~ in system LAB',
                                'keys\tSearch codes, systems, descriptions\t0x1B', 'gone\tEquipment by system',
                                'close\tOpen the selected sheet coloured by photos', 'gone\tCoverage'])
        self.leave()

    def test_links(self):
        """links between drawings: connectors written into sheets.json (as the importer does) and published; each is a
        circled hotspot on the drawing (a UI Automation button named with where it continues) and a row in "Connectors
        on this sheet"; one target opens that sheet, none says so, several ask which"""
        self.other_sheet()
        fix = os.path.join(self.dir, 'links-fixture')
        shutil.rmtree(fix, ignore_errors=True)
        shutil.copytree(os.path.join(self.dir, 'plant-data'), fix)
        sheets = json.load(open(os.path.join(fix, 'sheets.json')))
        def link(label, x, y, sc):   # bbox in level-0 px, like the importer's
            return {'label': label, 'bbox': [x * sc, y * sc, (x + 12) * sc, (y + 12) * sc], 'conf': 0.95}
        for sh in sheets:
            sc = sh.get('scale') or 2.0
            if sh['id'] == 'sample':
                sh['links'] = [link('C16', 100, 100, sc), link('D2', 200, 100, sc), link('A3', 300, 100, sc)]
            elif sh['id'] == 'other':
                sh['links'] = [link('C16', 150, 300, sc), link('A3', 250, 300, sc), link('A3', 350, 300, sc)]
        with open(os.path.join(fix, 'sheets.json'), 'w') as f: json.dump(sheets, f)
        r = subprocess.run([SERVER, 'publish-data', fix, '--config', os.path.join(self.dir, 'config.json')], cwd=self.dir,
                           capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.join('linkjoin.uia')
        none = "Connector D2, the other end isn't on any drawing in the app"
        self.check('links0.uia', [
            'wait\tSample sheet — Walkdown\t20',
            # the drawing's connectors are buttons too
            'wait\tConnector C16, continues on Other drawing\t20', 'wait\t%s\t5' % none,
            'click\tConnectors on this sheet…', 'wait\tConnectors on this sheet\t10',
            # none: said; one: that sheet
            'select\t%s' % none, 'click\tGo where the selected connector continues',
            "wait\t~Connector D2: the other end isn't on any drawing in the app\t10",
            'select\tConnector C16, continues on Other drawing', 'click\tGo where the selected connector continues',
            'wait\tOther drawing — Walkdown\t10', 'wait\t~Connector C16 on Other drawing\t10',
            'close\tGo where the selected connector continues', 'gone\tConnectors on this sheet',
            # on the other sheet, A3 is there twice: invoking one on the drawing asks where to go
            'click\tFit the sheet (0)', 'wait\tConnector C16, continues on Sample sheet\t20',
            'click\tConnector A3, continues on Sample sheet, elsewhere on this sheet',
            'wait\tWhere does A3 continue?\t10', 'click\tSample sheet', 'gone\tWhere does A3 continue?',
            'wait\tSample sheet — Walkdown\t10', 'wait\t~Connector A3 on Sample sheet\t10'])
        self.leave()

    def test_app_links(self):
        """walkdown:// links from other apps (decision 0058): on the command line of a start (what MSIX's protocol
        activation does), or handed to the running app by a second start, which then ends. Before joining a link
        does nothing; a code opens its tag with the panel; a course link that course at that page; a code on no
        drawing says so; a malformed link does nothing"""
        code = 'walkdown://kks/11LAB70AA500'
        r = self.boss.req('POST', '/api/submit', {'kind': 'tag_add', 'payload': {'sheet': 'sample', 'bbox': [700, 300, 820, 360],
                                                  'kks': '11LAB70AA602', 'isa': '', 'note': ''}})
        self.assertEqual(r.get('status'), 'approved', r)
        self.check('applink0.uia', ['wait\tJoin through a server\t60', 'sleep\t2000'], keep=False, app_args=code)
        self.check('applink1.uia', [l % (HOST, self.sport) if '%' in l else l for l in self.JOIN] +
                   ['wait\tSample sheet — Walkdown\t20', 'sleep\t2000', 'gone\tPlant unit'])
        # a start with the link: the tag, on its drawing, with the panel
        self.check('applink2.uia', ['wait\tSample sheet — Walkdown\t30', 'value\tSystem\tFeed water piping system'],
                   keep=False, restart=True, app_args=code)
        if MSIX:
            # the package's protocol activation (the shell opens the link), with Walkdown not running
            vm('Get-Process Walkdown -ErrorAction SilentlyContinue | Stop-Process -Force')
            time.sleep(1)
            self.check('applink2m.uia', ['wait\tSample sheet — Walkdown\t30', 'value\tSystem\tFeed water piping system'], link=code)
        # handed over to the running app: a course at a page; a code on no drawing; a malformed link (with MSIX: each
        # through the shell, which starts a second process that hands it over)
        log = self.check('applink3.uia', ['wait\t~Instrumentation and control — \t30', 'wait\tThe control loop in one picture\t20'],
                         link='walkdown://course/inc/loop')
        if not MSIX: self.assertIn('second start ended: True', log)
        log = self.check('applink4.uia', ['wait\t~11LAB70AA599 is not on any sheet\t20'], link='walkdown://kks/11LAB70AA599')
        if not MSIX: self.assertIn('second start ended: True', log)
        # typed into the open tag's form: a link to another tag waits (it would make the panel again for that tag and
        # the text would be gone) and says so; it opens once the form is cancelled
        self.check('applinkf0.uia', ['click\tEdit', 'set\tNotes\ttyped, not saved yet'])
        self.check('applinkf1.uia', ['wait\t~A link from another app opens once the form is saved or cancelled\t20',
                                     'value\tNotes\ttyped, not saved yet', 'sleep\t2500', 'value\tNotes\ttyped, not saved yet',
                                     # (typed text: Cancel asks first since #436; Discard)
                                     'click\tCancel', 'wait\tDiscard your edits?\t10', 'click\tDiscard',
                                     'wait\t11LAB70AA602\t20'], link='walkdown://kks/11LAB70AA602')
        # malformed links do nothing: each would open something if it were read loosely
        self.check('applink5.uia', ['close\tThe control loop in one picture', 'gone\tThe control loop in one picture'])
        self.check('applink6.uia', ['sleep\t2000', 'gone\t~Instrumentation and control — '], link='walkdown://course/inc/loop?x=1')
        self.check('applink7.uia', ['sleep\t2000', 'gone\t~11LAB70AA598'], link='walkdown://kks/11LAB70AA598/')
        self.check('applink8.uia', ['sleep\t2000', 'gone\t~11LAB70AA597'], link='WALKDOWN://kks/11LAB70AA597%00')
        # one Walkdown: every second start ended after handing its link over
        self.assertEqual(vm('(Get-Process Walkdown -ErrorAction SilentlyContinue | Measure-Object).Count').strip(), '1')
        # two starts with a link at once, Walkdown not running: one opens the store, the other waits for its window
        # and hands the link over (never two on one store and one sync port)
        vm('Get-Process Walkdown -ErrorAction SilentlyContinue | Stop-Process -Force')
        time.sleep(1)
        self.check('applink9.uia', ['wait\tSample sheet — Walkdown\t30', 'value\tSystem\tFeed water piping system', 'sleep\t3000'],
                   link=code, burst=True)
        self.assertEqual(vm('(Get-Process Walkdown -ErrorAction SilentlyContinue | Measure-Object).Count').strip(), '1')
        self.leave()

    def test_photo_queue(self):
        """photos are compressed on a worker thread through a queue, one after another, and sent as each is ready, while
        the panel closes; a photo that fails (KKS_TEST_ENCODE_FAIL: the first encode fails) is kept and reported, not
        dropped (its retry a minute later is put off here: KKS_TEST_RETRY_MS), and Try again sends it; closing the
        window while one is kept asks first (they are kept on disk: signing out is not held up); a caption over the
        core's 500 characters is cut before the photo is queued (refused by the core, it could never be sent)"""
        self.add_tag('11LBA10AA101', [600, 900, 720, 960], floor='1')
        self.add_tag('11LBA10AA102', [800, 900, 920, 960], floor='1')
        # (KKS_TEST_ENCODE_MS: each compression takes 8 s at least, so the status line's "Compressing" is there to be
        # read; on a real laptop the photo was compressed and sent before the next look)
        self.join('qjoin.uia', env={'KKS_TEST_ENCODE_FAIL': '1', 'KKS_TEST_RETRY_MS': '600000', 'KKS_TEST_ENCODE_MS': '8000'})
        self.check('queue0.uia', self.show('11LBA10AA101') + [
            # the search result's photo mark, in words in its text
            'wait\t~11LBA10AA101   \t5', 'wait\t~ · Sample sheet · no photos\t5',
            'click\tEquipment: from a file…', 'wait\tPhoto to mark up\t30', 'set\tCaption (optional)\tQueue A',
            'click\tSend', 'wait\tAnd its tag plate?\t20', 'click\tNo',
            'wait\t~Photo of 11LBA10AA101 was not sent (could not be compressed\t30', 'wait\tPhotos not sent (1)…\t10',
            'wait\t~1 photo of this equipment not sent\t10',
            # closing the window: the app says it is kept, and offers to wait; Cancel keeps it open
            'close\tPhotos not sent (1)…', 'wait\tClose Walkdown?\t10', 'wait\t~kept on this computer and sent when Walkdown next starts\t5',
            'click\tCancel', 'gone\tClose Walkdown?', 'wait\tPhotos not sent (1)…\t10',
            # kept on disk: signing out loses nothing, so it is not held up
            'endsession\tPhotos not sent (1)…\t1', 'blockreason\tPhotos not sent (1)…\t-'])
        long_caption = 'Queue B ' + 'x' * 592
        # another code's photo: compressed in the background while the panel closes, then sent
        self.check('queue1.uia', self.show('11LBA10AA102') + [
            'click\tEquipment: from a file…', 'wait\tPhoto to mark up\t30', 'settext\tCaption (optional)\t' + long_caption,
            'click\tSend', 'wait\t~Compressing 1 photo (11LBA10AA102)\t10', 'wait\tAnd its tag plate?\t20', 'click\tNo',
            'click\tClose', 'wait\t~Saved: photo of 11LBA10AA102\t90', 'gone\t~Compressing 1 photo'])
        # the kept one: Try again
        self.check('queue2.uia', ['click\tPhotos not sent (1)…', 'wait\tPhotos not sent\t10', 'wait\t~Could not be compressed\t10',
                                  'click\tTry again', 'wait\t~Saved: photo of 11LBA10AA101\t90',
                                  'wait\tEvery photo was sent or discarded.\t20', 'click\tClose',
                                  # nothing waits any more: signing out is not held up
                                  'blockreason\tManage\t-', 'endsession\tManage\t1'])
        def both():
            ph = {p['kks']: p for p in self.boss.req('GET', '/api/state').get('photos', []) if p.get('caption', '').startswith('Queue ')}
            return ph if set(ph) == {'11LBA10AA101', '11LBA10AA102'} else None
        ph = self.wait_server(both, 'the queued photos never reached the server', tries=80)
        self.assertEqual(len(long_caption), 600)
        self.assertEqual((ph['11LBA10AA101']['caption'], ph['11LBA10AA102']['caption']), ('Queue A', long_caption[:500]))
        self.assertEqual(ph['11LBA10AA101'].get('by_name'), 'The Manager')
        # both codes' search results now say so (the list follows the sync in place)
        self.check('queue3.uia', ['click\tDrawings', 'set\tSearch equipment by KKS code or description\tLBA10AA10',
                                  'wait\t~11LBA10AA101   \t10', 'wait\t~ · Sample sheet · equipment photo only\t60',
                                  'gone\t~ · Sample sheet · no photos'])
        self.leave()

    def test_photo_queue_crash(self):
        """the photo queue survives the app ending (the user's rule: a photo is never lost; Android's queue, decision
        0049). Two photos are queued and the app is killed before they are compressed (KKS_TEST_PHOTO_HOLD); started
        again, it sends the first and dies right after the core took it, before the queue forgot it
        (KKS_TEST_PHOTO_DIE_AFTER_SEND); started a third time, it sends the first again (kept once: its client_id) and
        then the second, in order"""
        a, b = '11LBA30AA101', '11LBA30AA102'
        self.add_tag(a, [600, 1100, 720, 1160], floor='2')
        self.add_tag(b, [800, 1100, 920, 1160], floor='2')
        self.join('crjoin.uia', env={'KKS_TEST_PHOTO_HOLD': '1'})
        def photo(code, caption):
            return self.show(code) + ['click\tEquipment: from a file…', 'wait\tPhoto to mark up\t30',
                                      'set\tCaption (optional)\t' + caption, 'click\tSend',
                                      'wait\tAnd its tag plate?\t20', 'click\tNo']
        self.check('crash0.uia', photo(a, 'Crash one') + photo(b, 'Crash two') +
                   ['wait\tCompressing 2 photos (%s, then %s). They are sent in order; you can keep working.\t10' % (a, b)])
        vm('Get-Process Walkdown -ErrorAction SilentlyContinue | Stop-Process -Force')
        time.sleep(1)
        # the second start dies by itself right after the core took the first photo (the driver may find no app)
        ui('crash1.uia', ['sleep\t1000'], restart=True, env={'KKS_TEST_PHOTO_DIE_AFTER_SEND': '1'})
        for _ in range(60):
            if 'Walkdown' not in vm('Get-Process Walkdown -ErrorAction SilentlyContinue | Select-Object -ExpandProperty ProcessName'):
                break
            time.sleep(2)
        else:
            self.fail('the second start did not die after sending the first photo')
        def mine():
            return [p for p in self.boss.req('GET', '/api/state').get('photos', []) if p.get('caption', '').startswith('Crash ')]
        self.check('crash2.uia', ['wait\t~Saved: photo of %s\t120' % b, 'gone\t~Compressing \t20'], restart=True,
                   sync_every=2000)
        self.wait_server(lambda: len(mine()) >= 2, 'the queued photos never reached the server', tries=120)
        time.sleep(6)            # a second copy of the first photo would arrive with the next sync
        got = mine()
        self.assertEqual(sorted(p['caption'] for p in got), ['Crash one', 'Crash two'])
        ids = {p['id']: p['caption'] for p in got}
        revs = [r for r in self.boss.req('GET', '/api/revisions?limit=200')['revisions']
                if r.get('entity') == 'photo' and r.get('key') in ids]
        self.assertEqual([ids[r['key']] for r in revs], ['Crash two', 'Crash one'], 'newest first: sent in the order added')
        self.leave()

    def test_photo_queue_retry(self):
        """a photo that fails (KKS_TEST_ENCODE_FAIL: the first encode fails) is tried again by itself after a wait
        (KKS_TEST_RETRY_MS here, a minute normally) and arrives"""
        code = '11LBA40AA101'
        self.add_tag(code, [600, 1200, 720, 1260], floor='3')
        self.join('rjoin.uia', env={'KKS_TEST_ENCODE_FAIL': '1', 'KKS_TEST_RETRY_MS': '3000'})
        self.check('retry0.uia', self.show(code) + [
            'click\tEquipment: from a file…', 'wait\tPhoto to mark up\t30', 'set\tCaption (optional)\tRetried',
            'click\tSend', 'wait\tAnd its tag plate?\t20', 'click\tNo',
            'wait\t~Photo of %s was not sent (could not be compressed\t30' % code,
            'wait\t~Saved: photo of %s\t90' % code, 'gone\tPhotos not sent (1)…'])
        self.wait_server(lambda: [p for p in self.boss.req('GET', '/api/state').get('photos', [])
                                  if p.get('caption') == 'Retried'], 'the retried photo never reached the server', tries=80)
        self.leave()

    def test_photo_floor_discard(self):
        """the floor asked with a photo that is then kept (not sent) goes with the code's next photo; discarding a kept
        photo that carried the code's only floor says so, and the next photo asks for the floor again, even one whose
        editor was already open (it asks when that photo is sent)"""
        a, b, c = '11LBA20AA101', '11LBA20AA102', '11LBA20AA103'
        self.add_tag(a, [600, 1000, 720, 1060])
        self.add_tag(b, [800, 1000, 920, 1060])
        self.add_tag(c, [1000, 1000, 1120, 1060])
        self.join('fjoin.uia', env={'KKS_TEST_ENCODE_FAIL': '3', 'KKS_TEST_RETRY_MS': '600000'})
        def photo(code, floor=None, caption=''):
            return self.show(code) + ['click\tEquipment: from a file…'] + (
                ['wait\tWhich floor is %s on?\t20' % code, 'set\tFloor of %s (0–10)\t%s' % (code, floor), 'click\tContinue']
                if floor else []) + ['wait\tPhoto to mark up\t30', 'set\tCaption (optional)\t' + caption, 'click\tSend',
                                     'wait\tAnd its tag plate?\t20', 'click\tNo']
        self.check('floor0.uia', photo(a, '4', 'Floor A') + ['wait\t~Photo of %s was not sent (could not be compressed\t30' % a,
                                                             'wait\tPhotos not sent (1)…\t10'] +
                   photo(b, '6', 'Floor B') + ['wait\t~Photo of %s was not sent (could not be compressed\t30' % b,
                                               'wait\tPhotos not sent (2)…\t10'] +
                   photo(c, '7', 'Floor C') + ['wait\t~Photo of %s was not sent (could not be compressed\t30' % c,
                                               'wait\tPhotos not sent (3)…\t10'] +
                   # Photo for all doesn't count a floor riding on a kept photo (the job keeps one floor for all its
                   # codes: a code left out of the question could get another code's floor, or none once the kept photo
                   # is discarded): asked again, never refused
                   ['click\tDrawings', 'toggle\tSelect tags', 'wait\t0 selected\t10',
                    'set\tSearch equipment by KKS code or description\t' + a[2:], 'select\t~' + a,
                    'click\tSelect or unselect', 'wait\t1 selected\t10', 'click\tPhoto for all…',
                    'wait\tWhich floor is %s on?\t20' % a, 'gone\tPhoto to mark up',
                    'keys\tDrawing\t0x1B', 'state\tSelect tags\toff', 'gone\tWhich floor is %s on?' % a] +
                   # the floor is on its way with the kept photo: not asked again, and it goes with this one
                   photo(b, None, 'Floor B2') + ['wait\t~Saved: photo of %s\t90' % b])
        def floor_b():
            e = self.boss.req('GET', '/api/state').get('equipment', {}).get(b) or {}
            return e.get('floor')
        self.assertEqual(self.wait_server(floor_b, 'the floor never went with the next photo', tries=60), '6')
        # discard the kept photo of a (the first): its floor is lost, and the person is told
        self.check('floor1.uia', ['click\tPhotos not sent (3)…', 'wait\tPhotos not sent\t10', 'click\tDiscard',
                                  'wait\tDiscard this photo?\t10', 'click\tDiscard photo',
                                  'wait\t~The floor of %s (4) was to be sent with that photo\t20' % a,
                                  'click\tDiscard', 'wait\tDiscard this photo?\t10', 'click\tDiscard photo',
                                  'wait\tPhotos not sent (1)…\t20', 'click\tClose'] +
                   self.show(a) + ['click\tEquipment: from a file…', 'wait\tWhich floor is %s on?\t20' % a,
                                   'click\tCancel', 'gone\tWhich floor is %s on?' % a])
        self.assertIsNone((self.boss.req('GET', '/api/state').get('equipment', {}).get(a) or {}).get('floor'))
        # c: the editor opens without asking (the kept photo carries floor 7); that photo is discarded meanwhile, so
        # Send asks for the floor
        self.check('floor2.uia', self.show(c) + [
            'click\tEquipment: from a file…', 'wait\tPhoto to mark up\t30', 'set\tCaption (optional)\tFloor C2',
            'click\tPhotos not sent (1)…', 'wait\tPhotos not sent\t10', 'click\tDiscard', 'wait\tDiscard this photo?\t10',
            'click\tDiscard photo', 'wait\t~The floor of %s (7) was to be sent with that photo\t20' % c,
            'wait\tEvery photo was sent or discarded.\t20',
            'click\tSend', 'wait\tWhich floor is %s on?\t20' % c, 'set\tFloor of %s (0–10)\t8' % c, 'click\tContinue',
            'wait\t~Saved: photo of %s\t90' % c])
        def floor_c():
            return (self.boss.req('GET', '/api/state').get('equipment', {}).get(c) or {}).get('floor')
        self.assertEqual(self.wait_server(floor_c, 'the floor asked late never arrived', tries=60), '8')
        self.leave()

    def test_description(self):
        """a drafted description (descriptions.json, core tagView.description) shows as unchecked; Confirm sends it as it
        is, Edit lets it be changed first; both become the custom field "Description", shown as confirmed by whom"""
        fix = os.path.join(self.dir, 'desc-fixture')
        shutil.rmtree(fix, ignore_errors=True)
        shutil.copytree(os.path.join(self.dir, 'plant-data'), fix)
        tags = json.load(open(os.path.join(fix, 'tags.json')))
        for i, code in enumerate(['11LAB70AA888', '11LAB70AA889']):
            tags.append({'id': 'sample:d%d' % i, 'sheet': 'sample', 'kks': code, 'suffix': '', 'isa': None,
                         'kind': 'equipment', 'status': 'auto', 'conf': 1, 'bbox': [1000 + 140 * i, 700, 1120 + 140 * i, 760],
                         'read': [code[:7], code[7:]]})
        with open(os.path.join(fix, 'tags.json'), 'w') as f: json.dump(tags, f)
        with open(os.path.join(fix, 'descriptions.json'), 'w') as f:
            json.dump({'11LAB70AA888': {'text': 'Feed water drain valve', 'basis': 'the sample sheet'},
                       '11LAB70AA889': 'Feed water vent valve'}, f)
        with open(os.path.join(fix, 'locations.json'), 'w') as f:   # a location row and an instrument point: no conflict
            json.dump({'source': 'e2e list', 'entries': [
                {'kks': 'LAB70AA888', 'level': '14 m', 'desc': 'Drain platform'},
                {'kks': 'LAB70AA888', 'kind': 'point', 'level': '33 m', 'elev_m': 33, 'grid': 'K16 F08', 'desc': 'Drain tapping point',
                 'source': 'Maker list', 'page': 5}]}, f)
        r = subprocess.run([SERVER, 'publish-data', fix, '--config', os.path.join(self.dir, 'config.json')], cwd=self.dir,
                           capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.join('descjoin.uia')
        self.check('desc0.uia', self.show('11LAB70AA888') + [
            'wait\tDraft description (unchecked)\t20', 'wait\tFeed water drain valve\t10', 'wait\tBasis: the sample sheet\t10',
            'wait\tInstrument point\t10', 'value\tDrain tapping point\t33 m · grid K16 F08',
            'wait\tSource: Maker list, page 5\t10', 'value\tElevation\t14 m (location list)',
            'click\tConfirm description', 'wait\t~Saved: description of 11LAB70AA888\t20',
            'wait\t~Confirmed by The Manager\t20', 'gone\tConfirm description'])
        self.check('desc1.uia', self.show('11LAB70AA889') + [
            'wait\tFeed water vent valve\t20',
            # #436: Cancel with nothing typed closes the form; with something typed it asks first (Keep editing keeps
            # it, Discard drops it)
            'click\tEdit description', 'wait\tSend description\t10', 'click\tCancel', 'gone\tSend description',
            'gone\tDiscard your edits?',
            'click\tEdit description', 'set\tDescription\ttyped, then cancelled', 'click\tCancel',
            'wait\tDiscard your edits?\t10', 'wait\t~The description you typed has not been saved.\t5', 'click\tKeep editing',
            'gone\tDiscard your edits?', 'value\tDescription\ttyped, then cancelled',
            'click\tCancel', 'wait\tDiscard your edits?\t10', 'click\tDiscard', 'gone\tSend description',
            'click\tEdit description', 'focus\tDescription', 'set\tDescription\tFeed water vent valve, DN25',
            'click\tSend description', 'wait\t~Saved: description of 11LAB70AA889\t20', 'wait\t~Confirmed by The Manager\t20',
            'wait\tFeed water vent valve, DN25\t10'])
        def descs():
            eq = self.boss.req('GET', '/api/state')['equipment']
            got = {k: [c['v'] for c in eq.get(k, {}).get('custom', []) if c.get('k') == 'Description'] for k in ('11LAB70AA888', '11LAB70AA889')}
            return got if all(got.values()) else None
        self.assertEqual(self.wait_server(descs, 'the descriptions never reached the server', tries=80),
                         {'11LAB70AA888': ['Feed water drain valve'], '11LAB70AA889': ['Feed water vent valve, DN25']})
        self.leave()

    def test_description_admin_fields(self):
        """only an admin or the manager changes descriptions and valve types (core fieldrules, the switch admin-fields:
        on as released in the app; the suite's server has it off, KKS_UX=-admin-fields). A member's panel has, in place of Confirm
        and Edit (description) and Confirm valve type, the line that says who can and where the rest goes; the Edit
        form keeps the Valve type field as it is and refuses a new Valve type field at the fields, sending nothing.
        The manager's Approvals marks the member's earlier description proposal (its reason, no Approve, Reject still
        there), Approve selected skips it and says so, and the manager's own panel keeps Confirm and Edit."""
        why = ('Only an admin or the manager can change descriptions and valve types. To say how to find it, use the field How to find it; anything else, Notes.')
        approve_why = 'Members can no longer change descriptions and valve types: reject this proposal.'
        draft, valve, fields, proposed = '11LAB71AA507', '11LAB71AA508', '11LAB71AA509', '11LAB71AA506'
        fix = os.path.join(self.dir, 'adminf-fixture')
        shutil.rmtree(fix, ignore_errors=True)
        shutil.copytree(os.path.join(self.dir, 'plant-data'), fix)
        tags = json.load(open(os.path.join(fix, 'tags.json')))
        for i, code in enumerate([draft, valve]):
            t = {'id': 'sample:af%d' % i, 'sheet': 'sample', 'kks': code, 'suffix': '', 'isa': None, 'kind': 'equipment',
                 'status': 'auto', 'conf': 1, 'bbox': [1000 + 140 * i, 900, 1120 + 140 * i, 960], 'read': [code[:7], code[7:]]}
            if code == valve:
                t['symbol'] = {'type': 'gate valve', 'conf': 0.9, 'bbox': [1140, 840, 1260, 890]}
            tags.append(t)
        with open(os.path.join(fix, 'tags.json'), 'w') as f: json.dump(tags, f)
        descs = os.path.join(fix, 'descriptions.json')
        d = json.load(open(descs)) if os.path.exists(descs) else {}
        d[draft] = {'text': 'Feed water sample valve', 'basis': 'the sample sheet'}
        with open(descs, 'w') as f: json.dump(d, f)
        r = subprocess.run([SERVER, 'publish-data', fix, '--config', os.path.join(self.dir, 'config.json')], cwd=self.dir,
                           capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.add_tag(fields, [1000, 1000, 1120, 1060])
        self.add_tag(proposed, [1140, 1000, 1260, 1060])
        r = self.boss.req('POST', '/api/submit', {'kind': 'equipment', 'payload': {'kks': fields, 'changes': {'custom': [
            {'k': 'Valve type', 'v': 'gate valve'}, {'k': 'Colour', 'v': 'red'}]}, 'base': {'custom': []}}})
        self.assertEqual(r.get('status'), 'approved', r)
        # nothing else waits (Approve selected below is then about this proposal only)
        for x in self.boss.req('GET', '/api/submissions?status=open')['submissions']:
            self.boss.req('POST', '/api/submissions/%s/reject' % x['id'], {})
        tara = self.member('tara', 'Tara Member')
        r = tara.req('POST', '/api/submit', {'kind': 'equipment', 'payload': {'kks': proposed, 'changes': {'custom': [
            {'k': 'Description', 'v': 'Behind pump B, ask the shift'}]}, 'base': {'custom': []}}})
        self.assertEqual(r.get('status'), 'pending', r)
        pid = r['id']
        on = {}       # (as released: switched on)
        # the member
        self.check('afjoin.uia', ['click\tJoin through a server', 'set\tServer address\t%s:%d' % (HOST, self.sport),
                                  'set\tUsername\ttara', 'set\tPassword\ttara password 1', 'click\tJoin',
                                  'wait\t~Sample sheet\t60'], keep=False, env=on)
        self.check('af0.uia', self.show(draft) + [
            'wait\tDraft description (unchecked)\t20', 'wait\tFeed water sample valve\t10', 'wait\t' + why + '\t10',
            'gone\tConfirm description', 'gone\tEdit description'])
        self.check('af1.uia', self.show(valve) + [
            'wait\tValve type: gate valve (from the drawing, unchecked)\t20', 'wait\t' + why + '\t10',
            'gone\tConfirm valve type'])
        self.screenshot('win-admin-fields-member')
        before = len(tara.req('GET', '/api/submissions?status=all')['submissions'])
        # the Edit form: the Valve type field (the first custom field) stays as it is; a new one of that name is
        # refused at the fields when saved, and the form stays open
        self.check('af2.uia', self.show(fields) + [
            'wait\tValve type: gate valve (confirmed)\t20', 'click\tEdit', 'wait\tSave\t10',
            'set\tCustom field value\tglobe valve', 'value\tCustom field value\tgate valve',
            'set\tNew custom field name (optional)\tValve type', 'set\tNew custom field value\tglobe valve',
            'click\tSave', 'wait\t' + why + '\t10', 'wait\tSave\t5', 'sleep\t3000'])
        self.assertEqual(len(tara.req('GET', '/api/submissions?status=all')['submissions']), before, 'something was sent')
        self.leave('tara')
        # the manager
        self.join('afjoin2.uia', env=on)
        self.check('af3.uia', ['click\tManage', 'click\tApprovals', 'wait\t' + approve_why + '\t30', 'wait\tReject\t10',
                               'gone\tApprove', 'gone\tApprove anyway', 'toggle\tSelect all (1)', 'wait\t1 selected\t10',
                               'click\tApprove selected (1)',
                               'wait\t~: members can no longer change descriptions and valve types; reject it.\t30'])
        self.screenshot('win-admin-fields-approvals')
        time.sleep(3)
        self.assertEqual({x['id']: x['status'] for x in tara.req('GET', '/api/submissions?status=all')['submissions']}[pid], 'pending')
        self.boss.req('POST', '/api/submissions/%s/reject' % pid, {})
        self.check('af5.uia', self.show(draft) + ['wait\tConfirm description\t20', 'wait\tEdit description\t5',
                                                  'gone\t' + why])
        self.check('af6.uia', self.show(valve) + ['wait\tConfirm valve type\t20'])
        self.leave()

    def member(self, username, full_name):
        """a member on the server (web login)"""
        r = self.boss.req('POST', '/api/users', {'username': username, 'full_name': full_name, 'position': 'Technician', 'role': 'user'})
        c = Client(self.boss.base)
        c.req('POST', '/api/password-reset', {'token': r['link'].split('#reset=')[1], 'password': username + ' password 1'})
        c.req('POST', '/api/login', {'username': username, 'password': username + ' password 1'})
        return c

    def test_approvals(self):
        """Approvals: one card per code, the proposals by kind; "Use this one" only where two equipment photos compete
        (a tag plate photo is no rival: Approve), the submitter's full name, the card opens its tag; then the
        Leaderboard counts what the member did"""
        self.add_tag('11LAC30AP001', [600, 1000, 720, 1060], floor='1')
        self.add_tag('11LAC30AP002', [800, 1000, 920, 1060], floor='1')
        omar = self.member('omar', 'Omar Fieldman')
        def jxl(name):
            with open(os.path.join(REPO, 'data', 'courses', name), 'rb') as f:
                return 'data:image/jxl;base64,' + base64.b64encode(f.read()).decode()
        for cap, pic in [('Pump front', 'ppt-07.jxl'), ('Pump side', 'ppt-12.jxl'), ('Tag plate', 'ppt-15.jxl')]:
            r = omar.req('POST', '/api/submit', {'kind': 'photo', 'payload': {'kks': '11LAC30AP001', 'caption': cap, 'dataUrl': jxl(pic)}})
            self.assertEqual(r.get('status'), 'pending', r)
        r = omar.req('POST', '/api/submit', {'kind': 'equipment', 'payload': {'kks': '11LAC30AP002', 'changes': {'notes': 'Seal leaks'}}})
        self.assertEqual(r.get('status'), 'pending', r)
        self.join('ajoin.uia')
        self.check('appr0.uia', ['click\tManage', 'click\tApprovals', 'wait\t11LAC30AP001\t30',
                                 'wait\tOpen 11LAC30AP001 on the drawing\t10', 'wait\tEquipment photo (2)\t10',
                                 'wait\tTag plate photo\t10', 'wait\t~by Omar Fieldman · \t10', 'wait\t11LAC30AP002\t10',
                                 'click\tOpen 11LAC30AP001 on the drawing', 'value\tNumber\t001',
                                 'wait\tTag plate: from a file…\t10', 'click\tClose',
                                 'click\tUse this one', 'wait\tReject the other photo?\t10',      # #365: asked first, with the count
                                 'sleep\t2022', 'click\tUse this one and reject the other', 'wait\t~Photo chosen\t20', 'gone\tUse this one',
                                 'gone\tEquipment photo (2)', 'wait\tTag plate photo\t20'],
                   during=[('sleep\t2022', lambda: self.screenshot('win-use-this-one'))])
        def decided():
            subs = omar.req('GET', '/api/submissions?status=all')['submissions']
            got = sorted((s.get('payload', {}).get('caption', ''), s['status']) for s in subs if s['kind'] == 'photo')
            return got if [g[1] for g in got].count('pending') == 1 and 'approved' in [g[1] for g in got] else None
        got = self.wait_server(decided, 'the pick never reached the server', tries=80)
        self.assertEqual(sorted(st for _, st in got), ['approved', 'pending', 'rejected'], got)
        self.assertEqual([st for cap, st in got if cap == 'Tag plate'], ['pending'], 'the pick rejected the tag plate photo: %s' % got)
        # the tag plate photo and the notes: Approve each
        self.check('appr1.uia', ['click\tApprove', 'wait\t~Approved\t20', 'sleep\t1000', 'click\tApprove',
                                 'wait\tNothing waits for approval.\t30'])
        self.wait_server(lambda: not [s for s in omar.req('GET', '/api/submissions?status=all')['submissions'] if s['status'] == 'pending'],
                         'the approvals never reached the server', tries=80)
        # the Leaderboard: Omar, by name only, with his numbers
        self.check('board.uia', ['click\t‹ Manage', 'click\tLeaderboard', 'wait\t~. Omar Fieldman\t20',
                                 'wait\t3 approved · 0 waiting · 1 rejected · 4 in all · 75 % approved\t20',
                                 'wait\t~Equipment photos: 1 approved of 2, 1 rejected\t10'])
        # History: each change in words, with who and when (before 2026-11-15: "#" and "added_tag <id>", from fields
        # /api/revisions never sent)
        self.check('hist.uia', ['click\t‹ Manage', 'click\tHistory', 'wait\t~11LAC30AP002: notes \t20',
                                'wait\t~photo added 11LAC30AP001\t10', 'wait\t~ · 20\t10', 'gone\t~\u2068\t5', 'sleep\t2010'],   # GDI drew U+2068 as a box
                   during=[('sleep\t2010', lambda: self.screenshot('history'))])   # for the UI audit
        self.leave()

    def test_copy_close_select(self):
        """the user's requests of 2026-11-15: Copy beside the code in the tag panel's heading (the code on the clipboard,
        the status line says so), the heading with Close in a page of its own above the panel (unit test:
        test_panel_head); in Approvals, Select all, Approve selected, then a ticked one rejected after one question
        whose button names the action"""
        code = '11LAC40AP001'
        self.add_tag(code, [600, 1100, 720, 1160])
        nora = self.member('nora', 'Nora Batch')
        mine = []
        for f in ('near', 'area', 'loc'):
            r = nora.req('POST', '/api/submit', {'kind': 'equipment', 'payload': {'kks': code, 'changes': {f: 'by nora ' + f}, 'base': {}}})
            self.assertEqual(r.get('status'), 'pending', r)
            mine.append(r['id'])
        # a held one (its submitter saw notes "old", which the manager has changed since): the batch never approves it
        self.assertEqual(self.boss.req('POST', '/api/submit', {'kind': 'equipment', 'payload': {'kks': code, 'changes': {'notes': 'old'}, 'base': {}}})['status'], 'approved')
        held = nora.req('POST', '/api/submit', {'kind': 'equipment', 'payload': {'kks': code, 'changes': {'notes': 'theirs'}, 'base': {'notes': 'old'}}})['id']
        self.assertEqual(self.boss.req('POST', '/api/submit', {'kind': 'equipment', 'payload': {'kks': code, 'changes': {'notes': 'newer'}, 'base': {'notes': 'old'}}})['status'], 'approved')
        self.assertEqual({x['id']: x['status'] for x in nora.req('GET', '/api/submissions?status=all')['submissions']}[held], 'conflict')
        waiting = len(self.boss.req('GET', '/api/submissions?status=open')['submissions'])
        self.join('cjoin.uia')
        self.check('copy.uia', self.show(code) + ['wait\tCopy\t20'])
        self.screenshot('win-panel')
        self.check('copy1.uia', ['click\tCopy', 'clipboard\t' + code, 'wait\t~Copied %s\t10' % code, 'click\tClose', 'gone\tCopy'])
        self.check('sel0.uia', ['click\tManage', 'click\tApprovals', 'wait\tNone selected\t30',
                                'toggle\tSelect all (%d)' % waiting, 'wait\t%d selected\t10' % waiting])
        self.screenshot('win-approvals-selected')
        self.check('sel0b.uia', ['click\tApprove selected (%d)' % waiting, 'wait\t~Approved %d of %d.\t30' % (waiting - 1, waiting),
                                'wait\tSelect all (1)\t30'])
        self.wait_server(lambda: all(s['status'] == 'approved' for s in nora.req('GET', '/api/submissions?status=all')['submissions'] if s['id'] != held),
                         'Approve selected never reached the server', tries=80)
        time.sleep(3)       # (a sync round: had the batch approved the held one too, the server would know by now)
        self.assertEqual({s['id']: s['status'] for s in nora.req('GET', '/api/submissions?status=all')['submissions']}[held], 'conflict')
        self.boss.req('POST', f'/api/submissions/{held}/reject', {})
        ids = [nora.req('POST', '/api/submit', {'kind': 'equipment', 'payload': {'kks': code, 'changes': {f: 'again ' + f}, 'base': {}}})['id']
               for f in ('near', 'area')]
        self.check('sel1.uia', ['click\t‹ Manage', 'click\tAccount', 'click\tSync now', 'sleep\t3000', 'click\t‹ Manage', 'click\tApprovals', 'wait\tSelect all (2)\t30',
                                'toggle\t~Select #', 'wait\t1 selected\t10', 'click\tReject selected (1)',
                                'wait\tReject 1 proposal?\t10'])
        self.screenshot('win-reject-question')
        self.check('sel2.uia', ['click\tReject 1 proposal', 'wait\t~Rejected 1 of 1.\t30'])
        st = self.wait_server(lambda: (lambda d: d if 'rejected' in (d[ids[0]], d[ids[1]]) else None)(
            {s['id']: s['status'] for s in nora.req('GET', '/api/submissions?status=all')['submissions']}),
            'Reject selected never reached the server', tries=80)
        self.assertEqual(sorted(('waiting' if x in ('pending', 'conflict') else x) for x in (st[ids[0]], st[ids[1]])), ['rejected', 'waiting'])
        for i in ids:
            if st[i] in ('pending', 'conflict'): self.boss.req('POST', f'/api/submissions/{i}/reject', {})
        self.leave()

    def test_position(self):
        """every new member needs a position (job title): the join form refuses without one and sends it with the join
        request (the admin sees it); a new plant needs the manager's too"""
        inv = self.boss.req('POST', '/api/invites', {})
        self.assertIn('code', inv, inv)
        token = inv['invite']['token']
        lines = ['click\tJoin with a code', 'set\tInvite text\t' + inv['code'], 'set\tYour username\tsara',
                 'set\tYour full name\tSara Engineer', 'click\tJoin with this code',
                 'wait\tFill in a username (2+ characters), your full name and your position (job title).\t10',
                 'set\tYour position (job title)\tI&C technician', 'click\tJoin with this code',
                 'wait\tWaiting for the admin to accept…\t60']
        self.check('pos0.uia', lines, keep=False)
        st = self.wait_server(lambda: (lambda x: x if x.get('state') == 'asked' else None)(self.boss.req('GET', '/api/invites/' + token)),
                              'the join request never reached the server', tries=80)
        self.assertEqual(st['request'].get('position'), 'I&C technician', st)
        self.assertFalse(st.get('needs_position'), st)
        self.assertTrue(self.boss.req('POST', '/api/invites/' + token, {'action': 'accept'}).get('ok'))
        self.check('pos1.uia', ['wait\t~Sample sheet\t60', 'click\tManage', 'click\tAccount',
                                'value\tPosition\tI&C technician'])
        sara = [u for u in self.boss.req('GET', '/api/users')['users'] if u.get('username') == 'sara']
        self.assertEqual([u.get('position') for u in sara], ['I&C technician'], sara)
        for d in self.boss.req('GET', '/api/devices')['all']:
            if d['username'] == 'sara' and not d['revoked']: self.boss.req('POST', '/api/devices/revoke', {'device': d['device']})
        # a new plant: the manager's position too
        self.check('pos2.uia', ['click\tStart a new plant', 'set\tPlant name\tPosition test plant', 'set\tYour username\tmona',
                                'set\tYour full name\tMona Manager', 'click\tCreate the plant',
                                'wait\tFill in the plant name, a username (2+ characters), your full name and your position (job title).\t10',
                                'set\tYour position (job title)\tShift engineer', 'click\tCreate the plant',
                                'wait\tManage\t30', 'click\tManage', 'click\tAccount', 'value\tPosition\tShift engineer'],
                   keep=False)

    def test_hidden(self):
        """removed devices hidden from the lists (a setting of this device): Clear removed, Show hidden (n), Show … again"""
        self.join('hjoin0.uia')
        self.leave()                     # this VM's device is removed …
        self.join('hjoin1.uia')          # … and joins again as a new one
        self.check('hide0.uia', ['click\tManage', 'click\tDevices', 'wait\t~ · removed\t30', 'click\tClear removed',
                                 'wait\t~Cleared \t20', 'gone\t~ · removed', 'click\t~Show hidden (',
                                 'wait\t~ · removed · hidden\t20', 'click\t~ again', 'wait\t~Shown again\t20',
                                 'click\tHide hidden', 'wait\t~ · removed\t20', 'gone\t~ · hidden'])
        self.leave()

    def test_tabs_beside_drawing(self):
        """the tabs and every page of the sidebar stay beside the drawing, never under it (the user, 2026-11-18: on a
        1080p laptop Manage was mostly hidden behind the drawing and came to the front only under the mouse; the five
        tabs took 472 px in the 380 px sidebar, #377): no control's rectangle meets the drawing's, and every button,
        field and list in view is what UI Automation's hit test finds at its middle, without the mouse over it first.
        Both window sizes the user has; 125 and 150 % scaling are in tests/test_tabs.nim (a scale needs a new sign-in)"""
        self.join('tjoin.uia')
        for size in ('1366\t768', '1920\t1080'):
            # (first the tab itself, before any click: what the user saw on opening the app)
            lines = ['wait\t~Sample sheet\t60', 'resize\tDrawing\t' + size, 'clear\tDrawing\tManage', 'apart\tDrawing']
            for tab in ('Procedures', 'Review', 'Learning', 'Manage', 'Drawings'):
                lines += ['click\t' + tab, 'sleep\t1000', 'apart\tDrawing']
            for page in ('Account', 'Devices'):
                lines += ['click\tManage', 'click\t' + page, 'wait\t‹ Manage\t20', 'sleep\t500', 'apart\tDrawing']
            lines += ['click\tManage', 'wait\tAccount\t20', 'sleep\t500']
            self.check('tabs.uia', lines)
            self.screenshot('win-tabs-manage-' + size.replace('\t', 'x'))     # (KKS_SHOTS: evidence for the UI audit)
            self.check('tabs1.uia', ['click\tDrawings', 'wait\t~Sample sheet\t20'])
        self.leave()

    def test_scan_camera(self):
        """decision 0039: the scan window reads an invite through Media Foundation; KKS_CAMERA_FILE (run.ps1) plays a
        video of a QR code through the same Source Reader (the VMs have no camera)"""
        venv_py = os.path.join(REPO, '.venv', 'bin', 'python')
        if not os.path.exists(venv_py) or not shutil.which('ffmpeg'):
            self.skipTest('needs the importer .venv (OpenCV) and ffmpeg to make the QR video')
        invite = '{"kks_invite":1,"root":"TEST-ROOT","peer":"TESTPEER","addrs":["192.0.2.1:8421"],"token":"camera-test","plant":"Camera test"}'
        video = os.path.join(tempfile.gettempdir(), 'qr.mp4')
        subprocess.run([venv_py, os.path.join(REPO, 'apps', 'gnome', 'e2e', 'make_qr_video.py'), video, invite], check=True)
        put(video)
        self.check('scan.uia', ['click\tJoin with a code', 'click\tScan with the camera…',
                                'value\tInvite text\t"token":"camera-test"\t30'], keep=False)

    def course_files(self):
        """the program's own data next to the exe: data/courses (JSON + JPEG XL) and the course faces (once)"""
        if getattr(Windows, 'courses_put', False): return
        vm('New-Item -ItemType Directory -Force C:\\kks\\data\\courses, C:\\kks\\vendor\\fonts | Out-Null')
        cdir = os.path.join(REPO, 'data', 'courses')
        files = [os.path.join(cdir, f) for f in os.listdir(cdir) if f.endswith('.jxl') or f in ('ppt.json', 'fnd.json', 'hrsg.json', 'inc.json')]
        subprocess.run(['scp', '-q'] + SSH + files + ['kks@%s:C:/kks/data/courses/' % VM], check=True, timeout=300)
        fdir = os.path.join(REPO, 'vendor', 'fonts')
        subprocess.run(['scp', '-q'] + SSH + [os.path.join(fdir, f) for f in os.listdir(fdir) if f.endswith('.woff2')] +
                       ['kks@%s:C:/kks/vendor/fonts/' % VM], check=True, timeout=300)
        Windows.courses_put = True

    def peer(self, *args):
        """progress_peer (apps/gnome/e2e/progress_peer.nim): the person's other device, on this machine"""
        d = os.path.join(self.dir, 'peer')
        os.makedirs(d, exist_ok=True)
        r = subprocess.run([PEER, *args], env=dict(os.environ, KKS_DATA_DIR=d, KKS_STORAGE_KEY_FILE=os.path.join(d, 'key')),
                           capture_output=True, text=True, timeout=120)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return r.stdout.strip().splitlines()[-1]

    def test_course_pairing(self):
        """course progress follows the person between their own devices (decision 0062): the other device saved
        progress; the Learning tab lists it with the code both show; once both paired, the app shows that progress,
        and a question answered in the app reaches the other device"""
        self.course_files()
        self.member('pia', 'Pia Learner')
        qs = next(c for c in self.boss.req('GET', '/api/courses')['courses'] if c['id'] == 'fnd')['questions']
        self.assertEqual(self.peer('join', '127.0.0.1:%d' % self.sport, 'pia', 'pia password 1'), 'joined')
        self.peer('save', 'fnd', 'solved', json.dumps({qs[-1]: True}))
        mine = self.peer('device')
        label = next(d['label'] for d in self.boss.req('GET', '/api/devices?show_hidden=1')['all'] if d['device'] == mine)
        self.check('pjoin.uia', ['click\tJoin through a server', 'set\tServer address\t%s:%d' % (HOST, self.sport),
                                 'set\tUsername\tpia', 'set\tPassword\tpia password 1', 'click\tJoin',
                                 'wait\t~Sample sheet\t60', 'click\tLearning',
                                 'wait\t~Rumaila Plant Foundations — 0 of 76 solved\t30'], keep=False, sync_every=3000)
        app = None
        for _ in range(40):
            ds = json.loads(self.peer('pairing'))['devices']
            if ds:
                app = ds[0]['device']
                break
            time.sleep(1)
        self.assertIsNotNone(app, 'the app never showed up on the other device')
        self.peer('pair', app)
        # the app: the other device asked; Pair; both compute the code once the other's reveal came through the server
        self.check('ppair.uia', ['sleep\t4000', 'click\tCheck again', 'wait\t~%s: That device asked to pair\t30' % label,
                                 'click\tPair with ' + label, 'wait\t~%s: \t10' % label])
        code = None
        for _ in range(30):
            row = json.loads(self.peer('pairing'))['devices'][0]
            if row['state'] == 'compare':
                code = row['code']
                break
            time.sleep(1)
        self.assertIsNotNone(code, 'the other device never showed a code')
        ok = False
        for _ in range(4):
            ok, _ = ui('pcode.uia', ['sleep\t4000', 'click\tCheck again',
                                     'wait\t%s: Code %s: confirm only if the other device shows the same code\t10' % (label, code)], True)
            if ok: break
        self.assertTrue(ok, 'the code never showed in the app')
        self.check('pconfirm.uia', ['click\tCodes match with ' + label, 'wait\t%s: Paired\t20' % label])
        self.peer('confirm', app, code)
        ok = False
        for _ in range(4):       # the app takes the share in at its next round; Check again counts again
            ok, _ = ui('pcount.uia', ['sleep\t5000', 'click\tCheck again',
                                      'wait\t~Rumaila Plant Foundations — 1 of 76 solved\t10'], True)
            if ok: break
        self.assertTrue(ok, "the other device's progress never showed in the app")
        self.check('panswer.uia', ['select\t~Rumaila Plant Foundations', 'click\tOpen the course',
                                   'wait\t~Rumaila Plant Foundations — 1 of 76 solved\t30',
                                   'select\t1 · Combined cycle', 'click\tOpen the selected page',
                                   'click\t~Once the gas cools below HP boiling temperature',
                                   'wait\t~Rumaila Plant Foundations — 2 of 76 solved\t20'])
        solved = {}
        for _ in range(30):
            solved = json.loads(json.loads(self.peer('progress', 'fnd')).get('solved', '{}'))
            if len(solved) == 2: break
            time.sleep(2)
        self.assertEqual(len(solved), 2, solved)
        self.assertIn(qs[-1], solved)
        self.leave('pia')

    def test_courses(self):
        """the JSON courses (decision 0036): Learning lists them; a course window with its rail; a question answered
        (progress in the window title); a figure is a named window; RichEdit text is there"""
        self.course_files()
        self.check('cjoin.uia', ['click\tJoin through a server', 'set\tServer address\t%s:%d' % (HOST, self.sport),
                                 'set\tUsername\tboss', 'set\tPassword\ta long password', 'click\tJoin',
                                 'wait\t~Sample sheet\t60'], keep=False)
        self.check('course.uia', ['click\tLearning', 'select\t~Rumaila Plant Foundations', 'click\tOpen the course',
                                  'wait\t~Rumaila Plant Foundations — 0 of 76 solved\t30',
                                  'select\t1 · Combined cycle', 'click\tOpen the selected page', 'wait\tThe combined cycle. Combined cycle: gas turbine exhaust goes to the HRSG or bypass stack; HRSG steam drives the steam turbine; condensate returns\t20',
                                  'click\t~Once the gas cools below HP boiling temperature',
                                  'wait\t~Rumaila Plant Foundations — 1 of 76 solved\t20',
                                  'select\t6 · Valves & pumps', 'click\tOpen the selected page', 'wait\t~Gate valve cutaway.\t20',
                                  # pausing focuses the figure's button, which scrolls the figure into view; then play on
                                  'click\tPause', 'wait\tPlay\t10', 'click\tPlay', 'wait\tPause\t10', 'sleep\t1500'])
        # the fourth course (Instrumentation and control) opens, and a page of it shows its figure; a button whose
        # text has an "&" shows it (it was eaten as a shortcut marker: "5 · Strain gauges  RTDs →", 2026-10-13)
        self.check('course4.uia', ['select\t~Instrumentation and control', 'click\tOpen the course',
                                   'wait\t~Instrumentation and control — 0 of 77 solved\t30',
                                   'select\t4 · 4–20 mA', 'click\tOpen the selected page', 'wait\tOne value, four signals\t20',
                                   'wait\t5 · Strain gauges & RTDs →\t10',
                                   # the figure's controls say what it shows: paused, the slider moved to its ends
                                   # changes the status line (it kept the old value until the next frame of a
                                   # playing figure); playing, moving the slider pauses it and the button says Play
                                   'click\tPause', 'wait\tPlay\t10', 'slide\tMeasurement\t0x24',
                                   'wait\t0% = 0 °C = 4.00 mA = 1.00 V across 250 Ω = 3.0 psi\t10',
                                   'click\tPlay', 'wait\tPause\t10', 'slide\tMeasurement\t0x23',
                                   'wait\tPlay\t10', 'wait\t100% = 200 °C = 20.00 mA = 5.00 V across 250 Ω = 15.0 psi\t10'])
        # a question's heading is shown as written (upper-cased, the placement test's read "… · 4 · 4–20 MA"), and an
        # untouched final check says how many questions it has (it said "0 / 0 right")
        self.check('course5.uia', ['select\tPlacement test', 'click\tOpen the selected page', 'wait\t~ · 4 · 4–20 mA\t20',
                                   'select\tFinal check', 'click\tOpen the selected page', 'wait\t0 / 20 answered\t20'])
        self.screenshot('win-course')
        self.leave()       # leave no device behind for test_flow (it finds this VM's device by its label)

    def test_stale_click(self):
        """#162. What is typed into the panel's edit form stays when a sync arrives while the keyboard is elsewhere
        (the panel was rebuilt from the data then, and the text was gone). And a button's handler does nothing when
        its panel was rebuilt between the click and the handler (KKS_TEST_STALE_CLICK queues that rebuild while its
        file exists): the old form's Save read its destroyed fields as empty and sent every field as cleared."""
        code = '11LAB70AA881'
        self.add_tag(code, [1000, 900, 1120, 960], floor='8')
        r = self.boss.req('POST', '/api/submit', {'kind': 'equipment', 'payload': {'kks': code, 'changes': {'near': 'pump P1'}}})
        self.assertEqual(r.get('status'), 'approved', r)
        flag = 'C:\\kks\\stale.flag'
        vm('Remove-Item %s -ErrorAction SilentlyContinue' % flag)
        self.join('stjoin.uia', sync_every=3000, env={'KKS_TEST_STALE_CLICK': flag})
        eq = lambda: self.boss.req('GET', '/api/state')['equipment'].get(code, {})
        # typed, then the keyboard leaves the panel (a look at the drawing, another program)
        self.check('stale1.uia', self.show(code) + ['wait\tEdit\t20', 'click\tEdit', 'set\tNear / landmark\tbehind pump P1',
                                                    'focus\tDrawings'])
        # a change from elsewhere arrives (the side shows it: the floors in use)
        r = self.boss.req('POST', '/api/submit', {'kind': 'equipment', 'payload': {'kks': code, 'changes': {'floor': '9'},
                                                                              'base': {'floor': '8'}}})
        self.assertEqual(r.get('status'), 'approved', r)
        self.check('stale2.uia', ['wait\tFloor 9\t60', 'value\tNear / landmark\tbehind pump P1', 'sleep\t2500',
                                  'value\tNear / landmark\tbehind pump P1', 'click\tSave', 'gone\tSave'])
        self.wait_server(lambda: eq().get('near') == 'behind pump P1', 'the typed text never reached the server', tries=80)
        self.assertEqual(eq().get('floor'), '9')
        # the panel caught up once the form closed: Edit shows what the sync brought
        self.check('stale3.uia', ['click\tEdit', 'value\tFloor (0–10)\t9', 'set\tNotes\tnot to be sent'])
        vm('Set-Content %s 1' % flag, check=True)
        try:
            # Save is pressed and its panel rebuilt before the handler runs: nothing is sent, the form now on screen
            # (made again from the data) stays open
            self.check('stale4.uia', ['click\tSave', 'sleep\t2000', 'wait\tSave\t5', 'value\tNear / landmark\tbehind pump P1'])
        finally:
            vm('Remove-Item %s -ErrorAction SilentlyContinue' % flag)
        # the form on screen works: its Save sends what it holds
        self.check('stale5.uia', ['set\tNotes\tsecond save', 'click\tSave', 'gone\tSave'])
        self.wait_server(lambda: eq().get('notes') == 'second save', 'the second save never reached the server', tries=80)
        got = eq()
        self.assertEqual((got.get('floor'), got.get('near'), got.get('notes')), ('9', 'behind pump P1', 'second save'),
                         'the stale Save sent something: %s' % got)
        # the value on the server changed while the form held typed text for the same field: Save does not replace it.
        # The core holds the change as a clash (its base is what the form showed): a manager's stays on this device
        # under Approvals, a member's goes to the approver marked as clashing
        self.check('stale7.uia', ['click\tEdit', 'set\tHow to find it\tfrom the app', 'focus\tDrawings'])
        r = self.boss.req('POST', '/api/submit', {'kind': 'equipment', 'payload': {
            'kks': code, 'changes': {'loc': 'from the server', 'floor': '10'}, 'base': {'loc': '', 'floor': '9'}}})
        self.assertEqual(r.get('status'), 'approved', r)
        self.check('stale8.uia', ['wait\tFloor 10\t60', 'value\tHow to find it\tfrom the app', 'click\tSave',
                                  'wait\t~Held: it clashes\t20', 'gone\tSave',
                                  'click\tManage', 'click\tApprovals', 'value\tHeld\tIt clashes with the current value', 'click\tDrawings'])
        # a reading corrected and confirmed: the panel, held as it is while the typed code was in its field, is made
        # again once the code was sent (no "Check this tag" left to confirm a second time). And "Not a tag" with a
        # code typed: the tag goes, and its panel with it
        for box in ([1000, 1100, 1120, 1160], [1000, 1200, 1120, 1260]):
            r = self.boss.req('POST', '/api/submit', {'kind': 'tag_add', 'payload': {'sheet': 'sample', 'bbox': box, 'kks': '',
                                                                                  'isa': '', 'note': ''}})
            self.assertEqual(r.get('status'), 'approved', r)
        pick = ['click\tReview', 'wait\tReadings to check\t60', 'enter\t~Sample sheet · \t20', 'wait\tCheck this tag\t20']
        self.check('stale6.uia', pick + ['set\tKKS (with suffix)\t11LAB70AA884', 'click\tConfirm', 'gone\tCheck this tag',
                                         'value\tNumber\t884'])
        def confirmed():
            return [k for k, v in self.boss.req('GET', '/api/state')['reviews'].items() if v.get('kks') == '11LAB70AA884']
        ids = self.wait_server(confirmed, 'the confirmed reading never reached the server', tries=80)
        # (that sync round came after the held Save: the server still has its own value)
        self.assertEqual(eq().get('loc'), 'from the server')
        try:
            self.check('stale9.uia', pick + ['set\tKKS (with suffix)\t11LAB70AA885', 'click\tNot a tag',
                                             'wait\tMark this as not a tag?\t10', 'sleep\t2023', 'click\tMark as not a tag', 'gone\tCheck this tag',
                                             'gone\tNot a tag', 'click\tDrawings'],
                       during=[('sleep\t2023', lambda: self.screenshot('win-not-a-tag'))])
        finally:
            # the confirmed mark goes again: test_systems_follows_sync counts the codes on the drawings
            r = self.boss.req('POST', '/api/submit', {'kind': 'tag_remove', 'payload': {'id': ids[0].split(':', 1)[1]}})
        self.assertEqual(r.get('status'), 'approved', r)
        self.leave()

    def test_systems_follows_sync(self):
        """Equipment by system follows a sync without a search, but never under the focus. Sync rounds every 3 s, in
        an app of its own: in the main flow such fast rounds rebuild the Manage pages under its clicks."""
        self.check('sysjoin.uia', ['click\tJoin through a server', 'set\tServer address\t%s:%d' % (HOST, self.sport),
                                   'set\tUsername\tboss', 'set\tPassword\ta long password', 'click\tJoin',
                                   'wait\t~Sample sheet\t60'], keep=False, sync_every=3000)
        # the published sheet's codes (other tests publish more: test_description), plus the tags other tests on this
        # server marked by hand (test_multi, test_multi_clash, test_approvals, test_sheet_switch, …)
        published = {t['kks'] + (t.get('suffix') or '') for t in json.loads(self.boss.op.open(self.boss.base + '/data/tags.json').read())
                     if t.get('kks')}
        n = len({'11LAB70AA500'} | published | {t['kks'] + (t.get('suffix') or '') for t in self.boss.req('GET', '/api/state').get('added_tags', [])
                                                 if t.get('kks')})
        on = lambda k: f'{k} code{"" if k == 1 else "s"} on the drawings'
        self.check('systems0.uia', ['click\tEquipment by system…', 'wait\tEquipment by system\t20',
                                    'wait\t%s\t20' % on(n)])
        # sync rounds that bring nothing new leave the tree as it is (the app's trace counts its fills): each round
        # rebuilt it, and an Enter on a code found just before went to another row (test_flow's flaky systems step)
        def fills():
            return int(vm("@(Get-Content \"$env:LOCALAPPDATA\\Walkdown\\trace.log\", "
                          "\"$env:LOCALAPPDATA\\Packages\\Walkdown_*\\LocalCache\\Local\\Walkdown\\trace.log\" "
                          "-ErrorAction SilentlyContinue | Select-String 'systems: tree filled').Count").strip() or 0)
        before = -1
        for _ in range(10):         # the rounds right after the join may still bring data: until a quiet 4 s
            time.sleep(4)
            now = fills()
            if now == before: break
            before = now
        self.assertGreater(before, 0, 'no trace from the app (KKS_TRACE)')
        time.sleep(10)              # three rounds
        self.assertEqual(fills(), before, 'sync rounds that brought nothing rebuilt Equipment by system')
        # a code approved on the server appears without a search
        def add(code, bb):
            r = self.boss.req('POST', '/api/submit', {'kind': 'tag_add', 'payload': {'sheet': 'sample', 'bbox': bb,
                                                      'kks': code, 'isa': '', 'note': ''}})
            self.assertEqual(r.get('status'), 'approved', r)
        add('11PAB10AP001', [600, 700, 720, 760])
        # but never under the focus: with the focus in the tree a sync only marks it stale; it is rebuilt once the
        # focus leaves the tree (here: to the search field). One script from the focus to the end: a new script takes
        # the focus away from the app first (its console window comes to the front), and the tree then rightly caught
        # up before the script could look at it (#158: "25 codes" where 24 were expected, on a freshly booted VM,
        # where the console is slower to start)
        self.check('systems1.uia', ['wait\t%s\t40' % on(n + 1), 'wait\t~PAB (1)\t10', 'focus\t~PAB (1)', 'sleep\t501',
                                    # meanwhile a second code on the server; the drawing shows it once the app has it
                                    'wait\t~11PAB10AP002, \t40', 'sleep\t7000',      # two more rounds, seven catch-up ticks
                                    'focused\t~PAB (1)', 'wait\t%s\t1' % on(n + 1), 'wait\t~PAB (1)\t1',
                                    'focus\tSearch codes, systems, descriptions', 'wait\t%s\t15' % on(n + 2),
                                    'wait\t~PAB (2)\t5'],
                   during=[('sleep\t501', lambda: add('11PAB10AP002', [600, 800, 720, 860]))])
        self.check('systems3.uia', ['keys\tSearch codes, systems, descriptions\t0x1B', 'gone\tEquipment by system'])

    def test_flow(self):
        # join through the server (PROTOCOL-v2 §16 enroll over Schannel)
        self.check('join.uia', ['click\tJoin through a server', 'set\tServer address\t%s:%d' % (HOST, self.sport),
                                'set\tUsername\tboss', 'set\tPassword\ta long password', 'click\tJoin',
                                'wait\t~Sample sheet\t60'], keep=False)
        # the drawing's tags are buttons for UI Automation (kks_uia.cpp): invoking one opens its panel
        self.check('tag.uia', ['wait\t~11LAB70AA500, \t30', 'click\t~11LAB70AA500, ', 'value\tSystem\tFeed water piping system',
                               'click\tClose', 'click\tFit the sheet (0)', 'wait\t~11LAB70AA500, \t10'])   # the whole sheet again
        # Equipment by system (core systemsView): a window with a search field and a native tree; a search opens every
        # level; Enter on a code (what a keyboard or screen-reader user does) opens its tag; Esc closes the window
        self.check('systems.uia', ['click\tEquipment by system…', 'wait\tEquipment by system\t20',
                                   'wait\t~LAB · Feed water piping system (\t20',
                                   'set\tSearch codes, systems, descriptions\tLAB70AA500', 'wait\t~ found\t20',
                                   'wait\t~LAB70 (\t20', 'wait\t~AA · \t20',
                                   'enter\t~11LAB70AA500 · Sample sheet\t20', 'value\tSystem\tFeed water piping system',
                                   'select\t~11LAB70AA500 · ', 'click\tShow the selected code on its drawing',
                                   'value\tSystem\tFeed water piping system',
                                   'keys\tSearch codes, systems, descriptions\t0x1B', 'gone\tEquipment by system'])
        # search → the panel decodes the tag; an edit reaches the server by the automatic sync
        note = 'Gland repacked (Windows %s)' % time.strftime('%H:%M:%S')
        self.check('panel.uia', ['set\tSearch equipment by KKS code or description\tLAB70AA500', 'select\t~11LAB70AA500',
                                 'click\tShow on the drawing', 'value\tSystem\tFeed water piping system', 'click\tEdit',
                                 'set\tNotes\t' + note, 'click\tSave', 'wait\t~Saved: 11LAB70AA500\t20'])
        got = self.wait_server(lambda: self.boss.req('GET', '/api/state')['equipment'].get('11LAB70AA500', {}).get('notes'),
                               'the edit never reached the server')
        self.assertEqual(got, note)
        # a photo: the code has no floor, so the floor is asked first and sent with the photo (the user's rule); then
        # the annotation editor, a red box burned in, JPEG XL (the queue), synced; the app offers a tag plate photo
        self.check('photo.uia', ['click\tEquipment: from a file…', 'wait\tWhich floor is 11LAB70AA500 on?\t20',
                                 'set\tFloor of 11LAB70AA500 (0–10)\t11', 'click\tContinue',
                                 'wait\tFloor: a whole number from 0 to 10 (the height goes in Elevation).\t10',
                                 'set\tFloor of 11LAB70AA500 (0–10)\t4', 'click\tContinue',
                                 'wait\tPhoto to mark up\t30', 'click\tBox',
                                 'drag\tPhoto to mark up\t0.2\t0.2\t0.8\t0.8',
                                 # a finger (injected touch: WM_POINTER), thick and yellow, zoomed in and back
                                 'click\tYellow', 'click\tThick lines', 'click\tZoom in', 'click\tFit',
                                 'touchdrag\tPhoto to mark up\t0.15\t0.92\t0.85\t0.92', 'set\tCaption (optional)\tValve from Windows',
                                 'click\tSend', 'wait\tAnd its tag plate?\t20', 'click\tNo',
                                 'wait\t~Saved: photo of 11LAB70AA500\t90'])
        self.assertEqual(self.wait_server(lambda: self.boss.req('GET', '/api/state')['equipment'].get('11LAB70AA500', {}).get('floor'),
                                          'the floor sent with the photo never reached the server'), '4')
        ph = self.wait_server(lambda: [p for p in self.boss.req('GET', '/api/state').get('photos', [])
                                       if p.get('kks') == '11LAB70AA500' and p.get('caption') == 'Valve from Windows'],
                              'the photo never reached the server', tries=80)
        def fetch_blob():   # the photo's entry can arrive before its file; until then its `file` is "": read it again
            f = [p for p in self.boss.req('GET', '/api/state').get('photos', [])
                 if p.get('kks') == '11LAB70AA500' and p.get('caption') == 'Valve from Windows'][0]['file']
            if not f: return None
            try: return self.boss.op.open(self.boss.base + '/photos/' + f).read()
            except urllib.error.HTTPError: return None
        blob = self.wait_server(fetch_blob, 'the photo file never reached the server', tries=80)
        self.assertEqual(blob[:2], b'\xff\x0a', 'not a JPEG XL codestream')
        from jxl_header import jxl_size
        self.assertEqual(jxl_size(blob), (2560, 1920), 'the stored photo of a 3200 × 2400 picture')
        if shutil.which('djxl'):
            jxl = os.path.join(self.dir, 'got.jxl')
            png = os.path.join(self.dir, 'got.png')
            with open(jxl, 'wb') as f: f.write(blob)
            subprocess.run(['djxl', jxl, png], check=True, capture_output=True)
            from PIL import Image
            im = Image.open(png).convert('RGB')
            reds = sum(1 for x in range(im.width) for y in range(0, im.height, 7)
                       if (lambda p: p[0] > 180 and p[1] < 90 and p[2] < 90)(im.getpixel((x, y))))
            self.assertGreater(reds, 50, 'no red box in the photo')
            yellows = sum(1 for x in range(im.width) for y in range(0, im.height, 3)
                          if (lambda p: p[0] > 200 and p[1] > 180 and p[2] < 90)(im.getpixel((x, y))))
            self.assertGreater(yellows, 50, 'the touch-drawn line is not in the photo')
        # a member proposes on the server; the manager approves in the app
        r = self.boss.req('POST', '/api/users', {'username': 'ali', 'full_name': 'Ali Member', 'position': 'Technician', 'role': 'user'})
        ali = Client(self.boss.base)
        ali.req('POST', '/api/password-reset', {'token': r['link'].split('#reset=')[1], 'password': 'ali password 1'})
        ali.req('POST', '/api/login', {'username': 'ali', 'password': 'ali password 1'})
        self.assertEqual(ali.req('POST', '/api/submit', {'kind': 'equipment', 'payload': {'kks': '11LAB70AA500',
                         'changes': {'floor': '2'}, 'base': {'floor': '4'}}})['status'], 'pending')
        self.check('approve.uia', ['click\tManage', 'click\tAccount', 'click\tSync now', 'wait\t~Synced with 1 device\t30',
                                   'click\t‹ Manage', 'click\tApprovals', 'wait\tApprove\t30', 'click\tApprove',
                                   'wait\t~Approved'])
        self.wait_server(lambda: [s for s in ali.req('GET', '/api/submissions?status=all')['submissions'] if s['status'] == 'approved'],
                         'the approval never reached the server')
        # who took the photo and who set each field (/api/state photos[].by_name, equipment_by): the floor is Ali's
        # now, the notes and the photo the manager's
        self.check('who.uia', ['click\tDrawings', 'set\tSearch equipment by KKS code or description\tLAB70AA500', 'select\t~11LAB70AA500',
                               'click\tShow on the drawing', 'value\tFloor\t2', 'wait\t~by Ali Member, 20\t30',
                               'wait\t~by The Manager, 20\t10', 'wait\t~Open photo: Valve from Windows\t10'])
        # My proposals, filtered by the core (status, kind, field)
        self.check('mine.uia', ['click\tClose', 'click\tManage', 'click\tMy proposals',
                                'choose\tRejected', 'chosen\tRejected', 'wait\tNone of your proposals match.\t20',
                                'choose\tAll', 'chosen\tAll', 'choose\tFloor', 'chosen\tFloor', 'value\tFloor\t4',
                                'gone\t~New photo · 11LAB70AA500',
                                'choose\tEquipment photos', 'chosen\tEquipment photos', 'wait\t~New photo · 11LAB70AA500\t20',
                                'choose\tNotes', 'wait\t~Location and notes · 11LAB70AA500\t20', 'value\tNotes\tGland repacked',
                                'choose\tAll kinds', 'chosen\tAll kinds'])
        # deleting the photo sends its id (the Android bug: "bad photo id")
        log = self.check('delete.uia', ['click\tDrawings', 'set\tSearch equipment by KKS code or description\tLAB70AA500',
                                        'select\t~11LAB70AA500', 'click\tShow on the drawing', 'click\tDelete',
                                        'wait\tDelete this photo?\t10', 'sleep\t2021', 'dump',     # (the UI audit's evidence, #365)
                                        'click\tDelete photo', 'wait\t~Saved: delete a photo\t20'],
                         during=[('sleep\t2021', lambda: self.screenshot('win-delete-photo'))])
        if os.environ.get('KKS_SHOTS'):
            with open(os.path.join(os.environ['KKS_SHOTS'], 'win-delete-photo-tree.txt'), 'w') as f: f.write(log)
        self.wait_server(lambda: not [p for p in self.boss.req('GET', '/api/state').get('photos', [])
                                      if p.get('caption') == 'Valve from Windows'], 'the photo was never deleted', tries=80)
        # the manager removes this device on the server; at its next sync it wipes itself and starts over
        devs = self.boss.req('GET', '/api/devices')['all']
        host = vm('$env:COMPUTERNAME').strip()
        mine = [d for d in devs if d['username'] == 'boss' and d['label'].lower() == host.lower() and not d['revoked']]
        self.assertEqual(len(mine), 1, (host, devs))
        self.assertTrue(self.boss.req('POST', '/api/devices/revoke', {'device': mine[0]['device'], 'password': 'a long password'}).get('ok'))
        self.check('removed.uia', ['click\tManage', 'click\tAccount', 'click\tSync now',
                                   'wait\t~removed from the plant by The Manager\t60'])


if __name__ == '__main__':
    # KKS_TESTS=test_a,test_b: only these (the command line holds the machine and the builds)
    only = [t for t in os.environ.get('KKS_TESTS', '').split(',') if t]
    unittest.main(defaultTest=['Windows.' + t for t in only] or None)

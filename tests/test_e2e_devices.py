"""tools/e2e_devices.py: several emulators (and VMs) at once, each run on its own device, none stopping another's
(the owner, 2026-11-30: go-wide's memjob decides how many run, not a lock). No emulator, adb or memjob needed: they are
small fakes here, so this runs on CI.
  .venv/bin/python -m unittest tests.test_e2e_devices"""
import fcntl, os, signal, socket, stat, subprocess, sys, tempfile, textwrap, time, unittest

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
TOOL = os.path.join(REPO, 'tools', 'e2e_devices.py')
sys.path.insert(0, os.path.join(REPO, 'tools'))
sys.path.insert(0, os.path.join(REPO, 'android', 'app2', 'e2e'))
import e2e_devices  # noqa: E402
import e2e_server  # noqa: E402
import adbui  # noqa: E402

# a fake emulator: listens on its console and adb ports like the real one, "boots" after a moment, and writes its pid
FAKE_EMULATOR = '''#!/usr/bin/env python3
import os, socket, sys, time
a = sys.argv[1:]
port = int(a[a.index('-port') + 1])
assert '-read-only' in a, 'every instance must be -read-only (one AVD, many instances)'
d = os.environ['FAKE_DIR']
socks = []
for p in (port, port + 1):
    s = socket.socket(); s.bind(('127.0.0.1', p)); s.listen(); socks.append(s)
open(os.path.join(d, f'emu-{port}.pid'), 'w').write(str(os.getpid()))
time.sleep(1)
open(os.path.join(d, f'emu-{port}.booted'), 'w').close()
while True:
    time.sleep(1)
'''

# a fake adb: logs every call; `emu kill` ends that serial's fake emulator; getprop says booted once it has
FAKE_ADB = '''#!/usr/bin/env python3
import os, signal, sys
d = os.environ['FAKE_DIR']
a = sys.argv[1:]
open(os.path.join(d, 'adb.log'), 'a').write(' '.join(a) + '\\n')
if a[:1] == ['-s']:
    port = a[1].split('-')[1]; rest = a[2:]
    if rest[:2] == ['emu', 'kill']:
        os.kill(int(open(os.path.join(d, f'emu-{port}.pid')).read()), signal.SIGTERM)
    elif rest[-1:] == ['sys.boot_completed']:
        print('1' if os.path.exists(os.path.join(d, f'emu-{port}.booted')) else '')
    elif rest[:3] == ['shell', 'pm', 'path']:
        print('package:/system/framework/framework-res.apk')
'''

# a fake virsh: one domain whose state is a file; logs every call
FAKE_VIRSH = '''#!/usr/bin/env python3
import os, sys
d = os.environ['FAKE_DIR']
a = [x for x in sys.argv[1:] if x not in ('-c', 'qemu:///system')]
open(os.path.join(d, 'virsh.log'), 'a').write(' '.join(a) + '\\n')
st = os.path.join(d, 'vm.state')
state = open(st).read() if os.path.exists(st) else 'shut off'
if a[0] == 'domstate': print(state)
elif a[0] == 'dominfo': print('Max memory:     1048576 KiB')
elif a[0] == 'start': open(st, 'w').write('running')
elif a[0] in ('shutdown', 'destroy'): open(st, 'w').write('shut off')
elif a[0] == 'domifaddr' and state == 'running': print(' vnet0  52:54:00:00:00:01  ipv4  127.0.0.1/24')
'''

FAKE_MEMJOB = '''#!/bin/sh
[ -n "$FAKE_REFUSE" ] && exit 75
[ -n "$FAKE_DELAY" ] && sleep "$FAKE_DELAY"
echo $$ >> "$FAKE_DIR/memjob.pids"
[ "$1" = --long ] && shift
shift
exec "$@"
'''


def script(path, text):
    with open(path, 'w') as f:
        f.write(text)
    os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR)
    return path


def free_even_ports(n):
    """n even ports whose next port is free too (an emulator's console and adb ports)"""
    out, p = [], 41000 + (os.getpid() % 500) * 20
    while len(out) < n:
        if e2e_devices.port_free(p) and e2e_devices.port_free(p + 1):
            out.append(p)
        p += 2
    return out


class Fakes(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix='e2e-devices-')
        self.addCleanup(subprocess.run, ['rm', '-rf', self.dir])
        ports = free_even_ports(3)
        held, adb_port = e2e_server.taken_port()      # the adb server: "up" (a listener on its port), so nothing starts one
        self.addCleanup(held.close)
        self.env = dict(os.environ, FAKE_DIR=self.dir, KKS_LOCK_DIR=os.path.join(self.dir, 'locks'),
                        KKS_DEVICE_LOGS=os.path.join(self.dir, 'logs'),
                        KKS_ADB=script(os.path.join(self.dir, 'adb'), FAKE_ADB),
                        KKS_EMULATOR=script(os.path.join(self.dir, 'emulator'), FAKE_EMULATOR),
                        KKS_MEMJOB=script(os.path.join(self.dir, 'memjob'), FAKE_MEMJOB),
                        KKS_EMULATOR_PORT_MIN=str(ports[0]), KKS_EMULATOR_PORT_MAX=str(ports[-1]),
                        ANDROID_ADB_SERVER_PORT=str(adb_port), KKS_NO_SCOPE='1')
        self.env.pop('ANDROID_SERIAL', None)
        self.ports = ports

    def path(self, name):
        return os.path.join(self.dir, name)

    def read(self, name):
        with open(self.path(name)) as f:
            return f.read()

    def alive(self, port):
        try:
            os.kill(int(self.read(f'emu-{port}.pid')), 0)
            return True
        except (OSError, ValueError):
            return False


class Emulators(Fakes):
    def test_two_runs_at_once_each_on_its_own_emulator(self):
        """A runs until B has finished, and checks its own emulator is still up then: B's stop did not touch it"""
        a = subprocess.Popen([sys.executable, TOOL, 'emulator', '--', 'sh', '-c',
                              f'echo $ANDROID_SERIAL > {self.path("a.serial")}; '
                              f'while [ ! -e {self.path("b.done")} ]; do sleep 0.2; done; '
                              f'{self.env["KKS_ADB"]} -s $ANDROID_SERIAL shell getprop sys.boot_completed > {self.path("a.after")}'],
                             env=self.env)
        self.addCleanup(lambda: a.poll() is None and a.kill())
        for _ in range(100):
            if os.path.exists(self.path('a.serial')):
                break
            time.sleep(0.1)
        b = subprocess.run([sys.executable, TOOL, 'emulator', '--', 'sh', '-c', f'echo $ANDROID_SERIAL > {self.path("b.serial")}'],
                           env=self.env, timeout=60)
        self.assertEqual(b.returncode, 0)
        open(self.path('b.done'), 'w').close()
        self.assertEqual(a.wait(timeout=60), 0)
        sa, sb = (self.read(f'{x}.serial').strip() for x in 'ab')
        self.assertTrue(sa.startswith('emulator-') and sb.startswith('emulator-'), (sa, sb))
        self.assertNotEqual(sa, sb)
        self.assertEqual(self.read('a.after').strip(), '1', "B's shutdown stopped A's emulator")
        for s in (sa, sb):
            self.assertFalse(self.alive(int(s.split('-')[1])), f'{s} left running')
        log = self.read('adb.log')
        self.assertNotIn('kill-server', log)
        self.assertNotIn('start-server', log)       # the server was up: never restarted

    def test_a_port_in_use_or_locked_is_skipped(self):
        """an emulator started by hand holds its port but no lock; another run holds a lock before its port"""
        s = socket.socket()
        s.bind(('127.0.0.1', self.ports[0]))
        s.listen()
        self.addCleanup(s.close)
        other = subprocess.Popen([sys.executable, '-c', textwrap.dedent(f'''
            import fcntl, os, time
            os.makedirs({self.env["KKS_LOCK_DIR"]!r}, exist_ok=True)
            fd = os.open({os.path.join(self.env["KKS_LOCK_DIR"], f"emulator-port-{self.ports[1]}.lock")!r}, os.O_RDWR | os.O_CREAT)
            fcntl.flock(fd, fcntl.LOCK_EX); print('held', flush=True); time.sleep(30)''')], stdout=subprocess.PIPE, text=True)
        self.addCleanup(other.kill)
        self.assertEqual(other.stdout.readline().strip(), 'held')
        r = subprocess.run([sys.executable, TOOL, 'emulator', '--', 'sh', '-c', 'echo $ANDROID_SERIAL'], env=self.env,
                           capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.strip(), f'emulator-{self.ports[2]}')

    def test_refused_memory_exits_75_and_frees_the_port(self):
        r = subprocess.run([sys.executable, TOOL, 'emulator', '--', 'true'], env=dict(self.env, FAKE_REFUSE='1'),
                           capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 75, r.stderr)
        lock = os.path.join(self.env['KKS_LOCK_DIR'], f'emulator-port-{self.ports[0]}.lock')
        fd = os.open(lock, os.O_RDWR)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)        # released
        finally:
            os.close(fd)

    def test_the_run_ends_when_its_emulator_dies(self):
        r = subprocess.run([sys.executable, TOOL, 'emulator', '--', 'sh', '-c',
                            f'kill $(cat {self.path("emu-" + str(self.ports[0]) + ".pid")}); sleep 30'],
                           env=self.env, capture_output=True, text=True, timeout=60)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn('exited', r.stderr)


class EmulatorSignals(Fakes):
    def test_stopped_while_it_waits_for_memory(self):
        """SIGTERM while memjob still waits: nothing is left running, the port is free again"""
        p = subprocess.Popen([sys.executable, TOOL, 'emulator', '--', 'true'], env=dict(self.env, FAKE_DELAY='3'),
                             stderr=subprocess.PIPE, text=True)
        self.addCleanup(p.stderr.close)
        p.stderr.readline()                     # "waiting for 8 GiB from memjob"
        time.sleep(0.5)
        p.terminate()
        self.assertEqual(p.wait(timeout=60), 130)
        time.sleep(4)                           # (when the fake memjob would have started the emulator)
        self.assertFalse(os.path.exists(self.path(f'emu-{self.ports[0]}.pid')), 'the emulator started after all')
        self.assertTrue(e2e_devices.port_free(self.ports[0]))


class Vms(Fakes):
    def setUp(self):
        super().setUp()
        sshd, port = e2e_server.taken_port()    # the guest's "ssh"
        self.addCleanup(sshd.close)
        self.env.update(KKS_VIRSH=script(self.path('virsh'), FAKE_VIRSH), KKS_VM_SSH_PORT=str(port))

    def calls(self):
        return self.read('virsh.log').split('\n') if os.path.exists(self.path('virsh.log')) else []

    def test_a_run_starts_and_stops_its_vm(self):
        r = subprocess.run([sys.executable, TOOL, 'vm', 'kks-test', '--', 'sh', '-c', 'echo $KKS_VM $KKS_VM_IP'],
                           env=self.env, capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.strip(), 'kks-test 127.0.0.1')
        self.assertIn('start kks-test', self.calls())
        self.assertIn('shutdown kks-test', self.calls())
        self.assertEqual(self.read('vm.state'), 'shut off')
        fd = os.open(os.path.join(self.env['KKS_LOCK_DIR'], 'vm-kks-test.lock'), os.O_RDWR)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        finally:
            os.close(fd)

    def test_a_vm_started_elsewhere_is_never_touched(self):
        with open(self.path('vm.state'), 'w') as f:
            f.write('running')
        r = subprocess.run([sys.executable, TOOL, 'vm', 'kks-test', '--', 'true'], env=self.env, capture_output=True,
                           text=True, timeout=60)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn('Not touching it', r.stderr)
        self.assertEqual(self.read('vm.state'), 'running')
        self.assertFalse([c for c in self.calls() if c.startswith(('shutdown', 'destroy', 'start'))])

    def test_stopped_while_it_waits_for_memory(self):
        """SIGTERM while the placeholder still waits in memjob's line: it is ended too, the VM never starts"""
        p = subprocess.Popen([sys.executable, TOOL, 'vm', 'kks-test', '--', 'true'], env=dict(self.env, FAKE_DELAY='3'),
                             stderr=subprocess.PIPE, text=True)
        self.addCleanup(p.stderr.close)
        p.stderr.readline()                     # "waiting for … GiB from memjob"
        time.sleep(0.5)
        p.terminate()
        self.assertEqual(p.wait(timeout=60), 130)
        time.sleep(4)                           # (when the fake memjob would have admitted it)
        self.assertFalse(os.path.exists(self.path('memjob.pids')), 'the placeholder went on waiting and was admitted')
        self.assertFalse([c for c in self.calls() if c.startswith('start')])

    def test_a_stopped_placeholder_turns_the_vm_off(self):
        """go-wide's watcher can stop only the placeholder, never the VM itself: the run then turns the VM off"""
        p = subprocess.Popen([sys.executable, TOOL, 'vm', 'kks-test', '--', 'sleep', '60'], env=self.env,
                             stderr=subprocess.PIPE, text=True)
        self.addCleanup(p.stderr.close)
        self.addCleanup(lambda: p.poll() is None and p.kill())
        for _ in range(200):
            if 'start kks-test' in self.calls() and os.path.exists(self.path('memjob.pids')):
                break
            time.sleep(0.1)
        os.kill(int(self.read('memjob.pids').split()[0]), signal.SIGKILL)
        self.assertNotEqual(p.wait(timeout=60), 0)
        self.assertEqual(self.read('vm.state'), 'shut off')

    def test_refused_memory_never_starts_the_vm(self):
        r = subprocess.run([sys.executable, TOOL, 'vm', 'kks-test', '--', 'true'], env=dict(self.env, FAKE_REFUSE='1'),
                           capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 75, r.stderr)
        self.assertFalse([c for c in self.calls() if c.startswith(('shutdown', 'destroy', 'start'))])


class Locks(unittest.TestCase):
    def test_a_child_never_holds_the_lock(self):
        """the adb server forked under vm.lock held it for hours (2026-10-14): nothing started under a lock keeps it"""
        with tempfile.TemporaryDirectory() as d:
            old = e2e_devices.LOCK_DIR
            e2e_devices.LOCK_DIR = d
            try:
                lock = e2e_devices.Lock('vm-x')
                self.assertTrue(lock.take(wait=False))
                child = subprocess.Popen(['sleep', '30'], close_fds=False)
                try:
                    lock.release()
                    fd = os.open(os.path.join(d, 'vm-x.lock'), os.O_RDWR)
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)      # would block if the child had inherited it
                    os.close(fd)
                finally:
                    child.kill()
                    child.wait()
                self.assertTrue(e2e_devices.Lock('vm-x').take(wait=False))
            finally:
                e2e_devices.LOCK_DIR = old


class Serial(unittest.TestCase):
    def test_no_default_device(self):
        env = os.environ.pop('ANDROID_SERIAL', None)
        try:
            with self.assertRaises(SystemExit):
                adbui.serial()
            os.environ['ANDROID_SERIAL'] = 'emulator-5560'
            self.assertEqual(adbui.serial(), 'emulator-5560')
            os.environ['ANDROID_SERIAL'] = '285d2a7c153f7ece'       # a phone: the tests would wipe its app
            with self.assertRaises(SystemExit):
                adbui.serial()
            os.environ['KKS_REAL_PHONE'] = 'another'
            with self.assertRaises(SystemExit):
                adbui.serial()
            os.environ['KKS_REAL_PHONE'] = '285d2a7c153f7ece'
            self.assertEqual(adbui.serial(), '285d2a7c153f7ece')
        finally:
            os.environ.pop('ANDROID_SERIAL', None)
            os.environ.pop('KKS_REAL_PHONE', None)
            if env is not None:
                os.environ['ANDROID_SERIAL'] = env

    def test_the_memory_of_this_runs_emulator(self):
        procs = [('11', '/sdk/emulator/qemu/linux-x86_64/qemu-system-x86_64-headless -avd Pixel -no-window'),
                 ('12', '/sdk/emulator/qemu/linux-x86_64/qemu-system-x86_64-headless -avd Pixel -port 5556 -read-only'),
                 ('13', '/sdk/emulator/netsimd --host-dns=127.0.0.53')]
        self.assertEqual(adbui.emulator_pid('emulator-5556', procs), '12')
        self.assertEqual(adbui.emulator_pid('emulator-5554', procs), '11')
        self.assertIsNone(adbui.emulator_pid('emulator-5558', procs))
        self.assertIsNone(adbui.emulator_pid('285d2a7c153f7ece', procs))


class NoGlobalLock(unittest.TestCase):
    def test_scripts_neither_kill_adb_nor_take_the_old_lock(self):
        """`adb kill-server` drops every run's devices; vm.lock (one device machine-wide) is gone"""
        files = subprocess.run(['git', 'ls-files', '*.py', '*.sh', '*.gd', '*.ps1', '*.nim'], cwd=REPO, capture_output=True,
                               text=True).stdout.split()
        me = os.path.relpath(__file__, REPO)
        bad = []
        for f in files:
            if f == me:
                continue
            try:
                text = open(os.path.join(REPO, f), errors='replace').read()
            except OSError:
                continue
            for word in ('kill-server', 'vm.lock'):
                if word in text:
                    bad.append(f'{f}: {word}')
        self.assertEqual(bad, [])


if __name__ == '__main__':
    unittest.main()

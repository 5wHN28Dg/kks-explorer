#!/usr/bin/env python3
"""Start the test devices so that several runs can share this laptop: Android emulators, the Windows VMs, and locks
for the physical phones. How many run at once is decided by go-wide's memjob admission (the owner, 2026-11-30: "do as
per go-wide says fully ... if go-wide allows for only 2 then 2 if it allows for more then more"), not by a fixed lock.

  tools/e2e_devices.py emulator [--memory GiB] [--avd NAME] [-- CMD ...]
      A fresh emulator of its own: a console port no other run holds (5554-5584, a lock per port), `-read-only` (so
      any number of instances of one AVD can run), started through memjob sized for its maximum (8 GiB: it grows
      while tests run and is killed at its cap). CMD runs with ANDROID_SERIAL=emulator-<port>; then the emulator is
      shut down. Without CMD it prints the serial and keeps the emulator up until this process is stopped.
  tools/e2e_devices.py vm NAME [--memory GiB] [-- CMD ...]
      A Windows VM (kks-win10, kks-win11), one run per VM (a lock per VM name), its memory held in memjob's ledger
      (see Vm). CMD runs with KKS_VM=NAME and KKS_VM_IP=<address>; then the VM is shut down.
  tools/e2e_devices.py phone SERIAL [-- CMD ...]
      A physical phone: a lock per phone, nothing else. CMD runs with ANDROID_SERIAL=SERIAL.

adb: every run shares the one adb server on port 5037, and nothing here ever stops it (stopping it would drop
every other run's devices). It is started, if it isn't running, in a systemd scope of its own: never inside an
emulator's memjob (which would then outlive its emulator and keep its memory reserved) and never holding a lock.

Locks are flock(2) on files in KKS_LOCK_DIR (default ~/kks-work/build): emulator-port-<port>.lock, vm-<name>.lock,
device-<serial>.lock. Only this process holds them (Python opens files close-on-exec), so nothing it starts (the
emulator's helpers, an adb server) keeps a lock after the run. MEMJOB_WAIT defaults to 3600 s: a device waits its turn
for memory instead of failing. Exit 75: memjob refused the memory (nothing was started)."""
import argparse, fcntl, os, re, shutil, signal, socket, subprocess, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tests'))
from e2e_server import listening  # noqa: E402

HOME = os.path.expanduser('~')
LOCK_DIR = os.environ.get('KKS_LOCK_DIR', os.path.join(HOME, 'kks-work', 'build'))
LOG_DIR = os.environ.get('KKS_DEVICE_LOGS', os.path.join(HOME, 'kks-work', 'build', 'device-logs'))
MEMJOB = os.environ.get('KKS_MEMJOB', os.path.join(HOME, '.claude', 'skills', 'go-wide', 'scripts', 'memjob'))
ADB = os.environ.get('KKS_ADB', os.path.join(HOME, 'Android', 'Sdk', 'platform-tools', 'adb'))
EMULATOR = os.environ.get('KKS_EMULATOR', os.path.join(HOME, 'Android', 'Sdk', 'emulator', 'emulator'))
VIRSH = os.environ.get('KKS_VIRSH', 'virsh')
# adb finds emulators by themselves only on console ports 5554-5584 (adb port = console + 1)
PORTS = range(int(os.environ.get('KKS_EMULATOR_PORT_MIN', 5554)), int(os.environ.get('KKS_EMULATOR_PORT_MAX', 5584)) + 1, 2)
EMULATOR_FLAGS = ['-no-window', '-no-audio', '-no-snapshot-save', '-no-boot-anim', '-gpu', 'guest']
VM_OVERHEAD = 1.0          # GiB of qemu's own on top of the guest's memory
REFUSED = 75               # memjob's "not enough memory free" (nothing was started)


def say(*a):
    print('e2e_devices:', *a, file=sys.stderr, flush=True)


class Lock:
    """an exclusive flock on LOCK_DIR/<name>.lock, held by this process only (close-on-exec)"""

    def __init__(self, name):
        os.makedirs(LOCK_DIR, exist_ok=True)
        self.path = os.path.join(LOCK_DIR, name + '.lock')
        self.fd = None

    def take(self, wait=True):
        fd = os.open(self.path, os.O_RDWR | os.O_CREAT | os.O_CLOEXEC, 0o644)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | (0 if wait else fcntl.LOCK_NB))
        except BlockingIOError:
            os.close(fd)
            return False
        os.ftruncate(fd, 0)
        os.write(fd, f'{os.getpid()}\n'.encode())
        self.fd = fd
        return True

    def release(self):
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None


def port_free(port):
    """nobody listens on this port, on any address (the emulator binds its console and adb ports on loopback)"""
    for fam, addr in ((socket.AF_INET, '127.0.0.1'), (socket.AF_INET6, '::1')):
        s = socket.socket(fam)
        try:
            s.bind((addr, port))
        except OSError as e:
            if fam == socket.AF_INET6 and e.errno == 99:      # no IPv6 loopback here
                continue
            return False
        finally:
            s.close()
    return True


def take_port(ports=PORTS):
    """-> (port, its Lock): the first console port whose lock is free and whose console and adb ports nobody uses
    (an emulator started without this tool holds its ports but no lock)"""
    for p in ports:
        lock = Lock(f'emulator-port-{p}')
        if not lock.take(wait=False):
            continue
        if port_free(p) and port_free(p + 1):
            return p, lock
        lock.release()
    raise SystemExit(f'e2e_devices: no free emulator port in {ports.start}-{ports.stop - 1}')


def adb_server():
    """start the shared adb server if it isn't running, in a systemd scope of its own; never restart it"""
    if server_up():
        return
    cmd = [ADB, 'start-server']
    if shutil.which('systemd-run') and not os.environ.get('KKS_NO_SCOPE'):
        cmd = ['systemd-run', '--user', '--scope', '--collect', '-q', '--unit', f'adb-server-{os.getpid()}', '--'] + cmd
    subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, check=True)


def server_up():
    s = socket.socket()
    s.settimeout(1)
    try:
        s.connect(('127.0.0.1', int(os.environ.get('ANDROID_ADB_SERVER_PORT', 5037))))
        return True
    except OSError:
        return False
    finally:
        s.close()


def adb(serial, *a, timeout=30):
    try:
        return subprocess.run([ADB, '-s', serial, *a], capture_output=True, text=True, timeout=timeout).stdout.strip()
    except subprocess.TimeoutExpired:
        return ''


def memjob_env():
    """memjob waits up to KKS_DEVICE_MEMJOB_WAIT s (default 3600) for the device's memory: an agent shell's own,
    shorter MEMJOB_WAIT is not used for a device"""
    env = dict(os.environ)
    env['MEMJOB_WAIT'] = os.environ.get('KKS_DEVICE_MEMJOB_WAIT', '3600')
    return env


def group(pgid):
    """the pids whose process group is pgid"""
    out = []
    for d in os.listdir('/proc'):
        if d.isdigit():
            try:
                with open(f'/proc/{d}/stat') as f:
                    if int(f.read().rsplit(')', 1)[1].split()[2]) == pgid:
                        out.append(int(d))
            except (OSError, ValueError, IndexError):
                pass
    return out


def stop_group(proc, grace=30):
    """end a process started with start_new_session and everything left in its group. A group with no process left
    is never signalled: its number could belong to another run's group by then."""
    try:
        proc.wait(timeout=grace)
    except subprocess.TimeoutExpired:
        pass
    for sig in (signal.SIGTERM, signal.SIGKILL):
        if not group(proc.pid):
            break
        try:
            os.killpg(proc.pid, sig)
        except ProcessLookupError:
            break
        end = time.time() + 15
        while time.time() < end and group(proc.pid):
            if proc.poll() is None:
                try:
                    proc.wait(timeout=0.5)
                except subprocess.TimeoutExpired:
                    pass
            else:
                time.sleep(0.5)
    proc.poll()


class Emulator:
    def __init__(self, avd, memory, boot_timeout):
        self.avd, self.memory, self.boot_timeout = avd, memory, boot_timeout
        self.proc = self.lock = self.port = None

    @property
    def serial(self):
        return f'emulator-{self.port}'

    def start(self):
        adb_server()                       # before any lock and outside the emulator's memjob
        self.port, self.lock = take_port()
        os.makedirs(LOG_DIR, exist_ok=True)
        log = open(os.path.join(LOG_DIR, f'{self.serial}.log'), 'w')
        cmd = [MEMJOB, str(self.memory), EMULATOR, '-avd', self.avd, '-port', str(self.port), '-read-only', *EMULATOR_FLAGS]
        say(f'{self.serial}: waiting for {self.memory} GiB from memjob, then booting (log {log.name})')
        # its own session: the run's own signals don't reach it, and stop() can end what it leaves behind
        self.proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                                     env=memjob_env(), start_new_session=True)
        log.close()
        started = None
        while True:
            rc = self.proc.poll()
            if rc is not None:
                self.lock.release()
                if rc == REFUSED:
                    say(f'{self.serial}: memjob refused {self.memory} GiB (see the log)')
                    raise SystemExit(REFUSED)
                raise SystemExit(f'e2e_devices: {self.serial} exited with {rc} before it booted; see {LOG_DIR}/{self.serial}.log')
            if started is None and self.listens():
                started = time.time()            # admitted: our emulator holds its console port
            if started is not None:
                if adb(self.serial, 'shell', 'getprop', 'sys.boot_completed', timeout=10) == '1' and \
                        'package:' in adb(self.serial, 'shell', 'pm', 'path', 'android', timeout=10):
                    say(f'{self.serial}: booted in {time.time() - started:.0f} s')
                    return
                if time.time() - started > self.boot_timeout:
                    self.stop()
                    raise SystemExit(f'e2e_devices: {self.serial} did not boot in {self.boot_timeout} s')
            time.sleep(2)

    def listens(self):
        """our emulator, not another one that took the port while we waited for memory, holds the console port"""
        return any(self.port in listening(p) for p in group(self.proc.pid))

    def watch(self):
        if self.proc.poll() is not None:
            raise SystemExit(f'e2e_devices: {self.serial} exited ({self.proc.returncode}); see {LOG_DIR}/{self.serial}.log')

    def stop(self):
        if self.proc is None:
            return
        if self.proc.poll() is None and self.listens():      # never an emulator someone else has on this port
            adb(self.serial, 'emu', 'kill', timeout=20)
            stop_group(self.proc)
        else:                     # still waiting for memory or not yet up: end it now, before it starts an emulator
            stop_group(self.proc, grace=0)
        self.proc = None
        if self.lock:
            self.lock.release()


class Vm:
    """A libvirt VM (qemu:///system). libvirtd runs its qemu in machine.slice, outside this user's cgroups, so memjob
    can't contain it. Instead a placeholder memjob holds the VM's memory in the ledger (its memory + 1 GiB), so memjob
    admits the VM against what is free, like any other job. The placeholder is an ordinary memjob, as go-wide says for
    anything that may grow (never --long). It holds no memory itself, so the ledger reserves its whole limit for as
    long as the VM runs. Once the guest has written its memory, that memory also counts in MemAvailable: the VM is
    counted up to twice. That errs on the safe side; it means fewer other jobs fit beside a VM. If the placeholder is
    stopped (go-wide's watcher, or anyone), the VM is turned off. The watcher can't see the VM itself."""

    def __init__(self, name, memory, boot_timeout):
        self.name, self.memory, self.boot_timeout = name, memory, boot_timeout
        self.lock = self.holder = None
        self.started = None

    def virsh(self, *a, check=False):
        return subprocess.run([VIRSH, '-c', 'qemu:///system', *a], capture_output=True, text=True, check=check).stdout

    def hold(self, gib):
        """start the placeholder (self.holder) and wait until memjob admits it; False if memjob refused"""
        cmd = [MEMJOB, f'{gib:.1f}', 'sh', '-c', 'echo admitted; exec cat >/dev/null']
        # (kept before the wait: a signal meanwhile must still find it to end it)
        self.holder = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=memjob_env(),
                                       start_new_session=True)
        self.holder.ok = self.holder.stdout.readline().strip() == b'admitted'
        if not self.holder.ok:
            self.holder.wait()
        return self.holder.ok

    def address(self):
        for src in ('lease', 'arp', 'agent'):
            m = re.search(r'ipv4\s+(\d+\.\d+\.\d+\.\d+)', self.virsh('domifaddr', self.name, '--source', src))
            if m:
                return m[1]
        return None

    def start(self):
        """(the lock is released by stop(), after the VM is off: never before, or another run could start it and this
        run's stop() would turn that one off)"""
        self.lock = Lock(f'vm-{self.name}')
        if not self.lock.take(wait=False):
            say(f'{self.name}: another run has it; waiting for its lock')
            self.lock.take()
        state = self.virsh('domstate', self.name).strip()
        if state != 'shut off':
            raise SystemExit(f'e2e_devices: {self.name} is "{state}", not shut off: started outside this tool? Not touching it')
        m = re.search(r'Max memory:\s+(\d+) KiB', self.virsh('dominfo', self.name))
        ram = int(m[1]) * 1024 if m else 8 * 2**30
        gib = self.memory or (ram / 2**30 + VM_OVERHEAD)
        say(f'{self.name}: waiting for {gib:.1f} GiB from memjob')
        if not self.hold(gib):
            say(f'{self.name}: memjob refused {gib:.1f} GiB')
            raise SystemExit(REFUSED)
        r = subprocess.run([VIRSH, '-c', 'qemu:///system', 'start', self.name], capture_output=True, text=True)
        if r.returncode != 0:       # not started by us (maybe by someone else just now): stop() must not touch it
            raise SystemExit(f'e2e_devices: virsh start {self.name} failed: {r.stderr.strip()}')
        self.started = time.time()
        end = self.started + self.boot_timeout
        while time.time() < end:
            self.watch()
            ip = self.address()
            if ip and self.ssh_up(ip):
                say(f'{self.name}: up at {ip} in {time.time() - self.started:.0f} s')
                return ip
            time.sleep(5)
        raise SystemExit(f'e2e_devices: {self.name} did not answer on ssh in {self.boot_timeout} s')

    @staticmethod
    def ssh_up(ip):
        s = socket.socket()
        s.settimeout(3)
        try:
            s.connect((ip, int(os.environ.get('KKS_VM_SSH_PORT', 22))))
            return True
        except OSError:
            return False
        finally:
            s.close()

    def watch(self):
        """the placeholder still holds the memory: if the watcher (or anyone) stopped it, turn the VM off"""
        if self.holder is not None and self.holder.poll() is not None:
            say(f'{self.name}: its memory placeholder was stopped; turning the VM off')
            raise SystemExit(f'e2e_devices: {self.name} stopped: its memory placeholder ended')

    def stop(self):
        if self.started and self.virsh('domstate', self.name).strip() != 'shut off':     # only a VM this run started
            self.virsh('shutdown', self.name)
            end = time.time() + 180
            while time.time() < end and self.virsh('domstate', self.name).strip() != 'shut off':
                time.sleep(3)
            if self.virsh('domstate', self.name).strip() != 'shut off':
                self.virsh('destroy', self.name)
        self.started = None
        if self.holder is not None:
            if not getattr(self.holder, 'ok', False):        # still waiting in memjob's line: it never reads stdin
                try:
                    os.killpg(self.holder.pid, signal.SIGTERM)
                except ProcessLookupError:
                    pass
            self.holder.stdin.close()
            self.holder.wait()
            self.holder = None
        if self.lock:
            self.lock.release()


def interrupted(*_):
    raise KeyboardInterrupt


def shielded(stop):
    """run a device's stop() with Ctrl+C, SIGTERM and SIGHUP ignored: a second signal must not leave the device
    running halfway through its shutdown"""
    for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, signal.SIG_IGN)
    stop()


def run(cmd, env, watch=None):
    """CMD with env; without CMD, wait until stopped. Returns its exit code."""
    if not cmd:
        print(env.get('ANDROID_SERIAL') or env.get('KKS_VM_IP'), flush=True)
        while True:
            if watch:
                watch()
            time.sleep(5)
    p = subprocess.Popen(cmd, env=env)
    try:
        while p.poll() is None:
            if watch:
                watch()
            time.sleep(2)
        return p.returncode
    except BaseException:
        p.terminate()
        try:
            p.wait(timeout=20)
        except subprocess.TimeoutExpired:
            p.kill()
        raise


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    cmd = []
    if '--' in argv:
        i = argv.index('--')
        argv, cmd = argv[:i], argv[i + 1:]
    ap = argparse.ArgumentParser(prog='e2e_devices.py', description=__doc__.split('\n\n')[0])
    sub = ap.add_subparsers(dest='kind', required=True)
    e = sub.add_parser('emulator')
    e.add_argument('--avd', default='Pixel_9_Pro_XL')
    e.add_argument('--memory', type=float, default=8)
    e.add_argument('--boot-timeout', type=int, default=600)
    v = sub.add_parser('vm')
    v.add_argument('name')
    v.add_argument('--memory', type=float, default=None, help="GiB to hold (default: the VM's memory + 1)")
    v.add_argument('--boot-timeout', type=int, default=900)
    ph = sub.add_parser('phone')
    ph.add_argument('serial')
    a = ap.parse_args(argv)
    env = dict(os.environ)
    # SIGTERM/SIGHUP end a run like Ctrl+C, from the start: also while it waits for memory or boots, so the device it
    # started is shut down (only SIGKILL leaves one behind)
    signal.signal(signal.SIGTERM, interrupted)
    signal.signal(signal.SIGHUP, interrupted)
    if a.kind == 'emulator':
        dev = Emulator(a.avd, a.memory, a.boot_timeout)
        try:
            dev.start()
            env['ANDROID_SERIAL'] = dev.serial
            env['KKS_EMULATOR_PORT'] = str(dev.port)
            return run(cmd, env, watch=dev.watch)
        except KeyboardInterrupt:
            return 130
        finally:
            shielded(dev.stop)
    if a.kind == 'vm':
        dev = Vm(a.name, a.memory, a.boot_timeout)
        try:
            ip = dev.start()
            env['KKS_VM'], env['KKS_VM_IP'] = a.name, ip
            return run(cmd, env, watch=dev.watch)
        except KeyboardInterrupt:
            return 130
        finally:
            shielded(dev.stop)
    adb_server()                           # before the lock: an adb server started under it would keep it
    lock = Lock(f'device-{a.serial}')
    if not lock.take(wait=False):
        say(f'{a.serial}: another run has it; waiting for its lock')
        lock.take()
    try:
        env['ANDROID_SERIAL'] = a.serial
        return run(cmd, env)
    except KeyboardInterrupt:
        return 130
    finally:
        lock.release()


if __name__ == '__main__':
    sys.exit(main())

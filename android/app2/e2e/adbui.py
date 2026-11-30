"""Driving the Android app the way TalkBack sees it: through the accessibility tree (uiautomator dump), with adb."""
import re, subprocess, time, xml.etree.ElementTree as ET
import os
ADB = [os.path.expanduser('~/Android/Sdk/platform-tools/adb')]


def serial():
    """the device under test: ANDROID_SERIAL, always set, and an emulator. Several emulators (and the phones) can be
    attached at once (tools/e2e_devices.py), so a run never guesses one. The tests uninstall the app and clear its data:
    a physical phone only when KKS_REAL_PHONE names that same serial (never the user's own phone: it holds their real
    account)."""
    s = os.environ.get('ANDROID_SERIAL', '')
    if not s:
        raise SystemExit('set ANDROID_SERIAL (emulator-<port>, from tools/e2e_devices.py emulator): never a default device')
    if not re.fullmatch(r'emulator-\d+', s) and os.environ.get('KKS_REAL_PHONE') != s:
        raise SystemExit(f'ANDROID_SERIAL={s} is not an emulator: these tests wipe the app (KKS_REAL_PHONE={s} to mean it)')
    return s


def emulator_pid(dev, procs):
    """the qemu process of the emulator emulator-<port> among procs ((pid, command line) pairs): the one started with
    that -port, or for emulator-5554 one started without -port (the default port); None if there is none"""
    m = re.fullmatch(r'emulator-(\d+)', dev or '')
    if not m:
        return None
    for pid, cmd in procs:
        if not re.search(r'/qemu-system-[^ ]* -avd ', cmd):
            continue
        port = re.search(r' -ports? (\d+)', cmd)
        if (port[1] if port else '5554') == m[1]:
            return pid
    return None


def sh(*a):
    return subprocess.run(ADB + ['shell', *a], capture_output=True, text=True).stdout


def adb(*a):
    return subprocess.run(ADB + list(a), capture_output=True, text=True).stdout


recent = []       # the last screens read, oldest first: what led up to a failure


def nodes():
    for _ in range(5):
        sh('uiautomator', 'dump', '/sdcard/kks-ui.xml')
        x = subprocess.run(ADB + ['exec-out', 'cat', '/sdcard/kks-ui.xml'], capture_output=True, text=True).stdout
        if '<' in x:
            ns = list(ET.fromstring(x[x.index('<'):]).iter('node'))
            recent.append((time.strftime('%H:%M:%S'), ns))
            del recent[:-40]
            return ns
        time.sleep(0.5)
    return []


def label(n):
    return n.get('text') or n.get('content-desc') or ''


def system_ui_wait(ns):
    """taps Wait on "System UI isn't responding" (not the app's own: that must fail); True if it was there"""
    if not any("System UI isn't responding" in label(n) for n in ns):
        return False
    for n in ns:
        if label(n) == 'Wait':
            x, y = center(n)
            sh('input', 'tap', str(x), str(y))
    return True


def find(text, timeout=15, exact=False):
    end = time.time() + timeout
    waits = 0
    while True:
        ns = nodes()
        for n in ns:
            v = label(n)
            if (v == text) if exact else (text in v):
                return n
        # a slow emulator (CI's software GPU) shows "System UI isn't responding" over everything: wait it out
        if waits < 12 and system_ui_wait(ns):
            waits += 1
            end = max(end, time.time() + 5)
            time.sleep(1)
            continue
        if time.time() > end:
            raise AssertionError(f'not on screen: {text!r}' + failed(text, ns))
        time.sleep(0.7)


on_fail = None      # a test file may set it: called with (text, nodes) when find gives up, before the test cleans up


def failed(text, ns):
    """what a failed find adds to its message: the texts that were on screen instead (#150: "not on screen" alone
    could not tell a slow emulator from a screen showing something else)"""
    if on_fail:
        try:
            on_fail(text, ns)
        except Exception as e:      # the report must not hide the failure
            print(f'on_fail: {e!r}')
    seen = [label(n) for n in ns if label(n)]
    return '; on screen: ' + ' | '.join(v if len(v) <= 80 else v[:77] + '...' for v in seen)[:3000]


def present(text, exact=False):
    return any(((label(n) == text) if exact else (text in label(n))) for n in nodes())


def fresh_app(pkg, activity='kks.explorer.MainActivity', timeout=15):
    """clear the app's data and start it, then wait until its window is on screen. `pm clear` returns before Android
    has finished with the cleared package: an app started at once had its new task removed and its process killed
    26 ms later ("remove task", "start not valid"), and the next test found the home screen (run 37903391890). So
    the app is started again until its own window shows. Its task is cleared with it: a test can end with another
    app's screen on top of ours (the system's photo picker, the camera), and now and then that screen was still
    there after pm clear, with every start only bringing it to the front again (#150)."""
    sh('pm', 'clear', pkg)
    waits, ns = 0, []
    for _ in range(4):
        sh('am', 'start', '--activity-clear-task', '-n', f'{pkg}/{activity}')
        end, seen = time.time() + timeout, 0
        while time.time() < end:
            ns = nodes()
            if waits < 12 and system_ui_wait(ns):
                waits += 1
                end = max(end, time.time() + 5)
            # in two dumps in a row (each takes about a second): not a window that is being taken away
            seen = seen + 1 if any(n.get('package') == pkg for n in ns) else 0
            if seen >= 2:
                return
            time.sleep(0.5)
    raise AssertionError(f'{pkg} did not come up after pm clear' + failed(pkg, ns))


def center(n):
    a, b, c, d = map(int, re.findall(r'\d+', n.get('bounds')))
    return (a + c) // 2, (b + d) // 2


def tap(text, **kw):
    x, y = center(find(text, **kw))
    sh('input', 'tap', str(x), str(y))


retries = 0       # how often type_into had to empty a field again


def type_into(field, value, clear=False):
    """ASCII only: `adb shell input text` can't type other scripts. clear: empty the field first (Ctrl+A, Delete),
    else the text goes in where the cursor lands. The field is then read back, and emptied again if it still holds
    something: the first key after the tap that opens the keyboard went nowhere in 2 of 16 tries (the keyboard was
    up; the Delete half a second later arrived), and the new text landed in the middle of the old
    ("gate valve, motor-operacheck valveed", #150)."""
    global retries
    tap(field, exact=True)
    time.sleep(0.3)
    if clear:
        for attempt in range(3):
            sh('input', 'keycombination', '113', '29')   # Ctrl+A
            sh('input', 'keyevent', '67')                # Delete
            ns = nodes()
            if any(n.get('focused') == 'true' and n.get('class', '').endswith('EditText') and not n.get('text') for n in ns):
                break
            retries += 1
        else:
            raise AssertionError(f'the field {field!r} was not emptied' + failed(field, ns))
    sh('input', 'text', value.replace(' ', '%s'))
    hide_keyboard()


def keyboard_shown():
    return 'mInputShown=true' in sh('dumpsys', 'input_method')


def hide_keyboard():
    """Escape hides the keyboard on the emulator, not on the Honor 600 (MagicOS); Back does, but only send Back while
    the keyboard is up, or it navigates"""
    sh('input', 'keyevent', '111')
    time.sleep(0.3)
    for _ in range(3):
        if not keyboard_shown():
            return
        sh('input', 'keyevent', '4')
        time.sleep(0.4)


def scroll_to(text, exact=False, tries=8, up=False):
    """swipe the lower half up, slowly, until text is on screen. The speed matters: at 0.3 of the screen in 0.3 s
    (before #150) the content was flung on by a third of a screen and more after the finger left, and a line just
    below a short panel's edge went past its top in one step, depending on how much content lay below it
    (test_description_and_credit after tests that had filled in the code's fields). In 1.5 s the fling is a few dozen
    pixels, so a step stays well under the height of the tag panel, the shortest area the tests scroll. up=True swipes
    the other way, for a line above what is in view."""
    size = re.findall(r'(\d+)x(\d+)', sh('wm', 'size'))[-1]
    w, h = int(size[0]), int(size[1])
    for _ in range(tries):
        if present(text, exact):
            return
        a, b = (0.6, 0.85) if up else (0.8, 0.5)   # up: below the tag panel's pinned heading
        sh('input', 'swipe', str(w // 2), str(int(h * a)), str(w // 2), str(int(h * b)), '1500')
        time.sleep(0.5)
    find(text, timeout=2, exact=exact)


def debuggable(pkg):
    """True if the installed package is debuggable (adb run-as works): the debug build is, the rehearsal and the
    release are not. The package flag and run-as must agree, so a changed dumpsys format can't turn a debug build's
    run-as checks into skips."""
    flags = re.search(r'pkgFlags=\[([^\]]*)\]', sh('dumpsys', 'package', pkg))
    assert flags, f'{pkg} is not installed'
    flag = 'DEBUGGABLE' in flags[1].split()
    runas = subprocess.run(ADB + ['shell', 'run-as', pkg, 'true'], capture_output=True).returncode == 0
    assert flag == runas, f'{pkg}: dumpsys says debuggable={flag}, but run-as {"works" if runas else "fails"}'
    return flag

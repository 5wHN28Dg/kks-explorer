"""The offline state and the changes waiting to be sent (#372) say the same on every client: the desktop apps'
apps/common/syncwords.nim and Android's ui/Status.kt hold the same sentences and the same five minutes."""
import os, re, unittest

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))


def read(*p):
    with open(os.path.join(REPO, *p), encoding='utf-8') as f:
        return f.read()


class SyncWords(unittest.TestCase):
    def test_same_words(self):
        nim = read('apps', 'common', 'syncwords.nim')
        kt = read('android', 'app2', 'src', 'main', 'kotlin', 'kks', 'explorer', 'ui', 'Status.kt')
        for s in ('"1 change waiting to be sent"', ' changes waiting to be sent"', '"Offline"',
                  '"Changes are kept on this device and sent when it reaches another device of the plant."'):
            self.assertIn(s, nim, s)
            self.assertIn(s, kt, s)
        self.assertEqual(re.search(r'OfflineAfter\* = (\d+)', nim).group(1), re.search(r'OFFLINE_AFTER = (\d+)L', kt).group(1))
        # the state words (#487): the desktops say them as Android does
        for s in ('"Online"', '"Looking for the plant\'s devices…"'):
            self.assertIn(s, nim, s)
            self.assertIn(s, kt, s)

    def test_web_words(self):
        # #487: the web's status line says the apps' sentences, behind the same switch name
        js, nim = read('common.js'), read('apps', 'common', 'syncwords.nim')
        word = lambda name: re.search(name + r'\* = "([^"]*)"', nim).group(1)
        one = re.search(r'n == 1: "([^"]*)"', nim).group(1)
        many = re.search(r'grouped\(n\) & "([^"]*)"', nim).group(1)
        for s in (f"'{one}'", f"{many}`", f"online: '{word('OnlineWord')}'", f"offline: '{word('OfflineWord')}'"):
            self.assertIn(s, js, s)
        self.assertIn("'offline-state'", re.search(r'K\.UX_KNOWN = \[([^\]]*)\]', js).group(1))

    def test_switch_name(self):
        # the same switch name on every client (the owner turns it on in one place per client at release)
        for path in (('apps', 'gnome', 'kks_explorer.nim'), ('apps', 'windows', 'kks_explorer.nim'),
                     ('android', 'app2', 'src', 'main', 'kotlin', 'kks', 'explorer', 'ui', 'Root.kt')):
            self.assertIn('"offline-state"', read(*path), path)


    def test_switched_on(self):
        # the release turns offline-state on in every client's list at once (#488: after the server runs #484)
        nim = read('apps', 'common', 'syncwords.nim')
        kt = read('android', 'app2', 'src', 'main', 'kotlin', 'kks', 'explorer', 'ui', 'Status.kt')
        js = read('common.js')
        self.assertIn('"offline-state"', re.search(r'UxOn\*: seq\[string\] = @\[([^\]]*)\]', nim).group(1))
        self.assertIn('"offline-state"', re.search(r'val ON: List<String> = listOf\(([^)]*)\)', kt).group(1))
        self.assertIn("'offline-state'", re.search(r'K\.UX_ON = \[([^\]]*)\]', js).group(1))


if __name__ == '__main__':
    unittest.main()

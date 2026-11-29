"""KKS codes whose unit is a letter and a digit ("J0", printed plant-wide on the drawings; the owner chose to accept them,
2026-11-29) in index.html and the course's KKS decoder, in all three engines, against the Nim server with a small
synthetic plant published through `kks-server publish-data` (no importer needed; every code here is invented):
- the panel decodes the code: the unit J0 with its name from data/kks.json;
- search finds it with and without the unit, and a code only in the location list when typed with a J0 unit; "Equipment by system" lists it under its own block J0;
- the missed-tag form sends a J0 code (with a suffix), the review form confirms one, and both still refuse other shapes;
- the course's decoder (course.js) reads one.
  /path/to/venv-with-playwright/bin/python platform/linux/e2e/test_web_letter_unit.py [unittest arguments]
$KKS_SERVER names the build (default /tmp/kkslinux/kks_server); screenshots go to $KKS_SHOTS (default /tmp/kks-web-shots)."""
import json, os, shutil, subprocess, sys, tempfile, unittest
from playwright.sync_api import sync_playwright

sys.path.insert(0, os.path.dirname(__file__))
from test_web_v2 import CSP_WATCH
from test_web_systems import Client, png, tag, REPO, SERVER, SHOTS

sys.path.append(os.path.join(REPO, 'tests'))
from e2e_server import start_server  # noqa: E402  (the ports and the server start of every e2e suite, #155)

SHEETS = [{'id': 'a', 'name': 'Sheet A', 'w': 1000, 'h': 600, 'file': 'data/sheets/a.png', 'notes': []}]
TAGS = [tag('a:1', 'a', 'J0XYZ90AA901', 50), tag('a:2', 'a', '11LAB70AA500', 150),
        tag('a:3', 'a', None, 250, status='review') | {'read': ['J0XYZ90', 'AA9O3'], 'conf': 0.2, 'kind': 'other'},
        tag('a:4', 'a', None, 350, status='review') | {'read': ['', ''], 'conf': 0.1, 'kind': 'other'}]
LOCATIONS = {'source': 'test list', 'entries': [{'kks': 'XYZ91AA999', 'level': '14.50m', 'cabinet': 'C1',
                                                 'desc': 'not on a drawing', 'page': 1}]}
PW = 'a long password'


class WebLetterUnit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.mkdtemp(prefix='kks-web-unit-')
        cfg = {'address': '127.0.0.1', 'sync_port': 0, 'plant_name': 'Test plant', 'web_dir': REPO,
               'data_dir': os.path.join(REPO, 'data'), 'store': os.path.join(cls.dir, 'server.db'),
               'storage_key_file': os.path.join(cls.dir, 'storage.key'), 'plant_dir': os.path.join(cls.dir, 'plant-data'),
               'backup_dir': os.path.join(cls.dir, 'backups')}
        cls.cfg = os.path.join(cls.dir, 'config.json')
        cls.server, setup = start_server(SERVER, cls.dir, cfg)
        cls.base = 'http://127.0.0.1:%d' % cfg['port']
        cls.boss = Client(cls.base)
        assert cls.boss.req('POST', '/api/setup', {'token': setup, 'username': 'boss', 'password': PW,
                                                   'full_name': 'The Manager', 'position': 'Plant manager'}).get('ok')
        d = os.path.join(cls.dir, 'fixture')
        os.makedirs(os.path.join(d, 'sheets'))
        for name, obj in (('sheets.json', SHEETS), ('tags.json', TAGS), ('locations.json', LOCATIONS)):
            with open(os.path.join(d, name), 'w') as f: json.dump(obj, f)
        with open(os.path.join(d, 'sheets', 'a.png'), 'wb') as f: f.write(png(100, 60))
        r = subprocess.run([SERVER, 'publish-data', d, '--config', cls.cfg], cwd=cls.dir, capture_output=True, text=True, timeout=60)
        assert r.returncode == 0, r.stdout + r.stderr
        with open(os.path.join(REPO, 'data', 'kks.json'), encoding='utf-8') as f: cls.kks = json.load(f)
        os.makedirs(SHOTS, exist_ok=True)

    @classmethod
    def tearDownClass(cls):
        cls.server.terminate()
        cls.server.wait(5)
        shutil.rmtree(cls.dir, ignore_errors=True)

    def state(self):
        return self.boss.req('GET', '/api/state')

    def run_engine(self, name, n):
        with sync_playwright() as p:
            browser = getattr(p, name).launch()
            ctx = browser.new_context(viewport={'width': 1200, 'height': 800}, service_workers='block')
            ctx.add_init_script(CSP_WATCH)
            r = ctx.request.post(self.base + '/api/login', data={'username': 'boss', 'password': PW}, headers={'Origin': self.base})
            self.assertTrue(r.ok, r.text())
            page = ctx.new_page()
            errors = []
            page.on('pageerror', lambda e: errors.append(str(e)))
            page.goto(self.base + '/')
            page.wait_for_function("() => typeof TAGS !== 'undefined' && TAGS.length >= 4 && typeof cur !== 'undefined' && cur", timeout=30000)

            # search, with and without the unit, opens the panel; the panel decodes the unit J0 with its name
            for q in ('J0XYZ90AA901', 'xyz90aa901', 'j0 xyz'):
                page.fill('#q', q)
                page.wait_for_function("() => $('#results').style.display === 'block' && /J0XYZ90AA901/.test($('#results').textContent)",
                                       timeout=10000)
            # a code only in the location list (no unit there) is found when typed with a letter unit too
            page.fill('#q', 'J0XYZ91AA999')
            page.wait_for_function("() => [...$('#results').querySelectorAll('.res .k')].some(k => /XYZ91AA999/.test(k.textContent) && /location list only/.test(k.textContent))",
                                   timeout=10000)
            page.fill('#q', '')
            page.evaluate("select(TAGS.find(t => t.id === 'a:1'))")
            page.wait_for_selector('#panelBody .phead .kks')
            self.assertIn('J0XYZ90AA901', page.text_content('#panelBody .phead .kks'))
            dl = ' '.join(page.locator('#panelBody dl').first.inner_text().split())
            self.assertIn('Plant unit J0 ' + self.kks['blocks']['J0'], dl)
            self.assertIn('Number 901', dl)
            page.screenshot(path=os.path.join(SHOTS, 'letter-unit-panel-' + name + '.png'))

            # Equipment by system: a block of its own
            page.get_by_role('button', name='Systems').click()
            page.wait_for_selector('#sysBody > details')
            blocks = page.evaluate("[...document.querySelectorAll('#sysBody > details > summary')].map(s => s.textContent.replace(/\\s+/g, ' ').trim())")
            self.assertTrue(any(b.startswith('J0 · ' + self.kks['blocks']['J0']) for b in blocks), blocks)
            self.assertFalse(any('J0XYZ90AA901' in b for b in blocks if b.startswith('Other')), blocks)
            page.click('#sysDrawer [data-close]')

            # the missed-tag form: other shapes are refused, a J0 code with a suffix is sent
            mine = 'J0XYZ90AA%03dR' % (910 + n)
            page.evaluate('markForm([600, 100, 660, 130])')
            sent = []      # (the page's own refusal: nothing goes to the server, whose message would match too)
            page.on('request', lambda r: sent.append(r.url) if r.method == 'POST' and '/api/submit' in r.url else None)
            for bad in ('JJXYZ90AA905', '0JXYZ90AA905', 'J0XYZ90AA9O5'):
                page.fill('#mkK', bad)
                page.get_by_role('button', name='Send').click()
                page.wait_for_function("() => /not a valid KKS .*as in J0\\); leave it empty if unsure/.test(document.body.textContent)", timeout=5000)
                page.evaluate("document.querySelectorAll('.toast').forEach(t => t.remove())")
            self.assertEqual(sent, [], 'a code that is not a KKS was sent')
            self.assertFalse(any(t.get('kks') == mine[:12] for t in self.state()['added_tags']))
            page.fill('#mkK', mine.lower()[:2] + ' ' + mine[2:])
            page.get_by_role('button', name='Send').click()
            page.wait_for_function("k => (STATE.added_tags || []).some(t => t.kks === k)", arg=mine[:12], timeout=15000)
            added = [t for t in self.state()['added_tags'] if t.get('kks') == mine[:12]]
            self.assertEqual(len(added), 1)
            self.assertEqual(added[0]['suffix'], 'R')

            # the review form confirms a J0 code (a fresh review tag per engine: chromium a:3, the others a:4 again)
            rid = 'a:3' if n == 1 else 'a:4'
            code = 'J0XYZ90AA%03d' % (920 + n)
            page.evaluate("id => select(TAGS.find(t => t.id === id))", rid)
            page.wait_for_selector('#rvK')
            page.fill('#rvK', 'X')
            page.locator('#panelBody').get_by_role('button', name='Confirm').click()
            page.wait_for_function("() => /not a valid KKS/.test(document.body.textContent)", timeout=5000)
            page.fill('#rvK', code + 'K')
            page.locator('#panelBody').get_by_role('button', name='Confirm').click()
            page.wait_for_function("([id, k]) => STATE.reviews[id] && STATE.reviews[id].kks === k", arg=[rid, code], timeout=15000)
            rv = self.state()['reviews'][rid]
            self.assertEqual((rv['kks'], rv['suffix'], rv['status']), (code, 'K', 'confirmed'))

            # the course's decoder reads a J0 code (the unit row names it) and still says when it can't read one
            page.goto(self.base + '/course.html?c=ppt#kks')
            page.wait_for_selector('#kksin')
            page.fill('#kksin', 'J0 XYZ 90 AA 901')
            page.wait_for_function("() => document.querySelector('#kksin').parentElement.querySelector('table')", timeout=10000)
            rows = page.evaluate("[...document.querySelector('#kksin').parentElement.querySelectorAll('tbody tr')]"
                                 ".map(r => [...r.cells].map(c => c.textContent.trim()))")
            self.assertEqual(rows[0], ['J0', 'Unit', self.kks['blocks']['J0']], rows)
            self.assertEqual([r[0] for r in rows], ['J0', 'XYZ', '90', 'AA', '901'])
            page.fill('#kksin', 'JJ XYZ 90 AA 901')
            page.wait_for_function("() => /Can't read that code/.test(document.querySelector('#kksin').parentElement.textContent)", timeout=10000)
            self.assertIn('a letter and a digit', page.locator('#kksin').locator('..').text_content())
            browser.close()
            self.assertEqual(errors, [], name)

    def test_chromium(self): self.run_engine('chromium', 1)
    def test_firefox(self): self.run_engine('firefox', 2)
    def test_webkit(self): self.run_engine('webkit', 3)


if __name__ == '__main__':
    unittest.main()

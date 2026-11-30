"""index.html's Sheets drawer (the 'sheet-search' switch until the owner's check) in all three engines, against the Nim
server with a large invented plant of 1,370 sheets (Latin, accented and Arabic names, one
very long) published through `kks-server publish-data`:
  - switched off (the default), the sheet <select> is main's and there is no drawer;
  - switched on, a button names the sheet shown and opens the drawer: the field "Filter sheets" has the focus, the count
    is a polite status ("1370 sheets"; "12 of 1370 sheets" while filtering), each row is "Open <name>, …" and the sheet
    shown is marked;
  - the filter: every word in the name or id, any case, accents and Arabic letter forms alike; a three-letter system
    code finds the sheets with its tags after the name matches, each saying so; nothing found says what to try;
  - the keyboard alone: Enter opens the first sheet listed, Escape clears the field, then closes the drawer with the
    focus back on the button; a row opens its sheet;
  - at a phone's width with the phone header on: the button, the field and the rows are 48 px tall, nothing wider than
    the window;
  - each keystroke's filter and list over the 1,370 sheets stays under 100 ms (timed in the page).
  /path/to/venv-with-playwright/bin/python platform/linux/e2e/test_web_sheets.py [unittest arguments]
$KKS_SERVER names the build (default /tmp/kkslinux/kks_server); screenshots go to $KKS_SHOTS (default /tmp/kks-web-shots)."""
import json, os, shutil, subprocess, sys, tempfile, time, unittest
from playwright.sync_api import sync_playwright

sys.path.insert(0, os.path.dirname(__file__))
from test_web_v2 import CSP_WATCH
from test_web_systems import png, tag, Client, SERVER, SHOTS, REPO

sys.path.append(os.path.join(REPO, 'tests'))
from e2e_server import start_server  # noqa: E402

N = 1370
ARABIC = ['مضخات المياه', 'صِمَامُ الأمان والتغذية', 'خزان المياة الرئيسى', 'إمدادات آمنة']
LATIN = ['Feed water pumps', 'Circulating water', 'Réchauffeur haute pression', 'Gland steam', 'Lube oil']
LONG = 'Feedwater and condensate, train north, pumps 1 to 4, discharge to 14.5 m, with the recirculation lines (sheet 3 of 7)'


def sheet_name(i):
    if i == 7: return LONG
    if i % 3 == 1: return '%s %d' % (ARABIC[i % len(ARABIC)], i)
    return '%s (%d)' % (LATIN[i % len(LATIN)], i)


SHEETS = [{'id': 'p%04d' % i, 'name': sheet_name(i), 'w': 1000, 'h': 600, 'file': 'data/sheets/p%04d.png' % i, 'notes': []}
          for i in range(N)]
# tags of an invented system (QXB) on three sheets whose names don't say it, and a sheet named after a lab
SHEETS[11]['name'] = 'Laboratory samples (11)'
TAGS = [tag('t1', 'p0003', '12QXB51AA301', 100), tag('t2', 'p0003', '12QXB51AA302', 200), tag('t3', 'p0500', '12QXB10CP101', 100),
        tag('t4', 'p1369', '12QXB10AA101', 100), tag('t5', 'p0011', '12PXA10AA101', 100), tag('t6', 'p0000', '12LAB10AA101', 100)]
STATE_READY = "() => typeof TAGS !== 'undefined' && TAGS.length === 6 && typeof cur !== 'undefined' && cur"
EMPTY = 'No sheet matches “%s”. Try part of the name, or a system code like LAB.'


class WebSheets(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.mkdtemp(prefix='kks-web-sheets-')
        cfg = {'address': '127.0.0.1', 'sync_port': 0, 'plant_name': 'Test plant', 'web_dir': REPO,
               'data_dir': os.path.join(REPO, 'data'), 'store': os.path.join(cls.dir, 'server.db'),
               'storage_key_file': os.path.join(cls.dir, 'storage.key'), 'plant_dir': os.path.join(cls.dir, 'plant-data'),
               'backup_dir': os.path.join(cls.dir, 'backups')}
        cls.cfg = os.path.join(cls.dir, 'config.json')
        cls.server, setup = start_server(SERVER, cls.dir, cfg)
        cls.base = 'http://127.0.0.1:%d' % cfg['port']
        boss = Client(cls.base)
        assert boss.req('POST', '/api/setup', {'token': setup, 'username': 'boss', 'password': 'a long password',
                                               'full_name': 'The Manager', 'position': 'Plant manager'}).get('ok')
        d = os.path.join(cls.dir, 'fixture')
        os.makedirs(os.path.join(d, 'sheets'))
        for name, obj in (('sheets.json', SHEETS), ('tags.json', TAGS)):
            with open(os.path.join(d, name), 'w', encoding='utf-8') as f: json.dump(obj, f, ensure_ascii=False)
        pic = png(100, 60)
        for s in SHEETS:
            with open(os.path.join(d, 'sheets', s['id'] + '.png'), 'wb') as f: f.write(pic)
        r = subprocess.run([SERVER, 'publish-data', d, '--config', cls.cfg], cwd=cls.dir, capture_output=True, text=True, timeout=120)
        assert r.returncode == 0, r.stdout + r.stderr
        os.makedirs(SHOTS, exist_ok=True)

    @classmethod
    def tearDownClass(cls):
        cls.server.terminate()
        cls.server.wait(5)
        shutil.rmtree(cls.dir, ignore_errors=True)

    def page(self, browser, switch, w=1200, h=800, scale=1, scheme='light'):
        ctx = browser.new_context(viewport={'width': w, 'height': h}, device_scale_factor=scale, color_scheme=scheme)
        ctx.add_init_script(CSP_WATCH)
        r = ctx.request.post(self.base + '/api/login', data={'username': 'boss', 'password': 'a long password'},
                             headers={'Origin': self.base})
        self.assertTrue(r.ok, r.text())
        page = ctx.new_page()
        errors = []
        page.on('pageerror', lambda e: errors.append(str(e)))
        page.goto(self.base + ('/?ux=' + switch if switch else '/?ux='))
        page.wait_for_function(STATE_READY, timeout=60000)
        return ctx, page, errors

    def rows(self, page):
        return page.evaluate("[...document.querySelectorAll('#sheetsBody .sheetrow')].map(b => [b.dataset.sheet, b.getAttribute('aria-label')])")

    def filter(self, page, q):
        page.fill('#sheetsQ', q)
        page.wait_for_function("q => document.getElementById('sheetsCount').dataset.q === q.trim()", arg=q, timeout=5000)

    def run_engine(self, name):
        with sync_playwright() as p:
            browser = getattr(p, name).launch()
            # switched off: main's select, no drawer
            ctx, page, errors = self.page(browser, '')
            self.assertTrue(page.is_visible('#sheetSel'))
            self.assertEqual(page.locator('#sheetsBtn').count(), 0)
            self.assertFalse(page.is_visible('#sheetsDrawer'))
            self.assertEqual(page.locator('#sheetSel option').count(), N)
            ctx.close()

            ctx, page, errors = self.page(browser, 'sheet-search')
            self.assertFalse(page.is_visible('#sheetSel'))
            btn = page.get_by_role('button', name='Sheet: ' + SHEETS[0]['name'])
            self.assertEqual(btn.get_attribute('aria-expanded'), 'false')
            btn.click()
            self.assertEqual(btn.get_attribute('aria-expanded'), 'true')
            self.assertTrue(page.is_visible('#sheetsDrawer'))
            self.assertEqual(page.evaluate("document.activeElement.id"), 'sheetsQ')
            field = page.get_by_role('searchbox', name='Filter sheets')
            self.assertEqual(field.count(), 1)
            self.assertEqual(page.get_attribute('#sheetsCount', 'role'), 'status')
            self.assertEqual(page.text_content('#sheetsCount'), '%d sheets' % N)
            rows = self.rows(page)
            self.assertEqual([r[0] for r in rows], [s['id'] for s in SHEETS])
            self.assertEqual(rows[0][1], 'Open %s, Shown now · 1 tag' % SHEETS[0]['name'])
            self.assertEqual(page.get_attribute('.sheetrow[data-sheet="p0000"]', 'aria-current'), 'true')
            page.screenshot(path=os.path.join(SHOTS, 'sheets-%s-desktop.png' % name))

            # every word, any case, in the plant's order
            self.filter(page, 'PUMPS 1')
            want = [s['id'] for s in SHEETS if all(w in s['name'].lower() + '\n' + s['id'] for w in ('pumps', '1'))]
            self.assertEqual([r[0] for r in self.rows(page)], want)
            self.assertEqual(page.text_content('#sheetsCount'), '%d of %d sheets' % (len(want), N))
            # accents and Arabic forms
            self.filter(page, 'rechauffeur')
            self.assertEqual(len(self.rows(page)), len([s for s in SHEETS if 'Réchauffeur' in s['name']]))
            self.filter(page, 'الامان')
            got = [r[0] for r in self.rows(page)]
            self.assertEqual(got, [s['id'] for s in SHEETS if 'الأمان' in s['name']])
            self.filter(page, 'المياه')     # ة in one name, ه in the other: both
            self.assertEqual(len(self.rows(page)), len([s for s in SHEETS if 'المياه' in s['name'] or 'المياة' in s['name']]))
            page.screenshot(path=os.path.join(SHOTS, 'sheets-%s-arabic.png' % name))
            # a system code: name matches first, then the sheets with its tags, each saying so
            self.filter(page, 'qxb')
            rows = self.rows(page)
            self.assertEqual([r[0] for r in rows], ['p0003', 'p0500', 'p1369'])
            self.assertTrue(all('has QXB tags' in r[1] for r in rows), rows)
            self.filter(page, 'lab')
            self.assertEqual([r[0] for r in self.rows(page)], ['p0011', 'p0000'])
            # nothing found
            self.filter(page, 'xyz')
            self.assertEqual(self.rows(page), [])
            self.assertEqual(page.text_content('#sheetsBody').strip(), EMPTY % 'xyz')
            self.assertEqual(page.text_content('#sheetsCount'), '0 of %d sheets' % N)
            page.screenshot(path=os.path.join(SHOTS, 'sheets-%s-empty.png' % name))
            # Escape clears, then closes with the focus back on the button
            page.keyboard.press('Escape')
            self.assertEqual(page.input_value('#sheetsQ'), '')
            self.assertTrue(page.is_visible('#sheetsDrawer'))
            self.assertEqual(page.text_content('#sheetsCount'), '%d sheets' % N)
            page.keyboard.press('Escape')
            self.assertFalse(page.is_visible('#sheetsDrawer'))
            self.assertEqual(page.evaluate("document.activeElement.id"), 'sheetsBtn')
            self.assertEqual(btn.get_attribute('aria-expanded'), 'false')
            # Enter opens the first sheet listed
            page.keyboard.press('Enter')
            self.assertEqual(page.evaluate("document.activeElement.id"), 'sheetsQ')
            page.keyboard.press('Enter')        # in the empty field: nothing opens, the drawer stays
            self.assertTrue(page.is_visible('#sheetsDrawer'))
            self.assertEqual(page.evaluate("cur.id"), 'p0000')
            page.keyboard.type('gland 1368')
            page.keyboard.press('Enter')
            page.wait_for_function("() => cur && cur.id === 'p1368'", timeout=5000)
            self.assertFalse(page.is_visible('#sheetsDrawer'))
            self.assertEqual(page.evaluate("document.activeElement.id"), 'sheetsBtn')
            self.assertEqual(page.get_by_role('button', name='Sheet: ' + SHEETS[1368]['name']).count(), 1)
            # a row opens its sheet; the query stays for the next look, the sheet shown is marked
            page.click('#sheetsBtn')
            self.assertEqual(page.input_value('#sheetsQ'), 'gland 1368')
            self.assertEqual(page.get_attribute('.sheetrow[data-sheet="p1368"]', 'aria-current'), 'true')
            self.filter(page, 'qxb')
            page.click('.sheetrow[data-sheet="p0500"]')
            page.wait_for_function("() => cur && cur.id === 'p0500'", timeout=5000)
            self.assertFalse(page.is_visible('#sheetsDrawer'))
            # Escape with the focus on a row closes the drawer too, the focus back on the button
            page.click('#sheetsBtn')
            page.focus('.sheetrow[data-sheet="p0003"]')
            page.keyboard.press('Escape')
            self.assertFalse(page.is_visible('#sheetsDrawer'))
            self.assertEqual(page.evaluate("document.activeElement.id"), 'sheetsBtn')
            self.assertEqual(page.evaluate("cur.id"), 'p0500')
            # a new query starts at its first match (the one Enter opens), wherever the list was scrolled
            page.click('#sheetsBtn')
            self.filter(page, '')
            page.evaluate("document.getElementById('sheetsBody').scrollTop = 1e6")
            self.assertGreater(page.evaluate("document.getElementById('sheetsBody').scrollTop"), 0)
            self.filter(page, 'pumps')
            self.assertEqual(page.evaluate("document.getElementById('sheetsBody').scrollTop"), 0)
            page.keyboard.press('Escape')
            page.keyboard.press('Escape')
            self.assertFalse(page.is_visible('#sheetsDrawer'))
            # the time per keystroke over all the sheets: filter and list (the field's own wait left out)
            ms = page.evaluate("""() => { const Q = document.getElementById('sheetsQ'); document.getElementById('sheetsBtn').click();
              const times = []; for (const q of ['p', 'pu', 'pum', 'pump', 'pumps', '', 'م', 'مي', 'ميا', 'مياه', 'qxb', '']) {
                const t = performance.now(); Q.value = q; sheetList.render(); times.push(performance.now() - t) }
              return times }""")
            print('\n%s: filter and list of %d sheets per keystroke, ms: max %.1f, %s' % (name, N, max(ms), [round(x, 1) for x in ms]))
            self.assertLess(max(ms), 100, ms)
            self.assertEqual(errors, [])
            self.assertEqual(page.evaluate('window.__cspViolations || []'), [])
            ctx.close()

            # a phone, with the phone header on too; dark
            for label, w, h, scale in (('320', 320, 640, 2), ('412', 412, 846, 2.625)):
                ctx, page, errors = self.page(browser, 'phone-header,sheet-search', w, h, scale, 'dark')
                for i in ('sheetsBtn',):
                    bx = page.evaluate("id => { const r = document.getElementById(id).getBoundingClientRect(); return [r.left, r.width, r.height] }", i)
                    self.assertGreaterEqual(bx[2], 48, (label, i, bx))
                    self.assertGreaterEqual(bx[1], 48, (label, i, bx))
                    self.assertLessEqual(bx[0] + bx[1], w + 0.5, (label, i, bx))
                page.click('#sheetsBtn')
                self.assertGreaterEqual(page.evaluate("document.getElementById('sheetsQ').getBoundingClientRect().height"), 48, label)
                hs = page.evaluate("[...document.querySelectorAll('.sheetrow')].slice(0, 20).map(b => b.getBoundingClientRect().height)")
                self.assertTrue(all(x >= 48 for x in hs), (label, hs))
                self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), w, label)
                close = page.evaluate("document.querySelector('[data-close=sheetsDrawer]').getBoundingClientRect().height")
                self.assertGreaterEqual(close, 48, label)
                page.fill('#sheetsQ', 'train north')
                page.wait_for_function("() => document.querySelectorAll('.sheetrow').length === 1", timeout=5000)
                page.screenshot(path=os.path.join(SHOTS, 'sheets-%s-phone-%s-dark.png' % (name, label)))
                # the page's own clear button (the engine's is hidden: too small to touch): 48 px, empties the field
                bx = page.evaluate("(() => { const r = document.getElementById('sheetsClear').getBoundingClientRect(); return [r.width, r.height] })()")
                self.assertGreaterEqual(min(bx), 48, (label, bx))
                page.get_by_role('button', name='Clear the filter').click()
                self.assertEqual(page.input_value('#sheetsQ'), '')
                self.assertFalse(page.is_visible('#sheetsClear'))
                page.wait_for_function("n => document.getElementById('sheetsCount').textContent === n + ' sheets'", arg=N, timeout=5000)
                self.assertEqual(page.evaluate("document.activeElement.id"), 'sheetsQ')
                self.assertEqual(errors, [])
                ctx.close()
            browser.close()

    def test_chromium(self): self.run_engine('chromium')
    def test_firefox(self): self.run_engine('firefox')
    def test_webkit(self): self.run_engine('webkit')


if __name__ == '__main__':
    unittest.main()

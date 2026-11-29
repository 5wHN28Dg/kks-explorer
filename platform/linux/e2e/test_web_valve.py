"""index.html's valve type (systems.js KSys.valveType, a port of core model.valveTypeOf) in all three engines, against
the Nim server with a small synthetic plant published through `kks-server publish-data`: a valve tag whose tags.json
"symbol" was read from the drawing shows "Valve type: … (from the drawing, unchecked)" with the symbol outlined on the
drawing while its panel is open; Confirm saves it as it is (the equipment custom field "Valve type"), Correct saves the
person's value instead; then the panel shows the confirmed type (and what the drawing said, when it differs). Each
engine works on codes of its own (the server is shared).
  /path/to/venv-with-playwright/bin/python platform/linux/e2e/test_web_valve.py [unittest arguments]
$KKS_SERVER names the build (default /tmp/kkslinux/kks_server); screenshots go to $KKS_SHOTS (default /tmp/kks-web-shots)."""
import functools, json, os, re, shutil, subprocess, sys, tempfile, unittest
from playwright.sync_api import sync_playwright

sys.path.insert(0, os.path.dirname(__file__))
from test_web_v2 import CSP_WATCH
from test_web_systems import Client, start_server, png, tag

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))
SERVER = os.environ.get('KKS_SERVER', '/tmp/kkslinux/kks_server')
SHOTS = os.environ.get('KKS_SHOTS', '/tmp/kks-web-shots')
ENGINES = ('chromium', 'firefox', 'webkit')


def valve(i, kks, x, typ, actuator='none', nc=False):
    t = tag(i, 'a', kks, x)
    t['symbol'] = {'type': typ, 'actuator': actuator, 'nc': nc, 'conf': 0.9, 'bbox': [x + 10, 40, x + 46, 62]}
    return t


SHEETS = [{'id': 'a', 'name': 'Sheet A', 'w': 1000, 'h': 600, 'file': 'data/sheets/a.png', 'notes': []}]
TAGS = []
for n, e in enumerate(ENGINES):
    x = 40 + n * 180
    TAGS += [valve(f'a:{e}1', f'11LAB70AA5{n}0', x, 'gate valve', 'motor'),
             valve(f'a:{e}2', f'11LAB70AA5{n}2', x + 62, 'globe valve', nc=True),
             tag(f'a:{e}3', 'a', f'11LAB70CP5{n}3', x + 124),
             valve(f'a:{e}4', f'11LAB70AA5{n}4', x, 'ball valve')]
    TAGS[-1]['bbox'] = [x, 300, x + 60, 330]
    TAGS[-1]['symbol']['bbox'] = [x + 10, 240, x + 46, 262]


class WebValve(unittest.TestCase):
    def ask_keep(self, page, text, shot):
        """the in-page question "Discard your edits?" (#436) with `text`; Keep editing (its default) answers it (a
        screenshot of the question named after `shot` first)"""
        ask = page.locator('dialog.kconfirm')
        ask.wait_for(state='visible', timeout=10000)
        self.assertEqual(ask.locator('h2').text_content(), 'Discard your edits?')
        self.assertIn(text, ask.text_content())
        self.assertEqual(ask.locator('.kq-yes').text_content(), 'Discard')
        self.assertEqual(page.evaluate('document.activeElement.className'), 'kq-keep')
        os.makedirs(SHOTS, exist_ok=True)
        page.screenshot(path=os.path.join(SHOTS, 'discard-question-%s-%s.png' % (shot, page.context.browser.browser_type.name)))
        ask.locator('.kq-keep').click()
        ask.wait_for(state='detached', timeout=10000)

    def ask_discard(self, page):
        ask = page.locator('dialog.kconfirm')
        ask.wait_for(state='visible', timeout=10000)
        self.assertEqual(ask.locator('h2').text_content(), 'Discard your edits?')
        ask.locator('.kq-yes').click()
        ask.wait_for(state='detached', timeout=10000)

    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.mkdtemp(prefix='kks-web-valve-')
        cfg = {'address': '127.0.0.1', 'sync_port': 0, 'plant_name': 'Test plant', 'web_dir': REPO,
               'data_dir': os.path.join(REPO, 'data'), 'store': os.path.join(cls.dir, 'server.db'),
               'storage_key_file': os.path.join(cls.dir, 'storage.key'), 'plant_dir': os.path.join(cls.dir, 'plant-data'),
               'backup_dir': os.path.join(cls.dir, 'backups')}
        cls.cfg = os.path.join(cls.dir, 'config.json')
        # switched off (KKS_UX=-admin-fields): a member here still confirms descriptions and valve types, the earlier
        # behaviour this test covers; test_web_admin_fields covers the released one (only an admin or the manager)
        cls.server, setup = start_server(SERVER, cls.dir, cfg, popen=functools.partial(
            subprocess.Popen, env={k: v for k, v in os.environ.items() if k != 'KKS_UX'} | {'KKS_UX': '-admin-fields'}))
        cls.port = cfg['port']
        cls.addClassCleanup(cls.stop)   # runs even when setUpClass fails below (tearDownClass doesn't)
        cls.base = 'http://127.0.0.1:%d' % cls.port
        cls.boss = Client(cls.base)
        assert cls.boss.req('POST', '/api/setup', {'token': setup, 'username': 'boss', 'password': 'a long password',
                                                   'full_name': 'The Manager', 'position': 'Plant manager'}).get('ok')
        d = os.path.join(cls.dir, 'fixture')
        os.makedirs(os.path.join(d, 'sheets'))
        for name, obj in (('sheets.json', SHEETS), ('tags.json', TAGS)):
            with open(os.path.join(d, name), 'w') as f: json.dump(obj, f)
        with open(os.path.join(d, 'sheets', 'a.png'), 'wb') as f: f.write(png(100, 60))
        r = subprocess.run([SERVER, 'publish-data', d, '--config', cls.cfg], cwd=cls.dir, capture_output=True, text=True, timeout=60)
        assert r.returncode == 0, r.stdout + r.stderr
        # a member: their proposals wait for the manager
        r = cls.boss.req('POST', '/api/users', {'username': 'ali', 'full_name': 'Ali Member', 'position': 'Technician', 'role': 'user'})
        ali = Client(cls.base)
        ali.req('POST', '/api/password-reset', {'token': r['link'].split('#reset=')[1], 'password': 'ali password 1'})
        os.makedirs(SHOTS, exist_ok=True)

    @classmethod
    def stop(cls):
        cls.server.terminate()
        cls.server.wait(5)
        shutil.rmtree(cls.dir, ignore_errors=True)

    def custom(self, code):
        return self.boss.req('GET', '/api/state')['equipment'].get(code, {}).get('custom')

    def run_engine(self, name):
        n = ENGINES.index(name)
        gate, globe, cp = f'11LAB70AA5{n}0', f'11LAB70AA5{n}2', f'11LAB70CP5{n}3'
        x = 40 + n * 180
        # an Arabic note and description on the instrument (G15: they read right to left, the code in them in order)
        note = f'مضخة التغذية {gate} تعمل'
        self.assertEqual(self.boss.req('POST', '/api/submit', {'kind': 'equipment', 'payload': {'kks': cp, 'changes': {
            'notes': note, 'custom': [{'k': 'Description', 'v': note}, {'k': 'ملاحظة', 'v': note}]}, 'base': {}}}).get('status'), 'approved')
        with sync_playwright() as p:
            browser = getattr(p, name).launch()
            ctx = browser.new_context(viewport={'width': 1200, 'height': 800})
            ctx.add_init_script(CSP_WATCH)
            r = ctx.request.post(self.base + '/api/login', data={'username': 'boss', 'password': 'a long password'},
                                 headers={'Origin': self.base})
            self.assertTrue(r.ok, r.text())
            page = ctx.new_page()
            errors = []
            page.on('pageerror', lambda e: errors.append(str(e)))
            page.goto(self.base + '/')
            page.wait_for_function("() => typeof TAGS !== 'undefined' && TAGS.length === 12 && typeof cur !== 'undefined' && cur", timeout=30000)
            # the gate valve: its tag clicked on the drawing
            page.click(f'#layer .hs[data-id="a:{name}1"]')
            page.wait_for_selector('#vtLine')
            self.assertEqual(page.text_content('#vtLine'), 'Valve type: gate valve, motor-operated (from the drawing, unchecked)')
            self.assertIn('90 % sure', page.text_content('#valveSec'))
            # its symbol outlined on the drawing (bbox in level-0 px, 3 px around it like the tags)
            self.assertEqual(page.locator('#layer .vsym').count(), 1)
            self.assertEqual(page.evaluate("(() => { const s = document.querySelector('#layer .vsym').style; return [s.left, s.top, s.width, s.height] })()"),
                             [f'{x + 7}px', '37px', '42px', '28px'])
            page.screenshot(path=os.path.join(SHOTS, f'valve-{name}.png'))
            # only while the panel is open
            page.click('#panel .phead .x')
            self.assertEqual(page.locator('#layer .vsym').count(), 0)
            page.click(f'#layer .hs[data-id="a:{name}1"]')
            page.wait_for_selector('#layer .vsym')
            # not while another form of the panel is open: sending rebuilds the panel, which would lose the typing
            page.click('button[aria-label="Edit Notes"]')
            page.fill('#f_notes', 'half typed')
            page.click('#valveSec button:text-is("Confirm type")')
            self.assertEqual(page.text_content('#toast'), 'Save or cancel your edits first')
            # the toast is in a live region that is always there (G10: screen readers hear it, the focus stays)
            live = page.locator('[role=status][aria-live=polite]', has=page.locator('#toast'))
            self.assertEqual(live.inner_text(), 'Save or cancel your edits first')
            self.assertEqual(page.input_value('#f_notes'), 'half typed')
            self.assertIsNone(self.custom(gate))
            # #436: Cancel with something typed asks first; Keep editing keeps it, Discard drops it
            page.click('#eqSave button:text-is("Cancel")')
            self.ask_keep(page, 'What you typed in Location and notes has not been saved.', 'location')
            self.assertEqual(page.input_value('#f_notes'), 'half typed')
            page.click('#eqSave button:text-is("Cancel")')
            self.ask_discard(page)
            page.wait_for_selector('#layer .vsym')
            self.assertEqual(page.input_value('#f_notes'), '')
            # Save, then Cancel: what was saved is not "typed" any more (no question), the form closes
            page.click('button[aria-label="Edit Notes"]')
            page.fill('#f_notes', 'saved note')
            page.click('#eqSave button:text-is("Save")')
            page.wait_for_function("() => (document.getElementById('toast')?.textContent || '').startsWith('Saved')", timeout=15000)
            page.click('#eqSave button:text-is("Cancel")')
            page.wait_for_timeout(500)
            self.assertEqual(page.locator('dialog.kconfirm').count(), 0, 'asked about text that was saved')
            page.wait_for_selector('#layer .vsym')
            self.assertEqual(page.input_value('#f_notes'), 'saved note')
            # Confirm: sent as it is
            page.click('#valveSec button:text-is("Confirm type")')
            page.wait_for_function("() => document.getElementById('vtLine')?.textContent === 'Valve type: gate valve, motor-operated (confirmed)'",
                                   timeout=15000)
            self.assertEqual(self.custom(gate), [{'k': 'Valve type', 'v': 'gate valve, motor-operated'}])
            self.assertEqual(page.locator('#layer .vsym').count(), 0, 'a confirmed type has no symbol box to show')
            self.assertEqual(page.locator('#valveSec button').count(), 0)
            # the hatched globe valve: Correct, an edited value, Send
            page.click(f'#layer .hs[data-id="a:{name}2"]')
            page.wait_for_function("() => document.getElementById('vtLine')?.textContent === 'Valve type: globe valve, normally closed (from the drawing, unchecked)'")
            self.assertEqual(page.locator('#layer .vsym').count(), 1)
            page.click('#valveSec button:text-is("Correct type")')
            self.assertEqual(page.input_value('#vtValue'), 'globe valve, normally closed')
            self.assertEqual(page.evaluate("document.activeElement.id"), 'vtValue')
            # Cancel goes back to the two buttons (nothing typed: no question); an empty value is refused
            page.click('#valveSec button:text-is("Cancel")')
            self.assertEqual(page.locator('#vtValue').count(), 0)
            self.assertEqual(page.locator('dialog.kconfirm').count(), 0)
            # #436: with something typed, Cancel asks first; Keep editing keeps it, Discard drops it
            page.click('#valveSec button:text-is("Correct type")')
            page.fill('#vtValue', 'typed valve')
            page.click('#valveSec button:text-is("Cancel")')
            self.ask_keep(page, 'The valve type you typed has not been saved.', 'valve')
            self.assertEqual(page.input_value('#vtValue'), 'typed valve')
            page.screenshot(path=os.path.join(SHOTS, f'valve-cancel-kept-{name}.png'))
            page.click('#valveSec button:text-is("Cancel")')
            self.ask_discard(page)
            self.assertEqual(page.locator('#vtValue').count(), 0)
            self.assertIsNone(self.custom(globe))
            page.click('#valveSec button:text-is("Correct type")')
            page.fill('#vtValue', '   ')
            page.click('#valveSec button:text-is("Send")')
            self.assertEqual(page.text_content('#toast'), 'Type the valve type first')
            self.assertIsNone(self.custom(globe))
            page.fill('#vtValue', 'check valve')
            page.click('#valveSec button:text-is("Send")')
            page.wait_for_function("() => document.getElementById('vtLine')?.textContent === 'Valve type: check valve (confirmed)'",
                                   timeout=15000)
            self.assertIn("The drawing's symbol reads: globe valve, normally closed", page.text_content('#valveSec'))
            self.assertEqual(self.custom(globe), [{'k': 'Valve type', 'v': 'check valve'}])
            # also listed with the other custom fields
            self.assertEqual(page.input_value('#cfs .cf input >> nth=1'), 'check valve')
            # not a valve: no valve type, no outline
            page.click(f'#layer .hs[data-id="a:{name}3"]')
            page.wait_for_function(f"() => document.querySelector('#panelBody .phead .kks')?.textContent === '{cp}'")
            self.assertEqual(page.locator('#valveSec').count(), 0)
            self.assertEqual(page.locator('#layer .vsym').count(), 0)
            # its Arabic note, description and custom field: in their own direction, the code in them isolated
            rtl = lambda sel: page.evaluate("s => [...document.querySelectorAll(s)].map(e => [e.getAttribute('dir'), e.matches(':dir(rtl)')])", sel)
            self.assertEqual(rtl('#f_notes'), [['auto', True]])
            self.assertEqual(page.input_value('#f_notes'), note)
            self.assertEqual(rtl('#descSec .desc'), [['auto', True]])
            self.assertEqual(page.text_content('#descSec .desc bdi[dir=ltr]'), gate)
            self.assertEqual(rtl('#cfs .cf input'), [['auto', False]] + [['auto', True]] * 3)   # (Description, its text; ملاحظة, its text)
            self.assertIn('by The Manager', page.text_content('#descSec .by'))
            # #436: a custom field removed is something typed, even with an empty row added after it (the same count)
            page.click('button[aria-label="Edit custom fields"]')
            page.locator('#cfs .cf').nth(1).locator('.x').click()
            page.click('#cfAdd')
            self.assertEqual(page.locator('#cfs .cf').count(), 2)
            page.click('#eqSave button:text-is("Cancel")')
            self.ask_keep(page, 'What you typed in Location and notes has not been saved.', 'custom-field')
            page.click('#eqSave button:text-is("Cancel")')
            self.ask_discard(page)
            page.wait_for_function("() => document.querySelectorAll('#cfs .cf').length === 2 && !document.querySelector('#cfs .cf:not([style*=none]) input:not([readonly])')")
            self.assertEqual(rtl('#cfs .cf input'), [['auto', False]] + [['auto', True]] * 3)   # the field is back
            self.assertEqual(page.text_content('#descSec .by bdi[dir=auto]'), 'The Manager')
            # a member: Confirm sends a proposal; the panel says it waits, and offers no second one
            mctx = browser.new_context(viewport={'width': 1200, 'height': 800})
            mctx.add_init_script(CSP_WATCH)
            r = mctx.request.post(self.base + '/api/login', data={'username': 'ali', 'password': 'ali password 1'},
                                  headers={'Origin': self.base})
            self.assertTrue(r.ok, r.text())
            mp = mctx.new_page()
            mp.on('pageerror', lambda e: errors.append(str(e)))
            mp.goto(self.base + '/')
            mp.wait_for_function("() => typeof TAGS !== 'undefined' && TAGS.length === 12 && typeof cur !== 'undefined' && cur", timeout=30000)
            mp.click(f'#layer .hs[data-id="a:{name}4"]')
            mp.wait_for_function("() => document.getElementById('vtLine')?.textContent === 'Valve type: ball valve (from the drawing, unchecked)'")
            # Confirm, a second Confirm and Correct at once: one proposal (the section waits for the answer)
            mp.evaluate("""() => { const b = [...document.querySelectorAll('#valveSec button')];
              b[0].click(); b[0].click(); b[1].click() }""")
            mp.wait_for_selector('#vtMine', timeout=15000)
            self.assertEqual(mp.text_content('#vtMine'), 'Your valve type “ball valve” is waiting for approval.')
            self.assertEqual(mp.locator('#valveSec button').count(), 0)
            self.assertIn('(from the drawing, unchecked)', mp.text_content('#vtLine'))
            subs = [x for x in self.boss.req('GET', '/api/submissions?status=open')['submissions']
                    if x['kind'] == 'equipment' and x['payload'].get('kks') == f'11LAB70AA5{n}4']
            self.assertEqual(len(subs), 1, 'a second press sent another proposal')
            self.assertEqual(subs[0]['payload']['changes']['custom'], [{'k': 'Valve type', 'v': 'ball valve'}])
            browser.close()
            self.assertEqual(errors, [], name)

    def test_chromium(self): self.run_engine('chromium')
    def test_firefox(self): self.run_engine('firefox')
    def test_webkit(self): self.run_engine('webkit')


if __name__ == '__main__':
    unittest.main()

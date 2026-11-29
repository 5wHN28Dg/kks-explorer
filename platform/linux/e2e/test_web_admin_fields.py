"""Only an admin or the manager changes descriptions and valve types (core fieldrules, the switch admin-fields), in
Chromium, Firefox and WebKit against the Nim server with the synthetic sample sheet:
  - switched off (KKS_UX=-admin-fields: the earlier behaviour), a member's description proposal is sent as before;
  - the server restarted as released (the switch on): the member's panel shows, in place of Confirm and Edit (description)
    and Confirm type / Correct type (valve type), the line that says who can and where the rest goes; the custom-field
    editor keeps those fields as they are and refuses a new one of that name at the field, without moving the focus;
    the server refuses the change when it is sent anyway;
  - the manager's Approvals marks the member's earlier proposal: no Approve, the reason, Reject still there; the
    manager's own panel keeps Confirm and Edit.
  /path/to/venv-with-playwright/bin/python platform/linux/e2e/test_web_admin_fields.py [unittest arguments]
$KKS_SERVER and $KKS_IMPORTER name the builds (default /tmp/kkslinux, /tmp/kksimp)."""
import functools, json, os, shutil, subprocess, sys, tempfile, time, unittest, urllib.error
from playwright.sync_api import sync_playwright

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))
SERVER = os.environ.get('KKS_SERVER', '/tmp/kkslinux/kks_server')
IMPORTER = os.environ.get('KKS_IMPORTER', '/tmp/kksimp/kks_import')
sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(REPO, 'tests'))
from test_web_v2 import Client, answer_confirms
from e2e_server import start_server

PW = 'a long password'
WHY = ('Only an admin or the manager can change descriptions and valve types. To say how to find it, use the field How to find it; anything else, Notes.')
APPROVE_WHY = 'Members can no longer change descriptions and valve types: reject this proposal.'
CODE, DRAFT, VALVE = '11LAB71AA509', '11LAB71AA507', '11LAB71AA508'


class WebAdminFields(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.mkdtemp(prefix='kks-web-adminf-')
        cls.cfg = {'address': '127.0.0.1', 'sync_port': 0, 'plant_name': 'Test plant', 'web_dir': REPO,
                   'data_dir': os.path.join(REPO, 'data'), 'store': os.path.join(cls.dir, 'server.db'),
                   'storage_key_file': os.path.join(cls.dir, 'storage.key'), 'plant_dir': os.path.join(cls.dir, 'plant-data'),
                   'backup_dir': os.path.join(cls.dir, 'backups'), 'importer': IMPORTER,
                   'glyphs': os.path.join(REPO, 'importer', 'fontlib.kgl')}
        env = {k: v for k, v in os.environ.items() if k != 'KKS_UX'}
        cls.server, setup = start_server(SERVER, cls.dir, cls.cfg,
                                         popen=functools.partial(subprocess.Popen, env=env | {'KKS_UX': '-admin-fields'}))
        cls.base = 'http://127.0.0.1:%d' % cls.cfg['port']
        boss = cls.boss = Client(cls.base)
        assert boss.req('POST', '/api/setup', {'token': setup, 'username': 'boss', 'password': PW, 'full_name': 'The Boss',
                                               'position': 'Plant manager'}).get('ok')
        with open(os.path.join(REPO, 'importer', 'tests', 'vectors', 'kkp-sample.pdf'), 'rb') as f: pdf = f.read()
        assert boss.req('POST', '/api/sheets/import?id=sample&name=Sample', raw=pdf, ctype='application/pdf').get('ok')
        for _ in range(300):
            job = boss.req('GET', '/api/sheets/job')['job']
            if job['state'] != 'running': break
            time.sleep(0.2)
        assert job['state'] == 'done', job['log']
        for i, code in enumerate((CODE, DRAFT, VALVE)):
            x = 100 + 40 * i
            assert boss.req('POST', '/api/submit', {'kind': 'tag_add', 'payload': {'sheet': 'sample', 'bbox': [x, 500, x + 30, 520],
                                                                               'kks': code, 'isa': '', 'note': ''}})['status'] == 'approved'
        link = boss.req('POST', '/api/users', {'username': 'tom', 'full_name': 'Tom Smith', 'position': 'Technician', 'role': 'user'})['link']
        tom = cls.tom = Client(cls.base)
        assert tom.req('POST', '/api/password-reset', {'token': link.split('#reset=')[1], 'password': PW}).get('ok')
        # switched off: Tom's description goes as a proposal, as before
        r = tom.req('POST', '/api/submit', {'kind': 'equipment', 'payload': {'kks': CODE, 'changes': {'custom': [{'k': 'Description', 'v': 'Behind pump B, ask the shift'}]},
                                                                           'base': {'custom': []}}})
        assert r['status'] == 'pending', r
        cls.pending = r['id']
        assert tom.req('GET', '/api/me')['locked_fields'] == []
        # the same server again, as released: switched on with no KKS_UX (the same ports: the sign-ins stay)
        cls.server.terminate(); cls.server.wait(10)
        cls.server, _ = start_server(SERVER, cls.dir, cls.cfg, fixed=True, popen=functools.partial(subprocess.Popen, env=env))

    @classmethod
    def tearDownClass(cls):
        cls.server.terminate()
        cls.server.wait(5)
        shutil.rmtree(cls.dir, ignore_errors=True)

    def server_refuses(self):
        self.assertEqual(self.tom.req('GET', '/api/me')['locked_fields'], ['Description', 'Valve type'])
        self.assertEqual(self.boss.req('GET', '/api/me')['locked_fields'], [])
        with self.assertRaises(urllib.error.HTTPError) as e:
            self.tom.req('POST', '/api/submit', {'kind': 'equipment', 'payload': {'kks': CODE, 'changes': {'custom': [{'k': 'Valve type', 'v': 'gate valve'}]},
                                                                                'base': {'custom': []}}})
        self.assertEqual(e.exception.code, 403)
        self.assertEqual(json.loads(e.exception.read())['error'], WHY)
        # other fields: a proposal, as before
        r = self.tom.req('POST', '/api/submit', {'kind': 'equipment', 'payload': {'kks': VALVE, 'changes': {'loc': 'behind pump B'}, 'base': {'loc': ''}}})
        self.assertEqual(r['status'], 'pending')
        self.tom.req('POST', f"/api/submissions/{r['id']}/withdraw", {})

    def context(self, p, name, user):
        browser = getattr(p, name).launch()
        ctx = browser.new_context(viewport={'width': 1300, 'height': 900}, service_workers='block')
        r = ctx.request.post(self.base + '/api/login', data={'username': user, 'password': PW}, headers={'Origin': self.base})
        self.assertTrue(r.ok, r.text())
        page = ctx.new_page()
        errors = []
        page.on('pageerror', lambda e: errors.append(str(e)))
        answer_confirms(page, lambda msg: True)
        page.route('**/data/descriptions.json', lambda r: r.fulfill(status=200, content_type='application/json', body=json.dumps(
            {CODE: {'text': 'Feed water pump inlet valve', 'basis': 'P&ID note'}, DRAFT: 'Drain valve'})))

        def tags(route):   # the marked valve as a drawn tag with its valve symbol (the sample sheet has none)
            got = json.loads(route.fetch().text())
            got.append({'id': 'sample:v1', 'sheet': 'sample', 'kks': VALVE, 'suffix': '', 'isa': None, 'kind': 'equipment',
                        'status': 'auto', 'conf': 1, 'bbox': [300, 600, 340, 620], 'read': [VALVE[:7], VALVE[7:]],
                        'symbol': {'type': 'gate valve', 'actuator': 'none', 'nc': False, 'conf': 0.9, 'bbox': [300, 560, 340, 596]}})
            route.fulfill(status=200, content_type='application/json', body=json.dumps(got))
        page.route('**/data/tags.json', tags)
        return browser, page, errors

    def open_panel(self, page, code):
        page.goto(self.base + '/?kks=' + code)
        page.wait_for_function("k => typeof selTag !== 'undefined' && selTag && full(selTag) === k", arg=code, timeout=30000)

    def member(self, p, name):
        browser, page, errors = self.context(p, name, 'tom')
        self.open_panel(page, CODE)
        sec = page.locator('#descSec')
        # Tom's own proposal from before the switch still says it waits; the other description has the line
        self.assertIn('awaiting approval', sec.text_content())
        # another custom field on that code: a proposal, not refused (the form shows Tom's own pending description;
        # it goes as it is live, so it is neither put back nor counted as his change)
        page.get_by_role('button', name='Edit custom fields').click()
        page.click('#cfAdd')
        row = page.locator('#cfs .cf').last
        row.locator('input').nth(0).fill('Size')
        row.locator('input').nth(1).fill('DN50')
        page.locator('#eqSave').get_by_role('button', name='Save').click()
        for _ in range(100):
            mine = [x for x in self.tom.req('GET', '/api/submissions?mine=1&status=open')['submissions']
                    if x['payload']['kks'] == CODE and x['id'] != self.pending]
            if mine: break
            time.sleep(0.1)
        self.assertEqual(len(mine), 1, page.locator('#cfErr').text_content())
        self.assertEqual(mine[0]['payload']['changes']['custom'], [{'k': 'Size', 'v': 'DN50'}])
        self.assertEqual(page.locator('#cfErr').text_content(), '')
        self.tom.req('POST', f"/api/submissions/{mine[0]['id']}/withdraw", {})
        page.goto(self.base + '/?tag=sample:v1')
        page.wait_for_function("() => typeof selTag !== 'undefined' && selTag && selTag.id === 'sample:v1'", timeout=30000)
        vs = page.locator('#valveSec')
        self.assertIn('gate valve', vs.text_content())
        self.assertEqual(vs.get_by_role('button').count(), 0)
        self.assertEqual(vs.locator('p.lockedWhy').text_content(), WHY)
        # the custom-field editor: a new "Description" row is refused at the field, the focus stays where it was
        page.get_by_role('button', name='Edit custom fields').click()
        page.click('#cfAdd')
        row = page.locator('#cfs .cf').last
        row.locator('input').nth(0).fill('Description')
        row.locator('input').nth(1).fill('Next to the stairs')
        save = page.locator('#eqSave').get_by_role('button', name='Save')
        # the live region is on the page, empty, before it says anything (one shown with its text is often not read out)
        self.assertEqual(page.evaluate("() => [getComputedStyle(document.getElementById('cfErr')).display, "
                                       "document.getElementById('cfErr').textContent]"), ['block', ''])
        save.focus()
        save.press('Enter')
        page.wait_for_function("() => document.getElementById('cfErr').textContent.length > 0")
        self.assertEqual(page.text_content('#cfErr'), WHY)
        self.assertEqual(page.get_attribute('#cfErr', 'aria-live'), 'polite')
        self.assertTrue(page.evaluate("() => document.activeElement.textContent === 'Save'"))
        self.assertEqual([s for s in self.tom.req('GET', '/api/submissions?mine=1&status=open')['submissions'] if s['payload']['kks'] == VALVE], [])
        # a description with no proposal of the member's: the line, no Confirm or Edit
        self.open_panel(page, DRAFT)
        sec = page.locator('#descSec')
        self.assertIn('Draft description (unchecked)', sec.text_content())
        self.assertEqual(sec.get_by_role('button').count(), 0)
        self.assertEqual(sec.locator('p.lockedWhy').text_content(), WHY)
        browser.close()
        self.assertEqual(errors, [], name)

    def manager(self, p, name):
        browser, page, errors = self.context(p, name, 'boss')
        # the proposal from before the switch, in Approvals: the reason, no Approve, Reject still there
        page.goto(self.base + '/admin.html#approvals')
        card = page.locator(f'#main .card.group[data-code="{CODE}"]')
        card.wait_for()
        self.assertEqual(card.locator('p.adminOnly').text_content(), APPROVE_WHY)
        self.assertEqual(card.get_by_role('button', name='Approve').count(), 0)
        self.assertEqual(card.get_by_role('button', name='Reject').count(), 1)
        sub = [s for s in self.boss.req('GET', '/api/submissions?status=open')['submissions'] if s['id'] == self.pending][0]
        self.assertEqual(sub['admin_only'], APPROVE_WHY)
        with self.assertRaises(urllib.error.HTTPError) as e:
            self.boss.req('POST', f'/api/submissions/{self.pending}/approve', {'force': True})
        self.assertEqual(e.exception.code, 403)
        self.open_panel(page, DRAFT)
        self.assertEqual(page.locator('#descSec').get_by_role('button', name='Confirm').count(), 1)
        self.open_panel(page, CODE)
        sec = page.locator('#descSec')
        self.assertEqual(sec.locator('p.lockedWhy').count(), 0)
        self.assertEqual(sec.get_by_role('button', name='Edit').count(), 1)
        page.goto(self.base + '/?tag=sample:v1')
        page.wait_for_function("() => typeof selTag !== 'undefined' && selTag && selTag.id === 'sample:v1'", timeout=30000)
        self.assertEqual(page.locator('#valveSec').get_by_role('button', name='Confirm type').count(), 1)
        browser.close()
        self.assertEqual(errors, [], name)

    def run_engine(self, name):
        self.server_refuses()
        with sync_playwright() as p:
            self.manager(p, name)
            self.member(p, name)

    def test_chromium(self): self.run_engine('chromium')
    def test_firefox(self): self.run_engine('firefox')
    def test_webkit(self): self.run_engine('webkit')


if __name__ == '__main__':
    unittest.main()

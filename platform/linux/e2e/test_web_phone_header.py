"""index.html's phone header (#367; on by default since the owner's check, #485) in all three engines, against the
Nim server with test_web_systems.py's synthetic plant:
  - on by default: a fresh browser at a phone's width gets it without any ?ux=, and ?ux= can't turn it off;
  - at every phone size (320 and 412 px wide, a phone turned sideways, 200 % zoom of a laptop and of a
    phone) search, the sheet, Review and More are at least 48 x 48 CSS px, don't overlap, nothing is wider than the
    window, and the sync state shows; every other control is in More's menu, each 48 px tall, reachable in the window
    (the menu scrolls); on a wide window the header is the desktop's again;
  - the menu with the keyboard alone (Enter or the down arrow opens it on its first item, the arrows, Home and End move,
    Escape closes it with the focus back on More) and to a screen reader (More says whether it is open; the menu is a
    named group of the same buttons and links);
  - a choice closes the menu; a drawer opened from it gives the focus back to More when it closes; a tap outside closes;
  - the approvals waiting are counted on More when Account is in its menu.
  /path/to/venv-with-playwright/bin/python platform/linux/e2e/test_web_phone_header.py [unittest arguments]
$KKS_SERVER names the build (default /tmp/kkslinux/kks_server); screenshots go to $KKS_SHOTS (default /tmp/kks-web-shots)."""
import os, sys, unittest
from playwright.sync_api import sync_playwright

sys.path.insert(0, os.path.dirname(__file__))
import test_web_systems as tws   # (not its class by name: unittest would run its tests here too)
from test_web_systems import SHOTS
from test_web_v2 import CSP_WATCH

# the header's controls in order on any window wider than a phone
DESKTOP = ['brand', 'search', 'sysBtn', 'covBtn', 'sheetsBtn', 'sheetSel', 'floorSel', 'procBtn', 'revBtn', 'linksBtn',
           'notesBtn',
           'syncStatus', 'learnBtn', 'aboutBtn', 'manageBtn']
MENU = ['sysBtn', 'covBtn', 'floorSel', 'procBtn', 'linksBtn', 'notesBtn', 'learnBtn', 'aboutBtn', 'manageBtn']
ORDER = """[...document.querySelector('header').children].map(e => e.id || e.className)
  .concat([...document.querySelectorAll('#moreMenu > *')].map(e => 'menu:' + e.id))"""
# (width, height, device scale): a 320 px phone, the Note 9, the Note 9 sideways, a laptop at 200 % zoom, the Note 9 at
# 200 % zoom (CSS px: the layout of a zoomed page is the layout of a window that size)
SIZES = [('320', 320, 640, 2), ('412', 412, 846, 2.625), ('landscape', 846, 412, 2.625), ('laptop-200', 640, 400, 2),
         ('412-200', 206, 423, 5.25)]
BOX = "id => { const r = document.getElementById(id).getBoundingClientRect(); return [r.left, r.top, r.width, r.height] }"
FOCUSED = "document.activeElement && (document.activeElement.id || document.activeElement.tagName)"


class WebPhoneHeader(tws.WebSystems):
    """the server and plant of test_web_systems (its setUpClass), these tests instead of its own"""

    def page_at(self, browser, w, h, scale, cls=False):
        ctx = browser.new_context(viewport={'width': w, 'height': h}, device_scale_factor=scale)
        ctx.add_init_script(CSP_WATCH)
        if cls:
            ctx.add_init_script("""window.__cls = 0; new PerformanceObserver(l => { for (const e of l.getEntries())
                if (!e.hadRecentInput) { window.__cls += e.value; (window.__shifts ||= []).push([+e.value.toFixed(3),
                  e.sources.map(s => s.node && (s.node.id || s.node.className || s.node.nodeName))]) } }).observe({type: 'layout-shift', buffered: true})""")
        r = ctx.request.post(self.base + '/api/login', data={'username': 'boss', 'password': 'a long password'},
                             headers={'Origin': self.base})
        self.assertTrue(r.ok, r.text())
        page = ctx.new_page()
        errors = []
        page.on('pageerror', lambda e: errors.append(str(e)))
        page.goto(self.base + '/')   # (no ?ux=: the phone header is the default)
        page.wait_for_function("() => typeof TAGS !== 'undefined' && TAGS.length === 8 && typeof cur !== 'undefined' && cur", timeout=30000)
        self.assertIsNone(page.evaluate("localStorage.getItem('kks-ux')"))
        return ctx, page, errors

    def check_size(self, page, label, w, h):
        """the phone header at this size: what stays, its sizes, nothing overlapping or wider than the window"""
        order = page.evaluate(ORDER)
        # (the menu right after More, so Tab from More goes into it; the floor button after the menu, #483)
        self.assertEqual(order, ['brand', 'search', 'sheetsBtn', 'sheetSel', 'revBtn', 'moreBtn', 'moreMenu', 'floorChip',
                                 'syncStatus']
                         + ['menu:' + i for i in MENU], label)
        self.assertTrue(page.evaluate("document.querySelector('header').classList.contains('phonehead')"), label)
        self.assertFalse(page.is_visible('.brand'), label)
        boxes = {i: page.evaluate(BOX, i) for i in ('q', 'sheetsBtn', 'revBtn', 'moreBtn')}
        for i, (x, y, bw, bh) in boxes.items():
            self.assertGreaterEqual(bh, 48, f'{label}: {i} {bw}x{bh}')
            self.assertGreaterEqual(bw, 48, f'{label}: {i} {bw}x{bh}')
            self.assertGreaterEqual(x, 0, f'{label}: {i} starts left of the window')
            self.assertLessEqual(x + bw, w + 0.5, f'{label}: {i} ends right of the window')
        ids = list(boxes)
        for a in range(len(ids)):
            for b in range(a + 1, len(ids)):
                (ax, ay, aw, ah), (bx, by, bw, bh) = boxes[ids[a]], boxes[ids[b]]
                apart = ax + aw <= bx or bx + bw <= ax or ay + ah <= by or by + bh <= ay
                self.assertTrue(apart, f'{label}: {ids[a]} and {ids[b]} overlap')
        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), w, label + ': wider than the window')
        self.assertIn('Online', page.text_content('#syncStatus'))
        self.assertTrue(page.is_visible('#syncStatus'), label)
        sx, sy, sw, sh = page.evaluate(BOX, 'syncStatus')
        self.assertLessEqual(sx + sw, w + 0.5, label)
        # the header leaves most of the window to the drawing
        hh = page.evaluate("document.querySelector('header').getBoundingClientRect().height")
        self.assertLess(hh, h * (0.5 if h < 500 else 0.25), f'{label}: header {hh} px of {h}')
        page.screenshot(path=os.path.join(SHOTS, f'phone-header-{label}.png'))
        # the menu: every item 48 px tall and as wide as the menu, inside the window or reached by scrolling the menu
        page.click('#moreBtn')
        self.assertEqual(page.get_attribute('#moreBtn', 'aria-expanded'), 'true')
        self.assertTrue(page.is_visible('#moreMenu'), label)
        page.screenshot(path=os.path.join(SHOTS, f'phone-header-{label}-menu.png'))
        mx, my, mw, mh = page.evaluate(BOX, 'moreMenu')
        self.assertGreaterEqual(mx, 0, label)
        self.assertLessEqual(mx + mw, w + 0.5, label)
        self.assertLessEqual(my + mh, h + 0.5, label + ': the menu runs off the window')
        for i in MENU:
            page.evaluate("id => document.getElementById(id).scrollIntoView({block: 'nearest'})", i)
            x, y, iw, ih = page.evaluate(BOX, i)
            self.assertGreaterEqual(ih, 48, f'{label}: {i} {iw}x{ih} in the menu')
            self.assertGreaterEqual(iw, 48, f'{label}: {i} {iw}x{ih} in the menu')
            self.assertTrue(my - 0.5 <= y and y + ih <= my + mh + 0.5, f'{label}: {i} can not be scrolled into the menu')
            self.assertTrue(0 <= y and y + ih <= h + 0.5, f'{label}: {i} outside the window')
        page.click('#moreBtn')
        self.assertFalse(page.is_visible('#moreMenu'), label)
        self.assertEqual(page.get_attribute('#moreBtn', 'aria-expanded'), 'false')

    def keyboard(self, page, label):
        """the menu with the keyboard alone, and what a screen reader is told"""
        more = page.get_by_role('button', name='More', exact=True)
        self.assertEqual(more.get_attribute('aria-controls'), 'moreMenu')
        page.focus('#moreBtn')
        page.keyboard.press('Enter')
        self.assertEqual(more.get_attribute('aria-expanded'), 'true')
        self.assertEqual(page.evaluate(FOCUSED), 'sysBtn', label)
        group = page.get_by_role('group', name='More')
        for name in ('Systems', 'Coverage', 'Procedures', 'Connectors', 'Sheet notes', 'About'):
            self.assertEqual(group.get_by_role('button', name=name, exact=True).count(), 1, f'{label}: {name}')
        self.assertEqual(group.get_by_role('link', name='Learning', exact=True).count(), 1, label)
        self.assertEqual(group.get_by_role('link').count(), 2, label + ': Learning and the account (named by who is signed in)')
        self.assertEqual(page.evaluate("document.getElementById('manageBtn').parentElement.id"), 'moreMenu')
        self.assertEqual(group.get_by_role('combobox').count(), 1, label + ': the floors')
        page.keyboard.press('ArrowDown')
        self.assertEqual(page.evaluate(FOCUSED), 'covBtn')
        page.keyboard.press('ArrowDown')
        self.assertEqual(page.evaluate(FOCUSED), 'floorSel')
        page.keyboard.press('ArrowDown')   # (past the floor select: it opens with Space, Enter or Alt+Down)
        self.assertEqual(page.evaluate(FOCUSED), 'procBtn')
        self.assertEqual(page.evaluate("document.getElementById('floorSel').value"), '', label + ': the arrows changed the floor')
        page.keyboard.press('ArrowUp')
        self.assertEqual(page.evaluate(FOCUSED), 'floorSel')
        page.keyboard.press('End')
        self.assertEqual(page.evaluate(FOCUSED), 'manageBtn')
        self.assertEqual(page.evaluate("document.getElementById('floorSel').value"), '', label + ': End changed the floor')
        page.focus('#floorSel')
        page.keyboard.press('Tab')
        self.assertEqual(page.evaluate(FOCUSED), 'procBtn')
        page.keyboard.press('End')
        self.assertEqual(page.evaluate(FOCUSED), 'manageBtn')
        page.keyboard.press('ArrowDown')
        self.assertEqual(page.evaluate(FOCUSED), 'sysBtn', label + ': the arrows go round')
        page.keyboard.press('ArrowUp')
        self.assertEqual(page.evaluate(FOCUSED), 'manageBtn')
        page.keyboard.press('Home')
        self.assertEqual(page.evaluate(FOCUSED), 'sysBtn')
        page.keyboard.press('Escape')
        self.assertFalse(page.is_visible('#moreMenu'), label)
        self.assertEqual(more.get_attribute('aria-expanded'), 'false')
        self.assertEqual(page.evaluate(FOCUSED), 'moreBtn', label + ': Escape keeps the focus on More')
        page.keyboard.press('ArrowDown')
        self.assertEqual(page.evaluate(FOCUSED), 'sysBtn', label + ': the down arrow on More opens it')
        page.keyboard.press('Escape')
        # a choice by keyboard: Systems opens its drawer, the menu closes; closing the drawer gives the focus to More
        page.keyboard.press('Enter')
        page.keyboard.press('Enter')
        page.wait_for_function("() => document.getElementById('sysDrawer').classList.contains('open')")
        self.assertFalse(page.is_visible('#moreMenu'), label)
        self.assertEqual(page.evaluate(FOCUSED), 'sysQ')
        self.assertEqual(page.get_attribute('#sysBtn', 'aria-expanded'), 'true')
        page.click('#sysDrawer [data-close]')
        self.assertEqual(page.evaluate(FOCUSED), 'moreBtn', label + ': the drawer gave the focus back to a hidden button')
        # Procedures moves no focus of its own: it comes back to More, not to the hidden button or the page
        page.keyboard.press('Enter')
        page.keyboard.press('End')
        for _ in range(6):
            if page.evaluate(FOCUSED) == 'procBtn': break
            page.keyboard.press('ArrowUp')
        self.assertEqual(page.evaluate(FOCUSED), 'procBtn')
        page.keyboard.press('Enter')
        page.wait_for_function("() => document.getElementById('procDrawer').classList.contains('open')")
        page.wait_for_function("() => document.activeElement.id === 'moreBtn'")
        self.assertFalse(page.is_visible('#moreMenu'), label)
        page.click('#procDrawer [data-close]')
        self.assertEqual(page.evaluate(FOCUSED), 'moreBtn', label + ': closing Procedures dropped the focus')
        # Shift+Tab past More closes it too
        page.click('#moreBtn')
        self.assertEqual(page.evaluate(FOCUSED), 'sysBtn')
        page.keyboard.press('Shift+Tab')
        self.assertEqual(page.evaluate(FOCUSED), 'moreBtn')
        self.assertTrue(page.is_visible('#moreMenu'), label)
        page.keyboard.press('Shift+Tab')
        self.assertFalse(page.is_visible('#moreMenu'), label + ': Shift+Tab past More left it open')
        # opening it hides open search results (they would be under it)
        page.fill('#q', 'LAB7')
        page.wait_for_function("() => document.getElementById('results').style.display !== 'none'")
        page.focus('#moreBtn')
        page.keyboard.press('ArrowDown')
        self.assertFalse(page.is_visible('#results'), label)
        page.keyboard.press('Escape')
        page.fill('#q', '')
        # Tab out of the open menu closes it
        page.click('#moreBtn')
        page.focus('#manageBtn')
        page.keyboard.press('Tab')
        self.assertFalse(page.is_visible('#moreMenu'), label + ': Tab out of the menu left it open')
        # a tap outside closes it and changes nothing else
        page.click('#moreBtn')
        page.mouse.click(5, page.viewport_size['height'] - 5)
        self.assertFalse(page.is_visible('#moreMenu'), label)
        # ... also on a tag: the menu closes, the tag's panel doesn't open from the same tap
        page.click('#moreBtn')
        tag = page.locator('#layer .hs').first
        box = tag.bounding_box()
        page.mouse.click(box['x'] + box['width'] / 2, box['y'] + box['height'] / 2)
        self.assertFalse(page.is_visible('#moreMenu'), label)
        page.wait_for_timeout(300)
        self.assertFalse(page.evaluate("document.getElementById('panel').classList.contains('open')"), label + ': the tap went through')
        page.mouse.click(box['x'] + box['width'] / 2, box['y'] + box['height'] / 2)   # the next tap opens it as before
        page.wait_for_function("() => document.getElementById('panel').classList.contains('open')")
        page.evaluate("closePanel()")
        # the browser's Back closes the menu and stays on the page; Escape leaves no history entry behind
        url = page.url
        page.click('#moreBtn')
        page.go_back()
        page.wait_for_function("() => document.getElementById('moreMenu').hidden")
        self.assertEqual(page.url, url)
        self.assertTrue(page.evaluate("typeof cur !== 'undefined' && !!cur"))
        self.assertEqual(page.get_attribute('#moreBtn', 'aria-expanded'), 'false')
        page.click('#moreBtn')
        page.keyboard.press('Escape')
        page.wait_for_function("() => !history.state || !history.state.kksMenu")
        # the floor: chosen in the menu, it stays in view beside More, which opens the menu on it
        self.assertFalse(page.is_visible('#floorChip'))
        page.evaluate("document.getElementById('floorSel').append(Object.assign(document.createElement('option'), {value: '2', textContent: 'Floor 2'}))")
        page.click('#moreBtn')
        page.select_option('#floorSel', '2')
        self.assertTrue(page.is_visible('#floorChip'), label)
        self.assertEqual(page.text_content('#floorChip'), 'Floor 2')
        self.assertEqual(page.get_attribute('#floorChip', 'aria-label'), 'Showing Floor 2: choose another floor')
        x, y, bw, bh = page.evaluate(BOX, 'floorChip')
        self.assertGreaterEqual(min(bw, bh), 48, label)
        mx, my, mw, mh = page.evaluate(BOX, 'moreBtn')
        self.assertLessEqual(abs(bh - mh), 1, label + ': the floor button is not as tall as More')
        page.keyboard.press('Escape')
        page.screenshot(path=os.path.join(SHOTS, f'phone-header-{label}-floor.png'))
        page.click('#floorChip')
        self.assertTrue(page.is_visible('#moreMenu'))
        self.assertEqual(page.evaluate(FOCUSED), 'floorSel')
        page.select_option('#floorSel', '')
        self.assertFalse(page.is_visible('#floorChip'))
        page.keyboard.press('Escape')
        # a link in the menu that leaves the page takes the menu's history entry with it: Back from Learning comes
        # straight back here, and the next Back leaves (no press that does nothing)
        page.click('#moreBtn')
        page.click('#learnBtn')
        page.wait_for_url('**/learning.html')
        page.wait_for_timeout(2000)   # (its requests done: WebKit reports requests cut by leaving as page errors)
        page.go_back()
        page.wait_for_function("() => typeof cur !== 'undefined' && !!cur", timeout=30000)
        self.assertFalse((page.evaluate("history.state") or {}).get('kksMenu'), label + ': Back landed on the menu\'s entry')
        self.assertFalse(page.is_visible('#moreMenu'))
        self.reload_open(page, label)
        # Shift+Tab to More and Tab again goes back into the menu, also with the floor button showing
        page.evaluate("document.getElementById('floorSel').append(Object.assign(document.createElement('option'), {value: '3', textContent: 'Floor 3'}))")
        page.click('#moreBtn')
        page.select_option('#floorSel', '3')
        page.keyboard.press('Escape')
        self.assertTrue(page.is_visible('#floorChip'))
        page.click('#moreBtn')
        page.keyboard.press('Shift+Tab')
        page.keyboard.press('Tab')
        self.assertEqual(page.evaluate(FOCUSED), 'sysBtn', label)
        self.assertTrue(page.is_visible('#moreMenu'))
        page.select_option('#floorSel', '')
        page.keyboard.press('Escape')
        # the account's row says what it is
        self.assertTrue(page.text_content('#manageBtn').startswith('Account ·'), page.text_content('#manageBtn'))
        # Android's Back (K.back) closes the menu first
        page.click('#moreBtn')
        self.assertTrue(page.evaluate("K.back()"))
        self.assertFalse(page.is_visible('#moreMenu'), label)

    def reload_open(self, page, label):
        """#486: a reload with the menu open opens it again on its own history entry: Back closes it, Forward opens it
        again, and no press of Back or Forward changes nothing"""
        page.evaluate("history.pushState({mark: 1}, '')")   # (an entry of this page to come back from)
        page.click('#moreBtn')
        page.reload()
        page.wait_for_function("() => typeof cur !== 'undefined' && !!cur", timeout=30000)
        page.wait_for_timeout(1200)   # (past any step the page might take at start)
        self.assertTrue(page.is_visible('#moreMenu'), label + ': the reload closed the menu')
        self.assertEqual(page.get_attribute('#moreBtn', 'aria-expanded'), 'true', label)
        self.assertTrue((page.evaluate("history.state") or {}).get('kksMenu'), label + ': not on the menu\'s entry')
        # Back closes it and stays on the page
        page.evaluate("history.back()")
        page.wait_for_function("() => document.getElementById('moreMenu').hidden", timeout=10000)
        self.assertEqual(page.evaluate("history.state"), {'mark': 1}, label + ': not back on the page\'s own entry')
        self.assertEqual(page.get_attribute('#moreBtn', 'aria-expanded'), 'false', label)
        # Forward into the menu's entry opens the menu again (not a page that looks the same), and Back closes it
        page.evaluate("history.forward()")
        page.wait_for_function("() => !document.getElementById('moreMenu').hidden", timeout=10000)
        self.assertTrue((page.evaluate("history.state") or {}).get('kksMenu'), label)
        page.evaluate("history.back()")
        page.wait_for_function("() => document.getElementById('moreMenu').hidden", timeout=10000)
        # ... and the next Back leaves the page's entry
        page.evaluate("history.back()")
        page.wait_for_function("() => !(history.state && history.state.mark)", timeout=10000)
        # the menu's Back works as before after such a start
        page.click('#moreBtn')
        page.go_back()
        page.wait_for_function("() => document.getElementById('moreMenu').hidden")
        self.assertFalse((page.evaluate("history.state") or {}).get('kksMenu'), label)

    def large_text(self, page, label, w):
        """the header's text at twice its size (as a phone's largest text, or a text-only zoom of 200 %, makes it) at
        320 px with long counts: Review and More stay whole, 48 px and inside the window (#555's adversarial review)"""
        page.evaluate("""() => { const r = document.getElementById('revCount'); r.dataset.n = 1234; r.textContent = 1234;
            STATE.queue = 128; updateQueueBadge();
            const els = [document.querySelector('header'), ...document.querySelectorAll('header *')];
            const sizes = els.map(e => parseFloat(getComputedStyle(e).fontSize));
            els.forEach((e, i) => { e.style.fontSize = (sizes[i] * 2) + 'px' }) }""")
        page.wait_for_timeout(300)
        for i in ('revBtn', 'moreBtn'):
            x, y, bw, bh = page.evaluate(BOX, i)
            self.assertGreaterEqual(min(bw, bh), 48, f'{label} large text: {i} {bw}x{bh}')
            self.assertGreaterEqual(x, -0.5, f'{label} large text: {i} starts outside the window')
            self.assertLessEqual(x + bw, w + 0.5, f'{label} large text: {i} ends outside the window at {x + bw}')
        self.assertTrue(page.evaluate("(() => { const b = document.getElementById('moreBtn'); return b.scrollWidth <= b.clientWidth + 1 })()"),
                        f"{label} large text: More's content is cut")
        page.screenshot(path=os.path.join(SHOTS, f'phone-header-{label}-large-text.png'))
        page.reload()
        page.wait_for_function("() => typeof cur !== 'undefined' && cur", timeout=30000)

    def more_place(self, page, label, w):
        """#483: More's place in the header is the same with or without long counts and the floor button"""
        page.evaluate("""for (const [v, t] of [['8', 'Floor 8'], ['9', 'Floor 9: the north pipe rack, upper walkway beside the drum']])
            document.getElementById('floorSel').append(Object.assign(document.createElement('option'), {value: v, textContent: t}))""")
        def state(rev, queue, floor):
            page.evaluate("""([rev, queue, floor]) => { const r = document.getElementById('revCount'); r.dataset.n = rev; r.textContent = rev; STATE.queue = queue;
                updateQueueBadge(); const f = document.getElementById('floorSel'); f.value = floor;
                f.dispatchEvent(new Event('change')) }""", [rev, queue, floor])
            return [round(v) for v in page.evaluate(BOX, 'moreBtn')]
        plain = state(0, 0, '')
        for rev, queue, floor in ((1234, 0, ''), (0, 128, ''), (1234, 128, ''), (99999, 99999, ''), (0, 0, '8'),
                                  (0, 0, '9'), (1234, 128, '8'), (1234, 128, '9')):
            got = state(rev, queue, floor)
            self.assertEqual(got[:2], plain[:2], f'{label}: More moved with Review {rev}, {queue} waiting, floor {floor!r}')
            for i in ('sheetsBtn', 'revBtn', 'moreBtn'):
                x, y, bw, bh = page.evaluate(BOX, i)
                self.assertGreaterEqual(min(bw, bh), 48, f'{label}: {i} {bw}x{bh} with Review {rev}, floor {floor!r}')
                self.assertLessEqual(x + bw, w + 0.5, f'{label}: {i} with Review {rev}, floor {floor!r}')
            if floor:
                x, y, bw, bh = page.evaluate(BOX, 'floorChip')
                self.assertGreaterEqual(min(bw, bh), 48, f'{label}: the floor button with floor {floor!r}')
                self.assertLessEqual(x + bw, w + 0.5, f'{label}: the floor button with floor {floor!r}')
            self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), w, label)
            page.screenshot(path=os.path.join(SHOTS, f'phone-header-{label}-place-{rev}-{queue}-{floor or "all"}.png'))
        # the counts over 99 are short on screen, whole in the buttons' names
        state(1234, 128, '')
        self.assertEqual(page.text_content('#revCount'), '99+')
        self.assertEqual(page.get_attribute('#revBtn', 'aria-label'), 'Review 99+ (1234)')
        self.assertEqual(page.text_content('#moreBtn .count'), '99+')
        self.assertEqual(page.get_attribute('#moreBtn', 'aria-label'), 'More, 99+ (128 waiting for approval)')
        state(99, 99, '')
        self.assertEqual(page.text_content('#revCount'), '99')
        self.assertIsNone(page.get_attribute('#revBtn', 'aria-label'))
        self.assertEqual(page.text_content('#moreBtn .count'), '99')
        # on a wide window the desktop's header shows the whole count again
        state(1234, 0, '')
        vw, vh = page.viewport_size['width'], page.viewport_size['height']
        page.set_viewport_size({'width': 1200, 'height': 800})
        page.wait_for_function("() => !document.querySelector('header').classList.contains('phonehead')")
        self.assertEqual(page.text_content('#revCount'), '1234')
        self.assertIsNone(page.get_attribute('#revBtn', 'aria-label'))
        page.set_viewport_size({'width': vw, 'height': vh})
        page.wait_for_function("() => document.querySelector('header').classList.contains('phonehead')")
        self.assertEqual(page.text_content('#revCount'), '99+')
        state(0, 0, '')

    def queue_count(self, page, label):
        """the approvals waiting (Account's count) show on More while Account is in its menu"""
        page.evaluate("STATE.queue = 3; updateQueueBadge()")
        self.assertEqual(page.get_attribute('#moreBtn', 'aria-label'), 'More, 3 waiting for approval')
        self.assertEqual(page.text_content('#moreBtn .count'), '3')
        self.assertTrue(page.is_visible('#moreBtn .count'), label)
        x, y, bw, bh = page.evaluate(BOX, 'moreBtn')
        self.assertGreaterEqual(min(bw, bh), 48)
        page.screenshot(path=os.path.join(SHOTS, f'phone-header-{label}-queue.png'))
        page.evaluate("STATE.queue = 0; updateQueueBadge()")
        self.assertEqual(page.get_attribute('#moreBtn', 'aria-label'), 'More')
        self.assertFalse(page.is_visible('#moreBtn .count'), label)

    def evidence(self, page, label, w):
        """for the reviewers: the accessibility tree; offline with changes queued; long and Arabic names, hostile text,
        large counts; each still fitting (nothing wider than the window, the controls 48 px)"""
        aria = []
        for what in ('closed', 'open'):
            if what == 'open': page.click('#moreBtn')
            aria.append(f'--- menu {what}\n' + page.locator('header').aria_snapshot())
        page.keyboard.press('Escape')
        page.evaluate("STATE.queue = 3; updateQueueBadge()")
        aria.append('--- 3 waiting for approval\n' + page.locator('header').aria_snapshot())
        with open(os.path.join(SHOTS, f'phone-header-{label}-aria.txt'), 'w') as f: f.write('\n'.join(aria) + '\n')
        # offline, three changes queued (the line wraps, the controls stay)
        page.evaluate("""K.online = false; K.flushSoon = () => {}; K.outbox = K.outbox.concat([{kind: 'equipment', payload: {}},
            {kind: 'equipment', payload: {}}, {kind: 'equipment', payload: {}}]); K.renderStatus()""")
        page.wait_for_function("() => /Offline.*3 queued/.test(document.getElementById('syncStatus').textContent)")
        page.screenshot(path=os.path.join(SHOTS, f'phone-header-{label}-offline.png'))
        # long names, an Arabic name with a code in it, hostile text, large counts
        page.evaluate("""(() => {
            document.querySelector('#sheetsBtn .nm').textContent = 'Feedwater and condensate, train north, pumps 1 to 4, discharge to 14.5 m (sheet 3 of 7)';
            document.getElementById('who').replaceChildren(K.userText('تالا المهندسة 11LAB70AA500 <b>x</b>\u202e reversed\u202c 🙂 ' + 'W'.repeat(40)));
            Object.assign(document.getElementById('revCount'), {textContent: '1234'}).dataset.n = '1234';
            STATE.queue = 128; updateQueueBadge() })()""")
        for i in ('q', 'sheetsBtn', 'revBtn', 'moreBtn'):
            x, y, bw, bh = page.evaluate(BOX, i)
            self.assertGreaterEqual(min(bw, bh), 48, f'{label}: {i} with long text')
            self.assertLessEqual(x + bw, w + 0.5, f'{label}: {i} with long text')
        wide = page.evaluate("w => [...document.querySelectorAll('body *')].filter(e => e.getBoundingClientRect().right > w + 0.5 && !e.closest('#layer,#stage,#stage2')).map(e => (e.id || e.className || e.tagName) + ':' + Math.round(e.getBoundingClientRect().right) + '/' + e.scrollWidth).concat([document.body.scrollWidth, document.querySelector('header').scrollWidth, document.getElementById('app').scrollWidth])", w)
        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), w, f'{label}: long text widened the page: {wide}')
        page.screenshot(path=os.path.join(SHOTS, f'phone-header-{label}-long.png'))
        page.click('#moreBtn')
        mx, my, mw, mh = page.evaluate(BOX, 'moreMenu')
        self.assertLessEqual(mx + mw, w + 0.5, label + ': the menu with a long name')
        self.assertIn('<b>x</b>', page.text_content('#manageBtn'))   # shown as text
        page.screenshot(path=os.path.join(SHOTS, f'phone-header-{label}-long-menu.png'))
        page.keyboard.press('Escape')

    def run_engine(self, name):
        with sync_playwright() as p:
            browser = getattr(p, name).launch()
            # every phone size, by default
            for label, w, h, scale in SIZES:
                ctx, page, errors = self.page_at(browser, w, h, scale)
                self.check_size(page, f'{label}-{name}', w, h)
                if label in ('320', '412-200'):
                    self.more_place(page, f'{label}-{name}', w)
                if label in ('320', 'landscape'):
                    self.evidence(page, f'{label}-{name}', w)
                if label == '320':
                    self.large_text(page, f'{label}-{name}', w)   # (last at this size: it reloads the page)
                if label == '412':
                    self.keyboard(page, f'{label}-{name}')
                    self.queue_count(page, f'{label}-{name}')
                    # turned sideways with the menu open: it fits the new height (its rows reached by scrolling it)
                    page.click('#moreBtn')
                    page.set_viewport_size({'width': 846, 'height': 412})
                    page.wait_for_timeout(300)
                    mx, my, mw, mh = page.evaluate(BOX, 'moreMenu')
                    self.assertLessEqual(my + mh, 412.5, name + ': the turned menu runs off the window')
                    page.keyboard.press('Escape')
                    page.set_viewport_size({'width': 412, 'height': 846})
                    # turned to a wide window with the menu open on Procedures: the desktop's header, each control
                    # back in its place, the focus still on Procedures; and back again
                    page.click('#moreBtn')
                    page.focus('#procBtn')
                    page.set_viewport_size({'width': 1200, 'height': 800})
                    page.wait_for_function("() => !document.querySelector('header').classList.contains('phonehead')")
                    self.assertEqual(page.evaluate(ORDER), DESKTOP, name)
                    self.assertEqual(page.evaluate(FOCUSED), 'procBtn', name)
                    self.assertFalse(page.is_visible('.inmenu'), name)
                    page.set_viewport_size({'width': 412, 'height': 846})
                    page.wait_for_function("() => document.querySelector('header').classList.contains('phonehead')")
                    self.check_size(page, f'{label}-again-{name}', 412, 846)
                    # ?ux= (for trying switched changes) can't turn the released phone header off, and keeps only
                    # the names of switches still waiting (none now); the page's address loses it
                    for q in ('?ux=', '?ux=phone-header,something-else'):
                        page.goto(self.base + '/' + q)
                        page.wait_for_function("() => typeof cur !== 'undefined' && cur", timeout=30000)
                        self.assertEqual(page.locator('#moreBtn').count(), 1, f'{name} {q}')
                        self.assertEqual(page.evaluate("location.search"), '', q)
                        self.assertEqual(page.evaluate("localStorage.getItem('kks-ux')"), '', 'only known switches are kept')
                ctx.close()
                self.assertEqual(errors, [], f'{label}-{name}')
            # layout shift while the page loads (Chromium measures it): the old phone page shifted by 0.2980 (the
            # header filling in after the scripts run, a pre-existing fail with its own issue; measured with the switch
            # off in #481's evidence, refs/ux-evidence/pr-481 phone-header-cls.txt); the phone header must not shift more
            if name == 'chromium':
                ctx, page, errors = self.page_at(browser, 412, 846, 2.625, cls=True)
                page.wait_for_timeout(1500)
                v, shifts = page.evaluate("window.__cls"), page.evaluate("JSON.stringify(window.__shifts || [])")
                ctx.close()
                with open(os.path.join(SHOTS, 'phone-header-cls.txt'), 'w') as f:
                    f.write(f'412 x 846, Chromium: CLS {v:.4f}; shifts {shifts}\n')
                print(f'phone header CLS at 412 x 846 in Chromium: {v:.4f} (#481 measured 0.1808; the old phone page 0.2980)')
                self.assertLessEqual(v, 0.2980 + 0.001, 'the phone header shifts more than the old phone page')
            # a desktop window: the desktop's header
            ctx, page, errors = self.page_at(browser, 1200, 800, 1)
            self.assertEqual(page.evaluate(ORDER), DESKTOP, name)
            self.assertEqual(page.locator('#moreBtn').count(), 0)
            ctx.close()
            browser.close()
            self.assertEqual(errors, [], name)

    def test_chromium(self): self.run_engine('chromium')
    def test_firefox(self): self.run_engine('firefox')
    def test_webkit(self): self.run_engine('webkit')


if __name__ == '__main__':
    unittest.main()

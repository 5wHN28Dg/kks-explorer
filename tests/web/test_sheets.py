"""systems.js KSys.fold, KSys.sheetIndex and KSys.sheetsView (the web client's ports of core model.foldText,
model.merge's per-sheet counts and views.sheetsView's filter) on tests/web/sheets-vectors.json, made by the core itself
(make_sheets_vectors.nim), in Chromium, Firefox and WebKit: every query's sheets, order, counts and the system codes
each was found by, and the fold of every Latin and Arabic character the core treats apart, exactly as the Nim core.
  .venv/bin/python tests/web/test_sheets.py"""
import json, os, unittest
from playwright.sync_api import sync_playwright

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))

RUN = r"""(V) => {
  const idx = KSys.sheetIndex(V.tags);
  return {cases: V.cases.map(c => KSys.sheetsView(V.sheets, idx, c.q)), folds: V.folds.map(f => KSys.fold(f.s)),
          none: KSys.sheetsView(null, null, 'x'), noIndex: KSys.sheetsView(V.sheets.slice(0, 2), null, '')} }"""


class Sheets(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(REPO, 'systems.js'), encoding='utf-8') as f:
            cls.js = f.read()
        with open(os.path.join(REPO, 'tests', 'web', 'sheets-vectors.json'), encoding='utf-8') as f:
            cls.v = json.load(f)

    def check(self, engine):
        with sync_playwright() as p:
            b = getattr(p, engine).launch()
            pg = b.new_page()
            pg.set_content('<!doctype html><meta charset=utf-8><body></body>')
            pg.add_script_tag(content=self.js)
            got = pg.evaluate(RUN, self.v)
            b.close()
        for c, g in zip(self.v['cases'], got['cases']):
            self.assertEqual(g, c['want'], repr(c['q']))
        for f, g in zip(self.v['folds'], got['folds']):
            self.assertEqual(g, f['want'], repr(f['s']))
        self.assertEqual(got['none'], [])
        self.assertEqual([x['tags'] for x in got['noIndex']], [0, 0])
        # the vectors cover what they should: no match, name matches only, system matches after name matches, two codes
        wants = [c['want'] for c in self.v['cases']]
        self.assertIn([], wants)
        self.assertTrue(any(w and not w[0]['via'] and w[-1]['via'] for w in wants))
        self.assertTrue(any(len(x['via']) > 1 for w in wants for x in w))
        self.assertTrue(any(f['want'] != f['s'] for f in self.v['folds']))

    def test_chromium(self): self.check('chromium')
    def test_firefox(self): self.check('firefox')
    def test_webkit(self): self.check('webkit')


if __name__ == '__main__':
    unittest.main()

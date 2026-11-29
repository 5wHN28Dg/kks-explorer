## The courses on Windows (docs/COURSES.md, decision 0036): the Learning tab lists them; a course opens in its own
## window with the rail (a list) on the left and the page on the right. Text runs become RTF in read-only RichEdit
## controls (every course string escaped: `\`, `{`, `}`, non-ASCII as \uN), links found and marked in reading order.
## The page is rebuilt from its state after each answer (the scroll position and the focused control are kept), so
## the questions need no incremental widget updates. Page logic: apps/common/coursestate.nim.

import std/[strutils, tables, sets, sequtils, unicode, math]
import kks/[json, courses, model, applink]
import appstate, coursestate
import w32, ui, win, coursefig, photos, coursertf, theme

proc viewNew(h: HWND): pointer {.importc: "kks_view_new", cdecl.}
proc viewFree(v: pointer) {.importc: "kks_view_free", cdecl.}
proc viewResize(v: pointer, w, h: cint) {.importc: "kks_view_resize", cdecl.}
proc viewBitmap(v: pointer, bgra: pointer, w, h: cint): cint {.importc: "kks_view_bitmap", cdecl.}
proc viewBegin(v: pointer, r, g, b: cfloat): cint {.importc: "kks_view_begin", cdecl.}
proc viewDrawBitmap(v: pointer, h: cint, x0, y0, x1, y1: cfloat, smooth: cint) {.importc: "kks_view_draw_bitmap", cdecl.}
proc viewEnd(v: pointer): cint {.importc: "kks_view_end", cdecl.}
proc jxlDecode(data: pointer, n: csize_t, w, h: ptr cint): pointer {.importc: "kks_jxl_decode", cdecl.}
proc cfree(p: pointer) {.importc: "kks_free", cdecl.}

# ---------------------------------------------------------------- the course window

type
  QState = object
    picked: seq[int]          ## options picked, in order
    chosen: seq[int]          ## order questions: steps placed
    checked: bool
  CW = ref object
    w: Win
    c: Course
    hwnd, rail, railGo: HWND
    railRows: seq[string]     ## the rail's rows as put in (a wrapped rail measures them)
    goTo: proc (i: int)       ## open the rail's i-th page
    page: Page
    pageId: string
    q: Table[string, QState]  ## by question id with its suffix
    worked: int
    recall: seq[JNode]
    items: seq[Item]          ## the test or placement as drawn when the page opened
    figs: Table[string, Figure]
    drill: (JNode, float, string)
    drillCats: HashSet[string]
    drillAnswer: string
    vocab: (JNode, seq[JNode])
    vocabPick: int
    stats: (int, int, int)    ## drills: answered, right, streak
    focusKey: string
    keys: Table[string, HWND]

var courseWins = initTable[HWND, CW]()
var openById = initTable[string, CW]()

proc show(cw: CW, id: string, keepScroll = false)
proc openCourseWindow*(w: Win, id: string, page = "")

proc toFront(h: HWND) =
  if IsIconic(h) != 0: ShowWindow(h, SW_RESTORE)
  discard SetForegroundWindow(h)

proc openCode*(w: Win, code: string) =
  ## a code's link (a course's, or walkdown://kks/…): its tag on its drawing, with the panel (core findCode)
  let (ok, t) = w.m.findCode(code)
  if not ok:
    w.toast(code & " is not on any sheet")
    return
  w.selectTag(t.id, true)     # it shows the sheet (after asking whether to drop a selection)
  toFront(w.hwnd)

proc openAppLink*(w: Win, uri: string, joined: bool) =
  ## a walkdown:// link from another app (decision 0058: on the command line, or handed over by a second start):
  ## read by the core, strictly; a code opens its tag, a course its window; anything else, or a device that hasn't
  ## joined (`joined` false: the setup screen is up), does nothing
  let l = parseAppLink(uri)
  if l.kind == "" or not joined or w.m == nil: return
  toFront(w.hwnd)
  case l.kind
  of "kks": w.openCode(l.code)
  of "course": openCourseWindow(w, l.course, l.page)
  else: discard

proc follow(cw: CW, target: string) =
  if target.startsWith("page:"): cw.show(target[5 .. ^1])
  elif target.startsWith("course:"):
    let parts = target[7 .. ^1].split('#', 1)
    openCourseWindow(cw.w, parts[0], if parts.len > 1: parts[1] else: "")
  elif target.startsWith("kks:"):
    cw.w.openCode(target[4 .. ^1])
  elif target.startsWith("https://"):
    discard ShellExecuteW(nil, newWideCString("open"), newWideCString(target), nil, nil, 1)

proc rebuild(cw: CW) = cw.show(cw.pageId, keepScroll = true)

proc key(cw: CW, k: string, h: HWND) = cw.keys[k] = h

proc flowOut(cw: CW, f: var Flow) =
  if f.rtf.len > 0:
    cw.page.rich(rtfHead(uiDark) & f.rtf & "}", f.links)
    f = Flow()

# ---- pictures inside the page
type Pic = ref object
  hwnd: HWND
  v: pointer
  px: seq[byte]
  w, h: int
  bmp: cint
var pics = initTable[HWND, Pic]()
var picClass = false
proc picProc(h: HWND, m: UINT, wp: WPARAM, lp: LPARAM): LRESULT {.stdcall.} =
  let p = pics.getOrDefault(h)
  if p == nil: return DefWindowProcW(h, m, wp, lp)
  case m
  of WM_PAINT:
    var ps: PAINTSTRUCT
    discard BeginPaint(h, addr ps)
    var r: RECT
    GetClientRect(h, addr r)
    if viewBegin(p.v, 0.97, 0.98, 0.98) != 0:
      if p.bmp == 0: p.bmp = viewBitmap(p.v, addr p.px[0], cint(p.w), cint(p.h))
      viewDrawBitmap(p.v, p.bmp, 0, 0, cfloat(r.right), cfloat(r.bottom), 1)
      if viewEnd(p.v) == 0: p.bmp = 0
    EndPaint(h, addr ps)
    return 0
  of WM_ERASEBKGND: return 1
  of WM_SIZE:
    viewResize(p.v, cint(loword(lp)), cint(hiword(lp)))
    InvalidateRect(h, nil, 0)
    return 0
  of WM_DESTROY:
    viewFree(p.v)
    pics.del h
    return 0
  else: discard
  DefWindowProcW(h, m, wp, lp)

proc picture(cw: CW, im: JNode) =
  let (ok, data) = cw.w.a.courseImage(im["file"].s)
  var iw, ih: cint
  let px = if ok and data.len > 0: jxlDecode(unsafeAddr data[0], csize_t(data.len), addr iw, addr ih) else: nil
  if px == nil:
    cw.page.dim("(picture not available: " & im["alt"].s & ")")
    return
  if not picClass:
    let cls = newWideCString("KKSPicture")
    var wc = WNDCLASSEXW(cbSize: UINT(sizeof(WNDCLASSEXW)), lpfnWndProc: picProc, hInstance: hinst,
                         hCursor: LoadCursorW(nil, IDC_ARROW), lpszClassName: cls)
    discard RegisterClassExW(addr wc)
    picClass = true
  let p = Pic(w: int(iw), h: int(ih))
  p.px = newSeq[byte](p.w * p.h * 4)
  copyMem(addr p.px[0], px, p.px.len)
  cfree(px)
  p.hwnd = CreateWindowExW(0, newWideCString("KKSPicture"), newWideCString(im["alt"].s), WS_CHILD or WS_VISIBLE,
                           0, 0, 10, 10, cw.page.hwnd, nil, hinst, nil)
  p.v = viewNew(p.hwnd)
  pics[p.hwnd] = p
  # at most 680 DIPs wide and 420 tall
  let s = min(680.0 / float(p.w), 420.0 / float(p.h))
  cw.page.aspect(p.hwnd, int(float(p.w) * s), int(float(p.h) * s))
  var f = Flow()
  if im["caption"].len > 0: f.para(im["caption"], "\\sa20\\fs19\\cf3")
  if im["credit"].len > 0: f.para(im["credit"], "\\sa100\\fs17\\cf3")
  cw.flowOut(f)

# ---- figures
proc figure(cw: CW, id: string, n: int) =
  let f = cw.c.doc["figures"][id]
  let k = cw.pageId & "/" & id & "/" & $n
  cw.page.label(f["title"].s)
  let v = figureView(cw.page.hwnd, f, cw.figs.getOrDefault(k))
  cw.figs[k] = v.ev
  cw.page.aspect(v.hwnd, int(f["w"].num), int(f["h"].num))
  if not v.ev.isStatic:
    v.status = cw.page.dim("")
    let st = v.ev.status()
    if st.kind == jStr: v.status.setText(st.s)
    let ev = v.ev
    # what the controls say, after a frame and after every control: the status line, the slider with its text, and
    # Play or Pause. (Only a frame used to bring them up to date: with the figure paused, moving the slider redrew
    # the picture under a status line of the old value, and a slider that pauses a playing figure left "Pause" on
    # the button; found 2026-10-13.)
    let refresh = proc () =
      let s = ev.status()
      if s.kind == jStr and v.status != nil: v.status.setText(s.s)
      if v.slider != nil:
        SendMessageW(v.slider, TBM_SETPOS, 1, LPARAM(int(ev.v * 1000)))
        v.sliderOut.setText(ev.sliderText().s)
      if v.playBtn != nil:
        let want = if ev.playing: "Pause" else: "Play"
        if v.playBtn.text != want: v.playBtn.setText(want)
    let playLabel = if ev.playing: "Pause" else: "Play"
    let btns = cw.page.buttons(@[(playLabel, proc () =
      if ev.playing: ev.pause() else: ev.play()
      cw.focusKey = k & "/play"
      cw.rebuild())])
    cw.key(k & "/play", btns[0])
    v.playBtn = btns[0]
    if f.get("slider") != nil:
      let sl = cw.page.slider(f["slider"]["label"].s, ev.v, proc (x: float) =
        ev.setSlider(x)
        ev.tick(0)
        refresh()
        InvalidateRect(v.hwnd, nil, 0))
      v.slider = sl
      v.sliderOut = cw.page.dim(ev.sliderText().s)
    if f.get("toggles") != nil:
      let tgs = f["toggles"].elems
      for ti in 0 ..< tgs.len:
        closureScope:
          let kk = tgs[ti]["key"].s
          cw.page.check(tgs[ti]["label"].s, ev.toggles.getOrDefault(kk) >= 0.5, proc (on: bool) =
            ev.toggle(kk)
            refresh()
            InvalidateRect(v.hwnd, nil, 0))
    if f.get("modes") != nil:
      cw.page.radios(f["modes"].elems.mapIt(it["label"].s), ev.mode, proc (i: int) =
        ev.setMode(i)
        refresh()
        InvalidateRect(v.hwnd, nil, 0))
    v.onTick = refresh
  if f["caption"].len > 0:
    var fl = Flow()
    fl.para(f["caption"], "\\sa100\\fs19\\cf3")
    cw.flowOut(fl)

proc kksTool(cw: CW) =
  let e = cw.page.field("KKS code", "11 LAB 70 AA 500")
  let T = cw.w.m.kksTables
  proc look(table, k: string): string =
    if T != nil and T.get(table) != nil and T[table].get(k) != nil: T[table][k].s else: "not in the plant tables"
  let res = cw.page.label("Type a code, then Decode.")
  cw.page.buttons(("Decode", proc () =
    let raw = e.text.toUpperAscii.multiReplace((" ", ""), ("_", ""), (".", ""), ("-", ""))
    if raw.len < 12 or not (raw[0 .. 1].allCharsInSet(Digits) and raw[2 .. 4].allCharsInSet(UppercaseLetters) and
                            raw[5 .. 6].allCharsInSet(Digits) and raw[7 .. 8].allCharsInSet(UppercaseLetters) and
                            raw[9 .. 11].allCharsInSet(Digits)):
      res.setText("Can't read that code. Expected something like 11 LAB 70 AA 500.")
    else:
      res.setText("Unit " & raw[0 .. 1] & ": " & look("blocks", raw[0 .. 1]) & "\nSystem " & raw[2 .. 4] & ": " &
                  look("systems", raw[2 .. 4]) & "\nSystem number " & raw[5 .. 6] & "\nEquipment type " & raw[7 .. 8] &
                  ": " & look("components", raw[7 .. 8]) & "\nEquipment number " & raw[9 .. 11])
    cw.page.layout()), ("Find on the drawings", proc () =
    cw.follow("kks:" & e.text.toUpperAscii.replace(" ", ""))))

proc blocks(cw: CW, bs: JNode) =
  var f = Flow()
  var n = 0
  for b in bs.elems:
    if b.get("figure") != nil:
      cw.flowOut(f)
      cw.figure(b["figure"].s, n)
      inc n
    elif b.get("image") != nil:
      cw.flowOut(f)
      cw.picture(b["image"])
    elif b.get("tool") != nil:
      cw.flowOut(f)
      cw.kksTool()
    else: f.blockRtf(b)
  cw.flowOut(f)

# ---- questions
type QOpts = object
  suffix, label: string
  once: bool
  onAnswer: proc (ok: bool)

proc question(cw: CW, q: JNode, o: QOpts) =
  let id = q["id"].s & o.suffix
  var st = cw.q.getOrDefault(id)
  let typ = q["type"].s
  cw.page.dim(questionHeading(o.label, typ, plain(q["src"])))
  var f = Flow()
  if typ == "scenario": f.panelRtf(q["panel"])
  f.rtf.add "\\pard" & (if typ == "scenario": "\\sb120" else: "") & "\\sa80{\\b "
  f.runRtf(q["q"])
  f.rtf.add "}\\par\n"
  cw.flowOut(f)
  if typ == "order":
    let steps = q["steps"].elems
    var order = toSeq(0 ..< steps.len)
    # a fixed shuffle per question (the page is rebuilt often)
    var h = 0
    for ch in id: h = h * 31 + ord(ch)
    for i in countdown(order.high, 1):
      h = (h * 1103515245 + 12345) and 0x7fffffff
      swap(order[i], order[h mod (i + 1)])
    proc takeBack(ii: int): proc () =
      result = proc () =
        var s2 = cw.q.getOrDefault(id)
        s2.chosen.keepItIf(it != ii)
        s2.checked = false
        cw.q[id] = s2
        cw.focusKey = id & "/pool"
        cw.rebuild()
    proc place(ii: int): proc () =
      result = proc () =
        var s2 = cw.q.getOrDefault(id)
        s2.chosen.add ii
        s2.checked = false
        cw.q[id] = s2
        cw.focusKey = id & "/pool"
        cw.rebuild()
    var specs: seq[(string, proc ())]
    for k, i in st.chosen:
      specs.add ($(k + 1) & ". " & plain(steps[i]) & (if st.checked: (if i == k: "  (right place)" else: "  (wrong place)") else: ""), takeBack(i))
    if specs.len > 0:
      cw.page.dim("Your order (press a step to take it back):")
      cw.page.tallButtons(specs)
    var pool: seq[(string, proc ())]
    for i in order:
      if i notin st.chosen: pool.add ("· " & plain(steps[i]), place(i))
    if pool.len > 0:
      cw.page.dim("Steps to place:")
      let bs = cw.page.tallButtons(pool)
      cw.key(id & "/pool", bs[0])
    let bs = cw.page.buttons(("Check order", proc () =
      var s2 = cw.q.getOrDefault(id)
      s2.checked = true
      cw.q[id] = s2
      if s2.chosen.len == steps.len and toSeq(0 ..< steps.len) == s2.chosen: cw.c.markSolved(id)
      cw.focusKey = id & "/check"
      cw.rebuild()), ("Start again", proc () =
      cw.q[id] = QState()
      cw.rebuild()))
    cw.key(id & "/check", bs[0])
    if st.checked:
      if st.chosen.len < steps.len: cw.page.label("Not finished. Place all " & $steps.len & " steps first.")
      else:
        var good = 0
        for k, i in st.chosen:
          if i == k: inc good
        cw.page.label(if good == steps.len: "Right: all in the right order." else: $good & " of " & $steps.len & " in the right place.")
    cw.page.space(14)
    return
  let opts = q["options"].elems
  let locked = o.once and st.picked.len > 0
  proc pickOpt(ii: int): proc () =
    result = proc () =
      var s2 = cw.q.getOrDefault(id)
      if o.once and s2.picked.len > 0: return
      let first = s2.picked.len == 0
      s2.picked.add ii
      cw.q[id] = s2
      let right = opts[ii]["right"].b
      if right: cw.c.markSolved(id)
      if first and o.onAnswer != nil: o.onAnswer(right)
      cw.focusKey = id & "/" & $ii
      cw.rebuild()
  var specs: seq[(string, proc ())]
  for i, opt in opts:
    var mark = ""
    if i in st.picked: mark = if opt["right"].b: "  ✓ right" else: "  ✗ not quite"
    elif locked and opt["right"].b: mark = "  ✓ the right answer"
    specs.add (plain(opt["text"]) & mark, pickOpt(i))
  let bs = cw.page.tallButtons(specs)
  for i, b in bs: cw.key(id & "/" & $i, b)
  if st.picked.len > 0:
    let last = opts[st.picked[^1]]
    var fb = Flow()
    fb.rtf.add "\\pard\\sa60{\\b\\cf" & (if last["right"].b: "5 Right." else: "4 Not quite.") & "} "
    fb.runRtf(last["why"])
    fb.rtf.add "\\par\n"
    if locked and not last["right"].b:
      for x in opts:
        if x["right"].b:
          fb.rtf.add "\\pard\\sa60{\\b\\cf5 Correct answer:} "
          fb.runRtf(x["text"])
          fb.rtf.add " "
          fb.runRtf(x["why"])
          fb.rtf.add "\\par\n"
    cw.flowOut(fb)
  cw.page.space(14)

# ---- pages
proc head(cw: CW, eyebrow: string, title: JNode) =
  cw.page.dim(eyebrow.toUpperAscii)
  cw.page.title(plain(title))

proc section(cw: CW, text: string) =
  cw.page.space(10)
  cw.page.title(text)

proc modulePage(cw: CW, m: JNode) =
  cw.head("Module " & m["n"].s, m["title"])
  if m["goals"].len > 0:
    var f = Flow()
    f.rtf.add "\\pard\\sa40{\\b\\fs19\\cf3 AFTER THIS MODULE YOU CAN}\\par\n"
    for g in m["goals"].elems:
      f.rtf.add "\\pard\\fi-300\\li400\\sa40\\tx400 \\u8226?\\tab "
      f.runRtf(g)
      f.rtf.add "\\par\n"
    cw.flowOut(f)
  if cw.recall.len > 0:
    cw.section("From earlier modules")
    cw.page.label("Two questions from what you have already covered. Answer from memory.")
    for q in cw.recall: cw.question(q, QOpts(suffix: "_r", label: "Recall"))
  cw.section("Guess first")
  cw.question(m["warm"], QOpts(label: "Before the lesson"))
  cw.section(if m["n"].s == "0": "About this course" else: "The lesson")
  cw.blocks(m["body"])
  if m["worked"].kind != jNull:
    cw.section("Worked example")
    var f = Flow()
    f.workedRtf(m["worked"], cw.worked)
    cw.flowOut(f)
    let total = m["worked"]["steps"].len
    if cw.worked < total:
      let bs = cw.page.buttons(("Predict the next step, then reveal it", proc () =
        inc cw.worked
        cw.focusKey = "worked"
        cw.rebuild()))
      cw.key("worked", bs[0])
    else: cw.page.dim("All steps shown")
  if m["practice"].len > 0:
    cw.section("Practice")
    cw.page.label("Every wrong answer tells you why. Retry until each is right.")
    for q in m["practice"].elems: cw.question(q, QOpts())
  if m.get("bridge") != nil:
    cw.section(plain(m["bridge"]["title"]))
    if m["bridge"]["intro"].len > 0: cw.page.label(plain(m["bridge"]["intro"]))
    for q in m["bridge"]["questions"].elems: cw.question(q, QOpts(label: "Bridge"))

proc answersOf(cw: CW, suffix: string): seq[(Item, bool)] =
  for it in cw.items:
    let st = cw.q.getOrDefault(it.q["id"].s & suffix)
    if st.picked.len > 0: result.add (it, it.q["options"][st.picked[0]]["right"].b)

proc placementPage(cw: CW, p: JNode) =
  cw.head("Test", p["title"])
  cw.blocks(p["intro"])
  for i, it in cw.items:
    cw.question(it.q, QOpts(suffix: "_p", once: true, label: "Q" & $(i + 1) & " · " & cw.c.pageTitle(cw.c.module(it.module))))
  cw.section("Your plan")
  let ans = cw.answersOf("_p")
  if ans.len < cw.items.len:
    cw.page.dim("Answer all " & $cw.items.len & " to see which modules to take.")
    return
  let (take, skip) = cw.c.placementPlan(ans.mapIt((it[0].module, it[1])))
  if skip != cw.c.skip: cw.c.setSkip(skip)
  cw.page.label("Take:")
  proc go(id: string): proc () =
    result = proc () = cw.show(id)
  var specs: seq[(string, proc ())]
  for m in take: specs.add (cw.c.pageTitle(m), go(m["id"].s))
  if specs.len > 0: discard cw.page.buttons(specs) else: discard cw.page.dim("none.")
  var names: seq[string]
  for m in cw.c.mods:
    if m["id"].s in skip: names.add cw.c.pageTitle(m)
  cw.page.label("Can skip: " & (if names.len > 0: names.join(", ") else: "none."))

proc testPage(cw: CW, p: JNode) =
  cw.head("Test", p["title"])
  cw.blocks(p["intro"])
  if cw.c.finalBest > 0: cw.page.dim("Your best so far: " & $cw.c.finalBest)
  for i, it in cw.items:
    cw.question(it.q, QOpts(suffix: "_f", once: true, label: "Question " & $(i + 1) & " of " & $cw.items.len))
  cw.section("Result")
  let ans = cw.answersOf("_f")
  let score = ans.countIt(it[1])
  cw.page.label(testResult(score, ans.len, cw.items.len))
  if ans.len == cw.items.len:
    cw.c.recordScore(score)
    cw.blocks(if score >= int(p["pass"].num): p["on_pass"] else: p["on_fail"])
    var missed: seq[string]
    for (it, ok) in ans:
      if not ok and it.module notin missed: missed.add it.module
    if missed.len > 0:
      cw.page.label("Revisit:")
      proc go(id: string): proc () =
        result = proc () = cw.show(id)
      var specs: seq[(string, proc ())]
      for id in missed: specs.add (cw.c.pageTitle(cw.c.module(id)), go(id))
      cw.page.buttons(specs)

proc vocabPage(cw: CW, p: JNode) =
  cw.head("Practice", p["title"])
  cw.blocks(p["intro"])
  let G = cw.c.doc["glossary"].elems
  if cw.vocab[0] == nil:
    let cur = pick(G)
    var others = shuffled(G.filterIt(it["term"].s != cur["term"].s))
    others.setLen(min(3, others.len))
    cw.vocab = (cur, shuffled(@[cur] & others))
    cw.vocabPick = -1
  let (cur, choices) = cw.vocab
  let (n, ok, streak) = cw.stats
  if n > 0: cw.page.dim($ok & "/" & $n & " right · streak " & $streak)
  cw.page.dim("Module " & cw.c.pageTitle(cw.c.module(cur["module"].s)))
  cw.page.title(cur["term"].s)
  proc choose(ii: int): proc () =
    result = proc () =
      if cw.vocabPick >= 0: return
      cw.vocabPick = ii
      let right = choices[ii] == cur
      cw.stats = (cw.stats[0] + 1, cw.stats[1] + ord(right), if right: cw.stats[2] + 1 else: 0)
      cw.focusKey = "vocab/" & $ii
      cw.rebuild()
  var specs: seq[(string, proc ())]
  for i, g in choices:
    var mark = ""
    if cw.vocabPick >= 0:
      if g == cur: mark = "  ✓ right"
      elif i == cw.vocabPick: mark = "  ✗ the meaning of " & g["term"].s
    specs.add (plain(g["meaning"]) & mark, choose(i))
  let bs = cw.page.tallButtons(specs)
  for i, b in bs: cw.key("vocab/" & $i, b)
  let nb = cw.page.buttons(("Next term", proc () =
    cw.vocab = (nil, @[])
    cw.focusKey = "vocab/next"
    cw.rebuild()))
  cw.key("vocab/next", nb[0])

proc readingPage(cw: CW, p: JNode) =
  cw.head("Practice", p["title"])
  cw.blocks(p["intro"])
  var cats: seq[string]
  for it in p["items"].elems:
    if it["cat"].s notin cats: cats.add it["cat"].s
  if cw.drillCats.len == 0 and cw.drill[0] == nil: cw.drillCats = toHashSet(cats)
  proc toggleCat(cc: string): proc (on: bool) =
    result = proc (on: bool) =
      if on: cw.drillCats.incl cc else: cw.drillCats.excl cc
      cw.drill = (nil, 0.0, "")
      cw.rebuild()
  for c in cats: cw.page.check(c, c in cw.drillCats, toggleCat(c))
  let pool = p["items"].elems.filterIt(it["cat"].s in cw.drillCats)
  if pool.len == 0:
    cw.page.label("Pick at least one topic.")
    return
  if cw.drill[0] == nil:
    let d = pick(pool)
    let v = pick(d["values"].elems).num
    cw.drill = (d, v, judge(d, v))
    cw.drillAnswer = ""
  let (d, v, want) = cw.drill
  let (n, ok, streak) = cw.stats
  if n > 0: cw.page.dim($ok & "/" & $n & " right · streak " & $streak)
  cw.page.dim(plain(d["name"]))
  cw.page.title(readingText(v, d["unit"].s) & " " & d["unit"].s)
  if d["context"].len > 0: cw.page.dim(plain(d["context"]))
  const Lbl = {"ok": "within limits", "alarm": "in alarm", "act": "beyond the action limit"}.toTable
  proc answer(aa: string): proc () =
    result = proc () =
      if cw.drillAnswer.len > 0: return
      cw.drillAnswer = aa
      let right = aa == want
      cw.stats = (cw.stats[0] + 1, cw.stats[1] + ord(right), if right: cw.stats[2] + 1 else: 0)
      cw.focusKey = "drill/" & aa
      cw.rebuild()
  var specs: seq[(string, proc ())]
  for (a, t) in [("ok", "Within limits (no alarm)"), ("alarm", "Alarm (investigate, correct)"), ("act", "Beyond limit (stop, hold, trip, don't start)")]:
    var mark = ""
    if cw.drillAnswer.len > 0:
      if a == want: mark = "  ✓"
      elif a == cw.drillAnswer: mark = "  ✗"
    specs.add (t & mark, answer(a))
  let bs = cw.page.tallButtons(specs)
  for i, a in ["ok", "alarm", "act"]: cw.key("drill/" & a, bs[i])
  if cw.drillAnswer.len > 0:
    var f = Flow()
    f.rtf.add "\\pard\\sa60{\\b\\cf" & (if cw.drillAnswer == want: "5 Right: " else: "4 Not quite: ") & rtfEsc(Lbl[want]) & ".} "
    f.runRtf(d["note"])
    f.rtf.add "\\par\n"
    cw.flowOut(f)
  let nb = cw.page.buttons(("Next reading", proc () =
    cw.drill = (nil, 0.0, "")
    cw.focusKey = "drill/next"
    cw.rebuild()))
  cw.key("drill/next", nb[0])

proc glossaryPage(cw: CW, p: JNode) =
  cw.head("Reference", p["title"])
  cw.blocks(p["intro"])
  for m in cw.c.mods:
    var rows = newArr()
    for g in cw.c.doc["glossary"].elems:
      if g["module"].s == m["id"].s:
        rows.elems.add newArr(@[newArr(@[newObj(@[("b", newArr(@[newStr(g["term"].s)]))])]), g["meaning"]])
    if rows.len > 0:
      cw.section(m["n"].s & " · " & plain(m["title"]))
      var f = Flow()
      f.tableRtf(newObj(@[("head", newArr(@[newArr(@[newStr("Term")]), newArr(@[newStr("Meaning")])])), ("rows", rows),
                          ("num", newArr())]))
      cw.flowOut(f)

proc fillRail(cw: CW) =
  var rows: seq[string]
  for p in cw.c.pages:
    let id = p["id"].s
    var t = cw.c.pageTitle(p)
    if p["kind"].s == "module":
      if cw.c.done(p): t.add "  ✓"
      if id in cw.c.skip: t.add "  (can skip)"
    rows.add t
  cw.railRows = rows
  let top = SendMessageW(cw.rail, 0x018E'u32, 0, 0)        # LB_GETTOPINDEX: the place in the list stays
  setRows(cw.rail, rows)
  if top > 0: SendMessageW(cw.rail, 0x0197'u32, WPARAM(top), 0)   # LB_SETTOPINDEX
  let i = cw.c.pages.mapIt(it["id"].s).find(cw.pageId)
  if i >= 0: SendMessageW(cw.rail, LB_SETCURSEL, WPARAM(i), 0)
  let (done, total) = cw.c.progress
  cw.hwnd.setText(cw.c.doc["title"].s & " — " & $done & " of " & $total & " solved")

proc show(cw: CW, id: string, keepScroll = false) =
  let p = cw.c.page(id)
  if p == nil: return
  let fresh = id != cw.pageId or not keepScroll
  if fresh:
    cw.q.clear()
    cw.worked = 0
    cw.figs.clear()
    cw.drill = (nil, 0.0, "")
    cw.vocab = (nil, @[])
    cw.stats = (0, 0, 0)
    case p["kind"].s
    of "module": cw.recall = cw.c.recall(p)
    of "placement", "test": cw.items = cw.c.items(p)
    else: discard
  let scroll = if fresh: 0 else: cw.page.scroll
  cw.pageId = id
  cw.c.setLast(id)
  cw.keys.clear()
  cw.page.clear()
  case p["kind"].s
  of "module": cw.modulePage(p)
  of "placement": cw.placementPage(p)
  of "test": cw.testPage(p)
  of "vocab_drill": cw.vocabPage(p)
  of "reading_drill": cw.readingPage(p)
  of "glossary": cw.glossaryPage(p)
  else:
    cw.head(p["eyebrow"].s, p["title"])
    cw.blocks(p["intro"])
    cw.blocks(p["body"])
  # previous / next
  let i = cw.c.pages.find(p)
  var nav: seq[(string, proc ())]
  if i > 0:
    let prv = cw.c.pages[i - 1]["id"].s
    nav.add ("← " & cw.c.pageTitle(cw.c.pages[i - 1]), proc () = cw.show(prv))
  if i + 1 < cw.c.pages.len:
    let nxt = cw.c.pages[i + 1]["id"].s
    nav.add (cw.c.pageTitle(cw.c.pages[i + 1]) & " →", proc () = cw.show(nxt))
  cw.page.space(16)
  cw.page.buttons(nav)
  cw.page.layout()
  if scroll > 0: cw.page.scrollTo(scroll)
  if cw.focusKey.len > 0 and cw.focusKey in cw.keys: SetFocus(cw.keys[cw.focusKey])
  cw.focusKey = ""
  cw.fillRail()

proc GetWindowLongPtrW(h: HWND, i: int32): int {.importc, stdcall, header: "<windows.h>".}
proc SetWindowLongPtrW(h: HWND, i: int32, v: int): int {.importc, stdcall, header: "<windows.h>", discardable.}

type
  DRAWITEMSTRUCT {.importc, header: "<windows.h>".} = object
    itemID, itemState: UINT
    hwndItem: HWND
    hDC: HDC
    rcItem: RECT
  MEASUREITEMSTRUCT {.importc, header: "<windows.h>".} = object
    itemID, itemHeight: UINT
proc CreateSolidBrush(c: DWORD): pointer {.importc, stdcall, header: "<windows.h>".}
proc FillRect(dc: HDC, r: ptr RECT, b: pointer): int32 {.importc, stdcall, header: "<windows.h>", discardable.}
proc DeleteObject(o: pointer): int32 {.importc, stdcall, header: "<windows.h>", discardable.}
proc SelectObject(dc: HDC, o: pointer): pointer {.importc, stdcall, header: "<windows.h>", discardable.}
proc SetTextColor(dc: HDC, c: DWORD): DWORD {.importc, stdcall, header: "<windows.h>", discardable.}
proc SetBkMode(dc: HDC, m: int32): int32 {.importc, stdcall, header: "<windows.h>", discardable.}
proc DrawTextW(dc: HDC, s: WideCString, n: int32, r: ptr RECT, f: UINT): int32 {.importc, stdcall, header: "<windows.h>", discardable.}
proc DrawFocusRect(dc: HDC, r: ptr RECT): int32 {.importc, stdcall, header: "<windows.h>", discardable.}
proc GetSysColor(i: cint): DWORD {.importc, stdcall, header: "<windows.h>".}

proc railWraps(cw: CW): bool = (uint32(GetWindowLongPtrW(cw.rail, -16)) and 0x0020'u32) != 0   # LBS_OWNERDRAWVARIABLE

proc SetWindowPos(h, after: HWND, x, y, cx, cy: int32, flags: UINT): BOOL {.importc, stdcall, header: "<windows.h>", discardable.}

proc makeRail(cw: CW) =
  ## the course's pages in a list beside the page. At a larger text size its rows wrap onto as many lines as their
  ## titles need (owner-drawn, LBS_OWNERDRAWVARIABLE): a narrow rail never cuts a title (#512); at 100 % as released
  var hadFocus = false
  if cw.rail != nil:
    hadFocus = GetFocus() == cw.rail
    forgetControl(cw.rail)
    DestroyWindow(cw.rail)
    cw.rail = nil                     # (the new rail's WM_MEASUREITEM comes before it is put here)
  # LBS_OWNERDRAWVARIABLE, LBS_HASSTRINGS, LBS_DISABLENOSCROLL: the scroll bar always there, so each row is measured
  # at the width it is drawn at (with the bar appearing only once the list overflowed, the rows measured before were
  # measured wider and lost their last line, #512's second recheck)
  # With the dark colours at 100 % (the switch win-dark-ui), one line per row as released, drawn here (LBS_OWNERDRAWFIXED,
  # LBS_HASSTRINGS) so the rail takes the dark theme for its scroll bar (#511)
  let wrap = if textScale > 1.0: 0x0020'u32 or 0x0040'u32 or 0x1000'u32
             elif ownedRows(): 0x0010'u32 or 0x0040'u32
             else: 0'u32
  let (rl, _) = control(cw.hwnd, "LISTBOX", "Course contents", WS_TABSTOP or WS_VSCROLL or LBS_NOTIFY or
                        LBS_NOINTEGRALHEIGHT or wrap, WS_EX_CLIENTEDGE)
  cw.rail = rl
  onSelectList(rl, cw.goTo)
  onActivateList(rl, cw.goTo)
  # (made again: where the old one was in the Tab order, after the page and before its button, with the keyboard)
  if cw.page != nil: SetWindowPos(rl, cw.page.hwnd, 0, 0, 0, 0, 0x0013'u32)    # SWP_NOSIZE, NOMOVE, NOACTIVATE
  if hadFocus: SetFocus(rl)

const RailText = 0x10'u32 or 0x800'u32 or 0x2000'u32
  ## DT_WORDBREAK, DT_NOPREFIX, DT_EDITCONTROL: a title wraps at its spaces, and a word wider than the rail is broken
  ## onto the next line rather than cut

proc GetDC(h: HWND): HDC {.importc, stdcall, header: "<windows.h>".}
proc ReleaseDC(h: HWND, dc: HDC): int32 {.importc, stdcall, header: "<windows.h>", discardable.}

proc textWidthOf(h: HWND, t: string): int =
  ## how wide `t` is on one line in the normal font
  let dc = GetDC(h)
  let old = SelectObject(dc, fontNormal)
  var m = RECT()
  DrawTextW(dc, newWideCString(t), -1, addr m, 0x400'u32 or 0x20'u32 or 0x800'u32)     # DT_CALCRECT, SINGLELINE, NOPREFIX
  SelectObject(dc, old)
  ReleaseDC(h, dc)
  int(m.right - m.left)

proc railRowHeight(cw: CW, i: int): int =
  var r: RECT
  GetClientRect(cw.rail, addr r)
  let t = if i in 0 ..< cw.railRows.len: cw.railRows[i] else: " "
  let dc = GetDC(cw.rail)
  let old = SelectObject(dc, fontNormal)
  var m = RECT(left: 0, top: 0, right: int32(max(10, int(r.right) - int(px(8)))), bottom: 0)
  DrawTextW(dc, newWideCString(t), -1, addr m, RailText or 0x400'u32)      # DT_CALCRECT
  SelectObject(dc, old)
  ReleaseDC(cw.rail, dc)
  min(255, int(m.bottom - m.top) + int(px(6)))      # (a list box's row is at most 255 px: LB_SETITEMHEIGHT)

proc courseProc(h: HWND, m: UINT, wp: WPARAM, lp: LPARAM): LRESULT {.stdcall.} =
  let cw = courseWins.getOrDefault(h)
  try:
    case m
    of 0x002C'u32:      # WM_MEASUREITEM: a wrapped rail's row, as tall as its title needs (one line: a plain row's)
      let mi = cast[ptr MEASUREITEMSTRUCT](lp)
      if cw == nil or cw.rail == nil or not cw.railWraps:
        mi.itemHeight = UINT(plainRowHeight(h))       # (also as the rail is made, before it is known here)
        return 1
      mi.itemHeight = UINT(cw.railRowHeight(int(mi.itemID)))
      return 1
    of 0x002B'u32:      # WM_DRAWITEM: a wrapped rail's row
      if cw != nil:
        let di = cast[ptr DRAWITEMSTRUCT](lp)
        let i = int(cast[int32](di.itemID))
        let selected = (di.itemState and 1) != 0                              # ODS_SELECTED
        var r = di.rcItem
        if not cw.railWraps:          # (one line, as a plain list box's row)
          if i in 0 ..< cw.railRows.len: drawOwnedPlain(di.hDC, r, cw.railRows[i], selected)
          if (di.itemState and 0x10) != 0 and (di.itemState and 0x200) == 0: DrawFocusRect(di.hDC, addr r)      # ODS_FOCUS
          return 1
        let b = CreateSolidBrush(if selected: GetSysColor(13) else: themeColor(rSurface))   # COLOR_HIGHLIGHT
        FillRect(di.hDC, addr r, b)
        DeleteObject(b)
        if i in 0 ..< cw.railRows.len:
          let old = SelectObject(di.hDC, fontNormal)
          SetBkMode(di.hDC, 1)
          SetTextColor(di.hDC, if selected: GetSysColor(14) else: themeColor(rText))       # COLOR_HIGHLIGHTTEXT
          var t = RECT(left: r.left + px(4), top: r.top + px(3), right: r.right - px(4), bottom: r.bottom)
          DrawTextW(di.hDC, newWideCString(cw.railRows[i]), -1, addr t, RailText)
          SelectObject(di.hDC, old)
        if (di.itemState and 0x10) != 0 and (di.itemState and 0x200) == 0: DrawFocusRect(di.hDC, addr r)        # ODS_FOCUS
        return 1
    of WM_SIZE:
      if cw != nil:
        # the rail grows with the text (at 100 % as released: 260): to 35 % of the window, never narrower than released
        # while the window has room for the page beside it (at most half of it), and the page kept at least 220 wide
        # where the window allows
        let W = loword(lp)
        let least = min(int(tx(260)), W * 35 div 100)
        let rw = if textScale == 1.0: px(260)
                 else: int32(min(max(least, min(int(px(260)), W div 2)), max(W - int(px(220)), least)))
        # the button under the rail: one line at 100 % (as released); with a larger text, its label wraps onto as
        # many lines as the rail's width needs
        let H = int(hiword(lp))
        if textScale == 1.0:
          if (uint32(GetWindowLongPtrW(cw.rail, -16)) and 0x0010'u32) != 0:      # (drawn here: its rows in the font now)
            SendMessageW(cw.rail, 0x01A0'u32, 0, LPARAM(plainRowHeight(cw.rail)))   # LB_SETITEMHEIGHT
          SetWindowLongPtrW(cw.railGo, -16, GetWindowLongPtrW(cw.railGo, -16) and not 0x2000)
          MoveWindow(cw.rail, 0, 0, rw, int32(H) - px(40), 1)
          MoveWindow(cw.railGo, px(4), int32(H) - px(36), rw - px(8), px(32), 1)
          MoveWindow(cw.page.hwnd, rw, 0, int32(W) - rw, int32(H), 1)
        else:
          # the button under the rail, its label wrapped onto as many lines as it needs; when even its longest word is
          # wider than the rail (a narrow window, a large text), it spans the window's foot, under the rail and page
          SetWindowLongPtrW(cw.railGo, -16, GetWindowLongPtrW(cw.railGo, -16) or 0x2000)    # BS_MULTILINE
          var widest = 0
          for word in cw.railGo.text.split(' '): widest = max(widest, textWidthOf(cw.railGo, word))
          let wide = widest + int(px(28)) > int(rw) - int(px(8))
          let bw = if wide: W - int(px(8)) else: int(rw) - int(px(8))
          let gh = max(int(tx(32)), textHeight(cw.railGo, cw.railGo.text, bw - int(px(16))) + int(px(12)))
          MoveWindow(cw.rail, 0, 0, rw, int32(H - gh - int(px(8))), 1)
          MoveWindow(cw.railGo, px(4), int32(H - gh - int(px(4))), int32(bw), int32(gh), 1)
          MoveWindow(cw.page.hwnd, rw, 0, int32(W) - rw, int32(if wide: H - gh - int(px(8)) else: H), 1)
          if cw.railWraps: cw.fillRail()          # (its rows measured again at the rail's width)
      return 0
    of WM_COMMAND:
      if dispatchCommand(wp, lp): return 0
    of WM_DESTROY:
      if cw != nil:
        forgetControl(cw.rail)        # its own two controls (the page forgets its own)
        forgetControl(cw.railGo)
        courseWins.del h
        openById.del cw.c.id
      return 0
    else: discard
  except CatchableError as e: report(e)
  DefWindowProcW(h, m, wp, lp)

var courseClass = false
var themeHooked = false
var fontsHooked = false

proc openCourseWindow*(w: Win, id: string, page = "") =
  if id in openById:
    let cw = openById[id]
    if page.len > 0 and page != cw.pageId: cw.show(page)     # (the page shown: kept as it is, answers and all)
    discard SetForegroundWindow(cw.hwnd)
    return
  let c = openCourse(w.a, id)
  if c == nil:
    w.toast("That course is not available on this device")
    return
  if not courseClass:
    let cls = newWideCString("KKSCourse")
    var wc = WNDCLASSEXW(cbSize: UINT(sizeof(WNDCLASSEXW)), lpfnWndProc: courseProc, hInstance: hinst,
                         hCursor: LoadCursorW(nil, IDC_ARROW), hbrBackground: GetSysColorBrush(COLOR_WINDOW),
                         lpszClassName: cls)
    discard RegisterClassExW(addr wc)
    courseClass = true
  let cw = CW(w: w, c: c)
  cw.hwnd = CreateWindowExW(WS_EX_CONTROLPARENT, newWideCString("KKSCourse"), newWideCString(c.doc["title"].s),
                            WS_OVERLAPPEDWINDOW, CW_USEDEFAULT, CW_USEDEFAULT, px(1180), px(860), nil, nil, hinst, nil)
  # never taller or wider than the work area (small laptop screens)
  var wa: RECT
  SystemParametersInfoW(0x0030, 0, addr wa, 0)         # SPI_GETWORKAREA
  MoveWindow(cw.hwnd, wa.left + 20, wa.top + 10, min(px(1180), wa.right - wa.left - 40), min(px(860), wa.bottom - wa.top - 20), 0)
  courseWins[cw.hwnd] = cw
  openById[id] = cw
  if not fontsHooked:      # new fonts (text size, scaling): the rail and its button laid out again in them
    fontsHooked = true
    afterFonts.add proc () =
      for h, x in courseWins:
        if x.railWraps != (textScale > 1.0):     # (the rail made again for the new size: wrapped rows or as released)
          x.makeRail()
          x.fillRail()
        var r: RECT
        GetClientRect(h, addr r)
        SendMessageW(h, WM_SIZE, 0, LPARAM((int(r.bottom) shl 16) or int(r.right)))
        if x.railWraps: x.fillRail()             # (its rows measured again at the rail's new width and font)
  if not themeHooked:       # the theme changed (theme.nim): open courses made again in its colours, where they were
    themeHooked = true
    onThemeChange.add proc () =
      for _, x in courseWins: x.rebuild()
  cw.page = newPage(cw.hwnd)
  let pages = c.pages
  proc go(i: int) =
    if i >= 0 and i < pages.len and pages[i]["id"].s != cw.pageId: cw.show(pages[i]["id"].s)
  cw.goTo = go
  cw.makeRail()
  # a list item has no Invoke for UI Automation: a button opens the selected page (as in the main window)
  let (gb, _) = control(cw.hwnd, "BUTTON", "Open the selected page", WS_TABSTOP or BS_PUSHBUTTON)
  cw.railGo = gb
  onClick(gb, proc () = go(int(SendMessageW(cw.rail, LB_GETCURSEL, 0, 0))))
  ui.onLink = proc (target: string) =
    for _, x in courseWins:
      if GetForegroundWindow() == x.hwnd:
        x.follow(target)
        return
    cw.follow(target)
  c.onProgress.add proc () = cw.fillRail()
  var r: RECT
  GetClientRect(cw.hwnd, addr r)
  SendMessageW(cw.hwnd, WM_SIZE, 0, LPARAM(int(r.right) or (int(r.bottom) shl 16)))
  cw.show(if page.len > 0 and c.page(page) != nil: page else: c.startPage()["id"].s)
  ShowWindow(cw.hwnd, SW_SHOW)

proc pairingPart(w: Win, p: Page) =
  ## "Your devices": pairing by code (PROTOCOL-v2 §17, decision 0062), so that progress follows the person
  p.title("Your devices")
  let (ready, prs) = pairing(w.a)
  if not ready: p.dim(NotReadyNote)
  elif prs.len == 0: p.dim("No other device of yours can pair yet. Open the Learning tab on it once it has synced.")
  else:
    p.dim(PairHelp)
    for ri in 0 ..< prs.len:
      closureScope:      # each button its own device (closures in a loop share variables)
        let r = prs[ri]
        let dev = r.device
        p.label(rowTitle(r) & ": " & rowStatus(r))
        proc done(why: string) =
          if why.len > 0: w.toast(why)
          w.rebuildSide()
        if r.state == "compare":
          p.buttons(("Codes match with " & rowTitle(r), proc () = done(pairConfirm(w.a, r))))
        if r.state != "paired":
          p.buttons(((if r.state in ["compare", "waiting"]: "Pair again with " else: "Pair with ") & rowTitle(r),
                     proc () = done(pairStart(w.a, dev))))
  p.buttons(("Check again", proc () = w.rebuildSide()))

proc learningTab*(w: Win, p: Page) =
  ## the side's Learning tab: the courses with their progress
  let cs = listCourses(w.a)
  if cs.len == 0:
    p.dim("No courses on this device yet.")
    return
  var rows: seq[string]
  for cr in cs:
    var n = 0
    try:
      let d = w.a.call("GET", "/api/progress", nil, {"course": cr.id}.toTable)["data"]
      if d.get("solved") != nil:
        let o = parseStrict(d["solved"].s)
        for q in cr.questions:
          if o.get(q) != nil and o[q].kind == jBool and o[q].b: inc n
    except CatchableError: discard
    rows.add cr.title & " — " & $n & " of " & $cr.questions.len & " solved"
  p.list(rows, 26 * cs.len + 8, onActivate = (proc (i: int) = w.openCourseWindow(cs[i].id)), openLabel = "Open the course")
  p.dim(PrivacyNote)
  w.pairingPart(p)

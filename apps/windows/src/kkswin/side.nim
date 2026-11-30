## The left column (R2, R5, R7; the GNOME app's sidebar + sidepages.nim): search, the sheet list, floors, sheet notes,
## marking a missed tag; procedures with their steps and link mode; the review queue.

import std/[strutils, tables, sets, sequtils, math, algorithm]
import kks/json
import kks/model
import appstate
import kksl/dbstore
import w32, ui, win, viewer, systems, multi, coverage, links, darkcolor
from syncwords import uxOn

proc kksLiveRegion(h: HWND): cint {.importc: "kks_live_region", cdecl.}
proc kksLiveChanged(h: HWND) {.importc: "kks_live_changed", cdecl.}

proc s(n: JNode, k: string): string =
  if n != nil and n.get(k) != nil and n[k].isStr: n[k].s else: ""

proc links(w: Win): seq[JNode] =
  if w.m.state != nil and w.m.state.get("links") != nil: w.m.state["links"].elems else: @[]

proc tagsWithCode(w: Win, code: string): seq[Tag] =
  for t in w.m.tags:
    if t.full == code: result.add t

proc reselect(l: HWND, ids: seq[string], id: string) =
  ## after the rows were put in place: the row of `id` selected again (none when it has gone)
  let i = if id.len > 0: ids.find(id) else: -1
  if i >= 0 or SendMessageW(l, LB_GETCURSEL, 0, 0) >= 0: SendMessageW(l, LB_SETCURSEL, cast[WPARAM](i), 0)

# ---------------------------------------------------------------- drawings

proc sheetRow(w: Win, si: SheetInfo, via: seq[string] = @[]): string =
  let st = w.m.sheetStats.getOrDefault(si.id)      # (counted once per load by model.merge)
  si.name & "  (" & $st.tags & (if st.tags == 1: " tag" else: " tags") & (if st.review > 0: ", " & $st.review & " to review" else: "") &
    (if via.len > 0: "; has " & via.join(" and ") & " tags" else: "") & ")"

proc sheetRows(w: Win): seq[string] =
  for si in w.m.sheets: result.add w.sheetRow(si)

proc filteredSheets(w: Win): (seq[string], seq[string]) =
  ## the sheet list under its filter (core model.sheetMatches): (sheet ids, rows); "no match" is a row of its own
  for x in w.m.sheetMatches(w.sheetQuery):
    let si = w.m.sheets[x.index]
    result[0].add si.id
    result[1].add w.sheetRow(si, x.via)
  if result[0].len == 0 and w.sheetQuery.strip.len > 0:
    result[1].add "No sheet matches “" & w.sheetQuery.strip & "”. Try part of the name, or a system code like LAB."

proc sheetsCount(w: Win, shown: int): string =
  let n = w.m.sheets.len
  let all = if n == 1: "1 sheet" else: $n & " sheets"
  if w.sheetQuery.strip.len == 0: all else: $shown & " of " & all

proc floorsInUse(w: Win): seq[string] =
  for t in w.m.tags:
    let f = s(w.m.equipment(t.full), "floor").strip
    if f.len > 0 and f notin result: result.add f
  result.sort(proc (a, b: string): int = cmp(try: parseInt(a) except ValueError: 99, try: parseInt(b) except ValueError: 99))

proc drawingsShape(w: Win): seq[string] =
  ## what decides which controls the Drawings tab has (not only their texts): the sheets, the floors in use, the open
  ## sheet's notes and the modes
  result = @[w.sheet, $w.picking, $w.v.marking, w.floorsInUse.join("\n")]
  for si in w.m.sheets: result.add si.id
  let (ok, si) = w.m.sheetById(w.sheet)
  if ok: result.add si.notes

proc drawingsTab(w: Win, p: Page) =
  var results: seq[Tag]
  var marks: seq[string]        ## each result's photo coverage ("" = no code: no mark)
  var shownRows: seq[string]
  var resList: HWND
  proc idAt(i: int): string = results[i].id
  proc fill(q: string, keep = false) =
    ## keep (a sync under the keyboard): the rows put in place, the selected result still selected
    let cur = int(SendMessageW(resList, LB_GETCURSEL, 0, 0))
    # (a copy, from a proc: `let was = results[cur].id` was a view into `results`, which is replaced just below, and
    # read freed memory: the selection was dropped, seen in the e2e; `results` lives in the closures' environment, so
    # the compiler did not see it change)
    let was = if keep and cur >= 0 and cur < results.len: idAt(cur) else: ""
    results = if q.strip.len >= 2: w.m.search(q.strip) else: @[]
    var rows: seq[string]
    # each result's photo mark, and the same in words at the end of its text (what a screen reader reads)
    let covers = if results.len > 0: w.m.photoCovers else: initTable[string, string]()
    marks.setLen(0)
    for t in results:
      let (ok, si) = w.m.sheetById(t.sheet)
      marks.add (if t.full.len > 0: covers.getOrDefault(t.full, "none") else: "")
      rows.add (if t.full.len > 0: t.full else: "(unread)") & "   " & w.m.kindName(t) & " · " & (if ok: si.name else: t.sheet) &
               (if t.full.len > 0: " · " & photoStateWords(marks[^1]) else: "")
    if q.strip.len >= 2 and rows.len == 0: rows = @["Nothing found"]
    shownRows = rows
    if keep:
      resList.updateRows(rows)
      var ids: seq[string]
      for t in results: ids.add t.id
      resList.reselect(ids, was)
    else: resList.setRows(rows)
  var search: HWND
  search = p.field("Search equipment by KKS code or description", "", onChange = proc () = fill(search.text))
  sendText(search, EM_SETCUEBANNER, 1, "e.g. LAB70AA500 or feed water")
  # the select mode: a result toggles its tag (the keyboard's way to select several)
  resList = p.pictureList(@[], (proc (dc: HDC, r: RECT, item: int, selected: bool) =
    if item < 0 or item >= shownRows.len: return
    let mark = if item < marks.len: marks[item] else: ""
    drawRow(dc, r, shownRows[item], selected, (if mark.len > 0: px(26) else: px(6)))
    if mark.len > 0: drawPhotoMark(dc, r, mark, selected)), 264, onActivate = (proc (i: int) =
    if i >= results.len: return
    if w.picking:
      # the result's code joins (or leaves) the selection; the drawing stays (equipment in one place is often on
      # different P&IDs), and a result of this drawing is brought into view
      let t = results[i]
      if t.sheet == w.sheet:
        let (okS, si) = w.m.sheetById(t.sheet)
        let sc = if okS and si.scale > 0: si.scale else: 2.0
        w.v.centerOn(t.bbox[0] / sc, t.bbox[1] / sc, t.bbox[2] / sc, t.bbox[3] / sc)
      w.togglePick(t.id)
    else: w.selectTag(results[i].id, true)), openLabel = (if w.picking: "Select or unselect" else: "Show on the drawing"))
  # what the mark before a result means (its text ends with the same in words)
  p.dim("Photos: ring no photos · half disc equipment photo only · square tag plate photo only · disc equipment and tag plate photos")
  p.dim(if w.picking: "Select tags: Enter or double-click a result to select or unselect its code, on any drawing (this one stays)."
        else: "Enter or double-click a result to show it on its drawing.")
  p.buttons(("Equipment by system…", proc () = w.openSystems()),   # every code, block → system → kind
            ("Coverage…", proc () = w.openCoverage()))           # what is checked, placed and photographed
  p.title("Sheets")
  let filtering = uxOn("sheet-search")        # the sheet list's filter, until the owner's check (UI and UX policy 8.5)
  var shownIds: seq[string]                   ## the sheet each row opens (the rows follow the filter)
  var rows: seq[string]
  if filtering: (shownIds, rows) = w.filteredSheets
  else:
    rows = w.sheetRows
    shownIds = w.m.sheets.mapIt(it.id)
  if w.m.sheets.len == 0: p.dim("Waiting for the drawings. They arrive with the next sync from a device that has them.")
  var sl, sheetQ, countL: HWND
  proc selectShown() =
    let i = shownIds.find(w.sheet)
    SendMessageW(sl, LB_SETCURSEL, cast[WPARAM](i), 0)
  if filtering and w.m.sheets.len > 0:
    sheetQ = p.field("Filter sheets", w.sheetQuery, onChange = proc () =
      if sheetQ.text == w.sheetQuery: return
      w.sheetQuery = sheetQ.text
      (shownIds, rows) = w.filteredSheets
      sl.setRows(rows)
      selectShown()
      SendMessageW(sl, 0x0197'u32, 0, 0)       # LB_SETTOPINDEX: the first match (Enter opens it) in view
      countL.setText(w.sheetsCount(shownIds.len))
      kksLiveChanged(countL))                  # read out, the focus staying in the field
    sendText(sheetQ, EM_SETCUEBANNER, 1, "Name or system code, e.g. LAB")
    onEnter(sheetQ, proc () =                  # Enter: the first sheet listed (an empty field opens nothing)
      if w.sheetQuery.strip.len > 0 and shownIds.len > 0: w.showSheet(shownIds[0]))
    onEscapeKey(sheetQ, proc () =              # Escape: the field empties
      if sheetQ.text.len > 0: sheetQ.setText(""))
    countL = p.dim(w.sheetsCount(shownIds.len))
    discard kksLiveRegion(countL)
  # (its height from every sheet, not the rows a filter kept: the side is made again with the filter kept)
  sl = p.list(rows, 26 * min(10, max(1, max(rows.len, w.m.sheets.len))) + 6, onSelect = proc (i: int) =
    if i < shownIds.len: w.showSheet(shownIds[i]))
  selectShown()
  if w.sheetQuery.strip.len > 0: SendMessageW(sl, 0x0197'u32, 0, 0)   # LB_SETTOPINDEX: the first match in view
  # floors in use (R5)
  let floors = w.floorsInUse
  if floors.len > 0:
    p.title("Floor")
    let fl = p.list(@["All floors"] & floors.mapIt("Floor " & it), 26 * min(6, floors.len + 1) + 6, onSelect = proc (i: int) =
      w.floor = if i == 0: "" else: floors[i - 1]
      w.applyHighlights()
      w.toast(if w.floor.len == 0: "All floors" else: "Showing floor " & w.floor & ": other tags are dimmed"))
    SendMessageW(fl, LB_SETCURSEL, WPARAM(if w.floor.len == 0: 0 else: floors.find(w.floor) + 1), 0)
  let (ok, si) = w.m.sheetById(w.sheet)
  if ok and si.notes.len > 0:
    p.title("Notes on this sheet")
    for n in si.notes: p.label(n)
  if ok:
    p.space()
    p.buttons(("Connectors on this sheet…", proc () = w.openConnectors()))   # where its lines continue
    p.check("Colour tags by photos", w.v.coverage, proc (on: bool) =
      w.v.coverage = on
      InvalidateRect(w.v.hwnd, nil, 0)
      w.toast(if on: "Tags by photos: green both · amber equipment only · blue tag plate only · red none" else: "Tags by how they were read"))
    # dark drawings: a PDF reader's dark mode for the sheets (lightness inverted, hue kept; photos never change),
    # remembered on this device (its store, like sync_peers)
    # Three choices (the user, 2026-11-16: the drawings can stay dark, or light, whatever the theme; until then they
    # follow Windows' app mode).
    p.label(DarkSetting)
    p.radios(@DarkModeLabels, ord(w.darkMode), proc (i: int) = w.setDarkMode(DarkMode(i)))
    # the select mode: one photo, place or note for several tags (multi.nim); a check box, so its state is exposed
    p.check("Select tags", w.picking, proc (on: bool) =
      if on != w.picking:
        if on: w.startPicking() else: w.stopPicking())
    p.buttons(("Fit the sheet (0)", proc () = w.v.fit()),      # the whole sheet again, centred (as GNOME and the web)
              ((if w.v.marking: "Stop marking" else: "Mark a missing tag"), proc () =
      if w.picking: w.stopPicking()
      w.v.marking = not w.v.marking
      w.toast(if w.v.marking: "Drag a box around the tag the app missed" else: "")
      w.rebuildSideKeeping()))
  # a sync under the keyboard (#168): the search's results and the sheets' counts change in place; a change of the
  # controls themselves (a new sheet or floor, the open sheet's notes) waits until the keyboard has left
  w.sidePicked = proc (): string =
    let i = int(SendMessageW(resList, LB_GETCURSEL, 0, 0))
    if IsWindow(resList) != 0 and i >= 0 and i < results.len: results[i].id else: ""
  w.sideRepick = proc (id: string) =
    if IsWindow(resList) != 0: resList.reselect(results.mapIt(it.id), id)
  let shape = w.drawingsShape
  w.sideUpdate = proc (): bool =
    if IsWindow(sl) == 0 or IsWindow(resList) == 0 or IsWindow(search) == 0: return false
    # the rows open `shownIds` by position: new texts only when they are still the same sheets in the same places
    if filtering:
      let (ids, now) = w.filteredSheets
      if ids == shownIds: sl.updateRows(now)
    elif w.m.sheets.mapIt(it.id) == shownIds: sl.updateRows(w.sheetRows)
    fill(search.text, keep = true)
    w.drawingsShape == shape

# ---------------------------------------------------------------- procedures

proc procedureDetail(w: Win, p: Page, id: string) =
  let pr = w.m.procById(id)
  if pr == nil: return
  p.buttons(("‹ All procedures", proc () =
    w.activeProc = ""
    w.linkProc = ""
    w.applyHighlights()
    w.rebuildSide()))
  p.title(s(pr, "id") & "  " & s(pr, "title"))
  var path: seq[string]
  if pr.get("path") != nil:
    for x in pr["path"].elems: path.add x.s
  # `source`: a procedure from another document (tools/procedure_import.py); else the operation manual's page
  let src = if s(pr, "source").len > 0: s(pr, "source") else: "manual page " & (if pr.get("page") != nil: $pr["page"].i else: "?")
  p.dim(path.join(" › ") & " · " & src)
  let ls = w.links.filterIt(it["proc"].s == id)
  if ls.len == 0:
    p.dim("No equipment linked yet. The manual names equipment by description, not KKS: choose “Link equipment” on a " &
          "step, then click the matching tags on the drawing (or use Link in a tag's panel).")
  if s(pr, "intro").len > 0: p.label(s(pr, "intro"))
  if w.linkProc == id:
    p.buttons(("Done linking step " & $w.linkStep, proc () =
      w.linkProc = ""
      w.toast("")
      w.rebuildSide()
      w.rebuildPanelKeeping()))
  let lp1 = toSeq(pr["steps"].elems)
  for lp1i in 0 ..< lp1.len:
    closureScope:
      let st = lp1[lp1i]
      let n = int(st["n"].i)
      p.label($n & ")  " & s(st, "text"))
      var specs: seq[(string, proc ())]
      let lp2 = toSeq(ls.filterIt(int(it["step"].i) == n))
      for lp2i in 0 ..< lp2.len:
        closureScope:
          let l = lp2[lp2i]
          let k = l["kks"].s
          let ts = w.tagsWithCode(k)
          specs.add (k, proc () =
            if ts.len > 0:
              w.selectTag(ts[0].id, true)     # it shows the sheet (after asking whether to drop a selection)
            else: w.toast(k & " is not on any sheet"))
          specs.add ("Unlink " & k, proc () =
            # asked first (#365): linking it again takes several steps (the GNOME and web apps offer Undo instead)
            if not ask(w.hwnd, "Unlink " & k & " from step " & $n & "?", "The step no longer lists it, on every device. + Link equipment links it again.", "Unlink"): return
            discard w.submit("link", newObj(@[("proc", newStr(id)), ("step", newInt(n)), ("kks", newStr(k)), ("on", newBool(false))]),
                             "unlink " & k)
            w.loadModel()
            w.applyHighlights()
            w.rebuildSide())
      specs.add ("+ Link equipment", proc () =
        w.linkProc = id
        w.linkStep = n
        w.toast("Click tags on the drawing (or Link in a tag's panel) to link them to step " & $n & " of " & id)
        w.rebuildSide()
        w.rebuildPanelKeeping())
      p.buttons(specs)

proc proceduresTab(w: Win, p: Page) =
  if w.activeProc.len > 0:
    w.procedureDetail(p, w.activeProc)
    return
  if w.m.procs == nil or w.m.procs.elems.len == 0:
    p.dim("No procedures yet: they come with the plant data.")
    return
  var shown: seq[JNode]
  var lst: HWND
  proc hayOf(pr: JNode): string =
    result = (s(pr, "id") & " " & s(pr, "title")).toLowerAscii
    for x in pr["path"].elems: result.add " " & x.s.toLowerAscii
    for st in pr["steps"].elems: result.add " " & s(st, "text").toLowerAscii
  proc fill(q: string, keep = false) =
    ## keep (a sync under the keyboard): the rows put in place, the selected procedure still selected
    let cur = int(SendMessageW(lst, LB_GETCURSEL, 0, 0))
    let was = if keep and cur >= 0 and cur < shown.len: s(shown[cur], "id") else: ""
    let query = q.strip.toLowerAscii
    shown = w.m.procs.elems.filterIt(query.len == 0 or query in hayOf(it))
    var counts = initCountTable[string]()
    for l in w.links: counts.inc l["proc"].s
    let rows = shown.mapIt(s(it, "id") & "  " & s(it, "title") & "   (" & $it["steps"].elems.len & " steps" &
                           (if counts[s(it, "id")] > 0: ", " & $counts[s(it, "id")] & " linked" else: "") & ")")
    if keep:
      lst.updateRows(rows)
      lst.reselect(shown.mapIt(s(it, "id")), was)
    else: lst.setRows(rows)
  var q: HWND
  q = p.field("Search procedures", "", onChange = proc () = fill(q.text))
  lst = p.list(@[], 480, onActivate = (proc (i: int) =
    if i < shown.len:
      w.activeProc = s(shown[i], "id")
      w.applyHighlights()
      w.rebuildSide()), openLabel = "Open the procedure")
  p.dim("Enter or double-click a procedure to open it.")
  fill("")
  # a sync while the search has the keyboard (#168: it was emptied under the typing): the list follows in place
  w.sidePicked = proc (): string =
    let i = int(SendMessageW(lst, LB_GETCURSEL, 0, 0))
    if IsWindow(lst) != 0 and i >= 0 and i < shown.len: s(shown[i], "id") else: ""
  w.sideRepick = proc (id: string) =
    if IsWindow(lst) != 0: lst.reselect(shown.mapIt(s(it, "id")), id)
  w.sideUpdate = proc (): bool =
    if IsWindow(lst) == 0 or IsWindow(q) == 0 or w.m.procs == nil: return false
    fill(q.text, keep = true)
    true

# ---------------------------------------------------------------- the review queue

proc reviewTab(w: Win, p: Page) =
  let reviews = if w.m.state != nil: w.m.state.get("reviews") else: nil
  var todo: seq[Tag]
  for t in w.m.tags:
    if t.status == "review" and (reviews == nil or reviews.get(t.id) == nil): todo.add t
  p.title("Readings to check")
  if todo.len == 0:
    p.dim("Nothing to check: every reading was confirmed or rejected.")
    return
  var rows: seq[string]
  for t in todo:
    let (ok, si) = w.m.sheetById(t.sheet)
    rows.add (if s(t.suggestion, "kks").len > 0: s(t.suggestion, "kks") else: t.read[0] & " / " & t.read[1]) &
             "   " & (if ok: si.name else: t.sheet) & " · " & $int(round(t.conf * 100)) & " %"
  p.list(rows, 480, onActivate = (proc (i: int) =
    if i < todo.len: w.selectTag(todo[i].id, true)), openLabel = "Check it on the drawing")
  p.dim("Enter or double-click a reading to check it on the drawing.")

proc buildSide*(w: Win, manage: proc (p: Page)) =
  let p = w.side
  p.clear()
  case w.tab
  of "procedures": w.proceduresTab(p)
  of "review": w.reviewTab(p)
  of "manage": manage(p)
  else: w.drawingsTab(p)
  p.layout()

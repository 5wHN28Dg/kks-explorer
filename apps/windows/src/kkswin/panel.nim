## The equipment panel (R3–R6; the GNOME app's panel.nim): what the drawing says, the location list, the person's
## own data (read-only until Edit), where else the code appears, procedures, photos, and the review of uncertain
## readings.

import std/[strutils, math, sets, tables, sequtils, times]
import kks/json
import kks/[model, views, fieldrules]
import appstate
import w32, ui, win, photos

proc s(n: JNode, k: string): string =
  if n != nil and n.get(k) != nil and n[k].isStr: n[k].s else: ""

proc day(n: JNode): string =
  if n == nil or n.kind != jInt or n.i <= 0: "" else: fromUnix(n.i).local.format("yyyy-MM-dd")

proc byLine*(who: JNode): string =
  ## "by Ali User, 2026-10-08" (who set a field: /api/state equipment_by); "" when unknown (v1-imported values)
  if who == nil or who.kind != jObj: return ""
  let name = s(who, "by_name")
  if name.len == 0: return ""
  let d = day(who.get("at"))
  "by " & name & (if d.len > 0: ", " & d else: "")

proc normKks(s: string): string =
  for c in s.toUpperAscii:
    if c notin Whitespace: result.add c

proc kksLiveRegion(h: HWND): cint {.importc: "kks_live_region", cdecl.}
proc kksLiveChanged(h: HWND) {.importc: "kks_live_changed", cdecl.}

proc valuesOf(custom: JNode, key: string): seq[string] =
  ## every value of the custom field `key` in a custom list, in order (a second row of the same name counts too)
  if custom != nil and custom.kind == jArr:
    for c in custom.elems:
      if s(c, "k") == key: result.add s(c, "v")

proc validKks(code: string): bool =
  code.len >= 12 and code[0 .. 1].allCharsInSet(Digits) and code[2 .. 4].allCharsInSet(UppercaseLetters) and
    code[5 .. 6].allCharsInSet(Digits) and code[7 .. 8].allCharsInSet(UppercaseLetters) and
    code[9 .. 11].allCharsInSet(Digits) and code[12 .. ^1].allCharsInSet(UppercaseLetters + Digits)

const Fields = [("area", "Building / area"), ("floor", "Floor"), ("elev", "Elevation"), ("near", "Near / landmark"),
                ("loc", "How to find it"), ("notes", "Notes")]

var editing = ""      ## the tag whose fields are open for editing

proc afterChange(w: Win, id: string, rebuild = true, sent: openArray[HWND] = []) =
  ## a change to tag `id` was sent from its panel. The tag has gone with it (rejected, removed): its panel closes,
  ## emptied (a hidden form with typed text would hold the panel as it is: win.panelHeld); the drawing follows with
  ## the reload a moment later. Else, with `rebuild`, the panel is made again from the data: the fields in `sent` (the
  ## typed reading) start again from it, what was typed elsewhere in the panel stays (#168)
  w.loadModel()
  if w.selected != id or w.picking: return
  if not w.m.tagById(id)[0]:
    w.panel.clear()
    w.selectTag("", false)
  elif rebuild: w.rebuildPanelKeeping(sent)

proc reviewSection(w: Win, p: Page, t: Tag) =
  let sug = t.suggestion
  p.title("Check this tag")
  p.dim("The reader saw " & t.read[0] & " / " & t.read[1] & ", confidence " & $int(round(t.conf * 100)) & " %." &
        (if t.note.len > 0: " " & t.note else: "") & (if s(sug, "note").len > 0: " " & s(sug, "note") else: ""))
  let k = p.field("KKS (with suffix)", if s(sug, "kks").len > 0: s(sug, "kks") else: t.full)
  let isa = p.field("Function letters (instruments)", if s(sug, "isa").len > 0: s(sug, "isa") else: t.isa)
  let id = t.id
  let base = if w.m.state != nil and w.m.state.get("reviews") != nil and w.m.state["reviews"].get(id) != nil:
               w.m.state["reviews"][id] else: newNull()
  p.buttons(("Confirm", proc () =
    let code = normKks(k.text)
    if not validKks(code):
      w.toast("That is not a valid KKS (e.g. 11LAB70AA500)")
      return
    let isaV = isa.text.strip.toUpperAscii
    let data = newObj(@[("status", newStr("confirmed")), ("kks", newStr(code[0 ..< 12])), ("suffix", newStr(code[12 .. ^1])),
                        ("isa", if isaV.len > 0: newStr(isaV) else: newNull())])
    if w.submit("review", newObj(@[("tag_id", newStr(id)), ("data", data), ("base", base)]), code).len > 0:
      w.afterChange(id, sent = [k, isa])),
    ("Not a tag", proc () =
      # asked first (#365): the tag leaves the drawing on every device
      if not ask(w.hwnd, "Mark this as not a tag?", "It is no longer shown as a tag, on every device.", "Mark as not a tag"): return
      if w.submit("review", newObj(@[("tag_id", newStr(id)), ("data", newObj(@[("status", newStr("rejected"))])),
                                    ("base", base)]), "not a tag").len > 0:
        w.afterChange(id, sent = [k, isa])))

proc equipmentSection(w: Win, p: Page, t: Tag) =
  let k = t.full
  let live = w.m.equipment(k)
  let rl = w.m.refLoc(t.bodyOf)
  let eqBy = if w.m.state != nil and w.m.state.get("equipment_by") != nil: w.m.state["equipment_by"].get(k) else: nil
  proc author(field: string): string =
    if eqBy == nil or eqBy.kind != jObj: "" else: byLine(eqBy.get(field))
  p.title("Location and notes")
  if editing != t.id:
    for (f, title) in Fields:
      var v = s(live, f)
      if f == "elev" and v.len == 0 and rl.elev.len > 0: v = rl.elev & " (location list)"
      p.field(title, if v.len > 0: v else: "—", readonly = true)
      let who = if s(live, f).len > 0: author(f) else: ""      # who set it (the user's "who added the info")
      if who.len > 0: p.dim(who)
    if live.get("custom") != nil:
      for c in live["custom"].elems:
        if s(c, "k") == DescriptionKey: continue      # shown in its own section
        p.field(s(c, "k"), s(c, "v"), readonly = true)
        let who = author("custom:" & s(c, "k"))
        if who.len > 0: p.dim(who)
    let id = t.id
    p.buttons(("Edit", proc () =
      editing = id
      w.rebuildPanelKeeping()))     # a reading being corrected above keeps what was typed (#168)
    return
  var entries: seq[(string, HWND)]
  for (f, title) in Fields:
    entries.add (f, (if f == "notes": p.multiField(title, s(live, f), 80) else: p.field(title & (if f == "floor": " (0–10)" else: ""), s(live, f))))
  var custom: seq[(HWND, HWND)]
  # the custom fields this person may not change (a member while the switch admin-fields is on: Description and
  # Valve type): their fields stay read-only, and a new field of one of those names is refused at Save, below them
  let locked = lockedFieldsFor(w.role)
  if live.get("custom") != nil:
    for c in live["custom"].elems:
      # keyed by the custom field's name: typed text goes back to the same field after the panel is made again,
      # never to another one that moved into its place (#168)
      let ro = s(c, "k") in locked
      custom.add (p.field("Custom field name", s(c, "k"), readonly = ro, key = "Custom field name: " & s(c, "k")),
                  p.field("Custom field value", s(c, "v"), readonly = ro, key = "Custom field value: " & s(c, "k")))
  custom.add (p.field("New custom field name (optional)", ""), p.field("New custom field value", ""))
  # where a refused custom field is said (read out by Narrator as it appears, the focus stays where it is)
  let customErr = if locked.len > 0: p.label("") else: nil
  if customErr != nil: discard kksLiveRegion(customErr)
  let note = if not w.isAdmin: p.field("Note for the approver (optional)", "") else: nil
  # the form's own fields: Save sends them and Cancel drops them; what was typed elsewhere in the panel stays (#168)
  var form: seq[HWND]
  for (_, e) in entries: form.add e
  for (a, b) in custom: form.add [a, b]
  if note != nil: form.add note
  p.buttons(("Save", proc () =
    var changes, base = newObj()
    for (f, e) in entries:
      let nv = e.text.replace("\r\n", "\n").strip
      if nv != s(live, f):
        if f == "floor" and nv.len > 0 and not (nv == "10" or (nv.len == 1 and nv[0] in Digits)):
          w.toast("Floor: a whole number from 0 to 10 (the height goes in Elevation)")
          return
        changes[f] = newStr(nv)
        base[f] = newStr(s(live, f))
    var cs = newArr()
    for (ek, ev) in custom:
      let kk = ek.text.strip
      let vv = ev.text.strip
      if kk.len > 0 or vv.len > 0: cs.elems.add newObj(@[("k", newStr(kk)), ("v", newStr(vv))])
    let oldC = if live.get("custom") != nil: live["custom"] else: newArr()
    if toText(cs) != toText(oldC):
      changes["custom"] = cs
      base["custom"] = oldC
    if changes.len == 0:
      w.toast("Nothing changed")
      return
    if changes.get("custom") != nil and locked.anyIt(valuesOf(cs, it) != valuesOf(oldC, it)):
      # nothing is sent (the core would refuse it too)
      if customErr != nil:
        customErr.setLabel(AdminFieldsWhy)
        kksLiveChanged(customErr)
      return
    if w.submit("equipment", newObj(@[("kks", newStr(k)), ("changes", changes), ("base", base)]), k,
                if note != nil: note.text else: "").len > 0:
      editing = ""
      w.rebuildPanelKeeping(form)),
    ("Cancel", proc () =
      # with something typed it asks first (#436), as the other clients do; Keep editing leaves it all as it was
      var typed = note != nil and note.text.strip.len > 0
      for (f, e) in entries:
        if e.text.replace("\r\n", "\n").strip != s(live, f).strip: typed = true
      var cs, was: seq[(string, string)]
      for (ek, ev) in custom:
        if ek.text.strip.len > 0 or ev.text.strip.len > 0: cs.add((ek.text.strip, ev.text.strip))
      if live.get("custom") != nil:
        for c in live["custom"].elems:
          if s(c, "k").strip.len > 0 or s(c, "v").strip.len > 0: was.add((s(c, "k").strip, s(c, "v").strip))
      if cs != was: typed = true
      if typed and not ask(w.hwnd, "Discard your edits?", "What you typed in Location and notes has not been saved.",
                           "Discard", "Keep editing"): return
      editing = ""
      w.rebuildPanelKeeping(form)))

var editingDesc = ""   ## the tag whose drafted description is open for editing

proc descriptionSection(w: Win, p: Page, t: Tag) =
  ## what the equipment does (core tagView.description): a draft from descriptions.json, shown as unchecked until
  ## someone confirms it (an equipment proposal setting the custom field "Description"), or the confirmed text with who
  let d = tagView(w.m, t.id, w.role).get("description")
  if d == nil or d.kind != jObj: return
  let k = t.full
  # a member, while only an admin or the manager sets descriptions (core fieldrules, the switch admin-fields): one
  # line of plain text in place of Confirm and Edit
  let editable = d.get("editable") == nil or d["editable"].kind != jBool or d["editable"].b
  if s(d, "status") == "confirmed":
    p.title("Description")
    p.label(s(d, "text"))
    p.dim((if s(d, "by_name").len > 0: "Confirmed by " & s(d, "by_name") else: "Confirmed") &
          (if day(d.get("at")).len > 0: ", " & day(d.get("at")) else: ""))
    if d.get("draft_differs") != nil and d["draft_differs"].kind == jBool and d["draft_differs"].b:
      p.dim("The drafted description differs." &
            (if editable: " Edit the custom field under Location and notes to change it." else: ""))
    if not editable: p.label(AdminFieldsWhy)
    return
  let conf = d.get("confirm")
  let basis = if s(d, "basis").len > 0: "Basis: " & s(d, "basis") else: ""
  p.title("Draft description (unchecked)")
  # a confirmation already waiting for approval: no second one
  for sub in w.myOpen():
    let pl = sub.get("payload")
    if sub["kind"].s == "equipment" and pl != nil and s(pl, "kks") == k and pl.get("changes") != nil and
       pl["changes"].get("custom") != nil and pl["changes"]["custom"].kind == jArr and
       pl["changes"]["custom"].elems.anyIt(s(it, "k") == DescriptionKey):
      p.label(s(d, "text"))
      if basis.len > 0: p.dim(basis)
      p.dim("Your confirmation waits for approval.")
      return
  let id = t.id
  if not editable:
    p.dim("Drafted from the drawings, not checked by a person yet.")
    p.label(s(d, "text"))
    if basis.len > 0: p.dim(basis)
    p.label(AdminFieldsWhy)
    return
  if editingDesc == id:
    let e = p.multiField("Description", s(d, "text"), 90)
    p.buttons(("Send description", proc () =
      let v = e.text.replace("\r\n", "\n").strip
      if v.len == 0:
        w.toast("Write the description first")
        return
      let base = if conf != nil: conf["payload"]["base"]["custom"] else: newArr()
      var cs = newArr()
      for c in base.elems:
        if s(c, "k") != DescriptionKey: cs.elems.add c
      cs.elems.add newObj(@[("k", newStr(DescriptionKey)), ("v", newStr(v))])
      if w.submit("equipment", newObj(@[("kks", newStr(k)), ("changes", newObj(@[("custom", cs)])),
                                        ("base", newObj(@[("custom", base)]))]), "description of " & k).len > 0:
        editingDesc = ""
        w.loadModel()
        w.rebuildPanelKeeping([e])),
      ("Cancel", proc () =
        # with something typed it asks first (#436); Keep editing leaves it as it was
        if e.text.replace("\r\n", "\n").strip != s(d, "text").strip and
           not ask(w.hwnd, "Discard your edits?", "The description you typed has not been saved.", "Discard", "Keep editing"): return
        editingDesc = ""
        w.rebuildPanelKeeping([e])))
    return
  p.dim("Drafted from the drawings, not checked by a person yet. Confirm it if it is right, or edit it first.")
  p.label(s(d, "text"))
  if basis.len > 0: p.dim(basis)
  p.buttons(("Confirm description", proc () =
    if conf == nil: return
    if w.submit(s(conf, "kind"), conf["payload"], "description of " & k).len > 0:
      w.loadModel()
      w.rebuildPanelKeeping()),     # the edit form's text stays (#168)
    ("Edit description", proc () =
      editingDesc = id
      w.rebuildPanelKeeping()))

proc buildPanel*(w: Win, t: Tag) =
  let p = w.panel
  p.clear()
  w.panelStale = false
  let m = w.m
  let k = t.full
  # the heading: its own page above this one, so it stays in view while the panel scrolls; the code, Copy (the user,
  # 2026-11-15: "copy kks code from the sheet that shows tag info") and Close
  let hd = w.panelHead
  hd.clear()
  hd.title((if k.len > 0: k else: "Unread tag"))
  hd.dim((if t.isa.len > 0: t.isa & " · " else: "") & m.kindName(t))
  if k.len > 0:
    hd.buttons(("Copy", proc () =
      w.toast(if copyToClipboard(w.hwnd, k): "Copied " & k else: "The clipboard is busy: try again")),
      ("Close", proc () = w.selectTag("", false)))
  else: hd.buttons(("Close", proc () = w.selectTag("", false)))
  w.relayout()
  var mine: seq[string]
  let myOpenSubs = w.myOpen()
  for sub in myOpenSubs:
    let pl = sub.get("payload")
    if pl == nil: continue
    if (sub["kind"].s in ["equipment", "photo", "link"] and s(pl, "kks") == k and k.len > 0) or
       (sub["kind"].s == "review" and s(pl, "tag_id") == t.id):
      mine.add sub["kind"].s & (if sub["status"].s == "conflict": " (held: clashes)" else: " (waiting for approval)")
  if mine.len > 0: p.dim("Your pending changes: " & mine.join(", "))
  if w.linkProc.len > 0 and k.len > 0:   # link mode (R7), reachable from the keyboard
    let lp = w.linkProc
    let ls = w.linkStep
    p.buttons(("Link " & k & " to step " & $ls & " of " & lp, proc () =
      discard w.submit("link", newObj(@[("proc", newStr(lp)), ("step", newInt(ls)), ("kks", newStr(k)),
                       ("on", newBool(true))]), k & " → step " & $ls)
      w.loadModel()
      w.applyHighlights()))
  if t.status == "review": w.reviewSection(p, t)
  let (ok, d) = m.decode(t)
  if ok:
    p.title("From the drawing")
    p.field("Plant unit", d.blk & "  " & m.blockName(d.blk), readonly = true)
    p.field("System", d.sys & "  " & (if m.systemName(d.sys).len > 0: m.systemName(d.sys) else: "not in the legend"), readonly = true)
    p.field("Subsystem no.", d.fn, readonly = true)
    p.field("Component", d.comp & "  " & m.componentName(d.comp), readonly = true)
    p.field("Number", d.num, readonly = true)
    if d.isa.len > 0: p.field("Instrument", d.isa, readonly = true)
    p.field("Reading", (case t.status
      of "confirmed": "confirmed by a person"
      of "verified": "checked by eye against the drawing"
      else: "automatic, " & $int(round(t.conf * 100)) & " % confidence"), readonly = true)
    if t.flag.len > 0: p.field("Flag", t.flag, readonly = true)
  # the valve type: confirmed, or read from the drawing's symbol and unchecked, with the proposal that confirms it as
  # it is (core model.valveTypeOf; sent unchanged, a correction goes through Edit's "Valve type" custom field)
  let vt = m.valveTypeOf(t)
  if vt != nil:
    p.label(s(vt, "line"))
    if s(vt, "status") == "confirmed" and vt.get("drawn_differs") != nil and vt["drawn_differs"].kind == jBool and
       vt["drawn_differs"].b:
      p.dim("The drawing's symbol reads: " & s(vt, "drawn"))
    # my own proposal of a type, not live yet (a member's waits for approval): said, and no second one offered (as
    # the GNOME app and the web)
    var pendingType = ""
    if s(vt, "status") != "confirmed":
      for sub in myOpenSubs:
        let pl = sub.get("payload")
        if sub["kind"].s == "equipment" and pl != nil and s(pl, "kks") == k and pl.get("changes") != nil and
           pl["changes"].get("custom") != nil and pl["changes"]["custom"].kind == jArr:
          for x in pl["changes"]["custom"].elems:
            if x.kind == jObj and s(x, "k") == ValveTypeKey and s(x, "v").len > 0 and pendingType.len == 0:
              pendingType = s(x, "v")
    let c = vt.get("confirm")
    if pendingType.len > 0:
      p.dim("Your valve type “" & pendingType & "” is waiting for approval.")
    elif s(vt, "status") != "confirmed" and not mayEditAdminFields(w.role):
      # a member, while only an admin or the manager sets valve types (core fieldrules): this line in place of
      # Confirm valve type
      p.label(AdminFieldsWhy)
    elif c != nil and c.kind == jObj and c.get("payload") != nil:
      let kind = s(c, "kind")
      let payload = c["payload"]
      let what = "valve type of " & k
      p.buttons(("Confirm valve type", proc () =
        if w.submit(kind, payload, what).len > 0:
          w.loadModel()
          w.rebuildPanelKeeping()))   # the edit form's text stays (#168)
  let rl = m.refLoc(t.bodyOf)
  if rl.rows.len > 0:
    p.title("Location list")
    for r in rl.rows:
      var parts: seq[string]
      for key in ["level", "cabinet", "direction"]:
        if s(r, key).len > 0: parts.add s(r, key)
      p.field((if s(r, "desc").len > 0: s(r, "desc") else: "Location list"), parts.join(" · "), readonly = true)
  if rl.points.len > 0:     # where the instrument itself sits (a maker's list): beside the rows, never a conflict
    p.title("Instrument point")
    for i, r in rl.points:
      p.field((if s(r, "desc").len > 0: s(r, "desc") else: "Point " & $(i + 1)),
              (if r.pointText.len > 0: r.pointText else: "—"), readonly = true)
      if r.pointSource.len > 0: p.dim("Source: " & r.pointSource)
  if t.added.len > 0:
    p.title("Added by hand")
    p.dim("The reader missed this tag; someone marked it on the drawing." & (if t.note.len > 0: " Note: " & t.note else: ""))
    let addedId = t.added
    let tagId = t.id
    p.buttons(("Remove this tag", proc () =
      if ask(w.hwnd, "Remove this tag?", "The mark goes away on every device once approved.", "Remove tag") and
         w.submit("tag_remove", newObj(@[("id", newStr(addedId))]), if k.len > 0: k else: "the mark").len > 0:
        w.afterChange(tagId, rebuild = false)))     # still there (it waits for approval): the panel stays as it is
  if k.len == 0: return
  var seen: HashSet[string]
  var where: seq[(string, string, string)]
  for x in m.tags:
    if x.full == k and x.sheet notin seen:
      seen.incl x.sheet
      let (okS, si) = m.sheetById(x.sheet)
      where.add ((if okS: si.name else: x.sheet), x.sheet, x.id)
  if where.len > 1:
    p.title("Appears on")
    var specs: seq[(string, proc ())]
    let lp1 = toSeq(0 ..< where.len)
    for lp1i in 0 ..< lp1.len:
      closureScope:
        let i = lp1[lp1i]
        let (name, sheet, id) = where[i]
        specs.add (name, proc () =
          if sheet != w.sheet: w.showSheet(sheet)
          w.selectTag(id, true))
    p.buttons(specs)
  let procs = m.procsOf(k)
  if procs.len > 0:
    p.title("Used in procedures")
    var rows: seq[string]
    for pid in procs:
      let pr = m.procById(pid)
      rows.add pid & "  " & (if pr != nil: s(pr, "title") else: "")
    let ps = toSeq(procs)
    p.list(rows, 26 * min(6, rows.len) + 6, onActivate = (proc (i: int) =
      w.activeProc = ps[i]
      w.tab = "procedures"
      w.rebuildSide()
      w.applyHighlights()), openLabel = "Open the procedure")
  w.descriptionSection(p, t)
  w.equipmentSection(p, t)
  w.photoSection(p, k)
  p.layout()

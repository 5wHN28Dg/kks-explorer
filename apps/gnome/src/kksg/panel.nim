## The equipment panel (R3, R4, R5, R6; index.html select()): what the drawing says, the location list, the person's
## own data (read-only until Edit), where else the code appears, procedures, photos, and the review of uncertain
## readings.

import std/[strutils, math, sets, tables, unicode, sequtils, times]
import kks/json
import kks/[model, views, fieldrules]
import gtk, ui, appstate, win, photos

proc section(title: string, rows: seq[W], description = ""): W =
  result = group(title, description)
  for r in rows: adw_preferences_group_add(result, r)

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

const Fields = [("area", "Building / area"), ("floor", "Floor"), ("elev", "Elevation"), ("near", "Near / landmark"),
                ("loc", "How to find it"), ("notes", "Notes")]

proc busy(w: Win): bool =
  ## Something typed in the panel is not saved yet (and it is said): what was pressed would rebuild the panel and
  ## lose it, or open a second form over it. One form at a time.
  if w.panelEditing:
    w.toast("Save or cancel your edits first")
    return true
  if w.formOpen:
    w.toast("Finish checking this tag first (Confirm or Not a tag)")
    return true

proc customOf(e: JNode): seq[(string, string)] =
  if e != nil and e.kind == jObj and e.get("custom") != nil and e["custom"].kind == jArr:
    for c in e["custom"].elems: result.add((s(c, "k"), s(c, "v")))

proc valuesOf(custom: JNode, key: string): seq[string] =
  ## every value of the custom field `key` in a custom list, in order (a second row of the same name counts too)
  if custom != nil and custom.kind == jArr:
    for c in custom.elems:
      if s(c, "k") == key: result.add s(c, "v")

proc formCheck(w: Win) =
  ## Under an open form: has its equipment changed since the panel was built (a sync, a change sent from another
  ## screen)? The form stays as it is, with what is typed in it, and says which fields changed. Its Save or Send
  ## names the values the person saw as the base of each field it changes, so the core holds a change to a field
  ## that was changed underneath as a clash (api.nim `plan`) and never overwrites it; fields the person left alone
  ## are not sent at all. That rule is the core's and is unchanged: this line only says so before the press.
  if not w.panelEditing or w.formNote == nil: return
  let now = w.m.equipment(w.formKks)
  var changed: seq[string]
  for (f, title) in Fields:
    if s(now, f) != s(w.formSeen, f): changed.add title
  if customOf(now) != customOf(w.formSeen): changed.add "custom fields"
  let text = if changed.len == 0: ""
             else: "Changed since you opened this form: " & changed.join(", ") & ". Only what you change here is " &
                   "sent; if that includes one of these, your change is held as a clash (see Approvals), not " &
                   "written over the other."
  if text == w.formSaid: return
  w.formSaid = text
  gtk_label_set_text(w.formNote, text.cstring)
  gtk_widget_set_visible(w.formNote, cint(text.len > 0))
  if text.len > 0: gtk_accessible_announce(w.formNote, text.cstring, 1)    # said without moving the focus

proc openForm(w: Win, g: W, kks: string, seen: JNode, changed: proc (): bool) =
  ## a form opens in group `g` of the panel, on the equipment values `seen` (what the panel was built from);
  ## `changed` says whether it holds something typed (leaving it then asks first: win.nim `leaving`)
  w.panelEditing = true
  w.formChanged = changed
  w.formKks = kks
  w.formSeen = seen
  w.formSaid = ""
  w.formNote = label("", "warning")
  gtk_widget_set_visible(w.formNote, 0)
  adw_preferences_group_add(g, w.formNote)
  w.formCheck()            # (the model can be newer than the panel already)

proc formDone(w: Win) =
  ## An Edit form's own Save, Send or Cancel: the panel is drawn again from the data as it is now. What is typed
  ## in the review form above it (it can be typed in while the other form is open) goes over to the new panel.
  if w.panelDirty != nil and w.panelDirty() and w.reviewText != nil:
    let (k, isa) = w.reviewText()
    w.reviewCarry = (w.selected, k, isa)
  try: w.rebuildPanel()
  finally: w.reviewCarry = ("", "", "")
  # The keyboard's place: the Save or Cancel that held the focus has gone with the old panel (ui.clear gives the
  # focus up), and the window had none after. It goes to the new panel's Edit button, not to its heading: GTK
  # selects a selectable label whole when the focus lands on it. (Also when the press came from a screen reader's
  # action with the focus elsewhere: the person is working in the panel.)
  # (Not under the question "Discard your edits?": it can come up between a Save's press and its handler, and the
  # focus is the dialog's then.)
  if w.panelEdit != nil and not w.asking: discard gtk_widget_grab_focus(w.panelEdit)

proc cancelForm(w: Win, what: string) =
  ## An Edit form's Cancel (#436): with something typed in it, it asks first, as leaving the panel does (win.nim
  ## `leaving`); Discard drops this form only (formDone: what is typed in the review form stays), Keep editing leaves
  ## everything as it was. With nothing typed it closes at once. `what` says what would be lost.
  if w.asking: return
  if w.formChanged == nil or not w.formChanged():
    w.formDone()
    return
  w.asking = true
  let sel = w.selected
  ask(w.window, "Discard your edits?", what & " has not been saved.", "Discard", "Keep editing", proc (yes: bool) =
    w.asking = false
    # (the same form still open: nothing else can close it while the question is on screen, but check)
    if yes and w.panelEditing and w.selected == sel: w.formDone())

proc reviewSection(w: Win, t: Tag): W =
  let sug = t.suggestion
  let sugNote = s(sug, "note")
  result = group("Check this tag", "The reader saw " & t.read[0] & " / " & t.read[1] & ", confidence " &
                 $int(round(t.conf * 100)) & " %." & (if t.note.len > 0: " " & t.note else: "") &
                 (if sugNote.len > 0: " " & sugNote else: ""))
  let sugK = s(sug, "kks")
  let sugI = s(sug, "isa")
  let k0 = if sugK.len > 0: sugK else: t.full
  let isa0 = if sugI.len > 0: sugI else: t.isa
  let k = entryRow("KKS (with suffix)", k0)
  let isa = entryRow("Function letters (instruments)", isa0)
  # this form is always open: once something is typed in it, the panel is not rebuilt under it (formOpen), as
  # under an Edit form. Before #163 every sync round that brought a change put the reader's text back.
  w.panelDirty = proc (): bool = text(k) != k0 or text(isa) != isa0
  w.reviewText = proc (): (string, string) = (text(k), text(isa))
  if t.id.len > 0 and w.reviewCarry[0] == t.id:      # typed before another form's Save or Cancel rebuilt the panel
    gtk_editable_set_text(k, w.reviewCarry[1].cstring)
    gtk_editable_set_text(isa, w.reviewCarry[2].cstring)
  adw_preferences_group_add(result, k)
  adw_preferences_group_add(result, isa)
  let btns = hbox(8)
  gtk_widget_set_margin_top(btns, 8)
  let id = t.id
  let base = if w.m.state != nil and w.m.state.get("reviews") != nil and w.m.state["reviews"].get(id) != nil:
               w.m.state["reviews"][id] else: newNull()
  btns.add button("Confirm", "suggested-action", proc () =
    if w.panelEditing:     # an Edit form is open below: sending rebuilds the panel and would lose what is typed there
      w.toast("Save or cancel your edits first")
      return
    let code = normKks(text(k))
    if not (code.len >= 12 and code[0 .. 1].allCharsInSet(Digits) and code[2 .. 4].allCharsInSet(UppercaseLetters) and
            code[5 .. 6].allCharsInSet(Digits) and code[7 .. 8].allCharsInSet(UppercaseLetters) and
            code[9 .. 11].allCharsInSet(Digits) and code[12 .. ^1].allCharsInSet(UppercaseLetters + Digits)):
      w.toast("That is not a valid KKS (e.g. 11LAB70AA500)")
      return
    let isaV = text(isa).strip.toUpperAscii
    let data = newObj(@[("status", newStr("confirmed")), ("kks", newStr(code[0 ..< 12])), ("suffix", newStr(code[12 .. ^1])),
                        ("isa", if isaV.len > 0: newStr(isaV) else: newNull())])
    if w.submit("review", newObj(@[("tag_id", newStr(id)), ("data", data), ("base", base)]), code).len > 0:
      w.rebuildPanel())      # (what is typed is sent: the reload would leave the panel alone while it differs)
  btns.add button("Not a tag", "", proc () =
    if w.panelEditing:
      w.toast("Save or cancel your edits first")
      return
    # asked first (#365): the tag leaves the drawing on every device
    ask(w.window, "Mark this as not a tag?", "It is no longer shown as a tag, on every device.", "Mark as not a tag", "Cancel", proc (yes: bool) =
      if yes and w.submit("review", newObj(@[("tag_id", newStr(id)), ("data", newObj(@[("status", newStr("rejected"))])),
                                             ("base", base)]), "not a tag").len > 0:
        w.rebuildPanel()))
  adw_preferences_group_add(result, btns)

proc equipmentSection(w: Win, t: Tag): W =
  ## read-only rows; Edit turns them into entries (no accidental edits), Save sends only what changed, each field
  ## with the live value the person saw (the server merges edits to different fields and flags real clashes)
  let k = t.full
  let live = w.m.equipment(k)
  let rl = w.m.refLoc(t.bodyOf)
  let eqBy = if w.m.state != nil and w.m.state.get("equipment_by") != nil: w.m.state["equipment_by"].get(k) else: nil
  proc author(field: string): string =
    if eqBy == nil or eqBy.kind != jObj: "" else: byLine(eqBy.get(field))
  result = group("Location and notes")
  let g = result
  var shown: seq[W]
  for (f, title) in Fields:
    var v = s(live, f)
    if f == "elev" and v.len == 0 and rl.elev.len > 0: v = rl.elev & " (location list)"
    let who = if s(live, f).len > 0: author(f) else: ""
    let r = row(title, (if v.len > 0: v else: "—") & (if who.len > 0: "\n" & who else: ""), selectable = true)
    adw_preferences_group_add(g, r)
    shown.add r
  var customRows: seq[W]
  if live.get("custom") != nil:
    for c in live["custom"].elems:
      if s(c, "k") == DescriptionKey: continue      # shown in its own section
      let who = author("custom:" & s(c, "k"))
      let r = row(s(c, "k"), s(c, "v") & (if who.len > 0: "\n" & who else: ""), selectable = true)
      adw_preferences_group_add(g, r)
      customRows.add r
  let edit = button("Edit", "flat")
  adw_preferences_group_set_header_suffix(g, edit)
  w.panelEdit = edit
  edit.onClick(proc () =
    if w.busy: return      # another form is open (a valve type, a description): one at a time, a save rebuilds the panel
    var entries: seq[(string, W)]
    var custom: seq[(W, W)]
    var note: W
    w.openForm(g, k, live, proc (): bool =
      # (spaces around a value are nothing typed: a stored value can have some, and Save strips what it sends)
      for (f, e) in entries:
        if text(e).strip != s(live, f).strip: return true
      var cs, was: seq[(string, string)]
      for (ek, ev) in custom:
        if text(ek).strip.len > 0 or text(ev).strip.len > 0: cs.add((text(ek).strip, text(ev).strip))
      for (ck, cv) in customOf(live):
        if ck.strip.len > 0 or cv.strip.len > 0: was.add((ck.strip, cv.strip))
      cs != was or (note != nil and text(note).strip.len > 0))
    gtk_widget_set_visible(edit, 0)
    for r in shown & customRows: gtk_widget_set_visible(r, 0)
    for (f, title) in Fields:
      let e = entryRow(title, s(live, f))
      if f == "floor": gtk_widget_set_tooltip_text(e, "A whole number from 0 to 10")
      adw_preferences_group_add(g, e)
      entries.add((f, e))
    let customBox = vbox(4)
    # the custom fields this person may not change (a member while the switch admin-fields is on: Description and
    # Valve type): their rows stay as they are, and a new row of one of those names is refused at Save, below them
    let locked = lockedFieldsFor(w.role)
    proc addCustom(key, val: string) =
      let line = hbox(4)
      let ek = gtk_entry_new()
      gtk_entry_set_placeholder_text(ek, "Field")
      gtk_editable_set_text(ek, key.cstring)
      setAccessibleLabel(ek, "Custom field name")
      let ev = gtk_entry_new()
      gtk_entry_set_placeholder_text(ev, "Value")
      gtk_editable_set_text(ev, val.cstring)
      setAccessibleLabel(ev, "Custom field value")
      gtk_widget_set_hexpand(ev, 1)
      if key in locked:
        gtk_editable_set_editable(ek, 0)
        gtk_editable_set_editable(ev, 0)
      line.add ek, ev
      customBox.add line
      custom.add((ek, ev))
    if live.get("custom") != nil:
      for c in live["custom"].elems: addCustom(s(c, "k"), s(c, "v"))
    adw_preferences_group_add(g, customBox)
    adw_preferences_group_add(g, button("+ Custom field", "flat", proc () = addCustom("", "")))
    let customErr = label("", "error")
    gtk_widget_set_visible(customErr, 0)
    adw_preferences_group_add(g, customErr)
    note = entryRow("Note for the approver (optional)", "")
    if not w.isAdmin: adw_preferences_group_add(g, note)
    let btns = hbox(8)
    gtk_widget_set_margin_top(btns, 8)
    btns.add button("Save", "suggested-action", proc () =
      var changes, base = newObj()
      for (f, e) in entries:
        let nv = text(e).strip
        if nv != s(live, f):
          if f == "floor" and nv.len > 0 and not (nv == "10" or (nv.len == 1 and nv[0] in Digits)):
            w.toast("Floor: a whole number from 0 to 10 (the height goes in Elevation)")
            return
          changes[f] = newStr(nv)
          base[f] = newStr(s(live, f))
      var cs = newArr()
      for (ek, ev) in custom:
        let kk = text(ek).strip
        let vv = text(ev).strip
        if kk.len > 0 or vv.len > 0: cs.elems.add newObj(@[("k", newStr(kk)), ("v", newStr(vv))])
      let oldC = if live.get("custom") != nil: live["custom"] else: newArr()
      if toText(cs) != toText(oldC):
        changes["custom"] = cs
        base["custom"] = oldC
      if changes.len == 0:
        w.toast("Nothing changed")
        return
      if changes.get("custom") != nil and locked.anyIt(valuesOf(cs, it) != valuesOf(oldC, it)):
        # said at the fields, without moving the focus; nothing is sent (the core would refuse it too)
        gtk_label_set_text(customErr, AdminFieldsWhy.cstring)
        gtk_widget_set_visible(customErr, 1)
        gtk_accessible_announce(customErr, AdminFieldsWhy.cstring, 1)
        return
      gtk_widget_set_visible(customErr, 0)
      if w.submit("equipment", newObj(@[("kks", newStr(k)), ("changes", changes), ("base", base)]), k, text(note)).len > 0:
        w.formDone())
    btns.add button("Cancel", "", proc () = w.cancelForm("What you typed in Location and notes"))
    adw_preferences_group_add(g, btns))

proc valveSection(w: Win, t: Tag, vt: JNode): W =
  ## the valve type (core tagView's valve_type): read from the drawn symbol, unchecked, with Confirm (the core's
  ## proposal as it is) and Correct (the same proposal with the person's value); or the confirmed type
  let k = t.full
  let live = w.m.equipment(k)
  let line = label(s(vt, "line"), selectable = true)
  if s(vt, "status") == "confirmed":
    result = group("Valve type", if vt.get("drawn_differs") != nil and vt["drawn_differs"].kind == jBool and
                   vt["drawn_differs"].b: "The drawing's symbol reads: " & esc(s(vt, "drawn")) else: "")   # markup
    adw_preferences_group_add(result, line)
    return
  let conf = vt.get("conf")
  let may = mayEditAdminFields(w.role)
  result = group("Valve type", "Read from the valve symbol drawn next to the tag (outlined on the drawing)" &
                 (if conf != nil and conf.isNum: ", " & $int(round(conf.num * 100)) & " % sure" else: "") &
                 "." & (if may: " Confirm it, or correct it if the symbol says otherwise." else: ""))
  let g = result
  adw_preferences_group_add(g, line)
  let c = vt.get("confirm")
  if may and (c == nil or c.kind != jObj):
    adw_preferences_group_add(g, label("This equipment already has 100 custom fields: remove one to save the valve type.",
                                       "warning"))
    return
  # your own proposal of a type, not live yet (a member's waits for approval): said, and no second one offered
  for sub in w.myOpen():
    let p = sub.get("payload")
    if sub["kind"].s == "equipment" and p != nil and s(p, "kks") == k and p.get("changes") != nil and
       p["changes"].get("custom") != nil and p["changes"]["custom"].kind == jArr:
      for x in p["changes"]["custom"].elems:
        if x.kind == jObj and s(x, "k") == ValveTypeKey and s(x, "v").len > 0:
          adw_preferences_group_add(g, label("Your valve type “" & s(x, "v") & "” is waiting for approval.", "dim-label"))
          return
  # a member, while only an admin or the manager sets valve types (core fieldrules, the switch admin-fields): this
  # line in place of Confirm type and Correct type (plain text, read in its place)
  if not may:
    adw_preferences_group_add(g, label(AdminFieldsWhy))
    return
  let text0 = s(vt, "text")
  let btns = hbox(8)
  gtk_widget_set_margin_top(btns, 8)
  # labelled by their own text (a GtkButton's label wins over an accessible label): distinct from the review's Confirm
  let ok = button("Confirm type", "suggested-action", proc () =
    if w.busy: return      # another form is open: sending would rebuild the panel and lose what is typed there
    if w.submit(c["kind"].s, c["payload"], k & " valve type: " & text0).len > 0: w.rebuildPanel())
  let fix = button("Correct type", "")
  btns.add ok, fix
  adw_preferences_group_add(g, btns)
  fix.onClick(proc () =
    if w.busy: return
    let e = entryRow("Valve type", text0)
    w.openForm(g, k, live, proc (): bool = text(e).strip != text0.strip)
    gtk_widget_set_visible(btns, 0)
    adw_preferences_group_add(g, e)
    let row2 = hbox(8)
    gtk_widget_set_margin_top(row2, 8)
    let send = button("Send", "suggested-action", proc () =
      let v = text(e).strip
      if v.len == 0:
        w.toast("Type the valve type first")
        return
      if v.runeLen > 200:
        w.toast("At most 200 characters")
        return
      let p = c["payload"].copy
      for x in p["changes"]["custom"].elems:
        if x.kind == jObj and s(x, "k") == ValveTypeKey: x["v"] = newStr(v)
      if w.submit(c["kind"].s, p, k & " valve type: " & v).len > 0: w.formDone())
    row2.add send, button("Cancel", "", proc () = w.cancelForm("The valve type you typed"))
    adw_preferences_group_add(g, row2)
    discard gtk_widget_grab_focus(e))

proc descriptionSection(w: Win, t: Tag): W =
  ## what the equipment does (tagView.description): a draft from descriptions.json, shown as unchecked until someone
  ## confirms it (an equipment proposal setting the custom field "Description"), or the confirmed text with who
  let d = tagView(w.m, t.id, w.role).get("description")
  if d == nil or d.kind != jObj: return nil
  let k = t.full
  let live = w.m.equipment(k)
  # a member, while only an admin or the manager sets descriptions (core fieldrules, the switch admin-fields): one
  # line of plain text in place of Confirm and Edit
  let editable = d.get("editable") == nil or d["editable"].kind != jBool or d["editable"].b
  if s(d, "status") == "confirmed":
    result = group("Description")
    let who = (if s(d, "by_name").len > 0: "Confirmed by " & s(d, "by_name") else: "Confirmed") &
              (if day(d.get("at")).len > 0: ", " & day(d.get("at")) else: "")
    adw_preferences_group_add(result, row(s(d, "text"), who, selectable = true))
    if d.get("draft_differs") != nil and d["draft_differs"].kind == jBool and d["draft_differs"].b:
      adw_preferences_group_add(result, row("The drafted description differs",
                                            if editable: "Edit the custom field under Location and notes to change it." else: ""))
    if not editable: adw_preferences_group_add(result, label(AdminFieldsWhy))
    return
  let conf = d.get("confirm")
  # a confirmation already waiting for approval: no second one
  for sub in w.myOpen():
    let p = sub.get("payload")
    if sub["kind"].s == "equipment" and p != nil and s(p, "kks") == k and p.get("changes") != nil and
       p["changes"].get("custom") != nil and p["changes"]["custom"].kind == jArr and
       p["changes"]["custom"].elems.anyIt(s(it, "k") == DescriptionKey):
      result = group("Draft description (unchecked)", "Your confirmation waits for approval.")
      adw_preferences_group_add(result, row(s(d, "text"), if s(d, "basis").len > 0: "Basis: " & s(d, "basis") else: "", selectable = true))
      return
  result = group("Draft description (unchecked)", "Drafted from the drawings, not checked by a person yet." &
                 (if editable: " Confirm it if it is right, or edit it first." else: ""))
  let g = result
  let textRow = row(s(d, "text"), if s(d, "basis").len > 0: "Basis: " & s(d, "basis") else: "", selectable = true)
  adw_preferences_group_add(g, textRow)
  if not editable:
    adw_preferences_group_add(g, label(AdminFieldsWhy))
    return
  let btns = hbox(8)
  gtk_widget_set_margin_top(btns, 8)
  let confirmB = button("Confirm description", "suggested-action", proc () =
    if conf == nil: return
    if w.busy: return      # another form is open: sending would rebuild the panel and lose what is typed there
    if w.submit(s(conf, "kind"), conf["payload"], "description of " & k).len > 0: w.rebuildPanel())
  setAccessibleDescription(confirmB, "Sends the drafted description of " & k & " as it is")
  btns.add confirmB
  let editB = button("Edit description", "", nil)
  setAccessibleDescription(editB, "Change the drafted description of " & k & " before sending it")
  btns.add editB
  adw_preferences_group_add(g, btns)
  editB.onClick(proc () =
    if w.busy: return
    let e = entryRow("Description", s(d, "text"))
    w.openForm(g, k, live, proc (): bool = text(e).strip != s(d, "text").strip)  # nothing rebuilds the panel under it (formOpen)
    gtk_widget_set_visible(btns, 0)
    adw_preferences_group_add(g, e)
    let b2 = hbox(8)
    b2.add button("Send", "suggested-action", proc () =
      let v = text(e).strip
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
        w.formDone())
    b2.add button("Cancel", "", proc () = w.cancelForm("The description you typed"))
    adw_preferences_group_add(g, b2))

proc linkNow(w: Win): string =
  ## what link mode's button in the panel says ("" for none)
  if w.linkProc.len > 0 and w.panelCode.len > 0: w.linkProc & "\x1f" & $w.linkStep else: ""

proc fillLink(w: Win) =
  ## link mode (R7), reachable without a pointer: a button linking the panel's code to the step
  w.panelLink.clear()
  w.linkKey = w.linkNow
  gtk_widget_set_visible(w.panelLink, cint(w.linkKey.len > 0))      # (an empty box would still take its spacing)
  if w.linkKey.len == 0: return
  let k = w.panelCode
  let lp = w.linkProc
  let ls = w.linkStep
  w.panelLink.add button("Link " & k & " to step " & $ls & " of " & lp, "suggested-action", proc () =
    discard w.submit("link", newObj(@[("proc", newStr(lp)), ("step", newInt(ls)), ("kks", newStr(k)),
                     ("on", newBool(true))]), k & " → step " & $ls)
    w.loadModel()
    w.applyHighlights())

proc fillPhotos(w: Win) =
  w.panelPhotos.clear()
  w.photosKey = w.photoKey(w.panelCode)
  w.panelPhotos.add w.photoSection(w.panelCode)

proc panelLive*(w: Win) =
  ## Under an open form the panel is not rebuilt (#163: what is typed would be lost, and a Save pressed at that
  ## moment dropped). What must not wait for the form to close is brought up to date here, each in its own box and
  ## only when what it shows changed, without touching the form: the photos with the queue's line (a photo queued,
  ## sent, or arrived by sync), link mode's button, and the form's own line about changes underneath.
  if w.panelLink != nil and w.linkNow != w.linkKey: w.fillLink()
  if w.panelPhotos != nil and w.photoKey(w.panelCode) != w.photosKey: w.fillPhotos()
  w.formCheck()

proc buildPanel*(w: Win, t: Tag) =
  w.noForm()
  w.panelEdit = nil
  w.panelPhotos = nil     # (freed with the rest by clear)
  w.panelLink = nil
  let key = w.modelKey
  w.panelKey = ""         # current only once it is built whole: a section that raised is tried again at the next reload
  w.panelBox.clear()
  let m = w.m
  let k = t.full
  w.panelCode = k
  let head = vbox(2)
  gtk_widget_set_hexpand(head, 1)
  head.add label(if k.len > 0: k else: "Unread tag", "title-2", selectable = true)
  head.add label((if t.isa.len > 0: t.isa & " · " else: "") & m.kindName(t), "dim-label")
  let headRow = hbox(8)
  headRow.add head
  if k.len > 0:       # the code to the clipboard (the user, 2026-11-15: "copy kks code from the sheet that shows tag info")
    # (a child label, not the button's own: GTK names a button after its own label, over the name set below)
    let copy = gtk_button_new()
    gtk_button_set_child(copy, label("Copy", wrap = false))
    copy.onClick(proc () =
      gdk_clipboard_set_text(gtk_widget_get_clipboard(w.window), k.cstring)
      w.toast("Copied " & k))
    gtk_widget_set_valign(copy, GTK_ALIGN_START)
    gtk_widget_set_tooltip_text(copy, ("Copy " & k).cstring)
    setAccessibleLabel(copy, "Copy " & k)
    headRow.add copy
  w.panelBox.add headRow
  # my own open proposals for this tag/code
  var mine: seq[string]
  for sub in w.myOpen():
    let p = sub.get("payload")
    if p == nil: continue
    if (sub["kind"].s in ["equipment", "photo", "link"] and s(p, "kks") == k and k.len > 0) or
       (sub["kind"].s == "review" and s(p, "tag_id") == t.id):
      mine.add sub["kind"].s & (if sub["status"].s == "conflict": " (held: clashes)" else: " (waiting for approval)")
  if mine.len > 0: w.panelBox.add label("Your pending changes: " & mine.join(", "), "dim-label")
  w.panelLink = vbox(0)
  w.panelBox.add w.panelLink
  w.fillLink()
  if t.status == "review": w.panelBox.add w.reviewSection(t)
  let (ok, d) = m.decode(t)
  if ok:
    var rows = @[row("Plant unit", d.blk & "  " & m.blockName(d.blk)),
                 row("System", d.sys & "  " & (if m.systemName(d.sys).len > 0: m.systemName(d.sys) else: "not in the legend")),
                 row("Subsystem no.", d.fn), row("Component", d.comp & "  " & m.componentName(d.comp)), row("Number", d.num)]
    if d.isa.len > 0: rows.add row("Instrument", d.isa)
    rows.add row("Reading", case t.status
      of "confirmed": "confirmed by a person"
      of "verified": "checked by eye against the drawing"
      else: "automatic, " & $int(round(t.conf * 100)) & " % confidence")
    if t.flag.len > 0: rows.add row("Flag", t.flag)
    w.panelBox.add section("From the drawing", rows)
  # the valve type, and its symbol outlined on the drawing while this panel shows it
  let vt = if k.len > 0: tagView(m, t.id, w.role).get("valve_type") else: nil
  w.v.symbolBox = @[]
  if vt != nil and vt.kind == jObj:
    w.panelBox.add w.valveSection(t, vt)
    let b = vt.get("box")
    if b != nil and b.kind == jArr and b.elems.len == 4 and t.sheet == w.sheet:
      for x in b.elems: w.v.symbolBox.add x.num
  gtk_widget_queue_draw(w.v.widget)
  let rl = m.refLoc(t.bodyOf)
  if rl.rows.len > 0:
    var rows: seq[W]
    for r in rl.rows:
      var parts: seq[string]
      for key in ["level", "cabinet", "direction"]:
        let v = s(r, key)
        if v.len > 0: parts.add v
      rows.add row(if s(r, "desc").len > 0: s(r, "desc") else: "Location list", parts.join(" · "))
    w.panelBox.add section("Location list", rows)
  if rl.points.len > 0:     # where the instrument itself sits (a maker's list): beside the rows, never a conflict
    var rows: seq[W]
    for r in rl.points:
      let src = r.pointSource
      rows.add row(if s(r, "desc").len > 0: s(r, "desc") else: "Instrument point",
                   (if r.pointText.len > 0: r.pointText else: "—") & (if src.len > 0: "\nSource: " & src else: ""),
                   selectable = true)
    w.panelBox.add section("Instrument point", rows)
  if t.added.len > 0:
    let g = group("Added by hand", "The reader missed this tag; someone marked it on the drawing." &
                  (if t.note.len > 0: " Note: " & t.note else: ""))
    let addedId = t.added
    adw_preferences_group_add(g, button("Remove this tag", "destructive-action", proc () =
      confirm(w.window, "Remove this tag?", "The mark goes away on every device once approved.", "Remove tag", true, proc () =
        discard w.submit("tag_remove", newObj(@[("id", newStr(addedId))]), if k.len > 0: k else: "the mark"))))
    w.panelBox.add g
  if k.len == 0:
    w.panelKey = key
    return
  var where: seq[W]
  var seen: HashSet[string]
  let items1 = toSeq(m.tags)
  for i1 in 0 ..< items1.len:
    closureScope:   # each pass gets its own copies of the captured variables
      let x = items1[i1]
      if x.full == k and x.sheet notin seen:
        seen.incl x.sheet
        let (okS, si) = m.sheetById(x.sheet)
        let id = x.id
        let sheet = x.sheet
        where.add button(if okS: si.name else: x.sheet, "pill", proc () =
          w.goToTag(sheet, id))      # (another tag's panel replaces an open form: asked about first)
  if where.len > 1:
    let g = group("Appears on")
    let box = adw_wrap_box_new()
    adw_wrap_box_set_child_spacing(box, 6)
    adw_wrap_box_set_line_spacing(box, 6)
    for b in where: adw_wrap_box_append(box, b)
    adw_preferences_group_add(g, box)
    w.panelBox.add g
  let procs = m.procsOf(k)
  if procs.len > 0:
    var rows: seq[W]
    let items2 = toSeq(procs)
    for i2 in 0 ..< items2.len:
      closureScope:   # each pass gets its own copies of the captured variables
        let p = items2[i2]
        let pr = m.procById(p)
        let pid = p
        rows.add navRow(p, if pr != nil: s(pr, "title") else: "", "Open procedure " & p, proc () = w.openProc(pid))
    w.panelBox.add section("Used in procedures", rows)
  let desc = w.descriptionSection(t)
  if desc != nil: w.panelBox.add desc
  w.panelBox.add w.equipmentSection(t)
  w.panelPhotos = vbox(0)
  w.panelBox.add w.panelPhotos
  w.fillPhotos()
  w.panelKey = key

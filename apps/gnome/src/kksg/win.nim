## The window's shared state and the actions every screen uses (decision 0031).

import std/[strutils, tables, sets, base64]
import kks/[json, api, node, invites]
import kks/model
import gtk, ui, appstate, viewer

type Follower* = ref object
  area*: W                     ## the part a rebuild replaces (a ref is held)
  rebuild*: proc ()
  update*: proc (): bool       ## optional: new values into the same widgets; false = the structure changed
  stale*: bool

type Win* = ref object
  a*: App
  window*, toasts*, root*: W
  m*: Model
  v*: Viewer
  split*, sheetList*, searchEntry*, resultList*, sheetTitle*, panelSplit*, panelBox*, markBtn*, status*: W
  resultsShown*: string     ## what the search results show (kks_explorer resultsKey): rebuilt only when it changes
  sideNav*, banner*: W
  offlineBanners*: seq[W]   ## "Offline · N changes waiting to be sent" over the sheets and over the drawing (#372)
  waitingSince*: int64      ## when changes began to wait while online (ms; 0 = none)
  bannerSaid*: string       ## what the banners say now (announced when it changes)
  coverBtn*: W                 ## the drawing's "Colour tags by photos" toggle
  queueBar*, queueLabel*: W    ## the photo queue's status (photos.nim), under the drawing
  picking*: bool               ## "Select tags" mode: one photo, place or note for several codes (multi.nim)
  picked*: seq[string]         ## the selected codes, in the order they were picked
  pickBar*, pickCount*, pickBtn*: W
  pickSaidUnread*: bool        ## the "no code" toast was shown in this round of the mode
  pickChanged*: proc ()        ## the selection changed (the bar's count, the drawing)
  linkProc*: string            ## link mode (R7): clicks on tags link them to this procedure step
  linkStep*: int
  activeProc*: string
  floor*: string               ## floor filter ("" = all)
  bannerAction*: proc ()
  bannerRunning*: proc ()      ## the banner's action while it runs (kks_explorer.nim)
  sheet*: string
  selected*: string
  panelEditing*: bool          ## the panel has an open form (Edit, a valve type's Correct): nothing rebuilds the
                               ## panel under it but the form's own Save and Cancel (formOpen, reloadPanel)
  panelDirty*: proc (): bool   ## the panel's review form ("Check this tag", always open) holds something typed
  reviewText*: proc (): (string, string)   ## what that form holds now
  formChanged*: proc (): bool  ## the open Edit form holds something that differs from what it was opened on
  asking*: bool                ## "Discard your edits?" is on screen (leaving)
  panelEdit*: W                ## the panel's Edit button (in the panel: not held): the keyboard's place after a
                               ## form's Save or Cancel drew the panel again
  reviewCarry*: (string, string, string)   ## a tag's id and its review form's text, over a rebuild of the panel
                                           ## by another form's Save or Cancel (panel.nim formDone)
  formKks*: string             ## the open form's code, and what its equipment held when the panel was built
  formSeen*: JNode             ## (the values the form's Save names as the ones the person saw)
  formNote*: W                 ## the open form's line saying what changed underneath; in the panel (not held)
  formSaid*: string            ## what that line last said
  panelCode*: string           ## the code the panel was built for
  panelPhotos*, panelLink*: W  ## the parts of the panel kept up to date under an open form: the photo section,
                               ## link mode's button (their boxes, in the panel: not held)
  photosKey*, linkKey*: string ## what those two show (rebuilt only when it changed)
  linkEnded*: proc ()          ## link mode's own ending (the page to draw again); run by stopLinking
  procBox*: Held               ## the procedure page last opened, and its procedure
  procBoxId*: string
  reloadQueued*: bool
  gone*: bool                  ## the window was destroyed (closed; the app quits a moment later): nothing may reach
                               ## it or its widgets any more (its pointers dangle)
  sheetsKey*: string           ## what the sheet list's rows say (fillSheets): rebuilt only when that changed
  sheetFilter*, sheetCount*, sheetEmpty*: W   ## the sheet list's filter ('sheet-search' switch), its count, "no match"
  sheetRows*: seq[(string, W, string)]        ## each row: sheet id, row, its subtitle without a filter
  sheetRank*: Table[pointer, int]             ## each row's place in the list (the filter's order: name matches first)
  sheetFirst*: string                         ## the first sheet the filter shows (Enter opens it)
  showSheet*: proc (id: string)
  selectTag*: proc (id: string, center: bool)
  rebuildPanel*: proc ()       ## the panel again from the data as it is now, whatever is open in it: for a form's
                               ## own Save and Cancel (and the tests' forced rebuild)
  reloadPanel*: proc ()        ## something the panel shows changed (a photo queued or sent, link mode, a change
                               ## sent from another screen): rebuilt now, or, under an open form, only its live
                               ## parts now and the rest when the form closes
  closePanel*: proc ()
  openProc*: proc (id: string)
  followers*: seq[Follower]    ## open sidebar pages that follow the plant's data (follow)
  livePage*: W                 ## the open Manage page that rebuilds when the data changes (a ref is held)
  liveBuild*: proc (box: W)
  liveKey: string              ## liveDataKey when the live page was last built
  modelKey*: string            ## liveDataKey when the model (`m`) was last loaded
  panelKey*: string            ## modelKey of the model the tag panel was built from; "" when something else it
                               ## shows changed (the sheet on screen, the photo queue): the next reload rebuilds it

proc toast*(w: Win, msg: string) =
  if not w.gone: toast(w.toasts, msg)

proc toastUndo*(w: Win, msg: string, undo: proc ()) =
  if not w.gone: toastUndo(w.toasts, msg, undo)

proc formOpen*(w: Win): bool =
  ## Something typed in the tag panel is not saved yet: an Edit form is open (whatever it holds: the person opened
  ## it to type), or the review form's text was changed. No reload rebuilds the panel under it then (#163): only
  ## the person's own doing does (a form's Save or Cancel, another tag chosen outside the panel, the panel
  ## closed).
  w.panelEditing or (w.panelDirty != nil and w.panelDirty())

proc noForm*(w: Win) =
  ## the panel has no form any more (it is being rebuilt, or was closed)
  w.panelEditing = false
  w.panelDirty = nil
  w.reviewText = nil
  w.formChanged = nil
  w.formKks = ""
  w.formSeen = nil
  w.formNote = nil
  w.formSaid = ""

proc focusInside*(area: W): bool =
  let root = gtk_widget_get_root(area)
  if root == nil: return false
  let f = gtk_root_get_focus(root)
  f != nil and (f == area or gtk_widget_is_ancestor(f, area) != 0)

proc formDirty*(w: Win): bool =
  ## A form of the panel holds something the person typed: an Edit form whose text differs from what it was opened
  ## on, or the review form. (formOpen is wider: an Edit form just opened, nothing typed, also keeps reloads off.)
  (w.formChanged != nil and w.formChanged()) or (w.panelDirty != nil and w.panelDirty())

proc leaving*(w: Win, go: proc (), kept: proc () = nil) =
  ## The person does something that takes the panel's form away: picks another tag (on the drawing, in the search,
  ## from a procedure, a system, a course), closes the panel, starts "Mark a tag", closes the window. With something
  ## typed in the form it asks first (the user, 2026-10-13; before, the text went without a word): Discard runs `go`; Keep editing
  ## leaves everything as it was and runs `kept`. With nothing typed `go` runs at once. A second request while the
  ## question is on screen is dropped.
  if not w.formDirty:
    go()
    return
  if w.asking:
    if kept != nil: kept()
    return
  w.asking = true
  ask(w.window, "Discard your edits?", "What you typed in the panel has not been saved.", "Discard", "Keep editing",
      proc (yes: bool) =
        w.asking = false
        if yes: go()
        elif kept != nil: kept())

proc goToTag*(w: Win, sheet, id: string, center = true, kept: proc () = nil) =
  ## open the panel of tag `id` on `sheet`. The tag whose panel is open is only shown again (its form stays:
  ## doSelectTag); for another one, a form holding something typed is asked about first.
  proc go() =
    if not w.m.tagById(id)[0]:       # (gone while the question was on screen: a sync, a new publish)
      w.toast("That tag is no longer on the drawing")
      if kept != nil: kept()
      return
    if sheet != w.sheet: w.showSheet(sheet)
    w.selectTag(id, center)
  if id == w.selected: go() else: w.leaving(go, kept)

proc stopLinking*(w: Win) =
  ## Link mode ends: by Done, or because something else took its banner (Select tags, Mark a tag). Before #163 those
  ## two left it on without a Done to press: every click on a tag still linked it to the step.
  if w.linkProc.len == 0: return
  w.linkProc = ""
  if w.sideNav != nil: adw_navigation_view_set_pop_on_escape(w.sideNav, 1)     # (off while it was on: sidepages)
  if w.linkEnded != nil:
    try: w.linkEnded()       # (it does not clear the field itself: a closure that did would free itself)
    finally: w.linkEnded = nil

proc fileOr*(w: Win, path: string, dflt: string): string =
  let (ok, data) = w.a.file(path)
  if ok: data else: dflt

proc liveDataKey(w: Win): string =
  ## Everything a live page shows changes this: the log (entries), the API's own writes (rev: submission rows,
  ## notes, the hidden list), the devices asking to join (they come through a sync session, not the log), and the
  ## photos still missing (an approval's picture arrives after its entry). A sync round that brought none of these
  ## leaves it as it was.
  result = $w.a.api.rev & "|" & $w.a.n.entries.len & "|" & $w.a.n.blobWants.len
  for (k, ask) in w.a.api.invites.pending(nowMs() div 1000): result.add "|" & k & ":" & ask.device

proc loadModel*(w: Win) =
  let m = w.a.takeModel("{}")
  w.m = m
  w.modelKey = w.liveDataKey
  timing("model loaded")

proc isAdmin*(w: Win): bool =
  let (ok, me) = w.a.me
  ok and me.isAdmin

proc trySubmit*(w: Win, kind: string, payload: JNode, what: string, note = "", clientId = "", quiet = false): string =
  ## as submit, but an error is raised (ApiError), not shown. `clientId`: the core keeps a change sent twice with the
  ## same one once (the photo queue resends after a crash). `quiet`: "approved" is not said (the caller says it, with
  ## an Undo).
  var body = newObj(@[("kind", newStr(kind)), ("payload", payload)])
  if note.strip.len > 0: body["note"] = newStr(note.strip)
  if clientId.len > 0: body["client_id"] = newStr(clientId)
  let r = w.a.call("POST", "/api/submit", body)
  result = if r.get("status") != nil and r["status"].isStr: r["status"].s else: "pending"
  case result
  of "approved":
    if not quiet: w.toast("Saved: " & what)
  of "conflict": w.toast("Held: it clashes with a pending change (see Approvals)")
  else: w.toast("Sent for approval: " & what)

proc submit*(w: Win, kind: string, payload: JNode, what: string, note = "", quiet = false): string =
  ## Propose a change (members) or make it (admins). Returns "approved", "pending", "conflict" or "" on error,
  ## and says what happened (`quiet`: not "approved", see trySubmit).
  try: w.trySubmit(kind, payload, what, note, quiet = quiet)
  except ApiError as e:
    w.toast(e.msg)
    ""

proc myOpen*(w: Win): seq[JNode] =
  ## my own open proposals (pending or held)
  try:
    let r = w.a.call("GET", "/api/submissions", nil, {"status": "open"}.toTable)
    # "mine": the core's own word for it (a listed submission carries no person id; photos of others are listed too)
    for s in r["submissions"].elems:
      if s.get("mine") != nil and s["mine"].kind == jBool and s["mine"].b: result.add s
  except ApiError: discard

proc tagBoxes*(w: Win, sheet: string): seq[TagBox] =
  let (ok, si) = w.m.sheetById(sheet)
  let s = if ok and si.scale > 0: si.scale else: 2.0
  for t in w.m.tagsOf(sheet):
    result.add TagBox(id: t.id, x0: t.bbox[0] / s, y0: t.bbox[1] / s, x1: t.bbox[2] / s, y1: t.bbox[3] / s,
                      status: (if t.status == "confirmed": "verified" else: t.status), label: t.full,
                      photos: w.m.photoCover(t.full))
  # my pending marks (R6), dashed
  for sub in w.myOpen():
    if sub["kind"].s == "tag_add" and sub.get("payload") != nil:
      let p = sub["payload"]
      if p.get("sheet") != nil and p["sheet"].s == sheet and p.get("bbox") != nil:
        let b = p["bbox"]
        result.add TagBox(id: "pending:" & $sub["id"].i, x0: b[0].num / s, y0: b[1].num / s, x1: b[2].num / s,
                          y1: b[3].num / s, status: "pending", label: "proposed tag")

proc setBanner*(w: Win, text, button: string, action: proc ()) =
  if text.len == 0:
    adw_banner_set_revealed(w.banner, 0)
    w.bannerAction = nil
    return
  adw_banner_set_title(w.banner, text.cstring)
  adw_banner_set_button_label(w.banner, button.cstring)
  w.bannerAction = action
  adw_banner_set_revealed(w.banner, 1)

proc runBanner*(w: Win) =
  ## What the banner's button does (pressed, or Escape for it: kks_explorer.nim endMode). The action is kept in a
  ## second field while it runs: it takes the banner down (setBanner clears bannerAction), and called through that
  ## field alone it freed its own closure, with everything it holds, under itself. (A local copy is not enough: Nim
  ## makes it a borrowed one.)
  if w.bannerAction != nil and w.bannerRunning == nil:
    w.bannerRunning = w.bannerAction
    try: w.bannerRunning()
    finally: w.bannerRunning = nil

proc stopMarking*(w: Win) =
  ## Mark a tag ends, all of it: the viewer's mode, its box, the banner (the mode's own while it is on: whatever
  ## takes the banner ends the mode first) and the crosshair. The banner's Cancel, Escape (#183), a mark proposed,
  ## and another mode starting all end it here.
  if not w.v.marking: return
  w.v.marking = false
  w.v.mark = (0.0, 0.0, 0.0, 0.0)
  w.setBanner("", "", nil)
  gtk_widget_set_cursor_from_name(w.v.widget, "grab")
  gtk_widget_queue_draw(w.v.widget)

proc linkedTags*(w: Win): HashSet[string] =
  ## tags whose code is linked to the open procedure
  if w.activeProc.len == 0 or w.m.state == nil or w.m.state.get("links") == nil: return
  var codes: HashSet[string]
  for l in w.m.state["links"].elems:
    if l["proc"].s == w.activeProc: codes.incl l["kks"].s
  for t in w.m.tags:
    if t.full in codes: result.incl t.id

proc applyHighlights*(w: Win) =
  w.v.linked = w.linkedTags()
  w.v.floorOn = w.floor.len > 0
  w.v.floorIds.clear()
  if w.floor.len > 0:
    for t in w.m.tags:
      let e = w.m.equipment(t.full)
      if e.get("floor") != nil and e["floor"].isStr and e["floor"].s.strip.toLowerAscii == w.floor.toLowerAscii:
        w.v.floorIds.incl t.id
  gtk_widget_queue_draw(w.v.widget)

proc liveBuilt*(w: Win, box: W) =
  ## `box` was just (re)built by its page: if it is the live page, it shows the data as it is now. (A part of it
  ## rebuilt alone, like My proposals' list after a withdraw, doesn't count: the rest may show the old data, so the
  ## next sync round rebuilds the page once.)
  if box != nil and box == w.livePage: w.liveKey = w.liveDataKey

proc setLive*(w: Win, box: W, build: proc (box: W)) =
  ## this page shows data that syncs can change (Approvals, Devices…): rebuild it on changes while it is shown
  if w.livePage != nil: g_object_unref(w.livePage)
  w.livePage = if box != nil: g_object_ref(box) else: nil
  w.liveBuild = build
  w.liveBuilt(box)

proc refreshLive*(w: Win) =
  ## Rebuilt only when what it shows changed. Every finished sync round (every few seconds, and each time another
  ## device synced with this one) calls this: a page replaced each time lost a click that came in between (the GNOME
  ## e2e's "the removed device is still listed": Clear removed was pressed on the page just replaced).
  if w.livePage == nil: return
  if gtk_widget_get_root(w.livePage) == nil:      # its page was closed
    w.setLive(nil, nil)
  elif gtk_widget_get_mapped(w.livePage) != 0:
    let key = w.liveDataKey
    if key == w.liveKey: return
    w.livePage.clear()
    w.liveBuild(w.livePage)
    w.liveKey = key

proc follow*(w: Win, area: W, rebuild: proc (), update: proc (): bool = nil): Follower =
  ## `area` shows data that syncs and approvals change (refreshFollowers rebuilds it), but never under the keyboard
  ## or screen reader's focus: while the focus is inside it, it is only marked stale and rebuilt when the focus
  ## leaves (or by the page itself, e.g. on a search: it sets `stale` false). A page hidden under another one is
  ## rebuilt when it shows again. `update`, if given, is tried first: it puts new values into the same widgets (safe
  ## under the focus) and says false when only a rebuild will do.
  let f = Follower(area: g_object_ref(area), rebuild: rebuild, update: update)
  w.followers.add f
  proc catchUp() =
    if f.stale and gtk_widget_get_mapped(f.area) != 0:
      if f.update != nil and f.update():      # in place: safe even under the focus
        f.stale = false
      elif not focusInside(f.area):
        f.stale = false
        f.rebuild()
  let fc = gtk_event_controller_focus_new()
  fc.on("leave", proc () = idleFor(area, catchUp))   # after the focus has moved on (not once the page is closed:
                                                     # refreshFollowers gives the area up, #160)
  gtk_widget_add_controller(area, fc)
  area.on("map", catchUp)
  f

proc refreshFollowers*(w: Win) =
  var keep: seq[Follower]
  for f in w.followers:
    if gtk_widget_get_root(f.area) == nil:      # its page was closed
      g_object_unref(f.area)
      continue
    keep.add f
    if gtk_widget_get_mapped(f.area) == 0: f.stale = true     # hidden: no work now, brought up to date when shown
    elif f.update != nil and f.update():        # changed in place: nothing under the focus is replaced
      f.stale = false
    elif focusInside(f.area): f.stale = true
    else:
      f.stale = false
      f.rebuild()
  w.followers = keep

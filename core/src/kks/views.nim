## What the screens show, as JSON (R2–R7), on top of model.nim: one place for the logic, every UI renders it (Android
## through JNI, later Windows). GNOME uses model.nim directly.

import std/[strutils, tables, sets, math, algorithm]
import json, model, pathstore, fieldrules

proc S(s: string): JNode = newStr(s)
proc F(f: float): JNode = newFloat(f)
proc I(i: int): JNode = newInt(i)
proc O(fields: varargs[(string, JNode)]): JNode = newObj(@fields)
proc str(n: JNode, k: string): string =
  if n != nil and n.get(k) != nil and n[k].isStr: n[k].s else: ""

proc sheetsView*(m: Model): JNode =
  result = newArr()
  for si in m.sheets:
    var n, review = 0
    for t in m.tagsOf(si.id):
      inc n
      if t.status == "review": inc review
    var notes = newArr()
    for x in si.notes: notes.elems.add S(x)
    result.elems.add O(("id", S(si.id)), ("name", S(si.name)), ("w", F(si.w)), ("h", F(si.h)), ("scale", F(si.scale)),
                       ("levels", I(si.levels)), ("tags", I(n)), ("review", I(review)), ("notes", notes),
                       ("links", I(si.links.len)))

proc scaleOf(m: Model, sheet: string): float =
  let (ok, si) = m.sheetById(sheet)
  if ok and si.scale > 0: si.scale else: 2.0

proc tagsView*(m: Model, sheet: string): JNode =
  ## the sheet's tags, boxes in points
  result = newArr()
  let s = m.scaleOf(sheet)
  let covers = m.photoCovers
  for t in m.tagsOf(sheet):
    result.elems.add O(("id", S(t.id)), ("code", S(t.full)), ("isa", S(t.isa)),
                       ("status", S(if t.status == "confirmed": "verified" else: t.status)),
                       ("x0", F(t.bbox[0] / s)), ("y0", F(t.bbox[1] / s)), ("x1", F(t.bbox[2] / s)), ("y1", F(t.bbox[3] / s)),
                       ("photos", S(covers.getOrDefault(t.full, "none"))))

const MaxTargetName* = 200  ## a target repeats its sheet's name: a huge name times every target would add up

proc clip(s: string, n: int): string =
  ## at most n bytes, cut at a character boundary (UTF-8)
  if s.len <= n: return s
  var e = n
  while e > 0 and (ord(s[e]) and 0xC0) == 0x80: dec e
  s[0 ..< e]

const MaxLinkTargets* = 20   ## where one connector can continue, at most (a label repeated everywhere lists the first)

proc linksView*(m: Model, sheet: string): JNode =
  ## the sheet's off-page connectors (boxes in points), each with where its line continues: the same label on the
  ## other sheets (in the sheets' order), then any other connector with that label on this sheet ("same_sheet": a
  ## local continuation, or the drawing repeats the code). No targets = the other end isn't on any sheet we have.
  result = newArr()
  let (ok, si) = m.sheetById(sheet)
  if not ok: return
  let s = if si.scale > 0: si.scale else: 2.0
  proc box(b: array[4, float], sc: float): seq[(string, JNode)] =
    @[("x0", F(b[0] / sc)), ("y0", F(b[1] / sc)), ("x1", F(b[2] / sc)), ("y1", F(b[3] / sc))]
  # every sheet's connectors by label, once: matching each connector against every other one is quadratic
  var byLabel = initTable[string, seq[(int, int)]]()
  for k, o in m.sheets:
    for j, x in o.links: byLabel.mgetOrPut(x.label, @[]).add (k, j)
  for i, l in si.links:
    var targets = newArr()
    let same = byLabel.getOrDefault(l.label)
    block fill:
      for pass in 0 .. 1:
        for (k, j) in same:
          template o: untyped = m.sheets[k]     # not a copy of the sheet (its links) per step
          if (pass == 0) == (o.id == sheet) or (o.id == sheet and j == i): continue
          if targets.elems.len >= MaxLinkTargets: break fill
          let os = if o.scale > 0: o.scale else: 2.0
          targets.elems.add newObj(@[("sheet", S(o.id)), ("sheet_name", S(clip(o.name, MaxTargetName))),
                                     ("same_sheet", newBool(o.id == sheet))] & box(o.links[j].bbox, os))
    result.elems.add newObj(@[("label", S(l.label)), ("conf", F(l.conf))] & box(l.bbox, s) & @[("targets", targets)])

proc findLink*(ls: JNode, label: string, x0, y0: float): int =
  ## the index in a linksView of the connector with this label and box corner, -1 if it's gone: a screen that kept
  ## an index across a data reload (a new publish can reorder the connectors) finds the one it showed
  result = -1
  for i, l in ls.elems:
    if l["label"].s == label and abs(l["x0"].num - x0) < 0.01 and abs(l["y0"].num - y0) < 0.01: return i

proc searchView*(m: Model, q: string): JNode =
  ## the search's results; `photos` is the code's photo coverage ("both", "equipment", "plate" or "none"), which each
  ## result shows as a mark beside it
  result = newArr()
  let found = m.search(q)
  if found.len == 0: return
  let covers = m.photoCovers
  for t in found:
    let (ok, si) = m.sheetById(t.sheet)
    result.elems.add O(("id", S(t.id)), ("sheet", S(t.sheet)), ("sheet_name", S(if ok: si.name else: t.sheet)),
                       ("code", S(t.full)), ("kind", S(m.kindName(t))),
                       ("photos", S(covers.getOrDefault(t.full, "none"))))

proc descriptionOf(m: Model, t: Tag, eq, eqBy: JNode): JNode =
  ## what the equipment does: confirmed (the custom field "Description", set through a proposal) or a draft from
  ## descriptions.json, shown as "draft, unchecked" with the proposal that confirms it; null = neither
  let k = t.full
  let have = customOf(eq, DescriptionKey)
  let draft = m.draftOf(t)
  if have.len > 0:
    let who = eqBy.get("custom:" & DescriptionKey)
    result = O(("status", S("confirmed")), ("text", S(have)), ("basis", S(draft.str("basis"))),
               ("by_name", S(who.str("by_name"))), ("at", if who != nil and who.get("at") != nil: who["at"] else: newNull()),
               ("label", S("confirmed" & (if who.str("by_name").len > 0: " by " & who.str("by_name") else: ""))),
               ("draft_differs", newBool(draft != nil and draft.str("text") != have)))
    return
  if draft == nil or k.len == 0: return newNull()
  # confirming = the equipment proposal adding {k: Description, v: text} to the custom fields (base = what is there)
  var base = newArr()
  let cur = eq.get("custom")
  if cur != nil and cur.kind == jArr:
    for x in cur.elems: base.elems.add x
  var changed = newArr(base.elems)
  changed.elems.add O(("k", S(DescriptionKey)), ("v", S(draft.str("text"))))
  let payload = O(("kks", S(k)), ("changes", O(("custom", changed))), ("base", O(("custom", base))))
  O(("status", S("draft")), ("text", S(draft.str("text"))), ("basis", S(draft.str("basis"))),
    ("label", S("draft, unchecked")), ("confirm", O(("kind", S("equipment")), ("payload", payload))))

proc tagView*(m: Model, id: string, role = ""): JNode =
  ## everything the equipment panel shows (index.html select()), to a person of `role` ("user", "admin", "manager";
  ## fieldrules): `description.editable` and `valve_type.editable` say whether they may confirm or change those, and
  ## `locked_fields` names the custom fields they may not change (with `locked_why` to show instead)
  let (ok, t) = m.tagById(id)
  if not ok: return newNull()
  let k = t.full
  result = O(("id", S(t.id)), ("sheet", S(t.sheet)), ("code", S(k)), ("kks", S(t.kks)), ("suffix", S(t.suffix)),
             ("isa", S(t.isa)), ("status", S(t.status)), ("conf", F(t.conf)), ("read", newArr(@[S(t.read[0]), S(t.read[1])])),
             ("note", S(t.note)), ("flag", S(t.flag)), ("added", S(t.added)), ("kind", S(m.kindName(t))),
             ("suggestion", if t.suggestion == nil: newNull() else: t.suggestion))
  let (okD, d) = m.decode(t)
  result["decoded"] = if not okD: newNull() else:
    O(("blk", S(d.blk)), ("blk_name", S(m.blockName(d.blk))), ("sys", S(d.sys)), ("sys_name", S(m.systemName(d.sys))),
      ("fn", S(d.fn)), ("comp", S(d.comp)), ("comp_name", S(m.componentName(d.comp))), ("num", S(d.num)), ("isa", S(d.isa)))
  result["reading"] = S(case t.status
    of "confirmed": "confirmed by a person"
    of "verified": "checked by eye against the drawing"
    else: "automatic, " & $int(round(t.conf * 100)) & " % confidence")
  let rl = m.refLoc(t.bodyOf)
  var rows = newArr()
  for r in rl.rows:
    rows.elems.add O(("desc", S(r.str("desc"))), ("level", S(r.str("level"))), ("cabinet", S(r.str("cabinet"))),
                     ("direction", S(r.str("direction"))))
  result["location_list"] = rows
  result["list_elev"] = S(rl.elev)
  # instrument points (a maker's list: the instrument's own elevation and grid), next to the rows, never a conflict
  var points = newArr()
  for r in rl.points:
    points.elems.add O(("desc", S(r.str("desc"))), ("elev", S(r.pointElev)), ("grid", S(r.str("grid"))),
                       ("text", S(r.pointText)), ("source", S(r.pointSource)))
  result["instrument_points"] = points
  let eq = if k.len > 0: m.equipment(k) else: newObj()
  result["equipment"] = eq
  # who set each field and when ({field: {by, by_name, at}}; custom fields as "custom:<k>"), from /api/state
  let eqBy = if m.state != nil and m.state.get("equipment_by") != nil: m.state["equipment_by"].get(k) else: nil
  result["equipment_by"] = if eqBy != nil and k.len > 0: eqBy else: newObj()
  let editable = mayEditAdminFields(role)
  result["description"] = descriptionOf(m, t, eq, result["equipment_by"])
  if not result["description"].isNull: result["description"]["editable"] = newBool(editable)
  var locked = newArr()
  for f in lockedFieldsFor(role): locked.elems.add S(f)
  result["locked_fields"] = locked
  result["locked_why"] = S(if editable: "" else: AdminFieldsWhy)
  var photos = newArr()
  if k.len > 0:
    for p in m.photosOf(k): photos.elems.add p
  result["photos"] = photos
  var procs = newArr()
  if k.len > 0:
    for p in m.procsOf(k):
      let pr = m.procById(p)
      procs.elems.add O(("id", S(p)), ("title", S(pr.str("title"))))
  result["procedures"] = procs
  var where = newArr()
  var seen: HashSet[string]
  if k.len > 0:
    for x in m.tags:
      if x.full == k and x.sheet notin seen:
        seen.incl x.sheet
        let (okS, si) = m.sheetById(x.sheet)
        where.elems.add O(("tag", S(x.id)), ("sheet", S(x.sheet)), ("sheet_name", S(if okS: si.name else: x.sheet)))
  result["appears_on"] = where
  let s = m.scaleOf(t.sheet)
  result["box"] = newArr(@[F(t.bbox[0] / s), F(t.bbox[1] / s), F(t.bbox[2] / s), F(t.bbox[3] / s)])
  # the valve type: confirmed, or from the drawing's symbol (its box in points, to highlight it); null = neither
  let vt = m.valveTypeOf(t)
  if vt != nil and t.symbol != nil and vt["status"].s == "drawing":
    let b = t.symbol.get("bbox")
    if b != nil and b.kind == jArr and b.elems.len == 4 and b[0].finiteNum and b[1].finiteNum and b[2].finiteNum and
       b[3].finiteNum:
      vt["box"] = newArr(@[F(b[0].num / s), F(b[1].num / s), F(b[2].num / s), F(b[3].num / s)])
  if vt != nil: vt["editable"] = newBool(editable)
  result["valve_type"] = if vt == nil: newNull() else: vt

proc reviewView*(m: Model): JNode =
  ## readings to confirm or correct, not yet decided
  result = newArr()
  let reviews = if m.state != nil: m.state.get("reviews") else: nil
  for t in m.tags:
    if t.status == "review" and (reviews == nil or reviews.get(t.id) == nil):
      let (ok, si) = m.sheetById(t.sheet)
      result.elems.add O(("id", S(t.id)), ("sheet", S(t.sheet)), ("sheet_name", S(if ok: si.name else: t.sheet)),
                         ("read", newArr(@[S(t.read[0]), S(t.read[1])])), ("conf", F(t.conf)),
                         ("suggestion", if t.suggestion != nil and t.suggestion.get("kks") != nil: t.suggestion["kks"] else: newNull()))

proc procsView*(m: Model): JNode =
  result = newArr()
  if m.procs == nil: return
  var counts = initCountTable[string]()
  if m.state != nil and m.state.get("links") != nil:
    for l in m.state["links"].elems: counts.inc l["proc"].s
  for p in m.procs.elems:
    var path: seq[JNode]
    for x in p["path"].elems: path.add x
    result.elems.add O(("id", S(p.str("id"))), ("title", S(p.str("title"))), ("path", newArr(path)),
                       ("steps", I(p["steps"].elems.len)), ("linked", I(counts[p.str("id")])))

proc procView*(m: Model, id: string): JNode =
  let p = m.procById(id)
  if p == nil: return newNull()
  result = p.copy
  var links = newArr()
  if m.state != nil and m.state.get("links") != nil:
    for l in m.state["links"].elems:
      if l["proc"].s == id:
        var tagId = ""
        for t in m.tags:
          if t.full == l["kks"].s:
            tagId = t.id
            break
        links.elems.add O(("step", l["step"]), ("kks", l["kks"]), ("tag", S(tagId)))
  result["links"] = links

proc floorsView*(m: Model): JNode =
  ## floors in use, with the tags on each (R5 floor filter)
  var byFloor = initOrderedTable[string, seq[JNode]]()
  for t in m.tags:
    let e = m.equipment(t.full)
    let f = e.str("floor").strip
    if f.len > 0: byFloor.mgetOrPut(f, @[]).add S(t.id)
  result = newObj()
  for f, ids in byFloor: result[f] = newArr(ids)

# ---------------------------------------------------------------- the path store, flat for a platform renderer

proc flat*(d: Drawing): string =
  ## A decoded .kkp in a fixed little-endian layout (no varints, no zlib) for a renderer outside Nim (Android):
  ## "KKF1", u32 width, height, nStyles, nPaths, nImages, nOps, nXY, gx, gy;
  ## styles 16 B each (kind, cap, join, 0, u32 width, stroke rgb, fill rgb, 0, 0);
  ## paths 32 B each (u32 style, i32 bbox×4, u32 cmdStart, cmdCount, ptStart);
  ## ops (nOps bytes, padded to 4); xy (nXY i32); cell offsets (gx·gy+1 u32) then cell entries (u32 path indices);
  ## images (u32 after, i32 rect×4, u32 length, the JPEG XL bytes padded to 4).
  var o = newStringOfCap(64 + d.paths.len * 32 + d.xy.len * 4 + d.ops.len)
  proc u32(v: int) =
    let x = uint32(v and 0xFFFFFFFF)
    o.add char(x and 0xff); o.add char((x shr 8) and 0xff); o.add char((x shr 16) and 0xff); o.add char((x shr 24) and 0xff)
  proc pad4() =
    while o.len mod 4 != 0: o.add '\0'
  o.add "KKF1"
  for v in [int(d.width), int(d.height), d.styles.len, d.paths.len, d.images.len, d.ops.len, d.xy.len, d.gx, d.gy]: u32(v)
  for st in d.styles:
    o.add char(st.kind); o.add char(st.cap); o.add char(st.join); o.add '\0'
    u32(int(st.width))
    for c in st.stroke: o.add char(c)
    for c in st.fill: o.add char(c)
    o.add '\0'; o.add '\0'
  for p in d.paths:
    u32(p.style)
    for v in p.bbox: u32(int(v))
    u32(p.cmdStart); u32(p.cmdCount); u32(p.ptStart)
  for op in d.ops: o.add char(op)
  pad4()
  for v in d.xy: u32(int(v))
  var off = 0
  for c in d.cells:
    u32(off)
    off += c.len
  u32(off)
  for c in d.cells:
    for i in c: u32(int(i))
  for im in d.images:
    u32(im.after)
    for v in im.rect: u32(int(v))
    u32(im.data.len)
    o.add im.data
    pad4()
  o

proc systemsView*(m: Model, q = ""): JNode =
  ## Every code on the drawings once, grouped block → system → subsystem (the system number, e.g. LAB 70) →
  ## component kind, each opening the first tag that shows it. `q` keeps the codes whose code, names, subsystem or
  ## location-list description contain every word of it. Codes that don't decode are listed under "other".
  type Item = object
    code, tag, sheet, desc: string
    count: int
  var items = initOrderedTable[string, Item]()
  var dec = initTable[string, Decoded]()
  var other: seq[string]
  for t in m.tags:
    let k = t.full
    if t.kks.len == 0: continue
    if k in items:
      inc items[k].count
      continue
    var desc = ""
    for r in m.refLoc(t.bodyOf).rows:
      if r.str("desc").len > 0:
        desc = r.str("desc")
        break
    items[k] = Item(code: k, tag: t.id, sheet: t.sheet, desc: desc, count: 1)
    let (ok, d) = m.decode(t)
    if ok: dec[k] = d
    else: other.add k
  let words = q.toLowerAscii.splitWhitespace
  proc keep(k: string): bool =
    if words.len == 0: return true
    var hay = k & " " & items[k].desc
    if k in dec:
      let d = dec[k]
      hay.add " " & d.blk & " " & m.blockName(d.blk) & " " & d.sys & " " & m.systemName(d.sys) & " " & d.sys & d.fn &
              " " & d.comp & " " & m.componentName(d.comp) & " " & d.isa
    hay = hay.toLowerAscii
    for w in words:
      if w notin hay: return false
    true
  let covers = m.photoCovers
  proc item(k: string): JNode =
    let it = items[k]
    let (ok, si) = m.sheetById(it.sheet)
    O(("code", S(k)), ("tag", S(it.tag)), ("sheet", S(it.sheet)), ("sheet_name", S(if ok: si.name else: it.sheet)),
      ("desc", S(it.desc)), ("count", I(it.count)), ("photos", S(covers.getOrDefault(k, "none"))))
  # block → system → subsystem → kind → codes, every level sorted by its code
  var tree = initTable[string, Table[string, Table[string, Table[string, seq[string]]]]]()
  var total = 0
  for k, d in dec:
    if not keep(k): continue
    inc total
    tree.mgetOrPut(d.blk, initTable[string, Table[string, Table[string, seq[string]]]]()).mgetOrPut(d.sys,
      initTable[string, Table[string, seq[string]]]()).mgetOrPut(d.fn, initTable[string, seq[string]]()).mgetOrPut(
      d.comp, @[]).add k
  proc sortedKeys[T](t: Table[string, T]): seq[string] =
    for k in t.keys: result.add k
    result.sort()
  var blocks = newArr()
  for b in tree.sortedKeys:
    var systems = newArr()
    for s in tree[b].sortedKeys:
      var subs = newArr()
      var sysCount = 0
      for f in tree[b][s].sortedKeys:
        var kinds = newArr()
        var subCount = 0
        for c in tree[b][s][f].sortedKeys:
          var codes = tree[b][s][f][c]
          codes.sort()
          var arr = newArr()
          for k in codes: arr.elems.add item(k)
          subCount += codes.len
          kinds.elems.add O(("comp", S(c)), ("comp_name", S(m.componentName(c))), ("count", I(codes.len)), ("items", arr))
        sysCount += subCount
        subs.elems.add O(("fn", S(f)), ("code", S(s & f)), ("count", I(subCount)), ("kinds", kinds))
      systems.elems.add O(("sys", S(s)), ("sys_name", S(m.systemName(s))), ("count", I(sysCount)), ("subsystems", subs))
    blocks.elems.add O(("blk", S(b)), ("blk_name", S(m.blockName(b))), ("systems", systems))
  var rest = newArr()
  other.sort()
  for k in other:
    if keep(k):
      inc total
      rest.elems.add item(k)
  O(("blocks", blocks), ("other", rest), ("total", I(total)))

proc placeTyped(e: JNode): bool =
  ## a person filled one of the place fields
  if e == nil: return false
  for f in ["area", "floor", "elev", "near", "loc"]:
    if e.str(f).strip.len > 0: return true

proc located*(m: Model, t: Tag): bool =
  ## a place is known: from the plant's location list, or a person filled one of the place fields
  m.locations.getOrDefault(t.bodyOf).len > 0 or placeTyped(m.equipment(t.full))

proc coveragePct*(a, b: int): int =
  ## a of b (b > 0) as a whole percent for the coverage dashboard, where 100 % must mean all and 0 % none: to the
  ## nearest, but never 100 while one is missing (199 of 200 = 99) and never 0 when there is one (1 of 300 = 1).
  ## The web (systems.js KSys.pct) and Android (Coverage.kt pct) clients use the same rule.
  if a <= 0: return 0
  if a >= b: return 100
  clamp((200 * a + b) div (2 * b), 1, 99)

proc coverageView*(m: Model): JNode =
  ## How complete the plant's record is, per sheet and per system, to show where the team should go next: tags
  ## checked by a person, codes with photos (both, equipment only, tag plate only, none), codes with a known place,
  ## readings still to review, and tags people marked as missed by the reader.
  type Counts = object
    tags, verified, review, marked, codes, located: int
    photos: array[4, int]          # both, equipment, plate, none
  const kinds = ["both", "equipment", "plate", "none"]
  proc photoIdx(c: string): int =
    for i, k in kinds:
      if k == c: return i
    3
  proc toJ(c: Counts): JNode =
    O(("tags", I(c.tags)), ("verified", I(c.verified)), ("review", I(c.review)), ("marked", I(c.marked)),
      ("codes", I(c.codes)), ("located", I(c.located)),
      ("photos", O(("both", I(c.photos[0])), ("equipment", I(c.photos[1])), ("plate", I(c.photos[2])), ("none", I(c.photos[3])))))
  let covers = m.photoCovers
  # a code is checked when a person checked any of its tags (it may be "auto" on one sheet and verified on another);
  # tags marked by hand count as checked too: an approved marked tag is a person's reading
  var checkedCodes: HashSet[string]
  for t in m.tags:
    if t.kks.len > 0 and t.status in ["verified", "confirmed"]: checkedCodes.incl t.full
  var bySheet = initOrderedTable[string, Counts]()
  for si in m.sheets: bySheet[si.id] = Counts()
  var bySys = initTable[string, Counts]()
  var all = Counts()
  var seenSheet = initTable[string, HashSet[string]]()
  var seenSys, seenAll: HashSet[string]
  # located per tag, once per (unit-less body, full code): the code alone can't key it, a suffix may be typed into the code;
  # the equipment records looked up by a table built once (state.equipment is a list of fields)
  var eqTab = initTable[string, JNode]()
  let eq = if m.state != nil: m.state.get("equipment") else: nil
  if eq != nil and eq.kind == jObj:
    for (k, v) in eq.fields: discard eqTab.hasKeyOrPut(k, v)   # the first, as JNode.get
  var placed = initTable[(string, string), bool]()
  proc isLocated(t: Tag): bool =
    let key = (t.bodyOf, t.full)
    placed.withValue(key, v): return v[]
    result = m.locations.getOrDefault(key[0]).len > 0 or placeTyped(eqTab.getOrDefault(key[1]))
    placed[key] = result
  for t in m.tags:
    if t.sheet notin bySheet: bySheet[t.sheet] = Counts()
    var c = bySheet[t.sheet]
    inc c.tags
    inc all.tags
    if t.status in ["verified", "confirmed"]:
      inc c.verified
      inc all.verified
    if t.status == "review":
      inc c.review
      inc all.review
    if t.added.len > 0:
      inc c.marked
      inc all.marked
    let k = t.full
    if t.kks.len > 0:
      let p = photoIdx(covers.getOrDefault(k, "none"))
      if k notin seenSheet.mgetOrPut(t.sheet, initHashSet[string]()):
        seenSheet[t.sheet].incl k
        inc c.codes
        inc c.photos[p]
        if isLocated(t): inc c.located
      if k notin seenAll:
        seenAll.incl k
        inc all.codes
        inc all.photos[p]
        if isLocated(t): inc all.located
      if k notin seenSys:
        seenSys.incl k
        let (ok, d) = m.decode(t)
        let sys = if ok: d.sys else: ""
        var s = bySys.getOrDefault(sys)
        inc s.codes
        inc s.photos[p]
        if isLocated(t): inc s.located
        if k in checkedCodes: inc s.verified
        bySys[sys] = s
    bySheet[t.sheet] = c
  var sheets = newArr()
  for id, c in bySheet:
    let (ok, si) = m.sheetById(id)
    var j = toJ(c)
    j["id"] = S(id)
    j["name"] = S(if ok: si.name else: id)
    sheets.elems.add j
  var keys: seq[string]
  for k in bySys.keys: keys.add k
  keys.sort()
  var systems = newArr()
  for k in keys:
    let c = bySys[k]          # per code: tags, review and marked are per sheet only
    systems.elems.add O(("sys", S(k)), ("sys_name", S(if k.len > 0: m.systemName(k) else: "")), ("codes", I(c.codes)),
      ("verified", I(c.verified)), ("located", I(c.located)),
      ("photos", O(("both", I(c.photos[0])), ("equipment", I(c.photos[1])), ("plate", I(c.photos[2])), ("none", I(c.photos[3])))))
  O(("total", toJ(all)), ("sheets", sheets), ("systems", systems))

## The plant as the screens see it (ports index.html's model: eff(), mergeTags(), decode(), refLoc(), search):
## plant-data files (sheets, tags, procedures, locations), the program's KKS tables, and the live state from the log.
## Pure logic, shared by every UI (GNOME, Android through views.nim, Windows). Tested in core/tests/test_model.nim.

import std/[strutils, tables, sets, algorithm, math]
import json
from std/unicode import runeLen, runeSubStr

type
  Link* = object
    label*: string               ## an off-page connector's code ("C16"): the same code elsewhere continues the line
    bbox*: array[4, float]       ## level-0 px of its sheet
    conf*: float

  SheetInfo* = object
    id*, name*: string
    w*, h*: float               ## level-0 px
    scale*: float               ## level-0 px per point
    levels*: int
    rot*: int
    notes*: seq[string]
    links*: seq[Link]            ## sheets.json "links" (absent before 2026-10-07: none)
    raw*: JNode

  Tag* = object
    id*, sheet*: string
    kks*, suffix*, isa*: string  ## kks "" = unread
    kind*, status*: string       ## status: auto · verified · review · confirmed
    conf*: float
    bbox*: array[4, float]       ## level-0 px of its sheet
    read*: (string, string)
    note*, flag*: string
    added*: string               ## an added tag's id (R6)
    suggestion*: JNode
    symbol*: JNode               ## tags.json "symbol": the valve symbol the importer found, nil = none (importer/README)

  Decoded* = object
    blk*, sys*, fn*, comp*, num*: string
    isa*: string                 ## the function letters in words

  Model* = ref object
    sheets*: seq[SheetInfo]
    baseTags*: seq[Tag]
    tags*: seq[Tag]              ## effective: reviews applied, rejected removed, added tags merged
    procs*: JNode
    kksTables*: JNode
    locations*: Table[string, seq[JNode]]   ## by KKS body (no unit prefix)
    descriptions*: Table[string, JNode]      ## descriptions.json: code → {text, basis}, drafts until a person confirms
    state*: JNode                ## /api/state
    sheetStats*: Table[string, SheetStat]   ## by sheet id, made by merge() (never per keystroke): tag counts, systems

  SheetStat* = object
    tags*, review*: int
    systems*: HashSet[string]    ## the three-letter system codes of the sheet's tags that decode ("LAB")

proc full*(t: Tag): string = t.kks & t.suffix
proc bodyOf*(t: Tag): string = (if t.kks.len > 2: t.kks[2 .. ^1] else: "")

proc s(n: JNode, k: string, d = ""): string =
  let v = n.get(k)
  if v != nil and v.isStr: v.s else: d

proc f(n: JNode, k: string, d = 0.0): float =
  let v = n.get(k)
  if v != nil and v.isNum: v.num else: d

const
  MaxLinksPerSheet* = 500
  ## sheets.json is published data but read as untrusted: a P&ID has tens of connectors, and every connector is
  ## matched against every other with its label (views.linksView), so a sheet keeps at most this many
  MaxLinkLabel* = 16             ## a connector's code is a letter and a digit or two ("C16"); longer is not one
  MaxLinkSide* = 100.0           ## points: the circles are 10-36 pt across

proc linkBoxOk(b: array[4, float], scale: float): bool =
  ## finite, ordered, at most MaxLinkSide across, and finite in points: a huge or reversed box would cover the whole
  ## drawing (every click a connector) and an infinite one breaks the JSON and the view
  let sc = if scale > 0: scale else: 2.0
  for v in b:
    if classify(v) in {fcNan, fcInf, fcNegInf} or classify(v / sc) in {fcNan, fcInf, fcNegInf}: return false
  b[2] > b[0] and b[3] > b[1] and (b[2] - b[0]) / sc <= MaxLinkSide and (b[3] - b[1]) / sc <= MaxLinkSide

proc parseSheets*(j: JNode): seq[SheetInfo] =
  for x in j.elems:
    var si = SheetInfo(id: x.s("id"), name: x.s("name"), w: x.f("w"), h: x.f("h"), scale: x.f("scale", 2.0),
                       levels: int(x.f("levels")), rot: int(x.f("rot")), raw: x)
    if x.get("notes") != nil:
      for n in x["notes"].elems:
        if n.isStr: si.notes.add n.s
    let ls = x.get("links")
    if ls != nil and ls.kind == jArr:
      for l in ls.elems:
        if si.links.len >= MaxLinksPerSheet: break
        let b = if l.kind == jObj: l.get("bbox") else: nil
        if l.kind != jObj or l.s("label").len == 0 or l.s("label").len > MaxLinkLabel or b == nil or b.kind != jArr or b.elems.len != 4: continue
        # a conf the reader turned into Inf (1e999) would make the views' JSON unreadable ("inf"): taken as read
        let c = l.get("conf")
        var k = Link(label: l.s("label"), conf: if c != nil and c.isNum and classify(c.num) notin {fcInf, fcNegInf, fcNan}: c.num else: 1.0)
        var ok = true
        for i in 0 .. 3:
          if not b[i].isNum: ok = false
          else: k.bbox[i] = b[i].num
        if ok and linkBoxOk(k.bbox, si.scale): si.links.add k
    result.add si

proc parseTag(x: JNode): Tag =
  result = Tag(id: x.s("id"), sheet: x.s("sheet"), kks: x.s("kks"), suffix: x.s("suffix"), isa: x.s("isa"),
               kind: x.s("kind"), status: x.s("status"), conf: x.f("conf"), note: x.s("note"), flag: x.s("flag"),
               suggestion: x.get("suggestion"))
  let sym = x.get("symbol")
  if sym != nil and sym.kind == jObj and sym.get("type").isStr and sym["type"].s.len in 1 .. 100: result.symbol = sym
  let b = x.get("bbox")
  if b != nil and b.elems.len == 4:
    for i in 0 .. 3: result.bbox[i] = b[i].num
  let r = x.get("read")
  if r != nil and r.elems.len == 2: result.read = (r[0].s, r[1].s)

proc parseTags*(j: JNode): seq[Tag] =
  for x in j.elems: result.add parseTag(x)

proc entryKind*(r: JNode): string =
  ## a locations.json entry's kind (PROTOCOL-v2 §19): "row" without one, "point", or "" for any other (left out)
  let k = r.get("kind")
  if k == nil or k.kind == jNull: "row"
  elif k.kind == jStr and k.s == "point": "point"
  else: ""

proc buildLocations*(j: JNode): Table[string, seq[JNode]] =
  ## locations.json {source, note, entries: [{kks, level, cabinet, desc, …}]}: the list has no unit prefix, so it is
  ## keyed by the KKS without the 2-digit unit (index.html)
  let entries = if j.kind == jObj and j.get("entries") != nil and j["entries"].kind == jArr: j["entries"].elems
                elif j.kind == jArr: j.elems
                else: @[]
  for row in entries:
    if row.kind == jObj and row.entryKind in ["row", "point"]:   # rows and instrument points; other kinds left out (§19)
      result.mgetOrPut(row.s("kks"), @[]).add row

const DescriptionMax* = 2000

proc parseDescriptions*(j: JNode): Table[string, JNode] =
  ## descriptions.json (optional plant data, published by the manager): {"11LAB70AA500": {"text": "…", "basis": "…"}}.
  ## Drafted suggestions of what the equipment does; shown as "draft, unchecked" until a person confirms one, which
  ## writes it as the equipment's custom field "Description" (DescriptionKey) through the normal proposal flow.
  ## A plain string value is the text with no basis; entries without text are skipped.
  if j == nil or j.kind != jObj: return
  for (k, v) in j.fields:
    var text, basis = ""
    if v.kind == jStr: text = v.s
    elif v.kind == jObj:
      text = v.s("text")
      basis = v.s("basis")
    text = text.strip
    # at most what an equipment custom field holds (2000 characters), so a draft can always be confirmed as is
    if text.runeLen > DescriptionMax: text = text.runeSubStr(0, DescriptionMax).strip
    if k.len > 0 and text.len > 0:
      result[k] = newObj(@[("text", newStr(text)), ("basis", newStr(basis.strip))])

proc loadDescriptions*(data: string, warn: proc (msg: string)): Table[string, JNode] =
  ## descriptions.json's bytes → parseDescriptions; a malformed file is skipped (told to `warn`) and never stops the
  ## plant data from loading: it is optional and written by hand
  if data.len == 0: return
  try: result = parseDescriptions(parseStrict(data, 4096))
  except JsonError as e:
    if warn != nil: warn("descriptions.json skipped: not valid JSON (" & e.msg & ")")

proc eff*(m: Model, t: Tag): (bool, Tag) =
  ## a person's review decision overrides the reader (index.html eff())
  result = (true, t)
  let reviews = if m.state != nil: m.state.get("reviews") else: nil
  let r = if reviews != nil: reviews.get(t.id) else: nil
  if r != nil and r.kind == jObj:
    if r.s("status") == "rejected": return (false, t)
    result[1].kks = r.s("kks")
    result[1].isa = r.s("isa")
    result[1].suffix = r.s("suffix")
    result[1].status = "confirmed"

proc merge*(m: Model) =
  ## TAGS = tags.json + added tags (mergeTags), then eff() on each
  var all = m.baseTags
  let added = if m.state != nil: m.state.get("added_tags") else: nil
  if added != nil:
    for a in added.elems:
      var t = Tag(id: "u:" & a.s("id"), sheet: a.s("sheet"), kks: a.s("kks"), suffix: a.s("suffix"), isa: a.s("isa"),
                  kind: a.s("kind"), conf: 1, note: a.s("note"), added: a.s("id"))
      t.status = if t.kks.len > 0: "verified" else: "review"
      let b = a.get("bbox")
      if b != nil and b.elems.len == 4:
        for i in 0 .. 3: t.bbox[i] = b[i].num
      all.add t
  m.tags.setLen(0)
  for t in all:
    let (ok, e) = m.eff(t)
    if ok: m.tags.add e
  m.sheetStats = initTable[string, SheetStat]()
  for t in m.tags:
    let st = addr m.sheetStats.mgetOrPut(t.sheet, SheetStat())
    inc st.tags
    if t.status == "review": inc st.review
    let k = t.kks
    if k.len == 12 and k[0 .. 1].allCharsInSet(Digits) and k[2 .. 4].allCharsInSet(UppercaseLetters) and
       k[5 .. 6].allCharsInSet(Digits) and k[7 .. 8].allCharsInSet(UppercaseLetters) and k[9 .. 11].allCharsInSet(Digits):
      st.systems.incl k[2 .. 4]

proc tagsOf*(m: Model, sheet: string): seq[Tag] =
  for t in m.tags:
    if t.sheet == sheet: result.add t

proc tagById*(m: Model, id: string): (bool, Tag) =
  for t in m.tags:
    if t.id == id: return (true, t)

proc sheetById*(m: Model, id: string): (bool, SheetInfo) =
  for s in m.sheets:
    if s.id == id: return (true, s)

proc table(m: Model, name: string): JNode =
  if m.kksTables != nil and m.kksTables.get(name) != nil: m.kksTables[name] else: newObj()

proc decode*(m: Model, t: Tag): (bool, Decoded) =
  ## KKS → its parts (R3); false when the code isn't a full equipment code
  let k = t.kks
  if not (k.len == 12 and k[0 .. 1].allCharsInSet(Digits) and k[2 .. 4].allCharsInSet(UppercaseLetters) and
          k[5 .. 6].allCharsInSet(Digits) and k[7 .. 8].allCharsInSet(UppercaseLetters) and k[9 .. 11].allCharsInSet(Digits)):
    return
  var d = Decoded(blk: k[0 .. 1], sys: k[2 .. 4], fn: k[5 .. 6], comp: k[7 .. 8], num: k[9 .. 11])
  if t.isa.len > 0:
    let first = if t.isa.startsWith("PD"): "PD" else: t.isa[0 .. 0]
    var words: seq[string]
    for c in t.isa[first.len .. ^1]:
      words.add m.table("isa_next").s($c, $c)
    d.isa = m.table("isa_first").s(first, first) & " — " & words.join(", ")
  (true, d)

proc blockName*(m: Model, b: string): string = m.table("blocks").s(b)
proc systemName*(m: Model, s: string): string = m.table("systems").s(s)
proc componentName*(m: Model, c: string): string = m.table("components").s(c)

proc kindName*(m: Model, t: Tag): string =
  let (ok, d) = m.decode(t)
  if not ok: return t.kind
  let n = m.componentName(d.comp)
  if n.len > 0: n else: "Component code " & d.comp

proc lvlName(l: string): string =
  ## index.html lvlName: "14 m" / "14.50m" → "14 m" / "14.5 m"; anything with "out" → "Outside HRSG"
  var x = l.strip
  if x.len >= 2 and x[^1] in {'m', 'M'}:
    let num = x[0 ..< x.len - 1].strip
    var ok = num.len > 0 and num[0] in Digits
    var dots = 0
    for c in num:
      if c == '.': inc dots
      elif c notin Digits: ok = false
    if ok and dots <= 1 and not num.endsWith("."):
      let v = parseFloat(num)
      return (if v == float(int64(v)): $int64(v) else: $v) & " m"
  if "out" in x.toLowerAscii: return "Outside HRSG"
  x

type RefLoc* = object
  rows*: seq[JNode]       ## location rows (the platform or floor, a cabinet …)
  points*: seq[JNode]     ## instrument points ("kind": "point": the instrument's own elevation and grid)
  elev*, cabinet*: string

proc pointElev*(r: JNode): string =
  ## an instrument point's elevation as text ("33 m", "12.5 m"), "" without a number
  let v = r.get("elev_m")
  if v == nil or v.kind notin {jInt, jFloat}: return ""
  let x = v.num
  if x != x or x > 1e6 or x < -1e6: return ""
  # to the millimetre, never in exponent form, without trailing zeros (index.js ptElev the same)
  var t = formatFloat(x, ffDecimal, 3)
  t = t.strip(leading = false, chars = {'0'}).strip(leading = false, chars = {'.'})
  if t == "-0": t = "0"
  t & " m"

proc pointText*(r: JNode): string =
  ## "33 m · grid K16 F08" (the parts there are)
  var parts: seq[string]
  if r.pointElev.len > 0: parts.add r.pointElev
  if r.s("grid").len > 0: parts.add "grid " & r.s("grid")
  parts.join(" · ")

proc pointSource*(r: JNode): string =
  ## "<document>, page N" (the parts there are)
  result = r.s("source")
  let p = r.get("page")
  # a whole number from 1 to 100000 (JSON writes 5 or 5.0 alike), else no page
  if p != nil and p.kind in {jInt, jFloat} and p.num == p.num and p.num >= 1 and p.num <= 100000 and
     p.num == float(int64(p.num)):
    result.add (if result.len > 0: ", page " else: "page ") & $int64(p.num)

proc refLoc*(m: Model, body: string): RefLoc =
  ## the location list's value per field, or "" when the list contradicts itself; instrument points apart (PROTOCOL-v2
  ## §19 locations.json): they never count toward the rows' agreement. Entries of other kinds are left out.
  for r in m.locations.getOrDefault(body):
    case r.entryKind
    of "row": result.rows.add r
    of "point": result.points.add r
    else: discard
  var elevs, cabs: HashSet[string]
  for r in result.rows:
    let e = lvlName(r.s("level"))
    if e.len > 0: elevs.incl e
    let c = r.s("cabinet")
    if c.len > 0: cabs.incl c
  if elevs.len == 1:
    for e in elevs: result.elev = e
  if cabs.len == 1:
    for c in cabs: result.cabinet = c

proc equipment*(m: Model, k: string): JNode =
  let eq = if m.state != nil: m.state.get("equipment") else: nil
  if eq != nil and eq.get(k) != nil: eq[k] else: newObj()

proc photosOf*(m: Model, k: string): seq[JNode] =
  let ph = if m.state != nil: m.state.get("photos") else: nil
  if ph != nil:
    for p in ph.elems:
      if p.s("kks") == k: result.add p

const PlateCaption* = "Tag plate"
  ## a photo of the equipment's tag plate is a photo whose caption starts with this (PROTOCOL-v2 §9: a convention)

const DescriptionKey* = "Description"
  ## the equipment custom field ({k, v}) a confirmed description is kept in

proc isPlate*(caption: string): bool = caption.startsWith(PlateCaption)
proc photoKind*(caption: string): string =
  ## "plate" (a tag plate photo) or "equipment": the two kinds of photo a code has, never competing with each other
  if isPlate(caption): "plate" else: "equipment"

proc photoCover*(m: Model, k: string): string =
  ## which photos a code has: "both", "equipment", "plate" or "none" (the drawings' photo coverage view)
  if k.len == 0: return "none"
  var equip, plate = false
  for p in m.photosOf(k):
    if isPlate(p.s("caption")): plate = true else: equip = true
  if equip and plate: "both" elif equip: "equipment" elif plate: "plate" else: "none"

proc customOf*(e: JNode, key: string): string =
  ## the value of an equipment custom field ("" = none)
  let c = e.get("custom")
  if c != nil and c.kind == jArr:
    for x in c.elems:
      if x.kind == jObj and x.s("k") == key: return x.s("v")

proc draftOf*(m: Model, t: Tag): JNode =
  ## the drafted description for a tag: by its full code, else without the suffix; nil = none
  result = m.descriptions.getOrDefault(t.full)
  if result == nil and t.suffix.len > 0: result = m.descriptions.getOrDefault(t.kks)

proc photoCovers*(m: Model): Table[string, string] =
  ## photoCover for every code that has photos, in one pass (a code missing here has "none"); views that colour many
  ## codes use this: photoCover per code scans every photo each time
  var equip, plate: HashSet[string]
  let ph = if m.state != nil: m.state.get("photos") else: nil
  if ph != nil:
    for p in ph.elems:
      let k = p.s("kks")
      if k.len == 0: continue
      if p.s("caption").isPlate: plate.incl k else: equip.incl k
  for k in equip: result[k] = (if k in plate: "both" else: "equipment")
  for k in plate:
    if k notin equip: result[k] = "plate"

proc procsOf*(m: Model, k: string): seq[string] =
  let links = if m.state != nil: m.state.get("links") else: nil
  if links != nil:
    for l in links.elems:
      if l.s("kks") == k and l.s("proc") notin result: result.add l.s("proc")

proc procById*(m: Model, id: string): JNode =
  if m.procs != nil:
    for p in m.procs.elems:
      if p.s("id") == id: return p

proc normCode(s: string): string =
  for c in s.toUpperAscii:
    if c in {'A' .. 'Z', '0' .. '9'}: result.add c

proc search*(m: Model, q: string, limit = 60): seq[Tag] =
  ## R2: KKS (full, partial, with or without the unit prefix, with suffixes) or description (component, system,
  ## equipment notes, the location list's description). Exact code matches first.
  let code = normCode(q)
  let words = q.toLowerAscii.splitWhitespace
  if code.len == 0 and words.len == 0: return
  var scored: seq[(int, int, Tag)]
  for i, t in m.tags:
    let f = t.full
    var score = 0
    if code.len >= 2:
      if f == code or (f.len > 2 and f[2 .. ^1] == code): score = 100
      elif f.startsWith(code) or (f.len > 2 and f[2 .. ^1].startsWith(code)): score = 60
      elif code in f: score = 40
    if score == 0 and words.len > 0:
      var hay = (m.kindName(t) & " " & m.systemName(if t.kks.len >= 5: t.kks[2 .. 4] else: "") & " " &
                 t.isa & " " & m.equipment(f).s("notes")).toLowerAscii
      let rl = m.refLoc(t.bodyOf)
      for r in rl.rows: hay.add " " & r.s("desc").toLowerAscii
      for r in rl.points: hay.add " " & r.s("desc").toLowerAscii & " " & r.s("grid").toLowerAscii
      var all = true
      for w in words:
        if w notin hay: all = false
      if all: score = 10
    if score > 0: scored.add((-score, i, t))
  scored.sort(proc (a, b: (int, int, Tag)): int = cmp((a[0], a[1]), (b[0], b[1])))
  for x in scored[0 ..< min(limit, scored.len)]: result.add x[2]

# ---------------------------------------------------------------- search text that follows the language (L4)

const FoldLatin = [
  ("a", "àáâãäåāăąǎÀÁÂÃÄÅĀĂĄǍ"), ("c", "çćĉċčÇĆĈĊČ"), ("d", "ďđĎĐ"), ("e", "èéêëēĕėęěÈÉÊËĒĔĖĘĚ"),
  ("g", "ĝğġģĜĞĠĢ"), ("h", "ĥħĤĦ"), ("i", "ìíîïĩīĭįıÌÍÎÏĨĪĬĮİ"), ("j", "ĵĴ"), ("k", "ķĶ"), ("l", "ĺļľŀłĹĻĽĿŁ"),
  ("n", "ñńņňÑŃŅŇ"), ("o", "òóôõöøōŏőÒÓÔÕÖØŌŎŐ"), ("r", "ŕŗřŔŖŘ"), ("s", "śŝşšŚŜŞŠ"), ("t", "ţťŧŢŤŦ"),
  ("u", "ùúûüũūŭůűųÙÚÛÜŨŪŬŮŰŲ"), ("w", "ŵŴ"), ("y", "ýÿŷÝŸŶ"), ("z", "źżžŹŻŽ")]
  ## systems.js KSys.fold holds the same table (tests/web/sheets-vectors.json checks them equal)

iterator codePoints(s: string): (int32, int, int) =
  ## UTF-8 → (code point, byte start, byte length); a byte that doesn't start a whole sequence comes as itself
  var i = 0
  while i < s.len:
    let b = int32(s[i])
    var n = 1
    var c = b
    if b >= 0xF0 and b < 0xF8: n = 4; c = b and 0x07
    elif b >= 0xE0: n = 3; c = b and 0x0F
    elif b >= 0xC0: n = 2; c = b and 0x1F
    if n > 1 and i + n <= s.len:
      for k in 1 ..< n:
        if (int32(s[i + k]) and 0xC0) != 0x80: n = 1
      if n > 1:
        for k in 1 ..< n: c = (c shl 6) or (int32(s[i + k]) and 0x3F)
    else: n = 1
    if n == 1: c = b
    yield (c, i, n)
    i += n

const LatinPairs = block:
  var pairs: seq[(int32, char)]
  for (base, chars) in FoldLatin:
    for (x, _, _) in chars.codePoints: pairs.add((x, base[0]))
  pairs

proc foldText*(s: string): string =
  ## text as search compares it, the same on every client: ASCII case, Latin letters without their accents, and
  ## Arabic letter forms as their base letter (أ إ آ ٱ → ا, ة → ه, ى → ي; harakat, the dagger alif and tatweel
  ## dropped; Arabic-Indic digits → 0–9). Combining marks (U+0300–U+036F) are dropped, so decomposed text folds the
  ## same. Anything else is kept as it is.
  for (c, at, n) in s.codePoints:
    if c < 0x80:
      result.add (if char(c) in {'A' .. 'Z'}: char(c + 32) else: char(c))
    elif c in 0x0300'i32 .. 0x036F'i32 or c in 0x064B'i32 .. 0x065F'i32 or c == 0x0670 or c == 0x0640: discard
    elif c in [0x0622'i32, 0x0623, 0x0625, 0x0671]: result.add "\u0627"
    elif c == 0x0629: result.add "\u0647"
    elif c == 0x0649: result.add "\u064A"
    elif c in 0x0660'i32 .. 0x0669'i32: result.add char(ord('0') + c - 0x0660)
    elif c in 0x06F0'i32 .. 0x06F9'i32: result.add char(ord('0') + c - 0x06F0)
    else:
      var base = '\0'
      for (x, b) in LatinPairs:
        if x == c: base = b
      if base != '\0': result.add base else: result.add s[at ..< at + n]

proc searchWords*(q: string): seq[string] = foldText(q).splitWhitespace
  ## a query as the words every match must contain

type SheetMatch* = object
  index*: int                    ## into m.sheets
  via*: seq[string]              ## the system codes it matched by ("LAB"), none when the name or id has every word

proc sheetMatches*(m: Model, q: string): seq[SheetMatch] =
  ## the sheets a sheet-list filter shows, in its order. Every word of `q` must be in the sheet's name or id
  ## (foldText: case, accents and Arabic forms don't matter); a word of three letters may instead be a system code
  ## that some tag of the sheet has (LAB). Sheets whose name or id has every word come first, then those found by a
  ## system code; each in the plant's order. An empty query keeps every sheet.
  let words = searchWords(q)
  var bySystem: seq[SheetMatch]
  for i, si in m.sheets:
    if words.len == 0:
      result.add SheetMatch(index: i)
      continue
    let hay = foldText(si.name) & "\n" & foldText(si.id)
    var ok = true
    var via: seq[string]
    for w in words:
      if w in hay: continue
      if w.len == 3 and w.allCharsInSet({'a' .. 'z'}):
        let code = w.toUpperAscii
        if code in m.sheetStats.getOrDefault(si.id).systems:
          if code notin via: via.add code
          continue
      ok = false
      break
    if not ok: continue
    if via.len == 0: result.add SheetMatch(index: i)
    else: bySystem.add SheetMatch(index: i, via: via)
  result.add bySystem

# ---------------------------------------------------------------- valve type (from the drawing's symbol)

const ValveTypeKey* = "Valve type"
  ## the equipment custom field ({k, v}) a confirmed or corrected valve type is kept in

const CustomMax = 100   ## custom fields per equipment (PROTOCOL-v2: `custom` is a list of at most 100)

proc customValue(e: JNode, key: string): string =
  let c = e.get("custom")
  if c != nil and c.kind == jArr:
    for x in c.elems:
      if x.kind == jObj and x.s("k") == key and x.s("v").len > 0: return x.s("v")

proc finiteNum*(n: JNode): bool =
  ## a number that can be written back as JSON (the reader turns 1e999 into Inf)
  n.isNum and classify(n.num) notin {fcInf, fcNegInf, fcNan}

proc drawnValveType*(t: Tag): string =
  ## the importer's reading of the tag's valve symbol in words ("gate valve, motor-operated, normally closed"); "" = none
  if t.symbol == nil: return ""
  result = t.symbol.s("type")
  if t.symbol.s("actuator") == "motor": result.add ", motor-operated"
  let nc = t.symbol.get("nc")
  # `nc` = the body is hatched; hatching means normally closed (the legend table doesn't say so: the user confirmed
  # the convention for these drawings, 2026-10-09)
  if nc != nil and nc.kind == jBool and nc.b: result.add ", normally closed"

proc valveTypeOf*(m: Model, t: Tag): JNode =
  ## The valve type the equipment panel shows: confirmed (the custom field "Valve type", set through the normal
  ## equipment proposal) or read from the drawing's symbol, "unchecked", with the proposal that confirms it (a UI
  ## may let the person edit `v` first: that is a correction). nil = neither.
  let k = t.full
  let drawn = drawnValveType(t)
  let eq = m.equipment(k)
  let have = if k.len > 0: customValue(eq, ValveTypeKey) else: ""
  if have.len > 0:
    return newObj(@[("status", newStr("confirmed")), ("text", newStr(have)), ("drawn", newStr(drawn)),
                    ("label", newStr("confirmed")), ("line", newStr("Valve type: " & have & " (confirmed)")),
                    ("drawn_differs", newBool(drawn.len > 0 and drawn != have))])
  if drawn.len == 0 or k.len == 0: return nil
  # the symbol belongs to the code the reader saw; a review that corrected it to a non-valve (component not AA) drops it
  if not (t.kks.len == 12 and t.kks[7 .. 8] == "AA"): return nil
  var base = newArr()
  let cur = eq.get("custom")
  if cur != nil and cur.kind == jArr:
    for x in cur.elems: base.elems.add x
  # an empty "Valve type" entry already there is replaced, never doubled; a full list (100 fields) can't take one more
  var changed = newArr()
  var placed = false
  for x in base.elems:
    if not placed and x.kind == jObj and x.s("k") == ValveTypeKey:
      changed.elems.add newObj(@[("k", newStr(ValveTypeKey)), ("v", newStr(drawn))])
      placed = true
    elif not (x.kind == jObj and x.s("k") == ValveTypeKey):
      changed.elems.add x
  if not placed: changed.elems.add newObj(@[("k", newStr(ValveTypeKey)), ("v", newStr(drawn))])
  var conf = t.symbol.get("conf")
  if not conf.finiteNum: conf = newNull()
  result = newObj(@[("status", newStr("drawing")), ("text", newStr(drawn)), ("conf", conf),
                    ("label", newStr("from the drawing, unchecked")),
                    ("line", newStr("Valve type: " & drawn & " (from the drawing, unchecked)")),
                    ("confirm", newNull())])
  if changed.elems.len <= CustomMax:
    let payload = newObj(@[("kks", newStr(k)), ("changes", newObj(@[("custom", changed)])),
                           ("base", newObj(@[("custom", base)]))])
    result["confirm"] = newObj(@[("kind", newStr("equipment")), ("payload", payload)])

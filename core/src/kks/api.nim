## The plant API: what the pages and the native UIs ask for, as JSON request → JSON response, on top of the node.
## Same paths and shapes as v1 (app.py + server/changes.py, and the Kotlin LocalApi), so the web UI keeps working.
## Network actions (sync now, joining through a server or an invite) are the platform's; the server adds its
## password accounts on top (it passes the signed-in account as the actor).

import std/[algorithm, base64, math, sets, strutils, tables, unicode]
import json, crypto, util, proto, replay, node, plant, progress, invites, extras, plantdata, diagnostics, relaykey, fieldrules
from model import photoKind

type
  Actor* = object
    ## Who acts: the person and the device whose log gets the entries (this device's own key in peer mode; the
    ## account's custodial key on the server).
    person*, device*: string
    key*: PrivateKey
    username*, fullName*, role*: string
    position*: JNode

  Response* = object
    status*: int
    json*: JNode
    bytes*: string
    contentType*: string
    headers*: seq[(string, string)]

  ApiError* = object of CatchableError
    status*: int
    extra*: JNode

  Api* = ref object
    n*: Node
    invites*: Invites
    rev*: int64
    mode*: string                     ## "peer" or "server"
    plantName*: string
    maxUpload*: int
    deviceLabel*: string
    photoEncoder*: proc (data: string): string   ## to JPEG XL (nil: keep what was sent)
    photoMsPerMp*: int
    syncPort*: int                    ## 0 = sync off
    syncSnapshot*: proc (): JNode
    addresses*: proc (): seq[string]
    relayChanged*: proc ()
    tagIdx: Table[string, string]     ## full code → tag id (tagIndex), for tagIdxKey
    tagIdxKey: string
    tagIndexCalls*: int               ## how often tagIndex ran (one per listing; checked by the tests)
    boardKey, whoKey: string          ## the head (headKey) the cached leaderboard / who-and-when walk is for
    boardCache, whoCache: JNode       ## whoCache: {"equipment_by": …, "photos": {photo id: who}}
    walks*: int                       ## how often the leaderboard or the who walk was computed (tests)

const
  RevertNote = "revert of rev "     ## the History notes of entries written by revert / restore to
  RestoreNote = "restore to rev "
  PickNote = "another photo was chosen"   ## the note of the rejections Pick writes by itself
  Kinds = ["equipment", "review", "link", "photo", "photo_delete", "tag_add", "tag_remove"]
  EqFields = ["area", "floor", "elev", "near", "loc", "notes", "custom"]
  Open = ["pending", "conflict"]
  Entities = ["equipment", "review", "link", "photo", "added_tag"]

proc headKey(a: Api): string =
  ## changes with every new log entry and every write through the API (submission rows, notes, the hide list)
  $a.rev & "|" & $a.n.entries.len

proc relayLoopbackWs*(url: string): bool =
  ## ws:// (no TLS) is allowed only to this machine: the relay twin in tests (finding #15). Everything else is wss://,
  ## so presence on the relay (the plant's room, device IDs, who is online) is never sent in clear.
  if not url.startsWith("ws://"): return false
  var host = url[5 .. ^1]
  let slash = host.find('/')
  if slash >= 0: host = host[0 ..< slash]
  if host.startsWith("["): host = host[1 .. max(1, host.find(']')) - 1]
  else:
    let colon = host.rfind(':')
    if colon >= 0: host = host[0 ..< colon]
  host == "127.0.0.1" or host == "localhost" or host == "::1"

proc fail*(status: int, msg: string, extra: JNode = nil) {.noreturn.} =
  let e = newException(ApiError, msg)
  e.status = status
  e.extra = extra
  raise e

proc bad(msg: string) {.noreturn.} = fail(400, msg)

proc errorCode*(status: int): string =
  ## what kind of error a status is, for the clients' own sentences (#371: each client says it in plain words; the
  ## core's text goes along as the detail): invalid (the request; the text says what), sign_in, not_allowed,
  ## not_found, conflict, too_large, too_many, server
  case status
  of 401: "sign_in"
  of 403: "not_allowed"
  of 404: "not_found"
  of 409: "conflict"
  of 413: "too_large"
  of 429: "too_many"
  of 400, 402, 405 .. 408, 410 .. 412, 414 .. 428, 430 .. 499: "invalid"
  else: "server"

proc ok(v: JNode = nil): Response =
  Response(status: 200, json: (if v == nil: newObj(@[("ok", newBool(true))]) else: v), contentType: "application/json")

proc O(fields: varargs[(string, JNode)]): JNode = newObj(@fields)
proc S(s: string): JNode = newStr(s)
proc I(i: int64): JNode = newInt(i)
proc B(b: bool): JNode = newBool(b)
proc orNull(s: string): JNode = (if s.len == 0: newNull() else: newStr(s))

proc newApi*(n: Node, mode = "peer"): Api =
  result = Api(n: n, invites: newInvites(), mode: mode, plantName: "Walkdown", maxUpload: 15 * 1024 * 1024,
               deviceLabel: "laptop", photoMsPerMp: 8000)
  let a = result
  n.listeners.add proc (why: string) =
    inc a.rev
    if why == "received" or why == "adopted":   # a submission row for every proposal that came by sync
      var known: HashSet[string]
      for r in n.store.subs():
        if not r["entry"].isNull: known.incl r["entry"].s
      if n.run != nil:
        for eid, _ in n.run.proposals:
          if eid notin known and eid in n.entries:
            let e = n.entries[eid]
            discard n.store.putSub(O(("id", newNull()), ("client_id", newNull()), ("entry", S(eid)),
                                     ("person", S(n.run.authors.getOrDefault(eid))), ("kind", e["type"]),
                                     ("created", I(e["hlc"][0].i div 1000)), ("held", newNull()), ("status", newNull()),
                                     ("note", newNull()), ("decided_at", newNull())))

proc isAdmin*(a: Actor): bool = a.role in ["admin", "manager"]

proc actorOf*(n: Node, device: string, key: PrivateKey): (bool, Actor) =
  ## The actor for a certified, unrevoked device of a known person.
  if n.run == nil or device notin n.run.devices or device in n.run.cuts: return
  let pid = n.run.devices[device]["person"].s
  if pid notin n.run.persons: return
  let p = n.run.persons[pid]
  (true, Actor(person: pid, device: device, key: key, username: p["username"].s, fullName: p["full_name"].s,
               position: p["position"], role: n.run.role(pid)))

proc owner*(a: Api): (bool, Actor) = a.n.actorOf(a.n.device, a.n.key)

proc need(me: Actor, role: string) =
  if (role == "admin" and not me.isAdmin) or (role == "manager" and me.role != "manager"): fail(403, role & " only")

proc write(a: Api, me: Actor, typ: string, body: JNode, now: int64): string =
  a.n.p.entryId(a.n.appendAs(me.key, typ, body, now))

# ---------------------------------------------------------------- payloads (Payloads.kt / changes.normalize)

proc defaultOf(field: string): JNode = (if field == "custom": newArr() else: newStr(""))

proc kksOf(v: JNode): string =
  if v != nil and v.kind == jStr and v.s.len in 3..24 and v.s.allCharsInSet({'0'..'9', 'A'..'Z', '/'}): v.s
  else: bad("bad KKS")

proc textOf(v: JNode, n = 4000): string =
  if v == nil or v.kind == jNull: return ""
  if v.kind != jStr or v.s.runeLen > n: bad("bad text field")
  v.s.strip

proc intOf(v: JNode): int64 =
  ## Python's int(): numbers, numeric text, booleans.
  if v == nil: bad("bad step")
  case v.kind
  of jInt: v.i
  of jBool: int64(v.b)
  of jFloat: (if v.f.classify in {fcNormal, fcZero, fcNegZero, fcSubnormal}: int64(trunc(v.f)) else: bad("bad step"))
  of jStr:
    try: parseBiggestInt(v.s.strip) except ValueError: bad("bad step")
  else: bad("bad step")

proc numOf(v: JNode): (bool, float) =
  if v == nil: return
  case v.kind
  of jInt: (true, float(v.i))
  of jFloat: (true, v.f)
  of jStr:
    try: (true, parseFloat(v.s.strip)) except ValueError: (false, 0.0)
  else: (false, 0.0)

proc truthy*(v: JNode): bool =
  if v == nil: return false
  case v.kind
  of jNull: false
  of jBool: v.b
  of jInt: v.i != 0
  of jFloat: v.f != 0
  of jStr: v.s.len > 0
  of jArr, jObj: v.len > 0
  of jBig: true

proc isHex32(s: string): bool = s.len == 32 and s.allCharsInSet({'0'..'9', 'a'..'f'})

proc fields(d: JNode): JNode =
  if d.kind != jObj: bad("unknown equipment field")
  result = newObj()
  for (f, v) in d.fields:
    if f notin EqFields: bad("unknown equipment field")
    if f == "custom":
      if v.kind != jArr or v.len > 100: bad("bad custom fields")
      var a = newArr()
      for x in v.elems:
        if x.kind == jObj: a.elems.add O(("k", S(textOf(x.get("k"), 200))), ("v", S(textOf(x.get("v"), 2000))))
      result[f] = a
    else:
      result[f] = S(textOf(v))

proc newHexId*(a: Api): string = hex(a.n.p.randomBytes(16))

proc tagPayload*(a: Api, p: JNode, keepId = ""): JNode =
  ## A hand-marked tag: sheet, box on the sheet image (px), code if readable.
  let sheet = p.get("sheet")
  if sheet == nil or sheet.kind != jStr or not (sheet.s.len in 1..24 and sheet.s[0] in {'a'..'z', '0'..'9'} and
     sheet.s.allCharsInSet({'a'..'z', '0'..'9', '-'})): bad("bad sheet")
  let raw = p.get("bbox")
  if raw == nil or raw.kind != jArr: bad("bad box")
  var bb: seq[float]
  for v in raw.elems:
    let (ok, x) = numOf(v)
    if not ok: bad("bad box")
    bb.add floor(x * 10 + 0.5) / 10
  if bb.len != 4 or not (0 <= bb[0] and bb[0] < bb[2] and bb[2] <= 20000 and 0 <= bb[1] and bb[1] < bb[3] and
     bb[3] <= 20000) or bb[2] - bb[0] < 4 or bb[3] - bb[1] < 4: bad("bad box")
  var code = ""
  for c in textOf(p.get("kks"), 32):
    if not c.isSpaceAscii: code.add c.toUpperAscii
  let isa = textOf(p.get("isa"), 12).toUpperAscii
  if isa.len > 0 and not (isa.len <= 6 and isa.allCharsInSet({'A'..'Z'})): bad("function letters: 1-6 letters, e.g. PI, TIAC")
  var kks, suffix = ""
  if code.len > 0:
    let okCode = code.len >= 12 and code.len <= 16 and code[0..1].allCharsInSet(Digits) and
      code[2..4].allCharsInSet({'A'..'Z'}) and code[5..6].allCharsInSet(Digits) and code[7..8].allCharsInSet({'A'..'Z'}) and
      code[9..11].allCharsInSet(Digits) and code[12 .. ^1].allCharsInSet({'A'..'Z', '0'..'9'})
    if not okCode: bad("That is not a valid KKS (e.g. 11LAB70AA500, suffix allowed)")
    kks = code[0 .. 11]
    suffix = code[12 .. ^1]
  let id = if keepId.len > 0: keepId elif p.get("id") != nil and p["id"].kind == jStr: p["id"].s else: a.newHexId
  var box = newArr()
  for x in bb: box.elems.add newFloat(x)
  O(("id", S(id)), ("sheet", sheet), ("bbox", box), ("kks", orNull(kks)), ("suffix", S(suffix)), ("isa", orNull(isa)),
    ("kind", S(if isa.len > 0: "instrument" else: "equipment")),
    ("orient", S(if bb[3] - bb[1] > bb[2] - bb[0]: "v" else: "h")), ("note", S(textOf(p.get("note"), 500))))

proc floorOk(v: string): bool = v.len == 0 or v == "10" or (v.len == 1 and v[0] in Digits)
const FloorRule = "Floor: a whole number from 0 to 10 (the height goes in Elevation)"

proc normalize*(a: Api, kind: string, p: JNode): JNode =
  ## Validate a client payload -> the payload to keep (photos: the image goes into the blob store).
  if kind notin Kinds or p == nil or p.kind != jObj: bad("bad submission kind or payload")
  case kind
  of "equipment":
    let k = kksOf(p.get("kks"))
    let changes = fields(if p.get("changes") != nil: p["changes"] else: newObj())
    let base = fields(if p.get("base") != nil: p["base"] else: newObj())
    if changes.len == 0: bad("no changes")
    let fl = changes.get("floor")
    if fl != nil and not floorOk(fl.s): bad(FloorRule)
    var bs = newObj()
    for (f, _) in changes.fields: bs[f] = (if base.has(f): base[f] else: defaultOf(f))
    O(("kks", S(k)), ("changes", changes), ("base", bs))
  of "review":
    let tag = textOf(p.get("tag_id"), 64)
    let d = if p.get("data") != nil and p["data"].kind == jObj: p["data"] else: newObj()
    let st = d.get("status")
    if tag.len == 0 or st == nil or st.kind != jStr or st.s notin ["confirmed", "rejected"]: bad("bad review")
    var data = O(("status", st))
    if st.s == "confirmed":
      data["kks"] = S(kksOf(d.get("kks")))
      data["suffix"] = S(textOf(d.get("suffix"), 8))
      data["isa"] = orNull(textOf(d.get("isa"), 12))
    O(("tag_id", S(tag)), ("data", data), ("base", if p.get("base") != nil and p["base"].kind == jObj: p["base"] else: newNull()))
  of "link":
    let pr = textOf(p.get("proc"), 32)
    let k = kksOf(p.get("kks"))
    let step = intOf(p.get("step"))
    if pr.len == 0: bad("bad procedure")
    O(("proc", S(pr)), ("step", I(step)), ("kks", S(k)), ("on", B(if p.has("on"): truthy(p["on"]) else: true)))
  of "photo":
    let k = kksOf(p.get("kks"))
    let url = if p.get("dataUrl") != nil and p["dataUrl"].kind == jStr: p["dataUrl"].s else: ""
    var ok = false
    for t in ["jpeg", "jpg", "png", "webp", "jxl"]:
      if url.startsWith("data:image/" & t & ";base64,"): ok = true
    if not ok: bad("bad image")
    var raw: string
    try:
      var b64 = url[url.find(',') + 1 .. ^1]
      b64 = b64.multiReplace(("\n", ""), ("\r", ""), (" ", ""))
      raw = decode(b64)
    except ValueError: bad("bad image")
    if raw.len > a.maxUpload: bad("image too large")
    if blobExt(raw) notin ["jpg", "png", "webp", "jxl"]: bad("not an image")
    if a.photoEncoder != nil and blobExt(raw) != "jxl":
      try: raw = a.photoEncoder(raw)
      except CatchableError as e: bad("not a readable image (" & e.msg & ")")
    elif blobExt(raw) != "jxl":
      # photos are stored as JPEG XL only (decision 0018); a device without an encoder takes JXL from its clients
      bad("photos must be sent as JPEG XL")
    let sha = a.n.keepBlob(raw)
    O(("kks", S(k)), ("photo_id", S(a.newHexId)), ("file", S(a.n.blobName(sha))), ("blob", S(sha)), ("size", I(raw.len)),
      ("caption", S(textOf(p.get("caption"), 500))))
  of "tag_add": a.tagPayload(p)
  of "tag_remove":
    let id = textOf(p.get("id"), 64)
    if not isHex32(id): bad("bad tag id")
    O(("id", S(id)))
  else:
    let id = textOf(p.get("photo_id"), 64)
    if not isHex32(id): bad("bad photo id")
    O(("photo_id", S(id)))

proc toBody*(kind: string, p: JNode): JNode =
  case kind
  of "photo": O(("photo", p["photo_id"]), ("kks", p["kks"]), ("blob", p["blob"]), ("caption", p["caption"]))
  of "photo_delete": O(("photo", p["photo_id"]))
  of "tag_add":
    var bb = newArr()
    for x in p["bbox"].elems: bb.elems.add I(int64(floor(x.num * 10 + 0.5)))
    O(("tag", p["id"]), ("sheet", p["sheet"]), ("bbox", bb), ("kks", p["kks"]), ("suffix", p["suffix"]), ("isa", p["isa"]),
      ("note", p["note"]))
  of "tag_remove": O(("tag", p["id"]))
  else: p

proc tagOut*(id: string, t: JNode): JNode =
  var bb: seq[float]
  for x in t["bbox"].elems: bb.add float(x.i) / 10
  var box = newArr()
  for x in bb: box.elems.add newFloat(x)
  O(("id", S(id)), ("sheet", t["sheet"]), ("bbox", box), ("kks", t["kks"]), ("suffix", t["suffix"]), ("isa", t["isa"]),
    ("kind", S(if t["isa"].isNull: "equipment" else: "instrument")),
    ("orient", S(if bb[3] - bb[1] > bb[2] - bb[0]: "v" else: "h")), ("note", t["note"]))

proc toPayload(a: Api, kind: string, b: JNode): JNode =
  case kind
  of "photo": O(("photo_id", b["photo"]), ("kks", b["kks"]), ("file", S(a.n.blobName(b["blob"].s))), ("caption", b["caption"]))
  of "photo_delete": O(("photo_id", b["photo"]))
  of "tag_add": tagOut(b["tag"].s, b)
  of "tag_remove": O(("id", b["tag"]))
  else: b

proc valueOut(a: Api, entity: string, key, v: JNode): JNode =
  ## A replay value in the shape History has always shown.
  if v == nil or v.kind == jNull: return newNull()
  if entity == "photo": return O(("kks", v["kks"]), ("file", S(a.n.blobName(v["blob"].s))), ("caption", v["caption"]))
  if entity == "added_tag":
    result = tagOut(key.s, v)
    result.del("id")
    return
  v

proc target(kind: string, b: JNode): string =
  case kind
  of "equipment": "equipment:" & b["kks"].s
  of "review": "review:" & b["tag_id"].s
  of "link": "link:" & b["proc"].s & "|" & $b["step"].i & "|" & b["kks"].s
  of "photo": "photo:" & b["kks"].s
  of "photo_delete": "photo_delete:" & b["photo"].s
  of "tag_add": "tag_add:" & b["sheet"].s
  else: "tag_remove:" & b["tag"].s

# ---------------------------------------------------------------- conflicts, status (LocalNode.kt)

proc managerOwned(a: Api, entity, key: string, field = ""): bool =
  case entity
  of "equipment": a.n.run.eqBy.getOrDefault(key & "\0" & field, (false, "")).manager
  of "review": a.n.run.reviewBy.getOrDefault(key, (false, "")).manager
  else: false

proc plan(a: Api, kind: string, b: JNode): (seq[(string, JNode)], seq[JNode]) =
  ## (targets, conflicts) of a change against the live state.
  let r = a.n.run
  case kind
  of "equipment":
    let k = b["kks"].s
    let cur = r.equipment.getOrDefault(k)
    var cs: seq[JNode]
    for (f, v) in b["changes"].fields:
      let live = if cur != nil and cur.has(f): cur[f] else: defaultOf(f)
      let bs = if b["base"].has(f): b["base"][f] else: defaultOf(f)
      if not pyEq(live, v) and not pyEq(live, bs):
        cs.add O(("field", S(f)), ("base", bs), ("live", live), ("proposed", v), ("manager", B(a.managerOwned("equipment", k, f))))
    (@[("equipment", S(k))], cs)
  of "review":
    let k = b["tag_id"].s
    let live = r.reviews.getOrDefault(k)
    if pyEq(live, b["base"]) or pyEq(live, b["data"]): (@[("review", S(k))], @[])
    else: (@[("review", S(k))], @[O(("field", S("review")), ("base", b["base"]), ("live", if live == nil: newNull() else: live),
                                     ("proposed", b["data"]), ("manager", B(a.managerOwned("review", k))))])
  of "link": (@[("link", newArr(@[b["proc"], b["step"], b["kks"]]))], @[])
  of "photo", "photo_delete": (@[("photo", b["photo"])], @[])
  else: (@[("added_tag", b["tag"])], @[])

proc conflictsOut(cs: seq[JNode]): JNode =
  result = newArr()
  for c in cs:
    var o = newObj()
    for k in ["field", "base", "live", "proposed"]:
      if c.has(k): o[k] = c[k]
    result.elems.add o

proc ts(a: Api, eid: string): JNode =
  if eid in a.n.entries: I(a.n.entries[eid]["hlc"][0].i div 1000) else: newNull()

proc statusOf(a: Api, eid: string): (string, string, string) =
  ## (status, decision entry, note) of an entry written for a submission.
  if eid in a.n.ignored: return ("rejected", "", "not counted: " & a.n.ignored[eid])
  if eid in a.n.run.proposals:
    let d = a.n.run.decisions.getOrDefault(eid)
    return (a.n.run.proposals[eid], (if d == nil: "" else: d["by"].s), (if d == nil: "" else: d["note"].s))
  ("approved", "", "applied directly")

proc personOf(a: Api, dev: string): string =
  if dev in a.n.run.devices: a.n.run.devices[dev]["person"].s else: ""

proc notesTable(a: Api): Table[string, string] =
  for (k, v) in a.n.store.notes(): result[k] = v

proc kindBody(a: Api, r: JNode): (string, JNode) =
  if r["entry"].isNull:
    let h = parseStrict(r["held"].s)
    return (h["kind"].s, h["body"])
  let e = a.n.entries[r["entry"].s]
  (e["type"].s, e["body"])

type SubStatus = object
  status, note, decider: string
  decidedAt: JNode
  conflicts: seq[JNode]

proc subStatus(a: Api, r: JNode): SubStatus =
  let (kind, body) = a.kindBody(r)
  if r["entry"].isNull:
    let open = r["status"].isStr and r["status"].s in Open
    let c = if open: a.plan(kind, body)[1] else: @[]
    return SubStatus(status: (if open: (if c.len > 0: "conflict" else: "pending") else: r["status"].s),
                     note: (if r["note"].isStr: r["note"].s else: ""), decidedAt: r["decided_at"], conflicts: c)
  let eid = r["entry"].s
  var (status, dec, note) = a.statusOf(eid)
  var c: seq[JNode]
  if status == "pending":
    c = a.plan(kind, body)[1]
    if c.len > 0: status = "conflict"
  let decider = if dec.len > 0: a.personOf(a.n.entries[dec]["peer"].s) else: ""
  if note.len == 0 and dec.len > 0: note = a.notesTable.getOrDefault(dec)
  SubStatus(status: status, note: note, decider: decider, conflicts: c,
            decidedAt: (if dec.len > 0: a.ts(dec) elif status == "approved": a.ts(eid) else: newNull()))

proc names(a: Api, person: string): (string, string) =
  if person in a.n.run.persons: (a.n.run.persons[person]["username"].s, a.n.run.persons[person]["full_name"].s)
  else: ("", "")

proc displayName(a: Api, person: string): string =
  ## the full name, else the username ("" = unknown)
  let (u, f) = a.names(person)
  if f.len > 0: f else: u

proc tagIndex*(a: Api): Table[string, string] =
  ## full code (KKS + suffix) → the tag to open on the P&ID: tags.json with the reviews applied (a rejected reading
  ## shows nothing), then the marked tags ("u:<id>", as model.merge). The first tag per code wins. Cached per
  ## plant-data version and log state. Call it once per listing (it reads the plant-data manifest).
  inc a.tagIndexCalls
  let (okA, m) = a.n.active
  let sha = if okA and "tags.json" in m.files: m.files["tags.json"][0] else: ""
  let key = sha & "|" & $(if a.n.run != nil: a.n.run.history.len else: 0) & "|" & $a.n.entries.len
  if key == a.tagIdxKey: return a.tagIdx
  var idx: Table[string, string]
  if sha.len > 0:
    let data = a.n.store.blobGet(sha)
    var tags: JNode
    try: tags = parseStrict(data, 4096)
    except JsonError: tags = newArr()
    if tags.kind == jArr:
      for t in tags.elems:
        if t.kind != jObj or t.get("id") == nil or not t["id"].isStr: continue
        let id = t["id"].s
        var code = (if t.get("kks") != nil and t["kks"].isStr: t["kks"].s else: "") &
                   (if t.get("suffix") != nil and t["suffix"].isStr: t["suffix"].s else: "")
        let rv = if a.n.run != nil: a.n.run.reviews.getOrDefault(id) else: nil
        if rv != nil and rv.kind == jObj and rv.get("status") != nil and rv["status"].isStr:
          if rv["status"].s == "rejected": continue
          code = (if rv.get("kks") != nil and rv["kks"].isStr: rv["kks"].s else: "") &
                 (if rv.get("suffix") != nil and rv["suffix"].isStr: rv["suffix"].s else: "")
        if code.len > 0 and code notin idx: idx[code] = id
  if a.n.run != nil:
    for id, t in a.n.run.tags:
      if t["kks"].isStr:
        let code = t["kks"].s & (if t["suffix"].isStr: t["suffix"].s else: "")
        if code notin idx: idx[code] = "u:" & id
  a.tagIdx = idx
  a.tagIdxKey = key
  idx

proc codeOf(a: Api, kind: string, body: JNode): string =
  ## the equipment code a change is about ("" = none: a review, or a marked tag without a code)
  case kind
  of "equipment", "photo", "link": body["kks"].s
  of "tag_add": (if body["kks"].isStr: body["kks"].s & body["suffix"].s else: "")
  of "photo_delete":
    let ph = a.n.run.photos.getOrDefault(body["photo"].s)
    if ph != nil: ph["kks"].s else: ""
  else: ""

proc tagOfChange(a: Api, kind: string, body: JNode, code: string, idx: Table[string, string]): string =
  case kind
  of "review": body["tag_id"].s
  of "tag_add": "u:" & body["tag"].s
  of "tag_remove": "u:" & body["tag"].s
  else: (if code.len > 0: idx.getOrDefault(code) else: "")

proc groupKind*(kind: string, body: JNode): string =
  ## the kind proposals compete within: a photo is an equipment photo or a tag plate photo (caption "Tag plate…",
  ## PROTOCOL-v2 §9), never both
  if kind == "photo": photoKind(body["caption"].s) & "_photo" else: kind

proc fieldsOf(kind: string, body: JNode): seq[string] =
  ## the fields an equipment change sets; custom fields as "custom:<name>" for each name added, changed or removed
  ## against the change's base ("custom" when none can be named)
  if kind != "equipment": return
  for (f, v) in body["changes"].fields:
    if f != "custom":
      result.add f
      continue
    var old: Table[string, string]
    let b = body["base"].get("custom")
    if b != nil and b.kind == jArr:
      for x in b.elems: old[x["k"].s] = x["v"].s
    var named: seq[string]
    var seen: HashSet[string]
    for x in v.elems:
      let k = x["k"].s
      seen.incl k
      if (k notin old or old[k] != x["v"].s) and ("custom:" & k) notin named: named.add "custom:" & k
    for k, _ in old:
      if k notin seen and ("custom:" & k) notin named: named.add "custom:" & k
    if named.len == 0: result.add "custom" else: result.add named

proc adminValues(custom: JNode, key: string): seq[string] =
  ## every value of a custom field in a `custom` list, in order (a second entry of the same name counts too)
  if custom != nil and custom.kind == jArr:
    for x in custom.elems:
      if x.kind == jObj and x.get("k") != nil and x["k"].isStr and x["k"].s == key:
        result.add(if x.get("v") != nil and x["v"].isStr: x["v"].s else: "")

proc touchesAdminFields(a: Api, kind: string, body: JNode): bool =
  ## would applying this change now change the live description or valve type (fieldrules)? Compared with the live
  ## value, not the change's base: a stale copy of the custom list put back would change them too
  if kind != "equipment" or body.get("changes") == nil or body["changes"].get("custom") == nil: return false
  let cur = a.n.run.equipment.getOrDefault(body["kks"].s)
  let live = if cur != nil: cur.get("custom") else: nil
  for key in AdminFieldKeys:
    if adminValues(live, key) != adminValues(body["changes"]["custom"], key): return true

proc rebaseAdminFields(a: Api, kind: string, body: JNode) =
  ## a member's change that leaves the description and valve type as they were shown (the panels send the custom list
  ## whole) takes them as they are live now, in the change and in its base: a value an admin changed meanwhile, or the
  ## member's own earlier proposal shown in the panel, is then not put back, and the rest of the change is not refused
  ## for it. A change that does alter them (against what was shown) is left as it is, and refused.
  if kind != "equipment" or body.get("changes") == nil or body["changes"].kind != jObj: return
  let cs = body["changes"].get("custom")
  if cs == nil or cs.kind != jArr: return
  let base = if body.get("base") != nil and body["base"].kind == jObj: body["base"] else: nil
  let bcs = if base != nil: base.get("custom") else: nil
  if bcs == nil or bcs.kind != jArr: return      # (no base: nothing says what was shown)
  let cur = a.n.run.equipment.getOrDefault(body["kks"].s)
  let live = if cur != nil: cur.get("custom") else: nil
  proc isKey(x: JNode, key: string): bool = x.kind == jObj and x.get("k") != nil and x["k"].isStr and x["k"].s == key
  proc swapIn(list: JNode, key: string): JNode =
    ## `list` with its entries of `key` replaced by the live ones, where the first of them was (else at the end)
    result = newArr()
    var put = false
    var liveOnes: seq[JNode]
    if live != nil and live.kind == jArr:
      for x in live.elems:
        if x.isKey(key): liveOnes.add copy(x)
    for x in list.elems:
      if x.isKey(key):
        if not put: result.elems.add liveOnes; put = true
      else: result.elems.add x
    if not put: result.elems.add liveOnes
  for key in AdminFieldKeys:
    let sent = adminValues(body["changes"]["custom"], key)
    if sent != adminValues(base["custom"], key) or sent == adminValues(live, key): continue
    body["changes"]["custom"] = swapIn(body["changes"]["custom"], key)
    base["custom"] = swapIn(base["custom"], key)

proc adminFieldsRefused(a: Api, proposer, kind: string, body: JNode): bool =
  ## a member's proposal that an admin may no longer approve (the switch on, the proposer a member now)
  adminFieldsOn() and not staffRole(a.n.run.role(proposer)) and a.touchesAdminFields(kind, body)

proc subOut(a: Api, r: JNode, me: Actor, live: bool, idx: Table[string, string]): JNode =
  let (kind, body) = a.kindBody(r)
  let s = a.subStatus(r)
  let (user, full) = a.names(if r["person"].isStr: r["person"].s else: "")
  result = O(("id", r["id"]), ("client_id", r["client_id"]), ("kind", S(kind)), ("target", S(target(kind, body))),
             ("status", S(s.status)), ("created", r["created"]), ("decided_at", s.decidedAt), ("note", S(s.note)),
             ("payload", a.toPayload(kind, body)), ("by", S(if user.len > 0: user else: "?")),
             ("mine", B(r["person"].isStr and r["person"].s == me.person)))
  result["by_name"] = S(if full.len > 0: full else: result["by"].s)
  let code = a.codeOf(kind, body)
  result["code"] = S(code)
  result["tag"] = S(a.tagOfChange(kind, body, code, idx))
  result["group_kind"] = S(groupKind(kind, body))
  if kind == "photo": result["photo_kind"] = S(photoKind(body["caption"].s))
  if kind == "equipment":
    var fs = newArr()
    for f in fieldsOf(kind, body): fs.elems.add S(f)
    result["fields"] = fs
    # an open member's proposal that would change the description or valve type: Approvals says it can only be rejected
    if s.status in Open and r["person"].isStr and a.adminFieldsRefused(r["person"].s, kind, body):
      result["admin_only"] = S(AdminFieldsApproveWhy)
  var requestNote = ""
  if not r["entry"].isNull:
    let eid = r["entry"].s
    let author = a.personOf(a.n.entries[eid]["peer"].s)
    for c in a.n.run.comments.getOrDefault(eid):
      if c["person"].s == author:
        requestNote = c["text"].s
        break
  result["request_note"] = S(requestNote)
  if kind == "photo":
    let voters = if r["entry"].isNull: initHashSet[string]() else: a.n.run.votes.getOrDefault(r["entry"].s)
    result["votes"] = I(voters.len)
    result["voted"] = B(me.person in voters)
  if live and s.status in Open and me.isAdmin:
    result["conflicts"] = conflictsOut(s.conflicts)
    var lv = newArr()
    for (entity, key) in a.plan(kind, body)[0]:
      let k = if entity == "link": S(toText(key)) else: key
      lv.elems.add O(("entity", S(entity)), ("key", k), ("value", a.valueOut(entity, key, a.n.run.getEntity(entity, key))))
    result["live"] = lv

type SubFilter* = object
  ## /api/submissions filters (all optional): kinds (submission kinds or group kinds: equipment_photo, plate_photo),
  ## fields (an equipment change setting any of them: floor, notes, custom, custom:<name>), only my own
  kinds*, fields*: seq[string]
  mine*: bool

const Statuses = ["open", "decided", "all", "pending", "conflict", "approved", "rejected", "withdrawn"]

proc listSubs(a: Api, me: Actor, filter: string, limit: int, f = SubFilter()): seq[JNode] =
  var idx: Table[string, string]
  var haveIdx = false
  for r in a.n.store.subs():
    let st = a.subStatus(r).status
    if filter == "open" and st notin Open: continue
    if filter == "decided" and st in Open: continue
    if filter notin ["open", "decided", "all"] and st != filter: continue
    if not me.isAdmin and not (r["person"].isStr and r["person"].s == me.person) and not (r["kind"].s == "photo" and st in Open):
      continue
    if f.mine and not (r["person"].isStr and r["person"].s == me.person): continue
    if f.kinds.len > 0 or f.fields.len > 0:
      let (kind, body) = a.kindBody(r)
      if f.kinds.len > 0 and kind notin f.kinds and groupKind(kind, body) notin f.kinds: continue
      if f.fields.len > 0:
        var hit = false
        for x in fieldsOf(kind, body):
          if x in f.fields or (x.startsWith("custom") and "custom" in f.fields): hit = true
        if not hit: continue
    if not haveIdx:
      idx = a.tagIndex
      haveIdx = true
    result.add a.subOut(r, me, live = true, idx)
    if result.len >= limit: break

const GroupLabels = [("equipment_photo", "Equipment photo"), ("plate_photo", "Tag plate photo"),
                     ("equipment", "Location and notes"), ("link", "Procedure link"), ("review", "Tag reading"),
                     ("tag_add", "Marked tag"), ("tag_remove", "Remove a marked tag"), ("photo_delete", "Remove a photo")]

proc groupSubs*(subs: seq[JNode]): JNode =
  ## open proposals per code (or per tag when there is no code), then per kind. Proposals of one kind for one code
  ## compete ("several": the clients show Pick and votes only then); an equipment photo and a tag plate photo don't.
  var order: seq[string]
  var groups: Table[string, (string, string, OrderedTable[string, seq[JNode]])]
  for x in subs:
    let code = x["code"].s
    let key = if code.len > 0: "code:" & code else: "tag:" & x["tag"].s
    if key notin groups:
      order.add key
      groups[key] = (code, x["tag"].s, initOrderedTable[string, seq[JNode]]())
    groups[key][2].mgetOrPut(x["group_kind"].s, @[]).add x
  result = newArr()
  for key in order:
    let (code, tag, kinds) = groups[key]
    var ks = newArr()
    var several = false
    for (gk, label) in GroupLabels:
      if gk in kinds:
        let items = kinds[gk]
        several = several or items.len > 1
        ks.elems.add O(("kind", S(gk)), ("label", S(label)), ("several", B(items.len > 1)),
                       ("pick", B(items.len > 1 and gk.endsWith("_photo"))), ("items", newArr(items)))
    result.elems.add O(("code", S(code)), ("tag", S(tag)), ("several", B(several)), ("kinds", ks))

proc subRow(a: Api, id: int64): JNode =
  for r in a.n.store.subs():
    if r["id"].i == id: return r

proc sentBy(a: Api, r: JNode, me: Actor): bool =
  ## this person's own submission. A `client_id` names a send among its sender's only (#136). It is shown with an open
  ## photo, and several people submit through one node on the server (everyone signed in to the web app): another
  ## member sending under it must not turn the owner's send, or one code of their set, into a repeat that is never
  ## written. The person, not the device: on the server every web user's device is the server's.
  r["person"].isStr and r["person"].s == me.person

# The server's submit-file (`fromFile`) writes as whoever is the manager now, so "this person's earlier send" is the
# wrong question for its re-run: the manager may have changed since. What it asks is "did an earlier run of the file
# write this row" (#151). Its rows therefore keep their client_id under a prefix no request can send ("." is refused
# in a client's client_id, by `submitPrep` and `submitMany`, the only places a request's id comes in; rows made for
# entries that arrive by sync have none): "file.<id>", and "floor.file.<id>" for the floor proposal that rides on a
# photo. Such a row is the file's whoever the person on it is, and whatever that person is now.
const
  FilePrefix = "file."
  FileMark = "file_ids_after"     # store meta: the newest submission id from before the prefix (see `fileIdsAfter`)

proc fileIdsAfter*(a: Api): int64 =
  ## The id of the newest submission this store held when submit-file's rows got their prefix: only rows up to it can
  ## be an earlier run's rows with a bare id (the legacy path in `fileSent`). Kept once, the first time it is asked
  ## for; the server asks when it starts, so that every row written by the new program is after it.
  let v = a.n.store.getMeta(FileMark)
  if v.len > 0:
    try: return parseBiggestInt(v)
    except ValueError: return 0     # unreadable: no row counts as an old one
  for r in a.n.store.subs(): result = max(result, r["id"].i)
  a.n.store.setMeta(FileMark, $result)

type FileItem = tuple[target, change: string, anyTag: bool]
  ## what an item is about (`target`) and what it does to it; `anyTag`: a marked tag sent without an id of its own

proc changeOf(kind: string, b: JNode, anyTag = false): string =
  ## what a change does, for telling a file's item from another change to the same thing: canonical text, so the
  ## order of the keys in a file says nothing. Left out is what differs between two sends of one item: a photo's
  ## image and id (the item's image is not kept before it is known to be new; so a photo is its caption here, and a
  ## floor sent with it is not looked at), a marked tag's id when the item has none (`anyTag`: one is made up each
  ## time it is read), and the values an
  ## equipment change or a review was based on (an approval after a clash writes the ones of then).
  try:
    case kind
    of "equipment": canonical(b["changes"])
    of "photo": canonical(b["caption"])
    of "review": canonical(b["data"])
    of "tag_add":
      var x = newObj()
      for (k, v) in b.fields:
        if k != "tag" or not anyTag: x[k] = v
      canonical(x)
    else: canonical(b)
  except CanonicalError: toText(b)

proc ownAuthority(a: Api, r: JNode): bool =
  ## written by an admin or the manager as one: applied directly, or held because it clashed. Never a member's
  ## proposal that waited for a decision, whatever the member has become since.
  r["entry"].isNull or (r["entry"].s notin a.n.run.proposals and r["entry"].s notin a.n.ignored)

proc fileSent(a: Api, r: JNode, me: Actor, cid, bare, kind: string, item: proc (): FileItem): bool =
  ## is `r` what an earlier run of the file wrote for the item now sent as `cid` (`bare`: the id without the prefix)?
  let c = r["client_id"].s
  if c == cid: return true
  # LEGACY PATH. Rows written by submit-file before the prefix carry the bare id, as a request's rows do, and nothing
  # on them says which they are. For those the rule stays the one it was (#142): an earlier send by this manager, or
  # by anyone who is an admin or the manager now (the manager the file was first run as is one, unless demoted since:
  # then such a file's items are written again). Narrowed by everything an earlier run's row must also be, so that a
  # request's row is taken for one as rarely as can be:
  # - older than the prefix (`fileIdsAfter`): no row written since can suppress a file's item, whoever sends it;
  # - written with an admin's own authority: a member's proposal isn't, also after the member was promoted;
  # - the same kind of change to the same thing as the item (what it sets is not compared here: a row an earlier
  #   program wrote need not spell it as this one does; `earlier` reports a difference instead).
  # What is left: an admin or manager (then, and still one now) who sent the same kind of change for the same code
  # under the file's bare id before the prefix existed.
  if c != bare or r["id"].i > a.fileIdsAfter or not r["person"].isStr or not a.ownAuthority(r): return false
  if r["person"].s != me.person and a.n.run.role(r["person"].s) notin ["admin", "manager"]: return false
  let (k, b) = a.kindBody(r)
  k == kind and target(k, b) == item().target

proc earlier(a: Api, me: Actor, cid: JNode, fileBare, kind: string, item: proc (): FileItem): JNode =
  ## the answer for a client_id sent before (nil when it wasn't): the earlier submission, as a `duplicate`. A request's
  ## is its sender's own (`sentBy`). submit-file's (`fileBare`: its id without the prefix, "" for a request) is an
  ## earlier run's (`fileSent`); that answer also says what the earlier row is ("kind", "target"), whether it is about
  ## what the item is about ("same_target") and whether it is the item's change ("same"), for submit-file to report
  ## a row that is something else.
  if not cid.isStr: return nil
  for old in a.n.store.subs():
    if not old["client_id"].isStr: continue
    let hit = if fileBare.len > 0: a.fileSent(old, me, cid.s, fileBare, kind, item)
              else: old["client_id"].s == cid.s and a.sentBy(old, me)
    if not hit: continue
    let s = a.subStatus(old)
    result = O(("id", old["id"]), ("status", S(s.status)), ("note", S(s.note)), ("duplicate", B(true)))
    if fileBare.len > 0:
      let (k, b) = a.kindBody(old)
      result["kind"] = S(k)
      result["target"] = S(target(k, b))
      let it = item()
      result["same_target"] = B(k == kind and target(k, b) == it.target)
      result["same"] = B(k == kind and target(k, b) == it.target and changeOf(k, b, it.anyTag) == it.change)
    return

proc newSubRow(me: Actor, kind: string, clientId: JNode, now: int64): JNode =
  O(("id", newNull()), ("client_id", clientId), ("entry", newNull()), ("person", S(me.person)), ("kind", S(kind)),
    ("created", I(now div 1000)), ("held", newNull()), ("status", newNull()), ("note", newNull()), ("decided_at", newNull()))

proc submitBody*(a: Api, me: Actor, kind: string, body, cid: JNode, requestNote: string, now: int64,
                 dupChecked = false, fileBare = ""): JNode =
  ## a change already in its §9 body form: the web/API submissions above and the server's submit-file (a client_id
  ## this person has sent before returns that submission, so each is written once). `dupChecked`: the caller has
  ## looked for this client_id already (submitMany: one pass over the submissions for the whole set, not one per code).
  ## `fileBare`: submit-file's item, `cid` being its id with the prefix and this the one without (see `fileSent`)
  if cid.isStr and not dupChecked:
    proc item(): FileItem =
      try: result = (target(kind, body), changeOf(kind, body), false)
      except KeyError: bad("invalid change")
    let dup = a.earlier(me, cid, fileBare, kind, item)
    if dup != nil: return dup
  try: checkData(kind, body)
  except Ignore, KeyError: bad("invalid change")
  if not mayEditAdminFields(me.role):
    a.rebaseAdminFields(kind, body)
    if a.touchesAdminFields(kind, body): fail(403, AdminFieldsWhy)
    try: checkData(kind, body)      # (the live values taken in are checked like the rest)
    except Ignore, KeyError: bad("invalid change")
  let conflicts = a.plan(kind, body)[1]
  var row = newSubRow(me, kind, cid, now)
  if me.isAdmin and conflicts.len > 0:
    row["held"] = S(toText(O(("kind", S(kind)), ("body", body))))
    row["status"] = S("conflict")
    row["note"] = S(toText(conflictsOut(conflicts)))
    let sid = a.n.store.putSub(row)
    return O(("id", I(sid)), ("status", S("conflict")), ("conflicts", conflictsOut(conflicts)))
  # the entry, its comment and the row with the client_id: one transaction (a crash between them would leave an entry
  # the resend doesn't find, and the change would be written twice)
  var sid: int64
  a.n.atomic(proc () =
    let eid = a.write(me, kind, body, now)
    if requestNote.len > 0: discard a.write(me, "comment", O(("entry", S(eid)), ("text", S(requestNote))), now)
    row["entry"] = S(eid)
    sid = a.n.store.putSub(row))
  if me.isAdmin: O(("id", I(sid)), ("status", S("approved")))
  elif conflicts.len > 0: O(("id", I(sid)), ("status", S("conflict")), ("conflicts", conflictsOut(conflicts)))
  else: O(("id", I(sid)), ("status", S("pending")))

proc openFloorsOf(a: Api, me: Actor, only: HashSet[string]): Table[string, seq[string]] =
  ## the floors this person has proposed that are still open, per code (the codes in `only`): one pass over the
  ## submissions, however many codes
  for r in a.n.store.subs():
    if not (r["person"].isStr and r["person"].s == me.person) or r["kind"].s != "equipment": continue
    let (_, body) = a.kindBody(r)
    let fl = body["changes"].get("floor")
    if body["kks"].s in only and fl != nil and fl.isStr and fl.s.strip.len > 0 and a.subStatus(r).status in Open:
      result.mgetOrPut(body["kks"].s, @[]).add fl.s

proc openFloors(a: Api, me: Actor, kks: string): seq[string] =
  ## the floors this person has proposed for `kks` that are still open
  a.openFloorsOf(me, [kks].toHashSet).getOrDefault(kks)

proc floorBody(kks, floor: string): JNode =
  ## the equipment change a floor sent with a photo is written as: it fills an empty floor, nothing else
  O(("kks", S(kks)), ("changes", O(("floor", S(floor)))), ("base", O(("floor", S("")))))

proc payloadItem(a: Api, kind: string, payload: JNode): FileItem =
  ## what a payload is about and does, as `target` and `changeOf` say it of a body. A photo's is read without keeping
  ## its image.
  if kind notin Kinds or payload == nil or payload.kind != jObj: bad("bad submission kind or payload")
  if kind == "photo":
    return ("photo:" & kksOf(payload.get("kks")), changeOf(kind, O(("caption", S(textOf(payload.get("caption"), 500))))), false)
  let b = toBody(kind, a.normalize(kind, payload))
  let anyTag = kind == "tag_add" and not (payload.get("id") != nil and payload["id"].kind == jStr)    # as tagPayload
  (target(kind, b), changeOf(kind, b, anyTag), anyTag)

proc submitPrep(a: Api, me: Actor, clientId, noteIn: JNode): (JNode, string) =
  ## (client id, request note), both checked
  if noteIn != nil and not noteIn.isNull and (noteIn.kind != jStr or noteIn.s.runeLen > 500): bad("note: up to 500 characters")
  let requestNote = if noteIn != nil and noteIn.isStr: noteIn.s.strip else: ""
  let cid = if clientId == nil: newNull() else: clientId
  # no "." in a client's id: "floor.<id>" and submit-file's "file.<id>" are ids no client can send
  if not cid.isNull and not (cid.kind == jStr and cid.s.len in 8..64 and
                             cid.s.allCharsInSet({'A'..'Z', 'a'..'z', '0'..'9', '_', '-'})): bad("bad client_id")
  (cid, requestNote)

proc submit*(a: Api, me: Actor, kind: string, payload, clientId, noteIn: JNode, now: int64, fromFile = false): JNode =
  ## `fromFile`: the server's submit-file, never a request. Its rows keep their client_id as "file.<id>", and a second
  ## run finds them whoever was the manager then (`fileSent`).
  let (sent, requestNote) = a.submitPrep(me, clientId, noteIn)
  let file = fromFile and sent.isStr
  let cid = if file: S(FilePrefix & sent.s) else: sent
  let dup = a.earlier(me, cid, (if file: sent.s else: ""), kind, proc (): FileItem = a.payloadItem(kind, payload))
  if dup != nil: return dup
  var floorRes: JNode = nil
  var k, fl = ""
  if kind == "photo" and payload != nil and payload.kind == jObj:
    # "floor" may come with a photo (the clients ask for it first when the code has none: the user's rule, kept in
    # their photo flow; the core never refuses a photo for it, so a queued or older client's photo isn't lost)
    k = kksOf(payload.get("kks"))
    fl = textOf(payload.get("floor"), 8)
    if not floorOk(fl): bad(FloorRule)
  let p = a.normalize(kind, payload)     # the image is checked before a floor sent with it is written
  if kind == "photo" and fl.len > 0:
    let cur = a.n.run.equipment.getOrDefault(k)
    let live = if cur != nil and cur.get("floor") != nil and cur["floor"].isStr: cur["floor"].s else: ""
    # written only when the code has no floor and this person has no floor proposal for it still open (the same one,
    # or a different one they chose later: a queued photo's floor must not compete with it); a different floor than
    # the one set is a normal edit, never a side effect of a photo
    let mine = a.openFloors(me, k)
    if live.len == 0 and mine.len == 0:
      # "." is refused in a client's client_id, so this one never matches a photo's. A file photo's is
      # "floor.file.<id>" (before the prefix: "floor.<id>")
      let fcid = if cid.isStr: S("floor." & cid.s) else: newNull()
      floorRes = a.submitBody(me, "equipment", floorBody(k, fl), fcid, "", now,
                              fileBare = (if file: "floor." & sent.s else: ""))
    else:
      floorRes = O(("status", S("unchanged")), ("floor", S(if live.len > 0: live else: mine[^1])))
  result = a.submitBody(me, kind, toBody(kind, p), cid, requestNote, now, fileBare = (if file: sent.s else: ""))
  if floorRes != nil: result["floor"] = floorRes

proc submitMany*(a: Api, me: Actor, kind: string, codes, payload, clientId, noteIn: JNode, now: int64): JNode =
  ## One photo, or one change to the equipment fields (a note, a place), for several codes at once: an ordinary
  ## submission per code, so every device reads them as before (PROTOCOL-v2 §9 has one kks per entry). A photo's image
  ## is kept once and every entry points to it. `client_id` is a prefix: code i is sent as "<prefix>-<i>", so a retry
  ## doesn't duplicate anything (only this person's earlier sends count: a client_id is its sender's).
  ##
  ## A photo's payload may carry `floor`, as a single photo's does (`submit`), and the same rule holds for each code by
  ## itself: it is written as that code's floor proposal, before its photo, only when the code has no floor and this
  ## person has no floor proposal for it still open; the other codes keep theirs. No photo is refused for a floor. Each
  ## code's result says what happened to it in `floor`, as `submit`'s does ({"id", "status"} of the proposal, or
  ## {"status": "unchanged", "floor": the one it keeps}); a result that is a `duplicate` has none. The proposal's
  ## client_id is "floor.<prefix>-<i>".
  ##
  ## Everything is checked before anything is written (a code that fails — e.g. a note over the field's length once
  ## appended — leaves no half-sent set behind for a retry to duplicate). Equipment payload: `changes`, and/or `append`
  ## (text added under each code's own current value), and `bases` {code: {field: value}}: the values the person was
  ## shown, so a value changed meanwhile is a clash as in a single edit; a code without one gets its current values.
  if kind notin ["photo", "equipment"]: bad("only photos and equipment fields go to several codes at once")
  if codes == nil or codes.kind != jArr or codes.elems.len notin 1..200: bad("kks: a list of 1 to 200 codes")
  var list: seq[string]
  for c in codes.elems:
    let k = kksOf(c)
    if k notin list: list.add k
  if payload == nil or payload.kind != jObj: bad("bad payload")
  let prefix = if clientId == nil or clientId.isNull: "" else: (if clientId.isStr: clientId.s else: "\0")
  if prefix.len > 0 and not (prefix.len in 8..56 and prefix.allCharsInSet({'A'..'Z', 'a'..'z', '0'..'9', '_', '-'})):
    bad("bad client_id")
  let (_, requestNote) = a.submitPrep(me, newNull(), noteIn)      # the note first: nothing is kept for a refused one
  proc cidOf(i: int): JNode = (if prefix.len == 0: newNull() else: S(prefix & "-" & $i))
  var fl = ""
  if kind == "photo":
    fl = textOf(payload.get("floor"), 8)
    if not floorOk(fl): bad(FloorRule)
  # this person's earlier sends of this set (a retry): one pass over the submissions, not one per code
  var dups = initTable[string, JNode]()
  if prefix.len > 0:
    for old in a.n.store.subs():
      if old["client_id"].isStr and a.sentBy(old, me) and (old["client_id"].s.startsWith(prefix & "-") or
                                                        old["client_id"].s.startsWith("floor." & prefix & "-")):
        let st = a.subStatus(old)
        dups[old["client_id"].s] = O(("id", old["id"]), ("status", S(st.status)), ("note", S(st.note)), ("duplicate", B(true)))
  # 1. every body, checked
  var bodies: seq[JNode]
  if kind == "photo":
    var first = copy(payload)
    first["kks"] = S(list[0])
    let p = a.normalize("photo", first)        # the image is checked, converted and kept once
    for i, k in list:
      var pi = copy(p)
      pi["kks"] = S(k)
      if i > 0: pi["photo_id"] = S(a.newHexId)
      bodies.add toBody("photo", pi)
  else:
    let app = payload.get("append")
    if app != nil and app.kind != jObj: bad("bad append")
    let bases = payload.get("bases")
    if bases != nil and bases.kind != jObj: bad("bad bases")
    for k in list:
      let cur = a.n.run.equipment.getOrDefault(k)
      var changes = if payload.get("changes") != nil and payload["changes"].kind == jObj: copy(payload["changes"]) else: newObj()
      if app != nil:
        for (f, v) in app.fields:
          if not v.isStr: bad("bad append")
          if changes.has(f): bad("append: " & f & " is also in changes")
          let old = if cur != nil and cur.has(f) and cur[f].isStr: cur[f].s else: ""
          changes[f] = S(if old.strip.len > 0: old & "\n" & v.s else: v.s)
      let shown = if bases != nil: bases.get(k) else: nil
      if shown != nil and shown.kind != jObj: bad("bad bases")
      var bs = newObj()
      for (f, _) in changes.fields:
        bs[f] = (if shown != nil and shown.has(f): shown[f] elif cur != nil and cur.has(f): cur[f] else: defaultOf(f))
      let p = a.normalize("equipment", O(("kks", S(k)), ("changes", changes), ("base", bs)))   # lengths, fields
      bodies.add toBody("equipment", p)
      if not mayEditAdminFields(me.role):
        a.rebaseAdminFields("equipment", bodies[^1])
        if a.touchesAdminFields("equipment", bodies[^1]): fail(403, AdminFieldsWhy)
        try: checkData("equipment", bodies[^1])
        except Ignore, KeyError: bad("invalid change")
  # a floor sent with the photo: what it means for each code, from the state before anything is written (the codes
  # are distinct, so one code's floor doesn't change another's answer)
  var floorFor = newSeq[JNode](list.len)       # nil: write the proposal; else the "unchanged" answer
  if fl.len > 0:
    let mine = a.openFloorsOf(me, list.toHashSet)
    for i, k in list:
      let cur = a.n.run.equipment.getOrDefault(k)
      let live = if cur != nil and cur.get("floor") != nil and cur["floor"].isStr: cur["floor"].s else: ""
      if live.len > 0: floorFor[i] = O(("status", S("unchanged")), ("floor", S(live)))
      elif k in mine: floorFor[i] = O(("status", S("unchanged")), ("floor", S(mine[k][^1])))
      else:
        try: checkData("equipment", floorBody(k, fl))
        except Ignore, KeyError: bad("invalid change")
  # 2. written, all or (on a retry) the ones not sent before
  var results = newArr()
  for i, k in list:
    let cid = cidOf(i)
    if cid.isStr and cid.s in dups:
      results.elems.add dups[cid.s]
      continue
    var floorRes = floorFor[i]
    if fl.len > 0 and floorRes == nil:
      # before its photo, as in `submit`. "." is refused in a client's client_id, so this one never matches a photo's
      let fcid = if cid.isStr: "floor." & cid.s else: ""
      floorRes = if fcid in dups: dups[fcid]
                 else: a.submitBody(me, "equipment", floorBody(k, fl), (if fcid.len > 0: S(fcid) else: newNull()), "",
                                    now, dupChecked = true)
    var res = a.submitBody(me, kind, bodies[i], cid, requestNote, now, dupChecked = true)
    if floorRes != nil: res["floor"] = floorRes
    results.elems.add res
  O(("results", results))

proc rebase(a: Api, kind: string, b: JNode): JNode =
  case kind
  of "equipment":
    result = copy(b)
    let cur = a.n.run.equipment.getOrDefault(b["kks"].s)
    var bs = newObj()
    for (f, _) in b["changes"].fields: bs[f] = (if cur != nil and cur.has(f): cur[f] else: defaultOf(f))
    result["base"] = bs
  of "review":
    result = copy(b)
    let cur = a.n.run.reviews.getOrDefault(b["tag_id"].s)
    result["base"] = (if cur == nil: newNull() else: cur)
  else: result = b

proc rejectSub(a: Api, me: Actor, r: JNode, note: string, now: int64) =
  if not r["entry"].isNull: discard a.write(me, "reject", O(("entry", r["entry"]), ("note", S(note))), now)
  else:
    var x = copy(r)
    x["status"] = S("rejected")
    x["note"] = S(note)
    x["decided_at"] = I(now div 1000)
    discard a.n.store.putSub(x)

proc act*(a: Api, me: Actor, sid: int64, action: string, d: JNode, now: int64): JNode =
  let r = a.subRow(sid)
  if r == nil: fail(404, "no such submission")
  var (kind, body) = a.kindBody(r)
  let status = a.subStatus(r).status
  let open = status in Open
  let eid = if r["entry"].isNull: "" else: r["entry"].s
  case action
  of "vote":
    if kind != "photo" or not open or eid.len == 0: bad("only open photo proposals take votes")
    discard a.write(me, "vote", O(("entry", S(eid)), ("on", B(me.person notin a.n.run.votes.getOrDefault(eid)))), now)
    return O(("ok", B(true)))
  of "withdraw":
    if not (r["person"].isStr and r["person"].s == me.person) or not open: fail(403, "can only withdraw your own open submission")
    if eid.len > 0: discard a.write(me, "withdraw", O(("entry", S(eid))), now)
    else:
      var x = copy(r)
      x["status"] = S("withdrawn")
      x["decided_at"] = I(now div 1000)
      discard a.n.store.putSub(x)
    return O(("ok", B(true)))
  else: discard
  need(me, "admin")
  if not open: fail(409, "already " & status)
  if action == "reject":
    let note = if d.get("note") != nil and d["note"].isStr: d["note"].s else: ""
    a.rejectSub(me, r, (if note.runeLen > 500: $note.toRunes[0 ..< 500] else: note), now)
    return O(("ok", B(true)))
  var edit: JNode = newNull()
  if kind == "tag_add" and d.get("edit") != nil and d["edit"].kind == jObj:   # the admin corrects the code while approving
    var p = a.toPayload(kind, body)
    p["kks"] = (if d["edit"].get("kks") != nil: d["edit"]["kks"] else: newNull())
    p["isa"] = (if d["edit"].get("isa") != nil: d["edit"]["isa"] else: newNull())
    let fixed = a.tagPayload(p, body["tag"].s)
    edit = O(("kks", fixed["kks"]), ("suffix", fixed["suffix"]), ("isa", fixed["isa"]))
    body = copy(body)
    for (k, v) in edit.fields: body[k] = v
  if r["person"].isStr and a.adminFieldsRefused(r["person"].s, kind, body): fail(403, AdminFieldsApproveWhy)
  let conflicts = a.plan(kind, body)[1]
  if me.role != "manager":
    for c in conflicts:
      if c["manager"].b: fail(403, "The value there was set or approved by the manager; only the manager can overwrite it.")
  if conflicts.len > 0 and not truthy(d.get("force")):
    fail(409, "conflict", O(("conflicts", conflictsOut(conflicts))))
  var note = if conflicts.len > 0: "forced over conflicting change" else: ""
  if eid.len == 0 and not (r["person"].isStr and r["person"].s == me.person):
    let (u, _) = a.names(r["person"].s)
    note = (if note.len > 0: note & "; " else: "") & "proposed by " & (if u.len > 0: u else: "?")
  # one transaction: a held change's entry and its row (which then points to it, so a second approve finds it decided),
  # the History note, and a pick's rejections of the other photos
  var rejected = 0
  a.n.atomic(proc () =
    var written: string
    if eid.len > 0:
      written = a.write(me, "approve", O(("entry", S(eid)), ("edit", edit)), now)
    else:
      written = a.write(me, kind, a.rebase(kind, body), now)
      var x = copy(r)
      x["entry"] = S(written)
      x["held"] = newNull()
      x["status"] = newNull()
      discard a.n.store.putSub(x)
    if note.len > 0: a.n.store.putNote(written, note)
    if action == "pick" and kind == "photo":
      # choose this photo, discard the other open ones of the same kind for the same code: an equipment photo never
      # competes with a tag plate photo (caption "Tag plate…", PROTOCOL-v2 §9). In the same transaction: a pick
      # that stopped half-way couldn't be repeated (the photo is approved already), and the others would stay open.
      # (The statuses read here are the ones before this pick: its own entries are not replayed yet.)
      let mine = photoKind(body["caption"].s)
      for o in a.n.store.subs():
        if o["id"].i == sid or o["kind"].s != "photo": continue
        let ob = a.kindBody(o)[1]
        if ob["kks"].s == body["kks"].s and photoKind(ob["caption"].s) == mine and a.subStatus(o).status in Open:
          a.rejectSub(me, o, PickNote & " (#" & $sid & ")", now)
          inc rejected)
  O(("ok", B(true)), ("rejected", I(rejected)))

# ---------------------------------------------------------------- History, revert, restore

type Item = object
  hid: string
  ts: int64
  person, entity: string
  key, before, after: JNode
  sub: JNode
  note: string

proc history*(a: Api): seq[(int64, Item)] =
  let notes = a.notesTable
  var subs: Table[string, int64]
  for r in a.n.store.subs():
    if not r["entry"].isNull: subs[r["entry"].s] = r["id"].i
  var per: Table[string, int]
  var items: seq[(int64, int, Item)]
  for i, h in a.n.run.history:
    let at = h["at"].s
    let k = per.getOrDefault(at, -1) + 1
    per[at] = k
    let e = a.n.entries[at]
    let src = h["source"].s
    items.add((e["hlc"][0].i div 1000, i, Item(hid: at[0 ..< 24] & "-" & $k, ts: e["hlc"][0].i div 1000,
               person: a.personOf(e["peer"].s), entity: h["entity"].s, key: h["key"], before: h["before"],
               after: h["after"], sub: (if src in subs: I(subs[src]) else: newNull()),
               note: (if at in notes: notes[at] else: notes.getOrDefault(src)))))
  items.sort(proc (x, y: (int64, int, Item)): int =
    result = cmp(x[0], y[0])
    if result == 0: result = cmp(x[1], y[1]))
  for n, t in items: result.add((int64(n + 1), t[2]))

proc textOrNull(v: JNode): JNode = (if v.isNull: newNull() else: newStr(toText(v)))

proc histStr(v: JNode): string = (if v.isNull: "" elif v.isStr: v.s else: toText(v))

proc histValFull(v: JNode): string =
  case v.kind
  of jStr: v.s
  of jArr:
    var parts: seq[string]
    for c in v.elems: parts.add histStr(c.get("k")) & ": " & histStr(c.get("v"))
    if parts.len == 0: "(none)" else: parts.join("; ")
  else: toText(v)

const Fsi = "\u2068"   # first-strong isolate: a value written in Arabic keeps its own direction, and the line
const Pdi = "\u2069"   # around it (the code, the field) keeps its order on every client

proc histCut(t: string): string =
  ## one line, cut at the last space before 160 characters (never inside a word: a KKS code is never cut short)
  result = t.multiReplace(("\r\n", " "), ("\n", " "), ("\r", " "))
  if result.runeLen > 160:
    let head = result.runeSubStr(0, 160)
    let sp = head.rfind(' ')
    if sp > 0: result = head[0 ..< sp] & " …"

proc histVal(v: JNode): string =
  ## One value of a History line, as admin.html's `val` shows it, in one line and cut (the row's before and after
  ## carry the whole value), isolated for direction.
  if v.isNull or (v.kind in {jStr, jArr} and v.len == 0): return "(empty)"
  Fsi & histCut(histValFull(v)) & Pdi

proc historySummary*(entity: string, key, before, after: JNode, note: string): string =
  ## What a change did, in the words admin.html's History uses, for the apps' History lists (the same line on every
  ## client; before and after are valueOut's values, key as historyOut sends it).
  let a = after
  let b = before
  case entity
  of "user": histCut(note)
  of "sheet": histStr(key) & (if note.len > 0: " " & Fsi & histCut(note) & Pdi else: "")
  of "link":
    var k = key
    if key.isStr:
      try: k = parseStrict(key.s) except CatchableError: k = newNull()
    if k != nil and k.kind == jArr and k.elems.len == 3:
      (if a.isNull: "unlinked " else: "linked ") & histStr(k[2]) & " · proc " & histStr(k[0]) & " step " & histStr(k[1])
    else: (if a.isNull: "unlinked " else: "linked ") & histStr(key)
  of "added_tag":
    let t = if a.isNull: b else: a
    let code = if t.isNull: "" else: (let c = histStr(t.get("kks")); (if c.len > 0: c else: "(no code)") & histStr(t.get("suffix")))
    (if a.isNull: "marked tag removed " else: "tag marked ") &
      (if t.isNull: "" else: (let i = histStr(t.get("isa")); (if i.len > 0: i & " " else: "")) & code & " on " & histStr(t.get("sheet")))
  of "photo":
    if not a.isNull: "photo added " & histStr(a.get("kks"))
    else: "photo removed " & (if b.isNull: "" else: histStr(b.get("kks")))
  of "equipment":
    var keys: seq[string]
    for o in [a, b]:
      if o != nil and o.kind == jObj:
        for (k, _) in o.fields:
          if k notin keys: keys.add k
    var parts: seq[string]
    for k in keys:
      let av = if a != nil and a.kind == jObj: a.get(k) else: nil
      let bv = if b != nil and b.kind == jObj: b.get(k) else: nil
      let empty = proc (v: JNode): bool = v.isNull or (v.kind in {jStr, jArr} and v.len == 0)
      if (empty(av) and empty(bv)) or (not empty(av) and not empty(bv) and histValFull(av) == histValFull(bv)):
        continue   # absent and empty read the same; compared whole, so a change past the cut still shows
      parts.add k & " " & histVal(bv) & " → " & histVal(av)
    histStr(key) & ": " & (if parts.len > 0: parts.join(" · ") else: "updated")
  else: entity & " " & histStr(key) & ": " & histVal(b) & " → " & histVal(a)

proc historyOut(a: Api, rows: seq[(int64, Item)], meDevicePerson: string): JNode =
  result = newArr()
  for (rev, it) in rows:
    let who = a.n.run.persons.getOrDefault(it.person)
    # once per side: a photo's valueOut reads its blob for the file name
    let (wasV, nowV) = (a.valueOut(it.entity, it.key, it.before), a.valueOut(it.entity, it.key, it.after))
    result.elems.add O(("rev", I(rev)), ("hid", S(it.hid)), ("ts", I(it.ts)),
      ("actor", if it.person == meDevicePerson: I(1) else: newNull()),
      ("username", if who == nil: newNull() else: who["username"]), ("full_name", if who == nil: newNull() else: who["full_name"]),
      ("entity", S(it.entity)), ("key", if it.entity == "link": S(toText(it.key)) else: it.key),
      ("before", textOrNull(wasV)), ("after", textOrNull(nowV)),
      ("submission_id", it.sub), ("note", S(it.note)),
      ("summary", S(historySummary(it.entity, (if it.entity == "link": S(toText(it.key)) else: it.key),
        wasV, nowV, it.note))))

proc findRow(rows: seq[(int64, Item)], ref0: JNode): int =
  for i, (rev, it) in rows:
    if (ref0.kind == jStr and it.hid == ref0.s) or (ref0.kind == jInt and rev == ref0.i): return i
  bad("no such revision")

proc restoreBody(a: Api, entity: string, key, value: JNode): (bool, string, JNode) =
  ## (type, body) that sets entity `key` to `value` (replay form; null = absent), or false if it already is.
  let cur = a.n.run.getEntity(entity, key)
  if pyEq(cur, value): return
  case entity
  of "equipment":
    let c = if cur == nil: newObj() else: cur
    let v = if value == nil or value.isNull: newObj() else: value
    var ks: seq[string]
    for (k, _) in c.fields: ks.add k
    for (k, _) in v.fields:
      if k notin ks: ks.add k
    ks.sort(system.cmp)
    var changes, base = newObj()
    for f in ks:
      let nv = if v.has(f): v[f] else: defaultOf(f)
      let cv = if c.has(f): c[f] else: defaultOf(f)
      if not pyEq(nv, cv):
        changes[f] = nv
        base[f] = cv
    (true, "equipment", O(("kks", key), ("changes", changes), ("base", base)))
  of "review": (true, "review", O(("tag_id", key), ("data", if value == nil: newNull() else: value), ("base", if cur == nil: newNull() else: cur)))
  of "link": (true, "link", O(("proc", key[0]), ("step", key[1]), ("kks", key[2]), ("on", B(value != nil and not value.isNull))))
  of "photo":
    if value == nil or value.isNull: (true, "photo_delete", O(("photo", key)))
    else:
      var b = O(("photo", key))
      for (k, v) in value.fields: b[k] = v
      (true, "photo", b)
  else:
    if value == nil or value.isNull: (true, "tag_remove", O(("tag", key)))
    else:
      var b = O(("tag", key))
      for (k, v) in value.fields: b[k] = v
      (true, "tag_add", b)

proc putBack(a: Api, me: Actor, targets: seq[(string, JNode, JNode)], note: string, now: int64): int =
  var todo: seq[(string, JNode)]
  for (entity, key, value) in targets:
    let (ok, kind, body) = a.restoreBody(entity, key, value)
    if not ok: continue
    if me.role != "manager":
      var owned = false
      if kind == "equipment":
        for (f, _) in body["changes"].fields:
          if a.managerOwned("equipment", key.s, f): owned = true
      elif kind == "review" and a.managerOwned("review", key.s): owned = true
      if owned: fail(403, toText(key) & ": set or approved by the manager; only the manager can change it back.")
    todo.add((kind, body))
  a.n.atomic(proc () =      # every entry with its note, all or none
    for (kind, body) in todo: a.n.store.putNote(a.write(me, kind, body, now), note))
  todo.len

proc revert*(a: Api, me: Actor, ref0: JNode, force: bool, now: int64): int =
  let rows = a.history
  let (rev, it) = rows[findRow(rows, ref0)]
  if it.entity notin Entities: bad("only data changes can be reverted")
  let live = a.n.run.getEntity(it.entity, it.key)
  if not pyEq(live, it.after) and not force:
    fail(409, "conflict", O(("conflicts", newArr(@[O(("field", S(it.entity)), ("live", a.valueOut(it.entity, it.key, live)),
         ("proposed", a.valueOut(it.entity, it.key, it.before)), ("note", S("changed again after this revision")))]))))
  a.putBack(me, @[(it.entity, it.key, it.before)], RevertNote & $rev, now)

proc restoreTo*(a: Api, me: Actor, ref0: JNode, now: int64): int =
  let rows = a.history
  let start = if ref0.kind == jInt and ref0.i == 0: 0 else: findRow(rows, ref0) + 1
  let rev = if start > 0: rows[start - 1][0] else: 0
  var first: OrderedTable[string, (string, JNode, JNode)]
  for i in start ..< rows.len:
    let it = rows[i][1]
    if it.entity in Entities:
      let k = it.entity & "\0" & toText(it.key)
      if k notin first: first[k] = (it.entity, it.key, it.before)
  var targets: seq[(string, JNode, JNode)]
  for _, t in first: targets.add t
  a.putBack(me, targets, RestoreNote & $rev, now)

# ---------------------------------------------------------------- people and devices

proc personFields*(d: JNode): (string, JNode) =
  proc clean(v: JNode): string =
    if v == nil or v.kind != jStr: return ""
    var words: seq[string]
    var cur = ""
    for r in v.s.runes:
      if r.isWhiteSpace:
        if cur.len > 0: words.add cur
        cur = ""
      else: cur.add $r
    if cur.len > 0: words.add cur
    words.join(" ")
  let name = clean(d.get("full_name"))
  let pos = clean(d.get("position"))
  if name.runeLen < 2: bad("Enter the full name (so everyone knows whose account this is).")
  if name.runeLen > 80 or pos.runeLen > 80: bad("Full name and position: up to 80 characters each.")
  (name, if pos.len == 0: newNull() else: S(pos))

const PositionNeeded* = "Enter the position (job title, e.g. I&C technician): every new member needs one."

proc requirePosition*(pos: JNode) =
  ## new members only (existing ones keep what they have): personFields() gives null for an empty position
  if pos == nil or not pos.isStr or pos.s.len == 0: bad(PositionNeeded)

proc roleOf(a: Api, pid: string): string = a.n.run.role(pid)

proc personBody(a: Api, pid: string, fullName = "", position: JNode = nil, role = "", keepPosition = true): JNode =
  let cur = a.n.run.persons[pid]
  O(("person", S(pid)), ("username", cur["username"]), ("full_name", if fullName.len > 0: S(fullName) else: cur["full_name"]),
    ("position", if keepPosition: cur["position"] else: (if position == nil: newNull() else: position)),
    ("role", if role.len > 0: S(role) else: cur["role"]))

proc lastSeq(a: Api, dev: string): int64 =
  let v = a.n.vv.get(dev)
  if v == nil: 0 else: v[0].i

proc existingPerson(a: Api, username: string): JNode =
  for pid, p in a.n.run.persons:
    if p["username"].s.toLowerAscii == username.toLowerAscii:
      return O(("username", p["username"]), ("full_name", p["full_name"]), ("role", S(a.roleOf(pid))))
  newNull()

proc needsPosition(a: Api, req: JNode): bool =
  ## a join request for a new member without a position: accepting it fails, so the screens say so up front
  let name = if req.get("username") != nil and req["username"].isStr: req["username"].s else: ""
  let pos = req.get("position")
  a.existingPerson(name).isNull and (pos == nil or not pos.isStr or pos.s.strip.len == 0)

proc validUsername*(s: string): bool = s.len in 2..40 and s.allCharsInSet({'A'..'Z', 'a'..'z', '0'..'9', '_', '.', '@', '-'})

proc certify*(a: Api, me: Actor, req: JNode, existingOk: bool, now: int64): JNode =
  ## A checked join request -> device_cert (+ a new person).
  let name = if req.get("username") != nil and req["username"].isStr: req["username"].s else: ""
  if not validUsername(name): bad("the request has an invalid username")
  let (fn, pos) = personFields(req)
  let dev = req["device"].s
  let have = a.n.run.devices.getOrDefault(dev)
  var pid = ""
  for id, p in a.n.run.persons:
    if p["username"].s.toLowerAscii == name.toLowerAscii: pid = id
  if have != nil and have["person"].s != pid: fail(409, "That device is already certified for someone else.")
  if pid.len > 0 and not existingOk:
    fail(409, "existing person", O(("existing", a.existingPerson(name))))
  if pid.len > 0:
    if not (me.role == "manager" or pid == me.person or a.roleOf(pid) == "user"): fail(403, "Only the manager can add devices for admins.")
  else:
    if pos.isNull:
      bad("This join request has no position, and every new member needs one: ask " & fn &
          " to send a new request with their position (job title).")
    pid = a.newHexId
    discard a.write(me, "person", personBody(pid, name, fn, "user", pos), now)
  if have == nil:
    let label = if req.get("label") != nil and req["label"].isStr: req["label"].s else: ""
    discard a.write(me, "device_cert", deviceCertBody(dev, pid, (if label.runeLen > 80: $label.toRunes[0 ..< 80] else: label)), now)
  O(("ok", B(true)), ("username", S(name)), ("person", S(pid)))

proc usernameOf(r: Run, pid: string): JNode =
  let p = r.persons.getOrDefault(pid)
  if p == nil: newNull() else: p["username"]

# ----- hiding removed devices and people from the lists (display only; this device's own setting, not the log)

const HiddenKey = "hidden_removed"

proc hiddenIds*(a: Api): HashSet[string] =
  ## device and person IDs an admin hid from the lists on this device (or this server, for all its web users)
  let raw = a.n.store.getMeta(HiddenKey)
  if raw.len == 0: return
  try:
    let j = parseStrict(raw)
    for x in j.elems:
      if x.isStr: result.incl x.s
  except JsonError: discard

proc personActive*(r: Run, pid: string): bool =
  ## a person with at least one device not removed
  for d, v in r.devices:
    if v["person"].s == pid and d notin r.cuts: return true

proc personRemoved*(r: Run, pid: string): bool =
  ## a person who had devices and has none left (deactivated, or every device removed). Someone registered whose
  ## device hasn't joined yet has none either, but was never removed: not this.
  var had = false
  for d, v in r.devices:
    if v["person"].s == pid:
      if d notin r.cuts: return false
      had = true
  had

proc removedId(a: Api, id: string): bool =
  ## a removed device, or a removed person (personRemoved): the only things that can be hidden
  if id in a.n.run.devices: id in a.n.run.cuts
  elif id in a.n.run.persons: a.n.run.personRemoved(id)
  else: false

proc deviceHidden(a: Api, hidden: HashSet[string], d: string): bool =
  d in a.n.run.cuts and (d in hidden or a.n.run.devices[d]["person"].s in hidden)

proc setHidden(a: Api, me: Actor, d: JNode): JNode =
  ## {"ids": [device or person IDs], "hide": true|false} or {"clear_removed": true}: hide every removed device and
  ## deactivated person now in the lists
  need(me, "admin")
  var hidden = a.hiddenIds
  var changed = 0
  if truthy(d.get("clear_removed")):
    for dev, _ in a.n.run.devices:
      if dev in a.n.run.cuts and dev notin hidden:
        hidden.incl dev
        inc changed
    for pid, _ in a.n.run.persons:
      if a.n.run.personRemoved(pid) and pid notin hidden:
        hidden.incl pid
        inc changed
  else:
    let ids = d.get("ids")
    if ids == nil or ids.kind != jArr or ids.len == 0 or ids.len > 1000: bad("ids: the devices or people to hide")
    let hide = if d.get("hide") != nil: truthy(d["hide"]) else: true
    for x in ids.elems:
      if not x.isStr: bad("ids: the devices or people to hide")
      if hide:
        if not a.removedId(x.s): bad("Only removed devices and deactivated people can be hidden.")
        if x.s notin hidden:
          hidden.incl x.s
          inc changed
      elif x.s in hidden:
        hidden.excl x.s
        inc changed
  # forget IDs that came back (a person who joined again shows again)
  var keep: seq[string]
  for x in hidden:
    if a.removedId(x): keep.add x
  keep.sort(system.cmp)
  var arr = newArr()
  for x in keep: arr.elems.add S(x)
  a.n.store.setMeta(HiddenKey, toText(arr))
  O(("ok", B(true)), ("changed", I(changed)), ("hidden", I(keep.len)))

proc devicesOut(a: Api, me: Actor, showHidden = false): JNode =
  let r = a.n.run
  let hidden = a.hiddenIds
  var nHidden = 0
  proc dev(d: string, v: JNode): JNode =
    O(("device", S(d)), ("label", v["label"]), ("person", v["person"]),
      ("username", usernameOf(r, v["person"].s)),
      ("revoked", B(d in r.cuts)), ("this_computer", B(d == a.n.device)), ("hidden", B(a.deviceHidden(hidden, d))))
  var mine, all = newArr()
  var names = newObj()
  for d, v in r.devices:
    let p = r.persons.getOrDefault(v["person"].s)
    names[d] = S((if p == nil: "?" else: p["username"].s) & " · " & (if v["label"].s.len > 0: v["label"].s else: "device"))
    if a.deviceHidden(hidden, d):
      inc nHidden
      if not showHidden: continue
    if v["person"].s == me.person: mine.elems.add dev(d, v)
    all.elems.add dev(d, v)
  O(("mine", mine), ("all", if me.isAdmin: all else: newNull()), ("hidden", I(nHidden)), ("node", S(a.n.device)), ("mode", S(a.mode)),
    ("sync", if a.syncSnapshot != nil: a.syncSnapshot() else: newObj()), ("names", names),
    ("sync_port", if a.syncPort > 0: I(a.syncPort) else: newNull()))

proc usersOut(a: Api, me: Actor, showHidden = false): JNode =
  result = newArr(@[O(("id", I(1)), ("username", S(me.username)), ("role", S(me.role)), ("active", B(true)),
                      ("has_password", B(true)), ("created", newNull()), ("full_name", S(me.fullName)),
                      ("position", if me.position.isNull: S("") else: me.position), ("person", S(me.person)))])
  var pids: seq[string]
  for pid, _ in a.n.run.persons: pids.add pid
  pids.sort(proc (x, y: string): int = cmp(a.n.run.persons[x]["username"].s.toLowerAscii, a.n.run.persons[y]["username"].s.toLowerAscii))
  let hidden = a.hiddenIds
  for pid in pids:
    if pid == me.person: continue
    if not showHidden and pid in hidden and not a.n.run.personActive(pid): continue
    let p = a.n.run.persons[pid]
    var devs, active = 0
    for d, v in a.n.run.devices:
      if v["person"].s == pid:
        inc devs
        if d notin a.n.run.cuts: inc active
    result.elems.add O(("id", newNull()), ("person", S(pid)), ("username", p["username"]), ("full_name", p["full_name"]),
      ("position", if p["position"].isNull: S("") else: p["position"]), ("no_account", B(true)), ("has_password", B(false)),
      ("role", S(a.roleOf(pid))), ("created", newNull()), ("active", B(active > 0)), ("devices", I(devs)),
      ("hidden", B(pid in hidden and active == 0)))

proc newRoomKey(a: Api, me: Actor, now: int64) =
  ## a new relay room key (decision 0050): kept here, its public key the setting `relay_member`; the other devices get
  ## it at their next sync with one that holds it, and the room moves with it
  let k = a.n.p.p256Generate()
  a.n.keepMemberKey(k, now)
  discard a.write(me, "setting", O(("key", S("relay_member")), ("value", S(keyString(k.pub)))), now)
  if a.relayChanged != nil: a.relayChanged()

proc rotateRoomKey(a: Api, me: Actor, now: int64) =
  ## after the manager removes a device: a removed device never syncs again, so it never learns the new key
  if me.role == "manager" and a.n.relayMemberSetting.len > 0: a.newRoomKey(me, now)

proc updatePerson(a: Api, me: Actor, pid: string, d: JNode, now: int64): Response =
  need(me, "admin")
  if pid notin a.n.run.persons: fail(404, "no such person")
  let p = a.n.run.persons[pid]
  let tgt = a.roleOf(pid)
  if tgt == "manager" or (tgt == "admin" and me.role != "manager"): fail(403, "not allowed for this person")
  var role = ""
  if d.has("role") and not pyEq(d["role"], p["role"]):
    if me.role != "manager" or not (d["role"].isStr and d["role"].s in ["user", "admin"]):
      fail(403, "only the manager can promote or demote admins")
    role = d["role"].s
  var fn = ""
  var pos: JNode = nil
  var details = false
  if d.has("full_name") or d.has("position"):
    (fn, pos) = personFields(O(("full_name", if d.has("full_name"): d["full_name"] else: p["full_name"]),
                               ("position", if d.has("position"): d["position"] else: p["position"])))
    details = true
  if role.len > 0 or details: discard a.write(me, "person", a.personBody(pid, fn, pos, role, keepPosition = not details), now)
  let act = d.get("active")
  if act != nil and act.kind == jBool and not act.b:
    var devs: seq[string]
    for dev, v in a.n.run.devices:
      if v["person"].s == pid and dev notin a.n.run.cuts: devs.add dev
    for dev in devs: discard a.write(me, "revoke", revokeBody(dev, a.lastSeq(dev)), now)
    if devs.len > 0: a.rotateRoomKey(me, now)
  elif act != nil and act.kind == jBool and act.b: bad("To come back they join again with a new join request.")
  ok()

proc revokeDevice(a: Api, me: Actor, dev: JNode, now: int64): Response =
  if dev == nil or not dev.isStr or dev.s notin a.n.run.devices: fail(404, "no such device")
  let v = a.n.run.devices[dev.s]
  let tgt = a.roleOf(v["person"].s)
  if not (me.role == "manager" or v["person"].s == me.person or (me.role == "admin" and tgt == "user")):
    fail(403, "not allowed for that device")
  if dev.s == me.device: bad("This is the device you are using; remove it from another one.")
  if dev.s notin a.n.run.cuts:
    discard a.write(me, "revoke", revokeBody(dev.s, a.lastSeq(dev.s)), now)
    a.rotateRoomKey(me, now)
  ok()

# ---------------------------------------------------------------- outputs

proc noteOf(removed: string): JNode =
  ## the wipe note (§15): JSON from the Python peer, plain text from DbStore.wipe
  try: parseStrict(removed) except JsonError: S(removed)

proc configOut*(a: Api): JNode =
  let plantN = if a.n.run != nil and a.n.run.settings.getOrDefault("plant") != nil: a.n.run.settings["plant"] else: newNull()
  let (joined, _) = a.owner
  let removed = a.n.store.getMeta("removed")
  O(("plant_name", if plantN.isNull: S(a.plantName) else: plantN), ("offline_days", I(3650)), ("mode", S(a.mode)),
    ("setup_needed", B(false)), ("diagnostics", B(a.n.diagnosticsKey.len > 0)),
    ("photo_upload", if a.photoEncoder != nil: O(("type", S("image/png")), ("ms_per_mp", I(a.photoMsPerMp)))
                     else: O(("type", S("image/jxl")), ("distance", newFloat(1.9)), ("effort", I(7)))),
    ("node", O(("joined", B(joined)), ("device", S(a.n.device)), ("has_plant", B(a.n.root.len > 0)), ("plant", plantN),
               ("can_create", B(true)),
               ("removed", if not joined and removed.len > 0: noteOf(removed) else: newNull()))))

type Credits = object
  ## who a written change is credited to, beyond its entry's author (this device's own records, not the log):
  ## a held change approved by another admin is written by the approver but proposed by the row's person; an entry
  ## written by a revert or restore puts back an earlier value and is nobody's contribution
  proposer: Table[string, string]   ## entry → the person whose submission it carries
  restores: HashSet[string]         ## entries written by revert / restore to

proc credits(a: Api): Credits =
  for r in a.n.store.subs():
    if r["entry"].isStr and r["person"].isStr: result.proposer[r["entry"].s] = r["person"].s
  for (eid, note) in a.n.store.notes():
    if note.startsWith(RevertNote) or note.startsWith(RestoreNote): result.restores.incl eid

proc creditOf(a: Api, c: Credits, eid: string): string =
  if eid in c.proposer: c.proposer[eid]
  elif eid in a.n.entries: a.personOf(a.n.entries[eid]["peer"].s)
  else: ""

proc whoOf(a: Api, h: JNode, c: Credits): JNode =
  ## who made a History row's change and when: the author of the change itself (the proposal, not the approval),
  ## by_name = full name, else username; at = when it took effect, submitted = when it was written
  let src = h["source"].s
  let person = a.creditOf(c, src)
  let (u, _) = a.names(person)
  O(("by", S(u)), ("by_name", S(a.displayName(person))), ("at", I(a.n.entries[h["at"].s]["hlc"][0].i div 1000)),
    ("submitted", a.ts(src)))

proc customPairs(v: JNode): Table[string, string] =
  if v != nil and v.kind == jArr:
    for x in v.elems:
      if x.kind == jObj and x.get("k") != nil and x["k"].isStr and x.get("v") != nil and x["v"].isStr: result[x["k"].s] = x["v"].s

proc equipmentBy*(a: Api, c: Credits): JNode =
  ## {kks: {field: {by, by_name, at, submitted}}}: who last set each field still set (custom fields as "custom:<k>").
  ## A value put back by a revert or restore keeps the credit of whoever set that value before (none if unknown).
  var per: OrderedTable[string, OrderedTable[string, JNode]]
  var past: Table[string, seq[(string, JNode)]]     ## kks \0 field → (value, who) in History order
  for h in a.n.run.history:
    if h["entity"].s != "equipment": continue
    let k = h["key"].s
    let before = if h["before"].isNull: newObj() else: h["before"]
    let after = if h["after"].isNull: newObj() else: h["after"]
    let restore = h["source"].s in c.restores
    discard per.hasKeyOrPut(k, initOrderedTable[string, JNode]())
    var who: JNode
    template credit(f0, v0: string) =
      let f = f0
      let v = v0
      let key = k & "\0" & f
      if restore:
        var w: JNode = nil
        let seen = past.getOrDefault(key)
        for i in countdown(seen.high, 0):
          if seen[i][0] == v:
            w = seen[i][1]
            break
        if w == nil: per[k].del(f) else: per[k][f] = w
      else:
        if who == nil: who = a.whoOf(h, c)
        per[k][f] = who
        past.mgetOrPut(key, @[]).add((v, who))
    for f in ["area", "floor", "elev", "near", "loc", "notes"]:
      let b = before.get(f)
      let x = after.get(f)
      if pyEq(b, x): continue
      if x == nil or (x.isStr and x.s.len == 0): per[k].del(f)
      else: credit(f, x.s)
    let cb = customPairs(before.get("custom"))
    let ca = customPairs(after.get("custom"))
    for ck, cv in ca:
      if cv.len == 0: per[k].del("custom:" & ck)      # cleared: nobody's value
      elif ck notin cb or cb[ck] != cv: credit("custom:" & ck, cv)
    for ck, _ in cb:
      if ck notin ca: per[k].del("custom:" & ck)
  result = newObj()
  for k, fs in per:
    if fs.len == 0 or k notin a.n.run.equipment: continue
    var o = newObj()
    for f, w in fs: o[f] = w
    result[k] = o

proc whoWalk(a: Api): JNode =
  ## who and when for /api/state, from one pass over the History; cached until the log or this device's records
  ## change: {"equipment_by": …, "photos": {photo id: {by, by_name, at, submitted}}}
  let k = a.headKey
  if k == a.whoKey and a.whoCache != nil: return a.whoCache
  inc a.walks
  let c = a.credits
  var who, created = newObj()
  for h in a.n.run.history:
    if h["entity"].s == "photo" and h["before"].isNull and not h["after"].isNull:
      created[h["key"].s] = I(a.n.entries[h["at"].s]["hlc"][0].i div 1000)
      # a photo put back by a revert or restore keeps who took it (when known here)
      if h["source"].s notin c.restores or who.get(h["key"].s) == nil: who[h["key"].s] = a.whoOf(h, c)
  a.whoCache = O(("equipment_by", a.equipmentBy(c)), ("photos", who), ("created", created))
  a.whoKey = k
  a.whoCache

proc stateOut(a: Api, me: Actor): JNode =
  let r = a.n.run
  let ww = a.whoWalk
  let who = ww["photos"]
  let created = ww["created"]
  var photos: seq[JNode]
  for k, v in r.photos:
    let w = who.get(k)
    photos.add O(("id", S(k)), ("kks", v["kks"]), ("file", S(a.n.blobName(v["blob"].s))), ("caption", v["caption"]),
                 ("created", if created.get(k) != nil: created[k] else: newNull()),
                 ("kind", S(photoKind(v["caption"].s))),
                 ("by", if w == nil: S("") else: w["by"]), ("by_name", if w == nil: S("") else: w["by_name"]),
                 ("submitted", if w == nil: newNull() else: w["submitted"]))
  photos.sort(proc (x, y: JNode): int =
    result = cmp(if x["created"].isNull: 0'i64 else: x["created"].i, if y["created"].isNull: 0'i64 else: y["created"].i)
    if result == 0: result = cmp(x["id"].s, y["id"].s))
  var eq, rv, tags, links = newObj()
  for k, v in r.equipment: eq[k] = v
  for k, v in r.reviews: rv[k] = v
  links = newArr()
  for l in r.state()["links"].elems: links.elems.add O(("proc", l[0]), ("step", l[1]), ("kks", l[2]))
  tags = newArr()
  for k, v in r.tags: tags.elems.add tagOut(k, v)
  let opn = a.listSubs(me, "open", 1_000_000)
  var mine = newArr()
  for s in opn:
    if s["mine"].b: mine.elems.add s
  result = O(("equipment", eq), ("reviews", rv), ("photos", newArr(photos)), ("links", links), ("added_tags", tags),
             ("rev", I(r.history.len)), ("mine", mine), ("equipment_by", ww["equipment_by"]))
  if me.isAdmin: result["queue"] = I(opn.len)

const BoardKinds = [("photos", "Equipment photos"), ("plates", "Tag plate photos"), ("places", "Places and notes"),
                    ("reviews", "Tag readings"), ("marked", "Marked tags"), ("links", "Procedure links"),
                    ("removals", "Removals")]

proc boardKind(kind: string, body: JNode): string =
  case kind
  of "photo": (if photoKind(body["caption"].s) == "plate": "plates" else: "photos")
  of "equipment": "places"
  of "review": "reviews"
  of "tag_add": "marked"
  of "link": "links"
  else: "removals"     # photo_delete, tag_remove

proc leaderboardWalk(a: Api): JNode =
  ## Who contributes, from the log (every device's entries, not just this one's submissions): per person, their
  ## data changes per kind and how each ended (approved — directly, by an admin's own write, or after review —,
  ## rejected, pending, withdrawn), the approval ratio, the decisions they made and the votes they cast, and when
  ## they last contributed. Entries the replay ignored are not counted. Sorted by approved contributions.
  type Row = object
    kinds: Table[string, array[4, int]]     ## approved, rejected, pending, withdrawn
    direct, decided, votes, comments: int
    last: int64
  var rows: OrderedTable[string, Row]
  let r = a.n.run
  let hidden = a.hiddenIds
  for pid, _ in r.persons:
    if pid notin hidden or r.personActive(pid): rows[pid] = Row()   # the people an admin hid stay out
  inc a.walks
  let cr = a.credits
  for eid, e in a.n.entries:
    if eid in a.n.ignored or eid in r.ignored or eid in cr.restores: continue
    let author = a.personOf(e["peer"].s)
    let person = a.creditOf(cr, eid)
    if person notin rows: continue
    let t = e["type"].s
    let at = e["hlc"][0].i div 1000
    if t in Kinds:
      let (st, _, _) = a.statusOf(eid)
      let i = case st
        of "approved": 0
        of "rejected": 1
        of "withdrawn": 3
        else: 2
      let bk = boardKind(t, e["body"])
      var c = rows[person].kinds.getOrDefault(bk)
      inc c[i]
      rows[person].kinds[bk] = c
      if st == "approved" and eid notin r.proposals and person == author: inc rows[person].direct
      rows[person].last = max(rows[person].last, at)
    elif t == "approve" or (t == "reject" and not (e["body"]["note"].isStr and e["body"]["note"].s.startsWith(PickNote))):
      inc rows[person].decided       # a Pick's own rejections of the other photos are not decisions of their own
    elif t == "vote" and e["body"]["on"].kind == jBool and e["body"]["on"].b: inc rows[person].votes
    elif t == "comment": inc rows[person].comments
  var lst: seq[(int, int, string, JNode)]
  for pid, row in rows:
    if row.kinds.len == 0 and row.decided + row.votes + row.comments == 0: continue   # only people who contributed
    var tot: array[4, int]
    var kinds = newObj()
    for (k, _) in BoardKinds:
      let c = row.kinds.getOrDefault(k)
      for i in 0 .. 3: tot[i] += c[i]
      kinds[k] = O(("total", I(c[0] + c[1] + c[2] + c[3])), ("approved", I(c[0])), ("rejected", I(c[1])),
                   ("pending", I(c[2])), ("withdrawn", I(c[3])))
    let total = tot[0] + tot[1] + tot[2] + tot[3]
    # a name and numbers only: no IDs, positions, roles or active state (those stay admin-only, /api/users), and the
    # username only for someone without a full name; people who contributed nothing aren't listed;
    # key: stable per person and plant, not the person ID
    let key = hex(a.n.p.sha256(toBytes("kks-board\n" & a.n.root & "\n" & pid)))[0 ..< 16]
    let o = O(("key", S(key)), ("name", S(a.displayName(pid))),
              ("total", I(total)), ("approved", I(tot[0])), ("rejected", I(tot[1])), ("pending", I(tot[2])),
              ("withdrawn", I(tot[3])), ("direct", I(row.direct)),
              ("ratio", if tot[1] > 0: newFloat(tot[0] / tot[1]) else: newNull()),
              ("approval_rate", if tot[0] + tot[1] > 0: newFloat(tot[0] / (tot[0] + tot[1])) else: newNull()),
              ("kinds", kinds), ("decided", I(row.decided)), ("votes", I(row.votes)), ("comments", I(row.comments)),
              ("last", if row.last > 0: I(row.last) else: newNull()))
    lst.add((-tot[0], -total, a.displayName(pid).toLowerAscii, o))
  lst.sort(proc (x, y: (int, int, string, JNode)): int =
    result = cmp(x[0], y[0])
    if result == 0: result = cmp(x[1], y[1])
    if result == 0: result = cmp(x[2], y[2]))
  var people = newArr()
  for i, x in lst:
    x[3]["rank"] = I(i + 1)
    people.elems.add x[3]
  var labels = newObj()
  for (k, l) in BoardKinds: labels[k] = S(l)
  O(("people", people), ("kinds", labels))

proc leaderboard*(a: Api): JNode =
  ## leaderboardWalk, cached until the log or this device's records change
  let k = a.headKey
  if k != a.boardKey or a.boardCache == nil:
    a.boardCache = a.leaderboardWalk
    a.boardKey = k
  a.boardCache

proc publicUser*(me: Actor): JNode =
  O(("id", I(1)), ("username", S(me.username)), ("role", S(me.role)), ("active", B(true)), ("has_password", B(true)),
    ("created", newNull()), ("full_name", S(me.fullName)), ("position", if me.position.isNull: S("") else: me.position),
    ("person", S(me.person)))

proc lockedFieldsOut*(role: string): JNode =
  ## /api/me's "locked_fields": the custom fields this person may not change (fieldrules; [] while the switch is off)
  result = newArr()
  for k in lockedFieldsFor(role): result.elems.add S(k)

# ---------------------------------------------------------------- routes

const ProgressOnServer = "Course progress stays in this browser on a server: only your own devices hold the key to it."

proc qint(q: Table[string, string], k: string, default: int): int =
  try: (if k in q: parseInt(q[k]) else: default) except ValueError: default

proc route*(a: Api, me: Actor, meth, path: string, q: Table[string, string], d: JNode, now: int64): Response =
  ## One request of a signed-in actor. Raises ApiError.
  if meth == "GET":
    case path
    of "/api/me": return ok(O(("user", publicUser(me)), ("offline_days", I(3650)), ("transfer_offer", B(false)),
                               ("transfer_pending", newNull()), ("locked_fields", lockedFieldsOut(me.role))))
    of "/api/state": return ok(a.stateOut(me))
    of "/api/submissions":
      # ?status=open|decided|all|pending|conflict|approved|rejected|withdrawn &kind=photo,equipment_photo,…
      # &field=floor,custom:Description &mine=1 &group=code (adds "groups": per code, per kind)
      let status = q.getOrDefault("status", "open")
      if status notin Statuses: bad("bad status")
      proc list(k: string): seq[string] =
        for x in q.getOrDefault(k).split(','):
          if x.strip.len > 0: result.add x.strip
      let f = SubFilter(kinds: list("kind"), fields: list("field"), mine: q.getOrDefault("mine") in ["1", "true"])
      for k in f.kinds:
        if k notin Kinds and k notin ["equipment_photo", "plate_photo"]: bad("bad kind: " & k)
      let subs = a.listSubs(me, status, min(q.qint("limit", 200), 1000), f)
      var res = O(("submissions", newArr(subs)))
      if q.getOrDefault("group") == "code": res["groups"] = groupSubs(subs)
      return ok(res)
    of "/api/revisions":
      need(me, "admin")
      let before = q.qint("before", high(int))
      let limit = min(q.qint("limit", 100), 500)
      var rows: seq[(int64, Item)]
      for x in a.history:
        if x[0] < before: rows.add x
      if rows.len > limit: rows = rows[^limit .. ^1]
      rows.reverse()
      return ok(O(("revisions", a.historyOut(rows, me.person))))
    of "/api/users":
      need(me, "admin")
      return ok(O(("users", a.usersOut(me, q.getOrDefault("show_hidden") in ["1", "true"]))))
    of "/api/devices": return ok(a.devicesOut(me, q.getOrDefault("show_hidden") in ["1", "true"]))
    of "/api/leaderboard": return ok(a.leaderboard)   # every member (the user asked for it to be visible to all)
    of "/api/diagnostics":
      # §13a: everyone sees whether reports are on (the app tells its person); the manager also sees the reports
      var o = O(("on", B(a.n.diagnosticsKey.len > 0)), ("pending", I(a.n.pending.len)))
      if me.role == "manager":
        o["can_switch"] = B(a.mode != "server")
        o["can_read"] = B(a.n.canRead)
        o["reports"] = a.n.readReports
      return ok(o)
    of "/api/pairing":
      # §17 (decision 0062): this person's other devices and the code each shows; never on a server
      if a.mode == "server": fail(404, ProgressOnServer)
      try: discard a.n.progressTick(now)     # (the list shows even when the upkeep fails; the next round tries again)
      except CatchableError: discard
      return ok(a.n.pairingList)
    of "/api/progress":
      if a.mode == "server": fail(404, ProgressOnServer)
      let got = a.n.loadProgress(me.person)
      proc dataOf(c: OrderedTable[string, string]): JNode =
        result = newObj()
        for k, v in c: result[k] = S(v)
      if "course" in q:
        return ok(O(("data", if q["course"] in got: dataOf(got[q["course"]]) else: newObj())))
      var all = newObj()
      for c, v in got: all[c] = dataOf(v)
      return ok(O(("courses", all)))
    of "/api/join-requests":
      need(me, "admin")
      var lst = newArr()
      for (key, ask) in a.invites.pending(now div 1000):
        if key.startsWith("lobby:"):
          let req = ask.request
          lst.elems.add O(("device", S(ask.device)), ("request", req), ("seen", I(ask.seen)), ("exp", I(ask.exp)),
                          ("code", S(a.n.p.joinCode(ask.device, a.n.device))),
                          ("existing", a.existingPerson(req["username"].s)),
                          ("needs_position", B(a.needsPosition(req))))
      return ok(O(("requests", lst)))
    else:
      if path.startsWith("/api/invites/"):
        need(me, "admin")
        let tok = path["/api/invites/".len .. ^1]
        if tok notin a.invites.items or a.invites.items[tok].by != me.person: fail(404, "no such invite")
        let v = a.invites.items[tok]
        let state = if v.exp < now div 1000 and v.state in ["open", "asked"]: "expired" else: v.state
        return ok(O(("state", S(state)), ("exp", I(v.exp)), ("request", if v.request == nil: newNull() else: v.request),
                    ("seen", I(v.seen)), ("existing", if v.request == nil: newNull() else: a.existingPerson(v.request["username"].s)),
                    ("needs_position", B(v.request != nil and a.needsPosition(v.request)))))
      fail(404, "not found")
  if meth != "POST": fail(405, "method not allowed")
  let parts = path.split('/')
  # /api/submissions/<id>/<action>
  if parts.len == 5 and parts[2] == "submissions" and parts[4] in ["vote", "withdraw", "approve", "reject", "pick"]:
    let sid = try: parseBiggestInt(parts[3]) except ValueError: fail(404, "not found")
    return ok(a.act(me, sid, parts[4], d, now))
  if parts.len == 5 and parts[2] == "revisions" and parts[4] == "revert":
    need(me, "admin")
    let ref0 = try: I(parseBiggestInt(parts[3])) except ValueError: S(parts[3])
    return ok(O(("ok", B(true)), ("changed", I(a.revert(me, ref0, truthy(d.get("force")), now)))))
  if parts.len == 4 and parts[2] == "persons" and isHex32(parts[3]): return a.updatePerson(me, parts[3], d, now)
  if parts.len == 4 and parts[2] == "invites":
    need(me, "admin")
    let tok = parts[3]
    let action = if d.get("action") != nil and d["action"].isStr: d["action"].s else: ""
    if action == "cancel":
      if tok in a.invites.items and a.invites.items[tok].by == me.person: a.invites.cancel(tok)
      return ok()
    if action notin ["accept", "refuse"]: bad("bad action")
    if tok notin a.invites.items or a.invites.items[tok].by != me.person or a.invites.items[tok].state != "asked" or
       a.invites.items[tok].exp < now div 1000:
      fail(409, "No device is waiting on this invite (it expired, or was decided already).")
    let req = a.invites.items[tok].request
    if action == "refuse":
      discard a.invites.decide(tok, false, now div 1000)
      return ok()
    let res = a.certify(me, req, truthy(d.get("existing_ok")), now)
    discard a.invites.decide(tok, true, now div 1000)
    return ok(res)
  if parts.len == 4 and parts[2] == "join-requests":
    need(me, "admin")
    let dev = parts[3]
    let action = if d.get("action") != nil and d["action"].isStr: d["action"].s else: ""
    if action notin ["accept", "refuse"]: bad("bad action")
    if dev notin a.invites.lobby or a.invites.lobby[dev].state != "asked":
      fail(409, "That device is no longer waiting (it gave up, or was decided already).")
    if action == "refuse":
      discard a.invites.decide("lobby:" & dev, false, now div 1000)
      return ok()
    let res = a.certify(me, a.invites.lobby[dev].request, truthy(d.get("existing_ok")), now)
    discard a.invites.decide("lobby:" & dev, true, now div 1000)
    return ok(res)
  case path
  of "/api/submit":
    let kind = if d.get("kind") != nil and d["kind"].isStr: d["kind"].s else: ""
    return ok(a.submit(me, kind, d.get("payload"), d.get("client_id"), d.get("note"), now))
  of "/api/submit-many":
    let kind = if d.get("kind") != nil and d["kind"].isStr: d["kind"].s else: ""
    return ok(a.submitMany(me, kind, d.get("kks"), d.get("payload"), d.get("client_id"), d.get("note"), now))
  of "/api/profile":
    let (fn, pos) = personFields(d)
    if fn != me.fullName or not pyEq(pos, me.position):
      discard a.write(me, "person", a.personBody(me.person, fn, pos, keepPosition = false), now)
    return ok()
  of "/api/restore":
    need(me, "admin")
    let r0 = if d.get("hid") != nil: d["hid"] else: d.get("rev")
    if r0 == nil or not ((r0.kind == jInt and r0.i >= 0) or r0.kind == jStr): bad("hid (a History row) or rev 0 is required")
    return ok(O(("ok", B(true)), ("changed", I(a.restoreTo(me, r0, now)))))
  of "/api/devices/import-request":
    need(me, "admin")
    let req = d.get("request")
    if not a.n.p.checkJoinRequest(req): bad("bad join request")
    return ok(a.certify(me, req, truthy(d.get("existing_ok")), now))
  of "/api/devices/revoke": return a.revokeDevice(me, d.get("device"), now)
  of "/api/hidden": return ok(a.setHidden(me, d))
  of "/api/settings/relay":
    need(me, "manager")
    var url = if d.get("url") != nil and d["url"].isStr: d["url"].s.strip else: ""
    while url.endsWith("/"): url.setLen(url.len - 1)
    if url.len > 0 and not ((url.startsWith("wss://") or relayLoopbackWs(url)) and
                            url.allCharsInSet({'A'..'Z', 'a'..'z', '0'..'9', '.', '-', ':', '/', '_', '~'})):
      bad("The relay address looks like wss://kks-relay.example.workers.dev (ws:// only to this machine, for tests)")
    discard a.write(me, "setting", O(("key", S("relay")), ("value", orNull(url))), now)
    if url.len > 0: a.newRoomKey(me, now)   # every save makes a new room key (0050): the manager's way to rotate it
    elif a.relayChanged != nil: a.relayChanged()
    return ok()
  of "/api/settings/plant":
    need(me, "manager")
    let name = if d.get("name") != nil and d["name"].isStr: d["name"].s.strip else: ""
    if name.len > 80: bad("A plant name of 80 characters or fewer")
    discard a.write(me, "setting", O(("key", S("plant")), ("value", S(name))), now)    # "" = no name shown
    return ok()
  of "/api/diagnostics":
    need(me, "manager")
    if a.mode == "server":
      bad("Switch diagnostics reports on or off from your own laptop or phone: a server holds no key to read them.")
    let on = truthy(d.get("on"))
    try:
      if on: a.n.enable(now) else: a.n.disable(now)
    except ValueError as e: bad(e.msg)
    return ok(O(("on", B(on))))
  of "/api/pairing":
    if a.mode == "server": fail(404, ProgressOnServer)
    proc str(k: string): string = (if d.get(k) != nil and d[k].isStr: d[k].s else: "")
    try:
      case str("action")
      of "start": a.n.startPairing(str("device"), now)
      of "confirm": a.n.confirmPairing(str("device"), str("code"), now)
      else: bad("action must be start or confirm")
    except ValueError as e: bad(e.msg)
    return ok(a.n.pairingList)
  of "/api/progress":
    if a.mode == "server": fail(404, ProgressOnServer)
    let course = if d.get("course") != nil and d["course"].isStr: d["course"].s else: ""
    var data: OrderedTable[string, string]
    let dd = d.get("data")
    if dd == nil or dd.kind != jObj: bad("nothing to save")
    for (k, v) in dd.fields:
      if v.kind != jStr: bad("bad progress value")
      data[k] = v.s
    try: discard a.n.saveProgress(course, data, now)
    except ValueError as e: bad(e.msg)
    return ok()
  of "/api/invites":
    need(me, "admin")
    if a.syncPort == 0: fail(409, "Sync is off on this device, so devices cannot join through it.")
    let addrs = if a.addresses != nil: a.addresses() else: @[]
    if addrs.len == 0: fail(409, "This device is not on a network other devices could reach.")
    let plantN = if a.n.run.settings.getOrDefault("plant") != nil: a.n.run.settings["plant"].s else: a.plantName
    let inv = a.invites.create(a.n.p, me.person, a.n.root, plantN, a.n.device, addrs, now div 1000)
    return ok(O(("ok", B(true)), ("invite", inv), ("code", S(toText(inv)))))
  else: fail(404, "not found")

proc handle*(a: Api, me: Actor, meth, path: string, q: Table[string, string], body: JNode, now: int64): Response =
  ## route() with errors turned into responses, and the change counter pages poll.
  let d = if body != nil and body.kind == jObj: body else: newObj()
  try:
    result = a.route(me, meth, path, q, d, now)
  except ApiError as e:
    var j = O(("error", S(e.msg)), ("code", S(errorCode(e.status))))
    if e.extra != nil:
      for (k, v) in e.extra.fields: j[k] = v
    result = Response(status: e.status, json: j, contentType: "application/json")
  if meth == "POST" and result.status < 400: inc a.rev

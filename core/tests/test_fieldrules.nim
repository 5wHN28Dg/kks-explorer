## Only an admin or the manager sets descriptions and valve types (fieldrules, behind the switch admin-fields): a
## member's change is refused when sent, a member's proposal that would change them can't be approved (only rejected),
## and the panel's view says who may edit. Off, everything is as before. Synthetic data.
import std/[unittest, tables, strutils]
import kks/[json, util, crypto, proto, replay, node, sync, plant, api, extras, invites, model, views, fieldrules]
import testprovider

let P = testProvider()
var clock = 1_790_000_000_000'i64
proc now(): int64 =
  clock += 1000
  clock

proc pump(a, b: Session) =
  while not (a.done and b.done):
    var moved = false
    while a.sending:
      for m in a.take(): b.receive(m); moved = true
    while b.sending:
      for m in b.take(): a.receive(m); moved = true
    if not moved: break

proc sync(a, b: Node, adopt = "") =
  let s1 = newSession(a, true, b.device, adopt)
  let s2 = newSession(b, false, a.device)
  s1.wall = now(); s2.wall = s1.wall
  pump(s1, s2)

proc call(api: Api, me: Actor, meth, path: string, body: JNode = nil, q = initTable[string, string]()): Response =
  api.handle(me, meth, path, q, body, now())

proc j(s: string): JNode = parseStrict(s)

const K = "11LAB70AA500"

proc custom(pairs: varargs[(string, string)]): JNode =
  result = newArr()
  for (k, v) in pairs: result.elems.add newObj(@[("k", newStr(k)), ("v", newStr(v))])

proc eqChange(cs, base: JNode): JNode =
  newObj(@[("kind", newStr("equipment")), ("payload", newObj(@[("kks", newStr(K)), ("changes", newObj(@[("custom", cs)])),
                                                              ("base", newObj(@[("custom", base)]))]))])

suite "descriptions and valve types: only an admin or the manager (switch admin-fields)":
  let rootKey = P.p256Generate()
  var mgrNode = newNode(P, newMemStore(), P.p256Generate())
  let mgrId = P.newPersonId()
  discard mgrNode.append("genesis", P.genesisBody(rootKey, "Test plant", mgrNode.device, mgrId, "boss", "The Manager"), now())
  mgrNode.adopt(keyString(rootKey.pub))
  let mgrApi = newApi(mgrNode)
  let (_, mgr) = mgrApi.owner
  var userNode = newNode(P, newMemStore(), P.p256Generate())
  let userApi = newApi(userNode)
  let req = P.joinRequest(userNode.key, "ali", "Ali User", newStr("Technician"), "phone", now() div 1000)
  doAssert mgrApi.call(mgr, "POST", "/api/devices/import-request", newObj(@[("request", req)])).status == 200
  sync(userNode, mgrNode, adopt = mgrNode.root)
  let (_, ali) = userApi.owner
  # a second admin, on the manager's node (as a custodial key of the server would be)
  let sk = P.p256Generate()
  let sreq = P.joinRequest(sk, "sara", "Sara Admin", newStr("Shift engineer"), "server", now() div 1000)
  let sid = mgrApi.call(mgr, "POST", "/api/devices/import-request", newObj(@[("request", sreq)])).json["person"].s
  doAssert mgrApi.call(mgr, "POST", "/api/persons/" & sid, j("""{"role":"admin"}""")).status == 200
  let (_, sara) = mgrNode.actorOf(P.peerId(sk), sk)
  # the live custom fields: a confirmed description and a size
  doAssert mgrApi.call(mgr, "POST", "/api/submit", eqChange(custom(("Description", "Feed water stop valve"), ("Size", "DN50")),
                                                       custom())).json["status"].s == "approved"
  sync(userNode, mgrNode)

  proc liveCustom(): JNode = mgrApi.call(mgr, "GET", "/api/state").json["equipment"][K]["custom"]
  proc openSub(): JNode =
    let subs = mgrApi.call(mgr, "GET", "/api/submissions").json["submissions"]
    check subs.len == 1
    subs[0]

  setup: setCoreUx(["-admin-fields"])        # (off: the earlier behaviour; "-name" turns a released switch off)
  teardown: setCoreUx([])

  test "off: a member's description change is a proposal, as before; /api/me locks nothing":
    check not adminFieldsOn() and mayEditAdminFields("user")
    let r = userApi.call(ali, "POST", "/api/submit", eqChange(custom(("Description", "Ask the shift"), ("Size", "DN50")), liveCustom()))
    check r.status == 200 and r.json["status"].s == "pending"
    check userApi.call(ali, "GET", "/api/me").json["locked_fields"].len == 0
    sync(userNode, mgrNode)
    let s = openSub()
    check s.get("admin_only") == nil
    check mgrApi.call(mgr, "POST", "/api/submissions/" & $s["id"].i & "/reject", j("""{"note":"no"}""")).status == 200

  test "on: a member's change that adds, changes or removes them is refused with the sentence; other fields pass":
    setCoreUx(["admin-fields"])
    check adminFieldsOn() and not mayEditAdminFields("user") and mayEditAdminFields("admin") and mayEditAdminFields("manager")
    let base = liveCustom()
    for cs in [custom(("Description", "Ask the shift"), ("Size", "DN50")),               # changed
               custom(("Size", "DN50")),                                                # removed
               custom(("Description", "Feed water stop valve"), ("Size", "DN50"), ("Valve type", "gate valve")),   # added
               custom(("Description", "Feed water stop valve"), ("Description", "second"), ("Size", "DN50"))]:     # a second entry
      let r = userApi.call(ali, "POST", "/api/submit", eqChange(cs, base))
      check r.status == 403 and r.json["code"].s == "not_allowed"
      check r.json["error"].s == AdminFieldsWhy
      check r.json["error"].s.contains("How to find it")
    # a lying base (says the field already holds the new value) doesn't get through: the live value is taken in its
    # place, so the proposal changes nothing of it
    let lie = custom(("Description", "Ask the shift"), ("Size", "DN50"))
    let lr = userApi.call(ali, "POST", "/api/submit", eqChange(lie, lie))
    check lr.status == 200 and lr.json["status"].s == "pending"
    for x in userApi.call(ali, "GET", "/api/submissions").json["submissions"].elems:
      if x["id"].i == lr.json["id"].i:
        check x["payload"]["changes"]["custom"] == custom(("Description", "Feed water stop valve"), ("Size", "DN50"))
        check x["payload"]["base"]["custom"] == custom(("Description", "Feed water stop valve"), ("Size", "DN50"))
    check userApi.call(ali, "POST", "/api/submissions/" & $lr.json["id"].i & "/withdraw").status == 200
    # several codes at once: refused before anything is written
    let many = userApi.call(ali, "POST", "/api/submit-many", newObj(@[("kind", newStr("equipment")),
      ("kks", newArr(@[newStr("11LAB70AA591"), newStr(K)])),
      ("payload", newObj(@[("changes", newObj(@[("custom", custom(("Description", "x")))]))]))]))
    check many.status == 403
    check userApi.call(ali, "GET", "/api/submissions", q = {"status": "all"}.toTable).json["submissions"].len == 2   # (the one rejected above, the lie)
    # another custom field, and the plain fields: a proposal, as before
    let ok = userApi.call(ali, "POST", "/api/submit", eqChange(custom(("Description", "Feed water stop valve"), ("Size", "DN65")), base))
    check ok.status == 200 and ok.json["status"].s == "pending"
    check userApi.call(ali, "POST", "/api/submit", j("""{"kind":"equipment","payload":{"kks":"""" & K & """","changes":{"loc":"behind the pump"}}}""")).json["status"].s == "pending"
    check userApi.call(ali, "GET", "/api/me").json["locked_fields"] == j("""["Description","Valve type"]""")
    check mgrApi.call(mgr, "GET", "/api/me").json["locked_fields"].len == 0
    sync(userNode, mgrNode)
    for s in mgrApi.call(mgr, "GET", "/api/submissions").json["submissions"].elems:
      check s.get("admin_only") == nil
      check mgrApi.call(mgr, "POST", "/api/submissions/" & $s["id"].i & "/approve").status == 200
    check liveCustom() == custom(("Description", "Feed water stop valve"), ("Size", "DN65"))

  test "on: a member's panel shown before an admin changed the description: the rest of the change goes through":
    setCoreUx(["admin-fields"])
    let shown = liveCustom()                      # what Ali's panel shows
    check mgrApi.call(mgr, "POST", "/api/submit", eqChange(custom(("Description", "Feed water stop valve, checked"), ("Size", "DN65")),
                                                           shown)).json["status"].s == "approved"
    sync(userNode, mgrNode)
    # Ali changes only the size, his panel still showing the older description: not refused, and not put back
    var cs = copy(shown)
    for x in cs.elems:
      if x["k"].s == "Size": x["v"] = newStr("DN80")
    let r = userApi.call(ali, "POST", "/api/submit", eqChange(cs, shown))
    check r.status == 200 and r.json["status"].s == "pending"
    # an edit of the description itself against the same older panel is still refused
    var ed = copy(cs)
    ed[0]["v"] = newStr("Ask the shift")
    check userApi.call(ali, "POST", "/api/submit", eqChange(ed, shown)).status == 403
    sync(userNode, mgrNode)
    let s = openSub()
    check s.get("admin_only") == nil
    check mgrApi.call(mgr, "POST", "/api/submissions/" & $s["id"].i & "/approve").status == 200
    check liveCustom() == custom(("Description", "Feed water stop valve, checked"), ("Size", "DN80"))
    # back as the next tests expect
    check mgrApi.call(mgr, "POST", "/api/submit", eqChange(custom(("Description", "Feed water stop valve"), ("Size", "DN65")),
                                                           liveCustom())).json["status"].s == "approved"
    sync(userNode, mgrNode)

  test "on: an admin's and the manager's changes apply at once":
    setCoreUx(["admin-fields"])
    let r = mgrApi.call(sara, "POST", "/api/submit", eqChange(custom(("Description", "Stop valve, feed water"), ("Size", "DN65")), liveCustom()))
    check r.status == 200 and r.json["status"].s == "approved"
    let m = mgrApi.call(mgr, "POST", "/api/submit", eqChange(custom(("Description", "Feed water stop valve"), ("Size", "DN65"), ("Valve type", "gate valve")), liveCustom()))
    check m.json["status"].s == "approved"
    check liveCustom() == custom(("Description", "Feed water stop valve"), ("Size", "DN65"), ("Valve type", "gate valve"))
    sync(userNode, mgrNode)

  test "on: a member's proposal written straight to the log (an older app) can't be approved, only rejected":
    # sent while the switch was off (or by an app without the rule): it is in the log as an ordinary proposal
    let body = j("""{"kks":"""" & K & """","changes":{"custom":[{"k":"Description","v":"Ask the shift"},{"k":"Size","v":"DN65"},{"k":"Valve type","v":"gate valve"}]},"base":{"custom":[]}}""")
    discard userNode.append("equipment", body, now())
    sync(userNode, mgrNode)
    setCoreUx(["admin-fields"])
    let s = openSub()
    check s["admin_only"].s == AdminFieldsApproveWhy
    for d in [newObj(), j("""{"force":true}""")]:
      let a = mgrApi.call(mgr, "POST", "/api/submissions/" & $s["id"].i & "/approve", d)
      check a.status == 403 and a.json["error"].s == AdminFieldsApproveWhy
      check mgrApi.call(sara, "POST", "/api/submissions/" & $s["id"].i & "/approve", d).status == 403
    check liveCustom()[0]["v"].s == "Feed water stop valve"
    let rj = mgrApi.call(mgr, "POST", "/api/submissions/" & $s["id"].i & "/reject",
                         j("""{"note":"Rejected in bulk: descriptions and valve types are now set by admins and the manager"}"""))
    check rj.status == 200
    check mgrApi.call(mgr, "GET", "/api/submissions").json["submissions"].len == 0
    sync(userNode, mgrNode)

  test "on: a stale copy of the custom list put back by Overwrite with proposal is refused too":
    # Ali's panel still holds the old list (no valve type, an older description); he changes only Size. Approving it
    # with force would put the old description back and remove the valve type: refused
    let stale = custom(("Description", "Stop valve, feed water"), ("Size", "DN65"))
    let body = newObj(@[("kks", newStr(K)), ("changes", newObj(@[("custom", custom(("Description", "Stop valve, feed water"), ("Size", "DN80")))])),
                        ("base", newObj(@[("custom", stale)]))])
    discard userNode.append("equipment", body, now())
    sync(userNode, mgrNode)
    setCoreUx(["admin-fields"])
    let s = openSub()
    check s["status"].s == "conflict" and s["admin_only"].s == AdminFieldsApproveWhy
    check mgrApi.call(mgr, "POST", "/api/submissions/" & $s["id"].i & "/approve", j("""{"force":true}""")).status == 403
    # switched off, the same proposal can be forced through as before
    setCoreUx(["-admin-fields"])
    check openSub().get("admin_only") == nil
    check mgrApi.call(mgr, "POST", "/api/submissions/" & $s["id"].i & "/approve", j("""{"force":true}""")).status == 200
    check liveCustom() == custom(("Description", "Stop valve, feed water"), ("Size", "DN80"))

  test "on: a proposal by someone who is an admin now is approved as before":
    let body = newObj(@[("kks", newStr(K)), ("changes", newObj(@[("custom", custom(("Description", "Feed water stop valve"), ("Size", "DN80")))])),
                        ("base", newObj(@[("custom", liveCustom())]))])
    discard userNode.append("equipment", body, now())
    sync(userNode, mgrNode)
    check mgrApi.call(mgr, "POST", "/api/persons/" & ali.person, j("""{"role":"admin"}""")).status == 200
    setCoreUx(["admin-fields"])
    let s = openSub()
    check s.get("admin_only") == nil
    check mgrApi.call(mgr, "POST", "/api/submissions/" & $s["id"].i & "/approve").status == 200
    check liveCustom()[0]["v"].s == "Feed water stop valve"

suite "descriptions and valve types: the panel's view says who may edit":
  proc plant(): Model =
    result = Model()
    result.sheets = parseSheets(j("""[{"id":"a","name":"Sheet A","w":2000,"h":1000,"scale":2.0,"levels":3,"rot":0}]"""))
    result.baseTags = parseTags(j("""[
      {"id":"a:1","sheet":"a","kks":"11LAB70AA500","suffix":"","isa":null,"kind":"equipment","status":"auto","conf":1,
       "bbox":[200,100,240,120],"read":["11LAB70","AA500"],
       "symbol":{"type":"gate valve","actuator":"motor","nc":false,"conf":0.93,"bbox":[200,60,240,96]}}]"""))
    result.descriptions = parseDescriptions(j("""{"11LAB70AA500":{"text":"Feed water stop valve","basis":"a test"}}"""))
    result.state = j("""{"equipment":{}}""")
    result.merge()
  let m = plant()
  setup: setCoreUx(["-admin-fields"])        # (off: the earlier behaviour; "-name" turns a released switch off)
  teardown: setCoreUx([])

  test "off: every role may edit, nothing is locked":
    for role in ["", "user", "admin", "manager"]:
      let v = tagView(m, "a:1", role)
      check v["description"]["editable"].b and v["valve_type"]["editable"].b
      check v["locked_fields"].len == 0 and v["locked_why"].s == ""
    check tagView(m, "a:1")["description"]["confirm"] != nil

  test "on: a member (and someone not joined) may not; an admin and the manager may":
    setCoreUx(["admin-fields", "something-else"])
    for role in ["", "user"]:
      let v = tagView(m, "a:1", role)
      check not v["description"]["editable"].b and not v["valve_type"]["editable"].b
      check v["locked_fields"] == j("""["Description","Valve type"]""") and v["locked_why"].s == AdminFieldsWhy
    for role in ["admin", "manager"]:
      let v = tagView(m, "a:1", role)
      check v["description"]["editable"].b and v["valve_type"]["editable"].b and v["locked_fields"].len == 0
    setCoreUx(["-admin-fields", "something-else"])
    check tagView(m, "a:1", "user")["description"]["editable"].b

  test "released: on with no switches named, off only by -admin-fields":
    setCoreUx([])
    check adminFieldsOn() and not mayEditAdminFields("user") and mayEditAdminFields("admin")
    check not tagView(m, "a:1", "user")["description"]["editable"].b
    setCoreUx(["something-else"])
    check adminFieldsOn()
    setCoreUx(["admin-fields", "-admin-fields"])
    check not adminFieldsOn()

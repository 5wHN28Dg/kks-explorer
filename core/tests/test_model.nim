## model.nim + views.nim: what the screens show, on synthetic plant data (no plant data in the repository).
import std/[unittest, tables, strutils, sets]
import kks/[json, model, views, pathstore]

proc j(s: string): JNode = parseStrict(s)

proc sample(): Model =
  result = Model()
  result.sheets = parseSheets(j("""[{"id":"a","name":"Sheet A","w":2000,"h":1000,"scale":2.0,"levels":3,"rot":0,"notes":["markup"]}]"""))
  result.baseTags = parseTags(j("""[
    {"id":"a:1","sheet":"a","kks":"11LAB70","suffix":"","isa":null,"kind":"equipment","status":"auto","conf":0.9,"bbox":[100,100,140,120],"read":["11LAB70","AA500"]},
    {"id":"a:2","sheet":"a","kks":"11LAB70AA500","suffix":"","isa":null,"kind":"equipment","status":"auto","conf":0.9,"bbox":[200,100,240,120],"read":["11LAB70","AA500"]},
    {"id":"a:3","sheet":"a","kks":"11HAD70CT109","suffix":"R","isa":"TIAC","kind":"instrument","status":"auto","conf":1,"bbox":[300,100,330,160],"read":["TIAC","11HAD70CT109R"]},
    {"id":"a:4","sheet":"a","kks":null,"suffix":"","isa":null,"kind":"other","status":"review","conf":0.1,"bbox":[400,100,430,120],"read":["??","LAB7"]},
    {"id":"a:5","sheet":"a","kks":"11LAB70AA502","suffix":"","isa":null,"kind":"equipment","status":"auto","conf":0.9,"bbox":[500,100,540,120],"read":["",""]}]"""))
  result.kksTables = j("""{"systems":{"LAB":"Feed water piping system","HAD":"HP drum"},"components":{"AA":"Valve","CT":"Temperature measurement"},
    "isa_first":{"T":"Temperature"},"isa_next":{"I":"Indicate","A":"Alarm","C":"Control"},"blocks":{"11":"Block 1"}}""")
  result.locations = buildLocations(j("""{"entries":[{"kks":"LAB70AA500","level":"14.50m","cabinet":"C1","desc":"feed valve"},
                                                    {"kks":"LAB70AA500","level":"14.5 m","cabinet":"C1"}]}"""))
  result.procs = j("""[{"id":"1.1","title":"Start","path":["1 Intro"],"page":3,"steps":[{"n":1,"text":"Open the feed valve"}]}]""")
  result.state = j("""{"equipment":{"11LAB70AA500":{"floor":"3","notes":"leaks"}},
    "reviews":{"a:4":{"status":"confirmed","kks":"11LAB70AA503","suffix":"","isa":null},"a:5":{"status":"rejected"}},
    "photos":[{"id":"p1","kks":"11LAB70AA500","file":"x.jxl","caption":"c"}],
    "links":[{"proc":"1.1","step":1,"kks":"11LAB70AA500"}],
    "added_tags":[{"id":"00112233445566778899aabbccddeeff","sheet":"a","bbox":[600,100,640,120],"kks":"11LAB70AA504","suffix":"","isa":null,"kind":"equipment","note":""}]}""")
  result.merge()

suite "model":
  let m = sample()
  test "reviews override the reader; rejected tags go; added tags join":
    check m.tagById("a:4")[1].full == "11LAB70AA503"
    check m.tagById("a:4")[1].status == "confirmed"
    check not m.tagById("a:5")[0]
    check m.tagById("u:00112233445566778899aabbccddeeff")[1].status == "verified"
  test "decoding":
    let (ok, d) = m.decode(m.tagById("a:3")[1])
    check ok and d.sys == "HAD" and d.comp == "CT" and d.isa == "Temperature — Indicate, Alarm, Control"
    check not m.decode(m.tagById("a:1")[1])[0]
  test "photo coverage: equipment, tag plate, both, none (a caption starting Tag plate)":
    let c = sample()
    c.state["photos"].elems.add j("""{"id":"p2","kks":"11LAB70AA500","file":"y.jxl","caption":"Tag plate · north"}""")
    c.state["photos"].elems.add j("""{"id":"p3","kks":"11LAB70AA502","file":"z.jxl","caption":"Tag plate"}""")
    c.state["photos"].elems.add j("""{"id":"p4","kks":"11LAB70AA504","file":"w.jxl","caption":"the valve"}""")
    check c.photoCover("11LAB70AA500") == "both"
    let all = c.photoCovers
    for k in ["11LAB70AA500", "11LAB70AA502", "11LAB70AA504", "11LAB70AA503"]:
      check all.getOrDefault(k, "none") == c.photoCover(k)
    check c.photoCover("11LAB70AA502") == "plate"
    check c.photoCover("11LAB70AA504") == "equipment"
    check c.photoCover("11HAD70CT109R") == "none"
    check c.photoCover("") == "none"
    var seen: Table[string, string]
    for t in tagsView(c, "a").elems: seen[t["code"].s] = t["photos"].s
    check seen["11LAB70AA500"] == "both" and seen["11HAD70CT109R"] == "none"
    # the search's results carry the same word (each client draws its photo mark from it)
    var found: Table[string, string]
    for r in searchView(c, "11LAB70AA50").elems: found[r["code"].s] = r["photos"].s
    check found.len >= 2 and found["11LAB70AA500"] == "both" and found["11LAB70AA504"] == "equipment"
    for k, v in found: check v == c.photoCover(k)
    for r in searchView(c, "11HAD70CT109").elems: check r["photos"].s == "none"
  test "the location list: one elevation when the rows agree":
    check m.refLoc("LAB70AA500").elev == "14.5 m"
    check m.refLoc("LAB70AA500").cabinet == "C1"
  test "instrument points: beside the rows, never a conflict; other kinds left out":
    let c = sample()
    c.locations = buildLocations(j("""{"entries":[{"kks":"LAB70AA500","level":"14.50m","cabinet":"C1","desc":"feed valve"},
      {"kks":"LAB70AA500","kind":"point","elev_m":33,"grid":"K16 F08","desc":"tapping point at the drum","source":"Maker list","page":5},
      {"kks":"LAB70AA500","kind":"point","elev_m":12.5,"source":"Other list"},
      {"kks":"LAB70AA500","kind":"future","level":"99 m","cabinet":"X9"}]}"""))
    let rl = c.refLoc("LAB70AA500")
    check rl.rows.len == 1 and rl.points.len == 2
    check rl.elev == "14.5 m" and rl.cabinet == "C1"          # the points' 33 m and the unknown kind's 99 m don't count
    check rl.points[0].pointText == "33 m · grid K16 F08" and rl.points[0].pointSource == "Maker list, page 5"
    check rl.points[1].pointText == "12.5 m" and rl.points[1].pointSource == "Other list"
    let v = tagView(c, "a:2")
    check v["list_elev"].s == "14.5 m" and v["location_list"].elems.len == 1
    check v["instrument_points"].elems.len == 2
    check v["instrument_points"][0]["text"].s == "33 m · grid K16 F08"
    check v["instrument_points"][0]["desc"].s == "tapping point at the drum"
    check v["instrument_points"][0]["source"].s == "Maker list, page 5"
    check c.search("drum")[0].full == "11LAB70AA500"          # a point's description is searchable
    check pointText(j("""{"elev_m":"high"}""")) == ""     # not a number: no elevation
  test "instrument points: malformed entries, numbers, pages, the bare list, grid search":
    let c = sample()
    c.locations = buildLocations(j("""[5, null, ["x"], {"kks":"LAB70AA500","kind":1,"cabinet":"Y8"},
      {"kks":"LAB70AA500","level":"14 m","cabinet":"C1"},
      {"kks":"LAB70AA500","kind":"point","elev_m":33.0,"grid":"K16 F08","page":5.0,"source":"L"},
      {"kks":"LAB70AA500","kind":"point","page":2.5},
      {"kks":"LAB70AA500","kind":"point","elev_m":1e300,"page":1e300},
      {"kks":"LAB70AA500","kind":"point","elev_m":1e-7},{"kks":"LAB70AA500","kind":"point","elev_m":-0.0004},
      {"kks":"LAB70AA500","kind":"point","elev_m":12.3456}]"""))
    let rl = c.refLoc("LAB70AA500")
    check rl.rows.len == 1 and rl.cabinet == "C1"                 # the non-string kind is left out (Y8)
    check rl.points.len == 6
    check rl.points[3].pointText == "0 m" and rl.points[4].pointText == "0 m" and rl.points[5].pointText == "12.346 m"
    check rl.points[0].pointText == "33 m · grid K16 F08" and rl.points[0].pointSource == "L, page 5"
    check rl.points[1].pointText == "" and rl.points[1].pointSource == ""   # 2.5 is no page
    check rl.points[2].pointText == "" and rl.points[2].pointSource == ""   # out of range
    check c.search("k16")[0].full == "11LAB70AA500"                         # found by its grid
  test "search: exact codes first, without the unit, partial, by description":
    check m.search("11LAB70AA500")[0].id == "a:2"
    check m.search("LAB70AA500")[0].id == "a:2"
    check m.search("HAD70CT109R")[0].id == "a:3"
    check m.search("feed valve").len >= 1

suite "views":
  let m = sample()
  test "the panel":
    let v = tagView(m, "a:2")
    check v["decoded"]["sys_name"].s == "Feed water piping system"
    check v["equipment"]["floor"].s == "3"
    check v["photos"].elems.len == 1
    check v["procedures"][0]["title"].s == "Start"
    check v["list_elev"].s == "14.5 m"
    check v["box"][0].num == 100.0
  test "sheets, tags in points, review queue, procedures, floors":
    check sheetsView(m)[0]["tags"].i == 5
    check tagsView(m, "a")[0]["x0"].num == 50.0
    check reviewView(m).elems.len == 0
    check procView(m, "1.1")["links"][0]["tag"].s == "a:2"
    check floorsView(m)["3"].elems.len == 1
  test "who set each field and took each photo pass through from the state":
    let c = sample()
    c.state["photos"][0]["by_name"] = newStr("Ali User")
    c.state["equipment_by"] = j("""{"11LAB70AA500":{"floor":{"by":"ali","by_name":"Ali User","at":5,"submitted":4}}}""")
    let v = tagView(c, "a:2")
    check v["photos"][0]["by_name"].s == "Ali User"
    check v["equipment_by"]["floor"]["by_name"].s == "Ali User"
    check tagView(c, "a:3")["equipment_by"].len == 0
  test "descriptions: a draft until a person confirms it as the custom field Description":
    let c = sample()
    c.descriptions = parseDescriptions(j("""{"11LAB70AA500":{"text":" Isolates the feed water line ","basis":"P&ID 1"},
      "11HAD70CT109":"Drum temperature","11LAB70AA502":{"text":""},"bad":3}"""))
    check c.descriptions.len == 2
    let d = tagView(c, "a:2")["description"]
    check d["status"].s == "draft" and d["label"].s == "draft, unchecked"
    check d["text"].s == "Isolates the feed water line" and d["basis"].s == "P&ID 1"
    let pl = d["confirm"]["payload"]
    check d["confirm"]["kind"].s == "equipment" and pl["kks"].s == "11LAB70AA500"
    check pl["changes"]["custom"].len == 1 and pl["changes"]["custom"][0]["k"].s == "Description"
    check pl["base"]["custom"].len == 0
    # by the code without its suffix
    check tagView(c, "a:3")["description"]["text"].s == "Drum temperature"
    check tagView(c, "u:00112233445566778899aabbccddeeff")["description"].kind == jNull
    # confirmed: the custom field wins, with who confirmed it
    c.state["equipment"]["11LAB70AA500"]["custom"] = j("""[{"k":"Maker","v":"X"},{"k":"Description","v":"Feed water stop valve"}]""")
    c.state["equipment_by"] = j("""{"11LAB70AA500":{"custom:Description":{"by":"ali","by_name":"Ali User","at":9,"submitted":8}}}""")
    let e = tagView(c, "a:2")["description"]
    check e["status"].s == "confirmed" and e["text"].s == "Feed water stop valve" and e["by_name"].s == "Ali User"
    check e["draft_differs"].b and e.get("confirm") == nil
    # a draft confirmed on a code with other custom fields keeps them
    c.state["equipment"]["11LAB70AA500"]["custom"] = j("""[{"k":"Maker","v":"X"}]""")
    let f = tagView(c, "a:2")["description"]["confirm"]["payload"]
    check f["changes"]["custom"].len == 2 and f["base"]["custom"].len == 1
    check tagView(sample(), "a:2")["description"].kind == jNull
  test "descriptions: capped at what a custom field holds; a malformed file is skipped with a warning":
    let long = "x".repeat(2500)
    let d = parseDescriptions(j("{\"11LAB70AA500\":{\"text\":\"" & long & "\"}}"))
    check d["11LAB70AA500"]["text"].s.len == DescriptionMax
    var warned: seq[string]
    let bad = loadDescriptions("{\"11LAB70AA500\": {\"text\": \"a\",}", proc (m: string) = warned.add m)
    check bad.len == 0 and warned.len == 1 and "descriptions.json" in warned[0]
    check loadDescriptions("", nil).len == 0
    check loadDescriptions("""{"11LAB70AA500":"Stop valve"}""", nil)["11LAB70AA500"]["text"].s == "Stop valve"
  test "systems: block, system, subsystem, kind; each code once; search; undecoded codes apart":
    let v = systemsView(m)
    # a:2 11LAB70AA500, a:3 11HAD70CT109R, a:4 → 11LAB70AA503, added 11LAB70AA504; a:1 11LAB70 doesn't decode; a:5 rejected
    check v["total"].i == 5
    check v["blocks"].elems.len == 1 and v["blocks"][0]["blk"].s == "11" and v["blocks"][0]["blk_name"].s == "Block 1"
    let systems = v["blocks"][0]["systems"]
    check systems.elems.len == 2 and systems[0]["sys"].s == "HAD" and systems[1]["sys"].s == "LAB"
    let lab = systems[1]
    check lab["sys_name"].s == "Feed water piping system" and lab["count"].i == 3
    check lab["subsystems"][0]["code"].s == "LAB70"
    let valves = lab["subsystems"][0]["kinds"][0]
    check valves["comp"].s == "AA" and valves["comp_name"].s == "Valve"
    var codes: seq[string]
    for it in valves["items"].elems: codes.add it["code"].s
    check codes == @["11LAB70AA500", "11LAB70AA503", "11LAB70AA504"]
    check valves["items"][0]["desc"].s == "feed valve" and valves["items"][0]["photos"].s == "equipment"
    check v["other"].elems.len == 1 and v["other"][0]["code"].s == "11LAB70"
    check systemsView(m, "temperature")["total"].i == 1
    check systemsView(m, "feed lab70 valve")["total"].i == 3
    check systemsView(m, "had")["blocks"][0]["systems"].elems.len == 1
    check systemsView(m, "nothing like this")["total"].i == 0
  test "systems: a code on two sheets is listed once, with its count":
    let c = sample()
    c.baseTags.add parseTags(j("""[{"id":"b:1","sheet":"a","kks":"11LAB70AA500","suffix":"","isa":null,"kind":"equipment","status":"auto","conf":0.9,"bbox":[10,10,20,20],"read":["",""]}]"""))
    c.merge()
    let lab = systemsView(c)["blocks"][0]["systems"][1]
    check lab["subsystems"][0]["kinds"][0]["items"][0]["count"].i == 2
  test "coverage: per sheet, per system, totals":
    let v = coverageView(m)
    # tags left: a:1 11LAB70 (auto), a:2 AA500 (auto), a:3 CT109R (auto), a:4 → AA503 (confirmed), added AA504 (verified)
    let t = v["total"]
    check t["tags"].i == 5 and t["verified"].i == 2 and t["review"].i == 0 and t["marked"].i == 1
    check t["codes"].i == 5
    # photos: AA500 has an equipment photo (p1); the rest none
    check t["photos"]["equipment"].i == 1 and t["photos"]["none"].i == 4 and t["photos"]["both"].i == 0
    # places: AA500 from the location list and its floor; nothing else
    check t["located"].i == 1
    check v["sheets"].elems.len == 1 and v["sheets"][0]["name"].s == "Sheet A" and v["sheets"][0]["codes"].i == 5
    var names: seq[string]
    for s in v["systems"].elems: names.add s["sys"].s
    check names == @["", "HAD", "LAB"]      # "" = codes that don't decode (11LAB70)
    let lab = v["systems"][2]
    check lab["codes"].i == 3 and lab["verified"].i == 2 and lab["located"].i == 1 and lab.get("tags") == nil
  test "coverage: a code is checked when any of its tags is (auto on the first sheet, verified on a later one)":
    let c = sample()
    c.baseTags.add parseTags(j("""[{"id":"b:1","sheet":"a","kks":"11LAB70AA500","suffix":"","isa":null,"kind":"equipment","status":"verified","conf":1,"bbox":[10,10,20,20],"read":["",""]}]"""))
    c.merge()
    var lab: JNode
    for s in coverageView(c)["systems"].elems:
      if s["sys"].s == "LAB": lab = s
    check lab["codes"].i == 3 and lab["verified"].i == 3        # a:2 is auto, but b:1 checked 11LAB70AA500
  test "coverage: a place typed by a person counts":
    let c = sample()
    c.state["equipment"]["11LAB70AA504"] = j("""{"area":"pump house"}""")
    c.merge()
    check coverageView(c)["total"]["located"].i == 2
  test "coverage: a place is looked up per tag, not per code (a suffix typed into the code has another body)":
    # 11LAB70AA500 + R and 11LAB70AA500R are one code, but only the first is in the location list (LAB70AA500)
    let c = sample()
    c.baseTags.add parseTags(j("""[{"id":"b:1","sheet":"b","kks":"11LAB70AA500","suffix":"R","isa":null,"kind":"equipment","status":"auto","conf":1,"bbox":[10,10,20,20],"read":["",""]},
      {"id":"c:1","sheet":"c","kks":"11LAB70AA500R","suffix":"","isa":null,"kind":"equipment","status":"auto","conf":1,"bbox":[10,10,20,20],"read":["",""]}]"""))
    c.merge()
    let v = coverageView(c)
    var located: seq[(string, int64)]
    for s in v["sheets"].elems: located.add (s["id"].s, s["located"].i)
    check located == @[("a", 1'i64), ("b", 1'i64), ("c", 0'i64)]
    check v["total"]["located"].i == 2 and v["total"]["codes"].i == 6
  test "coverage percent: 100 only when all, 0 only when none, else to the nearest":
    check coveragePct(0, 300) == 0 and coveragePct(1, 300) == 1 and coveragePct(1, 200) == 1
    check coveragePct(199, 200) == 99 and coveragePct(299, 300) == 99 and coveragePct(200, 200) == 100
    check coveragePct(1, 3) == 33 and coveragePct(2, 3) == 67 and coveragePct(1, 8) == 13 and coveragePct(1, 2) == 50
    check coveragePct(3, 200) == 2 and coveragePct(197, 200) == 99   # halves round up (1.5 -> 2, 98.5 -> 99)
  test "the flat path store":
    var d = Drawing(width: 640, height: 320, gx: 1, gy: 1)
    d.styles.add Style(kind: Stroke, width: 64)
    d.paths.add pathstore.Path(style: 0, bbox: [0'i64, 0, 64, 64], cmdStart: 0, cmdCount: 2, ptStart: 0)
    d.ops = @[OpMove, OpLine]
    d.xy = @[0'i64, 0, 64, 64]
    d.cells = @[@[0'i32]]
    let f = flat(d)
    check f[0 ..< 4] == "KKF1"
    check f.len == 4 + 9 * 4 + 16 + 32 + 4 + 16 + 8 + 4

suite "links between sheets":
  proc linked(): Model =
    result = Model()
    result.sheets = parseSheets(j("""[
      {"id":"lp","name":"LP","w":2000,"h":1000,"scale":2.0,"levels":3,"rot":0,"notes":[],
       "links":[{"label":"C16","bbox":[100,200,142,242],"conf":1.0},{"label":"D2","bbox":[300,200,342,242],"conf":0.6},
                {"label":"S3","bbox":[500,200,542,242],"conf":1.0},{"label":"C47","bbox":[700,200,742,242],"conf":1.0},
                {"label":"C47","bbox":[900,200,942,242],"conf":1.0}]},
      {"id":"old","name":"Old sheet","w":1000,"h":500,"scale":1.0,"levels":2,"rot":0,"notes":[]},
      {"id":"cbd","name":"Drains","w":1000,"h":500,"scale":1.0,"levels":2,"rot":0,"notes":[],
       "links":[{"label":"C16","bbox":[10,20,31,41],"conf":1.0},{"label":"C47","bbox":[50,20,71,41],"conf":0.9},
                {"label":"bad"},{"label":"X1","bbox":[1,2,3]},7]},
      {"id":"fw","name":"FW","w":1000,"h":500,"scale":0.5,"levels":2,"rot":0,"notes":[],
       "links":[{"label":"D2","bbox":[100,100,110,110]}]}]"""))
    result.merge()
  let m = linked()
  test "parsed; a sheet without the field and broken entries are fine":
    check m.sheets[0].links.len == 5
    check m.sheets[1].links.len == 0
    check m.sheets[2].links.len == 2
    check m.sheets[3].links[0].conf == 1.0       # no conf: taken as read
    check sheetsView(m)[0]["links"].i == 5 and sheetsView(m)[1]["links"].i == 0
    check linksView(m, "old").elems.len == 0
    check linksView(m, "nope").elems.len == 0
  test "each connector with its targets on the other sheets, boxes in points":
    let v = linksView(m, "lp")
    check v.elems.len == 5
    check v[0]["label"].s == "C16" and v[0]["x0"].num == 50 and v[0]["y1"].num == 121
    check v[0]["targets"].elems.len == 1
    let t = v[0]["targets"][0]
    check t["sheet"].s == "cbd" and t["sheet_name"].s == "Drains" and not t["same_sheet"].b
    check t["x0"].num == 10 and t["y0"].num == 20 and t["x1"].num == 31 and t["y1"].num == 41
    check v[1]["label"].s == "D2" and v[1]["conf"].num == 0.6
    check v[1]["targets"][0]["sheet"].s == "fw" and v[1]["targets"][0]["x1"].num == 220    # fw: 0.5 px per point
    check v[2]["label"].s == "S3" and v[2]["targets"].elems.len == 0                      # the other end isn't here
  test "the same label twice on a sheet: the other sheet first, then the other circle on this one":
    let v = linksView(m, "lp")
    check v[3]["targets"].elems.len == 2
    check v[3]["targets"][0]["sheet"].s == "cbd"
    check v[3]["targets"][1]["sheet"].s == "lp" and v[3]["targets"][1]["same_sheet"].b and v[3]["targets"][1]["x0"].num == 450
    check v[4]["targets"][1]["x0"].num == 350
    let c = linksView(m, "cbd")
    check c[1]["targets"].elems.len == 2 and c[1]["targets"][0]["sheet"].s == "lp" and c[1]["targets"][1]["sheet"].s == "lp"
  test "untrusted sheets.json: links per sheet and targets per connector are capped (a label repeated everywhere)":
    var a = newSeq[string]()
    for i in 0 ..< 3000: a.add """{"label":"A1","bbox":[""" & $i & """,0,""" & $(i + 10) & """,10]}"""
    let big = Model()
    big.sheets = parseSheets(j("""[{"id":"x","name":"X","scale":1.0,"links":[""" & a.join(",") & """]},
                                   {"id":"y","name":"Y","scale":1.0,"links":[""" & a.join(",") & """]}]"""))
    check big.sheets[0].links.len == MaxLinksPerSheet and big.sheets[1].links.len == MaxLinksPerSheet
    let v = linksView(big, "x")
    check v.elems.len == MaxLinksPerSheet
    check v[0]["targets"].elems.len == MaxLinkTargets
    check v[0]["targets"][0]["sheet"].s == "y"          # the other sheet still comes first
  test "findLink: a connector kept across a reload is found by its label and box, gone gives -1":
    let v = linksView(m, "lp")
    check findLink(v, "C47", 450, 100) == 4
    check findLink(v, "C47", 350, 100) == 3
    check findLink(v, "C16", 450, 100) == -1
    check findLink(v, "Z9", 50, 100) == -1
  test "untrusted sheets.json: long labels, bad boxes and a huge sheet name don't get through":
    let big = Model()
    let longName = "Ä".repeat(150_000)       # 300 kB, 2-byte characters
    big.sheets = parseSheets(j("""[{"id":"x","name":"X","scale":2.0,"links":[
        {"label":"A1","bbox":[0,0,20,20]},
        {"label":"AAAAAAAAAAAAAAAAA","bbox":[0,0,20,20]},
        {"label":"A1","bbox":[0,0,1e12,1e12]},
        {"label":"A1","bbox":[20,20,0,0]},
        {"label":"A1","bbox":[1e308,0,1.7e308,20]},
        {"label":"A1","bbox":[0,0,200,201]}]},
      {"id":"y","name":"""" & longName & """","scale":1e-300,"links":[{"label":"A1","bbox":[1,1,2,2]}]},
      {"id":"z","name":"""" & longName & """","scale":2.0,"links":[{"label":"A1","bbox":[0,0,20,20]}]}]"""))
    check big.sheets[0].links.len == 1
    check big.sheets[1].links.len == 0       # 1 px is 1e300 points at that scale
    # an infinite conf (the reader turns 1e999 into Inf) is taken as read, so the view stays valid JSON
    let inf = Model()
    inf.sheets = parseSheets(j("""[{"id":"x","name":"X","links":[{"label":"B2","bbox":[0,0,20,20],"conf":1e999},
      {"label":"B2","bbox":[40,0,60,20],"conf":-1e999}]}]"""))
    check inf.sheets[0].links.len == 2 and inf.sheets[0].links[0].conf == 1.0 and inf.sheets[0].links[1].conf == 1.0
    check parseStrict(toText(linksView(inf, "x")))[0]["conf"].num == 1.0
    let v = linksView(big, "x")
    check v[0]["targets"].elems.len == 1
    let n = v[0]["targets"][0]["sheet_name"].s
    check n.len <= MaxTargetName and n.len >= MaxTargetName - 1 and n == "Ä".repeat(n.len div 2)

suite "sheet list filter":
  # an invented plant: Latin, accented and Arabic names, and tags of two systems
  proc plant(): Model =
    result = Model()
    result.sheets = parseSheets(j("""[
      {"id":"fw1","name":"Feed water pumps (1/2)","scale":2.0},
      {"id":"cw","name":"Circulating water","scale":2.0},
      {"id":"lab","name":"Laboratory sampling","scale":2.0},
      {"id":"rev","name":"Réchauffeur haute pression","scale":2.0},
      {"id":"ar1","name":"مضخات المياه","scale":2.0},
      {"id":"ar2","name":"صِمَامُ الأمان والتغذية","scale":2.0},
      {"id":"x9","name":"Condensate","scale":2.0}]"""))
    result.baseTags = parseTags(j("""[
      {"id":"t1","sheet":"cw","kks":"12LAB51AA301","kind":"equipment","status":"auto","conf":1,"bbox":[0,0,1,1]},
      {"id":"t2","sheet":"cw","kks":"12PAB51AP301","kind":"equipment","status":"review","conf":0.1,"bbox":[0,0,1,1]},
      {"id":"t3","sheet":"x9","kks":"12LCB10CP101","suffix":"R","isa":"PI","kind":"instrument","status":"auto","conf":1,"bbox":[0,0,1,1]},
      {"id":"t4","sheet":"x9","kks":"12LAB5","kind":"equipment","status":"auto","conf":1,"bbox":[0,0,1,1]},
      {"id":"t5","sheet":"lab","kks":"12LAB61AA302","kind":"equipment","status":"auto","conf":1,"bbox":[0,0,1,1]}]"""))
    result.merge()
  let m = plant()
  proc ids(q: string): seq[string] =
    for x in sheetsView(m, q).elems: result.add x["id"].s
  test "no query: every sheet in the plant's order, counts from merge":
    check ids("") == @["fw1", "cw", "lab", "rev", "ar1", "ar2", "x9"]
    check ids("   ") == ids("")
    let v = sheetsView(m)
    check v[1]["tags"].i == 2 and v[1]["review"].i == 1 and v[1]["via"].elems.len == 0
    check v[0]["tags"].i == 0
  test "every word, in the name or the id, any case":
    check ids("WATER") == @["fw1", "cw"]
    check ids("water feed") == @["fw1"]
    check ids("pumps 2") == @["fw1"]
    check ids("fw1") == @["fw1"]
    check ids("water nothing").len == 0
  test "a three-letter system code finds the sheets with its tags, after the name matches":
    check ids("lab") == @["lab", "cw"]          # "Laboratory" by name first; cw has 12LAB51AA301
    check sheetsView(m, "LAB")[1]["via"][0].s == "LAB"
    check sheetsView(m, "LAB")[0]["via"].elems.len == 0
    check ids("lcb") == @["x9"]                 # an instrument's code counts too
    check ids("pab water") == @["cw"]
    check ids("lab circulating") == @["cw"]
    check ids("ab") == @["lab"]                 # two letters: the name only
    check ids("lab5").len == 0                  # not a system code, and 12LAB5 doesn't decode
  test "accents and Arabic forms match their base letters":
    check ids("rechauffeur") == @["rev"]
    check ids("RÉCHAUFFEUR") == @["rev"]
    check ids("Réchauffeur") == @["rev"]   # decomposed
    check ids("الامان") == @["ar2"]              # أ → ا, harakat dropped
    check ids("صمام") == @["ar2"]
    check ids("المياة") == @["ar1"]              # ة → ه
    check ids("مضخـات") == @["ar1"]              # tatweel
  test "foldText":
    check foldText("ÀÉÎÕÜ ç Łódź") == "aeiou c lodz"
    check foldText("آإأٱ ى ة ٣٤ ۵") == "اااا ي ه 34 5"
    check foldText("Ж日") == "Ж日"
  test "the counts follow the tags after a review, without a per-sheet scan":
    let c = plant()
    c.state = j("""{"reviews":{"t1":{"status":"rejected"}}}""")
    c.merge()
    check c.sheetStats["cw"].tags == 1
    check "LAB" notin c.sheetStats["cw"].systems
    var got: seq[string]
    for x in sheetsView(c, "lab").elems: got.add x["id"].s
    check got == @["lab"]

## tests/web/sheets-vectors.json: an invented plant's sheets (Latin, accented, decomposed and Arabic names, ids that
## share words) and tags of several systems, queries (seeded, from fragments of the names, system codes and words that
## match nothing), core views.sheetsView's answer to each, and model.foldText of every character it treats apart, so
## tests/web/test_sheets.py can check systems.js KSys.fold / sheetIndex / sheetsView against the Nim core itself.
##   cd core && nim c -r --hints:off --path:src ../tests/web/make_sheets_vectors.nim > ../tests/web/sheets-vectors.json
import std/[random, strutils]
from std/unicode import Rune, `$`, runeLen, runeSubStr
import kks/[json, model, views]

var r = initRand(20261129)
let names = ["Feed water pumps (1/2)", "Feed water pumps (2/2)", "Circulating water", "Laboratory sampling",
  "Réchauffeur haute pression", "Réchauffeur basse pression", "ÆØÅ Ŀlobby Łódź", "مضخات المياه",
  "صِمَامُ الأمان والتغذية", "خزان المياة الرئيسى", "إمدادات آمنة ٣", "Condensate", "Gland steam (ST10 3/4)",
  "Lube oil — بئر الزيت", "", "   ", "Ünit 2 öl"]
let systems = ["LAB", "LAC", "PAB", "LCB", "MAV", "HAD"]
var sheets = newArr()
var tags = newArr()
var n = 0
for k, nm in names:
  var s = newObj(@[("id", newStr(if k mod 5 == 4: "st10-" & $k else: "s" & $k)), ("name", newStr(nm)), ("scale", newFloat(2))])
  sheets.elems.add s
  for i in 0 ..< r.rand(6):
    inc n
    let sys = r.sample(systems)
    let kks = case r.rand(5)
      of 0: "12" & sys & "5"                              # doesn't decode
      of 1: "1" & sys & "51AA301"                          # one digit short
      of 2: "12" & sys.toLowerAscii & "51AA301"            # lower case
      else: "12" & sys & $(10 + r.rand(89)) & r.sample(["AA", "CP", "CT", "AP"]) & $(100 + r.rand(899))
    tags.elems.add newObj(@[("id", newStr("t" & $n)), ("sheet", s["id"]), ("kks", newStr(kks)),
      ("kind", newStr("equipment")), ("status", newStr(r.sample(["auto", "review", "verified"]))), ("conf", newFloat(1)),
      ("bbox", newArr(@[newFloat(0), newFloat(0), newFloat(1), newFloat(1)]))])
# a tag of a sheet that isn't in the list
tags.elems.add newObj(@[("id", newStr("t0")), ("sheet", newStr("gone")), ("kks", newStr("12LAB51AA301")),
  ("kind", newStr("equipment")), ("status", newStr("auto")), ("conf", newFloat(1)), ("bbox", newArr(@[newFloat(0), newFloat(0), newFloat(1), newFloat(1)]))])
let m = Model()
m.sheets = parseSheets(sheets)
m.baseTags = parseTags(tags)
m.merge()
var queries = @["", " ", "water", "WATER feed", "feed  2/2", "lab", "LAB", "lab water", "pab", "lcb lab", "mav",
  "xyz", "la", "lab5", "rechauffeur", "RÉCHAUFFEUR", "réchauffeur", "pression basse", "الامان", "صمام",
  "المياه", "الرئيسي", "امدادات امنه 3", "إمدادات ٣", "الزيت oil", "aeo", "lodz", "LŁÓDŹ", "st10", "st10-4",
  "unit 2 ol", "\t", "(1/2)", "s1", "gone", "had pab", "مضخـات", "Ǎ", "x́", "ً"]
for i in 0 ..< 40:          # fragments of the names and ids, and system codes, in random case
  var q = ""
  for w in 0 .. r.rand(2):
    let src = case r.rand(2)
      of 0: r.sample(names)
      of 1: r.sample(systems)
      else: "s" & $r.rand(20)
    if src.len == 0: continue
    let a = r.rand(src.runeLen - 1)
    var piece = src.runeSubStr(a, 1 + r.rand(5))     # whole characters (a JS string can't hold half of one)
    if r.rand(1) == 0: piece = piece.toUpperAscii
    q.add (if w > 0: " " else: "") & piece
  queries.add q
var cases = newArr()
for q in queries:
  var want = newArr()
  for x in sheetsView(m, q).elems:
    want.elems.add newObj(@[("id", x["id"]), ("name", x["name"]), ("tags", x["tags"]), ("review", x["review"]), ("via", x["via"])])
  cases.elems.add newObj(@[("q", newStr(q)), ("want", want)])
var folds = newArr()
var texts = @["", "ABCxyz019 !~", "ÀÉÎÕÜ ç Łódź", "آإأٱ ى ة ٣٤ ۵", "Ж日ß", "àͯͰb", "يًٟ٠ٰـ"]
for c in 0x00C0 .. 0x017F: texts.add $Rune(c)   # every Latin-1 Supplement and Latin Extended-A letter
for c in 0x0600 .. 0x06FF: texts.add $Rune(c)                  # the whole Arabic block
for t in texts: folds.elems.add newObj(@[("s", newStr(t)), ("want", newStr(foldText(t)))])
echo toText(newObj(@[("sheets", sheets), ("tags", tags), ("cases", cases), ("folds", folds)]))

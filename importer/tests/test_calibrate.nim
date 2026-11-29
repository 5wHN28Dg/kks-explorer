## The glyph reader's single cells and the calibration tool (calibrate.nim, kks_calibrate.nim) on a synthetic page:
## boxes with invented codes drawn in strokes. No plant data.
##
## The characters are the Hershey Sans 1-stroke (Hershey Simplex) glyphs, condensed like the drawings' SHX font.
## The Hershey Fonts were originally created by Dr. A. V. Hershey while working at the U. S. National Bureau of
## Standards. The format of the Font data in this distribution was originally created by James Hurt, Cognition, Inc.
## (glyph data via Inkscape's svg_fonts/HersheySans1.svg, Windell H. Oskay; the Hershey Fonts' use restriction asks
## for this acknowledgement.)
import std/[os, strutils, unittest]
import kks/gz
import kksi/[mupdf, fontlib, reader, textlines, extract, calibrate]

const Glyphs = currentSourcePath().parentDir.parentDir / "fontlib.kgl"

const Hershey = [
  ('A', 567, "M 378 662 L 126 0 M 378 662 L 630 0 M 220 220 L 536 220"),
  ('C', 662, "M 662 504 L 630 567 L 567 630 L 504 662 L 378 662 L 315 630 L 252 567 L 220 504 L 189 410 L 189 252 L 220 158 L 252 94.5 L 315 31.5 L 378 0 L 504 0 L 567 31.5 L 630 94.5 L 662 158"),
  ('D', 662, "M 220 662 L 220 0 M 220 662 L 441 662 L 536 630 L 598 567 L 630 504 L 662 410 L 662 252 L 630 158 L 598 94.5 L 536 31.5 L 441 0 L 220 0"),
  ('1', 630, "M 284 536 L 346 567 L 441 662 L 441 0"),
  ('2', 630, "M 220 504 L 220 536 L 252 598 L 284 630 L 346 662 L 472 662 L 536 630 L 567 598 L 598 536 L 598 472 L 567 410 L 504 315 L 189 0 L 630 0"),
  ('3', 630, "M 252 662 L 598 662 L 410 410 L 504 410 L 567 378 L 598 346 L 630 252 L 630 189 L 598 94.5 L 536 31.5 L 441 0 L 346 0 L 252 31.5 L 220 63 L 189 126"),
  ('6', 630, "M 598 567 L 567 630 L 472 662 L 410 662 L 315 630 L 252 536 L 220 378 L 220 220 L 252 94.5 L 315 31.5 L 410 0 L 441 0 L 536 31.5 L 598 94.5 L 630 189 L 630 220 L 598 315 L 536 378 L 441 410 L 410 410 L 315 378 L 252 315 L 220 220"),
  ('8', 630, "M 346 662 L 252 630 L 220 567 L 220 504 L 252 441 L 315 410 L 441 378 L 536 346 L 598 284 L 630 220 L 630 126 L 598 63 L 567 31.5 L 472 0 L 346 0 L 252 31.5 L 220 63 L 189 126 L 189 220 L 220 284 L 284 346 L 378 378 L 504 410 L 567 441 L 598 504 L 598 567 L 567 630 L 472 662 L 346 662"),
  ('9', 630, "M 598 441 L 567 346 L 504 284 L 410 252 L 378 252 L 284 284 L 220 346 L 189 441 L 189 472 L 220 567 L 284 630 L 378 662 L 410 662 L 504 630 L 567 567 L 598 441 L 598 284 L 567 126 L 504 31.5 L 410 0 L 346 0 L 252 31.5 L 220 94.5"),
  ('0', 630, "M 378 662 L 284 630 L 220 536 L 189 378 L 189 284 L 220 126 L 284 31.5 L 378 0 L 441 0 L 536 31.5 L 598 126 L 630 284 L 630 378 L 598 536 L 536 630 L 441 662 L 378 662")]

const
  Cap = 5.3            ## cap height, pt (the small instrument bubbles)
  Squeeze = 0.62       ## the SHX font is narrower than Hershey's

type Turn = enum up, left, right   ## text upright, or turned (reading bottom-to-top / top-to-bottom)

proc text(s: string, cx, cy: float, turn: Turn, track = 0.0): string =
  ## PDF content: each character one stroked path, centred on (cx, cy); PDF y points up
  let k = Cap / 662.0
  var adv = 0.0
  for c in s:
    for g in Hershey:
      if g[0] == c: adv += float(g[1]) * k * Squeeze
  var x = -adv / 2
  for c in s:
    for g in Hershey:
      if g[0] != c: continue
      let toks = g[2].splitWhitespace
      var i = 0
      while i < toks.len:
        let op = toks[i]
        let gx = x + (parseFloat(toks[i + 1]) - 160) * k * Squeeze
        let gy = parseFloat(toks[i + 2]) * k - Cap / 2
        let (px, py) = case turn
          of up: (cx + gx, cy + gy)
          of left: (cx - gy, cy + gx)     # baseline running up the page
          of right: (cx + gy, cy - gx)    # baseline running down the page
        result.add formatFloat(px, ffDecimal, 3) & " " & formatFloat(py, ffDecimal, 3) & (if op == "M": " m\n" else: " l\n")
        i += 3
      result.add "S\n"
      x += float(g[1]) * k * Squeeze + track

proc box(x0, y0, x1, y1: float): string =
  formatFloat(x0, ffDecimal, 3) & " " & formatFloat(y0, ffDecimal, 3) & " " & formatFloat(x1 - x0, ffDecimal, 3) & " " &
    formatFloat(y1 - y0, ffDecimal, 3) & " re S\n"

proc writePdf(path, content: string, w = 400, h = 200) =
  var objs = @["<< /Type /Catalog /Pages 2 0 R >>",
               "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
               "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 " & $w & " " & $h & "] /Contents 4 0 R >>",
               "<< /Length " & $content.len & " >>\nstream\n" & content & "endstream"]
  var s = "%PDF-1.4\n"
  var offs: seq[int]
  for i, o in objs:
    offs.add s.len
    s.add $(i + 1) & " 0 obj\n" & o & "\nendobj\n"
  let xref = s.len
  s.add "xref\n0 " & $(objs.len + 1) & "\n0000000000 65535 f \n"
  for o in offs: s.add align($o, 10, '0') & " 00000 n \n"
  s.add "trailer\n<< /Size " & $(objs.len + 1) & " /Root 1 0 R >>\nstartxref\n" & $xref & "\n%%EOF\n"
  writeFile(path, s)

const H = 200.0      ## page height: PDF y runs up, the reader's boxes run down

proc down(x0, y0, x1, y1: float): array[4, float] = [x0, H - y1, x1, H - y0]

suite "the glyph library file":
  test "save and load give the library back, the same bytes every time (gzip level 9, mtime 0)":
    let lib = loadGlyphLib(Glyphs)
    let raw = gunzip(readFile(Glyphs), 64 shl 20)
    check encodeGlyphLib(lib) == raw            # the encoder is loadGlyphLib's inverse on the real library
    var small = GlyphLib(n: 2, x: lib.x[0 ..< 2 * Dim], y: @["A", ""])
    let dir = getTempDir() / "kksimp"
    createDir(dir)
    saveGlyphLib(small, dir / "a.kgl")
    saveGlyphLib(small, dir / "b.kgl")
    let a = readFile(dir / "a.kgl")
    check a == readFile(dir / "b.kgl")
    check a[4 ..< 8] == "\0\0\0\0"             # gzip mtime
    let back = loadGlyphLib(dir / "a.kgl")
    check back.n == 2 and back.y == small.y and back.x == small.x

suite "near misses":
  test "a reading that would be a tag with a look-alike swapped into its place":
    let it = nearTag("AC", "21A6D33CA109")
    check it.kind == "instrument" and it.kks == "21AGD33CA109" and it.isa == "AC"
    check "6 is G" in it.note
    let e = nearTag("21A6D33", "CA109")          # an equipment box: 6 in a letter's place of the system part
    check e.kind == "equipment" and e.kks == "21AGD33CA109"
  test "a tag, or a reading no swap makes a tag, is not a near miss; a partly read code is":
    check nearTag("AC", "21ACD33CA109").kind == "other"     # already a tag
    check nearTag("21ACD33", "CA1O9").kind == "other"       # O in a digit's place: interpret reads it as 0 already
    check nearTag("AC", "1230").kind == "other"
    check nearTag("", "").kind == "other"
    check nearTag("", "0ACD21").kind == "suspect"
    let g = nearTag("21ACD33", "CA1G9")         # a suspect reading that a swap makes a tag gets the code
    check g.kind == "equipment" and g.kks == "21ACD33CA169"

suite "single cells on a page":
  init()
  let dir = getTempDir() / "kksimp"
  createDir(dir)
  let pdf = dir / "singles.pdf"
  var c = "0.35 w 1 J 1 j\n"
  # three bubbles without a divider (one closed cell each, function letters over the code)
  c.add box(20, 150, 80, 172) & text("AC", 50, 166, up) & text("21ACD33CA109", 50, 155.5, up)    # a tag
  c.add box(120, 150, 180, 172) & text("AC", 150, 166, up) & text("21A6D33CA108", 150, 155.5, up) # 6 where G goes
  c.add box(220, 150, 280, 172) & text("AC", 250, 166, up) & text("1230", 250, 155.5, up)         # not a tag
  # a paired equipment box: system part over component part
  c.add box(40, 60, 80, 72) & box(40, 48, 80, 60) & text("21ACD33", 60, 66, up) & text("CA109", 60, 54, up)
  writePdf(pdf, c)
  let lib = loadGlyphLib(Glyphs)
  var rd = Reader(lib: lib)
  let doc = rotatedCopy(pdf, 0)
  let tags = extract(rd, doc, loadPaths(doc))

  proc at(b: array[4, float]): seq[Tag] =
    for t in tags:
      if t.status != "ignore" and abs(t.bbox[0] - b[0]) < 1 and abs(t.bbox[1] - b[1]) < 1: result.add t

  test "a single cell that reads as a tag is read automatically":
    let t = at(down(20, 150, 80, 172))
    check t.len == 1
    check t[0].status == "auto" and t[0].interp.kks == "21ACD33CA109" and t[0].id.startsWith("s")
  test "a single cell that only nearly reads as a tag goes to review with the code it would be":
    # before the fix it was dropped: no tag at all here
    let t = at(down(120, 150, 180, 172))
    check t.len == 1
    check t[0].id.startsWith("s")
    check t[0].status == "review" and t[0].conf <= 0.25
    check t[0].interp.kks == "21AGD33CA108" and t[0].interp.isa == "AC"
    check t[0].bottom == "21A6D33CA108"
  test "any other single cell is still left out":
    check at(down(220, 150, 280, 172)).len == 0
  test "the paired box is read":
    let t = at(down(40, 48, 80, 72))
    check t.len == 1 and t[0].interp.kks == "21ACD33CA109"

  test "calibration: a confirmed code's characters the library got wrong become samples, once":
    # a person confirmed the paired box as 21ACD33CA709: the drawn 1 is (for this test) a 7
    let box = down(40, 48, 80, 72)
    let conf = @[Confirmed(bbox: box, top: "21ACD33", bottom: "CA709")]
    let sh = detect(doc)
    let got = rd.collect(sh, conf)
    check got.len == 1
    check got[0].label == "7" and got[0].was == "1" and got[0].v.len == Dim
    check rd.collect(sh, conf, labels = "Q").len == 0          # only the characters asked for
    check rd.collect(sh, @[Confirmed(bbox: box, top: "21ACD33", bottom: "CA7090")]).len == 0   # length differs
    check rd.collect(sh, @[Confirmed(bbox: box, top: "21ACD33", bottom: "CA777")]).len == 0    # 3 wrong: not used
    check rd.collect(sh, @[Confirmed(bbox: box, top: "21AGD33", bottom: "CA109")]).len == 0    # C/G: the rule decides
    check rd.collect(sh, @[Confirmed(bbox: [0.0, 0.0, 400.0, 200.0], top: "21ACD33", bottom: "CA709")]).len == 0  # not this box
    var lib2 = lib
    check lib2.append(got) == 1
    check lib2.n == lib.n + 1 and lib2.y[^1] == "7"
    check lib2.append(got) == 0                                # a second run adds nothing
    var bad = got
    bad[0].label = "Q"
    expect GlyphLibError: discard lib2.append(bad)             # the same glyph under another label
    saveGlyphLib(lib2, dir / "calibrated.kgl")
    let back = loadGlyphLib(dir / "calibrated.kgl")
    check back.n == lib2.n and back.y[^1] == "7" and back.x[^Dim .. ^1] == got[0].v
    # the calibrated library reads the box as confirmed: nothing left to learn, and the old code now reads "wrong"
    var rd2 = Reader(lib: back)
    check rd2.collect(sh, conf).len == 0
    let now = rd2.collect(sh, @[Confirmed(bbox: box, top: "21ACD33", bottom: "CA109")])
    check now.len == 1 and now[0].was == "7" and now[0].label == "1"

  test "halves of a confirmed tag":
    check halves("instrument", "AC", "21ACD33CA109", "") == ("AC", "21ACD33CA109")
    check halves("instrument", "", "21ACD33CA109", "R") == ("", "21ACD33CA109R")
    check halves("equipment", "", "21ACD33CA109", "") == ("21ACD33", "CA109")
  doc.close()

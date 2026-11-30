## Calibration: new glyph samples for the library (docs/GLYPHLIB.md) from tags a person confirmed. For each confirmed
## tag that sits on a paired box, both halves are read again with the library as it is; where the reading has exactly
## as many characters as the confirmed code (each glyph one character, noise skipped) and at most MaxWrong of them are
## wrong, every character the library got wrong becomes a sample of the confirmed character, except between two
## characters classify's own rules choose from (C/G, B/8, 0/D/Q), where a sample would change nothing. Nothing else is
## learnt and no rule is added: the reader just has more labelled examples to compare with (CLAUDE.md: prefer labelled
## samples over new rules).

import std/[strutils]
import imgops, fontlib, reader

type
  Confirmed* = object
    bbox*: array[4, float]       ## in the cells' frame: PDF points of the turned page (extract's Tag.bbox)
    top*, bottom*: string        ## the two halves as the person confirmed them
  Sample* = object
    v*: seq[float32]             ## the glyph as norm() makes it
    label*: string               ## the confirmed character
    was*: string                 ## what the library read
    code*: string                ## the confirmed halves, "top / bottom" (for the report)

proc halves*(kind, isa, kks, suffix: string): (string, string) =
  ## The two halves of a confirmed tag as the drawing prints them: an instrument's function letters over its code,
  ## an equipment code's system part (7 characters) over its component part.
  let code = kks & suffix
  if kind == "instrument": (isa, code)
  elif code.len > 7: (code[0 ..< 7], code[7 .. ^1])
  else: ("", "")

proc covers(a, b: array[4, float]): bool =
  ## b covers at least 80 % of a's width and height
  let ox = min(a[2], b[2]) - max(a[0], b[0])
  let oy = min(a[3], b[3]) - max(a[1], b[1])
  ox > 0.8 * (a[2] - a[0]) and oy > 0.8 * (a[3] - a[1])

proc sameBox(a, b: array[4, float]): bool = covers(a, b) and covers(b, a)

const
  MaxWrong* = 2   ## a reading with more wrong characters than this is not used: a box read the other way round, a
                  ## code a person corrected from a drawing error, or the wrong box
  Families = ["CG", "B8", "0DQ"]   ## classify's own rules choose within these: a sample can't change that choice

proc ruleDecides(a, b: char): bool =
  for f in Families:
    if a in f and b in f: return true

proc collect*(r: var Reader, sh: Sheet, confirmed: seq[Confirmed], labels = ""): seq[Sample] =
  ## The samples on one sheet, in the order of its boxes and characters (deterministic). `labels`, when given, keeps
  ## only samples of those characters.
  var cap: seq[(Bits, int, Glyph)]
  let saved = r.trace.onGlyph
  r.trace.onGlyph = proc (sub: Bits, hc: int, g: Glyph) = cap.add((sub, hc, g))
  defer: r.trace.onGlyph = saved
  let k = sh.k
  proc readHalf(r: var Reader, im, mask: imgops.Gray): (string, seq[(Bits, int, Glyph)], bool) =
    cap.setLen(0)
    let (s, _) = r.read(im, mask)
    var kept: seq[(Bits, int, Glyph)]
    for c in cap:
      if c[2].label.len > 1: return (s, kept, false)    # a glyph of several characters: no 1:1 alignment
      if c[2].label.len == 1: kept.add c
    (s, kept, true)
  for p in pairCells(sh.cells):
    let a = sh.cells[p.a]
    let b = sh.cells[p.b]
    let bb = [float(min(a.x, b.x)) / k, float(min(a.y, b.y)) / k, float(max(a.x + a.w, b.x + b.w)) / k,
              float(max(a.y + a.h, b.y + b.h)) / k]
    var wi = -1
    for i in 0 ..< confirmed.len:
      if sameBox(bb, confirmed[i].bbox): wi = i
    if wi < 0 or confirmed[wi].top.len + confirmed[wi].bottom.len == 0: continue
    let want = confirmed[wi]
    # the way readSheet reads the box, and for a vertical box also the other way round (text running down)
    var ways = @[(a, b, false)]
    if p.o == 'v': ways.add (b, a, true)
    for (c1, c2, ccw) in ways:
      var got: seq[Sample]
      var ok = true
      var wrong = 0
      for (cell, exp) in [(c1, want.top), (c2, want.bottom)]:
        let (im, m) = sh.cellImage(cell, p.o, ccw)
        let (s, glyphs, aligned) = r.readHalf(im, m)
        if not aligned or s.len != exp.len or glyphs.len != exp.len:
          ok = false
          break
        for i in 0 ..< exp.len:
          if s[i] == exp[i]: continue
          inc wrong
          if (labels.len == 0 or exp[i] in labels) and not ruleDecides(s[i], exp[i]):
            got.add Sample(v: norm(glyphs[i][0], glyphs[i][1]), label: $exp[i], was: $s[i],
                           code: want.top & " / " & want.bottom)
      if ok and wrong <= MaxWrong:
        result.add got
        break

proc append*(lib: var GlyphLib, samples: seq[Sample]): int =
  ## Adds the samples the library doesn't hold yet (so a second run adds nothing) and returns how many it added. An
  ## exact copy of a library glyph that carries another label is refused: identical vectors always carry the same
  ## label (docs/GLYPHLIB.md).
  for s in samples:
    doAssert s.v.len == Dim
    var dup = false
    for i in 0 ..< lib.n:
      if equalMem(unsafeAddr lib.x[i * Dim], unsafeAddr s.v[0], Dim * sizeof(float32)):
        if lib.y[i] != s.label:
          raise newException(GlyphLibError, "a sample of " & s.label & " (from " & s.code &
                             ") is identical to a library glyph labelled " & lib.y[i].escape)
        dup = true
        break
    if dup: continue
    lib.x.add s.v
    lib.y.add s.label
    inc lib.n
    inc result

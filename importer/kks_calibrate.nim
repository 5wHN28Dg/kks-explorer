## kks-calibrate: add glyph samples to the glyph library (docs/GLYPHLIB.md) from tags a person confirmed.
##
##   kks-calibrate --data-dir DIR --sheet ID [--sheet ID ...] --labels CHARS [--glyphs IN.kgl] --out OUT.kgl
##
## Reads DIR/sheets.json (each sheet's turn and scale), DIR/tags.json and DIR/sheets/<ID>.pdf. For every tag on those
## sheets whose status in tags.json is "verified" (set when a person triages an import; confirmations made in the apps
## live in the log and are not used) and that sits on a paired box, the box is read again with the
## library IN; where the reading has as many characters as the confirmed code, each character read wrong is added to
## the library as a sample of the confirmed one (calibrate.nim). --labels (required) keeps only samples of those
## characters (e.g. --labels G): a code a person corrected because the drawing itself is wrong would otherwise teach a
## wrong character. OUT is written deterministically (gzip level 9, mtime 0); a sample the library already holds is
## not added again, so running the tool twice changes nothing. The report lists every sample: check it, then run the
## reader's regression on every sheet (importer/README "Changing the glyph library") before using OUT.

import std/[os, parseopt]
import kks/json
import kksi/[mupdf, fontlib, reader, calibrate]

const RepoGlyphs = currentSourcePath().parentDir / "fontlib.kgl"

proc die(s: string) {.noreturn.} =
  stderr.writeLine s
  quit 1

proc str(n: JNode, key: string): string =
  let v = n.get(key)
  if v != nil and v.kind == jStr: v.s else: ""

proc num(n: JNode): float =
  case n.kind
  of jInt: float(n.i)
  of jFloat: n.f
  else: die "tags.json: a bbox value is not a number"

when isMainModule:
  var dataDir, glyphs, outPath, labels: string
  var sheetIds: seq[string]
  var p = initOptParser(commandLineParams(), shortNoVal = {'h'}, longNoVal = @["help"])
  for kind, key, val in p.getopt():
    case kind
    of cmdLongOption, cmdShortOption:
      case key
      of "data-dir": dataDir = val
      of "sheet": sheetIds.add val
      of "labels": labels = val
      of "glyphs": glyphs = val
      of "out": outPath = val
      of "help", "h": die "kks-calibrate --data-dir DIR --sheet ID [--sheet ID ...] --labels CHARS [--glyphs IN.kgl] --out OUT.kgl"
      else: die "kks-calibrate: unknown option --" & key
    else: die "kks-calibrate: unexpected argument " & key
  if dataDir.len == 0 or sheetIds.len == 0 or outPath.len == 0 or labels.len == 0:
    die "kks-calibrate --data-dir DIR --sheet ID [--sheet ID ...] --labels CHARS [--glyphs IN.kgl] --out OUT.kgl"
  for c in labels:
    if c notin {'A' .. 'Z', '0' .. '9'}: die "kks-calibrate: --labels takes letters A-Z and digits only"
  if glyphs.len == 0: glyphs = RepoGlyphs
  if absolutePath(outPath) == absolutePath(glyphs): die "kks-calibrate: --out must not be the library it reads"
  init()
  var lib = loadGlyphLib(glyphs)
  let n0 = lib.n
  let sheets = parseStrict(readFile(dataDir / "sheets.json"), 4096)
  let tj = parseStrict(readFile(dataDir / "tags.json"), 4096)
  let tags = if tj.kind == jObj: tj["tags"] else: tj
  var r = Reader(lib: lib)
  var all: seq[Sample]
  for sid in sheetIds:
    var rot = -1
    var scale = 0.0
    for s in sheets.elems:
      if s.str("id") == sid:
        let rn = s.get("rot")
        if rn == nil or rn.kind != jInt or rn.i notin [0'i64, 90, 180, 270]:
          die "sheets.json: sheet " & sid & " has no rot of 0, 90, 180 or 270"
        rot = int(rn.i)
        let sn = s.get("scale")
        if sn == nil or sn.kind notin {jInt, jFloat}: die "sheets.json: sheet " & sid & " has no numeric scale"
        scale = num(sn)
    if rot < 0 or scale <= 0: die "kks-calibrate: no sheet " & sid & " in sheets.json"
    var conf: seq[Confirmed]
    for t in tags.elems:
      if t.str("sheet") != sid or t.str("status") != "verified": continue
      let (top, bottom) = halves(t.str("kind"), t.str("isa"), t.str("kks"), t.str("suffix"))
      let bn = t.get("bbox")
      if bn == nil or bn.kind != jArr or bn.elems.len != 4: die "tags.json: tag " & t.str("id") & " has no bbox of 4 numbers"
      let b = bn.elems
      conf.add Confirmed(bbox: [num(b[0]) / scale, num(b[1]) / scale, num(b[2]) / scale, num(b[3]) / scale],
                         top: top, bottom: bottom)
    let doc = rotatedCopy(dataDir / "sheets" / (sid & ".pdf"), rot)
    let sh = detect(doc)
    let got = r.collect(sh, conf, labels)
    echo sid, ": ", conf.len, " confirmed tags, ", got.len, " samples"
    for s in got: echo "  ", s.was, " -> ", s.label, "   (", s.code, ")"
    all.add got
    doc.close()
  let added = lib.append(all)
  saveGlyphLib(lib, outPath)
  echo "added ", added, " glyphs (", all.len - added, " already in the library): ", n0, " -> ", lib.n, ", written to ",
       outPath

# kks-import: the drawing importer in Nim (M6 phase 4, decision 0026)

This adds a P&ID to the plant data:
- it reads the KKS tags with the glyph reader;
- it writes the path store (`.kkp`), the overview pyramid and the source PDF;
- it updates `sheets.json` and `tags.json`.

It replaced the old Python importer (`import_sheet.py` + `extractor/`, removed with the old app on 2026-10-03; in git
history) and **read exactly what that importer read**. That was the gate of decision 0026, met on 2026-10-01.

    kks-import DRAWING.pdf "Display name" [SHEET_ID] [--rotate auto|0|90|180|270] [--replace]
               [--data-dir plant-data] [--glyphs importer/fontlib.kgl] [--effort 7] [--legend auto|hrsg|none]
               [--reader auto|glyphs|text] [--unit UNIT]

The last output line is `RESULT {json}` (with `links`: the connectors found). Formats: docs/PATHSTORE.md (the files), docs/GLYPHLIB.md (the glyph
library).

## Tags from the text layer (`src/kksi/textlayer.nim`, 2026-11-14)

Some P&IDs carry their tags as real PDF text (CAD exports with fonts), not as loose strokes. When page 1's text layer
holds tags the importer takes them from it and skips the glyph reader; a drawing without one (every AutoCAD plot so far)
goes the glyph reader's way exactly as before. In `auto` mode the text wins only when its tags × 10 reach the number of
text lines the strokes draw (`textlines.score`, as for orientation): a stroke drawing with a code in a real-text stamp
or note stays with the glyph reader. A text layer past a limit, or one MuPDF can't read, also leaves the drawing to the
glyph reader (with a line in the log). The log says which (`Reading the tags from the
drawing's text layer (N found)`), and `RESULT` has `"reader": "text"` or `"glyphs"`. `--reader glyphs` reads the
strokes even when there is text; `--reader text` refuses a drawing whose text holds no tag. The outputs are the same
files as the glyph reader's (`.kkp`, overview pyramid, sheets.json, tags.json, connectors and valve types as usual).

- **Characters:** MuPDF's structured text of the page without its annotations (like the glyph reader), with no
  spaces made up; only drawn text (not an invisible OCR layer) on the page. A line splits into runs where the gap between two characters is wider than 0.6 × the font size (a
  pipe's code and the class letter printed beside it); ordinary spaces stay inside a run, so a code inside a sentence
  ("see … on sheet 2") is never a tag. Slanted text is skipped.
- **Pairs:** a run that is a system code (`DDLLLDD`) pairs with the run on the next line in its own reading direction
  (gap less than one line height, similar font size, more than half its width under the system code) that is a
  component code (`LLDDD` and a suffix the KKS grammar allows). Nearest pairs first (each system code keeps its 4
  nearest candidates); each run is used once. A run that
  is a whole code on its own is a tag too, also when printed with spaces between its parts (`10 LAB70 AA101`: a run
  that is nothing but the code). System or component codes left without a partner are counted in the log, not kept.
- **Instrument letters:** 1–6 capitals on the line just above the system code (at least 80 % of their width over it)
  make the tag an instrument, only when its component is a measurement (`C…`). The drawings this was built on write
  other words above valves too (normally open/closed marks, signal names): those never become letters.
- **The grammar** is the glyph reader's (`fontlib.matchFull`, the same patterns), without its reading corrections
  (I→1, G→C …): text is not misread. Equipment = system + `LLDDD[L]`; letters + a full code = instrument; a full code
  with a longer suffix and no letters = instrument without letters. Confidence is 1.0; tags are `auto`.
- **A unit of a letter and a digit** (`J0`, which the plant's documents print for plant-wide equipment) is read from
  text only (the owner's choice, 2026-11-29). The glyph reader keeps two digits: it reads a 1 as I or J, so a letter
  there is far more often a misread 1 than a real letter unit.
- **Unit left out:** some drawings write `LLLDD` over `LLDDD` and give the unit only in the title block.
  Such tags go to the review queue (`suspect`, with a note), or, with `--unit UNIT` (two digits, or a letter and a digit), get that unit and a note saying so.
- **Boxes:** the runs' union, 1 pt around, in the same frame as the glyph reader's. Ids are `t<n>` in page order (top to
  bottom, then left to right). The same code twice on a sheet is flagged as by the glyph reader.
- **Orientation:** the turn (0/90/180/270) with the best score: characters reading left to right or up the page (a
  drawing's two upright directions), minus those reading right to left or down it, all the page's text counted (title
  block and notes included: a sparse sheet can have more labels up the page than across it). Text tells upright from
  upside down, so there is no second try. Between turns that score the same (all the text runs one way), the one with
  more text reading left to right.
- **Path store:** the path store holds paths and images only, so for such a drawing each glyph's outline is written as
  a filled path (a stroked text's as a stroked one); a Type 3 glyph's own drawing goes in as its paths; a font with
  neither outlines nor Type 3 procedures is an import error. `--keep-tags` on such a drawing writes its path store the
  same way. Dashed lines are cut into their dashes (the pattern starts again at each subpath, curves flattened in
  16 pieces, each piece with the dash cap; negative lengths count as 0, and a pattern that cuts one path into more than
  1 000 000 pieces is refused), in every import: a dash pattern used to stop an import. A glyph-read drawing's path store is unchanged:
  its few words of real text (notes, stamps) stay out of it as before.
- **Limits for crafted files:** more than 2 000 000 characters (`MaxChars`) or 20 000 code-like runs
  (`MaxCodeRuns`, only these are compared with each other) on the page is refused before anything is written. MuPDF
  builds the page's text before the characters are counted: that step is bounded by the server's address-space limit
  and timeout, like rendering (with
  `--reader text`; in `auto` mode the drawing goes to the glyph reader). The drawings this
  was built on have a few thousand characters and about 150 code-like runs per page.
- **Known limits:** a drawing that mixes stroke tags with more than a tenth as many text tags is read from its text
  only (`--reader glyphs` reads the strokes); any `LLDDD` word under a system code pairs with it (a size such as
  `DN250` printed right under a code would be taken for its component); any 1–6 capitals above a measurement's code are
  taken for its letters; mirrored text is not read. Ids follow page order, so a re-import of a changed drawing can
  renumber them (like the glyph reader's).
- **Several pages:** the importer reads page 1 only. Split a multi-page drawing into one PDF per page first and import
  each as its own sheet.
- **Tested:** `tests/test_textlayer.nim` (synthetic pages in Helvetica: pairs across and up the page, letters, marks
  that are not letters, a code in a sentence, a code missing its unit, slanted and invisible text, a turned page, the
  path store's outlines and dash patterns, a Type 3 font, the limits) and `platform/linux/e2e/test_server_http.py`
  (imports through the server: a text drawing, and the same text on a drawing of stroke text that stays with the glyph
  reader).
- **Checked against the glyph reader's path:** the importer before and after this change on all 17 real sheets and
  `tests/vectors/kkp-sample.pdf`: every output file byte for byte the same (none has a tag in its text layer).

## Off-page connectors (`src/kksi/connectors.nim`, 2026-10-07)

The HRSG package sheets mark a line that continues on another drawing with a circle (about 21 pt) holding a code:
`C` drain to the trench, `A` pressure discharge, `D` process line between sheets, `S` sampling, `V` vent. The importer
writes them to the sheet's `links` in sheets.json (docs/PATHSTORE.md), in both modes; tags are untouched.

- **Circles** from the drawing's vectors (the page the tags are read on, without annotations): one path with Bézier
  curves (4+ items), or a polyline of 12+ segments with a width/height ratio of 0.8–1.25; 10–36 pt across.
- **The label:** the stroke-only paths of at most 14 pt inside the circle (1 pt in from its box), merged into one blob
  per character while their boxes touch (within 0.35 pt); blobs smaller than 0.15 × the circle are ignored. A circle
  with 1–3 blobs is a candidate; a circle drawn twice counts once.
- **Reading:** the label's box at 600 dpi, read with the tags' own `clean` / `splitChars` / `classify` and the same
  glyph library (no new samples were needed). When the ink columns don't give one piece per character blob (bold
  digits whose ink touches: an "A28" read as "A91"), the label is cut between the blobs' vector boxes instead, if
  they lie side by side in that reading direction. Upright first, then turned clockwise, counter-clockwise and upside down;
  the first reading that is a letter and 1–2 digits with as many characters as blobs wins (I/O in a digit place read
  as 1/0, as in KKS codes). That filter drops the Block 1 sheets' numbered circles, the "90" / "R" marks and empty
  circles.
- **Tested:** `tests/test_connectors.nim`, a synthetic page with Hershey Simplex strokes (close to the drawings' SHX
  font): codes upright and turned both ways, a bold label whose digits touch, the page itself turned, and circles
  that are not connectors.
- **Limits for untrusted PDFs** (2026-10-09; the connector finder only: the rest of an import is bounded by the
  server's memory limit and timeout): each candidate circle is checked against every character blob and read
  up to four times, so the work grows with circles × blobs. A page with more than `MaxCircles` (1000) connector-sized
  circles or more than `MaxSmallPaths` (2 000 000) small stroke paths is refused: the import stops with a message
  naming the limit, before anything is written. Both are about 10 times the most on the 17 real sheets (82 circles on
  one, 170 449 small stroke paths on another); with the limits in place every real sheet imports byte for byte as
  before. At both limits the matching takes about 6 s, and the up to 4000 label renders about 26 s on the largest real
  page (they grow with the page's drawing, which only the server's timeout bounds). A crowded 20 pt cell (more than `CellMax`, 400, small paths: hatching) is still skipped, not refused.
- **Checked on the real sheets** (2026-10-07, local): see the commit and decision notes; every tag the same as the
  previous importer on every sheet, in both modes.

## Valve types from the drawn symbols (`src/kksi/valves.nim`)

Each valve tag (a full KKS with component `AA`) may get an optional `symbol` field in tags.json:

    "symbol": {"type": "globe valve", "actuator": "none", "nc": false, "conf": 0.93, "bbox": [x0, y0, x1, y1]}

- `type`: the HRSG legend's name: `globe valve` (a plain bowtie), `gate valve` (a full centre line), `check valve`
  (an inner bar near one end), `min-flow valve` (inner bar and a stem), `control valve` (the body in a box),
  `jam valve` (a stem ending in a T).
- `actuator`: `motor` (a stem to a square: the legend's ELECTRIC valves) or `none`. The legend has no pneumatic
  actuator, so none is reported.
- `nc`: the body is hatched, which means normally closed. The legend table doesn't define hatching; that reading
  rests on the user's confirmation of the convention on these drawings (2026-10-09).
  Strokes ending on the body's outline are not counted, so hatching only counts when most strokes lie inside the
  body. On the 7 HRSG sheets (2026-10-09) every typed body has either 0 or 25–28 counted strokes (the threshold is 6),
  so no reading there is borderline. Sparse hatching drawn edge to edge would be missed.
- `conf`: a heuristic for what to check first (body complete, hatch clear, link close and unambiguous), not a
  probability.
- `bbox`: the symbol's body in level-0 px, like the tag's.

How:
1. **Symbols.** The X finder looks for points where diagonal strokes reach out symmetrically in all four diagonal
   directions; the strokes around each X give the body (sides, box) and the marks. Text beside a valve has upright
   strokes too, so an actuator box only counts when the stem reaches it.
2. **Legend.** Types are only written on a sheet that carries the HRSG legend table, recognised on the sheet: a row
   of same-size symbols that includes a gate, a globe, a motorised gate, a motorised globe, a control and a check
   valve. Other drawing families (the Block 1 / MA piping sheets) draw the same shapes with other meanings and have
   no legend on the sheet, so their valves get no type. `--legend hrsg|none` overrides the search.
3. **Link.** A tag links to its nearest symbol when the gap between their boxes is at most 25 units (12.5 pt), the
   symbol's nearest valve tag is this tag, and the next symbol is at least 15 units further. A symbol that is
   another tag's mutual nearest doesn't count as "the next" (stacks of valves, each tag touching its own). The
   legend's symbols are never linked. Anything else stays without a type.

The field is written on every import; `--keep-tags` refreshes it (removed where no symbol is linked any more) and
changes nothing else of any tag. `tests/test_valves.nim` covers each legend shape, the legend row, the link rules and
the --keep-tags annotation on synthetic drawings.

**Gate on the real sheets (2026-10-08):** the previous importer and this one, on copies of all 17 sheets: every tag
identical apart from `symbol`. Results and the eye check: the pull request that added this.

## Memory

The server runs the importer with an address-space limit (`import_memory_mb` in its config.json, 2560 MB by
default), below the service's own memory cap (`MemoryMax=3G`, deploy/install-server-user.sh), so an import that grows
stops itself instead of being killed by the cgroup. An address-space limit counts reserved address space, not memory
used: libjxl's encoder runs one thread per CPU and glibc gave each its own 64 MB malloc arena, so the largest real
sheet needed 3.2 GB of address space for 1.85 GB resident and crashed under 2560 MB. The importer now keeps glibc to
two arenas (`mallopt(M_ARENA_MAX, 2)`): the same sheet needs about 2 GB and imports the same files (2026-10-09).

When memory runs out, the importer prints one line ("The importer ran out of memory (its address-space limit is N MB):
the import stopped.") and exits with code 3 (also when libjxl reports a failed allocation through its memory
manager); the server then adds which setting to raise. libjxl (C++) aborts
instead when a buffer or a worker thread can't be had (`std::bad_alloc`, `std::system_error`); the server gives the
same advice for an importer that died of a signal. To import a larger drawing,
raise `import_memory_mb` and restart the server, keeping it below `MemoryMax` (or raise both).

## Build

1. MuPDF 1.28.5. The importer was matched against PyMuPDF 1.28.2 (MuPDF 1.28.2: same renderer, same glyph images);
   1.28.3-1.28.5 fix memory-safety bugs (#51). Checked on all 17 plant sheets (2026-10-08): the same tags and the
   same `.kkp`, byte for byte; the overview pyramid identical on 16, on one ~300 anti-aliased pixels of 16 MP differ.
   Fetch it once, pinned by SHA-256:

       sh importer/fetch_mupdf.sh          # into ~/.local/kksdev (KKS_DEV)

2. libjxl: the system's `libjxl.so.0.11`. Its headers come from `libjxl-dev`; without root, unpack the .deb into
   `$KKS_DEV/root`:

       apt-get download libjxl-dev && dpkg-deb -x libjxl-dev_*.deb ~/.local/kksdev/root

3. Build and test:

       cd importer && nim c -d:release kks_import.nim && nim test

## How it stays identical to the Python importer

**MuPDF** (`src/kksi/kks_mupdf.c`) mirrors PyMuPDF call by call:
- `show_pdf_page` (the rotated copy);
- `get_pixmap`;
- `get_drawings` (PyMuPDF's line-art device: paths, styles, fill+stroke merging; the unrotated page);
- the matrix arithmetic, which mixes Python doubles and MuPDF floats exactly as PyMuPDF does.

One difference: the page's display list is cached between renders. PyMuPDF builds the same list on every call;
reusing it changes no pixel.

**OpenCV** (`src/kksi/imgops.nim`, `contours.nim`): ported from OpenCV 5.0.0 (Apache-2.0) where pixels matter.
- `convexHull` (Sklansky), `fillPoly` (edge collection with LINE_8 outlines) and `erode`.
- `connectedComponentsWithStats`: labels in the order of each component's first 2×2 block, as OpenCV's Spaghetti
  labeller numbers them.
- `findContours` holes, without porting Suzuki: each hole is a 4-connected background region enclosed by an
  8-connected component. Its border is that component's pixels next to it. Order: descending (the component's
  first pixel, the hole's start).
- `resize` INTER_AREA and the 3×3 Gaussian on float32, bit for bit. The Gaussian uses fused multiply-adds like
  cv2's AVX2 build.

**numpy/OpenBLAS** (`src/kksi/kks_dot.c`): the kNN similarities follow OpenBLAS 0.3.34's Haswell kernels.
- 8 FMA lanes for groups of 4 library rows.
- SSE multiply-then-add for the 2 leftover rows.
- `sdot` for the norm.
- With more than one thread, OpenBLAS splits the rows by thread, and the chunk tails use the SSE kernel. **So the
  Python reference itself depends on the thread count.** The gate is checked against a single-thread trace
  (`OPENBLAS_NUM_THREADS=1`).
- Exactly tied neighbours are duplicate library vectors with the same label, so their order never changes a
  reading.

**Python's number rules:**
- `round()` (ties to even, through printf for 1 and 2 decimals);
- `int()` truncation, `np.median`, numpy's float32 promotion (NEP 50).

## Tests

- `nim test`: synthetic cases only, no plant data (CI-safe).
  - `tests/test_reader.nim`: every OpenCV operation against cv2, plus clean, split, interpret and classify against
    the old Python reader. Vectors: `tests/vectors/cv2-ops.json.gz`, frozen (made by `make_op_vectors.py` with
    `OPENBLAS_NUM_THREADS=1`; the script went with the Python reader, see git history).
  - `tests/test_kkp.nim`: the `.kkp` writer on a synthetic drawing. The page has /Rotate and a crop box, every path
    kind and style, an RGBA image and a turned one. It is compared with `ref/pathstore.py` (`make_kkp_vectors.py`).
- Local gate on the real sheets (plant data; reference dumps in a folder outside the repository):
  - the reading was checked against the Python reader's dumps (`dump_ref.py`, `dump_cells.py`: removed with it; the
    dumps made on 2026-10-01 still work as the reference for `diff_render.nim`, `diff_holes.nim` and
    `diff_trace.nim REF importer/fontlib.kgl`);
  - `dump_kkp.py REF` and `dump_kkp_images.py REF` (from `ref/`), then `diff_kkp.nim REF`.
  - **A change to the reader** is checked against the *previous* Nim importer's output on all sheets: every tag cell
    old vs new, and look at every changed crop.

## Changing the glyph library

`kks-calibrate` (`kks_calibrate.nim`, `src/kksi/calibrate.nim`; docs/GLYPHLIB.md) adds samples from confirmed tags.
Build it like the importer: `nim c -d:release -o:OUT/kks-calibrate kks_calibrate.nim`. A new library changes what the
reader reads, so before committing one:
- run the old importer with the old library and the new one with the new library on every glyph-read sheet, and
  compare every tag cell (pin the old library's sha256 and the old code's commit in the harness itself);
- look at a crop of every changed cell;
- the verified LP sheet must not change, and an automatic tag that changes on another sheet needs a reason.
`tests/diff_trace.nim` compares with the Python reader's dumps, so it holds only with the library those were made
with (version 1, before 2026-11-29: git history).

**Single cells that nearly read as a tag** (2026-11-29). A bubble drawn without a divider is one cell
(`readSingle`). When its reading is not a tag but would be one with look-alike characters swapped into the places the
KKS grammar gives them, it goes to the review queue with the code it would be and a note saying what was swapped
(`fontlib.nearTag`, confidence at most 0.25). In a letter's place 6, 8, 0, 1, 5, 2, 4 and 7 become G, B, O, I, S, Z, A
and T; in a digit's place G, B, O, Q, D, I, S, Z, L and T become 6, 8, 0, 0, 0, 1, 5, 2, 1 and 7. A partly read code
(`suspect`) that no swap makes a tag goes to review too, without a code.
Before, such cells were dropped without a trace, while a paired box that misread went to review.

## Result (2026-10-01, all 11 sheets)

- **Every step identical:** orientation scores, 5,350 cell crops and masks (hashes), 27,847 glyphs (label,
  confidence and all 5 similarities, bit for bit), 2,130 tags.
- **Time:** 3.5 min single-threaded for all 11 sheets, 4 orientation scores each. The Python importer took 11 min on
  11 processes.
- **LP against its hand-checked tags:**
  - 203 of 207 read the same.
  - The other 4 are hand-verified tags the reader can't read. They go to the review queue; none is misread.
- **.kkp:** vectors byte-identical; images as described in docs/PATHSTORE.md.

# The glyph library format (`.kgl`, version 1)

The reader classifies each character of a tag box by comparing it with labelled glyphs (decision 0026). The library
is `importer/fontlib.kgl`, read by the Nim importer (`importer/src/kksi/fontlib.nim`). It was first built as a Python
pickle (`extractor/fontlib.pkl`) by the old Python reader and exported to this format by `tools/fontlib_export.py`.
Both were removed with the old app on 2026-10-03 and remain in git history; the `.kgl` is now the library itself.

The file is one gzip stream. Inside it:

| Offset | Size | Field |
|---|---|---|
| 0 | 8 | magic `KKSGLYPH` (ASCII) |
| 8 | 4 | format version, `1` (u32, little-endian) |
| 12 | 4 | `n`: number of glyphs (u32 LE) |
| 16 | 2 | glyph width `GW` = 20 (u16 LE) |
| 18 | 2 | glyph height `GH` = 32 (u16 LE) |
| 20 | n·GW·GH·4 | the glyph vectors: `n` rows of GW·GH float32 LE, each row a normalised 32×20 image in row-major order |
| … | … | `n` labels: one length byte, then that many bytes of UTF-8 |

A reader must reject a wrong magic, an unknown version, another glyph size, a truncated file and trailing bytes.

**Vectors.** Each row is a glyph image made by `norm()` (fontlib.nim; first the Python reader's segment.py):
1. The glyph is scaled to height 32 with OpenCV's INTER_AREA.
2. It is centred on a 20-wide canvas (cut on the right if wider).
3. The canvas is blurred with a 3×3 Gaussian, σ 0.8.
4. The result is divided by its Euclidean norm.

The vectors are stored exactly as the original pickle held them.

**Labels.**
- A label is usually one character (`0`–`9`, `A`–`Z`).
- A label can also be several characters: glyphs that touch and can't be split, such as `11` or `AD90`.
- The empty label marks noise that the reader skips.
- Identical vectors always carry the same label: checked on 2026-10-01, 1837 groups of duplicates, none with mixed
  labels. So the order among exactly tied neighbours never changes a reading.

**Version 1 content** (2026-10-01): 13,794 glyphs, 49 labels. The gzip file is 9.4 MB; the pickle is 35 MB.

**Adding glyphs** means appending rows to this file, written deterministically: gzip level 9, mtime 0
(`saveGlyphLib` in fontlib.nim; the same bytes with the same zlib). The calibration tool does it from tags a person confirmed:

    kks-calibrate --data-dir plant-data --sheet ID [--sheet ID ...] --labels CHARS [--glyphs IN.kgl] --out OUT.kgl

For each tag on those sheets whose status in tags.json is `verified` (set when a person triages an import; confirmations
made in the apps live in the log and are not used) and that sits on a paired box, it reads the box again. Where the
reading has as many characters as the confirmed code (each glyph one character) and at most two of them are wrong, every
character read wrong becomes a new row labelled with the confirmed character, except between characters the reader's own
rules choose from (C/G, B/8, 0/D/Q), where a row would change nothing. `--labels` (required) keeps only those
characters, so a code a person corrected because the drawing itself is wrong (a clipped stroke, a missing letter) can
only teach the characters asked for. A row the library already holds is not added again, and a row identical to one with
another label is refused. No rule changes: the reader only gets more examples. Then run the reader's regression on every
sheet before using the new library (importer/README, "Changing the glyph library").

**Changes since version 1:**
- 2026-11-29: G samples from the hand-verified boxes of Block 1's closed cooling water system sheet, where the small
  font's G was read as 6 (`kks-calibrate --sheet b1ccwsys --labels G`): 23 rows appended, 13,817 glyphs. The first
  13,794 rows are version 1 unchanged (tests/test_reader.nim checks them against the reference).

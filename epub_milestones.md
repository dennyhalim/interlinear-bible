# EPUB export: milestones

Goal: one EPUB 3 file, split into per-chapter XHTML, natural Indonesian text in paragraphs, invisible Strong's links to a
dictionary, TSKe cross-references read from MySword's separate module (no new table in `interlinear.sqlite`).

| # | Deliverable | Status | Actual output / test result | Next |
|---|---|---|---|---|
| M0 | Decisions (cross-ref source, placement, headings, names) | Done | TSKe from MySword module; xrefs in separate files; English keyword headings dropped; Indonesian (TB) book names and abbreviations | Licence and back-ref cap still open |
| M0.5 | `scripts/inspect_tske.py` | Done | Run on TSKe v1.2: 31,799 rows, 1,224 chapters, 638,038 refs, 83,119 ranges (341 cross-chapter), 493 Strong's links, refs/verse median 16, max 202. Error paths tested | M1 |
| M1 | `export_epub.py` + `book_names_id.py`: chapters, paragraphs, poetry, Psalm titles, verse anchors, nav, colophon | Done on toy data | `testkit/test_epub.py`: 23/23 pass, incl. real EPUBCheck 5.4.0 (0 messages). Not yet run on the real database | Run on GEN, PSA, JHN, then M2 |
| M2 | Invisible Strong's links + dictionary pages (`epub_dict.py`) | Done on toy and synthetic full-size data | Tags never shown; word before a tag is the link; entries with original word, translit, Indonesian and English gloss | Run on real data |
| M3 | Dictionary back-references, `--max-refs` (default 300, 0 = all), exemptions: conjunctions + `sources/no-refs.txt` | Done on toy and synthetic full-size data | `testkit/test_epub.py` 39/39 incl. EPUBCheck. Synthetic full size (66 books, 1,189 chapters, 30,914 verses, 432,796 words): 4 s, 3.7 MB, 1,243 files, EPUBCheck 0 messages; dictionary 11,069 entries in 48 files (largest 205 KB), chapters up to 21 KB | Real data, then M4 |
| M4 | Licence page (Morton's notice verbatim from the module) + TSKe cross-references in `x/BOOK_NNN.xhtml`, reached from the verse number, `--tske`, `--tske-url` | Done on toy and synthetic full-size data | `testkit/test_epub_xref.py` 23/23, `test_epub.py` 39/39, EPUBCheck 0 messages. Real TSKe module parsed: 30,592 verse rows, 632,328 refs, 629,400 kept (2,673 duplicates, 255 self refs dropped). Synthetic full size with real TSKe verse structure: 7 s, 9.5 MB (about +5.8 MB zipped for cross-references), 2,433 files, largest chapter file 153 KB, largest x file 185 KB, EPUBCheck 0 messages | Real data, then M5 |
| M5 | Finishing pass: (a) preface from `sources/preface.md` (done, `epub_md.py`); (b) accessibility: one h1 per page and no skipped levels, accessibility metadata (no WCAG claim), no opacity, heading/lang/link lint in tests (done); (c) `README_epub.md` section (done); (d) real-reader test and a full `--by-group` run on the real database; (e) handoff update | Mostly done | `test_epub.py` 74/74, `test_epub_xref.py` 30/30, EPUBCheck 0 messages on toy EPUBs and on the two heaviest synthetic groups (06, 02) | (d) your reader feedback, then (e) |

## TSKe module facts (verified on the real file)

- Table `commentary(id, book, chapter, fromverse, toverse, data)`; `book` is 1-66 canonical = `CANONICAL_BOOK_ORDER` + 1.
- One row per verse (`fromverse == toverse`, 30,592 rows, no duplicate keys); `fromverse = 0` is the chapter overview (1,207 rows);
  `chapter = 0` is a book-level note (35 books).
- `data` is HTML: `<strong>KJV keyword:</strong>` headings (English words), then links
  `<a class='bible' href='#b43.3.16'>` or a range `#b47.5.19-47.5.21`. Ranges can cross chapters (341).
- 493 links inside notes are Strong's links (`#sH2053`), reusable for the dictionary.
- 41 references point to verse 0 (Psalm titles), 35 rows have no reference at all (plain notes).

## Open decisions

1. **Licence (decided: follow it; implemented in M4).** The module says: copyright Timothy S. Morton; must be distributed free of charge; the copyright
   notice must accompany every distribution; if placed in a proprietary format it must also be offered separately in an open
   format by the same party. The EPUB therefore has to be free, carry the notice in its colophon, and the TSKe data should
   stay obtainable in an open form. Confirm this suits how you plan to share the EPUB.
2. ~~Per-verse cap~~: cross-references live in separate per-chapter files, so no inline clutter; full list kept unless the size check (M5) says otherwise.
3. ~~English keyword headings~~: dropped.
4. ~~Indonesian book names~~: `scripts/book_names_id.py` (TB style); skim it against your edition.
5. ~~Back-reference cap~~: `--max-refs`, default 300. Exemption rule: see `epub_dict.py` (my reading of "same exception": no verse list, count only).

## Open issue: full OT export is very slow to open in SumatraPDF (reported after M4)

User tests (real data, zipped sizes): NT with `--max-refs 0` 3 MB opens fine; OT without `--tske` 3 MB fine; Torah with `--tske`
and `--max-refs 0` 1.2 MB fine; OT with `--tske --max-refs 1` 5.4 MB opens only after a few minutes of not responding.
So it is not a broken file: the cross-reference pages make the OT too heavy for a reader that loads the whole book at once
(the dictionary back-references are not the cause). Added `--max-xrefs N` (first N references per verse in TSKe's own order,
0 = all) and a `Package:` line in the exporter output.

Synthetic comparison (this sandbox, not real data; TSKe's real verse structure):

| Export | Uncompressed | Links | Opens in SumatraPDF |
|---|---|---|---|
| NT with `--tske` | 17.8 MB | 318k | fine (user) |
| OT without `--tske` | 14.9 MB | 221k | fine (user) |
| OT `--tske --max-refs 1` | 30.1 MB | 497k | minutes (user) |
| OT `--tske`, all refs | 35.0 MB | 605k | worse expected |
| OT `--max-xrefs 5 --max-refs 100` | ~24.5 MB | ~365k | to test |
| OT `--max-xrefs 3 --max-refs 100` | 22.7 MB | 323k | to test |
| OT `--max-xrefs 2 --max-refs 100` | 21.7 MB | 302k | to test |

Next: user tests `--max-xrefs 3` and `5` on the real OT and reports the open time. Possible further savings: slimmer per-verse
markup on the cross-reference pages (about 130 bytes of boilerplate per verse), shorter file names, or one EPUB per group of books.

## Per-group EPUBs (decided after the SumatraPDF test)

`export_epub.py --group NAMES` (one EPUB from one or more groups) and `--by-group --out-dir DIR` (one EPUB per group, files
`01_torah.epub` ... `08_general_epistles_revelation.epub`). Group names are those of `generate_ai_glosses.py --group`
(defined once in `book_names_id.py`, with Indonesian labels). Each EPUB is self-contained: dictionary, back-references and
cross-references only link inside it. Cross-references into books of another group would be lost (58% of all TSKe references
cross groups), so they are kept as plain, unlinked text by default (`--xref-outside text`; `drop` removes them).

Synthetic full size (real TSKe verse structure, all references, `--max-refs 300`, no `--max-xrefs`):

| Group | Chapters | Uncompressed | Zipped | Links |
|---|---|---|---|---|
| 01 torah | 187 | 7.9 MB | 1,252 KB | 106k |
| 02 historical | 249 | 9.2 MB | 1,499 KB | 127k |
| 03 wisdom | 243 | 7.6 MB | 1,347 KB | 102k |
| 04 major_prophets | 183 | 7.5 MB | 1,266 KB | 103k |
| 05 minor_prophets | 67 | 2.1 MB | 368 KB | 21k |
| 06 gospels_acts | 117 | 9.9 MB | 1,272 KB | 154k |
| 07 pauline_epistles | 87 | 5.2 MB | 723 KB | 75k |
| 08 general_epistles_revelation | 56 | 2.9 MB | 430 KB | 37k |

Largest group 9.9 MB / 154k links, against the NT export that already opens fine (17.8 MB / 318k). All 629,385 references are
still present (as links or plain text). Tests: `test_epub.py` 57/57, `test_epub_xref.py` 29/29, EPUBCheck 0 messages.
Next: user opens the largest groups (06, 02) in SumatraPDF; then M5.

## Open issue: Greek letters show as empty blocks in SumatraPDF (reported after the per-group export)

Cause (checked on the real TBESG lexicon): 99% of the 11,035 Greek headwords use Greek Extended letters, 9 of them the oxia
duplicates (U+1F71, U+1F75, U+1F79, ...) that most fonts lack; after NFC normalisation 44% still need a polytonic font (breathing
marks: Ἰ ἰ ἵ ...). Fix in the exporter: all page text is normalised to NFC; Greek and Hebrew spans carry `lang` plus a class with a
font stack (Palatino Linotype, Times New Roman, Cambria, ...). Unverified: whether SumatraPDF honours font-family stacks; fallback
is its own EbookUI font setting. Hebrew (niqqud) not reported broken, not checked.

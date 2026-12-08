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
| M5 | CSS/accessibility pass, README section, test in a real reader (Calibre), final size check | Todo | | |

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

## Open issue: full OT export hangs in SumatraPDF (reported after M4)

NT and Minor Prophets open fine; the OT export (7 MB zipped, part of the verses still glosses) hangs SumatraPDF.
Cause not confirmed (not reproducible here, no SumatraPDF). Working hypothesis: package weight, because readers that load the
whole book at once slow down with size and link count. Synthetic comparison (this sandbox, not real data):

| Export | Files | Uncompressed | Links |
|---|---|---|---|
| NT with --tske (opens fine for you) | 543 | 17.9 MB | 318k |
| OT with --tske | 1,897 | 35.0 MB (cross-references 18.5) | 605k |
| OT without --tske | 967 | 14.9 MB | 221k |

`export_epub.py` now prints a `Package:` line (and a note above 30 MB). Bisect: OT without `--tske`; then Torah only with
`--tske`; then the same file in Calibre. Decide the fix from the result (per-verse cross-reference cap, split by testament or
group, or shorter file names).

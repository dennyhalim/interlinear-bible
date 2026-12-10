## EPUB export (`export_epub.py`)

Writes the natural Indonesian Bible as EPUB 3 files, directly (no pandoc): reading text in paragraphs, every translated word
linked to a Strong's dictionary page, back-references from each dictionary entry to its verses, and (optional) TSKe
cross-references. The Strong's tags `{G746}` of stage 4 are never shown; they only become links. Verses without a stage 4
translation fall back to their joined word glosses.

```bash
# one EPUB per group of books (8 files, each light enough for SumatraPDF), with cross-references
python3 scripts/export_epub.py --db output/interlinear.sqlite --out-dir output/epub --by-group \
  --tske path/to/tske.cmt.mybible --tske-url https://your-host/tske.cmt.mybible

# one EPUB: everything, a few groups, or a few books (to test)
python3 scripts/export_epub.py --db output/interlinear.sqlite --out output/epub/all.epub
python3 scripts/export_epub.py --db ... --out output/epub/hist_wisdom.epub --group historical,wisdom
python3 scripts/export_epub.py --db ... --out output/epub/trial.epub --book GEN,PSA,JHN
```

| Option | Meaning |
|---|---|
| `--by-group` + `--out-dir` | One EPUB per group (`01_torah.epub` ... `08_general_epistles_revelation.epub`). Groups: torah, historical, wisdom, major_prophets, minor_prophets, gospels_acts, pauline_epistles, general_epistles_revelation (same names as `generate_ai_glosses.py --group`) |
| `--group`, `--book`, `--testament` | Limit the books (with `--out`: one EPUB with those books) |
| `--preface FILE` | Markdown preface after the title page of every EPUB (default `sources/preface.md` when it exists). Subset: headings, paragraphs, lists, quotes, rules, bold, italic, code, http/https/mailto links; raw HTML is shown as text |
| `--max-refs N` | Verses listed per dictionary entry (default 300, `0` = all). Conjunctions and the numbers in `sources/no-refs.txt` list no verses, only the count |
| `--tske FILE`, `--tske-url URL` | Cross-references from MySword's TSKe module (read-only), in `x/BOOK_NNN.xhtml`, reached from the verse number. Adds the licence page (see below) |
| `--max-xrefs N` | Cross-references per verse (first N in TSKe's order, default 0 = all) |
| `--xref-outside text\|drop` | A reference into a book that is not in this EPUB (other group) stays plain text (default) or is dropped |
| `--dict-kb N` | Target size of one dictionary file (default 200) |
| `--title`, `--subtitle`, `--author`, `--language`, `--modified` | Metadata; fix `--modified` for reproducible files |

The script prints chapters, verses and words, how many verses use the natural translation or the gloss fallback, links
created, dead links (must be 0), dictionary entries, cross-references kept and dropped by reason, and a `Package:` line
(files, uncompressed MB, link count).

**Why per group.** Readers such as SumatraPDF load the whole book at once. One OT EPUB with all cross-references (about
35 MB uncompressed, 600k links) took minutes to open; each group is at most about 10 MB and 154k links. All references stay
in the files: those into another group are plain text.

**TSKe licence** (Timothy S. Morton): the EPUB must be distributed free of charge, the copyright notice must travel with it
(written verbatim from the module to `lisensi.xhtml`), and you must also offer the TSKe text separately in an open format
(`--tske-url` says where; the script warns when it is missing). Check the terms yourself.

**Fonts.** Dictionary headwords use Greek Extended and Hebrew letters. Text is normalised to NFC and the stylesheet lists
fonts with polytonic Greek (Palatino Linotype, Times New Roman, Cambria, ...). If letters still show as blocks, choose such
a font in the reader.

**Tests.** `python testkit/test_epub.py` and `python testkit/test_epub_xref.py` (toy database; EPUBCheck runs when the
`epubcheck` package and Java are installed). They also lint headings, language, titles and link names of every page.

Files: `export_epub.py`, `epub_dict.py` (dictionary and back-references), `epub_xref.py` (TSKe), `epub_md.py` (preface),
`book_names_id.py` (Indonesian book names, abbreviations, groups), `sources/no-refs.txt`, `inspect_tske.py`.

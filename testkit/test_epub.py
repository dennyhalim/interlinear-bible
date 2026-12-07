#!/usr/bin/env python3
"""
Tests for export_epub.py and book_names_id.py on a toy database (no network). If the 'epubcheck' package and Java
are installed, the generated EPUB is also validated with the real EPUBCheck.

Usage, from the package root:   python testkit/test_epub.py
"""
import contextlib
import io
import os
import re
import sqlite3
import sys
import tempfile
import zipfile
from pathlib import Path
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "testkit")]
import mkdb                       # noqa: E402
import export_epub as epub        # noqa: E402
import book_names_id as names     # noqa: E402
import bible_export_common as bec  # noqa: E402

results = []


def check(name, cond):
    results.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + name)


def run(main, *argv):
    old, err = sys.argv, io.StringIO()
    sys.argv = ["x", *map(str, argv)]
    try:
        with contextlib.redirect_stderr(err):
            main()
    except SystemExit as e:
        if e.code not in (None, 0):
            err.write(str(e.code))
    finally:
        sys.argv = old
    return err.getvalue()


def fixture(path):
    mkdb.build(path)
    c = sqlite3.connect(path)
    c.executescript("create table verse_translation(verse_id integer, language text, text text, model text, "
                    "prompt_version text, generated_at text, reviewed integer default 0, primary key(verse_id, language));")
    c.execute("insert into verse values (60, 1, 3, 0)")
    c.execute("insert into verse values (61, 1, 3, 1)")
    c.execute("insert into word values (90, 60, 1, 'hebrew', 'mizmor', 'miz', 'H4210', '[\"H4210\"]', 'HNcmsa', NULL)")
    c.execute("insert into word values (91, 61, 1, 'hebrew', 'lamah', 'la', 'H3068G', '[\"H3068G\"]', 'HNcmsa', NULL)")
    c.executemany("insert into verse_translation (verse_id, language, text, model, prompt_version, generated_at) values (?,?,?,?,?,?)", [
        (1, "id", "¶ Pada mula{H5002} Allah menciptakan", "m", "v", "t"),
        (2, "id", "Bumi belum berbentuk & kosong", "m", "v", "t"),
        (3, "id", "¶ Berbahagialah orang itu{H3068} | yang tidak berjalan | dalam nasihat", "m", "v", "t"),
        (60, "id", "Untuk pemimpin | pujian{H4210}", "m", "v", "t"),
        (61, "id", "¶ Mengapa bangsa-bangsa ribut{H3068G}", "m", "v", "t"),
        (8, "id", "¶ Pada mulanya{G3056} adalah Firman{G907}", "m", "v", "t")])
    c.commit()
    c.close()


os.chdir(tempfile.mkdtemp())
fixture("db.sqlite")
MOD = "2026-12-07T00:00:00Z"

# ---- book names ----
check("book names: all 66 canonical codes covered, abbreviations unique, no spaces in abbreviations",
      set(names.BOOKS_ID) == set(bec.CANONICAL_BOOK_ORDER) and len({a for _, a in names.BOOKS_ID.values()}) == 66
      and not any(" " in a for _, a in names.BOOKS_ID.values()))
check("book names: spot checks and fallbacks",
      names.name_id("JHN") == "Yohanes" and names.abbr_id("PSA") == "Mzm" and names.name_id("XXX", "Foo") == "Foo" and names.abbr_id("XXX") == "XXX")

# ---- full toy export ----
err = run(epub.main, "--db", "db.sqlite", "--out", "o/t.epub", "--modified", MOD)
z = zipfile.ZipFile("o/t.epub")
names_in_zip = z.namelist()
check("zip: mimetype is the first entry, stored uncompressed, exact content",
      names_in_zip[0] == "mimetype" and z.getinfo("mimetype").compress_type == zipfile.ZIP_STORED
      and z.read("mimetype") == b"application/epub+zip")
bad = []
for n in names_in_zip:
    if n.endswith((".xhtml", ".opf", ".xml")):
        try:
            ET.fromstring(z.read(n))
        except ET.ParseError as e:
            bad.append((n, str(e)))
check("every XHTML/OPF/XML part is well-formed", not bad)
ns = {"o": "http://www.idpf.org/2007/opf"}
opf = ET.fromstring(z.read("OEBPS/content.opf"))
manifest = {i.get("id"): i.get("href") for i in opf.find("o:manifest", ns)}
spine = [r.get("idref") for r in opf.find("o:spine", ns)]
check("opf: every manifest file exists in the zip and every spine item is in the manifest",
      all(f"OEBPS/{h}" in names_in_zip for h in manifest.values()) and all(s in manifest for s in spine))
check("opf: language, modified date and uuid identifier", opf.find(".//{http://purl.org/dc/elements/1.1/}language").text == "id"
      and MOD in z.read("OEBPS/content.opf").decode() and "urn:uuid:" in z.read("OEBPS/content.opf").decode())
check("spine order: title first, colophon last, chapters in canonical order",
      spine[0] == "title" and spine[-1] == "colophon" and spine[1:-1] == ["c-GEN-001", "c-GEN-002", "c-GEN-003", "c-EXO-001", "c-MAT-003"])
nav = z.read("OEBPS/nav.xhtml").decode()
hrefs = re.findall(r'href="([^"#]+)"', nav)
check("nav: every link resolves to a file in the package; Indonesian testament and book names",
      all(f"OEBPS/{h}" in names_in_zip for h in hrefs) and "Perjanjian Lama" in nav and "Perjanjian Baru" in nav
      and "Kejadian" in nav and "Keluaran" in nav and "Matius" in nav and "Genesis" not in nav)

ch1 = z.read("OEBPS/ch/GEN_001.xhtml").decode()
check("chapter: Indonesian heading, book title on chapter 1 only, verse anchors",
      "<h1 class=\"bk\">Kejadian</h1>" in ch1 and "<h2>Kejadian 1</h2>" in ch1 and 'id="v1"' in ch1 and 'id="v4"' in ch1
      and "<h1" not in z.read("OEBPS/ch/GEN_002.xhtml").decode().split("<body>")[1])
check("chapter: Strong's tags stripped, text escaped, paragraph mark removed",
      "{" not in ch1 and "Pada mula Allah menciptakan" in ch1 and "&amp; kosong" in ch1 and "\u00b6" not in ch1)
check("chapter: verses 1-2 share a paragraph; the fallback verse 3-4 styling is a separate paragraph",
      re.search(r'<p><sup class="vn" id="v1">1</sup> Pada mula.*?<sup class="vn" id="v2">2</sup> Bumi', ch1, re.S) is not None
      and ch1.count("<p") >= 3)
check("chapter: verses without a translation fall back to joined glosses, one paragraph each",
      re.search(r'<p><sup class="vn" id="v4">4</sup> ucapan TUHAN tuan</p>', ch1) is not None)
check("chapter: no <html> color settings, language declared", 'lang="id"' in ch1 and "color" not in z.read("OEBPS/style.css").decode())
ch3 = z.read("OEBPS/ch/GEN_003.xhtml").decode()
check("psalm-style title: verse 0 is an italic centred line with its anchor, no number",
      '<p class="st" id="v0"><em>Untuk pemimpin pujian</em></p>' in ch3)
ch1b = z.read("OEBPS/ch/GEN_001.xhtml").decode()
check("poetry: lines separated by <br/> inside a poetry paragraph",
      'class="poetry"' in ch1b and "orang itu<br/>yang tidak berjalan<br/>dalam nasihat" in ch1b)
check("summary: books, chapters, verses and words printed; fallback noted",
      "Books: 3 | chapters: 5 | verses: 10" in err and "words:" in err and "fallback" in err
      and "6 natural translation, 4 joined-gloss fallback, 0 empty" in err)
check("colophon page carries the sources", "Textus Receptus" in z.read("OEBPS/colophon.xhtml").decode())

# ---- filters and errors ----
err = run(epub.main, "--db", "db.sqlite", "--out", "o/nt.epub", "--testament", "NT", "--modified", MOD)
check("--testament NT: only Matthew, no OT entry in the nav",
      "Books: 1 | chapters: 1" in err and "Perjanjian Lama" not in zipfile.ZipFile("o/nt.epub").read("OEBPS/nav.xhtml").decode())
err = run(epub.main, "--db", "db.sqlite", "--out", "o/g.epub", "--book", "gen", "--modified", MOD)
check("--book gen: case-insensitive, 3 chapters", "chapters: 3" in err)
check("unknown book code stops with a clear error and writes nothing",
      "unknown book code" in run(epub.main, "--db", "db.sqlite", "--out", "o/x.epub", "--book", "ZZZ") and not os.path.exists("o/x.epub"))
err = run(epub.main, "--db", "nope.sqlite", "--out", "o/y.epub")
check("a missing database stops with a clear error and creates nothing", "missing or empty" in err and not os.path.exists("nope.sqlite"))
run(epub.main, "--db", "db.sqlite", "--out", "o/t2.epub", "--modified", MOD)
check("reproducible: same input and --modified give identical XHTML/OPF content",
      all(zipfile.ZipFile("o/t.epub").read(n) == zipfile.ZipFile("o/t2.epub").read(n)
          for n in zipfile.ZipFile("o/t.epub").namelist()))

# ---- real EPUBCheck, when available ----
try:
    from epubcheck import EpubCheck
    res = EpubCheck("o/t.epub")
    errors = [m for m in res.messages if m.level in ("ERROR", "FATAL")]
    for m in errors[:8]:
        print("   ", m.level, m.id, m.location, m.message)
    print(f"    EPUBCheck messages: {len(res.messages)} ({len(errors)} errors)")
    check("EPUBCheck: no errors on the toy EPUB", res.valid and not errors)
except Exception as e:                                     # not installed, or no Java
    print(f"SKIP EPUBCheck ({type(e).__name__}: {e})")

print(f"\n{sum(results)}/{len(results)} checks passed")
sys.exit(0 if all(results) else 1)

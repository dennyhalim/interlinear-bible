#!/usr/bin/env python3
"""
Tests for TSKe cross-references and the licence page (epub_xref.py, export_epub.py --tske) on a toy database and a toy
MySword commentary module (no network). Validates with the real EPUBCheck when the 'epubcheck' package and Java exist.

Usage, from the package root:   python testkit/test_epub_xref.py
"""
import contextlib
import hashlib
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
import mkdb                      # noqa: E402
import export_epub as epub       # noqa: E402
import epub_xref as xr           # noqa: E402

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
    for col in ("language", "word_form", "translit", "morph_brief"):
        c.execute(f"alter table lexicon_entry add column {col} text")
    c.execute("update lexicon_entry set language = case when estrong like 'H%' then 'hebrew' else 'greek' end, "
              "word_form = 'w' || estrong, translit = 't' || estrong, morph_brief = 'X:N-M'")
    c.executescript("create table verse_translation(verse_id integer, language text, text text, model text, "
                    "prompt_version text, generated_at text, reviewed integer default 0, primary key(verse_id, language));")
    c.executemany("insert into verse_translation (verse_id, language, text, model, prompt_version, generated_at) values (?,?,?,?,?,?)", [
        (1, "id", "¶ Pada mula{H5002} Allah menciptakan", "m", "v", "t"),
        (2, "id", "Bumi belum berbentuk", "m", "v", "t"),
        (3, "id", "Berbahagialah orang itu{H3068}", "m", "v", "t"),
        (8, "id", "¶ Pada mulanya{G3056} adalah Firman{G907}", "m", "v", "t")])
    c.commit()
    c.close()


NOTICE = ("<p> TSKe The Treasury of Scripture Knowledge, enhanced.\r\n</p><p>Copyright 2010-2014, Timothy S. Morton (www.BibleAnalyzer.com)"
          "\r\n<br/>All Rights Reserved </p><p style='margin-left:3.6em'>·<em>This text, including any additions or improvements that may be "
          "made to the text, must be distributed free of charge.</em> </p><p>·<em>This copyright notice must be included with all "
          "distributions.</em> </p><br/><p>There is no warranty expressed or implied in regard to this text.\r\n<br/>\r\n<br/>\r\n"
          "<br/><strong>The Treasury of Scripture Knowledge, Enhanced and Expanded\r\n<br/></strong>MARKETING-SENTINEL</p>")


def a(b, c, v, end="", text="x"):
    return f"<a class='bible' href='#b{b}.{c}.{v}{end}'>{text}</a>"


def tske(path):
    c = sqlite3.connect(path)
    c.executescript("create table details(title text, abbreviation text, comments text, version text, language text);"
                    "create table commentary(id integer primary key, book integer, chapter integer, fromverse integer, toverse integer, data text);")
    c.execute("insert into details values (?,?,?,?,?)", ("TSKe The Treasury of Scripture Knowledge, enhanced.", "TSKe", NOTICE, "1.2", "eng"))
    gen11 = ("<p> <strong>God: </strong>\n<br/>" + a(2, 1, 1) + "\n<br/>" + a(40, 3, 1) + ", " + a(40, 3, 1) + "\n<br/><strong>keyword: </strong>\n<br/>"
             + a(1, 1, 2, "-1.1.4") + ", " + a(1, 1, 1) + ", " + a(1, 1, 99) + ", " + a(43, 1, 1) + " " + a(1, 1, 4, "-1.2.1") + "</p>")
    c.executemany("insert into commentary (book, chapter, fromverse, toverse, data) values (?,?,?,?,?)", [
        (1, 1, 1, 1, gen11),
        (1, 1, 3, 3, "<p>" + a(40, 3, 1) + "</p>"),
        (40, 3, 1, 1, "<p>" + a(1, 1, 1) + "</p>"),
        (1, 1, 0, 0, "<p> <strong>Overview </strong>" + a(1, 1, 1) + " English summary</p>"),      # chapter summary: not used
        (1, 0, 0, 0, "<p>The Book of Genesis ... " + a(1, 1, 1) + "</p>"),                         # book introduction: not used
        (66, 1, 1, 1, "<p>" + a(1, 1, 1) + "</p>")])                                              # Revelation: not exported
    c.commit()
    c.close()


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def text_of(xhtml):
    return re.sub(r"<[^>]+>", "", xhtml.split("<body>")[1])


os.chdir(tempfile.mkdtemp())
fixture("db.sqlite")
tske("tske.sqlite")
Path("nr.txt").write_text("", encoding="utf-8")
before = sha("tske.sqlite")
OPTS = ["--db", "db.sqlite", "--modified", "2026-12-07T00:00:00Z", "--no-refs-file", "nr.txt"]
URL = "https://example.org/tske.cmt.mybible"

run(epub.main, *OPTS, "--out", "o/plain.epub")
err = run(epub.main, *OPTS, "--out", "o/x.epub", "--tske", "tske.sqlite", "--tske-url", URL)
z, zp = zipfile.ZipFile("o/x.epub"), zipfile.ZipFile("o/plain.epub")
files = z.namelist()
check("the TSKe module is opened read-only: its file is byte-for-byte unchanged", sha("tske.sqlite") == before)
check("without --tske there are no x/ pages and no licence page", not any(n.startswith("OEBPS/x/") or n.endswith("lisensi.xhtml") for n in zp.namelist()))
check("x pages exist only for chapters that have kept references", sorted(n for n in files if n.startswith("OEBPS/x/")) == ["OEBPS/x/GEN_001.xhtml", "OEBPS/x/MAT_003.xhtml"])
bad = [n for n in files if n.endswith((".xhtml", ".opf")) and not ET.fromstring(z.read(n)) is not None]
check("every part is well-formed XML", not bad)

x1 = z.read("OEBPS/x/GEN_001.xhtml").decode()
exp = ('Kej <a href="../ch/GEN_001.xhtml#v2">1:2\u20134</a>, <a href="../ch/GEN_001.xhtml#v4">1:4\u20132:1</a>; '
       'Kel <a href="../ch/EXO_001.xhtml#v1">1:1</a>; Mat <a href="../ch/MAT_003.xhtml#v1">3:1</a>')
check("x page: references sorted canonically, grouped by book with Indonesian abbreviations, ranges labelled, duplicates removed",
      exp in x1 and x1.count("MAT_003.xhtml#v1") == 2)            # once in verse 1's list, once in verse 3's
check("x page: English keyword headings are dropped; each entry heading links back to its verse",
      "keyword" not in x1 and "God:" not in x1 and '<h2 id="x1"><a href="../ch/GEN_001.xhtml#v1">Ayat 1</a></h2>' in x1 and 'id="x3"' in x1)
check("x page: a missing verse and the verse itself are dropped; a reference to a book that is not in the export (John) is kept as plain text, no link",
      "1:99" not in x1 and "1:1</a>, " not in x1.split("Ayat 1")[1].split("</section>")[0]
      and "; Yoh 1:1</p>" in x1 and "JHN" not in x1)
check("chapter/book-intro rows (verse 0, chapter 0) are not used", 'id="x0"' not in x1 and "English summary" not in x1)
check("Revelation row is ignored because Revelation is not in this export", "WH" not in x1 and "Why" not in "".join(z.read(n).decode() for n in files if n.startswith("OEBPS/x/")))

ch1 = z.read("OEBPS/ch/GEN_001.xhtml").decode()
check("chapter: verse numbers with references link to their entry (aria-label); others stay plain",
      '<sup class="vn" id="v1"><a href="../x/GEN_001.xhtml#x1" aria-label="Rujukan silang ayat 1">1</a></sup>' in ch1
      and '<sup class="vn" id="v3"><a href="../x/GEN_001.xhtml#x3" aria-label="Rujukan silang ayat 3">3</a></sup>' in ch1
      and '<sup class="vn" id="v2">2</sup>' in ch1 and "<a href=\"../x/" not in z.read("OEBPS/ch/GEN_002.xhtml").decode())
check("the reading text is identical with and without cross-references (only the verse-number markup differs)",
      text_of(ch1) == text_of(zp.read("OEBPS/ch/GEN_001.xhtml").decode()) and "Rujukan" not in text_of(ch1))

ns = {"o": "http://www.idpf.org/2007/opf"}
spine = [(r.get("idref"), r.get("linear")) for r in ET.fromstring(z.read("OEBPS/content.opf")).find("o:spine", ns)]
ids = [s[0] for s in spine]
check("spine: x pages are linear=no, after the dictionary and before the licence page and colophon",
      dict(spine)["x-GEN-001"] == "no" and dict(spine)["x-MAT-003"] == "no" and dict(spine)["lisensi"] is None
      and ids.index("x-GEN-001") > max(i for i, s in enumerate(ids) if s.startswith("d-")) and ids[-2:] == ["lisensi", "colophon"])

lic = z.read("OEBPS/lisensi.xhtml").decode()
check("licence page: the notice is verbatim (free of charge, notice with every distribution, copyright), cut before the module's own description",
      "must be distributed free of charge." in lic and "This copyright notice must be included with all distributions." in lic
      and "Copyright 2010-2014, Timothy S. Morton (www.BibleAnalyzer.com)" in lic and "no warranty" in lic
      and "MARKETING-SENTINEL" not in lic and "Enhanced and Expanded" not in lic)
check("licence page: Indonesian explanation, free of charge, and the link where the open copy is offered",
      "dibagikan secara gratis" in lic and f'<a href="{URL}">{URL}</a>' in lic)
nav = z.read("OEBPS/nav.xhtml").decode()
check("nav links the licence page; colophon mentions TSKe and that the EPUB is free",
      'href="lisensi.xhtml"' in nav and "dibagikan gratis" in z.read("OEBPS/colophon.xhtml").decode())

check("stats: references found, kept and dropped by reason are printed",
      "Cross-references (TSKe): 3 verses in 2 chapter files | references kept 7 of 10 "
      "(1 outside this export, kept as plain text; 1 without a verse anchor, 1 to the verse itself, 1 duplicates)" in err)
check("licence reminder is printed; no warning when --tske-url is given", "LICENCE (TSKe)" in err and "--tske-url not given" not in err)
err2 = run(epub.main, *OPTS, "--out", "o/nourl.epub", "--tske", "tske.sqlite")
check("without --tske-url a warning is printed and the page omits the link", "--tske-url not given" in err2 and "<a href=" not in zipfile.ZipFile("o/nourl.epub").read("OEBPS/lisensi.xhtml").decode())

def lint_pages(zf):
    bad = []
    for n in zf.namelist():
        if n.endswith(".xhtml"):
            body = zf.read(n).decode().split("<body>")[1]
            lv = [int(x) for x in re.findall(r"<h([1-6])[ >]", body)]
            if lv.count(1) != 1 or lv[0] != 1 or any(b - a > 1 for a, b in zip(lv, lv[1:])):
                bad.append((n, lv[:5]))
    return bad


check("a11y: every page of an EPUB with cross-references and a licence page has one h1 first and no skipped heading level", lint_pages(z) == [])

# ---- per-verse cap ----
err4 = run(epub.main, *OPTS, "--out", "o/cap.epub", "--tske", "tske.sqlite", "--max-xrefs", 2)
xc = zipfile.ZipFile("o/cap.epub").read("OEBPS/x/GEN_001.xhtml").decode()
check("--max-xrefs 2: the first 2 references in the module's order are kept (then sorted), the page says so, other verses are untouched",
      'Menampilkan 2 dari 5 rujukan: Kel <a href="../ch/EXO_001.xhtml#v1">1:1</a>; Mat <a href="../ch/MAT_003.xhtml#v1">3:1</a>' in xc
      and "Kej <a" not in xc.split('id="x3"')[0] and "Menampilkan" not in xc.split('id="x3"')[1]
      and "3 cut by --max-xrefs in 1 verses" in err4)
check("--max-xrefs 0 (default) keeps everything and prints no cap text", "Menampilkan" not in x1 and "cut by" not in err)

# ---- per-group EPUBs are self-contained ----
err5 = run(epub.main, *OPTS, "--out-dir", "o/grp", "--by-group", "--tske", "tske.sqlite", "--tske-url", URL)
zt = zipfile.ZipFile("o/grp/01_torah.epub")
xt = zt.read("OEBPS/x/GEN_001.xhtml").decode()
zg2 = zipfile.ZipFile("o/grp/06_gospels_acts.epub")
xm = zg2.read("OEBPS/x/MAT_003.xhtml").decode()
check("--by-group with --tske: links stay inside the group (Torah links Exodus), references to other groups are kept as plain text "
      "(Matthew in the Torah EPUB, Genesis in the Gospels EPUB) and counted",
      'href="../ch/EXO_001.xhtml#v1">1:1</a>' in xt and "; Mat 3:1" in xt and "MAT_003" not in xt
      and "Kej 1:1" in xm and "GEN_001" not in xm and "kept as plain text" in err5)

# ---- subsets and errors ----
err3 = run(epub.main, *OPTS, "--out", "o/gen.epub", "--tske", "tske.sqlite", "--book", "GEN")
zg = zipfile.ZipFile("o/gen.epub")
xg = zg.read("OEBPS/x/GEN_001.xhtml").decode()
check("--book GEN: references to books outside the export are plain text (no link, no page for them); a verse with only such references still gets its entry",
      "Kel 1:1" in xg and "EXO_001" not in xg and 'id="x3"' in xg and "Mat 3:1" in xg and "MAT_003" not in xg
      and "outside this export" in err3 and not any(n.startswith("OEBPS/x/MAT") for n in zg.namelist())
      and 'id="v3"><a href="../x/GEN_001.xhtml#x3"' in zg.read("OEBPS/ch/GEN_001.xhtml").decode())
err6 = run(epub.main, *OPTS, "--out", "o/gendrop.epub", "--tske", "tske.sqlite", "--book", "GEN", "--xref-outside", "drop")
zd = zipfile.ZipFile("o/gendrop.epub"); xd = zd.read("OEBPS/x/GEN_001.xhtml").decode()
check("--xref-outside drop: references to other books are dropped, a verse left with none gets no link and no entry, and the stats say so",
      "Kel" not in xd and "Mat" not in xd and "Yoh" not in xd and 'id="x3"' not in xd and "dropped;" in err6
      and '<sup class="vn" id="v3">3</sup>' in zd.read("OEBPS/ch/GEN_001.xhtml").decode())
Path("notamodule.sqlite").write_bytes(Path("db.sqlite").read_bytes())
check("a database that is not a commentary module stops with a clear error and writes nothing",
      "not a MySword commentary module" in run(epub.main, *OPTS, "--out", "o/bad.epub", "--tske", "notamodule.sqlite") and not os.path.exists("o/bad.epub"))
check("a missing TSKe file stops with a clear error",
      "TSKe module missing" in run(epub.main, *OPTS, "--out", "o/bad2.epub", "--tske", "nope.sqlite") and not os.path.exists("o/bad2.epub"))

# ---- real EPUBCheck, when available (also verifies every link and #fragment) ----
try:
    from epubcheck import EpubCheck
    for f in ("o/x.epub", "o/gen.epub", "o/grp/01_torah.epub", "o/grp/06_gospels_acts.epub"):
        res = EpubCheck(f)
        errors = [m for m in res.messages if m.level in ("ERROR", "FATAL")]
        for m in errors[:8]:
            print("   ", m.level, m.id, m.location, m.message)
        print(f"    EPUBCheck {f}: {len(res.messages)} messages ({len(errors)} errors)")
        check(f"EPUBCheck: no errors on {f}", res.valid and not errors)
except Exception as e:
    print(f"SKIP EPUBCheck ({type(e).__name__}: {e})")

print(f"\n{sum(results)}/{len(results)} checks passed")
sys.exit(0 if all(results) else 1)

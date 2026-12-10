#!/usr/bin/env python3
"""
Tests for export_epub.py, epub_dict.py and book_names_id.py on a toy database (no network). If the 'epubcheck'
package and Java are installed, the generated EPUB is also validated with the real EPUBCheck (which also verifies that
every internal link and #fragment resolves).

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
from collections import Counter
from pathlib import Path
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "testkit")]
import mkdb                       # noqa: E402
import export_epub as epub        # noqa: E402
import epub_dict as ed            # noqa: E402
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
    """mkdb's toy Bible (H5002/H3068/H113 in every Hebrew verse, G907/G3056 in MAT 3:1) plus lexicon columns the real
    schema has, a conjunction (G2532), stage 4 translations, and a Psalm-style title (GEN 3:0)."""
    mkdb.build(path)
    c = sqlite3.connect(path)
    for col in ("language", "word_form", "translit", "morph_brief"):
        c.execute(f"alter table lexicon_entry add column {col} text")
    c.execute("update lexicon_entry set language = case when estrong like 'H%' then 'hebrew' else 'greek' end, "
              "word_form = 'w' || estrong, translit = 't' || estrong, morph_brief = case when estrong like 'H%' then 'H:N-M' else 'G:N-M' end")
    c.execute("insert into lexicon_entry values (6,'G2532','G2532','and','greek','kai','kai','G:CONJ')")
    c.execute("insert into lexicon_gloss_translation values (6,'id','dan')")
    c.executescript("create table verse_translation(verse_id integer, language text, text text, model text, "
                    "prompt_version text, generated_at text, reviewed integer default 0, primary key(verse_id, language));")
    c.execute("insert into verse values (60, 1, 3, 0)")
    c.execute("insert into verse values (61, 1, 3, 1)")
    c.execute("insert into word values (90, 60, 1, 'hebrew', 'mizmor', 'miz', 'H4210', '[\"H4210\"]', 'HNcmsa', NULL)")
    c.execute("insert into word values (91, 61, 1, 'hebrew', 'lamah', 'la', 'H3068G', '[\"H9003\",\"H3068G\"]', 'HNcmsa', NULL)")
    c.execute("insert into word values (500, 8, 4, 'greek', 'kai', 'kai', 'G2532', NULL, 'CONJ', NULL)")
    c.executemany("insert into verse_translation (verse_id, language, text, model, prompt_version, generated_at) values (?,?,?,?,?,?)", [
        (1, "id", "¶ Pada mula{H5002} Allah menciptakan", "m", "v", "t"),
        (2, "id", "Bumi belum berbentuk & kosong", "m", "v", "t"),
        (3, "id", "¶ Berbahagialah orang itu{H3068} | yang tidak berjalan | dalam nasihat", "m", "v", "t"),
        (60, "id", "Untuk pemimpin | pujian{H4210}", "m", "v", "t"),
        (61, "id", "¶ Mengapa bangsa-bangsa ribut{H3068G}", "m", "v", "t"),
        (8, "id", "¶ Pada mulanya{G3056} adalah Firman{G907} dan{G2532}", "m", "v", "t")])
    c.commit()
    c.close()


def text_of(xhtml):
    return re.sub(r"<[^>]+>", "", xhtml.split("<body>")[1])


os.chdir(tempfile.mkdtemp())
fixture("db.sqlite")
Path("nr.txt").write_text("# test\nH0113  # lord\nZZZ\nG9999\n", encoding="utf-8")
MOD = "2026-12-07T00:00:00Z"
OPTS = ["--db", "db.sqlite", "--modified", MOD, "--no-refs-file", "nr.txt"]

# ---- book names ----
check("book names: all 66 canonical codes covered, abbreviations unique, no spaces in abbreviations",
      set(names.BOOKS_ID) == set(bec.CANONICAL_BOOK_ORDER) and len({a for _, a in names.BOOKS_ID.values()}) == 66
      and not any(" " in a for _, a in names.BOOKS_ID.values()))
check("book names: spot checks and fallbacks",
      names.name_id("JHN") == "Yohanes" and names.abbr_id("PSA") == "Mzm" and names.name_id("XXX", "Foo") == "Foo" and names.abbr_id("XXX") == "XXX")

# ---- linkify and Strong's helpers ----
st = Counter()
out = epub.linkify("Allah{H430}{H853}, {H5002} bumi{H8064}{H430}", {"H430": "dict/H0430.xhtml", "H8064": "dict/H8064.xhtml"}, st)
check("linkify: first tag with an entry becomes the link, the rest go to data-s, no tag is visible",
      '<a class="s" href="../dict/H0430.xhtml#H430" data-s="H853">Allah</a>' in out and "{" not in out
      and '<a class="s" href="../dict/H8064.xhtml#H8064" data-s="H430">bumi</a>' in out)
check("linkify: an orphan tag is dropped and counted; tags with no entry are counted; text is escaped",
      st["tags_orphan"] == 1 and st["tags_no_entry"] == 1 and st["links"] == 2 and epub.linkify("a<b{H1}", {}, Counter()) == "a&lt;b")
check("strong helpers: base, particle codes skipped, thousands separator",
      ed.base("G0746") == "G746" and ed.base("H7225G") == "H7225" and ed.base("H0122a") == "H122" and ed.real_base("H9003") is None
      and ed.num(13000) == "13.000")
found, notes = ed.load_no_refs("nr.txt")
check("no-refs file: numbers normalised, comments ignored, bad tokens reported, a missing file is only a note",
      found == {"H113", "G9999"} and any("'ZZZ'" in n and "line 3" in n for n in notes)
      and ed.load_no_refs("nope.txt")[0] == set() and "not found" in ed.load_no_refs("nope.txt")[1][0])

# ---- full toy export ----
err = run(epub.main, *OPTS, "--out", "o/t.epub")
z = zipfile.ZipFile("o/t.epub")
files = z.namelist()
check("zip: mimetype is the first entry, stored uncompressed, exact content",
      files[0] == "mimetype" and z.getinfo("mimetype").compress_type == zipfile.ZIP_STORED and z.read("mimetype") == b"application/epub+zip")
bad = []
for n in files:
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
check("opf: every manifest file exists in the zip, every spine item is in the manifest",
      all(f"OEBPS/{h}" in files for h in manifest.values()) and all(s in manifest for s in spine))
check("spine order: title, chapters in canonical order, dictionary pages, colophon",
      spine[0] == "title" and spine[-1] == "colophon" and spine[1:6] == ["c-GEN-001", "c-GEN-002", "c-GEN-003", "c-EXO-001", "c-MAT-003"]
      and all(s.startswith("d-") for s in spine[6:-1]) and len(spine) > 7)
nav = z.read("OEBPS/nav.xhtml").decode()
hrefs = re.findall(r'href="([^"#]+)"', nav)
check("nav: every link resolves; Indonesian book names; Hebrew and Greek dictionary sections",
      all(f"OEBPS/{h}" in files for h in hrefs) and "Kejadian" in nav and "Matius" in nav and "Genesis" not in nav
      and "Kamus Strong: Ibrani" in nav and "Kamus Strong: Yunani" in nav)

ch1 = z.read("OEBPS/ch/GEN_001.xhtml").decode()
check("chapter: Indonesian heading, book title on chapter 1 only, verse anchors",
      '<h1 class="bk">Kejadian</h1>' in ch1 and "<h2>Kejadian 1</h2>" in ch1 and 'id="v1"' in ch1 and 'id="v4"' in ch1
      and '<h1 class="ch">Kejadian 2</h1>' in z.read("OEBPS/ch/GEN_002.xhtml").decode() and "<h2" not in z.read("OEBPS/ch/GEN_002.xhtml").decode())
check("chapter: Strong's tags are invisible; the word before a tag is the link; reading text is unchanged",
      "{" not in ch1 and re.search(r'<a class="s" href="\.\./dict/H\d{4}\.xhtml#H5002">mula</a>', ch1)
      and "Pada mula Allah menciptakan" in text_of(ch1) and "&amp; kosong" in ch1 and "\u00b6" not in ch1)
check("chapter: verses 1-2 share a paragraph; paragraph mark starts a new one",
      re.search(r'<p><sup class="vn" id="v1">1</sup> Pada.*?<sup class="vn" id="v2">2</sup> Bumi', ch1, re.S) is not None)
check("chapter: verses without a translation fall back to joined glosses, one paragraph each, no links",
      re.search(r'<p><sup class="vn" id="v4">4</sup> ucapan TUHAN tuan</p>', ch1) is not None)
check("css sets no colours except inheriting for links", "color: inherit" in z.read("OEBPS/style.css").decode()
      and not re.search(r"color:\s*(#|rgb|[a-z]+;)(?!.*inherit)", z.read("OEBPS/style.css").decode().replace("currentColor", "").replace("inherit", "")))
ch3 = z.read("OEBPS/ch/GEN_003.xhtml").decode()
check("psalm-style title: verse 0 is an italic centred line with its anchor, no number",
      '<p class="st" id="v0"><em>Untuk pemimpin pujian</em></p>' in ch3)
check("poetry: lines separated by <br/> inside a poetry paragraph",
      'class="poetry"' in ch1 and "itu</a><br/>yang tidak berjalan<br/>dalam nasihat" in ch1)

# ---- dictionary and back-references ----
dicts = {n: z.read(n).decode() for n in files if n.startswith("OEBPS/dict/")}
alld = "".join(dicts.values())
sec = lambda b: re.search(rf'<section class="en" id="{b}">.*?</section>', alld, re.S).group(0)
check("dictionary: one entry per occurring base number with a lexicon entry; none for numbers with no entry (H4210)",
      all(f'id="{b}"' in alld for b in ("H5002", "H3068", "H113", "G907", "G3056", "G2532")) and 'id="H4210"' not in alld
      and "Dictionary: 6 entries" in err)
check("dictionary: heading, original word, transliteration, Indonesian and English gloss",
      'lang="he"' in sec("H5002") and "<i>tH5002</i>" in sec("H5002") and "<b>ucapan</b>" in sec("H5002") and "(utterance)" in sec("H5002")
      and 'lang="grc"' in sec("G3056") and "<b>firman</b>" in sec("G3056"))
check("dictionary: counts distinct verses; back-references are grouped by book, canonical order, Indonesian abbreviation",
      "Muncul di 7 ayat:" in sec("H5002") and "Kej" in sec("H5002") and "Kel" in sec("H5002")
      and sec("H5002").index("Kej") < sec("H5002").index("Kel")
      and '<a href="../ch/GEN_001.xhtml#v1">1:1</a>, <a href="../ch/GEN_001.xhtml#v2">1:2</a>' in sec("H5002")
      and '; Kel <a href="../ch/EXO_001.xhtml#v1">1:1</a>' in sec("H5002"))
check("dictionary: a Hebrew prefix particle (H9003) never becomes an entry; a verse is counted once per number",
      'id="H9003"' not in alld and "Muncul di 8 ayat:" in sec("H3068"))
check("exemptions: a conjunction (G2532) and a no-refs.txt number (H113) list no verses, only the count",
      "Muncul di 1 ayat. Daftar ayat tidak ditampilkan" in sec("G2532") and "<a " not in sec("G2532")
      and "Muncul di 7 ayat. Daftar ayat tidak ditampilkan" in sec("H113") and "<a " not in sec("H113"))
check("stats: links, orphan/no-entry tags, exemptions and unused no-refs numbers are reported; no dead links",
      "Strong's links:" in err and "no dictionary entry" in err and "1 conjunctions + 1 from nr.txt" in err
      and "1 numbers in nr.txt do not occur" in err and "H4210" not in err and "dead links" not in err
      and "1 Strong's numbers occur in the text but have no lexicon entry" in err)
check("every link from a chapter lands on an existing dictionary anchor, and every back-reference on a verse anchor",
      all(f'id="{m}"' in dicts[f"OEBPS/{h}"] for h, m in re.findall(r'href="\.\./(dict/[^"#]+)#([HG]\d+)"', "".join(
          z.read(n).decode() for n in files if n.startswith("OEBPS/ch/"))))
      and all(f'id="v{v}"' in z.read(f"OEBPS/ch/{c}_{int(ch):03d}.xhtml").decode()
              for c, ch, v in re.findall(r'\.\./ch/([A-Z0-9]+)_(\d+)\.xhtml#v(\d+)', alld)))

# ---- cap, no cap, packing ----
err = run(epub.main, *OPTS, "--out", "o/cap.epub", "--max-refs", 3)
alld = "".join(zipfile.ZipFile("o/cap.epub").read(n).decode() for n in zipfile.ZipFile("o/cap.epub").namelist() if n.startswith("OEBPS/dict/"))
check("--max-refs 3: 7-verse entry shows 3 links and says so; a 2-verse entry is untouched; capped entries counted",
      "Muncul di 7 ayat; 3 pertama:" in sec("H5002") and sec("H5002").count("<a ") == 3 and "capped at 3: 2" in err)
run(epub.main, *OPTS, "--out", "o/nocap.epub", "--max-refs", 0)
alld = "".join(zipfile.ZipFile("o/nocap.epub").read(n).decode() for n in zipfile.ZipFile("o/nocap.epub").namelist() if n.startswith("OEBPS/dict/"))
check("--max-refs 0: no cap", "Muncul di 7 ayat:" in sec("H5002") and sec("H5002").count("<a ") == 7)
err = run(epub.main, *OPTS, "--out", "o/small.epub", "--dict-kb", 1)
zs = zipfile.ZipFile("o/small.epub")
dnames = [n for n in zs.namelist() if n.startswith("OEBPS/dict/")]
check("--dict-kb 1: entries are packed into several files, Hebrew and Greek never share one",
      len(dnames) >= 3 and all(len({m for m in re.findall(r'<section class="en" id="([HG])', zs.read(n).decode())}) == 1 for n in dnames)
      and all(ET.fromstring(zs.read(n)) is not None for n in dnames))
check("missing --no-refs-file default is only a note", "not found" in run(epub.main, "--db", "db.sqlite", "--out", "o/nn.epub", "--modified", MOD, "--no-refs-file", "none.txt"))

# ---- misc output ----
check("summary: books, chapters, verses, words; verse text counts", "Books: 3 | chapters: 5 | verses: 10" in err and "words:" in err
      and "6 natural translation, 4 joined-gloss fallback, 0 empty" in err)
check("package report: file count, uncompressed size per part and link count; no big-book note on a toy EPUB",
      re.search(r"Package: \d+ files \| [\d.]+ MB uncompressed \(chapters [\d.]+, dictionary [\d.]+, other [\d.]+\) \| \d+ links", err)
      and "slow or seem to hang" not in err)
check("colophon page carries the sources", "Textus Receptus" in z.read("OEBPS/colophon.xhtml").decode())

# ---- subsets, filters and errors ----
err = run(epub.main, *OPTS, "--out", "o/nt.epub", "--testament", "NT")
znt = zipfile.ZipFile("o/nt.epub")
check("--testament NT: only Matthew; the dictionary lists only entries and verses present in this export",
      "Books: 1 | chapters: 1" in err and "Perjanjian Lama" not in znt.read("OEBPS/nav.xhtml").decode()
      and not any(n.startswith("OEBPS/dict/H") for n in znt.namelist()) and "dead links" not in err)
err = run(epub.main, *OPTS, "--out", "o/g.epub", "--book", "gen")
check("--book gen: case-insensitive, 3 chapters, no dead links", "chapters: 3" in err and "dead links" not in err)
check("unknown book code stops with a clear error and writes nothing",
      "unknown book code" in run(epub.main, "--db", "db.sqlite", "--out", "o/x.epub", "--book", "ZZZ") and not os.path.exists("o/x.epub"))
err = run(epub.main, "--db", "nope.sqlite", "--out", "o/y.epub")
check("a missing database stops with a clear error and creates nothing", "missing or empty" in err and not os.path.exists("nope.sqlite"))
run(epub.main, *OPTS, "--out", "o/t2.epub")
check("reproducible: same input and --modified give identical content",
      all(zipfile.ZipFile("o/t.epub").read(n) == zipfile.ZipFile("o/t2.epub").read(n) for n in zipfile.ZipFile("o/t.epub").namelist()))

# ---- preface (Markdown) ----
import epub_md as md  # noqa: E402
h, title = md.md_to_html("# Kata Pengantar\n\nIni **tebal**, *miring*, _juga_ dan `kode **x**`.\nBaris dua  \nbaris tiga.\n\n## Bagian\n\n- satu\n- dua\n\n"
                         "1. a\n2. b\n\n> kutipan\n> lanjut\n\n---\n<script>x()</script> [a](https://e.org/a_b_c?x=1&y=2) [bad](javascript:alert(1))\n")
check("markdown: headings, bold/italic, code protected from other rules, hard break, lists, quote, rule; the first heading is the title",
      title == "Kata Pengantar" and h.startswith("<h1>Kata Pengantar</h1><p>Ini <strong>tebal</strong>, <em>miring</em>, <em>juga</em> dan <code>kode **x**</code>.")
      and "Baris dua<br/>baris tiga." in h and "<h2>Bagian</h2><ul><li>satu</li><li>dua</li></ul><ol><li>a</li><li>b</li></ol>" in h
      and "<blockquote><p>kutipan lanjut</p></blockquote><hr/>" in h)
check("markdown: raw HTML is escaped, only http/https/mailto links are links, underscores inside a URL are not italics",
      "&lt;script&gt;x()&lt;/script&gt;" in h and "<script" not in h and '<a href="https://e.org/a_b_c?x=1&amp;y=2">' in h
      and "[bad](javascript:alert(1))" in h and "<a href=\"javascript" not in h)
check("markdown: the converted body is well-formed XML", ET.fromstring(f"<body>{h}</body>") is not None)
Path("pf.md").write_text("# Kata Pengantar\n\nSelamat membaca **Alkitab** ini. Lihat [situs](https://example.org).\n\n- satu\n- dua\n", encoding="utf-8")
err = run(epub.main, *OPTS, "--out", "o/pf.epub", "--preface", "pf.md")
zf = zipfile.ZipFile("o/pf.epub")
pf = zf.read("OEBPS/preface.xhtml").decode()
spf = [r.get("idref") for r in ET.fromstring(zf.read("OEBPS/content.opf")).find("o:spine", ns)]
check("preface: its own page after the title page, well-formed, with the converted text; the contents list links it; stats printed",
      spf[:3] == ["title", "preface", "c-GEN-001"] and 'epub:type="preface"' in pf and "<strong>Alkitab</strong>" in pf
      and ET.fromstring(zf.read("OEBPS/preface.xhtml")) is not None and 'href="preface.xhtml">Kata Pengantar</a>' in zf.read("OEBPS/nav.xhtml").decode()
      and "Preface: pf.md (" in err)
check("preface: no --preface and no sources/preface.md means no preface page", "OEBPS/preface.xhtml" not in zipfile.ZipFile("o/t.epub").namelist())
check("preface: an explicit file that does not exist stops with a clear error and writes nothing",
      "--preface file not found" in run(epub.main, *OPTS, "--out", "o/pf2.epub", "--preface", "nope.md") and not os.path.exists("o/pf2.epub"))
os.makedirs("sources", exist_ok=True)
Path("sources/preface.md").write_text("Tanpa judul.\n", encoding="utf-8")
run(epub.main, *OPTS, "--out", "o/pf3.epub")
z3 = zipfile.ZipFile("o/pf3.epub")
check("preface: sources/preface.md is used by default; without a heading the page is titled 'Kata Pengantar'",
      "Tanpa judul." in z3.read("OEBPS/preface.xhtml").decode() and 'href="preface.xhtml">Kata Pengantar</a>' in z3.read("OEBPS/nav.xhtml").decode())
run(epub.main, *OPTS, "--out-dir", "o/pfg", "--by-group")
check("preface: every EPUB of --by-group carries it", sorted(os.listdir("o/pfg")) == ["01_torah.epub", "06_gospels_acts.epub"]
      and all("Tanpa judul." in zipfile.ZipFile(f"o/pfg/{f}").read("OEBPS/preface.xhtml").decode() for f in os.listdir("o/pfg")))
os.remove("sources/preface.md")

# ---- accessibility lint on every generated page ----
def lint(zf):
    """Problems per XHTML page: language, title, exactly one h1, no skipped heading level, links with a name, unique ids."""
    problems = []
    for n in zf.namelist():
        if not n.endswith(".xhtml"):
            continue
        s = zf.read(n).decode()
        body = s.split("<body>")[1]
        levels = [int(x) for x in re.findall(r"<h([1-6])[ >]", body)]
        if 'lang="' not in s.split("<head>")[0] or not re.search(r"<title>[^<]+</title>", s):
            problems.append((n, "lang/title"))
        if levels.count(1) != 1 or any(b - a > 1 for a, b in zip(levels, levels[1:])) or levels[0] != 1:
            problems.append((n, f"headings {levels[:6]}"))
        for attrs, inner in re.findall(r"<a ([^>]*)>(.*?)</a>", body):
            if not re.sub(r"<[^>]+>", "", inner).strip() and "aria-label" not in attrs:
                problems.append((n, "link without a name"))
        ids = re.findall(r'\sid="([^"]+)"', body)
        if len(ids) != len(set(ids)):
            problems.append((n, "duplicate ids"))
    return problems


zx = zipfile.ZipFile("o/t.epub")
check("a11y lint (toy EPUB): every page has lang and title, exactly one h1 first, no skipped heading level, named links, unique ids",
      lint(zx) == [])
check("a11y lint (EPUB with a Markdown preface)", lint(zipfile.ZipFile("o/pf.epub")) == [])
opf_text = zx.read("OEBPS/content.opf").decode()
check("accessibility metadata: access mode, features, hazard and a summary that makes no WCAG conformance claim",
      all(k in opf_text for k in ("schema:accessMode", "schema:accessModeSufficient", "tableOfContents", "readingOrder",
                                  "structuralNavigation", "schema:accessibilityHazard", "schema:accessibilitySummary"))
      and "conformsTo" not in opf_text)
check("css: no opacity (it would lower text contrast); links keep a non-colour cue",
      "opacity" not in zx.read("OEBPS/style.css").decode() and "border-bottom: 1px dotted" in zx.read("OEBPS/style.css").decode())

# ---- Greek and Hebrew fonts ----
nfc = epub.page("t", "<p>\u1f75\u1f79 \u03b1\u0301 \u1f38</p>", "id").decode()
check("page(): text is normalised to NFC (oxia letters become tonos letters, combining accents compose); polytonic letters stay",
      "\u03ae\u03cc" in nfc and "\u03ac" in nfc and "\u1f75" not in nfc and "\u1f79" not in nfc and "\u1f38" in nfc)
css = z.read("OEBPS/style.css").decode()
check("css: Greek and Hebrew font stacks with polytonic-capable Windows fonts, one selector per rule (a bad selector must not drop a rule)",
      re.search(r'^\.gr \{[^}]*"Palatino Linotype"[^}]*"Times New Roman"', css, re.M) and re.search(r'^\[lang="grc"\] \{', css, re.M)
      and re.search(r'^\.he \{[^}]*"Times New Roman"', css, re.M) and "," not in css.split(".gr {")[0].split("}")[-1])
check("dictionary: original words carry both lang and class so simple readers can pick the font",
      '<span lang="grc" class="gr">' in sec("G3056") and '<span lang="he" class="he">' in sec("H5002"))

# ---- groups ----
check("groups: the 8 groups cover each of the 66 canonical books exactly once, with the stage 3 group names",
      sorted(c for _, codes in names.GROUPS.values() for c in codes) == sorted(bec.CANONICAL_BOOK_ORDER)
      and list(names.GROUPS) == ["torah", "historical", "wisdom", "major_prophets", "minor_prophets", "gospels_acts",
                                 "pauline_epistles", "general_epistles_revelation"])
try:
    names.parse_groups("torah,nope")
    check("parse_groups: an unknown group exits with the valid names", False)
except SystemExit as e:
    check("parse_groups: an unknown group exits with the valid names", "unknown group(s): nope" in str(e) and "torah" in str(e))
check("parse_groups: order kept, case and spaces ignored", names.parse_groups(" Wisdom , torah") == ["wisdom", "torah"])
opf_of = lambda f: zipfile.ZipFile(f).read("OEBPS/content.opf").decode()
err = run(epub.main, *OPTS, "--out", "o/torah.epub", "--group", "torah")
zt = zipfile.ZipFile("o/torah.epub")
check("--group torah: only Genesis and Exodus; title carries the Indonesian group name; no Greek dictionary",
      "Books: 2 | chapters: 4" in err and "<dc:title>Vox Antiqua: Taurat</dc:title>" in opf_of("o/torah.epub")
      and "Yunani" not in zt.read("OEBPS/nav.xhtml").decode() and "Matius" not in zt.read("OEBPS/nav.xhtml").decode()
      and not any(n.startswith("OEBPS/dict/G") for n in zt.namelist()) and "expected 1189" not in err)
err = run(epub.main, *OPTS, "--out", "o/two.epub", "--group", "torah,gospels_acts")
check("--group torah,gospels_acts: one EPUB with both groups' books and both labels in the title",
      "Books: 3 | chapters: 5" in err and "Vox Antiqua: Taurat, Injil dan Kisah Para Rasul" in opf_of("o/two.epub"))
err = run(epub.main, *OPTS, "--out-dir", "o/groups", "--by-group")
gfiles = sorted(os.listdir("o/groups"))
check("--by-group: one EPUB per group that has books (01_torah, 06_gospels_acts), the others are skipped with a message",
      gfiles == ["01_torah.epub", "06_gospels_acts.epub"] and "[02 historical] no books in this database for the group; skipped" in err
      and "== 01 torah: Taurat ==" in err)
ids = [re.search(r"urn:uuid:([0-9a-f-]+)", opf_of(f"o/groups/{f}")).group(1) for f in gfiles]
check("--by-group: every EPUB has its own title and identifier and its own statistics block",
      len(set(ids)) == 2 and "Vox Antiqua: Injil dan Kisah Para Rasul" in opf_of("o/groups/06_gospels_acts.epub")
      and err.count("Package:") == 2 and err.count("Dictionary:") == 2)
check("a11y lint (by-group EPUBs, with TSKe-free dictionary pages)", all(lint(zipfile.ZipFile(f"o/groups/{f}")) == [] for f in os.listdir("o/groups")))
check("--by-group: summary table and totals", "TOTAL: 2 EPUBs, 5 chapters, 10 verses" in err and "01_torah" in err.split("Group ")[-1]
      and "06_gospels_acts" in err.split("Group ")[-1])
err = run(epub.main, *OPTS, "--out-dir", "o/g2", "--by-group", "--group", "gospels_acts,wisdom")
check("--by-group --group: only the named groups (and only those with books)", os.listdir("o/g2") == ["06_gospels_acts.epub"])
check("--by-group without --out-dir is an error", "--by-group needs --out-dir" in run(epub.main, *OPTS, "--by-group"))
check("--by-group with --out is an error", "use --out-dir with --by-group" in run(epub.main, *OPTS, "--by-group", "--out-dir", "o/q", "--out", "o/q.epub"))
check("no --out and no --by-group is an error", "--out is required" in run(epub.main, *OPTS))
check("an unknown group stops with a clear error and writes nothing",
      "unknown group(s): zzz" in run(epub.main, *OPTS, "--out", "o/z.epub", "--group", "zzz") and not os.path.exists("o/z.epub"))
check("a group that does not match --testament gives the no-books error",
      "no matching books" in run(epub.main, *OPTS, "--out", "o/z2.epub", "--group", "torah", "--testament", "NT"))

# ---- real EPUBCheck, when available ----
try:
    from epubcheck import EpubCheck
    for f in ("o/t.epub", "o/small.epub", "o/nt.epub", "o/torah.epub", "o/groups/01_torah.epub", "o/groups/06_gospels_acts.epub", "o/pf.epub"):
        res = EpubCheck(f)
        errors = [m for m in res.messages if m.level in ("ERROR", "FATAL")]
        for m in errors[:8]:
            print("   ", m.level, m.id, m.location, m.message)
        print(f"    EPUBCheck {f}: {len(res.messages)} messages ({len(errors)} errors)")
        check(f"EPUBCheck: no errors on {f}", res.valid and not errors)
except Exception as e:                                     # not installed, or no Java
    print(f"SKIP EPUBCheck ({type(e).__name__}: {e})")

print(f"\n{sum(results)}/{len(results)} checks passed")
sys.exit(0 if all(results) else 1)

#!/usr/bin/env python3
"""
Export the natural Indonesian Bible as one EPUB 3 file: reading text (M1), invisible Strong's links and dictionary
pages (M2), back-references from each dictionary entry to its verses (M3, see epub_dict.py), and TSKe
cross-references in separate per-chapter files with the module's licence page (M4, see epub_xref.py).

One XHTML file per chapter (ch/GEN_001.xhtml), a navigation document (testament > book > chapter), a title page and a
colophon, all inside a single .epub (a zip; written directly, no pandoc, so every id and link is under our control).
Verse text comes from verse_translation (stage 4); a verse without one falls back to its joined word glosses, as the
Markdown exporter does, and gets its own paragraph. Paragraph (¶) and poetry (" | ") marks are honoured; a Psalm title
(verse 0) is a centred italic line. Every verse number is an anchor (id="v16") for the later cross-reference and
dictionary. A Strong's tag {G746} after a translated word is never shown: it turns the word before it into a link
to its dictionary entry (a word with several tags links the first one that has an entry). Tags with no word before
them are dropped. Dictionary entries list the verses where the number occurs, at most --max-refs per entry
(default 300, 0 = no cap); conjunctions and the Strong's numbers in --no-refs-file get no verse list, only a count.

Usage:
  export_epub.py --db output/interlinear.sqlite --out output/exports/vox_antiqua.epub
  export_epub.py --db ... --out ... --book GEN,PSA      (or --testament NT) to test on a few books first
  export_epub.py --db ... --out torah.epub --group torah            one EPUB from one or more groups (comma-separated)
  export_epub.py --db ... --out-dir output/epub --by-group          one EPUB per group (all 8, or those named by --group)
Groups (same names as generate_ai_glosses.py): torah, historical, wisdom, major_prophets, minor_prophets, gospels_acts,
pauline_epistles, general_epistles_revelation. Each EPUB is self-contained: its dictionary, back-references and
cross-references only point inside it (references to books in other groups are dropped and counted), which keeps every file
light for readers that load the whole book at once.
  export_epub.py --db ... --out ... --max-refs 100 --no-refs-file sources/no-refs.txt
  export_epub.py --db ... --out ... --preface sources/preface.md   (default: sources/preface.md when it exists)

The preface is a Markdown file (subset, see epub_md.py) put after the title page of every EPUB written, including each
EPUB of --by-group. Its first heading is the page title in the contents list.
  export_epub.py --db ... --out ... --tske tske.cmt.mybible --tske-url https://example.org/tske.cmt.mybible

With --tske the verse number of every verse that has cross-references links to its entry in x/BOOK_NNN.xhtml (the
reading text itself carries no cross-reference markup). TSKe's licence requires the EPUB to be free of charge, its
notice to travel with it (written to lisensi.xhtml) and the TSKe text to be offered separately in an open format.
"""
import argparse
import copy
import re
import sqlite3
import sys
import unicodedata
import uuid
import zipfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr

sys.path.insert(0, str(Path(__file__).parent))
import bible_export_common as bec
import epub_dict
import epub_md
import epub_xref
from book_names_id import GROUPS, name_id, parse_groups

LANG_DEFAULT = "id"
PILCROW = "\u00b6"
EXPECTED_CHAPTERS = 1189          # 929 OT + 260 NT, standard English numbering

CSS = """body { margin: 0 5%; line-height: 1.7; }
h1, h2 { text-align: center; line-height: 1.3; }
h1 { margin: 1.5em 0 .5em; }
h2 { margin: 1.2em 0 .8em; font-size: 1.3em; }
p { margin: 0 0 .9em; text-align: left; orphans: 2; widows: 2; }
p.poetry { padding-left: 2em; text-indent: -2em; }
p.st { text-align: center; font-style: italic; }
p.c { text-align: center; }
sup.vn { font-size: .65em; line-height: 0; font-weight: bold; margin-right: .15em; }
sup.vn a { color: inherit; text-decoration: none; }
sup.vn a:focus, sup.vn a:hover { outline: 2px solid currentColor; outline-offset: 1px; }
section.xr { margin: 0 0 1em; }
a.s { color: inherit; text-decoration: none; border-bottom: 1px dotted currentColor; }
a.s:focus, a.s:hover { outline: 2px solid currentColor; outline-offset: 1px; }
section.en { margin: 0 0 1.4em; }
h1.pg, h1.ch { margin: 1.2em 0 .8em; font-size: 1.3em; }
section.en h2, section.xr h2 { margin: 1.2em 0 .3em; font-size: 1.05em; text-align: left; }
p.gl { margin: 0 0 .2em; }
p.rc { margin: .3em 0 0; font-size: .92em; }
span.e { font-size: .9em; }
nav ol { list-style: none; padding-left: 1.2em; }
.gr { font-family: "Palatino Linotype", "Times New Roman", "Cambria", "Gentium Plus", "Cardo", "Noto Serif", serif; }
[lang="grc"] { font-family: "Palatino Linotype", "Times New Roman", "Cambria", "Gentium Plus", "Cardo", "Noto Serif", serif; }
.he { font-family: "Times New Roman", "Ezra SIL", "SBL Hebrew", "Cardo", "Noto Serif Hebrew", "David", serif; }
[lang="he"] { font-family: "Times New Roman", "Ezra SIL", "SBL Hebrew", "Cardo", "Noto Serif Hebrew", "David", serif; }
"""

TAG = re.compile(r"\{([HG])0*(\d+)[A-Za-z]?\}")
WORD_TAGS = re.compile(r"(\w[\w'\u2019-]*)((?:\{[HG]\d+[A-Za-z]?\})+)")   # a word immediately followed by its tag(s)

COLOPHON = [
    "Teks sumber: Textus Receptus untuk Perjanjian Baru (Robinson, domain publik) dan Teks Masoret untuk Perjanjian Lama "
    "(Kodeks Leningrad melalui STEPBible TAHOT, CC BY 4.0).",
    "Leksikon dan kode morfologi: STEPBible TBESG, TBESH, TEGMC dan TEHMC (CC BY 4.0).",
    "Terjemahan Indonesia dihasilkan dengan bantuan model bahasa dari glos kata demi kata, secara harfiah dan sederhana, "
    "dengan ejaan menurut EYD Edisi V.",
]

PAGE = """<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" lang="{lang}" xml:lang="{lang}">
<head><meta charset="utf-8"/><title>{title}</title><link rel="stylesheet" type="text/css" href="{css}"/></head>
<body>{body}</body>
</html>
"""


def page(title, body, lang, css="style.css"):
    """XHTML bytes. Text is normalised to NFC: it turns the Greek oxia letters (U+1F71, U+1F75, ...) that the lexicon uses
    into their standard tonos twins (U+03AC, U+03AE, ...), which far more fonts have."""
    return unicodedata.normalize("NFC", PAGE.format(title=escape(title), body=body, lang=lang, css=css)).encode("utf-8")


def verse_parts(conn, verse_id, lang, stats):
    """(parts, paragraph_start, kind) for one verse; parts are the poetry lines (Strong's tags still in), kind is
    'text' or 'gloss'."""
    text = bec.get_verse_translation(conn, verse_id, lang, tagged=True)
    if text and text.strip():
        stats["translated"] += 1
        text = text.strip()
        start = text.startswith(PILCROW)
        parts = [p.strip() for p in text.lstrip(PILCROW).split("|") if p.strip()]
        return parts, start, "text"
    words = bec.get_words_for_verse(conn, verse_id, lang)
    text = " ".join(w["gloss"] for w in words if w["gloss"] and w["gloss"] != "-" and not w["gloss"].startswith("("))
    if text:
        stats["fallback"] += 1
        return [text], True, "gloss"
    stats["empty"] += 1
    return [], False, "gloss"


def linkify(part, entry_file, stats):
    """Escaped HTML for one text line: each word followed by Strong's tags becomes <a class="s"> to its dictionary
    entry (first tag that has one; the others go to data-s); tags with no word before them are dropped."""
    out, pos, used = [], 0, 0
    for m in WORD_TAGS.finditer(part):
        out.append(escape(TAG.sub("", part[pos:m.start()])))
        nums = [f"{h}{int(n)}" for h, n in TAG.findall(m.group(2))]
        used += len(nums)
        target = next((n for n in nums if n in entry_file), None)
        stats["tags"] += len(nums)
        stats["tags_no_entry"] += sum(n not in entry_file for n in nums)
        if target:
            extra = " ".join(n for n in nums if n != target)
            data = f' data-s="{extra}"' if extra else ""
            out.append(f'<a class="s" href="../{entry_file[target]}#{target}"{data}>{escape(m.group(1))}</a>')
            stats["links"] += 1
        else:
            out.append(escape(m.group(1)))
        pos = m.end()
    out.append(escape(TAG.sub("", part[pos:])))
    orphans = len(TAG.findall(part)) - used
    stats["tags"] += orphans
    stats["tags_orphan"] += orphans
    return "".join(out)


def paragraph_html(items):
    """items: [(verse, html_lines)]. Poetry paragraphs put each verse and each line on its own line."""
    poetry = any(len(lines) > 1 for _, lines in items)
    sep = "<br/>" if poetry else " "
    body = sep.join(f'<sup class="vn" id="v{v}">{v}</sup> ' + "<br/>".join(lines) for v, lines in items)
    return f'<p class="poetry">{body}</p>' if poetry else f"<p>{body}</p>"


def render_chapter(conn, code, book_name, chapter, verses, first, lang, entry_file, stats, anchors):
    """XHTML body for one chapter; verses = [(verse_id, verse_no)]. anchors collects (code, chapter, verse) of every
    verse anchor written, so back-references can be checked against it."""
    if first:                                                 # every document has exactly one h1 and no skipped levels
        html = [f'<h1 class="bk">{escape(book_name)}</h1>', f"<h2>{escape(book_name)} {chapter}</h2>"]
    else:
        html = [f'<h1 class="ch">{escape(book_name)} {chapter}</h1>']
    current = []

    def flush():
        if current:
            html.append(paragraph_html(current))
            current.clear()

    for verse_id, v in verses:
        parts, start, kind = verse_parts(conn, verse_id, lang, stats)
        stats["verses"] += 1
        if not parts:
            continue
        stats["words"] += len(TAG.sub("", " ".join(parts)).split())
        anchors.add((code, chapter, v))
        if v == 0:                                           # Psalm title: its own italic line
            flush()
            html.append(f'<p class="st" id="v0"><em>{linkify(" ".join(parts), entry_file, stats)}</em></p>')
            continue
        lines = [linkify(p, entry_file, stats) if kind == "text" else escape(p) for p in parts]
        if start or kind == "gloss" or not current:
            flush()
        current.append((v, lines))
        if kind == "gloss":                                  # fallback verses stand alone
            flush()
    flush()
    return f'<section epub:type="chapter">{"".join(html)}</section>'


def nav_html(entries, dict_sections, lang, extra=(), front=()):
    """entries: [(testament_label, [(book_name, [(chapter, href)])])]; dict_sections: [(label, [(text, href)])]."""
    out = ['<nav epub:type="toc" id="toc"><h1>Daftar Isi</h1><ol><li><a href="title.xhtml">Judul</a></li>'
           + "".join(f'<li><a href="{href}">{escape(text)}</a></li>' for text, href in front)]
    for label, books in entries:
        out.append(f"<li><span>{escape(label)}</span><ol>")
        for name, chapters in books:
            out.append(f'<li><a href="{chapters[0][1]}">{escape(name)}</a><ol>')
            out.extend(f'<li><a href="{href}">{ch}</a></li>' for ch, href in chapters)
            out.append("</ol></li>")
        out.append("</ol></li>")
    for label, links in dict_sections:
        out.append(f"<li><span>{escape(label)}</span><ol>"
                   + "".join(f'<li><a href="{href}">{escape(text)}</a></li>' for text, href in links) + "</ol></li>")
    out.extend(f'<li><a href="{href}">{escape(text)}</a></li>' for text, href in extra)
    out.append('<li><a href="colophon.xhtml">Sumber dan Lisensi</a></li></ol></nav>')
    out.append('<nav epub:type="landmarks" hidden="hidden"><h2>Landmarks</h2><ol>'
               '<li><a epub:type="titlepage" href="title.xhtml">Judul</a></li>'
               f'<li><a epub:type="bodymatter" href="{entries[0][1][0][1][0][1]}">Mulai membaca</a></li></ol></nav>')
    return page("Daftar Isi", "".join(out), lang)


def opf_xml(title, author, lang, items, modified):
    ident = uuid.uuid5(uuid.NAMESPACE_URL, f"vox-antiqua:{title}:{lang}")
    manifest = "".join(
        f'<item id="{i}" href="{h}" media-type="{m}"{f" properties={quoteattr(p)}" if p else ""}/>' for i, h, m, p, _ in items)
    spine = "".join(f'<itemref idref="{i}"' + (' linear="no"' if s == "no" else "") + "/>" for i, _, _, _, s in items if s)
    return ('<?xml version="1.0" encoding="utf-8"?>\n'
            f'<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="uid" xml:lang="{lang}">'
            '<metadata xmlns:dc="http://purl.org/dc/elements/1.1/">'
            f'<dc:identifier id="uid">urn:uuid:{ident}</dc:identifier><dc:title>{escape(title)}</dc:title>'
            f'<dc:language>{lang}</dc:language><dc:creator>{escape(author)}</dc:creator>'
            f'<meta property="dcterms:modified">{modified}</meta>' + ACCESS_META + "</metadata>"
            f"<manifest>{manifest}</manifest><spine>{spine}</spine></package>").encode("utf-8")


ACCESS_META = (
    '<meta property="schema:accessMode">textual</meta><meta property="schema:accessModeSufficient">textual</meta>'
    '<meta property="schema:accessibilityFeature">tableOfContents</meta><meta property="schema:accessibilityFeature">readingOrder</meta>'
    '<meta property="schema:accessibilityFeature">structuralNavigation</meta><meta property="schema:accessibilityHazard">none</meta>'
    '<meta property="schema:accessibilitySummary">Teks Alkitab berupa teks biasa dengan daftar isi, urutan baca yang jelas dan judul '
    'bertingkat. Kata Strong dan rujukan silang adalah tautan teks. Kepatuhan WCAG belum diverifikasi secara formal.</meta>')

CONTAINER = ('<?xml version="1.0" encoding="utf-8"?>\n'
             '<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles>'
             '<rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/>'
             "</rootfiles></container>").encode("utf-8")


def select_books(conn, book_arg, testament, codes=None, allow_empty=False):
    """Books matching --book / --testament and, when given, the list of codes (a group). Exits when none match,
    unless allow_empty."""
    books = bec.get_books(conn)
    if codes is not None:
        books = [b for b in books if b[1] in codes]
    if book_arg:
        wanted = [b.strip().upper() for b in book_arg.split(",") if b.strip()]
        unknown = [w for w in wanted if w not in {b[1] for b in books}]
        if unknown:
            sys.exit(f"ERROR: unknown book code(s): {', '.join(unknown)}")
        books = [b for b in books if b[1] in wanted]
    if testament:
        books = [b for b in books if b[3] == testament]
    if not books and not allow_empty:
        sys.exit("ERROR: no matching books")
    return books


def build(conn, books, a):
    stats, chapters_total, anchors = Counter(), 0, set()
    chapter_hrefs, book_names = {}, {}
    dic = epub_dict.build_dictionary(conn, {b[1] for b in books}, a.language, a.max_refs, a.no_refs_file, a.dict_kb * 1024)
    entry_file = dic["entry_file"]
    items = [("nav", "nav.xhtml", "application/xhtml+xml", "nav", False),
             ("css", "style.css", "text/css", None, False),
             ("title", "title.xhtml", "application/xhtml+xml", None, True)]
    files = {"style.css": CSS.encode("utf-8")}
    files["title.xhtml"] = page(a.title, f'<h1>{escape(a.title)}</h1><p class="c">{escape(a.subtitle)}</p>', a.language)
    nav_entries = {"OT": ("Perjanjian Lama", []), "NT": ("Perjanjian Baru", [])}
    front = []
    if a.preface:                                             # Markdown preface after the title page
        body, ptitle = epub_md.md_to_html(a.preface.read_text(encoding="utf-8"))
        ptitle = ptitle or "Kata Pengantar"
        files["preface.xhtml"] = page(ptitle, f'<section epub:type="preface">{body}</section>', a.language)
        items.append(("preface", "preface.xhtml", "application/xhtml+xml", None, True))
        front.append((ptitle, "preface.xhtml"))
        stats["preface_words"] = len(re.sub(r"<[^>]+>", " ", body).split())

    for book_id, code, name, testament, _ in books:
        book_name = book_names[code] = name_id(code, name)
        by_chapter = {}
        for verse_id, chapter, verse in bec.get_verses_for_book(conn, book_id):
            by_chapter.setdefault(chapter, []).append((verse_id, verse))
        chapter_links = []
        for n, (chapter, verses) in enumerate(sorted(by_chapter.items())):
            href = f"ch/{code}_{chapter:03d}.xhtml"
            body = render_chapter(conn, code, book_name, chapter, verses, n == 0, a.language, entry_file, stats, anchors)
            files[href] = page(f"{book_name} {chapter}", body, a.language, css="../style.css")
            chapter_hrefs[(code, chapter)] = href
            items.append((f"c-{code}-{chapter:03d}", href, "application/xhtml+xml", None, True))
            chapter_links.append((chapter, href))
        chapters_total += len(chapter_links)
        stats["books"] += 1
        nav_entries[testament][1].append((book_name, chapter_links))

    sections = {"H": ("Kamus Strong: Ibrani", []), "G": ("Kamus Strong: Yunani", [])}
    for href, title, label, body in dic["pages"]:
        files[href] = page(title, body, a.language, css="../style.css")
        items.append((f"d-{href[5:-6]}", href, "application/xhtml+xml", None, True))
        sections[href[5]][1].append((label, href))
    extra_nav, colophon = [], list(COLOPHON)
    if a.tske:                                                # M4: cross-references + the module's licence page
        tconn = epub_xref.open_tske(a.tske)
        xr, xstats = epub_xref.collect(tconn, {b[1] for b in books}, anchors, a.max_xrefs, a.xref_outside)
        lic_title, lic_paragraphs = epub_xref.licence(tconn)
        tconn.close()
        for (code, chapter), href in chapter_hrefs.items():   # canonical order
            verses = xr.get((code, chapter))
            if not verses:
                continue
            files[href] = epub_xref.link_verses(files[href].decode("utf-8"), code, chapter, verses).encode("utf-8")
            xhref = f"x/{code}_{chapter:03d}.xhtml"
            files[xhref] = page(f"Rujukan silang {book_names[code]} {chapter}",
                                epub_xref.page_body(code, book_names[code], chapter, verses), a.language, css="../style.css")
            items.append((f"x-{code}-{chapter:03d}", xhref, "application/xhtml+xml", None, "no"))   # reached by links only
            stats["xref_pages"] += 1
        files["lisensi.xhtml"] = page("Lisensi TSKe", epub_xref.licence_body(lic_title, lic_paragraphs, a.tske_url), a.language)
        items.append(("lisensi", "lisensi.xhtml", "application/xhtml+xml", None, True))
        extra_nav.append(("Lisensi TSKe", "lisensi.xhtml"))
        colophon.append(f"Rujukan silang: {lic_title} oleh Timothy S. Morton. EPUB ini dibagikan gratis; lihat halaman Lisensi TSKe.")
        stats.update({f"xref_{k}": v for k, v in xstats.items()})
    entries = [e for e in nav_entries.values() if e[1]]
    files["nav.xhtml"] = nav_html(entries, [s for s in sections.values() if s[1]], a.language, extra_nav, front)
    files["colophon.xhtml"] = page("Sumber dan Lisensi", "<h1>Sumber dan Lisensi</h1>" + "".join(
        f"<p>{escape(t)}</p>" for t in colophon), a.language)
    items.append(("colophon", "colophon.xhtml", "application/xhtml+xml", None, True))
    stats["chapters"] = chapters_total
    stats.update({f"dict_{k}": v for k, v in dic["stats"].items()})
    stats["dict_pages"] = len(dic["pages"])
    stats["dict_dead_refs"] = len(dic["targets"] - anchors)
    return files, items, stats, dic["notes"]


BIG_MB = 30                       # uncompressed size above which a note about slow readers is printed


def package_report(files):
    """(line, total_mb): file count, uncompressed size per part and link count, to see what makes a package heavy.
    Readers that load the whole book at once (SumatraPDF) slow down with size and with the number of links."""
    parts = {"chapters": "ch/", "dictionary": "dict/", "cross-references": "x/"}
    size, links = Counter(), 0
    for name, data in files.items():
        key = next((k for k, pre in parts.items() if name.startswith(pre)), "other")
        size[key] += len(data)
        links += data.count(b"<a ")
    total = sum(size.values()) / 1e6
    detail = ", ".join(f"{k} {size[k] / 1e6:.1f}" for k in list(parts) + ["other"] if size[k])
    return f"Package: {len(files) + 2} files | {total:.1f} MB uncompressed ({detail}) | {links} links", total


def write_epub(path, files, items, a):
    modified = a.modified or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w") as z:
        z.writestr(zipfile.ZipInfo("mimetype"), "application/epub+zip")          # first entry, stored uncompressed
        z.writestr("META-INF/container.xml", CONTAINER, compress_type=zipfile.ZIP_DEFLATED)
        z.writestr("OEBPS/content.opf", opf_xml(a.title, a.author, a.language, items, modified), compress_type=zipfile.ZIP_DEFLATED)
        for name, data in files.items():
            z.writestr(f"OEBPS/{name}", data, compress_type=zipfile.ZIP_DEFLATED)


def report(stats, files, a, out, full):
    """Print the statistics of one export; returns (uncompressed MB, zipped KB)."""
    print(f"Books: {stats['books']} | chapters: {stats['chapters']} | verses: {stats['verses']} | words: {stats['words']}", file=sys.stderr)
    print(f"Verse text: {stats['translated']} natural translation, {stats['fallback']} joined-gloss fallback, "
          f"{stats['empty']} empty", file=sys.stderr)
    if full and stats["chapters"] != EXPECTED_CHAPTERS:
        print(f"  WARNING: {stats['chapters']} chapters, expected {EXPECTED_CHAPTERS}", file=sys.stderr)
    if a.preface:
        print(f"Preface: {a.preface} ({stats['preface_words']} words)", file=sys.stderr)
    print(f"Strong's links: {stats['links']} words linked from {stats['tags']} tags "
          f"({stats['tags_orphan']} orphan tags dropped, {stats['tags_no_entry']} tags with no dictionary entry)", file=sys.stderr)
    print(f"Dictionary: {stats['dict_entries']} entries in {stats['dict_pages']} files | verse links listed: "
          f"{stats['dict_refs_listed']} | capped at {a.max_refs}: {stats['dict_capped']} | no list: "
          f"{stats['dict_exempt_conj']} conjunctions + {stats['dict_exempt_file']} from {a.no_refs_file.name}", file=sys.stderr)
    if stats["dict_occur_no_entry"]:
        print(f"  NOTE: {stats['dict_occur_no_entry']} Strong's numbers occur in the text but have no lexicon entry", file=sys.stderr)
    if stats["dict_no_refs_unused"]:
        print(f"  NOTE: {stats['dict_no_refs_unused']} numbers in {a.no_refs_file.name} do not occur in this export", file=sys.stderr)
    if stats["dict_dead_refs"]:
        print(f"  WARNING: {stats['dict_dead_refs']} listed verses have no anchor in the chapter files (dead links)", file=sys.stderr)
    if a.tske:
        print(f"Cross-references (TSKe): {stats['xref_verses']} verses in {stats['xref_pages']} chapter files | references kept "
              f"{stats['xref_kept']} of {stats['xref_refs']} ({stats['xref_outside']} outside this export, "
              f"{'kept as plain text' if a.xref_outside == 'text' else 'dropped'}; "
              f"{stats['xref_no_anchor']} without a verse anchor, {stats['xref_self']} to the verse itself, "
              f"{stats['xref_duplicate']} duplicates"
              + (f", {stats['xref_cut']} cut by --max-xrefs in {stats['xref_verses_capped']} verses" if a.max_xrefs else "") + ")",
              file=sys.stderr)
        print("  LICENCE (TSKe): distribute this EPUB free of charge; the notice is on lisensi.xhtml; you must also offer the "
              "TSKe text separately in an open format", file=sys.stderr)
        if not a.tske_url:
            print("  WARNING: --tske-url not given, so the licence page does not say where that open copy is", file=sys.stderr)
    if stats["fallback"]:
        print("  NOTE: fallback verses are word glosses, not a sentence; run stage 4 for them to read naturally", file=sys.stderr)
    line, total_mb = package_report(files)
    print(line, file=sys.stderr)
    if total_mb > BIG_MB:
        print(f"  NOTE: over {BIG_MB} MB uncompressed; readers that load the whole book at once (e.g. SumatraPDF) can be very slow "
              "or seem to hang. To check what is too heavy, export without --tske, with a lower --max-refs or --max-xrefs, "
              "or one group at a time (--by-group)", file=sys.stderr)
    kb = out.stat().st_size / 1024
    print(f"Wrote {len(files) + 2} files, {kb:.0f} KB -> {out}", file=sys.stderr)
    return total_mb, kb


def export(conn, books, a, out, full=False):
    """Build and write one EPUB and print its statistics; returns the summary row for the --by-group table."""
    files, items, stats, notes = build(conn, books, a)
    write_epub(out, files, items, a)
    for n in notes:
        print(n, file=sys.stderr)
    mb, kb = report(stats, files, a, out, full)
    return {"out": out, "books": stats["books"], "chapters": stats["chapters"], "verses": stats["verses"], "mb": mb, "kb": kb}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", required=True, type=Path)
    ap.add_argument("--out", type=Path, help="EPUB file to write (not with --by-group)")
    ap.add_argument("--out-dir", type=Path, help="With --by-group: folder for the per-group EPUBs (01_torah.epub, ...)")
    ap.add_argument("--language", default=LANG_DEFAULT)
    ap.add_argument("--title", default="Vox Antiqua")
    ap.add_argument("--subtitle", default="Terjemahan Indonesia dari Textus Receptus dan Teks Masoret")
    ap.add_argument("--author", default="Vox Antiqua")
    ap.add_argument("--book", help="Only these books (canonical codes, comma-separated, e.g. GEN,PSA)")
    ap.add_argument("--testament", choices=["OT", "NT"])
    ap.add_argument("--group", help="Only the books of these thematic groups (comma-separated): " + ", ".join(GROUPS))
    ap.add_argument("--by-group", action="store_true",
                    help="Write one EPUB per group into --out-dir (all groups, or those named by --group)")
    ap.add_argument("--preface", type=Path, default=Path("sources/preface.md"),
                    help="Markdown preface placed after the title page (default sources/preface.md; skipped when that default "
                         "file does not exist; an explicitly given file must exist)")
    ap.add_argument("--max-refs", type=int, default=300,
                    help="Most verses listed per dictionary entry (default 300; 0 = list them all)")
    ap.add_argument("--no-refs-file", type=Path, default=Path("sources/no-refs.txt"),
                    help="Strong's numbers that list no verses, one per line, # comments (default sources/no-refs.txt); "
                         "conjunctions are always exempt")
    ap.add_argument("--tske", type=Path, help="MySword TSKe module (tske.cmt.mybible) for cross-references; also adds the licence page")
    ap.add_argument("--tske-url", help="Where you offer the TSKe text separately in an open format (printed on the licence page; "
                                       "TSKe's licence requires you to offer it)")
    ap.add_argument("--max-xrefs", type=int, default=0,
                    help="Most cross-references listed per verse, first N in TSKe's own order (default 0 = all)")
    ap.add_argument("--xref-outside", choices=["text", "drop"], default="text",
                    help="Cross-references to books that are not in this EPUB (per-group or per-testament exports): keep them as "
                         "plain unlinked text (default) or drop them")
    ap.add_argument("--dict-kb", type=int, default=200, help="Target size of one dictionary file in KB (default 200)")
    ap.add_argument("--modified", help="dcterms:modified (UTC, YYYY-MM-DDThh:mm:ssZ); default now. Fix it for reproducible files")
    a = ap.parse_args()
    if a.by_group and not a.out_dir:
        ap.error("--by-group needs --out-dir")
    if not a.by_group and not a.out:
        ap.error("--out is required (or use --by-group with --out-dir)")
    if a.by_group and a.out:
        ap.error("--out is for a single EPUB; use --out-dir with --by-group")

    explicit = any(x == "--preface" or x.startswith("--preface=") for x in sys.argv)
    if a.preface and not a.preface.is_file():
        if explicit:
            ap.error(f"--preface file not found: {a.preface}")
        a.preface = None
    conn = bec.connect(a.db)
    selected = parse_groups(a.group) if a.group else None
    if a.by_group:
        a.out_dir.mkdir(parents=True, exist_ok=True)
        rows = []
        for n, key in enumerate(GROUPS, 1):
            if selected is not None and key not in selected:
                continue
            label, codes = GROUPS[key]
            books = select_books(conn, a.book, a.testament, codes, allow_empty=True)
            if not books:
                print(f"\n[{n:02d} {key}] no books in this database for the group; skipped", file=sys.stderr)
                continue
            print(f"\n== {n:02d} {key}: {label} ==", file=sys.stderr)
            ga = copy.copy(a)
            ga.title = f"{a.title}: {label}"
            rows.append(export(conn, books, ga, a.out_dir / f"{n:02d}_{key}.epub"))
        print("\nGroup            chapters  verses  uncompressed MB  zipped KB  file", file=sys.stderr)
        for r in rows:
            print(f"{r['out'].stem:<28} {r['chapters']:>5} {r['verses']:>7} {r['mb']:>10.1f} {r['kb']:>13.0f}  {r['out'].name}", file=sys.stderr)
        print(f"TOTAL: {len(rows)} EPUBs, {sum(r['chapters'] for r in rows)} chapters, {sum(r['verses'] for r in rows)} verses, "
              f"{sum(r['kb'] for r in rows) / 1024:.1f} MB zipped -> {a.out_dir}", file=sys.stderr)
    else:
        codes = [c for k in selected for c in GROUPS[k][1]] if selected else None
        books = select_books(conn, a.book, a.testament, codes)
        if selected:
            a.title = f"{a.title}: " + ", ".join(GROUPS[k][0] for k in selected)
        export(conn, books, a, a.out, full=not (a.book or a.testament or selected))
    conn.close()


if __name__ == "__main__":
    main()

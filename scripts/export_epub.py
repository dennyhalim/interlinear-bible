#!/usr/bin/env python3
"""
Export the natural Indonesian Bible as one EPUB 3 file (M1: reading text, navigation, verse anchors).

One XHTML file per chapter (ch/GEN_001.xhtml), a navigation document (testament > book > chapter), a title page and a
colophon, all inside a single .epub (a zip; written directly, no pandoc, so every id and link is under our control).
Verse text comes from verse_translation (stage 4); a verse without one falls back to its joined word glosses, as the
Markdown exporter does, and gets its own paragraph. Paragraph (¶) and poetry (" | ") marks are honoured; a Psalm title
(verse 0) is a centred italic line. Every verse number is an anchor (id="v16") for the later cross-reference and
dictionary milestones. Strong's tags are stripped here (M2 turns them into invisible links).

Usage:
  export_epub.py --db output/interlinear.sqlite --out output/exports/vox_antiqua.epub
  export_epub.py --db ... --out ... --book GEN,PSA      (or --testament NT) to test on a few books first
"""
import argparse
import sqlite3
import sys
import uuid
import zipfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr

sys.path.insert(0, str(Path(__file__).parent))
import bible_export_common as bec
from book_names_id import name_id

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
nav ol { list-style: none; padding-left: 1.2em; }
"""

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
    return PAGE.format(title=escape(title), body=body, lang=lang, css=css).encode("utf-8")


def verse_parts(conn, verse_id, lang, stats):
    """(parts, paragraph_start, kind) for one verse; parts are the poetry lines, kind is 'text' or 'gloss'."""
    text = bec.get_verse_translation(conn, verse_id, lang)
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


def paragraph_html(items):
    """items: [(verse, parts)]. Poetry paragraphs put each verse and each line on its own line."""
    poetry = any(len(parts) > 1 for _, parts in items)
    sep = "<br/>" if poetry else " "
    body = sep.join(f'<sup class="vn" id="v{v}">{v}</sup> ' + "<br/>".join(escape(p) for p in parts) for v, parts in items)
    return f'<p class="poetry">{body}</p>' if poetry else f"<p>{body}</p>"


def render_chapter(conn, book_name, chapter, verses, first, lang, stats):
    """XHTML body for one chapter; verses = [(verse_id, verse_no)]."""
    html = [f'<h1 class="bk">{escape(book_name)}</h1>'] if first else []
    html.append(f"<h2>{escape(book_name)} {chapter}</h2>")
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
        stats["words"] += len(" ".join(parts).split())
        if v == 0:                                           # Psalm title: its own italic line
            flush()
            html.append(f'<p class="st" id="v0"><em>{escape(" ".join(parts))}</em></p>')
            continue
        if start or kind == "gloss" or not current:
            flush()
        current.append((v, parts))
        if kind == "gloss":                                  # fallback verses stand alone
            flush()
    flush()
    return f'<section epub:type="chapter">{"".join(html)}</section>'


def nav_html(entries, lang):
    """entries: [(testament_label, [(book_name, [(chapter, href)])])] -> nav document body."""
    out = ['<nav epub:type="toc" id="toc"><h1>Daftar Isi</h1><ol><li><a href="title.xhtml">Judul</a></li>']
    for label, books in entries:
        out.append(f"<li><span>{escape(label)}</span><ol>")
        for name, chapters in books:
            out.append(f'<li><a href="{chapters[0][1]}">{escape(name)}</a><ol>')
            out.extend(f'<li><a href="{href}">{ch}</a></li>' for ch, href in chapters)
            out.append("</ol></li>")
        out.append("</ol></li>")
    out.append('<li><a href="colophon.xhtml">Sumber dan Lisensi</a></li></ol></nav>')
    out.append('<nav epub:type="landmarks" hidden="hidden"><h2>Landmarks</h2><ol>'
               '<li><a epub:type="titlepage" href="title.xhtml">Judul</a></li>'
               f'<li><a epub:type="bodymatter" href="{entries[0][1][0][1][0][1]}">Mulai membaca</a></li></ol></nav>')
    return page("Daftar Isi", "".join(out), lang)


def opf_xml(title, author, lang, items, modified):
    ident = uuid.uuid5(uuid.NAMESPACE_URL, f"vox-antiqua:{title}:{lang}")
    manifest = "".join(
        f'<item id="{i}" href="{h}" media-type="{m}"{f" properties={quoteattr(p)}" if p else ""}/>' for i, h, m, p, _ in items)
    spine = "".join(f'<itemref idref="{i}"/>' for i, _, _, _, s in items if s)
    return ('<?xml version="1.0" encoding="utf-8"?>\n'
            f'<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="uid" xml:lang="{lang}">'
            '<metadata xmlns:dc="http://purl.org/dc/elements/1.1/">'
            f'<dc:identifier id="uid">urn:uuid:{ident}</dc:identifier><dc:title>{escape(title)}</dc:title>'
            f'<dc:language>{lang}</dc:language><dc:creator>{escape(author)}</dc:creator>'
            f'<meta property="dcterms:modified">{modified}</meta></metadata>'
            f"<manifest>{manifest}</manifest><spine>{spine}</spine></package>").encode("utf-8")


CONTAINER = ('<?xml version="1.0" encoding="utf-8"?>\n'
             '<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles>'
             '<rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/>'
             "</rootfiles></container>").encode("utf-8")


def select_books(conn, book_arg, testament):
    books = bec.get_books(conn)
    if book_arg:
        wanted = [b.strip().upper() for b in book_arg.split(",") if b.strip()]
        unknown = [w for w in wanted if w not in {b[1] for b in books}]
        if unknown:
            sys.exit(f"ERROR: unknown book code(s): {', '.join(unknown)}")
        books = [b for b in books if b[1] in wanted]
    if testament:
        books = [b for b in books if b[3] == testament]
    if not books:
        sys.exit("ERROR: no matching books")
    return books


def build(conn, books, a):
    stats, chapters_total = Counter(), 0
    items = [("nav", "nav.xhtml", "application/xhtml+xml", "nav", False),
             ("css", "style.css", "text/css", None, False),
             ("title", "title.xhtml", "application/xhtml+xml", None, True)]
    files = {"style.css": CSS.encode("utf-8")}
    files["title.xhtml"] = page(a.title, f'<h1>{escape(a.title)}</h1><p class="c">{escape(a.subtitle)}</p>', a.language)
    nav_entries = {"OT": ("Perjanjian Lama", []), "NT": ("Perjanjian Baru", [])}

    for book_id, code, name, testament, _ in books:
        book_name = name_id(code, name)
        by_chapter = {}
        for verse_id, chapter, verse in bec.get_verses_for_book(conn, book_id):
            by_chapter.setdefault(chapter, []).append((verse_id, verse))
        chapter_links = []
        for n, (chapter, verses) in enumerate(sorted(by_chapter.items())):
            href = f"ch/{code}_{chapter:03d}.xhtml"
            body = render_chapter(conn, book_name, chapter, verses, n == 0, a.language, stats)
            files[href] = page(f"{book_name} {chapter}", body, a.language, css="../style.css")
            items.append((f"c-{code}-{chapter:03d}", href, "application/xhtml+xml", None, True))
            chapter_links.append((chapter, href))
        chapters_total += len(chapter_links)
        stats["books"] += 1
        nav_entries[testament][1].append((book_name, chapter_links))

    entries = [e for e in nav_entries.values() if e[1]]
    files["nav.xhtml"] = nav_html(entries, a.language)
    files["colophon.xhtml"] = page("Sumber dan Lisensi", "<h1>Sumber dan Lisensi</h1>" + "".join(
        f"<p>{escape(t)}</p>" for t in COLOPHON), a.language)
    items.append(("colophon", "colophon.xhtml", "application/xhtml+xml", None, True))
    stats["chapters"] = chapters_total
    return files, items, stats


def write_epub(path, files, items, a):
    modified = a.modified or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w") as z:
        z.writestr(zipfile.ZipInfo("mimetype"), "application/epub+zip")          # first entry, stored uncompressed
        z.writestr("META-INF/container.xml", CONTAINER, compress_type=zipfile.ZIP_DEFLATED)
        z.writestr("OEBPS/content.opf", opf_xml(a.title, a.author, a.language, items, modified), compress_type=zipfile.ZIP_DEFLATED)
        for name, data in files.items():
            z.writestr(f"OEBPS/{name}", data, compress_type=zipfile.ZIP_DEFLATED)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--language", default=LANG_DEFAULT)
    ap.add_argument("--title", default="Vox Antiqua")
    ap.add_argument("--subtitle", default="Terjemahan Indonesia dari Textus Receptus dan Teks Masoret")
    ap.add_argument("--author", default="Vox Antiqua")
    ap.add_argument("--book", help="Only these books (canonical codes, comma-separated, e.g. GEN,PSA)")
    ap.add_argument("--testament", choices=["OT", "NT"])
    ap.add_argument("--modified", help="dcterms:modified (UTC, YYYY-MM-DDThh:mm:ssZ); default now. Fix it for reproducible files")
    a = ap.parse_args()

    conn = bec.connect(a.db)
    books = select_books(conn, a.book, a.testament)
    files, items, stats = build(conn, books, a)
    write_epub(a.out, files, items, a)
    conn.close()

    print(f"Books: {stats['books']} | chapters: {stats['chapters']} | verses: {stats['verses']} | words: {stats['words']}", file=sys.stderr)
    print(f"Verse text: {stats['translated']} natural translation, {stats['fallback']} joined-gloss fallback, "
          f"{stats['empty']} empty", file=sys.stderr)
    if not a.book and not a.testament and stats["chapters"] != EXPECTED_CHAPTERS:
        print(f"  WARNING: {stats['chapters']} chapters, expected {EXPECTED_CHAPTERS}", file=sys.stderr)
    if stats["fallback"]:
        print("  NOTE: fallback verses are word glosses, not a sentence; run stage 4 for them to read naturally", file=sys.stderr)
    print(f"Wrote {len(files) + 2} files, {a.out.stat().st_size / 1024:.0f} KB -> {a.out}", file=sys.stderr)


if __name__ == "__main__":
    main()

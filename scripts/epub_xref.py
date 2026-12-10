#!/usr/bin/env python3
"""
Cross-references for the EPUB from MySword's TSKe module (tske.cmt.mybible, opened read-only; nothing is added to
interlinear.sqlite). Used by export_epub.py when --tske is given.

Module layout (verified on TSKe v1.2): commentary(book 1-66, chapter, fromverse, toverse, data HTML), one row per verse.
Verse 0 rows are English chapter summaries and chapter 0 rows are book introductions; neither is used. In `data`, the
English keyword headings (<strong>God:</strong>) are dropped and only the links are kept:
<a class='bible' href='#b43.3.16'> or a range href='#b47.5.19-47.5.21'.

Each chapter gets x/BOOK_NNN.xhtml: one entry per verse that has references, sorted in canonical order and grouped by
book, with a link back to the verse. max_refs (0 = all) keeps only the first N references of each verse in the module's
own order, to keep the EPUB light for readers that load the whole book at once. A reference into a book that is not in
this EPUB (a per-group or per-testament export) is kept as plain, unlinked text by default (outside="text") or dropped
(outside="drop"); a reference to a verse of an included book that has no anchor is counted and dropped. The module's
copyright notice is
reproduced verbatim on a licence page, as its terms require (free distribution, notice with every distribution, the
text also offered separately in an open format).
"""
import html
import re
import sqlite3
import sys
from collections import Counter, defaultdict
from xml.sax.saxutils import escape

import bible_export_common as bec
from book_names_id import abbr_id
from epub_dict import num

REF = re.compile(r"<a class='bible' href='#b(\d+)\.(\d+)\.(\d+)(?:-(\d+)\.(\d+)\.(\d+))?'>")
NOTICE_END = "The Treasury of Scripture Knowledge, Enhanced and Expanded"   # the module's marketing text starts here
CODE_OF = {i + 1: c for i, c in enumerate(bec.CANONICAL_BOOK_ORDER)}          # MySword book number -> our code


def open_tske(path):
    """Read-only connection to a TSKe module; exits with a clear message when it is not a MySword commentary."""
    if not path.is_file() or path.stat().st_size == 0:
        sys.exit(f"ERROR: TSKe module missing or empty: {path.resolve()}")
    conn = sqlite3.connect(f"file:{path.resolve().as_posix()}?mode=ro", uri=True)
    try:
        conn.execute("SELECT book, chapter, fromverse, toverse, data FROM commentary LIMIT 1").fetchall()
        conn.execute("SELECT title, comments FROM details LIMIT 1").fetchall()
    except sqlite3.DatabaseError as e:
        sys.exit(f"ERROR: {path.name} is not a MySword commentary module (commentary/details tables): {e}")
    return conn


def licence(conn):
    """(title, [paragraphs]) of the module's copyright notice, verbatim apart from markup: from the start of the
    Details comments up to the module's own description text."""
    title, comments = conn.execute("SELECT title, comments FROM details").fetchone()
    comments = comments or ""
    end = comments.find(NOTICE_END)
    if end > 0:
        comments = comments[: max(comments.rfind("<strong>", 0, end), 0) or end]
    text = re.sub(r"</p>|<br\s*/?>", "\n\n", comments)
    text = html.unescape(re.sub(r"<[^>]+>", "", text))
    paragraphs = [" ".join(p.split()) for p in re.split(r"\n\s*\n", text)]
    return (title or "TSKe").strip(), [p for p in paragraphs if p]


def collect(conn, codes, anchors, max_refs=0, outside="text"):
    """-> ({(code, chapter): {verse: ([(code2, c2, v2, end, linked)], total)}}, Counter). end is None or (code3, c3, v3);
    total is the number of references the verse had before the max_refs cap. A reference into a book of `codes` is linked
    when its target verse is in `anchors` (else dropped); a reference to a book outside `codes` is kept unlinked
    (outside="text") or dropped (outside="drop")."""
    out, stats, seen = defaultdict(dict), Counter(), {}
    for book, chapter, frm, to, data in conn.execute(
            "SELECT book, chapter, fromverse, toverse, data FROM commentary WHERE chapter > 0 AND fromverse > 0 ORDER BY book, chapter, fromverse"):
        code = CODE_OF.get(book)
        if code not in codes:
            continue
        stats["rows"] += 1
        refs = []
        for b1, c1, v1, b2, c2, v2 in REF.findall(data):
            stats["refs"] += 1
            t = (CODE_OF.get(int(b1)), int(c1), int(v1))
            end = (CODE_OF.get(int(b2)), int(c2), int(v2)) if b2 else None
            if t[0] is None or (end and end[0] is None):
                stats["bad_book"] += 1
                continue
            inside = t[0] in codes
            if inside and t not in anchors:
                stats["no_anchor"] += 1
            elif t == (code, chapter, frm):
                stats["self"] += 1
            elif (t, end) in seen.setdefault((code, chapter, frm), set()):
                stats["duplicate"] += 1
            else:
                if not inside:
                    stats["outside"] += 1
                    if outside == "drop":
                        continue
                seen[(code, chapter, frm)].add((t, end))
                refs.append((int(b1), int(c1), int(v1), t, end, inside))
        if refs:
            total = len(refs)
            if max_refs and total > max_refs:                     # first N in the module's own order
                refs = refs[:max_refs]
                stats["cut"] += total - max_refs
                stats["verses_capped"] += 1
            refs.sort(key=lambda r: r[:3])
            for v in range(frm, max(to, frm) + 1):
                out[(code, chapter)][v] = ([(r[3][0], r[3][1], r[3][2], r[4], r[5]) for r in refs], total)
            stats["verses"] += 1
            stats["kept"] += len(refs)
    return out, stats


def label(c, v, end, code):
    """Link text: '3:16', '5:19–21', '1:4–2:1' or, across books, '1:1–Mal 4:6'."""
    if not end:
        return f"{c}:{v}"
    if end[0] != code:
        return f"{c}:{v}\u2013{abbr_id(end[0])} {end[1]}:{end[2]}"
    return f"{c}:{v}\u2013{end[2]}" if end[1] == c else f"{c}:{v}\u2013{end[1]}:{end[2]}"


def refs_html(refs):
    """Sorted refs -> 'Kej <a>1:1</a>, <a>2:4</a>; Kel <a>3:1</a>' (links from an x/ page). A reference into a book that
    is not in this EPUB is plain text, without a link."""
    out, current = [], None
    for code, c, v, end, linked in refs:
        link = (f'<a href="../ch/{code}_{c:03d}.xhtml#v{v}">{label(c, v, end, code)}</a>' if linked
                else escape(label(c, v, end, code)))
        if code != current:
            out.append(("; " if current else "") + f"{escape(abbr_id(code))} {link}")
            current = code
        else:
            out.append(", " + link)
    return "".join(out)


def page_body(code, book_name, chapter, verses):
    """Body of x/BOOK_NNN.xhtml; each verse heading links back to the verse in the chapter file."""
    parts = [f'<h1 class="pg">Rujukan silang: {escape(book_name)} {chapter}</h1>']
    for v in sorted(verses):
        refs, total = verses[v]
        head = f"Menampilkan {num(len(refs))} dari {num(total)} rujukan: " if total > len(refs) else ""
        parts.append(f'<section class="xr"><h2 id="x{v}"><a href="../ch/{code}_{chapter:03d}.xhtml#v{v}">'
                     f'Ayat {v}</a></h2><p class="rc">{head}{refs_html(refs)}</p></section>')
    return "".join(parts)


VERSE_NO = re.compile(r'<sup class="vn" id="v(\d+)">\d+</sup>')


def link_verses(xhtml, code, chapter, verses):
    """Make the number of each verse that has references a link to its x/ entry (looks the same as plain text)."""
    def repl(m):
        v = int(m.group(1))
        if v not in verses:
            return m.group(0)
        return (f'<sup class="vn" id="v{v}"><a href="../x/{code}_{chapter:03d}.xhtml#x{v}" '
                f'aria-label="Rujukan silang ayat {v}">{v}</a></sup>')
    return VERSE_NO.sub(repl, xhtml)


def licence_body(title, paragraphs, url):
    """Licence page body: a short Indonesian explanation, then the module's notice verbatim (English, as published)."""
    intro = [f"Rujukan silang dalam EPUB ini diambil dari {escape(title)} oleh Timothy S. Morton "
             "(www.BibleAnalyzer.com). EPUB ini dibagikan secara gratis, sesuai syarat lisensi di bawah ini."]
    if url:
        intro.append(f"Teks TSKe dalam format terbuka (SQLite) juga disediakan secara terpisah oleh penerbit EPUB ini: "
                     f'<a href="{escape(url, {chr(34): "&quot;"})}">{escape(url)}</a>.')
    body = "".join(f"<p>{p}</p>" for p in intro)
    body += '<h2>Pemberitahuan hak cipta (teks asli)</h2>' + "".join(f'<p lang="en">{escape(p)}</p>' for p in paragraphs)
    return f"<h1>Lisensi TSKe</h1>{body}"

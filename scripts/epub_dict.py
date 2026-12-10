#!/usr/bin/env python3
"""
Strong's dictionary pages for the EPUB (used by export_epub.py).

One entry per base Strong's number that occurs in the exported text (H430, G746): original word, transliteration,
Indonesian gloss (lexicon_gloss_translation) and English gloss for each lexicon sense, then the verses where it
occurs, grouped by book ("Kej 1:1, 2:4; Kel 3:1"), each a link back to the chapter file. Occurrences come from the
`word` table (source text), so the lists are complete even where the natural translation is not finished.

Back-reference cap: at most max_refs verses are listed per entry, in canonical order (0 = no cap). Entries that are
exempt list no verses at all, only the count: conjunctions (a lexicon entry whose every sense is labelled CONJ,
CONJ-N or Conj, e.g. G2532 kai, H3588 ki) and any Strong's number listed in the no-refs file (one per line, # comments).
Entries are packed into files of about budget bytes, never mixing Hebrew and Greek.
"""
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from xml.sax.saxutils import escape

from book_names_id import abbr_id

STRONG = re.compile(r"([HG])0*(\d+)")
CONJ = re.compile(r"^[GHA]:conj(-n)?$", re.I)


def base(s):
    """'G0746' -> 'G746', 'H7225G' -> 'H7225', 'H0122a' -> 'H122'; None when not a Strong's number."""
    m = STRONG.match(s or "")
    return f"{m[1]}{m[2]}" if m else None


def real_base(s):
    """Like base(), but None for STEPBible's H9000+ grammatical-particle pseudo-codes (not dictionary entries)."""
    b = base(s)
    return None if b is None or (b[0] == "H" and int(b[1:]) >= 9000) else b


def num(n):
    """13000 -> '13.000' (EYD thousands separator)."""
    return f"{n:,}".replace(",", ".")


def load_no_refs(path):
    """Strong's numbers from a no-refs file ('G3588', one or more per line, '#' starts a comment).
    Returns (set, notes); notes lists problems (missing file, unreadable tokens) for the caller to print."""
    if not path:
        return set(), []
    p = Path(path)
    if not p.is_file():
        return set(), [f"NOTE: {p} not found; only conjunctions are exempt from back-reference lists"]
    found, notes = set(), []
    for n, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
        for tok in re.split(r"[\s,]+", line.split("#", 1)[0].strip()):
            if tok:
                b = real_base(tok.upper())
                if b:
                    found.add(b)
                else:
                    notes.append(f"WARN: {p.name} line {n}: '{tok}' is not a Strong's number (ignored)")
    return found, notes


def collect_entries(conn, language):
    """{base: {"lang", "subs": [{"word", "translit", "en", "id"}], "conj": bool}} from lexicon_entry."""
    entries = {}
    rows = conn.execute(
        "SELECT le.estrong, le.language, le.word_form, le.translit, le.morph_brief, le.gloss, lgt.gloss "
        "FROM lexicon_entry le LEFT JOIN lexicon_gloss_translation lgt "
        "ON lgt.lexicon_id = le.lexicon_id AND lgt.language = ? ORDER BY le.lexicon_id", (language,))
    for estrong, lang, word, translit, morph, gloss_en, gloss_id in rows:
        b = real_base(estrong)
        if not b or not (gloss_en or gloss_id):
            continue
        e = entries.setdefault(b, {"lang": lang, "subs": [], "conj": True})
        e["subs"].append({"word": word or "", "translit": translit or "", "en": gloss_en or "", "id": gloss_id or ""})
        e["conj"] = e["conj"] and bool(CONJ.match((morph or "").strip()))
    return entries


def collect_occurrences(conn, codes):
    """{base: sorted [(book ordinal, code, chapter, verse)]} of distinct verses, from the source words."""
    occ = defaultdict(set)
    for strongs, parts, ordinal, code, chapter, verse in conn.execute(
            "SELECT w.strongs, w.strongs_parts, b.ordinal, b.code, v.chapter, v.verse FROM word w "
            "JOIN verse v ON v.verse_id = w.verse_id JOIN book b ON b.book_id = v.book_id"):
        if code not in codes:
            continue
        for s in (json.loads(parts) if parts else [strongs]):
            b = real_base(s)
            if b:
                occ[b].add((ordinal, code, chapter, verse))
    return {b: sorted(v) for b, v in occ.items()}


def refs_html(refs):
    """[(ordinal, code, chapter, verse)] -> 'Kej <a>1:1</a>, <a>2:4</a>; Kel <a>3:1</a>' (links from a dict/ page)."""
    out, current = [], None
    for _, code, chapter, verse in refs:
        link = f'<a href="../ch/{code}_{chapter:03d}.xhtml#v{verse}">{chapter}:{verse}</a>'
        if code != current:
            out.append(("; " if current else "") + f"{escape(abbr_id(code))} {link}")
            current = code
        else:
            out.append(", " + link)
    return "".join(out)


def entry_html(b, entry, total, shown, exempt, capped):
    lang = "he" if entry["lang"] == "hebrew" else "grc"
    cls = "he" if lang == "he" else "gr"                       # class too: simple readers ignore [lang] selectors
    first = entry["subs"][0]
    multi = len(entry["subs"]) > 1
    html = [f'<section class="en" id="{b}"><h2>{b} <span lang="{lang}" class="{cls}">{escape(first["word"])}</span> '
            f'<i>{escape(first["translit"])}</i></h2>']
    for s in entry["subs"]:
        lead = f'<span lang="{lang}" class="{cls}">{escape(s["word"])}</span> ' if multi else ""
        main = f"<b>{escape(s['id'])}</b>" if s["id"] else ""
        eng = f'<span class="e">({escape(s["en"])})</span>' if s["en"] and s["id"] else escape(s["en"])
        html.append(f'<p class="gl">{lead}{main} {eng}</p>')
    if exempt:
        html.append(f'<p class="rc">Muncul di {num(total)} ayat. Daftar ayat tidak ditampilkan untuk kata ini.</p>')
    else:
        head = f"Muncul di {num(total)} ayat" + (f"; {num(len(shown))} pertama:" if capped else ":")
        html.append(f'<p class="rc">{head} {refs_html(shown)}</p>')
    return "".join(html) + "</section>"


def build_dictionary(conn, codes, language, max_refs, no_refs_path, budget):
    """-> {"pages": [(href, title, label, body)], "entry_file": {base: href}, "targets": {(code, ch, v)}, "stats": Counter,
    "notes": [str]} for the books in `codes`."""
    no_refs, notes = load_no_refs(no_refs_path)
    entries, occ = collect_entries(conn, language), collect_occurrences(conn, codes)
    stats, targets, rendered = Counter(), set(), []
    stats["occur_no_entry"] = sum(1 for b in occ if b not in entries)
    for b in sorted((k for k in entries if k in occ), key=lambda k: (k[0] != "H", int(k[1:]))):
        refs = occ[b]
        is_conj, in_file = entries[b]["conj"], b in no_refs
        exempt = is_conj or in_file
        capped = not exempt and max_refs > 0 and len(refs) > max_refs
        shown = [] if exempt else (refs[:max_refs] if capped else refs)
        targets.update((code, ch, v) for _, code, ch, v in shown)
        stats["entries"] += 1
        stats["refs_listed"] += len(shown)
        stats["exempt_conj"] += is_conj
        stats["exempt_file"] += in_file and not is_conj
        stats["capped"] += capped
        rendered.append((b, entry_html(b, entries[b], len(refs), shown, exempt, capped)))
    stats["no_refs_unused"] = len(no_refs - set(occ))

    groups, cur, size = [], [], 0
    for b, html in rendered:                                   # pack by size, never mixing H and G
        if cur and (cur[0][0][0] != b[0] or size + len(html.encode()) > budget):
            groups.append(cur)
            cur, size = [], 0
        cur.append((b, html))
        size += len(html.encode())
    if cur:
        groups.append(cur)

    pages, entry_file = [], {}
    for g in groups:
        first, last = g[0][0], g[-1][0]
        href = f"dict/{first[0]}{int(first[1:]):04d}.xhtml"
        entry_file.update({b: href for b, _ in g})
        label = f"{first}\u2013{last}"
        pages.append((href, f"Kamus Strong {label}", label, f'<h1 class="pg">Kamus Strong {label}</h1>' + "".join(h for _, h in g)))
    return {"pages": pages, "entry_file": entry_file, "targets": targets, "stats": stats, "notes": notes}

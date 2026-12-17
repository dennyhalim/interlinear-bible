#!/usr/bin/env python3
"""
Export the Bible text as static JSON files for a plain HTML + JS page (milestone M1 of json-milestones.md).

Writes into --out (for example web/data/v1):
  manifest.json          schema, build id, counts, license, attribution (written last)
  books.json             [{code, name, abbr, testament, chapters, verses: [verse count per chapter]}]
  text/BOOK/N.json       {"book", "chapter", "verses": {"1": "¶ Pada mula{H7225} ..."}, "gloss": [4, 7]}

Verse text is the stage 4 translation as stored: Strong's tags {G746}, a leading ¶ for a paragraph, " | " between
poetry lines. A verse without a translation gets its joined word glosses instead and is listed in "gloss", so the
page can label it. Verse 0 is a Psalm title. Empty verses are skipped and counted.
The build id is a hash of the files written (not of the time), so it only changes when the data changes; the page
adds it to every URL (?v=build) to cache files for long.

A full export (no scope option) first deletes out/text, so no stale chapter survives; a scoped export
(--book / --group / --testament) only overwrites. Run it on your own machine: CI has no translations.

Usage:
  export_json.py --db output/interlinear.sqlite --out web/data/v1
  export_json.py --db ... --out ... --book GEN,JHN        (or --group torah, --testament NT)
"""
import argparse
import gzip
import hashlib
import json
import shutil
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import bible_export_common as bec
from book_names_id import abbr_id, name_id

SCHEMA = 1
EXPECTED_CHAPTERS = 1189          # 929 OT + 260 NT, standard English numbering
LICENSE = "CC BY-NC-SA 4.0"
ATTRIBUTION = [
    "NT source: Textus Receptus, Robinson parsing (byztxt), public domain.",
    "OT source: Masoretic Text, Leningrad Codex via STEPBible TAHOT, CC BY 4.0.",
    "Lexicons and morphology: STEPBible TBESG, TBESH, TEGMC, TEHMC, CC BY 4.0.",
    "Indonesian text generated with a language model from word-by-word glosses, spelling per EYD Edisi V.",
]


def dumps(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def verse_text(conn, verse_id, language):
    """(text, kind): the tagged translation ('text'), else the joined word glosses ('gloss'), else (None, None)."""
    text = bec.get_verse_translation(conn, verse_id, language, tagged=True)
    if text and text.strip():
        return text.strip(), "text"
    words = bec.get_words_for_verse(conn, verse_id, language)
    text = " ".join(w["gloss"] for w in words if w["gloss"] and w["gloss"] != "-" and not w["gloss"].startswith("("))
    return (text, "gloss") if text else (None, None)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path, help="Data folder, e.g. web/data/v1")
    ap.add_argument("--language", default="id")
    ap.add_argument("--book", help="Only these books (canonical codes, comma-separated, e.g. GEN,JHN)")
    ap.add_argument("--group", help="Only these thematic groups (comma-separated), e.g. torah,gospels_acts")
    ap.add_argument("--testament", help="Only one testament: OT or NT")
    ap.add_argument("--license", default=LICENSE, help=f"License string for manifest.json (default {LICENSE})")
    a = ap.parse_args()

    conn = bec.connect(a.db)
    books = bec.select_books(bec.get_books(conn), a.book, a.group, a.testament)   # exits before anything is written
    scoped = bool(a.book or a.group or a.testament)
    if not scoped and (a.out / "text").exists():
        shutil.rmtree(a.out / "text")
    a.out.mkdir(parents=True, exist_ok=True)

    stats, digest, largest = Counter(), hashlib.sha256(), ("", 0)

    def emit(rel, obj):
        nonlocal largest
        data = dumps(obj)
        path = a.out / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        digest.update(rel.encode() + b"\0" + data)
        stats["files"] += 1
        stats["raw"] += len(data)
        stats["gz"] += len(gzip.compress(data, 6))
        if len(data) > largest[1]:
            largest = (rel, len(data))

    book_rows = []
    for book_id, code, name, testament, _ in books:
        by_chapter = {}
        for verse_id, chapter, verse in bec.get_verses_for_book(conn, book_id):
            by_chapter.setdefault(chapter, []).append((verse_id, verse))
        last_verse = {}                                      # chapter -> highest verse number written
        for chapter, verses in sorted(by_chapter.items()):
            body, gloss = {}, []
            for verse_id, v in verses:
                text, kind = verse_text(conn, verse_id, a.language)
                if kind is None:
                    stats["empty"] += 1
                    continue
                body[str(v)] = text
                stats[kind] += 1
                if kind == "gloss":
                    gloss.append(v)
            if not body:
                print(f"WARN: {code} {chapter} has no text at all; no file written", file=sys.stderr)
                continue
            chapter_doc = {"book": code, "chapter": chapter, "verses": body}
            if gloss:
                chapter_doc["gloss"] = gloss
            emit(f"text/{code}/{chapter}.json", chapter_doc)
            last_verse[chapter] = max(int(k) for k in body)
            stats["chapters"] += 1
        if not last_verse:
            print(f"WARN: {code} has no text; left out of books.json", file=sys.stderr)
            continue
        counts = [last_verse.get(c, 0) for c in range(1, max(last_verse) + 1)]
        book_rows.append({"code": code, "name": name_id(code, name), "abbr": abbr_id(code),
                          "testament": testament, "chapters": len(counts), "verses": counts})
    emit("books.json", book_rows)

    scope = (f"group {a.group}" if a.group else f"testament {a.testament.upper()}" if a.testament
             else f"book {a.book}" if a.book else "whole Bible")
    written = stats["text"] + stats["gloss"]
    manifest = {
        "schema": SCHEMA, "build": digest.hexdigest()[:10], "built_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "language": a.language, "scope": scope,
        "counts": {"books": len(book_rows), "chapters": stats["chapters"], "verses": written,
                   "translated": stats["text"], "gloss_fallback": stats["gloss"], "empty": stats["empty"]},
        "files": stats["files"], "license": a.license, "attribution": ATTRIBUTION,
    }
    (a.out / "manifest.json").write_bytes(dumps(manifest))

    print(f"Scope: {scope}", file=sys.stderr)
    print(f"Books: {len(book_rows)} | chapters: {stats['chapters']} | verses: {written} written, {stats['empty']} empty", file=sys.stderr)
    print(f"Verse text: {stats['text']} natural translation, {stats['gloss']} joined-gloss fallback", file=sys.stderr)
    if not scoped and stats["chapters"] != EXPECTED_CHAPTERS:
        print(f"  WARNING: {stats['chapters']} chapters, expected {EXPECTED_CHAPTERS}", file=sys.stderr)
    if stats["gloss"]:
        print("  NOTE: fallback verses are word glosses, not a sentence; run stage 4 for them to read naturally", file=sys.stderr)
    print(f"Files: {stats['files'] + 1} | {stats['raw'] / 1e6:.1f} MB raw, ~{stats['gz'] / 1e6:.1f} MB gzip | "
          f"largest {largest[0]} ({largest[1] / 1e3:.0f} KB) | build {manifest['build']} -> {a.out}", file=sys.stderr)
    conn.close()


if __name__ == "__main__":
    main()

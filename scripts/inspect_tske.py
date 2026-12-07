#!/usr/bin/env python3
"""
Inspect a MySword TSKe commentary module (tske.cmt.mybible, read-only) before it is used for EPUB cross-references.

Prints the schema, module title/version, row and reference statistics, and optionally one verse's raw entry.
Row layout (verified on TSKe v1.2): commentary(book 1-66, chapter, fromverse, toverse, data HTML). Verse 0 is the
chapter overview, chapter 0 holds book-level notes. References look like <a class='bible' href='#b43.3.16'> or a range
href='#b47.5.19-47.5.21'; Strong's links inside notes look like <a class='strong' href='#sH2053'>.

Usage:
  inspect_tske.py tske.cmt.mybible
  inspect_tske.py tske.cmt.mybible --sample 43.3.16
"""
import argparse
import re
import sqlite3
import statistics
import sys
from pathlib import Path

BIBLE = re.compile(r"<a class='bible' href='#b(\d+)\.(\d+)\.(\d+)(?:-(\d+)\.(\d+)\.(\d+))?'>")
STRONG = re.compile(r"<a class='strong' href='#s([HG]\d+)'>")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("module", type=Path)
    ap.add_argument("--sample", help="BOOK.CHAPTER.VERSE (MySword book number 1-66) to print raw")
    a = ap.parse_args()
    if not a.module.is_file() or a.module.stat().st_size == 0:
        sys.exit(f"ERROR: module missing or empty: {a.module.resolve()}")

    conn = sqlite3.connect(f"file:{a.module.resolve().as_posix()}?mode=ro", uri=True)
    try:
        d = conn.execute("select title, version, language from details").fetchone()
        rows = conn.execute("select book, chapter, fromverse, toverse, data from commentary").fetchall()
    except sqlite3.DatabaseError as e:
        sys.exit(f"ERROR: not a MySword commentary module: {e}")
    print(f"Module: {d[0]} (version {d[1]}, language {d[2]})")
    print("Columns: " + ", ".join(r[1] for r in conn.execute("pragma table_info(commentary)")))

    refs = ranges = cross = strongs = to_v0 = bad_book = no_ref = 0
    per_verse, chapters, intro_chapters = [], set(), set()
    for book, chapter, frm, to, data in rows:
        chapters.add((book, chapter))
        if chapter == 0:
            intro_chapters.add(book)
        found = BIBLE.findall(data)
        strongs += len(STRONG.findall(data))
        no_ref += not found
        if frm > 0:
            per_verse.append(len(found))
        for b1, c1, v1, b2, c2, _v2 in found:
            refs += 1
            to_v0 += v1 == "0"
            bad_book += not 1 <= int(b1) <= 66
            if b2:
                ranges += 1
                cross += (b1, c1) != (b2, c2)

    print(f"\nRows: {len(rows)} | chapters (incl. chapter 0): {len(chapters)} | books with a chapter-0 note: {len(intro_chapters)}")
    print(f"Verse rows: {len(per_verse)} | chapter overviews (verse 0): {sum(1 for r in rows if r[2] == 0)} | rows with no reference: {no_ref}")
    print(f"References: {refs} (ranges {ranges}, cross-chapter ranges {cross}, to verse 0: {to_v0}, bad book: {bad_book})")
    print(f"Strong's links inside notes: {strongs}")
    if per_verse:
        s = sorted(per_verse)
        print(f"Refs per verse: mean {statistics.mean(s):.1f}, median {statistics.median(s):.0f}, "
              f"p90 {s[int(len(s) * .9)]}, p99 {s[int(len(s) * .99)]}, max {s[-1]}")
        print(f"Verses over 30 refs: {sum(x > 30 for x in s)}, over 50: {sum(x > 50 for x in s)}, over 100: {sum(x > 100 for x in s)}")

    if a.sample:
        try:
            b, c, v = map(int, a.sample.split("."))
        except ValueError:
            sys.exit("ERROR: --sample must be BOOK.CHAPTER.VERSE, e.g. 43.3.16")
        row = conn.execute("select data from commentary where book=? and chapter=? and fromverse<=? and toverse>=?",
                           (b, c, v, v)).fetchone()
        print(f"\n--- {a.sample} ---\n{row[0] if row else '(no entry)'}")
    conn.close()


if __name__ == "__main__":
    main()

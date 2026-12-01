#!/usr/bin/env python3
"""
Find stage 4 verse translations whose sentence may run across a verse boundary (a word of verse N+1 used to finish
verse N, as Hos 4:10-11 "untuk memperhatikan | persundalan"). Reads verse_translation only; nothing is written.

A verse is flagged only when its text (tags, '|' and the paragraph mark removed) ends in a letter or digit, i.e. with
no punctuation at all. A comma, colon, dash or quote at the end is a deliberate continuation and is not flagged.
STRONG = the next verse of the same chapter also starts in lowercase. WEAK = only the bare ending (common in poetry
verses). Compare each flagged pair with the source accents (OT: sof pasuq / strong disjunctives) before regenerating.

Usage:
  find_cross_verse.py --db output/interlinear.sqlite [--testament OT] [--book HOS,JHN] [--weak] [--top 100]
"""
import argparse
import re
import sqlite3
import sys
from pathlib import Path

TAGS = re.compile(r"\{[HG]\d+\}")
SQL = ("SELECT b.code, v.chapter, v.verse, vt.text FROM verse_translation vt "
       "JOIN verse v ON v.verse_id = vt.verse_id JOIN book b ON b.book_id = v.book_id "
       "WHERE vt.language = ?{where} ORDER BY b.ordinal, v.chapter, v.verse")


def plain(text):
    """Text without Strong's tags, poetry bars and the leading paragraph mark."""
    return re.sub(r"\s+", " ", TAGS.sub("", text).replace("|", " ")).lstrip("\u00b6").strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", required=True, type=Path)
    ap.add_argument("--language", default="id")
    ap.add_argument("--testament", choices=["OT", "NT"], type=str.upper)
    ap.add_argument("--book", help="Book codes, comma-separated")
    ap.add_argument("--weak", action="store_true", help="Also list WEAK flags (open ending only)")
    ap.add_argument("--top", type=int, default=100, help="Max pairs to print")
    a = ap.parse_args()

    if not a.db.is_file() or a.db.stat().st_size == 0:
        sys.exit(f"ERROR: database missing or empty: {a.db.resolve()}")
    conn, where, params = sqlite3.connect(a.db), "", [a.language]
    if a.testament:
        where += " AND b.testament = ?"
        params.append(a.testament)
    if a.book:
        codes = [c.strip().upper() for c in a.book.split(",") if c.strip()]
        where += f" AND b.code IN ({','.join('?' * len(codes))})"
        params += codes
    try:
        rows = conn.execute(SQL.format(where=where), params).fetchall()
    except sqlite3.OperationalError:
        sys.exit("ERROR: no verse_translation table in this database (run stage 4 and load first).")

    strong, weak, checked = [], [], 0
    for (b1, c1, v1, t1), (b2, c2, v2, t2) in zip(rows, rows[1:]):
        if (b1, c1) != (b2, c2) or v1 == 0:
            continue
        checked += 1
        a_txt, b_txt = plain(t1), plain(t2)
        if not a_txt or not b_txt or not a_txt[-1].isalnum():
            continue
        (strong if b_txt[0].islower() else weak).append((f"{b1} {c1}:{v1}-{v2}", a_txt[-40:], b_txt[:40]))

    print(f"{len(rows)} verses read, {checked} consecutive pairs checked: {len(strong)} STRONG, {len(weak)} WEAK "
          f"({len({p[0].split(':')[0] for p in strong + weak})} chapters involved)", file=sys.stderr)
    shown = strong + (weak if a.weak else [])
    for ref, tail, head in shown[:a.top]:
        print(f"{'STRONG' if (ref, tail, head) in strong else 'weak  '} {ref:<14} ...{tail} || {head}...")
    if len(shown) > a.top:
        print(f"... {len(shown) - a.top} more (raise --top)", file=sys.stderr)
    if not a.weak and weak:
        print(f"{len(weak)} WEAK flags hidden; add --weak to list them.", file=sys.stderr)


if __name__ == "__main__":
    main()

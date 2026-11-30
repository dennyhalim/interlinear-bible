#!/usr/bin/env python3
"""
List translated text that still contains numerals (digits), so numbers can be written in words, as sources/eydv.md
asks. Scans verse_translation (Strong's tags such as {G5062} are ignored: their digits are not numerals) and the
word glosses in ai_gloss. Prints statistics and the first matches; --out writes every match to a TSV file
(kind, reference, numerals, context) that can be used to choose verses to redo.

Usage:
  find_numbers.py --db output/interlinear.sqlite
  find_numbers.py --db output/interlinear.sqlite --only verses --show 50 --out output/staging/numerals.tsv
"""
import argparse
import collections
import re
import sqlite3
import sys
from pathlib import Path

TAG = re.compile(r"\{[HG]\d+\}")
NUM = re.compile(r"\d[\d.,]*\d|\d")          # 40, 13.000, 12,5, 1998
VERSES = ("SELECT vt.verse_id, b.code, v.chapter, v.verse, vt.text FROM verse_translation vt "
          "JOIN verse v ON v.verse_id = vt.verse_id JOIN book b ON b.book_id = v.book_id "
          "WHERE vt.language = ? ORDER BY b.ordinal, v.chapter, v.verse")
GLOSSES = ("SELECT w.word_id, b.code, v.chapter, v.verse, ag.gloss, w.surface FROM ai_gloss ag "
           "JOIN word w ON w.word_id = ag.word_id JOIN verse v ON v.verse_id = w.verse_id JOIN book b ON b.book_id = v.book_id "
           "WHERE ag.gloss GLOB '*[0-9]*' ORDER BY b.ordinal, v.chapter, v.verse, w.position")


def context(text, token, width=30):
    i = text.find(token)
    return text[max(0, i - width): i + len(token) + width].replace("\n", " ")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", required=True, type=Path)
    ap.add_argument("--language", default="id")
    ap.add_argument("--only", choices=["verses", "glosses"], help="Scan only the verse translations or only the word glosses")
    ap.add_argument("--show", type=int, default=20, help="How many matches to print per kind (default 20)")
    ap.add_argument("--out", type=Path, help="Write every match to this TSV file")
    a = ap.parse_args()

    if not a.db.is_file() or a.db.stat().st_size == 0:
        sys.exit(f"ERROR: database missing or empty: {a.db.resolve()}")
    conn = sqlite3.connect(a.db)
    found, lines = [], []

    if a.only != "glosses":
        try:
            rows = conn.execute(VERSES, (a.language,)).fetchall()
        except sqlite3.OperationalError:
            rows = []
            print("NOTE: no verse_translation table yet.", file=sys.stderr)
        hits, counts = [], collections.Counter()
        for _, code, ch, vs, text in rows:
            plain = TAG.sub("", text)
            tokens = NUM.findall(plain)
            if tokens:
                hits.append((f"{code} {ch}:{vs}", tokens, context(plain, tokens[0])))
                counts.update(tokens)
        print(f"verse_translation: {len(rows)} verses checked, {len(hits)} contain numerals "
              f"({sum(counts.values())} numerals, {len(counts)} distinct)", file=sys.stderr)
        if counts:
            print("  most common: " + ", ".join(f"{t} x{n}" for t, n in counts.most_common(10)), file=sys.stderr)
        for ref, tokens, ctx in hits[:a.show]:
            print(f"  {ref}: {' '.join(tokens)} | {ctx}")
        if len(hits) > a.show:
            print(f"  ... {len(hits) - a.show} more (use --show or --out)", file=sys.stderr)
        found += [("verse", ref, " ".join(t), ctx) for ref, t, ctx in hits]

    if a.only != "verses":
        rows = conn.execute(GLOSSES).fetchall()
        total = conn.execute("SELECT COUNT(*) FROM ai_gloss").fetchone()[0]
        counts = collections.Counter(r[4] for r in rows)
        print(f"ai_gloss: {total} glosses checked, {len(rows)} contain digits ({len(counts)} distinct)", file=sys.stderr)
        if counts:
            print("  most common: " + ", ".join(f"{g} x{n}" for g, n in counts.most_common(10)), file=sys.stderr)
        for _, code, ch, vs, gloss, surface in rows[:a.show]:
            print(f"  {code} {ch}:{vs}: {surface} -> {gloss}")
        if len(rows) > a.show:
            print(f"  ... {len(rows) - a.show} more (use --show or --out)", file=sys.stderr)
        found += [("gloss", f"{code} {ch}:{vs}", gloss, surface) for _, code, ch, vs, gloss, surface in rows]

    if a.out:
        a.out.parent.mkdir(parents=True, exist_ok=True)
        with a.out.open("w", encoding="utf-8") as f:
            f.write("kind\treference\tnumerals\tcontext\n")
            for kind, ref, nums, ctx in found:
                f.write(f"{kind}\t{ref}\t{nums}\t{ctx}\n")
        print(f"Wrote {len(found)} matches -> {a.out}", file=sys.stderr)
    conn.close()


if __name__ == "__main__":
    main()

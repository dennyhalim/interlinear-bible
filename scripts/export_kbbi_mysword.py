#!/usr/bin/env python3
"""
Convert the KBBI SQL database (github.com/dyazincahya/KBBI-SQL-database, edisi-IV/dictionary__SQLite.sql)
to a MySword dictionary module (.dct.mybible): a SQLite file with a Details table and a
dictionary(word, data) table.

What it handles (checked against the real file, 115,978 rows):
  - type 1 rows hold HTML that is entity-escaped (&lt;b&gt;): unescaped once into real <b>, <i>, <sup>.
  - type 2 rows are plain text with newlines: HTML-escaped, newlines -> <br>.
  - words carry trailing spaces and mixed case, and repeat (homonyms, and both types for one word):
    rows are merged per word (trimmed, case-insensitive), type 1 first, separated by <hr>.
  - truncated rows leave tags open (e.g. '<i>abnormal'): they are closed per row.
  - Reduces 115,978 rows to one entry per word, so lookup shows every sense.

Usage:
  export_kbbi_mysword.py --src dictionary__SQLite.sql --out output/exports/kbbi.dct.mybible
  (--src may also be a .sqlite file containing the `dictionary` table)
"""
import argparse
import html
import re
import sqlite3
import sys
from datetime import date
from pathlib import Path

DDL = "CREATE TABLE dictionary (_id INTEGER PRIMARY KEY AUTOINCREMENT, word TEXT NOT NULL, arti TEXT, type INTEGER);"


def load_source(path):
    """Open the source as a SQLite connection; a .sql dump is run into memory first."""
    if not path.is_file() or path.stat().st_size == 0:
        sys.exit(f"ERROR: source missing or empty: {path.resolve()}")
    if path.suffix.lower() == ".sql":
        conn = sqlite3.connect(":memory:")
        conn.executescript(DDL + path.read_text(encoding="utf-8"))
        return conn
    return sqlite3.connect(path)


TAG = re.compile(r"<(/?)(b|i|sup|sub|u)>")


def balance(text):
    """Close tags that a truncated source row left open (and drop stray closers), so they cannot leak into the next sense."""
    stack, out, last = [], [], 0
    for m in TAG.finditer(text):
        closing, name = m.group(1), m.group(2)
        if closing and name not in stack:
            out.append(text[last:m.start()])      # stray closer: dropped
        else:
            out.append(text[last:m.start()])
            if closing:                           # close any inner tags still open first
                while stack[-1] != name:
                    out.append(f"</{stack.pop()}>")
                stack.pop()
            else:
                stack.append(name)
            out.append(m.group(0))
        last = m.end()
    out.append(text[last:])
    return "".join(out) + "".join(f"</{t}>" for t in reversed(stack))


def render(arti, kind):
    """Entry body as MySword HTML."""
    text = (arti or "").strip()
    if kind == 1:                      # escaped HTML markup -> real tags, balanced
        return balance(html.unescape(text))
    return html.escape(text, quote=False).replace("\n", "<br>")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--description", default="Kamus Besar Bahasa Indonesia (KBBI)")
    ap.add_argument("--abbreviation", default="KBBI", help="No spaces")
    a = ap.parse_args()
    if " " in a.abbreviation:
        sys.exit("ERROR: --abbreviation must not contain spaces.")

    src = load_source(a.src)
    rows = src.execute("SELECT word, arti, type FROM dictionary ORDER BY type, _id").fetchall()
    entries, display = {}, {}
    skipped = 0
    for word, arti, kind in rows:
        w = (word or "").strip()
        body = render(arti, kind)
        if not w or not body:
            skipped += 1
            continue
        key = w.lower()
        display.setdefault(key, w.lower() if w.isupper() else w)   # keep the first spelling seen
        entries.setdefault(key, []).append(body)

    a.out.parent.mkdir(parents=True, exist_ok=True)
    if a.out.exists():
        a.out.unlink()
    out = sqlite3.connect(a.out)
    out.execute("CREATE TABLE Details (Title NVARCHAR(255), Description NVARCHAR(255), Abbreviation NVARCHAR(50), "
                "Comments TEXT, Version TEXT, VersionDate DATETIME, PublishDate DATETIME, Language NVARCHAR(10), "
                "RightToLeft BOOL, Strong BOOL)")   # MySword reads Title, Abbreviation, Strong, Language, VersionDate, RightToLeft, Description
    out.execute("CREATE TABLE dictionary (word NVARCHAR(100), data TEXT)")
    today = date.today().isoformat()
    out.execute("INSERT INTO Details VALUES (?,?,?,?,?,?,?,?,?,?)",
                (a.description, a.description, a.abbreviation,
                 "Source: KBBI SQL database (Badan Bahasa). Personal, non-commercial use.",
                 "1.0", today, today, "ind", 0, 0))
    out.executemany("INSERT INTO dictionary (word, data) VALUES (?,?)",
                    ((display[k], "<hr>".join(v)) for k, v in sorted(entries.items())))
    out.execute("CREATE INDEX dictionary_word ON dictionary (word)")
    out.commit()

    n = out.execute("SELECT COUNT(*) FROM dictionary").fetchone()[0]
    size = a.out.stat().st_size / 1e6
    print(f"Source rows: {len(rows)} ({skipped} skipped empty)", file=sys.stderr)
    print(f"Entries written: {n} unique words (merged {len(rows) - skipped - n} duplicate rows) -> {a.out} ({size:.1f} MB)", file=sys.stderr)
    out.close()


if __name__ == "__main__":
    main()

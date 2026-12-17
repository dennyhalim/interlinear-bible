#!/usr/bin/env python3
"""
Remove glosses and verse translations of the TR variant verses, so stages 3 and 4 redo them.

Needed once after rebuilding with the fixed parse_tr.py: the verses listed by `parse_tr.py --report` were glossed
and translated from wrong words. Cleans the gloss JSONL, the verse JSONL and the ai_gloss / verse_translation
tables. Without --apply it only reports. With --apply, each changed JSONL is first copied to a .bak-<time> file.
Run once: running it again after redoing the verses would remove the new work too.

Usage:
  drop_variant_verses.py --db output/interlinear.sqlite --report output/staging/tr_variants.txt \
    --glosses output/staging/aigloss-refs2.jsonl --verses output/staging/verses_id.jsonl [--apply]
"""
import argparse
import json
import os
import re
import shutil
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

REF = re.compile(r"^([1-3]?[A-Z]{2,3}) (\d+):(\d+)\b")


def read_report(path):
    """{(book, chapter, verse)} from the lines 'MAT 1:1<TAB>A=4<TAB>B=4'."""
    lines = path.read_text(encoding="utf-8").splitlines()
    return {(m[1], int(m[2]), int(m[3])) for m in map(REF.match, lines) if m}


def clean(path, is_target, apply, label):
    """Drop the JSONL records for which is_target(record) is true; other lines are kept byte for byte."""
    if not path.is_file():
        print(f"{label}: {path} not found, skipped", file=sys.stderr)
        return
    keep, dropped = [], 0
    with path.open(encoding="utf-8", newline="") as f:
        for line in f:
            try:
                hit = is_target(json.loads(line))
            except (json.JSONDecodeError, KeyError, TypeError, AttributeError):
                hit = False
            if hit:
                dropped += 1
            else:
                keep.append(line)
    print(f"{label}: {dropped} records to remove, {len(keep)} lines kept ({path})", file=sys.stderr)
    if apply and dropped:
        backup = path.with_name(f"{path.name}.bak-{datetime.now():%Y%m%d-%H%M%S}")
        shutil.copy2(path, backup)
        tmp = path.with_name(path.name + ".tmp")
        with tmp.open("w", encoding="utf-8", newline="") as f:
            f.writelines(keep)
        os.replace(tmp, path)
        print(f"  backup -> {backup}", file=sys.stderr)


def main():
    ap = argparse.ArgumentParser()
    for name in ("--db", "--report", "--glosses", "--verses"):
        ap.add_argument(name, required=True, type=Path)
    ap.add_argument("--apply", action="store_true", help="Remove the records (default: report only)")
    a = ap.parse_args()

    for path in (a.db, a.report):
        if not path.is_file() or path.stat().st_size == 0:
            sys.exit(f"ERROR: missing or empty: {path.resolve()}")
    refs = read_report(a.report)
    if not refs:
        sys.exit(f"ERROR: no verse references in {a.report}")

    conn = sqlite3.connect(a.db)
    ids = {(b, c, v): vid for vid, b, c, v in conn.execute(
        "SELECT v.verse_id, b.code, v.chapter, v.verse FROM verse v JOIN book b ON b.book_id = v.book_id")}
    verse_ids = {ids[r] for r in refs if r in ids}
    if len(verse_ids) != len(refs):
        sys.exit(f"ERROR: only {len(verse_ids)} of {len(refs)} listed verses are in the database; nothing changed")
    print(f"Variant verses: {len(refs)} in {len({r[:2] for r in refs})} chapters, {len({r[0] for r in refs})} books",
          file=sys.stderr)

    clean(a.glosses, lambda r: (r.get("book"), r.get("chapter"), r.get("verse")) in refs, a.apply, "Gloss file")
    clean(a.verses, lambda r: r["verse_id"] in verse_ids, a.apply, "Verse file")

    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    marks = ",".join("?" * len(verse_ids))
    for table, where in (("ai_gloss", f"word_id IN (SELECT word_id FROM word WHERE verse_id IN ({marks}))"),
                         ("verse_translation", f"verse_id IN ({marks})")):
        if table not in tables:
            continue
        n = conn.execute(f"SELECT COUNT(*) FROM {table} WHERE {where}", list(verse_ids)).fetchone()[0]
        print(f"Database {table}: {n} rows to remove", file=sys.stderr)
        if a.apply:
            conn.execute(f"DELETE FROM {table} WHERE {where}", list(verse_ids))
    conn.commit()
    conn.close()
    print("Done." if a.apply else "Report only: nothing changed. Add --apply to remove.", file=sys.stderr)


if __name__ == "__main__":
    main()

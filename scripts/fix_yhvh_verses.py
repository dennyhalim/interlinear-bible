#!/usr/bin/env python3
"""
Normalize the divine name in stage 4 verse text: the word right before a {H3068}/{H3069} tag
(TUHAN, Tuhan, ALLAH, YHWH, YEHOVAH, also with a suffix such as -Nya) becomes "Yehovah".
Words without those tags (e.g. Adonai "Tuhan" tagged H136) are not touched.

Patches the database and, with --jsonl, the working verse file, so a reload does not undo it.
Prints verses scanned/changed, words changed, and verses with the tag but no "Yehovah" left.

Usage:
  fix_yhwh_verses.py --db output/interlinear.sqlite --jsonl output/staging/verses_id.jsonl [--dry-run]
"""
import argparse
import json
import re
import sqlite3
import sys
from pathlib import Path

PAT = re.compile(r"\b(?:tuhan|allah|yhwh|yehovah)(?=(?:-\w+)?\{H306[89]\})", re.I)
TAGGED = re.compile(r"\{H306[89]\}")


def fix(text):
    return PAT.subn("Yehovah", text)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", required=True, type=Path)
    ap.add_argument("--jsonl", type=Path)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    if not a.db.is_file() or a.db.stat().st_size == 0:
        sys.exit(f"ERROR: database missing or empty: {a.db.resolve()}")

    conn = sqlite3.connect(a.db)
    rows = conn.execute("SELECT verse_id, language, text FROM verse_translation "
                        "WHERE text LIKE '%{H3068}%' OR text LIKE '%{H3069}%'").fetchall()
    changed = words = 0
    left = []
    for vid, lang, text in rows:
        new, n = fix(text)
        if "Yehovah" not in new:
            left.append(vid)
        if new != text:
            changed += 1
            words += n
            if not a.dry_run:
                conn.execute("UPDATE verse_translation SET text = ? WHERE verse_id = ? AND language = ?", (new, vid, lang))
    conn.commit()
    print(f"DB: {len(rows)} verses with H3068/H3069 tags, {changed} changed, {words} words replaced", file=sys.stderr)
    print(f"DB: {len(left)} verses have the tag but no 'Yehovah' (review): {left[:15]}", file=sys.stderr)

    if a.jsonl and a.jsonl.exists():
        out, jchanged, jwords = [], 0, 0
        for line in a.jsonl.read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                out.append(line)
                continue
            new, n = fix(r.get("text", ""))
            if new != r.get("text"):
                r["text"], jchanged, jwords = new, jchanged + 1, jwords + n
                line = json.dumps(r, ensure_ascii=False)
            out.append(line)
        if not a.dry_run:
            a.jsonl.write_text("\n".join(out) + "\n", encoding="utf-8")
        print(f"JSONL: {len(out)} records, {jchanged} changed, {jwords} words replaced", file=sys.stderr)
    if a.dry_run:
        print("Dry run: nothing written.", file=sys.stderr)
    conn.close()


if __name__ == "__main__":
    main()

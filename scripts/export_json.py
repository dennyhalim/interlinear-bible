#!/usr/bin/env python3
"""
Export the Bible as static JSON files for a plain HTML + JS page (json-milestones.md: M1 text, M3 words, M4 search).

Writes into --out (for example web/data/v1):
  manifest.json          schema, build id, counts, license, attribution (written last)
  books.json             [{code, name, abbr, testament, chapters, verses: [verse count per chapter]}]
  text/BOOK/N.json       {"book", "chapter", "verses": {"1": "¶ Pada mula{H7225} ..."}, "gloss": [4, 7]}
  words/BOOK/N.json      {"book", "chapter", "fields": [...], "verses": {"1": [[surface, translit, [strongs], [morph], gloss]]}}
  lex/H4.json            Strong's entries H400-H499 (G30 = G3000-G3099): {"H430": [{d, w, t, e, i, m}]}
  morph.json             {"HNcmsa": "Noun, Common, Masculine, Singular, Absolute"}
  occ/H4.json            verses where each number occurs, canonical order: {"H430": ["GEN.1.1", "GEN.1.2", ...]}
  search/ot.json nt.json translated verses as plain text: [["GEN", 1, 1, "Pada mula Allah menciptakan ..."]]
  search/lemma.json      {"H430": [original word, transliteration, glosses, verse count]}, for numbers that occur in the text

Verse text is the stage 4 translation as stored: Strong's tags {G746}, a leading ¶ for a paragraph, " | " between
poetry lines. A verse without a translation gets its joined word glosses instead and is listed in "gloss", so the
page can label it. Verse 0 is a Psalm title. Empty verses are skipped and counted.
Word rows use the gloss priority of bible_export_common (ai_gloss, translated lexicon, English lexicon, source).
Strong's numbers are written without zero padding, keeping the sense letter (H7225G). Morphology codes are split at
"/" with the language letter put back (HR/Ncfsa -> HR, HNcfsa), the same as word_morph_part.
Lexicon entries: d = Strong's with sense letter, w = original word, t = transliteration, e = English gloss,
i = Indonesian gloss, m = English definition reduced to <b>, <i> and <br> (everything else is dropped, text is escaped),
h = Hebrew words found in a GREEK definition with their Strong's numbers, [[word, ["H7725"]], ...] (see
hebrew_strongs.py; a spelling that fits several numbers lists up to 5; words that fit none are left out).
The lexicon and morphology files are reference data and are always written in full, whatever the scope.
Occurrences are by base number (H430 covers the senses H430G, H430H); particles H9000+ are not listed. Search text
holds only verses with a natural translation (word-gloss fallback verses are left out), with the tags, the paragraph
mark and the poetry bars removed. books, occ, search and the manifest describe the scope, so a scoped export is for
testing: it overwrites them with its own books only.
The build id is a hash of the files written (not of the time), so it only changes when the data changes; the page
adds it to every URL (?v=build) to cache files for long.

A full export (no scope option) first deletes out/text, words, lex, occ and search, so no stale file survives; a scoped
export (--book / --group / --testament) only overwrites. Run it on your own machine: CI has no translations.

Usage:
  export_json.py --db output/interlinear.sqlite --out web/data/v1
  export_json.py --db ... --out ... --book GEN,JHN        (or --group torah, --testament NT)
"""
import argparse
import gzip
import hashlib
import html
import json
import re
import shutil
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import bible_export_common as bec
from book_names_id import abbr_id, name_id
from hebrew_strongs import HEB_WORD, hebrew_index, hebrew_numbers

SCHEMA = 1
EXPECTED_CHAPTERS = 1189          # 929 OT + 260 NT, standard English numbering
LICENSE = "CC BY-NC-SA 4.0"
WORD_FIELDS = ["surface", "translit", "strongs", "morph", "gloss"]
ATTRIBUTION = [
    "NT source: Textus Receptus, Robinson parsing (byztxt), public domain.",
    "OT source: Masoretic Text, Leningrad Codex via STEPBible TAHOT, CC BY 4.0.",
    "Lexicons and morphology: STEPBible TBESG, TBESH, TEGMC, TEHMC, CC BY 4.0.",
    "Indonesian text generated with a language model from word-by-word glosses, spelling per EYD Edisi V.",
]
STRONG = re.compile(r"([HG])0*(\d+)([A-Za-z]?)")
TOKEN = re.compile(r"<(?=/?\s*[A-Za-z])[^<>]*>")
TAG = re.compile(r"\{[HG]\d+[A-Za-z]?\}")
TAGNAME = re.compile(r"<\s*(/?)\s*([A-Za-z][A-Za-z0-9]*)")


def dumps(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def norm_strong(s):
    """'H0430G' -> 'H430G', 'G0746' -> 'G746'; None when it is not a Strong's number."""
    m = STRONG.match(s or "")
    return f"{m[1]}{m[2]}{m[3]}" if m else None


def split_morph(code):
    """'HR/Ncfsa' -> ['HR', 'HNcfsa'] (the language letter of the first part goes back on the others, as build_db does)."""
    parts = [p.strip() for p in (code or "").split("/") if p.strip()]
    prefix = parts[0][0] if parts and parts[0][0].isalpha() else None
    return [p if i == 0 or not prefix or p.startswith(prefix) else prefix + p for i, p in enumerate(parts)]


def clean_meaning(text):
    """Lexicon definition -> safe HTML: only <b>, <i> and <br> survive (no attributes), all text is escaped, open tags are closed."""
    text = text or ""
    out, stack, pos = [], [], 0
    for m in TOKEN.finditer(text):
        out.append(html.escape(html.unescape(text[pos:m.start()]), quote=False))
        pos = m.end()
        tag = TAGNAME.match(m.group())
        if not tag or tag[2].lower() not in ("b", "i", "br"):
            continue
        closing, name = tag[1], tag[2].lower()
        if name == "br":
            out.append("<br>")
        elif not closing:
            stack.append(name)
            out.append(f"<{name}>")
        elif name in stack:                              # a stray closer is dropped
            while stack[-1] != name:
                out.append(f"</{stack.pop()}>")
            out.append(f"</{stack.pop()}>")
    out.append(html.escape(html.unescape(text[pos:]), quote=False))
    out.extend(f"</{t}>" for t in reversed(stack))
    return "".join(out).strip()


def plain_text(text):
    """Verse text for searching: no Strong's tags, no paragraph mark, poetry lines joined by a space."""
    return re.sub(r"\s+", " ", TAG.sub("", text).replace("|", " ").lstrip("\u00b6")).strip()


def occ_key(s):
    """'H7225G' -> 'H7225' (the base number); None for particles H9000+ and anything that is not a Strong's number."""
    m = STRONG.match(s or "")
    return None if not m or (m[1] == "H" and int(m[2]) >= 9000) else f"{m[1]}{int(m[2])}"


def shard_name(key):
    return f"{key[0]}{int(key[1:]) // 100}"


def word_row(w):
    return [w["surface"] or "", w["translit"] or "", [s for s in map(norm_strong, w["strongs_parts"]) if s],
            split_morph(w["morph_code"]), w["gloss"] or ""]


def verse_text(conn, verse_id, language, words):
    """(text, kind): the tagged translation ('text'), else the joined word glosses ('gloss'), else (None, None)."""
    text = bec.get_verse_translation(conn, verse_id, language, tagged=True)
    if text and text.strip():
        return text.strip(), "text"
    text = " ".join(w["gloss"] for w in words if w["gloss"] and w["gloss"] != "-" and not w["gloss"].startswith("("))
    return (text, "gloss") if text else (None, None)


def lexicon_shards(conn, language):
    """({shard: {"H430": [entry, ...]}}, entries, with Indonesian gloss, with definition, (stats, unmatched Hebrew words))."""
    shards, n, with_id, with_def = defaultdict(dict), 0, 0, 0
    forms = [(int(m[2]), f) for e, f in conn.execute("SELECT estrong, word_form FROM lexicon_entry WHERE language = 'hebrew'")
             if (m := STRONG.match(e or "")) and not int(m[2]) >= 9000]       # H9000+ particles are not entries
    heb_index, heb, missing = hebrew_index(forms), Counter(), Counter()
    for estrong, dstrong, form, translit, gloss, meaning, gloss_id, language in conn.execute(
            "SELECT le.estrong, le.dstrong, le.word_form, le.translit, le.gloss, le.meaning, lgt.gloss, le.language FROM lexicon_entry le "
            "LEFT JOIN lexicon_gloss_translation lgt ON lgt.lexicon_id = le.lexicon_id AND lgt.language = ? "
            "ORDER BY le.lexicon_id", (language,)):
        m = STRONG.match(estrong or "") or STRONG.match(dstrong or "")
        if not m:
            continue
        key, number = f"{m[1]}{int(m[2])}", int(m[2])
        entry = {"d": norm_strong(dstrong) or key, "w": (form or "").lstrip("/"), "t": translit or "", "e": gloss or "",
                 "i": gloss_id or "", "m": clean_meaning(meaning)}
        if language == "greek" and entry["m"]:
            entry["h"], seen = [], set()
            for word in HEB_WORD.findall(entry["m"]):
                if word in seen:
                    continue
                seen.add(word)
                heb["words"] += 1
                nums = hebrew_numbers(heb_index, word)
                if nums:
                    heb["unique" if len(nums) == 1 else "ambiguous"] += 1
                    entry["h"].append([word, [f"H{x}" for x in nums[:5]]])
                else:
                    missing[word] += 1
        shards[f"{m[1]}{number // 100}"].setdefault(key, []).append({k: v for k, v in entry.items() if v})
        n += 1
        with_id += bool(gloss_id)
        with_def += bool(entry["m"])
    return shards, n, with_id, with_def, (heb, missing)


def morph_summary(description, fields_json):
    """'Function=Noun; Case=Nominative' (as parsed) -> 'Noun, Nominative'; notes in parentheses are dropped."""
    values = [re.sub(r"\s*\(.*?\)", "", str(v)).strip() for v in (json.loads(fields_json) if fields_json else {}).values()]
    return ", ".join(v for v in values if v) or description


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
    if not scoped:
        for folder in ("text", "words", "lex", "occ", "search"):
            shutil.rmtree(a.out / folder, ignore_errors=True)
    a.out.mkdir(parents=True, exist_ok=True)

    stats, digest, largest = Counter(), hashlib.sha256(), ("", 0)
    used_morph = Counter()                                   # morphology code -> words that use it
    occ, search = defaultdict(list), {"OT": [], "NT": []}      # Strong's base -> verse refs; translated verses by testament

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
            body, gloss, interlinear = {}, [], {}
            for verse_id, v in verses:
                words = bec.get_words_for_verse(conn, verse_id, a.language)
                if words:
                    interlinear[str(v)] = [word_row(w) for w in words]
                    for row in interlinear[str(v)]:
                        used_morph.update(row[3])
                    for key in {occ_key(s) for row in interlinear[str(v)] for s in row[2]} - {None}:
                        occ[key].append(f"{code}.{chapter}.{v}")
                    stats["words"] += len(words)
                    stats.update("gloss_" + w["gloss_source"] for w in words)
                text, kind = verse_text(conn, verse_id, a.language, words)
                if kind is None:
                    stats["empty"] += 1
                    continue
                body[str(v)] = text
                stats[kind] += 1
                if kind == "text":
                    search[testament].append([code, chapter, v, plain_text(text)])
                if kind == "gloss":
                    gloss.append(v)
            if interlinear:
                emit(f"words/{code}/{chapter}.json", {"book": code, "chapter": chapter, "fields": WORD_FIELDS, "verses": interlinear})
            if not body:
                print(f"WARN: {code} {chapter} has no text at all; no text file written", file=sys.stderr)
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

    shards, lex_n, lex_id, lex_def, (heb, heb_missing) = lexicon_shards(conn, a.language)
    for shard, entries in sorted(shards.items()):
        emit(f"lex/{shard}.json", entries)
    morph = {code: morph_summary(desc, fields) for code, desc, fields in conn.execute(
        "SELECT code, description, fields_json FROM morphology_code WHERE code NOT LIKE '%:%' ORDER BY morph_id")}   # "H:N" style codes are lexicon labels
    emit("morph.json", morph)
    occ_shards = defaultdict(dict)
    for key in sorted(occ, key=lambda k: (k[0], int(k[1:]))):
        occ_shards[shard_name(key)][key] = occ[key]
    for shard, refs in sorted(occ_shards.items()):
        emit(f"occ/{shard}.json", refs)
    for part, rows in search.items():
        if rows:
            emit(f"search/{part.lower()}.json", rows)
    lemma, no_entry = {}, 0
    for key in sorted(occ, key=lambda k: (k[0], int(k[1:]))):
        entries = shards.get(shard_name(key), {}).get(key)
        if not entries:
            no_entry += 1
            continue
        glosses = list(dict.fromkeys(g for g in (e.get("i") or e.get("e") for e in entries) if g))
        lemma[key] = [entries[0].get("w", ""), entries[0].get("t", ""), "; ".join(glosses)[:90], len(occ[key])]
    emit("search/lemma.json", lemma)
    no_desc = {c: n for c, n in used_morph.items() if c not in morph}

    scope = (f"group {a.group}" if a.group else f"testament {a.testament.upper()}" if a.testament
             else f"book {a.book}" if a.book else "whole Bible")
    written = stats["text"] + stats["gloss"]
    sources = {k[6:]: v for k, v in stats.items() if k.startswith("gloss_")}
    manifest = {
        "schema": SCHEMA, "build": digest.hexdigest()[:10], "built_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "language": a.language, "scope": scope,
        "counts": {"books": len(book_rows), "chapters": stats["chapters"], "verses": written,
                   "translated": stats["text"], "gloss_fallback": stats["gloss"], "empty": stats["empty"],
                   "words": stats["words"], "lexicon": lex_n, "morph": len(morph), "morph_missing": len(no_desc),
                   "search_verses": sum(map(len, search.values())), "strongs_in_text": len(occ), "lemma": len(lemma)},
        "word_glosses": sources,
        "files": stats["files"], "license": a.license, "attribution": ATTRIBUTION,
    }
    (a.out / "manifest.json").write_bytes(dumps(manifest))

    print(f"Scope: {scope}", file=sys.stderr)
    print(f"Books: {len(book_rows)} | chapters: {stats['chapters']} | verses: {written} written, {stats['empty']} empty", file=sys.stderr)
    print(f"Verse text: {stats['text']} natural translation, {stats['gloss']} joined-gloss fallback", file=sys.stderr)
    total = stats["words"]
    print(f"Words: {total} | gloss from: " + ", ".join(f"{k} {v} ({100 * v / total:.1f}%)" for k, v in sorted(sources.items(), key=lambda kv: -kv[1])) if total
          else "Words: 0", file=sys.stderr)
    if not scoped:
        in_db = conn.execute("SELECT COUNT(*) FROM word").fetchone()[0]
        if in_db != total:
            print(f"  WARNING: {total} words written, the database has {in_db}", file=sys.stderr)
        if stats["chapters"] != EXPECTED_CHAPTERS:
            print(f"  WARNING: {stats['chapters']} chapters, expected {EXPECTED_CHAPTERS}", file=sys.stderr)
    print(f"Morphology: {len(used_morph)} codes used by words, {len(no_desc)} without a description ({sum(no_desc.values())} words; the page shows the raw code)", file=sys.stderr)
    print(f"Lexicon: {lex_n} entries in {len(shards)} files ({lex_id} with Indonesian gloss, {lex_def} with definition)", file=sys.stderr)
    if heb["words"]:
        top = ", ".join(f"{w} x{n}" for w, n in heb_missing.most_common(8))
        print(f"Hebrew words in Greek definitions: {heb['words']} found: {heb['unique']} numbered uniquely, {heb['ambiguous']} ambiguous "
              f"(several numbers), {sum(heb_missing.values())} not in the lexicon" + (f"; most common unmatched: {top}" if top else ""), file=sys.stderr)
    print(f"Occurrences: {len(occ)} Strong's numbers, {sum(map(len, occ.values()))} verse references in {len(occ_shards)} files | "
          f"{no_entry} numbers occur but have no lexicon entry", file=sys.stderr)
    print(f"Search: {sum(map(len, search.values()))} translated verses (OT {len(search['OT'])}, NT {len(search['NT'])}) | "
          f"lemma index {len(lemma)} entries", file=sys.stderr)
    if stats["gloss"]:
        print("  NOTE: fallback verses are word glosses, not a sentence; run stage 4 for them to read naturally", file=sys.stderr)
    print(f"Files: {stats['files'] + 1} | {stats['raw'] / 1e6:.1f} MB raw, ~{stats['gz'] / 1e6:.1f} MB gzip | "
          f"largest {largest[0]} ({largest[1] / 1e3:.0f} KB) | build {manifest['build']} -> {a.out}", file=sys.stderr)
    conn.close()


if __name__ == "__main__":
    main()

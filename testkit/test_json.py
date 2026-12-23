#!/usr/bin/env python3
"""
Tests for export_json.py (manifest, books, text, words, lexicon, morphology, occurrences, search) on a toy database (no network).

Usage, from the package root:   python testkit/test_json.py
"""
import contextlib
import io
import json
import os
import sqlite3
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "testkit")]
import mkdb                    # noqa: E402
import export_json as ej       # noqa: E402

results = []


def check(name, cond):
    results.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + name)


def run(*argv):
    old, err = sys.argv, io.StringIO()
    sys.argv = ["x", *map(str, argv)]
    try:
        with contextlib.redirect_stderr(err):
            ej.main()
    except SystemExit as e:
        err.write(str(e))
    finally:
        sys.argv = old
    return err.getvalue()


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def tree(root):
    return sorted(p.relative_to(root).as_posix() for p in Path(root).rglob("*.json"))


DANGER = "<b onclick=\"x()\">Yah</b><script>alert(1)</script> &lt;b&gt;<ref='Mat.8.8'>Mat.8:8</ref><BR />x<i>open"


def fixture(path):
    """mkdb's toy Bible (GEN 1:1-4, 2:1-2, EXO 1:1, MAT 3:1) plus translations for 6 verses, a Psalm-style title
    (GEN 3:0 and 3:1) and one verse with no words and no translation (EXO 1:2)."""
    mkdb.build(path)
    c = sqlite3.connect(path)
    c.execute("create table verse_translation(verse_id integer, language text, text text, primary key(verse_id, language))")
    c.executemany("insert into verse values (?,?,?,?)", [(60, 1, 3, 0), (61, 1, 3, 1), (70, 2, 1, 2)])
    c.execute("insert into word values (90, 60, 1, 'hebrew', 'mizmor', 'miz', 'H4210', '[\"H4210\"]', 'HNcmsa', NULL)")
    c.execute("insert into word values (91, 61, 1, 'hebrew', 'lamah', 'la', 'H3068G', '[\"H3068G\"]', 'HNcmsa', NULL)")
    for col in ("word_form", "translit", "meaning", "language"):
        c.execute(f"alter table lexicon_entry add column {col} text")
    c.execute("update lexicon_entry set word_form = 'w' || estrong, translit = 't' || estrong, "
              "language = case when estrong like 'H%' then 'hebrew' else 'greek' end")
    c.execute("update lexicon_entry set word_form = '/אדון' where estrong = 'H0113'")      # a leading '/' (particle form) is dropped
    c.execute("update lexicon_entry set meaning = ? where estrong = 'H3068'", (DANGER,))
    c.execute("create table morphology_code(morph_id integer primary key, language text, code text, description text, fields_json text)")
    c.executemany("insert into morphology_code (language, code, description, fields_json) values (?,?,?,?)", [
        ("hebrew", "HN", "Function=Noun", '{"Function": "Noun"}'),
        ("hebrew", "HNcmsa", "Function=Noun ; Form=Common", '{"Function": "Noun", "Form": "Common (hence x=y)"}'),
        ("hebrew", "H:N", "person", None), ("greek", "H:N", "thought", None)])              # lexicon-style labels are not exported
    c.execute("update word set morph_code = 'HXzzz' where word_id = 91")                    # a code with no description
    c.executemany("insert into verse_translation values (?,?,?)", [
        (1, "id", "¶ Pada mula{H5002} Allah menciptakan"),
        (2, "id", "Bumi belum berbentuk"),
        (3, "id", "¶ Berbahagialah orang itu{H3068} | yang tidak berjalan | dalam nasihat"),
        (60, "id", "Untuk pemimpin | pujian{H4210}"),
        (61, "id", "¶ Mengapa bangsa-bangsa ribut{H3068}"),
        (8, "id", "Pada mulanya{G3056} adalah Firman{G907}")])
    c.commit()
    c.close()


os.chdir(tempfile.mkdtemp())
fixture("db.sqlite")
Path("o/v1/text/OLD").mkdir(parents=True)
Path("o/v1/words/OLD").mkdir(parents=True)
for stale in ("text/OLD/1.json", "words/OLD/1.json", "lex/OLD.json", "occ/OLD.json", "search/OLD.json"):                 # files from an older export
    Path("o/v1", stale).parent.mkdir(parents=True, exist_ok=True)
    Path("o/v1", stale).write_text("{}", encoding="utf-8")

err = run("--db", "db.sqlite", "--out", "o/v1")
full_err = err
LEX = ["lex/G30.json", "lex/G9.json", "lex/H1.json", "lex/H30.json", "lex/H50.json"]
OCC = ["occ/G30.json", "occ/G9.json", "occ/H1.json", "occ/H30.json", "occ/H42.json", "occ/H50.json"]
check("files: manifest, books, morph, lexicon, occurrence and search files, text and words per chapter; stale files are gone after a full export",
      tree("o/v1") == sorted(["books.json", "manifest.json", "morph.json", *LEX, *OCC, "search/lemma.json", "search/nt.json", "search/ot.json",
                              *[f"{k}/{c}.json" for k in ("text", "words") for c in ("EXO/1", "GEN/1", "GEN/2", "GEN/3", "MAT/3")]]))
g1 = load("o/v1/text/GEN/1.json")
check("text: tags, paragraph mark and poetry bars are kept as stored",
      g1["book"] == "GEN" and g1["chapter"] == 1 and g1["verses"]["1"].startswith("¶ Pada mula{H5002} Allah")
      and " | " in load("o/v1/text/GEN/1.json")["verses"]["3"] and "{H3068}" in g1["verses"]["3"])
check("fallback: a verse with no translation gets its joined glosses and is listed in 'gloss'; translated verses are not",
      g1["verses"]["4"] == "ucapan TUHAN tuan" and g1["gloss"] == [4] and load("o/v1/text/GEN/2.json")["gloss"] == [1, 2])
g3 = load("o/v1/text/GEN/3.json")
check("a title (verse 0) is kept as verse '0'; a chapter with no fallback has no 'gloss' key",
      g3["verses"]["0"] == "Untuk pemimpin | pujian{H4210}" and "1" in g3["verses"] and "gloss" not in g3)
check("an empty verse is skipped, not written as an empty string", list(load("o/v1/text/EXO/1.json")["verses"]) == ["1"])
books = {b["code"]: b for b in load("o/v1/books.json")}
check("books.json: Indonesian names and abbreviations, testament, verses per chapter (highest verse number written)",
      books["GEN"]["name"] == "Kejadian" and books["GEN"]["abbr"] == "Kej" and books["GEN"]["testament"] == "OT"
      and books["GEN"]["verses"] == [4, 2, 1] and books["GEN"]["chapters"] == 3
      and books["MAT"]["name"] == "Matius" and books["MAT"]["verses"] == [0, 0, 1] and list(books) == ["GEN", "EXO", "MAT"])
m = load("o/v1/manifest.json")
check("manifest: schema, counts, license, attribution, 10-character build id",
      m["schema"] == 1 and m["counts"] == {"books": 3, "chapters": 5, "verses": 10, "translated": 6, "gloss_fallback": 4, "empty": 1,
                                   "words": 26, "lexicon": 5, "morph": 2, "morph_missing": 1,
                                   "search_verses": 6, "strongs_in_text": 6, "lemma": 5}
      and m["license"] == "CC BY-NC-SA 4.0" and len(m["attribution"]) >= 3 and len(m["build"]) == 10 and m["language"] == "id")
check("manifest: 'files' counts the data files (all but the manifest)", m["files"] == len(tree("o/v1")) - 1)
check("statistics: books, chapters, verses, text kinds, files, size and build are printed",
      "Books: 3 | chapters: 5 | verses: 10 written, 1 empty" in err and "6 natural translation, 4 joined-gloss fallback" in err
      and f"Files: {len(tree('o/v1'))}" in err and f"build {m['build']}" in err and "largest" in err)
check("a full export checks the chapter count; fallback verses are noted", "expected 1189" in err and "fallback verses" in err)
raw = Path("o/v1/text/GEN/1.json").read_bytes()
check("files are UTF-8 with real characters (no \\u escapes) and compact", "¶".encode() in raw and b"\\u00b6" not in raw and b'": ' not in raw)

run("--db", "db.sqlite", "--out", "o/again")
check("reproducible: the same data gives the same build id and identical chapter files",
      load("o/again/manifest.json")["build"] == m["build"] and Path("o/again/text/GEN/1.json").read_bytes() == raw)
c = sqlite3.connect("db.sqlite")
c.execute("update verse_translation set text = 'Bumi kosong' where verse_id = 2")
c.commit()
c.close()
run("--db", "db.sqlite", "--out", "o/changed")
check("the build id changes when the data changes", load("o/changed/manifest.json")["build"] != m["build"])

err = run("--db", "db.sqlite", "--out", "o/part", "--book", "gen")
check("--book gen: only Genesis, case-insensitive, no chapter-count warning",
      tree("o/part") == sorted(["books.json", "manifest.json", "morph.json", *LEX, "occ/H1.json", "occ/H30.json", "occ/H42.json", "occ/H50.json",
                                "search/lemma.json", "search/ot.json", "text/GEN/1.json", "text/GEN/2.json", "text/GEN/3.json",
                                "words/GEN/1.json", "words/GEN/2.json", "words/GEN/3.json"])
      and [b["code"] for b in load("o/part/books.json")] == ["GEN"] and "expected" not in err
      and load("o/part/manifest.json")["scope"] == "book gen" and load("o/part/manifest.json")["counts"]["words"] == 20 and "Scope: book gen" in err)
run("--db", "db.sqlite", "--out", "o/part", "--testament", "NT")
check("a scoped export only overwrites: files of other books from an earlier run stay",
      "text/GEN/1.json" in tree("o/part") and "text/MAT/3.json" in tree("o/part") and [b["code"] for b in load("o/part/books.json")] == ["MAT"])
run("--db", "db.sqlite", "--out", "o/torah", "--group", "torah")
check("--group torah: Genesis and Exodus", [b["code"] for b in load("o/torah/books.json")] == ["GEN", "EXO"]
      and load("o/torah/manifest.json")["counts"]["chapters"] == 4)
run("--db", "db.sqlite", "--out", "o/lang", "--license", "CC BY 4.0")
check("--license is written to the manifest", load("o/lang/manifest.json")["license"] == "CC BY 4.0")

err1 = run("--db", "db.sqlite", "--out", "o/bad1", "--group", "torah", "--testament", "NT")
err2 = run("--db", "db.sqlite", "--out", "o/bad2", "--book", "ZZZ")
err3 = run("--db", "nope.sqlite", "--out", "o/bad3")
check("conflicting scope, an unknown book and a missing database stop with a clear error and write nothing",
      "only one of" in err1 and "unknown book(s): ZZZ" in err2 and "missing or empty" in err3
      and not any(os.path.exists(p) for p in ("o/bad1", "o/bad2", "o/bad3", "nope.sqlite")))

# ---- words, lexicon, morphology ----
check("norm_strong: zero padding dropped, sense letter kept (either case), junk gives None",
      [ej.norm_strong(s) for s in ("H0430G", "G0746", "H0122a", "H9003", "xyz", None)] == ["H430G", "G746", "H122a", "H9003", None, None])
check("split_morph: the language letter goes back on later parts; Greek and empty codes",
      ej.split_morph("HR/Ncfsa") == ["HR", "HNcfsa"] and ej.split_morph("HTd/Ncfsa/Sp3ms") == ["HTd", "HNcfsa", "HSp3ms"]
      and ej.split_morph("HR/HNcfsa") == ["HR", "HNcfsa"] and ej.split_morph("N-NSF") == ["N-NSF"] and ej.split_morph("") == [] and ej.split_morph(None) == [])
check("clean_meaning: only <b>, <i>, <br> without attributes; scripts, links and refs lose their tags; text is escaped; tags are balanced",
      ej.clean_meaning(DANGER) == "<b>Yah</b>alert(1) &lt;b&gt;Mat.8:8<br>x<i>open</i>" and ej.clean_meaning("a</i>b") == "ab"
      and ej.clean_meaning("<b><i>x</b>") == "<b><i>x</i></b>" and ej.clean_meaning("1 < 2 &amp; <a href=javascript:x>y</a>") == "1 &lt; 2 &amp; y"
      and ej.clean_meaning(None) == "")
w1 = load("o/v1/words/GEN/1.json")
check("words: fields, one row per word [surface, translit, strongs, morph, gloss] with unpadded Strong's and split morphology",
      w1["fields"] == ["surface", "translit", "strongs", "morph", "gloss"] and list(w1["verses"]) == ["1", "2", "3", "4"]
      and w1["verses"]["1"] == [["s1111", "t", ["H5002"], ["HN"], "ucapan"], ["s1112", "t", ["H3068G"], ["HN"], "TUHAN"], ["s1113", "t", ["H113"], ["HN"], "tuan"]])
w3 = load("o/v1/words/GEN/3.json")
check("words: a title (verse 0) has its words; a word with no gloss keeps an empty gloss; a verse with no words has no entry",
      w3["verses"]["0"] == [["mizmor", "miz", ["H4210"], ["HNcmsa"], ""]] and "2" not in load("o/v1/words/EXO/1.json")["verses"])
lex = load("o/v1/lex/H30.json")
check("lexicon: entries by base number in shards of 100, with sense letter, original word, translit, English and Indonesian gloss",
      load("o/v1/lex/H50.json")["H5002"] == [{"d": "H5002", "w": "wH5002", "t": "tH5002", "e": "utterance", "i": "ucapan"}]
      and lex["H3068"][0]["d"] == "H3068G" and lex["H3068"][0]["i"] == "TUHAN" and lex["H3068"][0]["e"] == "LORD")
check("lexicon: the definition is cleaned, a leading '/' is dropped from the word, empty fields are left out",
      lex["H3068"][0]["m"] == "<b>Yah</b>alert(1) &lt;b&gt;Mat.8:8<br>x<i>open</i>" and load("o/v1/lex/H1.json")["H113"][0]["w"] == "אדון" and "m" not in load("o/v1/lex/H50.json")["H5002"][0])
check("morph.json: values joined, notes in parentheses dropped, lexicon-style 'H:N' labels left out",
      load("o/v1/morph.json") == {"HN": "Noun", "HNcmsa": "Noun, Common"})
check("manifest: word glosses by source add up to the word count",
      m["counts"]["words"] == 26 and sum(m["word_glosses"].values()) == 26 and m["word_glosses"] == {"lexicon_translated": 25, "none": 1})
check("statistics: words and gloss sources, morphology coverage, lexicon counts; no word-count warning on a full export",
      "Words: 26 | gloss from: lexicon_translated 25 (96.2%), none 1 (3.8%)" in full_err
      and "Morphology: 3 codes used by words, 1 without a description (1 words" in full_err
      and "Lexicon: 5 entries in 5 files (5 with Indonesian gloss, 1 with definition)" in full_err and "words written, the database has" not in full_err)

# ---- occurrences and search ----
check("plain_text: tags, paragraph mark and poetry bars removed, spaces collapsed",
      ej.plain_text("¶ Berbahagialah orang itu{H3068} | yang tidak berjalan{H5002} |  dalam  nasihat") == "Berbahagialah orang itu yang tidak berjalan dalam nasihat")
check("occ_key: base number without padding or sense letter; particles H9000+ and junk give None",
      [ej.occ_key(s) for s in ("H7225G", "G0746", "H9003", "H0122a", "xyz", None)] == ["H7225", "G746", None, "H122", None, None])
check("occurrences: one entry per verse, canonical order, a title (verse 0) counts, shards by hundreds",
      load("o/v1/occ/H50.json")["H5002"] == ["GEN.1.1", "GEN.1.2", "GEN.1.3", "GEN.1.4", "GEN.2.1", "GEN.2.2", "EXO.1.1"]
      and load("o/v1/occ/H42.json")["H4210"] == ["GEN.3.0"] and load("o/v1/occ/G9.json")["G907"] == ["MAT.3.1"]
      and load("o/v1/occ/H30.json")["H3068"][6:] == ["GEN.3.1", "EXO.1.1"] and len(load("o/v1/occ/H30.json")["H3068"]) == 8)
check("search text: only translated verses, as plain text, canonical order, split by testament; fallback verses are left out",
      load("o/v1/search/ot.json") == [["GEN", 1, 1, "Pada mula Allah menciptakan"], ["GEN", 1, 2, "Bumi belum berbentuk"],
                                      ["GEN", 1, 3, "Berbahagialah orang itu yang tidak berjalan dalam nasihat"],
                                      ["GEN", 3, 0, "Untuk pemimpin pujian"], ["GEN", 3, 1, "Mengapa bangsa-bangsa ribut"]]
      and load("o/v1/search/nt.json") == [["MAT", 3, 1, "Pada mulanya adalah Firman"]])
lem = load("o/v1/search/lemma.json")
check("lemma index: [word, translit, glosses, verse count] for numbers in the text that have a lexicon entry; none for H4210 (no entry)",
      lem["H5002"] == ["wH5002", "tH5002", "ucapan", 7] and lem["H3068"] == ["wH3068", "tH3068", "TUHAN", 8]
      and lem["G3056"] == ["wG3056", "tG3056", "firman", 1] and "H4210" not in lem and len(lem) == 5 and lem["H113"][0] == "אדון")
check("statistics: occurrences and search counts are printed",
      "Occurrences: 6 Strong's numbers, 25 verse references in 6 files | 1 numbers occur but have no lexicon entry" in full_err
      and "Search: 6 translated verses (OT 5, NT 1) | lemma index 5 entries" in full_err)

# ---- Hebrew words in Greek definitions get their Strong's numbers (field "h") ----
import shutil
shutil.copy("db.sqlite", "hb.sqlite")
t = sqlite3.connect("hb.sqlite")
meaning = ("<b>[in LXX chiefly for \u05d3\u05bc\u05b8\u05d1\u05b8\u05e8, \u05d3\u05d1\u05e8, \ufb2a\u05bc\u05d5\u05d1, "
           "\u05d0\u05d1\u05d2\u05d3, \u05d3\u05bc\u05b8\u05d1\u05b8\u05e8 (H1697)]</b>")
t.execute("update lexicon_entry set meaning = ? where estrong = 'G3056'", (meaning,))
t.executemany("insert into lexicon_entry (lexicon_id, dstrong, estrong, gloss, language, word_form, translit, meaning) values (?,?,?,?,?,?,?,?)", [
    (20, "H1696", "H1696", "speak", "hebrew", "\u05d3\u05bc\u05b8\u05d1\u05b7\u05e8", "dabar", None),
    (21, "H1697", "H1697", "word", "hebrew", "\u05d3\u05bc\u05b8\u05d1\u05b8\u05e8", "dabar", None),
    (22, "H7725", "H7725", "return", "hebrew", "\u05e9\u05c1\u05d5\u05bc\u05d1", "shuv", "\u05e9\u05c1\u05d5\u05bc\u05d1"),
    (23, "H9003", "H9003", "in", "hebrew", "\u05d1", "be", None)])
t.commit()
t.close()
err = run("--db", "hb.sqlite", "--out", "o/hb")
g = load("o/hb/lex/G30.json")["G3056"][0]
check("hebrew: a Greek definition gets 'h': each Hebrew word once, in order, pointed form -> one number, bare consonants -> all candidates",
      g["h"] == [["\u05d3\u05bc\u05b8\u05d1\u05b8\u05e8", ["H1697"]], ["\u05d3\u05d1\u05e8", ["H1696", "H1697"]], ["\ufb2a\u05bc\u05d5\u05d1", ["H7725"]]])
check("hebrew: the definition text is unchanged and a word that fits no entry is simply left out of 'h'",
      "\u05d0\u05d1\u05d2\u05d3" in g["m"] and all(w != "\u05d0\u05d1\u05d2\u05d3" for w, _ in g["h"]))
check("hebrew: Hebrew entries and Greek entries without Hebrew have no 'h'",
      "h" not in load("o/hb/lex/H77.json")["H7725"][0] and "h" not in load("o/hb/lex/G9.json")["G907"][0])
check("hebrew: statistics print found / unique / ambiguous / unmatched with the unmatched word",
      "Hebrew words in Greek definitions: 4 found: 2 numbered uniquely, 1 ambiguous (several numbers), 1 not in the lexicon; "
      "most common unmatched: \u05d0\u05d1\u05d2\u05d3 x1" in err)
check("hebrew: a database without Hebrew words prints no such line", "Hebrew words in Greek" not in full_err)

print(f"\n{sum(results)}/{len(results)} checks passed")
sys.exit(0 if all(results) else 1)

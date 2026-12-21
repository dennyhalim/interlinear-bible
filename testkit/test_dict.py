#!/usr/bin/env python3
"""
Tests for export_mysword_dict.py on a toy database (no network).

Usage, from the package root:   python testkit/test_dict.py
"""
import contextlib
import io
import os
import sqlite3
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "scripts")]
import export_mysword_dict as dct  # noqa: E402

results = []


def check(name, cond):
    results.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + name)


def run(*argv):
    old, err = sys.argv, io.StringIO()
    sys.argv = ["x", *map(str, argv)]
    try:
        with contextlib.redirect_stderr(err):
            dct.main()
    except SystemExit as e:
        err.write(str(e))
    finally:
        sys.argv = old
    return err.getvalue()


os.chdir(tempfile.mkdtemp())
c = sqlite3.connect("db.sqlite")
c.executescript("""
create table lexicon_entry(lexicon_id integer primary key, language text, estrong text, dstrong text, word_form text,
                           translit text, gloss text, meaning text, morph_brief text);
create table lexicon_gloss_translation(lexicon_id integer, language text, gloss text);
create table word(word_id integer primary key, verse_id integer, position integer, strongs text);
create table book(book_id integer primary key, code text, name text, ordinal integer);
create table verse(verse_id integer primary key, book_id integer, chapter integer, verse integer);
create table ai_gloss(word_id integer unique, gloss text);
insert into lexicon_entry values
 (1,'hebrew','H0430','H0430G','אלהים','elohim','God','<p>deity <a href="#sH0430">x</a><script>alert(1)</script></p>',NULL),
 (2,'hebrew','H0430','H0430H','אלהים','elohim','gods','<b onclick="x()">gods</b>',NULL),
 (3,'hebrew','H0122a','H0122a','אדום','edom','red & dark',NULL,NULL),
 (4,'hebrew','H9003','H9003','ב','be','in',NULL,NULL),
 (5,'greek','G0746','G0746','ἀρχή','arche','beginning',NULL,'G:N-F'),
 (6,'greek','G0001','G0001','Α','alpha','alpha','','G:N-LI'),
 (7,'hebrew','H3588','H3588','כי','ki','that',NULL,'H:Conj'),
 (8,'greek','G2532','G2532','καὶ','kai','and',NULL,'G:CONJ'),
 (9,'greek','G3754','G3754','ὅτι','hoti','that',NULL,'G:CONJ'),
 (10,'greek','G3754','G3754B','ὅτι','hoti','that (adv)',NULL,'G:ADV');
insert into lexicon_gloss_translation values (1,'id','Allah'),(2,'id','allah-allah'),(5,'id','permulaan');
insert into book values (1,'GEN','Genesis',1),(3,'MAT','Matthew',40);
-- 10 GEN 1:1, 11 GEN 1:2, 12 MAT 3:1, 13 GEN 2:1, 14 GEN 3:0 (title), 15 GEN 3:1
insert into verse values (10,1,1,1),(11,1,1,2),(12,3,3,1),(13,1,2,1),(14,1,3,0),(15,1,3,1);
insert into word values (1,10,1,'H0430G'),(2,10,2,'H0430H'),(3,11,1,'H0430G'),(4,12,1,'G0746'),(5,12,2,'G0746'),
                        (6,13,1,'H9003'),(7,14,1,'H0430G'),(8,15,1,'H0430G'),
                        (9,10,3,'H3588'),(10,12,3,'G2532'),(11,12,4,'G3754');
insert into ai_gloss values (1,'Allah'),(2,'allah-allah'),(3,'Allah'),(4,'permulaan'),(5,'permulaan'),(7,'Allah'),(8,'-'),(9,'bahwa'),(10,'dan'),(11,'bahwa');
""")
c.commit()
c.close()
err = run("--db", "db.sqlite", "--out", "o/d.dct.mybible")
d = sqlite3.connect("o/d.dct.mybible")
rows = {w: (o, data) for o, w, data in d.execute("select relativeorder, word, data from dictionary")}
det = d.execute("select title, abbreviation, strong, version from details").fetchone()
cols = [r[1] for r in d.execute("pragma table_info(dictionary)")]
check("layout: details row with strong=1; dictionary(relativeorder, word, data)", det[2] == 1 and cols == ["relativeorder", "word", "data"])
check("entries: base numbers unpadded, variants merged, H9000+ skipped",
      set(rows) == {"H430", "H122", "H3588", "G1", "G746", "G2532", "G3754"} and "H9003" not in rows)
check("order: Hebrew first, then Greek, each by number; relativeorder 1..n",
      [w for w, _ in sorted(rows.items(), key=lambda kv: kv[1][0])] == ["H122", "H430", "H3588", "G1", "G746", "G2532", "G3754"])
check("merged entry lists both senses with Indonesian glosses", all(s in rows["H430"][1] for s in ("H0430G", "H0430H", "Allah", "allah-allah")))
check("usage counts: 5 words in 3 verses for H430; unused entries say 0",
      "<strong>5</strong> kata di <strong>3</strong> ayat" in rows["H430"][1] and "<strong>0</strong> kata" in rows["H122"][1])
check("html: script and onclick removed, link kept, text escaped",
      "<script" not in rows["H430"][1] and "onclick" not in rows["H430"][1] and "href=\"#sH0430\"" in rows["H430"][1] and "red &amp; dark" in rows["H122"][1])
check("lookup is case-insensitive (collate nocase)", d.execute("select count(*) from dictionary where word = 'g746'").fetchone()[0] == 1)
check("statistics printed", "7 entries (3 Hebrew, 4 Greek)" in err and "1 H9000+" in err and "words counted: 10" in err)
h430, g746 = rows["H430"][1], rows["G746"][1]
check("M2 layout: transliteration heading, then one bullet per rendering, most frequent first, '-' ignored",
      h430.startswith("<h3>elohim</h3>") and "<p><b>Diterjemahkan sebagai</b></p><ul><li><b>Allah</b> (3) <a href='b1.1.1'>" in h430
      and h430.index("<li><b>Allah</b> (3)") < h430.index("<li><b>allah-allah</b> (1) <a href='b1.1.1'>Genesis 1:1</a></li>")
      and "<li><b>permulaan</b> (2) <a href='b40.3.1'>Matthew 3:1</a></li>" in g746 and "<b>-</b>" not in h430)
check("M2 a number never glossed has no rendering table and no verse list", "Diterjemahkan" not in rows["H122"][1] and "href='b" not in rows["H122"][1])
check("M2 verse links: canonical order, book number from ordinal, a title (3:0) folded into 3:1 once",
      h430.index("href='b1.1.1'") < h430.index("href='b1.1.2'") < h430.index("href='b1.3.1'")
      and h430.count("href='b1.3.1'") == 1 and "b1.3.0" not in h430 and "href='b40.3.1'>Matthew 3:1</a>" in g746)
ki, kai, hoti = rows["H3588"][1], rows["G2532"][1], rows["G3754"][1]
check("conjunctions (all senses CONJ/Conj) keep counts and renderings but get no verse links",
      "<li><b>bahwa</b> (1)</li>" in ki and "<li><b>dan</b> (1)</li>" in kai and "href='b" not in ki + kai and "ayat lagi" not in ki + kai)
check("a number with a non-conjunction sense (G3754) keeps its links", "href='b40.3.1'" in hoti)
check("stats report the numbers without links", "2 numbers without links (2 by --no-refs-morph 'conj', 0 listed in --no-refs-strongs)" in err)
run("--db", "db.sqlite", "--out", "o/nc.dct.mybible", "--no-refs-morph", "")
nc = sqlite3.connect("o/nc.dct.mybible").execute("select data from dictionary where word = 'G2532'").fetchone()[0]
check("--no-refs-morph '' turns the rule off (conjunction links return)", "<li><b>dan</b> (1) <a href='b40.3.1'>" in nc)
err = run("--db", "db.sqlite", "--out", "o/ls.dct.mybible", "--no-refs-strongs", "g746, H0430 ,H99999")
ls = {w: d for w, d in sqlite3.connect("o/ls.dct.mybible").execute("select word, data from dictionary")}
check("--no-refs-strongs: listed numbers lose their links but keep counts; others (G3754) keep them",
      "href='b" not in ls["H430"] + ls["G746"] and "<li><b>Allah</b> (3)</li>" in ls["H430"] and "<li><b>permulaan</b> (2)</li>" in ls["G746"]
      and "href='b40.3.1'" in ls["G3754"])
check("--no-refs-strongs: stats count the listed numbers; a number not in the dictionary is reported",
      "4 numbers without links (2 by --no-refs-morph 'conj', 2 listed in --no-refs-strongs)" in err and "not in the dictionary: H99999" in err)
Path("skip.txt").write_text("# skip these\nG3754  # hoti\n", encoding="utf-8")
run("--db", "db.sqlite", "--out", "o/fl.dct.mybible", "--no-refs-strongs", "skip.txt")
check("--no-refs-strongs accepts a text file with comments",
      "href='b" not in sqlite3.connect("o/fl.dct.mybible").execute("select data from dictionary where word = 'G3754'").fetchone()[0])
err = run("--db", "db.sqlite", "--out", "o/bad.dct.mybible", "--no-refs-strongs", "H853,xyz")
check("--no-refs-strongs: a bad token stops with a clear error and writes nothing", "'xyz' is not a Strong's number" in err and not os.path.exists("o/bad.dct.mybible"))
check("M2 no 'more' note when every verse is listed", "ayat lagi" not in h430)
d.close()
err = run("--db", "db.sqlite", "--out", "o/c.dct.mybible", "--max-refs", 2, "--max-glosses", 1)
c2 = sqlite3.connect("o/c.dct.mybible").execute("select data from dictionary where word = 'H430'").fetchone()[0]
check("M2 caps: --max-refs 2 keeps two links on the 3-verse rendering with '+1 ayat lagi'; --max-glosses 1 hides the rest; stats report it",
      "(3) <a href='b1.1.1'>Genesis 1:1</a>, <a href='b1.1.2'>Genesis 1:2</a> … (+1 ayat lagi)</li>" in c2
      and "<b>allah-allah</b>" not in c2 and "… dan 1 terjemahan lain." in c2 and "verse links written: 4" in err)
run("--db", "db.sqlite", "--out", "o/n.dct.mybible", "--max-refs", 0)
check("M2 --max-refs 0 writes no verse list",
      "Ayat:" not in sqlite3.connect("o/n.dct.mybible").execute("select data from dictionary where word = 'H430'").fetchone()[0])
run("--db", "db.sqlite", "--out", "o/g0.dct.mybible", "--max-glosses", 0)
g0 = sqlite3.connect("o/g0.dct.mybible").execute("select data from dictionary where word = 'H430'").fetchone()[0]
check("--max-glosses 0 omits the rendering table (no dangling 'Diterjemahkan sebagai: ...'); verse links stay",
      "Diterjemahkan" not in g0 and "…" not in g0 and "Ayat:" in g0)
run("--db", "db.sqlite", "--out", "o/both0.dct.mybible", "--max-glosses", 0, "--max-refs", 0)
b0 = sqlite3.connect("o/both0.dct.mybible").execute("select data from dictionary where word = 'H430'").fetchone()[0]
check("both options 0: the entry ends with the usage line", b0.endswith("ayat.</p>"))
t = sqlite3.connect("db.sqlite"); t.execute("drop table ai_gloss"); t.commit(); t.close()
err = run("--db", "db.sqlite", "--out", "o/m.dct.mybible")
m = sqlite3.connect("o/m.dct.mybible").execute("select data from dictionary where word = 'H430'").fetchone()[0]
check("M2 a database without ai_gloss still exports (no rendering table) and says so",
      "Diterjemahkan" not in m and "Ayat:" in m and "ai_gloss missing" in err)
check("a missing database stops with a clear error and creates nothing",
      "missing or empty" in run("--db", "nope.sqlite", "--out", "o/x.mybible") and not os.path.exists("o/x.mybible"))

# ---- Hebrew words inside Greek definitions get their Strong's numbers ----
import shutil
shutil.copy("db.sqlite", "hb.sqlite")
t = sqlite3.connect("hb.sqlite")
meaning = ("<p>[in LXX chiefly for \u05d3\u05bc\u05b8\u05d1\u05b8\u05e8, \u05d3\u05d1\u05e8, \ufb2a\u05bc\u05d5\u05d1, "
           "\u05d0\u05d1\u05d2\u05d3, \u05d3\u05bc\u05b8\u05d1\u05b8\u05e8 (<a class='dict' href='#sH1697'>H1697</a>)]</p>")
t.executemany("insert into lexicon_entry (lexicon_id, language, estrong, dstrong, word_form, translit, gloss, meaning, morph_brief) values (?,?,?,?,?,?,?,?,?)", [
    (20, "hebrew", "H1696", "H1696", "\u05d3\u05bc\u05b8\u05d1\u05b7\u05e8", "dabar", "speak", None, None),
    (21, "hebrew", "H1697", "H1697", "\u05d3\u05bc\u05b8\u05d1\u05b8\u05e8", "dabar", "word", None, None),
    (22, "hebrew", "H7725", "H7725", "\u05e9\u05c1\u05d5\u05bc\u05d1", "shuv", "return", "<p>\u05e9\u05c1\u05d5\u05bc\u05d1</p>", None),
    (23, "greek", "G3056", "G3056", "\u03bb\u03cc\u03b3\u03bf\u03c2", "logos", "word", meaning, None)])
t.commit()
t.close()
err = run("--db", "hb.sqlite", "--out", "o/hb.dct.mybible")
h = sqlite3.connect("o/hb.dct.mybible")
g = h.execute("select data from dictionary where word = 'G3056'").fetchone()[0]
h7 = h.execute("select data from dictionary where word = 'H7725'").fetchone()[0]
L = lambda n: f"<a class='dict' href='#sH{n}'>H{n}</a>"
check("hebrew: a pointed form that matches exactly gets its single number (dabar noun -> H1697, not the verb)",
      f"\u05d3\u05bc\u05b8\u05d1\u05b8\u05e8 ({L(1697)}), " in g)
check("hebrew: unpointed consonants that fit several entries list them all", f"\u05d3\u05d1\u05e8 ({L(1696)}, {L(1697)})" in g)
check("hebrew: a presentation-form shin (U+FB2A) still matches the lexicon's letter + dot", f"\ufb2a\u05bc\u05d5\u05d1 ({L(7725)})" in g)
check("hebrew: a word that fits no entry is left alone; a number already present is not repeated",
      "\u05d0\u05d1\u05d2\u05d3," in g and "\u05d0\u05d1\u05d2\u05d3 (" not in g
      and "\u05d3\u05bc\u05b8\u05d1\u05b8\u05e8 (<a class='dict' href='#sH1697'>H1697</a>)]</p>" in g and "((" not in g)
check("hebrew: Hebrew entries' own definitions are not touched", "(<a class='dict'" not in h7 and "\u05e9\u05c1\u05d5\u05bc\u05d1</p>" in h7)
check("hebrew: statistics print found / unique / ambiguous / unmatched with the unmatched word",
      "Hebrew words in Greek definitions: 4 found: 2 numbered uniquely, 1 ambiguous (several numbers), 1 not in the lexicon; most common unmatched: \u05d0\u05d1\u05d2\u05d3 x1" in err)
run("--db", "hb.sqlite", "--out", "o/hb2.dct.mybible", "--no-hebrew-strongs")
g2 = sqlite3.connect("o/hb2.dct.mybible").execute("select data from dictionary where word = 'G3056'").fetchone()[0]
check("--no-hebrew-strongs leaves the definition as it was", "H1696" not in g2 and "H7725" not in g2)

print(f"\n{sum(results)}/{len(results)} checks passed")
sys.exit(0 if all(results) else 1)

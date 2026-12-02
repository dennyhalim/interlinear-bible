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
                           translit text, gloss text, meaning text);
create table lexicon_gloss_translation(lexicon_id integer, language text, gloss text);
create table word(word_id integer primary key, verse_id integer, position integer, strongs text);
create table book(book_id integer primary key, code text, name text, ordinal integer);
create table verse(verse_id integer primary key, book_id integer, chapter integer, verse integer);
create table ai_gloss(word_id integer unique, gloss text);
insert into lexicon_entry values
 (1,'hebrew','H0430','H0430G','אלהים','elohim','God','<p>deity <a href="#sH0430">x</a><script>alert(1)</script></p>'),
 (2,'hebrew','H0430','H0430H','אלהים','elohim','gods','<b onclick="x()">gods</b>'),
 (3,'hebrew','H0122a','H0122a','אדום','edom','red & dark',NULL),
 (4,'hebrew','H9003','H9003','ב','be','in',NULL),
 (5,'greek','G0746','G0746','ἀρχή','arche','beginning',NULL),
 (6,'greek','G0001','G0001','Α','alpha','alpha','');
insert into lexicon_gloss_translation values (1,'id','Allah'),(2,'id','allah-allah'),(5,'id','permulaan');
insert into book values (1,'GEN','Genesis',1),(3,'MAT','Matthew',40);
-- 10 GEN 1:1, 11 GEN 1:2, 12 MAT 3:1, 13 GEN 2:1, 14 GEN 3:0 (title), 15 GEN 3:1
insert into verse values (10,1,1,1),(11,1,1,2),(12,3,3,1),(13,1,2,1),(14,1,3,0),(15,1,3,1);
insert into word values (1,10,1,'H0430G'),(2,10,2,'H0430H'),(3,11,1,'H0430G'),(4,12,1,'G0746'),(5,12,2,'G0746'),
                        (6,13,1,'H9003'),(7,14,1,'H0430G'),(8,15,1,'H0430G');
insert into ai_gloss values (1,'Allah'),(2,'allah-allah'),(3,'Allah'),(4,'permulaan'),(5,'permulaan'),(7,'Allah'),(8,'-');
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
      set(rows) == {"H430", "H122", "G746", "G1"} and "H9003" not in rows)
check("order: Hebrew first, then Greek, each by number; relativeorder 1..n",
      [w for w, _ in sorted(rows.items(), key=lambda kv: kv[1][0])] == ["H122", "H430", "G1", "G746"])
check("merged entry lists both senses with Indonesian glosses", all(s in rows["H430"][1] for s in ("H0430G", "H0430H", "Allah", "allah-allah")))
check("usage counts: 5 words in 3 verses for H430; unused entries say 0",
      "<strong>5</strong> kata di <strong>3</strong> ayat" in rows["H430"][1] and "<strong>0</strong> kata" in rows["H122"][1])
check("html: script and onclick removed, link kept, text escaped",
      "<script" not in rows["H430"][1] and "onclick" not in rows["H430"][1] and "href=\"#sH0430\"" in rows["H430"][1] and "red &amp; dark" in rows["H122"][1])
check("lookup is case-insensitive (collate nocase)", d.execute("select count(*) from dictionary where word = 'g746'").fetchone()[0] == 1)
check("statistics printed", "4 entries (2 Hebrew, 2 Greek)" in err and "1 H9000+" in err and "words counted: 7" in err)
h430, g746 = rows["H430"][1], rows["G746"][1]
check("M2 rendered-as: counts, most frequent first, '-' ignored, none for an entry never glossed",
      "Diterjemahkan sebagai: <b>Allah</b> (3), <b>allah-allah</b> (1)" in h430 and "<b>permulaan</b> (2)" in g746
      and "Diterjemahkan" not in rows["H122"][1])
check("M2 verse links: canonical order, book number from ordinal, a title (3:0) folded into 3:1 once",
      h430.index("href='b1.1.1'") < h430.index("href='b1.1.2'") < h430.index("href='b1.3.1'")
      and h430.count("href='b1.3.1'") == 1 and "b1.3.0" not in h430 and "href='b40.3.1'>Matthew 3:1</a>" in g746)
check("M2 no 'more' note when every verse is listed", "ayat lagi" not in h430)
d.close()
err = run("--db", "db.sqlite", "--out", "o/c.dct.mybible", "--max-refs", 2, "--max-glosses", 1)
c2 = sqlite3.connect("o/c.dct.mybible").execute("select data from dictionary where word = 'H430'").fetchone()[0]
check("M2 caps: --max-refs 2 lists two links and '+1 ayat lagi'; --max-glosses 1 adds an ellipsis; stats report it",
      c2.count("href='b") == 2 and "(+1 ayat lagi)" in c2 and "<b>Allah</b> (3) …" in c2 and "verse links written: 3" in err)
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

print(f"\n{sum(results)}/{len(results)} checks passed")
sys.exit(0 if all(results) else 1)

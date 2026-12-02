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
create table word(word_id integer primary key, verse_id integer, strongs text);
insert into lexicon_entry values
 (1,'hebrew','H0430','H0430G','אלהים','elohim','God','<p>deity <a href="#sH0430">x</a><script>alert(1)</script></p>'),
 (2,'hebrew','H0430','H0430H','אלהים','elohim','gods','<b onclick="x()">gods</b>'),
 (3,'hebrew','H0122a','H0122a','אדום','edom','red & dark',NULL),
 (4,'hebrew','H9003','H9003','ב','be','in',NULL),
 (5,'greek','G0746','G0746','ἀρχή','arche','beginning',NULL),
 (6,'greek','G0001','G0001','Α','alpha','alpha','');
insert into lexicon_gloss_translation values (1,'id','Allah'),(2,'id','allah-allah'),(5,'id','permulaan');
insert into word values (1,10,'H0430G'),(2,10,'H0430H'),(3,11,'H0430G'),(4,12,'G0746'),(5,12,'G0746'),(6,13,'H9003');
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
check("usage counts: 3 words in 2 verses for H430; unused entries say 0",
      "<strong>3</strong> kata di <strong>2</strong> ayat" in rows["H430"][1] and "<strong>0</strong> kata" in rows["H122"][1])
check("html: script and onclick removed, link kept, text escaped",
      "<script" not in rows["H430"][1] and "onclick" not in rows["H430"][1] and "href=\"#sH0430\"" in rows["H430"][1] and "red &amp; dark" in rows["H122"][1])
check("lookup is case-insensitive (collate nocase)", d.execute("select count(*) from dictionary where word = 'g746'").fetchone()[0] == 1)
check("statistics printed", "4 entries (2 Hebrew, 2 Greek)" in err and "1 H9000+" in err and "words counted: 5" in err)
d.close()
check("a missing database stops with a clear error and creates nothing",
      "missing or empty" in run("--db", "nope.sqlite", "--out", "o/x.mybible") and not os.path.exists("o/x.mybible"))

print(f"\n{sum(results)}/{len(results)} checks passed")
sys.exit(0 if all(results) else 1)

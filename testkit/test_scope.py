#!/usr/bin/env python3
"""
Tests for book selection (--book / --group / --testament): bible_export_common.select_books and export_mysword.py.
Toy database, no network.

Usage, from the package root:   python testkit/test_scope.py
"""
import contextlib
import io
import os
import sqlite3
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "testkit")]
import mkdb                       # noqa: E402
import bible_export_common as bec  # noqa: E402
import export_mysword as mysword   # noqa: E402

results = []


def check(name, cond):
    results.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + name)


def run(*argv):
    old, err = sys.argv, io.StringIO()
    sys.argv = ["x", *map(str, argv)]
    try:
        with contextlib.redirect_stderr(err):
            mysword.main()
    except SystemExit as e:
        err.write(str(e))
    finally:
        sys.argv = old
    return err.getvalue()


def codes(*args):
    return [b[1] for b in bec.select_books(BOOKS, *args)]


def fails(*args):
    try:
        bec.select_books(BOOKS, *args)
    except SystemExit as e:
        return str(e)
    return ""


def module(path):
    c = sqlite3.connect(path)
    books = sorted({r[0] for r in c.execute("select Book from Bible")})
    d = c.execute("select OT, NT from Details").fetchone()
    c.close()
    return books, d


os.chdir(tempfile.mkdtemp())
mkdb.build("db.sqlite")
conn = bec.connect("db.sqlite")
BOOKS = bec.get_books(conn)          # toy database: GEN, EXO (OT), MAT (NT)

check("select_books: no option returns every book; --testament picks OT or NT",
      codes() == ["GEN", "EXO", "MAT"] and codes(None, None, "NT") == ["MAT"] and codes(None, None, "ot") == ["GEN", "EXO"])
check("select_books: --group, a comma list of groups, and a comma list of books (canonical order kept)",
      codes(None, "torah") == ["GEN", "EXO"] and codes(None, "gospels_acts") == ["MAT"]
      and codes(None, "gospels_acts, Torah") == ["GEN", "EXO", "MAT"] and codes("mat, gen") == ["GEN", "MAT"])
check("select_books: two options at once, unknown group/book, bad testament, or an empty result stop with a clear message",
      "only one of" in fails("GEN", "torah") and "unknown --group nope" in fails(None, "nope") and "unknown book(s): XYZ" in fails("XYZ")
      and "'OT' or 'NT'" in fails(None, None, "both") and "no matching books" in fails(None, "wisdom"))

common = ["--db", "db.sqlite", "--language", "id", "--layout", "plain", "--description", "T", "--abbreviation", "VAT"]
err = run(*common, "--out", "o/nt.mybible", "--testament", "NT")
check("mysword --testament NT: only Matthew (book 40), Details OT=0 NT=1, scope and counts printed",
      module("o/nt.mybible") == ([40], (0, 1)) and "Scope: testament NT (1 books; OT=0 NT=1)" in err and "MAT:" in err and "GEN:" not in err)
err = run(*common, "--out", "o/tor.mybible", "--group", "torah")
check("mysword --group torah: Genesis and Exodus only, Details OT=1 NT=0",
      module("o/tor.mybible") == ([1, 2], (1, 0)) and "Scope: group torah (2 books" in err)
run(*common, "--out", "o/two.mybible", "--group", "torah,gospels_acts")
check("mysword --group with two groups: both testaments, flags 1/1", module("o/two.mybible") == ([1, 2, 40], (1, 1)))
run(*common, "--out", "o/bk.mybible", "--book", "GEN,MAT")
check("mysword --book accepts a comma list", module("o/bk.mybible") == ([1, 40], (1, 1)))
err = run(*common, "--out", "o/all.mybible")
check("mysword with no scope option writes the whole Bible", module("o/all.mybible") == ([1, 2, 40], (1, 1)) and "whole Bible (3 books" in err)
err = run(*common, "--out", "o/bad1.mybible", "--group", "torah", "--testament", "NT")
err2 = run(*common, "--out", "o/bad2.mybible", "--group", "nope")
check("mysword: conflicting or unknown scope stops with a clear error and creates no file",
      "only one of" in err and "unknown --group nope" in err2 and not os.path.exists("o/bad1.mybible") and not os.path.exists("o/bad2.mybible"))

print(f"\n{sum(results)}/{len(results)} checks passed")
sys.exit(0 if all(results) else 1)

#!/usr/bin/env python3
"""
Match Hebrew words found in text (for example the Greek definitions "[in LXX chiefly for שׁוב]") to Strong's numbers,
using the Hebrew lexicon's own word forms. Shared by export_mysword_dict.py (links inside the HTML) and
export_json.py (a data field next to the text).

A word is matched by its pointed form first (vowels kept, cantillation dropped, NFC so presentation forms such as
U+FB2A become letter + dot), then by its consonants alone with final letters folded. A spelling that fits several
numbers returns all of them, sorted; one that fits none returns an empty list.

Usage (as a library):
  index = hebrew_index([(7725, "שׁוּב"), ...])        # (base number, word_form) of the Hebrew lexicon rows
  hebrew_numbers(index, "שׁוב")                      # -> [7725]
  hebrew_linker(index, stats, missing)(html)          # follows each Hebrew word in html with (H7725) links
"""
import re
import unicodedata
from collections import defaultdict

HEB_WORD = re.compile(r"[\u05D0-\u05EA\uFB1D-\uFB4F][\u0591-\u05BD\u05BF\u05C1\u05C2\u05C4\u05C5\u05C7\u05D0-\u05EA\uFB1D-\uFB4F]*")
CANTILLATION = re.compile(r"[\u0591-\u05AF]")
MARKS = re.compile(r"[\u0591-\u05BD\u05BF\u05C1\u05C2\u05C4\u05C5\u05C7]")
FINALS = str.maketrans("\u05da\u05dd\u05df\u05e3\u05e5", "\u05db\u05de\u05e0\u05e4\u05e6")
ALREADY = re.compile(r"\s*\(?(?:<a[^>]*>)?H\d")


def pointed(word):
    """Hebrew word with vowel points but no cantillation, in NFC (presentation forms such as U+FB2A become letter + dot)."""
    return CANTILLATION.sub("", unicodedata.normalize("NFC", word))


def consonants(word):
    """Hebrew word reduced to its letters, final forms folded into the normal ones."""
    return MARKS.sub("", unicodedata.normalize("NFC", word)).translate(FINALS)


def hebrew_index(forms):
    """forms: [(number, word_form)] of the Hebrew lexicon -> (by pointed form, by consonants), each {form: {numbers}}."""
    exact, cons = defaultdict(set), defaultdict(set)
    for n, form in forms:
        m = HEB_WORD.search(form or "")
        if m:
            exact[pointed(m[0])].add(n)
            cons[consonants(m[0])].add(n)
    return exact, cons


def hebrew_numbers(index, word):
    """Sorted Strong's numbers (ints) for one Hebrew word: exact pointed match first, else consonants; [] when none."""
    exact, cons = index
    return sorted(exact.get(pointed(word)) or cons.get(consonants(word)) or ())


def hebrew_linker(index, stats, missing, show=3):
    """Function that follows every Hebrew word in an HTML string with its Strong's number(s) as links. stats counts
    words / unique / ambiguous, missing counts words that fit no entry."""
    def one(m):
        word = m.group(0)
        if ALREADY.match(m.string[m.end():m.end() + 40]):
            return word                                        # a number already follows
        stats["words"] += 1
        nums = hebrew_numbers(index, word)
        if not nums:
            missing[word] += 1
            return word
        stats["unique" if len(nums) == 1 else "ambiguous"] += 1
        shown = ", ".join(f"<a class='dict' href='#sH{n}'>H{n}</a>" for n in nums[:show]) + (", …" if len(nums) > show else "")
        return f"{word} ({shown})"
    return lambda text: HEB_WORD.sub(one, text)

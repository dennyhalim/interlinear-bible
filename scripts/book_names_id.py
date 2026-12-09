#!/usr/bin/env python3
"""
Indonesian book names and abbreviations keyed by this project's canonical 3-letter codes, following the Alkitab
Terjemahan Baru (LAI) usage: BOOKS_ID["JHN"] == ("Yohanes", "Yoh"). Used for EPUB headings and cross-reference
link labels. Names are written in full for headings; abbreviations have no space or dot ("1Kor 13:4").
Check the list against your preferred edition before publishing; edit here only.

GROUPS are the same thematic groups (same keys and books) as generate_ai_glosses.py --group, with Indonesian labels,
used by export_epub.py --group / --by-group.
"""
BOOKS_ID = {
    "GEN": ("Kejadian", "Kej"), "EXO": ("Keluaran", "Kel"), "LEV": ("Imamat", "Im"), "NUM": ("Bilangan", "Bil"),
    "DEU": ("Ulangan", "Ul"), "JOS": ("Yosua", "Yos"), "JDG": ("Hakim-hakim", "Hak"), "RUT": ("Rut", "Rut"),
    "1SA": ("1 Samuel", "1Sam"), "2SA": ("2 Samuel", "2Sam"), "1KI": ("1 Raja-raja", "1Raj"),
    "2KI": ("2 Raja-raja", "2Raj"), "1CH": ("1 Tawarikh", "1Taw"), "2CH": ("2 Tawarikh", "2Taw"),
    "EZR": ("Ezra", "Ezr"), "NEH": ("Nehemia", "Neh"), "EST": ("Ester", "Est"), "JOB": ("Ayub", "Ayb"),
    "PSA": ("Mazmur", "Mzm"), "PRO": ("Amsal", "Ams"), "ECC": ("Pengkhotbah", "Pkh"), "SNG": ("Kidung Agung", "Kid"),
    "ISA": ("Yesaya", "Yes"), "JER": ("Yeremia", "Yer"), "LAM": ("Ratapan", "Rat"), "EZK": ("Yehezkiel", "Yeh"),
    "DAN": ("Daniel", "Dan"), "HOS": ("Hosea", "Hos"), "JOL": ("Yoel", "Yl"), "AMO": ("Amos", "Am"),
    "OBA": ("Obaja", "Ob"), "JON": ("Yunus", "Yun"), "MIC": ("Mikha", "Mi"), "NAM": ("Nahum", "Nah"),
    "HAB": ("Habakuk", "Hab"), "ZEP": ("Zefanya", "Zef"), "HAG": ("Hagai", "Hag"), "ZEC": ("Zakharia", "Za"),
    "MAL": ("Maleakhi", "Mal"),
    "MAT": ("Matius", "Mat"), "MRK": ("Markus", "Mrk"), "LUK": ("Lukas", "Luk"), "JHN": ("Yohanes", "Yoh"),
    "ACT": ("Kisah Para Rasul", "Kis"), "ROM": ("Roma", "Rm"), "1CO": ("1 Korintus", "1Kor"),
    "2CO": ("2 Korintus", "2Kor"), "GAL": ("Galatia", "Gal"), "EPH": ("Efesus", "Ef"), "PHP": ("Filipi", "Flp"),
    "COL": ("Kolose", "Kol"), "1TH": ("1 Tesalonika", "1Tes"), "2TH": ("2 Tesalonika", "2Tes"),
    "1TI": ("1 Timotius", "1Tim"), "2TI": ("2 Timotius", "2Tim"), "TIT": ("Titus", "Tit"),
    "PHM": ("Filemon", "Flm"), "HEB": ("Ibrani", "Ibr"), "JAS": ("Yakobus", "Yak"), "1PE": ("1 Petrus", "1Ptr"),
    "2PE": ("2 Petrus", "2Ptr"), "1JN": ("1 Yohanes", "1Yoh"), "2JN": ("2 Yohanes", "2Yoh"),
    "3JN": ("3 Yohanes", "3Yoh"), "JUD": ("Yudas", "Yud"), "REV": ("Wahyu", "Why"),
}


def name_id(code, fallback=None):
    """Full Indonesian name for a canonical code, or the fallback (e.g. the database's English name)."""
    return BOOKS_ID[code][0] if code in BOOKS_ID else (fallback or code)


def abbr_id(code):
    """Abbreviation for a canonical code, or the code itself when unknown."""
    return BOOKS_ID[code][1] if code in BOOKS_ID else code


GROUPS = {
    "torah": ("Taurat", ["GEN", "EXO", "LEV", "NUM", "DEU"]),
    "historical": ("Kitab-kitab Sejarah", ["JOS", "JDG", "RUT", "1SA", "2SA", "1KI", "2KI", "1CH", "2CH", "EZR", "NEH", "EST"]),
    "wisdom": ("Kitab Hikmat dan Puisi", ["JOB", "PSA", "PRO", "ECC", "SNG"]),
    "major_prophets": ("Nabi-nabi Besar", ["ISA", "JER", "LAM", "EZK", "DAN"]),
    "minor_prophets": ("Nabi-nabi Kecil", ["HOS", "JOL", "AMO", "OBA", "JON", "MIC", "NAM", "HAB", "ZEP", "HAG", "ZEC", "MAL"]),
    "gospels_acts": ("Injil dan Kisah Para Rasul", ["MAT", "MRK", "LUK", "JHN", "ACT"]),
    "pauline_epistles": ("Surat-surat Paulus", ["ROM", "1CO", "2CO", "GAL", "EPH", "PHP", "COL", "1TH", "2TH", "1TI", "2TI", "TIT", "PHM"]),
    "general_epistles_revelation": ("Surat-surat Am dan Wahyu", ["HEB", "JAS", "1PE", "2PE", "1JN", "2JN", "3JN", "JUD", "REV"]),
}


def parse_groups(spec):
    """'torah, wisdom' -> ['torah', 'wisdom'] in the given order; exits on an unknown name."""
    keys = [k.strip().lower() for k in spec.split(",") if k.strip()]
    bad = [k for k in keys if k not in GROUPS]
    if bad:
        raise SystemExit(f"ERROR: unknown group(s): {', '.join(bad)}. Valid: {', '.join(GROUPS)}")
    return keys

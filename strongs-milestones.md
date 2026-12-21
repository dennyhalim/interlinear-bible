# Milestones: Indonesian Strong's dictionary (MySword .dct.mybible)

| # | Deliverable | Status | Output / test result | Next |
|---|---|---|---|---|
| M1 | `scripts/export_mysword_dict.py` + `testkit/test_dict.py`: one entry per base Strong's number, Indonesian + English gloss, English definition, usage counts | Code done, toy-DB tests 9/9 | Real run not yet done; compare the printed entry count with strong_lite's 14,700 | Run on `output/interlinear.sqlite`, open the module in MySword |
| M2 | `export_mysword_dict.py` + `test_dict.py` extended: "Diterjemahkan sebagai" table from `ai_gloss` (`--max-glosses`, default 8) and per-rendering verse links `<a href='b<book>.<ch>.<v>'>` in canonical order, transliteration heading (`--max-refs` default 20 per rendering; `0` = none; `--max-glosses 0` = no table; title verse 0 linked as verse 1; numbers whose senses are all conjunctions get no links, `--no-refs-morph`, default `conj`; your own list with `--no-refs-strongs H853,G3588` or a file; Hebrew words inside Greek definitions, e.g. "in LXX chiefly for ...", get their Strong's numbers, `--no-hebrew-strongs` to turn off) | Code done, toy-DB tests 33/33 | Real run not yet done; Bible-reference link form untested in MySword; the `conj` pattern is unchecked against the real `morph_brief` values; Hebrew-number matching is unchecked against the real definition text (check the printed unmatched list) | Run on the real database; check a few common words (H430, G3056) and tap a verse link in the app |
| M3 | Names entries from TIPNR | Not started | | |
| M4 | Indonesian translation of `meaning` for the most-used entries (Batch API + review CSV) | Not started | | |
| M5 | Morphology dictionary from `morphology_code` (needs the real rmac.dct.mybible layout) | Not started | | |

Verified from the official `strong_lite.dct.mybible`: tables `details` and `dictionary(relativeorder, word PK nocase, data)`, `strong = 1`, 14,700 entries, unpadded keys, Strong's links as `<a class='dict' href='#sG756'>`.
Unverified: whether MySword accepts a module with our details values, and whether the Bible-reference link form `b43.3.16` works inside dictionary entries.

# Milestones: Indonesian Strong's dictionary (MySword .dct.mybible)

| # | Deliverable | Status | Output / test result | Next |
|---|---|---|---|---|
| M1 | `scripts/export_mysword_dict.py` + `testkit/test_dict.py`: one entry per base Strong's number, Indonesian + English gloss, English definition, usage counts | Code done, toy-DB tests 9/9 | Real run not yet done; compare the printed entry count with strong_lite's 14,700 | Run on `output/interlinear.sqlite`, open the module in MySword |
| M2 | "Rendered as" table from `ai_gloss` and a capped verse list (links `b<book>.<ch>.<v>`) | Not started | | After M1 is confirmed in the app |
| M3 | Names entries from TIPNR | Not started | | |
| M4 | Indonesian translation of `meaning` for the most-used entries (Batch API + review CSV) | Not started | | |
| M5 | Morphology dictionary from `morphology_code` (needs the real rmac.dct.mybible layout) | Not started | | |

Verified from the official `strong_lite.dct.mybible`: tables `details` and `dictionary(relativeorder, word PK nocase, data)`, `strong = 1`, 14,700 entries, unpadded keys, Strong's links as `<a class='dict' href='#sG756'>`.
Unverified: whether MySword accepts a module with our details values, and whether the Bible-reference link form `b43.3.16` works inside dictionary entries.

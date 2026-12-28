# ISSUES — EXP-2026-12-022

## 2026-12-27 — The first run's second check called every entity different
**Impact:** none on the reported numbers; that run is not used. All five graphs passed F1 and F2 in it.
**Cause:** the second check compared the copy's own vertex id as if it were a property of the source. The copies were the same.
**Resolution:** two lines of `data/check_against_file.py` corrected, and all ten builds run again. The converter was not touched.

## 2026-12-27 — No seed
**Impact:** none. Nothing is drawn at random and no language model is used.

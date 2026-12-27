# ISSUES — EXP-2026-12-014

## 2026-12-26 — A blind reader ran another reader's script
**Impact:** `data/blind/read-02.json` and `read-03.json` were written a second time.
**Cause:** the readers shared a scratch folder and used the same file name; the script that ran held its author's own answers.
**Resolution:** the counts equal those their author reported (14 and 22 `cannot_tell`) and all ids match. The files were
not compared answer by answer with a copy from before, because none exists.
**Paper implication:** none.

## 2026-12-26 — The link check was added after the wording
**Impact:** one development question dropped by it.
**Cause:** the protocol first asked the blind reader only which entry is meant.
**Resolution:** added before any blind reading, and said so in `PROTOCOL.md`.
**Paper implication:** none.

# ISSUES — EXP-2026-12-029

## 2026-12-30 — One run hung and was repeated
**Impact:** one run of B lasted 1,335 s, ended 17 minutes after the last other run, and lost the model. The run made in its place is counted. The report's 38.3 minutes include the wait.
**Cause:** not known; the run had lost its model call. The limit of 600 s counts active seconds only.
**Resolution:** the one repeat that the rules allow. No run is lost after it.

## 2026-12-30 — This protocol was written after the runs
**Impact:** the rules and the mark were fixed and committed before; see the note at the top of PROTOCOL.md.
**Cause:** the record was opened when the test had ended.
**Resolution:** none needed.

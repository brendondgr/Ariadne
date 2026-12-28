# ISSUES — EXP-2026-12-015

## 2026-12-26 — Two faults of the harness found and fixed before the counted run
**Impact:** none on the counted numbers.
**Cause:** in arm D a caller's reply to a question the model wrote itself was not passed on, so a right answer was
refused; and the simulated caller took an option for "all three" because it also mentions the entry meant.
**Resolution:** fixed in `scripts/era2_step12.py`, with tests in `scripts/tests/test_era2_step12.py`. Neither touches
the product's code.
**Paper implication:** none.

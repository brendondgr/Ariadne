# ISSUES — EXP-2026-12-019

## 2026-12-28 — the scorer did not know that two ways of writing an identifier are the same
**Impact:** as first written it counted 1 invented answer of 8, 28 of 56 replies that name every identifier, and 7 runs with identifiers the caller was never shown.
**Cause:** Ariadne's answers hold CAPEC's store identifiers (`capec:attack-pattern:70`, `capec:taxonomy:ATTACK:1566`, `cwe:20`). The caller writes CAPEC-70, T1566 and CWE-20.
**Resolution:** corrected after the runs, with a test; no run was repeated. Now 0 of 8, 49 of 56 and 0. Every reply behind a changed count was read, and the corrected count is the true one.

## 2026-12-28 — harness faults found in the small try, before the counted runs
**Impact:** none on the results.
**Cause:** the store connector was not swapped for the invented graph, the form was read in the wrong place, and a listed entry stood in for the unlisted one.
**Resolution:** fixed before the commit of the runs.

# ISSUES — EXP-2026-12-026

## 2026-12-29 — The first count of affected entries was made on the raw files
**Impact:** 289 entries of the private graphs are above the bound, not 257. The rule and the limits do not depend on it.
**Cause:** the databases hold nested values as text, which is longer than in the files.
**Resolution:** counted again on the values as the databases hold them; the count gives the right size for all 377 saved looks it can be compared with.

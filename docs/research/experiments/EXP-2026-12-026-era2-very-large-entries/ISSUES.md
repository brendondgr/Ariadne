# ISSUES — EXP-2026-12-026

## 2026-12-29 — The first count of affected entries was made on the raw files
**Impact:** 289 entries of the private graphs are above the bound, not 257. The rule and the limits do not depend on it.
**Cause:** the databases hold nested values as text, which is longer than in the files.
**Resolution:** counted again on the values as the databases hold them; the count gives the right size for all 377 saved looks it can be compared with.

## 2026-12-29 — F11: an empty filter gives the model whole values
**Impact:** 1 of the 48 runs with the repair got 400,296 characters this way. It ended right, because one such text fits the model; two would not. In 50,652 saved runs
(held-out banks left out) a filter's refusal was above 20,000 characters 72 times, at most 33,143, and never caused an error.
**Cause:** when no member of a set satisfies a filter, the refusal lists up to 20 of the values the set has, each in full (`_run_filter`, `utils/agent/tools.py`). The plan bounded `describe` only.
**Resolution:** fixed in ebeb001d, approved by the operator ("Add the limit there"): the list has the same limit, and the sentence below the answer leaves out a text the run was given whole.

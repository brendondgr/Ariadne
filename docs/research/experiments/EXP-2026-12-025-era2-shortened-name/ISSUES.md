# ISSUES — EXP-2026-12-025

## 2026-12-28 — The replay before the code counted one run too many
**Impact:** 51 saved runs are touched, not 52. The count of right runs that are touched (34) does not change.
**Cause:** in a run over two graphs the replay read a look-up in CAPEC against ATT&CK's names too. The built code reads only the graph of the
look-up, as rule L12 says.
**Resolution:** none needed in the code. The two agree on all other runs: 16 of the new graphs, 12 of private-1, 3 of Step 12, 20 of Step 11.

## 2026-12-28 — F10: Gremlin cannot describe an entry whose kind has 255 properties (private-1)
**Impact:** 12 of the 192 runs on private-1: 9 without the rule, 3 with it. No known miss and no limit is affected. In the second round of
EXP-2026-12-020 it was in 10 of private-1's saved runs on Gremlin and was not noticed. No public graph has it: their widest kind has 25 properties.
**Cause:** `property_values` (`utils/agent/exact.py`) names every property of the kind in one `valueMap(...)` call, and the server's Java takes at most
254. It works with 200 names and fails with 255 ("bad parameter count 256"). Neo4j reads the same entry. The model is told that the
request is invalid, and has to go on without the entry's values.
**Resolution:** none; reported to the operator, who decides on every fix. Not fixed here because the code was not to change during this test.

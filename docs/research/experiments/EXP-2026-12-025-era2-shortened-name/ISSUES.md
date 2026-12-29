# ISSUES — EXP-2026-12-025

## 2026-12-28 — The replay before the code counted one run too many
**Impact:** 51 saved runs are touched, not 52. The count of right runs that are touched (34) does not change.
**Cause:** in a run over two graphs the replay read a look-up in CAPEC against ATT&CK's names too. The built code reads only the graph of the
look-up, as rule L12 says.
**Resolution:** none needed in the code. The two agree on all other runs: 16 of the new graphs, 12 of private-1, 3 of Step 12, 20 of Step 11.

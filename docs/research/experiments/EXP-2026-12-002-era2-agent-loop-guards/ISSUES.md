# ISSUES — EXP-2026-12-002

## 2026-12-06 — the protocol file was written after exploratory fault runs
**Impact:** none on the bars, which were fixed in the Step 11 plan before the code. The recorded run is the fourth fault run.
**Cause:** the validator and the fault script were being built.
**Resolution:** stated at the top of PROTOCOL.md. The exploratory outputs are not kept.
**Paper implication:** the validator was tuned on these faults; quote its figures as a development check.

## 2026-12-06 — the first full fault run refused 39 correct finishes and accepted 18 planted claims
**Impact:** would have failed the "0 correct finishes refused" and "outside claim 100%" bars.
**Cause:** 31 were the script's: a question with no such link finished with the starting entity alone instead of `not_expressible`. 8 were the validator's: an id inside a description the tool returned, a value answer, and a narrower kind than the one asked. The 18 accepted claims were ids of the other graph, which the validator did not know.
**Resolution:** the script ends those plans `not_expressible`; rules V4 and V5 amended (rules document, amendment 3), with a test for each case. The bars were not changed.
**Paper implication:** none.

## 2026-12-06 — the tree was dirty at run time
**Impact:** the run cannot be rebuilt from commit 779b3dc9 alone.
**Cause:** Phases D to F were uncommitted while the run was made; `tree_phases_c_to_f.txt` lists the files.
**Resolution:** committed directly after the run with no code change in between.
**Paper implication:** none.

## 2026-12-06 — the switch-off check and the full test suite are not part of this record
**Impact:** Phase F's first two checks are open.
**Cause:** the model servers were being restarted, and both checks reach servers behind the same tunnel.
**Resolution:** to be run before Phase G and written into the Step 11 plan.
**Paper implication:** none.

## 2026-12-06 — seeds
**Impact:** none; no sampling. `seeds: []`.
**Cause:** deterministic scripts.
**Resolution:** not applicable.
**Paper implication:** none.

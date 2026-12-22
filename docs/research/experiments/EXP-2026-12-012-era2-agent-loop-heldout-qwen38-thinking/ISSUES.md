# ISSUES — EXP-2026-12-012

## 2026-12-22 — the comparison arm is eight days old
**Impact:** thinking on (2026-12-22) is compared with thinking off from EXP-2026-12-011 (2026-12-14), not with a back-to-back control.
**Cause:** one arm was run, as PROTOCOL.md states. The loop code is unchanged between the two; the model server was restarted.
**Resolution:** not resolved. The model's identity was checked by prompt fingerprint before the runs.
**Paper implication:** quote the difference as between two experiments, with per-run values.

## 2026-12-22 — runaway replies
**Impact:** 2 to 5 rows a run (16 of 2,020) have no model answer: the model repeated itself on two attempts and the harness stopped. They count as not exact. All runs are under the 5% model-less rule.
**Cause:** the model with thinking on, not the relay; with thinking off the same model had 1.0 such row a run.
**Resolution:** counted as they fell; no run re-taken.
**Paper implication:** none beyond stating the count.

## 2026-12-22 — a small proof run is not counted
**Impact:** none. Twenty questions were run once before the queue (17 of 18 answerable exact); the file is not in the record.
**Cause:** prove small before a long run.
**Resolution:** stated in PROTOCOL.md.
**Paper implication:** none.

## 2026-12-22 — seeds
**Impact:** no seed is set; the server samples at its defaults.
**Cause:** the registry sets no seed.
**Resolution:** recorded as `seeds: []`.
**Paper implication:** quote per-run values.

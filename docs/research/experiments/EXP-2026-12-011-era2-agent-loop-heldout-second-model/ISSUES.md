# ISSUES — EXP-2026-12-011

## 2026-12-14 — thinking differs between the two models
**Impact:** Qwen 3.8 27B ran with thinking off and Qwen 4.0 35B with thinking high, so the comparison mixes model and setting.
**Cause:** each model was run as its own Step 11 runs set it (EXP-2026-12-004, -005), stated in PROTOCOL.md before the runs.
**Resolution:** not resolved; a thinking-on run of Qwen 3.8 27B is a follow-up.
**Paper implication:** call it a second configuration, not a model-size effect.

## 2026-12-14 — a small proof run is not counted
**Impact:** none. Twenty questions were run once before the queue (17 of 18 answerable exact); the file is not in the record.
**Cause:** prove small before a long run.
**Resolution:** stated in PROTOCOL.md.
**Paper implication:** none.

## 2026-12-14 — seeds
**Impact:** no seed is set; the server samples at its defaults.
**Cause:** the registry sets no seed.
**Resolution:** recorded as `seeds: []`.
**Paper implication:** quote per-run values.

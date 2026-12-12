# ISSUES — EXP-2026-12-006

## 2026-12-12 — the scorer's model-less column reads 0 for this arm
**Impact:** `model_less` in the scored files is 0 in every run, which is not the count that matters here. The real count is rows whose plan the rules wrote after the model call failed: 11 of 2,840 (0.39%), at most 2 in one run.
**Cause:** the scorer counts model-less rows on the loop path only; this arm's rows take the fast path.
**Resolution:** each row records its drafter; `build_metrics.py` counts the rows not written by the model (`plan_from_rules`). No run is above the 3% bar; none re-taken.
**Paper implication:** quote `plan_from_rules`, not `model_less`, for this arm.

## 2026-12-12 — the planner's token counts and model calls are not recorded
**Impact:** `mean_model_calls` and `completion_tokens` read 0. Cost is not compared with the loop.
**Cause:** the run records model use for the loop only; the planner seam makes its call inside the pipeline.
**Resolution:** not resolved; wall time per question is recorded (p50 about 20 s).
**Paper implication:** no cost figure for this arm.

## 2026-12-12 — arms compared across two commits
**Impact:** this arm ran at d8d73421, the loop arm it is compared with at fb7a08d6.
**Cause:** the arm was added after the loop runs.
**Resolution:** the commits between changed the registry default and added `--arm planned`; the loop's path is untouched. The loop was not re-run.
**Paper implication:** say so if the two are quoted side by side.

## 2026-12-12 — the protocol was written as the runs were queued
**Impact:** none on the figures; no bound was set. The prediction was written before any run was scored.
**Cause:** a comparison arm asked for and run the same day.
**Resolution:** stated at the top of PROTOCOL.md.
**Paper implication:** a comparison arm, not a tested bound.

## 2026-12-12 — seeds
**Impact:** no seed is set; the server samples at its defaults. Repeats show the spread.
**Cause:** the registry sets no seed.
**Resolution:** recorded as `seeds: []`.
**Paper implication:** quote ranges over the repeats.

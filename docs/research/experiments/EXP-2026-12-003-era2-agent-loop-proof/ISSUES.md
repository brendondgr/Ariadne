# ISSUES — EXP-2026-12-003

## 2026-12-06 — the protocol file was written after the runs
**Impact:** none on the bars or on the rule that chooses the configuration; both were fixed in the Step 11 plan before any model run.
**Cause:** the run and score commands were being built during the first runs.
**Resolution:** stated at the top of PROTOCOL.md.
**Paper implication:** a development check on open questions. Not a measurement; quote Phase H.

## 2026-12-06 — one earlier run used a prompt rule that was then removed
**Impact:** none on the recorded runs. `phase_g/round1/` holds one run made with an added prompt rule (do not replace a missing link with a longer path or the opposite direction). It did not lower "answered when nothing" (17 to 18), so the rule was removed and the prompt is the committed one.
**Cause:** one fix attempt after reading the probe's losses.
**Resolution:** the run is kept as an artefact and is in no table.
**Paper implication:** none.

## 2026-12-06 — the scoring was changed after the first read of the runs
**Impact:** the first scoring counted a run that ended on the step cap, or on a failed model reply, as a right exit when the question has no answer in the graph. That flattered the step cap of 6 and the Gemma 4 31B run with 24 failed replies. Every figure in RESULTS.md is from the corrected scoring: `exit_by_budget` and `no_answer:error` are counted apart from `right_exit`.
**Cause:** the scorer asked only whether an answer was given.
**Resolution:** `score_run` in `scripts/era2_step11.py`; all three directories re-scored.
**Paper implication:** in Phase H, report decided exits and budget exits apart.

## 2026-12-06 — the step cap lowers confidently wrong answers by cutting runs short
**Impact:** the rule picks the cap of 6, and the reason is not better answers: at the cap of 12 the runs that take more than 6 model calls are right far less often, and the cap of 6 ends them without an answer. The same cap also ends runs that would have been right.
**Cause:** the rule orders confidently wrong first.
**Resolution:** the rule was applied as written. The cost in right answers is in RESULTS.md § 2 and is put to the maintainer before Phase H.
**Paper implication:** the step cap is a precision and coverage dial; say so wherever a cap is reported.

## 2026-12-06 — the two servers report very different prompt sizes for the same prompt
**Impact:** unexplained. The first call of a question is about 7,000 to 8,800 prompt tokens on Qwen 3.8 27B and about 2,000 on Gemma 4 31B, as each server reports them, for the same messages and tool definitions.
**Cause:** not known. A tokenizer difference alone would not give a factor of four; the tool definitions may be rendered differently by each chat template, or one server may leave cached tokens out of the count.
**Resolution:** open. Token figures are reported per model and never compared across models.
**Paper implication:** do not compare token cost across the two models until this is explained.

## 2026-12-06 — Gemma 4 31B repeats itself with today's look-up
**Impact:** 24 of 119 rows of the Gemma 4 31B run with today's look-up at the cap of 12 ended in `error`; 23 are "the model repeated itself on two attempts". With the ladder it was 1 of 119. At the cap of 6: 22 of 119 with today's look-up (20 repeats, 2 replies cut at the token cap), 0 with the ladder. The loop stopped each one and said so; none is a dropped connection.
**Cause:** the model's, not established further.
**Resolution:** counted as model-less rows. Above the 3% re-take bar Phase H sets, so a Phase H sitting like it would be re-taken.
**Paper implication:** report model-less rows per run.

## 2026-12-06 — the tree was dirty at run time, and run times are not comparable across repeats
**Impact:** the runs used commit 30d82633 plus the uncommitted run and score commands (`phase_g/tree.txt`). The loop, tools, validator and prompt are the committed ones. The second repeat of the Qwen runs was slower than the first with the same call counts (the Gemma runs shared the relay for part of the time), so wall time is reported and not used to choose.
**Cause:** the commands were built in this phase; the two models share one relay.
**Resolution:** stated. Committed with this record.
**Paper implication:** latency belongs to Phase H, one setup at a time.

## 2026-12-06 — seeds
**Impact:** no seed is set; the servers sample at their defaults. Two repeats per configuration show the spread.
**Cause:** the registry sets no seed.
**Resolution:** recorded as `seeds: []`.
**Paper implication:** quote ranges over the repeats, not single runs.

## 2026-12-06 — the cap chosen on Qwen 3.8 27B suits Gemma 4 31B badly
**Impact:** at the cap of 6 Gemma 4 31B answers 27 of 119 right with the ladder (45 at the cap of 12) and runs out of steps on 48 questions. It makes more model calls a question than Qwen 3.8 27B.
**Cause:** the configuration is chosen on one model, as the plan says.
**Resolution:** reported; put to the maintainer with the cap decision before Phase H.
**Paper implication:** a single step cap across models is not neutral.

## 2026-12-06 — the configuration is the maintainer's decision, not the rule's pick
**Impact:** Phase H runs at a step cap of 16. The rule fixed beforehand picked 6.
**Cause:** the maintainer weighed the right answers lost at a low cap above the confidently wrong answers avoided, and asked for 8 or 16, the higher the better.
**Resolution:** caps 8 and 16 were run (RESULTS.md, amendment); 16 was taken. The rule's pick stays on record.
**Paper implication:** say that the cap was set by decision after the proof runs, and report confidently wrong at the cap used.

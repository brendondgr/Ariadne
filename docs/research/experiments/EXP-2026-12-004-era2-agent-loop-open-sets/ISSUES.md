# ISSUES — EXP-2026-12-004

## 2026-12-07 — the first ten sittings ended without a result file
**Impact:** none on the figures. `era2_step11.py run` did not create its output directory when `--logs` was given, so the ten Qwen 3.8 27B loop-alone dev sittings failed at the final write. Each question's log holds the returned envelope, its events and its sets; `era2_step11.py rebuild` writes the sitting's file from them. Checked on a Phase G sitting that has both a file and logs: 119 of 119 rows equal in every field except wall time. Those ten files carry `rebuilt_from_logs: true`; their per-question time is the span of the logged events.
**Cause:** a missing `mkdir`.
**Resolution:** fixed in commit f6e890fb (harness only; the loop, tools, validator and prompt are unchanged between 2a9f8ede and c56888f4, so no sitting was re-taken).
**Paper implication:** none.

## 2026-12-07 — three commits across the sittings
**Impact:** none on what the arms do. Sittings carry 2a9f8ede (loop alone, dev), f6e890fb (fast path then loop on dev, Gemma 4 31B, over-cap forms) or c56888f4 (stop rules, tuning banks). `git diff 2a9f8ede c56888f4 -- utils scripts` is the `rebuild` command and the `mkdir` only. The loop-alone dev logs say "dirty" because result files under `docs/` were uncommitted.
**Cause:** results were committed between blocks, as the plan asked.
**Resolution:** stated.
**Paper implication:** none.

## 2026-12-07 — deviation: the models ran one after another, not at the same time
**Impact:** the protocol said both models at once. With both busy Gemma 4 31B fell to 2 to 4 tokens a second per stream, so all sittings were sequenced.
**Cause:** the two servers contend under load.
**Resolution:** stated; rule changed before the first full sitting.
**Paper implication:** latency is per model, one at a time.

## 2026-12-07 — Gemma 4 31B: one sitting, 129 of 284 on the clock
**Impact:** the replication is not one. Alone at 32 workers, 129 of 284 dev questions ended on the 600 s clock (p50 632 s per question). Model-less 1 of 284, so the 3% rule does not apply; the sitting is reported and the four further repeats were not run. Today's look-up was not run on Gemma 4 31B.
**Cause:** throughput at 32 workers on this model.
**Resolution:** not resolved. Needs fewer workers or a longer clock.
**Paper implication:** no Gemma 4 31B figure from this record can be compared with Qwen 3.8 27B.

## 2026-12-07 — wall time is not a clean latency figure
**Impact:** loop-alone dev sittings 2 to 4 took 1,178 to 1,695 s against 486 to 764 s for sittings 1 and 5 with the same call counts. Something else used the relay. P6 is read on the fast-path-then-loop sittings (130 to 151 s each, stable); the loop's own p50 and p95 are indicative only.
**Cause:** shared relay; not established further.
**Resolution:** not resolved.
**Paper implication:** take loop latency again on an idle server before quoting it.

## 2026-12-07 — repeats on the tuning banks: three, not five; arm 6 not run
**Impact:** the tuning-bank arms have three repeats. The old model-planned arm was not reached. No seed is set (`seeds: []`).
**Cause:** the night's length.
**Resolution:** stated.
**Paper implication:** quote ranges.

## 2026-12-07 — the decision threshold is untuned
**Impact:** the `validator+decision` stop rule sends an answer back when the decision model's averaged p(no) is at least 0.75. That threshold was set once and not tuned. It sent back 153 of 1,477 finishes (ladder) and 76 of 1,294 (today's).
**Cause:** no tuning set was spent on it.
**Resolution:** reported as measured.
**Paper implication:** an ablation at one threshold, not the rule's best.

# PROTOCOL — EXP-2026-12-007 Era 2 Step 11: rule V9, an explained emptiness is not answered around

> Written on 2026-12-12 after a model-free replay and a 127-question live proof (both described
> below, in no results table), and before any measured run. No held-out bank has been read.

## Question

Does validator rule V9 make Qwen 4.0 35B end "the graph holds nothing" questions with the right
status, without costing exact answers on questions that have one?

## Hypothesis

On the 25 tuning questions the graph holds nothing for (loop alone, ladder, mean of three
repeats):

- H1. At least 15 end in the exact status (EXP-2026-12-005: 10.3).
- H2. Exact answers on the tuning banks are no more than 5 below EXP-2026-12-005 (352.3 of 384
  with the ladder, 305.0 with today's look-up).
- H3. Exact answers on dev are no more than 3 below EXP-2026-12-005 (172.6 of 207 with the
  ladder, 165.6 with today's look-up).

No bound on the other exit kinds: V9 does not address shared names or out-of-coverage questions.

## Setup

The loop alone, Qwen 4.0 35B on `:9090 default-model`, thinking high, step cap 16, 600 s, stop
rule `validator`, result form views: EXP-2026-12-005's main arm with one change, rule V9
(`docs/era-2-expansion/agent-loop.md` § 4 and amendment 4). 32 workers by the operator's word
(EXP-2026-12-005 used 64); wall times are not compared. Both look-ups, today's and the ladder.

## Data

Dev (284) five repeats per look-up; the Step 6 tuning banks (433) three repeats per look-up.
Files in `agent-loop-2026-12-06/phase_h/sets/`. No path containing `heldout` is read.

## Metrics

EXP-2026-12-004's, from `scripts/era2_step11_h.py score` and `agg`. A run with more than 3%
model-less rows is re-taken.

## Baselines

EXP-2026-12-005, same model, sets, loop and scorer, without V9.

## Procedure

1. Model-free replay: V9 applied to every accepted finish in the saved logs of 32 loop runs
   (Qwen 4.0 35B of EXP-2026-12-005 and Qwen 3.8 27B of EXP-2026-12-004, dev and tuning banks).
   The rule was tightened once on the Qwen 4.0 35B logs (a step in between that is a narrower
   kind is the question's own); the Qwen 3.8 27B logs were read after that.
2. Live proof: the 49 exit questions and 78 questions with gold, one run, ladder.
3. Full test suite; both stores reloaded and verified; the 16 measured runs through
   `era2_step11_h.py queue`; `score`, `agg`, `build_metrics.py`.

## Deviations

One dev run (ladder, repeat 1) crossed the 3% bar and was re-taken, as the Metrics section says; see ISSUES.md.

# PROTOCOL — EXP-2026-12-008 Era 2 Step 11: a same-day control for rule V9 on the tuning banks

> Written on 2026-12-12 after EXP-2026-12-007 and before any run of this record. No held-out
> bank has been read.

## Question

EXP-2026-12-007 found 347.0 exact answers on the tuning banks with the ladder and rule V9,
against 352.3 in EXP-2026-12-005 five days earlier without it. Is that difference the rule, or
the day?

## Hypothesis

- H1. With V9 on, exact answers (of 384, mean of three) are no more than 3 below the same-day
  runs with V9 off. If H1 holds, the rule is taken not to cost exact answers and the held-out
  run goes ahead with V9. If it fails, the held-out run waits and the lost questions are read.
- Prediction, no bound: both arms land nearer 347 than 352.

## Setup

The loop alone, Qwen 4.0 35B on `:9090 default-model`, thinking high, step cap 16, 600 s, stop
rule `validator`, result form views, the ladder, 32 workers: EXP-2026-12-007's ladder arm. Two
arms differing only in the environment variable `ARIADNE_AGENT_V9` (`off`, `on`), one commit,
runs interleaved off, on, off, on, off, on.

## Data

The Step 6 tuning banks (433; 384 with gold): `agent-loop-2026-12-06/phase_h/sets/card.json`.
No path containing `heldout` is read.

## Metrics

EXP-2026-12-004's, from `scripts/era2_step11_h.py score` and `agg`. A run with more than 3%
model-less rows is re-taken.

## Baselines

The V9-off arm of this record. EXP-2026-12-005 and EXP-2026-12-007 are quoted beside it.

## Procedure

Full test suite; both stores reloaded; the six runs through `era2_step11_h.py queue`; `score`,
`agg`, `build_metrics.py`.

## Deviations

1. 2026-12-13, after the six runs were scored (off 352.3, on 345.7: H1 failed) and the lost
   questions were read. The rule fired on one question-run with an answer; the other losses are
   runs that never reached a finish, where V9 runs no code. In every pair the off run came
   first. Four more runs were added with the order reversed (on, off, on, off; repeats 4 and 5,
   same commit, no store reload or test run in between) to see whether the difference follows
   the switch or the position. H1's verdict on the first six runs stands whatever these show.

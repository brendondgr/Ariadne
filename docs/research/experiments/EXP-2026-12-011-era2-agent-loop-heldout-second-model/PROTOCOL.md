# PROTOCOL — EXP-2026-12-011 Era 2 Step 11: the loop on the opened held-out set with a second model (Qwen 3.8 27B)

> Written on 2026-12-14 before any run. The held-out set was opened by EXP-2026-12-009 and nothing
> in the loop, prompt, validator, look-ups or scorer was changed in response to it; D-043 changed
> defaults only, and every run here sets its switches explicitly. Exploratory: predictions, no bounds.

## Question

Do the loop's held-out figures depend on Qwen 4.0 35B? The same loop, questions and scorer with
Qwen 3.8 27B.

## Hypothesis

Predictions for the primary arm (ladder), mean of five repeats. The reference is this model's own
tuning-bank figures without V9 (EXP-2026-12-004: 0.8828 exact of answerable, 0.0778 confidently
wrong, 0.9305 of answers given) and Qwen 4.0 35B on the held-out set (EXP-2026-12-009: 0.8914,
0.0604, 0.9473).

| | Prediction |
|---|---|
| P1 exact, of answerable | ≥ 0.80, and within 0.05 of Qwen 4.0 35B's 0.8914 |
| P2 confidently wrong, of all | ≤ 0.12, far below the rules-only path's 0.5297 |
| P3 exact, of answers given | ≥ 0.90 |
| P4 ladder against today's look-up | the ladder higher on exact answers, as with Qwen 4.0 35B (320.0 against 280.6) |

## Setup

| | |
|---|---|
| Model | Qwen 3.8 27B on `:9090 default-model-2`, thinking off, 32 requests at a time: the settings of its Step 11 runs (EXP-2026-12-004). Identity checked by prompt fingerprint. |
| Loop | loop alone, stop rule `validator`, step cap 16, result form `views`, V9 on |
| Arms | ladder look-up (primary) and today's look-up, five repeats each, interleaved |
| Small proof | 20 questions, ladder, before the runs; not counted |

No commit while the runs go.

## Data

`docs/evaluation/experiments/agent-loop-2026-12-13-heldout/sets/heldout.json` (404 questions,
sha256 f3509598…). The six `card-2026-11-16-*-heldout` banks stay sealed.

## Metrics

EXP-2026-12-004's, from `scripts/era2_step11_h.py score` and `agg`.

## Baselines

EXP-2026-12-009's arms on the same set (Qwen 4.0 35B; the model-free paths).

## Procedure

Identity check → reload both stores (the test suite ran after the last reload) → small proof →
runs → score → `build_metrics.py`. The full test suite passed on this commit's code (D-043).

Stop rules: a run with more than 5% model-less rows is re-taken once. Harness errors on more than
2% of rows: stop. If the server refuses requests at 32 at a time, drop to 16 and say so.

## Deviations

None yet.

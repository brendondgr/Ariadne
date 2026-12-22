# PROTOCOL — EXP-2026-12-012 Era 2 Step 11: Qwen 3.8 27B with thinking on, on the opened held-out set

> Written on 2026-12-22 before any run. Follow-up to EXP-2026-12-011, which ran this model with
> thinking off against Qwen 4.0 35B with thinking high, so model and setting were mixed.
> Exploratory: predictions, no bounds. The held-out set was opened by EXP-2026-12-009; nothing in
> the loop, prompt, validator, look-ups or scorer has changed since.

## Question

How much of the gap between Qwen 3.8 27B (thinking off) and Qwen 4.0 35B (thinking high) on the
held-out set is the thinking setting?

## Hypothesis

Primary arm, mean of five repeats. Reference: this model with thinking off (EXP-2026-12-011:
311.8 exact of 359, 40.0 confidently wrong of 404, 0.8970 of answers given) and Qwen 4.0 35B
(EXP-2026-12-009: 320.0, 24.4, 0.9473).

| | Prediction |
|---|---|
| P1 exact answers of 359 | within 6 of thinking off's 311.8, either way |
| P2 confidently wrong of 404 | below thinking off's 40.0 |
| P3 exact, of answers given | above thinking off's 0.8970; whether it reaches 0.90 is not predicted |
| P4 step-cap exits | above thinking off's 1.6 |

## Setup

| | |
|---|---|
| Model | Qwen 3.8 27B on `:9090 default-model-2`, thinking on at the registry's level for this model (`reasoning_effort: medium`), 32 requests at a time. Identity checked by prompt fingerprint. |
| Loop | loop alone, ladder look-up, stop rule `validator`, step cap 16, result form `views`, V9 on. Switches set explicitly in each run. |
| Arm | one: thinking on, five repeats. The thinking-off arm is EXP-2026-12-011's, eight days earlier on the same loop code. |
| Small proof | 20 questions before the runs; not counted |

No commit while the runs go.

## Data

`docs/evaluation/experiments/agent-loop-2026-12-13-heldout/sets/heldout.json` (404 questions,
sha256 f3509598…). The six `card-2026-11-16-*-heldout` banks stay sealed.

## Metrics

EXP-2026-12-004's, from `scripts/era2_step11_h.py score` and `agg`.

## Baselines

EXP-2026-12-011 (thinking off) and EXP-2026-12-009 (Qwen 4.0 35B).

## Procedure

Wait for the model to load → identity check → reload both stores → small proof → runs → score →
`build_metrics.py`. The full test suite passed on this code (D-043); no code has changed since.

Stop rules: a run with more than 5% model-less rows is re-taken once. Harness errors on more than
2% of rows: stop. If the server refuses requests at 32 at a time, drop to 16 and say so.

## Deviations

None yet.

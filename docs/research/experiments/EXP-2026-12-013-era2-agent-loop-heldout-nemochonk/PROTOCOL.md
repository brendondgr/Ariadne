# PROTOCOL — EXP-2026-12-013 Era 2 Step 11: NemoChonk Nano, thinking on and off, on the opened held-out set

> Written on 2026-12-26 before any counted run. The operator asked for this model, thinking and
> non-thinking, against the current model (Qwen 4.0 35B). Exploratory: predictions, no bounds.
> The held-out set was opened by EXP-2026-12-009; nothing in the loop, prompt, validator, look-ups
> or scorer was tuned for this model.

## Question

How does the loop do with NemoChonk Nano (95B), with and without thinking, beside Qwen 4.0 35B?

## Hypothesis

Mean of five repeats an arm. Reference: Qwen 4.0 35B, thinking high (EXP-2026-12-009: 320.0 exact
of 359, 24.4 confidently wrong of 404, 0.9473 of answers given exact).

| | Prediction |
|---|---|
| P1 exact answers, thinking on | at least 0.80 of 359 |
| P2 exact answers | thinking on above thinking off |
| P3 confidently wrong | thinking on below thinking off |
| P4 against Qwen 4.0 35B | thinking on gives fewer exact answers than 320.0 |

## Setup

| | |
|---|---|
| Model | NemoChonk Nano on `:9090 default-model`, 32 requests at a time. Name and size are the operator's word; identity is end-of-turn id 2 plus the prompt fingerprint. |
| Thinking on | `reasoning_effort: high`, the server's default. |
| Thinking off | The server has no off value ("none" is refused). The assistant's turn is opened with an empty, closed thinking block, sent with `reasoning_effort: low`. |
| Loop | loop alone, ladder look-up, stop rule `validator`, step cap 16, result form `views`, V9 on. |
| Arms | two, five repeats each, alternating on and off. |
| Qwen 4.0 35B | EXP-2026-12-009's five recorded runs (2026-12-13). It is not re-run: both models use `default-model` and only NemoChonk Nano is loaded. |
| Small proof | 20 questions an arm before the runs; not counted |

No commit while the runs go.

## Data

`docs/evaluation/experiments/agent-loop-2026-12-13-heldout/sets/heldout.json` (404 questions,
sha256 f3509598…). The six `card-2026-11-16-*-heldout` banks stay sealed.

## Metrics

EXP-2026-12-004's, from `scripts/era2_step11_h.py score` and `agg`.

## Baselines

EXP-2026-12-009 (Qwen 4.0 35B, thinking high).

## Procedure

Register the model → full test suite (the model client changed: the closed thinking block) → reload
both stores → small proof → runs → score → `build_metrics.py`.

Stop rules: a run with more than 5% model-less rows is re-taken once. Harness errors on more than
2% of rows: stop. If the server refuses requests at 32 at a time, drop to 16 and say so.

## Deviations

None yet.

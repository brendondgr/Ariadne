# PROTOCOL — EXP-2026-12-010 Era 2 Step 11: rule V9 off against on, on the opened held-out banks, and a probe of three tuning questions

> Written on 2026-12-14 before any run. The held-out banks were opened by EXP-2026-12-009, so
> nothing here is a held-out measurement: Part A is an after-the-fact comparison on questions
> already seen once, with no code change since they were opened.

## Question

A. Does rule V9's trade on the tuning banks (EXP-2026-12-008: about 5.6 fewer exact answers of
384, 18.2 against 10.8 nothing-in-graph exits in the exact status, 25.2 against 30.4
confidently wrong) appear on the card-sonnet held-out set?

B. On the three tuning questions that lost most with V9 on, where do V9-on and V9-off runs part?

C. (Supplement to EXP-2026-12-009) Repeats 4 and 5 of the loop with `validator+decision` and
today's look-up, which were void there.

## Hypothesis

No bound; predictions only (exploratory).

| | Prediction |
|---|---|
| P1 exact answers of 359, V9 off minus V9 on | between 0 and 9 (the tuning banks' 5.6 of 384, scaled, with room) |
| P2 nothing-in-graph exits in the exact status, of 23 | V9 on at least 4 above V9 off |
| P3 confidently wrong of 404 | V9 on below V9 off |
| P4 Part B, questions right of 20 | V9 off above V9 on for each of the three questions |

## Setup

| | |
|---|---|
| Model | Qwen 4.0 35B on `:9090 default-model`, thinking high, 32 requests at a time |
| Loop | loop alone, ladder look-up, stop rule `validator`, step cap 16, result form `views` |
| Arms | `ARIADNE_AGENT_V9=off` and `=on`; nothing else differs |
| Part A | the held-out set file of EXP-2026-12-009 (404 questions), five repeats an arm, runs interleaved off, on, off, on, … on one commit and one night |
| Part B | tuning-bank questions CG-4fe4c23f1734, CG-2142fff049b3, CG-aa0f236aa1ef only (`--only`), twenty repeats an arm, interleaved |
| Part C | loop, today's look-up, `validator+decision`, V9 on, held-out set, repeats 4 and 5; run first, while the decision server answers |

No commit is made while the runs go.

## Data

Part A and C: `docs/evaluation/experiments/agent-loop-2026-12-13-heldout/sets/heldout.json`
(sha256 f3509598…). Part B: `docs/evaluation/experiments/agent-loop-2026-12-06/phase_h/sets/card.json`.
The six `card-2026-11-16-*-heldout` banks stay sealed.

## Metrics

EXP-2026-12-004's, from `scripts/era2_step11_h.py score` and `agg`, per arm. Part B: per
question, runs right of 20, the status reached, steps used, whether V9 fired, and the first step
at which the two arms' tool calls differ.

## Baselines

EXP-2026-12-009's five V9-on runs of 2026-12-13 are quoted beside tonight's V9-on runs; the
comparison is between tonight's two arms.

## Procedure

Identity check → reload both stores → Part C → Part A → Part B → score → `build_metrics.py`.
The full test suite is not run: no code has changed since it passed before EXP-2026-12-009.

Stop rules: a run with more than 5% model-less rows is re-taken once (Part A, C). A
`validator+decision` run with any decision-log error is void; Part C is then dropped, with no
further take. Harness errors on more than 2% of rows: stop.

## Deviations

- Part B's "first step at which the two arms' tool calls differ" is reported as the first tool call's
  distribution per arm (ISSUES.md): independent runs have no pairing.

# PROTOCOL — EXP-2026-12-004 Era 2 Step 11 Phase H on the open sets: the agent loop measured against the fast path and the replay ceiling

> Written on 2026-12-06 before any sitting of this experiment. The arms, metrics and gates are the
> Step 11 plan's (kept privately); the bounds below are fixed here. This record covers the **open**
> sets only. The sealed held-out banks are not opened; that run is a later record.

## Question

On open questions, how well does a served model answer through the agent loop, alone and behind
the fast path, against the rules-only fast path and against the scripted replay of the same tools?

## Hypothesis

Predictions, each with its bound. "Bank coverage" is the dev bank's gold coverage (the share of a
question's gold ids among the ids the run retrieved, every question counted).

- P1 (gate): loop alone, Qwen 3.8 27B, ladder look-up, reaches bank coverage ≥ 0.75 on dev, mean
  of five repeats. The scripted replay of the same tools is the ceiling (0.9009 on this scorer).
- P2 (gate): of the answers the loop gives to dev questions that have an answer, ≥ 0.90 are exact.
- P3 (gate): the loop's confidently-wrong rate is not above the rules-only fast path's, on dev and
  on the tuning-bank set.
- P4: exit accuracy is well below answer accuracy: the share of exit questions ending in their
  exact exit status is at least 0.10 below the share of answerable questions answered exactly.
- P5 (RQ2): on dev questions whose answer is over the row cap of 10, the form "views plus handles
  plus the composer" gives every member (recall 1.0 on the questions it answers exactly), and the
  two row forms do not (mean recall < 1.0).
- P6: fast path then loop keeps the median latency close to the fast path's: its p50 over all
  questions is within 1 s of the fast path's p50.
- P7 (reported, no bound): the three stop rules; the two look-ups; Gemma 4 31B.

Not tested here: the old model-planned arm on the same questions (the plan's arm 6) unless the
night reaches it; any held-out figure.

## Setup

One commit for all sittings of a table (each sitting's file carries it). Stores reloaded and the
full test suite run once before the first sitting; no test run between the reload and the sittings.

- **Loop.** `utils.agent.agent.ask`, step cap 16 (the maintainer's decision of 2026-12-06,
  replacing Phase G's rule pick of 6), 600 s per question, stop rule `validator` unless the arm
  says otherwise, the committed prompt. Qwen 3.8 27B with thinking off; Gemma 4 31B has no
  thinking control. 32 workers per model; the two models run at the same time on their own GPUs.
- **Arms.**
  1. rules-only path (the harness's `off` settings), no model;
  2. the shipped fast path alone (`fast0`; `fast_ladder` with the ladder), no model;
  3. the routed fast path alone (`fast_all`), no model, through `variant_harness.py compare`;
  4. loop alone;
  5. fast path then loop, through `utils.agent.route` with the switch on;
  6. the old model-planned arm (only if reached);
  7. the scripted replay (EXP-2026-12-002's agent replay), no model: the ceiling.
- **Look-ups.** Today's and the ladder (`ARIADNE_GROUND_LADDER`) in every model arm.
- **Repeats.** Five per model arm, model and look-up on dev. On the tuning-bank set: one, then
  more as the night allows; the number taken is reported.
- **Ablations, Qwen 3.8 27B, dev.** Stop rules `model`, `validator`, `validator+decision`; result
  forms `rows`, `rows_labelled`, `views` on the over-cap questions.
- **Order.** Arms with no model; loop alone; fast path then loop; stop rules; result forms; the
  tuning-bank set. What the night did not reach is listed as not run.

## Data

- `phase_h/sets/dev.json`: the dev bank, 284 questions.
- `phase_h/sets/card.json`: Step 6's six **tuning** banks, 433 questions (grounding 268, relation
  choice 116, exits 49). Open; the loop's prompt and tools were not tuned on them, the Phase G
  proof set held the 49 exit items.
- No path containing `heldout` is read.

## Metrics

From `scripts/era2_step11_h.py score` and `agg`. One outcome per row, the same rule for every arm:

- **bank coverage** (dev): gold ids among the ids the run retrieved, every question counted.
- **right:** the exact answer set (or the gold values for a property question).
- **partly:** answered, not exact, some gold in the answer.
- **confidently wrong:** answered with no gold id in the answer; or answered where the graph holds
  nothing; or answered for both entities of a shared name.
- **correct of answers given:** right / (right + partly + confidently wrong), answerable questions.
- **exits:** per exit kind, runs that decided to exit, runs ending in the exact status
  (`not_expressible` for out of coverage, `insufficient`, `needs_clarification`), exits by budget,
  and answers.
- **model-less:** rows with status `error` or `harness_error`.
- model calls per question; latency p50 and p95 per path; over repeats: mean, min, max, questions
  right in every repeat, questions with the same outcome in every repeat.

For the fast path the ids are those its pipeline read (`variant_harness._entity_ids`), as in Step
10's arms; for the loop, every id in any set the run made.

## Baselines

Arms 1, 2, 3 and 7.

## Procedure

`era2_step11_h.py sets`; `era2_step11.py run --set <set> --arm <arm> ...` per sitting through
`era2_step11_h.py queue`; `era2_step11_h.py score` and `agg` per directory. Each arm is first run
on a slice of 40 questions (`--limit 40`); slices are not in any table.

## Rules for the sittings

- A sitting with more than 3% model-less rows is re-taken once; if the re-take also exceeds 3% it
  is reported as failed and stays in the tables marked so.
- Stop rule: on any model, if the first repeat's confidently-wrong count on dev is more than 10
  above the rules-only path's, stop that model's sittings and report.
- A code fix between sittings that changes what an arm does voids that arm's earlier sittings;
  they are re-taken or left out and listed in ISSUES.md.

## What would falsify this

P1: mean bank coverage < 0.75. P2: < 0.90. P3: a higher confidently-wrong rate than arm 1 on
either set. P4: a gap under 0.10. P5: the views form short of every member, or a row form at 1.0.
P6: a p50 gap over 1 s.

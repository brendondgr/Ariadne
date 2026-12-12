# PROTOCOL — EXP-2026-12-006 Era 2 Step 11: the old model-planned arm on dev with Qwen 4.0 35B

> Written on 2026-12-12 after a 12-question proof (in no table) and as the ten runs were queued,
> before any was scored. No bound is set: this is the comparison arm that EXP-2026-12-004 and
> EXP-2026-12-005 left out.

## Question

On the dev questions, what does Qwen 4.0 35B reach when it writes one plan up front for the
existing pipeline, against what the same model reaches in the agent loop (EXP-2026-12-005)?

## Hypothesis

Predicted, with no bound: fewer exact answers than the loop alone, and more confidently wrong
answers.

## Setup

The rules-only pipeline of posture `off` (`scripts/variant_harness.py`, `BASE_ENV` and
`REWRITE_ENV["off"]`) with one seam turned on: the English planner, pointed at the registry entry
`qwen40-35b` on `:9090 default-model`, thinking at `high`, the registry client's token cap and no
thinking budget. The specialist, synthesis and conversation seams are off. This is the harness's
planner arm `E`. It is run through `scripts/era2_step11.py run --arm planned` (added at commit
d8d73421) so that it is scored on the same scale as the loop.

- Look-ups: today's and the ladder (`ARIADNE_GROUND_LADDER`), five repeats each.
- The pipeline runs on 16 threads, as the planner arms did in EXP-2026-11-015. The loop arms of
  EXP-2026-12-005 ran 64 at a time; wall times are not compared.
- Commit d8d73421 for every run.

## Data

Dev, 284 questions, the same file as EXP-2026-12-004 and EXP-2026-12-005
(`agent-loop-2026-12-06/phase_h/sets/dev.json`). No path containing `heldout` is read.

## Metrics

EXP-2026-12-004's, from `scripts/era2_step11_h.py score` and `agg`. The pipeline's answer is
scored on the ids it read, as the fast-path arms are; the loop is scored on the sets it cites.
Each row records the drafter that wrote its plan. A row whose plan came from the rules (the model
call failed and the planner fell back) is model-less; a run with more than 3% is re-taken.

## Baselines

From the same scorer and questions: the loop alone on Qwen 4.0 35B (EXP-2026-12-005) and the
rules-only path (EXP-2026-12-004, `nomodel/fast-off_dev`).

## Procedure

Full test suite; both stores reloaded and verified; the six tests that had failed on the empty
CAPEC store re-run and passed; both stores reloaded and verified again. Then the registry tests
only (they read no store). A 12-question proof, then
`era2_step11_h.py queue --file queue.txt --status queue.status` in
`docs/evaluation/experiments/agent-loop-2026-12-12-qwen40-planned/`, then `score` and `agg`.

## Deviations

None. No run was re-taken: the most plans written by the rules in one run was 2 of 284 (0.7%).

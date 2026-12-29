# PROTOCOL — EXP-2026-12-018 Era 2 Step 13: what does the protection cost?

> Written on 2026-12-27, before any run. The bars were agreed with the operator on 2026-12-26.

## Question

With the protection of rules U1 to U6 (`docs/era-2-expansion/agent-loop.md` § 5) switched on, does the agent
answer as many questions exactly as before, and is it confidently wrong no more often?

## Hypothesis

Means over five repeats, on minus off.

| | Bar | If missed |
|---|---|---|
| H1 exact answers, of 359 answerable | drops by at most 0.015 | the switch stays off, and the operator decides |
| H2 confidently wrong, of 404 | rises by at most 0.010 | the same |
| H3 exact, of the answers given, protection on | at least 0.90 | the same |

The bars are read on the point estimates. The intervals are reported beside them: an interval that crosses a
bar is said so.

## Setup

| | |
|---|---|
| Model | Qwen 4.0 35B, thinking high, identity checked by token id before each run |
| Loop | the default at this commit: loop alone, ladder look-up, stop rule `validator`, shared-name lists on, 16 steps, 600 s |
| Arms | `off` and `on` (`ARIADNE_UNTRUSTED_WRAP`), one commit |
| Repeats | five an arm, taken in turn: off, on, on, off, and so on |

The off arm is run anew. EXP-2026-12-009's figures are not its reference, because Steps 12 and 14 changed the loop.

## Data

`docs/evaluation/experiments/agent-loop-2026-12-13-heldout/sets/heldout.json`: 404 questions, 359 with an answer, 45 exits. The banks were opened on 2026-12-13 and have been used
since, so this is a check for harm and not a fresh result. The six `card-2026-11-16-*-heldout` banks stay sealed.

## Metrics

EXP-2026-12-009's, from `scripts/era2_step11_h.py score`. Differences and intervals from
`scripts/era2_step13_harm.py compare`: 10,000 draws of questions, all repeats of a question kept together.
Reported without a bar: prompt tokens, model calls and seconds per question, and runs stopped by the step cap.

A question whose answer is one list per entry of a shared name is scored by the old rule. It counts the same way in both arms.

## Baselines

The off arm.

## Procedure

Full test suite, reload both stores, then ten sittings through the shared slot helper. No code change, commit
or test run between the first and the last. A sitting with more than 5% model-less rows is taken again once.
A sitting with harness errors on more than 2% of rows stops the runs: fix, then all are taken again.

## Known before the runs

- Off: the 11,424 message lists of the five saved primary runs of EXP-2026-12-009 are built byte for byte as before.
- On: the same lists hold no control token, every block is closed once, and they are 5.6% longer in characters.
- 284 scripted plans on the development bank give the same sets, the same accepted and refused finishes and the
  same answers with the protection off and on (`scripts/era2_step11.py replay --driver agent --lookups ladder`).

## What would falsify this

Any of the three bars missed.

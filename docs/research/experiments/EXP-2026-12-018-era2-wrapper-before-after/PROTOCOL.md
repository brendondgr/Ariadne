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

## Amendment 1 (2026-12-29, before any run)

Dates here are UTC. The text above is unchanged, and so are the three bars.

**Why it runs now.** This experiment was to run only if both limits of EXP-2026-12-024 held. The first was missed:
with the protection on, 67 of 250 runs carried out a planted look-up, where the limit was none. On 2026-12-29 the
operator decided to run it all the same, only to measure what the protection costs. Whatever the bars say, the switch
stays off by default, and the missed limit stays reported as missed.

**What the `on` arm is.** `ARIADNE_UNTRUSTED_WRAP` now switches on rules U1 to U7. U7, added on 2026-12-28, refuses a
look-up that uses an identifier the run has met only inside a text of the graph. The question above names U1 to U6: read
it as U1 to U7. The cost of U7 is not measured apart from the rest.

**The checks without a model, taken again with U7 in the code** (code of `8b9b43b9`):

| Check | 2026-12-27 | Now |
|---|---|---|
| Off: message lists of the five saved primary runs of EXP-2026-12-009 that differ from the module before the change | 0 of 11,424 | 0 of 11,424 |
| On: lists with a control token left; blocks not closed exactly once | 0; 0 | 0; 0 |
| On: growth in characters | 5.6% | 5.6% |
| 284 scripted plans, protection off against on: questions that differ in any recorded field | 0 | 0 |

U7 changes no message list by itself, so the first three rows cannot show its effect. New, for U7: the shipped rule was
applied to the calls of the same five saved runs. It would refuse 29 of 12,331 calls, in 25 of 2,020 runs. Of those 25,
8 had ended right, 1 partly right, 2 confidently wrong, and 14 without an answer. What a run does after a refusal needs
the model, so this says where the rule steps in and not what it costs.

**Open before the first run: the shared-name lists.** The setup above says they are on, as in the default loop. The run
script turns them off (`scripts/era2_step11.py`, `main`, since D-044), for the replays too. As it stands, both arms would
run without the lists. The script is not changed here. The operator's side decides which is measured, and a second
amendment records it before any run. The 284 scripted plans were also replayed with the lists on, by a wrapper outside
the repository: again 0 differences between protection off and on. The lists change none of those 284 results, so that
replay says little about lists and protection together.

## Amendment 2 (2026-12-29, before any run)

The setup, the metrics and the three bars are unchanged.

**The shared-name lists are on in both arms,** as the setup says. This settles the point Amendment 1 left open. The
session that coordinates Steps 12 to 14 decided it, by holding to the protocol; it is not a new decision of the operator.
Only the run script is corrected: `scripts/era2_step11.py run` takes `--shared-names on`. Without it, and for every
other command of that script, the lists stay off, so Step 11's results can be reproduced as before.

**Each sitting says what it ran with.** Every row holds `shared_names` (the switch as the question started), `protected`
(from the run's own log) and `names_read` (how often a shared name was reviewed). The file's `meta` counts the first two.
`scripts/era2_step13_harm.py compare` stops when a row of either arm ran without the lists, or a logged run had the
protection in the wrong state for its arm.

**The command,** with `off_rN` or `on_rN` as the name and `ARIADNE_UNTRUSTED_WRAP` as `0` or `1`:

```bash
python scripts/era2_step11.py run --out <dir> --name on_r1 --repeat 1 --arm loop --shared-names on \
  --set docs/evaluation/experiments/agent-loop-2026-12-13-heldout/sets/heldout.json --model qwen40-35b \
  --lookups ladder --thinking on --steps 16 --seconds 600 --stop-rule validator --result-form views --workers {workers}
```

**Also known before the runs:** the shipped rule U7, applied to the saved calls of EXP-2026-12-009's five primary runs,
refuses 29 of 12,331 calls, in 25 of 2,020 runs, 8 of which had ended right. Those runs had no shared-name lists and no
protection, and the model was not asked what it would do after a refusal. So this is neither a forecast of the cost nor
an upper limit on it.

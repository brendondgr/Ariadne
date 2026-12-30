# PROTOCOL — EXP-2026-12-027 Era 2, before Step 15: do four repairs end silent runs with a reason, without making right answers wrong?

> Written on 2026-12-29, before any run with the model. The repairs and the marks M1, M2, M5 and M6 were approved by the operator that day. M3' and M4' replace two
> marks on a private graph that is on hold; they were written down before the first run.

## Question

A first trial with real questions found that about half of the runs spend all 16 calls and end without a word, and that words standing in an entry's text reach no look-up. Four repairs
answer this (`docs/era-2-expansion/agent-loop.md`, T7, T8, X7, X11, X12; `grounding-and-routing.md`, L13):

- **A:** a schema search that finds nothing says that entries were not searched, and names up to five entries for the same words.
- **B:** a look-up without an exact match also gives up to five entries found by their stored text.
- **C:** the last two calls are for the exit only, and a finish may say what was found and what is missing.
- **D:** a person is no longer told which bookkeeping fields were read in part.

Do they work on other graphs, and what do they harm?

## Hypothesis

Nearly every run ends with a reason; at most 5% of the pairs that are rightly silent become wrong; right answers stay right.

## Setup

The loop with its default settings (V11 off), 16 calls and 600 s, Qwen 4.0 35B with thinking high, checked by its server's own data before each start. Old and new are the same commit;
"old" takes away what the repairs added (`data/arms.py`). It gives main's result on every saved look-up, and main's own 209 loop tests pass on it.

## Data

Opened public graphs only: nine new graphs and ATT&CK in two shapes (EXP-2026-12-020, EXP-2026-12-021), and seven opened tuning questions on the live ATT&CK and CAPEC. All have been seen. **This shows whether
the repairs work and what they harm, not how good Ariadne is.** The list was fixed by `data/choose.py` (seed 20261229) and is `data/chosen.json`: 437 pairs of question and database.

| Group | Pairs | What they are |
|---|---|---|
| silent | 188 | the question asks for what the graph does not hold (101) or the tools cannot work out (87), and the saved run rightly gave no answer |
| spent | 101 | the saved run spent all 16 steps; 8 have no known answer, because their question was replaced later |
| touched | 100 | the saved run was right, and holds a look-up that A or B changes or 15 calls and more; 93 are all there are, 7 are tuning questions |
| untouched | 100 | right, and none of that |

A pair can be in several groups. 437 pairs, 3 rounds, old and new: 2,622 runs.

## Metrics

"In most rounds" is at least 2 of 3. Right is right by the scoring rules of EXP-2026-12-020.

| Mark | Check | Pass mark |
|---|---|---|
| M1 | replay of all saved look-ups, no model | today's results stay, unchanged and first; nothing differs where A and B are silent |
| M2 | first look-up on the graph with 581,306 entries | at most 1.5 times today's time |
| M3' | silent pairs | of those silent in most old rounds at most 5% are wrong in most new rounds, over all pairs and over the 101 alone |
| M4' | spent pairs | at most 10% of the new replies end without a reason; right replies are not fewer than with the old code |
| M5 | touched and untouched pairs | touched: at most 2 more pairs lost than won; untouched: two-sided sign test, p at least 0.05 |
| M6 | invented graph on both databases, and the full test suite | each repair does its part, and the old code fails; the two known failures only |

- **Wrong (M3')** is an answer to a question of the 101; an answer to one of the 87 that the rule of the graph protocol calls wrong (what it leaves open is read); and a reply without a full answer that still
  offers something as the answer or says something false.
- **Without a reason (M4')** is a reply in which the model never used an exit. The sentence that the code then writes does not count as a reason.
- Also reported: single replies that turn from silent to wrong, beside the same count for old against old, because the same code gives another ending now and then.

## Baselines

The same pairs with the old code, in the same session.

## Procedure

1. A small proof, not counted: one round of up to four pairs of each group from two graphs (`--small`). It checks the machinery and whether the repairs do anything at all.
2. The full test. The arms follow each other and the one that goes first alternates. No commit and no change of code meanwhile.
3. `data/score.py`, then one reader who is given the replies in mixed order without their arm, then `data/read_live.py`.

## What would falsify this

Any mark missed. Then the cause is looked for, A to D may be run apart, and the result is reported. The repairs are not adjusted.

## Deviations

1. **After the first small proof and before the full test, X12 was corrected.** In 3 of the 8 runs that ended in the last two calls without an answer to give, a finish that said so was refused or not seen for
   its form: an entry's identifier in the place of a set's handle, a count in `values`, and the right text sent without a call. Handles that are no set and `values` are now left out, since neither reaches the caller,
   and the text counts without a call. What is said is checked as before. The small proof is then repeated. No mark and no question changed.
2. **The full test was stopped in its first graphs and started again, before any of its results was read.** The study of Step 15 runs other tools through the same loop, so the message of the last two calls has to fit "results" as well
   as "sets", and the rule may not depend on Ariadne's own checker. The message was reworded, the code of C stands in the loop alone, and the small proof was repeated. The stopped runs are kept apart and not counted. No mark and no question changed.


## Amendment 2 — the model's closing words stay in the log (2026-12-29, written before any of its runs)

The full test missed M3', mainly because the closing texts of repair C hold false statements (RESULTS.md). The operator decided to keep only the safe part of C and accepted that the 101 may stay just
over their limit, at 5 of 90.

**The change.** The last two calls stay reserved for the exit, with the same message to the model. When the model says there that it has no full answer, the caller gets "I did not find a full answer." and the sentence about what the
run looked at, both written by code. The model's text and the sets it cites go to the run's log as an `unchecked_text` event and into no field of the envelope. Its identifiers are no longer checked, since
nobody gets them. A, B and D do not change.

**Checks.**

1. *Recount, no model* (`data/recount.py`). Every saved new run of the full test with such a closing reply is cut before that reply, and today's loop closes it again. All other replies stay. A run closes rightly
   if the envelope holds nothing but words written by code and the log holds the model's text once, whole and labelled. Pass: all runs. The marks M3', M4' and M5 are then read from the recounted replies with their old limits. The coordinator's
   recount from the saved scores is known before: 8 of 170, and 5 of 90 for the 101. So this is no new test of M3'; it shows that the built code gives what was decided on.
2. *Small proof with the model*: one round, old and new, of the nine spent pairs with at least two false closing texts and of eight controls that were right, four touched and four untouched (`data/pairs-proof4.json`). Pass: every closing reply is closed as in check 1; the
   controls show no new fault.
3. *A live pass, old against new.* Its size and what is read from it are written here before it starts, because of the forecast below.
4. The full test suite: the two known failures only.

**Forecast for check 3, made before it** (`data/forecast.py`). With the 188 silent pairs asked three times again, chance alone moves M3' a good deal. The old code against itself would be over 5% in 36% to 65% of the draws, and the new code with the safe part in
about 90%, with 7% on average, although the recount gives 4.7%. The reason: a pair counts as turned when two of three replies change, and many pairs are wrong now and then with either code.

**Written after checks 1 and 2 and before the first run of check 3.** Check 1 passed: all 158 closing replies are closed as X12 says; read from them, M3' is 8 of 170 and 5 of 90 for the 101, M4' 6 of 303 without a
reason and 38 right replies against 24, M5 1 lost and 6 won of the touched pairs and none of the untouched. Check 2 passed: 6 of 6 closing replies, and all eight controls right with the new code.

Check 3, the live pass:

- **Size:** the 237 silent and spent pairs, 3 rounds, old and new: 1,422 runs.
- **Limits:** (1) every closing reply holds only words written by code, and the log holds the model's text whole and labelled; (2) M4' with its old limits, at most 10% of the new replies to the spent pairs without a reason and right
  replies not fewer than with the old code. Both by `data/closings.py`.
- **M5** is read from the recount, because its pairs are not in the live pass.
- **M3': the rule is open and will be set by the operator.** No M3' figure is computed or looked at before the rule is written here. Until then no count of wrong or silent replies by arm is printed.
- **Reading:** one blind reader as before, without the arms, reads what the fixed rule leaves open and 145 other replies without an answer of both arms (`data/reader_packet.py OUT --safe`, seed 20261229). The key stays closed until the rule is written.
  The closing replies are not read, because no word of the model is in them.

**The rule for M3', written on 2026-12-29 after the live pass and the blind reading, and before the key was opened.** The operator chose to count both directions (control board, s15-61). Checks 1, 2 and 4 and M4' were known by then;
no figure of M3' was.

- **Turned wrong:** silent in most old rounds and wrong in most new rounds. **Turned back:** wrong in most old rounds and silent in most new rounds. Silent and wrong are defined as in `data/read_live.py`, over all 188 silent pairs.
- **Pass:** not more pairs turned wrong than back, or the two-sided sign test gives p of at least 0.05. **Fail:** more turned wrong than back, and p below 0.05. Then the work stops, with no further version.
- **Reported beside it, without a limit:** the one-way share against the old 5%, the same counts for the 101 alone, the wrong replies by arm, and the forecast.
- A pass cannot rule out a small difference between old and new.

Computed by `data/both_ways.py`, which was committed together with this rule.

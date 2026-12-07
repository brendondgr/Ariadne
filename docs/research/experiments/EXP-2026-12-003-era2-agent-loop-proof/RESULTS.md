# RESULTS — EXP-2026-12-003 Era 2 Step 11 Phase G: the agent loop driven by a model on 119 open questions, and the configuration chosen

## 1. Headline

**Driven by a model, the loop ended every one of 2,499 question runs in a valid envelope, with no
harness error and no dropped connection, and lost no control question to a harness fault.** The
configuration chosen for Phase H by the rule fixed beforehand is **thinking off, step cap 6**. The
cap of 6 lowers confidently wrong answers (ladder look-up: 33.0 to 24.5 of 119, mean of two
repeats) by ending long runs without an answer, and costs right answers (55.0 to 45.5). Thinking
on changes neither count beyond the spread between repeats and more than doubles the tokens
written.

## 2. Results table

From `data/metrics.json`. 119 questions per run. Qwen 3.8 27B rows are the mean of two repeats,
with both repeats in brackets where the rule reads them. "Confidently wrong" is wrong + answered
when the graph holds nothing + answered for both entities of a shared name.

**Qwen 3.8 27B, eight configurations (16 runs)**

| Look-up | Thinking | Cap | Right | Right exit | Confidently wrong | Exit by budget | No answer | Controls right (of 35) | Model calls | Tokens written |
|---|---|---|---|---|---|---|---|---|---|---|
| ladder | off | 6 | 45.5 (46, 45) | 24.0 | 24.5 (23, 26) | 11.5 | 11.5 | 22.5 | 4.24 | 39,852 |
| ladder | off | 12 | 55.0 (55, 55) | 24.5 | 33.0 (32, 34) | 3.5 | 1.0 | 25.5 | 4.77 | 48,948 |
| ladder | on | 6 | 44.0 (45, 43) | 23.5 | 22.5 (22, 23) | 11.5 | 15.0 | 21.5 | 4.36 | 94,755 |
| ladder | on | 12 | 55.0 (54, 56) | 23.0 | 29.0 (32, 26) | 4.5 | 3.5 | 25.5 | 4.84 | 112,042 |
| today's | off | 6 | 42.0 (42, 42) | 16.5 | 14.5 (14, 15) | 28.5 | 16.5 | 20.0 | 4.72 | 37,313 |
| today's | off | 12 | 49.0 (50, 48) | 34.5 | 23.5 (23, 24) | 2.5 | 8.5 | 23.0 | 5.84 | 53,168 |
| today's | on | 6 | 38.0 (38, 38) | 13.0 | 16.0 (17, 15) | 30.0 | 21.0 | 18.5 | 4.80 | 90,110 |
| today's | on | 12 | 50.0 (50, 50) | 28.5 | 24.5 (23, 26) | 6.5 | 8.5 | 24.0 | 6.14 | 123,068 |

"One reading right" (1 to 4 per run) completes each row to 119.

**The configuration, by the rule (confidently wrong first, then right answers, then steps)**

| Step | Reading |
|---|---|
| Confidently wrong, both look-ups added | cap 6: 39.0 (thinking off), 38.5 (on). Cap 12: 56.5 (off), 53.5 (on). The cap of 6 wins. |
| Thinking, at the cap of 6 | 39.0 against 38.5 is half a question in 238, inside the spread between repeats (up to 3). The look-ups disagree on the sign (ladder 24.5 against 22.5; today's 14.5 against 16.0). Taken as a tie. |
| Right answers, at the cap of 6 | thinking off 87.5, on 82.0, both look-ups added. Thinking off wins. |
| **Chosen** | **thinking off, step cap 6**, for both look-ups |

**What the cap of 6 does (thinking off, the cap of 12 runs split by length, both repeats added)**

| Look-up | Model calls | Right or right exit | Confidently wrong | No answer |
|---|---|---|---|---|
| ladder | 6 or fewer | 144 | 50 | 1 |
| ladder | more than 6 | 19 | 16 | 8 |
| today's | 6 or fewer | 119 | 26 | 6 |
| today's | more than 6 | 50 | 21 | 16 |

**The checks**

| Check | Bar | Result | Verdict |
|---|---|---|---|
| Load probe, 32 workers, Qwen 3.8 27B | 0 rate-limit errors, model-less ≤ 1% | 119 questions in 318 s; 0 errors; 0 model-less | pass |
| Every run ends in a valid envelope | 100% | 2,499 of 2,499 (21 runs of 119); 0 harness errors | pass |
| Controls | none lost to a harness fault; each loss labelled | 18 distinct control questions lost at least once in the 16 Qwen runs; every loss is the model's (§ 4) | pass |
| No run exceeds its budget silently | every cap or clock exit says so | every row that ended on the step cap or the clock carries that reason | pass |
| Configuration chosen | by the rule, before Phase H | thinking off, cap 6 | done |

**Model-less rows** (status `error`): Qwen 3.8 27B 0 to 3 of 119 per run (15 in 16 runs). Each is
a reply fault the loop stopped and named (the model repeated itself, an empty reply, or a reply cut
at the token cap); none is a dropped connection.

**Gemma 4 31B (one run each; it has no thinking control)**

| Look-up | Cap | Right | Right exit | Confidently wrong | Exit by budget | No answer | Controls right (of 35) | Model-less |
|---|---|---|---|---|---|---|---|---|
| ladder | 12 | 45 | 19 | 22 | 17 | 16 | 26 | 1 |
| today's | 12 | 37 | 20 | 17 | 3 | 41 | 18 | 24 |
| ladder | 6 | 27 | 8 | 10 | 41 | 33 | 15 | 0 |
| today's | 6 | 28 | 11 | 6 | 22 | 51 | 13 | 22 |

At the chosen cap of 6 Gemma 4 31B runs out of steps on 48 and 43 of 119 questions (it makes
about 6.4 model calls a question at the cap of 12, against 4.8 for Qwen 3.8 27B), and with the
ladder 18 runs also hit the 600 s clock at either cap.

**Prompt size, as each server reports it:** first call about 6,980 tokens (CAPEC) to 8,800
(ATT&CK) on Qwen 3.8 27B, largest call 21,284; about 1,960 to 2,080 on Gemma 4 31B, largest
13,120. The two counts are not comparable (ISSUES.md).

**Amendment, 2026-12-06: step caps 8 and 16, and the maintainer's decision**

After the table above the maintainer asked for a cap of 8 or 16, the higher the better. Both were
run on the same 119 questions (Qwen 3.8 27B thinking off, two repeats; Gemma 4 31B at 16 once).
10 more runs, 1,190 question runs, all valid envelopes, 0 harness errors.

| Model | Look-up | Cap | Right | Right exit | Confidently wrong | Exit by budget | No answer | Model-less |
|---|---|---|---|---|---|---|---|---|
| Qwen 3.8 27B | ladder | 8 | 48.5 (48, 49) | 25.5 | 31.0 (32, 30) | 4.5 | 7.5 | 0 |
| Qwen 3.8 27B | ladder | 16 | 55.0 (55, 55) | 25.5 | 34.0 (34, 34) | 2.0 | 0.5 | 0.5 |
| Qwen 3.8 27B | today's | 8 | 43.5 (43, 44) | 25.0 | 20.5 (20, 21) | 14.5 | 14.5 | 0.5 |
| Qwen 3.8 27B | today's | 16 | 51.0 (51, 51) | 35.0 | 24.0 (24, 24) | 1.5 | 6.5 | 0.5 |
| Gemma 4 31B | ladder | 16 | 44 | 27 | 30 | 4 | 14 | 1 |
| Gemma 4 31B | today's | 16 | 39 | 22 | 15 | 1 | 41 | 25 |

A cap of 16 gives Qwen 3.8 27B what 12 gave (55 right with the ladder, 33 to 34 confidently
wrong): almost no run needs more than 12 calls. **The configuration for Phase H is thinking off,
step cap 16, by the maintainer's decision; it replaces the rule's pick of 6.** The rule's reading
(fewest confidently wrong first) still favours a low cap and is kept on record above.

## 3. Figures

None.

## 4. Interpretation

- **The harness holds under a model.** No harness error in 2,499 runs, no rate-limit error at 32
  workers, and every budget exit is named.
- **Control losses are the model's.** The same few questions lose in every run. Four are
  questions whose link does not exist in the graph: the model answers with a longer path or the
  opposite direction (60 of the losses). Two ask for techniques on a platform: the model expands
  to techniques and leaves out sub-techniques, so its set is short (32 losses, wrong in all 16
  runs). The rest are two-graph and three-hop questions that run out of steps. The validator
  cannot see any of these: each answer is inside the sets it cites.
- **The validator does its part.** In the 16 Qwen 3.8 27B runs it refused 380 finishes: 343 for
  an id or value outside the cited sets (V4), 36 for an empty set cited as an answer (V3), 1 for
  the wrong kind (V5). Of the 338 question runs with a refusal, 240 went on to an accepted answer.
- **Thinking buys nothing here.** Right answers and confidently wrong answers move by less than
  the spread between repeats, the tokens written more than double, and the thinking runs are the
  only Qwen 3.8 27B runs that hit the clock (2 to 8 of 119).
- **The step cap is a dial, not a fix.** Runs longer than 6 model calls are right about half the
  time or less (ladder: 19 good, 16 confidently wrong, 8 no answer). Ending them removes wrong
  answers and right ones together.
- **Today's look-up exits more and answers less** than the ladder: fewer confidently wrong (23.5
  against 33.0 at the cap of 12), fewer right (49.0 against 55.0). With the ladder the model
  answers for both entities of a shared name 7 to 9 times a run; with today's look-up 0 or 1.

## 5. Threats to validity

- 119 open questions chosen for this proof, part of them because an earlier arm lost them. The
  counts are not rates for any population.
- Two repeats per configuration. Differences under about 3 questions are inside the spread.
- The scoring was changed once after reading the runs (ISSUES.md); the final scoring was applied
  to every run.
- The configuration was chosen on these questions and one model. Gemma 4 31B ran it once, and the
  cap of 6 suits it badly: right answers fall from 45 to 27 with the ladder.
- "Right" is an exact set. A set that is right but short by sub-techniques counts as wrong.
- Wall time was taken with two models sharing a relay and is not used.

## 6. What surprised us

- A lower step cap lowered confidently wrong answers more than anything else tried, including
  thinking and a prompt rule.
- Gemma 4 31B repeated itself on 23 of 119 questions with today's look-up at the cap of 12 (20 at
  the cap of 6) and on at most 1 with the ladder.
- The cap chosen on Qwen 3.8 27B costs Gemma 4 31B 18 of its 45 right answers.
- The two servers report prompt sizes a factor of four apart for the same prompt.

## 7. Follow-ups

- Phase H runs the chosen configuration; the cost of the cap of 6 in right answers is put to the
  maintainer first.
- The two platform questions point at a tool or prompt gap (a kind and its sub-kind), to be read
  again after Phase H and not fixed on the proof set.
- Explain the prompt-size difference between the servers before any token-cost comparison.

## 8. Reproduction

PROTOCOL.md § Procedure. The figures: `data/metrics.json`, built from the `*.scored.json` files
listed in `data/POINTERS.md`.

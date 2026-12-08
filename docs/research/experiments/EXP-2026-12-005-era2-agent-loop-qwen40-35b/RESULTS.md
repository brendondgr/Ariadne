# RESULTS — EXP-2026-12-005 Era 2 Step 11: the agent loop on the open sets with Qwen 4.0 35B, against Qwen 3.8 27B (EXP-2026-12-004)

## 1. Headline

**Qwen 4.0 35B matches Qwen 3.8 27B on dev and is better on the tuning banks, in under half the
wall time.** Loop alone with the ladder on dev: 172.6 of 207 exact and 25.8 of 284 confidently
wrong (Qwen 3.8 27B: 173.0 and 26.2). On the tuning banks: 352.3 of 384 exact with the ladder
(339.0) and 305.0 with today's look-up (245.3). It is worse at one thing: on questions the graph
holds nothing for, it exits 10.3 of 25 times with the right status where Qwen 3.8 27B did 22.

## 2. Results table

From `data/metrics.json`. Means over repeats (5 on dev and over-cap, 3 on the tuning banks), range
in brackets. Qwen 3.8 27B columns are EXP-2026-12-004's, taken with thinking off at 32 workers.
77 sittings, 20,041 question runs, 0 harness errors, no question ended on the 600 s clock.

**Dev (284 questions, 207 with gold), loop alone**

| Look-up | Model, thinking | Bank coverage | Exact | Confidently wrong | Exact of answers given | Model calls | Tokens written |
|---|---|---|---|---|---|---|---|
| ladder | Qwen 4.0 35B, high | 0.8711 | 172.6 (171–174) | 25.8 (24–27) | 0.8428 | 5.58 | 212,928 |
| ladder | Qwen 4.0 35B, off | 0.8705 | 168.8 (165–171) | 28.2 (27–30) | 0.8250 | 5.74 | 143,836 |
| ladder | Qwen 3.8 27B, off | 0.8762 | 173.0 (172–175) | 26.2 (26–27) | 0.8456 | 4.77 | 115,209 |
| today's | Qwen 4.0 35B, high | 0.8096 | 165.6 (162–169) | 24.8 (24–27) | 0.8255 | 6.49 | 252,640 |
| today's | Qwen 4.0 35B, off | 0.7969 | 161.0 (158–163) | 25.2 (23–29) | 0.8148 | 6.18 | 144,844 |
| today's | Qwen 3.8 27B, off | 0.7930 | 165.6 | 20.6 (20–22) | 0.8457 | 5.11 | 117,581 |

**Dev, stop rules and the fast path (Qwen 4.0 35B thinking high; Qwen 3.8 27B in brackets)**

| Arm | Look-up | Exact | Confidently wrong |
|---|---|---|---|
| stop rule `model` | ladder | 167.2 (161.0) | 32.4 (37.4) |
| stop rule `validator` (the main setting) | ladder | 172.6 (173.0) | 25.8 (26.2) |
| stop rule `validator+decision` | ladder | 173.2 (170.2) | 19.4 (22.6) |
| stop rule `model` | today's | 160.8 (152.8) | 33.6 (37.0) |
| stop rule `validator` | today's | 165.6 (165.6) | 24.8 (20.6) |
| stop rule `validator+decision` | today's | 169.8 (162.4) | 18.6 (18.2) |
| fast path then loop | ladder | 83.2 (83.0) | 119.0 (118.0) |
| fast path then loop | today's | 83.8 (84.4) | 116.4 (115.0) |

**Tuning banks (433 questions, 384 with gold)**

| Arm | Look-up | Exact | Confidently wrong | Exact of answers given |
|---|---|---|---|---|
| loop alone | ladder | 352.3 (339.0) | 27.7 (33.7) | 0.9680 (0.9305) |
| loop alone | today's | 305.0 (245.3) | 27.0 (29.0) | 0.9552 (0.9053) |
| fast path then loop | ladder | 176.0 (169.7) | 212.7 (215.0) | 0.4818 (0.4644) |
| fast path then loop | today's | 162.3 (156.0) | 210.3 (212.7) | 0.4586 (0.4436) |

**Tuning banks, the 49 exit questions, loop alone with the ladder (mean of 3 repeats)**

| Exit kind | n | Ended in the exact status | Answered | Ended on the step cap or clock |
|---|---|---|---|---|
| two entities share the name | 11 | 0 (0) | 11 (11) | 0 (0) |
| the graph holds nothing | 25 | 10.3 (22.0) | 13.7 (3.0) | 2.0 (0.7) |
| out of coverage | 13 | 4.7 (4.3) | 3.7 (6.7) | 4.3 (2.0) |

Share of exit questions ending in the exact status: 0.3061 (0.5373).

**Over-cap lists (43 questions, ladder)**

| Result form | Complete lists | Answer recall |
|---|---|---|
| views | 15.8 (16.0) | 0.7017 (0.6961) |
| rows | 0.6 (1.0) | 0.3024 (0.2578) |
| rows_labelled | 1.4 (1.0) | 0.2923 (0.2565) |

**Speed and faults.** A dev sitting of the loop took 2.8 to 4.1 minutes at 64 workers (8 to 28
minutes for Qwen 3.8 27B at 32 on a relay then shared). Per question, loop p50 23.7 s and p95
80.1 s (ladder, dev). Model-less rows: at most 1 of 284 on dev and 3 of 433 on the tuning banks.
Two over-cap sittings of the `rows_labelled` form had 2 and 3 of 43 (ISSUES.md).

## 3. Figures

None.

## 4. Interpretation

- **On dev the two models are the same within the spread.** Exact answers, confidently wrong
  answers and exactness of the answers given differ by less than the range between repeats with
  the ladder.
- **On the tuning banks Qwen 4.0 35B is clearly better,** most of all with today's look-up
  (+59.7 exact). The gain is in grounding and relation-choice questions, which are most of that
  set.
- **Thinking at high buys a little here.** Against thinking off on the same model: +3.8 and +4.6
  exact, 2.4 and 0.4 fewer confidently wrong, for about 1.5 times the tokens written. In Phase G
  (EXP-2026-12-003) thinking bought Qwen 3.8 27B nothing.
- **It answers where it should exit.** On "the graph holds nothing" questions it answered 13.7 of
  25 (Qwen 3.8 27B: 3.0). It never asks which entity is meant when two share a name, like its
  predecessor.
- **The validator and the decision model help it more.** `validator+decision` gives the fewest
  confidently wrong on both look-ups (19.4, 18.6) at no cost in exact answers.
- **Fast path then loop is unchanged,** as expected: the fast path keeps 223 of 284 dev questions
  and the model never sees them.
- P2 of EXP-2026-12-004 (0.90 of dev answers exact) is not met by this model either (0.8428).

## 5. Threats to validity

- Open sets, already used to develop the loop. No held-out figure.
- The comparison mixes model, thinking level and worker count. Only the thinking-off arm isolates
  the model, and there Qwen 4.0 35B is 4.2 exact answers below Qwen 3.8 27B with the ladder.
- The two models were run a day apart on different relay setups. Wall times are not comparable.
- The model's name and size are the operator's word; the registry check proves only that the
  same tokenizer and chat template answered every sitting.
- No protocol bound was set; nothing here is a tested prediction.

## 6. What surprised us

- The new model is no better on dev and much better on the tuning banks with today's look-up.
- It makes more model calls per question (5.58 against 4.77) and still finishes sooner.
- Its exits got worse while its answers got better.

## 7. Follow-ups

- Why it answers "the graph holds nothing" questions: read the 13.7 answered rows.
- Whether `validator+decision` should be the main stop rule for this model.
- Which model serves the held-out run is the maintainer's decision.

## 8. Reproduction

PROTOCOL.md § Procedure. Figures: `data/metrics.json`, built by
`docs/evaluation/experiments/agent-loop-2026-12-07-qwen40/build_metrics.py` from the files in
`data/POINTERS.md`.

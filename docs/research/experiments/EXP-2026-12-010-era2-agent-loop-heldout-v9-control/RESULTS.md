# RESULTS — EXP-2026-12-010 Era 2 Step 11: rule V9 off against on over the opened held-out set

## 1. Headline

**On the held-out set V9 costs 2.8 exact answers of 359 (321.8 off, 319.0 on; the runs overlap)
and buys 7.8 more nothing-in-graph exits in the exact status of 23 and 7.4 fewer confidently
wrong answers of 404.** P1 to P3 came out as predicted. P4 did not: over twenty repeats the three
tuning questions that looked lost to V9 are right 44 times of 60 without it and 42 with it, and
V9 never fired on them.

## 2. Results table

From `data/metrics.json`. One commit (dc0a8f33), one night, Qwen 4.0 35B, ladder, loop alone.
52 runs, 4,968 question runs, 0 harness errors, no run over 1% model-less rows.

Part A, the held-out set (404; 359 with gold), five interleaved repeats an arm:

| | V9 off | V9 on |
|---|---|---|
| Exact, by run | 325, 325, 318, 319, 322 | 319, 315, 322, 317, 322 |
| Exact, mean (sd) | 321.8 (2.9) | 319.0 (2.8) |
| Confidently wrong, by run | 35, 31, 31, 39, 35 | 24, 29, 35, 24, 22 |
| Confidently wrong, mean | 34.2 | 26.8 |
| Exact of answers given | 0.9493 | 0.9438 |
| Step-cap exits | 21.0 | 21.8 |
| Nothing-in-graph exits in the exact status (of 23) | 9.6 | 17.4 |
| All exits in the exact status (of 45) | 0.3111 | 0.4622 |
| V9 fired, five runs | 0 | 49, seven of them on a question with an answer |

Beside it: EXP-2026-12-009's five V9-on runs the day before, 320.0 exact and 24.4 confidently wrong.

Part B, three tuning questions, twenty repeats an arm (runs right of 20):

| Question | V9 off | V9 on | V9 fired |
|---|---|---|---|
| CG-4fe4c23f1734 (reworded name) | 9 | 6 | 0 |
| CG-2142fff049b3 (description) | 18 | 17 | 0 |
| CG-aa0f236aa1ef (paraphrased schema) | 17 | 19 | 0 |
| Total of 60 | 44 | 42 | 0 |

Part C, loop with `validator+decision` and today's look-up, repeats 4 and 5: 282 and 277 exact,
15 and 15 confidently wrong, 0 decision-log errors in 630 decisions. With EXP-2026-12-009's
repeats 1 to 3 (296, 288, 287) the five-repeat mean is 286.0, against 280.6 for the loop alone.

## 3. Figures

None.

## 4. Interpretation

The trade V9 makes on the tuning banks is the same in kind on the held-out set and smaller on
the cost side: 2.8 of 359 against 5.6 of 384. The per-run ranges of the two arms overlap (318 to
325 against 315 to 322), so five repeats do not separate them on exact answers; they do separate
them on confidently wrong answers in four runs of five and on nothing-in-graph exits.

The probe removes the three questions as evidence of a mechanism. EXP-2026-12-008 read one of
them as 7 of 8 right without V9 and 0 of 8 with it; at twenty repeats it is 9 against 6, on a
question the loop gets right under half the time either way. V9 did not fire on any of the 120
probe runs, and the most common first tool call is the same in both arms for two of the three.
What EXP-2026-12-008 called an unexplained mechanism is, for these questions, run-to-run
variation. Whether a real cost of 3 to 6 answers remains is not settled by five repeats.

No claim in `../../CLAIMS.md` is moved.

## 5. Threats to validity

- The held-out set had been read once; nothing was changed in between, but this is not a sealed
  measurement.
- Five repeats an arm; the exact-answer difference is about one standard deviation of a run.
- V9-on run 3 has 35 confidently wrong answers against 22 to 29 in the other four; not examined.
- The probe covers three questions chosen because they lost most, which is selection on noise by
  construction; it speaks to those questions, not to the whole 5.6.
- One model, no seed.

## 6. What surprised us

That the most consistently lost question was not lost: 0 of 8 became 6 of 20.

## 7. Follow-ups

- V9 fired on seven question-runs with an answer in five held-out runs (one in five on the tuning
  banks). Which questions, and whether the answer it replaced was right, is not examined here.
- A larger repeat count (or a paired per-question test) would be needed to say whether the 2.8
  is above zero.

## 8. Reproduction

```bash
uv run python scripts/era2_step11_h.py queue --file docs/evaluation/experiments/agent-loop-2026-12-14-heldout-v9/queue.txt --status docs/evaluation/experiments/agent-loop-2026-12-14-heldout-v9/queue.status
for a in decision off on; do uv run python scripts/era2_step11_h.py score --out docs/evaluation/experiments/agent-loop-2026-12-14-heldout-v9/$a --sets docs/evaluation/experiments/agent-loop-2026-12-13-heldout/sets; uv run python scripts/era2_step11_h.py agg --out docs/evaluation/experiments/agent-loop-2026-12-14-heldout-v9/$a; done
for a in probe_off probe_on; do uv run python scripts/era2_step11_h.py score --out docs/evaluation/experiments/agent-loop-2026-12-14-heldout-v9/$a --sets docs/evaluation/experiments/agent-loop-2026-12-06/phase_h/sets; done
uv run python docs/evaluation/experiments/agent-loop-2026-12-14-heldout-v9/build_metrics.py
```

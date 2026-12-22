# RESULTS — EXP-2026-12-012 Era 2 Step 11: Qwen 3.8 27B with thinking on, on the opened held-out set

## 1. Headline

**With thinking on, Qwen 3.8 27B gives an exact answer to 316.0 of the 359 answerable held-out
questions (0.8802; 311.8 with thinking off) and is confidently wrong on 28.4 of all 404 (0.0703;
40.0 with thinking off).** 0.9191 of the answers it gives are exact, above 0.90 in each of the
five runs (0.8970 with thinking off). P1, P2 and P3 came out as predicted. P4 did not: step-cap
exits are 1.6, the same as with thinking off.

## 2. Results table

From `data/metrics.json`. The card-sonnet held-out set (404; 359 with gold), loop alone, ladder
look-up, V9 on, one commit (94fed0a7). 5 runs, 2,020 question runs, 0 harness errors, 2 to 5
model-less rows a run.

| | Qwen 3.8 27B, thinking on | Qwen 3.8 27B, thinking off (EXP-2026-12-011) | Qwen 4.0 35B, thinking high (EXP-2026-12-009) |
|---|---|---|---|
| Exact, by run (of 359) | 316, 317, 314, 316, 317 | 313, 313, 310, 311, 312 | 322, 320, 320, 318, 320 |
| Exact, mean | 316.0 | 311.8 | 320.0 |
| Exact, of answerable | 0.8802 | 0.8685 | 0.8914 |
| Confidently wrong, by run (of 404) | 28, 31, 32, 26, 25 | mean 40.0 | mean 24.4 |
| Confidently wrong, mean | 28.4 | 40.0 | 24.4 |
| Exact, of answers given | 0.9191 (0.9128 to 0.9242) | 0.8970 | 0.9473 |
| Exits in the exact status (of 45) | 0.5689 | 0.5022 | 0.4978 |
| Step-cap exits | 1.6 | 1.6 | 21.2 |
| Model calls a question | 4.1 | 3.9 | 5.7 |
| Model-less rows a run | 3.2 | 1.0 | |

| | Prediction | Value | |
|---|---|---|---|
| P1 exact answers | within 6 of 311.8 | 316.0 (+4.2) | as predicted |
| P2 confidently wrong | below 40.0 | 28.4 | as predicted |
| P3 exact, of answers given | above 0.8970 | 0.9191 | as predicted |
| P4 step-cap exits | above 1.6 | 1.6 | not as predicted |

Share of the gap to Qwen 4.0 35B: exact answers, 8.2 apart with thinking off, 4.0 apart with it
on. Confidently wrong, 15.6 apart with thinking off, 4.0 apart with it on.

By part, thinking on against thinking off (mean exact of n; mean confidently wrong): identifier
63.0 of 63; 0.0 (63.0; 0.0). Name 63.0 of 63; 0.0 (63.0; 0.0). Reworded name 45.0 of 63; 4.4
(45.4; 7.4). Description 42.4 of 54; 7.6 (37.4; 7.8). Paraphrased schema 54.0 of 63; 3.6 (54.0;
4.0). Synonym relation 48.6 of 53; 1.4 (49.0; 3.0). Nothing-in-graph exits 20.2 of 23 in the
exact status; 2.8 (19.0; 3.0). Ambiguous 0.0 of 11; 4.6 (0.0; 7.8). Out of coverage 5.8 of 11;
4.0 (3.6; 7.0).

## 3. Figures

None.

## 4. Interpretation

About half of the exact-answer gap between the two configurations in EXP-2026-12-011, and about
three quarters of the confidently-wrong gap, was the thinking setting and not the model. With
thinking on, Qwen 3.8 27B is 4.0 exact answers and 4.0 confidently wrong answers behind Qwen 4.0
35B, and its answers-given share is above 0.90.

The exact-answer gain is in one part: questions that describe an entity (37.4 to 42.4 of 54).
The safety gain is spread: fewer wrong answers on reworded names, ambiguous and out-of-coverage
questions. Ambiguous questions are still never flagged.

No claim in `../../CLAIMS.md` is moved. D-043's gate reading stays a reading for Qwen 4.0 35B.

## 5. Threats to validity

- The thinking-off arm ran eight days earlier (2026-12-14), not back to back. The loop code is
  the same; the model server was restarted in between.
- Thinking levels still differ: `medium` here, `high` for Qwen 4.0 35B. Each is the registry's
  level for its model.
- The held-out set had been read three times before; nothing in the loop was changed in response.
- One day, no seed, one arm.

## 6. What surprised us

Thinking did not make the model run out of steps more often. It did make it repeat itself: 2 to
5 questions a run end with no answer because the reply looped twice (1.0 a run with thinking
off). Runs took about 19 minutes each against about 10.

## 7. Follow-ups

- A third, unrelated model family remains open.
- Qwen 3.8 27B at a higher thinking level was not tried.

## 8. Reproduction

```bash
uv run python scripts/era2_step11_h.py queue --file docs/evaluation/experiments/agent-loop-2026-12-22-heldout-qwen38-thinking/queue.txt --status docs/evaluation/experiments/agent-loop-2026-12-22-heldout-qwen38-thinking/queue.status
uv run python scripts/era2_step11_h.py score --out docs/evaluation/experiments/agent-loop-2026-12-22-heldout-qwen38-thinking/loop --sets docs/evaluation/experiments/agent-loop-2026-12-13-heldout/sets
uv run python scripts/era2_step11_h.py agg --out docs/evaluation/experiments/agent-loop-2026-12-22-heldout-qwen38-thinking/loop
uv run python docs/evaluation/experiments/agent-loop-2026-12-22-heldout-qwen38-thinking/build_metrics.py
```

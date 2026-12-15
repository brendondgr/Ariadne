# RESULTS — EXP-2026-12-011 Era 2 Step 11: the loop on the opened held-out set with Qwen 3.8 27B

## 1. Headline

**With Qwen 3.8 27B (thinking off) the loop gives an exact answer to 0.8685 of the 359 answerable
held-out questions, 0.0229 below Qwen 4.0 35B's 0.8914, and is confidently wrong on 0.0990 of all
404 (0.0604).** P1, P2 and P4 came out as predicted. P3 did not: 0.8970 of the answers given are
exact, just under 0.90.

## 2. Results table

From `data/metrics.json`. The card-sonnet held-out set (404; 359 with gold), loop alone, V9 on,
one commit (8e84b3f3). 10 runs, 4,040 question runs, 0 harness errors, at most 1 model-less row a run.

| | Qwen 3.8 27B, ladder | Qwen 3.8 27B, today's | Qwen 4.0 35B, ladder (EXP-2026-12-009) | Qwen 4.0 35B, today's |
|---|---|---|---|---|
| Exact, by run (of 359) | 313, 313, 310, 311, 312 | 234, 233, 235, 235, 232 | 322, 320, 320, 318, 320 | 282, 283, 282, 275, 281 |
| Exact, mean | 311.8 | 233.8 | 320.0 | 280.6 |
| Exact, of answerable | 0.8685 | 0.6513 | 0.8914 | 0.7816 |
| Confidently wrong (of 404) | 40.0 | 38.8 | 24.4 | 21.2 |
| Exact, of answers given | 0.8970 | 0.8534 | 0.9473 | 0.9336 |
| Exits in the exact status (of 45) | 0.5022 | 0.3511 | 0.4978 | 0.4889 |
| Step-cap exits | 1.6 | 9.0 | 21.2 | 51.8 |
| Model calls a question | 3.9 | 5.5 | 5.7 | 7.8 |

| | Prediction | Value | |
|---|---|---|---|
| P1 exact, of answerable | ≥ 0.80, within 0.05 of 0.8914 | 0.8685 (gap 0.0229) | as predicted |
| P2 confidently wrong | ≤ 0.12 | 0.0990 | as predicted |
| P3 exact, of answers given | ≥ 0.90 | 0.8970 | not as predicted |
| P4 ladder above today's | higher | 311.8 against 233.8 | as predicted |

Primary arm by part (mean exact of n; mean confidently wrong): identifier 63.0 of 63; 0.0. Name
63.0 of 63; 0.0. Reworded name 45.4 of 63; 7.4. Description 37.4 of 54; 7.8. Paraphrased schema
54.0 of 63; 4.0. Synonym relation 49.0 of 53; 3.0. Nothing-in-graph exits 19.0 of 23 in the exact
status; 3.0. Ambiguous 0.0 of 11; 7.8. Out of coverage 3.6 of 11; 7.0.

## 3. Figures

None.

## 4. Interpretation

The loop's held-out result is not specific to one model: a smaller model with thinking off is
8.2 exact answers of 359 behind. It is less safe, though: 40.0 confidently wrong against 24.4,
and its answers-given share sits just under the 0.90 gate that D-043 reads as met on Qwen 4.0
35B. The gate reading in D-043 is for Qwen 4.0 35B and does not transfer.

The ladder matters more for the smaller model: 78.0 exact answers (311.8 against 233.8) where
Qwen 4.0 35B gains 39.4. The same weak spots appear with both models: ambiguous questions are
never flagged, and reworded names and descriptions lose the most.

No claim in `../../CLAIMS.md` is moved.

## 5. Threats to validity

- The two models differ in thinking setting (off against high) as well as in size, each as its
  own Step 11 runs set it. This is a second configuration, not a clean model comparison.
- The held-out set had been read twice before; nothing in the loop was changed in response.
- The model-planned and decision-stop arms were not run on this model.
- One day, no seed.

## 6. What surprised us

Qwen 3.8 27B almost never runs out of steps (1.6 step-cap exits against 21.2) and uses fewer
model calls, yet answers wrongly more often: it stops sooner and more confidently.

## 7. Follow-ups

- Qwen 3.8 27B with thinking on, to separate the model from the setting.
- A third, unrelated model family remains open.

## 8. Reproduction

```bash
uv run python scripts/era2_step11_h.py queue --file docs/evaluation/experiments/agent-loop-2026-12-14-heldout-qwen38/queue.txt --status docs/evaluation/experiments/agent-loop-2026-12-14-heldout-qwen38/queue.status
uv run python scripts/era2_step11_h.py score --out docs/evaluation/experiments/agent-loop-2026-12-14-heldout-qwen38/loop --sets docs/evaluation/experiments/agent-loop-2026-12-13-heldout/sets
uv run python scripts/era2_step11_h.py agg --out docs/evaluation/experiments/agent-loop-2026-12-14-heldout-qwen38/loop
uv run python docs/evaluation/experiments/agent-loop-2026-12-14-heldout-qwen38/build_metrics.py
```

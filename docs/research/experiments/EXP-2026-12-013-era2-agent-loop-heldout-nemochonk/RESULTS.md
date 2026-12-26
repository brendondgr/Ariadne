# RESULTS — EXP-2026-12-013 Era 2 Step 11: NemoChonk Nano, thinking on and off, on the opened held-out set

## 1. Headline

**With thinking on, NemoChonk Nano gives an exact answer to 325.6 of the 359 answerable held-out
questions (0.9070) and is confidently wrong on 22.6 of all 404 (0.0559). With thinking off it is
310.0 (0.8635) and 29.6 (0.0733).** Qwen 4.0 35B's recorded figures are 320.0 and 24.4. Thinking
on is better than off by 15.6 exact answers, beyond question-to-question noise. The 5.6 lead over
Qwen 4.0 35B is not: its 95% interval is -3.0 to 14.4. P1, P2 and P3 came out as predicted; P4
did not.

## 2. Results table

From `data/metrics.json`. The card-sonnet held-out set (404; 359 with gold), loop alone, ladder
look-up, V9 on, one commit (0893ab0f). 10 runs, 4,040 question runs, 0 harness errors.

| | NemoChonk Nano, thinking on | NemoChonk Nano, thinking off | Qwen 4.0 35B, thinking high (EXP-2026-12-009) |
|---|---|---|---|
| Exact, by run (of 359) | 329, 326, 327, 320, 326 | 309, 310, 311, 312, 308 | 322, 320, 320, 318, 320 |
| Exact, mean | 325.6 | 310.0 | 320.0 |
| Exact, of answerable | 0.9070 | 0.8635 | 0.8914 |
| Confidently wrong, by run (of 404) | 23, 20, 23, 24, 23 | 29, 31, 29, 28, 31 | 24, 23, 25, 24, 26 |
| Confidently wrong, mean | 22.6 | 29.6 | 24.4 |
| Exact, of answers given | 0.9329 (0.9195 to 0.9427) | 0.8787 (0.8701 to 0.8839) | 0.9473 (0.9440 to 0.9496) |
| Exits in the exact status (of 45) | 0.4756 | 0.3556 | 0.4978 |
| Step-cap exits | 5.6 | 10.4 | 21.2 |
| Rows with no model answer, a run | 8.0 | 0.0 | 2.2 |
| Model calls a question | 4.9 | 4.6 | 5.7 |
| Tokens written a run | 704,816 | 76,672 | 344,711 |
| Seconds a question, median; 95th percentile | 30; 236 | 17; 44 | 52; 316 |

| | Prediction | Value | |
|---|---|---|---|
| P1 thinking on, exact | at least 0.80 | 0.9070 | as predicted |
| P2 exact, on against off | on above off | 325.6 against 310.0 | as predicted |
| P3 confidently wrong, on against off | on below off | 22.6 against 29.6 | as predicted |
| P4 thinking on against Qwen 4.0 35B | below 320.0 | 325.6 | not as predicted |

Question by question (`paired.json`; added after the runs, not pre-registered). Each question's
score is its mean over five runs.

| Difference | Exact answers (95% interval; p) | Confidently wrong (95% interval; p) |
|---|---|---|
| Thinking on minus off | +15.6 (6.2 to 25.6; 0.002) | -7.0 (-15.6 to 1.0; 0.10) |
| Thinking on minus Qwen 4.0 35B | +5.6 (-3.0 to 14.4; 0.23) | -1.8 (-7.6 to 4.2; 0.60) |
| Thinking off minus Qwen 4.0 35B | -10.0 (-22.0 to 1.8; 0.10) | +5.2 (-3.4 to 14.0; 0.25) |

By part: mean exact (for the last three parts, mean decided exits); mean confidently wrong.

| Part (n) | Thinking on | Thinking off | Qwen 4.0 35B |
|---|---|---|---|
| Identifier (63) | 62.0; 0.0 | 59.0; 0.0 | 62.4; 0.0 |
| Name (63) | 62.2; 0.0 | 59.0; 0.0 | 62.6; 0.0 |
| Reworded name (63) | 48.6; 3.8 | 47.0; 4.6 | 44.2; 6.6 |
| Description (54) | 46.2; 2.0 | 44.6; 3.6 | 42.2; 2.4 |
| Paraphrased schema (63) | 57.4; 1.6 | 54.2; 4.6 | 57.8; 2.0 |
| Synonym relation (53) | 49.2; 1.0 | 46.2; 3.0 | 50.8; 1.2 |
| Nothing in the graph (23) | 17.4; 4.8 | 17.2; 5.6 | 16.0; 4.8 |
| Out of coverage (11) | 3.6; 3.2 | 1.4; 3.6 | 4.6; 2.6 |
| Ambiguous (11) | 0.0; 6.2 | 0.0; 4.6 | 0.0; 4.8 |

## 3. Figures

None.

## 4. Interpretation

Thinking matters for this model: it raises the mean in all six answerable parts. With thinking on
the model is level with Qwen 4.0 35B on this set; the data do not show it is better or worse. Its
higher counts are on reworded names and descriptions. Qwen 4.0 35B has the higher share of exact
answers among answers given (0.9473 against 0.9329), and it stops at the step cap more often.

With thinking off the model misses 4.0 of 63 questions that give an exact identifier and 4.0 of 63
that give the exact name, where the other two configurations miss about one.

No model flags an ambiguous question as ambiguous. That is the loop's gap, not a model's.

No claim in `../../CLAIMS.md` is moved. D-043's gate reading stays a reading for Qwen 4.0 35B, and
the default model is unchanged.

## 5. Threats to validity

- Qwen 4.0 35B was run 13 days earlier (2026-12-13), not back to back. The model client changed in
  between (the closed thinking block, used only by the thinking-off arm).
- Seconds are not a controlled comparison: different days and server load, and Qwen 4.0 35B's runs
  include relay failures (10 rows with HTTP 502).
- Thinking off is an empty closed thinking block, not a setting the server offers.
- The paired tests were chosen after seeing the means, and are not corrected for multiple tests.
- The set had been read by four experiments before this one.
- The model's name and size are the operator's word.

## 6. What surprised us

P4. We expected the current model to stay ahead. Also, 40 of 2,020 thinking-on rows gave no answer
because the reply ran to the 16,384-token limit (38) or repeated itself (2); none did with thinking
off. 35 of the 40 are answerable questions, counted as not exact.

## 7. Follow-ups

- Whether a shorter thinking limit or a retry recovers the 7 answerable rows a run lost to
  over-long replies was not tried.
- `reasoning_effort` low (thinking on, shorter) was not tried.

## 8. Reproduction

```bash
uv run python scripts/era2_step11_h.py queue --file docs/evaluation/experiments/agent-loop-2026-12-26-heldout-nemochonk/queue.txt --status docs/evaluation/experiments/agent-loop-2026-12-26-heldout-nemochonk/queue.status
uv run python scripts/era2_step11_h.py score --out docs/evaluation/experiments/agent-loop-2026-12-26-heldout-nemochonk/loop --sets docs/evaluation/experiments/agent-loop-2026-12-13-heldout/sets
uv run python scripts/era2_step11_h.py agg --out docs/evaluation/experiments/agent-loop-2026-12-26-heldout-nemochonk/loop
uv run python docs/evaluation/experiments/agent-loop-2026-12-26-heldout-nemochonk/paired.py
uv run python docs/evaluation/experiments/agent-loop-2026-12-26-heldout-nemochonk/build_metrics.py
```

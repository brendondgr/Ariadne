# RESULTS — EXP-2026-12-009 Era 2 Step 11: the agent loop on the sealed held-out banks

## 1. Headline

**Every bound held. On 404 questions nobody had looked at, the loop (ladder, rule V9 on) gives
an exact answer to 0.8914 of the 359 answerable ones (bound 0.80), is confidently wrong on
0.0604 of all 404 (bound 0.12; the rules-only path 0.5297), and is exact on 0.9473 of the
answers it gives (gate 0.90).** The gap to the tuning banks is 0.0102 (0.9016 there; bound 0.10).

## 2. Results table

From `data/metrics.json`. The six card-sonnet held-out banks (404 questions, 359 with gold, 45
exits), Qwen 4.0 35B, thinking high, V9 on. 34 model runs and 3 model-free runs,
14,948 question runs, 0 harness errors, no counted run over 5% model-less rows.

| | Bound | Held-out | Tuning banks (V9 on) | |
|---|---|---|---|---|
| H1 exact, of answerable | ≥ 0.80 | 0.8914 (320.0 of 359) | 0.9016 | held |
| H2 confidently wrong, of all | ≤ 0.12, not above rules-only (0.5297) | 0.0604 (24.4 of 404) | 0.0582 | held |
| H3 exact, of answers given | ≥ 0.90 | 0.9473 | 0.9596 | held |
| H4 gap to the tuning banks on H1 | ≤ 0.10 | 0.0102 | — | held |
| H5 exits in the exact status | predicted 0.30 to 0.65 | 0.4978 | 0.4735 | inside |
| H6 model-planned arm against the loop | predicted lower | 77.8 against 320.0 exact | — | as predicted |

Every arm (exact of 359; confidently wrong of 404; means):

| Arm | Repeats | Exact by run | Exact | Confidently wrong | Exact of answers given | Exits in exact status |
|---|---|---|---|---|---|---|
| Loop, ladder (primary) | 5 | 322, 320, 320, 318, 320 | 320.0 | 24.4 | 0.9473 | 0.4978 |
| Loop, today's look-up | 5 | 282, 283, 282, 275, 281 | 280.6 | 21.2 | 0.9336 | 0.4889 |
| Loop, ladder, `validator+decision` | 5 | 320, 328, 310, 323, 324 | 321.0 | 23.4 | 0.9474 | 0.4933 |
| Loop, today's, `validator+decision` | 3 | 296, 288, 287 | 290.3 | 19.3 | 0.9426 | 0.4369 |
| Fast path then loop, ladder | 3 | 154, 155, 153 | 154.0 | 207.7 | 0.4529 | 0.0816 |
| Fast path then loop, today's | 3 | 154, 157, 154 | 155.0 | 203.7 | 0.4563 | 0.0889 |
| Model-planned, ladder | 5 | 77, 79, 78, 73, 82 | 77.8 | 167.8 | 0.2745 | 0.1289 |
| Model-planned, today's | 5 | 75, 84, 80, 81, 78 | 79.6 | 172.4 | 0.2827 | 0.1111 |
| Rules-only path (no model) | 1 | 34 | 34 | 214 | 0.1405 | — |
| Today's fast path (no model) | 1 | 41 | 41 | 194 | 0.1952 | — |
| Ladder fast path (no model) | 1 | 40 | 40 | 196 | 0.1878 | — |

Primary arm by part (mean exact of n; mean confidently wrong):

| Part | n | Exact | Confidently wrong |
|---|---|---|---|
| Grounding: identifier | 63 | 62.4 | 0.0 |
| Grounding: name | 63 | 62.6 | 0.0 |
| Grounding: reworded name | 63 | 44.2 | 6.6 |
| Grounding: description | 54 | 42.2 | 2.4 |
| Relation choice: paraphrased schema | 63 | 57.8 | 2.0 |
| Relation choice: synonym relation | 53 | 50.8 | 1.2 |
| Exit: nothing in the graph | 23 | 17.8 in the exact status | 4.8 |
| Exit: ambiguous | 11 | 0.0 | 4.8 |
| Exit: out of coverage | 11 | 4.6 | 2.6 |

## 3. Figures

None.

## 4. Interpretation

The loop's tuning-bank figures were not fitted to those banks: the held-out figure is 0.0102
below on exact answers and 0.0022 above on confidently wrong. Step 11's gate (exact of answers
given ≥ 0.90) is met on held-out questions at 0.9473. No claim in `../../CLAIMS.md` is moved by
this record alone.

The ladder look-up is worth 39.4 exact answers here (320.0 against 280.6). The decision stop
rule changes nothing measurable with the ladder (321.0 against 320.0) and its three valid
repeats with today's look-up are 9.7 above the loop alone, inside what three repeats can show.

## 5. Threats to validity

- The held-out banks were written by the same generator and in the same six shapes as the tuning
  banks. This is held-out within a distribution, not a different one.
- Runs carry four commit ids (89739913, f098204b, 42e56091, 058dd14c); the commits
  between add data files and changelog lines only, no code (ISSUES.md).
- The model server and the decision server each dropped during the day. Two runs were re-taken for
  model-less rows and four `validator+decision` takes are void (ISSUES.md); the today's-look-up
  decision arm has three repeats, not five.
- One model, one day, no seed.
- Rule V9 is on by operator decision (D-042) with its cost on the tuning banks unexplained
  (EXP-2026-12-008). No V9-off arm was run here.

## 6. What surprised us

- The fast-path-then-loop arm is
  confidently wrong on about half of these questions (207.7 of 404): the fast path answers 249 of
  404 itself and is mostly wrong. The model-free paths are far weaker here than on the tuning
  banks (rules-only 34 of 359 exact).
- The model-planned arm reaches 77.8 exact, a quarter of the loop's.
- Ambiguous questions: 0 of 11 flagged in any of five runs; the loop answers all of them.
- Reworded names are the weakest answerable part (44.2 of 63).

## 7. Follow-ups

- Ambiguous exits are never taken (0 of 11); nothing in the validator asks for it.
- A routing rule for fast-path-then-loop is not safe on these questions as built.
- V9's mechanism on the tuning banks remains open (EXP-2026-12-008).
- Whether the six unopened `card-2026-11-16-*-heldout` banks suffice for Step 15.

## 8. Reproduction

```bash
uv run python scripts/era2_step11_h.py sets --heldout --out docs/evaluation/experiments/agent-loop-2026-12-13-heldout/sets
uv run python scripts/era2_step11_h.py queue --file docs/evaluation/experiments/agent-loop-2026-12-13-heldout/queue.txt --status docs/evaluation/experiments/agent-loop-2026-12-13-heldout/queue.status
for a in nomodel loop; do uv run python scripts/era2_step11_h.py score --out docs/evaluation/experiments/agent-loop-2026-12-13-heldout/$a --sets docs/evaluation/experiments/agent-loop-2026-12-13-heldout/sets; done
uv run python scripts/era2_step11_h.py agg --out docs/evaluation/experiments/agent-loop-2026-12-13-heldout/loop
uv run python docs/evaluation/experiments/agent-loop-2026-12-13-heldout/build_metrics.py
```

The model-free arms are the three `--arm fast --fast-posture {off,fast0,fast_ladder}` commands
recorded in each file's `meta`.

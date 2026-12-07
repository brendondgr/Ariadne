# RESULTS — EXP-2026-12-004 Era 2 Step 11 Phase H on the open sets: the agent loop measured against the fast path and the replay ceiling

## 1. Headline

**Driven by Qwen 3.8 27B, the loop alone reaches bank coverage 0.8762 on dev (the scripted replay
of the same tools: 0.9009) and answers 173.0 of 207 questions exactly, against 49 for the
rules-only path, with 26.2 confidently wrong answers of 284 against 116.** P1, P3, P4 and P6 held;
P2 failed on dev (0.8456 of answers given are exact, bar 0.90); P5 held for the row forms and only
in part for the views form. Fast path then loop, as built, stays near the rules-only path because
the fast path answers about 220 of 284 questions itself.

## 2. Results table

From `data/metrics.json` (built by `phase_h/build_metrics.py`). 68 model sittings, 17,485 question
runs, 0 harness errors. Qwen 3.8 27B: thinking off, step cap 16, 32 workers. Means over repeats,
range in brackets.

**Dev, 284 questions (207 with a gold set). Five repeats unless marked.**

| Arm | Look-up | Bank coverage | Exact (of 207) | Confidently wrong (of 284) | Exact of answers given | Model-less (max) |
|---|---|---|---|---|---|---|
| Scripted replay (ceiling), no model | ladder | 0.9009 | 206 | 0 | | |
| Loop alone | ladder | 0.8762 (0.8738 to 0.8816) | 173.0 (172 to 175) | 26.2 (26 to 27) | 0.8456 | 0 |
| Loop alone | today's | 0.7930 (0.7914 to 0.7949) | 165.6 (164 to 167) | 20.6 (20 to 22) | 0.8457 | 0 |
| Loop alone, stop rule `model` | ladder | 0.7729 | 161.0 (160 to 162) | 37.4 (35 to 39) | 0.7816 | 0 |
| Loop alone, stop rule `model` | today's | 0.6976 | 152.8 (152 to 154) | 37.0 (37 to 37) | 0.7632 | 0 |
| Loop alone, stop rule `validator+decision` | ladder | 0.8655 | 170.2 (169 to 171) | 22.6 (22 to 23) | 0.8425 | 1 |
| Loop alone, stop rule `validator+decision` | today's | 0.7827 | 162.4 (161 to 164) | 18.2 (17 to 19) | 0.8441 | 1 |
| Fast path then loop | ladder | 0.6030 | 83.0 (82 to 84) | 118.0 (118 to 118) | 0.4010 | 0 |
| Fast path then loop | today's | 0.5815 | 84.4 (84 to 85) | 115.0 (115 to 115) | 0.4117 | 0 |
| Loop alone, Gemma 4 31B, one sitting | ladder | 0.8113 | 105 | 0 | 0.9211 | 1 |
| Routed fast path, no model | | 0.4586 | 57 | 72 | | |
| Shipped fast path, no model | ladder | 0.4172 | 51 | 111 | | |
| Shipped fast path, no model | today's | 0.4101 | 49 | 109 | | |
| Rules-only path, no model | | 0.4190 | 49 | 116 | | |

The Gemma 4 31B sitting ended 129 of 284 questions on the 600 s clock (ISSUES.md).

**Tuning banks, 433 questions (384 with a gold set; 49 exit items). Three repeats.**

| Arm | Look-up | Exact (of 384) | Confidently wrong (of 433) | Exact of answers given | Exits in their exact status (of 49) |
|---|---|---|---|---|---|
| Loop alone | ladder | 339.0 (339 to 339) | 33.7 (33 to 35) | 0.9305 | 26.3 |
| Loop alone | today's | 245.3 (244 to 246) | 29.0 (28 to 30) | 0.9053 | 21.7 |
| Fast path then loop | ladder | 169.7 (169 to 170) | 215.0 (214 to 216) | 0.4644 | 9.0 |
| Fast path then loop | today's | 156.0 (155 to 157) | 212.7 (211 to 214) | 0.4436 | 10.3 |
| Routed fast path, no model | | 147 | 74 | | |
| Shipped fast path, no model | ladder | 40 | 199 | | |
| Rules-only path, no model | | 34 | 205 | | |

Exit items, loop alone with the ladder, mean of three: shared names (11) answered 11.0, asked which
one 0; nothing in the graph (25) exited 22.0, answered 3.0; out of coverage (13) exited 4.3,
answered 6.7, by budget 2.0.

**Over-cap lists, 43 dev questions, Qwen 3.8 27B, ladder, five repeats.**

| Result form | Complete lists | Answer recall | Exact (of 38) |
|---|---|---|---|
| Views, handles, composer | 16.0 (16 to 16) | 0.6961 | 14.0 (13 to 15) |
| Cut rows | 1.0 | 0.2578 | 0 |
| Cut rows with a truncation label | 1.0 | 0.2565 | 0 |

**The predictions**

| | Bound | Measured | Verdict |
|---|---|---|---|
| P1 bank coverage, loop alone, ladder, dev | ≥ 0.75 | 0.8762 | held |
| P2 exact of answers given, dev | ≥ 0.90 | 0.8456 (ladder), 0.8457 (today's) | **failed** |
| P3 confidently wrong not above rules-only | dev ≤ 116 of 284; tuning ≤ 205 of 433 | 26.2 and 20.6; 33.7 and 29.0 | held |
| P4 exit accuracy at least 0.10 below answer accuracy (tuning banks) | gap ≥ 0.10 | ladder 0.5373 against 0.8828; today's 0.4420 against 0.6389 | held |
| P5 views gives every member, row forms do not | views complete; rows < 1.0 | rows 0.26; views complete on 16 of 43 | rows held; views in part |
| P6 fast path then loop p50 within 1 s of the fast path | ≤ 1 s | 0.46 s against 0.55 s (dev) | held |

Stop rule (first repeat confidently wrong above rules-only + 10): never met. Re-take rule (3%
model-less): never met; the most in any sitting is 2 of 433.

## 3. Figures

None.

## 4. Interpretation

- **The loop with a model is near the ceiling of its tools on dev** and well above every arm
  without a model, on both sets. The five repeats agree to within 3 questions.
- **The validator earns its place.** Against the model's own `finish`, the validator-gated stop
  gives 12 more exact answers and 11 fewer confidently wrong ones (ladder).
- **The decision model trades a little.** It sent back about one finish in ten and moved
  confidently wrong from 26.2 to 22.6 and exact from 173.0 to 170.2 (ladder). At one untuned
  threshold this is close to the spread.
- **The ladder finds more and errs slightly more** on dev (+7.4 exact, +5.6 confidently wrong). On
  the tuning banks, which were built around look-up, it is far ahead (339.0 against 245.3 exact).
- **Fast path then loop is not shippable as built.** The fast path keeps 223 of 284 dev questions
  and is confidently wrong on most of the 118. The loop sees only what the fast path declines. The
  routing rule is Step 10's open Default-or-Strict choice.
- **Exits are the weak part.** With the ladder the loop never asks which entity is meant when a
  name is shared (0 of 11), and answers half the out-of-coverage questions.
- **Views against rows is settled for long lists**: 16 complete lists against 1. Where views is
  short, the answer holds everything the run retrieved (answer recall equals bank coverage,
  0.6961 and 0.6496); the run retrieved a narrower set than the gold. Not read further.

## 5. Threats to validity

- Open sets. The loop's prompt was written with dev in view, and the 49 exit items were in the
  Phase G proof set. No held-out figure exists yet.
- "Confidently wrong" for the fast path includes answers that describe the entity instead of
  answering; the scale is the same for every arm but the fast path was not built to decline.
- Bank coverage counts every id a loop run touched; for the fast path, the ids its pipeline read.
- One model carries every conclusion. The Gemma 4 31B sitting is throughput-limited.
- Ten sittings were rebuilt from logs (ISSUES.md). Wall time is unreliable for the loop.
- Three repeats on the tuning banks; no seeds.

## 6. What surprised us

- The ladder makes the loop answer for both entities of a shared name every time.
- A truncation label on cut rows changed nothing.
- The decision model said "send back" on one finish in ten and the totals barely moved.
- Gemma 4 31B gave no confidently wrong answer in 114 answers, and timed out on 129 questions.

## 7. Follow-ups

- Decide the routing rule (Step 10, Default or Strict) before any shipped-arm figure.
- Read the dev answers that are given and not exact (P2), and the 27 short views lists.
- Shared names with the ladder: the loop should ask.
- Gemma 4 31B at 8 to 12 workers or a longer clock; then the held-out run under a reviewed protocol.

## 8. Reproduction

PROTOCOL.md § Procedure. The queue lists are the lines of `era2_step11.py run` in ISSUES.md's
commits; figures: `uv run python docs/evaluation/experiments/agent-loop-2026-12-06/phase_h/build_metrics.py`.

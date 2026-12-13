# RESULTS — EXP-2026-12-007 Era 2 Step 11: validator rule V9 (an explained emptiness is not answered around), measured on the open sets with Qwen 4.0 35B

## 1. Headline

**With rule V9, 19 of the 25 "the graph holds nothing" tuning questions end in the exact status
(ladder; 10.3 before), so H1 held, and dev did not lose exact answers, so H3 held.** H2 was
missed with the ladder: exact answers on the tuning banks fell by 5.3 (352.3 to 347.0) against a
bound of 5, although V9 never fired there on a question that has an answer.

## 2. Results table

From `data/metrics.json`. Means over repeats (three on the tuning banks, five on dev), range in
brackets. 16 counted runs, 5,438 question runs, 0 harness errors; one further run was re-taken
(ISSUES.md). "Before" is EXP-2026-12-005: same model, sets, loop and scorer, without V9.

**Hypotheses**

| | Bound | Result | Held |
|---|---|---|---|
| H1 | at least 15 of 25 nothing-in-graph questions exit exactly (ladder) | 19.0 (10.3 before) | yes |
| H2 | tuning exact no more than 5 below | ladder −5.3; today's look-up +2.7 | **no** (ladder) |
| H3 | dev exact no more than 3 below | ladder +1.0; today's look-up +2.0 | yes |

**Tuning banks (433 questions, 384 with gold, 49 exits)**

| Look-up | | Exact | Confidently wrong | Exact of answers given | Step-cap exits | Exits in exact status (of 49) |
|---|---|---|---|---|---|---|
| ladder | before | 352.3 | 27.7 | 0.9680 | 21.3 | 0.3061 |
| ladder | with V9 | 347.0 (346–348) | 24.0 (23–26) | 0.9577 | 23.3 | 0.5035 |
| today's | before | 305.0 | 27.0 | 0.9552 | 60.7 | 0.3945 |
| today's | with V9 | 307.7 (307–309) | 19.7 (19–21) | 0.9625 | 56.3 | 0.4829 |

**Exit questions in the exact status, by kind**

| Kind | Questions | Ladder before | Ladder with V9 | Today's before | Today's with V9 |
|---|---|---|---|---|---|
| graph holds nothing | 25 | 10.3 | 19.0 | 14.3 | 17.3 |
| out of coverage | 13 | 4.7 | 5.7 | 5.0 | 6.3 |
| shared name | 11 | 0.0 | 0.0 | 0.0 | 0.0 |

Of the 25 nothing-in-graph questions, the loop still answers 5.0 per run with the ladder (13.7
before) and 5.3 with today's look-up (9.0 before).

**Dev (284 questions, 207 with gold)**

| Look-up | | Bank coverage | Exact | Confidently wrong | Exact of answers given |
|---|---|---|---|---|---|
| ladder | before | 0.8711 | 172.6 | 25.8 | 0.8428 |
| ladder | with V9 | 0.8689 | 173.6 (172–175) | 25.6 (24–27) | 0.8452 |
| today's | before | 0.8096 | 165.6 | 24.8 | 0.8255 |
| today's | with V9 | 0.8099 | 167.6 (164–169) | 23.4 (21–27) | 0.8347 |

**Where V9 fired (per run)**

| Set | Look-up | Fired | On a question that has an answer |
|---|---|---|---|
| tuning | ladder | 8.0 | 0.0 |
| tuning | today's | 6.0 | 1.67 |
| dev | ladder | 0.6 | 0.0 |
| dev | today's | 1.0 | 0.0 |

## 3. Figures

None.

## 4. Interpretation

- **V9 does what it was built for.** The share of all 49 exit questions ending in the exact
  status rises from 0.31 to 0.50 with the ladder and from 0.39 to 0.48 with today's look-up, and
  confidently wrong answers fall on both.
- **The ladder's 5.3 lost exact answers are not V9 firings.** V9 ended no ladder run on a
  question that has an answer. The losses are more step-cap exits (23.3 against 21.3) and more
  wrong or partial answers on questions the rule did not touch. The cause is not established:
  the runs are five days apart on a served model, and at 32 requests at a time instead of 64. H2
  is recorded as missed; the bound is not changed.
- **With today's look-up V9 does fire on answerable questions**, 5 times in three runs. Of those
  five questions, EXP-2026-12-005 had three exact in two of three repeats; exact answers overall
  still rose by 2.7.
- **The 0.90 gate on dev stays missed** (0.8452 exact of answers given, ladder). D-041 stands.
- No claim in `CLAIMS.md` moves.

## 5. Threats to validity

- **Before and after are different days and different concurrency.** The comparison is with
  saved EXP-2026-12-005 runs, not a control run back to back; a ladder difference of 5 on 384
  cannot be put on the rule or on the day from these runs.
- **The rule was tuned on these questions.** The model-free replay and the live proof used the
  same tuning and dev questions, so H1 is a result on seen questions. The sealed held-out banks
  are the test.
- **Three repeats on the tuning banks**; the spread over repeats is about 1 exact answer.
- **One model.** The replay on Qwen 3.8 27B logs flipped one right answer in 16 runs; no live run
  with that model.

## 6. What surprised us

The ladder lost exact answers on the tuning banks while V9 fired on none of the questions
involved, and dev, run the same afternoon, did not move.

## 7. Follow-ups

- A back-to-back control without V9 would settle whether the ladder's 5.3 is the rule or the day.
- Shared names remain 0 of 11; V9 does not address them (open in `OPEN_QUESTIONS.md`).
- Six nothing-in-graph questions are still missed per run; the same-set wrong-direction case
  (children instead of parents) is one V9 does not cover.

## 8. Reproduction

```bash
uv run python scripts/era2_step11_h.py queue --file docs/evaluation/experiments/agent-loop-2026-12-12-exits/queue.txt --status docs/evaluation/experiments/agent-loop-2026-12-12-exits/queue.status
uv run python scripts/era2_step11_h.py score --out docs/evaluation/experiments/agent-loop-2026-12-12-exits/card --sets docs/evaluation/experiments/agent-loop-2026-12-06/phase_h/sets
uv run python scripts/era2_step11_h.py agg --out docs/evaluation/experiments/agent-loop-2026-12-12-exits/card
uv run python scripts/era2_step11_h.py score --out docs/evaluation/experiments/agent-loop-2026-12-12-exits/dev --sets docs/evaluation/experiments/agent-loop-2026-12-06/phase_h/sets
uv run python scripts/era2_step11_h.py agg --out docs/evaluation/experiments/agent-loop-2026-12-12-exits/dev
uv run python docs/evaluation/experiments/agent-loop-2026-12-12-exits/build_metrics.py
```

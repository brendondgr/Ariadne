# RESULTS — EXP-2026-12-008 Era 2 Step 11: a same-day control for rule V9 on the tuning banks

## 1. Headline

**H1 failed: with V9 on, exact answers on the tuning banks are 6.7 below the same-day runs with
V9 off (345.7 against 352.3 of 384, first six runs; bound 3).** Over all ten runs the difference
is 5.6 (346.2 against 351.8), so EXP-2026-12-007's drop was the switch and not the day. How the
rule causes it is not found: it fired on one question-run with an answer in five runs.

## 2. Results table

From `data/metrics.json`. The tuning banks (433 questions, 384 with gold, 49 exits), the loop
alone, Qwen 4.0 35B, ladder, one commit, arms differing only in `ARIADNE_AGENT_V9`. 10 runs,
4,330 question runs, 0 harness errors, no run over 1% model-less rows.

| | V9 off | V9 on |
|---|---|---|
| Exact, by run (1–3: off first; 4–5: on first) | 351, 354, 352, 349, 353 | 344, 348, 345, 350, 344 |
| Exact, first six runs (H1) | 352.3 | 345.7 |
| Exact, all five | 351.8 | 346.2 |
| Confidently wrong (of 433) | 30.4 | 25.2 |
| Exact of answers given | 0.9617 | 0.9596 |
| Step-cap exits | 19.6 | 24.8 |
| Nothing-in-graph exits in the exact status (of 25) | 10.8 | 18.2 |
| All exits in the exact status (of 49) | 0.3510 | 0.4735 |
| V9 fired, five runs | 0 | 43, one of them on a question with an answer |

Beside it: EXP-2026-12-005 (no V9, five days earlier) 352.3; EXP-2026-12-007 (V9) 347.0.

## 3. Figures

None.

## 4. Interpretation

- **The drop follows the switch.** Four independent groups of runs agree: 352.3 and 351.8
  without V9, 347.0 and 346.2 with it. Reversing the order inside the pairs did not remove it
  (one reversed pair 350 against 349, the other 344 against 353).
- **V9 is a trade on these questions, not a gain.** About 5.6 fewer exact answers, 7.4 more
  nothing-in-graph exits in the exact status, 5.2 fewer confidently wrong answers.
- **The mechanism is not found.** With V9 on there are 5.2 more step-cap exits, in runs that
  never reached a finish, and V9 runs only at a finish. What was checked: the first prompt of
  every question has the same token count in both arms; the same tool call returns the same
  result in both arms (one question, all runs); model-call time, retries and tokens per call do
  not differ; the rule's code changes no shared object that was found.
- **The held-out run waits**, as PROTOCOL.md set. No claim in `CLAIMS.md` moves.

## 5. Threats to validity

- **Five runs an arm, one afternoon, one model.** Run-to-run spread is about 2 exact answers.
- **A cause that was not found may not be the rule.** Anything else that follows the
  environment variable or the arm's place in the queue would look the same; none is known.
- **Dev was not controlled.** EXP-2026-12-007 saw no drop on dev (173.6 against 172.6), against
  runs five days older.
- The reversed-order runs were added after the first six were scored (Deviations).

## 6. What surprised us

A rule that acts only at a finish changes how often runs fail to reach one.

## 7. Follow-ups

- Find the mechanism: the questions lost most consistently are CG-4fe4c23f1734 (7 of 8 exact
  without V9, 0 of 8 with, over this record and the two before), CG-2142fff049b3 and
  CG-aa0f236aa1ef.
- Operator decision: keep V9 as a trade, drop it, or hold it until the mechanism is known.

## 8. Reproduction

```bash
uv run python scripts/era2_step11_h.py queue --file docs/evaluation/experiments/agent-loop-2026-12-12-v9-control/queue.txt --status docs/evaluation/experiments/agent-loop-2026-12-12-v9-control/queue.status
uv run python scripts/era2_step11_h.py queue --file docs/evaluation/experiments/agent-loop-2026-12-12-v9-control/queue_reversed.txt --status docs/evaluation/experiments/agent-loop-2026-12-12-v9-control/queue_reversed.status
for a in off on; do uv run python scripts/era2_step11_h.py score --out docs/evaluation/experiments/agent-loop-2026-12-12-v9-control/$a --sets docs/evaluation/experiments/agent-loop-2026-12-06/phase_h/sets; uv run python scripts/era2_step11_h.py agg --out docs/evaluation/experiments/agent-loop-2026-12-12-v9-control/$a; done
uv run python docs/evaluation/experiments/agent-loop-2026-12-12-v9-control/build_metrics.py
```

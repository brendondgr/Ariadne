# RESULTS — EXP-2026-12-006 Era 2 Step 11: the old model-planned arm on dev with Qwen 4.0 35B, against the agent loop (EXP-2026-12-005)

## 1. Headline

**One plan written up front reaches 42.2 of 207 exact answers on dev; the same model in the agent
loop reaches 172.6.** The planned arm is confidently wrong on 107.8 of 284 questions against the
loop's 25.8, so the prediction (fewer exact, more confidently wrong) held. It is also 6.8 exact
answers below the rules-only path (49), which uses no model.

## 2. Results table

From `data/metrics.json`. Means over five repeats, range in brackets. 10 runs, 2,840 question
runs, 0 harness errors. 11 plans (0.39%) were written by the rules after the model call failed, at
most 2 of 284 in one run, under the 3% re-take bar.

**Dev (284 questions, 207 with gold)**

| Arm | Look-up | Bank coverage | Exact | Confidently wrong | Exact of answers given | Source |
|---|---|---|---|---|---|---|
| model-planned, Qwen 4.0 35B | ladder | 0.4854 | 42.2 (39–46) | 107.8 (102–113) | 0.2430 | this record |
| model-planned, Qwen 4.0 35B | today's | 0.4795 | 42.2 (38–46) | 107.2 (104–109) | 0.2423 | this record |
| agent loop alone, Qwen 4.0 35B | ladder | 0.8711 | 172.6 (171–174) | 25.8 (24–27) | 0.8428 | EXP-2026-12-005 |
| agent loop alone, Qwen 4.0 35B | today's | 0.8096 | 165.6 (162–169) | 24.8 (24–27) | 0.8255 | EXP-2026-12-005 |
| rules-only path, no model | n/a | 0.4190 | 49 | 116 | 0.2816 | EXP-2026-12-004, one run |

**Exact answers by difficulty tier, ladder (mean of five repeats)**

| Tier | Questions | Model-planned exact | Loop exact | Model-planned confidently wrong | Loop confidently wrong |
|---|---|---|---|---|---|
| D0 | 36 | 0.0 | 0.0 | 18.8 | 23.6 |
| D1 | 35 | 14.8 | 33.8 | 11.6 | 1.0 |
| D2 | 40 | 12.6 | 27.0 | 8.8 | 0.0 |
| D3 | 44 | 14.8 | 42.0 | 16.2 | 0.0 |
| D4 | 55 | 0.0 | 23.8 | 21.0 | 0.0 |
| D5 | 47 | 0.0 | 30.0 | 14.4 | 0.0 |
| D6 | 27 | 0.0 | 16.0 | 17.0 | 1.2 |

Agreement over repeats (ladder): exact in every repeat 27 questions, in any repeat 70;
confidently wrong in every repeat 70.

## 3. Figures

None.

## 4. Interpretation

- **The loop is worth about 130 exact answers on dev over a single plan from the same model.**
  The model and the look-ups are the same; what differs is that the loop reads each result before
  choosing its next step.
- **A single plan does not reach the harder tiers at all.** It has no exact answer in D4 to D6
  (129 questions); the loop has 69.8.
- **A single plan from the model is no better than the rules.** Bank coverage rises (0.4854
  against 0.4190) and confidently wrong answers fall a little (107.8 against 116), but exact
  answers fall (42.2 against 49).
- **The look-up does not matter in this arm** (42.2 exact with either), where it is worth 7 exact
  answers to the loop.
- **Unstable between repeats.** 70 questions are exact at least once but only 27 every time.
- No claim in `CLAIMS.md` moves. This fills the comparison arm that Step 11's plan asked for.

## 5. Threats to validity

- Open set, used to develop both the loop and the pipeline. No held-out figure.
- The two arms are scored on different things by necessity: the pipeline on the ids it read, the
  loop on the sets it cites. The pipeline arm has no way to cite less than it read, which raises
  its confidently wrong count.
- The planned arm ran at commit d8d73421, the loop at fb7a08d6. The commits between them changed
  the registry default and added this arm; the loop's code path was not changed.
- The rules-only figure is one run; it uses no model and does not vary.
- The planner prompt was written for earlier models and was not tuned for Qwen 4.0 35B.
- The model's name and size are the operator's word.

## 6. What surprised us

- The model-planned arm is below the rules-only path on exact answers.
- The ladder look-up changes nothing here.

## 7. Follow-ups

- None new. The exit behaviour found in EXP-2026-12-005 (answers where the graph holds nothing)
  is still open and is to be fixed before the held-out banks are opened.

## 8. Reproduction

PROTOCOL.md § Procedure. Figures: `data/metrics.json`, built by
`docs/evaluation/experiments/agent-loop-2026-12-12-qwen40-planned/build_metrics.py` from the files
in `data/POINTERS.md`.

```bash
uv run python scripts/era2_step11_h.py queue --file docs/evaluation/experiments/agent-loop-2026-12-12-qwen40-planned/queue.txt --status docs/evaluation/experiments/agent-loop-2026-12-12-qwen40-planned/queue.status
uv run python scripts/era2_step11_h.py score --out docs/evaluation/experiments/agent-loop-2026-12-12-qwen40-planned/dev --sets docs/evaluation/experiments/agent-loop-2026-12-06/phase_h/sets
uv run python scripts/era2_step11_h.py agg --out docs/evaluation/experiments/agent-loop-2026-12-12-qwen40-planned/dev
uv run python docs/evaluation/experiments/agent-loop-2026-12-12-qwen40-planned/build_metrics.py
```

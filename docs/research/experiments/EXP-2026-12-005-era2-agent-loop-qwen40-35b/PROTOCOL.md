# PROTOCOL — EXP-2026-12-005 Era 2 Step 11: the agent loop on the open sets with Qwen 4.0 35B, against Qwen 3.8 27B (EXP-2026-12-004)

> Written on 2026-12-07 after a 119-question trial and before the 77 sittings were scored as a
> set; the sittings themselves were queued right after the trial. The arms, sets, metrics and
> sitting rules are EXP-2026-12-004's, unchanged. No bound is set here: this is a check of a new
> model, not a test of a prediction.

## Question

Served alone on the relay from 2026-12-07, does Qwen 4.0 35B do the Step 11 agent-loop work as
well as Qwen 3.8 27B did in EXP-2026-12-004, on the same open questions?

## Hypothesis

Exploratory — no prior hypothesis.

## Setup

EXP-2026-12-004's loop (`utils.agent.agent.ask`), step cap 16, 600 s per question, the committed
prompt, commit fb7a08d6 for every sitting. Three things differ from EXP-2026-12-004, all by the
operator's instruction:

- **Model.** Qwen 4.0 35B, registry name `qwen40-35b`, on `:9090 default-model`, the only model
  served.
- **Thinking.** On, at the server's level `high` (the operator's standard for this model).
  EXP-2026-12-004 ran Qwen 3.8 27B with thinking off. So that the two can be separated, loop
  alone on dev is also run with thinking off.
- **Workers.** 64 at a time (32 in EXP-2026-12-004).

Arms, each with today's look-up and the ladder unless said:

1. loop alone, dev, 5 repeats, thinking high;
2. loop alone, dev, 5 repeats, thinking off;
3. loop alone, tuning banks, 3 repeats;
4. fast path then loop, dev, 5 repeats, and tuning banks, 3 repeats;
5. stop rules `model` and `validator+decision` (pplx, threshold 0.75, untuned), dev, 5 repeats;
6. result forms `views`, `rows`, `rows_labelled`, over-cap set, ladder only, 5 repeats.

The arms with no model are not re-run; their figures are EXP-2026-12-004's.

## Data

EXP-2026-12-004's three sets, the same files (`agent-loop-2026-12-06/phase_h/sets/`): dev 284,
tuning banks 433, over-cap 43. No path containing `heldout` is read.

## Metrics

EXP-2026-12-004's, from `scripts/era2_step11_h.py score` and `agg`, unchanged.

## Baselines

EXP-2026-12-004's Qwen 3.8 27B figures for the same arm, set and look-up. The comparison is not
like for like on thinking (off there, high here) except in arm 2, nor on workers or wall time.

## Procedure

Full test suite, then both stores reloaded and verified, then no test run. Identity check of
`qwen40-35b`. A 119-question trial on the Phase G proof set at 64 workers (`probe/`, in no table).
Then `era2_step11_h.py queue --file queue.txt --status queue.status`; `era2_step11_h.py score`
and `agg` per directory; `build_metrics.py`.

## What would falsify this

Nothing is predicted. The sitting rules of EXP-2026-12-004 apply (3% model-less re-take bar; stop
if the first dev repeat is more than 10 confidently wrong above the rules-only path's 116).

# PROTOCOL — EXP-2026-12-015 Small proof: does arm C ask when it should? (Era 2 Step 12, Phase D)

Written 2026-12-26, before the counted run. Before it, 14 other development questions were tried on uncommitted code
(`data/tried_first.json`) to get the runner working in all five arms, and 4 of those 14 again in arm D, four times
each, after two faults of the harness were fixed. None of the 14 is used here.

## Question

On development questions, does Ariadne ask when a shared name is undecidable, and not ask when it is not?

## Hypothesis

It asks on at least 12 of 15 S questions and on at most 1 of 15 controls (the plan's bars, § 5 Phase D).

## Setup

- Arm C: `interactive`, the shared-name rules A1 to A9 on, 16 model calls, 600 seconds, the look-up ladder on.
- Qwen 4.0 35B (`qwen40-35b`, `:9090`), thinking high. The run starts only if the stores hold 4,369 and 6,374
  entries and the served model is the registered one.
- A simulated caller answers: it picks the option that is the intended entry, or types its identifier when it is not
  offered. It is always right, so what asking gains is a ceiling.

## Data

60 questions of `docs/evaluation/banks/clarify-2026-12-26-dev/bank.json`, drawn with a fixed seed
(`random.Random('step12-small-proof')`) and stored in `data/items.json`: 15 S, 15 H as controls, and 10 each of P1, P2
and N, which carry no bar here. The rules were developed on these 14 names, so this shows that the machinery works,
not how well it does on new names. The counted set stays unrun until this passes.

## Metrics

- **Asked:** the run paused with at least one question. S at least 12 of 15; H at most 1 of 15.
- Reported without a bar: exact answers, wrong answers, own choices and whether they were right, entries not offered,
  runs that ended on a limit, model calls and seconds.

## Baselines

No baseline: a check of the machinery before EXP-2026-12-016.

## Procedure

```bash
E=docs/research/experiments/EXP-2026-12-015-era2-clarify-small-proof
uv run python scripts/era2_step12.py run --set $E/data/items.json --arm C --repeat 1 --workers 16 --out $E/data/runs --logs <scratch>
uv run python scripts/era2_step12.py score --runs $E/data/runs --set $E/data/items.json --out $E/data/scores.json
```

## What would falsify this

Fewer than 12 of 15 S asked, or more than 1 of 15 controls asked. Then: fix, and repeat on other development questions.

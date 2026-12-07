# PROTOCOL — EXP-2026-12-003 Era 2 Step 11 Phase G: the agent loop driven by a model on 119 open questions, and the configuration chosen

> The checks and the rule for choosing the configuration were fixed in the Step 11 plan (kept
> privately) on 2026-12-06, before any model run. This file was written after the runs. Two
> earlier model runs on the same set are not configuration runs and are kept only as artefacts
> (ISSUES.md): the load probe, and one run with a prompt rule that was then removed.

## Question

Driven by a model, does the loop end every question in a valid envelope with no harness fault, and
which thinking setting and step cap should the measured run (Phase H) use?

## Hypothesis

- H1 (load): at 32 workers on one model, 0 rate-limit errors and at most 1% of answers end without
  a usable model reply.
- H2 (envelopes): every row of every run ends in a valid envelope.
- H3 (controls): the loop loses no control question to a harness fault. Each loss is read and
  labelled model or harness.
- H4 (budgets): every exit on the step cap or the clock says so in its reason.
- H5 (configuration, a choice and not a prediction): among thinking on or off and a step cap of 6
  or 12, the configuration is chosen by fewest confidently wrong answers first, then most right
  answers, then fewest steps.

## Setup

One tree (commit 30d82633 plus the uncommitted changes listed in `phase_g/tree.txt`: the run and
score commands of `scripts/era2_step11.py`). Stores reloaded and the full test suite run before
the first model run; no test run between the reload and the runs.

- **Loop.** `utils.agent.agent.open_session` (two-graph questions: `open_graphs_session`), stop
  rule `validator`, 600 s per question. The prompt is the committed one (hashes ATT&CK
  `8dc218db8305`, CAPEC `2c32a377bb84`, both graphs `aba8a4abd138`).
- **Models.** Qwen 3.8 27B (served token id ending 248046) and Gemma 4 31B (ending 106), each on
  its own GPUs behind one relay. 32 workers per run. The Qwen runs went one after another; the
  Gemma runs went at the same time as the Qwen runs.
- **Configurations, Qwen 3.8 27B.** Look-up (today's, the ladder) × thinking (off: reasoning
  effort `none`; on: `medium`) × step cap (6, 12) × 2 repeats = 16 runs.
- **Gemma 4 31B.** No thinking control. One run per look-up at step cap 12, and one per look-up
  at the chosen step cap.

## Data

`phase_g/proofset.json`, 119 open questions built by `era2_step11.py proofset`:

- 35 **controls**: dev questions the scripted replay answers exactly (EXP-2026-12-001), spread
  over the difficulty tiers;
- 35 **planner-lost**: dev questions the old model-planned arm lost;
- 49 **exit items** from the Step 6 exit tuning sets: questions the graph has no answer to, and
  names two entities share.

No sealed held-out bank is read.

## Metrics

Per question, from `era2_step11.py runscore`:

- **right:** the answer's cited sets, or their union with or without the starting entity, equal
  the gold; for a property question the gold values are among the stated values.
- **right exit:** the graph holds no answer, or the name is shared, and the loop decided to exit
  (or answered that nothing was found).
- **exit by budget:** on those same questions, the run ended on the step cap or the clock. Counted
  apart from a decided exit.
- **confidently wrong:** `wrong` (answered, not the gold) + `answered when nothing` (answered where
  the graph holds nothing) + `both readings` (answered for both entities of a shared name).
- **no answer:** `insufficient`, `not_expressible` or `error` on a question that has an answer.
- **model-less:** rows with status `error` or `harness_error`.
- Also: model calls per question, wall time, prompt and completion tokens as the server reports
  them, finishes the validator refused.

## Baselines

The scripted replay of the same loop (EXP-2026-12-002) for the controls. No arm comparison is made
here; that is Phase H.

## Procedure

1. `era2_step11.py proofset --out phase_g/proofset.json`
2. `era2_step11.py run --out phase_g/probe --model qwen38-27b --lookups ladder --thinking off --steps 12 --workers 32`
3. the 16 Qwen runs: `era2_step11.py run --out phase_g/config --model qwen38-27b --lookups <l> --thinking <t> --steps <s> --repeat <r> --workers 32`
4. the Gemma runs: `era2_step11.py run --out phase_g/gemma --model gemma4-31b --lookups <l> --thinking default --steps <s> --workers 32`
5. `era2_step11.py runscore --out <dir> --set phase_g/proofset.json` for each directory.

## What would falsify this

H1: any rate-limit error, or more than 1 model-less row of 119, in the probe. H2: any
`harness_error`. H3: a control loss whose cause is the tools, the loop, the scoring or the
connection and not the model's own calls. H4: a cap or timeout exit whose reason does not say so.

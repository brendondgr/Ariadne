# PROTOCOL — EXP-2026-12-001 Era 2 Step 11 Phase A: can the agent tools reproduce the authored plans with no model (baselines re-taken, and a scripted replay of dev 284 through the tool driver)

> The five checks below were fixed in the Step 11 plan (kept privately) on 2026-12-06, before any
> replay ran. This file was written after four exploratory replays that found and fixed tool gaps
> (ISSUES.md lists them) and before the recorded run. No bar was changed.

## Question

Can the agent's catalog tools, driven by a script and no model, reproduce what the authored plans
answer on the dev bank? If they cannot, no model driving the same tools can, and the fault is
found without a model sitting.

## Hypothesis

H1 the rules-only baselines (R, F0) reproduce EXP-2026-11-023. H2 the replay's gold coverage on
dev 284 is within 0.02 of 0.8611 (the authored-plan arm, EXP-2026-09-019). H3 the replay's answer
sets equal the authored plans' saved sets on every replayed question. H4 no model is called.
H5 a second run is byte-identical apart from clock fields.

## Setup

One tree (commit 2f73f799 plus the uncommitted Step 11 changes listed in `tree.txt`), stores
reloaded after the full test suite, no test run afterwards.

- **Baselines.** R (`--rewrite off`) and F0 (`--rewrite fast0`) as in EXP-2026-11-023, on the
  reworded bank, dev and the Step 6 tuning banks.
- **Replay.** `scripts/era2_step11.py replay`: each dev question's authored plan (`spec`: anchor,
  steps, filters) is translated into catalog tool calls (`resolve_entity`, `expand`, `set_op`,
  `filter`, `describe`, `finish`) and run through `utils.agent.runner.drive` with a scripted
  model that replies with the next calls. Three arms:
  `resolve_ladder` (anchor found by `resolve_entity`, ladder look-up on),
  `id_ladder` (anchor id handed to `expand`), `resolve_today` (today's look-up).
- A question that joins the two graphs starts in the second graph from the declared join key's
  value (`utils.planner.join_keys`): the script does the orchestrator's part.

## Data

`docs/evaluation/composition/bank/bank-dev.json` (284). Baselines also use the reworded bank
(699) and the Step 6 tuning banks (433). No sealed held-out bank is read.

## Metrics

- **gold coverage:** per question, the share of the bank's `must_include_ids` and
  `must_include_related` present among the ids of the sets the plan cites (plus the values a
  property read returns), after id spelling is normalised (`norm`); mean over 284.
- **exact:** the final set equals `ex_gold.expected` exactly (set golds only; a property read
  compares its values).
- **same as authored:** the replay's ids equal the ids in the saved authored-plan answer
  (`harness-attribution-qwen-walkfix-2026-11-16/generic_composed`), the anchor apart.
- **model calls:** connections at a listener every model address points to.
- Baseline metrics as defined in EXP-2026-11-023.

## Baselines

EXP-2026-11-023 (R, F0) and the saved authored-plan answers (gold coverage recomputed here on the
same 284: 0.8526; EXP-2026-09-019's own figure is 0.8611).

## Procedure

```bash
uv run pytest -q
uv run main.py --dataset attack --graph neo4j && uv run main.py --dataset capec --graph gremlin
D=docs/evaluation/experiments/agent-loop-2026-12-06
export ARIADNE_LLM_BASE_URL=http://127.0.0.1:18999/v1    # and every per-stage base URL
uv run python scripts/era2_fastpath_inventory.py listen --port 18999 --log $D/model_connections.log &
uv run python scripts/era2_fastpath_inventory.py build --out $D
uv run python scripts/variant_harness.py capture --out $D/variants --name reference.json
for cfg in off fast0; do for s in variants dev card; do
  uv run python scripts/variant_harness.py compare --out $D/$s --rewrite $cfg --name scored_$cfg.json
done; done
uv run python scripts/era2_fastpath_inventory.py label --out $D
for run in replay replay_check; do
  uv run python scripts/era2_step11.py replay --out $D/$run --anchor resolve --lookups ladder
  uv run python scripts/era2_step11.py replay --out $D/$run --anchor id --lookups ladder
  uv run python scripts/era2_step11.py replay --out $D/$run --anchor resolve --lookups today
  uv run python scripts/era2_step11.py score --out $D/$run
done
```

## What would falsify this

A replay well under the authored plans' coverage after every tool gap found is fixed: the tool
surface would then be too weak for the loop, whatever model drives it.

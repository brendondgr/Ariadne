# PROTOCOL — EXP-2026-12-002 Era 2 Step 11 Phases C to F: the loop, its validator, complete answers and the two-graph join, tested with no model

> The checks below were fixed in the Step 11 plan (kept privately) on 2026-12-06, before the code
> was written. This file was written after exploratory fault runs that found and fixed validator
> gaps (ISSUES.md lists them) and before the recorded run. No bar was changed.

## Question

Before a model drives the loop: does the loop reproduce Phase A's replay, does the validator
accept every correct finish and refuse the faults rules can see, does the answer written from the
cited sets hold every member, and does the loop's own `join` answer the two-graph questions?

## Hypothesis

- H1 (loop): the scripted replay through `utils.agent.loop.drive` gives the same status, ids and
  values as EXP-2026-12-001 on 284 of 284, with either look-up.
- H2 (validator): 0 correct finishes refused.
- H3: a missing handle, an empty set cited as an answer and a claim outside the cited sets are
  each refused 100%.
- H4: a wrong kind is refused wherever the question writes a kind.
- H5 (reported, not gated): the share of sibling-entity, sibling-relation and reversed-direction
  faults refused. Rules cannot see most of these.
- H6 (answers): on every answered question the answer text lists every member of the final set,
  including sets over the row cap of 10; property values are carried in the envelope.
- H7 (join): the 19 two-graph questions Phase A bridged by hand give the same final ids through
  `join`; the 2 it could not run are exact against the bank's gold.
- H8: no model is called.

## Setup

One tree (commit 779b3dc9 plus the uncommitted Step 11 changes listed in
`tree_phases_c_to_f.txt`), stores reloaded first, no test run between the reload and the runs.
Every model address points at a closed local port.

- **Loop replay.** `era2_step11.py replay --driver loop`: Phase A's scripts through the new loop
  (stop rule `model`, the finish checked only for existing handles).
- **Fault run.** `era2_step11.py faults`: each dev question's script once as written and once per
  fault, through the loop with the validator (stop rule `validator`), ladder look-up. Faults:
  `missing_handle` (the finish also cites a handle that was never made), `empty_set` (the finish
  cites a planted empty set), `claim_outside` (the answer text names an entity from another
  question that is in no cited set), `wrong_kind` (the finish cites only the starting entity's
  set, not the kind asked for), `sibling_entity` (the anchor swapped for another dev question's
  anchor of the same kind), `sibling_relation` (the last step's relation swapped for another the
  card allows from the same kind, one reaching the same target kind when there is one),
  `reversed_direction` (the last step's direction turned round).
- **Agent replay.** `era2_step11.py replay --driver agent`: the scripts through the full session a
  model will get (`utils.agent.agent.open_session`: prompt, validator, composer from handles),
  with each look-up. A two-graph question runs in a session over both graphs
  (`open_graphs_session`) and crosses with `join`.

## Data

`docs/evaluation/composition/bank/bank-dev.json` (284). No sealed held-out bank is read.

## Metrics

- **same as Phase A:** status, final ids and values equal EXP-2026-12-001's row for the question.
- **refused correct finish:** a script as written whose `finish` the validator refuses.
- **caught / accepted / stopped by tools:** for a fault, the validator refused the finish; or the
  finish was accepted; or the tools refused an earlier call so no finish with a set was made.
  **A real fault** is one whose final set differs from the correct script's.
- **text lists every member:** the ids on the answer text's list lines equal the envelope's ids
  for the final set.
- **values carried:** a property read's values are in the envelope's `values`.
- **model calls:** `model_call` events answered by anything but the script; none can be, since
  every model address is closed.

## Baselines

EXP-2026-12-001 (the same scripts through the Step 3 driver). The bank's gold for the two
questions that experiment could not run.

## Procedure

```bash
uv run main.py --dataset attack --graph neo4j && uv run main.py --dataset capec --graph gremlin
D=docs/evaluation/experiments/agent-loop-2026-12-06
export ARIADNE_LLM_BASE_URL=http://127.0.0.1:18999/v1
for lk in ladder today; do
  uv run python scripts/era2_step11.py replay --out $D/loop --lookups $lk --driver loop --name loop_resolve_$lk
done
uv run python scripts/era2_step11.py faults --out $D/faults
for lk in ladder today; do
  uv run python scripts/era2_step11.py replay --out $D/agent --lookups $lk --driver agent --name agent_resolve_$lk
done
```

## What would falsify this

A correct finish refused (the validator would then cost answers), or a missing handle, empty set
or outside claim accepted (the validator would not make "I am done" checkable).

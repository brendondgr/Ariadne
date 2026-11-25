# PROTOCOL — EXP-2026-11-023 Era 2 Step 10 Phase A: what does the rules-only path answer today, and where does it lose the rest?

Written 2026-11-25, before any capture of this experiment ran. The only figures seen when this
was written are earlier experiments' (listed under "What was looked at").

## Question

On today's tree, with no language model called anywhere:

1. What share of each question set does the rules-only path answer exactly, in two
   configurations (R and F0, below)?
2. For each question it does not answer exactly, which stage lost it: finding the entity,
   choosing the relation, or rendering the answer?
3. How good are the two look-ups on their own: does the name index put the right entity among
   its candidates, and does `find_schema` put the right relation among its matches?

The answers set the baseline and the ceilings for Step 10 (grounding, synonyms, the fast path).
No paper claim moves.

## What was looked at before writing

- EXP-2026-11-018's arm R on the reworded bank: `records_exact` 0.3917 (T1), 0.3667 (T2),
  0.1782 (T3), 0 (T4), 0 (T5), 0.0667 (T6).
- EXP-2026-09-025 and -028, arm `form_execute` (the shipped switches, with the rewrite model on):
  0.3917, 0.3667, 0.3762, 0, 0.
- EXP-2026-11-009: 77 of 284 dev questions lost by the rules planner, 59 coded "relation".
- EXP-2026-09-023: the shipped name index's recall at 10 on T4 and T5, 0.6955 and 0.8862.
- EXP-2026-11-013: the name index's recall at 8 on Step 6's grounding items, 0.72.
- EXP-2026-08-020: the ranked accept rule at 67–68% precision.

## Configurations

Both set `variant_harness.BASE_ENV` (every `*_LLM_ENABLED` false) and run `iter_pipeline` with
`use_llm=False`.

- **R:** the `off` posture, as arm R in EXP-2026-11-015 to -022. The rewrite stage and the four
  D-037 switches are off.
- **F0:** a new posture, `fast0`. It is `form_execute` with `ARIADNE_REWRITE_MODEL=0`: the
  rewrite stage's deterministic fill only, with `ARIADNE_EXACT_NAME_DISTINCT`,
  `ARIADNE_UNANCHORED_RELATION_ABSTAINS`, `ARIADNE_ANCHOR_BEFORE_ROUTING` and
  `ARIADNE_FORM_EXECUTE` on. This is the shipped configuration minus its model call. It has not
  been measured before.

The shipped configuration with its model rewrite on is not run. Its September figures are quoted
beside R and F0.

## Hypotheses (predictions)

- **H1 — R is the known baseline.** R reproduces EXP-2026-11-018's row exactly on T1–T6.
- **H2 — F0 on identifiers.** F0 equals R question for question on T1 and T2 (D-037 measured
  those tiers byte-identical).
- **H3 — F0 on exact names.** F0's T3 `records_exact` is above R's 0.1782 and at or below the
  shipped 0.3762. The gap to 0.3762 is what the rewrite model contributes.
- **H4 — F0 on paraphrases.** F0's T4 and T5 `records_exact` are 0, and it abstains on at least
  0.80 of each.
- **H5 — where identifiers lose.** On T1 and T2, at least 0.80 of the non-exact questions are
  "entity found, no relation chosen" or "entity found, wrong relation".
- **H6 — where exact names lose under F0.** On T3, at least half of the non-exact questions have
  the entity found (labels 3–5), not the entity missing.
- **H7 — the name index.** The gold entity is in the top 10 for at least 0.65 of T4 and 0.85 of
  T5, and in the top 8 for 0.65–0.80 of Step 6's grounding items without an exact name.
- **H8 — `find_schema`.** On the T1 and T2 questions, the gold relation is in the top 3 matches
  for at least 0.70.
- **H9 — the look-up's accept.** When `resolve_entity` reports `found` through a ranked match
  (not an exact name), the entity is the gold one less than 0.80 of the time.

## Data

Nothing sealed is read. The script opens only the paths listed here, and a test asserts it.

| Set | Path | n | Gold |
|---|---|---|---|
| Reworded bank | `docs/evaluation/variants-2026-08-29/variants_with_control.json` | 699 (T0 120, T1 120, T2 120, T3 101, T4 104, T5 104, T6 30) | the reference capture of the 120 gold questions, taken under R on this tree, twice; slots from `slot_gold.json` |
| Dev | `docs/evaluation/composition/bank/bank-dev.json` | 284 | the authored-plan answers' ids (`harness-attribution-qwen-walkfix-2026-11-16`); slots from `spec` and the seed ids |
| Step 6 tuning banks | `docs/evaluation/banks/card-sonnet-2026-11-16-{attack,capec}-{grounding,relation_choice,exit}-tuning/bank.json` | 268 + 116 + 49 | `card_gen.gold_ids` plus the anchor; slots from `card_gen.slot` |

The 77 dev questions the rules planner lost in EXP-2026-11-009 are a subset of dev and are
reported as their own row.

## Metrics

- **`records_exact` (reworded bank):** as `scripts/variant_harness.py:score`: the set of entity
  ids returned equals the set the gold question returned in the reference capture.
- **exact (Step 6):** the ids returned, with the question's own anchor ids removed, equal
  `card_gen.gold_ids` with the anchors removed. A question whose gold is empty is exact when
  nothing but the anchor comes back.
- **exact (dev):** the same comparison against the ids of the authored-plan answer
  (`era2_catalog_score.AUTHORED`, `dev_ids`), the reference Steps 8 and 9 scored dev against.
  52 dev questions have text gold, not id gold, so `ex_gold.expected` cannot be used for all 284.
- **abstained, `wrong_entity`, confidently wrong:** as in `variant_harness.score` and
  `era2_catalog_score.confidently_wrong_variant` (returned ids, none of them gold, and not
  abstained).
- **Loss label,** exactly one per question that is not exact, from the row and the gold slots:

  | Code | Meaning | Rule |
  |---|---|---|
  | L1 | the entity was not found | no gold anchor among the returned ids or the bound form's anchors, and nothing else returned |
  | L2 | a wrong entity was bound | no gold anchor found, and ids were returned |
  | L3 | entity found, no relation chosen | a gold anchor found; no relation type appears in any emitted query |
  | L4 | entity found, wrong relation or direction | a gold anchor found; a relation appears, and none is the gold relation (or the gold relation appears and no gold id is returned) |
  | L5 | entity and relation right, answer not exact | a gold anchor found, the gold relation in a query, some gold id returned |
  | L6 | outside what rules can do | L1 on a wording that carries neither an identifier nor the entity's exact name (T4, T5; Step 6's `reworded_name` and `description`) |
  | L7 | a correct refusal | a negative control (T6) or out-of-coverage item, abstained |

  A negative control that returns ids is counted separately as a wrong answer, not given a code.
- **Name index, recall at k:** the gold anchor is among `namesearch.search_in`'s top k (1, 5, 8,
  10) for the whole question text. For a federated question, ATT&CK's and CAPEC's lists are
  merged by score, because the federated index is empty.
- **Accept rule:** for the same questions, `resolve_in`'s outcome: accepted and gold, accepted
  and not gold, refused while gold was top 1, refused otherwise.
- **`find_schema`, recall at k:** the gold relation is among the catalog's top k (1, 3, 5)
  relation matches for the whole question text. Scored on T1, T2 and Step 6's relation-choice
  items.
- **Look-up accept (H9):** `resolve_entity` is called with the entity phrase alone (the name on
  T3 and `name` items; `card_gen.reference` on `reworded_name` and `description` items). The
  status and, for `found`, whether the entity is gold. No model is involved. The saved model
  runs do not record their look-up calls, so the replay the plan describes cannot be taken from
  them; this is the model-free substitute.
- **Aliases:** how many nodes carry aliases, how many alias strings exist, and how many collide
  with another node's name or alias.
- **Latency:** per-question wall time from the harness, p50 and p95 per set, 8 workers. Reported,
  not compared.

## Baselines

R on this tree against R in EXP-2026-11-018 and EXP-2026-11-022 (off-A). F0 against R.

## Procedure

```bash
uv run pytest -q                                   # full suite first
uv run main.py --dataset attack --graph neo4j && uv run main.py --dataset capec --graph gremlin
# no test run from here on
D=docs/evaluation/experiments/fastpath-baseline-2026-11-25
uv run python scripts/era2_fastpath_inventory.py build --out $D        # item and gold files
uv run python scripts/variant_harness.py capture --out $D/variants --name reference.json
uv run python scripts/variant_harness.py capture --out $D/variants --name reference_check.json
for cfg in off fast0; do for s in variants dev card; do
  uv run python scripts/variant_harness.py compare --out $D/$s --rewrite $cfg --name scored_$cfg.json
done; done
uv run python scripts/variant_harness.py compare --out $D/variants --rewrite fast0 --name scored_fast0_check.json
uv run python scripts/era2_fastpath_inventory.py components --out $D   # name index, find_schema, look-up, aliases
uv run python scripts/era2_fastpath_inventory.py label --out $D        # loss labels, metrics.json, tables
```

Model calls are counted at the socket: every run has `ARIADNE_LLM_BASE_URL` (and the per-stage
base URLs) pointed at a local listener that records each connection (`era2_fastpath_inventory.py
listen`). The count must be 0.

## Validation (from the Step 10 plan, Phase A)

| Check | Bar |
|---|---|
| R reproduces EXP-2026-11-018's R row | equal, or each difference explained by a named commit |
| Every non-exact question has exactly one loss label | 100% |
| A hand read of 40 labelled questions (seed 20261125) agrees with the script | ≥ 36 of 40 |
| The reference capture and the `fast0` variants run, each taken twice | identical |
| Model calls during the captures | 0 |
| Sealed banks opened | 0 |

## What would falsify this

- H1 fails if any tier's R figure differs and no commit explains it. Then nothing is built until
  it is explained.
- H2–H9 each fail on the stated bound. A failed prediction changes the order of work in Phases D
  and E; it does not stop the step.

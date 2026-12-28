# PROTOCOL — EXP-2026-12-021 Era 2 Step 14: the same ATT&CK facts in two shapes

> Written on 2026-12-27, before either copy was built. **First-round commit: `df2a395e74007b93b36f1db4379a9d2948f89cc3`**, as EXP-2026-12-020.

## Question

How much does the shape of a schema alone change what Ariadne gets right?

## Hypothesis

The object shape scores lower on the main answerable questions, because one step becomes two. Exploratory: no bar.

## Setup

`attack-links` is ATT&CK 19.0 as Ariadne has it. `attack-objects` holds the same facts, with `USES`, `MITIGATES`, `DETECTS`,
`ATTRIBUTED_TO` and `HAS_SUBTECHNIQUE` as `Relationship` nodes, as in STIX. Both are copies in their own containers; the live store
is not touched. Loop, model, budgets, repeats and scoring are EXP-2026-12-020's.

## Data

The questions are made once, on `attack-links`, and asked of both shapes with the same known answers: 60 main, up to 8 described,
up to 12 harder. They come from the tuning half of Step 6's split. ATT&CK's contents are known to Ariadne, so this
is no evidence about unseen graphs. The sealed held-out banks stay closed.

## Metrics

- E1: turning the object shape back gives exactly the original links. A miss stops the pair.
- E2: P1 to P7 of EXP-2026-12-020 for both shapes, reported.
- E3: exact share on the main answerable questions, links minus objects, per database and pooled, with a 95% interval
  (10,000 bootstrap draws over questions, both databases of a question kept together, seed 20261227).
- The other lines are reported apart, without a test.

## Baselines

`attack-links` is the baseline of `attack-objects`. They run back to back.

## Procedure

As EXP-2026-12-020: `attack-links`, then `attack-objects`.

## What would falsify this

An interval for links minus objects that lies wholly below zero.

## Deviations

None.

## Second round (written on 2026-12-27, before either copy was run again)

Commit `8ec0fc2c`, with the settings, limits and wording of the second round in EXP-2026-12-020. The questions are the first round's. E1 to E3
are computed the same way, each database first and then pooled, one run per question. ATT&CK's contents were known to Ariadne before, and the
fix for plain identifiers came from this pair, so P6 on it is no fresh test.

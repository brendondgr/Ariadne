# RESULTS — EXP-2026-12-002 Era 2 Step 11 Phases C to F: the loop, its validator, complete answers and the two-graph join, tested with no model

## 1. Headline

**With no model, the validator refuses none of the 246 correct finishes and refuses every missing
handle (211 of 211), every empty set (211 of 211) and every claim outside the cited sets (246 of
246).** It does not see a wrong starting entity of the right kind: 0 of 185 caught. The loop
reproduces Phase A's replay on 284 of 284 with either look-up, the answer text lists every member
of the final set on 248 of 248 answered questions, and the loop's `join` answers all 21 two-graph
questions, including the two Phase A could not run.

## 2. Results table

From `data/metrics.json`. One deterministic run (`n_runs: 1`). Every model address pointed at a
closed port; the scripted model made every reply.

**Loop (Phase C).** Phase A's scripts through `utils.agent.loop.drive`: same status, ids and
values as EXP-2026-12-001 on 284 of 284 with the ladder and 284 of 284 with today's look-up. The
envelopes hold 2,844 ids over the answered questions (ladder).

**Validator (Phase D), ladder look-up.** "Stopped by tools": the tools refused an earlier call, so
no finish with a set was made. "A real fault": the final set differs from the correct script's.

| Fault | planted | a real fault | caught | accepted | stopped by tools |
|---|---|---|---|---|---|
| none (the script as written) | 246 finishes | | 0 refused | 246 | |
| missing handle | 211 | 211 | 211 (V2) | 0 | 0 |
| empty set cited | 211 | 211 | 211 (V3) | 0 | 0 |
| claim outside the cited sets | 246 | 246 | 246 (V4) | 0 | 0 |
| wrong kind | 211 | 211 | 155 (V5) | 56 | 0 |
| sibling entity | 192 | 185 | 0 | 121 | 64 |
| sibling relation | 211 | 211 | 25 (V5) | 29 | 157 |
| reversed direction | 211 | 209 | 8 (V5) | 6 | 195 |

Where the question writes a kind (155 of the 211): wrong kind caught 155 of 155; sibling relation
caught 25, accepted 19; reversed direction caught 8, accepted 1; sibling entity caught 0 of 134,
accepted 95. Of the other 38 dev questions, 36 end `not_expressible` and 2 are the two-graph
questions the single-graph fault script does not run.

**Prompt and answers (Phase E).** The prompt hash is the same on a rebuild: ATT&CK `8dc218db8305`
(2,654 characters), CAPEC `2c32a377bb84` (2,889), both graphs `aba8a4abd138` (3,546). Sizes in
tokens are per model and are taken in Phase G.

| The full session, scripted | ladder | today's look-up |
|---|---|---|
| answered | 248 | 46 |
| `not_expressible` | 36 | 103 |
| `insufficient` | 0 | 135 |
| finishes refused | 0 | 4 |
| same final ids as Phase A (answered in both) | 246 of 246 | 46 of 46 |
| answer text lists every member of the final set | 248 of 248 | 46 of 46 |
| final sets over the row cap of 10, all listed | 43 of 43 (largest 54) | 11 of 11 |
| property values carried in the envelope | 35 of 35 | 15 of 15 |

**Two graphs (Phase F).** 21 dev questions use both graphs. Through `join`: 19 give the same
final ids as Phase A's hand bridge, and the 2 Phase A could not run are exact against the bank's
gold (four mitigations; four sub-techniques).

**Not in this record:** the switch-off check (captures byte-identical with `ARIADNE_AGENT_LOOP`
off) and the full test suite. Both were held while the model servers were restarted; they are
recorded in the Step 11 plan when run.

## 3. Figures

None.

## 4. Interpretation

- **The validator makes "I am done" checkable for what rules can see.** A handle that does not
  exist, an empty answer and an id that no cited set holds cannot pass.
- **The kind check works only where a kind is written.** 155 of 155 there; the other 56 wrong-kind
  answers pass because the question names no kind.
- **A wrong entity of the right kind passes.** 121 accepted, 0 caught. Nothing in the answer
  contradicts the question when the wrong technique's mitigations are returned. This is the
  validator's known limit, and it is what the look-up and the decision model are for.
- **Most wrong relations and directions never reach the validator.** The tools refuse them first
  (157 of 211 and 195 of 211), because the card has no such link or the store returns nothing.
  Of those that produce a set, the kind check catches the ones that change the kind.
- **With today's look-up the validator refuses wrong answers the old driver returned.** All four
  refused finishes there are wrong: two start from an entity of the wrong kind, two cite nothing.
  The look-up itself still fails most questions (46 answered against 248).
- **No row passes through the model.** The answer text is written from the sets, so its
  completeness does not depend on what a model copies.

No claim in `../../CLAIMS.md` moves.

## 5. Threats to validity

- The scripts are the authored plans. This measures the guards, not what a model will choose.
- Faults are planted one at a time and at the last step. A model's errors may come in pairs or
  earlier in a plan.
- The sibling entity is another dev question's anchor, not a near-miss name; a near miss could be
  easier or harder to tell apart.
- Dev only.
- The fault run was repeated after validator fixes (ISSUES.md). The validator was therefore
  tuned on these faults; the 0 refused correct finishes is not a held-out figure.

## 6. What surprised us

- The first fault run refused 8 correct finishes: an id written inside a description the tool had
  returned, a yes or no answer, and a question asking for techniques answered with
  sub-techniques. Each was a rule written too tightly.
- Ids from the other graph passed the claim check at first, because only this graph's ids were
  known to the validator.

## 7. Follow-ups

- Phase F remainder: switch-off check and full test suite.
- Phase G: the same session with a model, at each look-up.
- The wrong-entity limit: measure in Phase H how often the decision model as a third stop rule
  catches what the validator cannot.

## 8. Reproduction

PROTOCOL.md, Procedure. Outputs in `docs/evaluation/experiments/agent-loop-2026-12-06/`
(`loop/`, `faults/`, `agent/`).

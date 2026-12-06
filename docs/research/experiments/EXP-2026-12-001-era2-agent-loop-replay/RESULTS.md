# RESULTS — EXP-2026-12-001 Era 2 Step 11 Phase A: can the agent tools reproduce the authored plans with no model (baselines re-taken, and a scripted replay of dev 284 through the tool driver)

## 1. Headline

**With no model, the agent tools answer 227 of the 232 dev questions that have a set gold exactly,
and reach gold coverage 0.8939 on dev 284, above the authored plans' 0.8526 on the same
questions.** That needed three tool additions and the ladder look-up; with today's look-up the
same script reaches 0.2073, because a written id is bound to the wrong entity.

Of the five checks, three pass (baselines, model calls, repeat). The coverage check is not inside
its ±0.02 band: it is 0.033 **above** 0.8611. The "same sets as the authored plans" check fails
as written (123 of 284) for a reason that is not a tool fault; section 4 explains.

## 2. Results table

From `data/metrics.json`. One deterministic run per arm (`n_runs: 1`); every replay arm was run
twice and the files are byte-identical. No model was called: 0 connections at the listener.

**Replay, dev 284.**

| Arm | answered | gold coverage | exact (of 232 set golds) | same ids as the authored answer |
|---|---|---|---|---|
| anchor by `resolve_entity`, ladder look-up | 282 | 0.8939 | 227 | 123 |
| anchor id handed over, ladder look-up | 282 | 0.8939 | 227 | 123 |
| anchor by `resolve_entity`, today's look-up | 191 | 0.2073 | 75 | 31 |
| authored plans (saved answers, same 284) | | 0.8526 | | |

Gold coverage by tier (ladder arms): D0 1.0, D1 1.0, D2 0.8625, D3 1.0, D4 0.6634, D5 1.0, D6 0.773.
Against the authored answer, question by question: equal on 265, higher on 17, lower on 2.

**The five questions not exact, and the two not run.**

| n | What | Cause |
|---|---|---|
| 2 | a group's aliases | the store's alias list holds the group's own name; the bank's gold leaves it out |
| 1 | members of a category, then their ATT&CK entries | the gold keeps only entries the ATT&CK graph still holds (the join's other half); the second graph alone holds four more |
| 2 | not run | start in the second graph and finish in the first: needs the orchestrator's join, which the loop does not have until Phase F |

**With today's look-up (third arm):** 115 anchors bound to the wrong entity, 65 not found.

**Tool calls in the first arm:** `expand` 331, `resolve_entity` 282, `finish` 282, `filter` 67,
`describe` 35, `set_op` 32. 19 questions started from a join key value.

**Baselines (R, F0), this tree.** Identical to EXP-2026-11-023: `labelled.jsonl` and the reference
capture have the same hashes. Reworded bank `records_exact` R/F0: T1 0.3917/0.3917, T2
0.3667/0.3667, T3 0.1782/0.3465, T4 0/0, T5 0/0. Dev exact: R 65 (0.2289), F0 66 (0.2324).

## 3. Figures

None.

## 4. Interpretation

- **The tool surface is enough for the dev bank's plan shapes.** Every authored plan shape in dev
  can be written as catalog calls, apart from a join that ends in the other graph. This is the
  ceiling a model-driven loop works under: 0.8939 coverage, 227 of 232 exact.
- **Three additions were needed** (ISSUES.md): `filter` (it only refused before), property values
  on `describe` of an entity, and a look-up of a property value in the store when a label is
  named (how a join key's value finds its entry).
- **The loop needs the ladder look-up.** With today's look-up `resolve_entity` binds a written id
  by name ranking, and gets it wrong on 115 of 284. This goes against the Step 11 plan's choice
  to inherit today's look-up; it is the operator's decision to change.
- **The coverage band.** 0.8939 is above the band because the replay cites whole sets, where the
  saved authored answers are composed text that lists a bounded part. The check was meant to
  catch a shortfall; there is none. It is reported as outside the band, not as passed.
- **"Same as authored" fails as written and is the wrong comparison.** The saved authored answer
  is a composed answer: it carries context entities the question did not ask for, and it cuts
  long lists. Of the 161 questions where the ids differ, 141 are exact against the bank's gold,
  15 have a text gold and equal coverage, and 5 are the rows above. Exactness is therefore
  reported against the bank's gold.

No claim in `../../CLAIMS.md` moves: this is an engineering ceiling.

## 5. Threats to validity

- The script is given the authored plan, the anchor and, for a join, the join key's value. It
  measures what the tools can express, not what a model will choose.
- The translation table (bank predicate to card relation) is hand-written for these two graphs.
- Dev only. The questions were generated from the same schema census the plans come from.
- D2 and D4 coverage (0.8625, 0.6634) equals the authored answers': the missing gold there is
  text on nodes the id-based metric does not see, in both.
- A property read's value reaches the answer as text; the answer envelope has no slot for it yet.

## 6. What surprised us

- Today's look-up maps a bare technique id to a detection strategy and a bare CAPEC id to a view.
  The fast path never showed this because it reads ids before any look-up.
- The agent tools had no way to start from a property value, so a join key could not enter a
  graph at all.

## 7. Follow-ups

- Operator decision: the loop's look-up (ladder, not today's).
- Phase F: the join that ends in the other graph (2 questions here).
- Phase E: carry property values in the answer envelope.

## 8. Reproduction

PROTOCOL.md, Procedure. Outputs in `docs/evaluation/experiments/agent-loop-2026-12-06/`.

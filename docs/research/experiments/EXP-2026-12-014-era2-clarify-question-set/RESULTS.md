# RESULTS — EXP-2026-12-014 A question set for clarification

## 1. Headline

335 counted questions on 28 names (40 of them CAPEC link questions) and 174 development questions on 14 other names.
All 1,075 stored results agree with the live stores. **The operator's read of 20 questions did not pass: 12 of 20
agree with the intention, and the bar is 18.** The operator judged something else than the check asks (§ 5).

## 2. Results table

| Check | Result |
|---|---|
| Gold asked again of Neo4j and Gremlin | 0 of 1,075 readings differ |
| Wording rules, first try | 465 of 470 passed; 2 of the 5 were the checker's own mistakes, 3 were reworded once |
| Blind reader agrees with the intended link and entry | 469 of 470; the other one is dropped (development, P1) |
| Operator's first read, 2026-12-27 | **not passed**: 12 of 20 agree with the intention (bar 18); 0 of 20 marked as "nobody would type it" |
| Operator's short check, 2026-12-27 (10 questions of P2 and N) | **not passed**: 4 of 10 agree (bar 9); P2 3 of 5, N 1 of 5; 0 marked as "nobody would type it" |

| Part | Counted | Development |
|---|---|---|
| S | 93 | 48 |
| H | 80 | 67 |
| P1 | 56 | 27 |
| P2 | 38 | 18 |
| N | 28 | 14 |
| L | 40 | 0 |

## 3. Figures

None.

## 4. Interpretation

No claim moves. EXP-2026-12-016 does not start on this result.

## 5. Threats to validity

- **The short check of 10 questions (P2 and N, plan Amendment 2) did not pass either:** 4 of 10, bar 9
  (`data/operator-read-2.json`). The operator was not sure of the instructions, and said that either entry would have given
  mostly accurate and useful information for all ten. No score or bar was changed, and there is no third reading: twice
  now the distinction did not matter to this reader. So what P2 and N call right rests on wording that only a
  model has checked.
- **The first read does not measure what the check asks.** The operator took A and B as two answers to compare, not as
  two entries with the same name: "can't tell" meant that both are equally good, and a letter that one is better. The
  coordinating chat puts this down to its own explanation. So 12 of 20 is neither evidence that the questions are bad nor
  that they are good. It stays recorded as a read that did not pass. The bar and the questions are unchanged.
- The operator also said that either answer would do for all 20. That is about what a user wants, not about this set,
  and is taken up in the plan.
- Writer and blind reader are the same model, and the reader saw what each entry is linked to. Agreement on 469 of 470
  therefore says that the wording follows its rules, not that every person would read it so.
- 93 S questions rest on 28 names, so they are not 93 independent cases: intervals are taken over names.
- P1 on "Detection of ..." names uses analytic numbers ("Analytic 1995"), which few people would type.

## 6. What surprised us

Almost nothing was dropped. A shared name with nothing beside it is undecidable by construction, so S is an easy
reading test.

## 7. Follow-ups

None.

## 8. Reproduction

The commands of `PROTOCOL.md`. Wording and blind readings are stored in `data/answers` and `data/blind`.

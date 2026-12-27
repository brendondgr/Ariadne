# RESULTS — EXP-2026-12-014 A question set for clarification

## 1. Headline

335 counted questions on 28 names (40 of them CAPEC link questions) and 174 development questions on 14 other names.
All 1,075 stored results agree with the live stores. **The operator's read of 20 questions is still open.**

## 2. Results table

| Check | Result |
|---|---|
| Gold asked again of Neo4j and Gremlin | 0 of 1,075 readings differ |
| Wording rules, first try | 465 of 470 passed; 2 of the 5 were the checker's own mistakes, 3 were reworded once |
| Blind reader agrees with the intended link and entry | 469 of 470; the other one is dropped (development, P1) |
| Operator's read | open |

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

No claim moves. The set is ready for EXP-2026-12-016 if the operator accepts at least 18 of the 20.

## 5. Threats to validity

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

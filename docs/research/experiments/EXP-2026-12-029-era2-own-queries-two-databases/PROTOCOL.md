# PROTOCOL — EXP-2026-12-029 Era 2 Step 15: can the model do two databases by writing its own queries?

> **Written on 2026-12-30, after the runs,** from rules fixed before them: `docs/era-2-expansion/step-15-ways.md`, section 7 ("The model's own queries over two graphs"), and the code, which also prints the pass mark
> (`utils/study/score.py`, `needed`). Both were committed and tagged (`era2-step-15-four-ways-freeze`, 7726a608) before the first sealed question was asked. The plan is kept privately.

## Question

EXP-2026-12-028 showed that Ariadne answers one question over two databases. It had no comparison with the same model writing its own queries (Q68). Is Ariadne needed for this, or does the model do it as well by itself?

## Hypothesis

Over two databases Ariadne is right in more runs than the model that writes its own queries.

## Setup

| | Way | Data | Tools |
|---|---|---|---|
| A | the model writes both languages (`free-two-engines`) | ATT&CK on Neo4j, CAPEC on Gremlin | look-ups, `run_cypher`, `run_gremlin`, `join` |
| B | Ariadne (`two-engines`) | the same | as shipped |
| C | the model writes Cypher (`free-one-database`) | both in one Neo4j | look-ups, `run_cypher` |
| D | Ariadne (`one-database`) | the same | as shipped |

- **Equal chances:** the same model, loop, 16 model calls, 600 s, look-ups, repairs, graph descriptions and `join` tool. In A and C a query may use an earlier result as a list, so long lists needn't be written out.
- **B and D were run again** beside A and C on one commit. No run of EXP-2026-12-028 is mixed in. Ariadne's own code is the same as there.
- Qwen 4.0 35B, thinking high, checked by its server's own data before and after each sitting. V11 off. Seed 15.

## Data

The 60 sealed questions of EXP-2026-12-028 that need ATT&CK and CAPEC together: 54 with an answer, 6 without. 60 questions, 4 ways, 3 repeats: 720 runs. They are not repeated here.

## Metrics

- **Right in all:** exact, or a right "it isn't there". Rules and intervals as in EXP-2026-12-028: the *lenient* rule decides, the *strict* rule stands beside it; 95% intervals, paired by question, 10,000 draws.
- **Pass mark:** B minus A, right in all, lenient, with the whole interval above 0, **both as scored and after the second reading.** Anything else: the claim that Ariadne is needed for this is not made.
- Beside it, deciding nothing: the strict rule, confidently wrong, by name and by code, B minus D, A minus C, tokens, seconds, kinds of answer.

## Baselines

A for B, C for D.

## Procedure

1. A small try on 14 questions that were already open, one repeat, 56 runs. It decides nothing. Then the freeze.
2. `scripts/era2_step15.py run --cross --repeats 3 --seed 15`, then once more with `--again-lost`.
3. **First reading,** blind: replies that cite something where nothing is to be found.
4. **Second reading,** blind: every run the rule calls wrong or partly right, of all ways, with 10 exact replies of each way as unmarked controls. The verdict takes the place of the rule's in a second set of tables.
5. `data/measure.py`.

## What would falsify this

The mark missed. It is not relaxed, and no second version is tuned on these questions.

## Deviations

None from the rules above. B's score on these questions was known before, A's was not; nothing in Ariadne was changed because of it.

# PROTOCOL — EXP-2026-12-028 Era 2 Step 15: Ariadne beside the same model writing its own queries, and one question over two databases

> **Written on 2026-12-30, after the runs,** from rules that were fixed before them. The five ways, the checks and the scoring stand in `docs/era-2-expansion/step-15-ways.md` (2026-12-29); the rules for the two
> closed graphs in `docs/era-2-expansion/step-15-closed-graphs.md` (2026-12-30, before either was opened); the gates and their limits in `utils/study/score.py` and `utils/study/analysis.py`. All of it was committed and tagged
> (`era2-step-15-freeze`, c15dc449) before the first run. The study's plan is kept privately. What was decided or changed later is under Deviations.

## Question

1. Is Ariadne confidently wrong less often than the same model writing its own Cypher or Gremlin with the same chances, on questions and graphs not used to build it? What does that cost in exact answers?
2. Does Ariadne give the same result on Neo4j and on Gremlin?
3. When a question needs two graphs, does it matter whether they stand in two databases or in one?

## Hypothesis

Ariadne on Neo4j is confidently wrong less often than free Cypher and at most 5 points less often exact; on Gremlin it is exact at least 10 points more often than free Gremlin; both databases score the same in 99% of pairs. For the third
question there was no hypothesis and no gate.

## Setup

Qwen 4.0 35B, thinking high, checked by its server's own data before and after each sitting. At most 16 model calls and 600 s for a run, 3 repeats, the ways taken in turn, seed 15.

| Way | Database | Tools |
|---|---|---|
| 1 `free-cypher` | Neo4j | look-ups, and one tool that runs any reading Cypher query |
| 2 `free-gremlin` | Gremlin | the same with Gremlin |
| 3 `ariadne-neo4j` | Neo4j | Ariadne as shipped |
| 4 `ariadne-gremlin` | Gremlin | Ariadne as shipped |
| 5 `ariadne-cypher` | Neo4j | Ariadne as shipped, and the Cypher tool |

All ways share the loop, the budget, the graph description, the look-up of names, the view of a result and the exits.

**Two databases:** Ariadne only, in three layouts that hold the same facts: ATT&CK on Neo4j with CAPEC on Gremlin (`two-engines`), each on a Neo4j of its own (`two-databases`), and both in one Neo4j (`one-database`).

**Check V11** (links answered the wrong way round) runs along in ways 3 to 5, and each run also gives the answer it would have had without it. The tables use the answer without it, the default.

**The rule for shortened names (L12)** is on. The questions it acts on are asked again with the rule off, in a second pass.

## Data

Sealed questions, none asked of any way before. They and their answers are not repeated here.

| Set | Questions | Answer in the graph | Worded by |
|---|---|---|---|
| ATT&CK | 150 | 125 | Opus 5.6 |
| CAPEC | 100 | 83 | Opus 5.6 |
| openstreetmap, closed until this run | 46 | 32 (29 answerable and 3 harder) | Qwen 4.0 35B, the model that also answers |
| twitter-trolls, closed until this run | 66 | 52 (40 answerable and 12 harder) | Qwen 4.0 35B, the model that also answers |
| ATT&CK and CAPEC together | 60 | 54 | Opus 5.6 |

Main run: 362 questions, 5 ways, 3 repeats, 5,430 runs. Two-database test: 60 questions, 3 layouts, 3 repeats, 540 runs.

## Metrics

- **Exact, partly right, wrong, right refusal:** `step-15-ways.md`, section 5. "Right in all" is exact answers and right refusals together.
- **Confidently wrong:** an answer that isn't exact and doesn't say itself that it is incomplete. Partly right answers count.
- **Two rules.** The *lenient* rule decides the gates. The *strict* rule, by which every cited result must belong to the answer, stands beside it and decides nothing. This was settled on 2026-12-29, before any sealed question was run.
- **Intervals:** 95%, paired by question, 10,000 draws over facts, seed 20261229.

| Gate | Pass mark |
|---|---|
| G1 | way 3 confidently wrong less often than way 1, and the interval leaves out zero |
| G2 | way 3 exact at most 5 points less often than way 1 |
| G3 | way 4 exact at least 10 points more often than way 2 |
| G4 | ways 3 and 4 have the same outcome in at least 99% of the pairs |
| G5 | of the answers given, at least 90% exact, for ways 3 and 4 |

**By name and by code.** Written down on 2026-12-30, before any way had answered: every main table is also given for questions that hold no code of an entry (`T1234` and the like, or the entry's own identifier) and for those that do. A
script sorts them by the wording alone. **It decides no gate.**

## Baselines

Ways 1 and 2 for the main run; the merged database for the two-database test.

## Procedure

1. `scripts/era2_step15.py run` with the four sets, `--repeats 3 --seed 15 --v11 on`; then once more with `--again-lost` for runs that lost the model, never a third time.
2. Replies that cite something where there is nothing to find go to blind readers, without way, database or repeat (`export`, `import`), then `score --read` and `report`.
3. The same with `--cross` for the 60 questions.
4. The pass with L12 off.
5. `data/measure.py`, and `data/audit.py` for the audit.

## What would falsify this

A gate missed. It is reported as missed and no limit is moved.

## Deviations

1. **A public benchmark on a graph of Helsinki was planned as a second test and left out,** by a rule set before: fewer than about 100 usable questions. 147 run on both databases, 90 of them, over 29 facts, fit the frozen scorer. No way was asked
   any of them.
2. **2,206 runs were made a second time** because the network to the model dropped. The rules allow one repeat.
3. **Not every miss was read.** The plan was to read all misses and 50 exact answers. Read was one reply for each question, way and outcome, and its verdict taken over for the other repeats with the same outcome.
4. **The audit's correction of the scores was made after the results were known.** It decides nothing.

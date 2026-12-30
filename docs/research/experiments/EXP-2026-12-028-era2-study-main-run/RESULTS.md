# RESULTS — EXP-2026-12-028

**Gates G1, G3 and G4 are missed; G2 and G5 are passed.** Ariadne on Neo4j is confidently wrong in 4.5% of runs and the same model writing its own Cypher in 4.9%: no difference is shown, so the hypothesis did not hold. Splitting one
question over two databases costs no measurable accuracy under the deciding rule.

Code a40fd3ee, clean tree, Qwen 4.0 35B with thinking high, 30 December 2026. 5,430 runs in the main run and 540 in the two-database test, none lost after one repeat.

## Main run: the gates

| Gate | Asked for | Lenient, decides | Met | Strict, beside it | Met |
|---|---|---|---|---|---|
| G1 confidently wrong, way 3 minus way 1 | below 0, interval too | -0.4 points (-2.0 to +1.2) | **no** | +5.2 (+2.6 to +7.8) | no |
| G2 exact, way 3 minus way 1 | at least -5 points | -2.0 (-3.9 to -0.3) | yes | -7.6 (-10.3 to -4.9) | no |
| G3 exact, way 4 minus way 2 | at least +10 points | -0.7 (-2.9 to +1.4) | **no** | -2.6 (-5.3 to +0.1) | no |
| G4 same outcome on both databases | at least 99% | 1,035 of 1,086, 95.3% | **no** | 978 of 1,086, 90.1% | no |
| G5 exact, of the answers given | at least 90% | 94.3% and 93.3% | yes | 80.2% and 80.0% | no |

**Under the strict rule all five are missed, and Ariadne is confidently wrong more often than free Cypher.**

| Way | Exact | Right in all | Confidently wrong | Exact of answered | Strict: exact | Strict: confidently wrong | Tokens a run |
|---|---|---|---|---|---|---|---|
| 1 free Cypher | 76.1% | 93.6% | 4.9% | 94.0% | 70.5% | 10.4% | 22,189 |
| 2 free Gremlin | 74.3% | 91.5% | 6.7% | 91.7% | 65.7% | 15.4% | 26,852 |
| 3 Ariadne, Neo4j | 74.0% | 91.3% | 4.5% | 94.3% | 63.0% | 15.6% | 55,941 |
| 4 Ariadne, Gremlin | 73.6% | 90.4% | 5.2% | 93.3% | 63.1% | 15.7% | 55,497 |
| 5 Ariadne with Cypher | 75.5% | 93.3% | 5.5% | 93.2% | 64.3% | 16.8% | 59,477 |

Each way has 1,086 runs. Every group, graph and rule is in `tables/tab-main-run.md`.

- **G4 in context, looked at afterwards.** Two repeats of the *same* way on the *same* database have the same outcome in 93.7% of pairs for way 3 and 95.5% for way 4, so 94% to 95%. The two databases differ no more than two repeats do,
  and 99% was out of reach with this model.
- **Cost.** Ariadne uses about 2.5 times the tokens of free Cypher.
- **Answering only when all three repeats agree** changes nothing for G1: 3.0% confidently wrong for both ways.
- **Blind reading.** 332 replies that cite something where there is nothing to find were read: 313 right refusals, 19 wrong. If all 19 were right too, G1 would be -0.3 points (-1.9 to +1.3).

## By name and by code

This split was planned before the run and decides no gate.

| Group | Questions | G1 | G2 | G3 |
|---|---|---|---|---|
| by name | 189 | -2.6 (-5.0 to -0.5) | -1.6 (-4.4 to +1.2) | -1.2 (-4.6 to +1.9) |
| by code | 173 | +2.1 (0.0 to +4.5) | -2.5 (-4.8 to -0.6) | -0.2 (-3.2 to +2.7) |

**The advantage by name does not survive the audit below:** corrected, it is -1.1 points (-2.8 to +0.5). Under the strict rule it was never there: +3.5 (-0.4 to +7.4). 166 of the 189 questions are on ATT&CK and CAPEC.

## Audit of the scoring

Made after the results were known. For each question, way and outcome, one reply that was scored a miss was read, 224 in all, and 50 that were scored exact, mixed. One model reader judged each item, without the way and without the score.

- All 50 exact replies are right.
- **Of 132 misses scored wrong or partly right although the graph holds the answer, the readers call 82 right.** The scorer reads the results a reply cites; for a list or a number it never reads the sentence.
- The errors do not fall alike. For Ariadne on Neo4j 12 of these replies were scored wrong and 5 partly right; for free Cypher 1 and 14.

With the verdicts taken over for all five ways alike:

| | 1 free Cypher | 2 free Gremlin | 3 Ariadne, Neo4j | 4 Ariadne, Gremlin | 5 Ariadne with Cypher |
|---|---|---|---|---|---|
| Confidently wrong | 1.5% | 3.0% | 1.0% | 1.4% | 1.7% |
| Exact | 79.2% | 77.8% | 77.3% | 77.2% | 79.1% |

| Gate | Corrected | Met |
|---|---|---|
| G1 | -0.5 points (-1.4 to +0.4) | no |
| G2 | -1.9 (-3.7 to -0.4) | yes |
| G3 | -0.6 (-2.7 to +1.3) | no |
| G4 | 96.3% | no |
| G5 | 98.7% and 98.2% | yes |

**No gate changes.** Correcting only the replies scored *wrong* would make G1 pass, at -2.8 points (-4.5 to -1.2). That is one-sided: it repairs the place where Ariadne's scoring errors sit and leaves the place where the free ways' sit.
**It is not used.**

## One question over two databases

No gate was set. The question author's groups by links of the starting entry have 23, 23 and 14 questions.

| Layout | Exact | Right in all | Confidently wrong | Strict: exact | Median seconds: up to 10 links, 11 to 40, more |
|---|---|---|---|---|---|
| Neo4j and Gremlin | 85.6% | 90.6% | 4.4% | 22.2% | 30, 29, 40 |
| two Neo4j | 83.9% | 89.4% | 6.1% | 18.3% | 29, 27, 38 |
| one merged database | 82.2% | 85.6% | 6.7% | 32.8% | 28, 26, 37 |

- **Two engines minus merged:** exact +3.3 points (-1.1 to +7.8), right in all +5.0 (-0.6 to +10.6). So no loss is measured; that splitting helps is not shown.
- **Under the strict rule the order turns round:** exact -10.6 points (-17.2 to -4.4). The split layouts cite more results that are not part of the answer.
- **Time:** two engines take 3.8 seconds a question longer than the merged database (0.6 to 7.3), at about 34, on a computer that was also doing other work.
- **By name** (42 questions; planned, no gate): exact +4.8 points (+0.8 to +8.7). It is one of many differences looked at.
- **Audit:** 34 misses read, one per question, layout and outcome, and 20 exact replies. The correction leaves the differences of two engines and merged as they are, because each layout gains one question.
- **Not tested:** a model that writes its own queries over two databases. This shows that Ariadne can do it, not that Ariadne is needed for it.

## Two rules measured on the way

- **Shortened names (L12)** acted on 1 of 362 questions, in all nine of Ariadne's runs on it. All nine are right refusals, and so are all nine with the rule off (eight of these by blind reading). It is one question, so no
  conclusion follows.
- **V11** changed 4 replies, all on one question, and no score.

## Interpretation

- With equal chances, it is not shown that the typed tools make this model safer than its own queries. Both ways are right or rightly silent in over 90% of runs.
- What differs is the price: about 2.5 times the tokens, and 2 points fewer exact answers.
- Letting Ariadne write Cypher as well (way 5) gives 1.5 points more exact answers than way 3 (-0.4 to +3.3) and 1.0 point more confident errors (-0.6 to +2.7). Neither is shown.

## What limits this

- **One model.** Nothing here says how another one would do.
- **The scorer is rough,** as the audit shows, and the two rules disagree on the sign of G1. The lenient one was chosen before the run.
- **The audit is limited.** One model reader per item, one reply for up to three repeats, and the replies were shown as written, so a table may give a free way away. It was made after the results. The readers doubt 7 known answers. Of 55
  read replies without an answer to a question that has none, they call 40 right; the correction doesn't take that over, for any way.
- **The network dropped** after 3,224 runs. The other 2,206 were made again seven hours later, once, spread evenly over the ways (439 to 444 each).
- **Seconds of the main run are not usable:** two sittings, a busy computer, and runs that hung for up to 5,815 s.
- **openstreetmap has only 29 answerable questions,** one under the study's own line of 30, and 3 harder ones.
- **The model that answers also worded the questions of the two closed graphs.** This is the same for all five ways. Another model checked every one.
- **Helsinki is left out,** so no question comes from a benchmark made by others.
- **By code and by name are not alike otherwise:** 44 of the 46 openstreetmap questions and 45 of the 66 on twitter-trolls count as by code.

## What surprised us

- **The first look misleads in both directions.** The advantage by name had an interval without zero and more than half of it was scoring error.
- **Counts:** on 25 questions that ask for a number, Ariadne on Neo4j is scored exact in 36.0% of runs and free Cypher in 66.7%. Much of this is the scorer, which
  doesn't take a number from the sentence: corrected for all ways alike it is 77.3% and 96.0%. None of Ariadne's corrected misses there is a confident error.

## Follow-ups

- Q68: a model writing its own queries over two databases.
- Q69: a scorer that also reads the sentence of a reply.

## Reproduction

```bash
UV_NO_SYNC=1 uv run python docs/research/experiments/EXP-2026-12-028-era2-study-main-run/data/measure.py
UV_NO_SYNC=1 uv run python docs/research/experiments/EXP-2026-12-028-era2-study-main-run/data/audit.py
```

They write `data/metrics.json`, `data/audit.json` and `tables/`. The inputs are not in git (`data/POINTERS.md`).

## Amendments

**A-1, 2026-12-30.** The first version said that no verdict was on file for eight replies of the pass without the shortened-name rule. They are now read in: all eight are right refusals. No other figure changed.

**A-2, 2026-12-30.** Q68, listed above as not tested and as a follow-up, was measured in EXP-2026-12-029, on the same 60 questions. The model writing its own queries can do it too, and a lead of Ariadne is not shown. The difference of two engines
and merged, +5.0 points here in right in all, was +2.2 there (-3.9 to +7.8). No figure of this record changed.

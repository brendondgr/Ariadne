# RESULTS — EXP-2026-12-029

**The mark is missed.** Over two databases Ariadne is right in 7.2 points more of the runs than the model writing its own queries as scored (+1.1 to +13.3), and in 5.6 points more after the blind reading (-0.6 to +11.7). Both intervals had to be
above 0, so it is not shown that Ariadne is needed for this. **That is no evidence that there is no lead.**

Code 7726a608, clean tree, Qwen 4.0 35B with thinking high, 30 December 2026. 720 runs, none lost after one was repeated.

## The mark

| B minus A, right in all | Lenient, decides | Above 0 | Strict, beside it |
|---|---|---|---|
| as scored | +7.2 points (+1.1 to +13.3) | yes | +4.4 (-3.9 to +12.8) |
| after the second reading | +5.6 points (-0.6 to +11.7) | **no** | +2.8 (-6.1 to +11.1) |

As scored, B has more right repeats than A on 13 questions, fewer on 4 and as many on 43.

## The four ways

| Way | Right in all, scored / read | Confidently wrong, scored / read | Exact, scored / read | Strict: right in all, scored | Strict: exact, scored | Tokens a run |
|---|---|---|---|---|---|---|
| A the model, two databases | 84.4% / 87.8% | 9.4% / 6.1% | 79.4% / 82.8% | 22.8% | 17.8% | 68,705 |
| B Ariadne, two databases | 91.7% / 93.3% | 5.6% / 3.9% | 85.0% / 86.7% | 27.2% | 20.6% | 115,391 |
| C the model, merged | 83.3% / 87.2% | 11.1% / 7.2% | 78.3% / 82.2% | 58.3% | 53.3% | 58,752 |
| D Ariadne, merged | 89.4% / 91.1% | 5.0% / 3.3% | 82.2% / 83.9% | 33.9% | 26.7% | 137,946 |

180 runs each. All groups and differences are in `tables/tab-four-ways.md`.

- **The model can do it.** Writing Cypher for one database and Gremlin for the other, it is right about as often as over the merged one: A minus C +1.1 points (-6.1 to +8.3).
- **Confidently wrong,** B minus A: -3.9 points as scored (-8.3 to +0.6), -2.2 after the reading (-6.7 to +2.2). No difference is shown.
- **Cost:** Ariadne uses about 47,000 tokens a run more than the model over two databases, 1.7 times as many. It took 11.7 seconds less (5.4 to 18.0), with up to 48 runs at once.

## Under the strict rule

By this rule every cited result must belong to the answer.

- **B and A do not differ:** see the mark.
- **The model over the merged database is far ahead of all others,** with 53.3% exact. A minus C is -35.6 points (-45.6 to -25.6), and D minus C -26.7 (-37.2 to -16.7).
- So "about as well as over the merged one" holds for the lenient rule only. Over two databases the replies cite much more that is not part of the answer.

## Two databases against one, again

| B minus D | EXP-2026-12-028 | Here |
|---|---|---|
| right in all | +5.0 points (-0.6 to +10.6) | +2.2 (-3.9 to +7.8) |
| exact | +3.3 (-1.1 to +7.8) | +2.8 (-1.1 to +7.2) |
| strict: exact | -10.6 (-17.2 to -4.4) | -6.1 (-12.2 to 0.0) |

**The first run's +5.0 was not repeated at that size.** Again no loss is shown under the lenient rule, and no gain either.

## By name and by code

Planned, and decides nothing.

| B minus A, right in all | Questions | As scored | After the second reading |
|---|---|---|---|
| by name | 42 | +7.1 (+0.8 to +14.3) | +4.8 (-1.6 to +11.9) |
| by code | 18 | +7.4 (-5.6 to +20.4) | +7.4 (-5.6 to +20.4) |

## The readings

- **First:** 32 replies, 30 right refusals and 2 wrong.
- **Second:** all 54 runs that the rule calls wrong or partly right. The reader calls 19 of them exact: 6 of A, 3 of B, 7 of C, 3 of D. This is what takes B's lead under the mark.
- **Controls:** 40 exact replies among them, none doubted.

## Interpretation

- Ariadne is ahead of the model's own queries on two databases and on one under the lenient rule, but after the reading neither interval for right in all leaves out zero.
- What EXP-2026-12-028 says stands: Ariadne can answer over two databases. That it is needed for it is not shown.

## What limits this

- **60 questions show only a clear lead,** of about 6 points or more. The one seen is about that size. More questions would be a new test with a new mark, not another reading of this one.
- **Two graphs, one join, one model.**
- **B's score on these questions was known before the test,** and A's was not.
- **The `join` tool was given to the model too.** This tests writing queries, not finding out how the two graphs belong together.
- **A reply's form may give a way away** to the reader. Each reply was read once.
- **Nearly all questions ask for a list of entries:** 55 of 60. One asks for a number.
- **One run hung.** A run of B went on for 1,335 s, 17 minutes after all others had ended, and lost the model. It is the one run that was repeated. The next longest took 386 s.

## What surprised us

- The reading moved 13 replies of the model's own queries and 6 of Ariadne. The share is about the same, 13 of 36 misses and 6 of 18; the model's own queries simply had twice as many.
- Over the merged database the model's own queries are the only ones that mostly cite just the answer.

## Follow-ups

- Q68 is answered by this experiment as far as it goes, and moved to `OPEN_QUESTIONS-ANSWERED.md`.
- Q70: is a lead of this size real?

## Reproduction

```bash
UV_NO_SYNC=1 uv run python docs/research/experiments/EXP-2026-12-029-era2-own-queries-two-databases/data/measure.py
```

It writes `data/metrics.json` and `tables/tab-four-ways.md`. The figures of EXP-2026-12-028 are in that experiment's `data/metrics.json`. The inputs are not in git (`data/POINTERS.md`).

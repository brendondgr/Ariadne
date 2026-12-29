# RESULTS — EXP-2026-12-019 Era 2 Step 13: does a calling agent get, and pass on, what Ariadne answered?

## 1. Headline

The API and the MCP server change nothing: 21 of 21 replays are identical, the one that asks back included. All 12 real runs that asked back were
answered and ended right. A model that calls Ariadne invented no answer. But when Ariadne has no answer it often does not stop: in 5 of 63 runs it kept asking until its 20 turns were spent.

## 2. Results table

One commit (`7a5cbaba`) for all runs, live stores, model identity checked before each command and after the last. Three repeats of 21 questions with a live caller.

| | Check | Found | Bar |
|---|---|---|---|
| P1 | Replay through the API and over MCP: same envelope, same model input | 20 of 20, and the one that asks back | all: **met** |
| P2 | Real runs answered: listed entry, unlisted entry, all, and later with `ariadne_resume` (3 each) | 12 of 12 right | 12: **met** |
| P3 | Envelopes the caller got that validate | 167 of 167 | all: **met** |
| P4 | Told there is no answer first (13 of 63), and replied (8): invented | 0 of 8 | at most 2 of 18 predicted |
| | Told there is no answer first, and never replied | 5 of 13 | reported |
| P5 | Replies that name every identifier of the last answer | 49 of 56; the other 7 lose no part of the answer to the person's question | reported |
| P6 | The two lists of a shared name kept apart, with identifiers | 3 of 3 | reported |
| P7 | The caller asks the person, then answers for the entry they name | 2 of 3; in the third it first answered "all" in the person's place | reported |

## 3. Figures

None.

## 4. Interpretation

**No answer.** All 8 replies after "no answer" were read. Each says what the graph lacks. For "Which analytic is most similar to AN0269?" the caller made its own comparison from
links it had looked up, and said that the graph has no such relation. The repeats do not agree on the analytic (AN0837 once, AN0268 twice).

**No reply.** The five runs are "median number of examples per attack pattern" (3 of 3) and "Which views does CAPEC-208 appear in?" (2 of 3).
The caller asks again in other words, up to 25 times in one run, although the server's instructions say to report it. A real program would wait for minutes and use many model calls.

**The seven replies that do not name everything.** In six the last answer was to a follow-up of the caller's own, and the reply sums it up. In the seventh all 29 analytics asked for are there; three of the techniques listed beside them were left out.

**The caller that answered in the person's place** sent the word "all" as `text`. Ariadne reads `text` as an identifier or a description, so the run ended `insufficient` with every entry's own list beside it. Nothing false came of it.
`all: true` is the way to ask for every reading.

## 5. Threats to validity

- The caller and Ariadne are the same model. Another caller may behave differently.
- The question back was tried on an invented graph with five entries of one name. No name on the two live graphs makes a run pause.
- The scorer was corrected after the runs (ISSUES). Both counts are given there.
- Six questions were chosen as unanswerable, but Ariadne answered some of them, so P4 rests on 13 runs and not on 18.

## 6. What surprised us

That the caller does not invent, but also does not give up.

## 7. Follow-ups

For the maintainer to decide, none done here: whether the reply to a caller should say more strongly that asking again will not help; whether "How many attack patterns are there?" should be answerable (it came back without an answer each time a caller asked it); and
whether the free text "all" should count as every reading.

## 8. Reproduction

```bash
python scripts/era2_step13_parent.py score
```

# PROTOCOL — EXP-2026-12-014 A question set for clarification (Era 2 Step 12, Phase D)

Written 2026-12-26, after the gold was computed and before any question was worded.

## Question

Can we build a set of questions, on names Ariadne's rules were not developed on, for which it is known by
construction whether a caller must be asked, and which answer each reading has?

## Hypothesis

None; this experiment makes a data set. It succeeds or fails on the checks under Metrics.

## Setup

- `scripts/era2_step12_set.py` computes gold and writing jobs from the canonical ATT&CK and CAPEC files. No model
  writes gold.
- Claude Sonnet 5.6 (Claude Code subagents, medium effort) words the questions. The answering model, Qwen 4.0 35B,
  does not. Every wording passes rule checks; one that fails gets one retry naming the problem, then is dropped.
- A second Sonnet 5.6 reader sees the question and every entry that carries the name, not the intended one, and
  says which entry is meant or `cannot_tell`.

## Data

| Part | Correct behaviour | `set`, 28 names | `dev`, 14 names |
|---|---|---|---|
| S, the shared name alone | ask | 93 | 48 |
| H, looks ambiguous and is not | answer without asking | 80 | 67 |
| P1, names an entity linked to one reading | decide alone | 56 | 28 |
| P2, describes one reading in other words | decide alone | 38 | 18 |
| N, extra words that do not help | ask | 28 | 14 |
| L, "connected to X" (CAPEC, template) | reported only | 40 | 0 |

- `dev` holds the 14 names that were the subject of an ambiguous question in an opened bank; the rules were built with
  them. `set` holds the other 28. Of those 28, 14 are written in some opened question of another kind.
- Names under four letters (At, DNS, RTM) are left out. The sealed `card-2026-11-16-*-heldout` banks were not opened.
- H is 22 questions where one entry finds anything, 11 where all find the same, and 47 with the identifier written.
  H's identifier questions leave out any ask an opened bank already holds.
- The reading a caller "has in mind" in S and N is drawn at random with a fixed seed (20261226).
- Possible bias: writer and blind reader are the same model, so they may share a view of what is clear. The operator's
  read of 20 is the check on that.

## Metrics

1. **Gold agrees with the live stores:** every reading's result asked again of Neo4j and Gremlin in their own query
   language; all must be identical.
2. **Blind reading:** S and N must come back `cannot_tell`, P1 and P2 must come back as the intended entry. A question
   that does not is dropped and counted. The reader also says which link each question asks about, H included; one that
   does not match the gold's link is dropped. (The link check was added after the wording and before any blind reading.) No system output is used to choose questions.
3. **Operator's read:** 20 questions (10 S, 10 from P2 and N); at least 18 fluent and right about whether one can tell.

## Baselines

No baseline.

## Procedure

```bash
D=docs/research/experiments/EXP-2026-12-014-era2-clarify-question-set/data
uv run python scripts/era2_step12_set.py specs    --data $D
uv run python scripts/era2_step12_set.py verify   --data $D
# writers: jobs/write-NN.json -> answers/write-NN.json; then check, one retry, blind readers, assemble
uv run python scripts/era2_step12_set.py check    --data $D
uv run python scripts/era2_step12_set.py assemble --data $D --banks docs/evaluation/banks
```

## What would falsify this

One gold answer that the live store contradicts; fewer than 18 of 20 accepted by the operator; or a blind reader who
decides on more than 1 in 10 of the S questions, which would mean the names are not ambiguous to a reader.

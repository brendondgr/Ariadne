# PROTOCOL — EXP-2026-12-025 Era 2 Step 14: does reading the question again stop a shortened name from finding another entry?

> Written on 2026-12-28, before any live run. The rule, the checks and their limits were written before its code and approved by the
> operator; the saved runs had been counted with no model before that approval. This file adds the exact questions and the arithmetic.

## Question

The model looks up part of a full name, and another entry has exactly that shorter name. Rule L12 (`docs/era-2-expansion/grounding-and-routing.md`)
then shows both entries. Does the model take the right one, and does the rule harm runs that were right?

Made-up example: the question says "Maple Syrup-Grade A", the model looks up "Maple Syrup", and both exist.

## Hypothesis

With the rule, at least four of the five known misses come out right, and no question that was right is lost.

## Setup

The loop with its default settings (V11 off), 16 calls and 600 s, Qwen 4.0 35B with thinking high, checked by its server's own data right before each
start. Off and on are the same commit; "off" replaces the rule's one function by one that finds nothing.

## Data

All of these graphs have been seen, and the rule was written because of one of them. **This is not a fair test of the rule**; only Step 15's
closed graphs can be one. Two graphs: women's football (wwc) and private-1, of which only counts leave the machine.

| Group | Questions | wwc | private-1 |
|---|---|---|---|
| Touched: the rule speaks in a saved run | 10 | 4 | 6 |
| Untouched: answerable main questions, seed 20261228 | 20 | 10 | 10 |

The five known misses are question and database pairs of private-1 among the touched. The list was fixed by `data/choose.py`
(checksum `ab1863c09a808ace`). 30 questions, two databases, three rounds, two arms: 360 runs.

## Metrics

A question counts as right on a database when at least two of its three runs are right, by the scoring rules of EXP-2026-12-020.

| Check | Limit |
|---|---|
| R4, built code against the replay, no model | it speaks in exactly the saved runs that the replay found |
| R5a, known misses | at least 4 of 5 right with the rule |
| R5b, touched questions | none that is right without the rule is wrong with it |
| R5c, untouched questions | the counts of right runs differ by no more than chance: two-sided sign test over the 40 pairs, p at least 0.05 |
| R6, full test suite | as before the change |

Also reported: how often the rule spoke, runs right in all, and the off arm's own result on the five misses. Runs differ from pass to pass, so a miss may come out right without the rule.

## Baselines

The same questions with the rule off, in the same session.

## Procedure

1. A small proof, not counted: one round of the touched questions and two untouched ones per graph. It checks the machinery only.
2. The full test: three rounds. The arms follow each other and the one that goes first alternates. No commit and no change of code meanwhile.
3. `data/read_live.py` applies the limits. A run that lost the model server is asked again, up to three times, and counted.

## What would falsify this

Any limit missed. The result is then reported and the rule is not adjusted.

## Deviations

None yet.

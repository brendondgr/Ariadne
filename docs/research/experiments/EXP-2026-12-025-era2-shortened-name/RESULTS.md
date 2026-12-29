# RESULTS — EXP-2026-12-025

**With rule L12 all five known misses come out right, no question that was right is lost, and the questions it should not affect do not change.**
All limits are met. All of these graphs had been seen, and the rule was written because of one of them, so this is not a fair test of it.

Code 8504e9fc (the rule is in cfcdc042), clean tree, V11 off, Qwen 4.0 35B, 28 December 2026, 360 runs with up to 64 at once. No run crashed or
lost the model server.

## Against the limits

| Check | Limit | Result | Met |
|---|---|---|---|
| R4, no model | speaks in exactly the replay's runs | yes, after one correction to the replay (ISSUES.md) | yes |
| R5a, known misses | at least 4 of 5 right in most runs | 5 of 5 | yes |
| R5b, touched questions | none lost | none lost | yes |
| R5c, untouched questions | sign test p at least 0.05 | no pair differs, p = 1.0 | yes |
| R6, full test suite | as before the change | the same two tests fail as before the change | yes |

## Counts

A pair is one question on one database. "Right" is right in at least two of three runs.

| Group | Pairs | Right, off | Right, on | Right runs, off | Right runs, on | Rule spoke, on |
|---|---|---|---|---|---|---|
| Known misses (private-1) | 5 | 0 | 5 | 1 of 15 | 15 of 15 | 15 of 15 |
| Other touched, wwc | 8 | 8 | 8 | 23 of 24 | 24 of 24 | 24 of 24 |
| Other touched, private-1 | 7 | 3 | 5 | 9 of 21 | 15 of 21 | 20 of 21 |
| Untouched, wwc | 20 | 20 | 20 | 60 of 60 | 60 of 60 | 0 of 60 |
| Untouched, private-1 | 20 | 19 | 19 | 56 of 60 | 56 of 60 | 1 of 60 |

- Of the 15 known-miss runs without the rule, 13 gave a wrong answer, one gave none and one was right.
- Runs are shorter with the rule: 4.07 model calls against 5.65 on private-1, and 3.38 against 3.93 on wwc.
- One touched pair of private-1 had one right run without the rule and none with it. It is right in most runs in neither arm, so it is not a lost question.
- In 6 runs with the rule the answer is right under one reading of the question only. That does not count as right.

## What limits this

- Ten of the 30 questions were chosen because the rule speaks on them. The gain says nothing about how often it helps on a new graph: in the
  replay it spoke in 51 of 28,008 saved runs.
- A fault of the Gremlin reader (F10, ISSUES.md) hit 9 runs without the rule and 3 with it, none of them a known miss. One of the two gains among
  the other touched questions had it in all three runs without the rule, so that gain may not be the rule's alone. No limit depends on it.
- Only Step 15's closed graphs can test the rule fairly.

The small proof (one round, 56 runs, not counted here) agreed: 5 of 5 known misses with the rule, 0 of 5 without.

Data: `data/metrics.json`, made by `data/read_live.py`. The runs themselves stay on this machine because private-1 is private.

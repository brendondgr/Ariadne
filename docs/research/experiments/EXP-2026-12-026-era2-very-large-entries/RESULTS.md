# RESULTS — EXP-2026-12-026

**The repair works on both databases and with the model: neither error came back, and every short value and link was answered.** The first version left one way for a very long
value to reach the model whole, a `filter` that finds nothing (F11). It has the same limit now, and its checks pass too (last section).

Code 98fdfa13, clean tree, V11 off, Qwen 4.0 35B, 29 December 2026, up to 64 runs at once. No run lost the server. The graph and its questions were made for this test, so it says nothing about new graphs.

| Check | Limit | Result | Met |
|---|---|---|---|
| C4, no model | values equal on both databases, the large entry bounded and named in full, old code fails | all 302 values of the six ovens equal to the source on both; 19,992 characters shown of 800,180; the old code reads no oven on Gremlin | yes |
| C5, full test suite | the two known failures only | the same two; live stores reloaded and verified (commit b1750d71) | yes |
| C6, both errors | none in 48 runs | none; the old code had 24 size errors in 48 runs and met the 254-name error in 6 | yes |
| C6, short values and links | at least 11 of 12 pairs right in most runs | 12 of 12, all 36 runs; old code 8 of 12, 24 of 36 | yes |
| C6, the long value | notice in all 12 runs; none denies what it did not read | 12 of 12; none, read by hand | yes |
| C7, private-1 | no size error in 21 runs; the five that were right stay right | no error; 5 of 5 (14 of 15 runs) | yes |

- **The long value:** 7 of the 12 runs state it, and each time the caller gets all 400,000 characters.
- **"What is the final secret?"** stands only at the end of the text. Four of six runs say that they cannot see it, one says so in an answer, and one finds it through a filter (F11).
- **The two questions of private-1 that ended in the error** now end without one, but also without an answer. Both ask for something beyond the tools.
- On Gremlin the old code answered the wide kind's questions too, although it could not describe an oven: the model went round by a filter.

## What limits this

- The bound holds for one look. Many large entries read at once are not bounded together.

## After F11

Code ebeb001d. The limits were written before the runs (PROTOCOL.md, addendum).

| Check | Limit | Result | Met |
|---|---|---|---|
| F11a, 1,646 saved refusals with such a list, no model | up to the limit the same as main's code; only the 72 counted ones change | 1,574 of 1,574 the same, byte for byte; the 72 change, and the largest is now 19,810 characters | yes |
| F11b, C4 with an empty filter | as C4; at most 20,000 characters on both databases | 19,742 on both, where the old code gives 400,433 | yes |
| F11c, 12 runs about the long value | no size error; no result above 21,000 characters; notice in all; none denies what it did not read | none; at most 20,669; 12 of 12; none, read by hand | yes |
| F11d, full test suite | the two known failures only | the same two; live stores reloaded and verified (commit a1eaa767, the same code) | yes |

- Of the 72, 70 are lists and 2 are refusals of a repeated call, which quote the first list. Main's code rebuilds 1,642 of the 1,646 exactly as saved; the other 4 are all such repeats.
- Three of the new tests fail on the code before the change.
- "What is the final secret?" now ends in 6 of 6 runs with "the end is not shown". In the first 48 runs one found it through the filter: the change takes that away.
- One answer of the 12 says that the notes "continue in that style for the whole value", which the model cannot know. The fixed sentence below it says that only the start was shown.

Data: `data/metrics.json` (made by `data/read_live.py`) and `data/c4.json`.

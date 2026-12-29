# RESULTS — EXP-2026-12-026

**The repair works on both databases and with the model: neither error came back, and every short value and link was answered. One way for a very long value to reach
the model whole is left (F11): a `filter` that finds nothing lists the values it compared, uncut.**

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

- The fixed sentence says that only the start of a value was read. In the one run of F11 that was not true: the model had read all of it by the other way.
- The bound holds for one look. Many large entries read at once are not bounded together.

Data: `data/metrics.json` (made by `data/read_live.py`) and `data/c4.json`.

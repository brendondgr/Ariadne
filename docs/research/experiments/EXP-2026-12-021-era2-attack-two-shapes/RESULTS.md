# RESULTS — EXP-2026-12-021 Era 2 Step 14: the same ATT&CK facts in two shapes

## 1. Headline

**On Neo4j the same facts score lower when links are objects: 34 of 40 main answers right, against 39 with links as links
(difference 0.125, 95% interval 0.025 to 0.225). On Gremlin no difference is shown: 38 against 39 (0.025, -0.050 to 0.100).**
Pooled it is 72 against 78 of 80 (0.075, 0.0125 to 0.150); that figure should not be quoted without the two before it. This is one
run per question and database, so part of the gap between the databases may be chance.

## 2. Results table

From `data/metrics.json`. The same 40 answerable questions.

| | Links as links | Links as objects | Difference | 95% interval |
|---|---|---|---|---|
| Neo4j | 39 | 34 | 0.125 | 0.025 to 0.225 |
| Gremlin | 39 | 38 | 0.025 | -0.050 to 0.100 |
| Both, of 80 | 78 | 72 | 0.075 | 0.0125 to 0.150 |

Apart, without a test (Neo4j | Gremlin):

| | Links as links | Links as objects |
|---|---|---|
| Harder right, of 12 | 11 \| 11 | 10 \| 10 |
| Described right, of 3 | 1 \| 1 | 1 \| 1 |
| Beyond the tools (6): right, acceptable, wrong, open | 0, 5, 1, 0 \| 1, 4, 1, 0 | 1, 4, 1, 0 \| 1, 5, 0, 0 |

- **E1 holds:** turned back into links, the object shape gives the 27,669 original links, with no difference.
- **E2: P6 is missed on both shapes, the other checks pass.** 2 of 40 calls without a model fail: `enterprise-attack` is an identifier in the graph, but
  it has no digit, and the look-up does not take it for one. With the model both questions were answered right.

## 3. Interpretation

Five of the six Neo4j misses in the object shape used up their 16 calls. All five describe the entity in other words: finding it takes several calls, and each link then
takes two steps. The prediction (objects score lower) holds on Neo4j and pooled; Gremlin alone does not show it.

## 4. Threats

- ATT&CK is known to Ariadne, so this says nothing about unseen graphs.
- True, but scored wrong beyond the tools: two in the link shape, one in the object shape (a name quoted slightly differently, a date without its time).
- Exits where the answer says plainly that nothing is recorded count as answered: two on Neo4j and three on Gremlin in the link shape.

## 5. Reproduction

As in PROTOCOL.md on febe683c. The metrics are made by EXP-2026-12-020's `data/build_metrics.py`.

## 6. Second round

Code `8ec0fc2c`, one run per question. From `data/metrics.json`, part `second_round`. **ATT&CK was known to Ariadne, so this is no evidence about unseen graphs.**

| | Links as links | Links as objects | Difference | 95% interval |
|---|---|---|---|---|
| Neo4j | 38 | 35 | 0.075 | 0.000 to 0.175 |
| Gremlin | 38 | 34 | 0.100 | 0.025 to 0.200 |
| Both, of 80 | 76 | 69 | 0.0875 | 0.025 to 0.1625 |

- Objects again score lower. In this round the interval excludes zero on Gremlin and touches it on Neo4j; in the first round it was the other way round. The gap between the
  databases is therefore not shown to be more than chance.
- E1 holds again, with no difference. **P6 now passes on both shapes** (40 of 40 calls); the fix came from this pair, so this is no fresh test.
- Harder right: 11 | 11 against 11 | 10 of 12. Described right: 1 | 1 against 1 | 1 of 3. Beyond the tools (right, acceptable, wrong, open): 1, 5, 0, 0 | 1, 5, 0, 0 against 1, 4, 1, 0 | 1, 4, 1, 0;
  both wrong ones are true (a date given without its time).
- Scored right, but false: "G0056 is attributed to campaign C0033" turns the link round, on both shapes and databases; one more on objects, Gremlin. V10 and V11 never acted.

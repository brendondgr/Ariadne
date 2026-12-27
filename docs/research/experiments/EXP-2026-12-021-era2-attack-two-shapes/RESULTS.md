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

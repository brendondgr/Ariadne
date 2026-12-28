# RESULTS — EXP-2026-12-022 Era 2 Step 14: is the Gremlin copy of CypherBench the same graph?

## 1. Headline

Yes, on all five graphs checked, with zero differences. That is 617,787 vertices and 362,857 links, each compared by identifier. The hypothesis held.

## 2. Results table

"Differences" adds up both builds and both checks.

| Graph | Vertices | Links | Differences | Report |
|---|---|---|---|---|
| terrorist_attack | 1,556 | 1,525 | 0 | [terrorist_attack.json](../../../evaluation/cypherbench-gremlin/terrorist_attack.json) |
| flight_accident | 1,683 | 2,212 | 0 | [flight_accident.json](../../../evaluation/cypherbench-gremlin/flight_accident.json) |
| nba | 4,327 | 18,991 | 0 | [nba.json](../../../evaluation/cypherbench-gremlin/nba.json) |
| fictional_character | 28,915 | 40,548 | 0 | [fictional_character.json](../../../evaluation/cypherbench-gremlin/fictional_character.json) |
| company | 581,306 | 299,581 | 0 | [company.json](../../../evaluation/cypherbench-gremlin/company.json) |

- **F1:** zero differences from the converted source, and the counts per label and link type equal the file's.
- **F1b:** the second check, which shares no code with the converter, found zero differences from CypherBench's own file.
- **F2:** the second build of every graph gave the same checksums as the first, for the graph and for what was read back.

## 3. Figures

None.

## 4. Interpretation

The script can be offered as a way to have these five graphs in Gremlin. How to use it, what differs in form (ids, link names, lists) and the licence
are in [the page for it](../../../evaluation/cypherbench-gremlin/README.md). Nothing has been published; that is a separate decision.

## 5. Threats to validity

- **Five of eleven graphs.** The other six were not downloaded and nothing is claimed of them.
- The second check cannot tell a list of one from a single value, because Gremlin's reply does not. The first check is told which properties are lists.
- Aliases, descriptions, sources and relation numbers of the file are left out on purpose, as CypherBench's own schema does. Both checks leave them out too.
- One server version, `tinkerpop/gremlin-server:3.8.0`. Amazon Neptune was not tested.
- Same facts do not mean same query results or speed. No question was asked here.

## 6. What surprised us

Nothing in the copies. The first run's second check was itself wrong ([ISSUES](ISSUES.md)).

## 7. Follow-ups

Whether to publish it, and whether to check the other six graphs (349 MB to 2.41 GB each).

## 8. Reproduction

```bash
docs/research/experiments/EXP-2026-12-022-era2-cypherbench-gremlin-copy/data/run.sh <folder>
uv run python docs/research/experiments/EXP-2026-12-022-era2-cypherbench-gremlin-copy/data/build_metrics.py <folder>
```

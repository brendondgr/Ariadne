# CypherBench's graphs in Gremlin

[CypherBench](https://github.com/megagonlabs/cypherbench) ships its graphs for Neo4j. `scripts/cypherbench_mirror.py` puts the same
graphs into a Gremlin server, so that one question can be asked of both kinds of database. It reads CypherBench's own file, writes
the graph, reads all of it back and compares every item.

**Checked: five of CypherBench's eleven graphs**, the ones in the table. Nothing is claimed of the other six.
No graph data is in this repository, only counts and checksums.

| Graph | Vertices | Links | Differences | Report |
|---|---|---|---|---|
| terrorist_attack | 1,556 | 1,525 | 0 | [terrorist_attack.json](terrorist_attack.json) |
| flight_accident | 1,683 | 2,212 | 0 | [flight_accident.json](flight_accident.json) |
| nba | 4,327 | 18,991 | 0 | [nba.json](nba.json) |
| fictional_character | 28,915 | 40,548 | 0 | [fictional_character.json](fictional_character.json) |
| company | 581,306 | 299,581 | 0 | [company.json](company.json) |

Every graph was built twice, each time in a new and empty server. Both builds gave zero differences and the same checksums. A second check
that shares no code with the converter agreed. The record is
[EXP-2026-12-022](../../research/experiments/EXP-2026-12-022-era2-cypherbench-gremlin-copy/RESULTS.md); each graph's report is beside this page.

## Build one

1. Download `<graph>_simplekg.json` from the folder `graphs/simplekg/` of
   [the benchmark's dataset](https://huggingface.co/datasets/megagonlabs/cypherbench). Compare its checksum with the report's `source_sha256`.
2. Start an empty Gremlin server. It keeps the graph in memory, so a restart empties it:

   ```bash
   docker run -d --name cypherbench-gremlin -e JAVA_OPTIONS="-Xmx7g" -p 127.0.0.1:8182:8182 tinkerpop/gremlin-server:3.8.0
   ```

   7 GB of heap was enough for `company`, the largest one checked.
3. Load and compare. The command ends with an error if one item differs, and refuses a server that is not empty:

   ```bash
   uv run python scripts/cypherbench_mirror.py nba --file nba_simplekg.json --gremlin ws://localhost:8182/gremlin --report nba.json --ids nba.ids.json
   ```

`graph_sha256` and `read_back_sha256` in your report should be the ones in the table's reports.

## How the copy differs from the file

- **Ids.** A vertex has the property `id` with a value such as `NODE-12`. `--ids` writes the table from these to CypherBench's `eid`
  (`Player#Q1000791`), which holds the Wikidata number.
- **Link names** are in capitals with underscores: `playsFor` is `PLAYS_FOR`.
- **Properties** are the name and those that the graph's schema lists, as in CypherBench's own Neo4j copy. The file's aliases, descriptions,
  sources and relation numbers are left out. An empty (`null`) value is left out.
- **Lists.** If a property is a list on some entities of a kind and one value on others, it is a list on all of them, because
  Gremlin's reply does not tell a list of one from a single value.
- All rules are at the top of `utils/kg_builder/external.py`. They dropped no value, renamed no property and left out no link in these five graphs.

The comparison allows two differences and no others: numbers within one part in a thousand million, and the order inside a list.

## Not covered

- The benchmark's questions. They are written in Cypher; no Gremlin version of them is offered here.
- Speed, and any Gremlin server but the one above. Amazon Neptune was not tested.

## Licence

CypherBench's dataset card says Apache-2.0. Its graphs were made from Wikidata, whose facts are CC0. If you use a copy, cite the
benchmark: *CypherBench: Towards Precise Retrieval over Full-scale Modern Knowledge Graphs in the LLM Era*, [arXiv 2412.18702](https://arxiv.org/abs/2412.18702).

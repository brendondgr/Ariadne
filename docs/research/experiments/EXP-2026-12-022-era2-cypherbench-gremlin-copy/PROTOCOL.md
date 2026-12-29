# PROTOCOL — EXP-2026-12-022 Era 2 Step 14: is the Gremlin copy of CypherBench the same graph?

> Written on 2026-12-27, before the runs recorded here. Two of these copies (nba and company) and fictional_character had already been
> loaded and compared by the graph protocol of EXP-2026-12-020; here each is rebuilt from CypherBench's file with the script a reader would use.

## Question

Does `scripts/cypherbench_mirror.py` put CypherBench's graphs into Gremlin with nothing lost, added or changed?

## Hypothesis

Yes, on all five graphs whose files are on this machine.

## Setup

One new and empty `tinkerpop/gremlin-server:3.8.0` per build, thrown away after it. No language model.

## Data

CypherBench's own files (`graphs/simplekg/`): flight_accident, terrorist_attack, nba, fictional_character, company. That is five of its
eleven graphs. No question of the benchmark is read.

## Metrics

- **F1, the same graph:** zero differences between the converted source and everything read back, by identifier: vertices, labels,
  properties, edges with repeats. The counts per label and per link type equal the file's, counted without the converter.
- **F1b, a second check** (`data/check_against_file.py`) that shares no code with the converter compares every entity and
  every relation of the file with the copy. Zero differences.
- **F2, a rebuild:** a second build in another empty server gives the same two checksums.

## Baselines

None.

## Procedure

`data/run.sh <folder>`: each graph twice. Compared as the script's text says: numbers within 1e-9, no order inside a list.

## What would falsify this

One difference on a graph. That graph is then left out of the published list, and the difference is reported.

## Deviations

None.

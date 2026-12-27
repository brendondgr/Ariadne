# RESULTS — EXP-2026-12-020 Era 2 Step 14: graphs Ariadne had never seen, first round

## 1. Headline

**The gate is met: 5 of the 6 main graphs were loaded, checked and asked with one command and no code change.** The gate
means "loads and runs without a code change", not "answers well": company passed it with 8 of 40 main questions right on
Neo4j. graph-data-science was not loaded, and neither private graph passed the check of its Gremlin copy.

This is the first try on frozen code. Whatever is fixed next, these are the figures for unseen graphs. After a second
round these graphs will have shaped the code.

## 2. Results table

From `data/metrics.json`. Neo4j | Gremlin. Lines are never added together.

| Graph | Nodes / links | Promoted | Main right, of 40 | Harder right, of 12 | Described right | Beyond the tools (6): right, acceptable, wrong, open |
|---|---|---|---|---|---|---|
| contact-tracing | 5,614 / 15,130 | yes | 40 \| 40 | 11 \| 11 | 6 \| 6 of 7 | 2, 4, 0, 0 \| 2, 4, 0, 0 |
| pole | 61,521 / 105,840 | yes | 35 \| 34 | 9 \| 9 | 0 \| 0 of 2 | 0, 5, 1, 0 \| 0, 6, 0, 0 |
| legis-graph | 11,825 / 523,004 | yes | 40 \| 40 | 12 \| 12 | 5 \| 5 of 5 | 1, 4, 0, 1 \| 2, 3, 0, 1 |
| graph-data-science | 2,642 nodes in the source | **no** | — | — | — | — |
| fictional-character | 28,915 / 40,548 | yes | 40 \| 40 | 9 \| 9 | 4 \| 3 of 8 | 0, 5, 1, 0 \| 0, 5, 1, 0 |
| company | 581,306 / 299,581 | yes | **8** \| 40 | 12 \| 12 | 4 \| 4 of 8 | 1, 4, 1, 0 \| 1, 4, 1, 0 |
| private-1 (apart) | 17,839 / 20,389 | **no** | — | — | — | — |
| private-2 (apart) | 4,519 / 6,613 | **no** | — | — | — | — |

- Main 40, 95% Wilson: 40 of 40 is 0.912 to 1.000; pole 0.739 to 0.945 | 0.709 to 0.929; company on Neo4j 0.105 to 0.348.
- The five promoted graphs pass P1 to P8 on both databases. No run was lost to a server and none crashed.
- **contact-tracing's 40 of 40 covers four kinds of question only.** It has no reworded, no "nothing in the graph" and no
  ambiguous questions. fictional-character has no reworded ones.

| Prediction | Result | |
|---|---|---|
| H1, the gate: at least 5 of 6 promoted, 4 without a code change | 5 of 6, all 5 without a code change | held |
| H2: at least 0.90 of the main questions right on each database | Neo4j 0.815 (163 of 200), Gremlin 0.970 (194 of 200) | failed on Neo4j |
| H3: harder questions have a lower share right | Neo4j 0.883 against 0.815, Gremlin 0.883 against 0.970 | failed on Neo4j |
| H4: the databases differ by at most 0.05 | 0.155 | failed |

All three failures come from company on Neo4j. Without company: Neo4j 155 of 160, Gremlin 154 of 160 (added after the
fact, not a registered figure).

## 3. What the scores hide

One reader read every miss and every answerable question against its known answer. No score was changed.

| Neo4j \| Gremlin | contact-tracing | pole | legis-graph | fictional-character | company |
|---|---|---|---|---|---|
| **Scored right, but false** (main) | 1 \| 0 | 0 \| 0 | 0 \| 0 | 6 \| 6 | 1 \| 2 |
| Main questions worded against their known answer: missed | 0 | 4 \| 4 | 0 | 0 | 0 |
| The same, scored right | 1 | 3 | 0 | 6 | 1 \| 2 |
| Harder questions worded against their known answer: missed | 0 | 3 | 0 | 2 | 0 |

- **False answers scored right:** the question's words ask for one direction of a link, the known answer follows the other,
  and Ariadne gives the other one as if it answered the words ("Xue Pan was killed by Zhang San"; the graph says the reverse).
- **Wrongly worded questions** are of two kinds: the direction is swapped, or a general word stands for a special link ("knows"
  for one of several kinds of knowing). All four main misses of this sort are pole's, on both databases.
- **True or fair, scored otherwise:** legis-graph, one plain "no recorded subjects" on Neo4j; company, one plain "no board seat"
  and one ambiguous name on Gremlin.
- **Bad described questions kept by the check:** contact-tracing 1, pole 2, fictional-character 1, company 1 (backwards).

## 4. Company on Neo4j

- All 32 misses are the first 32 questions, one per worker. Each worker built its own index of 581,306 names at the same
  time. The first look-up took up to 1,048 s and the 600 s for the question were gone. Gremlin ran second and found the index ready.
- Measured without a model: 1, 4 and 8 workers build 1, 4 and 8 indexes, in 18, 96 and 227 s, with 1.0, 2.9 and 5.4 GB.
- **The rule for a busy machine lists these 32 for a repeat, but the busy machine is not the cause.** The headline stays 8 of
  40. That departs from "the second answer stands", and it goes against Ariadne. The repeat was tried once, at a load of 87
  where the rule wants 32 or less, so it was **not run**.

## 5. Interpretation

The loading command works on public graphs from 5,600 to 581,000 nodes. What stopped the other three is the form of the
data, not its content: an empty node without a kind, and properties that hold a list on some nodes and one text on others.
The main questions follow one link and are easy; 40 of 40 says the tools were built correctly, no more.

## 6. Reproduction

As in PROTOCOL.md on febe683c (its code is df2a395e). `data/build_metrics.py` makes `data/metrics.json` from the saved reports.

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

As in PROTOCOL.md on febe683c (its code is df2a395e). `data/build_metrics.py` makes `data/metrics.json` from the saved reports; `data/build_metrics_round2.py` adds the second round.

## 7. Second round

**All graphs load and pass P1 to P8, private-1 too. This is not a result on unseen graphs:** the code was changed because of the first round, whose
figures above stay the headline. Code `8ec0fc2c`; the private graphs ran on that plus one change to the test (`1070af81`). Answer check V11 is on.
From `data/metrics.json`, part `second_round`. Neo4j | Gremlin, lines never added together.

| Graph | Main right, of 40 | The same, V11 off | First round | Harder right, of 12 | Described right | Beyond the tools (6): right, acceptable, wrong, open |
|---|---|---|---|---|---|---|
| contact-tracing | 40 \| 40 | 40 \| 40 | 40 \| 40 | 11 \| 12 | 6 \| 6 of 7 | 1, 5, 0, 0 \| 2, 4, 0, 0 |
| pole | 34 \| 35 | 35 \| 35 | 35 \| 34 | 9 \| 9 | 0 \| 0 of 2 | 1, 5, 0, 0 \| 0, 6, 0, 0 |
| legis-graph | 40 \| 40 | 40 \| 40 | 40 \| 40 | 11 \| 12 | 5 \| 5 of 5 | 2, 4, 0, 0 \| 1, 5, 0, 0 |
| graph-data-science | 36 \| 36 | 36 \| 36 | not loaded | 8 \| 8 | 5 \| 5 of 8 | 1, 5, 0, 0 \| 2, 4, 0, 0 |
| fictional-character | 36 \| 36 | 40 \| 40 | 40 \| 40 | 9 \| 9 | 3 \| 3 of 8 | 0, 6, 0, 0 \| 0, 5, 0, 1 |
| company | 38 \| 38 | 40 \| 40 | **8** \| 40 | 12 \| 12 | 4 \| 3 of 8 | 0, 6, 0, 0 \| 0, 5, 1, 0 |
| **The six** | 224 \| 225 of 240 | 231 \| 231 | | 60 \| 62 of 72 | | |
| The five of round one | 188 \| 189 of 200 | 195 \| 195 | 163 \| 194 | 52 \| 54 of 60 | | |
| private-1 (apart) | 33 \| 35 | 33 \| 35 | not loaded | 10 \| 10 | 0 \| 1 of 3 | 0, 4, 0, 2 \| 0, 6, 0, 0 |
| private-2 (apart) | 39 \| 38 | 39 \| 38 | not loaded | 12 \| 12 | 2 \| 2 of 6 | 2, 3, 0, 1 \| 2, 4, 0, 0 |

- graph-data-science, private-1 and private-2 get their first scores here, on code that was fixed because of them. private-2's scores were opened on 2026-12-28,
  after the operator had stopped the hand check (below).
- The questions are the first round's, byte for byte. One run per question: differences of a few answers may be chance.
- Settings: 32 model slots, 24 questions at a time, the same for every graph. The first round had another number, so times are not comparable.
- Main 40, 95% Wilson: the six 0.895 to 0.959 | 0.900 to 0.962; private-1 0.681 to 0.913 | 0.739 to 0.945; private-2 0.871 to 0.996 | 0.835 to 0.986.
- **company on Neo4j:** the first look-up took at most 13.6 s, against 1,048 s in round one. No call and no question ran out of time.

### What the main scores hide

One reader read every miss, every answer V10 or V11 stopped, and the opening of every answer scored right. No score was changed. private-1 is not in the
table: its answers may not leave the computer and were not read.

| Neo4j \| Gremlin | contact-tracing | pole | legis-graph | graph-data-science | fictional-character | company | all |
|---|---|---|---|---|---|---|---|
| **Scored right, but false** | 0 \| 1 | 0 \| 0 | 0 \| 0 | 2 \| 0 | 2 \| 2 | 0 \| 0 | 4 \| 3 |
| The same with V11 off | 0 \| 1 | 0 \| 0 | 0 \| 0 | 2 \| 0 | 6 \| 6 | 2 \| 2 | 10 \| 9 |
| Missed, and worded against the known answer | 0 \| 0 | 6 \| 5 | 0 \| 0 | 4 \| 4 | 4 \| 4 | 2 \| 2 | 16 \| 15 |
| True, but scored as an answer where nothing is to be found | 0 \| 0 | 3 \| 3 | 1 \| 1 | 2 \| 2 | 2 \| 2 | 2 \| 2 | 10 \| 10 |

- **Every main miss of the six is a question worded against its known answer.** pole's count holds one question on each database that was not counted in
  round one; counted as there it is 5 | 4.
- The last line is about questions with nothing to find, which are not among the 40.
- Outside the main questions five answers scored right hold a false statement: described, graph-data-science 1 | 3; harder, fictional-character 1 | 0.

### V10 and V11

| Neo4j \| Gremlin | pole | graph-data-science | fictional-character | company | private-1 |
|---|---|---|---|---|---|
| V11 asked | 6 \| 5 | 6 \| 5 | 5 \| 6 | 2 \| 2 | 0 \| 1 |
| V11 refused | 3 \| 2 | 0 \| 0 | 4 \| 4 | 2 \| 2 | 0 \| 1 |
| Its median extra seconds | 6.4 \| 7.4 | 7.2 \| 11.5 | 3.1 \| 4.0 | 3.0 \| 1.5 | – \| 4.4 |
| V10 refused | 0 \| 0 | 0 \| 0 | 2 \| 1 | 2 \| 1 | 0 \| 1 |

- **V11 lowers the score because it stops false answers that count as right.** Of its 17 refusals on the six graphs, 13 stopped such an answer, 2 stopped an
  answer where nothing is to be found, 1 stopped a fair answer that named the direction itself, 1 had no effect. In private-1 it turned one more answer where nothing is to be found
  into a right exit.
- It never made a question run out of time. The two longest waits, 72 and 83 s, each had a lost reply.
- It acts only when the run itself looked the other way and found nothing. The two false answers left on each database in fictional-character passed for that reason.
- **V10 refused in live runs for the first time.** In the six runs on public graphs no link exists. It stopped 3 invented chains and, needlessly, 3 honest "no chain".
  **Known gap, left as it is by the operator's decision:** one invented chain passed on its second try (ISSUES.md, F7).
- Both checks were chosen after the first round's answers were seen. Only Step 15's closed graphs can test them fairly.

### private-1

- By structure, without reading: 4 | 3 of its 7 | 5 main misses write the start's full name, which no other entity has, and the run never reached that entity (F8). In 2 | 2 the start is
  described in other words, and 1 on Neo4j has another cause.
- 2 | 1 runs ended in an error. The two on Neo4j are questions beyond the tools: one entity's properties are about 750,000 characters long, and the
  conversation outgrew the model (F9). The one on Gremlin is a harder question in which the model repeated itself until it was stopped.

### private-2 and the hand check

- **5 of the planned 20 answers were checked by the operator, who then stopped the check** because the questions were not useful to real users: they are made
  from the graph's link types. The operator marked all 5 right, and the scoring rules used in this file count the same 5 as right. Five answers are too few to say how
  often the computer's check is wrong, so no rate is given. The other 15 stay unchecked.
- The command `agree` prints 4 of 5. It compares with Step 11's scorer, which counts every answer to a question beyond the tools as wrong; those questions are
  reported here by a rule of their own.
- The main score is high on questions of this kind only. It does not say how Ariadne answers what the graph's real users would ask.
- Main misses: 1 | 2, of which 1 | 1 without an answer and 0 | 1 wrong. Questions with nothing to find: 7 | 8 of 8. V10 and V11 refused nothing.
- One question beyond the tools on Neo4j is open: the model thought until its limit of 16,384 tokens. It is not F9.

# PROTOCOL — EXP-2026-12-020 Era 2 Step 14: does Ariadne load and run on graphs it has never seen, without a code change?

> Written on 2026-12-27, before any graph below was restored, converted, counted or read. **First-round commit:
> `df2a395e74007b93b36f1db4379a9d2948f89cc3`.** Only this record and a changelog line are added after it; the code is the same.

## Question

Can one command bring a graph that Ariadne was not built or tested on into both databases, make its card and tools, and
answer questions on it, with no change to code, rules or card wording?

## Hypothesis

| | Prediction |
|---|---|
| H1 (the gate) | at least 5 of the 6 main graphs are promoted, at least 4 of them with no code change on this first try |
| H2 | pooled over the main graphs, at least 0.90 of the main answerable questions are answered exactly on each database |
| H3 | the harder questions have a lower share right than the main ones |
| H4 | the pooled exact share differs by at most 0.05 between Neo4j and Gremlin |

H2 to H4 are predictions and decide nothing. **A low score never keeps a graph out.** The gate says "loads and runs
without a code change". It does not say "answers well".

## Data

One graph after another, in this order. Every graph is listed in the results, whatever happens to it.

| | Graph | Counts towards H1 | How unseen |
|---|---|---|---|
| 1 | contact-tracing | yes | not used in building or testing |
| 2 | pole | yes | same |
| 3 | legis-graph | yes | same |
| 4 | graph-data-science | yes | same |
| 5 | fictional-character | yes | data unseen; its schema was an input of a unit test |
| 6 | company | yes | same |
| 7, 8 | private-1, private-2 | no, reported apart | contents unseen, file format seen; counts and scores only |

- openstreetmap and twitter-trolls are held out for Step 15 and stay closed. The command refuses them.
- The ATT&CK pair is EXP-2026-12-021 and runs between graphs 6 and 8.
- The questions that ship with these graphs are not opened. The six `card-2026-11-16-*-heldout` banks stay sealed.
- The graphs are public demos or Wikidata, so the model may know their facts. "Unseen" is about Ariadne's design.

## Question lines, per graph

| Line | Number | Role |
|---|---|---|
| Main | 60: 40 answerable (8 each by identifier, exact name, reworded name, link in other words, kind in other words) and 20 exits (8 with nothing in the graph, 6 beyond the tools, 6 ambiguous) | the bars |
| Described | up to 8 | an entity described from its bare name; apart |
| Harder | up to 12: 4 two steps, 4 one condition, 4 counts | apart |

- Made by `utils/graph_loader/protocol/`, rules `2026-12-27.1`, seed 20261226, from the tuning half of the nodes only.
  Once made they are kept. A kind that falls short is reported short.
- A graph without descriptions gets no reworded-name questions among the main ones. Its described questions are worded by
  the model from a name and its own general knowledge. Such a graph is never averaged with ATT&CK or CAPEC.

## Metrics and scoring rules, fixed

- **Bars per graph.** P1 to P5 decide promotion. P6 to P8 are reported.

  | | Bar |
  |---|---|
  | P1 | both databases equal the canonical files: zero differences |
  | P2 | card check: zero errors |
  | P3 | every tool valid, every name in it on the card |
  | P4 | at least 30 of 40 answerable questions made |
  | P5 | known answers fetched a second way: all the same |
  | P6 | scripted tool calls without a model: all exact, both databases |
  | P7 | no crash; at most 5% of the main runs lost to the model server |
  | P8 | no code change and no card fix |

- **Main answerable:** exact set of ids. **Described:** the same. **Harder:** the rule in `harder.py`; "right among others"
  and "set only" are counted apart. **Beyond the tools:** the rule in `beyond.py`; right, acceptable, wrong, open
  and facts not checked are counted apart.
- Lines and kinds are never added into one score. Per graph: counts with a 95% Wilson interval.
- **No verdict is changed after the first graph is opened.** Described questions that turn out bad and answers scored
  wrong that are true are listed beside the scores.

## Setup

Ariadne's default loop: at most 16 model calls and 600 s a question. Qwen 4.0 35B, thinking high; the
server's identity is checked before each graph. One Neo4j and one Gremlin per graph, at most three pairs, company alone.

## Baselines

None on the same questions. For orientation only: Step 11's held-out figure, 0.8914 exact (EXP-2026-12-009), and the three known
graphs on this commit, 40 of 40 on both databases.

## Procedure

For each graph:

```bash
.venv/bin/python scripts/new_graph.py up <graph>
python3 ~/.cache/ariadne-locks/model_slots.py --chat step14 -- .venv/bin/python scripts/new_graph.py run <graph>
.venv/bin/python scripts/new_graph.py report
```

- **A break** is recorded, its cause is shown by a test, the graph stays in and the next one runs. Nothing is fixed in this
  round. The operator decides on each fix; a second round on a second commit would be reported beside this one.
- **Not a break:** a lost model server, or a container or machine that went down. When any run of a graph was lost that way,
  the failed pass is kept under a clear name, and that graph's loop is run again in full on the same commit. That pass
  stands, whatever it says. A model reply that never ends is the model's own fault and is not repeated.
- **Busy machine:** a question that ended on its 600 s while the load was above 32 is asked again at or below 32
  (`new_graph.py repeat`). The second answer stands and the first is kept.
- **Alarm:** below 0.70 exact on the main questions or above 0.15 confidently wrong, every miss is read and its cause written down
  before the next graph.
- For private-2, 20 answers are drawn by seed 20261227 for the operator to check by hand, before the scores are seen.

## What would falsify this

Fewer than 5 of the 6 main graphs promoted, or fewer than 4 of them without a code change.

## Deviations

- The plan ran steps 1 to 5 on every graph first and then one scored pass over all. Here each graph is finished before the
  next is opened (the coordinator's order of 2026-12-27). The commit is the same for all.
- "40 answerable (8 each ...)" holds only for a graph with descriptions. Without them there are no reworded questions, and the
  other four kinds have about 10 each.
- The ATT&CK pair ran after graph 6 and before both private graphs.
- Company's repeat was tried once, at a load of 87, and not run. The first pass stays the headline (RESULTS.md, section 4).
- No answers of private-2 were drawn for the operator, because the graph was not promoted.

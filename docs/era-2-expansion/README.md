# Era 2 — Ariadne as an agent that other systems call (from 2026-10-20)

*First written 2026-10-26, brought up to date 2026-12-30. What we started with is
[era 1](../era-1-challenge/README.md).*

**Status, 2026-12-30.** The work was cut into 16 steps, and steps 1 to 15 are finished. Ariadne
is an agent loop over typed, read-only tools made from a graph's source card. It can be called from
Python, the command line, the web workbench and MCP. When a name belongs to several entries it
lists the answer for each, or asks back. One command takes a new graph through loading, checking and
testing.

**The study that closed step 15 missed its main claims.** It is not shown that Ariadne gives fewer
confident wrong answers than the same model writing its own queries, and Ariadne uses about 2.5 times
the tokens of free Cypher. See [What the study found](#what-the-study-found).

## The two halves of the project

- **Era 1 (June 8 to October 19, 2026), finished:** the Innovation Challenge prototype and its research, experiments
  `EXP-2026-07-001` to `EXP-2026-09-029`.
- **Era 2 (from 2026-10-20):** this section, experiments `EXP-2026-11-001` to `EXP-2026-12-029`.

Both share one record, [`docs/research/`](../research/README.md).

## The goal, in the operator's words

Ariadne becomes **its own agent that other systems call** to read knowledge graphs and get
the correct information back, as fast and as accurately as possible. Priorities: accuracy,
then speed, then robustness.

It must work on **any** knowledge graph. Per graph, only two things change: the source card
(built automatically) and the specialist for that graph's backend. Nothing in the controller,
the request format or the tests may be specific to cybersecurity or to the current three
graphs.

## How to use it

| To | Read |
|---|---|
| Ask from a terminal or the workbench, load a new graph | [`../commands.md`](../commands.md) |
| Call Ariadne from Python or over MCP | [`sub-agent-interface.md`](sub-agent-interface.md) |
| Know how the agent decides | [`agent-loop.md`](agent-loop.md), the rules its code is tested against |
| Know how it finds entries by name | [`grounding-and-routing.md`](grounding-and-routing.md) |
| Know what the typed operations mean | [`operator-algebra.md`](operator-algebra.md) |
| Know how the study was set up | [`step-15-ways.md`](step-15-ways.md), [`step-15-closed-graphs.md`](step-15-closed-graphs.md), [`step-15-closed-graphs-check.md`](step-15-closed-graphs-check.md) |

## What each step built

Figures are the experiments' own. The full list is in [`../research/INDEX.md`](../research/INDEX.md).

| Step | What it built or measured | Record |
|---|---|---|
| 1 | Preparation before any measurement. No experiment. | — |
| — | Three kill tests in November. Asking whenever readings of a question disagree, and thresholds set without labels, failed their rules. One typed request compiled to both languages gave the same result on Cypher and Gremlin, but its format covered too few questions of a held-out benchmark (0.240 and 0.218 exact against 0.693 and 0.684 for free Cypher). | `EXP-2026-11-001` to `006` |
| 2 | One layer for calling models: a registry that checks which model answers, one tool-call format, every repair of a reply logged. | `EXP-2026-11-007` |
| 3 | The append-only run log and the answer envelope. A run stopped at any of 12 points resumed to the same envelope. | `EXP-2026-11-008` |
| 4 | Where the planned pipeline loses answers: mainly by choosing the wrong relation (59 of the rules planner's 77 empty answers). | `EXP-2026-11-009` |
| 5 | Exact sets with exact totals, kept on the server under a handle. Nothing is cut silently. | `EXP-2026-11-011` |
| 6 | Questions with known answers made from a card alone: 837 for ATT&CK and CAPEC. | `EXP-2026-11-012` |
| 7 | Small decision models tested on closed choices. None earned a decision alone. | `EXP-2026-11-013`, `014` |
| 8 | The tool catalog made from the card. As a replacement for the pipeline's hand-off it missed all four gates and was not shipped there; the tools are what the agent uses. | `EXP-2026-11-015` to `019` |
| 9 | An operator set with written meaning, compiled to Cypher and Gremlin: 0 disagreements on 9,391 instances. Showing the operators to the planner was not shown to be harmless, so both switches are off (D-040). | `EXP-2026-11-020` to `022` |
| 10 | A path without a model: right on 213 of 390 sealed questions, against 112 before. Of the answers it gives 0.789 are right, and the bar was 0.98, so its router is off. | `EXP-2026-11-023`, `024` |
| 11 | The agent loop. On 404 sealed questions: 0.8914 exact of the answerable ones, 0.0604 confidently wrong, 0.9473 exact of the answers given (gate 0.90). On the development set that last figure is 0.8428, below the gate. On by default since D-043. | `EXP-2026-12-001` to `013` |
| 12 | Shared names: each entry's list, up to four, above that a question back. Every list was given on 0.955 of the ambiguous questions, against 0.071 without the rules. On by default since D-044, although the live check of a last fix missed one of its eight bars. | `EXP-2026-12-014` to `016`, `023` |
| 13 | The Python interface and the MCP server: 21 of 21 replays identical through both. The protection against planted text missed its gate twice and is off. | `EXP-2026-12-017` to `019`, `024` |
| 14 | One command for new graphs. On the first try 5 of 6 public graphs loaded and ran without a code change; on them 163 of 200 main questions were right on Neo4j and 194 on Gremlin. Neither of the two private graphs passed that round; both loaded in the second, after fixes. | `EXP-2026-12-020` to `022`, `025` to `027` |
| 15 | The study: Ariadne against the same model writing its own queries, and one question over two databases. | `EXP-2026-12-028`, `029` |

## What the study found

One model, Qwen 4.0 35B, in every way of answering. The gates were fixed before the runs.

### One graph at a time (`EXP-2026-12-028`)

362 questions on four graphs (ATT&CK, CAPEC, openstreetmap, twitter-trolls), three repeats, 5,430 runs. Differences are in
points, with 95% intervals.

| Gate | Asked for | Result | |
|---|---|---|---|
| G1 confidently wrong, Ariadne minus free Cypher, on Neo4j | below 0, interval too | -0.4 (-2.0 to +1.2) | **missed** |
| G2 exact, Ariadne minus free Cypher, on Neo4j | at least -5 | -2.0 (-3.9 to -0.3) | passed |
| G3 exact, Ariadne minus free Gremlin, on Gremlin | at least +10 | -0.7 (-2.9 to +1.4) | **missed** |
| G4 same outcome for Ariadne on both databases | at least 99% | 95.3% | **missed** |
| G5 exact, of the answers Ariadne gives | at least 90% | 94.3% on Neo4j, 93.3% on Gremlin | passed |

| Way | Exact | Right in all | Confidently wrong | Tokens a run |
|---|---|---|---|---|
| The model's own Cypher | 76.1% | 93.6% | 4.9% | 22,189 |
| The model's own Gremlin | 74.3% | 91.5% | 6.7% | 26,852 |
| Ariadne on Neo4j | 74.0% | 91.3% | 4.5% | 55,941 |
| Ariadne on Gremlin | 73.6% | 90.4% | 5.2% | 55,497 |
| Ariadne on Neo4j, with Cypher as an extra tool | 75.5% | 93.3% | 5.5% | 59,477 |

"Right in all" adds the right "there is none" to the exact answers.

- **Under the stricter scoring rule all five gates are missed,** and Ariadne is confidently wrong more often than free Cypher (15.6% against 10.4%).
  The rule used above was chosen before the run.
- **G4 in context,** looked at afterwards: two repeats on the *same* database agree in 94% to 95% of pairs, so 99% was out of reach.
- **An audit of the scoring** changed no gate.

### One question over two databases

- **Ariadne, 60 questions over ATT&CK and CAPEC** (`EXP-2026-12-028`): right in 90.6% of runs with the graphs in two engines and in 85.6%
  with both in one database, a difference of +5.0 points (-0.6 to +10.6). No loss from splitting is measured. By the stricter rule the split is worse (exact -10.6, -17.2 to -4.4).
- **Against the model's own Cypher and Gremlin** (`EXP-2026-12-029`): **the mark is missed.** Ariadne is ahead by 7.2 points as scored (+1.1 to +13.3)
  and by 5.6 after a blind reading (-0.6 to +11.7); both intervals had to be above 0. The model can do it too. That Ariadne is needed is not shown, which is no evidence that there is no lead.
  Ariadne used 1.7 times the tokens.

## Known gaps

- **Planted text can steer look-ups.** With texts written for it, a look-up was caused and carried out in 135 of 250 runs, and in 67 with the protection on
  (`ARIADNE_UNTRUSTED_WRAP`, off by default). The look-ups only read, but the answer can be wrong. `EXP-2026-12-024`, Q67.
- **Questions that ask for a number.** On 25 of them Ariadne on Neo4j is scored exact in 36.0% of runs and free Cypher in 66.7%; corrected by the audit, 77.3% and 96.0%.
- **The scorer does not read sentences.** For a list or a number it reads only the results a reply cites. Of 132 audited misses on questions the graph can answer, readers call 82 right. Q69.
- **One model.** The study and the new graphs were run with Qwen 4.0 35B only. On step 11's held-out questions, after they had been opened, two other models were run too (`EXP-2026-12-011` to `013`).
- **Reversed links.** "Who did X to Y" can be answered the wrong way round. The check for it, V11, is off by default (`ARIADNE_AGENT_V11`, D-045). In the study it changed 4 replies, all on one question, and no score.
- **Shared names over several graphs.** The rules for shared names and the checks V10 and V11 read one graph; a question put to several graphs at once goes without them.

## Known defects and limits, checked against the code on 2026-12-30

| What | State |
|---|---|
| The Neo4j connector stopped at 1,000 rows with no flag (`utils/specialists/cypher/connector.py`) | **Fixed in step 5.** The limit is still there (`max_result_rows`, 1,000 by default), but the connector says when more rows exist, and the pipeline's result is then `partial`. The agent's tools do not use this connector: a set may hold 2,000,000 entries, and one that is cut is marked incomplete. |
| The Python interface and the MCP server read only `NEO4J_URI` and `GREMLIN_URI` (`utils/agent/api.py`) | Open. They ignore `ARIADNE_ENDPOINT_<DATASET>`, so a second graph with a store of its own is reached from the command line and the workbench, not from there. |
| `aggregate`, `group`, `rank` and `verify` are described in the catalog but not offered to the agent (`utils/agent/catalog.py`) | Open. Such a question should end as `not_expressible`. |
| `ARIADNE_AGENT_LOOP` has no effect on `--ask`, the workbench's agent, Python or MCP | These always run the loop. The switch is read only by `answer_request` in `utils/orchestration/main.py`, which none of them calls. |
| `ARIADNE_GROUND_DECIDER` is described in the grounding rules | No code reads it. |
| A new graph is not joined to others by itself | By design. A join needs a key declared in `utils/planner/join_keys.py`. |

## What it started from

| Measurement | Figure | Where |
|---|---|---|
| Correctness given a correct plan, no model in the answer path | 0.9005 (n=282) | `EXP-2026-09-018` |
| Gold coverage, authored plan → the system's own planner | 0.8611 → 0.4797 (−0.3814, n=284) | `EXP-2026-09-019` |
| Questions where the planner retrieved nothing and the authored plan did | 77 of 284 | `EXP-2026-09-019` |
| Records-exact by wording tier: original, synonym verb, named entity, paraphrased name, description | 1.0000, 0.4667, 0.0990 (0.3762 after fixes), 0.0000, 0.0000 | `EXP-2026-08-020`, `EXP-2026-09-025` |
| Wrong entity when an LLM picked from a reranked list | 35% | `EXP-2026-09-028` |
| Deterministic path, median per question, single user | 0.006 s | `EXP-2026-09-016` |

## The operator's requirements of 2026-10-26, and where they stand

1. **Exact results.** Nothing that belongs in the answer may be dropped; the controller's *view* may be bounded. **Built:** the model sees a
   sample and the exact total, the answer lists every member, and a set that was cut makes the answer `partial`.
2. **Graph-universal.** Allowed values come from whichever card is loaded. **Built,** and tried on graphs from outside cybersecurity (step 14).
3. **More than one model.** Every test must be runnable across a set of models, with the served model recorded on every call. **Partly:** the registry
   (`utils/llm/models.yaml`) and the record on every call exist, but the study used one model.
4. **Decision models on their own server.** **Tested** in step 7: one model at a time, and none is used by default (D-039).
5. **Errors that teach.** A refused request says what to fix and names the valid options; an empty result says why it is empty. **Built.**

## Kept outside this repository

Plans, research prompts and proposals are kept privately. See [`../../AGENTS.md`](../../AGENTS.md) for where.

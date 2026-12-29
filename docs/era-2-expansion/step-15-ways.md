# Step 15: the five ways of answering, and how they are scored

Written 2026-12-29, before any question of the study was asked. The code is `utils/study/` and
`scripts/era2_step15.py`; the tests are `utils/study/tests/`. Nothing in `utils/agent/` was changed for it.

| Way | Database | Tools |
|---|---|---|
| `free-cypher` | Neo4j | `find_schema`, `resolve_entity`, `describe`, `run_cypher` |
| `free-gremlin` | Gremlin | `find_schema`, `resolve_entity`, `describe`, `run_gremlin` |
| `ariadne-neo4j` | Neo4j | Ariadne as shipped |
| `ariadne-gremlin` | Gremlin | Ariadne as shipped |
| `ariadne-cypher` | Neo4j | Ariadne as shipped, and `run_cypher` |

## 1. What the ways share

- The loop (`utils/agent/loop.py`), with its repeat guard, wrap-up and exits; 16 model calls and 600 active seconds.
- The model, its thinking setting and its token limit.
- The card's summary in the prompt, `find_schema`, `describe`, and the look-up of names and values, with the
  question passed on, so the rule for shortened names (L12) can speak.
- What is shown of a result: its exact size, the kinds in it, the first ten members or rows. The whole result is kept
  under a handle, and the answer is the results the model cites.
- 60 seconds for one query on Neo4j. On Gremlin the server's own limit (30 seconds in the stock image) comes first, for all ways.

## 2. What differs, and why

- **The query tool replaces `expand`, `filter`, `count` and `set_op`.** A database error comes back as the database wrote it.
  Neo4j's warnings (an unknown label, link or property) are passed on. Gremlin gives none, so our tool names the
  unknown words itself.
- **Names as stored.** Ariadne translates a card's link name to the stored one (`CanPrecede` is `CAN_PRECEDE` on Gremlin).
  A free way is shown the stored name everywhere.
- **The prompt.** Ariadne's, part for part, with the tools changed. In addition: notes on the language for our server versions, four examples
  on an invented bakery graph, and what the cited query should return. `run` writes every prompt and tool list to
  `<out>/prompts/`.
- **An empty result** is an explained emptiness, as in Ariadne. The free ways get general advice; Ariadne's own message can also
  say which links the start has, because it knows the step that was asked.
- **A shared name.** Ariadne's rules A1 to A11 repeat the typed steps for each entry that carries the name. They cannot repeat a free
  query, so the free prompt asks the model to run its query for each such entry and to cite each result.
- **Way 5** has Ariadne's prompt with three changes: the sentence "You never write a query" is gone, the tool is listed, and a
  paragraph says to use it only for what the other tools cannot say.

## 3. The answer checks

| Check | What it does | Needs typed tools? | Free ways |
|---|---|---|---|
| V1 | which stop rule is used | no | yes, `validator` |
| V2 | a cited handle exists | no | yes |
| V3 | a cited set has members, or its emptiness was explained | no | yes; a result with rows is not empty, also when it is a number |
| V4 | identifiers and values the answer states were read in this run | no | yes, read from the rows of results as well |
| V5 | the kind asked for is a kind returned; the model is asked before a refusal | no, it needs the kinds of the entries | yes, over the entries of every column |
| V6 | every verdict is logged with its rule | no | yes |
| V7 | a second, deciding model | no | no: off for all five ways |
| V8 | the checks call no model, but for V5 and V11 | no | yes |
| V9 | after an explained emptiness, citing only the start, or the same link reached another way, is "nothing found" | the second part does (it reads the steps of `expand`) | the first part, when the empty query names the entry |
| V10 | two entries the question names, with no link found between them | yes, it follows the steps of `expand` | no |
| V11 | a link is not answered the wrong way round (off by default) | yes, it compares two `expand` steps | no |

In way 5 all checks hold. V10 does not speak once a query has made a set, because what the query followed is not known; V11 sees only
typed steps. A run of way 5 that writes no query is checked exactly as Ariadne.

## 4. Only reading

- **Cypher:** every query runs in a session with READ access, where Neo4j itself refuses writes. Before that, a check refuses
  what such a session would still run: `LOAD CSV`, stopping transactions, server settings, the list of running queries (it would show the
  other ways' queries), and procedures other than those that describe the schema or search an index.
- **Gremlin:** the source is rebound with `ReadOnlyStrategy`. That alone is not enough: on a throwaway server `graph.addVertex()` and
  `g.withoutStrategies(...)` both wrote. So a script is sent only when every name in it is a known reading step. Lambdas and all other
  Groovy are refused, with a sentence that says what to write instead.

Both were tested with writing queries against throwaway servers (`utils/study/tests/test_guard.py`).

## 5. How a result becomes an answer

One rule for every way (`utils/study/score.py`). A cited result is read as lists: a set of Ariadne is one list, each column of a table is
one. Order, duplicates and extra columns do not count. A look-up of the starting entry does not count beside another result. The entries the
question itself names may be in or out.

- **Entries:** exact when some of the lists together are exactly the known answer. `strict` is reported beside it: every cited result must then
  belong to the answer. An entry is recognised by any of its identifiers; else by its name; else by another text of its own; else by its
  labels taken together (impact and scope, say).
- **When what was returned fits several entries,** the known one among them, the run is `needs_reading`. It is in no share, and the report says
  "not final", until a person's reading is given with `score --read`.
- **Number:** a number in a one-row result, or among the stated values. Without one, how many different entries a cited result has.
- **Value:** a column that holds exactly the known values, or a one-row result or stated values that hold them all. Failing that, the model's
  sentence, for one value or a few; these are counted apart (`exact_by_sentence`), and a list of entries is never read from the sentence.
- **Partly right:** not exact, and something in common with the known answer.
- **Confidently wrong:** an answer that is not exact and does not say itself that it is incomplete, also when the graph holds nothing. Partly
  right answers are therefore in it. The narrower count, without them, is reported as `confidently_wrong_no_overlap`.
- **Refusals:** "nothing found" and "not in the graph" both count as saying that there is no answer. How often it was the expected
  one of the two is reported apart. A run that used up its budget is `no_answer`, neither right nor wrong.
- **A result is kept up to 200,000 rows.** A longer one is recorded as capped and its answer as `partial`.
- **Lost runs** (the model or the harness failed) are in no share and are counted. G4 leaves out every pair with a lost call.
- **"Only if all repeats agree":** the repeats agree when some list stands in all of them. The known answer is not looked at. When they agree and still score
  differently, the worst score counts.
- **Intervals:** paired by question; each question's share over its repeats; 10,000 draws over questions; seed 20261229.

## 6. Running it

ATT&CK is live on Neo4j only and CAPEC on Gremlin only. The ways need both on both, so `era2_step15.py fill` loads them into an own pair of empty
stores and compares every item with the canonical files. The runner refuses a changed tree, a server that is not the registered model, and a run directory
begun with other settings.
`--v11 on` switches V11 on for ways 3 to 5; each row then also holds the answer the run would have given without it, and the main
table uses that one.

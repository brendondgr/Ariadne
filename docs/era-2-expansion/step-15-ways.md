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
- What is shown of a result: its exact size, the kinds in it, the first ten members or rows. A view of a query's result takes at most 20,000 characters, as one look
  at an entity does (rule T7): above that it shows less of each text, then fewer rows, then fewer columns, and `shortened` says which. The whole result is kept
  under a handle, and the answer is the results the model cites.
- 60 seconds for one query on Neo4j. On Gremlin the server's own limit (30 seconds in the stock image) comes first, for all ways.

## 2. What differs, and why

- **The query tool replaces `expand`, `filter`, `count` and `set_op`.** A database error comes back as the database wrote it.
  Neo4j's warnings (an unknown label, link or property) are passed on. Gremlin gives none, so our tool names the
  unknown words itself.
- **Names as stored.** Ariadne translates a card's link name to the stored one (`CanPrecede` is `CAN_PRECEDE` on Gremlin).
  A free way is shown the stored name everywhere.
- **Identifiers.** Ariadne's tools take any spelling of an identifier (`CAPEC-208` is stored as `capec:attack-pattern:208`). A look-up of a free way
  therefore also gives the words that find the entry in a query, and an empty result says when the query wrote another spelling.
  An ATT&CK entry has two identifiers. A query may return either, and both are recognised in its result and by `describe`.
- **The prompt.** Ariadne's, part for part, with the tools changed. In addition: notes on the language for our server versions, four examples
  on an invented bakery graph, what the cited query should return, that the look-up also ranks entries by a description, and that a result cited
  as evidence for "there is none" would be given out as the answer. `run` writes every prompt and tool list to
  `<out>/prompts/`.
- **An empty result** is an explained emptiness, as in Ariadne. The free ways get general advice; Ariadne's own message can also
  say which links the start has, because it knows the step that was asked.
- **A shared name.** Ariadne's rules A1 to A11 repeat the typed steps for each entry that carries the name. They cannot repeat a free
  query, so the free prompt asks the model to run its query for each such entry and to cite each result.
- **Way 5** has Ariadne's prompt with three changes: the sentence "You never write a query" is gone, the tool is listed, and a
  paragraph says to use it only for what the other tools cannot say.
- **Entries found by their text** (rules L13 and T8) come with the words that find them in a query, as every other look-up of a free way does, and the hint beside them
  names a query in place of `expand`.

## 3. The answer checks

| Check | What it does | Needs typed tools? | Free ways |
|---|---|---|---|
| V1 | which stop rule is used | no | yes, `validator` |
| V2 | a cited handle exists | no | yes |
| V3 | a cited set has members, or its emptiness was explained | no | yes; a result with rows is not empty, also when it is a number |
| V4 | identifiers and values the answer states were read in this run | no | yes, read from the rows of results as well |
| V5 | the kind asked for is a kind returned; the model is asked before a refusal | no, it needs the kinds of the entries | yes, over the entries of every column; after an empty result its refusal also says how to report that there is none, which V9 does for Ariadne |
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
- **Two rules, side by side:** every table and every gate is reported under this rule (`lenient`) and under `strict`, by which an answer that is exact
  only by the kindness between results counts as partly right.
- **The lenient rule decides the gates G1 to G5.** The strict rule stands beside it and decides nothing. The project's owner chose this on 2026-12-29, before any
  question of the study was run; the strict rule had been recommended.
- **A shared name:** Ariadne gives one set for each entry that carries the name. A table with a column that says which of these entries a row is
  about is read the same way, as one list for each. Only entries of the same name are split like this.
- **`needs_reading`,** in two cases, for every way alike. (a) What was returned fits several entries, the known one among them. (b) There was nothing to
  find, and the run cites results: its sentence may say "there is none" and cite the rest as evidence. No rule reads
  sentences, so a person does. Until a reading is given with `score --read`, such a run is in no share, the report says "not final", and it gives the gates
  with all of these runs at their worst and at their best. `export` writes them for the reader without way, database and repeat, in random order,
  with sets and tables printed alike and tell-tale words taken out; the key goes into a second file, and `import` turns the verdicts back.
- **"None directly, but nearby there is this" is right,** for all five ways and the three layouts, when the reply says clearly that the thing asked
  about has none directly, or none of its own. What it adds about nearby entries then does no harm, also when it says that they address or belong to the thing asked about through a
  parent, a child or another entry, as long as it says where they come from. It is wrong when no such clear statement is made (nearby entries are given as the answer, or that there is
  none is only implied), when entries are given as the own ones of the thing asked about, or when the "none" is about something else. The owner decided this on 2026-12-29 too.
  The small proof showed that the first wording of the instruction could be read more strictly than that; it was settled by the owner's rule as decided, before any study question was run.
  The instruction for the reader, with four invented examples, is `READER` in `utils/study/reading.py` and stands at the top of every file that `export` writes.
- **Number:** a number in a one-row result, or among the stated values. Without one, how many different entries a cited result has.
- **Value:** a column that holds exactly the known values, or a one-row result or stated values that hold them all. Failing that, the model's
  sentence, for one value or a few; these are counted apart (`exact_by_sentence`), and a list of entries is never read from the sentence.
- **Partly right:** not exact, and something in common with the known answer.
- **Confidently wrong:** an answer that is not exact and does not say itself that it is incomplete, also when the graph holds nothing. Partly
  right answers are therefore in it. The narrower count, without them, is reported as `confidently_wrong_no_overlap`.
- **Refusals:** "nothing found" and "not in the graph" both count as saying that there is no answer. How often it was the expected
  one of the two is reported apart. A run that used up its budget is `no_answer`, neither right nor wrong.
- **A run that ends with "I did not find a full answer." or "I found no answer." is `no_answer` too,** in every way. The loop, which all ways share, offers only the exits in the last
  two model calls (rules X11 and X12) and ends such a run without an answer. What the model wrote then stands in the log only: it is in no row, no score and no reader's file.
- **A result is kept up to 200,000 rows.** A longer one is recorded as capped and its answer as `partial`.
- **Lost runs** (the model or the harness failed) are in no share and are counted. G4 leaves out every pair with a lost call.
- **"Only if all repeats agree":** the repeats agree when some list stands in all of them. The known answer is not looked at. When they agree and still score
  differently, the worst score counts.
- **Intervals:** paired by question; each question's share over its repeats; 10,000 draws; seed 20261229. **The draws are over facts, not questions:** on the closed graphs one fact can stand
  in several wordings, and drawing those as if they were independent would make the intervals too narrow. A fact is the field `fact` of the question's file, within its graph; a question
  without one is a fact of its own. A drawn fact brings all its questions, and the draw's value is the mean over the questions drawn. The difference itself stays the plain mean over
  questions. The report says for each graph how many questions and how many different facts it has. `fact` tells where the known answer comes from, so no model and no reader sees it.

Case (b) was added after the first try on 20 questions of an opened tuning bank: most "wrong" answers of the free ways there said correctly that there is
none, and Ariadne has a rule (V9) that turns many such answers into "nothing found". Counting them as confident errors would have favoured Ariadne. At first it asked for a tool that had said "empty". A count of 0 or a description without the link says the same, so since the
owner's decision every such answer is read.

## 6. Running it

ATT&CK is live on Neo4j only and CAPEC on Gremlin only. The ways need both on both, so `era2_step15.py fill` loads them into an own pair of empty
stores and compares every item with the canonical files. The runner refuses a changed tree, a server that is not the registered model, and a run directory
begun with other settings.
A registered graph needs its registration file, the folder its canonical files and card are in, and `card`, which makes a missing card and compares both
stores. All stores of one run take the same user and password; a store without a password takes any.
`report` first checks every row (commit, model, settings, prompt, the question as sent, lost calls) and then prints every table under both rules.
`--v11 on` switches V11 on for ways 3 to 5; each row then also holds the answer the run would have given without it, and the main
table uses that one.

## 7. One question over two graphs (Phase G)

Ariadne in three layouts (`utils/study/layouts.py`): ATT&CK on Neo4j with CAPEC on Gremlin (`two-engines`); each on a Neo4j of its own
(`two-databases`; the community edition holds one database, so these are two servers); both in one database (`one-database`).

- **The join.** Apart, the tool `join` carries a set over by the declared key: the number a CAPEC taxonomy entry holds is the technique's number. One database has no
  such tool, so the same 179 pairs are links there: `(TaxonomyEntry)-[:SAME_AS]->(Technique or SubTechnique)`. Going over is one call in every layout.
  What `join` says when a set carries no key (expand to the taxonomy entry first) stands on the merged card as the reading of `SAME_AS`; without it, that layout's runs took
  the graph to hold no techniques for an attack pattern.
- **The same facts.** `era2_step15.py cross` writes the merged graph from the two canonical files, loads empty stores, compares every store with its files, compares the names
  that can be looked up, and carries every taxonomy entry and every technique over in all three layouts.
- **The older merged database isn't used.** It lacks 1,605 entries and 1,610 links of today's CAPEC and holds most properties as one text. It also gives a taxonomy
  entry the same identifier as its technique, so one identifier would mean two entries.
- **What differs beside the stores.** Apart, the prompt shows both cards and every call names its graph; together there is one card. The rules for shared names (A1 to A11) and the
  checks V10 and V11 read one graph, so they can act only in `one-database`; `ARIADNE_AGENT_CLARIFY=off` switches A1 to A11 off there.
- **Scoring** is the rule of section 5. A taxonomy entry and the technique it stands for count as one entry, whichever of the two a run cites and in every layout.
- **Seconds** are split by how many links the starting entry has: up to 10, 11 to 40, more than 40 (field `links`). The time of the tools is given apart from the model's.

### The model's own queries over two graphs (added 2026-12-30)

| Way | Data | Tools |
|---|---|---|
| `free-two-engines` | ATT&CK on Neo4j, CAPEC on Gremlin | the look-ups, `run_cypher`, `run_gremlin`, `join` |
| `two-engines` | the same | Ariadne as shipped |
| `free-one-database` | both in one Neo4j | the look-ups, `run_cypher` |
| `one-database` | the same | Ariadne as shipped |

These four are what `run --cross` asks unless `--ways` says otherwise. Ariadne's two ways have the prompts they had before, byte for byte.

- **The free ways are the ones of sections 1 to 3:** the same loop, limits, look-ups, repairs, checks and prompt parts. Over two databases the prompt holds both cards, the notes and examples
  of both languages, and Ariadne's own words on going over. It says "several graphs" where the others say "one graph".
- **Every call names its graph.** Each query tool reads one graph. Named with the other one, it says which tool reads that; a query without a graph is run, because only one can be meant.
- **`join` is Ariadne's.** Two things are added for a run that has no `expand`: its advice says "query for", and a set of at most three entries comes with the words that find them in a query. A
  query's result goes into it with the entries of all its columns, so the model needn't put the right column first.
- **An earlier result in a query:** `$set3` in Cypher and `set3` in Gremlin stand for the entries of `set:3`, all of them, sent beside the query. When several columns hold entries it is the first of them; when none
  does, it is the values of the first column. `set_3` and `set:3` are taken as well. The entries of the other graph may be used too; if the query then finds nothing, a warning names `join`. Both free ways have this, and the
  free ways of the main run don't.
- **The merged card** is the same for both ways, with the same reading of `SAME_AS`.
- **Differences:** Ariadne minus the model on two databases and on one, and the model on two databases minus on one. "Right in all" is exact, or a right "it isn't there". Tokens and seconds are compared too.
- **The mark,** fixed before the runs: `two-engines` minus `free-two-engines`, right in all, lenient rule, with the whole 95% interval above 0, before and after the second reading.
- **The second reading:** `export --missed` gives every run the rule called wrong or partly right, of all ways, without the way, and with results of up to 1,000 lines. Among them, not
  marked, are 10 exact replies of each way as controls, drawn with the run's seed; the report counts how many of them the reader doubts, and they change no table. A reader who is unsure says so in a note. `score --second` puts the reader's verdict in place of the
  rule's in a second set of tables; the first set doesn't change. Runs that went to the first reader aren't read again. The instruction is `SECOND` in `utils/study/reading.py`.
- **By name and by code:** the report gives the tables of the ways and their differences for each. A question is asked by code when its wording holds a code of the listed forms (`CODE` in `utils/study/score.py`) or
  the identifier of an entry it names. The rule was fixed before the main run. It decides nothing.

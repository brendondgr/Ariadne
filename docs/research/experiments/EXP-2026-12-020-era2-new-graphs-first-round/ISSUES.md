# ISSUES — EXP-2026-12-020

## 2026-12-27 — known before the first graph was opened
**Impact:** the limits below hold for every figure of this experiment.
**Cause:**
- The same model words the questions, checks them, answers them and reads the answers beyond the tools.
- The rule for questions beyond the tools was tuned on 15 answers from three known graphs. Two faults are known: a
  misleading answer that passed as unchecked (wwc, "Canada 2015"), and a true answer scored wrong (wwc, "the same team
  in both tournaments").
- The check on described questions kept two bad ones on wwc.
- The main 40 follow one link and are easy: Ariadne answers 40 of 40 on all three known graphs. Not tested anywhere:
  three or more steps, two conditions, comparing sets, most or least.
- The branch does not hold Step 12's code.
**Resolution:** not resolved. Found again on a new graph, a case is reported beside the score, which stays.
**Paper implication:** these scores are a health check of the loading command, not a measure of answer quality.

## 2026-12-27 — B1: an empty node without a kind stops the import (graph-data-science)
**Impact:** the graph is not loaded; it counts against the gate.
**Cause:** the import refuses a source in which any node has no label. 1 of 2,642 nodes has no label, no property and no link.
Shown by converting the source with and without it. Behind it: a node with several labels is filed under the first in alphabetical
order, so 835 of 2,166 persons would be filed under another kind.
**Resolution:** open in this round. The operator approved a fix for both, for the second round.

## 2026-12-27 — B2: a property that is a list on some nodes and one text on others (both private graphs)
**Impact:** neither is promoted; no questions were asked and no hand-check sheet was drawn.
**Cause:** the check of the Gremlin copy takes such a property for a list on every node, because Gremlin returns one value and a list of
one alike. All 32,999 and 3,365 differences have this one form; the Neo4j copies are equal to the files.
**Resolution:** open; the operator decides.

## 2026-12-27 — F1: dates with a time are compared as text (contact-tracing)
**Impact:** one harder question gives 5 of 6 visits as certain.
**Cause:** the model wrote the bound without its fraction and time zone; the comparison is of characters.
**Resolution:** a fix is approved for the second round.

## 2026-12-27 — F2: an invented link in a shortest chain (pole, fictional-character, company)
**Impact:** four answers beyond the tools, all scored wrong.
**Cause:** the finish check tests the entities an answer cites, not the links it states.
**Resolution:** a proposal is being measured; nothing is built.

## 2026-12-27 — F3: a link turned round and given as the answer
**Impact:** 8 | 8 main answers are false and scored right (table 3 of RESULTS.md).
**Cause:** an empty result names the other direction, and the finish check does not object when the same link is turned round at the same
start. The question writer had swapped the direction as well, which is why the score says right.
**Resolution:** a proposal is being measured; nothing is built.

## 2026-12-27 — F4: every worker builds the name index (company, pole)
**Impact:** 32 main questions of company on Neo4j. pole's first look-ups took up to 158 s and cost no question.
**Cause:** the cache does not make a second caller wait for the first one's build.
**Resolution:** a fix is approved for the second round.

## 2026-12-27 — F5: members of a set are read without the index (company)
**Impact:** 20 calls in 7 questions timed out on Neo4j, 11 calls in 4 questions on Gremlin; none in a main or harder question.
**Cause:** the read names no kind on Neo4j, and on Gremlin a list of ids does not use the index. Tested on Gremlin: 1,863 members take 54 s
as today, 49 s with the kind named, and 0.7 s as single look-ups, 15 to a request.
**Resolution:** a fix is approved for the second round.

## 2026-12-27 — the question writer and its checks let wrongly worded questions through
**Impact:** table 3 of RESULTS.md. Some misses are not Ariadne's, and some right answers are false.
**Cause:** neither the wording check nor the plan check compares the direction or the special kind of a link with the words.
**Resolution:** unchanged in this round. A fix would be a proposal for the second one.

## 2026-12-27 — second round: what became of the faults above
**Impact:** B1, B2, F1, F4 and F5 are fixed and did not come back. F2 and F3 are now answered by the checks V10 and V11, with the gaps below.
**Cause:** see the commits named in PROTOCOL.md, second round.
**Resolution:** fixed for B1, B2, F1, F4 and F5. The wordings that go against their known answer are unchanged and are counted in RESULTS.md, section 7.

## 2026-12-27 — the test's question writer stopped on lists that hold small records (both private graphs)
**Impact:** both loaded and then stopped before any question was asked. No score was lost or seen.
**Cause:** the writer collects the values of a property to choose a condition, and a record cannot be collected that way. The tests of the change for
mixed lists covered loading only.
**Resolution:** fixed in the test (1070af81), approved by the operator. The public graphs' questions are unchanged by it.

## 2026-12-27 — F7: an invented chain passes V10 on its second try (company, Gremlin)
**Impact:** one answer beyond the tools, scored wrong.
**Cause:** after the refusal the run merged one set from each end and took a step from the merged set. V10 takes the result for a set that both ends reach.
**Resolution:** left as it is and reported, by the operator's decision.

## 2026-12-27 — F8: a shortened name finds another entity (private-1)
**Impact:** 3 | 2 of the main misses for certain: 2 | 2 confident wrong answers and 1 | 0 without an answer.
**Cause:** the question writes a full name. The model looks up only a part of it, another entity has exactly that shorter name, and the look-up returns
that one as an exact match. Made-up example: the question says "Maple Syrup-Grade A", the look-up asks for "Maple Syrup". Nothing compares the match with the longer name in the question.
**Resolution:** nothing was changed for these two rounds. Afterwards the operator approved rule L12, which passes its test in EXP-2026-12-025.

## 2026-12-27 — F9: one very large entity overflows the model (private-1)
**Impact:** two questions beyond the tools on Neo4j ended in an error, scored as open. No main, described or harder question. On the public graphs the
longest result of any look at an entity is 9,004 characters.
**Cause:** `describe` gives the model every property in full. One entity holds about 750,000 characters, and the prompt grew to about 306,000 tokens where the model takes 262,144.
**Resolution:** open; the operator decides. This is Ariadne's fault and not a lost server, so the runs are not repeated.

## 2026-12-28 — F10: Gremlin cannot describe an entry whose kind has 255 properties (private-1)
**Impact:** 10 saved runs of the second round on Gremlin, found afterwards in EXP-2026-12-025. The scores stand as recorded: they are what the frozen
code did. Whether those runs would otherwise have ended differently is not known.
**Cause:** the query names all properties of the kind in one call, and the server takes at most 254. Details in EXP-2026-12-025's ISSUES.md.
**Resolution:** none yet; the operator decides.

## 2026-12-28 — V11's sentence and a shared name
**Impact:** none known; not counted. V11 is off by default.
**Cause:** when two entries share a name and the run tried only one, V11's sentence says that the graph holds no such link for that name, as if only one entry had it. Its sentence
stands when it ends a run (`agent-loop.md`, A3), so the reader is not told of the other entry.
**Resolution:** open. If V11 is switched on by default, its sentence should name the other entries first.

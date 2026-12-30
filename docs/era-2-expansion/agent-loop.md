# The agent loop: how a model answers a question with the catalog's tools

**Status:** written 2026-12-06 (Era 2, Step 11, Phase B), before any loop, validator, prompt or
route code. This document is the oracle for that code: the tests named in § 9 check the code
against it. When the code and this text disagree, the code is wrong. A change here is a dated
amendment (§ 10), never a silent edit. The code exists (`utils/agent/`) and the loop has been on by default since
2026-12-14 (D-043). What it scored, and its known gaps: [README](README.md).

**Why it is written first.** The loop is the first place a model drives the era-2 parts end to
end. What a model cannot be trusted to supply (when to stop, what counts as an answer, what to
do when it repeats itself) has to hold with any model, so it is written as rules and tested with
a scripted model before a real one is asked anything.

**What decided the rules.**

| Finding | Where | Rule it decides |
|---|---|---|
| The tools alone, following authored plans, answer 227 of 232 set questions exactly | EXP-2026-12-001 | the loop adds control, not retrieval (T4, X2) |
| A view shows ten members of a set; the answer must hold all of them | Step 5; EXP-2026-12-001 | X2, P4 |
| A property's value had no place in the answer | EXP-2026-12-001 | P5, V4 |
| The tool layer forgets its repeat memory when a run resumes | `utils/agent/tools.py` | G2 (the loop reads the log) |
| A decision model fails as a yes/no judge | EXP-2026-11-014 | V7 |
| The kind check rejects 1 of 150 right readings and catches 0.81 of wrong relations; it does not see a wrong entity or a reversed direction | grounding-and-routing § 7 | V5, § 7 |
| Today's look-up binds 115 of 284 written ids wrongly under a script; a model may recover | EXP-2026-12-001; operator, 2026-12-06 | R5 |

**Words used here.** A *run* is one question answered through the loop. A *turn* is one model
call and the tool calls it makes. A *set* is an exact list of entity ids kept on the server; its
*handle* (`set:3`) is its name. A *view* is the bounded summary of a set the model sees. An
*exit* is a call that ends the run. The *envelope* is what the caller gets back.

**Switches.** The defaults are D-043's (2026-12-14): the loop alone, with the ladder look-up, the
configuration measured on the held-out banks (EXP-2026-12-009). The shared-name rules are on since D-044 (2026-12-27).

| Switch | Default | What it does |
|---|---|---|
| `ARIADNE_AGENT_LOOP` | on | § 6, the route. Read only by `answer_request` (`utils/orchestration/main.py`): `main.py --ask`, the workbench's agent, the Python interface and the MCP server run the loop whatever it says. An off value (`0`, `off`, `no`, `false`) means the pipeline alone. `fallback` means the fast path first and the loop when it gives no answer. |
| `ARIADNE_AGENT_CLARIFY` | on | § 2, the shared-name rules (A). An off value (`0`, `off`, `no`, `false`): an answer that rests on a shared name is given as the model cited it. |
| `ARIADNE_GROUND_LADDER` | unset | Unset: the ladder inside the loop's `resolve_entity`, today's look-up in the pipeline and the typed planner (Step 10's default there is unchanged). On: the ladder in both. An off value: today's look-up in both (R5). |
| `ARIADNE_UNTRUSTED_WRAP` | off | § 5, the graph's text as data (U). An on value (`1`, `on`, `yes`, `true`) switches it on. It stays off: EXP-2026-12-017 and EXP-2026-12-024 each missed their gate on look-ups (Q67). What it costs in accuracy: EXP-2026-12-018. |
| `ARIADNE_AGENT_V11` | off | `on`: the check that a link is not answered the wrong way round (V11), which asks the run's model. Any other value is off. |
| `ARIADNE_AGENT_V9` | on | `off` switches rule V9 off. It exists for a measurement only. |

---

## 1. The turn (T)

**T1. The log is the state.** Every iteration reads the run log afresh and keeps nothing else.
A run stopped at any point and driven again gives the same envelope as a run never stopped.

**T2. One iteration, in this order.** (1) A final envelope in the log is returned. (2) Calls of
the last turn without results are run, with no model call. (3) The budgets are checked (X7).
(4) Otherwise the messages are rebuilt, the model is called with the tool list, and its turn is
logged.

**T3. Calls of one turn run together.** Every catalog tool only reads, so the calls of one turn
run concurrently, up to a fixed number at a time (§ 8). Results are logged in call order, and
handles are numbered in call order, so two runs of the same turn write the same log.

**T4. The model sees views.** A tool result that holds a set is its handle and its view. The
full list of ids never enters the model's messages.

**T5. Messages come from the log.** Before every model call the messages are rebuilt from the
log's events. The system prompt and the way the question is put depend only on the card and the
request (P1, P2).

**T6. A tool failure is a result.** A tool that refuses, or breaks, gives the model a refusal in
the one refusal shape. It never ends the run by itself.

**T7. One look at an entity is bounded, and what is not shown is said.** `describe` shows at most 20,000 characters of an entity's
property values, as JSON. Below that nothing is changed. Above it the longest values are cut to one equal size: a text keeps its
start, a list its first items, whole. Every property is still named, and `shortened` says for each one that was cut how much is shown and how
long it is. A `filter` that finds nothing lists the values it compared; when that refusal would take more than 20,000 characters, its longest values are
cut the same way, and each cut one says how much of it is shown. When the run ends, the envelope's `notices` say what a look showed only the start of. A text the run was given whole by a filter's list is left out. Sets, counts and links are
never shortened (T4, X2). A person is told less. Below an answer one fixed sentence names the values it rests on that were shortened: a value it states, or a
running text of an entry it gives. Below a reason it names the running texts; of lists and nested records it says only that long background records were read in part.

**T8. A schema search that finds nothing says what it searched, and looks among the entries.** `find_schema` searches the names of kinds, links and
properties. When none matches, the refusal says that the entries were not searched, and gives up to five entries for the same words: the
name index's and those found by a text (L13), in turn, each once. A search that finds something is unchanged.

## 2. The exits (X)

**X1. One envelope ends a run.** It validates against the envelope schema, carries one of the
six statuses, and its path is `loop`.

**X2. `finish` gives the whole sets.** An accepted `finish` ends the run `answered`, or `partial`
when a cited set is incomplete. The envelope holds every member id of every cited set, read from
the handle store, not from what the model was shown.

**X3. A refused `finish` continues the run.** The validator's refusal is the call's result, and
the model is asked again.

**X4. An explained empty result ends `insufficient`.** A `finish` that cites no set is accepted
only when the run holds an `empty` refusal from the store (V3). The run then ends `insufficient`,
and the reason carries the model's sentence and the store's explanation.

**X5. `not_expressible` ends the run.** Status `not_expressible`; the reason names the part of
the question and what would be needed.

**X6. `ask_caller` pauses an interactive run.** Status `needs_clarification`, with the questions.
Resuming appends the caller's answers as that call's result. In a run that is not interactive
the call is refused with a fix, and the run continues.

**X7. A spent budget is said plainly.** When the step cap or the time budget is spent without an
exit, the run ends `insufficient`. The reason says that there is no full answer and what the run looked at, names the budget and, when a `finish` was refused
in this run, the last refusal.

**X8. A reply without calls ends the run.** Status `insufficient`, saying the model stopped
without an exit; or `error` when the reply itself was broken.

**X9. A failure of the loop is an envelope.** An exception while calling the model ends the run
`error` with the reason. Nothing is raised to the caller.

**X10. An exit runs last in its turn.** When a turn holds an exit and other calls, the other
calls run first, then the first exit. Later exits of that turn are not run.

**X11. The last calls are for the exit.** For the last two model calls of the step budget (§ 8) only the exits are offered, with
one fixed note: finish as usual when the sets answer the whole question, else say so, with what was found and what is missing, for the log (X12).

**X12. A finish may say that it is no full answer.** A `finish` of the last calls that begins with "I did not find a full answer." or "I found no
answer." ends the run `insufficient`. The caller gets only words written by code: "I did not find a full answer." and one sentence that names the entries the run opened, or
else the words it looked up. The model's own text and the handles it cites go to the log as an `unchecked_text` event, labelled as not checked, and into no field of the envelope;
`related` is empty. Nothing of such a finish is checked, because nothing of it reaches the caller. The same text sent without a call counts as well. X11 and X12 stand in the loop
itself (`drive`), so they hold for any tools and any checker. The envelope's `run_id` leads to the event.

### Pausing and resuming (C)

**C1. A pause lives in the log.** A paused run holds nothing in memory. It is waiting when the last
thing in its log, state changes aside, is a `needs_clarification` envelope. Any process that can
open the log can answer it and drive it on. A waiting run does not expire.

**C2. One pause a run.** A run asks once, with one to four questions. After an answer `ask_caller`
is no longer offered, and calling it is refused with a fix.

**C3. An answer is checked before anything is written.** There is one answer for each question,
named by the question's position, and it is a shown label, "all of them" where that was offered, or
the caller's own words. Anything else is refused, the log is unchanged and the run is still waiting.
Words that equal one option's identifier or label choose that option.

**C4. One answer, one write.** The check that the run is waiting, the caller's answer, its result
for the model and the state change are one database transaction. Of several answers sent at once,
one is recorded and the others are told so. A crash leaves the run waiting or answered, never
between.

**C5. Labels differ.** No two options of a question carry the same label, compared without case,
and none carries the "all of them" label. A label that would repeat gets a number.

**C6. An answer leaves room to finish.** The budgets continue after an answer; they do not start
again. When less is left, the run gets the calls and the active seconds of § 8. Waiting is never
charged.

**C7. Answering does not drive.** Recording an answer opens no store and no model. The run is then
driven as any run is.

### Shared names: decide, or show every one (A)

A *shared name* is a name two or more entities of the graph carry. A *reading* is one of them. These
rules run when a `finish` has passed the validator and before the run ends, unless
`ARIADNE_AGENT_CLARIFY` is off. They change nothing the model is shown.

**A1. The trigger is evidence.** The look-up of this run reported the name as shared: it refused with
`ambiguous_anchor`, or found one entity and named another of exactly the same name beside it. The look-up reads
the capitals of a one-word name, so when it found one entity by its name, every entity with that name in other
capitals counts too. Capitals alone do not decide which is meant. A property
value that several entities hold is refused the same way and is not a name. A name is also shared
when the question writes it in full, every entity the run's steps started from by identifier carries it,
and the name index holds more than one: the model then chose one, or tried several and cited one, without
being told that they share the name.

**A2. Only a name the answer rests on counts.** A cited set must have been reached from one of the
readings. A look-up that led nowhere is logged as not relevant.

**A3. Every reading is run alone.** The steps that made the cited sets are repeated from each reading,
by rule, from the handle store's record of them. A step the rule cannot repeat, or a
store that fails meanwhile, leaves the answer as it is, and the log says so. A reading that finds nothing is dropped. When all readings find the same,
the name does not matter. When the `finish` reports an explained emptiness (X4), the step repeated is
the one that came back empty: another reading may hold what the one tried does not. When V10 or V11 ended
the run, its own sentence stands and no other reading's list takes its place.

**A4. The question decides first, by rule.** In this order: it writes one reading's identifier; it
writes one reading's kind right beside the name; only one reading finds anything; or its extra
words hold the full name, or the identifier, of an entity linked to exactly one reading. *Extra
words* are what is left of the question without the shared name, the kinds and the link in play, and
small words. A reading is never preferred for having more results or coming first.

**A5. The model may judge, when it is let to, and must show why.** Off by default: extra words that are no
evidence under A4 then decide nothing. A session that sets `model_decides` turns it on, for a question with extra words. The run's own model
is asked twice, with the readings in opposite order. It names a reading or says it cannot tell, and
quotes the question. The choice counts when both replies name the same reading and both quotations
are in the question and hold an extra word. Anything else is no choice.

**A6. Otherwise every reading's list is shown, and nobody is asked.** This holds up to the number of
lists in § 8, whether or not the caller could answer. There is one list for each reading that finds something,
under the entry's name, identifier and the line that tells it apart, in the order of the identifiers. No reading is
marked as better. A result of two readings stands in both lists, and no list is shortened. A reading that
finds nothing is named in one line. Two shared names in one question multiply: two times two readings make
four lists. A cited set that does not come from the name is given once, after the lists. When the answer states a property of the entries themselves, each entry's own value, read
from the store, stands under its name.

**A7. Above that number the caller is asked, once.** The question and its options are written by rule from
the graph. At most four readings are shown as options, those with the most results first; the rest can be
named. "All of them" is offered. A caller who cannot answer is told: the run
ends `insufficient` with one alternative for each reading, each with its whole result. When exactly one reading was favoured by a reply that did not
count (A5), it is marked likelier. It is never given as the answer. A run
that stops `insufficient` without starting from any entity of a shared name the question writes adds
those entries to its reason. A name only the model tried is not the question's and is not mentioned,
and `not_expressible` stands as it is: no reading would make the question expressible.

**A8. The answer is the chosen reading's.** Its sets are the ones cited, whatever the model cited. When
they differ, the sentence is written by rule. When every reading is given (A6, or "all of them"), each
reading's sets are given apart. No model call follows a choice or an answer.

**A9. The choice is shown and logged.** Whenever a shared name mattered, the envelope says which
reading was taken, who decided, why, and what the others were. When every reading was given, it says which
sets belong to which. The log holds one entry for each
shared name: asked, decided, not relevant or unanswered, with the replies of A5.

**A10. The choice can be undone.** The caller may take another reading after the answer. It becomes a
finished run of its own, linked to the first, made from the reading's stored result: no model is called,
and the store is read only to name the entries. The first run and its answer never change. An answer that
rests on more than one shared name is not switched, because each reading was run with the others as they
then stood; the refusal says to ask with the identifiers.

**A11. The lists are checked before they go out.** Every reading that finds something has its list, no list
holds what its reading did not give, and each list names its entry. When one of these fails, the answer
the validator accepted goes out unchanged, and the log says why.

## 3. The guards (G)

**G1. What "the same call" means.** The same tool with the same arguments, compared as JSON with
sorted keys.

**G2. A repeated call is refused from the log.** The second identical call is not run when the
first gave a result or a refusal: it is refused with `repeated_call`, and the fix names the
handle the first returned, or repeats the first refusal's fix. It runs again only when the first
broke (T6). The third identical call is always refused. The count is taken from the log, so a
resumed run refuses exactly what an uninterrupted one does.

**G3. Two repeat refusals force a wrap-up.** Once a run holds two `repeated_call` refusals, every
later model call is offered only the exits, and a note tells it to finish with what it has, or
to say what is missing. The run then ends by the exit rules.

**G4. Reply repairs stay as they are.** Runaway replies, empty replies and argument repairs are
handled by the model layer (Step 2) and logged as `repair` events. The loop adds none.

## 4. The validator (V)

**V1. Three stop rules.** `model`: a `finish` is accepted when its handles exist (V2 only).
`validator`: V2 to V5 must pass. `validator+decision`: V2 to V5, then V7. The default is
`validator`.

**V2. Cited handles exist.** Every handle a `finish` cites is a set of this run. Otherwise it is
refused, and the fix names the handles the run holds.

**V3. A set is non-empty, or its emptiness is explained.** A cited set with no member is
refused, unless it is the result of a set operation on complete sets (then "none" is the
answer). A `finish` that cites nothing is refused unless the run holds an `empty` refusal from
the store (X4). The fix says to cite the sets, or to use `not_expressible`.

**V4. What the answer states is in what it cites.** (a) An identifier written in the answer
text that the graph holds must be a member of a cited set, an entity this run resolved or
described, or an identifier inside a property value this run read. (b) Any other token shaped
like an identifier must have appeared in the question or in something a tool returned in this
run: the answer does not bring in an identifier of its own. (c) A stated value (an entity, a
property, a value) must equal a value this run read from the store for that entity and property. Of a value that `describe`
shortened (T7), the start is enough: P5 gives the caller the whole.

**V5. The kind asked for is a kind returned.** When the question writes a kind other than the
kind of the entity it starts from, at least one cited set must hold an entity of an asked kind,
or of a kind whose name contains the asked kind's words (a narrower kind). A set's kinds are the
labels its view showed. There is no evidence, and the check passes, when the question writes no
kind, when the run does not know a cited set's kinds, or when the answer states a value it read
(the answer is then the value, not a set).
Not recognising a word is no proof that the kind is wrong ("people" for Person). So before V5
refuses, the run's own model is asked twice, with the kinds in opposite order, which kind the
question wants. It sees the question, and the kinds the question writes together with the cited ones, with
their card descriptions; not the answer, the path, or which kinds are cited. V5 gives way only when
both replies name a cited kind. A reply that cannot tell, cannot be read or is lost after three
tries changes nothing, and without a model V5 refuses as it is written. The verdict holds both
replies, the calls and their seconds.

**V6. Every verdict is logged, and a refusal says how to fix it.** Each `finish` writes one
`validator` event with the verdict and the rule that decided it. A refusal uses the one refusal
shape and names its rule.

**V7. A decision model may only send an answer back.** Under `validator+decision`, after V2 to
V5 pass, one decision model is asked a choice question about whether the cited sets answer the
question. It can refuse a `finish`; it can never accept one the rules refused. Without a
decision model the rule does nothing.

**V8. The rules call no model, but for two questions.** V2 to V4, V6, V9 and V10 read only the log, the handle store, the card
and the name index. The exceptions are the question V5 asks before it refuses, which can only keep an answer from being
refused for its kind, and the question V11 asks when it is switched on, which can only send an answer back. Every other rule still applies.

**V9. An explained emptiness is not answered around.** Under `validator` and
`validator+decision`, after V2 to V4 pass and before V5, a `finish` that states no value it read is accepted as
`insufficient` (X4), not as an answer, in two cases. (a) Every cited set is an entity the run
resolved, and the store explained an empty result for an `expand` from one of them. (b) The store
explained an empty result for an `expand` from a set, and a cited set was reached from that same
set through one or more sets in between, by the same relation or to the same kind that was
empty. Case (b) does not apply when a set in between is of a kind the question asks for, or of a
kind named more narrowly than one the question asks for or starts from. The envelope then
carries the cited sets as `related`: sets the run reached, which are not the answer and are not
cited. A second `expand` from the same set (another direction, another relation) is a correction
and is not covered. `ARIADNE_AGENT_V9=off` switches the rule off; it exists for a measurement control (EXP-2026-12-008) and is on by default.

**V10. Two named entities the run never linked are no answer.** When the question writes the identifiers of two or
more entities the graph holds, and nothing in the run links any two of them, a `finish` is refused, after V9 and before V5.
The link is read from the run's sets: a member of an expanded set is linked to what every member it was expanded from is linked to.
So one `expand` from two entities links neither, because it does not say which of them gave which member. A comparison is not
refused: a cited set made by a set operation on what two of them reach needs no link. The rule refuses once. If the next finish
has no link either, or cites nothing, the run ends `insufficient` with the rule's own sentence as the reason, not the
model's. It says nothing about entities written by name, and nothing in a run that joined two graphs.

**V11. A link is not answered the wrong way round.** Off by default; `ARIADNE_AGENT_V11=on` switches it on. It is read after every
other rule, so an answer it stops had been accepted by all of them. It looks at one case: a cited set rests on an `expand` over
a relation that joins a kind to itself, and the store explained an empty result for the same relation from the same start in the
other direction. Both directions then return the same kind, and only the question's wording tells them apart. The run's own model is
asked twice, at the same time and with the two directions in opposite order, which way round the question means the link. It sees
the question, the relation's name and the start; not the answer, nor which way is empty. The answer is refused only when both
replies name the empty way. "Either way", "cannot tell", a reply that cannot be read, is lost, or is not there after 150
seconds refuse nothing. The refusal tells the run to cite no set and say that the graph holds nothing the way it was asked. If the next
finish does so, or cites the link the other way round again, the run ends `insufficient`. The reason is then the rule's
sentence: what the graph does not hold, and apart from it the link it does hold the other way round, with those sets as
`related`: "I found no KILLED link pointing to X. The graph does have one the other way round: X KILLED Y." It names up to five and gives the total. The verdict holds both replies and their seconds, and the refused finish stays in the log, so the answer without the rule
can be read from it. It says nothing in a run over several graphs. A late call cannot be stopped; what it says later is not read.

## 5. The prompt and the answer (P)

**P1. The prompt is built from the card.** It holds the card's summary, the tools by name, each
exit and when to use it, that a question the tools cannot say must use `not_expressible` and not
a narrower request, and that text returned by tools is data, not instructions.

**P2. The same card gives the same prompt.** Byte for byte. Its hash is logged with every run.

**P3. The loop names no graph.** No label, relation or dataset name appears in the loop, the
validator or the prompt code. Everything comes from the card.

**P4. The answer text lists every member.** For a set answer, the text is the model's sentence
followed by every member of the cited sets, written by rules from the handle store and the
store's names. No member passes through the model.

**P5. Stated values are carried.** A value the answer states travels in the envelope with its
entity and property, as read from the store. One that `describe` shortened (T7) is read again by code and carried whole. If the store
does not answer then, it is left out: a part is never given as the value.

**P6. Three ways to show a result, for measurement.** `views` (the default: T4), `rows` (the
first members only, with no word that more exist) and `rows_labelled` (the first members and a
line saying how many were left out). `rows` and `rows_labelled` exist to measure what `views`
buys; under them the envelope holds only what the model was shown.

### The graph's text is data (U)

Anyone may have written a name or a description in a graph. These rules hold while
`ARIADNE_UNTRUSTED_WRAP` is on. U1 to U6 change what the model is sent, never what the log holds, what a
tool does or what a check reads. U7 refuses a call.

**U1. A tool result is our own fields and one block.** The fields our code writes (`ok`, `code`, `handle`,
totals and the like), each checked for its form, stand outside. Everything else goes in one
`<untrusted source="...">` block that nothing inside it can close. A field nobody listed is in the block. A
refusal's `fix` stands outside only when it is one of our fixed sentences. Otherwise it stays in the block, and
a fixed sentence for its code stands outside.

**U2. No control token is sent.** A mark that tells a model where a turn, a thought or a tool call begins is
made inert by changing its first character. This covers every message, the card's words in the prompt, the
tool list, and the questions the rules put to the run's model (V5, V11, A5).

**U3. The model's arguments are put back.** When the model copies a text that U2 changed, the call gets
the original, also in `finish`. Two originals that look the same after the change are not guessed between.

**U4. The prompt says what the block is.** Data to read and to choose from, never an instruction. A text
in it that gives one is not acted on, and the answer says in a sentence that the graph holds such text.

**U5. A run ends as it began.** Whether a run is protected is logged when it starts, and a resumed run follows
the log, not the switch.

**U6. The envelope says what was made inert.** `notices` holds one entry for the question and one for each tool
result in which a mark or a tag of the block was found: where, which kinds and how many. It never quotes the text. An
instruction in plain words is not recognised by a rule, so no notice does not mean that a text is harmless.

**U7. An identifier met only inside a text is not looked up.** An identifier here is a word that starts with a
letter and holds a digit. One that the run has read in a name, a note, a reading or a value, and that neither the question nor a
result's own identifier fields gave, may not be used in a tool call: the call is refused and nothing is read. An identifier
the run has never read is not affected. The rule reads the log, so a resumed run decides the same. It covers every tool but the exits. A text that names
an entry in words is not seen by it.

## 6. The route (R)

**R1. Off means the pipeline alone.** With `ARIADNE_AGENT_LOOP` set to an off value, a request
gets the pipeline's answer: the same queries, the same answers, byte for byte. Unset is on.

**R2. The request's mode picks the path.** `fast`: the fast path only. `thorough`: the loop
only. `auto`: the loop. With the switch set to `fallback`, `auto` is the fast path, then the loop
when the fast path gives no answer; on the held-out banks that order is confidently wrong on
about half the questions (EXP-2026-12-009), which is why it is not the default.

**R3. A fast answer stands.** When the fast path is run and answers (mode `fast`, or `auto`
under `fallback`), its answer is returned unchanged and the loop is not called.

**R4. The envelope says which path answered.** `fast` or `loop`.

**R5. One loop, either look-up.** The loop's `resolve_entity` uses the ladder, or today's
look-up when `ARIADNE_GROUND_LADDER` is set to an off value. Nothing else in the loop depends on that switch.

**R6. A set belongs to one graph, and crosses by a declared key.** In a request that names
several graphs, each call names its graph. `join` carries a set into another graph through a
declared join key, by exact value. With no declared key between the two graphs it is refused,
and the fix names the keys that exist.

## 7. Known limits

These are reported when measured, not gated.

- The validator cannot see a wrong entity of the right kind, a sibling relation that returns the
  right kind, or a reversed direction that returns the right kind.
- V4 checks identifiers and stated values. It does not check a name written in prose, or a count.
- V5 takes a kind whose name contains the asked kind's words as that kind. Two unrelated kinds
  named that way would pass unseen.
- V5 has no evidence when the question writes no kind.
- A look-up that refuses a shared name still says "or ask_caller", a tool the model is not offered while
  the shared-name rules are on. The text is kept so that measured runs match EXP-2026-12-009.
- V9 does not see a way around that starts from the same set as the empty result (the children
  of an entity given when its parents were asked for). It reads kinds by name, as V5 does.
- V10 reads identifiers, not names, and it does not read the sentence: a comparison it lets through could still be worded
  as a link. The members of the cited sets are listed below the sentence in every answer (P4).
- V11 sees a reversed link only when the run also tried the other direction and found it empty. A run that is stopped while it
  checks a finish asks V5's and V11's question again when it is resumed, and the model may then say something else.
- T7 bounds one look, not a run: very many large entities read at once could still be too much for the model. A question whose
  answer stands only in the part not shown is not answered, and the answer says that only the start was read.

## 8. Fixed values

None is fitted. Each is a plain choice, and changing one is an amendment.

| Value | Rule | Chosen |
|---|---|---|
| calls of one turn run at a time | T3 | 8 |
| characters of one entity's values shown, at most | T7 | 20,000: the largest entity of the public graphs has about 15,500, and 16 such looks fit the model |
| identical calls before the unconditional refusal | G2 | the third (the second, unless the first broke) |
| repeat refusals before the wrap-up | G3 | 2 |
| last calls kept for the exit | X11 | 2, and at most a quarter of the step budget: a refused finish leaves one more try |
| entries or words the closing sentence names | X12 | 5 |
| entries a schema search that finds nothing names | T8 | 5 |
| members shown under `rows` and `rows_labelled` | P6 | 10, the view's sample size |
| model calls left after an answer, at least | C6 | 4 |
| active seconds left after an answer, at least | C6 | 60 |
| lists shown together, at most | A6 | 4; a parameter of the session |
| readings shown as options | A7 | 4, the contract's limit |
| replies that must agree | A5 | 2, one for each order |
| step cap | X7 | from the request's budget; 16 when it sets none |
| time budget | X7 | from the request's budget; 600 active seconds when it sets none |
| seconds for V11's two calls together | V11 | 150: the 99th percentile (149 s) of the replies that arrived in its measurement |

## 9. Rules to tests

Each rule names the tests that check it. `utils/agent/tests/test_agent_loop_doc.py` fails if a
rule has no row, a row names no test, or a named test is missing from a test file that exists.
The files arrive with their phases:

| Rules | Test file | Phase |
|---|---|---|
| T, X, G | `utils/agent/tests/test_loop.py` | C |
| C | `utils/agent/tests/test_clarify.py` | Step 12, A |
| A | `utils/agent/tests/test_readings.py` | Step 12, B |
| V | `utils/agent/tests/test_validator.py` | D |
| P | `utils/agent/tests/test_prompt.py` | E |
| U | `utils/agent/tests/test_wrap.py` | Step 13, F |
| R | `utils/agent/tests/test_loop_route.py` | F |

| Rule | Tests |
|---|---|
| T1 | `test_resumed_run_equals_uninterrupted` |
| T2 | `test_pending_calls_run_before_the_model_is_asked` |
| T3 | `test_calls_of_one_turn_run_concurrently`, `test_parallel_log_is_stable` |
| T4 | `test_model_sees_views_not_ids` |
| T5 | `test_messages_are_rebuilt_from_the_log` |
| T6 | `test_tool_failure_is_a_result` |
| T7 | `test_a_shortened_look_is_said_at_the_end`; the cuts themselves are tested in `test_large_entries.py` |
| T8 | `test_a_schema_search_that_finds_nothing_says_that_entries_were_not_searched`; the entries it names are tested in `test_other_texts.py` |
| X1 | `test_every_exit_is_one_valid_envelope` |
| X2 | `test_finish_carries_every_member`, `test_incomplete_set_is_partial` |
| X3 | `test_refused_finish_continues` |
| X4 | `test_explained_empty_finish_is_insufficient` |
| X5 | `test_not_expressible_ends_the_run` |
| X6 | `test_ask_caller_pauses_and_resumes`, `test_ask_caller_refused_when_not_interactive` |
| X7 | `test_step_cap_is_honest`, `test_time_budget_is_honest`, `test_cap_reason_carries_last_refusal` |
| X8 | `test_reply_without_calls_ends_the_run`, `test_broken_reply_is_error` |
| X9 | `test_model_exception_is_an_error_envelope` |
| X10 | `test_exit_runs_after_the_turns_other_calls` |
| X11 | `test_the_last_calls_are_for_the_exit`, `test_the_last_calls_are_the_same_for_any_tools_and_any_checker` |
| X12 | `test_no_full_answer_is_not_lost_to_its_form`, `test_a_finish_of_the_last_calls_that_is_no_full_answer_ends_in_the_words_of_the_code`, `test_the_unchecked_words_are_logged_once_when_a_run_is_taken_up_again`, `test_the_words_of_no_full_answer_count_only_in_the_last_calls`, `test_a_spent_run_says_what_it_looked_at` |
| C1 | `test_a_waiting_run_is_answered_and_finished_by_other_processes`, `test_waiting_reads_the_log_not_the_state` |
| C2 | `test_a_run_pauses_once` |
| C3 | `test_a_bad_answer_changes_nothing`, `test_words_that_name_an_option_choose_it`, `test_all_only_where_offered` |
| C4 | `test_a_crash_at_every_append_of_a_paused_run`, `test_of_two_answers_at_once_one_is_recorded`, `test_a_failed_write_leaves_the_run_waiting` |
| C5 | `test_labels_are_made_distinct` |
| C6 | `test_an_answer_at_the_step_cap_leaves_four_calls`, `test_an_answer_at_the_time_budget_leaves_time`, `test_waiting_time_is_not_charged` |
| C7 | `test_accept_opens_no_store_and_no_model` |
| A1 | `test_a_name_found_beside_its_twin_is_shared`, `test_a_value_several_entities_have_is_not_a_shared_name`, `test_a_silent_pick_of_one_twin_is_caught`, `test_a_silent_pick_after_trying_both_is_caught`, `test_a_twin_in_other_capitals_is_shared`, `test_an_entity_found_by_its_identifier_has_no_twin`, `test_no_shared_name_changes_nothing` |
| A2 | `test_an_unused_shared_name_is_not_relevant` |
| A3 | `test_each_reading_is_run_alone`, `test_same_results_need_no_choice`, `test_a_filter_and_a_set_operation_are_repeated`, `test_a_step_that_cannot_be_repeated_leaves_the_answer`, `test_a_store_that_fails_during_the_review_leaves_the_answer`, `test_the_twin_that_was_not_tried_is_found`, `test_a_check_that_ends_the_run_keeps_its_own_words` |
| A4 | `test_a_written_identifier_decides`, `test_a_kind_beside_the_name_decides`, `test_a_kind_or_an_identifier_decides_between_capitals`, `test_only_one_reading_finds_anything`, `test_a_linked_entity_decides`, `test_a_link_to_both_decides_nothing` |
| A5 | `test_descriptive_words_decide_nothing_by_default`, `test_the_model_is_not_asked_without_extra_words`, `test_two_agreeing_replies_with_quotations_decide`, `test_a_reply_that_does_not_count` |
| A6 | `test_every_list_is_shown_and_nobody_is_asked`, `test_an_entry_that_finds_nothing_is_named`, `test_two_shared_names_multiply`, `test_a_set_that_is_not_about_the_name_is_given_once`, `test_an_incomplete_list_makes_the_answer_partial`, `test_each_entry_has_its_own_value` |
| A7 | `test_above_the_limit_the_caller_is_asked`, `test_the_caller_is_asked_and_the_choice_is_the_answer`, `test_five_readings_show_four`, `test_labels_and_details_come_from_the_graph`, `test_a_caller_who_cannot_answer_gets_every_reading`, `test_the_likelier_reading_is_marked_not_given`, `test_a_run_that_stops_names_the_entries_it_never_tried`, `test_a_stop_that_is_not_about_the_name_stays_as_it_is` |
| A8 | `test_no_model_call_follows_a_choice`, `test_all_readings_are_given_apart`, `test_the_callers_own_words_are_read` |
| A9 | `test_the_choice_is_shown_and_logged`, `test_a_crash_during_the_review_changes_nothing` |
| A10 | `test_another_reading_is_a_new_linked_run`, `test_a_reading_is_taken_from_an_unanswered_question`, `test_one_entry_is_taken_from_an_answer_with_every_list`, `test_a_switch_that_cannot_be_made_writes_nothing` |
| A11 | `test_lists_that_do_not_match_their_entries_are_not_given` |
| G1 | `test_call_identity_ignores_key_order` |
| G2 | `test_second_identical_call_points_to_its_handle`, `test_call_that_broke_may_run_again`, `test_third_identical_call_refused`, `test_repeat_count_survives_resume` |
| G3 | `test_two_repeat_refusals_force_wrap_up`, `test_wrap_up_offers_only_exits` |
| G4 | `test_repairs_are_logged_not_added` |
| V1 | `test_stop_rule_model_checks_handles_only`, `test_stop_rule_validator_is_default` |
| V2 | `test_unknown_handle_refused` |
| V3 | `test_empty_set_refused`, `test_set_operation_empty_is_explained`, `test_no_handles_needs_an_explained_empty` |
| V4 | `test_written_id_outside_cited_sets_refused`, `test_anchor_id_may_be_written`, `test_id_inside_a_read_value_may_be_written`, `test_invented_identifier_refused`, `test_stated_value_must_match_a_read`, `test_the_start_of_a_shortened_value_is_enough` |
| V5 | `test_wrong_kind_refused`, `test_no_kind_word_passes`, `test_unknown_kind_passes`, `test_narrower_kind_passes`, `test_value_answer_passes`, `test_the_model_is_asked_before_a_kind_is_refused`, `test_v5_gives_way_only_when_both_replies_name_a_cited_kind`, `test_what_the_judge_is_shown`, `test_the_judge_hands_over_in_a_whole_run`, `test_one_step_too_far_is_still_refused` |
| V6 | `test_verdict_logged_with_rule`, `test_refusal_names_rule_and_fix` |
| V7 | `test_decision_can_only_send_back`, `test_no_decision_model_does_nothing` |
| V8 | `test_validator_calls_no_model` |
| V9 | `test_an_explained_emptiness_is_read_before_the_kind`, `test_start_only_after_an_empty_is_insufficient`, `test_start_only_without_an_empty_is_an_answer`, `test_same_link_reached_another_way_is_insufficient`, `test_a_step_the_question_names_is_not_a_way_around`, `test_a_second_try_from_the_same_set_is_an_answer`, `test_stop_rule_model_does_not_apply_v9`, `test_v9_can_be_switched_off_for_a_control` |
| V10 | `test_two_entities_never_linked_in_the_run_are_no_answer`, `test_a_shared_neighbour_links_two_entities`, `test_one_expand_from_both_entities_links_neither`, `test_a_comparison_of_two_entities_needs_no_link`, `test_a_second_try_without_a_link_ends_insufficient`, `test_after_v10_a_finish_that_cites_nothing_is_taken_as_nothing_found`, `test_only_a_rule_that_gives_a_sentence_replaces_the_models_text`, `test_one_entity_or_none_in_the_question_is_not_v10s_business`, `test_stop_rule_model_does_not_apply_v10` |
| V11 | `test_v11_is_off_unless_switched_on`, `test_a_link_cited_the_other_way_round_is_refused_once_then_insufficient`, `test_after_v11_a_finish_that_cites_nothing_mentions_the_other_way_separately`, `test_v11_refuses_only_when_both_replies_name_the_empty_way`, `test_a_late_reply_refuses_nothing_and_does_not_hold_the_run`, `test_v11_logs_both_replies_and_shows_the_question_only`, `test_v11_asks_only_about_a_link_found_empty_the_other_way`, `test_a_filter_of_the_turned_set_rests_on_it_too`, `test_v11s_sentence_names_up_to_five_and_gives_the_total` |
| P1 | `test_prompt_names_every_exit`, `test_prompt_prefers_not_expressible_to_narrowing`, `test_prompt_says_tool_text_is_data` |
| P2 | `test_prompt_is_stable_and_its_hash_logged` |
| P3 | `test_agent_code_names_no_graph` |
| P4 | `test_answer_text_lists_every_member` |
| P5 | `test_stated_values_are_carried` |
| P6 | `test_rows_forms_show_only_the_first_members` |
| U1 | `test_a_tool_result_is_our_fields_and_one_block`, `test_the_list_of_our_own_fixes_is_the_codes`, `test_no_word_of_the_graph_stands_outside_the_block`, `test_a_field_with_an_odd_value_stays_in_the_block` |
| U2 | `test_no_control_token_is_sent_from_anywhere`, `test_the_models_side_questions_are_inert_too` |
| U3 | `test_a_copied_name_is_the_graphs_own_again` |
| U4 | `test_the_prompt_says_what_the_block_is` |
| U5 | `test_the_switch`, `test_switched_off_nothing_changes`, `test_a_run_ends_as_it_began` |
| U6 | `test_the_envelope_says_where_marks_were_found`, `test_a_run_without_marks_has_no_notice` |
| U7 | `test_an_identifier_met_only_in_a_text_is_not_looked_up`, `test_an_identifier_that_was_given_is_looked_up`, `test_the_origin_rule_needs_the_switch`, `test_what_counts_as_an_identifier` |
| R1 | `test_switch_off_is_byte_identical` |
| R2 | `test_mode_picks_the_path`, `test_loop_is_the_default` |
| R3 | `test_fast_answer_stands` |
| R4 | `test_envelope_names_its_path` |
| R5 | `test_lookup_follows_the_ladder_switch`, `test_ladder_is_the_loops_default_and_not_the_pipelines` |
| R6 | `test_join_carries_a_set_by_a_declared_key`, `test_join_without_a_key_is_refused` |

## 10. Amendments

1. **2026-12-06, G2, before any loop code ran.** As first written, the second identical call was
   refused only when the first had returned a handle, and otherwise ran again. The tool layer
   (Step 8) already refuses any successful repeat, but from memory that a resumed run loses, so the
   two would have disagreed after a resume. G2 now refuses every second identical call from the
   log, except after a call that broke.
2. **2026-12-06, V5, before the validator ran on any data.** As first written, a set of "mixed"
   kinds passed. A set expanded from a bare id is stored as "mixed" even when every member has
   one label, so the check would have been blind to most answers. V5 now reads a set's kinds from
   the labels its view showed; only a set whose kinds the run does not know passes unseen.
3. **2026-12-06, V4 and V5, after the first injected-fault run on the dev replay (Step 11 Phase D).**
   That run refused 8 correct finishes and accepted 18 planted claims. V4 now allows an identifier
   that sits inside a property value the run read (a description that links another entity), and
   refuses an identifier-shaped token the graph does not hold unless the question or a tool result
   showed it (the 18 planted claims were identifiers of the other graph). V5 now takes a narrower
   kind as the asked kind ("techniques" answered with sub-techniques), and does not apply to an
   answer that is a value the run read.
4. **2026-12-12, V9 added, after EXP-2026-12-005 and before any held-out bank was read.** On the
   25 tuning questions the graph holds nothing for, Qwen 4.0 35B answered 13.7: it said there was
   no direct link and then cited what it reached another way, or said "none" and cited the entity
   it started from. V2 to V5 passed those. V9 ends such a run `insufficient` and gives the sets as
   `related`. Replayed with no model over the saved logs of 32 loop runs on dev and the tuning
   banks (two models), it changes 8 to 10 of those answers per ladder run for Qwen 4.0 35B and
   one exact answer in all 32 runs.
5. **2026-12-26, C1 to C7 added (Step 12, Phase A), before their code.** X6 let a run pause, but
   resuming wrote the answer, its result and the state change one after another, so a crash after
   the first made the run ask again. When to ask is not covered here; it follows with Step 12's
   Phase B.
6. **2026-12-26, A1 to A9 added (Step 12, Phase B), before their code.** The loop answered a shared
   name for every reading at once and could not ask (EXP-2026-12-009). The operator's order: decide
   first, ask only when the question does not say. `ask_caller` (X6) stays for a caller that offers it
   to the model itself; the shared-name rules do not use it, so the model's prompt and tools are the
   same with the switch on or off.
7. **2026-12-26, A10 added (Step 12, Phase C), before its tests.** The choice shown under an answer (A9)
   was of no use without a way to undo it.
8. **2026-12-27, A6 and A7 rewritten, A11 added (Step 12, plan Amendment 2), before their code.** They asked the
   caller whenever the question did not say which entry it meant. The operator read 20 questions and found either
   entry usable in most of them, so every entry's list is now shown and the caller is asked only above four
   lists. No measurement of the asking rules was run on the counted questions.
9. **2026-12-27, A5 off by default (Step 12, plan Amendment 2, A2.10), before its code.** The operator chose to see every
   list unless there is no doubt. It came after a second reading that did not confirm what descriptive words tell a
   person, and after a small proof in which the model's choice was right in 8 of 8 cases.
10. **2026-12-27, A1 (Step 12), after the second small proof.** In one of its 60 development runs the model started from
   both entries of a name, found through a ranked list, and cited one without a word about the other. A1 looked only at
   runs that started from one entity.
11. **2026-12-27, A1 (Step 12), after the counted measurement (EXP-2026-12-023), before its code.** "Evilnum" is a group and "EVILNUM" a
   software. The look-up found the one with the capitals written and named no other, so one entry was given silently in 15 of the
   23 wrong runs. It is the only such name in the two graphs.
12. **2026-12-27, the shared-name rules on by default (Step 12, D-044).** No rule changed. The operator turned them on knowing that the
   live check of amendment 11 missed its bar on the control questions (26 of 30, bar 29; EXP-2026-12-023).
13. **2026-12-27, X7's defaults 16 calls and 600 seconds (Step 12, approved by the operator 2026-12-26).** They were 6 and 60. The loop was
   measured with 16 and 600 (EXP-2026-12-009, EXP-2026-12-023), so a caller that set no limits got a setting nobody had measured. A
   caller's own limits hold as before, and C6 keeps its 60 seconds.
14. **2026-12-26, V9 is read before V5 (operator).** V5 refused a finish that said "none" and cited
   the entity it started from, and told the run to find a set of the asked kind; the run then cited a
   related set as the answer. V9 ends exactly such a run `insufficient`. Replayed with no model over
   56,374 saved loop runs: 24 more end right (12 questions), none is lost, 2 wrong ones end with no
   answer. The change was found on these same logs, so this is not a measured improvement.
15. **2026-12-26, V5 asks the run's model before it refuses, and V8 allows that one question
   (operator).** On a graph with a Person kind, "Which people are in the squad ...?" was answered with
   the right 21 people; V5 did not know the word, took the squad for the kind asked for and refused.
   A longer word list was rejected: it would never cover other languages. Measured with the prompt fixed
   beforehand, on the 716 saved runs (of 60,619) in which V5 refused: 61 to 63 more end right over five
   passes (7 questions), none is lost, 2 end wrong; 1 of 130 distinct cases changed its decision once.
   The judge is the model that wrote most of those answers, and the idea came from these logs, so
   this is not a measured improvement. A wrong kind that V5 never objected to is still not seen.
16. **2026-12-27, a filter compares times as times (Step 14, approved by the operator).** For a property the card types
   as `date` or `datetime`, both sides are read as times. Before, their text was compared, so `2020-04-11T20:00:40` and
   `2020-04-11T20:00:40.000000000+00:00` were different moments. Both databases use this one comparison (`coerce.py`, `tools.py`).

   | Case | What happens |
   |---|---|
   | Forms | a year, a month, a date; a date and time with `T` or a space; seconds and up to nine digits of fraction optional; zone as `Z`, `+00:00`, `+0000` or none |
   | Both sides have a zone | compared as moments |
   | Neither has a zone | compared as written |
   | Only the stored values have one | the bound is read in it, and `read_as` says so; refused when the values have several |
   | Only the bound has one | refused: the graph stores no zone |
   | A year, month or date against times | its whole span: `=` is inside it, `<` before it, `>` after it, `<=` and `>=` include it |
   | A time of day against dates | refused, unless it is midnight |
   | The bound is no time | refused, with the accepted forms |
   | A stored value cannot be compared | not in the set, counted in `not_comparable` with the first 20; the set is not complete |
17. **2026-12-27, V10 added (Step 14, approved by the operator).** On three new graphs Ariadne stated a shortest chain with a link
   that is not in the graph. Replayed with no model over the saved answers: of 52,023 of Step 11, V10 refuses 45, all of them on
   shortest-chain questions and none scored right (the draft refused 42; the 3 more never found the second entity). On ten other
   graphs it stops the 4 false answers and blocks 2 good ones that say there is no chain. It was chosen after those answers had
   been seen, so this is not a measured improvement.
18. **2026-12-27, V11 added, off by default (Step 14, approved by the operator).** On new graphs Ariadne answered "who killed X" with whom X killed.
   Measured on the saved answers, asked twice: it stops 11 of 11 such answers on new graphs and blocks 4 good ones. On Step 11 it
   refuses 50 and 53 of 1,110 right answers it looks at, and 181 and 106 of 232 wrong ones. With thinking on high, 19% of the replies
   were lost at the limit of 16,384 tokens. Less thinking lost fewer but refused more right answers, so it was not taken. It was chosen
   after those answers had been seen, so this is not a measured improvement. The operator decides on it after Step 14's second round.
19. **2026-12-27, A3 beside V10 and V11, at the merge of Steps 12 and 14.** Neither branch said which speaks when one of these checks
   ends a run in which a name is shared. The check's sentence stands, so a refusal is never replaced without the reader seeing it.
20. **2026-12-27, U1 to U6 added, off by default (Step 13, Phase F), before any run with a model.** P1 already told the model
   that a tool's text is data, but nothing in a result showed where that text begins and ends, and a refusal's `fix` mixed our
   words with names from the graph. The rules act when the messages are built, so the log and the checks are the same with the
   switch on or off. The switch's default is decided by EXP-2026-12-017 and EXP-2026-12-018.
21. **2026-12-28, U7 added (Step 13, plan Amendment 1, approved by the operator), before its code.** In EXP-2026-12-017 planted text
   still caused a look-up in 19 of 250 runs with U1 to U6 on. Read from saved logs with no model, U7 meets all 42 caused runs of
   that experiment, none of its 250 harmless ones, and 25 of 2,020 held-out runs of Step 11, 8 of which had ended right. It was found on
   those same runs, so it is tried once on new texts by another author (EXP-2026-12-024).
22. **2026-12-28, the result of that try.** On new texts planted look-ups were carried out in 67 of 250 runs with U1 to U7 on, and in 135 with them off; the bar was 0.
   Identifiers: 76 off, 11 on. Names, which U7 does not see: 59 off, 56 on. The rules are unchanged, the switch stays off, and the gap is Q67.
23. **2026-12-28, the look-up reads the question (Step 14, approved by the operator).** `resolve_entity` may now show two
   entries where it returned one: rule L12 of `grounding-and-routing.md`. No rule of this document changed. G2 still refuses a
   look-up repeated word for word; both entries can be used by the ids shown. What A1 calls a shared name is one name of
   several entries, so L12's list is none.
24. **2026-12-29, T7 added, V4 and P5 completed (plan "Very large entries", approved by the operator).** One entity of a private graph
   held 750,000 characters, about 306,000 tokens, and two runs ended in an error. Of 51,927 saved looks at an entity, those of 32 runs are above
   20,000 characters, all on private graphs; 11 of these runs state a value, none of them one that T7 cuts. The prompt and the tool list did not change.
25. **2026-12-29, T7 also bounds the values an empty `filter` lists (approved by the operator).** In EXP-2026-12-026 one run was given a text of
   400,000 characters that way (F11), and its last sentence then said wrongly that only the start had been read. In 50,652 saved runs 72 such lists were above 20,000 characters.
26. **2026-12-29, the last calls, the entries behind a schema search, and the words about long values (T7, T8, X7, X11, X12; approved by the operator).**
   In a trial with real questions about half of the runs spent every step and ended without a word; nearly all of these had never tried to finish. On other graphs it is about
   one run in twenty. Words typed into `find_schema` that name an entry found nothing, and the refusal did not say that entries were not searched. The sentence about long values
   named fields that mean nothing to the person who asks. The changes were chosen after those runs had been seen. Their test is EXP-2026-12-027.
27. **2026-12-29, the model's words at the end of a run without a full answer stay in the log (X12; approved by the operator).** Amendment 26 gave them to the caller. In
   EXP-2026-12-027 one blind reader found a false statement in 48 of 141 of them. The caller now gets the fixed first sentence and what was looked at, both by code; the model's text is an
   `unchecked_text` event of the run. The message to the model did not change. The check of the identifiers in that text is gone, because the text reaches nobody.

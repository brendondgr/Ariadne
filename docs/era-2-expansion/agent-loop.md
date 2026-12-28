# The agent loop: how a model answers a question with the catalog's tools

**Status:** written 2026-12-06 (Era 2, Step 11, Phase B), before any loop, validator, prompt or
route code. This document is the oracle for that code: the tests named in § 9 check the code
against it. When the code and this text disagree, the code is wrong. A change here is a dated
amendment (§ 10), never a silent edit.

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
| `ARIADNE_AGENT_LOOP` | on | § 6, the route. An off value (`0`, `off`, `no`, `false`) means the pipeline alone. `fallback` means the fast path first and the loop when it gives no answer. |
| `ARIADNE_AGENT_CLARIFY` | on | § 2, the shared-name rules (A). An off value (`0`, `off`, `no`, `false`): an answer that rests on a shared name is given as the model cited it. |
| `ARIADNE_GROUND_LADDER` | unset | Unset: the ladder inside the loop's `resolve_entity`, today's look-up in the pipeline and the typed planner (Step 10's default there is unchanged). On: the ladder in both. An off value: today's look-up in both (R5). |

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
exit, the run ends `insufficient`. The reason names the budget and, when a `finish` was refused
in this run, the last refusal.

**X8. A reply without calls ends the run.** Status `insufficient`, saying the model stopped
without an exit; or `error` when the reply itself was broken.

**X9. A failure of the loop is an envelope.** An exception while calling the model ends the run
`error` with the reason. Nothing is raised to the caller.

**X10. An exit runs last in its turn.** When a turn holds an exit and other calls, the other
calls run first, then the first exit. Later exits of that turn are not run.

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
the one that came back empty: another reading may hold what the one tried does not.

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
property, a value) must equal a value this run read from the store for that entity and property.

**V5. The kind asked for is a kind returned.** When the question writes a kind other than the
kind of the entity it starts from, at least one cited set must hold an entity of an asked kind,
or of a kind whose name contains the asked kind's words (a narrower kind). A set's kinds are the
labels its view showed. There is no evidence, and the check passes, when the question writes no
kind, when the run does not know a cited set's kinds, or when the answer states a value it read
(the answer is then the value, not a set).

**V6. Every verdict is logged, and a refusal says how to fix it.** Each `finish` writes one
`validator` event with the verdict and the rule that decided it. A refusal uses the one refusal
shape and names its rule.

**V7. A decision model may only send an answer back.** Under `validator+decision`, after V2 to
V5 pass, one decision model is asked a choice question about whether the cited sets answer the
question. It can refuse a `finish`; it can never accept one the rules refused. Without a
decision model the rule does nothing.

**V8. The rules call no model.** V2 to V6 and V9 read only the log, the handle store, the card
and the name index.

**V9. An explained emptiness is not answered around.** Under `validator` and
`validator+decision`, after V2 to V5 pass, a `finish` that states no value it read is accepted as
`insufficient` (X4), not as an answer, in two cases. (a) Every cited set is an entity the run
resolved, and the store explained an empty result for an `expand` from one of them. (b) The store
explained an empty result for an `expand` from a set, and a cited set was reached from that same
set through one or more sets in between, by the same relation or to the same kind that was
empty. Case (b) does not apply when a set in between is of a kind the question asks for, or of a
kind named more narrowly than one the question asks for or starts from. The envelope then
carries the cited sets as `related`: sets the run reached, which are not the answer and are not
cited. A second `expand` from the same set (another direction, another relation) is a correction
and is not covered. `ARIADNE_AGENT_V9=off` switches the rule off; it exists for a measurement control (EXP-2026-12-008) and is on by default.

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
entity and property, as read from the store.

**P6. Three ways to show a result, for measurement.** `views` (the default: T4), `rows` (the
first members only, with no word that more exist) and `rows_labelled` (the first members and a
line saying how many were left out). `rows` and `rows_labelled` exist to measure what `views`
buys; under them the envelope holds only what the model was shown.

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

## 8. Fixed values

None is fitted. Each is a plain choice, and changing one is an amendment.

| Value | Rule | Chosen |
|---|---|---|
| calls of one turn run at a time | T3 | 8 |
| identical calls before the unconditional refusal | G2 | the third (the second, unless the first broke) |
| repeat refusals before the wrap-up | G3 | 2 |
| members shown under `rows` and `rows_labelled` | P6 | 10, the view's sample size |
| model calls left after an answer, at least | C6 | 4 |
| active seconds left after an answer, at least | C6 | 60 |
| lists shown together, at most | A6 | 4; a parameter of the session |
| readings shown as options | A7 | 4, the contract's limit |
| replies that must agree | A5 | 2, one for each order |
| step cap | X7 | from the request's budget; 16 when it sets none |
| time budget | X7 | from the request's budget; 600 active seconds when it sets none |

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
| R | `utils/agent/tests/test_loop_route.py` | F |

| Rule | Tests |
|---|---|
| T1 | `test_resumed_run_equals_uninterrupted` |
| T2 | `test_pending_calls_run_before_the_model_is_asked` |
| T3 | `test_calls_of_one_turn_run_concurrently`, `test_parallel_log_is_stable` |
| T4 | `test_model_sees_views_not_ids` |
| T5 | `test_messages_are_rebuilt_from_the_log` |
| T6 | `test_tool_failure_is_a_result` |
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
| C1 | `test_a_waiting_run_is_answered_and_finished_by_other_processes`, `test_waiting_reads_the_log_not_the_state` |
| C2 | `test_a_run_pauses_once` |
| C3 | `test_a_bad_answer_changes_nothing`, `test_words_that_name_an_option_choose_it`, `test_all_only_where_offered` |
| C4 | `test_a_crash_at_every_append_of_a_paused_run`, `test_of_two_answers_at_once_one_is_recorded`, `test_a_failed_write_leaves_the_run_waiting` |
| C5 | `test_labels_are_made_distinct` |
| C6 | `test_an_answer_at_the_step_cap_leaves_four_calls`, `test_an_answer_at_the_time_budget_leaves_time`, `test_waiting_time_is_not_charged` |
| C7 | `test_accept_opens_no_store_and_no_model` |
| A1 | `test_a_name_found_beside_its_twin_is_shared`, `test_a_value_several_entities_have_is_not_a_shared_name`, `test_a_silent_pick_of_one_twin_is_caught`, `test_a_silent_pick_after_trying_both_is_caught`, `test_a_twin_in_other_capitals_is_shared`, `test_an_entity_found_by_its_identifier_has_no_twin`, `test_no_shared_name_changes_nothing` |
| A2 | `test_an_unused_shared_name_is_not_relevant` |
| A3 | `test_each_reading_is_run_alone`, `test_same_results_need_no_choice`, `test_a_filter_and_a_set_operation_are_repeated`, `test_a_step_that_cannot_be_repeated_leaves_the_answer`, `test_a_store_that_fails_during_the_review_leaves_the_answer`, `test_the_twin_that_was_not_tried_is_found` |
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
| V4 | `test_written_id_outside_cited_sets_refused`, `test_anchor_id_may_be_written`, `test_id_inside_a_read_value_may_be_written`, `test_invented_identifier_refused`, `test_stated_value_must_match_a_read` |
| V5 | `test_wrong_kind_refused`, `test_no_kind_word_passes`, `test_unknown_kind_passes`, `test_narrower_kind_passes`, `test_value_answer_passes` |
| V6 | `test_verdict_logged_with_rule`, `test_refusal_names_rule_and_fix` |
| V7 | `test_decision_can_only_send_back`, `test_no_decision_model_does_nothing` |
| V8 | `test_validator_calls_no_model` |
| V9 | `test_start_only_after_an_empty_is_insufficient`, `test_start_only_without_an_empty_is_an_answer`, `test_same_link_reached_another_way_is_insufficient`, `test_a_step_the_question_names_is_not_a_way_around`, `test_a_second_try_from_the_same_set_is_an_answer`, `test_stop_rule_model_does_not_apply_v9`, `test_v9_can_be_switched_off_for_a_control` |
| P1 | `test_prompt_names_every_exit`, `test_prompt_prefers_not_expressible_to_narrowing`, `test_prompt_says_tool_text_is_data` |
| P2 | `test_prompt_is_stable_and_its_hash_logged` |
| P3 | `test_agent_code_names_no_graph` |
| P4 | `test_answer_text_lists_every_member` |
| P5 | `test_stated_values_are_carried` |
| P6 | `test_rows_forms_show_only_the_first_members` |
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

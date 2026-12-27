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
configuration measured on the held-out banks (EXP-2026-12-009).

| Switch | Default | What it does |
|---|---|---|
| `ARIADNE_AGENT_LOOP` | on | § 6, the route. An off value (`0`, `off`, `no`, `false`) means the pipeline alone. `fallback` means the fast path first and the loop when it gives no answer. |
| `ARIADNE_GROUND_LADDER` | unset | Unset: the ladder inside the loop's `resolve_entity`, today's look-up in the pipeline and the typed planner (Step 10's default there is unchanged). On: the ladder in both. An off value: today's look-up in both (R5). |
| `ARIADNE_AGENT_V11` | off | `on`: the check that a link is not answered the wrong way round (V11), which asks the run's model. Any other value is off. |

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
- V9 does not see a way around that starts from the same set as the empty result (the children
  of an entity given when its parents were asked for). It reads kinds by name, as V5 does.
- V10 reads identifiers, not names, and it does not read the sentence: a comparison it lets through could still be worded
  as a link. The members of the cited sets are listed below the sentence in every answer (P4).
- V11 sees a reversed link only when the run also tried the other direction and found it empty. A run that is stopped while it
  checks a finish asks V5's and V11's question again when it is resumed, and the model may then say something else.

## 8. Fixed values

None is fitted. Each is a plain choice, and changing one is an amendment.

| Value | Rule | Chosen |
|---|---|---|
| calls of one turn run at a time | T3 | 8 |
| identical calls before the unconditional refusal | G2 | the third (the second, unless the first broke) |
| repeat refusals before the wrap-up | G3 | 2 |
| members shown under `rows` and `rows_labelled` | P6 | 10, the view's sample size |
| seconds for V11's two calls together | V11 | 150: the 99th percentile (149 s) of the replies that arrived in its measurement |
| step cap | X7 | from the request's budget; 6 and 12 are compared in Step 11 Phase G |

## 9. Rules to tests

Each rule names the tests that check it. `utils/agent/tests/test_agent_loop_doc.py` fails if a
rule has no row, a row names no test, or a named test is missing from a test file that exists.
The files arrive with their phases:

| Rules | Test file | Phase |
|---|---|---|
| T, X, G | `utils/agent/tests/test_loop.py` | C |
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
| G1 | `test_call_identity_ignores_key_order` |
| G2 | `test_second_identical_call_points_to_its_handle`, `test_call_that_broke_may_run_again`, `test_third_identical_call_refused`, `test_repeat_count_survives_resume` |
| G3 | `test_two_repeat_refusals_force_wrap_up`, `test_wrap_up_offers_only_exits` |
| G4 | `test_repairs_are_logged_not_added` |
| V1 | `test_stop_rule_model_checks_handles_only`, `test_stop_rule_validator_is_default` |
| V2 | `test_unknown_handle_refused` |
| V3 | `test_empty_set_refused`, `test_set_operation_empty_is_explained`, `test_no_handles_needs_an_explained_empty` |
| V4 | `test_written_id_outside_cited_sets_refused`, `test_anchor_id_may_be_written`, `test_id_inside_a_read_value_may_be_written`, `test_invented_identifier_refused`, `test_stated_value_must_match_a_read` |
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
5. **2026-12-26, V9 is read before V5 (operator).** V5 refused a finish that said "none" and cited
   the entity it started from, and told the run to find a set of the asked kind; the run then cited a
   related set as the answer. V9 ends exactly such a run `insufficient`. Replayed with no model over
   56,374 saved loop runs: 24 more end right (12 questions), none is lost, 2 wrong ones end with no
   answer. The change was found on these same logs, so this is not a measured improvement.
6. **2026-12-26, V5 asks the run's model before it refuses, and V8 allows that one question
   (operator).** On a graph with a Person kind, "Which people are in the squad ...?" was answered with
   the right 21 people; V5 did not know the word, took the squad for the kind asked for and refused.
   A longer word list was rejected: it would never cover other languages. Measured with the prompt fixed
   beforehand, on the 716 saved runs (of 60,619) in which V5 refused: 61 to 63 more end right over five
   passes (7 questions), none is lost, 2 end wrong; 1 of 130 distinct cases changed its decision once.
   The judge is the model that wrote most of those answers, and the idea came from these logs, so
   this is not a measured improvement. A wrong kind that V5 never objected to is still not seen.
7. **2026-12-27, a filter compares times as times (Step 14, approved by the operator).** For a property the card types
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
8. **2026-12-27, V10 added (Step 14, approved by the operator).** On three new graphs Ariadne stated a shortest chain with a link
   that is not in the graph. Replayed with no model over the saved answers: of 52,023 of Step 11, V10 refuses 45, all of them on
   shortest-chain questions and none scored right (the draft refused 42; the 3 more never found the second entity). On ten other
   graphs it stops the 4 false answers and blocks 2 good ones that say there is no chain. It was chosen after those answers had
   been seen, so this is not a measured improvement.
9. **2026-12-27, V11 added, off by default (Step 14, approved by the operator).** On new graphs Ariadne answered "who killed X" with whom X killed.
   Measured on the saved answers, asked twice: it stops 11 of 11 such answers on new graphs and blocks 4 good ones. On Step 11 it
   refuses 50 and 53 of 1,110 right answers it looks at, and 181 and 106 of 232 wrong ones. With thinking on high, 19% of the replies
   were lost at the limit of 16,384 tokens. Less thinking lost fewer but refused more right answers, so it was not taken. It was chosen
   after those answers had been seen, so this is not a measured improvement. The operator decides on it after Step 14's second round.

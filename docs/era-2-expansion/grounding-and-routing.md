# Grounding and routing: how a question finds its entity, its relation and its path

**Status:** written 2026-11-26 (Era 2, Step 10, Phase C), before any ladder, link-choice,
reading-check or router code. This document is the oracle for that code: the tests named in § 8
check the code against it. When the code and this text disagree, the code is wrong. A change
here is a dated amendment (§ 9), never a silent edit. The code exists. The ladder (§ 3) is used by the agent loop; the relation
choice, the reading check and the router (§§ 4 to 6) were measured in EXP-2026-11-024 and stay off.

**Why it is written first.** Two paths answer a question: the rules-only fast path and the model
path. Today each finds entities its own way, and the model path's look-up accepts a ranked match
that the fast path would refuse. One written policy keeps both paths on the same rules.

**What decided the rules.** September's correctness work (EXP-2026-09-021 to -028, D-035 to
D-038) and Step 10's baseline (EXP-2026-11-023):

| Finding | Where | Rule it decides |
|---|---|---|
| A ranked name match accepted on its lead is right 68% of the time | EXP-2026-08-020 | L7 |
| Reranking changes which wrong entity is chosen, not how often | EXP-2026-09-028 | L7, L10 |
| A one-word name that is an ordinary word binds wrong entities; a frequency rule drops "Phishing" | EXP-2026-09-023 | L4 |
| The look-up, given a phrase that contains another entity's exact name, was wrong 17 times of 17 | EXP-2026-11-023 | L5 |
| ATT&CK stores 695 aliases on 272 nodes and nothing reads them; 10 are shared by two nodes, 7 equal another node's name | EXP-2026-11-023 | L4, L6 |
| With an identifier written, 143 of 149 lost questions had the right entity and no right relation | EXP-2026-11-023 | K5 |
| Searching the card with the whole question puts the right relation in the top 3 for 0.64 and 0.26 of two wordings | EXP-2026-11-023 | K5 |
| A generated synonym list lost answers because nouns such as "tool" bound too widely | EXP-2026-09-027 | K8 |
| A decision model fails as a yes/no judge; its confidence gate saves calls, not errors | EXP-2026-11-014 | G5, C4 |

**Words used here.** An *entity* is one node of a graph. Its *kind* is its label on the source
card. A *relation* is an edge type. An *option* is one line of the card: a kind, a relation, a
direction and the kind it reaches. A *reading* of a question is an entity, an option and a
shape. The plain-language pages call these the thing, the link and the reading.

**Switches.** All off by default, with one exception since D-043 (2026-12-14): inside the agent loop's `resolve_entity` the ladder
is on unless `ARIADNE_GROUND_LADDER` is set to an off value.

| Switch | Turns on |
|---|---|
| `ARIADNE_GROUND_LADDER` | § 3, the entity ladder, for the fast path and for `resolve_entity` |
| `ARIADNE_GROUND_DECIDER` | L10, the decision model's ordering of candidates. Checked 2026-12-30: no code reads this switch |
| `ARIADNE_LINK_BY_MEANING` | § 4, the relation choice |
| `ARIADNE_READING_CHECK` | § 5, whichever check passed its bar |
| `ARIADNE_FAST_ROUTER` | § 6, the router |

---

## 1. What the rules read

- **The source card:** kinds, relations, options with their directions and plain readings,
  relation glosses and aliases.
- **The identifier schemes** learned per graph (EXP-2026-08-005).
- **The name index** of each graph: entity ids, kinds, names, descriptions, and (new) aliases.
- **The question's text,** through `TaskSignals` only.

Nothing in this document names a graph, a kind or a relation. Examples do; rules do not.

## 2. Rules every part follows

**G1. Off means today.** With a switch off, the code it guards changes nothing: the same
queries, the same records, the same planner prompt and tool list, byte for byte.

**G2. A fast answer needs exact evidence.** The entity is bound by a written identifier, a
complete name or an alias. The relation is bound by a card word or accepted under K6 or K7. A
ranked match, a model's pick or a default never unlocks a fast answer.

**G3. Never a silent guess.** Every outcome that is not an answer says which status and which
rule produced it. Two equally supported choices are reported as two, never settled by list
order, name length, score order or graph order.

**G4. Thresholds are fitted on tuning halves only.** Each fitted value is written in § 7 with
the set it was fitted on, the figure it gave there, and the date. Until a value is written in
§ 7 the rule that needs it does not fire.

**G5. A decision model is asked choice questions only.** It is shown options and "none of
these", in two option orders, and the two answers are averaged. Its answer may reorder a hint.
It never changes a status, accepts a relation, or passes a check on its own. One decision model
runs at a time.

**G6. Every decision is recorded.** The status, the evidence, the options considered with their
scores, and the rule that fired are kept on the result, so the router and the hint need no
second look-up.

## 3. The entity ladder (L)

**L1. One ladder, two callers.** The fast path and the `resolve_entity` look-up call the same
function. It has two scopes:
- *question:* the text is a whole question;
- *phrase:* the text is the words for one entity, as the look-up receives them.

The same text, scope, graphs and kinds always give the same status.

**L2. Five statuses.** A call returns exactly one:

| Status | Meaning | Carries |
|---|---|---|
| `found` | exactly one entity, by exact evidence | the entity, and how: `id`, `name` or `alias`; any collision that L6 settled |
| `ambiguous` | two or more entities, each by exact evidence | all of them, each with how |
| `candidates` | no exact evidence; a ranked list | up to 8 entities with scores |
| `none` | no exact evidence, and no candidate strong enough | the top scores seen |
| `not_found` | an identifier was written and the graph does not hold it | the identifier and the scheme it matched |

**L3. Rung 1, a written identifier.** Text that matches a graph's identifier scheme, or a token
that is exactly the id of an entity the graph holds, is an identifier, not a name (amendment 3).
- If the graph holds it: `found`, how `id`.
- If another live graph holds it: `found` on that graph, with a note.
- If no live graph holds it: `not_found`. It is never searched by name.
- In question scope, when at least one identifier is written, rung 2 does not run. Several
  written identifiers are several found entities.
- In phrase scope, a phrase that is an entity's id from end to end is that id, whatever it looks like (letters only, digits
  only); a part of a phrase never counts. If the phrase is also the name or an alias of another entity, both are exact
  evidence and L6 decides, so neither is hidden (Step 14, 2026-12-27).

**L4. Rung 2, a complete name or an alias.** An entity matches when its complete name, or one of
its aliases, appears in the text as whole words.
- Aliases are the strings the graph stores in its alias properties. An alias equal to its own
  entity's name is ignored.
- A match nested inside a longer match is dropped, across graphs ("Phishing" inside "Spear
  Phishing").
- A one-word name or alias matches only when the text writes it as a standalone proper noun:
  the same casing, a whole word, not inside a longer capitalised run, at least three
  characters. Sentence-initial capitals do not count as casing.
- A name that is a schema word of its graph (a kind's own word) does not match.

**L5. In phrase scope, the name must cover the phrase.** A name or alias gives exact evidence
only when it equals the phrase after removing leading articles and at most one kind word of the
matched entity's own kind from either end. A name that is only part of the phrase is not exact
evidence: its entity is listed first among the `candidates`, marked `contained`.

*Example.* The phrase "the Phishing technique" is covered by the name "Phishing". The phrase
"credentials stolen through Remote Services" is not covered by "Remote Services".

**L6. Deciding among exact matches.** In this order:
1. one entity: `found`;
2. several, and the allowed kinds are known (L9): keep the entities of an allowed kind. One
   left: `found`, and the others are carried as a settled collision;
3. several, exactly one matched by name and the rest by alias: `found` by name, and the alias
   matches are carried as a settled collision;
4. otherwise: `ambiguous`.

Order, name length, score and graph order are never used.

**L7. Rung 3, ranked search, gives candidates only.** With no exact evidence, the name index
ranks entities and the status is `candidates`: the top 8, each with its score and one-line
description. A ranked match is never `found`, whatever its lead. The lead rule the look-up uses
today (a minimum score and a ratio to the runner-up) is not applied.

**L8. `none`.** The status is `none` when the ranked search returns nothing. A fitted rule may
widen this: a floor on the top score and a gap to the runner-up, fitted against questions whose
entity was removed from the index. The fitted rule fires only if it is in § 7 and its false
alarms on questions whose entity is present were at most 0.05.

**L9. The right-kind filter.** The allowed kinds come from the caller's explicit kind or from a
relation accepted under § 4. They never come from a ranked match or a model's pick.
- Among `candidates`, entities of other kinds are dropped.
- Among exact matches, L6 step 2 applies.
- The filter never removes the only exact match. An entity of a kind the relation does not
  allow stays `found` and is marked `kind_mismatch`.

**L10. The second opinion.** With `ARIADNE_GROUND_DECIDER` on, the decision model is shown the
candidates and "none of these" (G5). Its answer reorders the candidates. The status stays
`candidates`.

**L11. In question scope, the rest of the question must be accounted for** (amendment 2). A
name or alias is exact evidence only when at most a fitted number of the question's other words
are unexplained (G4, § 7). A word is explained when it is part of an exact match, a function
word, a number, a word that names a live graph, or a word of a live card (a kind, a property, a
relation, a reading, a gloss or an alias, compared by stem). Otherwise the name is part of a description of something else: its
entity is listed first among the `candidates`, marked `contained`.

*Example.* "Which taxonomy entry does Application Fingerprinting map to?" leaves nothing
unexplained. "Which techniques did the 2016 Industroyer assault on an Eastern European nation's
distribution substations use?" leaves six words, so "Industroyer" is not accepted.

**L12. A look-up of a shortened name does not decide** (amendment 11). In phrase scope, when a run has a
question and the look-up is about to return one entity by its complete name or alias, the question is read
again. If every place where it writes that name lies inside a longer name or alias of another entity, the
look-up returns `candidates`: the entities with the longest such name first, the matched one last.
- The match stands when the question also writes the name on its own, does not write it, or writes it inside
  a longer name of the same entity, and when the look-up was by identifier.
- It is done once per looked-up text in a run. A second look-up of that text that the loop lets run gives the match.
- No value is fitted, and nothing is ranked.

*Example.* The question says "Maple Syrup-Grade A" and the look-up asks for "Maple Syrup". Both names exist,
so both entities are shown, "Maple Syrup-Grade A" first.

**L13. A look-up without an exact match also reads the entries' other texts** (amendment 12). `resolve_entity` keeps its result, the ranked
candidates (L7) or the refusal (L8), unchanged and first. Up to five entries found by a text follow as `in_texts`, each with the property and the sentence that matched.
- The texts are every text property and list of texts, whatever its name, and the sentences (four words or more) inside nested records. The name and
  `description` are left to the name index. Numbers are not read.
- A sentence counts when it holds a searched word that the entry's name does not, and name and sentence together hold two of the searched words (one, when only one was searched).
- A match in a text is never `found`. The kind filter applies as in L7. After an exact match nothing is added.

*Example.* "recipes handed in" is no name. The entry "Harvest Fair" holds "Recipes have to be handed in to Ada Brindle by the first frost.", so it is shown with that sentence.

## 4. Choosing the relation (K)

**K1. When this applies.** The shape of a question (expand, count, describe, scan, common) is
chosen as today. These rules apply when the shape needs a relation and every entity it starts
from is `found`.

**K2. Only the card's options can be chosen.** The choices are the options the card lists for
the found entity's kind. When L6 left several exact matches, the choices are the options of all
their kinds, and the accepted option then feeds L9. Direction is the chosen option's direction.
It is never taken from the wording alone.

**K3. A card word is exact evidence.** When the question writes a relation's own name, or the
kind word (singular or plural) that exactly one allowed option reaches, that option is accepted
without K6's test. This is today's behaviour and search never overrules it. If the search's top
option differs, the difference is recorded.

**K4. The asked answer kind narrows the choices.** When the question writes a kind word, options
that reach another kind are dropped. When it writes none, nothing is dropped.

**K5. Otherwise the relation is chosen by meaning, from one index.** The index is the one
`find_schema` uses: each option's relation name, plain reading, gloss, aliases, verb list (K8)
and target kind. The query is the question with the entity's mention removed: the identifier,
or the words of the matched name or alias. Each allowed option gets a score.

**K6. Accepting the top option.** The top option is accepted when its score is at least a floor
and its ratio to the runner-up is at least a margin. Both are fitted (G4, § 7).

**K7. A near-tie is run, not guessed.** When exactly two options are inside the margin and both
clear the floor, both are executed.
- The same set of entity ids: answer, with both options recorded.
- Different sets: no fast answer. Both go into the hint.

Three or more options inside the margin: no fast answer.

**K8. Paraphrases are verbs only.** A paraphrase list may add words to an option's index entry
only if the entry is a verb or verb phrase. The filter is a written rule that reads only the
entry's own words and the card, and it is fixed before the list is scored. A kind word never
binds a relation through the list; it acts through K3 and K4.

**K9. The option fills the answer kind.** An accepted option sets the kind the answer holds.
No relation is bound without its target kind.

**K10. No entity, no relation.** When no entity is `found`, the fast path chooses no relation.
`find_schema` still returns its ranked matches to the model path.

**K11. The second opinion.** The decision model may be shown the allowed options as plain
readings, with its own shortlist and "none of these" (G5). Its answer orders the options in the
hint. It does not accept one.

## 5. Checking the reading (C)

**C1. The baseline is unchanged.** The claim verifier checks the answer against the retrieved
records, as today. It does not compare the reading with the question.

**C2. The kind check.** When the question writes a kind word, the reading's answer kind must be
that kind. When it writes none, the check passes and counts as no evidence.

**C3. Read-back.** The reading is written as one sentence by template from the entity's name and
the option's plain reading. So are its siblings: the same entity with each other allowed option,
the same option reversed where the card lists it, and the same option on each other candidate
entity. Each sentence is scored against the question with the index's own scoring. The reading
passes when it scores highest by a fitted margin (G4), or ties only with siblings that K7 showed
return the same result.

**C4. The decision-model check.** The same sentences are shown as a choice with "none of these"
(G5). The reading passes when the averaged choice is the reading's own sentence.

**C5. What a check may do.** A failed check stops a fast answer and is written into the hint.
It never changes the reading and never produces an answer.

**C6. When a check ships.** A check is switched on only if, with thresholds fitted on one half
of the entities and judged on the other, it rejects at most 0.02 of right readings and catches
at least 0.50 of the planted wrong readings of at least one type (entity, relation, direction).
A check that misses the bar stays off and its figures stay in the record.

## 6. The router (R)

**R1. Three outcomes.** Every request gets exactly one, logged in the `fast_path` event with
the rule that fired:
- `answer_now`: the fast path's answer, marked `path = "fast"`;
- `go_on`: the model path runs, with a hint (R9);
- `ask_or_decline`: the candidates as a question when the caller can answer one; otherwise an
  honest "not found" or "not enough to answer".

**R2. The answer-now rule.** All of these hold, for every step of the fast path's plan:
1. every entity is `found` (L2) and none is marked `kind_mismatch`;
2. every relation was accepted by K3, K6 or an equal-result K7;
3. the compiled query passes the validator;
4. the reading check passes, if one shipped (C6);
5. the result is non-empty, or R6 explains its emptiness.

**R3. A shape that needs no entity.** A question the rules read as a scan over one kind is not
sent through the ladder. The fast path answers it as it does today.

**R4. `not_found` declines.** The answer says the identifier is not in the graph. It does not
go on: no path can retrieve what the graph does not hold.

**R5. `none` declines** with "not found", listing the top scores seen.

**R6. An empty result is an answer only when the store explains it:** the entity exists and
has no edge of the chosen relation in the chosen direction. Any other empty result fails R2.

**R7. `ambiguous` and `candidates`.**
- The caller can answer a question: ask, with the entities as the choices.
- Otherwise, mode `auto`: go on, with the entities in the hint.
- Otherwise, mode `fast`: decline with "not enough to answer", listing the entities.

**R8. Everything else goes on.** A found entity with no accepted relation, a failed validator,
a failed reading check, or an unexplained empty result: `go_on` in mode `auto`; "not enough to
answer" in mode `fast`.

**R9. The hint is typed data.** It holds each entity's status and evidence, the options
considered with their scores, the rule that stopped the fast answer, and any results already
computed, as handles. It holds no free text for a model to interpret.

**R10. Modes.** `fast` never goes on. `thorough` always goes on, and the fast path's result is
its hint. `auto` follows R2–R8.

**R11. No threshold of its own.** The router reads the statuses and acceptances §§ 3–5
produced. The same request gives the same outcome every time.

## 7. Fitted values

| Value | Rule | Fitted on | Figure there | Date |
|---|---|---|---|---|
| `none` floor and gap | L8 | not fitted: tried 2026-11-26 and failed its bar. A floor on the top score, fitted at 5% false alarms on one half of the fresh tuning questions, gave 4 false alarms in 60 on the other half (0.067) and caught 7 of 65 absent entities. The search score does not separate a missing entity from a present one | — | — |
| unexplained words allowed beside a name: 2 | L11 | fresh tuning half, question scope, the 66 questions where a name matched | the largest value with no wrong `found`: 59 of 59 right kept, 7 of 7 wrong refused. On Step 6's tuning banks: 66 of 66 right kept, 7 of 9 wrong refused | 2026-11-26 |
| relation floor and margin | K6, K7 | not fitted: tried 2026-11-26 and failed its bar. On the fresh tuning half the best margin (1.15) accepted 6 options on the judged half and 4 were right (bar 0.98). So no relation is accepted by score, and no near-tie is defined | — | — |
| read-back margin | C3 | not fitted: tried 2026-11-26 and failed its bar. At its loosest setting read-back rejected 210 of 300 right readings (bar 0.02) | — | — |
| the kind check ships (C2, C6) | C6 | planted wrong readings on the fresh tuning half, fitted on even base questions, judged on odd | judged half: 1 of 150 right readings rejected (0.007); 121 of 150 wrong relations caught (0.81). It does not catch a wrong entity or a reversed direction | 2026-11-26 |
| entity-alone answers (strict setting only): 2 unexplained words | amendments 8, 9 | the same value as L11 | 1 was tried: 4 fewer wrong answers on the fresh tuning half, 9 more controls lost | 2026-11-26 |

Fixed, not fitted: 8 candidates (L7); 5 entries found by a text, a sentence of four words or more, 300 characters shown (L13); at most two options in a near-tie (K7).

## 8. Rules to tests

Each rule names the tests that check it. `utils/agent/tests/test_grounding_routing_doc.py` fails
if a rule has no row, a row names no test, or a named test is missing from a test file that
exists. The files arrive with their phases:

| Rules | Test file | Phase |
|---|---|---|
| L | `utils/specialists/resolve/tests/test_ladder.py` | D |
| K | `utils/agent/tests/test_link_choice.py` | E |
| C | `utils/agent/tests/test_reading_check.py` | F |
| G, R | `utils/agent/tests/test_router.py` | G |

| Rule | Tests |
|---|---|
| G1 | `test_all_switches_off_is_byte_identical`, `test_off_keeps_planner_prompt_and_tools` |
| G2 | `test_no_fast_answer_without_exact_evidence` |
| G3 | `test_every_non_answer_names_status_and_rule` |
| G4 | `test_unfitted_rule_does_not_fire` |
| G5 | `test_decider_never_changes_status_or_acceptance` |
| G6 | `test_result_carries_evidence_and_rule` |
| L1 | `test_fast_path_and_lookup_share_one_ladder`, `test_same_input_same_status` |
| L2 | `test_exactly_one_status`, `test_status_carries_its_evidence` |
| L3 | `test_written_id_found`, `test_absent_id_not_found_never_name_searched`, `test_id_of_another_graph`, `test_id_written_skips_name_rung` |
| L4 | `test_complete_name_found`, `test_alias_found`, `test_nested_name_dropped`, `test_entity_with_no_rankable_word_is_found`, `test_short_name_only_as_the_whole_phrase`, `test_one_word_needs_proper_noun`, `test_schema_word_not_a_name` |
| L5 | `test_phrase_covered_by_name`, `test_article_that_belongs_to_the_name`, `test_name_inside_longer_phrase_is_contained_candidate` |
| L6 | `test_two_exact_matches_ambiguous`, `test_kind_filter_settles_collision`, `test_name_over_alias`, `test_shared_alias_ambiguous` |
| L7 | `test_ranked_match_is_candidates_never_found`, `test_at_most_eight_candidates` |
| L8 | `test_no_hits_is_none`, `test_fitted_none_rule_needs_section_7` |
| L9 | `test_kinds_only_from_caller_or_accepted_relation`, `test_filter_keeps_only_exact_match_marked_mismatch` |
| L10 | `test_decider_reorders_candidates_only` |
| L11 | `test_question_rest_must_be_accounted_for`, `test_card_and_function_words_are_explained` |
| L12 | `test_a_name_written_only_inside_a_longer_one_is_not_decided`, `test_a_name_also_written_alone_stands`, `test_a_name_the_question_does_not_write_stands`, `test_a_longer_name_of_the_same_entity_changes_nothing`, `test_the_longest_name_is_the_one_shown` |
| L13 | `test_a_sentence_of_an_entry_is_found_by_its_words` |
| K1 | `test_shape_choice_unchanged` |
| K2 | `test_only_card_options_chosen`, `test_direction_from_option` |
| K3 | `test_card_word_accepted_without_margin`, `test_search_never_overrules_card_word`, `test_card_word_refused_when_another_relations_verb_is_written` |
| K4 | `test_asked_kind_drops_other_targets`, `test_foreign_kind_refuses` |
| K5 | `test_query_drops_entity_mention`, `test_one_index_with_find_schema` |
| K6 | `test_top_option_needs_floor_and_margin` |
| K7 | `test_near_tie_runs_both_equal_answers`, `test_near_tie_different_no_fast_answer`, `test_three_way_tie_no_fast_answer` |
| K8 | `test_noun_entry_never_binds_relation` |
| K9 | `test_option_fills_answer_kind` |
| K10 | `test_no_entity_no_relation` |
| K11 | `test_decider_orders_options_only` |
| C1 | `test_verifier_baseline_unchanged` |
| C2 | `test_kind_check_mismatch_fails`, `test_kind_check_no_kind_word_passes` |
| C3 | `test_read_back_top_passes`, `test_read_back_sibling_wins_fails` |
| C4 | `test_decider_check_is_a_choice_question` |
| C5 | `test_failed_check_stops_and_never_changes_reading` |
| C6 | `test_check_below_bar_stays_off` |
| R1 | `test_exactly_one_outcome_logged_with_rule` |
| R2 | `test_answer_now_needs_all_five`, `test_each_condition_alone_blocks` |
| R3 | `test_scan_shape_answers_as_today` |
| R4 | `test_not_found_declines_never_goes_on` |
| R5 | `test_none_declines` |
| R6 | `test_explained_empty_is_answer`, `test_unexplained_empty_goes_on` |
| R7 | `test_ambiguous_asks_when_interactive`, `test_candidates_go_on_in_auto`, `test_candidates_decline_in_fast` |
| R8 | `test_found_without_relation_goes_on` |
| R9 | `test_hint_is_typed` |
| R10 | `test_fast_never_goes_on`, `test_thorough_always_goes_on` |
| R11 | `test_routing_is_deterministic` |

## 9. Amendments

1. **2026-11-26, Phase D: which graphs the fast path asks.** L4 says a nested match is dropped
   across graphs and did not say in which order graphs are asked. In question scope the fast
   path asks the sources the router selected, in the router's order, and the first source with
   exact evidence answers. This is today's behaviour (D-037), kept so that no exact-name answer
   changes. A name that two sources hold and the router cannot separate is still reported as a
   collision, never settled by order. The look-up asks one graph, as today.
2. **2026-11-26, Phase D: rule L11 added.** Measured on the tuning data before any run: a
   complete name inside a paraphrase of another entity was accepted and wrong 16 times of 16
   (for example the tactic "Lateral Movement" inside a description of a sub-technique). L5
   already refuses this in phrase scope. L11 is the same rule for a whole question. With it,
   365 of 367 `found` statuses on the tuning data name the right entity (0.9946); without it,
   365 of 381 (0.958).
3. **2026-11-26, Phase D: L3 reads any id the graph holds.** The resolver's identifier ladder
   reads the id families it was written for. Three of 60 fresh base questions write an id of
   another scheme ("AN0252"), which was then ranked as words. A token that is exactly a held
   entity's id is now an identifier.
4. **2026-11-26, Phase D: where the ladder acts in the fast path.** The fast path binds a name
   in two places: when it fills the question's form, and inside the query builders when the
   form stood down. The ladder replaces the first. The second is not rewritten: with the router
   on (§ 6), a question whose status is not `found` never reaches a builder, and a `found`
   entity reaches it as an id. With the ladder on and the router off, the builders' own name
   binding still runs, so the ladder alone changes few answers.
5. **2026-11-26, Phase D: the reranker is not used.** Measured once as an orderer of candidates
   on the fresh tuning half: top-1 fell on exact names (54 to 42 of 60) and on descriptions (37
   to 24), and did not move on paraphrased names (18 and 18). L10's second opinion is the only
   reordering.
6. **2026-11-26, Phase E: K4 reads every live card.** A question that writes a kind only another
   live graph has ("Which techniques does this pattern map to, and what mitigations apply?")
   asks for more than one option of one card can return. K3 took such questions over and lost
   19 controls. The choice now refuses them (`K4.foreign`) and today's rules answer.
7. **2026-11-26, Phase E: K3 refuses when the question's verb is another relation's name.** A
   kind word that one option reaches is not enough when the question writes a different
   relation's own word ("Which techniques does this tool mitigate?" when the tool's only option
   to a technique is "uses"). Found on the wrong-kind controls. On the tuning data K3 is right
   on 402 of 402 accepted options with this rule.
8. **2026-11-26, Phases E to G: how the fast path uses the choice.** Fixed by measurement:
   - **A chosen option is executed as one typed step,** which returns exactly the entities that
     option reaches. The older form executor widened it (a question about sub-techniques
     returned their parents).
   - **Today's rules answer first.** Their answer stands when it returns something beyond the
     entity itself and passes the kind check. Otherwise the option K3 chose is executed. Taking
     over whenever K3 chose an option was also measured: it gains about 40 more exact answers
     on the fresh tuning half and loses 21 controls on the reworded bank, because the older
     templates return deliberately wider sets (parents rolled up, related records added). It is
     kept as a setting (`ARIADNE_LINK_TAKEOVER=card_word`) and is not the default.
   - **The kind check on today's answers** (C2) asks whether the answer holds an entity of a kind
     the question writes. The entity's own kind, and a shorter word for it, are not asked kinds.
   - **The entity alone is an answer** only when the question leaves at most 2 words unexplained
     beside it (L11's measure) and writes no other kind. "Look up this id" passes; "what
     write-ups back up this id?" does not, and goes on (R8).
   - **K8 changes nothing measurable.** With all paraphrases, verbs only, or none, the option
     chosen by a card word is the same. The verbs-only list is kept for the hint's ordering.
   - **Superseded in part by amendment 9:** the kind check and the entity-alone rule are
     enforced on today's answers only under the strict setting.
   - **The router is applied around the pipeline** (`utils/agent/fast_path.py`), not inside the
     planner. The request's `mode` and the `fast_path` log event are not wired into the API yet.
9. **2026-11-26, Phase G: no answer of today's rules is withheld by default.** With the kind
   check and the entity-alone rule enforced on today's answers, the tuning run lost 30 controls
   on the reworded bank (28 of them questions today's rules answer with the entity alone). The
   plan's bar is 0 lost, never traded. So by default R2.4 and R8 do not withhold an answer
   today's rules give for a found entity: the two rules only decide whether the option K3 chose
   is tried instead. `ARIADNE_FAST_STRICT=1` enforces them. Tuning side, default against
   strict: controls lost 0 against 29; fast answers right on the fresh half 192 of 233 (0.82)
   against 191 of 223 (0.86); confidently wrong there 4 against 0. Neither reaches R2's intent
   of 0.98, because the wrong fast answers that remain come from today's rules (a parent
   returned for "child of", wider sets) and no rule here can see them.
10. **2026-12-26, Step 14: three names the look-up could not find (L4, L5).** Found on known graphs
    before any new graph was opened; agreed with the operator.
    - An entity whose name has no word the ranked index can use ("DC-9", "NS") and no description was
      in no index, so not even its id was found. It now has its id and its complete name. The ranked
      index is unchanged.
    - A one-word name of one or two letters ("At") matches in phrase scope when it is the whole phrase.
      In a sentence, and in question scope, L4's three-character rule stands.
    - A leading article may belong to the name ("The Matrix"): the phrase is compared as written before
      its articles are removed.

    Before and after, over every id and name of ATT&CK and CAPEC and 2,350 open bank questions: "At" is
    now the name of two entities (`ambiguous`; it was `none`) and "The White Company" is `found` (it was
    a candidate). Nothing else changed.
11. **2026-12-28, Step 14: L12 added (approved by the operator).** On a new graph the model looked up part of a full
    name, another entity had exactly that shorter name, and it was taken as certain. Replayed with no model over
    28,008 saved runs before any code, the rule speaks in 51 of them, and in 34 of the 16,968 that ended right. The
    rule was chosen after those runs had been seen, so this is not a measured improvement. In its live
    test (EXP-2026-12-025, two graphs seen before) five of five known misses came out right, against none
    without it, and no question that was right was lost.
12. **2026-12-29: L13 added (approved by the operator).** In a trial with real questions the words of a question stood in an entry's stored text and in no name, and
    no look-up reached the entry. The rule was chosen after those runs had been seen. Its test is EXP-2026-12-027.
